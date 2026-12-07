"""Integrate backend/data/GDSC2_fitted_dose_response_27Oct23.xlsx into PathDSP DB, omics store, and train model into backend/models."""

import json
import math
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import httpx
import numpy as np
import pandas as pd
import torch
from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.ml.feature_engineering.chem import validate_smiles
from app.ml.prediction.predictor import PathDSPModelRunner
from app.ml.preprocessing.pipeline import CANONICAL_MODALITY_ORDER, PathDSPPreprocessor
from app.ml.training.evaluator import compute_regression_metrics
from app.ml.training.trainer import TrainingConfig, train_and_save_model
from app.models.db_models import CellLine, Dataset, Drug, ModelMetric, ModelVersion
from app.services.dataset_service import ln_ic50_to_neg_log10_m, normalize_bio_key
from app.services.prediction_service import (
    compute_modalities_for_pair,
    load_omics_stores,
    load_pathway_context,
)

GDSC2_XLSX = BACKEND_DIR / "data" / "GDSC2_fitted_dose_response_27Oct23.xlsx"


def _parse_targets(raw_target: str | float | None) -> list[str]:
    if raw_target is None or (isinstance(raw_target, float) and math.isnan(raw_target)):
        return []
    text = str(raw_target).strip()
    if not text or text.lower() in {"nan", "none", "unclassified", "other"}:
        return []
    tokens = [t.strip().upper() for t in re.split(r"[,;/| ]+", text) if t.strip()]
    # Keep gene-like symbols (alphanumeric, <= 12 chars)
    return sorted({t for t in tokens if 2 <= len(t) <= 12 and re.match(r"^[A-Z0-9-]+$", t)})


def fetch_missing_pubchem_smiles(drug_candidates: list[dict], max_new: int = 40) -> dict[str, dict]:
    """Fetch verified PubChem SMILES for GDSC2 drugs that have putative targets."""
    settings = get_settings()
    cache_file = settings.raw_data_path / "pubchem_gdsc2_cache.json"
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}

    fetched = 0
    with httpx.Client(timeout=12.0) as client:
        for d in drug_candidates:
            name = d["drug_name"]
            if name in cache:
                continue
            if fetched >= max_new:
                break
            url = (
                f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{name}/property/"
                "CanonicalSMILES,ConnectivitySMILES,IsomericSMILES,MolecularFormula,MolecularWeight/JSON"
            )
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    cache[name] = None
                    continue
                props = resp.json()["PropertyTable"]["Properties"][0]
                smi = (
                    props.get("CanonicalSMILES")
                    or props.get("ConnectivitySMILES")
                    or props.get("IsomericSMILES")
                )
                ok, canon, rd_props = validate_smiles(smi)
                if not ok:
                    cache[name] = None
                    continue
                cache[name] = {
                    "pubchem_cid": str(props["CID"]),
                    "smiles": smi,
                    "canonical_smiles": canon,
                    "molecular_formula": rd_props.get("molecular_formula") or props.get("MolecularFormula"),
                    "molecular_weight": rd_props.get("molecular_weight") or float(props.get("MolecularWeight", 0)),
                }
                fetched += 1
            except httpx.ConnectError:
                break
            except Exception:
                continue

    cache_file.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    return {k: v for k, v in cache.items() if v}


