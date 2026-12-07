"""Prediction execution, custom CSV prediction, history, and PDF/CSV export endpoints."""

import json
import re
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
import pandas as pd
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.feature_engineering.chem import compute_morgan_fingerprint, validate_smiles
from app.ml.feature_engineering.cnv_net import compute_cnv_net_features
from app.ml.feature_engineering.dg_net import compute_dg_net_features
from app.ml.feature_engineering.exp import compute_exp_ssgsea_features
from app.ml.feature_engineering.mut_net import compute_mut_net_features
from app.models.db_models import (
    AuditLog,
    CellLine,
    Drug,
    Prediction,
    PredictionExplanation,
    User,
)
from app.schemas.common import ExplanationItemOut, PredictionOut, PredictionRequest
from app.services.prediction_service import (
    compute_modalities_for_pair,
    get_active_model_runner,
    load_omics_stores,
    load_pathway_context,
)
from app.services.report_service import generate_prediction_csv, generate_prediction_pdf

router = APIRouter(prefix="/api/predictions", tags=["Predictions"])


def _prediction_to_out(
    pred: Prediction,
    drug: Drug,
    cell_line: CellLine,
    explanations: List[PredictionExplanation],
) -> PredictionOut:
    cats = json.loads(pred.feature_categories_json) if pred.feature_categories_json else []
    return PredictionOut(
        id=pred.id,
        user_id=pred.user_id,
        drug_id=pred.drug_id,
        drug_name=drug.drug_name,
        drug_identifier=drug.drug_identifier,
        cell_line_id=pred.cell_line_id,
        cell_line_name=cell_line.cell_line_name,
        cell_line_identifier=cell_line.cell_line_identifier,
        cancer_type=cell_line.cancer_type,
        predicted_response=pred.predicted_response,
        response_scale=pred.response_scale,
        predicted_ic50=pred.predicted_ic50,
        ic50_unit=pred.ic50_unit,
        uncertainty_estimate=pred.uncertainty_estimate,
        uncertainty_method=pred.uncertainty_method,
        is_demo=pred.is_demo,
        model_version=pred.model_version,
        preprocessing_version=pred.preprocessing_version,
        dataset_source=pred.dataset_source,
        feature_categories=cats,
        notes=pred.notes,
        created_at=pred.created_at,
        explanations=[
            ExplanationItemOut(
                feature_name=e.feature_name,
                feature_category=e.feature_category,
                pathway_identifier=e.pathway_identifier,
                shap_value=e.shap_value,
                feature_value=e.feature_value,
                contribution_direction=e.contribution_direction,
            )
            for e in explanations
        ],
    )


def _persist_prediction(
    db: Session,
    user: User,
    drug: Drug,
    cell_line: CellLine,
    dataset_source: str,
    modalities: List[str],
    result: dict,
    notes: Optional[str] = None,
) -> PredictionOut:
    pred = Prediction(
        user_id=user.id,
        drug_id=drug.id,
        cell_line_id=cell_line.id,
        predicted_response=result["predicted_response"],
        response_scale=result["response_scale"],
        predicted_ic50=result["predicted_ic50"],
        ic50_unit=result["ic50_unit"],
        uncertainty_estimate=result["uncertainty_estimate"],
        uncertainty_method=result["uncertainty_method"],
        is_demo=False,
        model_version=result["model_version"],
        preprocessing_version=result["preprocessing_version"],
        dataset_source=dataset_source,
        feature_categories_json=json.dumps(modalities),
        notes=notes,
    )
    db.add(pred)
    db.flush()

    exp_rows: List[PredictionExplanation] = []
    for item in result["shap"]["top_features"]:
        row = PredictionExplanation(
            prediction_id=pred.id,
            feature_name=item["feature_name"],
            feature_category=item["feature_category"],
            pathway_identifier=item.get("pathway_identifier"),
            shap_value=item["shap_value"],
            feature_value=item.get("feature_value"),
            contribution_direction=item["contribution_direction"],
        )
        db.add(row)
        exp_rows.append(row)

    db.add(
        AuditLog(
            user_id=user.id,
            action="prediction_created",
            details=f"Prediction #{pred.id}: {drug.drug_name} x {cell_line.cell_line_name}",
        )
    )
    db.commit()
    db.refresh(pred)
    return _prediction_to_out(pred, drug, cell_line, exp_rows)


