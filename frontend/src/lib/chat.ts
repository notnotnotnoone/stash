import type { ChatMessage, ChatResponse, GeometryNearest, PipelineStep } from "@/types";

export type ChatRole = "user" | "assistant";

/** The client-side render model for one turn -- a ChatMessage plus the display-only
 *  metadata an assistant turn carries (geometry_nearest, pipeline timings). ChatResponse
 *  never nests history, so this is the one place a turn's rendering metadata gets
 *  attached, alongside the running transcript App.tsx holds in state. */
export interface ChatTurn {
  role: ChatRole;
  content: string;
  geometryNearest?: GeometryNearest | null;
  pipeline?: PipelineStep[];
}

/** Strips render-only fields down to exactly what POST /chat accepts, in order. */
export function turnsToMessages(turns: ChatTurn[]): ChatMessage[] {
  return turns.map((turn) => ({ role: turn.role, content: turn.content }));
}

/** Appends a new user turn. The caller sends turnsToMessages(result) as that request's body. */
export function appendUserTurn(turns: ChatTurn[], content: string): ChatTurn[] {
  return [...turns, { role: "user", content }];
}

/** Appends the assistant's reply, carrying the per-turn geometry/pipeline metadata the
 *  transcript renders alongside it. */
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
