/** The three.js layer for the projector, kept out of React entirely.
 *
 *  Everything above `createScene` is pure and unit-tested: positioning,
 *  scaling, colour assignment, dimming. Everything below it owns a WebGL
 *  context and is verified by hand. The split is deliberate — the logic that
 *  can be wrong in an interesting way is the logic you can test.
 *
 *  No colour literals live here. Every colour is read from styles/tokens.css
 *  at runtime; a missing token throws rather than guessing.
 */

import * as THREE from "three"
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js"
import { RGBELoader } from "three/examples/jsm/loaders/RGBELoader.js"
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js"
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js"
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js"
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js"

import type { Item } from "@/types"
import studioEnvUrl from "@/assets/studio-env.hdr"

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type ColorMode = "box" | "cluster"

/** An item as the projector consumes it.
 *
 *  Derived from the pinned `Item` in types.ts rather than restated, because
 *  `Item` models a `/search` *result* and the projector is also fed the whole
 *  inventory from `GET /items`. The two payloads genuinely differ:
 *
 *    GET /items   -> id, cluster, xyz    (no distance, no in_fill)
 *    POST /search -> distance, in_fill   (no id, no cluster)
 *
 *  So `distance`/`in_fill` are optional here and `id`/`cluster` are added.
 *  `id` is required because neighbour lines need item identity and names are
 *  not unique — the demo inventory alone holds three items called "shirt".
 */
export type ProjectorItem = Omit<Item, "distance" | "in_fill"> &
  Partial<Pick<Item, "distance" | "in_fill">> & {
    id: number
    /** Emergent cluster label from stash/clustering.py. 1-indexed; null when
     *  the inventory has no projection yet. */
    cluster?: number | null
  }

export interface Normalization {
  center: [number, number, number]
  scale: number
}

