import { describe, expect, it } from "vitest"

import {
  BOX_TOKENS,
  CAMERA_FOV_DEGREES,
  DIM_OPACITY,
  FULL_OPACITY,
  MAX_HORIZONTAL_STRETCH,
  MIN_FIT_RADIUS,
  UNCLUSTERED_TOKEN,
  VIEW_RADIUS,
  applyHorizontalStretch,
  applyNormalization,
  boxIdsOf,
  clusterColorToken,
  colorTokenFor,
  computeNormalization,
  declumpPoints,
  fitCameraDistance,
  horizontalStretchFor,
  hoverLabel,
  isMatched,
  isSimTheme,
  itemHasTag,
  itemOpacity,
  minimumSpanningTreeLinks,
  resolveToken,
  SHIMMER_AMPLITUDE,
  shimmerPhase,
  shimmerScale,
  type ProjectorItem,
} from "@/lib/scene"

/** A minimal ProjectorItem. Only the fields under test are interesting; the
 *  rest exist because `Item` (types.ts) requires them. */
function item(over: Partial<ProjectorItem> = {}): ProjectorItem {
  return {
    id: 1,
    name: "thing",
    box_id: "ATTIC-01",
    location: "attic",
    tags: [],
    attributes: [],
    xyz: [0, 0, 0],
    cluster: 1,
    ...over,
  }
}

describe("computeNormalization", () => {
  it("centres on the centroid", () => {
    const norm = computeNormalization([
      [0, 0, 0],
      [10, 20, 30],
    ])
    expect(norm.center).toEqual([5, 10, 15])
  })

  it("scales the widest axis to fill VIEW_RADIUS", () => {
    // Centred, this spans -10..10 on x. Max extent 10 -> scale of VIEW_RADIUS/10.
    const norm = computeNormalization([
      [-10, 0, 0],
      [10, 0, 0],
    ])
    const [a] = [applyNormalization([10, 0, 0], norm)]
    expect(a[0]).toBeCloseTo(VIEW_RADIUS)
  })

  it("scales uniformly, so relative distances survive the projection", () => {
    // The whole point of the map is that distance means something. A per-axis
    // fit would stretch a narrow axis to fill the box and silently lie.
    const norm = computeNormalization([
      [-10, 0, 0],
      [10, 0, 0],
      [0, -1, 0],
      [0, 1, 0],
    ])
    const yTop = applyNormalization([0, 1, 0], norm)
    // y spanned 1/10th of x, so it must still span 1/10th after scaling.
    expect(yTop[1]).toBeCloseTo(VIEW_RADIUS / 10)
  })

  it("survives an empty inventory", () => {
    const norm = computeNormalization([])
    expect(norm.center).toEqual([0, 0, 0])
    expect(norm.scale).toBe(1)
  })

  it("survives a single item without dividing by zero", () => {
    const norm = computeNormalization([[3, 4, 5]])
    expect(norm.scale).toBe(1)
    expect(applyNormalization([3, 4, 5], norm)).toEqual([0, 0, 0])
  })

  it("survives every item landing on the same point", () => {
    const norm = computeNormalization([
      [2, 2, 2],
      [2, 2, 2],
    ])
    const out = applyNormalization([2, 2, 2], norm)
    expect(out.every(Number.isFinite)).toBe(true)
    expect(out).toEqual([0, 0, 0])
  })
})

describe("applyNormalization", () => {
  it("places the query with the items' transform rather than refitting", () => {
    // A query far outside the inventory's extent must land far outside the
    // view volume. Refitting to include it would shift every item on screen
    // and break the illusion of a stable map.
    const norm = computeNormalization([
      [-10, 0, 0],
      [10, 0, 0],
    ])
    const far = applyNormalization([100, 0, 0], norm)
    expect(far[0]).toBeGreaterThan(VIEW_RADIUS)
  })
})

