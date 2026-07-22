# Ingestion Upload Page + Dev Demo-DB Loader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a thin photo-upload page (writes straight to `inbox/{box_id}/`, no AI calls) and a guarded, dev-only "reset to demo data" button to the existing FastAPI + Vite/React app, per `docs/superpowers/specs/2026-07-21-ingest-upload-and-demo-loader-design.md`.

**Architecture:** Two new FastAPI endpoints plus one text-serving endpoint are added to `web_app.py`. `stash/db.py` gains three small functions (`counts`, `clear_all`, `seed_boxes`) that the two existing demo-seed scripts and a new `demo_seed_mega.py` are refactored to share with a new `/dev/load-demo` endpoint. The frontend has no router today, so the two new pages are selected in `main.tsx` by query string (`?upload=1`, `?dev=1`) rather than adding a routing library; each page's business logic (confirm-text gating, clipboard copy) is extracted into a plain `lib/*.ts` module so it's testable under the project's existing node-environment Vitest setup (no DOM/RTL available).

**Tech Stack:** FastAPI (Python), pytest + `fastapi.testclient.TestClient`, React 19 + TypeScript, Vitest (node environment, no DOM).

## Global Constraints

- No DB writes, vision calls, or LLM calls from the ingestion upload path (spec Part A).
- `/dev/load-demo` must refuse and make zero changes if any box currently exists and `confirm` is not exactly `true` (spec Part B guardrails).
- The frontend's `confirm: true` may only be sent after the user types the literal word `DELETE`; a click alone is never sufficient.
- The dev view (button, counts, confirm flow) must only be reachable via `?dev=1` — never exposed in the normal query UI.
- No new frontend router/dependency — query-param view switching only, matching the existing single-page `App.tsx`.
- Filenames written by `/ingest-upload` must match `INGESTION_PROMPT.md`'s convention: `location.jpg`, and `contents.jpg` or `contents_1.jpg`, `contents_2.jpg`, ... (extension follows the uploaded file, not hardcoded to `.jpg`).
- `demo_seed.py` and `demo_seed_large.py` keep their current CLI behavior (delete `stash.db` file, then seed) — only their internal seeding loop is extracted, not their external behavior.

---

### Task 1: `stash/db.py` — counts, clear_all, seed_boxes

**Files:**
- Modify: `stash/db.py` (add functions after `save_box`, i.e. after line 237)
- Test: `tests/test_db.py` (add tests at end of file)

**Interfaces:**
- Produces: `stash.db.counts() -> dict` returning `{"boxes": int, "items": int}`.
- Produces: `stash.db.clear_all() -> None` — deletes every row from `items` and `item_embeddings`, leaves schema and file in place.
- Produces: `stash.db.seed_boxes(boxes: list[dict]) -> dict` — calls `save_box(box_id=..., location=..., items=...)` for each entry in `boxes` (same dict shape as `demo_seed.BOXES`: `{"box_id": str, "location": str, "items": list[dict]}`), returns `{"boxes": len(boxes), "items": <sum of each save_box's "saved">}`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db.py`:

```python
def test_counts_on_empty_db(db_path: Path) -> None:
    import stash.db as db_module

    db_module.init_db()
    assert db_module.counts() == {"boxes": 0, "items": 0}


def test_counts_reflects_saved_boxes(db_path: Path) -> None:
    import stash.db as db_module

    db_module.init_db()
    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("SHED-01", "shed", [{"name": "hammer"}, {"name": "nails"}])
        db_module.save_box("ATTIC-01", "attic", [{"name": "lights"}])

    assert db_module.counts() == {"boxes": 2, "items": 3}


def test_clear_all_removes_items_and_embeddings_but_keeps_schema(db_path: Path) -> None:
    import stash.db as db_module

    db_module.init_db()
    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        db_module.save_box("SHED-01", "shed", [{"name": "hammer"}])

    db_module.clear_all()

    assert db_module.counts() == {"boxes": 0, "items": 0}
    # Schema still there — init_db can run again without error, and get_box
    # on the now-empty box returns the empty shape rather than erroring.
    assert db_module.get_box("SHED-01") == {"box_id": "SHED-01", "items": []}


def test_seed_boxes_saves_each_box_and_reports_totals(db_path: Path) -> None:
    import stash.db as db_module

    db_module.init_db()
    boxes = [
        {"box_id": "SHED-01", "location": "shed", "items": [{"name": "hammer"}, {"name": "nails"}]},
        {"box_id": "ATTIC-01", "location": "attic", "items": [{"name": "lights"}]},
    ]

    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        result = db_module.seed_boxes(boxes)

    assert result == {"boxes": 2, "items": 3}
    assert db_module.counts() == {"boxes": 2, "items": 3}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db.py -k "counts or clear_all or seed_boxes" -v`
Expected: FAIL with `AttributeError: module 'stash.db' has no attribute 'counts'` (and similarly for the other two).

- [ ] **Step 3: Implement the three functions**

Add to `stash/db.py` immediately after `save_box` (after the closing of the function at line 237, before `def get_box`):

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db.py -k "counts or clear_all or seed_boxes" -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add stash/db.py tests/test_db.py
git commit -m "feat: add counts, clear_all, seed_boxes to stash.db"
```

---

### Task 2: Refactor demo_seed.py and demo_seed_large.py to use seed_boxes

**Files:**
- Modify: `demo_seed.py:273-303` (the `main()` function)
- Modify: `demo_seed_large.py`'s `main()` function (same shape, find via `grep -n "^def main" demo_seed_large.py`)

