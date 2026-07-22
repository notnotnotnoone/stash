# Ingestion upload page + dev demo-DB loader

## Problem

Two manual steps in the current workflow are pure friction, not missing capability:

1. Getting photos into `inbox/{BOX_ID}/` with the right filenames means using a file
   manager by hand, then separately opening `INGESTION_PROMPT.md` to copy its contents
   into Claude Desktop. Nothing about this requires AI judgment — it's file placement and
   clipboard copying.
2. Resetting to demo data means running `python demo_seed.py` (or `demo_seed_large.py`)
   from a terminal, and that script unconditionally deletes `stash.db` — there's no
   protection against running it against a DB that has real boxes in it. This is a
   currently-felt risk (destructive by default, not just annoying) as well as friction
   (needs a terminal instead of the app that's already open).

Per `ANTI_CREEP.md`'s test: neither changes what the system decides (question 2) — both
are faster ways to do things already done by hand. The ingestion page is explicitly
pre-approved in `ANTI_CREEP.md`'s non-goals section ("a thin upload-and-copy-prompt
convenience page is fine"). The demo loader's guardrail work only exists to make an
already-destructive script safe to trigger from a button instead of a terminal — it does
not add new inventory-management capability.

## Part A — Ingestion upload page

### Backend

- `POST /ingest-upload` — multipart form: `box_id` (str) + files under keys `location`,
  `contents` or `contents_1`, `contents_2`, ... Writes each to
  `inbox/{box_id}/{key}.{ext}` using the original upload's extension, matching the
  naming convention in `INGESTION_PROMPT.md`. Creates `inbox/{box_id}/` if missing.
  No DB writes, no vision/LLM calls. 400 if `box_id` is missing/blank or no photo files
  are present.
- `GET /ingestion-prompt` — returns the prompt text (the contents of the fenced code
  block in `INGESTION_PROMPT.md`) as `text/plain`, read from the file at request time.

### Frontend

- No router exists today (`App.tsx` is a single page) and this doesn't warrant adding
  one. `App.tsx` checks `new URLSearchParams(window.location.search).has("upload")` at
  the top level and renders a new `UploadPage` component instead of the normal
  chat/projector UI when present.
- `UploadPage`: box ID text input, a drop zone / file picker for the location photo and
  one-or-more contents photos, an "Upload" button that posts to `/ingest-upload`, and a
  "Copy ingestion prompt" button that fetches `/ingestion-prompt` and writes it to the
  clipboard (`navigator.clipboard.writeText`). After a successful upload, show a static
  reminder line to paste the prompt into Claude Desktop. The page never talks to Claude
  Desktop itself.

### Docs

- Add a short bullet to README's "Ingestion" section describing `?upload=1` as an
  optional faster path to get photos into `inbox/`; keep the manual file-drop steps
  documented as-is.

## Part B — Dev-only "Load demo DB" button

### Guardrails (non-negotiable, per the originating task)

- The endpoint refuses and makes no changes if `stash.db` currently has any box in it,
  unless the request includes `confirm: true`.
- The frontend only ever sends `confirm: true` after the user types the literal word
  `DELETE` into a confirmation field — a click alone is not enough.
- Before that confirmation is possible, the UI shows the current box and item counts and
  states plainly that continuing erases them permanently.
- The whole feature (button, counts, confirmation flow) is only reachable via `?dev=1` —
  never from the normal query UI.

### Backend

- Refactor: `stash/db.py` gains `seed_boxes(boxes: list[dict]) -> dict` — the same
  per-box `save_box` loop `demo_seed.py` already has, extracted so it's callable without
  deleting the db file first. `demo_seed.py` and `demo_seed_large.py` are updated to call
  it (their own CLI behavior — delete file, then seed — is unchanged).
- New `demo_seed_mega.py`: a flat, simple generator (item-name templates × a small
  color/material pool, looped across enough boxes to land around ~2500 items) exposing
  a `BOXES` list in the same shape as the other two seed scripts. Deliberately not a
  templating framework — just enough repetition to hit realistic scale for testing
  projection/clustering/token-budget behavior at n≈2500, which the existing two scripts
  (n≈20 and n≈250-500) don't exercise.
- `POST /dev/load-demo` — body `{dataset: "small" | "large" | "mega", confirm: bool}`.
  - Counts current boxes/items. If count > 0 and `confirm` is not `true`: return 409 with
    the current counts, no changes made.
  - Otherwise: delete all existing box/item/embedding rows (not the db file — the server
    keeps running against the same open connection/schema), then call `seed_boxes` with
    the chosen dataset's `BOXES`. Return `{boxes: <n>, items: <n>}` seeded.

### Frontend

- Dev view reachable via `?dev=1` (same query-param pattern as `?upload=1`; both can be
  checked independently in `App.tsx`).
- Shows current box/item counts (from the existing `GET /items`), a dataset picker
  (small/large/mega), and a text field that must exactly match `DELETE` before the load
  button enables. On success, refetches `/items` and refreshes the projector.

## Testing

- Backend: `/dev/load-demo` refuses without `confirm: true` when boxes exist and
  succeeds (reporting correct counts) when `confirm: true` is set or the DB is empty, for
  each dataset. `/ingest-upload` writes correctly-named files and rejects missing
  `box_id`/photos.
- Frontend: the confirm flow blocks the request until the typed text matches `DELETE`;
  the copy-prompt button writes to a mocked clipboard.
- Manual: upload two real photos and confirm they land in `inbox/`; confirm the demo-load
  button refuses on a populated DB and correctly seeds an empty one for at least one
  dataset size.

## Non-goals

- No vision calls, no LLM calls, no item review/edit UI, no writes to `stash.db` from the
  upload page.
- No dataset "real vs. demo" classification — the refuse-guardrail treats any existing
  box as reason to require confirmation, matching `demo_seed.py`'s own current
  destructiveness.
- No general routing library — both new views are query-param switches in the existing
  single-page `App.tsx`.
