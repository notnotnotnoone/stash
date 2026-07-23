/** Polling + display logic for the cold-start loading indicator (see
 *  docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md §3).
 *  Kept out of App.tsx/Projector.tsx so it's testable without a DOM, same as
 *  lib/chat.ts's event-folding logic.
 */
import { fetchProjectionStatus } from "@/lib/api";
import type { ProjectionStage } from "@/types";

/** Polls GET /projection-status (via fetchProjectionStatus) every intervalMs,
 *  starting immediately. Returns a stop function; call it once the caller no
 *  longer needs updates (e.g. its own initial fetchItems() resolved/errored,
 *  or it's unmounting) — no further requests fire after that. A failed poll
 *  is swallowed rather than propagated: this is a best-effort loading hint,
 *  not something that should ever surface as a page-level error. */
export function pollProjectionStatus(
  onStage: (stage: ProjectionStage) => void,
  intervalMs = 1000,
): () => void {
  let stopped = false;

  const tick = () => {
    fetchProjectionStatus()
      .then((stage) => {
        if (!stopped) onStage(stage);
      })
      .catch(() => {});
  };

  tick();
  const id = setInterval(tick, intervalMs);

  return () => {
    stopped = true;
    clearInterval(id);
  };
}

/** Human-readable text for the projector's empty-state loading indicator, or
 *  null when there's nothing actively running and the caller should fall back
 *  to its default empty-state text instead. That's true for both "idle"
 *  (nothing has ever run — a genuinely empty inventory) and "ready" (the last
 *  fit already finished — if items is still empty at that point, it's real). */
export function emptyStateLabel(stage: ProjectionStage): string | null {
  switch (stage) {
    case "reading_inventory":
      return "Reading inventory…";
    case "computing_layout":
      return "Computing layout…";
    case "grouping_items":
      return "Grouping items…";
    case "idle":
    case "ready":
      return null;
  }
}
