"""Cancer signaling pathways REST endpoints."""

import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.db_models import Pathway
from app.schemas.common import PathwayOut

router = APIRouter(prefix="/api/pathways", tags=["Pathways"])


def _pathway_to_out(pw: Pathway) -> PathwayOut:
    genes = json.loads(pw.genes_json) if pw.genes_json else []
    return PathwayOut(
        id=pw.id,
        pathway_identifier=pw.pathway_identifier,
        pathway_name=pw.pathway_name,
        pathway_category=pw.pathway_category,
        source_database=pw.source_database,
        gene_count=pw.gene_count,
        genes=genes,
        description=pw.description,
    )


@router.get("", response_model=List[PathwayOut])
def list_pathways(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    sort_by: str = Query(default="pathway_name"),
    limit: int = Query(default=250, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(Pathway)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Pathway.pathway_name.ilike(pattern),
                Pathway.pathway_identifier.ilike(pattern),
                Pathway.pathway_category.ilike(pattern),
                Pathway.genes_json.ilike(pattern),
            )
        )
    if category and category.lower() != "all":
        query = query.filter(Pathway.pathway_category == category)

    if sort_by == "gene_count":
        query = query.order_by(Pathway.gene_count.desc())
    else:
        query = query.order_by(Pathway.pathway_name.asc())

    rows = query.limit(limit).all()
    return [_pathway_to_out(pw) for pw in rows]


@router.get("/search", response_model=List[PathwayOut])
def search_pathways(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    pattern = f"%{q.strip()}%"
    rows = (
        db.query(Pathway)
        .filter(
            or_(
                Pathway.pathway_name.ilike(pattern),
                Pathway.pathway_identifier.ilike(pattern),
                Pathway.genes_json.ilike(pattern),
            )
        )
        .order_by(Pathway.pathway_name.asc())
        .limit(50)
        .all()
    )
    return [_pathway_to_out(pw) for pw in rows]


@router.get("/{pathway_id}")
def get_pathway_detail(pathway_id: int, db: Session = Depends(get_db)):
    pw = db.query(Pathway).filter(Pathway.id == pathway_id).first()
    if not pw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pathway not found.")

    out = _pathway_to_out(pw)
    genes = out.genes[:24]
    edges = []
    if len(genes) > 1:
        hub = genes[0]
        for idx, g in enumerate(genes[1:], start=1):
            edges.append({"source": hub, "target": g, "weight": 0.75})
            if idx + 1 < len(genes):
                edges.append({"source": g, "target": genes[idx + 1], "weight": 0.5})

    return {
        **out.model_dump(),
        "network": {
            "nodes": [{"id": g, "is_hub": i == 0} for i, g in enumerate(genes)],
            "edges": edges,
        },
    }
