# SSE Streaming + Retry Progress — Design

## Problem

Two related complaints surfaced in the same session:

1. **A failed chat turn renders as nothing.** `App.tsx`'s `handleSend` catches a
   `chat()` rejection and only sets the page-level `.app-error` banner — it never
   appends anything to the transcript. The user's message sits there with no
   reply at all, indistinguishable from a bug.
2. **Retries are invisible.** FlexRouter's `default` tier (what Stash's `/chat`
   uses) has 55 configured models and `retries: 20` (21 attempts, 1s backoff) —
   a bad stretch can already take 20+ seconds with zero feedback. The user wants
   this made visible as it happens: "1/10 models tried"-style progress, not a
   silent wait.

The explicit requirement, in the user's words: **the AI response must never be
blank.** Every chat turn ends in one of exactly two states — a real answer, or a
clearly surfaced error. Silence is the one outcome that must become impossible.

Separately, the user opted to also get the classic token-by-token typing effect
once a model responds (not just retry visibility), since both require the same
streaming transport.

## Scope

This is a cross-repo change:

- **`C:\projects\router\flexrouter`** — the shared routing library. Needs a new
  streaming API. Must not break the existing blocking `generate()`/`agenerate()`,
  which other consumers besides Stash may depend on.
- **`C:\projects\boxes`** — Stash's backend (`web_app.py`'s `/chat` endpoint) and
  frontend (`api.ts`, `App.tsx`, `ChatPanel.tsx`, `lib/chat.ts`).

Two separate git histories, two separate implementation passes. This spec
covers the whole feature; the implementation plan(s) that follow will need to
account for the repo boundary (likely two plans, sequenced — FlexRouter's
streaming API has to exist before Stash can call it).

**Out of scope:**
- Changing FlexRouter's retry count, backoff, or model pool — the ask is
  visibility into the existing retry behavior, not different retry behavior.
- Any change to `embed`/`fill`/`project` pipeline stages — they stay exactly as
  they are today (synchronous, computed before the LLM call). Only the `reason`
  stage becomes streamed.
- A dual-mode `/chat` (JSON *and* SSE). This replaces the current JSON contract
  outright, same as the `/search` → `/chat` replacement earlier — no parallel
  endpoint.

## Architecture

```
Browser (ChatPanel) ── SSE over fetch() ── Stash /chat (StreamingResponse)
                                                   │
                                                   ▼
                                    FlexRouter.agenerate_stream()
                                                   │
                                        (existing retry loop,
                                         now yielding events)
                                                   │
                                                   ▼
                                    client.py: stream_chat() per attempt
                                    (OpenAI-compatible `stream: true`,
                                     shared across all 55 configured models —
                                     they're all accessed via the same
                                     `/chat/completions`-shaped endpoint today,
                                     so this is one implementation, not 55)
```

SSE (Server-Sent Events) over a `fetch()`-initiated stream, not `EventSource`
(native `EventSource` can't carry the POST body `/chat` needs — the message
history) and not WebSocket (this is one-directional, server-push-only; a
WebSocket's bidirectional connection lifecycle would be pure overhead here).

## Event Protocol

The contract both repos speak. Each SSE frame is `data: <json>\n\n`, JSON
tagged by `type`:

| Type | Fields | When |
|---|---|---|
| `attempt` | `attempt`, `max_attempts`, `provider`, `model` | Right before trying a model. |
| `attempt_failed` | `attempt`, `max_attempts`, `provider`, `model`, `reason` (`"rate_limited"` \| `"provider_error"`) | That attempt died; another is about to start. |
| `delta` | `text` | A chunk of the answer, once a model has committed and is responding. Many in sequence. |
| `done` | `answer`, `query_xyz`, `geometry_nearest`, `results`, `pipeline`, `prompt_sent`, `location_photo`, `error` (always `null` here) | Terminal success event. Same field names as today's `ChatResponse` — only the delivery mechanism changes, not the shape downstream code (Inspector, geometry rendering) already consumes. |
| `failed` | `error` | Terminal failure event — every attempt across the tier exhausted. This is the guaranteed non-blank outcome. |

**Invariant:** every request ends in exactly one `done` or one `failed` event.
No code path may end the stream without emitting one of these two.

## FlexRouter changes

New method on the router class, additive alongside the existing
`generate()`/`agenerate()` (unchanged, still blocking, for any other
consumer):

```python
async def agenerate_stream(
    self, messages: list[dict], tier: str, ...
) -> AsyncIterator[StreamEvent]
```

Reuses the existing retry loop shape in `_router.py` (`for attempt in
range(retries + 1)`), yielding an `attempt`/`attempt_failed` pair around each
try instead of looping silently. Once a `select()`ed route's HTTP call
succeeds, delegates to a new `client.py` method —
`stream_chat(route, messages, **kwargs) -> AsyncIterator[str]` — that opens
the request with `stream: true` and yields text deltas as they arrive,
parsing the provider's SSE chunks (OpenAI-compatible `choices[0].delta.content`
shape, which is uniform across the configured providers today given they're
all already treated identically by the non-streaming path).

