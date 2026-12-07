"""Dataset validation, preview, and ingestion service for GDSC, CCLE, and custom CSV files."""

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from app.ml.feature_engineering.chem import validate_smiles
from app.ml.feature_engineering.cnv_net import VALID_GISTIC_SCORES
from app.models.db_models import CellLine, Dataset, Drug, Pathway

SUPPORTED_DATASET_TYPES = {
    "drug_response",
    "gene_expression",
    "somatic_mutation",
    "cnv",
    "drug_info",
    "pathway_data",
    "ppi_network",
    "drug_targets",
}


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return cleaned or "uploaded_dataset.csv"


def normalize_bio_key(name: str) -> str:
    """Normalize cell-line or drug names for cross-cohort matching (e.g. MDA-MB-231 -> MDAMB231)."""
    return re.sub(r"[^A-Z0-9]", "", str(name).strip().upper())


def ln_ic50_to_neg_log10_m(ln_ic50: float) -> float:
    """Convert GDSC LN_IC50 (ln of IC50 in uM) to -log10(IC50 in M)."""
    return 6.0 - (float(ln_ic50) / math.log(10.0))


def read_tabular_file(file_path: Path, nrows: Optional[int] = None) -> pd.DataFrame:
    """Load CSV, TSV, or Excel (.xlsx/.xls) dataset into a DataFrame."""
    suffix = file_path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(file_path, engine="openpyxl" if suffix == ".xlsx" else None, nrows=nrows)
    sep = "\t" if suffix == ".tsv" else ","
    return pd.read_csv(file_path, sep=sep, nrows=nrows)