**Interfaces:**
- Consumes: `stash.db.seed_boxes(boxes: list[dict]) -> dict` from Task 1.
- No new interfaces produced — `BOXES` (already module-level in both files) becomes what Task 3 and Task 6 import.

- [ ] **Step 1: Replace demo_seed.py's per-box loop**

Current `main()` (lines 273-303 of `demo_seed.py`):

```python
def main():
    if DB_FILE.exists():
        print(f"Deleting existing {DB_FILE}...")
        DB_FILE.unlink()

    print("Initializing DB...")
    db.init_db()

    for box in BOXES:
        print(f"Seeding {box['box_id']} ({len(box['items'])} items)...", end=" ", flush=True)
        result = db.save_box(
            box_id=box["box_id"],
            location=box["location"],
            items=box["items"],
        )
        tag_summary = sorted({t["tag"] for item in box["items"] for t in item["tags"]})
        print(f"saved {result['saved']} items — tags: {', '.join(tag_summary)}")

    print("\nDone. Run: python web_app.py")
    ...
```

Replace the `for box in BOXES:` loop with a call to `seed_boxes`, keeping the per-box tag-summary print by iterating `BOXES` separately for display only:

```python
def main():
    if DB_FILE.exists():
        print(f"Deleting existing {DB_FILE}...")
        DB_FILE.unlink()

    print("Initializing DB...")
    db.init_db()

    for box in BOXES:
        tag_summary = sorted({t["tag"] for item in box["items"] for t in item["tags"]})
        print(f"Seeding {box['box_id']} ({len(box['items'])} items) — tags: {', '.join(tag_summary)}")

    result = db.seed_boxes(BOXES)
    print(f"\nSaved {result['items']} items across {result['boxes']} boxes.")

    print("\nDone. Run: python web_app.py")
    print("Then open: http://localhost:8000")
    print("\nTry searching:")
    print("  - do I have a power bank")
    print("  - camping gear")
    print("  - Christmas decorations")
    print("  - do I have a flashlight (headlamp should show up)")
    print("  - green shirt with a burn mark")
    print("  - screwdriver (should say nothing found)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Apply the equivalent change to demo_seed_large.py**

Run `grep -n "^def main" -A 20 demo_seed_large.py` to see its exact `main()` body, then apply the same transformation: keep the file-delete + `init_db()` + trailing print block unchanged, replace the per-box `db.save_box(...)` loop with `result = db.seed_boxes(BOXES)` plus a per-box tag-summary print loop for display, same as Step 1.

- [ ] **Step 3: Manually verify both scripts still run**

Run: `python demo_seed.py`
Expected: Output ends with `Saved 20 items across 5 boxes.` (5 boxes × item counts from the literal `BOXES` list) followed by the existing "Done." block, and `stash.db` exists afterward.

Run: `python demo_seed_large.py`
Expected: Similar output with `demo_seed_large.py`'s box/item totals (250-500 items).

- [ ] **Step 4: Commit**

```bash
git add demo_seed.py demo_seed_large.py
git commit -m "refactor: extract demo seed scripts' save loop into stash.db.seed_boxes"
```

---

### Task 3: demo_seed_mega.py — procedural ~2500-item generator

**Files:**
- Create: `demo_seed_mega.py`

**Interfaces:**
- Consumes: `stash.db.seed_boxes` (Task 1), same `BOXES` shape as `demo_seed.py`.
- Produces: module-level `BOXES: list[dict]` (same shape: `{"box_id", "location", "items"}`), importable by Task 6's `/dev/load-demo` endpoint.

Kept deliberately simple per explicit direction during design review: a flat list of `(category, name templates)` pairs combined with a small color/material pool, looped across boxes until ~2500 items — no templating framework, no new abstraction.

- [ ] **Step 1: Write the generator**

```python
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
```

- [ ] **Step 2: Verify the generator produces the right shape without hitting the network**

Run: `python -c "import demo_seed_mega as m; print(len(m.BOXES), sum(len(b['items']) for b in m.BOXES))"`
Expected: prints two integers; the second (total item count) is between 2490 and 2500 (loop stops once `TARGET_ITEM_COUNT` is reached, so the last box may be short of `ITEMS_PER_BOX`).

- [ ] **Step 3: Commit**

```bash
git add demo_seed_mega.py
git commit -m "feat: add demo_seed_mega.py, a procedural ~2500-item dataset"
```

---

### Task 4: `POST /ingest-upload` and `GET /ingestion-prompt`

**Files:**
- Modify: `web_app.py` (add near the other endpoints, e.g. after `/projection-status` at line 587)
- Test: `tests/test_ingest_upload.py` (new file)

**Interfaces:**
- Produces: `POST /ingest-upload` — multipart form fields `box_id` (str) plus one or more file fields; recognized file field names are `location`, `contents`, `contents_1`, `contents_2`, ... (any `contents_N` for N >= 1). Returns `{"box_id": str, "saved_files": [str, ...]}` (relative paths under `inbox/`) on success, 400 with `{"detail": "..."}` if `box_id` is missing/blank or no recognized photo field was sent.
- Produces: `GET /ingestion-prompt` — `text/plain` body containing the prompt text (the contents of the fenced code block in `INGESTION_PROMPT.md`), 500 if the file is missing or has no fenced block.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_ingest_upload.py`:

