from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="researcher")
    institution = Column(String(200), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    predictions = relationship("Prediction", back_populates="user", cascade="all, delete-orphan")
    datasets = relationship("Dataset", back_populates="uploader")
    audit_logs = relationship("AuditLog", back_populates="user")


class Drug(Base):
    __tablename__ = "drugs"

    id = Column(Integer, primary_key=True, index=True)
    drug_name = Column(String(200), nullable=False, index=True)
    drug_identifier = Column(String(120), unique=True, nullable=False, index=True)
    pubchem_cid = Column(String(64), nullable=True)
    smiles = Column(Text, nullable=True)
    canonical_smiles = Column(Text, nullable=True)
    molecular_formula = Column(String(120), nullable=True)
    molecular_weight = Column(Float, nullable=True)
    targets_json = Column(Text, nullable=True)  # JSON list of target gene symbols
    mechanism_of_action = Column(String(255), nullable=True)
    dataset_source = Column(String(64), nullable=False, default="GDSC")
    has_chem_features = Column(Boolean, nullable=False, default=False)
    has_dgnet_features = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    predictions = relationship("Prediction", back_populates="drug")


class CellLine(Base):
    __tablename__ = "cell_lines"

    id = Column(Integer, primary_key=True, index=True)
    cell_line_name = Column(String(150), nullable=False, index=True)
    cell_line_identifier = Column(String(120), unique=True, nullable=False, index=True)
    cancer_type = Column(String(150), nullable=True, index=True)
    tissue_type = Column(String(150), nullable=True, index=True)
    dataset_source = Column(String(64), nullable=False, default="GDSC")
    has_expression = Column(Boolean, nullable=False, default=False)
    has_mutation = Column(Boolean, nullable=False, default=False)
    has_cnv = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    predictions = relationship("Prediction", back_populates="cell_line")


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    dataset_name = Column(String(200), nullable=False)
    dataset_type = Column(String(80), nullable=False, index=True)
    source = Column(String(80), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    file_size_bytes = Column(Integer, nullable=False, default=0)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    detected_identifiers_json = Column(Text, nullable=True)
    missing_value_count = Column(Integer, nullable=True)
    validation_status = Column(String(40), nullable=False, default="pending")
    validation_message = Column(Text, nullable=True)
    processing_status = Column(String(40), nullable=False, default="uploaded")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    uploader = relationship("User", back_populates="datasets")


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    drug_id = Column(Integer, ForeignKey("drugs.id"), nullable=False, index=True)
    cell_line_id = Column(Integer, ForeignKey("cell_lines.id"), nullable=False, index=True)
    predicted_response = Column(Float, nullable=False)
    response_scale = Column(String(64), nullable=False, default="neg_log10_ic50_M")
    predicted_ic50 = Column(Float, nullable=True)
    ic50_unit = Column(String(32), nullable=True)
    uncertainty_estimate = Column(Float, nullable=True)
    uncertainty_method = Column(String(120), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    model_version = Column(String(80), nullable=False)
    preprocessing_version = Column(String(80), nullable=False)
    dataset_source = Column(String(64), nullable=False, default="GDSC")
    feature_categories_json = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="predictions")
    drug = relationship("Drug", back_populates="predictions")
    cell_line = relationship("CellLine", back_populates="predictions")
    explanations = relationship(
        "PredictionExplanation",
        back_populates="prediction",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_predictions_user_created", "user_id", "created_at"),
    )


class PredictionExplanation(Base):
    __tablename__ = "prediction_explanations"

    id = Column(Integer, primary_key=True, index=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id", ondelete="CASCADE"), nullable=False, index=True)
    feature_name = Column(String(255), nullable=False)
    feature_category = Column(String(40), nullable=False, index=True)
    pathway_identifier = Column(String(120), nullable=True)
    shap_value = Column(Float, nullable=False)
    feature_value = Column(Float, nullable=True)
    contribution_direction = Column(String(32), nullable=False)

    prediction = relationship("Prediction", back_populates="explanations")


class Pathway(Base):
    __tablename__ = "pathways"

    id = Column(Integer, primary_key=True, index=True)
    pathway_identifier = Column(String(120), unique=True, nullable=False, index=True)
    pathway_name = Column(String(255), nullable=False, index=True)
    pathway_category = Column(String(100), nullable=False, index=True)
    source_database = Column(String(64), nullable=False, default="KEGG/PID/BioCarta")
    gene_count = Column(Integer, nullable=False, default=0)
    genes_json = Column(Text, nullable=True)
    description = Column(Text, nullable=True)


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    id = Column(Integer, primary_key=True, index=True)
    model_version = Column(String(80), nullable=False, index=True)
    evaluation_type = Column(String(80), nullable=False, index=True)
    dataset_name = Column(String(120), nullable=False, default="GDSC")
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    r2 = Column(Float, nullable=False)
    pearson_correlation = Column(Float, nullable=False)
    sample_count = Column(Integer, nullable=True)
    is_published_reference = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(150), nullable=False)
    version = Column(String(80), unique=True, nullable=False, index=True)
    architecture = Column(String(150), nullable=False, default="PathDSP-FNN")
    checkpoint_path = Column(Text, nullable=False)
    scaler_path = Column(Text, nullable=False)
    metadata_path = Column(Text, nullable=True)
    preprocessing_version = Column(String(80), nullable=False)
    training_dataset = Column(String(120), nullable=False)
    input_dim = Column(Integer, nullable=False)
    pathway_count = Column(Integer, nullable=False, default=196)
    required_modalities_json = Column(Text, nullable=False)
    response_scale = Column(String(64), nullable=False, default="neg_log10_ic50_M")
    is_active = Column(Boolean, nullable=False, default=True)
    status = Column(String(40), nullable=False, default="ready")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String(120), nullable=False, index=True)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="audit_logs")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(Integer, primary_key=True, index=True)
    jti = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