def validate_csv_dataset(file_path: Path, dataset_type: str) -> Tuple[bool, Dict[str, Any]]:
    """Validate uploaded CSV schema, types, missing values, and biological constraints."""
    if dataset_type not in SUPPORTED_DATASET_TYPES:
        return False, {"error": f"Unsupported dataset_type '{dataset_type}'. Supported: {sorted(SUPPORTED_DATASET_TYPES)}"}

    if not file_path.exists():
        return False, {"error": "Uploaded dataset file not found on disk."}

    try:
        df = read_tabular_file(file_path)
    except Exception as exc:
        return False, {"error": f"Failed to parse tabular file: {exc}"}

    if df.empty or len(df.columns) < 2:
        return False, {"error": "Dataset must contain at least 1 data row and 2 columns."}

    cols_lower = {c.lower().strip(): c for c in df.columns}
    missing_count = int(df.isna().sum().sum())
    detected_ids: List[str] = []

    if dataset_type == "drug_response":
        needed = ["drug_name", "cell_line_name", "response"]
        alt_response = any(k in cols_lower for k in ("response", "ic50", "ln_ic50", "neg_log10_ic50"))
        if "drug_name" not in cols_lower and "drug_identifier" not in cols_lower:
            return False, {"error": "drug_response CSV requires 'drug_name' (or 'drug_identifier') column."}
        if "cell_line_name" not in cols_lower and "cell_line_identifier" not in cols_lower:
            return False, {"error": "drug_response CSV requires 'cell_line_name' (or 'cell_line_identifier') column."}
        if not alt_response:
            return False, {"error": "drug_response CSV requires a numeric 'response' (or 'neg_log10_ic50'/'ln_ic50'/'ic50') column."}
        resp_col = next(cols_lower[k] for k in ("response", "neg_log10_ic50", "ln_ic50", "ic50") if k in cols_lower)
        if not pd.api.types.is_numeric_dtype(df[resp_col]):
            return False, {"error": f"Response column '{resp_col}' must contain numeric values."}
        drug_col = cols_lower.get("drug_name") or cols_lower.get("drug_identifier")
        detected_ids = df[drug_col].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type == "drug_info":
        if "drug_name" not in cols_lower or "smiles" not in cols_lower:
            return False, {"error": "drug_info CSV requires 'drug_name' and 'smiles' columns."}
        smiles_col = cols_lower["smiles"]
        invalid_smiles = []
        for idx, smi in enumerate(df[smiles_col].astype(str).tolist()[:50]):
            ok, _, _ = validate_smiles(smi)
            if not ok:
                invalid_smiles.append(f"row {idx + 1}: {smi}")
        if invalid_smiles:
            return False, {"error": f"Invalid SMILES strings detected: {'; '.join(invalid_smiles[:3])}"}
        detected_ids = df[cols_lower["drug_name"]].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type in {"gene_expression", "cnv"}:
        id_col = cols_lower.get("cell_line_name") or cols_lower.get("cell_line_identifier") or df.columns[0]
        gene_cols = [c for c in df.columns if c != id_col]
        if not gene_cols:
            return False, {"error": f"{dataset_type} CSV requires gene columns alongside cell-line identifiers."}
        numeric_df = df[gene_cols].apply(pd.to_numeric, errors="coerce")
        if numeric_df.isna().all().all():
            return False, {"error": f"{dataset_type} matrix contains no valid numeric gene values."}
        if dataset_type == "cnv":
            unique_vals = set(numeric_df.dropna().to_numpy().ravel().tolist())
            invalid = {v for v in unique_vals if int(round(v)) not in VALID_GISTIC_SCORES}
            if invalid:
                return False, {"error": f"CNV CSV contains invalid GISTIC scores {sorted(invalid)}. Expected -2, -1, 0, +1, +2."}
        detected_ids = df[id_col].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type == "somatic_mutation":
        if "cell_line_name" not in cols_lower and "cell_line_identifier" not in cols_lower:
            return False, {"error": "somatic_mutation CSV requires 'cell_line_name' or 'cell_line_identifier'."}
        if "gene_symbol" not in cols_lower and "genes" not in cols_lower:
            return False, {"error": "somatic_mutation CSV requires 'gene_symbol' or 'genes' column."}
        id_col = cols_lower.get("cell_line_name") or cols_lower.get("cell_line_identifier")
        detected_ids = df[id_col].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type == "pathway_data":
        if "pathway_identifier" not in cols_lower or "pathway_name" not in cols_lower or "genes" not in cols_lower:
            return False, {"error": "pathway_data CSV requires 'pathway_identifier', 'pathway_name', and 'genes' columns."}
        detected_ids = df[cols_lower["pathway_identifier"]].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type == "ppi_network":
        if not ({"gene_a", "gene_b"}.issubset(cols_lower) or {"protein1", "protein2"}.issubset(cols_lower)):
            return False, {"error": "ppi_network CSV requires ('gene_a', 'gene_b') or ('protein1', 'protein2') columns."}
        col_a = cols_lower.get("gene_a") or cols_lower.get("protein1")
        detected_ids = df[col_a].dropna().astype(str).unique().tolist()[:15]

    elif dataset_type == "drug_targets":
        if "drug_name" not in cols_lower or "targets" not in cols_lower:
            return False, {"error": "drug_targets CSV requires 'drug_name' and 'targets' columns."}
        detected_ids = df[cols_lower["drug_name"]].dropna().astype(str).unique().tolist()[:15]

    return True, {
        "row_count": int(df.shape[0]),
        "column_count": int(df.shape[1]),
        "missing_value_count": missing_count,
        "detected_identifiers": detected_ids,
        "preview_columns": list(df.columns[:12]),
        "preview_rows": df.head(5).fillna("").to_dict(orient="records"),
    }


