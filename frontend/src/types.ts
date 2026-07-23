/** Mirrors the `/chat` response pinned in .superpowers/sdd/v3-contract.md.
 *  Wave-2 components build against these. If the backend and these disagree,
 *  the contract file wins — report it, don't patch around it. */

export type ChatRole = "user" | "assistant";

/** One turn as POST /chat's request body carries it -- exactly {role, content},
 *  no per-turn metadata. ChatTurn (lib/chat.ts) is the richer client-side
 *  render model; turnsToMessages() strips it back down to this shape. */
export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface Tag {
  tag: string;
  confidence: number;
}

export interface Attribute {
  key: string;
  value: string;
  confidence: number;
}

/** Attribute values at or above this shaped the item's embedding; below it,
 *  the attribute is still shown and still sent to the model, but was kept out
 *  of the vector. Render the two states differently — the gate is the visible
 *  proof that confidence is functional rather than decorative. */
export const CONFIDENCE_GATE = 0.8;

export interface Item {
  id: number;
  name: string;
  box_id: string;
  location: string;
  tags: Tag[];
  attributes: Attribute[];
  distance: number;
  xyz: [number, number, number];
  /** Emergent cluster label from stash/clustering.py, matching ItemsItem.cluster --
   *  present so colorMode: "cluster" stays accurate after a search, not just in
   *  the pre-search GET /items resting state. */
  cluster: number | null;
  /** Whether this item made the 4k-token budget cut and was sent to the model. */
  in_fill: boolean;
}

/** The geometry's opinion. Display only — it never gated the answer.
 *  It exists so the UI can show the nearest-by-vector being confidently wrong
 *  while the model is right (e.g. "screwdriver" -> box of screws @ 0.96 -> "no"). */
export interface GeometryNearest {
  name: string;
  box_id: string;
  distance: number;
}

export type PipelineStage = "embed" | "fill" | "project" | "reason";

export interface PipelineStep {
  stage: PipelineStage;
  ms: number;
  /** e.g. "text-embedding-3-small" | "128 of 300 items, 3.9k tok" | "cerebras/zai-glm-4.7" */
  detail: string;
}

export interface ChatResponse {
  answer: string;
  query_xyz: [number, number, number];
  geometry_nearest: GeometryNearest | null;
  results: Item[];
  pipeline: PipelineStep[];
  /** The exact content of the latest user message actually sent to the model
   *  (candidate dump included). Shown in the inspector. */
  prompt_sent: string;
  location_photo: string | null;
  /** Full exception detail when every provider in the tier failed, e.g.
   *  "RouterBusy: All retries exhausted for tier 'default'". Null on success. */
  error: string | null;
  /** Ids of every item `answer` actually names or asserts something about, parsed by a
   *  separate classification call made after the answer finishes (see web_app.py's
   *  _parse_matched_item_ids). Empty when nothing was asserted, or when that
   *  classification call failed or didn't parse — a classification failure still
   *  leaves `answer` fully intact, just with no items to highlight for that turn. */
  matched_item_ids: number[];
}

export type ProjectionMethod = "pca" | "umap";

export interface ProjectionMeta {
  method: ProjectionMethod;
  n_items: number;
  /** PCA only — null for UMAP, which has no explained-variance concept.
   *  Surface this: 2D PCA on 20 items explained only 21.5% of variance, and
   *  the projection's honesty about that is a feature. */
  explained_variance: [number, number, number] | null;
}

/** One item as `GET /items` returns it — the whole inventory, positioned.
 *  Distinct from `Item` (a `/search` result): no `distance`/`in_fill` since
 *  there is no query yet, but a `cluster` label from stash/clustering.py.
 *  `xyz` is null (not [0,0,0]) for an item with no embedding row, so the
 *  frontend can skip plotting it instead of rendering a phantom point at the
 *  projection's centre. */
export interface ItemsItem {
  id: number;
  name: string;
  box_id: string;
  location: string;
  tags: Tag[];
  attributes: Attribute[];
  xyz: [number, number, number] | null;
  cluster: number | null;
}

export interface ItemsResponse {
  items: ItemsItem[];
  boxes: string[];
  tags: string[];
  projection: ProjectionMeta | null;
}

export type ProjectionStageName =
  | "idle"
  | "reading_inventory"
  | "computing_layout"
  | "grouping_items"
  | "ready";

export interface ProjectionCacheStatus {
  has_cache: boolean;
  is_ready: boolean;
  cached_item_count?: number;
  cached_fingerprint?: [number, number];
  projection_method?: string;
  projection_import_ms?: number | null;
  projection_fit_ms?: number | null;
  cluster_count?: number;
}

export interface ProjectionInventory {
  item_count: number;
  max_id: number;
}

export interface ProjectionStageStatus {
  stage: ProjectionStageName;
  current_inventory: ProjectionInventory;
  cache: ProjectionCacheStatus;
  stage_descriptions: Record<ProjectionStageName, string>;
}

/** Full response from GET /projection-status */
export type ProjectionStage = ProjectionStageStatus;

export interface AttemptEvent {
  type: "attempt";
  attempt: number;
  max_attempts: number;
  provider: string;
  model: string;
}

export interface AttemptFailedEvent {
  type: "attempt_failed";
  attempt: number;
  max_attempts: number;
  provider: string;
  model: string;
  reason: "rate_limited" | "provider_error";
}

export interface DeltaEvent {
  type: "delta";
  text: string;
}

/** Same fields ChatResponse always had, plus the `type` discriminant --
 *  this IS the terminal-success SSE event's payload. */
export interface DoneEvent extends ChatResponse {
  type: "done";
}

export interface FailedEvent {
  type: "failed";
  error: string;
}

export type ChatStreamEvent =
  | AttemptEvent
  | AttemptFailedEvent
  | DeltaEvent
  | DoneEvent
  | FailedEvent;

export interface IngestUploadResponse {
  box_id: string;
  saved_files: string[];
}

export interface SaveItemsResponse {
  saved: number;
  box_id: string;
}

export type DemoDataset = "small" | "large" | "mega";

export interface LoadDemoResponse {
  boxes: number;
  items: number;
}

/** Mirrors web_app.py's _load_demo_progress — what GET /dev/load-demo-status
 *  reports while a POST /dev/load-demo is in flight. "clearing" is the brief
 *  pre-embedding delete; "embedding" is the batched OpenAI calls, where
 *  done/total actually move; "idle" is both the not-yet-started and the
 *  just-finished state (done/total hold the last load's final counts either
 *  way, so a page load between requests shows nothing stale-looking). */
export interface LoadDemoStatus {
  stage: "idle" | "clearing" | "embedding";
  done: number;
  total: number;
}
