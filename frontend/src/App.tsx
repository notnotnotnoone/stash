import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import { ColorByPicker } from "@/components/ColorByPicker";
import { DivergencePanel } from "@/components/DivergencePanel";
import { Inspector } from "@/components/Inspector";
import { PipelineStrip } from "@/components/PipelineStrip";
import { Projector } from "@/components/Projector";
import { GooeyInput } from "@/components/ui/gooey-input";
import { fetchItems, search } from "@/lib/api";
import type { ColorMode, ProjectorItem } from "@/lib/scene";
import type { Item, ItemsItem, ProjectionMeta, SearchResponse } from "@/types";
import "@/styles/tokens.css";
import "@/styles/app.css";

/** An inventory item from GET /items becomes a ProjectorItem only once it has
 *  a position — an item with no embedding row (xyz: null) is skipped rather
 *  than plotted at a fabricated origin (see ItemsItem in types.ts). */
function toProjectorItem(item: ItemsItem): ProjectorItem | null {
  if (item.xyz === null) return null;
  return {
    id: item.id,
    name: item.name,
    box_id: item.box_id,
    location: item.location,
    tags: item.tags,
    attributes: item.attributes,
    xyz: item.xyz,
    cluster: item.cluster,
  };
}

/** The Inspector expects a full `Item` — distance and in_fill are required
 *  there, even though neither is ever rendered (see Inspector.tsx). A point
 *  selected from the resting-state inventory (GET /items, no query yet)
 *  carries neither, so they're backfilled here rather than left undefined;
 *  the values are inert placeholders, never displayed. */
function toSelectedItem(item: ProjectorItem): Item {
  return {
    id: item.id,
    name: item.name,
    box_id: item.box_id,
    location: item.location,
    tags: item.tags,
    attributes: item.attributes,
    xyz: item.xyz,
    cluster: item.cluster ?? null,
    distance: item.distance ?? 0,
    in_fill: item.in_fill ?? true,
  };
}

export function App() {
  const [items, setItems] = useState<ItemsItem[]>([]);
  const [projection, setProjection] = useState<ProjectionMeta | null>(null);
  const [boxes, setBoxes] = useState<string[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [activeTag, setActiveTag] = useState<string | null>(null);
  const [colorMode, setColorMode] = useState<ColorMode>("box");
  const [selectedItem, setSelectedItem] = useState<Item | null>(null);
  const [searchResponse, setSearchResponse] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [query, setQuery] = useState("");

  // The map renders populated before any search — the app's resting state is
  // your inventory, sitting in space.
  useEffect(() => {
    let cancelled = false;
    fetchItems()
      .then((data) => {
        if (cancelled) return;
        setItems(data.items);
        setProjection(data.projection);
        setBoxes(data.boxes);
        setTags(data.tags);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load inventory.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSearch = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const q = query.trim();
      if (!q) return;
      setLoading(true);
      setError(null);
      search(q)
        .then((resp) => setSearchResponse(resp))
        // A failed search renders --miss and leaves the map exactly as it
        // was — never blank the view on a search error.
        .catch((err: unknown) => {
          setError(err instanceof Error ? err.message : "Search failed.");
        })
        .finally(() => setLoading(false));
    },
    [query],
  );

  const handleSelectItem = useCallback((item: ProjectorItem | null) => {
    setSelectedItem(item === null ? null : toSelectedItem(item));
  }, []);

  const inventoryProjectorItems = useMemo(
    () => items.map(toProjectorItem).filter((it): it is ProjectorItem => it !== null),
    [items],
  );

  // A live search's results[] cover the whole inventory (not just the fill),
  // carrying distance/in_fill the resting state doesn't have — swap to it
  // wholesale rather than merging, so in_fill dimming works.
  const projectorItems: ProjectorItem[] = searchResponse
    ? searchResponse.results
    : inventoryProjectorItems;

  const neighbourIds = useMemo(
    () => (searchResponse ? searchResponse.results.filter((r) => r.in_fill).map((r) => r.id) : []),
    [searchResponse],
  );

  return (
    <div className="app-shell">
      <header className="app-topbar">
        <span className="app-title">STASH</span>
        <span className="app-count">
          {items.length} items · {boxes.length} boxes
        </span>
        <ColorByPicker
          tags={tags}
          activeTag={activeTag}
          onSelectTag={setActiveTag}
          colorMode={colorMode}
          onSetColorMode={setColorMode}
        />
        {/* GooeyInput exposes no onSubmit/onKeyDown of its own — Enter inside
            its <input type="search"> relies on the browser's default
            single-input form submission, which is why it's wrapped in a
            <form> here rather than wired directly. */}
        <form className="app-search" onSubmit={handleSearch}>
          <GooeyInput
            value={query}
            onValueChange={setQuery}
            placeholder="Ask about your stuff…"
          />
        </form>
      </header>

      {error && (
        <div className="app-error" role="alert">
          {error}
        </div>
      )}

      <main className="app-projector">
        <Projector
          items={projectorItems}
          queryXyz={searchResponse ? searchResponse.query_xyz : null}
          neighbourIds={neighbourIds}
          activeTag={activeTag}
          colorMode={colorMode}
          onSelectItem={handleSelectItem}
        />
      </main>

      <footer className="app-footer">
        {/* DivergencePanel and PipelineStrip are scaffolding for a search that
            has happened — at rest (no query ever run) they have nothing to
            report and rendering them anyway reads as broken UI ("answer by
            reasoning →" with nothing after the arrow). Mount them the moment
            a search is INITIATED (loading true), not only once the response
            lands: hitting search is the user's signal that they want to see
            the pipeline work, and the existing pending/placeholder logic in
            both components already knows how to show that in-flight state.
            Waiting for searchResponse would mean staring at nothing for
            however long the request takes, which fights the whole point of
            showing progressive, real-measured work. Once mounted, a panel
            stays mounted for the rest of the session (searchResponse persists
            after loading ends) — nothing here un-mounts on a later idle tick. */}
        {(loading || searchResponse) && (
          <DivergencePanel
            geometryNearest={searchResponse?.geometry_nearest ?? null}
            answer={searchResponse?.answer ?? ""}
            loading={loading}
          />
        )}
        {(loading || searchResponse) && (
          <PipelineStrip steps={searchResponse?.pipeline ?? []} loading={loading} />
        )}
        <Inspector
          item={selectedItem}
          promptSent={searchResponse?.prompt_sent ?? null}
          projection={projection}
          error={searchResponse?.error ?? null}
          open={inspectorOpen}
          onToggle={() => setInspectorOpen((open) => !open)}
        />
      </footer>
    </div>
  );
}

export default App;
