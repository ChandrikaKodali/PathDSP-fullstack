"""SHAP Explainable AI module for PathDSP local and global feature attributions."""

from pathlib import Path
from typing import Any, Dict, List, Optional
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import shap
import torch
from app.ml.models.fnn import PathDSPFNN
from app.ml.preprocessing.pipeline import PathDSPPreprocessor


def compute_local_shap(
    model: PathDSPFNN,
    preprocessor: PathDSPPreprocessor,
    scaled_vector: np.ndarray,
    background: np.ndarray,
    top_k: int = 25,
) -> Dict[str, Any]:
    """Compute local SHAP feature attributions for a single scaled input vector."""
    model.eval()
    x_in = scaled_vector.reshape(1, -1).astype(np.float32)
    bg_t = torch.from_numpy(background.astype(np.float32))
    x_t = torch.from_numpy(x_in)

    try:
        explainer = shap.GradientExplainer(model, bg_t)
        shap_vals = explainer.shap_values(x_t)
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[0]
        shap_arr = np.asarray(shap_vals, dtype=np.float64).reshape(-1)
    except Exception:
        # Fallback to DeepExplainer if GradientExplainer fails on an edge tensor shape
        explainer = shap.DeepExplainer(model, bg_t)
        shap_vals = explainer.shap_values(x_t)
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[0]
        shap_arr = np.asarray(shap_vals, dtype=np.float64).reshape(-1)

    with torch.no_grad():
        base_value = float(model(bg_t).mean().item())
        pred_value = float(model(x_t).squeeze().item())

    # Aggregate category contributions
    category_totals: Dict[str, float] = {}
    items: List[Dict[str, Any]] = []
    for idx, val in enumerate(shap_arr):
        cat = preprocessor.feature_categories[idx]
        fname = preprocessor.feature_names[idx]
        pid = preprocessor.feature_pathway_ids[idx]
        category_totals[cat] = category_totals.get(cat, 0.0) + abs(float(val))
        items.append(
            {
                "feature_name": fname,
                "feature_category": cat,
                "pathway_identifier": pid,
                "shap_value": round(float(val), 6),
                "feature_value": round(float(x_in[0, idx]), 6),
                "contribution_direction": "positive" if val >= 0 else "negative",
            }
        )

    items_sorted = sorted(items, key=lambda d: abs(d["shap_value"]), reverse=True)
    return {
        "base_value": round(base_value, 6),
        "predicted_value": round(pred_value, 6),
        "top_features": items_sorted[:top_k],
        "category_importance": {k: round(v, 6) for k, v in category_totals.items()},
        "all_shap_values": shap_arr,
    }


def compute_global_shap(
    model: PathDSPFNN,
    preprocessor: PathDSPPreprocessor,
    background: np.ndarray,
    eval_samples: Optional[np.ndarray] = None,
    top_k: int = 20,
) -> Dict[str, Any]:
    """Compute global SHAP summary statistics across evaluated samples."""
    model.eval()
    samples = eval_samples if eval_samples is not None else background[: min(40, len(background))]
    bg_t = torch.from_numpy(background.astype(np.float32))
    samples_t = torch.from_numpy(samples.astype(np.float32))

    explainer = shap.GradientExplainer(model, bg_t)
    shap_vals = explainer.shap_values(samples_t)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[0]
    shap_mat = np.asarray(shap_vals, dtype=np.float64)
    if shap_mat.ndim == 3:
        shap_mat = shap_mat[:, :, 0]

    mean_abs = np.mean(np.abs(shap_mat), axis=0)
    mean_signed = np.mean(shap_mat, axis=0)

    ranked = []
    category_totals: Dict[str, float] = {}
    pathway_totals: Dict[str, Dict[str, Any]] = {}
    chem_bits = []

    for idx, m_abs in enumerate(mean_abs):
        cat = preprocessor.feature_categories[idx]
        fname = preprocessor.feature_names[idx]
        pid = preprocessor.feature_pathway_ids[idx]
        category_totals[cat] = category_totals.get(cat, 0.0) + float(m_abs)

        entry = {
            "feature_name": fname,
            "feature_category": cat,
            "pathway_identifier": pid,
            "mean_abs_shap": round(float(m_abs), 6),
            "mean_shap": round(float(mean_signed[idx]), 6),
        }
        ranked.append(entry)
        if cat == "CHEM":
            chem_bits.append(entry)
        elif pid:
            pw = pathway_totals.setdefault(
                pid,
                {
                    "pathway_identifier": pid,
                    "pathway_name": preprocessor.pathway_names.get(pid, pid),
                    "total_importance": 0.0,
                },
            )
            pw["total_importance"] += float(m_abs)

    ranked.sort(key=lambda d: d["mean_abs_shap"], reverse=True)
    chem_bits.sort(key=lambda d: d["mean_abs_shap"], reverse=True)
    top_pathways = sorted(pathway_totals.values(), key=lambda d: d["total_importance"], reverse=True)
    for p in top_pathways:
        p["total_importance"] = round(p["total_importance"], 6)

    return {
        "evaluated_sample_count": int(samples.shape[0]),
        "top_features": ranked[:top_k],
        "top_pathways": top_pathways[:top_k],
        "top_chemical_features": chem_bits[:15],
        "category_contribution": {k: round(v, 6) for k, v in category_totals.items()},
    }