def fetch_cbioportal_omics_for_gdsc2(gdsc_cell_names: list[str], target_total_cells: int = 65) -> None:
    """Expand local real expression/mutation/CNV stores with matching GDSC2 cell lines from cBioPortal."""
    settings = get_settings()
    proc = settings.processed_data_path
    exp_path = proc / "expression_profiles.json"
    mut_path = proc / "mutation_profiles.json"
    cnv_path = proc / "cnv_profiles.json"

    exp_store = json.loads(exp_path.read_text(encoding="utf-8")) if exp_path.exists() else {}
    mut_store = json.loads(mut_path.read_text(encoding="utf-8")) if mut_path.exists() else {}
    cnv_store = json.loads(cnv_path.read_text(encoding="utf-8")) if cnv_path.exists() else {}

    existing_norm = {normalize_bio_key(k) for k in exp_store.keys()} & {normalize_bio_key(k) for k in cnv_store.keys()}
    gdsc_by_norm = {normalize_bio_key(c): c for c in gdsc_cell_names}
    if len(existing_norm) >= target_total_cells:
        print(f"Already have {len(existing_norm)} matching GDSC2 cell-line omics profiles.")
        return

    with httpx.Client(timeout=45.0) as client:
        s_3way = client.get("https://www.cbioportal.org/api/sample-lists/ccle_broad_2019_3way_complete/sample-ids").json()
        to_fetch = []
        for sid in s_3way:
            nkey = normalize_bio_key(sid.split("_")[0])
            if nkey in gdsc_by_norm and nkey not in existing_norm:
                to_fetch.append((gdsc_by_norm[nkey], sid))
            if len(existing_norm) + len(to_fetch) >= target_total_cells:
                break

        if not to_fetch:
            print(f"Already have {len(existing_norm)} matching GDSC2 cell-line omics profiles.")
            return

        print(f"Fetching real cBioPortal 3-way omics for {len(to_fetch)} additional GDSC2 cell lines...")
        pathways = json.loads((settings.pathways_data_path / "cancer_pathways_196.json").read_text(encoding="utf-8"))
        gene_freq = {}
        for pw in pathways:
            for g in pw["genes"]:
                gene_freq[g] = gene_freq.get(g, 0) + 1
        top_genes = {g for g, _ in sorted(gene_freq.items(), key=lambda kv: kv[1], reverse=True)[:450]}

        entrez_to_hugo = {}
        for page in range(3):
            page_genes = client.get(f"https://www.cbioportal.org/api/genes?pageSize=20000&pageNumber={page}").json()
            if not page_genes:
                break
            for g in page_genes:
                sym = g.get("hugoGeneSymbol", "").upper()
                eid = g.get("entrezGeneId")
                if sym in top_genes and isinstance(eid, int) and eid > 0:
                    entrez_to_hugo[eid] = sym
        entrez_ids = sorted(entrez_to_hugo.keys())
        sample_ids = [sid for _, sid in to_fetch]
        sid_to_gdsc = {sid: gname for gname, sid in to_fetch}

        for gname, _ in to_fetch:
            exp_store.setdefault(gname, {})
            cnv_store.setdefault(gname, {})
            mut_store.setdefault(gname, [])

        exp_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_rna_seq_mrna/molecular-data/fetch",
            json={"sampleIds": sample_ids, "entrezGeneIds": entrez_ids},
        ).json()
        for rec in exp_data:
            gname = sid_to_gdsc.get(rec["sampleId"])
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            if gname and hugo and rec.get("value") is not None:
                exp_store[gname][hugo] = float(rec["value"])

        cna_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_cna/molecular-data/fetch",
            json={"sampleIds": sample_ids, "entrezGeneIds": entrez_ids},
        ).json()
        for rec in cna_data:
            gname = sid_to_gdsc.get(rec["sampleId"])
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            if gname and hugo and rec.get("value") is not None:
                cnv_store[gname][hugo] = int(round(float(rec["value"])))

        mut_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_mutations/mutations/fetch?projection=SUMMARY",
            json={"sampleIds": sample_ids, "entrezGeneIds": entrez_ids},
        ).json()
        mut_sets = {gname: set(mut_store.get(gname, [])) for gname, _ in to_fetch}
        for rec in mut_data:
            gname = sid_to_gdsc.get(rec["sampleId"])
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            if gname and hugo:
                mut_sets[gname].add(hugo)
        for gname, s in mut_sets.items():
            mut_store[gname] = sorted(s)

    exp_path.write_text(json.dumps(exp_store), encoding="utf-8")
    cnv_path.write_text(json.dumps(cnv_store), encoding="utf-8")
    mut_path.write_text(json.dumps(mut_store), encoding="utf-8")
    print(f"Omics stores updated: EXP={len(exp_store)}, MUT={len(mut_store)}, CNV={len(cnv_store)} cell lines.")


