import { describe, expect, it } from "vitest";

import {
  appendAssistantTurn,
  appendUserTurn,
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
