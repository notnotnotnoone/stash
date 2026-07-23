/** Polling + display logic for the cold-start loading indicator (see
 *  docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md §3).
 *  Kept out of App.tsx/Projector.tsx so it's testable without a DOM, same as
 *  lib/chat.ts's event-folding logic.
 */
import { fetchProjectionStatus } from "@/lib/api";
import type { ProjectionStage, ProjectionStageName } from "@/types";

export interface LoadingDisplay {
  title: string | null;
  details: string[];
}

/** Polls GET /projection-status (via fetchProjectionStatus) every intervalMs,
 *  starting immediately. Returns a stop function; call it once the caller no
 *  longer needs updates (e.g. its own initial fetchItems() resolved/errored,
 *  or it's unmounting) — no further requests fire after that. A failed poll
 *  is swallowed rather than propagated: this is a best-effort loading hint,
 *  not something that should ever surface as a page-level error. */
export function pollProjectionStatus(
  onStage: (status: ProjectionStage) => void,
  intervalMs = 1000,
): () => void {
  let stopped = false;

  const tick = () => {
    fetchProjectionStatus()
      .then((status) => {
        if (!stopped) onStage(status);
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

/** Human-readable display for the projector's empty-state loading indicator, or
 *  null when there's nothing actively running and the caller should fall back
 *  to its default empty-state text instead. That's true for both "idle"
 *  (nothing has ever run — a genuinely empty inventory) and "ready" (the last
 *  fit already finished — if items is still empty at that point, it's real). */
export function emptyStateLabel(status: ProjectionStage): LoadingDisplay | null {
  const stageName = status.stage as ProjectionStageName;
  const inventory = status.current_inventory;
  const cache = status.cache;

  if (stageName === "idle" || stageName === "ready") {
    return null;
  }

  const details: string[] = [];

  // Inventory info
  if (inventory.item_count > 0) {
    details.push(`${inventory.item_count.toLocaleString()} items in inventory`);
  }

  // Cache status
  if (cache.has_cache && cache.cached_item_count !== undefined) {
    const method = cache.projection_method || "unknown method";
    details.push(`Projection cached: ${cache.cached_item_count} items (${method})`);
    if (cache.cluster_count !== undefined) {
      details.push(`Organized into ${cache.cluster_count} groups`);
    }
  } else {
    details.push("Building initial projection…");
  }

  // Timing info for recent fits
  if (cache.projection_fit_ms !== undefined && cache.projection_fit_ms !== null) {
    const fitSec = (cache.projection_fit_ms / 1000).toFixed(1);
    details.push(`Last layout computed in ${fitSec}s`);
  }

  // Current operation
  const stageDesc = status.stage_descriptions[stageName];
  if (stageDesc) {
    details.push(`Now: ${stageDesc.toLowerCase()}`);
  }

  return {
    title: stageDesc || "Loading…",
    details,
  };
}
