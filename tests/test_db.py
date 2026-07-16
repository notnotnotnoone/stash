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
        {"name": "Hammer", "tags": [{"tag": "tools", "confidence": 0.9}], "quantity": 2},
        {"name": "Nails", "attributes": [{"key": "material", "value": "steel", "confidence": 0.9}],
         "quantity": 100, "notes": "assorted"},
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


# ---------------------------------------------------------------------------
# embed_text — pure function, no DB involved
# ---------------------------------------------------------------------------

def test_embed_text_gates_by_confidence() -> None:
    """Attributes at/above the gate are included; below are excluded."""
    import stash.db as db_module

    result = db_module.embed_text("shirt", [
        {"key": "color", "value": "green", "confidence": 0.99},
        {"key": "logo", "value": "text reading 'Shell'", "confidence": 0.60},
        {"key": "damage", "value": "spill mark on shoulder", "confidence": 0.80},
    ])

    assert result == "shirt, green, spill mark on shoulder"


def test_embed_text_no_attributes_returns_just_name() -> None:
    """With no attributes, embed_text returns just the name."""
    import stash.db as db_module

    assert db_module.embed_text("power bank", []) == "power bank"


def test_embed_text_never_emits_attribute_keys() -> None:
    """Only attribute values are embedded, never the keys."""
    import stash.db as db_module

    result = db_module.embed_text("shirt", [
        {"key": "color", "value": "green", "confidence": 0.99},
    ])

    assert "color" not in result
    assert "green" in result


def test_embed_text_preserves_input_order() -> None:
    """Attributes above the gate appear in the order they were given."""
    import stash.db as db_module

    result = db_module.embed_text("widget", [
        {"key": "a", "value": "alpha", "confidence": 0.9},
        {"key": "b", "value": "beta", "confidence": 0.85},
    ])

    assert result == "widget, alpha, beta"


# ---------------------------------------------------------------------------
# validate_item — pure function, no DB involved
# ---------------------------------------------------------------------------

def test_validate_item_rejects_confidence_exactly_one_on_tag() -> None:
    import stash.db as db_module

    item = {
        "name": "shirt",
        "tags": [{"tag": "clothing", "confidence": 1.0}],
        "attributes": [],
    }
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_confidence_exactly_one_on_attribute() -> None:
    import stash.db as db_module

    item = {
        "name": "shirt",
        "tags": [],
        "attributes": [{"key": "color", "value": "green", "confidence": 1.0}],
    }
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_confidence_above_one() -> None:
    import stash.db as db_module

    item = {"name": "shirt", "tags": [{"tag": "clothing", "confidence": 1.1}], "attributes": []}
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_confidence_at_or_below_zero() -> None:
    import stash.db as db_module

    item = {"name": "shirt", "tags": [{"tag": "clothing", "confidence": 0.0}], "attributes": []}
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_malformed_attribute_missing_value() -> None:
    """An attribute missing 'value' should raise."""
    import stash.db as db_module

    item = {
        "name": "shirt",
        "tags": [],
        "attributes": [{"key": "color", "confidence": 0.9}],
    }
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_tag_missing_confidence() -> None:
    import stash.db as db_module

    item = {"name": "shirt", "tags": [{"tag": "clothing"}], "attributes": []}
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_rejects_empty_name() -> None:
    import stash.db as db_module

    item = {"name": "   ", "tags": [], "attributes": []}
    with pytest.raises(ValueError):
        db_module.validate_item(item)


def test_validate_item_accepts_well_formed_item() -> None:
    """A well-formed item with sub-1.0 confidences should not raise."""
    import stash.db as db_module

    item = {
        "name": "shirt",
        "tags": [{"tag": "clothing", "confidence": 0.98}],
        "attributes": [{"key": "color", "value": "green", "confidence": 0.99}],
    }
    db_module.validate_item(item)  # should not raise


def test_validate_item_accepts_missing_tags_and_attributes() -> None:
    """tags/attributes are optional on the input dict — default to empty."""
    import stash.db as db_module

    db_module.validate_item({"name": "widget"})  # should not raise


# ---------------------------------------------------------------------------
# save_box / get_box with tags + attributes
# ---------------------------------------------------------------------------

def test_save_box_round_trips_tags_and_attributes_as_lists(db_path: Path) -> None:
    """tags/attributes come back from get_box as Python lists, not JSON strings."""
    import stash.db as db_module

    db_module.init_db()

    items_input = [
        {
            "name": "shirt",
            "tags": [{"tag": "clothing", "confidence": 0.98}, {"tag": "damaged", "confidence": 0.80}],
            "attributes": [
                {"key": "color", "value": "green", "confidence": 0.99},
                {"key": "logo", "value": "text reading 'Shell'", "confidence": 0.60},
            ],
        },
    ]

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("ATTIC-03", "attic, east wall", items_input)

    box = db_module.get_box("ATTIC-03")
    item = box["items"][0]

    assert isinstance(item["tags"], list)
    assert isinstance(item["attributes"], list)
    assert item["tags"] == [
        {"tag": "clothing", "confidence": 0.98},
        {"tag": "damaged", "confidence": 0.80},
    ]
    assert item["attributes"][0]["key"] == "color"


def test_save_box_no_tags_or_attributes_round_trips_empty_lists(db_path: Path) -> None:
    """Items saved without tags/attributes come back as [] not None."""
    import stash.db as db_module

    db_module.init_db()

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("SHED-03", "shed", [{"name": "mystery box"}])

    box = db_module.get_box("SHED-03")
    item = box["items"][0]

    assert item["tags"] == []
    assert item["attributes"] == []


def test_save_box_validates_before_deleting_preserves_existing_box(db_path: Path) -> None:
    """A batch with one bad item must not destroy the existing box's data."""
    import stash.db as db_module

    db_module.init_db()

    good_items = [
        {"name": "hammer", "tags": [{"tag": "tools", "confidence": 0.9}], "attributes": []},
    ]
    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("SHED-04", "shed", good_items)

    bad_items = [
        {"name": "wrench", "tags": [], "attributes": []},
        {"name": "bad item", "tags": [{"tag": "tools", "confidence": 1.0}], "attributes": []},
    ]
    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        with pytest.raises(ValueError):
            db_module.save_box("SHED-04", "shed", bad_items)

    box = db_module.get_box("SHED-04")
    assert len(box["items"]) == 1
    assert box["items"][0]["name"] == "hammer"


def test_init_db_raises_on_stale_schema(db_path: Path) -> None:
    """init_db must fail loudly if the old v1 'category' column is present."""
    import stash.db as db_module

    # Simulate a stale v1 DB by creating the old-shape table directly.
    conn = db_module.connect()
    conn.executescript("""
        CREATE TABLE items (
          id       INTEGER PRIMARY KEY,
          name     TEXT NOT NULL,
          box_id   TEXT NOT NULL,
          location TEXT NOT NULL,
          category TEXT
        );
    """)
    conn.commit()
    conn.close()

    with pytest.raises(RuntimeError):
        db_module.init_db()