describe("horizontalStretchFor", () => {
  it("applies no stretch on a square canvas", () => {
    expect(horizontalStretchFor(1)).toBe(1)
  })

  it("applies no stretch (never shrinks) on a portrait canvas", () => {
    expect(horizontalStretchFor(0.5)).toBe(1)
  })

  it("passes an in-range landscape aspect straight through", () => {
    expect(horizontalStretchFor(1.3)).toBeCloseTo(1.3)
  })

  it("caps the stretch at MAX_HORIZONTAL_STRETCH on an ultra-wide canvas", () => {
    expect(horizontalStretchFor(3)).toBe(MAX_HORIZONTAL_STRETCH)
  })
})

describe("applyHorizontalStretch", () => {
  it("scales only X, leaving Y and Z untouched", () => {
    expect(applyHorizontalStretch([2, 3, 4], 1.5)).toEqual([3, 3, 4])
  })

  it("is a no-op at stretch 1", () => {
    expect(applyHorizontalStretch([2, 3, 4], 1)).toEqual([2, 3, 4])
  })
})

describe("declumpPoints", () => {
  it("leaves points that are already far enough apart untouched", () => {
    const points: [number, number, number][] = [
      [0, 0, 0],
      [5, 0, 0],
    ]
    expect(declumpPoints(points, 1)).toEqual(points)
  })

  it("pushes two overlapping points apart to exactly minDist", () => {
    const points: [number, number, number][] = [
      [-0.05, 0, 0],
      [0.05, 0, 0],
    ]
    const [a, b] = declumpPoints(points, 1)
    const dist = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
    expect(dist).toBeCloseTo(1)
    // Symmetric input pushes symmetrically outward, not just one point.
    expect(a[0]).toBeCloseTo(-0.5)
    expect(b[0]).toBeCloseTo(0.5)
  })

  it("separates two exactly coincident points instead of leaving them stacked", () => {
    const points: [number, number, number][] = [
      [1, 1, 1],
      [1, 1, 1],
    ]
    const [a, b] = declumpPoints(points, 1)
    const dist = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
    expect(dist).toBeCloseTo(1)
    expect(a.every(Number.isFinite)).toBe(true)
    expect(b.every(Number.isFinite)).toBe(true)
  })

  it("doesn't move a far-off third point when separating a close pair", () => {
    const points: [number, number, number][] = [
      [0, 0, 0],
      [0.01, 0, 0],
      [100, 100, 100],
    ]
    const [, , far] = declumpPoints(points, 1)
    expect(far).toEqual([100, 100, 100])
  })
})

describe("colour assignment", () => {
  const boxes = ["ATTIC-01", "ATTIC-02", "SHED-01"]

  it("derives a stable, sorted box list regardless of item order", () => {
    const a = boxIdsOf([item({ box_id: "SHED-01" }), item({ box_id: "ATTIC-01" })])
    const b = boxIdsOf([item({ box_id: "ATTIC-01" }), item({ box_id: "SHED-01" })])
    expect(a).toEqual(b)
    expect(a).toEqual(["ATTIC-01", "SHED-01"])
  })

  it("assigns box tokens by sorted position", () => {
    expect(colorTokenFor(item({ box_id: "ATTIC-01" }), "box", boxes)).toBe("--box-1")
    expect(colorTokenFor(item({ box_id: "ATTIC-02" }), "box", boxes)).toBe("--box-2")
    expect(colorTokenFor(item({ box_id: "SHED-01" }), "box", boxes)).toBe("--box-3")
  })

  it("cycles the palette once boxes outnumber it", () => {
    const many = ["b1", "b2", "b3", "b4", "b5", "b6"]
    expect(colorTokenFor(item({ box_id: "b6" }), "box", many)).toBe("--box-1")
  })

  it("colours by cluster in cluster mode, ignoring the box entirely", () => {
    // The screws are in a tools box but land in the Christmas cluster. In
    // cluster mode they must take the Christmas colour — that disagreement is
    // the feature, not an artifact to smooth over.
    const screws = item({ box_id: "ATTIC-02", cluster: 3 })
    expect(colorTokenFor(screws, "cluster", boxes)).toBe("--box-3")
    expect(colorTokenFor(screws, "box", boxes)).toBe("--box-2")
  })

  it("maps clusters from their 1-indexed labels and wraps", () => {
    expect(clusterColorToken(1)).toBe("--box-1")
    expect(clusterColorToken(5)).toBe("--box-5")
    expect(clusterColorToken(6)).toBe("--box-1")
  })

  it("marks an unclustered item rather than guessing a colour", () => {
    expect(clusterColorToken(null)).toBe(UNCLUSTERED_TOKEN)
  })

  it("never spends the query's reserved colour on an item", () => {
    const tokens = [
      ...BOX_TOKENS,
      UNCLUSTERED_TOKEN,
      clusterColorToken(1),
      colorTokenFor(item(), "box", boxes),
    ]
    expect(tokens).not.toContain("--query")
  })
})

