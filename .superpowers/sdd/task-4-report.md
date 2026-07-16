# Task 4 Report: Code Review Fixes

## Status

DONE

## Commit

`b671e14` feat: add polish layer — ingestion prompt, error handling, README

## What was implemented (prior task)

(See above — prior task 4 Polish content preserved for reference)

---

# Task 4 Addendum: Final Code Review Fixes

## Status

DONE

## Fixes applied

### Fix 1 — location_photo empty-string sentinel (stash/db.py)
- Changed schema: `location_photo TEXT NOT NULL` → `location_photo TEXT` (nullable)
- Changed sentinel: `loc_photo = location_photo or ""` → `loc_photo = location_photo or None`
- Also changed `con_photo = contents_photo` → `con_photo = contents_photo or None` for symmetry
- Updated `get_box` to normalize: `first["location_photo"] or None` and `first["contents_photo"] or None`

### Fix 2 — Duplicated DB connection logic (stash/db.py + web_app.py)
- Renamed `_connect()` → `connect()` (made public) in `stash/db.py`
- Updated all internal callers: `init_db`, `save_box`, `get_box`
- In `web_app.py`: removed raw `sqlite3.connect` + `sqlite_vec.load` block; replaced with `from stash.db import connect` and `conn = connect()`
- Removed now-unused `import sqlite3` and `import sqlite_vec` from `web_app.py`
- Removed now-unused local `DB_PATH` from `web_app.py`

### Fix 3 — Hardcoded FlexRouter config path (web_app.py)
- Added `import os` to `web_app.py`
- Added `FLEXROUTER_CONFIG = os.getenv("FLEXROUTER_CONFIG", "C:/projects/router/flexrouter.yaml")`
- Changed `router = FlexRouter("C:/projects/router/flexrouter.yaml")` → `router = FlexRouter(FLEXROUTER_CONFIG)`
- Added `FLEXROUTER_CONFIG` env var documentation to `README.md` under Setup

### Fix 4 — photos/ and inbox/ directories not tracked by git (.gitignore + web_app.py)
- Replaced broad `photos/` and `inbox/` gitignore entries with specific image extension patterns
  - `photos/*.jpg`, `photos/*.jpeg`, `photos/*.png`, `photos/*.gif`
  - `inbox/**/*.jpg`, `inbox/**/*.jpeg`, `inbox/**/*.png`, `inbox/**/*.gif`
- Added `Path("photos").mkdir(exist_ok=True)` and `Path("inbox").mkdir(exist_ok=True)` to startup event in `web_app.py`

### Fix 5 — Silent photo drop in mcp_server.py
- After photo resolution, checks if photo name was provided but file not found
- Appends warning strings to `parts` list before returning:
  - `"Warning: location photo '{name}' not found in inbox/{box_id}/"`
  - `"Warning: contents photo '{name}' not found in inbox/{box_id}/"`

### Fix 6 — Non-atomic save_box (stash/db.py)
- Added explicit `conn.rollback()` in `except Exception` block
- Moved `return {"saved": len(items), "box_id": box_id}` inside `try` block (after commit)
- Pattern: try → commit → return, except → rollback → raise, finally → close

### Fix 7 — Dead variable top_result (web_app.py)
- Removed `top_result = results[0]` line; subsequent code already used `results[0]` directly

## Test results

```
15 passed, 2 warnings in 5.64s
```

All 15 tests pass (5 db + 4 mcp_server + 6 web_app).

## Warnings

- FastAPI `@app.on_event("startup")` deprecation warning — expected, not a concern.

## Files changed

- `C:\projects\boxes\stash\db.py` (modified)
- `C:\projects\boxes\web_app.py` (modified)
- `C:\projects\boxes\mcp_server.py` (modified)
- `C:\projects\boxes\.gitignore` (modified)
- `C:\projects\boxes\README.md` (modified)
