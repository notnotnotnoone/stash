# Reduce Cold-Start Impact — Design

## Problem

The projection cache (`web_app.py`'s `_projection_cache`, populated by
`get_projection()`/`_refit_projection()`) is process-lifetime, not
per-request — but the *first* real request after any backend restart pays
a real cost to populate it. Measured this session, repeatedly: **17-79
seconds**, dominated by `import umap` alone (17-41s, before any fit even
runs — `pynndescent`'s eagerly-compiled Numba distance kernels), plus the
`UMAP(...).fit_transform()` call's own first-call JIT (~23-28s). Tuning
UMAP's hyperparameters doesn't touch this — the algorithmic compute at
N=259 is under a second; the cost is one-time compilation, paid once per
process, unavoidable the moment anything imports `umap`.

Realistic scale for a real user's inventory: **3,000-5,000 items** — bigger
than anything measured so far, meaning the *fit* itself (not just the JIT
tax) will also take meaningfully longer, not just the import.

Three concrete, separable problems, all addressed here:

1. **No real user should ever be the one who pays this cost.** Today,
   whoever's `/chat` or `GET /items` call happens to be first after a
   restart eats the whole delay live.
2. **When a cold start does happen, there's no way to tell why it's slow**
   beyond re-running an ad-hoc investigation (which is how this session's
   numbers were found in the first place) — a stale code comment on the
   `import umap` line still claims "~2s," off by an order of magnitude.
3. **The frontend shows a static "No items yet"** for the entire duration
   of a cold start, indistinguishable from "this inventory is actually
   empty" or "the app is broken."

## Non-goals

- Making the underlying UMAP fit itself faster (ruled out this session —
  the algorithmic cost isn't the bottleneck, one-time compilation is).
- Progressive population (fast PCA positions shown first, upgraded to UMAP
  once that finishes) — a real, bigger feature, explicitly deferred to a
  separate follow-up plan. This plan ships a *real, honest* loading
  indicator, not incremental data.
- Any change to `UMAP_THRESHOLD` or replacing UMAP with a different
  reduction method — flagged this session as a deeper possible fix, but
  out of scope here; today's plan works regardless of what algorithm ends
  up on the other side of that decision later.

## 1. Pre-warm at server startup

`web_app.py`'s existing `@app.on_event("startup")` handler (currently just
`stash.db.init_db()` and directory setup) spawns a daemon
`threading.Thread` calling `get_projection()` — the exact same function
`/chat` and `GET /items` already use, so this populates the real cache, not
a parallel one. `.start()` returns immediately; `uvicorn` still logs
"running" and accepts connections right away, with the fit proceeding
concurrently.

**Real bug this surfaces, fixed as part of this work:** `_projection_cache`
has no lock today. If a real request lands while the warm-up thread is
mid-fit, both would see "no cache yet" and both trigger a redundant,
racing fit, with a data race on which one's result lands in the shared
dict last. Fix: a `threading.Lock()` around `get_projection()`'s
check-and-refit section — any concurrent caller blocks until the in-flight
fit completes, then everyone gets the same fresh result. Cache *hits*
(the common case, post-warm-up) don't take the lock at all — only the
refit path does, so this doesn't add per-request overhead once warm.

**Failure handling:** the warm-up call is wrapped in try/except that logs
and swallows any exception. A warm-up failure must never crash startup or
take the app down — the first real request just pays the cost itself as a
fallback, exactly like today's behavior.

## 2. Detailed cold-start logging

`stash/projection.py`'s `project_items()` stays "pure numpy in, numpy out"
(per its own header comment) by returning **timing as data**, not by
logging itself: its `meta` dict gains `import_ms` (time spent on the
`import umap` line specifically — near-zero after the first call in a
process, large on a genuine cold start) and `fit_ms` (the
`model.fit_transform()` call alone). The PCA branch doesn't need
`import_ms` (no lazy import there) but does get `fit_ms` for symmetry.

`web_app.py`'s `_refit_projection()` — the single existing choke point
both a real request *and* the new warm-up thread already go through —
does the actual logging once the fit completes:

```
projection cold-start: db_fetch=41ms import_umap=17834ms fit=24102ms cluster=38ms total=42015ms (259 items, umap)
```

Cache hits log nothing new — this is instrumentation for the slow path
specifically, not per-request noise.

Also fixed as part of this work: `stash/projection.py`'s existing comment
on the `import umap` line claims "~2s" — measured this session at
17-41s. A comment wrong by an order of magnitude is worse than no
comment; corrected to reflect real measured numbers and note the variance.

## 3. Real loading indicator (progress bar / staged text)

Today: `Projector.tsx` renders a static "No items yet" whenever
`items.length === 0` (`Projector.tsx:105-119`) — true whether the
inventory is genuinely empty, the backend hasn't responded yet, or it's
mid cold-start. `App.tsx`'s mount effect (`App.tsx:107-124`) calls
`fetchItems()` once and only sets `items` when it resolves — no
intermediate signal exists today.

**New lightweight endpoint, not full streaming:** the same warm-up/refit
code path already being instrumented for §2 also writes its current stage
to a small thread-safe module-level status (guarded by the same lock as
the projection cache): `"reading_inventory"` → `"loading_projection_engine"`
→ `"computing_layout"` → `"grouping_items"` → `"ready"`, plus `"idle"` for
a fresh process where nothing has started yet. A new `GET
/projection-status` endpoint reports the current value.

Full SSE (as used for `/chat`) would be overkill here — this is "is it
still working, and roughly what's it doing," not incremental data or
token-by-token output. A ~1s poll is the right weight for this.

**Frontend:** `App.tsx` polls `/projection-status` every ~1s, but *only*
while its initial `fetchItems()` call is still unresolved and no error has
occurred — polling stops the moment `/items` actually resolves or fails.
`Projector.tsx`'s empty-state block renders the polled stage as
human-readable text with a spinner (reusing `ChatPanel.tsx`'s existing
`ThinkingRow`-style shimmer treatment for visual consistency, not inventing
a new loading-animation pattern) instead of "No items yet" whenever the
stage is anything other than `"idle"`. If the stage is genuinely `"idle"`
(nothing has ever run — a legitimately empty inventory) or once
`fetchItems()` resolves/errors, it falls back to today's static text or
the real content.

## Testing

- **Backend:** a test that `project_items()`'s returned `meta` includes
  `import_ms`/`fit_ms` as non-negative numbers for both the PCA and UMAP
  branches. A test for `get_projection()`'s new lock — two concurrent
  calls when the cache is cold should result in exactly one real fit (not
  two), verified by mocking `_refit_projection` and asserting call count.
  A test for `/projection-status` reporting `"idle"` before any fit has
  run and `"ready"` after one completes (mocking or forcing a fast PCA-path
  fit so the test doesn't itself pay the UMAP cost).
- **Frontend:** a test that the polling effect starts on mount and stops
  once `fetchItems()` resolves (mock `fetchItems` to resolve after a
  controlled delay, assert the status-polling mock was called during the
  wait and not after). A test that `Projector`'s empty-state renders the
  polled stage text when present and the plain "No items yet" text when
  the stage is `"idle"`.
- **Manual:** kill the backend, delete nothing (keep the real 259+-item
  seeded `stash.db`), restart it fresh, and actually watch the log line
  from §2 appear and the frontend's loading text change through its
  stages in a real browser — this is exactly the scenario that prompted
  this whole plan, verify it directly rather than trusting the code.
