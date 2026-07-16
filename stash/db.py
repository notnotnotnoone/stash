"""Stash data layer: SQLite + sqlite-vec + OpenAI embeddings."""

import sqlite3
from pathlib import Path

import sqlite_vec
import openai

from stash.config import get as cfg

DB_PATH = Path(__file__).parent.parent / "stash.db"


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
              category       TEXT,
              quantity       INTEGER DEFAULT 1,
              confidence     TEXT DEFAULT 'confirmed',
              notes          TEXT,
              added_at       TEXT DEFAULT (date('now'))
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS item_embeddings
              USING vec0(embedding FLOAT[1536]);
        """)
        conn.commit()
    finally:
        conn.close()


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
            category = item.get("category")
            quantity = item.get("quantity", 1)
            confidence = item.get("confidence", "confirmed")
            notes = item.get("notes")

            vector = embed(name)

            cursor = conn.execute(
                """INSERT INTO items
                   (name, box_id, location, location_photo, contents_photo,
                    category, quantity, confidence, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, box_id, location, loc_photo, con_photo,
                 category, quantity, confidence, notes),
            )
            row_id = cursor.lastrowid

            import struct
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
                      category, quantity, confidence, notes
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
            "category": row["category"],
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
