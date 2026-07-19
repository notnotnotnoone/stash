# Grounded answer highlighting — design spec

Date: 2026-07-18
Status: approved; blocked on the SSE streaming plan's Stash-side implementation landing first (see "Design" section's revision note)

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

## Design — revised 2026-07-18 to reconcile with the in-flight SSE streaming plan

**Why this revision exists:** the original design (below-superseded) forced `response_format`
json-schema on the *main* reasoning call so `answer`/`item_ids` came back as one JSON object.
That's fine for a single blocking response, but it actively fights the SSE streaming plan
(`docs/superpowers/specs/2026-07-18-sse-streaming-retry-progress-design.md`), which types the
answer in token-by-token: a JSON-schema-constrained response streamed live would show the user
raw JSON fragments assembling (`{"ans`, `{"answer": "Ye`) instead of clean prose. Since this
plan's own scope note says grounding applies to *every* `/chat` turn, that conflict isn't an edge
case — it would apply to 100% of turns.

**Resolution: decouple prose generation from grounding entirely**, rather than sacrifice the
typing effect for every turn. The main reasoning call stays exactly as it is today —
unconstrained plain prose, streamed normally, no `response_format`, no schema-adherence risk on
the highest-stakes call across FlexRouter's whole model pool. Once that prose is fully
assembled (after the SSE stream's terminal event on the main call), a second, much smaller call
asks only for the grounding signal — which candidate ids the completed answer actually names.
That tiny schema is low-risk to force even on flaky models, and a failure there is cheap: fall
back to `matched_item_ids: []`, the user still gets their fully-typed, fully-functional answer,
they just don't get highlighting for that turn. This is also more consistent with this
codebase's standing philosophy (the LLM makes every judgment call, never a fragile heuristic)
than the alternative of string-matching item names against the finished prose would have been.

**Depends on the SSE streaming plan's Stash-side implementation landing first** — this plan's
backend tasks call `router.agenerate_stream()` and build on the `done`/`failed` SSE event
contract, which doesn't exist in `web_app.py` yet as of this writing.

### 1. Candidate lines gain the item id

`serialize_item` (`web_app.py:105`) currently emits:

```
{name} | {box_id} | {location} | tags: ... | {attrs} | d={distance}
```

It gains a leading `id={item['id']}` field so the second (classification) call has a stable
handle to cite — the main prose call doesn't need ids in its own prompt at all, since it's no
longer the one producing them, but the candidate lines are shared between both calls, so the id
prefix is added unconditionally rather than maintained as two divergent formats:

```
id={id} | {name} | {box_id} | {location} | tags: ... | {attrs} | d={distance}
```

`prompt_sent` (already surfaced in the Inspector panel for debugging) will show the ids too —
that's expected and fine.

### 2. The main reasoning call is unchanged

The existing `router.agenerate_stream(messages=llm_messages, tier="default")` call (from the SSE
plan) stays exactly as it is — no `response_format`, no schema, plain prose, streamed as `delta`
events exactly as that plan already designed. This plan adds nothing to that call.

### 3. A second, small classification call after the prose completes

Once the main call's accumulated text is complete (its own `done`-equivalent point in the SSE
handler), issue one more call — not streamed, since its output is a short id list the user never
reads token-by-token — with a minimal forced schema:

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "matched_items",
    "schema": {
      "type": "object",
      "properties": {
        "item_ids": { "type": "array", "items": { "type": "integer" } }
      },
      "required": ["item_ids"],
      "additionalProperties": false
    }
  }
}
```

Its prompt: the id-prefixed candidate lines, plus the *already-generated* answer text, asking
only "which of these candidate ids does this answer actually name or assert something about."

**Why `response_format` is safe to force here even though it wasn't safe on the main call:**
`flexrouter/client.py`'s requirement that `message["content"]` be present (or it raises
`ProviderError`, triggering failover) still applies, but the failure mode is now isolated —
if this small call's `response_format` handling misbehaves on some provider, only the
grounding signal is lost (falls back to `[]`), never the user-visible prose. No native
tool-calling is used here either, for the same `content`-must-be-present reason as before.

Whether this second call goes through `agenerate_stream()` (for retry visibility) or the plain
blocking `generate()` is an implementation choice for the plan, not fixed here — either way, a
total failure on this call must degrade to `matched_item_ids: []`, never surface as a user-facing
error (the user already has their real answer by this point; a failed classification pass is not
worth interrupting them over).

### 4. `SYSTEM_PROMPT` — no change needed for the main call

Since the main call no longer produces `item_ids`, its existing grounding language ("never
assert ownership without a real candidate") is untouched. The second call gets its own short,
separate instruction (not part of `SYSTEM_PROMPT`) — just the classification task described
above.

### 5. Parsing and fallback

The second call's response is parsed as JSON:

- **Success:** `item_ids` (list[int]), validated as a subset of the ids present in the fill (drop
  any that aren't — defensive, not expected to fire under a working schema).
- **Parse failure, schema mismatch, or the call failing outright** (any exception): fall back to
  `matched_item_ids = []`. Log a warning including the failure detail, so frequency is visible.
  This never affects `answer`, which was already fully determined by the first call.
- The all-providers-unreachable refusal path for the *main* call is unchanged in behavior; it
  sets `matched_item_ids = []` directly (the classification call never runs if there's no real
  answer to classify).

### 6. `/chat`'s `done` SSE event gains a field

The SSE plan's `done` event (see its spec, "Event Protocol" table) carries the same fields the
old JSON response body had. This plan adds one more:

```json
{
  "type": "done",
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

`matched_item_ids` is the second call's parsed `item_ids` list (or `[]` on any fallback/refusal
path). The `failed` event gains no new field — a total failure on the main call never reaches
the classification step at all.

### 7. Frontend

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
- The main reasoning call's mocked response is NOT schema-constrained in tests (plain prose
  in, plain prose `delta`/`done` events out) — proving the main call genuinely wasn't changed.
- A mocked classification-call response with valid JSON round-trips into `matched_item_ids` in
  the `done` event.
- A mocked classification-call response with malformed/non-conforming JSON, or one that raises,
  falls back to `matched_item_ids: []` without affecting `answer` or failing the request.
- `item_ids` referencing an id not present in the fill are dropped rather than passed through.
- The all-providers-unreachable path (on the *main* call) returns `matched_item_ids: []` without
  ever attempting the classification call.

**Frontend:**
- `scene.test.ts`: new cases for the `matchedIds` highlight treatment, alongside the existing
  `itemOpacity`/`neighbourIds` tests.
- `App.tsx`-level: `matched_item_ids` from a chat response correctly derives the `matchedIds`
  passed to `Projector`.

## Open items carried forward (not in this spec)

- Tiered token-budget escalation (4k → 12k → accept-none) — discussed in this session, separate
  spec/plan.
- If `response_format` structured-output adherence turns out to be unreliable on the actual
  routed providers even for the small classification call, native tool-calling becomes worth
  revisiting for that call specifically — at the cost of a `flexrouter/client.py` change in the
  separate router repo. Lower stakes than in the original design, since it's now isolated to a
  call whose only job is producing `matched_item_ids`, not the user-visible answer.
- Whether the classification call should show any visible "confirming matches…" status to the
  user, or run silently between the main answer finishing and `done` firing — left to Task-level
  implementation judgment, not fixed here.
