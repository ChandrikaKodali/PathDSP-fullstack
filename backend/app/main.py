
"""PathDSP - Explainable Drug Sensitivity Prediction System."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import logging
import re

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
from app.models.db_models import ModelVersion, Drug, CellLine, Pathway
from app.schemas.common import HealthResponse


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("pathdsp")
settings = get_settings()


def normalize_name(name):
    """Normalize names for matching."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def load_profile_names(path):
    """Load cell-line names available in an omics profile file."""

    if not path.is_file():
        return set()

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, dict):
            if isinstance(data.get("profiles"), dict):
                data = data["profiles"]

            return {normalize_name(key) for key in data.keys()}

    except Exception:
        logger.exception("Could not read profile file: %s", path)

    return set()


def seed_pathways():
    """Insert or update the cancer pathway catalog."""

    pathway_file = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "pathways"
        / "cancer_pathways_196.json"
    )

    if not pathway_file.is_file():
        logger.warning(
            "Cancer pathway JSON file not found: %s",
            pathway_file,
        )
        return

    try:
        with pathway_file.open("r", encoding="utf-8-sig") as file:
            records = json.load(file)

        if not isinstance(records, list):
            logger.error("Cancer pathway JSON must contain a list.")
            return

        db = SessionLocal()
        inserted = 0
        updated = 0
        skipped = 0

        try:
            for item in records:
                if not isinstance(item, dict):
                    skipped += 1
                    continue

                identifier = str(
                    item.get("pathway_identifier") or ""
                ).strip()

                name = str(
                    item.get("pathway_name") or ""
                ).strip()

                if not identifier or not name:
                    skipped += 1
                    continue

                category = str(
                    item.get("pathway_category") or "Uncategorized"
                ).strip()

                source = str(
                    item.get("source_database") or "Unknown"
                ).strip()

                raw_genes = item.get("genes", [])

                if not isinstance(raw_genes, list):
                    raw_genes = []

                genes = list(dict.fromkeys(
                    str(gene).strip().upper()
                    for gene in raw_genes
                    if gene and str(gene).strip()
                ))

                pathway = (
                    db.query(Pathway)
                    .filter(
                        Pathway.pathway_identifier == identifier
                    )
                    .first()
                )

                if pathway is None:
                    pathway = Pathway(
                        pathway_identifier=identifier,
                        pathway_name=name,
                        pathway_category=category,
                        source_database=source,
                        gene_count=len(genes),
                        genes_json=json.dumps(genes),
                        description=None,
                    )
                    db.add(pathway)
                    inserted += 1

                else:
                    pathway.pathway_name = name
                    pathway.pathway_category = category
                    pathway.source_database = source
                    pathway.gene_count = len(genes)
                    pathway.genes_json = json.dumps(genes)
                    updated += 1

            db.commit()

            total = db.query(Pathway).count()

            logger.info(
                "Cancer pathway catalog seeded: "
                "%s inserted, %s updated, %s skipped, "
                "%s total pathways in database.",
                inserted,
                updated,
                skipped,
                total,
            )

        except Exception:
            db.rollback()
            logger.exception("Cancer pathway database seeding failed.")
            raise

        finally:
            db.close()

    except Exception:
        logger.exception("Could not load cancer pathway catalog.")
        raise


