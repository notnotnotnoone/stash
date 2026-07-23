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

  it("fetches immediately on start and reports the stage", async () => {
    mockedFetchProjectionStatus.mockResolvedValue("reading_inventory");
    const onStage = vi.fn();

    pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    expect(onStage).toHaveBeenCalledWith("reading_inventory");
  });

  it("keeps polling at the given interval until stopped", async () => {
    mockedFetchProjectionStatus.mockResolvedValue("computing_layout");
    const onStage = vi.fn();

    pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    await vi.advanceTimersByTimeAsync(1000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(1000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(3);
  });

  it("stops polling once the returned stop function is called", async () => {
    mockedFetchProjectionStatus.mockResolvedValue("grouping_items");
    const onStage = vi.fn();

    const stop = pollProjectionStatus(onStage, 1000);
    await vi.waitFor(() => expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1));

    stop();

    await vi.advanceTimersByTimeAsync(5000);
    expect(mockedFetchProjectionStatus).toHaveBeenCalledTimes(1);
  });
});

describe("emptyStateLabel", () => {
  it("returns null for idle (a genuinely empty inventory, nothing has run)", () => {
    expect(emptyStateLabel("idle")).toBeNull();
  });

  it("returns null for ready (fit is done, not actively running)", () => {
    expect(emptyStateLabel("ready")).toBeNull();
  });

  it("returns human-readable text for each in-progress stage", () => {
    expect(emptyStateLabel("reading_inventory")).toBe("Reading inventory…");
    expect(emptyStateLabel("computing_layout")).toBe("Computing layout…");
    expect(emptyStateLabel("grouping_items")).toBe("Grouping items…");
  });
});
