import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchProjectionStatus } from "@/lib/api";
import { emptyStateLabel, pollProjectionStatus } from "@/lib/projectionStatus";

vi.mock("@/lib/api", () => ({
  fetchProjectionStatus: vi.fn(),
}));

const mockedFetchProjectionStatus = vi.mocked(fetchProjectionStatus);

describe("pollProjectionStatus", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    mockedFetchProjectionStatus.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  const makeStatus = (stage: string) => ({
    stage: stage as any,
    current_inventory: { item_count: 0, max_id: 0 },
    cache: { has_cache: false, is_ready: false },
    stage_descriptions: {
      idle: "Idle",
      reading_inventory: "Reading inventory…",
      computing_layout: "Computing layout…",
      grouping_items: "Grouping items…",
      ready: "Ready",
    },
  });

  it("fetches immediately on start and reports the stage", async () => {
    const status = makeStatus("reading_inventory");
    mockedFetchProjectionStatus.mockResolvedValue(status);
    const onStage = vi.fn();

    pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    expect(onStage).toHaveBeenCalledWith(status);
  });

  it("keeps polling at the given interval until stopped", async () => {
    const status = makeStatus("computing_layout");
    mockedFetchProjectionStatus.mockResolvedValue(status);
    const onStage = vi.fn();

    pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    await vi.advanceTimersByTimeAsync(1000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(1000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(3);
  });

  it("stops polling once the returned stop function is called", async () => {
    const status = makeStatus("grouping_items");
    mockedFetchProjectionStatus.mockResolvedValue(status);
    const onStage = vi.fn();

    const stop = pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    stop();

    await vi.advanceTimersByTimeAsync(5000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1);
  });
});

describe("emptyStateLabel", () => {
  const makeStatus = (stage: string) => ({
    stage: stage as any,
    current_inventory: { item_count: 0, max_id: 0 },
    cache: { has_cache: false, is_ready: false },
    stage_descriptions: {
      reading_inventory: "Reading inventory…",
      computing_layout: "Computing layout…",
      grouping_items: "Grouping items…",
      idle: "Idle",
      ready: "Ready",
    },
  });

  it("returns null for idle (a genuinely empty inventory, nothing has run)", () => {
    expect(emptyStateLabel(makeStatus("idle"))).toBeNull();
  });

  it("returns null for ready (fit is done, not actively running)", () => {
    expect(emptyStateLabel(makeStatus("ready"))).toBeNull();
  });

  it("returns human-readable text for each in-progress stage", () => {
    expect(emptyStateLabel(makeStatus("reading_inventory"))).toEqual({
      title: "Reading inventory…",
      details: ["Building initial projection…", "Now: reading inventory…"],
    });
    expect(emptyStateLabel(makeStatus("computing_layout"))).toEqual({
      title: "Computing layout…",
      details: expect.arrayContaining(["Building initial projection…", "Now: computing layout…"]),
    });
    expect(emptyStateLabel(makeStatus("grouping_items"))).toEqual({
      title: "Grouping items…",
      details: expect.arrayContaining(["Building initial projection…", "Now: grouping items…"]),
    });
  });
});
