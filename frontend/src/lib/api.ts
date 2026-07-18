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
import type { ChatMessage, ChatResponse, ItemsResponse } from "@/types";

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

export async function chat(messages: ChatMessage[]): Promise<ChatResponse> {
  return requestJson<ChatResponse>("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });
}