def save_global_summary_plot(
    model: PathDSPFNN,
    preprocessor: PathDSPPreprocessor,
    background: np.ndarray,
    output_path: Path,
    top_k: int = 12,
) -> Path:
    """Render a global SHAP summary beeswarm-style plot using Matplotlib."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    model.eval()
    samples = background[: min(40, len(background))]
    bg_t = torch.from_numpy(background.astype(np.float32))
    samples_t = torch.from_numpy(samples.astype(np.float32))

    explainer = shap.GradientExplainer(model, bg_t)
    shap_vals = explainer.shap_values(samples_t)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[0]
    shap_mat = np.asarray(shap_vals, dtype=np.float64)
    if shap_mat.ndim == 3:
        shap_mat = shap_mat[:, :, 0]

    mean_abs = np.mean(np.abs(shap_mat), axis=0)
    top_idxs = np.argsort(mean_abs)[-top_k:]

    fig, ax = plt.subplots(figsize=(9, 5.4), dpi=150)
    rng = np.random.default_rng(42)
    for row_pos, feat_idx in enumerate(top_idxs):
        vals = shap_mat[:, feat_idx]
        fvals = samples[:, feat_idx]
        jitter = rng.uniform(-0.22, 0.22, size=len(vals))
        sc = ax.scatter(
            vals,
            np.full_like(vals, row_pos, dtype=np.float64) + jitter,
            c=fvals,
            cmap="coolwarm",
            s=18,
            alpha=0.8,
            vmin=-2.0,
            vmax=2.0,
        )

    ax.axvline(0.0, color="#334155", linewidth=1.0, linestyle="--")
    ax.set_yticks(range(len(top_idxs)))
    ax.set_yticklabels([preprocessor.feature_names[i][:42] for i in top_idxs], fontsize=8)
    ax.set_xlabel("SHAP Value (Impact on Predicted -log10(IC50))", fontsize=10)
    ax.set_title("Global SHAP Summary Plot (Top Features Across Background Cohort)", fontsize=11)
    ax.grid(axis="x", alpha=0.25)
    cbar = fig.colorbar(sc, ax=ax)
    cbar.set_label("Standardized Feature Value", fontsize=8)
    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)
    return output_path


def save_local_waterfall_plot(
    top_features: List[Dict[str, Any]],
    base_value: float,
    predicted_value: float,
    output_path: Path,
    title: str = "Local SHAP Feature Contributions",
) -> Path:
    """Render a clean Matplotlib horizontal SHAP bar/waterfall summary chart."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    top = list(reversed(top_features[:12]))
    labels = [f"{d['feature_name'][:38]} ({d['feature_category']})" for d in top]
    values = [d["shap_value"] for d in top]
    colors = ["#0d9488" if v >= 0 else "#dc2626" for v in values]

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=150)
    ax.barh(labels, values, color=colors, edgecolor="none", height=0.65)
    ax.axvline(0.0, color="#334155", linewidth=1.0, linestyle="--")
    ax.set_xlabel("SHAP Value (Impact on Predicted -log10(IC50))", fontsize=10)
    ax.set_title(f"{title}\nBase: {base_value:.4f} -> Prediction: {predicted_value:.4f}", fontsize=11)
    ax.tick_params(axis="y", labelsize=8)
    ax.grid(axis="x", alpha=0.25)
    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)
    return output_path
