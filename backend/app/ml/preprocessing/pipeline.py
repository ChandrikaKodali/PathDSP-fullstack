"""Preprocessing and deterministic feature integration pipeline for PathDSP."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence
import joblib
import numpy as np
from sklearn.preprocessing import StandardScaler

CANONICAL_MODALITY_ORDER = ["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"]
CHEM_FP_BITS = 256


@dataclass
class PathDSPPreprocessor:
    """Maintains deterministic feature schema, modality requirements, and z-score normalization."""

    pathway_ids: List[str]
    pathway_names: Dict[str, str]
    required_modalities: List[str] = field(default_factory=lambda: list(CANONICAL_MODALITY_ORDER))
    fp_bits: int = CHEM_FP_BITS
    response_scale: str = "neg_log10_ic50_M"
    preprocessing_version: str = "pathdsp-prep-v1.0"
    scaler: StandardScaler = field(default_factory=StandardScaler)
    is_fitted: bool = False
    feature_names: List[str] = field(default_factory=list)
    feature_categories: List[str] = field(default_factory=list)
    feature_pathway_ids: List[str | None] = field(default_factory=list)

    def __post_init__(self):
        if not self.feature_names:
            self.build_schema()

    def build_schema(self) -> None:
        names: List[str] = []
        cats: List[str] = []
        pids: List[str | None] = []
        for mod in self.required_modalities:
            if mod == "CHEM":
                for b in range(self.fp_bits):
                    names.append(f"CHEM_MorganBit_{b}")
                    cats.append("CHEM")
                    pids.append(None)
            elif mod in {"DG-Net", "EXP", "MUT-Net", "CNV-Net"}:
                for pid in self.pathway_ids:
                    pname = self.pathway_names.get(pid, pid)
                    names.append(f"{mod}::{pname}")
                    cats.append(mod)
                    pids.append(pid)
            else:
                raise ValueError(f"Unsupported modality in schema: {mod}")
        self.feature_names = names
        self.feature_categories = cats
        self.feature_pathway_ids = pids

    @property
    def input_dim(self) -> int:
        return len(self.feature_names)

    def assemble_feature_vector(self, modality_vectors: Dict[str, np.ndarray]) -> np.ndarray:
        """Validate and concatenate requested modality vectors in exact training order."""
        parts: List[np.ndarray] = []
        n_pathways = len(self.pathway_ids)
        for mod in self.required_modalities:
            if mod not in modality_vectors or modality_vectors[mod] is None:
                raise ValueError(
                    f"Required modality '{mod}' is missing. Cannot assemble compatible input without fabricating data."
                )
            vec = np.asarray(modality_vectors[mod], dtype=np.float32).ravel()
            expected_len = self.fp_bits if mod == "CHEM" else n_pathways
            if vec.shape[0] != expected_len:
                raise ValueError(
                    f"Modality '{mod}' dimension mismatch: expected {expected_len}, got {vec.shape[0]}."
                )
            if not np.all(np.isfinite(vec)):
                raise ValueError(f"Modality '{mod}' contains NaN or infinite values.")
            parts.append(vec)

        combined = np.concatenate(parts, axis=0)
        if combined.shape[0] != self.input_dim:
            raise ValueError(f"Combined feature dimension {combined.shape[0]} != expected {self.input_dim}.")
        return combined

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        if X.shape[1] != self.input_dim:
            raise ValueError(f"Expected {self.input_dim} features, got {X.shape[1]}.")
        scaled = self.scaler.fit_transform(X)
        self.is_fitted = True
        return scaled.astype(np.float32)

    def transform(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("PathDSPPreprocessor must be fitted before calling transform().")
        if X.ndim == 1:
            X = X.reshape(1, -1)
        if X.shape[1] != self.input_dim:
            raise ValueError(f"Expected {self.input_dim} features, got {X.shape[1]}.")
        return self.scaler.transform(X).astype(np.float32)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> "PathDSPPreprocessor":
        obj = joblib.load(path)
        if not isinstance(obj, PathDSPPreprocessor):
            raise TypeError(f"Loaded object at {path} is not a PathDSPPreprocessor.")
        return obj
