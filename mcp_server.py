"""MCP server for Stash — exposes save_box and get_box as tools."""

import json
import shutil
from pathlib import Path

from mcp.server.fastmcp import FastMCP

import stash.db

# Module-level constants — patchable in tests
INBOX_DIR = Path(r"C:\projects\boxes\inbox")
PHOTOS_DIR = Path(r"C:\projects\boxes\photos")

mcp = FastMCP("stash")


@mcp.tool()
def save_box(
    box_id: str,
    location: str,
    items: list[dict],
    location_photo: str | None = None,
    contents_photo: str | None = None,
) -> str:
    """Save a box's contents to the Stash inventory.

    Args:
        box_id: Unique identifier for the box (e.g. SHED-01).
        location: Human-readable location description.
        items: List of item dicts with keys:
            name (str),
            tags (list of {"tag": str, "confidence": float}) — an item can carry
                multiple tags, each with its own confidence,
            attributes (list of {"key": str, "value": str, "confidence": float}) —
                dynamic keys, whatever the photo shows (color, damage, logo, ...),
            quantity (int, default 1),
            confidence (str, default "confirmed"),
            notes (optional str).
            Confidence values must be > 0.0 and < 1.0 — never exactly 1.0.
        location_photo: Filename of the location photo in inbox/{box_id}/, optional.
        contents_photo: Filename of the contents photo in inbox/{box_id}/, optional.
    """
    stash.db.init_db()

    resolved_location_photo: str | None = None
    resolved_contents_photo: str | None = None

    if location_photo:
        src = INBOX_DIR / box_id / location_photo
        if src.exists():
            ext = src.suffix
            dest = PHOTOS_DIR / f"{box_id}_location{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            resolved_location_photo = str(dest)

    if contents_photo:
        src = INBOX_DIR / box_id / contents_photo
        if src.exists():
            ext = src.suffix
            dest = PHOTOS_DIR / f"{box_id}_contents{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            resolved_contents_photo = str(dest)

    stash.db.save_box(
        box_id,
        location,
        items,
        location_photo=resolved_location_photo,
        contents_photo=resolved_contents_photo,
    )

    n = len(items)
    parts = [f"Saved {n} item{'s' if n != 1 else ''} to {box_id} ({location})."]
    if resolved_location_photo or resolved_contents_photo:
        parts.append("Photos moved to photos/.")

    warnings = []
    if location_photo and not resolved_location_photo:
        warnings.append(f"Warning: location photo '{location_photo}' not found in inbox/{box_id}/")
    if contents_photo and not resolved_contents_photo:
        warnings.append(f"Warning: contents photo '{contents_photo}' not found in inbox/{box_id}/")
    parts.extend(warnings)

    return " ".join(parts)


@mcp.tool()
def get_box(box_id: str) -> str:
    """Retrieve all items stored for a given box.

    Args:
        box_id: Unique identifier for the box (e.g. SHED-01).
    """
    stash.db.init_db()
    result = stash.db.get_box(box_id)
    return json.dumps(result, indent=2)


if __name__ == "__main__":
    mcp.run()