export interface TokenSource {
  getPropertyValue(name: string): string
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

/** The categorical palette. Boxes cycle through it; clusters do too — they are
 *  never both on screen at once, since colorMode picks one. tokens.css offers
 *  no second categorical ramp, and --hit/--miss/--warn are semantic and
 *  --query is reserved for the query alone. */
export const BOX_TOKENS = ["--box-1", "--box-2", "--box-3", "--box-4", "--box-5"] as const

/** An item the backend gave no cluster label. Not a palette colour: "no data"
 *  is not a category, and colouring it like one would invent a cluster. */
export const UNCLUSTERED_TOKEN = "--txt-dim"

/** Reserved for the query marker and its neighbour lines. Never an item. */
export const QUERY_TOKEN = "--query"

export const BG_TOKEN = "--bg"

/** The projector's structural (MST) lines connecting every item sphere read
 *  this token rather than --line (which the floor grid still uses). --line
 *  is theme-*adaptive* (pale grey in light mode, slate in dark mode) — the
 *  ask here is the opposite, theme-*inverted*: dark ink against the pale
 *  light-mode ground, white against the near-black dark-mode ground.
 *  --txt-bright already is exactly that (#000000 in the base :root block,
 *  #FFFFFF in :root[data-theme="dark"] — see tokens.css), so no new token is
 *  needed. */
export const STRUCTURE_LINK_TOKEN = "--txt-bright"

export const DIM_OPACITY = 0.15
export const FULL_OPACITY = 1

/** Half-width of the view volume the raw projection is fitted into.
 *
 *  6x a more "natural" choice (10) on purpose. Every distance in the map is
 *  a straight linear function of this number — computeNormalization fits
 *  the widest axis to exactly VIEW_RADIUS, so doubling it doubles every
 *  pairwise distance, tight and loose alike, with zero change to their
 *  *relative* proportions. That's the fix for a real problem this map hit
 *  at its ~2,100-item stress-test scale: item spheres have a fixed physical
 *  size (POINT_RADIUS), so the tightest naturally-occurring clusters ended
 *  up crowded/occluding each other at any camera distance close enough to
 *  read individual items. Multiplying the whole box by 6 gives every
 *  cluster, tight or loose, six times the breathing room it originally had
 *  — which fixes the tightest ones without needing declumpPoints (below) to
 *  do it by clamping close pairs to one identical distance, which was the
 *  first fix tried here and flattened real variation between similar and
 *  less-similar items into a uniform floor. See MIN_ORB_DISTANCE for what
 *  declumping is still for now that this carries the main load. */
export const VIEW_RADIUS = 10 * 6

/** The camera's vertical field of view, in degrees. Pulled out as a constant
 *  (rather than left as a literal in createScene's PerspectiveCamera call)
 *  because fitCameraDistance needs the same number and is unit-tested
 *  independent of a live WebGL context. */
export const CAMERA_FOV_DEGREES = 50

/** Floor for fitCameraDistance's fitted radius. computeNormalization only
 *  guarantees the *widest single axis* reaches VIEW_RADIUS — a small or
 *  lopsided inventory (23 items, say) can have a true bounding radius well
 *  under that, and fitting the camera tightly to it is exactly the point.
 *  But fitting to literally zero (one item, or several stacked near the
 *  centroid) would zoom the camera to point-blank range and crop the
 *  spatial grid down to nothing, losing the "in space" reference the grid
 *  exists to provide. This floor keeps a minimum amount of surrounding grid
 *  visible even for a tiny or tightly-clustered inventory. */
export const MIN_FIT_RADIUS = VIEW_RADIUS * 0.35

/** Headroom past the fitted radius, so the farthest point (and the grid
 *  around it) isn't sitting exactly on the frustum edge. */
export const FIT_PADDING = 1.3

/** World-space radius of an item sphere. Small enough to render cheaply at
 *  300 instances, large enough to hold a visible highlight/shadow once lit.
 *  Deliberately *not* held to a constant screen size — see the points-mesh
 *  comment below for why losing that constant-size behaviour is the point.
 *  Pulled up here (rather than left with the rest of the WebGL constants
 *  below) because MIN_ORB_DISTANCE, a pure/tested value, is defined in
 *  proportion to it. */
export const POINT_RADIUS = 0.16

/** Minimum world-space gap enforced between any two item spheres after
 *  layout (see declumpPoints below) — a safety net, not the main fix for
 *  visual crowding. That job now belongs to VIEW_RADIUS above: multiplying
 *  the whole map by 6 gives every cluster more room while preserving exactly
 *  how much closer any one pair is to another. Clamping pairs to a shared
 *  floor distance (this constant, tried first) does the opposite — every
 *  pair below the floor gets flattened to one identical distance, erasing
 *  the "these two are more similar than those two" signal a floor big enough
 *  to fix real crowding on its own would need. Kept small and only as a
 *  backstop for the case VIEW_RADIUS can't fix: two items landing at or near
 *  the exact same point (a real near-duplicate pair, or literally identical
 *  vectors), which stay just as coincident no matter how much the whole map
 *  is scaled up. 3x POINT_RADIUS leaves a single sphere-radius of daylight —
 *  enough that even a genuine duplicate pair doesn't render as one fused
 *  blob, without clamping enough pairs to flatten real variation. */
export const MIN_ORB_DISTANCE = POINT_RADIUS * 3

/** Caps how far applyHorizontalStretch (below) can widen the X axis, even on
 *  an ultra-wide monitor — past this point the distortion of relative
 *  distances stops buying readability and just looks stretched for its own
 *  sake. */
export const MAX_HORIZONTAL_STRETCH = 1.6

// ---------------------------------------------------------------------------
// Pure logic
// ---------------------------------------------------------------------------

/** Fit raw projection output into the view volume.
 *
 *  The backend returns unnormalized PCA/UMAP output on purpose — its scale is
 *  an artifact of the fit, not a fact about the inventory. We centre on the
 *  centroid and apply a *single* scale to all three axes.
 *
 *  Uniform, not per-axis, and that matters: PCA's third component is genuinely
 *  smaller than its first, and stretching it to fill the box would fabricate
 *  spread the data does not have. The map is only worth looking at while
 *  relative distance still means something.
 */
export function computeNormalization(
  xyzs: readonly (readonly [number, number, number])[],
): Normalization {
  if (xyzs.length === 0) return { center: [0, 0, 0], scale: 1 }

  const center = [0, 1, 2].map(
    (axis) => xyzs.reduce((sum, p) => sum + p[axis], 0) / xyzs.length,
  ) as [number, number, number]

  let maxExtent = 0
  for (const p of xyzs) {
    for (let axis = 0; axis < 3; axis++) {
      maxExtent = Math.max(maxExtent, Math.abs(p[axis] - center[axis]))
    }
  }

  // One item, or every item stacked on the same point: there is no extent to
  // fit. Scale 1 keeps the arithmetic finite instead of emitting NaN.
  return { center, scale: maxExtent > 0 ? VIEW_RADIUS / maxExtent : 1 }
}

/** Apply a normalization. The query is placed with the *items'* normalization
 *  rather than one refitted to include it — otherwise every point on screen
 *  would shift each time the user searched, and the map would stop being a
 *  map. A distant query is therefore allowed to land outside the view volume,
 *  which is honest: it really is out there. */
export function applyNormalization(
  xyz: readonly [number, number, number],
  norm: Normalization,
): [number, number, number] {
  return [0, 1, 2].map((axis) => (xyz[axis] - norm.center[axis]) * norm.scale) as [
    number,
    number,
    number,
  ]
}

/** How much wider than tall the canvas is, clamped so it never shrinks
 *  (a portrait/square canvas gets no stretch — there's no extra horizontal
 *  space to fill) and never exceeds MAX_HORIZONTAL_STRETCH (an ultra-wide
 *  monitor shouldn't distort the layout indefinitely). aspect = canvas
 *  width / height, the same value fitCameraDistance already takes. */
export function horizontalStretchFor(aspect: number): number {
  return Math.min(Math.max(aspect, 1), MAX_HORIZONTAL_STRETCH)
}

/** Widens the X axis alone to make better use of a landscape canvas.
 *
 *  This is a deliberate, narrow departure from computeNormalization's
 *  "uniform scale only" rule above. That rule protects something specific:
 *  an item's relative *distance* to another, which is the whole reason the
 *  map is worth looking at. This step answers to the *screen* instead of the
 *  data — spreading the already-normalized cloud out to fill a wide
 *  monitor's width — so it deliberately runs as a separate step afterward,
 *  not folded into computeNormalization itself. That keeps
 *  computeNormalization's guarantee (and its tests) intact: it's still true
 *  for Y, Z, and for any distance that isn't purely along X.
 */
export function applyHorizontalStretch(
  xyz: readonly [number, number, number],
  stretch: number,
): [number, number, number] {
  return [xyz[0] * stretch, xyz[1], xyz[2]]
}

/** How many relaxation passes declumpPoints (below) runs before giving up.
 *  Most calls converge in far fewer — a pass that moves nothing breaks out
 *  early — this is a ceiling for the rare pathological case (many items
 *  landing on nearly the same spot), not the typical cost.
 *
 *  Tuned empirically, not guessed: at the architecture's stated 100-300 item
 *  target this converges in well under a millisecond regardless of the
 *  number chosen here, but a first pass at this used 8 and left real,
 *  visible overlaps (spheres tens of a unit deep into each other) even at
 *  that scale, let alone the ~2,100-item stress dataset used to load-test
 *  the projector — the single biggest local clump there still had spheres
 *  overlapping by more than a third of their radius after 8 passes. 60
 *  passes clears every genuine overlap at that stress-test scale (checked
 *  directly against its real projected positions — every pair still flagged
 *  "too close" past that point is within 1e-13 of minDist, i.e. floating-
 *  point noise at the boundary, not a visible gap). */
const DECLUMP_ITERATIONS = 60

/** Push apart any two points closer than `minDist`, so a locally dense
 *  pocket of the projection doesn't render as one fused blob of overlapping
 *  spheres.
 *
 *  Runs on final screen-space positions, after normalization and stretching
 *  — it only ever nudges a too-close pair apart by the minimum needed to
 *  clear minDist, along the line between them, and never touches a pair
 *  that's already far enough. That keeps it a decluttering pass rather than
 *  a second layout algorithm: the overall shape and relative arrangement of
 *  the cloud survive, just without any two spheres sitting inside each
 *  other.
 *
 *  O(n^2) per pass, run for a fixed small number of passes rather than to
 *  convergence — at the ~300-item scale this view targets that's cheap, and
 *  a hard iteration cap means a pathological all-at-one-point inventory
 *  degrades to "still a little close" rather than hanging.
 */
export function declumpPoints(
  points: readonly (readonly [number, number, number])[],
  minDist: number,
  iterations: number = DECLUMP_ITERATIONS,
): [number, number, number][] {
  const pts = points.map((p) => [...p] as [number, number, number])
  const minDistSq = minDist * minDist

  for (let pass = 0; pass < iterations; pass++) {
    let movedAny = false
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[j][0] - pts[i][0]
        const dy = pts[j][1] - pts[i][1]
        const dz = pts[j][2] - pts[i][2]
        const distSq = dx * dx + dy * dy + dz * dz
        if (distSq >= minDistSq) continue

        const dist = Math.sqrt(distSq)
        // Coincident (or near-coincident) points have no real direction to
        // push apart along — fall back to a fixed direction offset by the
        // pair's indices, so three or more coincident points don't all get
        // shoved the same way and land right back on top of each other.
        const [nx, ny, nz] =
          dist > 1e-6 ? [dx / dist, dy / dist, dz / dist] : [Math.cos(i - j), Math.sin(i - j), 0]
        const push = (minDist - dist) / 2
        pts[i][0] -= nx * push
        pts[i][1] -= ny * push
        pts[i][2] -= nz * push
        pts[j][0] += nx * push
        pts[j][1] += ny * push
        pts[j][2] += nz * push
        movedAny = true
      }
    }
    if (!movedAny) break
  }
  return pts
}

/** Every distinct box, sorted — so a box's colour depends on the inventory,
 *  not on the order items happened to arrive in. */
export function boxIdsOf(items: readonly ProjectorItem[]): string[] {
  return [...new Set(items.map((i) => i.box_id))].sort()
}

export function boxColorToken(boxId: string, boxes: readonly string[]): string {
  const index = boxes.indexOf(boxId)
  return BOX_TOKENS[Math.max(index, 0) % BOX_TOKENS.length]
}

/** Cluster labels from the backend are 1-indexed. */
export function clusterColorToken(cluster: number | null | undefined): string {
  if (cluster == null) return UNCLUSTERED_TOKEN
  return BOX_TOKENS[(cluster - 1) % BOX_TOKENS.length]
}

export function colorTokenFor(
  item: ProjectorItem,
  mode: ColorMode,
  boxes: readonly string[],
): string {
  return mode === "cluster" ? clusterColorToken(item.cluster) : boxColorToken(item.box_id, boxes)
}

/** Tags are never embedded (OVERHAUL_PLAN decision 9), so CONFIDENCE_GATE —
 *  which governs what reached the vector — has no bearing on carrying a tag. */
