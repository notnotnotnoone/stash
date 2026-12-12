"""Tests for POST /dev/load-demo.

Uses a real temp sqlite db (monkeypatched stash.db.DB_PATH), same pattern as
tests/test_db.py, since this endpoint's whole job is counting/clearing/
reseeding real rows -- the heavily-mocked `client` fixture in
tests/test_web_app.py would defeat the point. The endpoint calls
seed_boxes_batched (not seed_boxes), so both stash.db.embed and
stash.db.embed_batch are patched -- embed_batch opens its own OpenAI client
directly and never calls embed(), so patching only embed here would silently
let batched calls through to the real API.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

FAKE_VECTOR = [0.0] * 1536


def _fake_embed_batch(texts, on_progress=None):
    if on_progress is not None:
        on_progress(len(texts), len(texts))
    return [FAKE_VECTOR] * len(texts)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import stash.db as db_module
    import web_app

    monkeypatch.setattr(db_module, "DB_PATH", tmp_path / "stash_test.db")
    monkeypatch.setattr(web_app, "INBOX_DIR", tmp_path / "inbox")
    with (
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch("stash.db.embed_batch", side_effect=_fake_embed_batch),
    ):
        with TestClient(web_app.app) as c:
            # App startup auto-seeds an empty DB (web_app.startup -> demo_seed),
            # so the tmp DB is never actually empty here. Clear it so tests
            # that need a known state (empty vs seeded) control it themselves.
            db_module.clear_all()
            yield c


def test_load_demo_succeeds_on_empty_db(client: TestClient) -> None:
    resp = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["boxes"] > 0
    assert body["items"] > 0


def test_load_demo_refuses_without_confirm_when_boxes_exist(client: TestClient) -> None:
    first = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert first.status_code == 200

    second = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert second.status_code == 409
    body = second.json()
    assert body["boxes"] == first.json()["boxes"]
    assert body["items"] == first.json()["items"]


def test_load_demo_succeeds_with_confirm_when_boxes_exist(client: TestClient) -> None:
    client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})

    resp = client.post("/dev/load-demo", json={"dataset": "large", "confirm": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["boxes"] > 0
    assert body["items"] > 0


def test_load_demo_rejects_unknown_dataset(client: TestClient) -> None:
    resp = client.post("/dev/load-demo", json={"dataset": "bogus", "confirm": True})
    # FastAPI's Literal-typed Pydantic field rejects unknown values with 422
    # before the handler body runs, not a hand-written 400.
    assert resp.status_code == 422


def test_load_demo_status_reflects_completed_load(client: TestClient) -> None:
    load_resp = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    items_loaded = load_resp.json()["items"]

    status = client.get("/dev/load-demo-status").json()
    assert status["stage"] == "idle"
    assert status["done"] == items_loaded
    assert status["total"] == items_loaded
