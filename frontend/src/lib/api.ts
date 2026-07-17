/** Thin fetch wrappers for the two endpoints the frontend calls.
 *
 *  Vite proxies /items, /search, and /photos to the backend during `npm run
 *  dev` (see vite.config.ts); in production these are same-origin, served by
 *  the same FastAPI process that serves the built frontend. Either way a
 *  relative path is correct.
 *
 *  Both throw on a non-2xx response — the caller (App.tsx) is responsible for
 *  catching and rendering the error; a search failure must never blank the
 *  map (see App.tsx).
 */
import type { ItemsResponse, SearchResponse } from "@/types";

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

export async function search(query: string): Promise<SearchResponse> {
  const resp = await fetch("/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  return asJson<SearchResponse>(resp);
}
