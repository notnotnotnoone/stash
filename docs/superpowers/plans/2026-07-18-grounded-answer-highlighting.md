# Grounded Answer Highlighting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every `/chat` answer returns the exact item ids it grounds itself in, so the projector can highlight those specific items instead of the whole token-budget fill.

**Architecture:** `router.generate` is called with a forced JSON-schema `response_format`, so the model's reply is a `{answer, item_ids}` object instead of free prose. `web_app.py` parses it (falling back to prose-only on any malformed response) and adds `matched_item_ids` to the `/chat` response. The frontend threads that list into `scene.ts`, which gives matched items a distinct color and larger scale in the point cloud, additive to the existing fill-dimming/neighbour-line treatment.

**Tech Stack:** Python/FastAPI (`web_app.py`), pytest, TypeScript/React/three.js (`frontend/src`), vitest.

## Global Constraints

- No changes to the separate `flexrouter` package at `C:\projects\router` — everything stays inside `stash`'s `web_app.py` and `frontend/`.
- No changes to the retrieval/fill pipeline (embed → prefilter → budget fill → group completion).
- `answer` stays free-form prose — this does not reintroduce a strict yes/no shape.
- `item_ids` must only ever reference ids present in the current fill (`filled_ids`); anything else is dropped, never trusted as-is.
- Every `/chat` response path (blank query, empty inventory, empty fill, success, all-providers-unreachable) must include `matched_item_ids` — the frontend type makes it required, not optional.

---

### Task 1: Candidate lines carry the item id

**Files:**
- Modify: `web_app.py:105-121` (`serialize_item`)
- Test: `tests/test_web_app.py`