def seed_reference_catalog():
    """Populate drug and cell-line tables, including available target genes."""

    csv_file = settings.processed_data_path / "drug_response_gdsc.csv"
    cache_file = settings.raw_data_path / "pubchem_gdsc2_cache.json"
    target_file = settings.raw_data_path / "pubchem_drugs.json"

    expression_file = settings.processed_data_path / "expression_profiles.json"
    mutation_file = settings.processed_data_path / "mutation_profiles.json"
    cnv_file = settings.processed_data_path / "cnv_profiles.json"

    if not csv_file.is_file():
        logger.warning("GDSC response CSV not found: %s", csv_file)
        return

    # Load chemical-property cache.
    cache = {}

    if cache_file.is_file():
        with cache_file.open("r", encoding="utf-8") as file:
            raw_cache = json.load(file)

        if isinstance(raw_cache, dict):
            cache = {
                normalize_name(name): details
                for name, details in raw_cache.items()
            }

    # Load curated drug-target annotations.
    target_map = {}

    if target_file.is_file():
        with target_file.open("r", encoding="utf-8") as file:
            target_records = json.load(file)

        if isinstance(target_records, list):
            for item in target_records:
                if not isinstance(item, dict):
                    continue

                drug_name = item.get("drug_name")
                raw_targets = item.get("targets", [])

                if isinstance(raw_targets, str):
                    raw_targets = re.split(r"[;,|]", raw_targets)

                if not drug_name or not isinstance(raw_targets, list):
                    continue

                targets = sorted({
                    str(target).strip().upper()
                    for target in raw_targets
                    if target and str(target).strip()
                })

                if targets:
                    target_map[normalize_name(drug_name)] = targets

        logger.info(
            "Loaded curated target annotations for %s drugs.",
            len(target_map),
        )
    else:
        logger.warning(
            "Drug target annotation file not found: %s",
            target_file,
        )

    # Load available cell-line omics profiles.
    expression_names = load_profile_names(expression_file)
    mutation_names = load_profile_names(mutation_file)
    cnv_names = load_profile_names(cnv_file)

    drug_names = set()
    cell_line_names = set()

    # Read GDSC drug and cell-line names.
    with csv_file.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        required_columns = {"drug_name", "cell_line_name"}

        if not required_columns.issubset(set(reader.fieldnames or [])):
            raise ValueError(
                "GDSC CSV must contain drug_name and cell_line_name columns."
            )

        for row in reader:
            drug_name = (row.get("drug_name") or "").strip()
            cell_name = (row.get("cell_line_name") or "").strip()

            if drug_name:
                drug_names.add(drug_name)

            if cell_name:
                cell_line_names.add(cell_name)

    db = SessionLocal()

    added_drugs = 0
    added_cells = 0
    mapped_target_drugs = 0

    try:
        # Seed drug catalogue.
        for name in sorted(drug_names):
            identifier = "GDSC-" + normalize_name(name)

            drug = (
                db.query(Drug)
                .filter(Drug.drug_name.ilike(name))
                .first()
            )

            if drug is None:
                drug = Drug(
                    drug_name=name,
                    drug_identifier=identifier,
                )
                db.add(drug)
                added_drugs += 1

            details = cache.get(normalize_name(name), {})

            drug.drug_name = name
            drug.drug_identifier = identifier
            drug.pubchem_cid = details.get("pubchem_cid")
            drug.smiles = details.get("smiles")
            drug.canonical_smiles = details.get("canonical_smiles")
            drug.molecular_formula = details.get("molecular_formula")

            weight = details.get("molecular_weight")
            drug.molecular_weight = (
                float(weight) if weight is not None else None
            )

            drug.dataset_source = "GDSC"

            drug.has_chem_features = bool(
                details.get("canonical_smiles") or details.get("smiles")
            )

            # Add target genes when a matching curated annotation exists.
            targets = target_map.get(normalize_name(name))

            if targets:
                drug.targets_json = json.dumps(targets)
                mapped_target_drugs += 1

            # Preserve existing target data if no new annotation is found.
            existing_targets = []

            if drug.targets_json:
                try:
                    parsed_targets = json.loads(drug.targets_json)

                    if isinstance(parsed_targets, list):
                        existing_targets = [
                            str(target).strip()
                            for target in parsed_targets
                            if target and str(target).strip()
                        ]

                except (json.JSONDecodeError, TypeError):
                    logger.warning(
                        "Invalid target data for drug: %s",
                        name,
                    )

            drug.has_dgnet_features = bool(existing_targets)

        # Seed cell-line catalogue.
        for name in sorted(cell_line_names):
            identifier = "GDSC-" + normalize_name(name)

            cell = (
                db.query(CellLine)
                .filter(CellLine.cell_line_name.ilike(name))
                .first()
            )

            if cell is None:
                cell = CellLine(
                    cell_line_name=name,
                    cell_line_identifier=identifier,
                )
                db.add(cell)
                added_cells += 1

            normalized = normalize_name(name)

            cell.cell_line_name = name
            cell.cell_line_identifier = identifier
            cell.dataset_source = "GDSC"
            cell.has_expression = normalized in expression_names
            cell.has_mutation = normalized in mutation_names
            cell.has_cnv = normalized in cnv_names

        db.commit()

        logger.info(
            "Reference catalog seeded: %s new drugs, "
            "%s new cell lines, %s drugs matched with curated "
            "target annotations.",
            added_drugs,
            added_cells,
            mapped_target_drugs,
        )

    except Exception:
        db.rollback()
        logger.exception("Reference catalog seeding failed.")
        raise

    finally:
        db.close()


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

    missing_files = [
        str(path)
        for path in required_files
        if not path.is_file()
    ]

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

        db.query(ModelVersion).update(
            {ModelVersion.is_active: False}
        )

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
    """Initialize database, seed catalog and register model."""

    init_db()
    logger.info("PathDSP database initialized.")

    seed_reference_catalog()
    seed_pathways()
    register_active_model()

    yield

    logger.info("PathDSP application shutting down.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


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


app.include_router(auth.router)
app.include_router(drugs.router)
app.include_router(cell_lines.router)
app.include_router(pathways.router)
app.include_router(datasets.router)
app.include_router(predictions.router)
app.include_router(explanations.router)
app.include_router(model_api.router)
app.include_router(dashboard.router)