def main():
    if not GDSC2_XLSX.exists():
        raise FileNotFoundError(f"GDSC2 dataset not found at {GDSC2_XLSX}")

    init_db()
    settings = get_settings()
    print(f"Loading {GDSC2_XLSX.name} (242,036 rows)...")
    df = pd.read_excel(GDSC2_XLSX, engine="openpyxl")
    print(f"Loaded DataFrame shape: {df.shape}")

    # Convert LN_IC50 -> -log10(IC50 in M)
    df = df.dropna(subset=["DRUG_NAME", "CELL_LINE_NAME", "LN_IC50"]).copy()
    df["neg_log10_ic50"] = df["LN_IC50"].map(ln_ic50_to_neg_log10_m)

    # Extract unique GDSC2 drugs and cell lines
    drug_meta = (
        df.groupby(["DRUG_ID", "DRUG_NAME"], dropna=False)[["PUTATIVE_TARGET", "PATHWAY_NAME"]]
        .first()
        .reset_index()
    )
    cell_meta = (
        df.groupby("CELL_LINE_NAME", dropna=False)[["COSMIC_ID", "SANGER_MODEL_ID", "TCGA_DESC"]]
        .first()
        .reset_index()
    )

    # Fetch PubChem SMILES for GDSC2 drugs with putative targets (beyond the initial 30)
    pubchem_candidates = [
        {"drug_name": str(r["DRUG_NAME"]).strip(), "targets": _parse_targets(r["PUTATIVE_TARGET"])}
        for _, r in drug_meta.iterrows()
        if _parse_targets(r["PUTATIVE_TARGET"])
    ]
    pubchem_extra = fetch_missing_pubchem_smiles(pubchem_candidates, max_new=45)

    # Expand cBioPortal multi-omics for overlapping GDSC2 cell lines
    fetch_cbioportal_omics_for_gdsc2(cell_meta["CELL_LINE_NAME"].astype(str).tolist(), target_total_cells=65)

    db = SessionLocal()
    try:
        omics = load_omics_stores(settings.processed_data_path)
        omics_exp_norm = {normalize_bio_key(k) for k, v in omics["expression"].items() if v}
        omics_mut_norm = {normalize_bio_key(k) for k in omics["mutation"].keys()}
        omics_cnv_norm = {normalize_bio_key(k) for k, v in omics["cnv"].items() if v}

        existing_drugs = db.query(Drug).all()
        drugs_by_norm = {normalize_bio_key(d.drug_name): d for d in existing_drugs}
        drugs_by_ident = {d.drug_identifier: d for d in existing_drugs}

        # Upsert GDSC2 drugs
        for _, row in drug_meta.iterrows():
            dname = str(row["DRUG_NAME"]).strip()
            did = f"GDSC2_{int(row['DRUG_ID'])}"
            targets = _parse_targets(row["PUTATIVE_TARGET"])
            moa = str(row["PATHWAY_NAME"]).strip() if pd.notna(row["PATHWAY_NAME"]) else None
            norm_k = normalize_bio_key(dname)
            drug = drugs_by_norm.get(norm_k) or drugs_by_ident.get(did)
            extra = pubchem_extra.get(dname)

            if drug is None:
                smi = extra["smiles"] if extra else None
                canon = extra["canonical_smiles"] if extra else None
                drug = Drug(
                    drug_name=dname,
                    drug_identifier=did,
                    pubchem_cid=extra["pubchem_cid"] if extra else None,
                    smiles=smi,
                    canonical_smiles=canon,
                    molecular_formula=extra["molecular_formula"] if extra else None,
                    molecular_weight=extra["molecular_weight"] if extra else None,
                    targets_json=json.dumps(targets),
                    mechanism_of_action=moa,
                    dataset_source="GDSC",
                    has_chem_features=bool(canon),
                    has_dgnet_features=bool(targets),
                )
                db.add(drug)
                drugs_by_norm[norm_k] = drug
            else:
                if targets and not json.loads(drug.targets_json or "[]"):
                    drug.targets_json = json.dumps(targets)
                    drug.has_dgnet_features = True
                if not drug.mechanism_of_action and moa:
                    drug.mechanism_of_action = moa
                if not drug.has_chem_features and extra:
                    drug.smiles = extra["smiles"]
                    drug.canonical_smiles = extra["canonical_smiles"]
                    drug.pubchem_cid = extra["pubchem_cid"]
                    drug.molecular_formula = extra["molecular_formula"]
                    drug.molecular_weight = extra["molecular_weight"]
                    drug.has_chem_features = True
        db.commit()

        # Upsert GDSC2 cell lines
        existing_cells = db.query(CellLine).all()
        cells_by_norm = {normalize_bio_key(c.cell_line_name): c for c in existing_cells}
        for _, row in cell_meta.iterrows():
            cname = str(row["CELL_LINE_NAME"]).strip()
            norm_k = normalize_bio_key(cname)
            tcga = str(row["TCGA_DESC"]).strip() if pd.notna(row["TCGA_DESC"]) else None
            cosmic = str(int(row["COSMIC_ID"])) if pd.notna(row["COSMIC_ID"]) else cname
            has_exp = norm_k in omics_exp_norm
            has_mut = norm_k in omics_mut_norm
            has_cnv = norm_k in omics_cnv_norm

            cl = cells_by_norm.get(norm_k)
            if cl is None:
                cl = CellLine(
                    cell_line_name=cname,
                    cell_line_identifier=f"COSMIC_{cosmic}",
                    cancer_type=tcga if tcga and tcga != "UNCLASSIFIED" else None,
                    tissue_type=tcga,
                    dataset_source="GDSC",
                    has_expression=has_exp,
                    has_mutation=has_mut,
                    has_cnv=has_cnv,
                )
                db.add(cl)
                cells_by_norm[norm_k] = cl
            else:
                cl.has_expression = cl.has_expression or has_exp
                cl.has_mutation = cl.has_mutation or has_mut
                cl.has_cnv = cl.has_cnv or has_cnv
        db.commit()

        # Register dataset record in DB for visibility in Dataset Management
        ds_existing = db.query(Dataset).filter(Dataset.filename == GDSC2_XLSX.name).first()
        if ds_existing is None:
            db.add(
                Dataset(
                    dataset_name="GDSC2 Fitted Dose Response (27Oct23)",
                    dataset_type="drug_response",
                    source="GDSC",
                    filename=GDSC2_XLSX.name,
                    file_path=str(GDSC2_XLSX),
                    file_size_bytes=GDSC2_XLSX.stat().st_size,
                    row_count=int(df.shape[0]),
                    column_count=int(df.shape[1]),
                    detected_identifiers_json=json.dumps(drug_meta["DRUG_NAME"].head(15).tolist()),
                    missing_value_count=int(df.isna().sum().sum()),
                    validation_status="valid",
                    validation_message="Validated GDSC2 Excel dose-response matrix; LN_IC50 converted to -log10(IC50_M).",
                    processing_status="processed",
                )
            )
            db.commit()

        # Deduplicate GDSC2 drug-cell pairs (average replicate screens) and save processed CSV
        grouped = (
            df.groupby(["DRUG_NAME", "CELL_LINE_NAME"], as_index=False)[["LN_IC50", "neg_log10_ic50"]]
            .mean()
            .rename(columns={"DRUG_NAME": "drug_name", "CELL_LINE_NAME": "cell_line_name"})
        )
        grouped.to_csv(settings.processed_data_path / "drug_response_gdsc2_all.csv", index=False)

        # Build complete 5-modality feature matrix for matched GDSC2 samples
        pathway_genes, pathway_names, pathway_order, ppi = load_pathway_context(db, settings.processed_data_path)
        prep = PathDSPPreprocessor(
            pathway_ids=pathway_order,
            pathway_names=pathway_names,
            required_modalities=list(CANONICAL_MODALITY_ORDER),
        )

        all_drugs = db.query(Drug).all()
        all_cells = db.query(CellLine).all()
        d_map = {normalize_bio_key(d.drug_name): d for d in all_drugs if d.has_chem_features and d.has_dgnet_features}
        c_map = {
            normalize_bio_key(c.cell_line_name): c
            for c in all_cells
            if c.has_expression and c.has_mutation and c.has_cnv
        }

        matched_df = grouped[
            grouped["drug_name"].map(normalize_bio_key).isin(d_map)
            & grouped["cell_line_name"].map(normalize_bio_key).isin(c_map)
        ].copy()
        print(f"Matched complete 5-modality GDSC2 drug-cell pairs: {len(matched_df)}")
        matched_df.to_csv(settings.processed_data_path / "drug_response_gdsc.csv", index=False)

        drug_cache, cell_cache = {}, {}
        X_rows, y_vals, d_labels, c_labels = [], [], [], []
        for _, row in matched_df.iterrows():
            drug = d_map[normalize_bio_key(row["drug_name"])]
            cell = c_map[normalize_bio_key(row["cell_line_name"])]
            try:
                if drug.id not in drug_cache:
                    drug_cache[drug.id] = compute_modalities_for_pair(
                        drug=drug, cell_line=cell, requested_modalities=["CHEM", "DG-Net"],
                        pathway_genes=pathway_genes, pathway_order=pathway_order, ppi=ppi,
                        omics_stores=omics, processed_dir=settings.processed_data_path,
                    )
                if cell.id not in cell_cache:
                    cell_cache[cell.id] = compute_modalities_for_pair(
                        drug=drug, cell_line=cell, requested_modalities=["EXP", "MUT-Net", "CNV-Net"],
                        pathway_genes=pathway_genes, pathway_order=pathway_order, ppi=ppi,
                        omics_stores=omics, processed_dir=settings.processed_data_path, mut_permutations=60,
                    )
            except ValueError:
                continue
            merged = {**drug_cache[drug.id], **cell_cache[cell.id]}
            X_rows.append(prep.assemble_feature_vector(merged))
            y_vals.append(float(row["neg_log10_ic50"]))
            d_labels.append(drug.drug_name)
            c_labels.append(cell.cell_line_name)

        X = np.vstack(X_rows)
        y = np.asarray(y_vals, dtype=np.float32)
        print(f"Training PathDSPFNN on {X.shape[0]} GDSC2 samples x {X.shape[1]} features -> saving to {settings.models_data_path}...")

        version = "pathdsp-gdsc2-v2.0"
        cfg = TrainingConfig(
            hidden_dims=(512, 256, 128),
            dropout_rate=0.30,
            learning_rate=5e-4,
            weight_decay=5e-3,
            batch_size=128,
            max_epochs=70,
            patience=14,
        )
        meta = train_and_save_model(
            X=X,
            y=y,
            drug_names=d_labels,
            cell_line_names=c_labels,
            preprocessor=prep,
            output_dir=settings.models_data_path,  # backend/models/
            version=version,
            training_dataset="GDSC2_fitted_dose_response_27Oct23.xlsx",
            config=cfg,
            run_cv_benchmarks=True,
            run_lodo_loco=False,
        )

        # Deactivate previous models and activate new backend/models/pathdsp-gdsc2-v2.0
        db.query(ModelVersion).update({ModelVersion.is_active: False})
        existing_mv = db.query(ModelVersion).filter(ModelVersion.version == version).first()
        if existing_mv:
            db.delete(existing_mv)
            db.flush()

        mv = ModelVersion(
            model_name=meta["model_name"],
            version=version,
            architecture=meta["architecture"],
            checkpoint_path=meta["checkpoint_path"],
            scaler_path=meta["scaler_path"],
            metadata_path=meta["metadata_path"],
            preprocessing_version=meta["preprocessing_version"],
            training_dataset=meta["training_dataset"],
            input_dim=meta["input_dim"],
            pathway_count=meta["pathway_count"],
            required_modalities_json=json.dumps(meta["required_modalities"]),
            response_scale=meta["response_scale"],
            is_active=True,
            status="ready",
        )
        db.add(mv)

        # Record measured metrics for this GDSC2 model
        db.query(ModelMetric).filter(ModelMetric.is_published_reference.is_(False)).delete()
        val_m = meta["history"]["val_metrics"]
        db.add(
            ModelMetric(
                model_version=version,
                evaluation_type="holdout_validation",
                dataset_name="GDSC2 (27Oct23)",
                mae=val_m["mae"],
                rmse=val_m["rmse"],
                r2=val_m["r2"],
                pearson_correlation=val_m["pearson_correlation"],
                sample_count=val_m["sample_count"],
                is_published_reference=False,
                notes="Measured holdout validation split on GDSC2 cohort.",
            )
        )
        for cv_name, cv_m in meta.get("cv_results", {}).items():
            db.add(
                ModelMetric(
                    model_version=version,
                    evaluation_type=cv_name,
                    dataset_name="GDSC2 (27Oct23)",
                    mae=cv_m["mae"],
                    rmse=cv_m["rmse"],
                    r2=cv_m["r2"],
                    pearson_correlation=cv_m["pearson_correlation"],
                    sample_count=cv_m["sample_count"],
                    is_published_reference=False,
                    notes=f"Measured {cv_name.upper()} evaluation on GDSC2 cohort.",
                )
            )
        db.commit()
        print("GDSC2 integration & training complete!")
        print("Holdout:", val_m)
        print("10-Fold CV:", {k: v for k, v in meta["cv_results"].get("10fold_cv", {}).items() if k not in {"actual", "predicted"}})
        print("LODO:", meta["cv_results"].get("lodo"))
        print("LOCO:", meta["cv_results"].get("loco"))
    finally:
        db.close()


if __name__ == "__main__":
    main()