export function itemHasTag(item: ProjectorItem, tag: string): boolean {
  return item.tags.some((t) => t.tag === tag)
}

/** Whether this item is one the current answer actually names — driving a
 *  distinct highlight in setItems, separate from the whole-fill dimming
 *  itemOpacity handles. Not itself an opacity/dimming decision. */
export function isMatched(item: ProjectorItem, matchedIds: readonly number[]): boolean {
  return matchedIds.includes(item.id)
}

/** An item is full strength only if it passes every live filter, and drops to
 *  a single DIM_OPACITY floor otherwise — two filters must not compound into
 *  something invisible. */
export function itemOpacity(
  item: ProjectorItem,
  activeTag: string | null,
  searchActive: boolean,
): number {
  const passesTag = activeTag === null || itemHasTag(item, activeTag)
  // GET /items carries no in_fill; only a live search can dim on it.
  const passesFill = !searchActive || item.in_fill !== false
  return passesTag && passesFill ? FULL_OPACITY : DIM_OPACITY
}

/** A minimum spanning tree over every point's position in the
 *  *already-projected* 3D space — not a fresh embedding-distance
 *  computation. `placed` is exactly what the map already shows, so a line
 *  drawn from it is honest about what "connected" means here: connected on
 *  screen, which is what the user can actually judge.
 *
 *  This used to be a k=2 nearest-neighbour graph — enough for a resting
 *  cloud of ~23 items to read as connected clusters, but at real scale (the
 *  100-300 item target from OVERHAUL_PLAN) k=2 regularly left whole clusters
 *  visually stranded: if a cluster's two nearest neighbours were both inside
 *  it, nothing pointed back out to the rest of the cloud, so the "connect
 *  everything" ask silently failed for exactly the clusters most in need of
 *  a link out. An MST fixes that by construction: every point is reachable
 *  from every other, guaranteed, using the fewest edges that can possibly
 *  guarantee it — exactly n-1 for n items (258 lines for today's 259-item
 *  dataset) — so the whole cloud reads as one connected web without
 *  approaching the ~33,000 edges a full n² mesh would draw.
 *
 *  Prim's algorithm, grown from point 0: O(n²), which at n≈300 is cheap
 *  enough that the plain array scan beats the bookkeeping a priority queue
 *  would add, and needs no library. Distances are compared squared —
 *  Prim's only ever needs the *ordering* of candidate edges, never the
 *  actual length, so the sqrt is pure waste.
 */
export function minimumSpanningTreeLinks(
  placed: readonly (readonly [number, number, number])[],
): [number, number][] {
  const n = placed.length
  if (n < 2) return []

  // minDist[v]/viaEdge[v]: the cheapest edge seen so far connecting v to the
  // tree grown so far, and the tree-side endpoint of that edge. Standard
  // Prim's bookkeeping — avoids rescanning every tree/non-tree pair every
  // iteration.
  const inTree = new Array<boolean>(n).fill(false)
  const minDist = new Array<number>(n).fill(Infinity)
  const viaEdge = new Array<number>(n).fill(-1)
  const edges: [number, number][] = []

  minDist[0] = 0
  for (let step = 0; step < n; step++) {
    let u = -1
    let best = Infinity
    for (let v = 0; v < n; v++) {
      if (!inTree[v] && minDist[v] < best) {
        best = minDist[v]
        u = v
      }
    }
    // Can't happen for a finite point set — every non-tree point always has
    // a finite distance to at least one tree point — but guards the array
    // indexing below rather than trusting that invariant silently.
    if (u === -1) break

    inTree[u] = true
    if (viaEdge[u] !== -1) {
      const other = viaEdge[u]
      edges.push(other < u ? [other, u] : [u, other])
    }

    for (let v = 0; v < n; v++) {
      if (inTree[v]) continue
      const dx = placed[u][0] - placed[v][0]
      const dy = placed[u][1] - placed[v][1]
      const dz = placed[u][2] - placed[v][2]
      const sq = dx * dx + dy * dy + dz * dz
      if (sq < minDist[v]) {
        minDist[v] = sq
        viaEdge[v] = u
      }
    }
  }
  return edges
}

/** Camera distance that frames a set of already-projected points so they
 *  fill a comfortable majority of the viewport, rather than floating in a
 *  mostly-empty frame — a fixed `VIEW_RADIUS * 3` distance sized for the
 *  worst case (a full 300-item inventory spanning the whole normalized
 *  volume) leaves a small, sparse, or lopsided inventory occupying a small
 *  fraction of a mostly-black canvas.
 *
 *  Fits the X/Y footprint — the screen-plane extent as seen from the default
 *  camera angle (looking down -Z) — not a Z-inclusive bounding sphere. That
 *  distinction matters in practice: computeNormalization guarantees the
 *  *single widest axis* reaches VIEW_RADIUS, but which axis that is (X, Y,
 *  or the depth axis Z) is an accident of the PCA/UMAP fit, not something
 *  the view should pay for. A sphere-radius fit backs the camera off to
 *  contain whichever axis is widest even when it's Z, which barely changes
 *  anything (Z was never using screen space to begin with) and reproduces
 *  the original empty-frame problem. Fitting X/Y only means the frame is
 *  sized to what's actually visible at rest. The tradeoff: if the user then
 *  orbits the camera to expose the Z extent side-on, a point can end up
 *  outside the frustum — acceptable, since OrbitControls' scroll-to-zoom is
 *  always available to back off further, and that's a user-initiated
 *  action rather than the resting state looking broken.
 *
 *  `aspect` (canvas width / height) still matters, now per-axis: a wide
 *  landscape canvas has more horizontal FOV at a given distance, so the same
 *  X extent needs *less* distance to fit than it would on a square canvas.
 */
export function fitCameraDistance(
  points: readonly (readonly [number, number, number])[],
  aspect: number,
  fovDegrees: number = CAMERA_FOV_DEGREES,
  padding: number = FIT_PADDING,
): number {
  let maxX = MIN_FIT_RADIUS
  let maxY = MIN_FIT_RADIUS
  for (const [x, y] of points) {
    if (Math.abs(x) > maxX) maxX = Math.abs(x)
    if (Math.abs(y) > maxY) maxY = Math.abs(y)
  }
  const halfFovY = (fovDegrees * Math.PI) / 360
  const halfFovX = Math.atan(Math.tan(halfFovY) * aspect)
  const distanceForY = (maxY * padding) / Math.tan(halfFovY)
  const distanceForX = (maxX * padding) / Math.tan(halfFovX)
  return Math.max(distanceForY, distanceForX)
}

/** Reads a design token. Throws rather than falling back, because a silent
 *  fallback here is a hardcoded colour by another name. */
export function resolveToken(source: TokenSource, name: string): string {
  const value = source.getPropertyValue(name).trim()
  if (!value) {
    throw new Error(`Design token ${name} is not defined — is styles/tokens.css loaded?`)
  }
  return value
}

/** Whether the Simulation theme's sim-only render features (infinite
 *  shader grid, bloom, shimmer) should be active. Takes the raw
 *  `data-theme` attribute value rather than reading `document` itself, so
 *  it's testable without a DOM — its call sites below read the real
 *  attribute via `document.documentElement.dataset.theme`. */
export function isSimTheme(dataTheme: string | undefined | null): boolean {
  return dataTheme === "sim"
}

/** Names both the user's label and the geometry's, always. In cluster mode
 *  this is what makes a disagreement readable: the screws render in the
 *  Christmas cluster's colour while the label admits they live in a tools box.
 *  Colour alone can only ever show one of the two dimensions. */
