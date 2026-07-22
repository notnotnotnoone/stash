"""Seed the DB with a procedurally-generated ~2500-item inventory, for testing
projection/clustering/token-budget behavior at a scale the hand-written
demo_seed.py (~20 items) and demo_seed_large.py (~250-500 items) don't reach.

Deletes stash.db first, same as the other two demo_seed_*.py scripts. Not a
templating framework — just enough repetition (name x color/material, looped
across boxes) to hit realistic scale.
"""

from pathlib import Path

import stash.db as db

DB_FILE = Path(__file__).parent / "stash.db"

# Each entry: (tag, [item name templates]). "{c}" is filled from COLORS,
# "{m}" from MATERIALS — a template uses at most one of the two.
CATEGORIES = [
    ("tools", ["{c} hammer", "{m} wrench set", "{c} screwdriver", "{m} pliers", "{c} tape measure"]),
    ("electronics", ["{c} HDMI cable", "{c} power bank", "{m} USB hub", "{c} extension cord", "{c} charger"]),
    ("camping", ["{c} sleeping bag", "{m} tent stake set", "{c} camping stove", "{c} headlamp", "{m} tarp"]),
    ("seasonal", ["{c} string lights", "{m} ornament box", "{c} wrapping paper roll", "{c} wreath"]),
    ("clothing", ["{c} shirt", "{m} jacket", "{c} pair of pants", "{c} sweater", "{m} scarf"]),
    ("kitchen", ["{m} mixing bowl set", "{c} cutting board", "{m} pot and pan set", "{c} storage container set"]),
    ("sports", ["{c} basketball", "{m} yoga mat", "{c} dumbbell set", "{c} bicycle helmet"]),
    ("office", ["{c} desk lamp", "{m} file folder box", "{c} stapler", "{m} desk organizer"]),
    ("toys", ["{c} board game", "{m} building block set", "{c} puzzle box"]),
    ("books", ["{m} book box"]),
]

COLORS = ["black", "white", "red", "blue", "green", "yellow", "orange", "gray", "silver", "brown"]
MATERIALS = ["plastic", "steel", "aluminum", "wood", "leather", "nylon", "canvas", "rubber"]

TARGET_ITEM_COUNT = 2500
ITEMS_PER_BOX = 25

# Storage locations items are distributed across, cycled by box index.
LOCATIONS = [
    "shed", "garage", "attic", "basement", "closet", "storage unit",
]


def _make_item(index: int, template: str, tag: str) -> dict:
    color = COLORS[index % len(COLORS)]
    material = MATERIALS[index % len(MATERIALS)]
    name = template.format(c=color, m=material)
    # Alternate confidence above/below the 0.8 CONFIDENCE_GATE so the mega
    # dataset exercises both the embedded and the recorded-but-excluded path,
    # same intent as demo_seed_large.py's "roughly half" comment.
    attr_confidence = 0.9 if index % 2 == 0 else 0.6
    attr_key = "color" if "{c}" in template else "material"
    attr_value = color if "{c}" in template else material
    return {
        "name": name,
        "tags": [{"tag": tag, "confidence": 0.9}],
        "attributes": [{"key": attr_key, "value": attr_value, "confidence": attr_confidence}],
        "quantity": 1 + (index % 3),
    }


def _build_boxes() -> list[dict]:
    templates = [(tag, tmpl) for tag, tmpls in CATEGORIES for tmpl in tmpls]
    boxes = []
    item_index = 0
    box_index = 0
    while item_index < TARGET_ITEM_COUNT:
        location = LOCATIONS[box_index % len(LOCATIONS)]
        box_id = f"{location.upper().replace(' ', '')}-{box_index // len(LOCATIONS) + 1:02d}"
        items = []
        for _ in range(ITEMS_PER_BOX):
            tag, tmpl = templates[item_index % len(templates)]
            items.append(_make_item(item_index, tmpl, tag))
            item_index += 1
            if item_index >= TARGET_ITEM_COUNT:
                break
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
          "(this calls the real embedding API once per item and will take a while)...")
    result = db.seed_boxes(BOXES)
    print(f"\nSaved {result['items']} items across {result['boxes']} boxes.")
    print("\nDone. Run: python web_app.py")


if __name__ == "__main__":
    main()
