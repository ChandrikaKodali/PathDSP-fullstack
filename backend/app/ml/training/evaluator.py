"""Model evaluation utilities: regression metrics, 10-fold CV, LODO, LOCO, and external validation."""

from typing import Any, Callable, Dict, List, Sequence, Tuple
import numpy as np
from scipy.stats import pearsonr
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute MAE, RMSE, R^2, and Pearson Correlation Coefficient (PCC)."""
    y_t = np.asarray(y_true, dtype=np.float64).ravel()
    y_p = np.asarray(y_pred, dtype=np.float64).ravel()
    if len(y_t) < 2:
        raise ValueError("At least 2 samples are required to compute regression metrics.")

    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(np.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p))
    if np.std(y_t) > 1e-12 and np.std(y_p) > 1e-12:
        pcc = float(pearsonr(y_t, y_p).statistic)
    else:
        pcc = 0.0

    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "pearson_correlation": round(pcc, 4),
        "sample_count": int(len(y_t)),
    }


def run_cross_validation(
    X: np.ndarray,
    y: np.ndarray,
    groups: Sequence[str] | None,
    fit_predict_fn: Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray],
    mode: str = "10fold_cv",
    n_splits: int = 10,
    random_state: int = 42,
) -> Tuple[Dict[str, float], np.ndarray, np.ndarray]:
    """Evaluate model using K-Fold CV, Leave-One-Drug-Out (LODO), or Leave-One-Cell-Line-Out (LOCO)."""
    y_arr = np.asarray(y, dtype=np.float32).ravel()
    n = len(y_arr)
    oof_preds = np.zeros(n, dtype=np.float32)
    evaluated_mask = np.zeros(n, dtype=bool)

    if mode == "10fold_cv":
        effective_splits = min(n_splits, n)
        if effective_splits < 2:
            raise ValueError("Insufficient samples for cross-validation.")
        kf = KFold(n_splits=effective_splits, shuffle=True, random_state=random_state)
        for train_idx, test_idx in kf.split(X):
            oof_preds[test_idx] = fit_predict_fn(X[train_idx], y_arr[train_idx], X[test_idx])
            evaluated_mask[test_idx] = True
    elif mode in {"lodo", "loco"}:
        if groups is None or len(groups) != n:
            raise ValueError(f"Group labels required for {mode.upper()} evaluation.")
        group_arr = np.asarray(groups)
        unique_groups = np.unique(group_arr)
        if len(unique_groups) < 2:
            raise ValueError(f"At least 2 distinct groups required for {mode.upper()} evaluation.")
        for grp in unique_groups:
            test_idx = np.where(group_arr == grp)[0]
            train_idx = np.where(group_arr != grp)[0]
            oof_preds[test_idx] = fit_predict_fn(X[train_idx], y_arr[train_idx], X[test_idx])
            evaluated_mask[test_idx] = True
    else:
        raise ValueError(f"Unsupported evaluation mode: {mode}")

    metrics = compute_regression_metrics(y_arr[evaluated_mask], oof_preds[evaluated_mask])
    return metrics, y_arr[evaluated_mask], oof_preds[evaluated_mask]


def run_repeated_cv(
    X: np.ndarray,
    y: np.ndarray,
    fit_predict_fn: Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray],
    n_splits: int = 10,
    n_repeats: int = 5,
    base_seed: int = 42,
) -> Dict[str, Any]:
    """Run repeated K-fold CV across multiple random splits (e.g., 5x10-fold CV)."""
    split_metrics = []
    for rep in range(n_repeats):
        m, _, _ = run_cross_validation(
            X, y, None, fit_predict_fn, mode="10fold_cv", n_splits=n_splits, random_state=base_seed + rep * 17
        )
        split_metrics.append(m)

    def _agg(key: str) -> float:
        return round(float(np.mean([sm[key] for sm in split_metrics])), 4)

    def _std(key: str) -> float:
        return round(float(np.std([sm[key] for sm in split_metrics])), 4)

    return {
        "mae": _agg("mae"),
        "rmse": _agg("rmse"),
        "r2": _agg("r2"),
        "pearson_correlation": _agg("pearson_correlation"),
        "mae_std": _std("mae"),
        "rmse_std": _std("rmse"),
        "sample_count": int(len(y)),
        "n_repeats": n_repeats,
    }
