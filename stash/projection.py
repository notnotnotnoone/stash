"""Projects OpenAI embeddings down to 3D positions for the projector UI.

Pure numpy in, numpy out. This module never touches the database, the
OpenAI API, or config — it receives raw embedding arrays and returns raw
coordinate arrays. Callers (web_app.py) own fetching vectors and reacting
to writes via invalidate().

PCA is used below UMAP_THRESHOLD items, UMAP at or above it. See
.superpowers/sdd/v2-task-2-brief.md for the rationale: UMAP's neighbourhood
graph is meaningless noise on small N, so PCA (whose axes are honest
directions of variance at any N) is used until there's enough data for
UMAP's cluster separation to be worth having.

random_state=0 is fixed on both PCA and UMAP so the projector layout is
stable across reloads for the same input.
"""

import numpy as np
from sklearn.decomposition import PCA

UMAP_THRESHOLD = 100

# Module-level cache: the fitted transform + the positions it produced for
# the last project_items() call. Single-user local tool — no concurrency
# concerns, so a module global is the simplest correct thing here.
_cache: dict | None = None


def project_items(vectors: np.ndarray) -> tuple[np.ndarray, dict]:
    """(N, 1536) float array -> (positions (N, 3) float array, meta dict).

    Fits a new transform (PCA below UMAP_THRESHOLD, UMAP at/above it) and
    caches both the fitted object and the resulting positions at module
    level, for use by a later project_query() call.
    """
    global _cache

    n_items = vectors.shape[0]

    if n_items < UMAP_THRESHOLD:
        model = PCA(n_components=3, random_state=0)
        positions = model.fit_transform(vectors)
        meta = {
            "method": "pca",
            "n_items": n_items,
            "explained_variance": [float(v) for v in model.explained_variance_ratio_],
        }
    else:
        # Imported lazily: umap-learn's import cost (~2s) shouldn't be paid
        # by PCA-path callers or by the test suite when it isn't exercising
        # the UMAP branch.
        import umap

        model = umap.UMAP(n_components=3, random_state=0)
        positions = model.fit_transform(vectors)
        meta = {
            "method": "umap",
            "n_items": n_items,
            "explained_variance": None,
        }

    _cache = {"model": model, "positions": positions}
    return positions, meta


def project_query(query_vec: np.ndarray) -> np.ndarray:
    """(1536,) -> (3,), using the transform fitted by the last project_items call.

    Always uses .transform() on the cached fitted model — never refits.
    Refitting on a single point would be meaningless and would move every
    item's cached position out from under the frontend.
    """
    if _cache is None:
        raise RuntimeError(
            "project_query called before project_items (or after invalidate()); "
            "there is no fitted transform to use."
        )

    model = _cache["model"]
    result = model.transform(query_vec.reshape(1, -1))
    return result[0]


def invalidate() -> None:
    """Drop the cached fit + positions. Idempotent."""
    global _cache
    _cache = None