describe("itemOpacity", () => {
  const tagged = item({ tags: [{ tag: "camping", confidence: 0.9 }], in_fill: true })

  it("shows everything at full opacity when nothing is filtering", () => {
    expect(itemOpacity(tagged, null, false)).toBe(FULL_OPACITY)
  })

  it("dims items that lack the active tag", () => {
    expect(itemOpacity(tagged, "camping", false)).toBe(FULL_OPACITY)
    expect(itemOpacity(tagged, "tools", false)).toBe(DIM_OPACITY)
  })

  it("dims items that missed the token budget once a search is live", () => {
    expect(itemOpacity(item({ in_fill: true }), null, true)).toBe(FULL_OPACITY)
    expect(itemOpacity(item({ in_fill: false }), null, true)).toBe(DIM_OPACITY)
  })

  it("ignores in_fill when no search is live", () => {
    // GET /items carries no in_fill at all; absence must not dim the map.
    expect(itemOpacity(item({ in_fill: undefined }), null, false)).toBe(FULL_OPACITY)
  })

  it("requires an item to pass both filters, and dims only once", () => {
    const missed = item({ tags: [{ tag: "camping", confidence: 0.9 }], in_fill: false })
    expect(itemOpacity(missed, "camping", true)).toBe(DIM_OPACITY)
  })
})

describe("itemHasTag", () => {
  it("matches on tag name regardless of confidence", () => {
    // Tags are never embedded, so CONFIDENCE_GATE has no say here.
    const low = item({ tags: [{ tag: "damaged", confidence: 0.2 }] })
    expect(itemHasTag(low, "damaged")).toBe(true)
    expect(itemHasTag(low, "camping")).toBe(false)
  })
})

describe("isMatched", () => {
  it("is true when the item's id is in matchedIds", () => {
    expect(isMatched(item({ id: 5 }), [5, 9])).toBe(true)
  })

  it("is false when the item's id is not in matchedIds", () => {
    expect(isMatched(item({ id: 5 }), [9])).toBe(false)
  })

  it("is false when matchedIds is empty", () => {
    expect(isMatched(item({ id: 5 }), [])).toBe(false)
  })
})

describe("resolveToken", () => {
  const source = { getPropertyValue: (n: string) => (n === "--box-1" ? " #4D9AFF " : "") }

  it("reads a token's value from the stylesheet", () => {
    expect(resolveToken(source, "--box-1")).toBe("#4D9AFF")
  })

  it("throws on a missing token rather than inventing a colour", () => {
    expect(() => resolveToken(source, "--nope")).toThrow(/--nope/)
  })
})

