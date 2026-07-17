"""Emergent clustering over item embedding vectors.

Pure numpy/scipy in, list out. This module never touches the database, the
OpenAI API, or tags — deliberately. The cluster toggle in the UI exists to
show where the user's own tags disagree with the geometry (a headlamp tagged
`camping` sitting inside the electronics cluster; `box of assorted screws`
landing in the Christmas cluster because its vector matched `box of
ornaments` at 0.908 on the words "box of assorted"). If clusters were
derived from tags, that comparison would show the user their own labels
twice and reveal nothing. Clusters must come from the vectors alone.
"""

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage


def cluster_items(vectors: np.ndarray, k: int = 4) -> list[int]:
    """(N, 1536) -> list of N cluster labels (1-indexed).

    Ward hierarchical clustering, cut into k clusters. Deterministic (ward
    linkage has no randomness). Returns [] for an empty input. If N < k,
    fcluster can't produce k clusters from fewer than k points, so every
    item gets its own distinct label instead.
    """
    n = len(vectors)
    if n == 0:
        return []
    if n < k:
        return list(range(1, n + 1))

    z = linkage(vectors, method="ward")
    labels = fcluster(z, k, criterion="maxclust")
    return [int(label) for label in labels]
