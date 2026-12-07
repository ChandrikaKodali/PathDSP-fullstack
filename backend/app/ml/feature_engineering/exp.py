"""Gene Expression (EXP) pathway enrichment using single-sample GSEA (ssGSEA)."""

from typing import Dict, List, Optional, Sequence
import numpy as np
import pandas as pd


def preprocess_expression_profile(
    expression: Dict[str, float],
    training_medians: Optional[Dict[str, float]] = None,
    apply_log2_if_raw: bool = True,
) -> pd.Series:
    """Validate gene expression identifiers, impute missing values, and apply log2(x+1) when unlogged."""
    if not expression:
        raise ValueError("Gene expression profile is empty.")

    cleaned = {str(k).strip().upper(): float(v) for k, v in expression.items() if v is not None and np.isfinite(v)}
    if not cleaned:
        raise ValueError("Gene expression profile contains no finite numeric values.")

    if training_medians:
        for gene, median_val in training_medians.items():
            g = gene.upper()
            if g not in cleaned:
                cleaned[g] = float(median_val)

    series = pd.Series(cleaned, dtype=np.float64)
    if apply_log2_if_raw and series.max() > 30.0 and series.min() >= 0.0:
        series = np.log2(series + 1.0)
    return series


def compute_exp_ssgsea_features(
    expression: Dict[str, float],
    pathways: Dict[str, List[str]],
    pathway_order: Sequence[str],
    training_medians: Optional[Dict[str, float]] = None,
) -> np.ndarray:
    """Compute ssGSEA pathway enrichment scores over the curated cancer pathways using GSEApy."""
    series = preprocess_expression_profile(expression, training_medians=training_medians)
    df = pd.DataFrame({"sample": series})
    gene_sets = {pid: [g.upper() for g in pathways.get(pid, [])] for pid in pathway_order if pathways.get(pid)}

    # Use GSEApy ssGSEA when sufficient overlapping genes exist
    scores_map: Dict[str, float] = {}
    try:
        import gseapy as gp

        res = gp.ssgsea(
            data=df,
            gene_sets=gene_sets,
            outdir=None,
            sample_norm_method="rank",
            min_size=3,
            max_size=2000,
            threads=1,
            verbose=False,
        )
        res_df = res.res2d
        if res_df is not None and not res_df.empty:
            for _, row in res_df.iterrows():
                term = str(row.get("Term", ""))
                val = row.get("NES", row.get("ES", 0.0))
                if np.isfinite(float(val)):
                    scores_map[term] = float(val)
    except Exception:
        scores_map = {}

    # Fallback rank-based weighted enrichment for pathways below GSEApy min_size
    if len(scores_map) < len(pathway_order):
        ranks = series.rank(ascending=True)
        z_ranks = (ranks - ranks.mean()) / (ranks.std(ddof=0) + 1e-8)
        for pid in pathway_order:
            if pid in scores_map:
                continue
            p_genes = [g.upper() for g in pathways.get(pid, []) if g.upper() in z_ranks.index]
            scores_map[pid] = float(z_ranks.loc[p_genes].mean()) if p_genes else 0.0

    return np.asarray([scores_map.get(pid, 0.0) for pid in pathway_order], dtype=np.float32)