**Interfaces:**
- Produces: `serialize_item(item: dict) -> str` now starts with `id={item['id']} | `. No signature change — same input dict, same callers (`_fill_from_items`'s `token_count`, `_build_user_message`).

- [ ] **Step 1: Write the failing test**

Add to `tests/test_web_app.py` (near other `serialize_item`/`_build_user_message` tests if any exist, otherwise as a new top-level test using `make_item`):

```python
def test_serialize_item_includes_id():
    import web_app

    item = make_item(42, "power bank", distance=0.3)
    line = web_app.serialize_item(item)

    assert line.startswith("id=42 | power bank |")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_web_app.py::test_serialize_item_includes_id -v`
Expected: FAIL — line starts with `"power bank |"`, not `"id=42 | power bank |"`.

- [ ] **Step 3: Update `serialize_item`**

In `web_app.py`, change the return statement (currently `web_app.py:118-121`):

```python
    return (
        f"id={item['id']} | {item['name']} | {item['box_id']} | {item['location']} | "
        f"tags: {tags_str} | {attrs_str} | d={distance:.2f}"
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_web_app.py::test_serialize_item_includes_id -v`
Expected: PASS

- [ ] **Step 5: Run the full backend test suite to check for regressions**

Run: `pytest tests/test_web_app.py -v`
Expected: PASS. If any existing test asserts an exact `serialize_item` or `prompt_sent` string without the new `id=` prefix, update that assertion's expected string to include it — the id prefix is an intentional, correct change to what those tests are checking.

- [ ] **Step 6: Commit**

```bash
git add web_app.py tests/test_web_app.py
git commit -m "feat: include item id in candidate lines sent to the model"
```

---

### Task 2: Structured-answer schema and parser

**Files:**
- Modify: `web_app.py` (add `RESPONSE_FORMAT` constant near `SYSTEM_PROMPT`, add `_parse_structured_answer` helper near `_blank_response`/`_serialize_results`, extend `SYSTEM_PROMPT`)
- Test: `tests/test_web_app.py`

**Interfaces:**
- Produces: `RESPONSE_FORMAT: dict` — the `response_format` payload to pass to `router.generate`.
- Produces: `_parse_structured_answer(raw_content: str, valid_ids: set[int]) -> tuple[str, list[int]]` — pure function, no I/O. On success returns `(answer, item_ids)` with `item_ids` filtered to `valid_ids`. On any parse/shape failure returns `(raw_content, [])`.
- Consumed by: Task 3's `/chat` handler.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_web_app.py`:

```python
def test_parse_structured_answer_valid_json():
    import web_app

    raw = '{"answer": "Yes, you have a power bank.", "item_ids": [1, 2]}'
    answer, item_ids = web_app._parse_structured_answer(raw, valid_ids={1, 2, 3})

    assert answer == "Yes, you have a power bank."
    assert item_ids == [1, 2]


def test_parse_structured_answer_drops_ids_outside_the_fill():
    import web_app

    raw = '{"answer": "Yes.", "item_ids": [1, 999]}'
    answer, item_ids = web_app._parse_structured_answer(raw, valid_ids={1, 2, 3})

    assert item_ids == [1]


def test_parse_structured_answer_falls_back_on_malformed_json():
    import web_app

    raw = "Sure, you have a power bank in SHED-01."  # not JSON at all
    answer, item_ids = web_app._parse_structured_answer(raw, valid_ids={1, 2, 3})

    assert answer == raw
    assert item_ids == []


def test_parse_structured_answer_falls_back_on_wrong_shape():
    import web_app

    raw = '{"answer": "Yes.", "item_ids": "not-a-list"}'
    answer, item_ids = web_app._parse_structured_answer(raw, valid_ids={1, 2, 3})

    assert answer == raw
    assert item_ids == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_web_app.py -k test_parse_structured_answer -v`
Expected: FAIL with `AttributeError: module 'web_app' has no attribute '_parse_structured_answer'`

- [ ] **Step 3: Add `RESPONSE_FORMAT` and `_parse_structured_answer` to `web_app.py`**

Add the schema constant right after `SYSTEM_PROMPT` (currently ends at `web_app.py:97`):

```python
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "stash_answer",
        "schema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "item_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["answer", "item_ids"],
            "additionalProperties": False,
        },
    },
}
```

Extend `SYSTEM_PROMPT` (currently `web_app.py:72-97`) by inserting a new paragraph before the closing `"Be concise..."` line:

```python
SYSTEM_PROMPT = (
    "You are an inventory assistant for Stash, a catalogue of physical storage boxes.\n"
    "\n"
    "Answer using only the candidates listed below and the conversation so far. Never assert "
    "that the user owns something unless you can name a specific candidate line that actually "
    "matches it — owning something merely adjacent or similar does not count (a box of screws "
    "is not a screwdriver, a phone case is not a phone). If a question asks what's missing, "
    "compares items, or asks for a summary, ground the answer in what is and is not listed "
    "below — name real gaps, never invent items that aren't there. Do not hedge toward a "
    "positive claim just to be helpful.\n"
    "\n"
    "Each candidate line ends with a similarity distance (d=...). Distance is evidence, not "
    "proof: a close distance means the item's recorded description resembles the query in "
    "wording, not that it is the item. A far distance doesn't rule an item out either. Judge "
    "each item on its actual name, tags, and attributes — not on the number.\n"
    "\n"
    "Weigh the user's remembered details by how reliably people actually recall them. People "
    "misremember *which* mark, stain, or damage an item has constantly, but they essentially "
    "never misremember colour or basic category. So an item that matches on category and "
    "colour but has a different kind of damage than described is still a plausible match worth "
    "surfacing to the user — while an item with the same damage but a different colour than "
    "described is probably not theirs. When this kind of reasoning drives your answer, say so "
    "briefly.\n"
    "\n"
    "Each candidate line starts with its id (id=...). Return item_ids as the ids of every "
    "candidate your answer actually names or asserts something about — every item in item_ids "
    "must correspond to something named in answer, and everything named in answer that has a "
    "candidate line must appear in item_ids. If your answer names nothing from the candidates, "
    "item_ids must be empty.\n"
    "\n"
    "Be concise. When you name a match, give the box ID and location.\n"
)
```

Add `_parse_structured_answer` near `_blank_response`/`_serialize_results` (currently `web_app.py:407-439`):

```python
def _parse_structured_answer(raw_content: str, valid_ids: set) -> tuple[str, list[int]]:
    """Parse the model's forced-JSON reply into (answer, item_ids).

    On any parse or shape failure, falls back to (raw_content, []) rather than raising — a
    malformed structured response is still a real answer worth showing the user, just one
    that can't drive highlighting for this turn. item_ids not present in valid_ids are
    dropped: the model should only ever cite ids from the candidates it was actually shown,
    so anything else is either a hallucination or stale and cannot be resolved on the
    projector.
    """
    try:
        parsed = json.loads(raw_content)
        answer = parsed["answer"]
        raw_ids = parsed["item_ids"]
        if not isinstance(answer, str) or not isinstance(raw_ids, list):
            raise ValueError("malformed shape")
        item_ids = [i for i in raw_ids if isinstance(i, int) and i in valid_ids]
        return answer, item_ids
    except Exception:
        logger.warning(
            "structured answer parse failed, falling back to raw content: %r", raw_content[:200]
        )
        return raw_content, []
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_web_app.py -k test_parse_structured_answer -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add web_app.py tests/test_web_app.py
git commit -m "feat: add structured-answer schema and parser for grounded item ids"
```

---

### Task 3: Wire structured answers into `/chat`

**Files:**
- Modify: `web_app.py:407-419` (`_blank_response`), `web_app.py:587-599` (empty-fill branch), `web_app.py:609-648` (reasoning + final response)
- Test: `tests/test_web_app.py`

**Interfaces:**
- Consumes: `RESPONSE_FORMAT`, `_parse_structured_answer` from Task 2; `filled_ids` (already computed at `web_app.py:540`).
- Produces: `/chat` JSON responses now include `"matched_item_ids": list[int]` on every code path.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_web_app.py`. The `client` fixture (`tests/test_web_app.py:128-144`) already patches `web_app.router.generate` to return the plain-prose `FAKE_LLM_RESPONSE` for the duration of the test — override it per-test with a nested `patch.object`, exactly the way the existing refusal test does at `tests/test_web_app.py:649-652`:

```python
def test_chat_returns_matched_item_ids_from_structured_response(client: TestClient) -> None:
    import web_app

    structured_response = {
        "model": "cerebras/zai-glm-4.7",
        "choices": [
            {
                "message": {
                    "content": '{"answer": "Yes — you have a power bank in SHED-01.", "item_ids": [1]}'
                }
            }
        ],
    }

    with patch.object(web_app.router, "generate", return_value=structured_response) as mock_generate:
        resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]})

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Yes — you have a power bank in SHED-01."
    assert body["matched_item_ids"] == [1]
    # response_format was actually requested from the router
    assert mock_generate.call_args.kwargs["response_format"] == web_app.RESPONSE_FORMAT


