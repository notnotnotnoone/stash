"""Seed the DB with fake inventory data for demo purposes.

Deletes stash.db first — this is disposable demo data, not something to
migrate. Re-run any time you want a clean slate.

Uses pre-computed embeddings from demo_embeddings.json so no OpenAI API key
is needed to seed the demo.
"""

import json
from pathlib import Path

import stash.db as db

DB_FILE = Path(__file__).resolve().parent.parent / "stash.db"
EMBEDDINGS_FILE = Path(__file__).parent / "demo_embeddings.json"

BOXES = [
    {
        "box_id": "SHED-01",
        "location": "shed, top shelf",
        "items": [
            {
                "name": "power bank",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.9},
                ],
                "quantity": 1,
            },
            {
                "name": "HDMI cable",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.85},
                    {"key": "length", "value": "about 6 feet", "confidence": 0.7},
                ],
                "quantity": 2,
            },
            {
                "name": "USB hub",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.9},
                    {"key": "ports", "value": "4 ports", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "extension cord",
                "tags": [{"tag": "tools", "confidence": 0.8}, {"tag": "electronics", "confidence": 0.9}],
                "attributes": [
                    {"key": "color", "value": "orange", "confidence": 0.9},
                    {"key": "length", "value": "about 25 feet", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "duct tape",
                "tags": [{"tag": "tools", "confidence": 0.9}],
                "attributes": [
                    {"key": "color", "value": "silver", "confidence": 0.95},
                ],
                "quantity": 1,
            },
        ],
    },
    {
        "box_id": "SHED-02",
        "location": "shed, bottom shelf",
        "items": [
            {
                "name": "camping stove",
                "tags": [{"tag": "camping", "confidence": 0.95}],
                "attributes": [
                    {"key": "fuel_type", "value": "propane", "confidence": 0.7},
                    {"key": "color", "value": "black", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "sleeping bag",
                "tags": [{"tag": "camping", "confidence": 0.95}],
                "attributes": [
                    {"key": "color", "value": "green", "confidence": 0.9},
                    {"key": "material", "value": "synthetic fill", "confidence": 0.65},
                ],
                "quantity": 2,
            },
            {
                # It is genuinely all three — this item is the reason tags
                # replaced categories. Filed under camping alone, a
                # "flashlight" query would miss it.
                "name": "headlamp",
                "tags": [
                    {"tag": "camping", "confidence": 0.9},
                    {"tag": "electronics", "confidence": 0.85},
                    {"tag": "lighting", "confidence": 0.95},
                ],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.9},
                    {"key": "battery_type", "value": "AAA", "confidence": 0.6},
                ],
                "quantity": 3,
            },
            {
                "name": "tent pegs",
                "tags": [{"tag": "camping", "confidence": 0.9}],
                "attributes": [
                    {"key": "material", "value": "aluminum", "confidence": 0.7},
                ],
                "quantity": 1,
                "confidence": "uncertain",
                "notes": "bag of assorted sizes",
            },
            {
                "name": "tarp",
                "tags": [{"tag": "camping", "confidence": 0.85}],
                "attributes": [
                    {"key": "color", "value": "blue", "confidence": 0.95},
                    {"key": "material", "value": "polyethylene", "confidence": 0.6},
                ],
                "quantity": 1,
            },
        ],
    },
    {
        "box_id": "ATTIC-01",
        "location": "attic, north wall",
        "items": [
            {
                "name": "Christmas lights",
                "tags": [
                    {"tag": "seasonal", "confidence": 0.95},
                    {"tag": "lighting", "confidence": 0.9},
                    {"tag": "electronics", "confidence": 0.8},
                ],
                "attributes": [
                    {"key": "color", "value": "multicolor", "confidence": 0.85},
                    {"key": "length", "value": "about 50 feet", "confidence": 0.6},
                ],
                "quantity": 4,
            },
            {
                "name": "artificial Christmas tree",
                "tags": [{"tag": "seasonal", "confidence": 0.95}],
                "attributes": [
                    {"key": "height", "value": "about 6 feet", "confidence": 0.7},
                    {"key": "color", "value": "green", "confidence": 0.9},
                ],
                "quantity": 1,
            },
            {
                "name": "box of ornaments",
                "tags": [{"tag": "seasonal", "confidence": 0.9}],
                "attributes": [
                    {"key": "material", "value": "glass and plastic", "confidence": 0.6},
                ],
                "quantity": 1,
            },
            {
                "name": "wrapping paper rolls",
                "tags": [{"tag": "seasonal", "confidence": 0.9}],
                "attributes": [
                    {"key": "color", "value": "assorted", "confidence": 0.7},
                ],
                "quantity": 1,
            },
        ],
    },
    {
        "box_id": "ATTIC-02",
        "location": "attic, south wall",
        "items": [
            {
                "name": "drill",
                "tags": [{"tag": "tools", "confidence": 0.95}, {"tag": "electronics", "confidence": 0.7}],
                "attributes": [
                    {"key": "color", "value": "yellow", "confidence": 0.9},
                    {"key": "brand", "value": "DeWalt", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "drill bits set",
                "tags": [{"tag": "tools", "confidence": 0.9}],
                "attributes": [
                    {"key": "material", "value": "steel", "confidence": 0.8},
                ],
                "quantity": 1,
            },
            {
                "name": "level",
                "tags": [{"tag": "tools", "confidence": 0.9}],
                "attributes": [
                    {"key": "length", "value": "24 inches", "confidence": 0.75},
                    {"key": "color", "value": "yellow", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "measuring tape",
                "tags": [{"tag": "tools", "confidence": 0.9}],
                "attributes": [
                    {"key": "length", "value": "25 feet", "confidence": 0.85},
                ],
                "quantity": 2,
            },
            {
                "name": "box of assorted screws",
                "tags": [{"tag": "tools", "confidence": 0.85}],
                "attributes": [
                    {"key": "material", "value": "steel", "confidence": 0.7},
                ],
                "quantity": 1,
            },
            {
                "name": "stud finder",
                "tags": [{"tag": "tools", "confidence": 0.7}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.6},
                ],
                "quantity": 1,
                "confidence": "uncertain",
                "notes": "possibly broken",
            },
        ],
    },
    {
        # Reproduces the core design case: three near-identical shirts that
        # differ in exactly the ways that matter (color, damage type). See
        # OVERHAUL_PLAN.md measurement #2 — geometry alone gets this wrong.
        "box_id": "ATTIC-03",
        "location": "attic, east wall",
        "items": [
            {
                "name": "shirt",
                "tags": [
                    {"tag": "clothing", "confidence": 0.98},
                    {"tag": "damaged", "confidence": 0.85},
                ],
                "attributes": [
                    {"key": "color", "value": "green", "confidence": 0.99},
                    {"key": "damage", "value": "burn mark on sleeve", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "shirt",
                "tags": [
                    {"tag": "clothing", "confidence": 0.98},
                    {"tag": "damaged", "confidence": 0.80},
                ],
                "attributes": [
                    {"key": "color", "value": "green", "confidence": 0.99},
                    {"key": "damage", "value": "spill mark on shoulder", "confidence": 0.80},
                    {"key": "logo", "value": "text reading \"Shell\"", "confidence": 0.60},
                ],
                "quantity": 1,
            },
            {
                "name": "shirt",
                "tags": [
                    {"tag": "clothing", "confidence": 0.98},
                    {"tag": "damaged", "confidence": 0.85},
                ],
                "attributes": [
                    {"key": "color", "value": "blue", "confidence": 0.99},
                    {"key": "damage", "value": "burn mark on sleeve", "confidence": 0.85},
                ],
                "quantity": 1,
            },
        ],
    },
]


def main():
    # Operate on the ACTIVE database (stash.db.DB_PATH), not the hardcoded file:
    # the test suite repoints DB_PATH at a temp file, and the old code deleted
    # the user's real stash.db in that case while seeding the temp one.
    # CLI behavior is unchanged (default DB_PATH is this folder's stash.db).
    target = Path(db.DB_PATH)
    if target.exists():
        print(f"Deleting existing {target}...")
        target.unlink()

    print("Initializing DB...")
    db.init_db()

    # Load pre-computed embeddings
    if not EMBEDDINGS_FILE.exists():
        raise RuntimeError(
            f"Missing {EMBEDDINGS_FILE}. Run: python -m demo.generate_demo_embeddings"
        )
    
    with open(EMBEDDINGS_FILE) as f:
        embeddings = json.load(f)
    
    print(f"Loaded {len(embeddings)} pre-computed embeddings")

    for box in BOXES:
        tag_summary = sorted({t["tag"] for item in box["items"] for t in item["tags"]})
        print(f"Seeding {box['box_id']} ({len(box['items'])} items) — tags: {', '.join(tag_summary)}")
        
        db.save_box_with_embeddings(
            box_id=box["box_id"],
            location=box["location"],
            items=box["items"],
            embeddings=embeddings,
        )
    
    result = db.counts()
    print(f"\nSaved {result['items']} items across {result['boxes']} boxes.")

    print("\nDone. Run: uv run web_app.py")
    print("Then open: http://localhost:47821")
    print("\nTry searching:")
    print("  - do I have a power bank")
    print("  - camping gear")
    print("  - Christmas decorations")
    print("  - do I have a flashlight (headlamp should show up)")
    print("  - green shirt with a burn mark")
    print("  - screwdriver (should say nothing found)")


if __name__ == "__main__":
    main()
