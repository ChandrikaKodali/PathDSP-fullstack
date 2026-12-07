"""Explainable AI (SHAP) REST endpoints."""

from typing import Dict
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.explainability.shap_explainer import (
    compute_global_shap,
    save_global_summary_plot,
    save_local_waterfall_plot,
)
from app.models.db_models import Prediction, PredictionExplanation, User
from app.services.prediction_service import get_active_model_runner

router = APIRouter(prefix="/api/explanations", tags=["Explainable AI (SHAP)"])


@router.get("/global")
def get_global_explanations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        mv, runner = get_active_model_runner(db)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    summary = compute_global_shap(
        model=runner.model,
        preprocessor=runner.preprocessor,
        background=runner.background,
    )
    return {
        "model_version": mv.version,
        "response_scale": mv.response_scale,
        "interpretation_note": (
            "SHAP values quantify each feature's contribution to the model's predicted -log10(IC50). "
            "Higher -log10(IC50) corresponds to lower IC50 (increased sensitivity). "
            "SHAP indicates statistical model attribution, not proof of biological causation."
        ),
        **summary,
    }


@router.get("/global/plot")
def get_global_shap_plot(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        mv, runner = get_active_model_runner(db)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    settings = get_settings()
    out_path = settings.reports_path / f"shap_global_{mv.version}.png"
    save_global_summary_plot(runner.model, runner.preprocessor, runner.background, out_path)
    return FileResponse(path=str(out_path), media_type="image/png")


@router.get("/{prediction_id}")
def get_local_explanations(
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
    category_totals: Dict[str, float] = {}
    positive_drivers = []
    negative_drivers = []
    all_items = []
    for e in exps:
        category_totals[e.feature_category] = category_totals.get(e.feature_category, 0.0) + abs(e.shap_value)
        item = {
            "feature_name": e.feature_name,
            "feature_category": e.feature_category,
            "pathway_identifier": e.pathway_identifier,
            "shap_value": e.shap_value,
            "feature_value": e.feature_value,
            "contribution_direction": e.contribution_direction,
            "influence_summary": (
                f"Increases predicted -log10(IC50) by {e.shap_value:+.4f} (towards lower IC50 / higher sensitivity)"
                if e.shap_value >= 0
                else f"Decreases predicted -log10(IC50) by {e.shap_value:+.4f} (towards higher IC50 / lower sensitivity)"
            ),
        }
        all_items.append(item)
        if e.shap_value >= 0:
            positive_drivers.append(item)
        else:
            negative_drivers.append(item)

    all_items.sort(key=lambda x: abs(x["shap_value"]), reverse=True)
    return {
        "prediction_id": pred.id,
        "drug_name": pred.drug.drug_name,
        "cell_line_name": pred.cell_line.cell_line_name,
        "predicted_response": pred.predicted_response,
        "response_scale": pred.response_scale,
        "top_10_features": all_items[:10],
        "positive_contributions": sorted(positive_drivers, key=lambda x: x["shap_value"], reverse=True),
        "negative_contributions": sorted(negative_drivers, key=lambda x: x["shap_value"]),
        "category_contribution": {k: round(v, 6) for k, v in category_totals.items()},
        "plot_url": f"/api/explanations/{pred.id}/plot",
        "interpretation_note": (
            "For target -log10(IC50), positive SHAP values push the predicted response higher (lower IC50); "
            "negative SHAP values push it lower (higher IC50). SHAP reflects model attribution, not biological causation."
        ),
    }


@router.get("/{prediction_id}/plot")
def get_local_shap_plot(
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
    items = sorted(
        [
            {
                "feature_name": e.feature_name,
                "feature_category": e.feature_category,
                "shap_value": e.shap_value,
            }
            for e in exps
        ],
        key=lambda x: abs(x["shap_value"]),
        reverse=True,
    )
    settings = get_settings()
    out_path = settings.reports_path / f"shap_local_{pred.id}.png"
    base_est = pred.predicted_response - sum(e["shap_value"] for e in items)
    save_local_waterfall_plot(
        items,
        base_value=base_est,
        predicted_value=pred.predicted_response,
        output_path=out_path,
        title=f"SHAP Attribution: {pred.drug.drug_name} on {pred.cell_line.cell_line_name}",
    )
    return FileResponse(path=str(out_path), media_type="image/png")