```python
"""Tests for POST /ingest-upload and GET /ingestion-prompt.

Uses tmp_path for the inbox directory (monkeypatched onto web_app) so no test
writes into the real repo's inbox/. No DB or embedding calls are involved --
this endpoint never touches stash.db.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    import web_app

    monkeypatch.setattr(web_app, "INBOX_DIR", tmp_path / "inbox")
    with TestClient(web_app.app) as c:
        yield c


def test_ingest_upload_writes_location_and_contents(client: TestClient, tmp_path: Path) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": "SHED-05"},
        files={
            "location": ("loc.jpg", b"fake-location-bytes", "image/jpeg"),
            "contents": ("con.jpg", b"fake-contents-bytes", "image/jpeg"),
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["box_id"] == "SHED-05"
    assert sorted(body["saved_files"]) == ["location.jpg", "contents.jpg"]

    box_dir = tmp_path / "inbox" / "SHED-05"
    assert (box_dir / "location.jpg").read_bytes() == b"fake-location-bytes"
    assert (box_dir / "contents.jpg").read_bytes() == b"fake-contents-bytes"


def test_ingest_upload_supports_numbered_contents(client: TestClient, tmp_path: Path) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": "ATTIC-02"},
        files={
            "contents_1": ("a.png", b"one", "image/png"),
            "contents_2": ("b.png", b"two", "image/png"),
        },
    )
    assert resp.status_code == 200
    box_dir = tmp_path / "inbox" / "ATTIC-02"
    assert (box_dir / "contents_1.png").read_bytes() == b"one"
    assert (box_dir / "contents_2.png").read_bytes() == b"two"


def test_ingest_upload_rejects_missing_box_id(client: TestClient) -> None:
    resp = client.post(
        "/ingest-upload",
        data={"box_id": ""},
        files={"location": ("loc.jpg", b"x", "image/jpeg")},
    )
    assert resp.status_code == 400


def test_ingest_upload_rejects_no_photos(client: TestClient) -> None:
    resp = client.post("/ingest-upload", data={"box_id": "SHED-05"}, files={})
    assert resp.status_code == 400


def test_ingestion_prompt_returns_prompt_text(client: TestClient) -> None:
    resp = client.get("/ingestion-prompt")
    assert resp.status_code == 200
    assert "inventory assistant" in resp.text
    assert resp.headers["content-type"].startswith("text/plain")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_ingest_upload.py -v`