def process_dataset_into_store(
    db: Session,
    dataset: Dataset,
    processed_dir: Path,
) -> Dict[str, Any]:
    """Ingest a validated CSV or Excel dataset into relational tables and processed omics stores."""
    file_path = Path(dataset.file_path)
    df = read_tabular_file(file_path)
    cols_lower = {c.lower().strip(): c for c in df.columns}
    processed_dir.mkdir(parents=True, exist_ok=True)
    summary: Dict[str, Any] = {"dataset_type": dataset.dataset_type, "ingested_records": 0}

    if dataset.dataset_type == "drug_info":
        for _, row in df.iterrows():
            name = str(row[cols_lower["drug_name"]]).strip()
            ident = str(row[cols_lower.get("drug_identifier", cols_lower["drug_name"])]).strip()
            smi = str(row[cols_lower["smiles"]]).strip()
            ok, canon, props = validate_smiles(smi)
            if not ok:
                continue
            targets_raw = str(row[cols_lower["targets"]]) if "targets" in cols_lower and pd.notna(row[cols_lower["targets"]]) else ""
            targets = [t.strip().upper() for t in re.split(r"[;,|]", targets_raw) if t.strip()]
            existing = db.query(Drug).filter(Drug.drug_identifier == ident).first()
            if existing is None:
                existing = Drug(
                    drug_name=name,
                    drug_identifier=ident,
                    smiles=smi,
                    canonical_smiles=canon,
                    molecular_formula=props.get("molecular_formula"),
                    molecular_weight=props.get("molecular_weight"),
                    targets_json=json.dumps(targets),
                    dataset_source=dataset.source,
                    has_chem_features=True,
                    has_dgnet_features=bool(targets),
                )
                db.add(existing)
            else:
                existing.canonical_smiles = canon
                existing.molecular_formula = props.get("molecular_formula")
                existing.molecular_weight = props.get("molecular_weight")
                existing.has_chem_features = True
                if targets:
                    existing.targets_json = json.dumps(targets)
                    existing.has_dgnet_features = True
            summary["ingested_records"] += 1

    elif dataset.dataset_type == "gene_expression":
        id_col = cols_lower.get("cell_line_name") or cols_lower.get("cell_line_identifier") or df.columns[0]
        gene_cols = [c for c in df.columns if c != id_col and c.lower() not in {"cancer_type", "tissue_type"}]
        store_path = processed_dir / "expression_profiles.json"
        profiles = json.loads(store_path.read_text(encoding="utf-8")) if store_path.exists() else {}
        for _, row in df.iterrows():
            cl_name = str(row[id_col]).strip()
            profiles[cl_name] = {
                str(g).strip().upper(): float(row[g])
                for g in gene_cols
                if pd.notna(row[g]) and np.isfinite(float(row[g]))
            }
            cl = db.query(CellLine).filter(CellLine.cell_line_name == cl_name).first()
            if cl is None:
                cl = CellLine(
                    cell_line_name=cl_name,
                    cell_line_identifier=f"{dataset.source}_{cl_name}",
                    cancer_type=str(row[cols_lower["cancer_type"]]) if "cancer_type" in cols_lower and pd.notna(row[cols_lower["cancer_type"]]) else None,
                    tissue_type=str(row[cols_lower["tissue_type"]]) if "tissue_type" in cols_lower and pd.notna(row[cols_lower["tissue_type"]]) else None,
                    dataset_source=dataset.source,
                    has_expression=True,
                )
                db.add(cl)
            else:
                cl.has_expression = True
            summary["ingested_records"] += 1
        store_path.write_text(json.dumps(profiles), encoding="utf-8")

    elif dataset.dataset_type == "somatic_mutation":
        id_col = cols_lower.get("cell_line_name") or cols_lower.get("cell_line_identifier")
        gene_col = cols_lower.get("gene_symbol") or cols_lower.get("genes")
        store_path = processed_dir / "mutation_profiles.json"
        profiles = json.loads(store_path.read_text(encoding="utf-8")) if store_path.exists() else {}
        for cl_name, grp in df.groupby(id_col):
            cl_key = str(cl_name).strip()
            genes: List[str] = []
            for val in grp[gene_col].dropna().astype(str).tolist():
                genes.extend([g.strip().upper() for g in re.split(r"[;,| ]", val) if g.strip()])
            profiles[cl_key] = sorted(set(genes))
            cl = db.query(CellLine).filter(CellLine.cell_line_name == cl_key).first()
            if cl is None:
                cl = CellLine(
                    cell_line_name=cl_key,
                    cell_line_identifier=f"{dataset.source}_{cl_key}",
                    dataset_source=dataset.source,
                    has_mutation=True,
                )
                db.add(cl)
            else:
                cl.has_mutation = True
            summary["ingested_records"] += 1
        store_path.write_text(json.dumps(profiles), encoding="utf-8")

    elif dataset.dataset_type == "cnv":
        id_col = cols_lower.get("cell_line_name") or cols_lower.get("cell_line_identifier") or df.columns[0]
        gene_cols = [c for c in df.columns if c != id_col]
        store_path = processed_dir / "cnv_profiles.json"
        profiles = json.loads(store_path.read_text(encoding="utf-8")) if store_path.exists() else {}
        for _, row in df.iterrows():
            cl_name = str(row[id_col]).strip()
            profiles[cl_name] = {
                str(g).strip().upper(): int(round(float(row[g])))
                for g in gene_cols
                if pd.notna(row[g])
            }
            cl = db.query(CellLine).filter(CellLine.cell_line_name == cl_name).first()
            if cl is None:
                cl = CellLine(
                    cell_line_name=cl_name,
                    cell_line_identifier=f"{dataset.source}_{cl_name}",
                    dataset_source=dataset.source,
                    has_cnv=True,
                )
                db.add(cl)
            else:
                cl.has_cnv = True
            summary["ingested_records"] += 1
        store_path.write_text(json.dumps(profiles), encoding="utf-8")

    elif dataset.dataset_type == "pathway_data":
        for _, row in df.iterrows():
            pid = str(row[cols_lower["pathway_identifier"]]).strip()
            pname = str(row[cols_lower["pathway_name"]]).strip()
            cat = str(row[cols_lower.get("pathway_category", "")]) if "pathway_category" in cols_lower else "Cancer Signaling"
            genes = [g.strip().upper() for g in re.split(r"[;,| ]", str(row[cols_lower["genes"]])) if g.strip()]
            pw = db.query(Pathway).filter(Pathway.pathway_identifier == pid).first()
            if pw is None:
                pw = Pathway(
                    pathway_identifier=pid,
                    pathway_name=pname,
                    pathway_category=cat,
                    source_database=dataset.source,
                    gene_count=len(genes),
                    genes_json=json.dumps(genes),
                )
                db.add(pw)
            else:
                pw.pathway_name = pname
                pw.genes_json = json.dumps(genes)
                pw.gene_count = len(genes)
            summary["ingested_records"] += 1

    elif dataset.dataset_type == "drug_response":
        out_df = df.copy()
        if "ln_ic50" in cols_lower and "neg_log10_ic50" not in cols_lower:
            ln_col = cols_lower["ln_ic50"]
            out_df["neg_log10_ic50"] = pd.to_numeric(out_df[ln_col], errors="coerce").map(
                lambda v: round(ln_ic50_to_neg_log10_m(v), 6) if pd.notna(v) else np.nan
            )
        if "drug_name" in cols_lower and "drug_name" not in out_df.columns:
            out_df["drug_name"] = out_df[cols_lower["drug_name"]]
        if "cell_line_name" in cols_lower and "cell_line_name" not in out_df.columns:
            out_df["cell_line_name"] = out_df[cols_lower["cell_line_name"]]
        out_csv = processed_dir / f"drug_response_{dataset.source.lower()}.csv"
        out_df.to_csv(out_csv, index=False)
        summary["ingested_records"] = int(len(out_df))
        summary["output_path"] = str(out_csv)

    elif dataset.dataset_type == "ppi_network":
        out_csv = processed_dir / "ppi_edges.csv"
        df.to_csv(out_csv, index=False)
        summary["ingested_records"] = int(len(df))

    elif dataset.dataset_type == "drug_targets":
        for _, row in df.iterrows():
            dname = str(row[cols_lower["drug_name"]]).strip()
            targets = [t.strip().upper() for t in re.split(r"[;,|]", str(row[cols_lower["targets"]])) if t.strip()]
            drug = db.query(Drug).filter(Drug.drug_name == dname).first()
            if drug:
                drug.targets_json = json.dumps(targets)
                drug.has_dgnet_features = bool(targets)
                summary["ingested_records"] += 1

    dataset.processing_status = "processed"
    db.commit()
    return summary
