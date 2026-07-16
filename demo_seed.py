"""Seed the DB with fake inventory data for demo purposes."""

import stash.db as db

BOXES = [
    {
        "box_id": "SHED-01",
        "location": "shed, top shelf",
        "items": [
            {"name": "power bank", "category": "electronics", "quantity": 1, "confidence": "confirmed"},
            {"name": "HDMI cable", "category": "electronics", "quantity": 2, "confidence": "confirmed"},
            {"name": "USB hub", "category": "electronics", "quantity": 1, "confidence": "confirmed"},
            {"name": "extension cord", "category": "tools", "quantity": 1, "confidence": "confirmed"},
            {"name": "duct tape", "category": "tools", "quantity": 1, "confidence": "confirmed"},
        ],
    },
    {
        "box_id": "SHED-02",
        "location": "shed, bottom shelf",
        "items": [
            {"name": "camping stove", "category": "camping", "quantity": 1, "confidence": "confirmed"},
            {"name": "sleeping bag", "category": "camping", "quantity": 2, "confidence": "confirmed"},
            {"name": "headlamp", "category": "camping", "quantity": 3, "confidence": "confirmed"},
            {"name": "tent pegs", "category": "camping", "quantity": 1, "confidence": "confirmed", "notes": "bag of assorted sizes"},
            {"name": "tarp", "category": "camping", "quantity": 1, "confidence": "confirmed"},
        ],
    },
    {
        "box_id": "ATTIC-01",
        "location": "attic, north wall",
        "items": [
            {"name": "Christmas lights", "category": "seasonal", "quantity": 4, "confidence": "confirmed"},
            {"name": "artificial Christmas tree", "category": "seasonal", "quantity": 1, "confidence": "confirmed"},
            {"name": "box of ornaments", "category": "seasonal", "quantity": 1, "confidence": "confirmed"},
            {"name": "wrapping paper rolls", "category": "seasonal", "quantity": 1, "confidence": "confirmed"},
        ],
    },
    {
        "box_id": "ATTIC-02",
        "location": "attic, south wall",
        "items": [
            {"name": "drill", "category": "tools", "quantity": 1, "confidence": "confirmed"},
            {"name": "drill bits set", "category": "tools", "quantity": 1, "confidence": "confirmed"},
            {"name": "level", "category": "tools", "quantity": 1, "confidence": "confirmed"},
            {"name": "measuring tape", "category": "tools", "quantity": 2, "confidence": "confirmed"},
            {"name": "box of assorted screws", "category": "tools", "quantity": 1, "confidence": "confirmed"},
            {"name": "stud finder", "category": "tools", "quantity": 1, "confidence": "uncertain", "notes": "possibly broken"},
        ],
    },
]


def main():
    print("Initializing DB...")
    db.init_db()

    for box in BOXES:
        print(f"Seeding {box['box_id']} ({len(box['items'])} items)...", end=" ", flush=True)
        result = db.save_box(
            box_id=box["box_id"],
            location=box["location"],
            items=box["items"],
        )
        print(f"saved {result['saved']} items")

    print("\nDone. Run: python web_app.py")
    print("Then open: http://localhost:8000")
    print("\nTry searching:")
    print("  - do I have a power bank")
    print("  - camping gear")
    print("  - Christmas decorations")
    print("  - screwdriver (should say nothing found)")


if __name__ == "__main__":
    main()
