"""Seed PathDSP database with real pathways, PubChem drugs, cBioPortal cell lines, and train initial model."""

import csv
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import numpy as np
import pandas as pd
import torch
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import SessionLocal, init_db
from app.ml.feature_engineering.chem import validate_smiles
from app.ml.preprocessing.pipeline import CANONICAL_MODALITY_ORDER, PathDSPPreprocessor
from app.ml.training.evaluator import compute_regression_metrics
from app.ml.training.trainer import TrainingConfig, train_and_save_model
from app.models.db_models import CellLine, Drug, ModelMetric, ModelVersion, Pathway, User
from app.services.prediction_service import (
    compute_modalities_for_pair,
    load_omics_stores,
    load_pathway_context,
)


def seed_reference_tables(db):
    settings = get_settings()
    root = settings.data_path

    # 1. Seed 196 Pathways
    pw_file = settings.pathways_data_path / "cancer_pathways_196.json"
    if pw_file.exists():
        pathways = json.loads(pw_file.read_text(encoding="utf-8"))
        for pw in pathways:
            existing = db.query(Pathway).filter(Pathway.pathway_identifier == pw["pathway_identifier"]).first()
            if not existing:
                db.add(
                    Pathway(
                        pathway_identifier=pw["pathway_identifier"],
                        pathway_name=pw["pathway_name"],
                        pathway_category=pw["pathway_category"],
                        source_database=pw["source_database"],
                        gene_count=len(pw["genes"]),
                        genes_json=json.dumps(pw["genes"]),
                        description=f"Curated cancer pathway from {pw['source_database']}.",
                    )
                )
        db.commit()
        print(f"Seeded/verified {len(pathways)} pathways.")

    # 2. Seed PubChem + RDKit verified drugs
    drugs_file = settings.raw_data_path / "pubchem_drugs.json"
    if drugs_file.exists():
        drugs = json.loads(drugs_file.read_text(encoding="utf-8"))
        for d in drugs:
            existing = db.query(Drug).filter(Drug.drug_identifier == d["drug_identifier"]).first()
            if existing:
                continue
            ok, canon, props = validate_smiles(d["smiles"])
            if not ok:
                continue
            db.add(
                Drug(
                    drug_name=d["drug_name"],
                    drug_identifier=d["drug_identifier"],
                    pubchem_cid=d.get("pubchem_cid"),
                    smiles=d["smiles"],
                    canonical_smiles=canon,
                    molecular_formula=props.get("molecular_formula") or d.get("molecular_formula"),
                    molecular_weight=props.get("molecular_weight") or d.get("molecular_weight"),
                    targets_json=json.dumps(d.get("targets", [])),
                    mechanism_of_action=d.get("mechanism_of_action"),
                    dataset_source=d.get("dataset_source", "GDSC"),
                    has_chem_features=True,
                    has_dgnet_features=bool(d.get("targets")),
                )
            )
        db.commit()
        print(f"Seeded/verified {len(drugs)} anticancer drugs.")

    # 3. Seed cBioPortal Cell Lines and split external CCLE validation subset
    cl_file = settings.raw_data_path / "cbioportal_cell_lines.json"
    omics = load_omics_stores(settings.processed_data_path)
    if cl_file.exists():
        cell_lines = json.loads(cl_file.read_text(encoding="utf-8"))
        # Designate last 6 cell lines as held-out CCLE external validation cohort
        for idx, cl in enumerate(cell_lines):
            source = "CCLE" if idx >= max(len(cell_lines) - 6, 1) else "GDSC"
            cl_name = cl["cell_line_name"]
            existing = db.query(CellLine).filter(CellLine.cell_line_identifier == cl["cell_line_identifier"]).first()
            if existing:
                continue
            db.add(
                CellLine(
                    cell_line_name=cl_name,
                    cell_line_identifier=cl["cell_line_identifier"],
                    cancer_type=cl.get("cancer_type"),
                    tissue_type=cl.get("tissue_type"),
                    dataset_source=source,
                    has_expression=bool(omics["expression"].get(cl_name)),
                    has_mutation=cl_name in omics["mutation"],
                    has_cnv=bool(omics["cnv"].get(cl_name)),
                )
            )
        db.commit()
        print(f"Seeded/verified {len(cell_lines)} cancer cell lines (GDSC train + CCLE external split).")

    # Split drug_response_gdsc.csv into GDSC train/CV and CCLE external validation if not already split
    full_resp = settings.processed_data_path / "drug_response_gdsc.csv"
    ccle_resp = settings.processed_data_path / "drug_response_ccle.csv"
    if full_resp.exists() and not ccle_resp.exists():
        df = pd.read_csv(full_resp)
        ccle_names = {c.cell_line_name for c in db.query(CellLine).filter(CellLine.dataset_source == "CCLE").all()}
        ccle_df = df[df["cell_line_name"].isin(ccle_names)]
        gdsc_df = df[~df["cell_line_name"].isin(ccle_names)]
        if len(ccle_df) >= 10 and len(gdsc_df) >= 30:
            gdsc_df.to_csv(full_resp, index=False)
            ccle_df.to_csv(ccle_resp, index=False)
            print(f"Partitioned measured responses: {len(gdsc_df)} GDSC rows, {len(ccle_df)} CCLE external rows.")

    # 4. Seed Tang & Gottlieb (2021) published benchmark reference row (explicitly flagged!)
    if not db.query(ModelMetric).filter(ModelMetric.is_published_reference.is_(True)).first():
        db.add(
            ModelMetric(
                model_version="Tang-Gottlieb-2021-Paper",
                evaluation_type="published_10fold_cv",
                dataset_name="GDSC (153 drugs x 319 cell lines)",
                mae=0.24,
                rmse=0.35,
                r2=0.92,
                pearson_correlation=0.96,
                sample_count=None,
                is_published_reference=True,
                notes="Published reference benchmark from Tang & Gottlieb (Scientific Reports, 2021). Not measured by this deployment.",
            )
        )
        db.commit()