def test_chat_falls_back_to_prose_on_malformed_structured_response(client: TestClient) -> None:
    import web_app

    malformed_response = {
        "model": "cerebras/zai-glm-4.7",
        "choices": [{"message": {"content": "Yes, you have a power bank in SHED-01."}}],
    }

    with patch.object(web_app.router, "generate", return_value=malformed_response):
        resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]})

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Yes, you have a power bank in SHED-01."
    assert body["matched_item_ids"] == []


def test_chat_refusal_path_has_empty_matched_item_ids(client: TestClient) -> None:
    import web_app

    with patch.object(web_app.router, "generate", side_effect=RuntimeError("all providers down")):
        resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]})

    assert resp.status_code == 200
    assert resp.json()["matched_item_ids"] == []


def test_chat_blank_query_has_empty_matched_item_ids(client: TestClient) -> None:
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "   "}]})

    assert resp.status_code == 200
    assert resp.json()["matched_item_ids"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_web_app.py -k "matched_item_ids" -v`
Expected: FAIL — `KeyError: 'matched_item_ids'` (field doesn't exist yet in the response).

- [ ] **Step 3: Update `_blank_response`**

`web_app.py:407-419`:

```python
def _blank_response(answer: str, pipeline: list[dict] | None = None) -> JSONResponse:
    """pipeline defaults to [] for the pre-pipeline empty-query guard, but callers past that
    point (e.g. an empty inventory) must pass their already-measured stages — see task 3
    review finding (i): hardcoding [] here silently threw away real embed/fill timings."""
    return JSONResponse({
        "answer": answer,
        "query_xyz": [0.0, 0.0, 0.0],
        "geometry_nearest": None,
        "results": [],
        "pipeline": pipeline or [],
        "prompt_sent": "",
        "location_photo": None,
        "matched_item_ids": [],
    })
```

(Note: this path doesn't currently set `"error"` either — leave that as-is, it's out of scope for this plan.)

- [ ] **Step 4: Update the empty-fill branch**

`web_app.py:587-599`:

```python
    if not filled:
        # Nothing survived the noise prefilter. NO, free and instant — no LLM call.
        pipeline.append({"stage": "reason", "ms": 0, "detail": "skipped — empty fill"})
        return JSONResponse({
            "answer": "No, I don't see that in your inventory.",
            "query_xyz": [float(x) for x in query_xyz],
            "geometry_nearest": geometry_nearest,
            "results": results,
            "pipeline": pipeline,
            "prompt_sent": "",
            "location_photo": None,
            "error": None,
            "matched_item_ids": [],
        })
```

- [ ] **Step 5: Update the reasoning call and final response**

`web_app.py:609-648`:

```python
    t0 = time.perf_counter()
    reached_model = True
    error_detail = None
    matched_item_ids: list[int] = []
    try:
        response = router.generate(
            messages=llm_messages, tier="default", response_format=RESPONSE_FORMAT
        )
        raw_content = response["choices"][0]["message"]["content"]
        model_detail = response.get("model", "unknown") if isinstance(response, dict) else "unknown"
        answer, matched_item_ids = _parse_structured_answer(raw_content, filled_ids)
    except Exception as exc:
        reached_model = False
        logger.exception("router.generate failed for query %r", query)
        error_detail = f"{type(exc).__name__}: {exc}"
        # Every provider failed. Answer neither yes nor no — see the module docstring and
        # v3-contract.md for why this refuses to guess from geometry alone.
        answer = (
            "I can't answer that right now — the reasoning model is unreachable. "
            "I won't guess from search distance alone."
        )
        model_detail = f"unreachable — {error_detail}"
    pipeline.append({"stage": "reason", "ms": _elapsed_ms(t0), "detail": model_detail})

    # The location photo is the UI's "here it is" — the whole payoff of a positive answer. It
    # rides along only when something actually judged the candidates; with the model unreachable
    # we have no find to point at, and a photo of the nearest box would assert one in pictures
    # that the answer text just refused to assert in words.
    location_photo = None
    if reached_model:
        photo_path = filled[0].get("location_photo")
        if photo_path and Path(BASE_DIR / photo_path).exists():
            location_photo = photo_path

    return JSONResponse({
        "answer": answer,
        "query_xyz": [float(x) for x in query_xyz],
        "geometry_nearest": geometry_nearest,
        "results": results,
        "pipeline": pipeline,
        "prompt_sent": prompt_sent,
        "location_photo": location_photo,
        "error": error_detail,
        "matched_item_ids": matched_item_ids,
    })
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_web_app.py -v`
Expected: PASS — all new tests plus the full existing suite (structured mocks in Task 3's new tests use a JSON-string `content`, matching what `_parse_structured_answer` expects; the *existing* tests that use plain-prose `FAKE_LLM_RESPONSE` content will now exercise the malformed-JSON fallback path inside `_parse_structured_answer`, which returns `(raw_content, [])` — i.e. `answer` equals the original prose unchanged, so those tests keep passing without modification).

- [ ] **Step 7: Commit**

```bash
git add web_app.py tests/test_web_app.py
git commit -m "feat: request structured answers from the LLM and return matched_item_ids"
```

---

### Task 4: Frontend type for `matched_item_ids`

**Files:**
- Modify: `frontend/src/types.ts:67-80` (`ChatResponse`)

**Interfaces:**
- Produces: `ChatResponse.matched_item_ids: number[]` — consumed by Task 6.

- [ ] **Step 1: Update `ChatResponse`**

`frontend/src/types.ts:67-80`:

```typescript
export interface ChatResponse {
  answer: string;
  query_xyz: [number, number, number];
  geometry_nearest: GeometryNearest | null;
  results: Item[];
  pipeline: PipelineStep[];
  /** The exact content of the latest user message actually sent to the model
   *  (candidate dump included). Shown in the inspector. */
  prompt_sent: string;
  location_photo: string | null;
  /** Full exception detail when every provider in the tier failed, e.g.
   *  "RouterBusy: All retries exhausted for tier 'default'". Null on success. */
  error: string | null;
  /** Ids of every item `answer` actually names or asserts something about,
   *  parsed from the model's forced-JSON reply. Empty when nothing was
   *  asserted, or when the reply didn't parse (see web_app.py's
   *  _parse_structured_answer) — a parse failure still returns a usable
   *  `answer`, just with no items to highlight for that turn. */
  matched_item_ids: number[];
}
```

- [ ] **Step 2: Typecheck**

Run: `cd frontend && npm run build` (or the project's typecheck script if one exists separately — check `frontend/package.json` scripts; use `tsc --noEmit` via whichever script wraps it)
Expected: fails to compile wherever a `ChatResponse` literal is constructed without `matched_item_ids` (there shouldn't be any outside test fixtures — check `frontend/src` for any mock `ChatResponse` objects, e.g. in tests, and add the field there too).

- [ ] **Step 3: Commit**

```bash
git add frontend/src/types.ts
git commit -m "feat: add matched_item_ids to the ChatResponse type"
```

---

### Task 5: `scene.ts` — matched-item highlight treatment

**Files:**
- Modify: `frontend/src/lib/scene.ts` (add `isMatched`, `MATCHED_TOKEN`, `MATCHED_SCALE`; extend `setItems`)
- Test: `frontend/src/lib/scene.test.ts`

**Interfaces:**
- Consumes: `ProjectorItem` (existing type, `scene.ts:38-44`).
- Produces: `isMatched(item: ProjectorItem, matchedIds: readonly number[]): boolean` — pure, tested. `SceneHandle.setItems` gains a 5th parameter `matchedIds: readonly number[]`. Consumed by Task 6 (`Projector.tsx`).

- [ ] **Step 1: Write the failing test**

Add to `frontend/src/lib/scene.test.ts`, alongside the existing `itemHasTag`/`itemOpacity` tests (import `isMatched` in the top import block, which currently lists `itemHasTag, itemOpacity` etc. at lines 18-19):

```typescript
describe("isMatched", () => {
  it("is true when the item's id is in matchedIds", () => {
    expect(isMatched(item({ id: 5 }), [5, 9])).toBe(true)
  })

  it("is false when the item's id is not in matchedIds", () => {
    expect(isMatched(item({ id: 5 }), [9])).toBe(false)
  })

  it("is false when matchedIds is empty", () => {
    expect(isMatched(item({ id: 5 }), [])).toBe(false)
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run scene.test.ts -t isMatched`
Expected: FAIL — `isMatched` is not exported from `@/lib/scene`.

- [ ] **Step 3: Add `isMatched` and highlight constants to `scene.ts`**

Add the export next to `itemHasTag` (`scene.ts:190-192`):

```typescript
/** Whether this item is one the current answer actually names — driving a
 *  distinct highlight in setItems, separate from the whole-fill dimming
 *  itemOpacity handles. Not itself an opacity/dimming decision. */
export function isMatched(item: ProjectorItem, matchedIds: readonly number[]): boolean {
  return matchedIds.includes(item.id)
}
```

Add constants next to `NEIGHBOUR_LINE_OPACITY` etc. (`scene.ts:387-392`):

```typescript
/** The colour token matched items are blended toward, replacing their
 *  box/cluster colour entirely — reuses --query (the existing "this is
 *  about the current search" accent) rather than inventing a new token. */
const MATCHED_TOKEN = "--query"
/** Matched items render larger than the uniform POINT_RADIUS sphere so they
 *  read as "the answer" at a glance against the rest of the fill. */
const MATCHED_SCALE = 1.8
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run scene.test.ts -t isMatched`
Expected: PASS (3 tests)

- [ ] **Step 5: Wire `matchedIds` into `setItems`**

This part is in the WebGL-owning half of `scene.ts` (below `createScene`), which per the file's own header comment ("Everything below it owns a WebGL context and is verified by hand") is not unit tested — verify this step manually in Task 6's browser check instead.

Update the `SceneHandle` interface (`scene.ts:357-364`):

```typescript
export interface SceneHandle {
  setItems(
    items: readonly ProjectorItem[],
    colorMode: ColorMode,
    activeTag: string | null,
    searchActive: boolean,
    matchedIds: readonly number[],
  ): void
  setQuery(queryXyz: readonly [number, number, number] | null, neighbourIds: readonly number[]): void
  refreshTheme(): void
  dispose(): void
}
```

Update `setItems`'s signature and body (`scene.ts:711-785`). Add the parameter, add a reusable position/scale vector and identity quaternion near the existing reused `matrix` variable, replace the `matrix.setPosition(...)` calls with `matrix.compose(...)`, and select the colour token per item:

```typescript
  function setItems(
    items: readonly ProjectorItem[],
    colorMode: ColorMode,
    activeTag: string | null,
    searchActive: boolean,
    matchedIds: readonly number[],
  ) {
    current = items
    lastColorMode = colorMode
    lastActiveTag = activeTag
    lastSearchActive = searchActive
    // ... (unchanged: theme re-read, background, marker/lines colour, grid rebuild) ...

    norm = computeNormalization(items.map((i) => i.xyz))
    placed = items.map((i) => applyNormalization(i.xyz, norm))
    refitCamera()

    // ... (unchanged: pointsMesh/pickMesh rebuild) ...

    const boxes = boxIdsOf(items)
    const cache = new Map<string, THREE.Color>()
    const matrix = new THREE.Matrix4()
    const positionVec = new THREE.Vector3()
    const scaleVec = new THREE.Vector3()
    const identityQuaternion = new THREE.Quaternion()
    const opacities: number[] = new Array(items.length)

    items.forEach((item, i) => {
      const matched = isMatched(item, matchedIds)
      positionVec.set(placed[i][0], placed[i][1], placed[i][2])
      scaleVec.setScalar(matched ? MATCHED_SCALE : 1)
      matrix.compose(positionVec, identityQuaternion, scaleVec)
      pointsMesh?.setMatrixAt(i, matrix)
      pickMesh?.setMatrixAt(i, matrix)

      const token = matched ? MATCHED_TOKEN : colorTokenFor(item, colorMode, boxes)
      let base = cache.get(token)
      if (!base) {
        base = new THREE.Color(resolveToken(themeStyles, token))
        cache.set(token, base)
      }
      const opacity = itemOpacity(item, activeTag, searchActive)
      opacities[i] = opacity
      const shown = dimToward(base, bgColor, opacity)
      pointsMesh?.setColorAt(i, shown)
    })

    // ... (unchanged: needsUpdate flags, rebuildStructureLines, positionMarker, rebuildLines) ...
  }
```

(Only the additions/replacements shown — leave every other line in the function body exactly as it is today; do not restate or reorder the unchanged sections.)

- [ ] **Step 6: Run the full frontend test suite**

Run: `cd frontend && npm run test`
Expected: PASS. This will surface any other call site still invoking `setItems`/mocking `SceneHandle` with the old 4-argument signature — fix those call sites as part of this step (Task 6 covers the real `Projector.tsx` call site; if any *test* mocks `SceneHandle` directly, update it here).

- [ ] **Step 7: Commit**

```bash
git add frontend/src/lib/scene.ts frontend/src/lib/scene.test.ts
git commit -m "feat: highlight matched items with a distinct colour and scale"
```

---

### Task 6: Thread `matched_item_ids` through `Projector` and `App`

**Files:**
- Modify: `frontend/src/components/Projector.tsx` (new `matchedIds` prop, pass to `setItems`)
- Modify: `frontend/src/App.tsx` (derive `matchedIds` from `chatResponse`, pass to `<Projector>`)

**Interfaces:**
- Consumes: `SceneHandle.setItems` (5-arg, from Task 5), `ChatResponse.matched_item_ids` (from Task 4).

- [ ] **Step 1: Add the prop to `Projector.tsx`**

`frontend/src/components/Projector.tsx:22-38` (the `ProjectorProps` interface) — add after `neighbourIds`:

```typescript
export interface ProjectorProps {
  items: ProjectorItem[]
  /** null when no search is active. */
  queryXyz: [number, number, number] | null
  /** ids of items the query's KNN lit up — a line is drawn to each. */
  neighbourIds: number[]
  /** ids of items the current answer actually names — rendered larger and
   *  in the query accent colour, distinct from the rest of the fill. */
  matchedIds: number[]
  /** when set, items carrying this tag stay lit and the rest dim. */
  activeTag: string | null
  /** "box" colours by box_id; "cluster" colours by emergent cluster. */
  colorMode: ColorMode
  theme: "light" | "dark"
  onSelectItem: (item: ProjectorItem | null) => void
}
```

`frontend/src/components/Projector.tsx:46-54` (destructure) — add `matchedIds`:

```typescript
export function Projector({
  items,
  queryXyz,
  neighbourIds,
  matchedIds,
  activeTag,
  colorMode,
  theme,
  onSelectItem,
}: ProjectorProps) {
```

`frontend/src/components/Projector.tsx:84-86` (the `setItems` effect) — add `matchedIds` to the call and the dependency array:

```typescript
  useEffect(() => {
    sceneRef.current?.setItems(items, colorMode, activeTag, queryXyz !== null, matchedIds)
  }, [items, colorMode, activeTag, queryXyz, matchedIds])
```

- [ ] **Step 2: Derive and pass `matchedIds` in `App.tsx`**

`frontend/src/App.tsx:167-170` (right after the existing `neighbourIds` derivation) — add:

```typescript
  const matchedIds = useMemo(
    () => (chatResponse ? chatResponse.matched_item_ids : []),
    [chatResponse],
  );
```

`frontend/src/App.tsx:203-213` (the `<Projector>` call) — add the prop:

```typescript
        <Projector
          items={projectorItems}
          queryXyz={chatResponse ? chatResponse.query_xyz : null}
          neighbourIds={neighbourIds}
          matchedIds={matchedIds}
          activeTag={activeTag}
          colorMode={colorMode}
          theme={theme}
          onSelectItem={handleSelectItem}
        />
```

- [ ] **Step 3: Run the full frontend test suite**

Run: `cd frontend && npm run test`
Expected: PASS.

- [ ] **Step 4: Typecheck and build**

Run: `cd frontend && npm run build`
Expected: PASS — no TypeScript errors from the new required props/fields.

- [ ] **Step 5: Manual browser verification**

The WebGL highlight itself (Task 5, Step 5) has no automated coverage by design (per `scene.ts`'s own convention), so this step is the actual verification that it works:

1. Start the app (backend `uvicorn web_app:app --reload` or however this project's dev server is normally started — check `README.md` for the exact command; the seeded demo data via `demo_seed.py`/`demo_seed_large.py` gives you real items to query).
2. Start the frontend dev server (`cd frontend && npm run dev`).
3. Ask a question with a known positive answer (e.g. "do I have a power bank?" against the seeded data).
4. Confirm: the matched item renders visibly larger and in the pink/magenta `--query` accent colour, distinct from the other dimmed-but-visible fill items and from the un-matched full-opacity items.
5. Ask a question with a known negative answer (e.g. "do I own a kayak?"). Confirm: no item is highlighted (empty `matched_item_ids`), and nothing errors in the browser console.
6. Ask an open-ended question that should name multiple items (e.g. "what camping gear do I have?" against seeded camping items). Confirm: every named item is highlighted, not just one.
7. Check the Inspector panel's `prompt_sent` view — confirm candidate lines now show `id=...` at the start of each line.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/Projector.tsx frontend/src/App.tsx
git commit -m "feat: highlight the projector items an answer actually names"
```

---

## Post-implementation: update docs

Per `CLAUDE.md`, `docs/ARCHITECTURE.md` needs to stay accurate. After Task 6 lands, update:
- §3 (the confidence-gate / candidate-line diagram or surrounding prose, wherever `serialize_item`'s output format is described) to mention the `id=` prefix.
- §4 (the `/chat` pipeline diagram and "Response shape" list) to add `matched_item_ids` to the documented response fields, and to note the forced-JSON `response_format` mechanism in the "reason" stage description.

This is a small, mechanical doc update — fold it into Task 6's commit or do it as an immediate follow-up commit, not a deferred cleanup pass.
