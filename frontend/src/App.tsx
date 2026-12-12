import { Moon, Orbit, Sun, Upload, Wrench } from "lucide-react";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";

import { ChatPanel } from "@/components/ChatPanel";
import { ColorByPicker } from "@/components/ColorByPicker";
import { Inspector } from "@/components/Inspector";
import { Projector } from "@/components/Projector";
import { chat, fetchItems } from "@/lib/api";
import {
  appendUserTurn,
  applyStreamEvent,
  startAssistantTurn,
  turnsToMessages,
  type ChatTurn,
} from "@/lib/chat";
import { pollProjectionStatus } from "@/lib/projectionStatus";
import type { ColorMode, ProjectorItem } from "@/lib/scene";
import {
  applyTheme,
  persistTheme,
  prefersDarkSystemTheme,
  readStoredTheme,
  resolveInitialTheme,
  type Theme,
} from "@/lib/theme";
import type { ChatResponse, Item, ItemsItem, ProjectionMeta, ProjectionStage } from "@/types";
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
  const [projectionStage, setProjectionStage] = useState<ProjectionStage>({
    stage: "idle",
    current_inventory: { item_count: 0, max_id: 0 },
    cache: { has_cache: false, is_ready: false },
    stage_descriptions: {
      idle: "Idle",
      reading_inventory: "Reading inventory…",
      computing_layout: "Computing layout…",
      grouping_items: "Grouping items…",
      ready: "Ready",
    },
  });
  const [boxes, setBoxes] = useState<string[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [activeTag, setActiveTag] = useState<string | null>(null);
  const [colorMode, setColorMode] = useState<ColorMode>("box");
  const [selectedItem, setSelectedItem] = useState<Item | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [chatResponse, setChatResponse] = useState<ChatResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [draft, setDraft] = useState("");
  // Resolved once, lazily, from localStorage or (failing that) the OS
  // preference — see lib/theme.ts. Applied to <html> synchronously below
  // (useLayoutEffect, not useEffect) so there's no flash of the wrong theme
  // between first paint and the effect running.
  const [theme, setTheme] = useState<Theme>(() =>
    resolveInitialTheme(readStoredTheme(), prefersDarkSystemTheme()),
  );

  useLayoutEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const handleSetTheme = useCallback((next: Theme) => {
    setTheme(next);
    // An explicit click always wins over the system preference from here
    // on — persisting on every selection (not just the first) is what
    // makes that stick even if the user switches back and forth.
    persistTheme(next);
  }, []);

  // The map renders populated before any search — the app's resting state is
  // your inventory, sitting in space. While that first fetch is in flight, a
  // cold backend may still be warming up its projection cache (17-79s on a
  // real restart) — poll /projection-status so Projector can show what's
  // actually happening instead of a static "No items yet." Polling stops the
  // moment fetchItems settles (or this unmounts) — it's only meant to cover
  // that initial wait, not run forever.
  useEffect(() => {
    let cancelled = false;
    const stopPolling = pollProjectionStatus((stage) => {
      if (!cancelled) setProjectionStage(stage);
    });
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
      })
      .finally(() => stopPolling());
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, []);

  // The inventory can change out from under this page without it ever
  // navigating anywhere: the Dev tools page (?dev=1) is a separate tab, not a
  // route in this app, so loading demo data there — or ingesting a box via
  // Claude Desktop/MCP — leaves this tab's one-time mount fetch stale with no
  // signal that anything happened. Re-fetch whenever this tab becomes the
  // active one again: on regaining visibility (switching back from another
  // tab or app — the common case, since the dev page is almost always used
  // in a second tab) and on a bfcache restore (the browser Back button
  // resurrecting this page instead of re-running the mount effect above).
  // Deliberately not polling on an interval or opening a websocket — this
  // only re-checks when a human plausibly just looked at the tab again.
  useEffect(() => {
    const refresh = () => {
      fetchItems()
        .then((data) => {
          setItems(data.items);
          setProjection(data.projection);
          setBoxes(data.boxes);
          setTags(data.tags);
        })
        .catch((err: unknown) => {
          setError(err instanceof Error ? err.message : "Failed to load inventory.");
        });
    };
    const handlePageShow = (e: PageTransitionEvent) => {
      if (e.persisted) refresh();
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") refresh();
    };
    window.addEventListener("pageshow", handlePageShow);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      window.removeEventListener("pageshow", handlePageShow);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  const handleSend = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const text = draft.trim();
      if (!text) return;
      const withUserTurn = appendUserTurn(turns, text);
      const withAssistantTurn = startAssistantTurn(withUserTurn);
      setTurns(withAssistantTurn);
      setDraft("");
      setLoading(true);
      setError(null);

      chat(turnsToMessages(withUserTurn), (event) => {
        setTurns((current) => applyStreamEvent(current, event));
        if (event.type === "done") {
          // Build the same ChatResponse shape the rest of the app (Inspector,
          // the projector) already consumes — `done`'s payload IS that shape.
          setChatResponse(event);
        }
      })
        .catch((err: unknown) => {
          // A connection-level failure (couldn't even reach /chat) — distinct
          // from a `failed` SSE event, which applyStreamEvent already turned
          // into a visible turn. This is the "never even got a stream" case,
          // still worth the page-level banner since no turn was ever started
          // for it to attach to.
          setError(err instanceof Error ? err.message : "Chat request failed.");
        })
        .finally(() => setLoading(false));
    },
    [draft, turns],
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
  const projectorItems: ProjectorItem[] = chatResponse
    ? chatResponse.results
    : inventoryProjectorItems;

  const neighbourIds = useMemo(
    () => (chatResponse ? chatResponse.results.filter((r) => r.in_fill).map((r) => r.id) : []),
    [chatResponse],
  );

  const matchedIds = useMemo(
    () => (chatResponse ? chatResponse.matched_item_ids : []),
    [chatResponse],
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
        <a href="/?upload=1" className="upload-link" title="Add photos of a new box">
          <Upload size={14} />
          Add photos
        </a>
        <a href="/?dev=1" className="upload-link dev-link" title="Dev tools — load demo data">
          <Wrench size={14} />
          Dev tools
        </a>
        <div className="theme-segmented" role="radiogroup" aria-label="Theme">
          <button
            type="button"
            role="radio"
            aria-checked={theme === "light"}
            className={`theme-segment${theme === "light" ? " active" : ""}`}
            title="Light theme"
            onClick={() => handleSetTheme("light")}
          >
            <Sun size={14} />
          </button>
          <button
            type="button"
            role="radio"
            aria-checked={theme === "dark"}
            className={`theme-segment${theme === "dark" ? " active" : ""}`}
            title="Dark theme"
            onClick={() => handleSetTheme("dark")}
          >
            <Moon size={14} />
          </button>
          <button
            type="button"
            role="radio"
            aria-checked={theme === "sim"}
            className={`theme-segment${theme === "sim" ? " active" : ""}`}
            title="Simulation theme"
            onClick={() => handleSetTheme("sim")}
          >
            <Orbit size={14} />
          </button>
        </div>
      </header>

      {error && (
        <div className="app-error" role="alert">
          {error}
        </div>
      )}

      <main className="app-projector">
        <Projector
          items={projectorItems}
          projectionStage={projectionStage}
          queryXyz={chatResponse ? chatResponse.query_xyz : null}
          neighbourIds={neighbourIds}
          matchedIds={matchedIds}
          activeTag={activeTag}
          colorMode={colorMode}
          theme={theme}
          onSelectItem={handleSelectItem}
        />
      </main>

      <footer className="app-footer">
        <ChatPanel
          turns={turns}
          loading={loading}
          value={draft}
          onValueChange={setDraft}
          onSubmit={handleSend}
        />
        <Inspector
          item={selectedItem}
          promptSent={chatResponse?.prompt_sent ?? null}
          projection={projection}
          error={chatResponse?.error ?? null}
          open={inspectorOpen}
          onToggle={() => setInspectorOpen((open) => !open)}
        />
      </footer>

      <span className="watermark">bring your own LLM · local or cloud</span>
    </div>
  );
}

export default App;