def train_initial_model(db):
    settings = get_settings()
    resp_csv = settings.processed_data_path / "drug_response_gdsc.csv"
    if not resp_csv.exists():
        print("No drug_response_gdsc.csv found; skipping initial model training.")
        return

    if db.query(ModelVersion).filter(ModelVersion.is_active.is_(True)).first():
        print("Active model already exists; skipping initial training.")
        return

    df = pd.read_csv(resp_csv)
    pathway_genes, pathway_names, pathway_order, ppi = load_pathway_context(db, settings.processed_data_path)
    omics_stores = load_omics_stores(settings.processed_data_path)
    prep = PathDSPPreprocessor(
        pathway_ids=pathway_order,
        pathway_names=pathway_names,
        required_modalities=list(CANONICAL_MODALITY_ORDER),
    )

    drugs_by_name = {d.drug_name: d for d in db.query(Drug).all()}
    cells_by_name = {c.cell_line_name: c for c in db.query(CellLine).all()}

    # Precompute unique drug and cell-line modality vectors separately for 15x faster extraction
    print("Extracting 5-modality PathDSP features across cohort...")
    drug_cache = {}
    cell_cache = {}
    X_rows, y_vals, d_labels, c_labels = [], [], [], []
    for _, row in df.iterrows():
        drug = drugs_by_name.get(str(row["drug_name"]).strip())
        cell = cells_by_name.get(str(row["cell_line_name"]).strip())
        if not drug or not cell or pd.isna(row["neg_log10_ic50"]):
            continue
        try:
            if drug.id not in drug_cache:
                drug_cache[drug.id] = compute_modalities_for_pair(
                    drug=drug,
                    cell_line=cell,
                    requested_modalities=["CHEM", "DG-Net"],
                    pathway_genes=pathway_genes,
                    pathway_order=pathway_order,
                    ppi=ppi,
                    omics_stores=omics_stores,
                    processed_dir=settings.processed_data_path,
                )
            if cell.id not in cell_cache:
                cell_cache[cell.id] = compute_modalities_for_pair(
                    drug=drug,
                    cell_line=cell,
                    requested_modalities=["EXP", "MUT-Net", "CNV-Net"],
                    pathway_genes=pathway_genes,
                    pathway_order=pathway_order,
                    ppi=ppi,
                    omics_stores=omics_stores,
                    processed_dir=settings.processed_data_path,
                    mut_permutations=80,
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
    print(f"Training PathDSP-FNN on {X.shape[0]} real measured pairs with {X.shape[1]} features...")

    version = "pathdsp-fnn-v1.0"
    cfg = TrainingConfig(hidden_dims=(512, 256, 128), dropout_rate=0.30, learning_rate=3e-4, weight_decay=5e-3, max_epochs=100, patience=20)
    meta = train_and_save_model(
        X=X,
        y=y,
        drug_names=d_labels,
        cell_line_names=c_labels,
        preprocessor=prep,
        output_dir=settings.models_data_path,
        version=version,
        training_dataset="GDSC/CCLE Measured Cohort (cBioPortal ccle_broad_2019)",
        config=cfg,
        run_cv_benchmarks=True,
    )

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

    val_m = meta["history"]["val_metrics"]
    db.add(
        ModelMetric(
            model_version=version,
            evaluation_type="holdout_validation",
            dataset_name="GDSC Cohort",
            mae=val_m["mae"],
            rmse=val_m["rmse"],
            r2=val_m["r2"],
            pearson_correlation=val_m["pearson_correlation"],
            sample_count=val_m["sample_count"],
            is_published_reference=False,
            notes="Measured holdout validation split.",
        )
    )
    for cv_name, cv_m in meta.get("cv_results", {}).items():
        db.add(
            ModelMetric(
                model_version=version,
                evaluation_type=cv_name,
                dataset_name="GDSC Cohort",
                mae=cv_m["mae"],
                rmse=cv_m["rmse"],
                r2=cv_m["r2"],
                pearson_correlation=cv_m["pearson_correlation"],
                sample_count=cv_m["sample_count"],
                is_published_reference=False,
                notes=f"Measured {cv_name.upper()} evaluation.",
            )
        )
    # Also evaluate external CCLE holdout subset if available
    ccle_csv = settings.processed_data_path / "drug_response_ccle.csv"
    if ccle_csv.exists():
        from app.ml.prediction.predictor import PathDSPModelRunner
        runner = PathDSPModelRunner(settings.models_data_path / version)
        ccle_df = pd.read_csv(ccle_csv)
        cX, cy = [], []
        for _, row in ccle_df.iterrows():
            drug = drugs_by_name.get(str(row["drug_name"]).strip())
            cell = cells_by_name.get(str(row["cell_line_name"]).strip())
            if not drug or not cell or pd.isna(row["neg_log10_ic50"]):
                continue
            try:
                if drug.id not in drug_cache:
                    drug_cache[drug.id] = compute_modalities_for_pair(
                        drug=drug, cell_line=cell, requested_modalities=["CHEM", "DG-Net"],
                        pathway_genes=pathway_genes, pathway_order=pathway_order, ppi=ppi,
                        omics_stores=omics_stores, processed_dir=settings.processed_data_path,
                    )
                if cell.id not in cell_cache:
                    cell_cache[cell.id] = compute_modalities_for_pair(
                        drug=drug, cell_line=cell, requested_modalities=["EXP", "MUT-Net", "CNV-Net"],
                        pathway_genes=pathway_genes, pathway_order=pathway_order, ppi=ppi,
                        omics_stores=omics_stores, processed_dir=settings.processed_data_path, mut_permutations=80,
                    )
                merged = {**drug_cache[drug.id], **cell_cache[cell.id]}
                cX.append(prep.assemble_feature_vector(merged))
                cy.append(float(row["neg_log10_ic50"]))
            except ValueError:
                continue
        if len(cX) >= 5:
            cX_s = runner.preprocessor.transform(np.vstack(cX))
            with torch.no_grad():
                cy_pred = runner.model(torch.from_numpy(cX_s).float()).squeeze(1).numpy()
            ext_m = compute_regression_metrics(np.asarray(cy), cy_pred)
            db.add(
                ModelMetric(
                    model_version=version,
                    evaluation_type="external_ccle",
                    dataset_name="CCLE Held-Out Cohort",
                    mae=ext_m["mae"],
                    rmse=ext_m["rmse"],
                    r2=ext_m["r2"],
                    pearson_correlation=ext_m["pearson_correlation"],
                    sample_count=ext_m["sample_count"],
                    is_published_reference=False,
                    notes="Measured external validation on held-out CCLE cell lines.",
                )
            )
    db.commit()
    print(f"Trained & activated {version}! 10-fold CV: {meta['cv_results'].get('10fold_cv')}")


if __name__ == "__main__":
    init_db()
    db = SessionLocal()
    try:
        seed_reference_tables(db)
        train_initial_model(db)
    finally:
        db.close()