Expected: FAIL — `404 Not Found` for every request (routes don't exist yet), or `AttributeError` for `web_app.INBOX_DIR` not existing.

- [ ] **Step 3: Implement the endpoints**

Add imports at the top of `web_app.py` (near the existing `from fastapi import FastAPI` on line 28):

```python
from fastapi import FastAPI, File, Form, UploadFile
```

Add a module-level constant near `BASE_DIR = Path(__file__).parent` (line 52):

```python
INBOX_DIR = BASE_DIR / "inbox"
```

And update the startup handler (line 83-87) to use it instead of the bare relative path, so both agree on the same directory:

```python
@app.on_event("startup")
async def startup():
    Path("photos").mkdir(exist_ok=True)
    INBOX_DIR.mkdir(exist_ok=True)
    stash.db.init_db()
```

Add the two endpoints after `/projection-status` (after line 587, before `@app.get("/items")`):

```python
@app.post("/ingest-upload")
async def ingest_upload(
    box_id: str = Form(...),
    location: UploadFile | None = File(None),
    contents: UploadFile | None = File(None),
    contents_1: UploadFile | None = File(None),
    contents_2: UploadFile | None = File(None),
    contents_3: UploadFile | None = File(None),
) -> JSONResponse:
    """Writes uploaded photos straight to inbox/{box_id}/ using the naming
    convention INGESTION_PROMPT.md expects. No DB write, no vision call --
    this only replaces the manual file-drop step; ingestion review still
    happens in Claude Desktop. See ANTI_CREEP.md's non-goals."""
    box_id = box_id.strip()
    if not box_id:
        return JSONResponse({"detail": "box_id is required"}, status_code=400)

    uploads = {
        "location": location,
        "contents": contents,
        "contents_1": contents_1,
        "contents_2": contents_2,
        "contents_3": contents_3,
    }
    provided = {name: f for name, f in uploads.items() if f is not None and f.filename}
    if not provided:
        return JSONResponse({"detail": "at least one photo file is required"}, status_code=400)

    box_dir = INBOX_DIR / box_id
    box_dir.mkdir(parents=True, exist_ok=True)

    saved_files = []
    for field_name, upload in provided.items():
        ext = Path(upload.filename).suffix or ".jpg"
        dest_name = f"{field_name}{ext}"
        dest_path = box_dir / dest_name
        dest_path.write_bytes(await upload.read())
        saved_files.append(dest_name)

    return JSONResponse({"box_id": box_id, "saved_files": saved_files})


@app.get("/ingestion-prompt")
def ingestion_prompt() -> Response:
    """Serves INGESTION_PROMPT.md's fenced prompt block as plain text, so the
    frontend's Copy button doesn't duplicate the prompt text at build time."""
    path = BASE_DIR / "INGESTION_PROMPT.md"
    text = path.read_text(encoding="utf-8")
    fence_start = text.find("```\n")
    fence_end = text.find("```", fence_start + 4)
    if fence_start == -1 or fence_end == -1:
        return Response("INGESTION_PROMPT.md has no fenced prompt block", status_code=500)
    prompt_text = text[fence_start + 4 : fence_end]
    return Response(prompt_text, media_type="text/plain")
```

Add `Response` to the existing `fastapi.responses` import on line 29:

```python
from fastapi.responses import JSONResponse, Response, StreamingResponse
```

(`contents_1`/`contents_2`/`contents_3` as fixed named parameters keeps the endpoint signature simple and matches `INGESTION_PROMPT.md`'s stated convention of location + contents (or contents_1, contents_2, ...) — three numbered slots comfortably covers the "multiple shots" case without accepting an unbounded field list.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_ingest_upload.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add web_app.py tests/test_ingest_upload.py
git commit -m "feat: add POST /ingest-upload and GET /ingestion-prompt"
```

---

### Task 5: `POST /dev/load-demo`

**Files:**
- Modify: `web_app.py` (add near the other endpoints; needs imports of the three demo seed modules)
- Test: `tests/test_dev_load_demo.py` (new file)

**Interfaces:**
- Consumes: `stash.db.counts()`, `stash.db.clear_all()`, `stash.db.seed_boxes()` (Task 1); `demo_seed.BOXES`, `demo_seed_large.BOXES`, `demo_seed_mega.BOXES` (Tasks 2-3).
- Produces: `POST /dev/load-demo` — JSON body `{"dataset": "small" | "large" | "mega", "confirm": bool}`. Returns 409 with `{"detail": "...", "boxes": int, "items": int}` if boxes exist and `confirm` is not `true`. Returns 400 for an unrecognized `dataset` value. Otherwise 200 with `{"boxes": int, "items": int}` (the freshly-seeded counts).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dev_load_demo.py`:

```python
"""Tests for POST /dev/load-demo.

Uses a real temp sqlite db (monkeypatched stash.db.DB_PATH), same pattern as
tests/test_db.py, since this endpoint's whole job is counting/clearing/
reseeding real rows -- the heavily-mocked `client` fixture in
tests/test_web_app.py would defeat the point. stash.db.embed is patched so no
real OpenAI calls happen.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

FAKE_VECTOR = [0.0] * 1536


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import stash.db as db_module
    import web_app

    monkeypatch.setattr(db_module, "DB_PATH", tmp_path / "stash_test.db")
    monkeypatch.setattr(web_app, "INBOX_DIR", tmp_path / "inbox")
    with patch("stash.db.embed", return_value=FAKE_VECTOR):
        with TestClient(web_app.app) as c:
            yield c


def test_load_demo_succeeds_on_empty_db(client: TestClient) -> None:
    resp = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["boxes"] > 0
    assert body["items"] > 0


def test_load_demo_refuses_without_confirm_when_boxes_exist(client: TestClient) -> None:
    first = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert first.status_code == 200

    second = client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})
    assert second.status_code == 409
    body = second.json()
    assert body["boxes"] == first.json()["boxes"]
    assert body["items"] == first.json()["items"]


def test_load_demo_succeeds_with_confirm_when_boxes_exist(client: TestClient) -> None:
    client.post("/dev/load-demo", json={"dataset": "small", "confirm": False})

    resp = client.post("/dev/load-demo", json={"dataset": "large", "confirm": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["boxes"] > 0
    assert body["items"] > 0


def test_load_demo_rejects_unknown_dataset(client: TestClient) -> None:
    resp = client.post("/dev/load-demo", json={"dataset": "bogus", "confirm": True})
    assert resp.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dev_load_demo.py -v`
Expected: FAIL with `404 Not Found` (route doesn't exist yet).

- [ ] **Step 3: Implement the endpoint**

Add imports near the top of `web_app.py`, alongside `import stash.db` (line 33):

```python
import demo_seed
import demo_seed_large
import demo_seed_mega
```

Add a `Literal`-typed request model near `ChatRequest` (after line 576):

```python
class LoadDemoRequest(BaseModel):
    dataset: Literal["small", "large", "mega"]
    confirm: bool = False


_DEMO_DATASETS = {
    "small": demo_seed.BOXES,
    "large": demo_seed_large.BOXES,
    "mega": demo_seed_mega.BOXES,
}
```

Add the endpoint after `/ingestion-prompt` (Task 4):

```python
@app.post("/dev/load-demo")
def dev_load_demo(body: LoadDemoRequest) -> JSONResponse:
    """Dev-only reset-to-demo-data button's backend. Refuses to touch anything
    if real boxes already exist unless confirm=true -- the frontend only ever
    sends that after the user types DELETE (see ANTI_CREEP.md Part B
    guardrails). Never reachable from the normal query UI; the frontend gates
    this whole feature behind ?dev=1."""
    current = stash.db.counts()
    if current["boxes"] > 0 and not body.confirm:
        return JSONResponse(
            {
                "detail": "Boxes already exist. Pass confirm=true to overwrite.",
                "boxes": current["boxes"],
                "items": current["items"],
            },
            status_code=409,
        )

    stash.db.clear_all()
    result = stash.db.seed_boxes(_DEMO_DATASETS[body.dataset])
    return JSONResponse(result)
```

(`dataset` is already constrained to the three known literals by Pydantic's `Literal` type, so FastAPI returns a 422 for anything else before the handler body runs — this satisfies the "reject unknown dataset" test with a 4xx status. Update the test's expected status from 400 to 422 if this is the case; verify with the actual response in Step 4 and adjust `test_load_demo_rejects_unknown_dataset`'s assertion to match FastAPI's real behavior.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dev_load_demo.py -v`
Expected: PASS (4 tests). If `test_load_demo_rejects_unknown_dataset` fails because FastAPI returned 422 instead of 400, update that one assertion to `assert resp.status_code == 422` — this is Pydantic validation firing before the handler runs, which is the correct 4xx behavior, just a different code than a hand-written check would give.

- [ ] **Step 5: Commit**

```bash
git add web_app.py tests/test_dev_load_demo.py
git commit -m "feat: add POST /dev/load-demo with non-destructive-by-default guardrail"
```

---

### Task 6: Frontend lib — clipboard copy and delete-confirm gating

**Files:**
- Create: `frontend/src/lib/clipboard.ts`
- Create: `frontend/src/lib/clipboard.test.ts`
- Create: `frontend/src/lib/devConfirm.ts`
- Create: `frontend/src/lib/devConfirm.test.ts`

**Interfaces:**
- Produces: `copyText(text: string, writer?: (text: string) => Promise<void>) -> Promise<void>` — defaults `writer` to `navigator.clipboard.writeText`, but accepts an injected writer so tests don't need a DOM/clipboard API (the project's Vitest config runs `environment: "node"`, no `navigator`).
- Produces: `canConfirmDelete(typed: string) -> boolean` — `true` only when `typed === "DELETE"` (exact match, case-sensitive, no trimming — matches the spec's "types the literal word DELETE").

- [ ] **Step 1: Write the failing tests**

`frontend/src/lib/clipboard.test.ts`:

```typescript
import { describe, expect, it, vi } from "vitest";

import { copyText } from "@/lib/clipboard";

describe("copyText", () => {
  it("calls the provided writer with the given text", async () => {
    const writer = vi.fn().mockResolvedValue(undefined);
    await copyText("hello world", writer);
    expect(writer).toHaveBeenCalledWith("hello world");
  });

  it("propagates a writer rejection rather than swallowing it", async () => {
    const writer = vi.fn().mockRejectedValue(new Error("denied"));
    await expect(copyText("x", writer)).rejects.toThrow("denied");
  });
});
```

`frontend/src/lib/devConfirm.test.ts`:

```typescript
import { describe, expect, it } from "vitest";

import { canConfirmDelete, DELETE_CONFIRM_WORD } from "@/lib/devConfirm";

describe("canConfirmDelete", () => {
  it("is true only for an exact match of the confirm word", () => {
    expect(canConfirmDelete(DELETE_CONFIRM_WORD)).toBe(true);
    expect(canConfirmDelete("DELETE")).toBe(true);
  });

  it("is false for anything else, including near-misses", () => {
    expect(canConfirmDelete("")).toBe(false);
    expect(canConfirmDelete("delete")).toBe(false);
    expect(canConfirmDelete(" DELETE")).toBe(false);
    expect(canConfirmDelete("DELETE ")).toBe(false);
    expect(canConfirmDelete("DELET")).toBe(false);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/lib/clipboard.test.ts src/lib/devConfirm.test.ts`
Expected: FAIL — cannot find module `@/lib/clipboard` / `@/lib/devConfirm`.

- [ ] **Step 3: Implement both modules**

`frontend/src/lib/clipboard.ts`:

```typescript
/** Copies text to the clipboard. Takes an injectable writer so this is
 *  testable under the project's node-environment Vitest config, which has no
 *  `navigator` — production callers omit the second argument and get the
 *  real `navigator.clipboard.writeText`. */
export async function copyText(
  text: string,
  writer: (text: string) => Promise<void> = (t) => navigator.clipboard.writeText(t),
): Promise<void> {
  await writer(text);
}
```

`frontend/src/lib/devConfirm.ts`:

```typescript
/** The dev demo-loader's confirm gate: the "Load demo data" action stays
 *  disabled until the user types this exact word, per ANTI_CREEP.md Part B
 *  ("user types the word DELETE, not just clicks OK"). */
export const DELETE_CONFIRM_WORD = "DELETE";

export function canConfirmDelete(typed: string): boolean {
  return typed === DELETE_CONFIRM_WORD;
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/lib/clipboard.test.ts src/lib/devConfirm.test.ts`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/clipboard.ts frontend/src/lib/clipboard.test.ts frontend/src/lib/devConfirm.ts frontend/src/lib/devConfirm.test.ts
git commit -m "feat: add clipboard copy and delete-confirm gating lib functions"
```

---

### Task 7: Frontend api.ts additions

**Files:**
- Modify: `frontend/src/lib/api.ts`
- Modify: `frontend/vite.config.ts` (dev-proxy entries)

**Interfaces:**
- Consumes: `requestJson<T>` (existing, `frontend/src/lib/api.ts:26`).
- Produces: `uploadInbox(boxId: string, files: Record<string, File>) -> Promise<{box_id: string, saved_files: string[]}>`.
- Produces: `fetchIngestionPrompt() -> Promise<string>`.
- Produces: `loadDemo(dataset: "small" | "large" | "mega", confirm: boolean) -> Promise<{boxes: number, items: number}>` — on a 409 response, throws an `Error` whose `.message` is the server's `detail` string (reuse the existing HTTP-error branch's shape from `requestJson`, so the caller can show it directly).

- [ ] **Step 1: Add types**

Add to `frontend/src/types.ts` (end of file):

```typescript
export interface IngestUploadResponse {
  box_id: string;
  saved_files: string[];
}

export type DemoDataset = "small" | "large" | "mega";

export interface LoadDemoResponse {
  boxes: number;
  items: number;
}
```

- [ ] **Step 2: Add the three functions to api.ts**

Add near the bottom of `frontend/src/lib/api.ts`, after `fetchProjectionStatus` (before the SSE-parsing section):

```typescript
export async function uploadInbox(
  boxId: string,
  files: Record<string, File>,
): Promise<IngestUploadResponse> {
  const form = new FormData();
  form.append("box_id", boxId);
  for (const [field, file] of Object.entries(files)) {
    form.append(field, file);
  }
  return requestJson<IngestUploadResponse>("/ingest-upload", { method: "POST", body: form });
}

export async function fetchIngestionPrompt(): Promise<string> {
  const resp = await fetch("/ingestion-prompt");
  if (!resp.ok) {
    throw new Error(`${resp.status} ${resp.statusText} from /ingestion-prompt`);
  }
  return resp.text();
}

export async function loadDemo(dataset: DemoDataset, confirm: boolean): Promise<LoadDemoResponse> {
  return requestJson<LoadDemoResponse>("/dev/load-demo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dataset, confirm }),
  });
}
```

Add the corresponding type import at the top of `api.ts` (extend the existing `import type` on line 12):

```typescript
import type {
  ChatMessage,
  ChatStreamEvent,
  IngestUploadResponse,
  ItemsResponse,
  LoadDemoResponse,
  ProjectionStage,
  DemoDataset,
} from "@/types";
```

- [ ] **Step 3: Add dev-proxy entries so `npm run dev` reaches the new endpoints**

Modify `frontend/vite.config.ts`'s `server.proxy` block:

```typescript
  server: {
    proxy: {
      "/items": "http://127.0.0.1:47821",
      "/chat": "http://127.0.0.1:47821",
      "/photos": "http://127.0.0.1:47821",
      "/ingest-upload": "http://127.0.0.1:47821",
      "/ingestion-prompt": "http://127.0.0.1:47821",
      "/dev/load-demo": "http://127.0.0.1:47821",
    },
  },
```

- [ ] **Step 4: Typecheck**

Run: `cd frontend && npx tsc -b --noEmit`
Expected: no errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/api.ts frontend/src/types.ts frontend/vite.config.ts
git commit -m "feat: add frontend API wrappers for ingest-upload and dev/load-demo"
```

---

### Task 8: UploadPage component

**Files:**
- Create: `frontend/src/pages/UploadPage.tsx`
- Create: `frontend/src/styles/upload.css`

**Interfaces:**
- Consumes: `uploadInbox`, `fetchIngestionPrompt` (Task 7); `copyText` (Task 6).
- Produces: `export function UploadPage(): JSX.Element` — a self-contained page component with no props, matching how `main.tsx` will mount it in Task 10.

- [ ] **Step 1: Implement the component**

```tsx
import { useCallback, useState, type ChangeEvent, type FormEvent } from "react";

import { copyText } from "@/lib/clipboard";
import { fetchIngestionPrompt, uploadInbox } from "@/lib/api";
import "@/styles/upload.css";

type UploadStatus = { kind: "idle" } | { kind: "saving" } | { kind: "done"; savedFiles: string[] } | { kind: "error"; message: string };

export function UploadPage() {
  const [boxId, setBoxId] = useState("");
  const [locationFile, setLocationFile] = useState<File | null>(null);
  const [contentsFiles, setContentsFiles] = useState<File[]>([]);
  const [status, setStatus] = useState<UploadStatus>({ kind: "idle" });
  const [copyLabel, setCopyLabel] = useState("Copy ingestion prompt");

  const handleContentsChange = useCallback((e: ChangeEvent<HTMLInputElement>) => {
    setContentsFiles(Array.from(e.target.files ?? []));
  }, []);

  const handleSubmit = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const trimmed = boxId.trim();
      if (!trimmed || (!locationFile && contentsFiles.length === 0)) {
        setStatus({ kind: "error", message: "Box ID and at least one photo are required." });
        return;
      }

      const files: Record<string, File> = {};
      if (locationFile) files.location = locationFile;
      contentsFiles.forEach((file, i) => {
        files[contentsFiles.length === 1 ? "contents" : `contents_${i + 1}`] = file;
      });

      setStatus({ kind: "saving" });
      uploadInbox(trimmed, files)
        .then((resp) => setStatus({ kind: "done", savedFiles: resp.saved_files }))
        .catch((err: unknown) =>
          setStatus({ kind: "error", message: err instanceof Error ? err.message : "Upload failed." }),
        );
    },
    [boxId, locationFile, contentsFiles],
  );

  const handleCopyPrompt = useCallback(() => {
    fetchIngestionPrompt()
      .then((text) => copyText(text))
      .then(() => {
        setCopyLabel("Copied!");
        setTimeout(() => setCopyLabel("Copy ingestion prompt"), 2000);
      })
      .catch((err: unknown) => {
        setStatus({ kind: "error", message: err instanceof Error ? err.message : "Could not copy prompt." });
      });
  }, []);

  return (
    <div className="upload-page">
      <h1>Upload box photos</h1>
      <p className="upload-hint">
        Drops photos straight into <code>inbox/&#123;BOX_ID&#125;/</code>. This page never analyzes them —
        paste the ingestion prompt into Claude Desktop afterward to review and save the items.
      </p>

      <form onSubmit={handleSubmit} className="upload-form">
        <label className="upload-field">
          Box ID
          <input value={boxId} onChange={(e) => setBoxId(e.target.value)} placeholder="SHED-01" />
        </label>

        <label className="upload-field">
          Location photo
          <input type="file" accept="image/*" onChange={(e) => setLocationFile(e.target.files?.[0] ?? null)} />
        </label>

        <label className="upload-field">
          Contents photo(s)
          <input type="file" accept="image/*" multiple onChange={handleContentsChange} />
        </label>

        <button type="submit" disabled={status.kind === "saving"}>
          {status.kind === "saving" ? "Uploading…" : "Upload"}
        </button>
      </form>

      <button type="button" className="upload-copy-btn" onClick={handleCopyPrompt}>
        {copyLabel}
      </button>

      {status.kind === "done" && (
        <div className="upload-status upload-status-ok" role="status">
          Saved: {status.savedFiles.join(", ")}. Now paste the ingestion prompt into Claude Desktop and show
          it the photos.
        </div>
      )}
      {status.kind === "error" && (
        <div className="upload-status upload-status-error" role="alert">
          {status.message}
        </div>
      )}
    </div>
  );
}

export default UploadPage;
```

- [ ] **Step 2: Add styles**

`frontend/src/styles/upload.css` — reuse existing design tokens from `tokens.css` (same convention as `chat.css`/`panels.css`):

```css
.upload-page {
  max-width: 480px;
  margin: 48px auto;
  padding: 24px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  color: var(--txt);
}

.upload-hint {
  color: var(--txt-dim);
  font-size: 13px;
  margin-bottom: 16px;
}

.upload-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.upload-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}

.upload-copy-btn {
  margin-top: 16px;
}

.upload-status {
  margin-top: 16px;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
}

.upload-status-ok {
  background: var(--panel-2);
  color: var(--txt);
}

.upload-status-error {
  background: color-mix(in srgb, red 12%, var(--panel));
  color: var(--txt);
}
```

- [ ] **Step 3: Typecheck**

Run: `cd frontend && npx tsc -b --noEmit`
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/UploadPage.tsx frontend/src/styles/upload.css
git commit -m "feat: add UploadPage for ?upload=1"
```

---

### Task 9: DevPage component

**Files:**
- Create: `frontend/src/pages/DevPage.tsx`
- Create: `frontend/src/styles/dev.css`

**Interfaces:**
- Consumes: `fetchItems` (existing, `frontend/src/lib/api.ts:58`), `loadDemo` (Task 7), `canConfirmDelete`, `DELETE_CONFIRM_WORD` (Task 6).
- Produces: `export function DevPage(): JSX.Element` — self-contained, no props.

- [ ] **Step 1: Implement the component**

```tsx
import { useCallback, useEffect, useState } from "react";

import { fetchItems, loadDemo } from "@/lib/api";
import { canConfirmDelete, DELETE_CONFIRM_WORD } from "@/lib/devConfirm";
import type { DemoDataset } from "@/types";
import "@/styles/dev.css";

type LoadStatus = { kind: "idle" } | { kind: "loading" } | { kind: "done"; boxes: number; items: number } | { kind: "error"; message: string };

export function DevPage() {
  const [counts, setCounts] = useState<{ boxes: number; items: number } | null>(null);
  const [dataset, setDataset] = useState<DemoDataset>("small");
  const [typed, setTyped] = useState("");
  const [status, setStatus] = useState<LoadStatus>({ kind: "idle" });

  const refreshCounts = useCallback(() => {
    fetchItems().then((data) => setCounts({ boxes: data.boxes.length, items: data.items.length }));
  }, []);

  useEffect(() => {
    refreshCounts();
  }, [refreshCounts]);

  const handleLoad = useCallback(() => {
    const hasExisting = (counts?.boxes ?? 0) > 0;
    const confirm = hasExisting ? canConfirmDelete(typed) : true;
    if (hasExisting && !confirm) return;

    setStatus({ kind: "loading" });
    loadDemo(dataset, confirm)
      .then((resp) => {
        setStatus({ kind: "done", boxes: resp.boxes, items: resp.items });
        setTyped("");
        refreshCounts();
      })
      .catch((err: unknown) => {
        setStatus({ kind: "error", message: err instanceof Error ? err.message : "Load failed." });
      });
  }, [counts, dataset, typed, refreshCounts]);

  const hasExisting = (counts?.boxes ?? 0) > 0;
  const canSubmit = !hasExisting || canConfirmDelete(typed);

  return (
    <div className="dev-page">
      <h1>Dev tools</h1>
      <p className="dev-warning">
        Only reachable via <code>?dev=1</code>. Loading demo data erases the current inventory permanently.
      </p>

      <div className="dev-counts">
        {counts ? `Current: ${counts.boxes} boxes, ${counts.items} items` : "Loading current counts…"}
      </div>

      <label className="dev-field">
        Dataset
        <select value={dataset} onChange={(e) => setDataset(e.target.value as DemoDataset)}>
          <option value="small">small (~20 items)</option>
          <option value="large">large (~250-500 items)</option>
          <option value="mega">mega (~2500 items)</option>
        </select>
      </label>

      {hasExisting && (
        <label className="dev-field">
          Type {DELETE_CONFIRM_WORD} to erase {counts?.boxes} boxes / {counts?.items} items and reload:
          <input value={typed} onChange={(e) => setTyped(e.target.value)} />
        </label>
      )}

      <button type="button" disabled={!canSubmit || status.kind === "loading"} onClick={handleLoad}>
        {status.kind === "loading" ? "Loading…" : "Load demo data"}
      </button>

      {status.kind === "done" && (
        <div className="dev-status dev-status-ok" role="status">
          Loaded {status.items} items across {status.boxes} boxes.
        </div>
      )}
      {status.kind === "error" && (
        <div className="dev-status dev-status-error" role="alert">
          {status.message}
        </div>
      )}
    </div>
  );
}

export default DevPage;
```

- [ ] **Step 2: Add styles**

`frontend/src/styles/dev.css`:

```css
.dev-page {
  max-width: 480px;
  margin: 48px auto;
  padding: 24px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  color: var(--txt);
}

.dev-warning {
  color: var(--hit, #c0392b);
  font-size: 13px;
  margin-bottom: 16px;
}

.dev-counts {
  font-size: 13px;
  color: var(--txt-dim);
  margin-bottom: 16px;
}

.dev-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  margin-bottom: 12px;
}

.dev-status {
  margin-top: 16px;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
}

.dev-status-ok {
  background: var(--panel-2);
  color: var(--txt);
}

.dev-status-error {
  background: color-mix(in srgb, red 12%, var(--panel));
  color: var(--txt);
}
```

- [ ] **Step 3: Typecheck**

Run: `cd frontend && npx tsc -b --noEmit`
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/DevPage.tsx frontend/src/styles/dev.css
git commit -m "feat: add DevPage for ?dev=1"
```

---

### Task 10: Wire query-param routing in main.tsx

**Files:**
- Modify: `frontend/src/main.tsx`

**Interfaces:**
- Consumes: `App` (existing default export, `frontend/src/App.tsx:269`), `UploadPage` (Task 8), `DevPage` (Task 9).

- [ ] **Step 1: Replace main.tsx's render call**

Current `frontend/src/main.tsx`:

```tsx
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/tokens.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
```

Replace with:

```tsx
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/tokens.css'
import App from './App.tsx'
import { UploadPage } from './pages/UploadPage.tsx'
import { DevPage } from './pages/DevPage.tsx'

// No client-side router exists in this app (single-page today) and this
// doesn't warrant adding one -- these two dev/ops-convenience pages are
// selected by query string instead. See
// docs/superpowers/specs/2026-07-21-ingest-upload-and-demo-loader-design.md.
const params = new URLSearchParams(window.location.search)

function RootView() {
  if (params.has('upload')) return <UploadPage />
  if (params.has('dev')) return <DevPage />
  return <App />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RootView />
  </StrictMode>,
)
```

- [ ] **Step 2: Manual verification**

Run: `cd frontend && npm run dev` (with `python web_app.py` running separately on port 47821)
Expected: `http://localhost:5173/` shows the normal chat/projector UI; `http://localhost:5173/?upload=1` shows the upload page; `http://localhost:5173/?dev=1` shows the dev page.

- [ ] **Step 3: Typecheck and build**

Run: `cd frontend && npx tsc -b --noEmit && npm run build`
Expected: no errors, `frontend/dist/` produced.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/main.tsx
git commit -m "feat: route ?upload=1 and ?dev=1 to the new pages"
```

---

### Task 11: README update

**Files:**
- Modify: `README.md:33-44` (the "Ingestion" section)

- [ ] **Step 1: Add the optional-faster-path note**

Insert after the existing numbered list (after line 43, before the `## Query` heading on line 45):

```markdown
### Faster path (optional)

Instead of step 1, you can open `http://localhost:8000/?upload=1` (once the app is running),
enter the box ID, drop in the location/contents photos, and click Upload — it writes the same
files into `inbox/{BOX_ID}/` with the same naming convention. Use its "Copy ingestion prompt"
button to grab the text for step 3. This page never calls Claude or touches `stash.db` — it's
only a faster way to do steps 1 and the copy in step 3; steps 2, 4, and 5 are unchanged.
```

- [ ] **Step 2: Verify rendering**

Read the edited section back and confirm the manual steps (1-5) are still present and unmodified, with the new subsection appended after them, not replacing them.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: note the optional ?upload=1 ingestion page in README"
```

---

### Task 12: Full-suite verification and manual end-to-end check

**Files:** none (verification only)

- [ ] **Step 1: Run the full backend test suite**

Run: `pytest -v`
Expected: all tests pass, including the new files from Tasks 1, 4, 5.

- [ ] **Step 2: Run the full frontend test suite**

Run: `cd frontend && npm run test`
Expected: all tests pass, including the new files from Task 6.

- [ ] **Step 3: Manual verification — ingestion upload**

1. Run `python web_app.py`, then `cd frontend && npm run dev`.
2. Open `http://localhost:5173/?upload=1`.
3. Enter a box ID (e.g. `TEST-01`), pick a real location photo and one real contents photo, click Upload.
4. Confirm the success message lists both filenames, and check on disk that `inbox/TEST-01/location.jpg` and `inbox/TEST-01/contents.jpg` exist with the uploaded content.
5. Click "Copy ingestion prompt" and paste into a text editor to confirm it matches `INGESTION_PROMPT.md`'s fenced block.
6. Delete the `inbox/TEST-01/` directory afterward (test artifact, not real inventory).

- [ ] **Step 4: Manual verification — dev demo loader, refusal path**

1. With `stash.db` containing any existing boxes (from prior seeding), open `http://localhost:5173/?dev=1`.
2. Confirm the current box/item counts are shown accurately (compare against `sqlite3 stash.db "SELECT COUNT(DISTINCT box_id), COUNT(*) FROM items"` or the running app's own topbar count).
3. Try clicking "Load demo data" without typing `DELETE` — confirm the button stays disabled.
4. Type something other than `DELETE` (e.g. `delete`) — confirm the button stays disabled.

- [ ] **Step 5: Manual verification — dev demo loader, success path**

1. Type `DELETE` exactly, select the `small` dataset, click "Load demo data".
2. Confirm the success message reports the small dataset's box/item counts, and that reloading `http://localhost:5173/` (the normal UI) shows the same inventory.
3. Repeat once against an **empty** `stash.db` (delete the file, restart `python web_app.py` to re-init an empty schema) with the `mega` dataset selected — confirm no confirmation typing is required when no boxes exist yet, and that the load succeeds (this call will make ~2500 real embedding API calls and may take several minutes — expected, not a bug).

- [ ] **Step 6: Confirm no stale claims in docs**

Re-read `README.md`'s Ingestion section and `docs/ARCHITECTURE.md` for any statement that would now be inaccurate given the new endpoints (e.g. "the only way to add photos is..."). If `docs/ARCHITECTURE.md` describes the ingestion flow in a way this change makes stale, update it in a final commit; if it doesn't mention ingestion mechanics at that level of detail, no change is needed there.
