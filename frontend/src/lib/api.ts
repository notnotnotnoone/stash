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

async function asJson<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    throw new Error(`${resp.status} ${resp.statusText}`);
  }
  return (await resp.json()) as T;
}

export async function fetchItems(): Promise<ItemsResponse> {
  const resp = await fetch("/items");
  return asJson<ItemsResponse>(resp);
}

export async function chat(messages: ChatMessage[]): Promise<ChatResponse> {
  const resp = await fetch("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });
  return asJson<ChatResponse>(resp);
}
