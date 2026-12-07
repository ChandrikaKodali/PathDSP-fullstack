"""PyTorch training pipeline for PathDSP with zero-leakage preprocessing and early stopping."""

import copy
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split
from app.ml.models.fnn import PathDSPFNN
from app.ml.preprocessing.pipeline import PathDSPPreprocessor
from app.ml.training.evaluator import compute_regression_metrics, run_cross_validation


@dataclass
class TrainingConfig:
    hidden_dims: Tuple[int, ...] = (512, 256, 128)
    dropout_rate: float = 0.30
    learning_rate: float = 3e-4
    weight_decay: float = 5e-3
    batch_size: int = 32
    max_epochs: int = 100
    patience: int = 20
    val_fraction: float = 0.15
    random_seed: int = 42


def _set_seed(seed: int) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)


def fit_fnn_single_split(
    X_train_raw: np.ndarray,
    y_train: np.ndarray,
    X_val_raw: np.ndarray,
    y_val: np.ndarray,
    preprocessor: PathDSPPreprocessor,
    config: TrainingConfig,
) -> Tuple[PathDSPFNN, PathDSPPreprocessor, Dict[str, Any]]:
    """Fit scaler strictly on training split and train PathDSPFNN with early stopping."""
    _set_seed(config.random_seed)
    prep = copy.deepcopy(preprocessor)
    X_tr = prep.fit_transform(X_train_raw)
    X_va = prep.transform(X_val_raw)

    device = torch.device("cpu")
    model = PathDSPFNN(
        input_dim=prep.input_dim,
        hidden_dims=config.hidden_dims,
        dropout_rate=config.dropout_rate,
        use_layer_norm=True,
    ).to(device)
    # Initialize output bias to training target mean for smooth regression convergence
    with torch.no_grad():
        model.network[-1].bias.fill_(float(np.mean(y_train)))

    optimizer = torch.optim.AdamW(
        model.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=4
    )
    criterion = nn.MSELoss()

    X_tr_t = torch.from_numpy(X_tr).float().to(device)
    y_tr_t = torch.from_numpy(y_train.astype(np.float32)).unsqueeze(1).to(device)
    X_va_t = torch.from_numpy(X_va).float().to(device)
    y_va_t = torch.from_numpy(y_val.astype(np.float32)).unsqueeze(1).to(device)
    n_train = X_tr_t.shape[0]
    bs = min(config.batch_size, n_train)

    best_val_loss = float("inf")
    best_state = copy.deepcopy(model.state_dict())
    patience_counter = 0
    train_losses: List[float] = []
    val_losses: List[float] = []

    for epoch in range(config.max_epochs):
        model.train()
        perm = torch.randperm(n_train, device=device)
        batch_losses = []
        for start in range(0, n_train, bs):
            idx = perm[start : start + bs]
            bx, by = X_tr_t[idx], y_tr_t[idx]
            optimizer.zero_grad()
            preds = model(bx)
            loss = criterion(preds, by)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            batch_losses.append(float(loss.item()))

        train_loss = float(np.mean(batch_losses)) if batch_losses else 0.0
        model.eval()
        with torch.no_grad():
            val_preds = model(X_va_t)
            val_loss = float(criterion(val_preds, y_va_t).item())

        scheduler.step(val_loss)
        train_losses.append(round(train_loss, 6))
        val_losses.append(round(val_loss, 6))

        if val_loss < best_val_loss - 1e-5:
            best_val_loss = val_loss
            best_state = copy.deepcopy(model.state_dict())
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= config.patience:
                break

    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        val_pred_np = model(X_va_t).squeeze(1).cpu().numpy()

    val_metrics = compute_regression_metrics(y_val, val_pred_np)
    history = {
        "train_loss_history": train_losses,
        "val_loss_history": val_losses,
        "best_val_loss": round(best_val_loss, 6),
        "epochs_completed": len(train_losses),
        "val_metrics": val_metrics,
        "val_actual": [round(float(v), 4) for v in y_val.tolist()],
        "val_predicted": [round(float(v), 4) for v in val_pred_np.tolist()],
    }
    return model, prep, history


