import { useCallback, useState, type ChangeEvent, type FormEvent } from "react";

import { copyText } from "@/lib/clipboard";
import { fetchIngestionPrompt, saveItems, uploadInbox } from "@/lib/api";
import "@/styles/upload.css";

type UploadStatus = { kind: "idle" } | { kind: "saving" } | { kind: "done"; savedFiles: string[] } | { kind: "error"; message: string };
type SaveStatus = { kind: "idle" } | { kind: "saving" } | { kind: "done"; count: number } | { kind: "error"; message: string };

export function UploadPage() {
  const [boxId, setBoxId] = useState("");
  const [location, setLocation] = useState("");
  const [locationFile, setLocationFile] = useState<File | null>(null);
  const [contentsFiles, setContentsFiles] = useState<File[]>([]);
  const [status, setStatus] = useState<UploadStatus>({ kind: "idle" });
  const [copyLabel, setCopyLabel] = useState("Copy ingestion prompt");
  const [copyError, setCopyError] = useState<string | null>(null);

  const [savedFiles, setSavedFiles] = useState<string[]>([]);
  const [itemsJson, setItemsJson] = useState("");
  const [saveStatus, setSaveStatus] = useState<SaveStatus>({ kind: "idle" });

  const MAX_CONTENTS_PHOTOS = 3;

  const handleContentsChange = useCallback((e: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(e.target.files ?? []);
    if (selected.length > MAX_CONTENTS_PHOTOS) {
      setStatus({
        kind: "error",
        message: `You selected ${selected.length} contents photos, but only the first ${MAX_CONTENTS_PHOTOS} will be uploaded — the endpoint supports up to ${MAX_CONTENTS_PHOTOS} contents photos.`,
      });
      setContentsFiles(selected.slice(0, MAX_CONTENTS_PHOTOS));
      return;
    }
    setContentsFiles(selected);
  }, []);

  const handleSubmit = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const trimmed = boxId.trim();
      if (!trimmed || (!locationFile && contentsFiles.length === 0)) {
        setStatus({ kind: "error", message: "Box ID and at least one photo are required." });
        return;
      }

      const files: Record<string, File> = {};
      if (locationFile) files.location = locationFile;
      contentsFiles.forEach((file, i) => {
        files[contentsFiles.length === 1 ? "contents" : `contents_${i + 1}`] = file;
      });

      setStatus({ kind: "saving" });
      uploadInbox(trimmed, files)
        .then((resp) => {
          setStatus({ kind: "done", savedFiles: resp.saved_files });
          setSavedFiles(resp.saved_files);
        })
        .catch((err: unknown) =>
          setStatus({ kind: "error", message: err instanceof Error ? err.message : "Upload failed." }),
        );
    },
    [boxId, locationFile, contentsFiles],
  );

  const handleCopyPrompt = useCallback(() => {
    fetchIngestionPrompt()
      .then((text) => copyText(text))
      .then(() => {
        setCopyError(null);
        setCopyLabel("Copied!");
        setTimeout(() => setCopyLabel("Copy ingestion prompt"), 2000);
      })
      .catch((err: unknown) => {
        setCopyError(err instanceof Error ? err.message : "Could not copy prompt.");
        setTimeout(() => setCopyError(null), 4000);
      });
  }, []);

  const handleSaveItems = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const trimmedBoxId = boxId.trim();
      const trimmedLocation = location.trim();
      if (!trimmedBoxId || !trimmedLocation) {
        setSaveStatus({ kind: "error", message: "Box ID and location are required." });
        return;
      }

      let items: unknown;
      try {
        items = JSON.parse(itemsJson);
      } catch {
        setSaveStatus({ kind: "error", message: "That's not valid JSON — paste the items array the chatbot gave you." });
        return;
      }
      if (!Array.isArray(items) || items.length === 0) {
        setSaveStatus({ kind: "error", message: "Expected a non-empty JSON array of items." });
        return;
      }

      const locationPhoto = savedFiles.find((f) => f.startsWith("location")) ?? null;
      const contentsPhoto = savedFiles.find((f) => f.startsWith("contents")) ?? null;

      setSaveStatus({ kind: "saving" });
      saveItems(trimmedBoxId, trimmedLocation, items, locationPhoto, contentsPhoto)
        .then((resp) => setSaveStatus({ kind: "done", count: resp.saved }))
        .catch((err: unknown) =>
          setSaveStatus({ kind: "error", message: err instanceof Error ? err.message : "Save failed." }),
        );
    },
    [boxId, location, itemsJson, savedFiles],
  );

  return (
    <div className="upload-page">
      <h1>Upload box photos</h1>
      <p className="upload-hint">
        Step 1: drop photos straight into <code>inbox/&#123;BOX_ID&#125;/</code>. Step 2: show them to any
        vision-capable chatbot (Claude Desktop is the recommended one, but any chatbot that can look at
        images works) and get back a list of items. Step 3: paste that list below to save it — no MCP or
        special tool access needed on the chatbot's end.
      </p>

      <form onSubmit={handleSubmit} className="upload-form">
        <label className="upload-field">
          Box ID
          <input value={boxId} onChange={(e) => setBoxId(e.target.value)} placeholder="SHED-01" />
        </label>

        <label className="upload-field">
          Location description
          <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Shed, top shelf" />
        </label>

        <label className="upload-field">
          Location photo
          <input type="file" accept="image/*" onChange={(e) => setLocationFile(e.target.files?.[0] ?? null)} />
        </label>

        <label className="upload-field">
          Contents photo(s) (up to {MAX_CONTENTS_PHOTOS})
          <input type="file" accept="image/*" multiple onChange={handleContentsChange} />
        </label>

        <button type="submit" disabled={status.kind === "saving"}>
          {status.kind === "saving" ? "Uploading…" : "Upload"}
        </button>
      </form>

      <button type="button" className="upload-copy-btn" onClick={handleCopyPrompt}>
        {copyLabel}
      </button>
      {copyError && (
        <div className="upload-status upload-status-error" role="alert">
          {copyError}
        </div>
      )}

      {status.kind === "done" && (
        <div className="upload-status upload-status-ok" role="status">
          Saved: {status.savedFiles.join(", ")}. Now paste the ingestion prompt into any vision-capable
          chatbot (Claude Desktop recommended) and show it the photos.
        </div>
      )}
      {status.kind === "error" && (
        <div className="upload-status upload-status-error" role="alert">
          {status.message}
        </div>
      )}

      <form onSubmit={handleSaveItems} className="upload-form upload-items-form">
        <label className="upload-field">
          Items JSON (paste the chatbot's output)
          <textarea
            value={itemsJson}
            onChange={(e) => setItemsJson(e.target.value)}
            placeholder='[{"name": "headlamp", "tags": [{"tag": "camping", "confidence": 0.95}], ...}]'
            rows={8}
          />
        </label>

        <button type="submit" disabled={saveStatus.kind === "saving"}>
          {saveStatus.kind === "saving" ? "Saving…" : "Save items"}
        </button>
      </form>

      {saveStatus.kind === "done" && (
        <div className="upload-status upload-status-ok" role="status">
          Saved {saveStatus.count} item{saveStatus.count === 1 ? "" : "s"} to {boxId}.
        </div>
      )}
      {saveStatus.kind === "error" && (
        <div className="upload-status upload-status-error" role="alert">
          {saveStatus.message}
        </div>
      )}
    </div>
  );
}

export default UploadPage;
