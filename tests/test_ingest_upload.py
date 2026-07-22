"""Tests for POST /ingest-upload and GET /ingestion-prompt.

Uses tmp_path for the inbox directory (monkeypatched onto web_app) so no test
writes into the real repo's inbox/. No DB or embedding calls are involved --
this endpoint never touches stash.db.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    import web_app

    monkeypatch.setattr(web_app, "INBOX_DIR", tmp_path / "inbox")
    with TestClient(web_app.app) as c:
        yield c


def test_ingest_upload_writes_location_and_contents(client: TestClient, tmp_path: Path) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": "SHED-05"},
        files={
            "location": ("loc.jpg", b"fake-location-bytes", "image/jpeg"),
            "contents": ("con.jpg", b"fake-contents-bytes", "image/jpeg"),
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["box_id"] == "SHED-05"
    assert sorted(body["saved_files"]) == sorted(["location.jpg", "contents.jpg"])

    box_dir = tmp_path / "inbox" / "SHED-05"
    assert (box_dir / "location.jpg").read_bytes() == b"fake-location-bytes"
    assert (box_dir / "contents.jpg").read_bytes() == b"fake-contents-bytes"


def test_ingest_upload_supports_numbered_contents(client: TestClient, tmp_path: Path) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": "ATTIC-02"},
        files={
            "contents_1": ("a.png", b"one", "image/png"),
            "contents_2": ("b.png", b"two", "image/png"),
        },
    )
    assert resp.status_code == 200
    box_dir = tmp_path / "inbox" / "ATTIC-02"
    assert (box_dir / "contents_1.png").read_bytes() == b"one"
    assert (box_dir / "contents_2.png").read_bytes() == b"two"


def test_ingest_upload_rejects_missing_box_id(client: TestClient) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": ""},
        files={"location": ("loc.jpg", b"x", "image/jpeg")},
    )
    assert resp.status_code == 400


def test_ingest_upload_rejects_no_photos(client: TestClient) -> None:
    resp = client.post("/ingest-upload", data={"box_id": "SHED-05"}, files={})
    assert resp.status_code == 400


def test_ingest_upload_rejects_path_traversal_box_id(client: TestClient, tmp_path: Path) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": "../../etc"},
        files={"location": ("loc.jpg", b"x", "image/jpeg")},
    )
    assert resp.status_code == 400

    inbox_dir = tmp_path / "inbox"
    # Nothing should have been created outside the inbox directory, and the
    # inbox directory itself should not contain an escaped "etc" folder.
    assert not (tmp_path / "etc").exists()
    if inbox_dir.exists():
        for child in inbox_dir.rglob("*"):
            assert child.is_relative_to(inbox_dir)


def test_ingestion_prompt_returns_prompt_text(client: TestClient) -> None:
    resp = client.get("/ingestion-prompt")
    assert resp.status_code == 200
    assert "inventory assistant" in resp.text
    assert resp.headers["content-type"].startswith("text/plain")