export function hoverLabel(item: ProjectorItem): string {
  const parts = [item.name, item.box_id]
  if (item.cluster != null) parts.push(`cluster ${item.cluster}`)
  return parts.join(" · ")
}

/** Golden-angle spacing (radians) between consecutive orbs' shimmer phase
 *  offsets. An even fraction of 2π (e.g. index * π/2) would eventually
 *  re-sync some subset of orbs; this irrational step never repeats
 *  exactly, so thousands of orbs stay visibly out of phase with each other
 *  instead of drifting into a shared pulse. */
export const SHIMMER_PHASE_STEP = 2.399963

/** Simulation theme's shimmer amplitude — how far an orb's scale drifts
 *  from 1, each way. Low: this reads as "quietly alive," not a pulse. */
export const SHIMMER_AMPLITUDE = 0.06

/** Radians per second the shimmer cycles at — a slow, calm breathing rate. */
export const SHIMMER_SPEED = 0.8

/** Deterministic per-orb phase offset — see SHIMMER_PHASE_STEP. The same
 *  index always gives the same phase, so shimmer is stable across
 *  re-renders of the same item set (only the item count/order changing
 *  shifts it). */
export function shimmerPhase(index: number): number {
  return (index * SHIMMER_PHASE_STEP) % (2 * Math.PI)
}

/** Scale multiplier for one orb at one moment — 1 at rest, drifting within
 *  ±SHIMMER_AMPLITUDE. Callers gate this behind isSimTheme and
 *  prefersReducedMotion; it has no opinion on either. */
export function shimmerScale(phase: number, timeSeconds: number): number {
  return 1 + SHIMMER_AMPLITUDE * Math.sin(timeSeconds * SHIMMER_SPEED + phase)
}

// ---------------------------------------------------------------------------
// WebGL scene
// ---------------------------------------------------------------------------

export interface SceneCallbacks {
  onHover(item: ProjectorItem | null, x: number, y: number): void
  onSelect(item: ProjectorItem | null): void
}

export interface SceneHandle {
  setItems(
    items: readonly ProjectorItem[],
    colorMode: ColorMode,
    activeTag: string | null,
    searchActive: boolean,
    matchedIds: readonly number[],
    /** Overrides MIN_ORB_DISTANCE for this call. Exists for the `?tune=1`
     *  spacing-calibration page (see TunePage.tsx) to live-preview a
     *  different minimum gap against real data without touching the
     *  constant every other caller relies on. */
    minOrbDistance?: number,
  ): void
  setQuery(queryXyz: readonly [number, number, number] | null, neighbourIds: readonly number[]): void
  /** Re-reads every colour token from tokens.css and reapplies it to the
   *  current scene — background, grid, box/cluster palette, query marker and
   *  lines — without waiting for `setItems` to be called again with new data.
   *  See its call site in Projector.tsx for why this exists: the theme
   *  toggle changes `data-theme` on `<html>`, which no prop passed to
   *  `setItems` reflects, so nothing would otherwise tell the scene to
   *  re-read. */
  refreshTheme(): void
  dispose(): void
}

// Originally 10x8: at ~0.16 world units a sphere renders a handful of pixels
// *when the camera is fitted to the whole inventory* — but that assumption
// doesn't hold once someone orbits/zooms in close to inspect a dense pocket
// (routine at this dataset's ~2,100-item stress-test scale), where each
// sphere covers a real chunk of the screen. At that range 10x8's facets are
// visible as a jagged silhouette, and two merely-occluding (non-intersecting)
// spheres produce a seam that reads as if they're cutting into each other.
// 20x14 keeps the per-instance cost small (still nowhere near a smooth
// 32x16) while giving close-up silhouettes a genuinely round edge.
const SPHERE_WIDTH_SEGMENTS = 20
const SPHERE_HEIGHT_SEGMENTS = 14
const MARKER_RADIUS = 0.55
const NEIGHBOUR_LINE_OPACITY = 0.35
/** Ambient structural links (the MST over projected space) sit well below
 *  the query lines' opacity — they're texture, not signal. See
 *  `minimumSpanningTreeLinks` for why an MST instead of a sparser or denser
 *  graph. */
const STRUCTURE_LINE_OPACITY = 0.18
/** The colour token matched items are blended toward, replacing their
 *  box/cluster colour entirely — reuses --query (the existing "this is
 *  about the current search" accent) rather than inventing a new token. */
const MATCHED_TOKEN = "--query"
/** Matched items render larger than the uniform POINT_RADIUS sphere so they
 *  read as "the answer" at a glance against the rest of the fill. */
const MATCHED_SCALE = 1.8
const CAMERA_EASE = 0.06

/** OrbitControls' dampingFactor — how quickly orbit/zoom momentum settles.
 *  Higher value for smoother, more stable camera without oscillation. */
const ORBIT_DAMPING_FACTOR = 0.15

/** How long the camera must sit untouched before auto-pan engages. Long
 *  enough that a user actively orbiting or reading the map never sees it
 *  kick in uninvited; short enough that a genuinely idle map doesn't just
 *  sit dead. */
const AUTO_PAN_IDLE_MS = 3500

/** OrbitControls' autoRotateSpeed units (see its docs — not degrees or
 *  radians). Default (2.0) reads as a brisk demo spin; this is much
 *  slower, so the map drifts rather than spins. */
const AUTO_PAN_SPEED = 0.35

/** Was the Points raycaster's screen-space pick tolerance; now the radius of
 *  an invisible, larger-than-visible pick sphere per instance (see the
 *  picking section below). Same intent — "a click near a small dot should
 *  still hit it" — carried over to the new geometry instead of dropped. */
const PICK_THRESHOLD = 0.4
/** Floor grid sized to VIEW_RADIUS, so it always contains the point cloud
 *  regardless of inventory size (see computeNormalization — everything is
 *  fit into a sphere of this radius). */
const GRID_DIVISIONS = 10
const GRID_OPACITY = 0.25
/** Simulation-only infinite floor grid (see buildInfiniteGrid). World units
 *  per grid cell — matches the classic GridHelper's visual density at this
 *  view's scale. */
const INFINITE_GRID_CELL_SIZE = (VIEW_RADIUS * 2) / GRID_DIVISIONS
/** Distance (world units, measured from the origin along the floor plane)
 *  at which the grid begins fading toward fully transparent. Past the
 *  item cloud, so the grid still frames the data at rest. */
const INFINITE_GRID_FADE_START = VIEW_RADIUS * 1.5
/** Distance at which the grid has fully faded out. No edge is ever
 *  visible because the plane's real geometric edge (INFINITE_GRID_PLANE_SIZE
 *  below) sits far past this. */
const INFINITE_GRID_FADE_END = VIEW_RADIUS * 4
/** The plane geometry's physical size. Deliberately far past
 *  INFINITE_GRID_FADE_END so its true edge is never reachable by any
 *  camera distance OrbitControls allows in practice. PlaneGeometry's
 *  triangle count doesn't scale with size (still just two triangles), so
 *  this costs nothing. */
const INFINITE_GRID_PLANE_SIZE = 100_000

/** Simulation-only bloom (UnrealBloomPass) — restrained and uniform on
 *  every orb, not per-orb intensity (that would be a new signal, not
 *  paint). */
const BLOOM_STRENGTH = 0.18
const BLOOM_RADIUS = 0.2
const BLOOM_THRESHOLD = 0.45

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
}

/** Blend a colour toward the background by `opacity`.
 *
 *  PointsMaterial has one opacity for the whole material, but dimming is
 *  per-item, so alpha cannot express it. Against an opaque background,
 *  mixing toward --bg is what alpha blending would have produced anyway —
 *  and --bg is a token, so no colour is invented here.
 */
