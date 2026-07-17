"""Tests for stash.clustering — pure numpy/scipy in, list out.

Synthetic vectors only, via numpy.random.default_rng(0) for determinism. No DB, no API,
no tags: cluster_items must never see tags (see stash/clustering.py docstring for why).
"""

import numpy as np

from stash.clustering import cluster_items


def _vectors(n: int, dim: int = 16, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.standard_normal((n, dim))


def test_cluster_items_returns_n_labels_in_range():
    vectors = _vectors(20)

    labels = cluster_items(vectors, k=4)

    assert len(labels) == 20
    assert all(1 <= label <= 4 for label in labels)


def test_cluster_items_is_deterministic():
    vectors = _vectors(20)

    labels_1 = cluster_items(vectors, k=4)
    labels_2 = cluster_items(vectors, k=4)

    assert labels_1 == labels_2


def test_cluster_items_empty_input_returns_empty_list():
    vectors = _vectors(0)

    labels = cluster_items(vectors, k=4)

    assert labels == []


def test_cluster_items_n_less_than_k_gives_each_item_a_distinct_label():
    vectors = _vectors(2)

    labels = cluster_items(vectors, k=4)

    assert len(labels) == 2
    assert len(set(labels)) == 2


def test_cluster_items_separates_well_separated_blobs():
    """The one test that proves this clusters rather than just returning something shaped right."""
    rng = np.random.default_rng(0)
    blob_a = rng.standard_normal((10, 16)) + np.array([50.0] * 16)
    blob_b = rng.standard_normal((10, 16)) + np.array([-50.0] * 16)
    vectors = np.vstack([blob_a, blob_b])

    labels = cluster_items(vectors, k=2)

    labels_a = set(labels[:10])
    labels_b = set(labels[10:])
    assert labels_a != labels_b
    assert len(labels_a) == 1
    assert len(labels_b) == 1
