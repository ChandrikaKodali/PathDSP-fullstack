from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database_connected: bool
    active_model_version: Optional[str] = None
    model_ready: bool
    timestamp: datetime


class DrugOut(BaseModel):
    id: int
    drug_name: str
    drug_identifier: str
    pubchem_cid: Optional[str] = None
    smiles: Optional[str] = None
    canonical_smiles: Optional[str] = None
    molecular_formula: Optional[str] = None
    molecular_weight: Optional[float] = None
    targets: List[str] = []
    mechanism_of_action: Optional[str] = None
    dataset_source: str
    has_chem_features: bool
    has_dgnet_features: bool


class CellLineOut(BaseModel):
    id: int
    cell_line_name: str
    cell_line_identifier: str
    cancer_type: Optional[str] = None
    tissue_type: Optional[str] = None
    dataset_source: str
    has_expression: bool
    has_mutation: bool
    has_cnv: bool


class PathwayOut(BaseModel):
    id: int
    pathway_identifier: str
    pathway_name: str
    pathway_category: str
    source_database: str
    gene_count: int
    genes: List[str] = []
    description: Optional[str] = None


class PredictionRequest(BaseModel):
    drug_id: int
    cell_line_id: int
    dataset_source: str = "GDSC"
    modalities: List[str] = ["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"]


class ExplanationItemOut(BaseModel):
    feature_name: str
    feature_category: str
    pathway_identifier: Optional[str] = None
    shap_value: float
    feature_value: Optional[float] = None
    contribution_direction: str


class PredictionOut(BaseModel):
    id: int
    user_id: int
    drug_id: int
    drug_name: str
    drug_identifier: str
    cell_line_id: int
    cell_line_name: str
    cell_line_identifier: str
    cancer_type: Optional[str] = None
    predicted_response: float
    response_scale: str
    predicted_ic50: Optional[float] = None
    ic50_unit: Optional[str] = None
    uncertainty_estimate: Optional[float] = None
    uncertainty_method: Optional[str] = None
    is_demo: bool
    model_version: str
    preprocessing_version: str
    dataset_source: str
    feature_categories: List[str] = []
    notes: Optional[str] = None
    created_at: datetime
    explanations: List[ExplanationItemOut] = []


class DatasetOut(BaseModel):
    id: int
    dataset_name: str
    dataset_type: str
    source: str
    filename: str
    file_size_bytes: int
    row_count: Optional[int] = None
    column_count: Optional[int] = None
    detected_identifiers: List[str] = []
    missing_value_count: Optional[int] = None
    validation_status: str
    validation_message: Optional[str] = None
    processing_status: str
    uploaded_at: datetime


class ModelMetricOut(BaseModel):
    id: int
    model_version: str
    evaluation_type: str
    dataset_name: str
    mae: float
    rmse: float
    r2: float
    pearson_correlation: float
    sample_count: Optional[int] = None
    is_published_reference: bool
    notes: Optional[str] = None
    evaluated_at: datetime


class ModelVersionOut(BaseModel):
    id: int
    model_name: str
    version: str
    architecture: str
    preprocessing_version: str
    training_dataset: str
    input_dim: int
    pathway_count: int
    required_modalities: List[str]
    response_scale: str
    is_active: bool
    status: str
    created_at: datetime


class DashboardSummaryOut(BaseModel):
    total_predictions: int
    available_drugs: int
    available_cell_lines: int
    available_pathways: int
    model_status: str
    active_model_version: Optional[str] = None
    last_prediction_date: Optional[datetime] = None
    last_prediction_summary: Optional[str] = None
    saved_reports: int
    model_overview: Dict[str, Any]
