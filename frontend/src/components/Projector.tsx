/** The 3D projector.
 *
 *  A deliberately thin shell: it mounts a canvas, hands prop changes to
 *  lib/scene.ts, and renders the two bits of DOM that are better as DOM than
 *  as WebGL (the hover label and the empty state). All the reasoning lives in
 *  lib/scene.ts, where it can be tested without a GPU.
 */

import { useEffect, useRef, useState } from "react"

import { ThinkingRow } from "@/components/ThinkingRow"
import { emptyStateLabel } from "@/lib/projectionStatus"
import {
  createScene,
  hoverLabel,
  type ColorMode,
  type ProjectorItem,
  type SceneHandle,
} from "@/lib/scene"
import type { Theme } from "@/lib/theme"
import type { ProjectionStage } from "@/types"
// Imported here so the projector is self-sufficient: every colour it draws
// comes from this file, and nothing else in the app imports it yet.
import "@/styles/tokens.css"

export interface ProjectorProps {
  items: ProjectorItem[]
  /** Polled cold-start status from GET /projection-status, via App.tsx — see
   *  emptyStateLabel for how it maps to the empty-state's loading text. */
  projectionStage: ProjectionStage
  /** null when no search is active. */
  queryXyz: [number, number, number] | null
  /** ids of items the query's KNN lit up — a line is drawn to each. */
  neighbourIds: number[]
  /** ids of items the current answer actually names — rendered larger and
   *  in the query accent colour, distinct from the rest of the fill. */
  matchedIds: number[]
  /** when set, items carrying this tag stay lit and the rest dim. */
  activeTag: string | null
  /** "box" colours by box_id; "cluster" colours by emergent cluster. */
  colorMode: ColorMode
  /** Not read for any positioning/colour logic here — passed through purely
   *  so the effect below has something to depend on. The scene's own colours
   *  come from tokens.css via `data-theme` on <html>, which this prop
   *  mirrors; see the effect for why that mirroring has to exist at all. */
  theme: Theme
  onSelectItem: (item: ProjectorItem | null) => void
}

interface HoverState {
  label: string
  x: number
  y: number
}

export function Projector({
  items,
  projectionStage,
  queryXyz,
  neighbourIds,
  matchedIds,
  activeTag,
  colorMode,
  theme,
  onSelectItem,
}: ProjectorProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const sceneRef = useRef<SceneHandle | null>(null)
  const [hover, setHover] = useState<HoverState | null>(null)

  // The scene is built once and must not be torn down because a callback
  // identity changed, so the latest one is read through a ref.
  const onSelectRef = useRef(onSelectItem)
  useEffect(() => {
    onSelectRef.current = onSelectItem
  }, [onSelectItem])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const handle = createScene(canvas, {
      onHover: (item, x, y) => setHover(item ? { label: hoverLabel(item), x, y } : null),
      onSelect: (item) => onSelectRef.current(item),
    })
    sceneRef.current = handle

    return () => {
      handle.dispose()
      sceneRef.current = null
    }
  }, [])

  // A live search dims the items that missed the token budget, so the scene
  // needs to know a query exists as well as where it landed.
  useEffect(() => {
    sceneRef.current?.setItems(items, colorMode, activeTag, queryXyz !== null, matchedIds)
  }, [items, colorMode, activeTag, queryXyz, matchedIds])

  useEffect(() => {
    sceneRef.current?.setQuery(queryXyz, neighbourIds)
  }, [queryXyz, neighbourIds])

  // setItems already re-reads every colour token on every call (see
  // scene.ts), but the effect above only calls it when items/colorMode/
  // activeTag/queryXyz change — none of which the theme toggle touches. This
  // effect is what actually connects "the user flipped the theme" to "the
  // scene re-reads tokens.css," via refreshTheme.
  useEffect(() => {
    sceneRef.current?.refreshTheme()
  }, [theme])

  const loading = emptyStateLabel(projectionStage)

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", background: "var(--bg)" }}>
      <canvas ref={canvasRef} style={{ display: "block", width: "100%", height: "100%" }} />

      {theme === "sim" && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            background:
              "radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.6) 100%)",
          }}
        />
      )}

      {items.length === 0 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "grid",
            placeItems: "center",
            pointerEvents: "none",
          }}
        >
          {loading ? (
            <div style={{ textAlign: "center", maxWidth: "400px", padding: "var(--gap-3)" }}>
              <ThinkingRow label={loading.title || "Loading…"} />
              <div
                style={{
                  marginTop: "var(--gap-2)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "var(--gap-1)",
                }}
              >
                {loading.details.map((detail, idx) => (
                  <div
                    key={idx}
                    style={{
                      color: "var(--txt-dim)",
                      font: `var(--t-sm) var(--sans)`,
                      lineHeight: "1.4",
                    }}
                  >
                    {detail}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <span style={{ color: "var(--txt-dim)", font: `var(--t-base) var(--sans)` }}>
              No items yet
            </span>
          )}
        </div>
      )}

      {hover && (
        <div
          style={{
            position: "absolute",
            left: hover.x + 12,
            top: hover.y + 12,
            pointerEvents: "none",
            padding: "var(--gap-1) var(--gap-2)",
            borderRadius: "var(--r-sm)",
            border: "1px solid var(--line)",
            background: "var(--panel)",
            color: "var(--txt)",
            font: `var(--t-sm) var(--mono)`,
            whiteSpace: "nowrap",
          }}
        >
          {hover.label}
        </div>
      )}
    </div>
  )
}

export default Projector
