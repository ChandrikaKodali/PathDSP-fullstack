"""Cancer cell-line database REST endpoints."""

import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.feature_engineering.exp import compute_exp_ssgsea_features
from app.models.db_models import CellLine, Pathway
from app.schemas.common import CellLineOut

router = APIRouter(prefix="/api/cell-lines", tags=["Cancer Cell Lines"])


def _cell_to_out(cl: CellLine) -> CellLineOut:
    return CellLineOut(
        id=cl.id,
        cell_line_name=cl.cell_line_name,
        cell_line_identifier=cl.cell_line_identifier,
        cancer_type=cl.cancer_type,
        tissue_type=cl.tissue_type,
        dataset_source=cl.dataset_source,
        has_expression=cl.has_expression,
        has_mutation=cl.has_mutation,
        has_cnv=cl.has_cnv,
    )


@router.get("", response_model=List[CellLineOut])
def list_cell_lines(
    search: Optional[str] = Query(default=None),
    cancer_type: Optional[str] = Query(default=None),
    dataset_source: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(CellLine)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                CellLine.cell_line_name.ilike(pattern),
                CellLine.cell_line_identifier.ilike(pattern),
                CellLine.cancer_type.ilike(pattern),
                CellLine.tissue_type.ilike(pattern),
            )
        )
    if cancer_type and cancer_type.lower() != "all":
        query = query.filter(CellLine.cancer_type == cancer_type)
    if dataset_source and dataset_source.lower() != "all":
        query = query.filter(CellLine.dataset_source == dataset_source)

    rows = query.order_by(CellLine.cell_line_name.asc()).offset(offset).limit(limit).all()
    return [_cell_to_out(cl) for cl in rows]


@router.get("/search", response_model=List[CellLineOut])
def search_cell_lines(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    pattern = f"%{q.strip()}%"
    rows = (
        db.query(CellLine)
        .filter(
            or_(
                CellLine.cell_line_name.ilike(pattern),
                CellLine.cell_line_identifier.ilike(pattern),
                CellLine.cancer_type.ilike(pattern),
            )
        )
        .order_by(CellLine.cell_line_name.asc())
        .limit(50)
        .all()
    )
    return [_cell_to_out(cl) for cl in rows]


@router.get("/{cell_line_id}")
def get_cell_line_detail(cell_line_id: int, db: Session = Depends(get_db)):
    cl = db.query(CellLine).filter(CellLine.id == cell_line_id).first()
    if not cl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cancer cell line not found.")

    settings = get_settings()
    proc = settings.processed_data_path

    exp_summary = None
    exp_file = proc / "expression_profiles.json"
    if cl.has_expression and exp_file.exists():
        profiles = json.loads(exp_file.read_text(encoding="utf-8"))
        prof = profiles.get(cl.cell_line_name) or profiles.get(cl.cell_line_identifier)
        if prof:
            top_genes = sorted(prof.items(), key=lambda kv: kv[1], reverse=True)[:12]
            exp_summary = {
                "gene_count": len(prof),
                "top_expressed_genes": [{"gene": g, "value": round(v, 4)} for g, v in top_genes],
            }

    mut_summary = None
    mut_file = proc / "mutation_profiles.json"
    if cl.has_mutation and mut_file.exists():
        profiles = json.loads(mut_file.read_text(encoding="utf-8"))
        muts = profiles.get(cl.cell_line_name) or profiles.get(cl.cell_line_identifier)
        if muts is not None:
            mut_summary = {"mutated_gene_count": len(muts), "mutated_genes": muts[:30]}

    cnv_summary = None
    cnv_file = proc / "cnv_profiles.json"
    if cl.has_cnv and cnv_file.exists():
        profiles = json.loads(cnv_file.read_text(encoding="utf-8"))
        cnv = profiles.get(cl.cell_line_name) or profiles.get(cl.cell_line_identifier)
        if cnv:
            amplified = sorted([g for g, s in cnv.items() if int(s) >= 2])
            deleted = sorted([g for g, s in cnv.items() if int(s) <= -2])
            cnv_summary = {
                "measured_gene_count": len(cnv),
                "amplifications": amplified[:20],
                "deletions": deleted[:20],
            }

    pathway_enrichment = []
    if cl.has_expression and exp_file.exists():
        profiles = json.loads(exp_file.read_text(encoding="utf-8"))
        prof = profiles.get(cl.cell_line_name) or profiles.get(cl.cell_line_identifier)
        if prof:
            pws = db.query(Pathway).order_by(Pathway.pathway_identifier.asc()).all()
            if pws:
                pw_genes = {p.pathway_identifier: json.loads(p.genes_json or "[]") for p in pws}
                pw_names = {p.pathway_identifier: p.pathway_name for p in pws}
                pw_order = [p.pathway_identifier for p in pws]
                scores = compute_exp_ssgsea_features(prof, pw_genes, pw_order)
                ranked = sorted(zip(pw_order, scores), key=lambda x: abs(float(x[1])), reverse=True)[:12]
                pathway_enrichment = [
                    {
                        "pathway_identifier": pid,
                        "pathway_name": pw_names[pid],
                        "enrichment_score": round(float(sc), 4),
                    }
                    for pid, sc in ranked
                ]

    return {
        **_cell_to_out(cl).model_dump(),
        "expression_summary": exp_summary,
        "mutation_summary": mut_summary,
        "cnv_summary": cnv_summary,
        "pathway_enrichment": pathway_enrichment,
    }