describe("minimumSpanningTreeLinks", () => {
  it("connects a line of points via the two cheapest edges, not the longest", () => {
    // Three points on a line: 0 and 1 are close, 2 is far off to the side.
    // The MST is unique here: (0,1) then (1,2) — connecting 2 straight to 0
    // would cost more than routing it through 1.
    const placed: [number, number, number][] = [
      [0, 0, 0],
      [1, 0, 0],
      [10, 0, 0],
    ]
    const pairs = minimumSpanningTreeLinks(placed)
    expect(pairs).toEqual(
      expect.arrayContaining([
        [0, 1],
        [1, 2],
      ]),
    )
    expect(pairs.length).toBe(2)
  })

  it("returns exactly one edge for two points", () => {
    const placed: [number, number, number][] = [
      [0, 0, 0],
      [1, 0, 0],
    ]
    const pairs = minimumSpanningTreeLinks(placed)
    expect(pairs).toEqual([[0, 1]])
  })

  it("returns no edges for fewer than two points", () => {
    expect(minimumSpanningTreeLinks([])).toEqual([])
    expect(minimumSpanningTreeLinks([[0, 0, 0]])).toEqual([])
  })

  it("connects every point into a single tree with exactly n-1 edges, including an outlier", () => {
    const placed: [number, number, number][] = [
      [0, 0, 0],
      [5, 0, 0],
      [5, 5, 0],
      [0, 5, 0],
      [2.5, 2.5, 50], // far off on its own axis — must still end up linked in
    ]
    const pairs = minimumSpanningTreeLinks(placed)
    expect(pairs.length).toBe(placed.length - 1)

    // Union-find: every point must land in the same connected component.
    const parent = placed.map((_, i) => i)
    function find(x: number): number {
      while (parent[x] !== x) x = parent[x]
      return x
    }
    for (const [a, b] of pairs) {
      const ra = find(a)
      const rb = find(b)
      if (ra !== rb) parent[ra] = rb
    }
    const roots = new Set(placed.map((_, i) => find(i)))
    expect(roots.size).toBe(1)
  })

  it("never produces a self-loop or a duplicate edge", () => {
    const placed: [number, number, number][] = [
      [0, 0, 0],
      [1, 0, 0],
      [2, 0, 0],
      [3, 0, 0],
    ]
    const pairs = minimumSpanningTreeLinks(placed)
    const seen = new Set<string>()
    for (const [a, b] of pairs) {
      expect(a).not.toBe(b)
      const key = a < b ? `${a}-${b}` : `${b}-${a}`
      expect(seen.has(key)).toBe(false)
      seen.add(key)
    }
  })
})

describe("fitCameraDistance", () => {
  const halfFovY = (CAMERA_FOV_DEGREES * Math.PI) / 360

  it("floors at MIN_FIT_RADIUS so a tightly clustered or empty set doesn't zoom to point-blank", () => {
    const empty = fitCameraDistance([], 1, CAMERA_FOV_DEGREES, 1)
    const clustered = fitCameraDistance([[0.01, 0.01, 0]], 1, CAMERA_FOV_DEGREES, 1)
    const expected = MIN_FIT_RADIUS / Math.tan(halfFovY)
    expect(empty).toBeCloseTo(expected)
    expect(clustered).toBeCloseTo(expected)
  })

  it("ignores Z entirely — only the X/Y screen-plane footprint is framed", () => {
    // A point spread far along Z (depth) but sitting at the origin in X/Y
    // should need no more distance than an empty set: depth was never using
    // screen space at the resting camera angle.
    const deepOnly = fitCameraDistance([[0, 0, 9]], 1, CAMERA_FOV_DEGREES, 1)
    const empty = fitCameraDistance([], 1, CAMERA_FOV_DEGREES, 1)
    expect(deepOnly).toBeCloseTo(empty)
  })

  // Every point extent below is offset above MIN_FIT_RADIUS rather than a
  // bare literal like `9` — VIEW_RADIUS (and so MIN_FIT_RADIUS, a fixed
  // fraction of it) is tuned for the app's actual data, not for these tests,
  // and a bare small literal silently stops testing anything real once it
  // falls under whatever the floor happens to be: fitCameraDistance clamps
  // it to MIN_FIT_RADIUS before any of the behaviour under test ever runs.

  it("grows with the farthest point's Y extent from the origin", () => {
    const near = fitCameraDistance([[0, MIN_FIT_RADIUS + 5, 0]], 1)
    const far = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1)
    expect(far).toBeGreaterThan(near)
  })

  it("uses whichever point has the largest extent on an axis, not the last in the array", () => {
    const withFar = fitCameraDistance(
      [
        [0, MIN_FIT_RADIUS + 1, 0],
        [0, MIN_FIT_RADIUS + 9, 0],
        [0, MIN_FIT_RADIUS + 2, 0],
      ],
      1,
    )
    const farAlone = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1)
    expect(withFar).toBeCloseTo(farAlone)
  })

  it("binds on whichever axis demands more distance, combining X and Y independently", () => {
    // A point that's wide on X and another that's tall on Y — the fit must
    // satisfy both, not just whichever came from the single farthest point.
    const combined = fitCameraDistance(
      [
        [MIN_FIT_RADIUS + 9, 0, 0],
        [0, MIN_FIT_RADIUS + 9, 0],
      ],
      1,
    )
    const xOnly = fitCameraDistance([[MIN_FIT_RADIUS + 9, 0, 0]], 1)
    const yOnly = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1)
    expect(combined).toBeCloseTo(Math.max(xOnly, yOnly))
  })

  it("scales linearly with padding", () => {
    const base = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1, CAMERA_FOV_DEGREES, 1)
    const padded = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1, CAMERA_FOV_DEGREES, 2)
    expect(padded).toBeCloseTo(base * 2)
  })

  it("needs less distance for the same X extent on a wider (landscape) canvas", () => {
    // More horizontal FOV at a given distance means the same X spread fits
    // closer up — the whole point of accounting for aspect at all.
    const square = fitCameraDistance([[MIN_FIT_RADIUS + 9, 0, 0]], 1)
    const landscape = fitCameraDistance([[MIN_FIT_RADIUS + 9, 0, 0]], 2)
    expect(landscape).toBeLessThan(square)
  })

  it("needs more distance for the same X extent on a narrower (portrait) canvas", () => {
    const square = fitCameraDistance([[MIN_FIT_RADIUS + 9, 0, 0]], 1)
    const portrait = fitCameraDistance([[MIN_FIT_RADIUS + 9, 0, 0]], 0.5)
    expect(portrait).toBeGreaterThan(square)
  })

  it("Y-axis framing is unaffected by aspect — only X trades off against canvas width", () => {
    const square = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 1)
    const landscape = fitCameraDistance([[0, MIN_FIT_RADIUS + 9, 0]], 2)
    expect(landscape).toBeCloseTo(square)
  })
})

