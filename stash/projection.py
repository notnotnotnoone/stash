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

import time
import warnings

import numpy as np
from sklearn.decomposition import PCA

UMAP_THRESHOLD = 100

# Module-level cache: the fitted transform for the last project_items() call,
# plus output_dim (the number of real components it produced, before any
# zero-padding to width 3 — see the degenerate-N handling below). Used by
# project_query() to transform new points against the same fit.
# Single-user local tool — no concurrency concerns, so a module global is
# the simplest correct thing here.
_cache: dict | None = None


def project_items(vectors: np.ndarray) -> tuple[np.ndarray, dict]:
    """(N, 1536) float array -> (positions (N, 3) float array, meta dict).

    Fits a new transform (PCA below UMAP_THRESHOLD, UMAP at/above it) and
    caches the fitted object at module level, for use by a later
    project_query() call.

    Degenerate N (see .superpowers/sdd/v2-contract.md addendum):
      - N == 0: no fit is possible. Returns an empty (0, 3) array and
        explained_variance=None. project_query() will raise until the next
        project_items() call, same as the "never fitted" case.
      - N in {1, 2}: PCA requires n_components <= min(n_samples, n_features).
        With 1536-dim vectors n_samples is always the binding constraint, so
        we fit with n_components=N and right-pad the missing columns with
        0.0 to keep the (N, 3) / (3,) shapes callers rely on.
        explained_variance is None: three components were not fitted, so
        reporting a 3-vector would be fabricated.
    """
    global _cache

    n_items = vectors.shape[0]

    if n_items == 0:
        _cache = {"model": None, "output_dim": 0}
        return np.empty((0, 3)), {
            "method": "pca",
            "n_items": 0,
            "explained_variance": None,
            "import_ms": 0.0,
            "fit_ms": 0.0,
        }

    if n_items < UMAP_THRESHOLD:
        n_components = min(3, n_items)
        model = PCA(n_components=n_components, random_state=0)

        if n_components < 3:
            # At N=1, sklearn internally computes
            # explained_variance_ = S**2 / (n_samples - 1), which divides by
            # zero and raises a RuntimeWarning. We discard explained_variance_
            # in this branch anyway (see the addendum: it's None for N < 3),
            # so the warning is noise about a value we never look at.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                t0 = time.perf_counter()
                raw_positions = model.fit_transform(vectors)
                fit_ms = (time.perf_counter() - t0) * 1000
            positions = np.pad(
                raw_positions,
                ((0, 0), (0, 3 - n_components)),
                constant_values=0.0,
            )
            explained_variance = None
        else:
            t0 = time.perf_counter()
            raw_positions = model.fit_transform(vectors)
            fit_ms = (time.perf_counter() - t0) * 1000
            positions = raw_positions
            explained_variance = [float(v) for v in model.explained_variance_ratio_]

        meta = {
            "method": "pca",
            "n_items": n_items,
            "explained_variance": explained_variance,
            "import_ms": 0.0,
            "fit_ms": fit_ms,
        }
        _cache = {"model": model, "output_dim": n_components}
    else:
        # Imported lazily: umap-learn's import cost shouldn't be paid by PCA-path
        # callers or by the test suite when it isn't exercising the UMAP branch.
        # That cost is NOT ~2s — measured this session at 17-41s, almost entirely
        # one-time Numba JIT compilation of pynndescent's distance kernels, paid
        # once per process regardless of dataset size. See import_ms below, and
        # docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md.
        t0 = time.perf_counter()
        import umap
        import_ms = (time.perf_counter() - t0) * 1000

        # n_jobs=1 is passed explicitly (not just implied by random_state):
        # it's the semantically correct value since determinism forces
        # single-threaded execution anyway, and it silences UMAP's
        # "n_jobs overridden to 1 by random_state" UserWarning.
        model = umap.UMAP(n_components=3, random_state=0, n_jobs=1)
        t0 = time.perf_counter()
        positions = model.fit_transform(vectors)
        fit_ms = (time.perf_counter() - t0) * 1000
        meta = {
            "method": "umap",
            "n_items": n_items,
            "explained_variance": None,
            "import_ms": import_ms,
            "fit_ms": fit_ms,
        }
        _cache = {"model": model, "output_dim": 3}

    return positions, meta


def project_query(query_vec: np.ndarray) -> np.ndarray:
    """(1536,) -> (3,), using the transform fitted by the last project_items call.

    Always uses .transform() on the cached fitted model — never refits.
    Refitting on a single point would be meaningless and would move every
    item's cached position out from under the frontend.

    If the last project_items() call was N == 0, there is no fitted model
    to transform against, so this raises RuntimeError just as it does when
    project_items hasn't been called at all.
    """
    if _cache is None or _cache["model"] is None:
        raise RuntimeError(
            "project_query called before project_items (or after invalidate(), "
            "or after a project_items call with N == 0); there is no fitted "
            "transform to use."
        )

    model = _cache["model"]
    output_dim = _cache["output_dim"]
    result = model.transform(query_vec.reshape(1, -1))[0]
    if output_dim < 3:
        result = np.pad(result, (0, 3 - output_dim), constant_values=0.0)
    return result


def invalidate() -> None:
    """Drop the cached fit + positions. Idempotent."""
    global _cache
    _cache = None
