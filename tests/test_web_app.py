"""Tests for the Stash query web app (web_app.py)."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

FAKE_CANDIDATES = [
    {
        "id": 1,
        "name": "power bank",
        "box_id": "SHED-01",
        "location": "shed, top shelf",
        "location_photo": "photos/SHED-01_location.jpg",
        "contents_photo": None,
        "category": "electronics",
        "quantity": 1,
        "confidence": "confirmed",
        "notes": None,
        "added_at": "2024-01-01",
        "distance": 0.1,
    },
    {
        "id": 2,
        "name": "USB charger",
        "box_id": "SHED-01",
        "location": "shed, top shelf",
        "location_photo": "photos/SHED-01_location.jpg",
        "contents_photo": None,
        "category": "electronics",
        "quantity": 1,
        "confidence": "confirmed",
        "notes": None,
        "added_at": "2024-01-01",
        "distance": 0.2,
    },
]

FAKE_LLM_RESPONSE = {
    "choices": [
        {
            "message": {
                "content": "Yes — you have a power bank in SHED-01, shed top shelf."
            }
        }
    ]
}


@pytest.fixture()
def client():
    """Return a TestClient with search_items and router patched."""
    import web_app

    with (
        patch.object(web_app, "search_items", return_value=FAKE_CANDIDATES),
        patch.object(web_app.router, "generate", return_value=FAKE_LLM_RESPONSE),
        patch("web_app.Path.exists", return_value=True),
    ):
        with TestClient(web_app.app) as c:
            yield c


def test_search_returns_answer_results_photo(client: TestClient) -> None:
    """POST /search with a valid query returns 200 with all expected fields."""
    resp = client.post("/search", json={"query": "do I have a power bank"})
    assert resp.status_code == 200
    data = resp.json()
    assert "answer" in data
    assert "results" in data
    assert "location_photo" in data
    assert len(data["results"]) == 2
    assert data["results"][0]["name"] == "power bank"
    assert data["location_photo"] == "photos/SHED-01_location.jpg"
    assert "power bank" in data["answer"]


def test_search_empty_results_returns_nothing_found() -> None:
    """POST /search when search_items returns [] returns the 'nothing found' response."""
    import web_app

    with patch.object(web_app, "search_items", return_value=[]):
        with TestClient(web_app.app) as c:
            resp = c.post("/search", json={"query": "unicorn"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["results"] == []
    assert data["location_photo"] is None
    assert "don't see anything" in data["answer"].lower() or "nothing" in data["answer"].lower()


def test_search_flexrouter_exception_falls_back() -> None:
    """POST /search when FlexRouter raises an exception returns a plain string answer (no crash)."""
    import web_app

    with (
        patch.object(web_app, "search_items", return_value=FAKE_CANDIDATES),
        patch.object(web_app.router, "generate", side_effect=RuntimeError("provider down")),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/search", json={"query": "power bank"})

    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data["answer"], str)
    assert len(data["answer"]) > 0
    # Should still return results even during fallback
    assert len(data["results"]) > 0


def test_get_root_returns_200() -> None:
    """GET / returns 200 and serves index.html."""
    import web_app

    with TestClient(web_app.app) as c:
        resp = c.get("/")

    assert resp.status_code == 200
    # Should be HTML
    assert "text/html" in resp.headers.get("content-type", "")


def test_search_empty_query_returns_validation_message() -> None:
    """POST /search with empty query returns 200 with 'Please enter a question.' answer."""
    import web_app

    with TestClient(web_app.app) as c:
        resp = c.post("/search", json={"query": "   "})

    assert resp.status_code == 200
    data = resp.json()
    assert data["answer"] == "Please enter a question."
    assert data["results"] == []
    assert data["location_photo"] is None


def test_search_missing_photo_returns_null_location_photo() -> None:
    """POST /search where location_photo path does not exist on disk returns location_photo: null."""
    import web_app

    # Candidates with a photo path that definitely does not exist on disk
    fake_candidates_missing_photo = [
        {
            "id": 99,
            "name": "widget",
            "box_id": "TEST-01",
            "location": "attic",
            "location_photo": "photos/NONEXISTENT_location.jpg",
            "contents_photo": None,
            "category": "misc",
            "quantity": 1,
            "confidence": "confirmed",
            "notes": None,
            "added_at": "2024-01-01",
            "distance": 0.1,
        }
    ]

    with (
        patch.object(web_app, "search_items", return_value=fake_candidates_missing_photo),
        patch.object(web_app.router, "generate", return_value=FAKE_LLM_RESPONSE),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/search", json={"query": "widget"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["location_photo"] is None