describe("hoverLabel", () => {
  it("carries both the box and the cluster, so disagreement is readable", () => {
    // Hovering the screws in cluster mode should show a Christmas-coloured
    // point that admits it lives in a tools box.
    const label = hoverLabel(item({ name: "box of assorted screws", box_id: "ATTIC-02", cluster: 3 }))
    expect(label).toContain("box of assorted screws")
    expect(label).toContain("ATTIC-02")
    expect(label).toContain("3")
  })

  it("omits the cluster when there isn't one", () => {
    expect(hoverLabel(item({ name: "tent", cluster: null }))).toBe("tent · ATTIC-01")
  })
})

describe("isSimTheme", () => {
  it("is true only for the exact string \"sim\"", () => {
    expect(isSimTheme("sim")).toBe(true)
    expect(isSimTheme("dark")).toBe(false)
    expect(isSimTheme("light")).toBe(false)
    expect(isSimTheme(undefined)).toBe(false)
    expect(isSimTheme(null)).toBe(false)
    expect(isSimTheme("")).toBe(false)
  })
})

describe("shimmerPhase", () => {
  it("is zero for the first orb", () => {
    expect(shimmerPhase(0)).toBe(0)
  })

  it("gives different orbs different phases", () => {
    expect(shimmerPhase(1)).not.toBeCloseTo(shimmerPhase(2))
  })

  it("always returns a value in [0, 2π)", () => {
    for (const i of [0, 1, 5, 100, 1999]) {
      const phase = shimmerPhase(i)
      expect(phase).toBeGreaterThanOrEqual(0)
      expect(phase).toBeLessThan(2 * Math.PI)
    }
  })
})

describe("shimmerScale", () => {
  it("is 1 at phase 0, time 0 (sin(0) = 0)", () => {
    expect(shimmerScale(0, 0)).toBe(1)
  })

  it("stays within the fixed low-amplitude band regardless of phase or time", () => {
    for (const phase of [0, 1, 3, 6]) {
      for (const t of [0, 0.5, 10, 137]) {
        const scale = shimmerScale(phase, t)
        expect(scale).toBeGreaterThanOrEqual(1 - SHIMMER_AMPLITUDE)
        expect(scale).toBeLessThanOrEqual(1 + SHIMMER_AMPLITUDE)
      }
    }
  })
})