@router.post("/predict", response_model=PredictionOut, status_code=status.HTTP_201_CREATED)
def run_prediction(
    payload: PredictionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    drug = db.query(Drug).filter(Drug.id == payload.drug_id).first()
    if not drug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected drug was not found.")
    cell_line = db.query(CellLine).filter(CellLine.id == payload.cell_line_id).first()
    if not cell_line:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected cancer cell line was not found.")

    settings = get_settings()
    try:
        _, runner = get_active_model_runner(db)
        pathway_genes, _, pathway_order, ppi = load_pathway_context(db, settings.processed_data_path)
        omics_stores = load_omics_stores(settings.processed_data_path)
        modality_vectors = compute_modalities_for_pair(
            drug=drug,
            cell_line=cell_line,
            requested_modalities=payload.modalities,
            pathway_genes=pathway_genes,
            pathway_order=pathway_order,
            ppi=ppi,
            omics_stores=omics_stores,
            processed_dir=settings.processed_data_path,
            mut_permutations=200,
        )
        result = runner.predict_and_explain(modality_vectors, payload.modalities)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    return _persist_prediction(
        db=db,
        user=current_user,
        drug=drug,
        cell_line=cell_line,
        dataset_source=payload.dataset_source,
        modalities=payload.modalities,
        result=result,
    )


@router.post("/upload", response_model=PredictionOut, status_code=status.HTTP_201_CREATED)
async def predict_from_custom_upload(
    drug_name: str = Form(...),
    smiles: str = Form(...),
    targets: str = Form(...),
    cell_line_name: str = Form(...),
    cancer_type: str = Form("Custom Sample"),
    expression_file: UploadFile = File(...),
    mutation_file: UploadFile = File(...),
    cnv_file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ok, canonical, props = validate_smiles(smiles)
    if not ok or canonical is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=props.get("error", "Invalid SMILES"))

    target_list = [t.strip().upper() for t in re.split(r"[;,| ]", targets) if t.strip()]
    if not target_list:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one drug target gene symbol is required for DG-Net.")

    try:
        exp_df = pd.read_csv(expression_file.file)
        mut_df = pd.read_csv(mutation_file.file)
        cnv_df = pd.read_csv(cnv_file.file)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to parse uploaded CSV files: {exc}")

    # Extract profile dictionaries from uploaded CSVs
    try:
        if "gene" in {c.lower() for c in exp_df.columns} and "value" in {c.lower() for c in exp_df.columns}:
            cols = {c.lower(): c for c in exp_df.columns}
            exp_dict = {str(r[cols["gene"]]).upper(): float(r[cols["value"]]) for _, r in exp_df.iterrows()}
        else:
            exp_dict = {str(c).upper(): float(exp_df.iloc[0][c]) for c in exp_df.columns[1:]}

        mut_col = next((c for c in mut_df.columns if c.lower() in {"gene", "gene_symbol", "genes"}), mut_df.columns[-1])
        mut_genes = []
        for val in mut_df[mut_col].dropna().astype(str).tolist():
            mut_genes.extend([g.strip().upper() for g in re.split(r"[;,| ]", val) if g.strip()])

        if "gene" in {c.lower() for c in cnv_df.columns} and "value" in {c.lower() for c in cnv_df.columns}:
            cols = {c.lower(): c for c in cnv_df.columns}
            cnv_dict = {str(r[cols["gene"]]).upper(): int(round(float(r[cols["value"]]))) for _, r in cnv_df.iterrows()}
        else:
            cnv_dict = {str(c).upper(): int(round(float(cnv_df.iloc[0][c]))) for c in cnv_df.columns[1:]}
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid molecular CSV schema: {exc}")

    settings = get_settings()
    try:
        _, runner = get_active_model_runner(db)
        pathway_genes, _, pathway_order, ppi = load_pathway_context(db, settings.processed_data_path)
        vectors = {
            "CHEM": compute_morgan_fingerprint(canonical, cache_path=settings.processed_data_path / "chem_fingerprints.npz"),
            "DG-Net": compute_dg_net_features(target_list, ppi, pathway_genes, pathway_order),
            "EXP": compute_exp_ssgsea_features(exp_dict, pathway_genes, pathway_order),
            "MUT-Net": compute_mut_net_features(mut_genes, ppi, pathway_genes, pathway_order, expression_weights=exp_dict, n_permutations=200),
            "CNV-Net": compute_cnv_net_features(cnv_dict, ppi, pathway_genes, pathway_order),
        }
        result = runner.predict_and_explain(vectors, ["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"])
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    # Reuse or register drug and cell line records for traceability
    drug_ident = f"CUSTOM_{drug_name.strip().upper().replace(' ', '_')}"
    drug = db.query(Drug).filter(Drug.drug_identifier == drug_ident).first()
    if drug is None:
        drug = Drug(
            drug_name=drug_name.strip(),
            drug_identifier=drug_ident,
            smiles=smiles,
            canonical_smiles=canonical,
            molecular_formula=props.get("molecular_formula"),
            molecular_weight=props.get("molecular_weight"),
            targets_json=json.dumps(target_list),
            dataset_source="Custom",
            has_chem_features=True,
            has_dgnet_features=True,
        )
        db.add(drug)
        db.flush()

    cl_ident = f"CUSTOM_{cell_line_name.strip().upper().replace(' ', '_')}"
    cell_line = db.query(CellLine).filter(CellLine.cell_line_identifier == cl_ident).first()
    if cell_line is None:
        cell_line = CellLine(
            cell_line_name=cell_line_name.strip(),
            cell_line_identifier=cl_ident,
            cancer_type=cancer_type,
            tissue_type="Custom Upload",
            dataset_source="Custom",
            has_expression=True,
            has_mutation=True,
            has_cnv=True,
        )
        db.add(cell_line)
        db.flush()

    return _persist_prediction(
        db=db,
        user=current_user,
        drug=drug,
        cell_line=cell_line,
        dataset_source="Custom",
        modalities=["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"],
        result=result,
        notes="Predicted from user-uploaded molecular CSV profiles.",
    )


@router.get("", response_model=List[PredictionOut])
def list_predictions(
    search: Optional[str] = Query(default=None),
    drug_id: Optional[int] = Query(default=None),
    cell_line_id: Optional[int] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Prediction).join(Drug).join(CellLine)
    if current_user.role != "admin":
        query = query.filter(Prediction.user_id == current_user.id)
    if drug_id:
        query = query.filter(Prediction.drug_id == drug_id)
    if cell_line_id:
        query = query.filter(Prediction.cell_line_id == cell_line_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter((Drug.drug_name.ilike(pattern)) | (CellLine.cell_line_name.ilike(pattern)))
    if date_from:
        query = query.filter(Prediction.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        query = query.filter(Prediction.created_at <= datetime.fromisoformat(date_to))

    sort_col = Prediction.predicted_response if sort_by == "predicted_response" else Prediction.created_at
    query = query.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())
    preds = query.offset(offset).limit(limit).all()

    out = []
    for p in preds:
        exps = (
            db.query(PredictionExplanation)
            .filter(PredictionExplanation.prediction_id == p.id)
            .all()
        )
        out.append(_prediction_to_out(p, p.drug, p.cell_line, exps))
    return out


@router.get("/{prediction_id}", response_model=PredictionOut)
def get_prediction(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred = db.query(Prediction).filter(Prediction.id == prediction_id).first()
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    if pred.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this prediction record.")
    exps = db.query(PredictionExplanation).filter(PredictionExplanation.prediction_id == pred.id).all()
    return _prediction_to_out(pred, pred.drug, pred.cell_line, exps)


@router.delete("/{prediction_id}")
def delete_prediction(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred = db.query(Prediction).filter(Prediction.id == prediction_id).first()
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    if pred.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    db.delete(pred)
    db.add(AuditLog(user_id=current_user.id, action="prediction_deleted", details=f"Deleted prediction #{prediction_id}"))
    db.commit()
    return {"message": "Prediction deleted."}


@router.get("/{prediction_id}/report/csv")
def download_prediction_csv(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred = db.query(Prediction).filter(Prediction.id == prediction_id).first()
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    if pred.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    exps = db.query(PredictionExplanation).filter(PredictionExplanation.prediction_id == pred.id).all()
    csv_text = generate_prediction_csv(pred, pred.drug, pred.cell_line, exps)
    filename = f"pathdsp_prediction_{pred.id}_{pred.drug.drug_name}_{pred.cell_line.cell_line_name}.csv".replace(" ", "_")
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{prediction_id}/report/pdf")
def download_prediction_pdf(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred = db.query(Prediction).filter(Prediction.id == prediction_id).first()
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    if pred.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    exps = db.query(PredictionExplanation).filter(PredictionExplanation.prediction_id == pred.id).all()
    settings = get_settings()
    pdf_path = settings.reports_path / f"pathdsp_prediction_{pred.id}.pdf"
    generate_prediction_pdf(pdf_path, pred, pred.drug, pred.cell_line, exps)
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"pathdsp_prediction_{pred.id}_{pred.drug.drug_name}.pdf".replace(" ", "_"),
    )
