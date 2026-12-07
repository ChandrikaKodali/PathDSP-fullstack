"""Orchestration service connecting DB entities, PathDSP feature engineering, PyTorch model, and SHAP."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.ml.feature_engineering.chem import compute_morgan_fingerprint
from app.ml.feature_engineering.cnv_net import compute_cnv_net_features
from app.ml.feature_engineering.dg_net import compute_dg_net_features
from app.ml.feature_engineering.exp import compute_exp_ssgsea_features
from app.ml.feature_engineering.mut_net import compute_mut_net_features
from app.ml.feature_engineering.network import PPINetwork, build_pathway_ppi_network
from app.ml.prediction.predictor import PathDSPModelRunner
from app.models.db_models import CellLine, Drug, ModelVersion, Pathway
from app.services.dataset_service import normalize_bio_key


def load_pathway_context(db: Session, processed_dir: Path) -> Tuple[Dict[str, List[str]], Dict[str, str], List[str], PPINetwork]:
    """Load ordered pathways and construct the PPI network."""
    pathways_db = db.query(Pathway).order_by(Pathway.pathway_identifier.asc()).all()
    if not pathways_db:
        raise ValueError("No cancer signaling pathways are loaded in the database.")

    pathway_genes: Dict[str, List[str]] = {}
    pathway_names: Dict[str, str] = {}
    pathway_order: List[str] = []
    for pw in pathways_db:
        genes = json.loads(pw.genes_json) if pw.genes_json else []
        pathway_genes[pw.pathway_identifier] = genes
        pathway_names[pw.pathway_identifier] = pw.pathway_name
        pathway_order.append(pw.pathway_identifier)

    explicit_edges = None
    ppi_file = processed_dir / "ppi_edges.csv"
    if ppi_file.exists():
        df = pd.read_csv(ppi_file)
        cols = {c.lower().strip(): c for c in df.columns}
        a_col = cols.get("gene_a") or cols.get("protein1")
        b_col = cols.get("gene_b") or cols.get("protein2")
        w_col = cols.get("weight") or cols.get("combined_score")
        if a_col and b_col:
            explicit_edges = []
            for _, row in df.iterrows():
                w = float(row[w_col]) if w_col and pd.notna(row[w_col]) else 0.7
                if w > 1.0:
                    w = w / 1000.0
                explicit_edges.append((str(row[a_col]), str(row[b_col]), w))

    ppi = build_pathway_ppi_network(pathway_genes, explicit_edges=explicit_edges)
    return pathway_genes, pathway_names, pathway_order, ppi


def load_omics_stores(processed_dir: Path) -> Dict[str, Dict[str, Any]]:
    stores: Dict[str, Dict[str, Any]] = {"expression": {}, "mutation": {}, "cnv": {}}
    for key, fname in [
        ("expression", "expression_profiles.json"),
        ("mutation", "mutation_profiles.json"),
        ("cnv", "cnv_profiles.json"),
    ]:
        p = processed_dir / fname
        if p.exists():
            stores[key] = json.loads(p.read_text(encoding="utf-8"))
    return stores


def _lookup_cell_profile(store: Dict[str, Any], cell_line: CellLine) -> Any:
    for candidate in (cell_line.cell_line_name, cell_line.cell_line_identifier):
        if candidate and candidate in store:
            return store[candidate]
    norm_target = normalize_bio_key(cell_line.cell_line_name)
    for k, v in store.items():
        if normalize_bio_key(k) == norm_target:
            return v
    return None


def compute_modalities_for_pair(
    drug: Drug,
    cell_line: CellLine,
    requested_modalities: List[str],
    pathway_genes: Dict[str, List[str]],
    pathway_order: List[str],
    ppi: PPINetwork,
    omics_stores: Dict[str, Dict[str, Any]],
    processed_dir: Path,
    mut_permutations: int = 200,
) -> Dict[str, np.ndarray]:
    """Compute requested PathDSP modality vectors for a drug and cancer cell line."""
    vectors: Dict[str, np.ndarray] = {}

    if "CHEM" in requested_modalities:
        smiles = drug.canonical_smiles or drug.smiles
        if not smiles:
            raise ValueError(f"Drug '{drug.drug_name}' is missing SMILES chemical structure data.")
        vectors["CHEM"] = compute_morgan_fingerprint(
            smiles, cache_path=processed_dir / "chem_fingerprints.npz"
        )

    if "DG-Net" in requested_modalities:
        targets = json.loads(drug.targets_json) if drug.targets_json else []
        if not targets:
            raise ValueError(f"Drug '{drug.drug_name}' has no target genes available for DG-Net enrichment.")
        vectors["DG-Net"] = compute_dg_net_features(targets, ppi, pathway_genes, pathway_order)

    exp_profile = _lookup_cell_profile(omics_stores["expression"], cell_line)
    if "EXP" in requested_modalities:
        if not exp_profile:
            raise ValueError(
                f"Cell line '{cell_line.cell_line_name}' is missing gene expression (EXP) data."
            )
        vectors["EXP"] = compute_exp_ssgsea_features(exp_profile, pathway_genes, pathway_order)

    if "MUT-Net" in requested_modalities:
        mut_list = _lookup_cell_profile(omics_stores["mutation"], cell_line)
        if mut_list is None:
            raise ValueError(
                f"Cell line '{cell_line.cell_line_name}' is missing somatic mutation (MUT-Net) data."
            )
        vectors["MUT-Net"] = compute_mut_net_features(
            mut_list,
            ppi,
            pathway_genes,
            pathway_order,
            expression_weights=exp_profile,
            n_permutations=mut_permutations,
        )

    if "CNV-Net" in requested_modalities:
        cnv_profile = _lookup_cell_profile(omics_stores["cnv"], cell_line)
        if not cnv_profile:
            raise ValueError(
                f"Cell line '{cell_line.cell_line_name}' is missing copy number variation (CNV-Net) data."
            )
        vectors["CNV-Net"] = compute_cnv_net_features(cnv_profile, ppi, pathway_genes, pathway_order)

    return vectors


def get_active_model_runner(db: Session) -> Tuple[ModelVersion, PathDSPModelRunner]:
    """Load the active trained PathDSP PyTorch model and preprocessor."""
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.is_active.is_(True), ModelVersion.status == "ready")
        .order_by(ModelVersion.created_at.desc())
        .first()
    )
    if not mv:
        raise FileNotFoundError("No active trained PathDSP model is available. Train or load a model first.")
    settings = get_settings()
    version_dir = Path(mv.checkpoint_path).parent
    if not version_dir.exists():
        version_dir = settings.models_data_path / mv.version
    runner = PathDSPModelRunner(version_dir)
    return mv, runner
