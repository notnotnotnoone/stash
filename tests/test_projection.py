"""Tests for stash.projection — pure numpy in, numpy out.

No OpenAI calls, no database. Synthetic vectors only, via
numpy.random.default_rng(0) for determinism.
"""

import numpy as np
import pytest

import stash.projection as projection


@pytest.fixture(autouse=True)
def reset_cache():
    """Ensure each test starts and ends with a clean module-level cache."""
    projection.invalidate()
    yield
    projection.invalidate()


def _vectors(n: int, dim: int = 1536, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.standard_normal((n, dim))


def test_project_items_small_n_uses_pca():
    vectors = _vectors(20)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (20, 3)
    assert meta["method"] == "pca"


def test_project_items_pca_meta_has_timing_fields():
    """PCA never lazily imports anything, so import_ms is always 0.0; fit_ms
    times the real fit_transform() call and must be a non-negative float."""
    vectors = _vectors(20)

    _, meta = projection.project_items(vectors)

    assert meta["import_ms"] == 0.0
    assert isinstance(meta["fit_ms"], float)
    assert meta["fit_ms"] >= 0.0


def test_project_items_large_n_uses_umap():
    vectors = _vectors(120)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (120, 3)
    assert meta["method"] == "umap"


def test_project_items_umap_meta_has_timing_fields():
    """import_ms times the (lazy) `import umap` line; fit_ms times fit_transform().
    Both must be non-negative floats — import_ms may be ~0 here since a prior test in
    this process may have already imported umap, but it must still be present and a
    valid float, which is what actually matters to callers (web_app.py's cold-start
    log line and, downstream, the frontend's Task 2 polling)."""
    vectors = _vectors(120)

    _, meta = projection.project_items(vectors)

    assert isinstance(meta["import_ms"], float)
    assert meta["import_ms"] >= 0.0
    assert isinstance(meta["fit_ms"], float)
    assert meta["fit_ms"] >= 0.0


def test_pca_explained_variance_is_three_floats():
    vectors = _vectors(20)

    _, meta = projection.project_items(vectors)

    ev = meta["explained_variance"]
    assert isinstance(ev, list)
    assert len(ev) == 3
    assert all(isinstance(v, float) for v in ev)


def test_umap_explained_variance_is_none():
    vectors = _vectors(120)

    _, meta = projection.project_items(vectors)

    assert meta["explained_variance"] is None


def test_project_items_meta_n_items_matches_input():
    vectors = _vectors(20)

    _, meta = projection.project_items(vectors)

    assert meta["n_items"] == 20


def test_project_query_returns_shape_3():
    vectors = _vectors(20)
    projection.project_items(vectors)

    query = np.random.default_rng(1).standard_normal(1536)
    result = projection.project_query(query)

    assert result.shape == (3,)


def test_project_query_raises_before_project_items():
    with pytest.raises(RuntimeError):
        projection.project_query(np.zeros(1536))


def test_project_query_raises_after_invalidate():
    vectors = _vectors(20)
    projection.project_items(vectors)
    projection.invalidate()

    with pytest.raises(RuntimeError):
        projection.project_query(np.zeros(1536))


def test_project_items_is_deterministic():
    vectors = _vectors(20)

    positions_1, _ = projection.project_items(vectors)
    positions_2, _ = projection.project_items(vectors)

    np.testing.assert_array_equal(positions_1, positions_2)


def test_project_query_uses_fitted_transform_not_a_refit():
    """Proves project_query never refits: the cached PCA model's learned
    parameters (components_, mean_) must be bit-identical before and after
    a project_query() call. Snapshotting positions doesn't prove this —
    project_query never writes positions anywhere, so that assertion would
    hold even if project_query refit the model each call; the components_
    and mean_ arrays are the only place a refit's effect would actually be
    observable.
    """
    vectors = _vectors(20)
    projection.project_items(vectors)
    model = projection._cache["model"]
    components_before = model.components_.copy()
    mean_before = model.mean_.copy()

    query = np.random.default_rng(2).standard_normal(1536)
    projection.project_query(query)

    np.testing.assert_array_equal(components_before, model.components_)
    np.testing.assert_array_equal(mean_before, model.mean_)


def test_project_items_n_zero():
    vectors = _vectors(0)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (0, 3)
    assert meta == {
        "method": "pca",
        "n_items": 0,
        "explained_variance": None,
        "import_ms": 0.0,
        "fit_ms": 0.0,
    }


def test_project_query_raises_after_n_zero():
    vectors = _vectors(0)
    projection.project_items(vectors)

    with pytest.raises(RuntimeError):
        projection.project_query(np.zeros(1536))


@pytest.mark.parametrize("n", [1, 2])
def test_project_items_degenerate_n_pads_positions(n):
    vectors = _vectors(n)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (n, 3)
    assert meta["method"] == "pca"
    assert meta["n_items"] == n
    assert meta["explained_variance"] is None
    # Columns beyond the fitted n_components are zero-padded.
    np.testing.assert_array_equal(positions[:, n:], np.zeros((n, 3 - n)))


@pytest.mark.parametrize("n", [1, 2])
def test_project_query_after_degenerate_n_fit_is_padded(n):
    vectors = _vectors(n)
    projection.project_items(vectors)

    query = np.random.default_rng(3).standard_normal(1536)
    result = projection.project_query(query)

    assert result.shape == (3,)
    np.testing.assert_array_equal(result[n:], np.zeros(3 - n))


def test_project_items_at_umap_threshold_uses_umap():
    """N == UMAP_THRESHOLD exactly must select UMAP: the switch is >=."""
    vectors = _vectors(projection.UMAP_THRESHOLD)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (projection.UMAP_THRESHOLD, 3)
    assert meta["method"] == "umap"


def test_project_query_after_umap_fit():
    """UMAP's .transform() (pynndescent-based) is a materially different
    code path from PCA's linear projection and deserves its own coverage,
    not just ad hoc verification.
    """
    vectors = _vectors(120)
    projection.project_items(vectors)

    query = np.random.default_rng(4).standard_normal(1536)
    result = projection.project_query(query)

    assert result.shape == (3,)
    assert np.all(np.isfinite(result))
