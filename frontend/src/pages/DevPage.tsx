import { useCallback, useEffect, useState } from "react";

import { fetchItems, fetchLoadDemoStatus, loadDemo } from "@/lib/api";
import { canConfirmDelete, DELETE_CONFIRM_WORD } from "@/lib/devConfirm";
import { emptyStateLabel, pollProjectionStatus, type LoadingDisplay } from "@/lib/projectionStatus";
import type { DemoDataset, LoadDemoStatus } from "@/types";
import "@/styles/dev.css";

type LoadStatus =
  | { kind: "idle" }
  | { kind: "loading"; detail: string | LoadingDisplay; percent: number | null }
  | { kind: "done"; boxes: number; items: number }
  | { kind: "error"; message: string };

const LOAD_DEMO_POLL_MS = 500;

/** Turns a raw /dev/load-demo-status poll into what the button/status line
 *  shows, plus a 0-100 fill percent for the progress bar ("null" = stage has
 *  no known total yet, so the bar renders as an indeterminate sweep instead
 *  of a fraction). "clearing" and "embedding" are the two real stages the
 *  backend reports (see web_app.py's _load_demo_progress); anything before
 *  the first poll lands is "Starting…". */
function loadDemoDetail(s: LoadDemoStatus): { detail: string; percent: number | null } {
  if (s.stage === "clearing") return { detail: "Clearing existing inventory…", percent: null };
  if (s.stage === "embedding") {
    if (s.total > 0) {
      const percent = Math.round((s.done / s.total) * 100);
      return { detail: `Embedding items: ${s.done} / ${s.total} (${percent}%)`, percent };
    }
    return { detail: "Embedding items…", percent: null };
  }
  return { detail: "Starting…", percent: null };
}

export function DevPage() {
  const [counts, setCounts] = useState<{ boxes: number; items: number } | null>(null);
  const [dataset, setDataset] = useState<DemoDataset>("small");
  const [typed, setTyped] = useState("");
  const [status, setStatus] = useState<LoadStatus>({ kind: "idle" });

  const refreshCounts = useCallback(() => {
    return fetchItems().then((data) => setCounts({ boxes: data.boxes.length, items: data.items.length }));
  }, []);

  useEffect(() => {
    refreshCounts();
  }, [refreshCounts]);

  // The Dev tools page (?dev=1) is a separate full page load from the main
  // app — see App.tsx's matching comment. Loading demo data here changes the
  // DB out from under the main page; refetch if the browser restores this
  // page from bfcache (e.g. Back button after checking the result there).
  useEffect(() => {
    const handlePageShow = (e: PageTransitionEvent) => {
      if (e.persisted) refreshCounts();
    };
    window.addEventListener("pageshow", handlePageShow);
    return () => window.removeEventListener("pageshow", handlePageShow);
  }, [refreshCounts]);

  const handleLoad = useCallback(() => {
    const hasExisting = (counts?.boxes ?? 0) > 0;
    const confirm = hasExisting ? canConfirmDelete(typed) : true;
    if (hasExisting && !confirm) return;

    setStatus({ kind: "loading", detail: "Starting…", percent: null });

    // Two phases give feedback here: /dev/load-demo-status while the POST
    // itself is running (clearing the DB, then embedding in batches — see
    // web_app.py's on_progress plumbing through stash.db.seed_boxes_batched),
    // then /projection-status once the POST resolves and refreshCounts()'s
    // GET /items triggers a fresh 3D-layout fit. Without both, "mega" looks
    // frozen on a static "Loading…" for however long the fit + embedding
    // actually take.
    let loadStatusStopped = false;
    const pollLoadStatus = () => {
      fetchLoadDemoStatus()
        .then((s) => {
          if (loadStatusStopped) return;
          const { detail, percent } = loadDemoDetail(s);
          setStatus((current) => (current.kind === "loading" ? { kind: "loading", detail, percent } : current));
        })
        .catch(() => {});
    };
    pollLoadStatus();
    const loadStatusPollId = setInterval(pollLoadStatus, LOAD_DEMO_POLL_MS);

    loadDemo(dataset, confirm)
      .then((resp) => {
        loadStatusStopped = true;
        clearInterval(loadStatusPollId);
        setStatus({ kind: "loading", detail: "Computing 3D layout…", percent: null });

        const stopProjectionPoll = pollProjectionStatus((stage) => {
          setStatus((current) =>
            current.kind === "loading"
              ? { kind: "loading", detail: emptyStateLabel(stage) ?? "Finishing up…", percent: null }
              : current,
          );
        });

        return refreshCounts().finally(() => {
          stopProjectionPoll();
          setStatus({ kind: "done", boxes: resp.boxes, items: resp.items });
          setTyped("");
        });
      })
      .catch((err: unknown) => {
        loadStatusStopped = true;
        clearInterval(loadStatusPollId);
        setStatus({ kind: "error", message: err instanceof Error ? err.message : "Load failed." });
      });
  }, [counts, dataset, typed, refreshCounts]);

  const hasExisting = (counts?.boxes ?? 0) > 0;
  const canSubmit = !hasExisting || canConfirmDelete(typed);

  return (
    <div className="dev-page">
      <h1>Dev tools</h1>
      <p className="dev-warning">
        Only reachable via <code>?dev=1</code>. Loading demo data erases the current inventory permanently.
      </p>
      <a href="/" className="dev-back-link">
        ← Back to inventory
      </a>

      <div className="dev-counts">
        {counts ? `Current: ${counts.boxes} boxes, ${counts.items} items` : "Loading current counts…"}
      </div>

      <label className="dev-field">
        Dataset
        <select value={dataset} onChange={(e) => setDataset(e.target.value as DemoDataset)}>
          <option value="small">small (~20 items)</option>
          <option value="large">large (~250-500 items)</option>
          <option value="mega">mega (~2500 items)</option>
        </select>
      </label>

      {hasExisting && (
        <label className="dev-field">
          Type {DELETE_CONFIRM_WORD} to erase {counts?.boxes} boxes / {counts?.items} items and reload:
          <input value={typed} onChange={(e) => setTyped(e.target.value)} />
        </label>
      )}

      <button type="button" disabled={!canSubmit || status.kind === "loading"} onClick={handleLoad}>
        {status.kind === "loading" ? "Loading…" : "Load demo data"}
      </button>

      {status.kind === "loading" && (
        <div className="dev-status dev-status-progress" role="status">
          <div className="dev-progress-text">
            {typeof status.detail === "string"
              ? status.detail
              : status.detail?.title || "Loading…"}
          </div>
          <div className="dev-progress-bar" data-indeterminate={status.percent === null}>
            <div
              className="dev-progress-fill"
              style={status.percent !== null ? { width: `${status.percent}%` } : undefined}
            />
          </div>
        </div>
      )}
      {status.kind === "done" && (
        <div className="dev-status dev-status-ok" role="status">
          Loaded {status.items} items across {status.boxes} boxes.
        </div>
      )}
      {status.kind === "error" && (
        <div className="dev-status dev-status-error" role="alert">
          {status.message}
        </div>
      )}
    </div>
  );
}

export default DevPage;
