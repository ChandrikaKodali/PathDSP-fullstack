"""Drug database REST endpoints."""

import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.api.deps import get_optional_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.feature_engineering.chem import compute_morgan_fingerprint, render_smiles_svg
from app.models.db_models import Drug, Pathway, Prediction, User
from app.schemas.common import DrugOut

router = APIRouter(prefix="/api/drugs", tags=["Drugs"])


def _drug_to_out(drug: Drug) -> DrugOut:
    targets = json.loads(drug.targets_json) if drug.targets_json else []
    return DrugOut(
        id=drug.id,
        drug_name=drug.drug_name,
        drug_identifier=drug.drug_identifier,
        pubchem_cid=drug.pubchem_cid,
        smiles=drug.smiles,
        canonical_smiles=drug.canonical_smiles,
        molecular_formula=drug.molecular_formula,
        molecular_weight=drug.molecular_weight,
        targets=targets,
        mechanism_of_action=drug.mechanism_of_action,
        dataset_source=drug.dataset_source,
        has_chem_features=drug.has_chem_features,
        has_dgnet_features=drug.has_dgnet_features,
    )


@router.get("", response_model=List[DrugOut])
def list_drugs(
    search: Optional[str] = Query(default=None),
    dataset_source: Optional[str] = Query(default=None),
    sort_by: str = Query(default="drug_name"),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Drug)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Drug.drug_name.ilike(pattern),
                Drug.drug_identifier.ilike(pattern),
                Drug.targets_json.ilike(pattern),
                Drug.mechanism_of_action.ilike(pattern),
            )
        )
    if dataset_source and dataset_source.lower() != "all":
        query = query.filter(Drug.dataset_source == dataset_source)

    sort_col = getattr(Drug, sort_by, Drug.drug_name)
    drugs = query.order_by(sort_col.asc()).offset(offset).limit(limit).all()
    return [_drug_to_out(d) for d in drugs]


@router.get("/search", response_model=List[DrugOut])
def search_drugs(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    pattern = f"%{q.strip()}%"
    drugs = (
        db.query(Drug)
        .filter(
            or_(
                Drug.drug_name.ilike(pattern),
                Drug.drug_identifier.ilike(pattern),
                Drug.targets_json.ilike(pattern),
            )
        )
        .order_by(Drug.drug_name.asc())
        .limit(50)
        .all()
    )
    return [_drug_to_out(d) for d in drugs]


@router.get("/{drug_id}")
def get_drug_detail(
    drug_id: int,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    drug = db.query(Drug).filter(Drug.id == drug_id).first()
    if not drug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drug not found.")

    settings = get_settings()
    targets = json.loads(drug.targets_json) if drug.targets_json else []
    smiles_to_use = drug.canonical_smiles or drug.smiles
    structure_svg = render_smiles_svg(smiles_to_use) if smiles_to_use else None

    active_bits: List[int] = []
    fp_error: Optional[str] = None
    if smiles_to_use:
        try:
            fp = compute_morgan_fingerprint(
                smiles_to_use,
                cache_path=settings.processed_data_path / "chem_fingerprints.npz",
            )
            active_bits = [int(i) for i in range(len(fp)) if fp[i] > 0.5]
        except Exception as exc:
            fp_error = str(exc)

    # Find pathways containing any of the drug's targets
    associated_pathways = []
    if targets:
        target_set = {t.upper() for t in targets}
        for pw in db.query(Pathway).all():
            genes = json.loads(pw.genes_json) if pw.genes_json else []
            overlap = sorted(target_set & {g.upper() for g in genes})
            if overlap:
                associated_pathways.append(
                    {
                        "id": pw.id,
                        "pathway_identifier": pw.pathway_identifier,
                        "pathway_name": pw.pathway_name,
                        "pathway_category": pw.pathway_category,
                        "overlapping_targets": overlap,
                    }
                )

    prediction_records = []
    if current_user is not None:
        pred_query = db.query(Prediction).filter(Prediction.drug_id == drug.id)
        if current_user.role != "admin":
            pred_query = pred_query.filter(Prediction.user_id == current_user.id)
        for p in pred_query.order_by(Prediction.created_at.desc()).limit(20).all():
            prediction_records.append(
                {
                    "id": p.id,
                    "cell_line_name": p.cell_line.cell_line_name,
                    "predicted_response": p.predicted_response,
                    "response_scale": p.response_scale,
                    "predicted_ic50": p.predicted_ic50,
                    "ic50_unit": p.ic50_unit,
                    "created_at": p.created_at.isoformat(),
                }
            )

    return {
        **_drug_to_out(drug).model_dump(),
        "structure_svg": structure_svg,
        "morgan_fingerprint_bits": 256,
        "active_fingerprint_bits": active_bits,
        "fingerprint_error": fp_error,
        "associated_pathways": associated_pathways[:20],
        "prediction_records": prediction_records,
    }
