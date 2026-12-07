"""Somatic Mutation Network (MUT-Net) pathway enrichment via RWR and permutation testing."""

from typing import Dict, List, Optional, Sequence
import numpy as np
from app.ml.feature_engineering.network import PPINetwork, score_pathways_from_gene_vector


def compute_mut_net_features(
    mutated_genes: Sequence[str],
    ppi: PPINetwork,
    pathways: Dict[str, List[str]],
    pathway_order: Sequence[str],
    expression_weights: Optional[Dict[str, float]] = None,
    n_permutations: int = 200,
    restart_prob: float = 0.5,
    random_seed: int = 42,
) -> np.ndarray:
    """Compute permutation-normalized RWR pathway enrichment scores from somatic mutations."""
    cleaned_muts = sorted({g.strip().upper() for g in mutated_genes if g and g.strip()})
    if not cleaned_muts:
        return np.zeros(len(pathway_order), dtype=np.float32)

    seed_weights: Dict[str, float] = {}
    for g in cleaned_muts:
        if expression_weights and g in expression_weights and expression_weights[g] > 0:
            seed_weights[g] = float(expression_weights[g])
        else:
            seed_weights[g] = 1.0

    rwr_obs = ppi.random_walk_with_restart(seed_weights, restart_prob=restart_prob)
    obs_scores = score_pathways_from_gene_vector(ppi, rwr_obs, pathways, pathway_order)

    if n_permutations <= 0 or len(ppi.genes) < len(cleaned_muts):
        return obs_scores

    rng = np.random.default_rng(random_seed)
    n_seeds = min(len([g for g in cleaned_muts if g in ppi.gene_to_idx]), len(ppi.genes))
    if n_seeds == 0:
        return np.zeros(len(pathway_order), dtype=np.float32)

    perm_matrix = np.zeros((n_permutations, len(pathway_order)), dtype=np.float32)
    seed_vals = list(seed_weights.values())[:n_seeds]
    for i in range(n_permutations):
        sampled_idxs = rng.choice(len(ppi.genes), size=n_seeds, replace=False)
        perm_seed = {ppi.genes[idx]: seed_vals[j] for j, idx in enumerate(sampled_idxs)}
        rwr_perm = ppi.random_walk_with_restart(perm_seed, restart_prob=restart_prob, max_iter=40)
        perm_matrix[i] = score_pathways_from_gene_vector(ppi, rwr_perm, pathways, pathway_order)

    mean_perm = perm_matrix.mean(axis=0)
    std_perm = perm_matrix.std(axis=0) + 1e-6
    z_scores = (obs_scores - mean_perm) / std_perm
    return z_scores.astype(np.float32)
