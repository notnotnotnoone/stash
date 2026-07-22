"""Stash data layer: SQLite + sqlite-vec + OpenAI embeddings."""

import json
import sqlite3
import struct
from pathlib import Path

import sqlite_vec
import openai
import tiktoken

from stash.config import get as cfg

DB_PATH = Path(__file__).parent.parent / "stash.db"

# Attribute values at or above this confidence are included in the embedding
# text. Below it, the attribute is recorded and shown but kept out of the
# vector — low-confidence attributes measurably hijack vector position.
CONFIDENCE_GATE = 0.8

_TOKEN_ENCODING = "cl100k_base"


def _fmt_conf(confidence: float) -> str:
    """0.98 -> '.98'. Mirrors web_app._fmt_conf — kept independent since stash.db is a
    lower-level module web_app already imports, so the reverse import would be circular."""
    return f"{confidence:.2f}"[1:]


def _estimate_line_tokens(
    name: str, box_id: str, location: str, tags: list[dict], attributes: list[dict]
) -> int:
    """Approximates the token cost of this item's candidate line in a /chat fill (see
    web_app.serialize_item's format) without importing web_app. "d=0.00" stands in for the
    real per-query distance suffix, which doesn't exist yet at save time — a few characters
    of slop that don't matter for a ceiling estimate (see stash's V3.1 design spec §4)."""
    tags_str = " ".join(f"{t['tag']}({_fmt_conf(t['confidence'])})" for t in tags)
    attrs_str = ", ".join(
        f"{a['key']}: {a['value']}({_fmt_conf(a['confidence'])})" for a in attributes
    )
    line = f"{name} | {box_id} | {location} | tags: {tags_str} | {attrs_str} | d=0.00"
    enc = tiktoken.get_encoding(_TOKEN_ENCODING)
    return len(enc.encode(line))


def connect() -> sqlite3.Connection:
    """Open a connection with sqlite-vec loaded."""
    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables if they don't exist. Call once at startup."""
    conn = connect()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS items (
              id             INTEGER PRIMARY KEY,
              name           TEXT NOT NULL,
              box_id         TEXT NOT NULL,
              location       TEXT NOT NULL,
              location_photo TEXT,
              contents_photo TEXT,
              tags           TEXT,
              attributes     TEXT,
              quantity       INTEGER DEFAULT 1,
              confidence     TEXT DEFAULT 'confirmed',
              notes          TEXT,
              added_at       TEXT DEFAULT (date('now')),
              token_count     INTEGER NOT NULL DEFAULT 0
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS item_embeddings
              USING vec0(embedding FLOAT[1536]);
        """)

        cols = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
        if "category" in cols:
            raise RuntimeError(
                "stash.db uses the old v1 schema (has 'category'). This is demo data — "
                "delete stash.db and re-run demo_seed.py."
            )

        if "token_count" not in cols:
            conn.execute("ALTER TABLE items ADD COLUMN token_count INTEGER NOT NULL DEFAULT 0")

        zero_rows = conn.execute(
            "SELECT id, name, box_id, location, tags, attributes FROM items WHERE token_count = 0"
        ).fetchall()
        for row in zero_rows:
            tags = json.loads(row["tags"]) if row["tags"] else []
            attributes = json.loads(row["attributes"]) if row["attributes"] else []
            count = _estimate_line_tokens(row["name"], row["box_id"], row["location"], tags, attributes)
            conn.execute("UPDATE items SET token_count = ? WHERE id = ?", (count, row["id"]))

        conn.commit()
    finally:
        conn.close()


def embed_text(name: str, attributes: list[dict]) -> str:
    """Compose the text that gets vectorized for an item.

    The name, followed by the `value` of every attribute whose confidence
    is >= CONFIDENCE_GATE, joined with ", ", in the order the attributes
    were given. Tags and attribute keys are never included — embedding our
    own labels would contaminate the vector geometry.
    """
    parts = [name]
    for attr in attributes:
        if attr["confidence"] >= CONFIDENCE_GATE:
            parts.append(attr["value"])
    return ", ".join(parts)


def _validate_confidence(confidence, context: str) -> None:
    if confidence >= 1.0:
        raise ValueError(
            f"{context}: confidence must be less than 1.0, got {confidence!r} "
            "(nothing is ever certain)"
        )
    if confidence <= 0.0:
        raise ValueError(f"{context}: confidence must be greater than 0.0, got {confidence!r}")


def validate_item(item: dict) -> None:
    """Validate an item dict before it is written or embedded.

    Raises ValueError on:
      - any tag/attribute confidence that is exactly 1.0, > 1.0, or <= 0.0
      - an attribute missing 'key', 'value', or 'confidence'
      - a tag missing 'tag' or 'confidence'
      - an empty or whitespace-only name
    """
    name = item.get("name", "")
    if not name or not name.strip():
        raise ValueError(f"item name is empty or whitespace-only: {item!r}")

    for tag in item.get("tags", []):
        if "tag" not in tag or "confidence" not in tag:
            raise ValueError(f"tag missing 'tag' or 'confidence': {tag!r}")
        _validate_confidence(tag["confidence"], f"tag {tag['tag']!r}")

    for attr in item.get("attributes", []):
        if "key" not in attr or "value" not in attr or "confidence" not in attr:
            raise ValueError(f"attribute missing 'key', 'value', or 'confidence': {attr!r}")
        _validate_confidence(attr["confidence"], f"attribute {attr['key']!r}")


def embed(text: str) -> list[float]:
    """Return a 1536-dim embedding via OpenAI text-embedding-3-small."""
    client = openai.OpenAI(api_key=cfg("openai_api_key"))
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    return response.data[0].embedding


def save_box(
    box_id: str,
    location: str,
    items: list[dict],
    location_photo: str | None = None,
    contents_photo: str | None = None,
) -> dict:
    """Insert or replace all items for a given box_id.

    Deletes all existing rows for box_id from both tables, then inserts
    fresh rows with new embeddings.

    Returns {"saved": N, "box_id": box_id} where N is item count.
    """
    # Validate every item before touching the DB, so a bad batch doesn't
    # destroy the existing box.
    for item in items:
        validate_item(item)

    conn = connect()
    try:
        # Delete existing rows for this box_id
        existing_ids = [
            row[0]
            for row in conn.execute(
                "SELECT id FROM items WHERE box_id = ?", (box_id,)
            ).fetchall()
        ]
        if existing_ids:
            placeholders = ",".join("?" * len(existing_ids))
            conn.execute(
                f"DELETE FROM item_embeddings WHERE rowid IN ({placeholders})",
                existing_ids,
            )
        conn.execute("DELETE FROM items WHERE box_id = ?", (box_id,))

        loc_photo = location_photo or None
        con_photo = contents_photo or None

        for item in items:
            name = item["name"]
            tags = item.get("tags", [])
            attributes = item.get("attributes", [])
            quantity = item.get("quantity", 1)
            confidence = item.get("confidence", "confirmed")
            notes = item.get("notes")

            vector = embed(embed_text(name, attributes))
            token_count = _estimate_line_tokens(name, box_id, location, tags, attributes)

            cursor = conn.execute(
                """INSERT INTO items
                   (name, box_id, location, location_photo, contents_photo,
                    tags, attributes, quantity, confidence, notes, token_count)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, box_id, location, loc_photo, con_photo,
                 json.dumps(tags), json.dumps(attributes), quantity, confidence, notes,
                 token_count),
            )
            row_id = cursor.lastrowid

            blob = struct.pack(f"{len(vector)}f", *vector)
            conn.execute(
                "INSERT INTO item_embeddings(rowid, embedding) VALUES (?, ?)",
                (row_id, blob),
            )

        conn.commit()
        return {"saved": len(items), "box_id": box_id}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def counts() -> dict:
    """Current box and item totals — box count is the number of distinct box_id
    values, not a separate table. Used by /dev/load-demo's refuse-guardrail and
    by the frontend's pre-confirmation display."""
    conn = connect()
    try:
        row = conn.execute(
            "SELECT COUNT(DISTINCT box_id) AS boxes, COUNT(*) AS items FROM items"
        ).fetchone()
        return {"boxes": row["boxes"], "items": row["items"]}
    finally:
        conn.close()


