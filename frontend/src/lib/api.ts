/** Thin fetch wrappers for the two endpoints the frontend calls.
 *
 *  Vite proxies /items, /chat, and /photos to the backend during `npm run
 *  dev` (see vite.config.ts); in production these are same-origin, served by
 *  the same FastAPI process that serves the built frontend. Either way a
 *  relative path is correct.
 *
 *  Both throw on a non-2xx response — the caller (App.tsx) is responsible for
 *  catching and rendering the error; a failed chat turn must never blank the
 *  map (see App.tsx).
 */
import type {
  ChatMessage,
  ChatStreamEvent,
  IngestUploadResponse,
  ItemsResponse,
  LoadDemoResponse,
  LoadDemoStatus,
  ProjectionStage,
  DemoDataset,
  SaveItemsResponse,
  ProjectionStageName,
} from "@/types";

/** fetch() itself throws a bare `TypeError: Failed to fetch` (Chrome) /
 *  `NetworkError when attempting to fetch resource.` (Firefox) when the
 *  request never got a response at all — backend not running, wrong port,
 *  CORS, offline. That text alone doesn't say which endpoint or why, so it
 *  was surfacing as an opaque "Failed to fetch" in the UI with nothing to
 *  act on. This distinguishes that case from an HTTP error response (which
 *  did reach the server) and attaches the endpoint plus, for HTTP errors,
 *  the response body — most of this API's error responses are JSON with a
 *  `detail` field (FastAPI's default shape) or plain text, either of which
 *  is more useful than the status line alone. Logged to the console in full
 *  either way, since the on-screen banner is necessarily short.
 */
async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(url, init);
  } catch (cause) {
    const err = new Error(
      `Could not reach ${url} — is the backend running? ` +
        `(${cause instanceof Error ? cause.message : String(cause)})`,
    );
    console.error("[api] network failure", { url, init, cause });
    throw err;
  }

  if (!resp.ok) {
    const body = await resp.text().catch(() => "");
    let detail = body;
    try {
      const parsed = JSON.parse(body);
      detail = typeof parsed?.detail === "string" ? parsed.detail : body;
    } catch {
      // Not JSON — use the raw body text as-is.
    }
    const err = new Error(
      `${resp.status} ${resp.statusText} from ${url}` + (detail ? ` — ${detail}` : ""),
    );
    console.error("[api] HTTP error", { url, status: resp.status, statusText: resp.statusText, body });
    throw err;
  }

  return (await resp.json()) as T;
}

export async function fetchItems(): Promise<ItemsResponse> {
  return requestJson<ItemsResponse>("/items");
}

export async function fetchProjectionStatus(): Promise<ProjectionStage> {
  return requestJson<ProjectionStage>("/projection-status");
}

export async function uploadInbox(
  boxId: string,
  files: Record<string, File>,
): Promise<IngestUploadResponse> {
  const form = new FormData();
  form.append("box_id", boxId);
  for (const [field, file] of Object.entries(files)) {
    form.append(field, file);
  }
  return requestJson<IngestUploadResponse>("/ingest-upload", { method: "POST", body: form });
}

export async function saveItems(
  boxId: string,
  location: string,
  items: unknown[],
  locationPhoto: string | null,
  contentsPhoto: string | null,
): Promise<SaveItemsResponse> {
  return requestJson<SaveItemsResponse>("/save-items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      box_id: boxId,
      location,
      items,
      location_photo: locationPhoto,
      contents_photo: contentsPhoto,
    }),
  });
}

export async function fetchIngestionPrompt(): Promise<string> {
  const resp = await fetch("/ingestion-prompt");
  if (!resp.ok) {
    throw new Error(`${resp.status} ${resp.statusText} from /ingestion-prompt`);
  }
  return resp.text();
}

export async function loadDemo(dataset: DemoDataset, confirm: boolean): Promise<LoadDemoResponse> {
  return requestJson<LoadDemoResponse>("/dev/load-demo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dataset, confirm }),
  });
}

export async function fetchLoadDemoStatus(): Promise<LoadDemoStatus> {
  return requestJson<LoadDemoStatus>("/dev/load-demo-status");
}

/** SSE frames are separated by a blank line; each is `data: <json>`. A
 *  chunk from the stream reader can split a frame across two reads (or
 *  bundle multiple frames into one), so this buffers partial input across
 *  calls rather than assuming one read = one frame. */
function parseSseChunk(buffer: string): { events: ChatStreamEvent[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: ChatStreamEvent[] = [];
  for (const part of parts) {
    const line = part.trim();
    if (!line) continue;
    if (!line.startsWith("data: ")) continue;
    events.push(JSON.parse(line.slice("data: ".length)) as ChatStreamEvent);
  }
  return { events, rest };
}

export async function chat(
  messages: ChatMessage[],
  onEvent: (event: ChatStreamEvent) => void,
): Promise<void> {
  let resp: Response;
  try {
    resp = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages }),
    });
  } catch (cause) {
    console.error("[api] network failure", { url: "/chat", cause });
    throw new Error(
      `Could not reach /chat — is the backend running? ` +
        `(${cause instanceof Error ? cause.message : String(cause)})`,
    );
  }

  if (!resp.ok || !resp.body) {
    const body = await resp.text().catch(() => "");
    console.error("[api] HTTP error", { url: "/chat", status: resp.status, body });
    throw new Error(`${resp.status} ${resp.statusText} from /chat` + (body ? ` — ${body}` : ""));
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSseChunk(buffer);
    buffer = parsed.rest;
    for (const event of parsed.events) onEvent(event);
  }
}
