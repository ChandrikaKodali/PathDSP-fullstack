
import json
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import torch

from app.ml.explainability.shap_explainer import compute_local_shap
from app.ml.models.fnn import PathDSPFNN
from app.ml.preprocessing.pipeline import PathDSPPreprocessor


def invert_response_scale(
    predicted_value: float,
    response_scale: str
) -> Tuple[float | None, str | None]:
    """Convert transformed log(IC50) response to concentration."""
    if response_scale == "neg_log10_ic50_M":
        ic50_um = float((10.0 ** (-predicted_value)) * 1e6)
        return round(ic50_um, 6), "uM"

    if response_scale == "log10_ic50_uM":
        ic50_um = float(10.0 ** predicted_value)
        return round(ic50_um, 6), "uM"

    if response_scale == "ln_ic50_uM":
        ic50_um = float(np.exp(predicted_value))
        return round(ic50_um, 6), "uM"

    return None, None


class PathDSPModelRunner:
    """Loads a trained PathDSP checkpoint, preprocessor, and SHAP background."""

    def __init__(self, version_dir: Path):
        self.version_dir = Path(version_dir).resolve()
        self.metadata_path = self.version_dir / "metadata.json"

        if not self.metadata_path.exists():
            raise FileNotFoundError(
                f"Model metadata not found at {self.metadata_path}"
            )

        self.metadata: Dict[str, Any] = json.loads(
            self.metadata_path.read_text(encoding="utf-8")
        )

        # Resolve artifacts from the model directory first.
        # This supports deployment on Linux even when metadata contains
        # absolute Windows paths from the original training computer.
        def resolve_artifact(metadata_key: str) -> Path:
            stored_path = Path(self.metadata[metadata_key])

            local_path = self.version_dir / stored_path.name

            if local_path.exists():
                return local_path

            if stored_path.exists():
                return stored_path

            raise FileNotFoundError(
                f"Required model artifact '{metadata_key}' was not found. "
                f"Checked: {local_path} and {stored_path}"
            )

        checkpoint_path = resolve_artifact("checkpoint_path")
        scaler_path = resolve_artifact("scaler_path")

        # SHAP background is optional; use a zero vector if unavailable.
        try:
            background_path = resolve_artifact("background_path")
        except FileNotFoundError:
            background_path = None

        ckpt = torch.load(
            checkpoint_path,
            map_location="cpu",
            weights_only=True
        )

        self.model = PathDSPFNN(
            input_dim=ckpt["input_dim"],
            hidden_dims=ckpt["hidden_dims"],
            dropout_rate=ckpt["dropout_rate"],
            use_layer_norm=ckpt.get("use_layer_norm", False),
        )

        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()

        self.preprocessor = PathDSPPreprocessor.load(scaler_path)

        if background_path is not None:
            self.background = np.load(background_path)
        else:
            self.background = np.zeros(
                (1, ckpt["input_dim"]),
                dtype=np.float32
            )

    def predict_and_explain(
        self,
        modality_vectors: Dict[str, np.ndarray],
        requested_modalities: list[str],
        top_k_shap: int = 25,
    ) -> Dict[str, Any]:

        required = set(self.preprocessor.required_modalities)
        provided = set(requested_modalities)

        if not required.issubset(provided):
            missing = sorted(required - provided)
            raise ValueError(
                f"Active model '{self.metadata['version']}' requires "
                f"modalities {sorted(required)}. Missing: {missing}. "
                "Do not pass zero-filled data to a multi-modal model."
            )

        raw_vec = self.preprocessor.assemble_feature_vector(
            modality_vectors
        )
        scaled_vec = self.preprocessor.transform(raw_vec)

        x_t = torch.from_numpy(scaled_vec).float()

        with torch.no_grad():
            point_pred = float(self.model(x_t).squeeze().item())

        _, mc_std = self.model.predict_mc_dropout(
            x_t,
            n_samples=20
        )

        response_scale = self.metadata.get(
            "response_scale",
            "neg_log10_ic50_M"
        )

        ic50_val, ic50_unit = invert_response_scale(
            point_pred,
            response_scale
        )

        shap_info = compute_local_shap(
            self.model,
            self.preprocessor,
            scaled_vec,
            self.background,
            top_k=top_k_shap,
        )

        return {
            "predicted_response": round(point_pred, 6),
            "response_scale": response_scale,
            "predicted_ic50": ic50_val,
            "ic50_unit": ic50_unit,
            "uncertainty_estimate": round(mc_std, 6),
            "uncertainty_method": (
                "Monte Carlo Dropout (N=20 stochastic forward passes)"
            ),
            "model_version": self.metadata["version"],
            "preprocessing_version": (
                self.preprocessor.preprocessing_version
            ),
            "shap": shap_info,
        }