def train_and_save_model(
    X: np.ndarray,
    y: np.ndarray,
    drug_names: Sequence[str],
    cell_line_names: Sequence[str],
    preprocessor: PathDSPPreprocessor,
    output_dir: Path,
    version: str,
    training_dataset: str,
    config: Optional[TrainingConfig] = None,
    run_cv_benchmarks: bool = True,
    run_lodo_loco: bool = True,
) -> Dict[str, Any]:
    """Train final PathDSP model, optionally run 10-fold CV, LODO, LOCO, and persist artifacts."""
    cfg = config or TrainingConfig()
    if len(y) < 10:
        raise ValueError("At least 10 samples are required to train PathDSP.")

    indices = np.arange(len(y))
    train_idx, val_idx = train_test_split(
        indices, test_size=cfg.val_fraction, random_state=cfg.random_seed
    )

    model, fitted_prep, history = fit_fnn_single_split(
        X[train_idx],
        y[train_idx],
        X[val_idx],
        y[val_idx],
        preprocessor,
        cfg,
    )

    # Compute CV benchmarks with lightweight fold epochs so training remains fast & leak-free
    cv_results: Dict[str, Any] = {}
    if run_cv_benchmarks:
        cv_cfg = TrainingConfig(
            hidden_dims=cfg.hidden_dims,
            dropout_rate=cfg.dropout_rate,
            learning_rate=cfg.learning_rate,
            weight_decay=cfg.weight_decay,
            batch_size=cfg.batch_size,
            max_epochs=min(cfg.max_epochs, 75),
            patience=12,
            val_fraction=0.15,
            random_seed=cfg.random_seed,
        )

        def _fold_fit_predict(X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> np.ndarray:
            tr_i, va_i = train_test_split(
                np.arange(len(y_tr)), test_size=0.15, random_state=cfg.random_seed
            )
            fold_model, fold_prep, _ = fit_fnn_single_split(
                X_tr[tr_i], y_tr[tr_i], X_tr[va_i], y_tr[va_i], preprocessor, cv_cfg
            )
            X_te_s = fold_prep.transform(X_te)
            fold_model.eval()
            with torch.no_grad():
                return fold_model(torch.from_numpy(X_te_s).float()).squeeze(1).numpy()

        cv10_metrics, cv10_true, cv10_pred = run_cross_validation(
            X, y, None, _fold_fit_predict, mode="10fold_cv", n_splits=10, random_state=cfg.random_seed
        )
        cv_results["10fold_cv"] = {
            **cv10_metrics,
            "actual": [round(float(v), 4) for v in cv10_true.tolist()],
            "predicted": [round(float(v), 4) for v in cv10_pred.tolist()],
        }

        if run_lodo_loco and len(set(drug_names)) >= 3:
            lodo_metrics, _, _ = run_cross_validation(
                X, y, drug_names, _fold_fit_predict, mode="lodo", random_state=cfg.random_seed
            )
            cv_results["lodo"] = lodo_metrics

        if run_lodo_loco and len(set(cell_line_names)) >= 3:
            loco_metrics, _, _ = run_cross_validation(
                X, y, cell_line_names, _fold_fit_predict, mode="loco", random_state=cfg.random_seed
            )
            cv_results["loco"] = loco_metrics

    version_dir = output_dir / version
    version_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = version_dir / "pathdsp_fnn.pt"
    scaler_path = version_dir / "preprocessor.joblib"
    background_path = version_dir / "shap_background.npy"
    metadata_path = version_dir / "metadata.json"

    torch.save(
        {
            "state_dict": model.state_dict(),
            "input_dim": fitted_prep.input_dim,
            "hidden_dims": list(cfg.hidden_dims),
            "dropout_rate": cfg.dropout_rate,
            "use_layer_norm": True,
        },
        checkpoint_path,
    )
    fitted_prep.save(scaler_path)

    # Save scaled background vectors for SHAP explanations (up to 100 representative samples)
    X_train_scaled = fitted_prep.transform(X[train_idx])
    bg_count = min(100, len(X_train_scaled))
    np.save(background_path, X_train_scaled[:bg_count].astype(np.float32))

    metadata = {
        "model_name": "PathDSP-FNN",
        "version": version,
        "architecture": f"FNN({fitted_prep.input_dim} -> {' -> '.join(map(str, cfg.hidden_dims))} -> 1)",
        "hyperparameters": {
            "hidden_dims": list(cfg.hidden_dims),
            "dropout_rate": cfg.dropout_rate,
            "learning_rate": cfg.learning_rate,
            "weight_decay": cfg.weight_decay,
            "batch_size": cfg.batch_size,
            "max_epochs": cfg.max_epochs,
            "patience": cfg.patience,
        },
        "training_dataset": training_dataset,
        "preprocessing_version": fitted_prep.preprocessing_version,
        "required_modalities": fitted_prep.required_modalities,
        "pathway_count": len(fitted_prep.pathway_ids),
        "input_dim": fitted_prep.input_dim,
        "response_scale": fitted_prep.response_scale,
        "sample_count": int(len(y)),
        "train_count": int(len(train_idx)),
        "val_count": int(len(val_idx)),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "history": history,
        "cv_results": cv_results,
        "checkpoint_path": str(checkpoint_path),
        "scaler_path": str(scaler_path),
        "background_path": str(background_path),
        "metadata_path": str(metadata_path),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
