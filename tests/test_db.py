"""Tests for stash.db data layer.

Uses tmp_path to isolate each test's database. Patches stash.db.embed
to return a deterministic 1536-zero vector so no real OpenAI calls are made.
"""

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
import sqlite_vec

FAKE_VECTOR = [0.0] * 1536


@pytest.fixture()
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point stash.db.DB_PATH at a temp file and return the path."""
    path = tmp_path / "stash_test.db"
    import stash.db as db_module
    monkeypatch.setattr(db_module, "DB_PATH", path)
    return path


def test_init_db_creates_tables(db_path: Path) -> None:
    """init_db should create the items and item_embeddings tables."""
    import stash.db as db_module

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.init_db()

    conn = sqlite3.connect(db_path)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    all_names = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master"
        ).fetchall()
    }
    conn.close()
    assert "items" in all_names
    assert "item_embeddings" in all_names


def test_save_box_and_get_box(db_path: Path) -> None:
    """save_box should insert items retrievable via get_box."""
    import stash.db as db_module

    db_module.init_db()

    items_input = [
        {"name": "Hammer", "category": "tools", "quantity": 2},
        {"name": "Nails", "category": "hardware", "quantity": 100, "notes": "assorted"},
    ]

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        result = db_module.save_box(
            box_id="SHED-01",
            location="Back wall shelf",
            items=items_input,
            location_photo="photos/SHED-01_location.jpg",
            contents_photo="photos/SHED-01_contents.jpg",
        )

    assert result == {"saved": 2, "box_id": "SHED-01"}

    box = db_module.get_box("SHED-01")
    assert box["box_id"] == "SHED-01"
    assert box["location"] == "Back wall shelf"
    assert box["location_photo"] == "photos/SHED-01_location.jpg"
    assert box["contents_photo"] == "photos/SHED-01_contents.jpg"
    assert len(box["items"]) == 2

    names = {item["name"] for item in box["items"]}
    assert names == {"Hammer", "Nails"}


def test_save_box_upsert_replaces_items(db_path: Path) -> None:
    """Calling save_box twice on the same box_id replaces items (no duplicates)."""
    import stash.db as db_module

    db_module.init_db()

    first_items = [{"name": "Old item"}]
    second_items = [{"name": "New item A"}, {"name": "New item B"}]

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("ATTIC-03", "North corner", first_items)
        result = db_module.save_box("ATTIC-03", "North corner updated", second_items)

    assert result == {"saved": 2, "box_id": "ATTIC-03"}

    box = db_module.get_box("ATTIC-03")
    assert len(box["items"]) == 2
    names = {item["name"] for item in box["items"]}
    assert names == {"New item A", "New item B"}
    assert box["location"] == "North corner updated"


def test_get_box_unknown_returns_empty(db_path: Path) -> None:
    """get_box on an unknown box_id should return empty items list."""
    import stash.db as db_module

    db_module.init_db()

    box = db_module.get_box("GARAGE-99")
    assert box == {"box_id": "GARAGE-99", "items": []}


def test_item_count_matches_saved(db_path: Path) -> None:
    """The items table row count should match exactly what was saved."""
    import stash.db as db_module

    db_module.init_db()

    items_a = [{"name": "Screwdriver"}, {"name": "Wrench"}, {"name": "Pliers"}]
    items_b = [{"name": "Paint brush"}, {"name": "Roller"}]

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("SHED-02", "Left shelf", items_a)
        db_module.save_box("GARAGE-01", "Front cabinet", items_b)

    conn = sqlite3.connect(db_path)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    conn.close()

    assert count == 5  # 3 + 2
