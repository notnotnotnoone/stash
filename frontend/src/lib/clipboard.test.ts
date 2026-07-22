import { describe, expect, it, vi } from "vitest";

import { copyText } from "@/lib/clipboard";

describe("copyText", () => {
  it("calls the provided writer with the given text", async () => {
    const writer = vi.fn().mockResolvedValue(undefined);
    await copyText("hello world", writer);
    expect(writer).toHaveBeenCalledWith("hello world");
  });

  it("propagates a writer rejection rather than swallowing it", async () => {
    const writer = vi.fn().mockRejectedValue(new Error("denied"));
    await expect(copyText("x", writer)).rejects.toThrow("denied");
  });
});
