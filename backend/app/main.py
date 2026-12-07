
"""FastAPI entrypoint for PathDSP – Explainable Drug Sensitivity Prediction System."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import (
    auth,
    cell_lines,
    dashboard,
    datasets,
    drugs,
    explanations,
    model_api,
    pathways,
    predictions,
)
from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.models.db_models import ModelVersion
from app.schemas.common import HealthResponse


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("pathdsp")
settings = get_settings()


def register_active_model():
    """Register the trained PathDSP model in the database."""

    version = "pathdsp-gdsc2-v2.0"
    model_dir = settings.models_data_path / version

    metadata_file = model_dir / "metadata.json"
    checkpoint_file = model_dir / "pathdsp_fnn.pt"
    scaler_file = model_dir / "preprocessor.joblib"

    required_files = [
        metadata_file,
        checkpoint_file,
        scaler_file,
        model_dir / "shap_background.npy",
    ]

    missing_files = [str(p) for p in required_files if not p.is_file()]

    if missing_files:
        logger.error("Model files missing: %s", missing_files)
        return

    with metadata_file.open("r", encoding="utf-8") as file:
        metadata = json.load(file)

    db = SessionLocal()

    try:
        model = (
            db.query(ModelVersion)
            .filter(ModelVersion.version == version)
            .first()
        )

        if model is None:
            model = ModelVersion(version=version)
            db.add(model)

        # Deactivate other model versions.
        db.query(ModelVersion).update(
            {ModelVersion.is_active: False}
        )

        # Register the model using the actual metadata.
        model.model_name = metadata["model_name"]
        model.version = version
        model.architecture = metadata["architecture"]
        model.checkpoint_path = str(checkpoint_file)
        model.scaler_path = str(scaler_file)
        model.metadata_path = str(metadata_file)
        model.preprocessing_version = metadata["preprocessing_version"]
        model.training_dataset = metadata["training_dataset"]
        model.input_dim = metadata["input_dim"]
        model.pathway_count = metadata["pathway_count"]
        model.required_modalities_json = json.dumps(
            metadata["required_modalities"]
        )
        model.response_scale = metadata["response_scale"]
        model.is_active = True
        model.status = "ready"

        db.commit()

        logger.info(
            "Successfully registered active model: %s",
            version,
        )

    except Exception:
        db.rollback()
        logger.exception("Failed to register PathDSP model.")
        raise

    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database and register the trained model."""

    init_db()
    logger.info("PathDSP database initialized.")

    register_active_model()

    yield

    logger.info("PathDSP application shutting down.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Explainable Cancer Drug Sensitivity Prediction Platform implementing "
        "the PathDSP pathway-enrichment deep learning methodology "
        "(Tang & Gottlieb, Scientific Reports, 2021)."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


# CORS CONFIGURATION

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(
        set(
            settings.cors_origin_list
            + [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:5174",
                "http://127.0.0.1:5174",
            ]
        )
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# HEALTH CHECK

@app.get("/health", response_model=HealthResponse, tags=["System"])
@app.get("/api/health", response_model=HealthResponse, tags=["System"])
def health_check():

    db_ok = False
    active_version = None
    model_ready = False

    db = SessionLocal()

    try:
        db.execute(text("SELECT 1"))
        db_ok = True

        model = (
            db.query(ModelVersion)
            .filter(
                ModelVersion.is_active.is_(True),
                ModelVersion.status == "ready",
            )
            .order_by(ModelVersion.created_at.desc())
            .first()
        )

        if model:
            active_version = model.version
            model_ready = True

    except Exception as exc:
        logger.warning("Health check DB error: %s", exc)

    finally:
        db.close()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        database_connected=db_ok,
        active_model_version=active_version,
        model_ready=model_ready,
        timestamp=datetime.now(timezone.utc),
    )


# API ROUTERS

app.include_router(auth.router)
app.include_router(drugs.router)
app.include_router(cell_lines.router)
app.include_router(pathways.router)
app.include_router(datasets.router)
app.include_router(predictions.router)
app.include_router(explanations.router)
app.include_router(model_api.router)
app.include_router(dashboard.router)
