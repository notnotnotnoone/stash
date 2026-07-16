"""Tests for mcp_server tool functions.

Calls the Python functions directly — does NOT invoke MCP SDK server machinery.
Patches stash.db.embed and stash.db.init_db so no real DB or API calls happen.
Uses tmp_path and monkeypatch to redirect INBOX_DIR / PHOTOS_DIR constants.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

FAKE_VECTOR = [0.0] * 1536


@pytest.fixture(autouse=True)
def patch_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirect DB_PATH and patch embed/init_db for all tests."""
    import stash.db as db_module
    import mcp_server

    db_path = tmp_path / "stash_test.db"
    monkeypatch.setattr(db_module, "DB_PATH", db_path)

    # Patch embed so no OpenAI calls are made
    monkeypatch.setattr(db_module, "embed", lambda text: FAKE_VECTOR)

    # Actually call init_db so the DB is ready (it uses the patched DB_PATH)
    db_module.init_db()


@pytest.fixture()
def dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create temp inbox/photos dirs and patch the constants in mcp_server."""
    import mcp_server

    inbox = tmp_path / "inbox"
    photos = tmp_path / "photos"
    inbox.mkdir()
    photos.mkdir()

    monkeypatch.setattr(mcp_server, "INBOX_DIR", inbox)
    monkeypatch.setattr(mcp_server, "PHOTOS_DIR", photos)

    return inbox, photos


def test_save_box_returns_success_string(dirs):
    """save_box should return a string containing the box_id and item count."""
    from mcp_server import save_box

    items = [
        {"name": "Hammer", "category": "tools", "quantity": 1},
        {"name": "Nails", "category": "hardware", "quantity": 50},
        {"name": "Screwdriver"},
    ]
    result = save_box("SHED-01", "shed, top shelf", items)

    assert isinstance(result, str)
    assert "SHED-01" in result
    assert "3" in result


def test_get_box_returns_valid_json(dirs):
    """get_box should return valid JSON containing the box_id."""
    from mcp_server import save_box, get_box

    items = [{"name": "Paint brush"}]
    save_box("GARAGE-01", "front cabinet", items)

    result = get_box("GARAGE-01")
    data = json.loads(result)

    assert data["box_id"] == "GARAGE-01"
    assert "items" in data


def test_save_box_with_photo_moves_file(dirs):
    """save_box with a photo that exists in inbox should move it to photos/."""
    from mcp_server import save_box

    inbox, photos = dirs
    box_dir = inbox / "BOX-01"
    box_dir.mkdir()
    photo_file = box_dir / "location.jpg"
    photo_file.write_bytes(b"fake image data")

    items = [{"name": "Widget"}]
    result = save_box("BOX-01", "shelf", items, location_photo="location.jpg")

    assert isinstance(result, str)
    assert "BOX-01" in result
    # Source file should be gone
    assert not photo_file.exists()
    # Destination file should exist
    dest = photos / "BOX-01_location.jpg"
    assert dest.exists()
    assert "photos" in result.lower()


def test_save_box_no_photos_still_works(dirs):
    """save_box with no photos should still return a success string."""
    from mcp_server import save_box

    items = [{"name": "Box of cables"}]
    result = save_box("ATTIC-01", "north corner", items)

    assert isinstance(result, str)
    assert "ATTIC-01" in result
    assert "1" in result
    # No mention of photos
    assert "Photos" not in result
