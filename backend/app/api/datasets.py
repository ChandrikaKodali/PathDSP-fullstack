"""Dataset upload, validation, preview, processing, and deletion endpoints."""

import json
import uuid
from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.db_models import AuditLog, Dataset, User
from app.schemas.common import DatasetOut
from app.services.dataset_service import (
    SUPPORTED_DATASET_TYPES,
    process_dataset_into_store,
    sanitize_filename,
    validate_csv_dataset,
)

router = APIRouter(prefix="/api/datasets", tags=["Datasets"])


def _dataset_to_out(ds: Dataset) -> DatasetOut:
    return DatasetOut(
        id=ds.id,
        dataset_name=ds.dataset_name,
        dataset_type=ds.dataset_type,
        source=ds.source,
        filename=ds.filename,
        file_size_bytes=ds.file_size_bytes,
        row_count=ds.row_count,
        column_count=ds.column_count,
        detected_identifiers=json.loads(ds.detected_identifiers_json) if ds.detected_identifiers_json else [],
        missing_value_count=ds.missing_value_count,
        validation_status=ds.validation_status,
        validation_message=ds.validation_message,
        processing_status=ds.processing_status,
        uploaded_at=ds.uploaded_at,
    )


@router.post("/upload", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(...),
    dataset_type: str = Form(...),
    source: str = Form("Custom"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if dataset_type not in SUPPORTED_DATASET_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid dataset_type '{dataset_type}'. Supported types: {sorted(SUPPORTED_DATASET_TYPES)}",
        )

    orig_name = file.filename or "dataset.csv"
    ext = Path(orig_name).suffix.lower()
    if ext not in {".csv", ".tsv", ".xlsx", ".xls"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supported file formats are CSV (.csv), TSV (.tsv), and Excel (.xlsx, .xls).",
        )

    settings = get_settings()
    max_bytes = settings.UPLOAD_MAX_SIZE_MB * 1024 * 1024
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size limit of {settings.UPLOAD_MAX_SIZE_MB} MB.",
        )

    safe_name = sanitize_filename(orig_name)
    stored_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    dest = settings.raw_data_path / stored_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)

    ok, info = validate_csv_dataset(dest, dataset_type)
    ds = Dataset(
        dataset_name=dataset_name.strip(),
        dataset_type=dataset_type,
        source=source.strip(),
        filename=safe_name,
        file_path=str(dest),
        file_size_bytes=len(content),
        row_count=info.get("row_count"),
        column_count=info.get("column_count"),
        detected_identifiers_json=json.dumps(info.get("detected_identifiers", [])),
        missing_value_count=info.get("missing_value_count"),
        validation_status="valid" if ok else "invalid",
        validation_message="Schema and values validated." if ok else info.get("error"),
        processing_status="validated" if ok else "validation_failed",
        uploaded_by=current_user.id,
    )
    db.add(ds)
    db.add(AuditLog(user_id=current_user.id, action="dataset_uploaded", details=f"{safe_name} ({dataset_type})"))
    db.commit()
    db.refresh(ds)
    return _dataset_to_out(ds)


@router.get("", response_model=List[DatasetOut])
def list_datasets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(Dataset).order_by(Dataset.uploaded_at.desc()).all()
    return [_dataset_to_out(r) for r in rows]


@router.get("/{dataset_id}")
def get_dataset_detail(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")

    ok, info = validate_csv_dataset(Path(ds.file_path), ds.dataset_type)
    return {
        **_dataset_to_out(ds).model_dump(),
        "preview_columns": info.get("preview_columns", []) if ok else [],
        "preview_rows": info.get("preview_rows", []) if ok else [],
    }


@router.post("/{dataset_id}/validate", response_model=DatasetOut)
def revalidate_dataset(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")

    ok, info = validate_csv_dataset(Path(ds.file_path), ds.dataset_type)
    ds.row_count = info.get("row_count", ds.row_count)
    ds.column_count = info.get("column_count", ds.column_count)
    ds.missing_value_count = info.get("missing_value_count", ds.missing_value_count)
    ds.detected_identifiers_json = json.dumps(info.get("detected_identifiers", []))
    ds.validation_status = "valid" if ok else "invalid"
    ds.validation_message = "Schema and values validated." if ok else info.get("error")
    ds.processing_status = "validated" if ok else "validation_failed"
    db.commit()
    db.refresh(ds)
    return _dataset_to_out(ds)


@router.post("/{dataset_id}/process")
def process_dataset(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    if ds.validation_status != "valid":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot process invalid dataset: {ds.validation_message}",
        )

    settings = get_settings()
    summary = process_dataset_into_store(db, ds, settings.processed_data_path)
    db.add(AuditLog(user_id=current_user.id, action="dataset_processed", details=f"Dataset #{ds.id}: {summary}"))
    db.commit()
    return {"dataset": _dataset_to_out(ds).model_dump(), "processing_summary": summary}


@router.delete("/{dataset_id}", status_code=status.HTTP_200_OK)
def delete_dataset(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    p = Path(ds.file_path)
    if p.exists() and "raw" in p.parts:
        try:
            p.unlink()
        except OSError:
            pass
    db.delete(ds)
    db.add(AuditLog(user_id=current_user.id, action="dataset_deleted", details=f"Deleted dataset #{dataset_id}"))
    db.commit()
    return {"message": "Dataset removed."}
