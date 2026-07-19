# Grounded answer highlighting — design spec

Date: 2026-07-18
Status: approved, ready for planning

## Problem

`/chat` answers are free-form prose. The projector shows the whole token-budget fill as a
"neighbourhood" (`neighbourIds` in `scene.ts`, drawn as query-to-item lines plus opacity
dimming on everything outside the fill), but nothing on screen points at the *specific* item(s)
the model actually asserts the user owns, or names in an open-ended answer. There is also no
machine-readable signal for "did the model find anything" — only prose, which the frontend
cannot reliably parse.

Goal: every `/chat` answer carries a structured list of the item ids it actually grounds itself
in, so the projector can highlight exactly those items, distinct from the rest of the fill. This
also gives a non-prose "found something / found nothing" signal for free (non-empty vs empty
list), replacing the old yes/no dichotomy without reverting the open-ended-answer capability v3
added.

**Scope:** applies to every `/chat` turn, not just ownership-lookup questions. Open-ended
questions ("what am I missing", "summarize camping gear") should also return every item id the
answer references, so multiple objects can be highlighted at once.

## Non-goals

- Not reintroducing a strict yes/no answer shape — `answer` stays free-form prose.
- Not changing the retrieval/fill pipeline (embed → prefilter → budget fill → group completion).
  This only changes what the reasoning stage returns and what the frontend does with it.
- Not implementing the tiered token-budget escalation (4k → 12k) discussed earlier in this
  session — that's a separate piece of work.
- Not modifying the `flexrouter` package (a separate repo at `C:\projects\router`). Everything
  here stays inside `stash`'s `web_app.py` and the frontend.

## Design

### 1. Candidate lines gain the item id

`serialize_item` (`web_app.py:105`) currently emits:

```
{name} | {box_id} | {location} | tags: ... | {attrs} | d={distance}
```

It gains a leading `id={item['id']}` field so the model has a stable handle to cite:

```
id={id} | {name} | {box_id} | {location} | tags: ... | {attrs} | d={distance}
```

This is the only change to what the model sees per item. `prompt_sent` (already surfaced in the
Inspector panel for debugging) will show the ids too — that's expected and fine.

### 2. Forced structured response via `response_format`

`router.generate(...)` (`web_app.py:520`) gains a JSON-schema `response_format`:

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "stash_answer",
    "schema": {
      "type": "object",
      "properties": {
        "answer": { "type": "string" },
        "item_ids": { "type": "array", "items": { "type": "integer" } }
      },
      "required": ["answer", "item_ids"],
      "additionalProperties": false
    }
  }
}
```

**Why `response_format` and not native tool-calling:** `flexrouter/client.py:107-112` requires
`message["content"]` to be present in the provider response, or it raises `ProviderError` (which
triggers failover). Native tool-calling typically returns the payload in `message.tool_calls`
with `content: null`, which would trip that check and could cause spurious failovers across every
provider in the tier. `response_format` keeps the payload inside `content` (as a JSON string), so
the existing check keeps working unmodified and nothing in the separate `flexrouter` repo needs
to change.

`item_ids` semantics: every item id the `answer` text actually names or asserts something about.
Empty list means the model found nothing to assert — the direct replacement for the old NO
answer. This applies uniformly to ownership questions and open-ended ones.

### 3. `SYSTEM_PROMPT` addition

Add a rule stating `item_ids` must only contain ids the model actually named in `answer` — same
grounding discipline already in the prompt ("never assert ownership without a real candidate"),
now machine-checkable via the id list instead of only prose review.

### 4. Parsing and fallback

After `router.generate` returns, `message["content"]` is parsed as JSON:

- **Success:** split into `answer` (str) and `item_ids` (list[int]), validate `item_ids` are a
  subset of the ids present in the fill (drop any that aren't — defensive, not expected to fire
  under a working schema).
- **Parse failure or schema mismatch** (malformed JSON, missing keys, wrong types): fall back to
  treating the raw `content` string as `answer`, `item_ids = []`. Log a warning (`logger.warning`)
  including the model detail, so parse-failure frequency is visible without failing the request.
  This matches the existing philosophy that a miss is worse than an imperfect answer — the user
  still gets prose, they just don't get highlighting for that turn.
- The all-providers-unreachable refusal path (`web_app.py:523-533`) is unchanged in behavior; it
  now also sets `item_ids = []` explicitly in its response construction.

### 5. `/chat` response shape

Add one field to the existing `JSONResponse` payload:

```json
{
  "answer": "...",
  "matched_item_ids": [12, 45],
  "query_xyz": [...],
  "geometry_nearest": {...},
  "results": [...],
  "pipeline": [...],
  "prompt_sent": "...",
  "location_photo": "...",
  "error": null
}
```

`matched_item_ids` is the parsed `item_ids` list (or `[]` on fallback/refusal).

### 6. Frontend

- `types.ts`: the chat response type gains `matched_item_ids: number[]`.
- `Projector.tsx` / `scene.ts`: a new prop, `matchedIds: readonly number[]`, threaded the same way
  `neighbourIds` is today (`Projector.tsx:27,49,89`). This is **additive**, not a replacement —
  `neighbourIds` keeps drawing the query-to-fill lines and dimming non-fill items exactly as it
  does now.
- New visual treatment for `matchedIds`: a distinct, stronger highlight (brighter emissive /
  pulse / distinct color — exact treatment to be decided during implementation by what reads well
  in the existing PBR scene) applied only to the 0-N items actually named in the answer, so they
  read visually as "the answer" versus "the neighbourhood the model considered."
- `App.tsx`: derive `matchedIds` from `chatResponse.matched_item_ids`, same pattern as the
  existing `neighbourIds` derivation at `App.tsx:167`.

## Testing

**Backend:**
- `serialize_item` includes `id=` in its output.
- A mocked `router.generate` response with valid structured JSON round-trips into
  `matched_item_ids` in the `/chat` response.
- A mocked response with malformed/non-conforming JSON falls back to prose-only `answer` with
  `matched_item_ids: []`, and does not raise.
- `item_ids` referencing an id not present in the fill are dropped rather than passed through.
- The all-providers-unreachable path still returns `matched_item_ids: []`.

**Frontend:**
- `scene.test.ts`: new cases for the `matchedIds` highlight treatment, alongside the existing
  `itemOpacity`/`neighbourIds` tests.
- `App.tsx`-level: `matched_item_ids` from a chat response correctly derives the `matchedIds`
  passed to `Projector`.

## Open items carried forward (not in this spec)

- Tiered token-budget escalation (4k → 12k → accept-none) — discussed in this session, separate
  spec/plan.
- If `response_format` structured-output adherence turns out to be unreliable on the actual
  routed providers (Cerebras / Groq / Google) once measured in practice, native tool-calling
  (Approach A from brainstorming) becomes worth revisiting, at the cost of a `flexrouter/client.py`
  change in the separate router repo.
