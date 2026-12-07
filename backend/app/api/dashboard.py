"""Dashboard analytics endpoints backed strictly by real database records."""

from collections import defaultdict
import json
from pathlib import Path
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.db_models import CellLine, Drug, ModelVersion, Pathway, Prediction, User
from app.schemas.common import DashboardSummaryOut

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred_query = db.query(Prediction)
    if current_user.role != "admin":
        pred_query = pred_query.filter(Prediction.user_id == current_user.id)

    total_predictions = pred_query.count()
    last_pred = pred_query.order_by(Prediction.created_at.desc()).first()
    last_summary = None
    if last_pred:
        last_summary = f"{last_pred.drug.drug_name} on {last_pred.cell_line.cell_line_name} ({last_pred.predicted_response:.3f})"

    available_drugs = db.query(Drug).count()
    available_cell_lines = db.query(CellLine).count()
    available_pathways = db.query(Pathway).count()

    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.is_active.is_(True))
        .order_by(ModelVersion.created_at.desc())
        .first()
    )
    model_ready = bool(mv and mv.status == "ready" and Path(mv.checkpoint_path).exists())
    model_overview = {
        "architecture": mv.architecture if mv else "Not trained",
        "training_dataset": mv.training_dataset if mv else "Unavailable",
        "input_dim": mv.input_dim if mv else 0,
        "pathway_count": mv.pathway_count if mv else available_pathways,
        "version": mv.version if mv else None,
        "last_training_date": mv.created_at.isoformat() if mv else None,
        "available": model_ready,
        "required_modalities": json.loads(mv.required_modalities_json) if mv else [],
    }

    return DashboardSummaryOut(
        total_predictions=total_predictions,
        available_drugs=available_drugs,
        available_cell_lines=available_cell_lines,
        available_pathways=available_pathways,
        model_status="Ready" if model_ready else "Not Trained",
        active_model_version=mv.version if mv else None,
        last_prediction_date=last_pred.created_at if last_pred else None,
        last_prediction_summary=last_summary,
        saved_reports=total_predictions,
        model_overview=model_overview,
    )


@router.get("/recent-predictions")
def get_recent_predictions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Prediction)
    if current_user.role != "admin":
        query = query.filter(Prediction.user_id == current_user.id)
    preds = query.order_by(Prediction.created_at.desc()).limit(10).all()
    return [
        {
            "id": p.id,
            "drug_name": p.drug.drug_name,
            "cell_line_name": p.cell_line.cell_line_name,
            "predicted_response": p.predicted_response,
            "response_scale": p.response_scale,
            "predicted_ic50": p.predicted_ic50,
            "ic50_unit": p.ic50_unit,
            "created_at": p.created_at.isoformat(),
            "status": "Demo" if p.is_demo else "Completed",
            "is_demo": p.is_demo,
        }
        for p in preds
    ]


@router.get("/activity")
def get_prediction_activity(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Prediction)
    if current_user.role != "admin":
        query = query.filter(Prediction.user_id == current_user.id)
    preds = query.order_by(Prediction.created_at.asc()).all()

    by_date = defaultdict(int)
    by_drug = defaultdict(list)
    for p in preds:
        by_date[p.created_at.strftime("%Y-%m-%d")] += 1
        by_drug[p.drug.drug_name].append(p.predicted_response)

    activity_series = [{"date": d, "predictions": count} for d, count in sorted(by_date.items())]
    drug_overview = [
        {
            "drug_name": dname,
            "mean_predicted_response": round(sum(vals) / len(vals), 4),
            "prediction_count": len(vals),
        }
        for dname, vals in sorted(by_drug.items())
    ]
    return {"activity_over_time": activity_series, "drug_sensitivity_overview": drug_overview}