**No retry once a model commits.** A `RateLimitError`/`ProviderError` raised
*before* the first delta arrives still triggers the existing retry-to-next-model
behavior. A failure *after* streaming has started (connection drop mid-response)
does not retry — it terminates the stream as a `failed` event. Stitching
partial output from one model onto a retry with a different model would produce
an incoherent answer; better to fail cleanly and let the user re-ask.

## Stash backend changes

`web_app.py`'s `/chat` handler:
- Stays a `POST`, same request body shape (`{messages: [...]}`).
- Response becomes `StreamingResponse(..., media_type="text/event-stream")`.
- `embed`/`fill`/`project` pipeline stages run exactly as today, synchronously,
  before the stream opens.
- The `reason` stage calls `router.agenerate_stream(...)` and the handler
  translates each yielded event into an SSE frame in real time.
- The `done` event's payload is built the same way the current JSON response
  body already is (same candidate-fill data, same geometry/pipeline
  construction) — just emitted as the final SSE frame instead of returned
  directly.

## Stash frontend changes

- **`lib/api.ts`**: `chat()` no longer returns `Promise<ChatResponse>`. It
  takes an event-handler callback (or returns an `AsyncIterable` — final
  choice left to the implementer) and parses the SSE stream by reading
  `resp.body` via `ReadableStream`/`TextDecoder`, splitting on blank lines,
  stripping the `data: ` prefix, `JSON.parse`-ing each frame.
- **`lib/chat.ts`**: new pure function folding a stream event into turn state
  (e.g. `applyStreamEvent(turn, event) -> turn`), unit-tested the same way
  `appendAssistantTurn` already is — this keeps the state-transition logic
  testable independent of the fetch/stream plumbing, consistent with this
  file's existing pure/impure split.
- **`App.tsx`**: `handleSend` restructured to consume the stream and update a
  single in-progress turn incrementally, rather than awaiting one Promise.
- **`ChatPanel.tsx`**: `ThinkingRow`'s generic shimmer is replaced with live
  retry text (e.g. "trying model 4 of 21…") while `attempt`/`attempt_failed`
  events arrive, then switches to rendering the answer growing in place as
  `delta` events arrive. On `failed`, the turn renders as a visible
  error-shaped assistant bubble in the transcript itself — not only the
  page-level banner — which is the direct fix for the blank-turn bug.

**Two failure modes stay distinct**, since they mean different things:
- Can't reach `/chat` at all (backend down, network failure) — the
  `.app-error` page banner treatment already fixed this session. The SSE
  stream never opens, so no `failed` event is involved.
- Reached the backend, but every model attempt failed — a `failed` event,
  now rendered as an in-transcript error bubble.

The Inspector's "reasoning error" panel keeps working unchanged: `error` is
still a plain string-or-null field on the terminal event, same as today.

## Testing

- **FlexRouter**: unit tests on `agenerate_stream()` — mock the client to
  simulate N failed attempts then a success, assert the exact event sequence;
  a separate test for total exhaustion producing a `failed`-equivalent
  (raised or yielded, implementer's call, but must be unambiguous to the
  caller).
- **Stash backend**: a test that parses the actual SSE bytes `/chat` emits
  for a mocked router, asserting event order and the terminal event's shape
  matches today's `ChatResponse` fields.
- **Stash frontend**: unit tests on the new `applyStreamEvent` pure function
  in `lib/chat.ts` — given a sequence of events, assert the resulting turn
  state at each step. This is where most of the test value lives; the
  fetch/stream-reading plumbing itself is thin and mirrors `scene.ts`'s
  existing "pure logic is tested, the I/O-owning half is verified by hand"
  split.

## Open implementation questions (for the plan, not this spec)

- Exact Python type for `StreamEvent` (dataclass union vs. `TypedDict` union) —
  implementer's call, follow whatever convention `_router.py` and `client.py`
  already use for their return/exception types.
- Whether `agenerate_stream()` raises on total exhaustion (mirroring
  `RouterBusy` today) or yields a terminal event instead of raising — needs
  deciding before the FlexRouter implementation plan is written, since it
  changes the Stash-side call site's error handling shape.
