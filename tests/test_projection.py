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


def test_project_items_large_n_uses_umap():
    vectors = _vectors(120)

    positions, meta = projection.project_items(vectors)

    assert positions.shape == (120, 3)
    assert meta["method"] == "umap"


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


def test_project_query_does_not_move_item_positions():
    """The test that proves .transform() is used, not a refit."""
    vectors = _vectors(20)
    positions_before, _ = projection.project_items(vectors)
    snapshot = positions_before.copy()

    query = np.random.default_rng(2).standard_normal(1536)
    projection.project_query(query)

    positions_after = projection._cache["positions"]
    np.testing.assert_array_equal(snapshot, positions_after)
