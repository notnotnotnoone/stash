import { useCallback, useState, type ChangeEvent, type FormEvent } from "react";

import { copyText } from "@/lib/clipboard";
import { fetchIngestionPrompt, uploadInbox } from "@/lib/api";
import "@/styles/upload.css";

type UploadStatus = { kind: "idle" } | { kind: "saving" } | { kind: "done"; savedFiles: string[] } | { kind: "error"; message: string };

export function UploadPage() {
  const [boxId, setBoxId] = useState("");
  const [locationFile, setLocationFile] = useState<File | null>(null);
  const [contentsFiles, setContentsFiles] = useState<File[]>([]);
  const [status, setStatus] = useState<UploadStatus>({ kind: "idle" });
  const [copyLabel, setCopyLabel] = useState("Copy ingestion prompt");
  const [copyError, setCopyError] = useState<string | null>(null);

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
        .then((resp) => setStatus({ kind: "done", savedFiles: resp.saved_files }))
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

  return (
    <div className="upload-page">
      <h1>Upload box photos</h1>
      <p className="upload-hint">
        Drops photos straight into <code>inbox/&#123;BOX_ID&#125;/</code>. This page never analyzes them —
        paste the ingestion prompt into Claude Desktop afterward to review and save the items.
      </p>

      <form onSubmit={handleSubmit} className="upload-form">
        <label className="upload-field">
          Box ID
          <input value={boxId} onChange={(e) => setBoxId(e.target.value)} placeholder="SHED-01" />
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
          Saved: {status.savedFiles.join(", ")}. Now paste the ingestion prompt into Claude Desktop and show
          it the photos.
        </div>
      )}
      {status.kind === "error" && (
        <div className="upload-status upload-status-error" role="alert">
          {status.message}
        </div>
      )}
    </div>
  );
}

export default UploadPage;