def clear_all() -> None:
    """Delete every item and embedding row. Leaves the schema and the db file
    itself untouched — unlike demo_seed.py's CLI path, this never deletes
    DB_PATH, since /dev/load-demo runs inside a live server process holding
    an open connection to that file."""
    conn = connect()
    try:
        conn.execute("DELETE FROM item_embeddings")
        conn.execute("DELETE FROM items")
        conn.commit()
    finally:
        conn.close()


def seed_boxes(boxes: list[dict]) -> dict:
    """Call save_box for each entry in `boxes` (shape: {box_id, location, items}).
    Extracted from demo_seed.py's loop so /dev/load-demo and every demo_seed_*.py
    script share one seeding path. Returns {"boxes": N, "items": M}."""
    total_items = 0
    for box in boxes:
        result = save_box(box_id=box["box_id"], location=box["location"], items=box["items"])
        total_items += result["saved"]
    return {"boxes": len(boxes), "items": total_items}


def get_box(box_id: str) -> dict:
    """Return all items stored for a given box_id.

    Returns {"box_id": box_id, "location": ..., "location_photo": ...,
             "contents_photo": ..., "items": [...]}
    or {"box_id": box_id, "items": []} if not found.
    """
    conn = connect()
    try:
        rows = conn.execute(
            """SELECT name, location, location_photo, contents_photo,
                      tags, attributes, quantity, confidence, notes
               FROM items
               WHERE box_id = ?
               ORDER BY id""",
            (box_id,),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"box_id": box_id, "items": []}

    first = rows[0]
    items = [
        {
            "name": row["name"],
            "tags": json.loads(row["tags"]) if row["tags"] else [],
            "attributes": json.loads(row["attributes"]) if row["attributes"] else [],
            "quantity": row["quantity"],
            "confidence": row["confidence"],
            "notes": row["notes"],
        }
        for row in rows
    ]

    return {
        "box_id": box_id,
        "location": first["location"],
        "location_photo": first["location_photo"] or None,
        "contents_photo": first["contents_photo"] or None,
        "items": items,
    }
