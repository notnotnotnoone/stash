import { useCallback, useEffect, useState } from "react";

import { fetchItems, loadDemo } from "@/lib/api";
import { canConfirmDelete, DELETE_CONFIRM_WORD } from "@/lib/devConfirm";
import type { DemoDataset } from "@/types";
import "@/styles/dev.css";

type LoadStatus = { kind: "idle" } | { kind: "loading" } | { kind: "done"; boxes: number; items: number } | { kind: "error"; message: string };

export function DevPage() {
  const [counts, setCounts] = useState<{ boxes: number; items: number } | null>(null);
  const [dataset, setDataset] = useState<DemoDataset>("small");
  const [typed, setTyped] = useState("");
  const [status, setStatus] = useState<LoadStatus>({ kind: "idle" });

  const refreshCounts = useCallback(() => {
    fetchItems().then((data) => setCounts({ boxes: data.boxes.length, items: data.items.length }));
  }, []);

  useEffect(() => {
    refreshCounts();
  }, [refreshCounts]);

  const handleLoad = useCallback(() => {
    const hasExisting = (counts?.boxes ?? 0) > 0;
    const confirm = hasExisting ? canConfirmDelete(typed) : true;
    if (hasExisting && !confirm) return;

    setStatus({ kind: "loading" });
    loadDemo(dataset, confirm)
      .then((resp) => {
        setStatus({ kind: "done", boxes: resp.boxes, items: resp.items });
        setTyped("");
        refreshCounts();
      })
      .catch((err: unknown) => {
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
