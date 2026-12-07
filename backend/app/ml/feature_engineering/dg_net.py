"""Drug-Gene Network (DG-Net) pathway enrichment feature extraction."""

from typing import Dict, List, Sequence
import numpy as np
from scipy.stats import hypergeom
from app.ml.feature_engineering.network import PPINetwork


def compute_dg_net_features(
    target_genes: Sequence[str],
    ppi: PPINetwork,
    pathways: Dict[str, List[str]],
    pathway_order: Sequence[str],
    restart_prob: float = 0.5,
) -> np.ndarray:
    """Compute NetPEA-style pathway enrichment scores from drug targets expanded on the PPI network."""
    cleaned_targets = {g.strip().upper() for g in target_genes if g and g.strip()}
    if not cleaned_targets:
        raise ValueError("Drug targets are required to compute DG-Net features.")

    # Expand seed targets with 1-hop PPI neighbors + RWR stationary diffusion
    seed_weights: Dict[str, float] = {g: 1.0 for g in cleaned_targets}
    for g in cleaned_targets:
        for nb in ppi.neighbors(g):
            seed_weights.setdefault(nb, 0.35)

    rwr_scores = ppi.random_walk_with_restart(seed_weights, restart_prob=restart_prob)
    universe_size = max(len(ppi.genes), 1)
    expanded_set = {g for g, w in seed_weights.items() if g in ppi.gene_to_idx}

    out = np.zeros(len(pathway_order), dtype=np.float32)
    for idx, pid in enumerate(pathway_order):
        p_genes = {g.strip().upper() for g in pathways.get(pid, []) if g and g.strip()}
        if not p_genes:
            continue
        overlap = len(p_genes & expanded_set)
        # Hypergeometric -log10(p) stabilized + RWR mass inside pathway
        pval = float(hypergeom.sf(max(overlap - 1, 0), universe_size, len(p_genes), max(len(expanded_set), 1)))
        pval = max(pval, 1e-12)
        neg_log_p = -np.log10(pval) if overlap > 0 else 0.0

        p_idxs = [ppi.gene_to_idx[g] for g in p_genes if g in ppi.gene_to_idx]
        rwr_mass = float(rwr_scores[p_idxs].sum()) if (p_idxs and len(rwr_scores) > 0) else 0.0
        out[idx] = float(0.6 * neg_log_p + 0.4 * (rwr_mass * 100.0))

    return out
