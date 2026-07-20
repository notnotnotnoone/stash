import { describe, expect, it } from "vitest";

import {
  appendAssistantTurn,
  appendUserTurn,
  applyStreamEvent,
  startAssistantTurn,
  turnsToMessages,
  type ChatTurn,
} from "@/lib/chat";
import type { ChatResponse } from "@/types";

function fakeResponse(over: Partial<ChatResponse> = {}): ChatResponse {
  return {
    answer: "Yes — you have a power bank in SHED-01.",
    query_xyz: [0, 0, 0],
    geometry_nearest: { name: "power bank", box_id: "SHED-01", distance: 0.3 },
    results: [],
    pipeline: [{ stage: "embed", ms: 10, detail: "text-embedding-3-small" }],
    prompt_sent: "Query: ...",
    location_photo: null,
    error: null,
    ...over,
  };
}

describe("turnsToMessages", () => {
  it("strips render-only fields down to {role, content} in order", () => {
    const turns: ChatTurn[] = [
      { role: "user", content: "do I have a power bank" },
      {
        role: "assistant",
        content: "Yes.",
        geometryNearest: { name: "power bank", box_id: "SHED-01", distance: 0.3 },
        pipeline: [{ stage: "embed", ms: 10, detail: "x" }],
      },
      { role: "user", content: "what about a charger" },
    ];

    expect(turnsToMessages(turns)).toEqual([
      { role: "user", content: "do I have a power bank" },
      { role: "assistant", content: "Yes." },
      { role: "user", content: "what about a charger" },
    ]);
  });

  it("returns an empty array for an empty transcript", () => {
    expect(turnsToMessages([])).toEqual([]);
  });
});

describe("appendUserTurn", () => {
  it("appends a user turn without mutating the input array", () => {
    const turns: ChatTurn[] = [{ role: "user", content: "first" }];
    const next = appendUserTurn(turns, "second");

    expect(turns).toHaveLength(1);
    expect(next).toEqual([
      { role: "user", content: "first" },
      { role: "user", content: "second" },
    ]);
  });
});

describe("appendAssistantTurn", () => {
  it("carries geometry_nearest and pipeline onto the rendered turn", () => {
    const turns: ChatTurn[] = [{ role: "user", content: "do I have a power bank" }];
    const response = fakeResponse();

    const next = appendAssistantTurn(turns, response);

    expect(next).toHaveLength(2);
    expect(next[1]).toEqual({
      role: "assistant",
      content: response.answer,
      geometryNearest: response.geometry_nearest,
      pipeline: response.pipeline,
    });
  });

  it("carries a null geometry_nearest through unchanged", () => {
    const response = fakeResponse({ geometry_nearest: null });
    const next = appendAssistantTurn([], response);

    expect(next[0].geometryNearest).toBeNull();
  });
});

describe("startAssistantTurn + applyStreamEvent", () => {
  it("records retry progress from attempt/attempt_failed events", () => {
    let turns = startAssistantTurn([]);
    turns = applyStreamEvent(turns, {
      type: "attempt", attempt: 1, max_attempts: 21, provider: "groq", model: "llama-3.3-70b-versatile",
    });
    expect(turns[0].retryStatus).toEqual({ attempt: 1, maxAttempts: 21, provider: "groq", model: "llama-3.3-70b-versatile" });
    turns = applyStreamEvent(turns, {
      type: "attempt_failed", attempt: 1, max_attempts: 21, provider: "groq", model: "llama-3.3-70b-versatile", reason: "rate_limited",
    });
    expect(turns[0].retryStatus?.attempt).toBe(1);
  });

  it("appends delta text and clears retryStatus once text starts", () => {
    let turns = startAssistantTurn([]);
    turns = applyStreamEvent(turns, { type: "attempt", attempt: 1, max_attempts: 21, provider: "p", model: "m" });
    turns = applyStreamEvent(turns, { type: "delta", text: "The " });
    turns = applyStreamEvent(turns, { type: "delta", text: "camping gear you're missing..." });
    expect(turns[0].content).toBe("The camping gear you're missing...");
    expect(turns[0].retryStatus).toBeNull();
  });

  it("done finalizes the turn and clears streaming", () => {
    let turns = startAssistantTurn([]);
    turns = applyStreamEvent(turns, { type: "delta", text: "Yes." });
    turns = applyStreamEvent(turns, {
      type: "done", answer: "Yes.", query_xyz: [0, 0, 0], geometry_nearest: null,
      results: [], pipeline: [], prompt_sent: "", location_photo: null, error: null,
    });
    expect(turns[0]).toMatchObject({ content: "Yes.", streaming: false, retryStatus: null });
  });

  it("done with no prior deltas uses the event's answer field directly", () => {
    let turns = startAssistantTurn([]);
    turns = applyStreamEvent(turns, {
      type: "done", answer: "Please enter a question.", query_xyz: [0, 0, 0],
      geometry_nearest: null, results: [], pipeline: [], prompt_sent: "",
      location_photo: null, error: null,
    });
    expect(turns[0].content).toBe("Please enter a question.");
  });

  it("failed marks the turn as failed and renders the error as content — never blank", () => {
    let turns = startAssistantTurn([]);
    turns = applyStreamEvent(turns, { type: "attempt", attempt: 5, max_attempts: 21, provider: "p", model: "m" });
    turns = applyStreamEvent(turns, {
      type: "failed",
      error: "I can't answer that right now — the reasoning model is unreachable.",
    });
    expect(turns[0]).toMatchObject({
      failed: true,
      streaming: false,
      content: "I can't answer that right now — the reasoning model is unreachable.",
    });
  });

  it("applyStreamEvent on an empty turns array is a no-op, not a crash", () => {
    expect(applyStreamEvent([], { type: "delta", text: "x" })).toEqual([]);
  });
});
