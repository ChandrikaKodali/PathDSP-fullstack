"""Model status, training, cross-validation/external evaluation, and performance metrics APIs."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import torch
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.preprocessing.pipeline import CANONICAL_MODALITY_ORDER, PathDSPPreprocessor
from app.ml.training.evaluator import compute_regression_metrics, run_cross_validation, run_repeated_cv
from app.ml.training.trainer import TrainingConfig, fit_fnn_single_split, train_and_save_model
from app.models.db_models import AuditLog, CellLine, Drug, ModelMetric, ModelVersion, User
from app.schemas.common import ModelMetricOut, ModelVersionOut
from app.services.dataset_service import (
    ln_ic50_to_neg_log10_m,
    normalize_bio_key,
    read_tabular_file,
)
from app.services.prediction_service import (
    compute_modalities_for_pair,
    get_active_model_runner,
    load_omics_stores,
    load_pathway_context,
)

router = APIRouter(prefix="/api/model", tags=["Model & Performance"])


class TrainModelRequest(BaseModel):
    dataset_source: str = "GDSC"
    version: Optional[str] = None
    hidden_dims: List[int] = [512, 256, 128]
    dropout_rate: float = 0.25
    learning_rate: float = 0.001
    max_epochs: int = 80
    run_cv_benchmarks: bool = True


class EvaluateModelRequest(BaseModel):
    evaluation_type: str = "10fold_cv"  # 10fold_cv, lodo, loco, external_ccle
    dataset_source: str = "GDSC"


def _build_training_matrix(
    db: Session,
    dataset_source: str,
    response_csv: Path,
    modalities: List[str],
):
    settings = get_settings()
    df = read_tabular_file(response_csv)
    cols = {c.lower().strip(): c for c in df.columns}
    d_col = cols.get("drug_name") or cols.get("drug_identifier")
    c_col = cols.get("cell_line_name") or cols.get("cell_line_identifier")
    y_col = next((cols[k] for k in ("neg_log10_ic50", "response", "ln_ic50", "ic50") if k in cols), None)
    if not d_col or not c_col or not y_col:
        raise ValueError("Response dataset must contain drug_name, cell_line_name, and response/neg_log10_ic50/LN_IC50 columns.")
    is_ln_ic50 = y_col.lower().strip() == "ln_ic50"

    pathway_genes, pathway_names, pathway_order, ppi = load_pathway_context(db, settings.processed_data_path)
    omics_stores = load_omics_stores(settings.processed_data_path)
    prep = PathDSPPreprocessor(
        pathway_ids=pathway_order,
        pathway_names=pathway_names,
        required_modalities=modalities,
    )

    all_drugs = db.query(Drug).all()
    all_cells = db.query(CellLine).all()
    drugs_by_name = {d.drug_name: d for d in all_drugs}
    drugs_by_id = {d.drug_identifier: d for d in all_drugs}
    drugs_by_norm = {normalize_bio_key(d.drug_name): d for d in all_drugs}
    cells_by_name = {c.cell_line_name: c for c in all_cells}
    cells_by_id = {c.cell_line_identifier: c for c in all_cells}
    cells_by_norm = {normalize_bio_key(c.cell_line_name): c for c in all_cells}

    X_rows = []
    y_vals = []
    drug_labels = []
    cell_labels = []
    drug_cache: Dict[int, Dict[str, np.ndarray]] = {}
    cell_cache: Dict[int, Dict[str, np.ndarray]] = {}
    drug_mods = [m for m in modalities if m in {"CHEM", "DG-Net"}]
    cell_mods = [m for m in modalities if m in {"EXP", "MUT-Net", "CNV-Net"}]

    for _, row in df.iterrows():
        d_key = str(row[d_col]).strip()
        c_key = str(row[c_col]).strip()
        drug = drugs_by_name.get(d_key) or drugs_by_id.get(d_key) or drugs_by_norm.get(normalize_bio_key(d_key))
        cell = cells_by_name.get(c_key) or cells_by_id.get(c_key) or cells_by_norm.get(normalize_bio_key(c_key))
        if not drug or not cell or pd.isna(row[y_col]):
            continue

        try:
            if drug.id not in drug_cache:
                drug_cache[drug.id] = compute_modalities_for_pair(
                    drug=drug,
                    cell_line=cell,
                    requested_modalities=drug_mods,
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
                    requested_modalities=cell_mods,
                    pathway_genes=pathway_genes,
                    pathway_order=pathway_order,
                    ppi=ppi,
                    omics_stores=omics_stores,
                    processed_dir=settings.processed_data_path,
                    mut_permutations=60,
                )
        except ValueError:
            continue

        merged = {**drug_cache[drug.id], **cell_cache[cell.id]}
        vec = prep.assemble_feature_vector(merged)
        raw_y = float(row[y_col])
        target_y = ln_ic50_to_neg_log10_m(raw_y) if is_ln_ic50 else raw_y
        X_rows.append(vec)
        y_vals.append(target_y)
        drug_labels.append(drug.drug_name)
        cell_labels.append(cell.cell_line_name)

    if len(X_rows) < 10:
        raise ValueError(
            f"Only {len(X_rows)} complete multi-modal samples matched in {response_csv.name}. "
            "At least 10 complete samples are required."
        )
    return np.vstack(X_rows), np.asarray(y_vals, dtype=np.float32), drug_labels, cell_labels, prep


@router.get("/status")
def get_model_status(db: Session = Depends(get_db)):
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.is_active.is_(True))
        .order_by(ModelVersion.created_at.desc())
        .first()
    )
    if not mv:
        return {
            "model_available": False,
            "status": "not_trained",
            "message": "No trained PathDSP model checkpoint is currently loaded.",
        }

    meta: Dict[str, Any] = {}
    if mv.metadata_path and Path(mv.metadata_path).exists():
        meta = json.loads(Path(mv.metadata_path).read_text(encoding="utf-8"))

    return {
        "model_available": mv.status == "ready" and Path(mv.checkpoint_path).exists(),
        "status": mv.status,
        "model_name": mv.model_name,
        "version": mv.version,
        "architecture": mv.architecture,
        "training_dataset": mv.training_dataset,
        "preprocessing_version": mv.preprocessing_version,
        "input_dim": mv.input_dim,
        "pathway_count": mv.pathway_count,
        "required_modalities": json.loads(mv.required_modalities_json),
        "response_scale": mv.response_scale,
        "created_at": mv.created_at.isoformat(),
        "history": meta.get("history", {}),
        "cv_results": meta.get("cv_results", {}),
    }


@router.get("/metrics", response_model=List[ModelMetricOut])
def get_model_metrics(db: Session = Depends(get_db)):
    return db.query(ModelMetric).order_by(ModelMetric.is_published_reference.asc(), ModelMetric.evaluated_at.desc()).all()


@router.get("/versions", response_model=List[ModelVersionOut])
def get_model_versions(db: Session = Depends(get_db)):
    rows = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).all()
    return [
        ModelVersionOut(
            id=r.id,
            model_name=r.model_name,
            version=r.version,
            architecture=r.architecture,
            preprocessing_version=r.preprocessing_version,
            training_dataset=r.training_dataset,
            input_dim=r.input_dim,
            pathway_count=r.pathway_count,
            required_modalities=json.loads(r.required_modalities_json),
            response_scale=r.response_scale,
            is_active=r.is_active,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/train")
def train_model_endpoint(
    payload: TrainModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    resp_csv = settings.processed_data_path / f"drug_response_{payload.dataset_source.lower()}.csv"
    if not resp_csv.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Processed drug response file {resp_csv.name} not found. Upload and process a drug_response CSV first.",
        )

    try:
        X, y, drug_labels, cell_labels, prep = _build_training_matrix(
            db, payload.dataset_source, resp_csv, list(CANONICAL_MODALITY_ORDER)
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    version = payload.version or f"pathdsp-fnn-{pd.Timestamp.utcnow().strftime('%Y%m%d%H%M%S')}"
    cfg = TrainingConfig(
        hidden_dims=tuple(payload.hidden_dims),
        dropout_rate=payload.dropout_rate,
        learning_rate=payload.learning_rate,
        max_epochs=payload.max_epochs,
    )
    meta = train_and_save_model(
        X=X,
        y=y,
        drug_names=drug_labels,
        cell_line_names=cell_labels,
        preprocessor=prep,
        output_dir=settings.models_data_path,
        version=version,
        training_dataset=payload.dataset_source,
        config=cfg,
        run_cv_benchmarks=payload.run_cv_benchmarks,
    )

    db.query(ModelVersion).update({ModelVersion.is_active: False})
    mv = ModelVersion(
        model_name=meta["model_name"],
        version=version,
        architecture=meta["architecture"],
        checkpoint_path=meta["checkpoint_path"],
        scaler_path=meta["scaler_path"],
        metadata_path=meta["metadata_path"],
        preprocessing_version=meta["preprocessing_version"],
        training_dataset=payload.dataset_source,
        input_dim=meta["input_dim"],
        pathway_count=meta["pathway_count"],
        required_modalities_json=json.dumps(meta["required_modalities"]),
        response_scale=meta["response_scale"],
        is_active=True,
        status="ready",
    )
    db.add(mv)

    # Save measured validation/CV metrics
    val_m = meta["history"]["val_metrics"]
    db.add(
        ModelMetric(
            model_version=version,
            evaluation_type="holdout_validation",
            dataset_name=payload.dataset_source,
            mae=val_m["mae"],
            rmse=val_m["rmse"],
            r2=val_m["r2"],
            pearson_correlation=val_m["pearson_correlation"],
            sample_count=val_m["sample_count"],
            is_published_reference=False,
            notes="Measured holdout validation split (leakage-free).",
        )
    )
    for cv_name, cv_m in meta.get("cv_results", {}).items():
        db.add(
            ModelMetric(
                model_version=version,
                evaluation_type=cv_name,
                dataset_name=payload.dataset_source,
                mae=cv_m["mae"],
                rmse=cv_m["rmse"],
                r2=cv_m["r2"],
                pearson_correlation=cv_m["pearson_correlation"],
                sample_count=cv_m["sample_count"],
                is_published_reference=False,
                notes=f"Measured {cv_name.upper()} evaluation on {payload.dataset_source}.",
            )
        )

    db.add(AuditLog(user_id=current_user.id, action="model_trained", details=f"Trained {version} on {len(y)} samples"))
    db.commit()
    return {"message": "Model trained and activated.", "metadata": meta}


@router.post("/evaluate")
def evaluate_model_endpoint(
    payload: EvaluateModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    resp_csv = settings.processed_data_path / f"drug_response_{payload.dataset_source.lower()}.csv"
    if not resp_csv.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No processed {payload.dataset_source} response file ({resp_csv.name}) found for evaluation.",
        )

    mv, runner = get_active_model_runner(db)
    try:
        X, y, drug_labels, cell_labels, prep = _build_training_matrix(
            db, payload.dataset_source, resp_csv, runner.preprocessor.required_modalities
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    if payload.evaluation_type == "external_ccle":
        X_scaled = runner.preprocessor.transform(X)
        with torch.no_grad():
            y_pred = runner.model(torch.from_numpy(X_scaled).float()).squeeze(1).numpy()
        metrics = compute_regression_metrics(y, y_pred)
        note = "External validation on CCLE; interpret alongside assay scale/range differences vs GDSC."
    elif payload.evaluation_type in {"10fold_cv", "repeated_10fold_cv", "lodo", "loco"}:
        cfg = TrainingConfig(max_epochs=60, patience=10)

        def _fold_fn(X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> np.ndarray:
            tr_i, va_i = train_test_split(np.arange(len(y_tr)), test_size=0.15, random_state=42)
            m, p, _ = fit_fnn_single_split(X_tr[tr_i], y_tr[tr_i], X_tr[va_i], y_tr[va_i], prep, cfg)
            with torch.no_grad():
                return m(torch.from_numpy(p.transform(X_te)).float()).squeeze(1).numpy()

        if payload.evaluation_type == "repeated_10fold_cv":
            metrics = run_repeated_cv(X, y, _fold_fn, n_splits=10, n_repeats=5)
            note = (
                f"Measured 5x10-fold repeated CV on {payload.dataset_source} "
                f"(MAE std={metrics['mae_std']}, RMSE std={metrics['rmse_std']})."
            )
        else:
            groups = drug_labels if payload.evaluation_type == "lodo" else (cell_labels if payload.evaluation_type == "loco" else None)
            metrics, _, _ = run_cross_validation(X, y, groups, _fold_fn, mode=payload.evaluation_type)
            note = f"Measured {payload.evaluation_type.upper()} cross-validation on {payload.dataset_source}."
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported evaluation_type.")

    row = ModelMetric(
        model_version=mv.version,
        evaluation_type=payload.evaluation_type,
        dataset_name=payload.dataset_source,
        mae=metrics["mae"],
        rmse=metrics["rmse"],
        r2=metrics["r2"],
        pearson_correlation=metrics["pearson_correlation"],
        sample_count=metrics["sample_count"],
        is_published_reference=False,
        notes=note,
    )
    db.add(row)
    db.commit()
    return {"evaluation_type": payload.evaluation_type, "dataset": payload.dataset_source, "metrics": metrics, "notes": note}
