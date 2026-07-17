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

import type { Item } from "@/types"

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

export const DIM_OPACITY = 0.15
export const FULL_OPACITY = 1

/** Half-width of the view volume the raw projection is fitted into. */
export const VIEW_RADIUS = 10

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

/** Reads a design token. Throws rather than falling back, because a silent
 *  fallback here is a hardcoded colour by another name. */
export function resolveToken(source: TokenSource, name: string): string {
  const value = source.getPropertyValue(name).trim()
  if (!value) {
    throw new Error(`Design token ${name} is not defined — is styles/tokens.css loaded?`)
  }
  return value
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
  ): void
  setQuery(queryXyz: readonly [number, number, number] | null, neighbourIds: readonly number[]): void
  dispose(): void
}

const POINT_SIZE = 7
const MARKER_RADIUS = 0.55
const NEIGHBOUR_LINE_OPACITY = 0.35
const CAMERA_EASE = 0.06
const PICK_THRESHOLD = 0.4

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

  const scene = new THREE.Scene()
  scene.background = bg

  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 1000)
  camera.position.set(0, 0, VIEW_RADIUS * 3)

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))

  const controls = new OrbitControls(camera, canvas)
  controls.enableDamping = true
  controls.dampingFactor = 0.08

  // --- points ---------------------------------------------------------------
  const pointsGeometry = new THREE.BufferGeometry()
  const pointsMaterial = new THREE.PointsMaterial({
    size: POINT_SIZE,
    // Constant screen-space size: a point is an item, and an item does not
    // become less of one by being further from the camera.
    sizeAttenuation: false,
    vertexColors: true,
  })
  const points = new THREE.Points(pointsGeometry, pointsMaterial)
  points.frustumCulled = false
  scene.add(points)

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
  let placed: [number, number, number][] = []
  let queryXyz: readonly [number, number, number] | null = null
  let neighbourIds: readonly number[] = []
  let cameraTarget: THREE.Vector3 | null = null

  const raycaster = new THREE.Raycaster()
  raycaster.params.Points.threshold = PICK_THRESHOLD
  const pointer = new THREE.Vector2()
  let pointerInside = false
  let hovered: ProjectorItem | null = null
  let lastPointerEvent: { x: number; y: number } | null = null

  function rebuildLines() {
    if (!queryXyz || neighbourIds.length === 0) {
      lines.visible = false
      return
    }
    const origin = applyNormalization(queryXyz, norm)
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

  function positionMarker() {
    if (!queryXyz) {
      marker.visible = false
      cameraTarget = null
      return
    }
    const [x, y, z] = applyNormalization(queryXyz, norm)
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
  ) {
    current = items
    // Re-read every time: the theme can flip between calls, and tokens.css
    // defines a light world as well as a dark one.
    const themeStyles = getComputedStyle(canvas)
    const bgColor = new THREE.Color(resolveToken(themeStyles, BG_TOKEN))
    scene.background = bgColor
    const queryNow = new THREE.Color(resolveToken(themeStyles, QUERY_TOKEN))
    markerMaterial.color = queryNow
    linesMaterial.color = queryNow

    norm = computeNormalization(items.map((i) => i.xyz))
    placed = items.map((i) => applyNormalization(i.xyz, norm))

    const boxes = boxIdsOf(items)
    const cache = new Map<string, THREE.Color>()
    const positions = new Float32Array(items.length * 3)
    const colors = new Float32Array(items.length * 3)

    items.forEach((item, i) => {
      positions.set(placed[i], i * 3)

      const token = colorTokenFor(item, colorMode, boxes)
      let base = cache.get(token)
      if (!base) {
        base = new THREE.Color(resolveToken(themeStyles, token))
        cache.set(token, base)
      }
      const shown = dimToward(base, bgColor, itemOpacity(item, activeTag, searchActive))
      colors.set([shown.r, shown.g, shown.b], i * 3)
    })

    pointsGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3))
    pointsGeometry.setAttribute("color", new THREE.BufferAttribute(colors, 3))
    pointsGeometry.computeBoundingSphere()

    positionMarker()
    rebuildLines()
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

  // --- picking --------------------------------------------------------------
  function itemAtPointer(): ProjectorItem | null {
    if (!pointerInside || current.length === 0) return null
    raycaster.setFromCamera(pointer, camera)
    const hits = raycaster.intersectObject(points, false)
    const index = hits[0]?.index
    return index === undefined ? null : (current[index] ?? null)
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

    // Hover is resolved in the loop rather than on the event: the camera keeps
    // moving under a still pointer, so what's beneath it changes without one.
    const hit = itemAtPointer()
    if (hit !== hovered) {
      hovered = hit
      callbacks.onHover(hit, lastPointerEvent?.x ?? 0, lastPointerEvent?.y ?? 0)
    }
    canvas.style.cursor = hit ? "pointer" : "default"

    renderer.render(scene, camera)
  }
  tick()

  function dispose() {
    // A leaked context survives every hot reload and eventually takes the tab
    // with it. This is the real hazard at 300 points, not framerate.
    cancelAnimationFrame(frame)
    observer.disconnect()
    canvas.removeEventListener("pointermove", onPointerMove)
    canvas.removeEventListener("pointerleave", onPointerLeave)
    canvas.removeEventListener("click", onClick as EventListener)
    controls.dispose()
    pointsGeometry.dispose()
    pointsMaterial.dispose()
    markerGeometry.dispose()
    markerMaterial.dispose()
    linesGeometry.dispose()
    linesMaterial.dispose()
    renderer.dispose()
  }

  return { setItems, setQuery, dispose }
}
