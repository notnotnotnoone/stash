/** Dev-only spacing calibration tool for the projector (`?tune=1`).
 *
 *  Renders the exact same `createScene` pipeline the real app uses, but
 *  isolated to the single densest neighbourhood in the live inventory (the
 *  worst-case crowding, not a representative sample) with a slider over the
 *  minimum orb spacing — so "what's the right gap?" can be answered by eye
 *  against real data instead of guessed at from a screenshot or a synthetic
 *  benchmark. Never wired into the main app; find it only via the query
 *  string, same as `?dev=1` and `?upload=1`.
 */
import { useEffect, useMemo, useRef, useState } from "react"

import { fetchItems } from "@/lib/api"
import { createScene, MAX_HORIZONTAL_STRETCH, POINT_RADIUS, type ProjectorItem, type SceneHandle } from "@/lib/scene"
import type { ItemsItem } from "@/types"
import "@/styles/tokens.css"

/** How many of the densest neighbourhood's items to isolate. Enough to
 *  reproduce the crowded look from the real stress-test dataset; small
 *  enough that dragging the slider stays instant (declump reruns on every
 *  change). */
const CLUSTER_SIZE = 220

function toProjectorItem(item: ItemsItem): ProjectorItem | null {
  if (item.xyz === null) return null
  return {
    id: item.id,
    name: item.name,
    box_id: item.box_id,
    location: item.location,
    tags: item.tags,
    attributes: item.attributes,
    xyz: item.xyz,
    cluster: item.cluster,
  }
}

function distSq(a: readonly [number, number, number], b: readonly [number, number, number]): number {
  const dx = a[0] - b[0]
  const dy = a[1] - b[1]
  const dz = a[2] - b[2]
  return dx * dx + dy * dy + dz * dz
}

/** Finds the most locally crowded point (most neighbours within a fixed
 *  radius) and returns its N nearest items — the actual worst pocket in the
 *  real inventory, not an arbitrary slice, since that's the case the
 *  spacing constant has to hold up against. O(n^2); fine once on load at
 *  inventory scale. */
function densestNeighbourhood(items: ProjectorItem[], n: number): ProjectorItem[] {
  if (items.length <= n) return items

  const CROWD_RADIUS_SQ = 4
  let bestIndex = 0
  let bestCount = -1
  for (let i = 0; i < items.length; i++) {
    let count = 0
    for (let j = 0; j < items.length; j++) {
      if (distSq(items[i].xyz, items[j].xyz) < CROWD_RADIUS_SQ) count++
    }
    if (count > bestCount) {
      bestCount = count
      bestIndex = i
    }
  }

  const center = items[bestIndex].xyz
  return [...items].sort((a, b) => distSq(a.xyz, center) - distSq(b.xyz, center)).slice(0, n)
}

export function TunePage() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const sceneRef = useRef<SceneHandle | null>(null)
  const [items, setItems] = useState<ProjectorItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [multiplier, setMultiplier] = useState(3)

  useEffect(() => {
    fetchItems()
      .then((data) => {
        const projItems = data.items
          .map(toProjectorItem)
          .filter((i): i is ProjectorItem => i !== null)
        setItems(densestNeighbourhood(projItems, CLUSTER_SIZE))
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const handle = createScene(canvas, { onHover: () => {}, onSelect: () => {} })
    sceneRef.current = handle
    return () => {
      handle.dispose()
      sceneRef.current = null
    }
  }, [])

  const minOrbDistance = useMemo(() => POINT_RADIUS * multiplier, [multiplier])

  useEffect(() => {
    if (!items) return
    sceneRef.current?.setItems(items, "box", null, false, [], minOrbDistance)
  }, [items, minOrbDistance])

  return (
    <div style={{ position: "relative", width: "100vw", height: "100vh", background: "var(--bg)" }}>
      <canvas ref={canvasRef} style={{ display: "block", width: "100%", height: "100%" }} />

      <div
        style={{
          position: "absolute",
          top: "var(--gap-2)",
          left: "var(--gap-2)",
          display: "flex",
          flexDirection: "column",
          gap: "var(--gap-1)",
          padding: "var(--gap-2)",
          borderRadius: "var(--r-sm)",
          border: "1px solid var(--line)",
          background: "var(--panel)",
          color: "var(--txt)",
          font: `var(--t-sm) var(--mono)`,
          minWidth: 280,
        }}
      >
        <strong style={{ font: `var(--t-base) var(--sans)` }}>Orb spacing calibration</strong>

        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <span>
            min distance = {minOrbDistance.toFixed(3)} ({multiplier.toFixed(2)}× sphere radius,
            radius = {POINT_RADIUS})
          </span>
          <input
            type="range"
            min={1}
            max={14}
            step={0.25}
            value={multiplier}
            onChange={(e) => setMultiplier(Number(e.target.value))}
          />
        </label>

        <span style={{ color: "var(--txt-dim)" }}>
          {items ? `${items.length} items — densest pocket in the live inventory` : "loading…"}
        </span>
        <span style={{ color: "var(--txt-dim)" }}>
          horizontal stretch cap: {MAX_HORIZONTAL_STRETCH}× (unaffected by this slider)
        </span>
        {error && <span style={{ color: "var(--miss)" }}>{error}</span>}
      </div>
    </div>
  )
}

export default TunePage