function dimToward(color: THREE.Color, bg: THREE.Color, opacity: number): THREE.Color {
  return color.clone().lerp(bg, 1 - opacity)
}

export function createScene(canvas: HTMLCanvasElement, callbacks: SceneCallbacks): SceneHandle {
  const styles = getComputedStyle(canvas)
  const bg = new THREE.Color(resolveToken(styles, BG_TOKEN))
  const queryColor = new THREE.Color(resolveToken(styles, QUERY_TOKEN))
  // Sky/ground for the hemisphere fill below — --panel (white) overhead,
  // --bg (the pale ground the whole scene already sits on) from below. Not
  // invented colours: both are tokens already in play elsewhere in this
  // file, just aimed at a new use.
  const skyColor = new THREE.Color(resolveToken(styles, "--panel"))

  const scene = new THREE.Scene()
  scene.background = bg

  const camera = new THREE.PerspectiveCamera(CAMERA_FOV_DEGREES, 1, 0.1, 1000)
  // A placeholder distance until the first setItems call fits it to the
  // actual data (see refitCamera below) — canvas has no real aspect yet.
  camera.position.set(0, 0, VIEW_RADIUS * 3)

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  // Filmic tone mapping is what makes a lit sphere's highlight roll off into
  // its midtones smoothly instead of clipping straight to a flat white disc —
  // without it, PBR highlights look like a paper cutout even with correct
  // lighting. scene.background is a flat Color (not a lit material), so it's
  // written directly as the clear colour and bypasses this entirely — the
  // page's --bg/--panel tokens still render as their exact hex, unshifted.
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.1

  // --- post-processing (Simulation theme only) ---------------------------
  // Built unconditionally (cheap — a couple of render targets) but only
  // ever rendered through when isSimTheme() is true (see the render
  // branch in tick() below); light/dark keep rendering straight to the
  // canvas via renderer.render, unchanged from before this existed.
  const composer = new EffectComposer(renderer)
  composer.addPass(new RenderPass(scene, camera))
  const bloomPass = new UnrealBloomPass(
    new THREE.Vector2(canvas.clientWidth || 1, canvas.clientHeight || 1),
    BLOOM_STRENGTH,
    BLOOM_RADIUS,
    BLOOM_THRESHOLD,
  )
  composer.addPass(bloomPass)
  const outputPass = new OutputPass()
  composer.addPass(outputPass)

  const controls = new OrbitControls(camera, canvas)
  controls.enableDamping = true
  controls.dampingFactor = ORBIT_DAMPING_FACTOR
  controls.autoRotateSpeed = AUTO_PAN_SPEED

  // Auto-pan on idle: a resting map should drift slowly rather than sit
  // dead, but must never fight a user who's actively orbiting it, and must
  // respect prefers-reduced-motion the same way every other animated
  // addition in this file does.
  let autoPanTimer: ReturnType<typeof setTimeout> | null = null
  function armAutoPan() {
    if (autoPanTimer) clearTimeout(autoPanTimer)
    controls.autoRotate = false
    if (prefersReducedMotion()) return
    autoPanTimer = setTimeout(() => {
      controls.autoRotate = true
    }, AUTO_PAN_IDLE_MS)
  }
  controls.addEventListener("start", armAutoPan)
  controls.addEventListener("end", armAutoPan)
  armAutoPan()

  // --- image-based lighting -----------------------------------------------------
  // The single biggest lever for "reads as a real ball, not a flat circle,
  // even standing still": a specular highlight that moves across the surface
  // with real reflected structure, not just a diffuse light/dark gradient.
  // Direct lights alone can't give MeshStandardMaterial that — PBR specular
  // wants an environment to reflect.
  //
  // First attempt used three.js's built-in RoomEnvironment, a synthetic
  // procedural room of flat emissive boxes — geometrically correct IBL, but
  // a made-up scene reflects as one: flat, artificial-looking highlights.
  // This uses a real captured environment instead: studio_small_03, one of
  // Poly Haven's CC0 HDRIs, served from the pmndrs/drei-assets CDN — the
  // same file @react-three/drei's `<Environment preset="studio">` loads, a
  // premade asset rather than a hand-built approximation, and what most
  // three.js product-shot work actually reaches for. Neutral studio
  // lighting, not a themed colour, same carve-out as the direct lights below.
  //
  // Loading is async (RGBELoader fetches the file), so the scene starts with
  // just the direct light rig below and gets the environment applied once it
  // arrives — `disposed` guards against assigning to a context that's
  // already been torn down (route change, hot reload) before the fetch
  // finished.
  let disposed = false
  const pmremGenerator = new THREE.PMREMGenerator(renderer)
  new RGBELoader().load(studioEnvUrl, (hdrTexture) => {
    if (disposed) {
      hdrTexture.dispose()
      pmremGenerator.dispose()
      return
    }
    const envRenderTarget = pmremGenerator.fromEquirectangular(hdrTexture)
    scene.environment = envRenderTarget.texture
    hdrTexture.dispose()
    pmremGenerator.dispose()
    envTexture = envRenderTarget.texture
  })
  let envTexture: THREE.Texture | null = null

  // --- lighting ---------------------------------------------------------------
  // PointsMaterial never shaded, which is why every dot used to read as a flat
  // 2D disc regardless of camera angle. A lit material needs light: a soft
  // hemisphere fill so nothing is ever fully black, plus one directional key
  // light overhead so each sphere actually shows a highlight on top and a
  // shadowed underside — "lit from overhead" is the ask, not "lit from
  // somewhere."
  //
  // Prior attempts: (1) identical white/white hemisphere sky/ground collapsed
  // the fill to flat ambient, no gradient at all; (2) a sky/ground split plus
  // a dominant key light fixed that but the hemisphere's ground argument was
  // `bg`, the *page* background — near-black in dark mode, so the shadow side
  // got ~zero light and every sphere rendered as a hard-edged half-lit/half-
  // black disc, a theme-dependent bug a light-mode-only screenshot couldn't
  // catch; (3) a flat AmbientLight fixed the black terminator but the result
  // was still a plain diffuse gradient with no specular structure — good
  // enough to prove it's lit, not good enough to read as a real 3D ball at
  // rest. The IBL environment above supplies that; the direct lights below
  // now mainly carry the overhead key-light directionality on top of it,
  // so their intensities are lower than attempt (3)'s.
  scene.add(new THREE.AmbientLight(undefined, 0.12))
  scene.add(new THREE.HemisphereLight(skyColor, bg, 0.2))
  const keyLight = new THREE.DirectionalLight(undefined, 1.0)
  // Dominantly overhead (+Y), with only a slight lean so the highlight isn't
  // perfectly dead-centre on every sphere. x/z are small relative to y on
  // purpose — this is what makes the light read as "from above" rather than
  // "from off to one side."
  keyLight.position.set(0.15, 1, 0.3)
  scene.add(keyLight)

  // --- points -----------------------------------------------------------------
  // THREE.Points + PointsMaterial(sizeAttenuation:false) is what made dots
  // read as flat: constant screen size regardless of depth, and no shading
  // model at all. Real geometry fixes both — an InstancedMesh of small,
  // lit spheres. Size is intentionally *not* held constant on screen anymore:
  // letting perspective foreshorten distant points is part of what reads as
  // "in space" rather than "printed on the glass in front of the camera."
  const sphereGeometry = new THREE.SphereGeometry(
    POINT_RADIUS,
    SPHERE_WIDTH_SEGMENTS,
    SPHERE_HEIGHT_SEGMENTS,
  )
  // vertexColors is deliberately left false: that flag gates the *per-vertex*
  // "color" geometry attribute (USE_COLOR), which SphereGeometry doesn't have
  // — enabling it here made three.js multiply diffuse by an unbound
  // attribute, which WebGL defaults to (0,0,0,1), zeroing every sphere to
  // black regardless of the light rig. Per-*instance* colour (InstancedMesh
  // + setColorAt) is a separate mechanism (USE_INSTANCING_COLOR) that three.js
  // enables automatically once `instanceColor` exists, with no material flag
  // needed at all.
  // roughness 0.35 (down from 0.6): tight enough to show a real specular
  // highlight from the IBL environment above instead of a broad, dim smear.
  // metalness stays low — these are meant to read as smooth painted/plastic
  // balls, not chrome.
  const pointsMaterial = new THREE.MeshStandardMaterial({
    roughness: 0.35,
    metalness: 0.05,
  })
  // A second, invisible mesh with a larger radius purely for raycasting (see
  // itemAtPointer) — small spheres are hard to click precisely, and
  // InstancedMesh raycasting has no equivalent of Points' threshold param.
  // `visible = false` skips it in the render pass but three.js still raycasts
  // it and still updates its matrixWorld every frame as a scene member.
  const pickGeometry = new THREE.SphereGeometry(PICK_THRESHOLD, 6, 4)
  const pickMaterial = new THREE.MeshBasicMaterial()
  let pointsMesh: THREE.InstancedMesh | null = null
  let pickMesh: THREE.InstancedMesh | null = null

  // --- spatial reference frame --------------------------------------------
  // A floor grid rather than a full wireframe cube: it still gives the eye a
  // horizon and a depth/rotation reference (the whole ask — "the box isn't
  // really working"), but a cube's four vertical edges plus top face compete
  // with the point cloud from most orbit angles. A floor alone stays out of
  // the way while still reading as "this cloud sits in a space," which is
  // the actual job. Sized to 2*VIEW_RADIUS so it always contains the point
  // cloud (see computeNormalization) regardless of inventory size.
  //
  // GridHelper bakes its colour into per-vertex geometry attributes rather
  // than a material.color uniform, so re-theming it (light/dark) means
  // rebuilding it rather than mutating a colour in place — hence a
  // function instead of a one-off const, called once now and again from
  // setItems whenever the theme may have changed.
  /** Simulation theme's floor grid: a single huge plane with a fragment
   *  shader drawing anti-aliased grid lines that fade to fully transparent
   *  with distance (see INFINITE_GRID_FADE_START/END) — no edge is ever
   *  visible, which is the whole ask ("endless, because grids are part of a
   *  simulation"). Replaces GridHelper only for this theme; light/dark keep
   *  the classic finite grid (see rebuildGrid below). */
  function buildInfiniteGrid(source: TokenSource): THREE.Mesh {
    const lineColor = new THREE.Color(resolveToken(source, "--grid-line"))
    const geometry = new THREE.PlaneGeometry(INFINITE_GRID_PLANE_SIZE, INFINITE_GRID_PLANE_SIZE)
    geometry.rotateX(-Math.PI / 2)
    const material = new THREE.ShaderMaterial({
      transparent: true,
      side: THREE.DoubleSide,
      uniforms: {
        uColor: { value: lineColor },
        uCellSize: { value: INFINITE_GRID_CELL_SIZE },
        uFadeStart: { value: INFINITE_GRID_FADE_START },
        uFadeEnd: { value: INFINITE_GRID_FADE_END },
      },
      vertexShader: `
        varying vec3 vWorldPos;
        void main() {
          vec4 worldPos = modelMatrix * vec4(position, 1.0);
          vWorldPos = worldPos.xyz;
          gl_Position = projectionMatrix * viewMatrix * worldPos;
        }
      `,
      fragmentShader: `
        varying vec3 vWorldPos;
        uniform vec3 uColor;
        uniform float uCellSize;
        uniform float uFadeStart;
        uniform float uFadeEnd;

        // Anti-aliased line grid via screen-space derivatives — a standard
        // fwidth trick: each cell coordinate's distance from its nearest
        // integer line, measured in screen-space pixels, so the line stays
        // a crisp ~1px regardless of camera distance.
        float gridLine(vec2 coord) {
          vec2 d = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
          return 1.0 - min(min(d.x, d.y), 1.0);
        }

        void main() {
          float dist = length(vWorldPos.xz);
          float fade = 1.0 - smoothstep(uFadeStart, uFadeEnd, dist);
          if (fade <= 0.001) discard;
          float line = gridLine(vWorldPos.xz / uCellSize);
          if (line <= 0.001) discard;
          gl_FragColor = vec4(uColor, line * fade * 0.9);
        }
      `,
    })
    const mesh = new THREE.Mesh(geometry, material)
    mesh.position.y = -VIEW_RADIUS
    mesh.frustumCulled = false
    return mesh
  }

  let grid: THREE.GridHelper | THREE.Mesh | null = null
  function rebuildGrid(source: TokenSource) {
    if (grid) {
      scene.remove(grid)
      grid.geometry.dispose()
      ;(grid.material as THREE.Material).dispose()
    }
    if (isSimTheme(document.documentElement.dataset.theme)) {
      grid = buildInfiniteGrid(source)
    } else {
      const gridColor = new THREE.Color(resolveToken(source, "--line"))
      const helper = new THREE.GridHelper(VIEW_RADIUS * 2, GRID_DIVISIONS, gridColor, gridColor)
      helper.position.y = -VIEW_RADIUS
      const material = helper.material as THREE.Material
      material.transparent = true
      material.opacity = GRID_OPACITY
      grid = helper
    }
    scene.add(grid)
  }
  rebuildGrid(styles)

  // --- structural connections (resting-state, always on) ---------------------
  // A minimum spanning tree over projected space — see
  // minimumSpanningTreeLinks for why an MST connects the whole cloud with
  // the fewest possible edges. Deliberately a separate LineSegments from the
  // query's neighbour lines below: different geometry, different material,
  // dimmer opacity, and never --query (that colour is reserved for the query
  // alone) — and, per STRUCTURE_LINK_TOKEN above, a theme-inverted colour
  // rather than --query's fixed one.
  const structureGeometry = new THREE.BufferGeometry()
  const structureMaterial = new THREE.LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: STRUCTURE_LINE_OPACITY,
  })
  const structureLines = new THREE.LineSegments(structureGeometry, structureMaterial)
  structureLines.frustumCulled = false
  scene.add(structureLines)

  // --- query marker ---------------------------------------------------------
  // An octahedron, not a point. The query is a question, not a thing you own;
  // if it reads as just another item, the whole point of plotting it collapses.
  const markerGeometry = new THREE.OctahedronGeometry(MARKER_RADIUS)
  const markerMaterial = new THREE.MeshBasicMaterial({ color: queryColor, wireframe: true })
  const marker = new THREE.Mesh(markerGeometry, markerMaterial)
  marker.visible = false
  scene.add(marker)

  const linesGeometry = new THREE.BufferGeometry()
  const linesMaterial = new THREE.LineBasicMaterial({
    color: queryColor,
    transparent: true,
    opacity: NEIGHBOUR_LINE_OPACITY,
  })
  const lines = new THREE.LineSegments(linesGeometry, linesMaterial)
  lines.visible = false
  lines.frustumCulled = false
  scene.add(lines)

  // --- state ----------------------------------------------------------------
  let current: readonly ProjectorItem[] = []
  let norm: Normalization = { center: [0, 0, 0], scale: 1 }
  // Recomputed in setItems from the canvas's aspect at that moment (see
  // horizontalStretchFor) — kept here so positionMarker/rebuildLines can
  // place the query point through the same transform the items use, without
  // recomputing it themselves.
  let horizontalStretch = 1
  let placed: [number, number, number][] = []
  let queryXyz: readonly [number, number, number] | null = null
  let neighbourIds: readonly number[] = []
  let cameraTarget: THREE.Vector3 | null = null
  // The last args setItems was called with, kept only so refreshTheme can
  // replay it verbatim — setItems already re-reads every token on every
  // call (see the comment inside it), so a theme flip just needs something
  // to trigger that call again with unchanged data.
  let lastColorMode: ColorMode = "box"
  let lastActiveTag: string | null = null
  let lastSearchActive = false
  let lastMatchedIds: readonly number[] = []
  let lastMinOrbDistance = MIN_ORB_DISTANCE

  let shimmerPhases: number[] = []
  let shimmerBaseScales: number[] = []
  const shimmerMatrix = new THREE.Matrix4()
  const shimmerPosition = new THREE.Vector3()
  const shimmerScaleVec = new THREE.Vector3()
  const shimmerQuaternion = new THREE.Quaternion()

  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let pointerInside = false
  let hovered: ProjectorItem | null = null
  let lastPointerEvent: { x: number; y: number } | null = null
  let lastPointerX = 0

  function rebuildLines() {
    if (!queryXyz || neighbourIds.length === 0) {
      lines.visible = false
      return
    }
    const origin = applyHorizontalStretch(applyNormalization(queryXyz, norm), horizontalStretch)
    const wanted = new Set(neighbourIds)
    const verts: number[] = []
    current.forEach((item, i) => {
      if (!wanted.has(item.id)) return
      verts.push(origin[0], origin[1], origin[2])
      verts.push(placed[i][0], placed[i][1], placed[i][2])
    })
    linesGeometry.setAttribute("position", new THREE.Float32BufferAttribute(verts, 3))
    linesGeometry.computeBoundingSphere()
    lines.visible = verts.length > 0
  }

  // Tracks the point set the camera was last fitted to, as a cheap
  // fingerprint (count + coordinate sum) rather than a deep comparison.
  // Filtering by tag or toggling colorMode calls setItems with the *same*
  // positions, and refitting on every one of those would yank the camera
  // back from wherever the user last orbited/zoomed it — jarring, and not
  // what the fit is for. It should re-run when the actual dataset changes:
  // first load, or a search swapping in a different result set.
  let lastFitSignature = ""

  function refitCamera() {
    let signature = String(placed.length)
    for (const p of placed) signature += `:${(p[0] + p[1] + p[2]).toFixed(3)}`
    if (signature === lastFitSignature) return
    lastFitSignature = signature

    const distance = fitCameraDistance(placed, camera.aspect)
    // Preserve whatever direction the user (or the default) has the camera
    // orbited to — this changes *how far back* the camera sits, not where
    // it's looking from.
    const direction = camera.position.clone().sub(controls.target)
    if (direction.lengthSq() < 1e-6) direction.set(0, 0, 1)
    direction.setLength(distance)
    camera.position.copy(controls.target).add(direction)
  }

  function positionMarker() {
    if (!queryXyz) {
      marker.visible = false
      cameraTarget = null
      return
    }
    const [x, y, z] = applyHorizontalStretch(applyNormalization(queryXyz, norm), horizontalStretch)
    marker.position.set(x, y, z)
    marker.visible = true

    const target = new THREE.Vector3(x, y, z)
    if (prefersReducedMotion()) {
      controls.target.copy(target)
      cameraTarget = null
    } else {
      cameraTarget = target
    }
  }

  function setItems(
    items: readonly ProjectorItem[],
    colorMode: ColorMode,
    activeTag: string | null,
    searchActive: boolean,
    matchedIds: readonly number[],
    minOrbDistance: number = MIN_ORB_DISTANCE,
  ) {
    current = items
    lastColorMode = colorMode
    lastActiveTag = activeTag
    lastSearchActive = searchActive
    lastMatchedIds = matchedIds
    lastMinOrbDistance = minOrbDistance
    // Re-read every time: the theme can flip between calls, and tokens.css
    // defines a light world as well as a dark one.
    const themeStyles = getComputedStyle(canvas)
    const bgColor = new THREE.Color(resolveToken(themeStyles, BG_TOKEN))
    scene.background = bgColor
    const queryNow = new THREE.Color(resolveToken(themeStyles, QUERY_TOKEN))
    markerMaterial.color = queryNow
    linesMaterial.color = queryNow
    const structureLinkColor = new THREE.Color(resolveToken(themeStyles, STRUCTURE_LINK_TOKEN))
    rebuildGrid(themeStyles)

    norm = computeNormalization(items.map((i) => i.xyz))
    // Aspect at this moment — see horizontalStretchFor. Not re-derived on a
    // bare window resize (only here, on the next data change or theme
    // refresh), matching refitCamera below, which also only reacts to a
    // changed dataset rather than every resize.
    horizontalStretch = horizontalStretchFor(camera.aspect)
    placed = declumpPoints(
      items.map((i) => applyHorizontalStretch(applyNormalization(i.xyz, norm), horizontalStretch)),
      minOrbDistance,
    )
    refitCamera()

    // InstancedMesh's instance count is fixed at construction, so a change in
    // item count means a new mesh. Cheap at the 23-300 item scale this view
    // targets — rebuilding on every setItems call keeps this function simple
    // rather than tracking capacity separately from length.
    if (pointsMesh) scene.remove(pointsMesh)
    if (pickMesh) scene.remove(pickMesh)
    pointsMesh = items.length > 0 ? new THREE.InstancedMesh(sphereGeometry, pointsMaterial, items.length) : null
    pickMesh = items.length > 0 ? new THREE.InstancedMesh(pickGeometry, pickMaterial, items.length) : null
    if (pointsMesh) {
      pointsMesh.frustumCulled = false
      scene.add(pointsMesh)
    }
    if (pickMesh) {
      pickMesh.visible = false
      pickMesh.frustumCulled = false
      scene.add(pickMesh)
    }

    const boxes = boxIdsOf(items)
    const cache = new Map<string, THREE.Color>()
    const matrix = new THREE.Matrix4()
    const positionVec = new THREE.Vector3()
    const scaleVec = new THREE.Vector3()
    const identityQuaternion = new THREE.Quaternion()
    const opacities: number[] = new Array(items.length)

    shimmerPhases = items.map((_, i) => shimmerPhase(i))
    shimmerBaseScales = new Array(items.length)

    items.forEach((item, i) => {
      const matched = isMatched(item, matchedIds)
      const baseScale = matched ? MATCHED_SCALE : 1
      shimmerBaseScales[i] = baseScale
      positionVec.set(placed[i][0], placed[i][1], placed[i][2])
      scaleVec.setScalar(baseScale)
      matrix.compose(positionVec, identityQuaternion, scaleVec)
      pointsMesh?.setMatrixAt(i, matrix)
      pickMesh?.setMatrixAt(i, matrix)

      const token = matched ? MATCHED_TOKEN : colorTokenFor(item, colorMode, boxes)
      let base = cache.get(token)
      if (!base) {
        base = new THREE.Color(resolveToken(themeStyles, token))
        cache.set(token, base)
      }
      const opacity = itemOpacity(item, activeTag, searchActive)
      opacities[i] = opacity
      const shown = dimToward(base, bgColor, opacity)
      pointsMesh?.setColorAt(i, shown)
    })

    if (pointsMesh) {
      pointsMesh.instanceMatrix.needsUpdate = true
      if (pointsMesh.instanceColor) pointsMesh.instanceColor.needsUpdate = true
    }
    if (pickMesh) pickMesh.instanceMatrix.needsUpdate = true

    rebuildStructureLines(structureLinkColor, bgColor, opacities)
    positionMarker()
    rebuildLines()
  }

  /** The MST connecting every item sphere, always on — the resting-state
   *  structure the user asked for ("link all of them together"), as opposed
   *  to `rebuildLines` below which only exists once a search is active. Each
   *  edge is dimmed by its dimmer endpoint's opacity, via the same
   *  dimToward/itemOpacity math the points themselves use, so a
   *  filtered-out point's links fade with it instead of staying bright and
   *  pointing at nothing. */
  function rebuildStructureLines(lineColor: THREE.Color, bgColor: THREE.Color, opacities: number[]) {
    const pairs = minimumSpanningTreeLinks(placed)
    const verts: number[] = []
    const cols: number[] = []
    for (const [a, b] of pairs) {
      const edgeOpacity = Math.min(opacities[a], opacities[b])
      const shown = dimToward(lineColor, bgColor, edgeOpacity)
      verts.push(placed[a][0], placed[a][1], placed[a][2])
      verts.push(placed[b][0], placed[b][1], placed[b][2])
      cols.push(shown.r, shown.g, shown.b)
      cols.push(shown.r, shown.g, shown.b)
    }
    structureGeometry.setAttribute("position", new THREE.Float32BufferAttribute(verts, 3))
    structureGeometry.setAttribute("color", new THREE.Float32BufferAttribute(cols, 3))
    structureGeometry.computeBoundingSphere()
    structureLines.visible = verts.length > 0
  }

  function setQuery(
    next: readonly [number, number, number] | null,
    nextNeighbours: readonly number[],
  ) {
    queryXyz = next
    neighbourIds = nextNeighbours
    positionMarker()
    rebuildLines()
  }

  /** See the SceneHandle interface doc above for why this exists. Replays
   *  the last setItems call verbatim on the current item set — setItems
   *  already re-reads every colour token from tokens.css on every
   *  invocation, so calling it again with unchanged data is what makes the
   *  background, grid, palette, and query marker/lines pick up whatever
   *  `data-theme` now resolves to. */
  function refreshTheme() {
    setItems(current, lastColorMode, lastActiveTag, lastSearchActive, lastMatchedIds, lastMinOrbDistance)
  }

  // --- picking --------------------------------------------------------------
  function itemAtPointer(): ProjectorItem | null {
    if (!pointerInside || current.length === 0 || !pickMesh) return null
    raycaster.setFromCamera(pointer, camera)
    // Raycast the invisible, larger pick mesh rather than the visible one —
    // see its construction above for why. InstancedMesh hits carry an
    // instanceId (there's one shared geometry, many instances) rather than
    // the vertex `index` a Points hit gave.
    const hits = raycaster.intersectObject(pickMesh, false)
    const instanceId = hits[0]?.instanceId
    return instanceId === undefined ? null : (current[instanceId] ?? null)
  }

  function updatePointer(event: PointerEvent) {
    const rect = canvas.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    pointerInside = true
    lastPointerEvent = { x: event.clientX - rect.left, y: event.clientY - rect.top }
  }

  function onPointerMove(event: PointerEvent) {
    updatePointer(event)

    if ((event.buttons & 5) === 5) {
      const deltaX = event.clientX - lastPointerX
      const rollSpeed = 0.005
      const rollAngle = deltaX * rollSpeed

      const forward = new THREE.Vector3()
      camera.getWorldDirection(forward)
      camera.rotateOnWorldAxis(forward, rollAngle)
    }

    lastPointerX = event.clientX
  }

  function onPointerLeave() {
    pointerInside = false
    lastPointerEvent = null
    if (hovered !== null) {
      hovered = null
      callbacks.onHover(null, 0, 0)
    }
  }

  function onClick(event: PointerEvent) {
    updatePointer(event)
    callbacks.onSelect(itemAtPointer())
  }

  canvas.addEventListener("pointermove", onPointerMove)
  canvas.addEventListener("pointerleave", onPointerLeave)
  canvas.addEventListener("click", onClick as EventListener)

  // --- resize ---------------------------------------------------------------
  function resize() {
    const width = canvas.clientWidth || 1
    const height = canvas.clientHeight || 1
    renderer.setSize(width, height, false)
    composer.setSize(width, height)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  resize()

  // --- loop -----------------------------------------------------------------
  let frame = 0
  function tick() {
    frame = requestAnimationFrame(tick)

    if (cameraTarget) {
      controls.target.lerp(cameraTarget, CAMERA_EASE)
      if (controls.target.distanceTo(cameraTarget) < 0.01) {
        controls.target.copy(cameraTarget)
        cameraTarget = null
      }
    }
    controls.update()

    if (pointsMesh && isSimTheme(document.documentElement.dataset.theme) && !prefersReducedMotion()) {
      const t = performance.now() / 1000
      for (let i = 0; i < placed.length; i++) {
        const s = shimmerScale(shimmerPhases[i], t) * shimmerBaseScales[i]
        shimmerPosition.set(placed[i][0], placed[i][1], placed[i][2])
        shimmerScaleVec.setScalar(s)
        shimmerMatrix.compose(shimmerPosition, shimmerQuaternion, shimmerScaleVec)
        pointsMesh.setMatrixAt(i, shimmerMatrix)
      }
      pointsMesh.instanceMatrix.needsUpdate = true
    }

    // Hover is resolved in the loop rather than on the event: the camera keeps
    // moving under a still pointer, so what's beneath it changes without one.
    const hit = itemAtPointer()
    if (hit !== hovered) {
      hovered = hit
      callbacks.onHover(hit, lastPointerEvent?.x ?? 0, lastPointerEvent?.y ?? 0)
    }
    canvas.style.cursor = hit ? "pointer" : "default"

    if (isSimTheme(document.documentElement.dataset.theme)) {
      composer.render()
    } else {
      renderer.render(scene, camera)
    }
  }
  tick()

  function dispose() {
    // A leaked context survives every hot reload and eventually takes the tab
    // with it. This is the real hazard at 300 points, not framerate.
    disposed = true
    cancelAnimationFrame(frame)
    observer.disconnect()
    canvas.removeEventListener("pointermove", onPointerMove)
    canvas.removeEventListener("pointerleave", onPointerLeave)
    canvas.removeEventListener("click", onClick as EventListener)
    if (autoPanTimer) clearTimeout(autoPanTimer)
    controls.removeEventListener("start", armAutoPan)
    controls.removeEventListener("end", armAutoPan)
    controls.dispose()
    envTexture?.dispose()
    sphereGeometry.dispose()
    pointsMaterial.dispose()
    pickGeometry.dispose()
    pickMaterial.dispose()
    if (grid) {
      grid.geometry.dispose()
      ;(grid.material as THREE.Material).dispose()
    }
    structureGeometry.dispose()
    structureMaterial.dispose()
    markerGeometry.dispose()
    markerMaterial.dispose()
    linesGeometry.dispose()
    linesMaterial.dispose()
    composer.dispose()
    bloomPass.dispose()
    outputPass.dispose()
    renderer.dispose()
  }

  return { setItems, setQuery, refreshTheme, dispose }
}
