import { describe, expect, it } from "vitest";

import { canConfirmDelete, DELETE_CONFIRM_WORD } from "@/lib/devConfirm";

describe("canConfirmDelete", () => {
  it("is true only for an exact match of the confirm word", () => {
    expect(canConfirmDelete(DELETE_CONFIRM_WORD)).toBe(true);
    expect(canConfirmDelete("DELETE")).toBe(true);
  });

  it("is false for anything else, including near-misses", () => {
    expect(canConfirmDelete("")).toBe(false);
    expect(canConfirmDelete("delete")).toBe(false);
    expect(canConfirmDelete(" DELETE")).toBe(false);
    expect(canConfirmDelete("DELETE ")).toBe(false);
    expect(canConfirmDelete("DELET")).toBe(false);
  });
});
