"""Protein-Protein Interaction (PPI) graph utilities and Random Walk with Restart (RWR)."""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import numpy as np


class PPINetwork:
    """Undirected weighted/unweighted PPI network supporting Random Walk with Restart."""

    def __init__(self, genes: Sequence[str], edges: Sequence[Tuple[str, str, float]]):
        unique_genes = sorted({g.strip().upper() for g in genes if g and g.strip()})
        for u, v, _ in edges:
            if u and u.strip():
                unique_genes.append(u.strip().upper())
            if v and v.strip():
                unique_genes.append(v.strip().upper())
        self.genes: List[str] = sorted(set(unique_genes))
        self.gene_to_idx: Dict[str, int] = {g: i for i, g in enumerate(self.genes)}
        n = len(self.genes)
        adj = np.zeros((n, n), dtype=np.float64)
        for u, v, w in edges:
            ui = self.gene_to_idx.get(u.strip().upper())
            vi = self.gene_to_idx.get(v.strip().upper())
            if ui is not None and vi is not None and ui != vi and w > 0:
                adj[ui, vi] = max(adj[ui, vi], float(w))
                adj[vi, ui] = max(adj[vi, ui], float(w))

        # Column-stochastic transition matrix W (self-loop for isolated nodes)
        col_sums = adj.sum(axis=0)
        isolated = col_sums == 0
        if np.any(isolated):
            adj[isolated, isolated] = 1.0
            col_sums = adj.sum(axis=0)
        self.transition_matrix: np.ndarray = adj / col_sums[np.newaxis, :]

    def neighbors(self, gene: str) -> List[str]:
        idx = self.gene_to_idx.get(gene.strip().upper())
        if idx is None:
            return []
        col = self.transition_matrix[:, idx]
        return [self.genes[i] for i in np.where(col > 0)[0] if i != idx]

    def random_walk_with_restart(
        self,
        seed_weights: Dict[str, float],
        restart_prob: float = 0.5,
        tol: float = 1e-6,
        max_iter: int = 100,
    ) -> np.ndarray:
        """Compute stationary RWR probabilities over network genes."""
        n = len(self.genes)
        if n == 0:
            return np.zeros(0, dtype=np.float64)

        p0 = np.zeros(n, dtype=np.float64)
        for gene, weight in seed_weights.items():
            idx = self.gene_to_idx.get(gene.strip().upper())
            if idx is not None and weight > 0:
                p0[idx] += float(weight)

        total = p0.sum()
        if total <= 0:
            return np.zeros(n, dtype=np.float64)
        p0 /= total

        p = p0.copy()
        for _ in range(max_iter):
            p_next = (1.0 - restart_prob) * (self.transition_matrix @ p) + restart_prob * p0
            if np.linalg.norm(p_next - p, ord=1) < tol:
                p = p_next
                break
            p = p_next
        return p


def build_pathway_ppi_network(
    pathways: Dict[str, List[str]],
    explicit_edges: Optional[Sequence[Tuple[str, str, float]]] = None,
) -> PPINetwork:
    """Construct a PPI network from explicit STRING edges and pathway co-membership backbone."""
    all_genes: List[str] = []
    edges: List[Tuple[str, str, float]] = list(explicit_edges) if explicit_edges else []

    for gene_list in pathways.values():
        cleaned = [g.strip().upper() for g in gene_list if g and g.strip()]
        all_genes.extend(cleaned)
        # Connect sequential hub interactions if no explicit STRING edges cover them
        if not explicit_edges and len(cleaned) > 1:
            hub = cleaned[0]
            for idx, g in enumerate(cleaned[1:], start=1):
                edges.append((hub, g, 0.7))
                if idx + 1 < len(cleaned):
                    edges.append((g, cleaned[idx + 1], 0.5))

    return PPINetwork(all_genes, edges)


def score_pathways_from_gene_vector(
    ppi: PPINetwork,
    gene_scores: np.ndarray,
    pathways: Dict[str, List[str]],
    pathway_order: Iterable[str],
) -> np.ndarray:
    """Aggregate normalized gene-level RWR scores into pathway-level enrichment scores."""
    scores = []
    for pid in pathway_order:
        genes = pathways.get(pid, [])
        idxs = [ppi.gene_to_idx[g.upper()] for g in genes if g.upper() in ppi.gene_to_idx]
        if not idxs or len(gene_scores) == 0:
            scores.append(0.0)
        else:
            # Scaled mean * sqrt(pathway coverage) analogous to NetPEA scoring
            vals = gene_scores[idxs]
            scores.append(float(np.sum(vals) * np.sqrt(len(idxs))))
    return np.asarray(scores, dtype=np.float32)
