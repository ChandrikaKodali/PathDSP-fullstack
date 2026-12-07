"""Copy Number Variation Network (CNV-Net) feature extraction from GISTIC scores."""

from typing import Dict, List, Sequence
import numpy as np
from app.ml.feature_engineering.network import PPINetwork, score_pathways_from_gene_vector

VALID_GISTIC_SCORES = {-2, -1, 0, 1, 2}


def compute_cnv_net_features(
    cnv_scores: Dict[str, int | float],
    ppi: PPINetwork,
    pathways: Dict[str, List[str]],
    pathway_order: Sequence[str],
    restart_prob: float = 0.5,
) -> np.ndarray:
    """Compute network pathway enrichment from GISTIC CNV scores, excluding diploid (0) genes."""
    if not cnv_scores:
        raise ValueError("CNV profile is empty.")

    altered_weights: Dict[str, float] = {}
    for gene, raw_val in cnv_scores.items():
        if raw_val is None:
            continue
        val = int(round(float(raw_val)))
        if val not in VALID_GISTIC_SCORES:
            raise ValueError(
                f"Invalid GISTIC CNV score {raw_val} for gene {gene}. Expected one of -2, -1, 0, +1, +2."
            )
        # Strictly exclude diploid (0) genes as described in Tang & Gottlieb (2021)
        if val != 0:
            altered_weights[gene.strip().upper()] = float(abs(val))

    if not altered_weights:
        return np.zeros(len(pathway_order), dtype=np.float32)

    rwr_scores = ppi.random_walk_with_restart(altered_weights, restart_prob=restart_prob)
    return score_pathways_from_gene_vector(ppi, rwr_scores, pathways, pathway_order)
