"""Seed the DB with a ~2500-item inventory, for testing projection/clustering/
token-budget behavior at a scale the hand-written demo_seed.py (~20 items) and
demo_seed_large.py (~250-500 items) don't reach.

Item names come from mega_items.json (a flat JSON array of {"name", "tag"}
objects) rather than being generated here — a template generator produced too
many near-duplicate names (see git history), and hand-writing 2500 realistic
names isn't worth doing by hand. Generate that file with any LLM and drop it
next to this script before running.

Deletes stash.db first, same as the other two demo_seed_*.py scripts.
"""

import json
from pathlib import Path

import stash.db as db

DB_FILE = Path(__file__).resolve().parent.parent / "stash.db"
ITEMS_FILE = Path(__file__).parent / "mega_items.json"

COLORS = ["black", "white", "red", "blue", "green", "yellow", "orange", "gray", "silver", "brown"]
MATERIALS = ["plastic", "steel", "aluminum", "wood", "leather", "nylon", "canvas", "rubber"]

ITEMS_PER_BOX = 25

# Storage locations items are distributed across, cycled by box index.
LOCATIONS = [
    "shed", "garage", "attic", "basement", "closet", "storage unit",
]


def _load_items() -> list[dict]:
    if not ITEMS_FILE.exists():
        raise FileNotFoundError(
            f"{ITEMS_FILE.name} not found next to demo_seed_mega.py. Generate it with an LLM "
            "(a flat JSON array of {\"name\": ..., \"tag\": ...} objects) and save it there."
        )
    return json.loads(ITEMS_FILE.read_text(encoding="utf-8"))


def _make_item(index: int, name: str, tag: str) -> dict:
    # Attribute is decorative (not derived from the name) — it only exists to exercise the
    # CONFIDENCE_GATE embedded/excluded split, same intent as demo_seed_large.py's "roughly
    # half" comment. Alternates color/material and cycles through both lists by item index.
    use_color = index % 2 == 0
    attr_key = "color" if use_color else "material"
    attr_value = COLORS[index % len(COLORS)] if use_color else MATERIALS[index % len(MATERIALS)]
    attr_confidence = 0.9 if index % 2 == 0 else 0.6
    return {
        "name": name,
        "tags": [{"tag": tag, "confidence": 0.9}],
        "attributes": [{"key": attr_key, "value": attr_value, "confidence": attr_confidence}],
        "quantity": 1 + (index % 3),
    }


def _build_boxes() -> list[dict]:
    raw_items = _load_items()
    boxes = []
    item_index = 0
    box_index = 0
    while item_index < len(raw_items):
        location = LOCATIONS[box_index % len(LOCATIONS)]
        box_id = f"{location.upper().replace(' ', '')}-{box_index // len(LOCATIONS) + 1:02d}"
        items = []
        for _ in range(ITEMS_PER_BOX):
            if item_index >= len(raw_items):
                break
            entry = raw_items[item_index]
            items.append(_make_item(item_index, entry["name"], entry["tag"]))
            item_index += 1
        boxes.append({"box_id": box_id, "location": f"{location}, section {box_index + 1}", "items": items})
        box_index += 1
    return boxes


BOXES = _build_boxes()


def main():
    if DB_FILE.exists():
        print(f"Deleting existing {DB_FILE}...")
        DB_FILE.unlink()

    print("Initializing DB...")
    db.init_db()

    print(f"Seeding {len(BOXES)} boxes, ~{sum(len(b['items']) for b in BOXES)} items "
          f"(embedding calls batched {db.EMBED_BATCH_SIZE} at a time)...")
    result = db.seed_boxes_batched(BOXES)
    print(f"\nSaved {result['items']} items across {result['boxes']} boxes.")
    print("\nDone. Run: python web_app.py")


if __name__ == "__main__":
    main()
