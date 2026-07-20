import type {
  ChatMessage,
  ChatResponse,
  ChatStreamEvent,
  GeometryNearest,
  PipelineStep,
} from "@/types";

export type ChatRole = "user" | "assistant";

/** Retry progress for the in-flight attempt — shown while streaming and no
 *  delta has arrived yet. Cleared the moment real text starts, since a
 *  visible answer growing in place is a stronger progress signal than the
 *  attempt counter. */
export interface RetryStatus {
  attempt: number;
  maxAttempts: number;
  provider: string;
  model: string;
}

/** The client-side render model for one turn -- a ChatMessage plus the display-only
 *  metadata an assistant turn carries (geometry_nearest, pipeline timings). ChatResponse
 *  never nests history, so this is the one place a turn's rendering metadata gets
 *  attached, alongside the running transcript App.tsx holds in state. */
export interface ChatTurn {
  role: ChatRole;
  content: string;
  geometryNearest?: GeometryNearest | null;
  pipeline?: PipelineStep[];
  /** True from the first event of this turn until a terminal (done/failed)
   *  event arrives. */
  streaming?: boolean;
  retryStatus?: RetryStatus | null;
  /** True if this turn ended in a `failed` event rather than `done` — the
   *  turn still renders (content holds the error message), it just renders
   *  as an error rather than a normal answer. This is the fix for the old
   *  "failed turn shows nothing" bug: a failure is now a real turn, not an
   *  absence of one. */
  failed?: boolean;
}

/** Strips render-only fields down to exactly what POST /chat accepts, in order. */
export function turnsToMessages(turns: ChatTurn[]): ChatMessage[] {
  return turns.map((turn) => ({ role: turn.role, content: turn.content }));
}

/** Appends a new user turn. The caller sends turnsToMessages(result) as that request's body. */
export function appendUserTurn(turns: ChatTurn[], content: string): ChatTurn[] {
  return [...turns, { role: "user", content }];
}

/** Starts a new in-progress assistant turn, ready to receive stream events.
 *  Call once per chat() call, before the event loop begins — every
 *  subsequent event for this turn goes through applyStreamEvent instead. */
export function startAssistantTurn(turns: ChatTurn[]): ChatTurn[] {
  return [...turns, { role: "assistant", content: "", streaming: true, retryStatus: null }];
}

/** Folds one SSE event into the transcript's last turn (which must be the
 *  in-progress assistant turn started by startAssistantTurn). Pure — same
 *  turns + same event always produces the same result, independent of the
 *  fetch/stream plumbing that produces the events. */
export function applyStreamEvent(turns: ChatTurn[], event: ChatStreamEvent): ChatTurn[] {
  if (turns.length === 0) return turns;
  const last = turns[turns.length - 1];
  const head = turns.slice(0, -1);

  switch (event.type) {
    case "attempt":
    case "attempt_failed":
      return [
        ...head,
        {
          ...last,
          retryStatus: {
            attempt: event.attempt,
            maxAttempts: event.max_attempts,
            provider: event.provider,
            model: event.model,
          },
        },
      ];
    case "delta":
      return [
        ...head,
        { ...last, content: last.content + event.text, retryStatus: null },
      ];
    case "done":
      return [
        ...head,
        {
          ...last,
          // Early-exit responses (empty query, empty inventory, empty fill)
          // never emit a delta — their whole answer arrives in this one
          // event, so content must come from here when nothing was
          // streamed in incrementally.
          content: last.content || event.answer,
          geometryNearest: event.geometry_nearest,
          pipeline: event.pipeline,
          streaming: false,
          retryStatus: null,
        },
      ];
    case "failed":
      return [
        ...head,
        { ...last, content: event.error, streaming: false, retryStatus: null, failed: true },
      ];
    default:
      return turns;
  }
}

/** @deprecated superseded by startAssistantTurn + applyStreamEvent — kept only
 *  if any other call site still references the old one-shot response shape;
 *  delete this if grep finds none. */
export function appendAssistantTurn(turns: ChatTurn[], response: ChatResponse): ChatTurn[] {
  return [
    ...turns,
    {
      role: "assistant",
      content: response.answer,
      geometryNearest: response.geometry_nearest,
      pipeline: response.pipeline,
    },
  ];
}
