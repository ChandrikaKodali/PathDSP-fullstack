
"""FastAPI entrypoint for PathDSP – Explainable Drug Sensitivity Prediction System."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("PathDSP database initialized.")
    yield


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
# Allow local Vite frontend development servers.

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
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

        mv = (
            db.query(ModelVersion)
            .filter(
                ModelVersion.is_active.is_(True),
                ModelVersion.status == "ready",
            )
            .order_by(ModelVersion.created_at.desc())
            .first()
        )

        if mv:
            active_version = mv.version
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
