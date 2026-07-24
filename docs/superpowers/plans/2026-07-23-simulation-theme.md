# Simulation Theme (Track 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add "Simulation" as a third, fully-locked-design theme (`light` / `dark` / `sim`) to the
Stash projector — a romanticised movie-terminal look with deep true blacks, a single hero colour
(the orbs), an endless fading floor grid, restrained bloom, quiet per-orb shimmer, and a subtle
vignette — plus two small no-brainer improvements (auto-pan-on-idle, damping retune) that ship to
*all* themes, not just Simulation.

**Architecture:** Pure render polish. Nothing here touches the backend, the data model, or any AI
logic — it lives in `frontend/src/lib/scene.ts` (the WebGL layer), `frontend/src/styles/tokens.css`
(colour tokens), `frontend/src/lib/theme.ts` (the `Theme` type and persistence), and their two
callers (`App.tsx`, `Projector.tsx`). This is the design already fully grilled and locked in the
2026-07-23 handoff — no open design questions remain for this track.

**Tech Stack:** React 19, three.js 0.185 (`OrbitControls`, `EffectComposer` /
`UnrealBloomPass` / `OutputPass` from `three/examples/jsm/postprocessing`, both already vendored
with the installed `three` package — no new dependency), Vitest.

## Global Constraints

- **No colour literals in `scene.ts`.** Every colour comes from `styles/tokens.css` via
  `resolveToken`, which throws on a missing token rather than falling back silently. Any new
  colour this plan needs is added as a token in `tokens.css`, never hardcoded.
- **No new npm dependencies.** Bloom/post-processing uses three.js's own vendored
  `three/examples/jsm/postprocessing/*` modules, already present in `node_modules/three` at the
  installed version — confirmed present: `EffectComposer.js`, `RenderPass.js`,
  `UnrealBloomPass.js`, `OutputPass.js`.
- **Two testing regimes, matching this file's own documented split** (see the comment at the top
  of `scene.ts`): logic **above** the `// WebGL scene` divider is pure and unit-tested in
  `scene.test.ts`; everything **at or below** it owns a live WebGL context and is verified by hand
  in the browser preview, not with fake unit tests. Every task below follows this split — new pure
  helpers get real TDD steps; new WebGL/render code gets a "write it, then verify in the browser"
  step instead of a forced unit test.
- **`prefers-reduced-motion` gates every animated addition** (auto-pan, shimmer) — reuse the
  existing `prefersReducedMotion()` helper already in `scene.ts`; don't add a second mechanism.
- **Dispose discipline.** Every `THREE.*` object, geometry, material, or post-processing pass
  created in `createScene` must be released in its `dispose()` function. `EffectComposer.dispose()`
  does **not** dispose the passes added to it (`RenderPass` has no disposable resources;
  `UnrealBloomPass` and `OutputPass` each need their own explicit `.dispose()` call) — confirmed by
  reading the vendored source.
- **`?tune=1` (`TunePage.tsx`) needs no code changes.** It calls the same `createScene`, but never
  calls `applyTheme`, so `document.documentElement.dataset.theme` is unset on that route and every
  sim-only branch (`isSimTheme(...)`) naturally evaluates `false` there — it keeps the classic grid
  and no bloom automatically. Confirm this in the final verification task; don't add a workaround.
- **Keep every task buildable on its own.** `npm test` and `npm run build` (`tsc -b && vite build`,
  from `frontend/`) must both pass at the end of every task, not just at the end of the plan.

---

### Task 1: Auto-pan-on-idle + damping retune (all themes)

The two "no-brainer" improvements from the handoff that apply to every theme, not just
Simulation. Smallest, most self-contained task — good first step. Entirely inside the WebGL
section of `scene.ts`, hand-verified in the browser (no pure logic to extract: it's three
constants and `OrbitControls` wiring).

**Files:**
- Modify: `frontend/src/lib/scene.ts:565` (constants, next to `CAMERA_EASE`), `:621-623`
  (`OrbitControls` construction), `:1107` (render call — untouched this task, just noting it's
  nearby), `:1111-1137` (`dispose`)

**Interfaces:**
- Produces: no new exports. Purely internal to `createScene`.

- [ ] **Step 1: Add the new constants**

  In `frontend/src/lib/scene.ts`, right after the existing `CAMERA_EASE` constant (line 565),
  add:

  ```ts
  /** OrbitControls' dampingFactor — how quickly orbit/zoom momentum settles.
   *  Lower than three.js's own default (0.05) for a slightly heavier, more
   *  confident feel; still nowhere near a physics simulation — this is the
   *  one existing knob enableDamping already exposes, not a new dependency. */
  const ORBIT_DAMPING_FACTOR = 0.06

  /** How long the camera must sit untouched before auto-pan engages. Long
   *  enough that a user actively orbiting or reading the map never sees it
   *  kick in uninvited; short enough that a genuinely idle map doesn't just
   *  sit dead. */
  const AUTO_PAN_IDLE_MS = 3500

  /** OrbitControls' autoRotateSpeed units (see its docs — not degrees or
   *  radians). Default (2.0) reads as a brisk demo spin; this is much
   *  slower, so the map drifts rather than spins. */
  const AUTO_PAN_SPEED = 0.35
  ```

- [ ] **Step 2: Wire damping + auto-pan into the controls**

  Replace the existing controls block (lines 621-623):

  ```ts
  const controls = new OrbitControls(camera, canvas)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  ```

  with:

  ```ts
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
  ```

- [ ] **Step 3: Clean up in dispose()**

  In the `dispose()` function, right before the existing `controls.dispose()` call, add:

  ```ts
  if (autoPanTimer) clearTimeout(autoPanTimer)
  controls.removeEventListener("start", armAutoPan)
  controls.removeEventListener("end", armAutoPan)
  ```

- [ ] **Step 4: Manual verification**

  Start the dev server and open the app in the browser preview.
  - Don't touch the canvas; confirm the camera stays still for ~3.5s, then begins a slow drift.
  - Click-drag the canvas; confirm auto-pan stops immediately and does not resume until ~3.5s
    after you release.
  - Emulate `prefers-reduced-motion: reduce` (browser devtools rendering panel), reload, and
    confirm auto-pan never engages no matter how long the map sits idle.
  - Confirm this works identically in both Light and Dark theme (Simulation doesn't exist yet).

- [ ] **Step 5: Run the test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass (no test changes this task — this task adds no pure logic).

- [ ] **Step 6: Commit**

  ```bash
  git add frontend/src/lib/scene.ts
  git commit -m "feat: auto-pan on idle and retune orbit damping, all themes"
  ```

---

### Task 2: Three-state theme — `Theme` type, Simulation palette, segmented control

Widens `Theme` from two values to three, adds the Simulation colour palette to `tokens.css`, and
replaces the sun/moon toggle button with a 3-state segmented control. Removes `toggleTheme`
(dead once the segmented control sets an exact value instead of cycling). Bundled as one task
because none of the three pieces is independently useful or buildable without the others (a
`Theme` widened to include `"sim"` with no UI to select it, or a segmented control with no third
palette to show, are both incomplete states) — see Task Right-Sizing in the writing-plans skill.

**Files:**
- Modify: `frontend/src/lib/theme.ts`
- Test: `frontend/src/lib/theme.test.ts`
- Modify: `frontend/src/styles/tokens.css`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/styles/app.css`
- Modify: `frontend/src/components/Projector.tsx` (prop type only — see Step 8)

**Interfaces:**
- Produces: `Theme = "light" | "dark" | "sim"`, `isTheme(value): value is Theme` (widened).
  `toggleTheme` is removed — no other file may import it after this task.

- [ ] **Step 1: Write the failing test**

  Replace `frontend/src/lib/theme.test.ts` in full with:

  ```ts
  import { describe, expect, it } from "vitest"

  import { isTheme, resolveInitialTheme, systemTheme } from "@/lib/theme"

  describe("isTheme", () => {
    it("accepts the three valid theme strings", () => {
      expect(isTheme("light")).toBe(true)
      expect(isTheme("dark")).toBe(true)
      expect(isTheme("sim")).toBe(true)
      expect(isTheme(null)).toBe(false)
      expect(isTheme("")).toBe(false)
      expect(isTheme("garbage")).toBe(false)
    })
  })

  describe("systemTheme", () => {
    it("maps the matchMedia boolean onto a Theme", () => {
      expect(systemTheme(true)).toBe("dark")
      expect(systemTheme(false)).toBe("light")
    })
  })

  describe("resolveInitialTheme", () => {
    it("prefers a stored explicit choice over the system preference", () => {
      expect(resolveInitialTheme("light", true)).toBe("light")
      expect(resolveInitialTheme("dark", false)).toBe("dark")
    })

    it("honours a stored Simulation choice even though the OS has no such preference", () => {
      expect(resolveInitialTheme("sim", false)).toBe("sim")
    })

    it("falls back to the system preference when nothing is stored", () => {
      expect(resolveInitialTheme(null, true)).toBe("dark")
      expect(resolveInitialTheme(null, false)).toBe("light")
    })

    it("falls back to the system preference when the stored value is invalid", () => {
      expect(resolveInitialTheme("not-a-theme", true)).toBe("dark")
    })
  })
  ```

  (`toggleTheme`'s import and `describe` block are gone — it's being deleted this task.)

- [ ] **Step 2: Run the test to verify it fails**

  ```bash
  cd frontend && npx vitest run src/lib/theme.test.ts
  ```
  Expected: FAIL — `isTheme("sim")` returns `false` under the current implementation, and
  `resolveInitialTheme("sim", false)` falls through to `systemTheme(false)` (`"light"`) instead of
  `"sim"`.

- [ ] **Step 3: Implement the widened Theme type**

  Replace `frontend/src/lib/theme.ts` in full with:

  ```ts
  /** Light/dark/Simulation theme resolution and persistence.
   *
   *  Pure logic lives here so it's unit-testable without a DOM; the one
   *  DOM-touching function (`applyTheme`) is a thin, obviously-correct wrapper
   *  kept separate so nothing above it needs `document` to be tested.
   *
   *  tokens.css defines three worlds as `:root` (light, the default),
   *  `:root[data-theme="dark"]`, and `:root[data-theme="sim"]`. `applyTheme`
   *  is the only place that writes the attribute those selectors match — it
   *  must land on `<html>` (`document.documentElement`), not some inner node,
   *  or the CSS simply never matches.
   */

  export type Theme = "light" | "dark" | "sim"

  export const THEME_STORAGE_KEY = "stash-theme"

  /** Type guard rather than a cast: localStorage can hold anything (a stale
   *  value from a future version, hand-edited devtools state, ...) and a bad
   *  cast here would silently apply `:root[data-theme="garbage"]`, which
   *  matches nothing and falls back to no override at all rather than
   *  visibly failing. */
  export function isTheme(value: string | null): value is Theme {
    return value === "light" || value === "dark" || value === "sim"
  }

  /** What the OS/browser prefers, consulted only when the user hasn't made an
   *  explicit choice yet. Never re-consulted after that — see
   *  resolveInitialTheme. The OS has no notion of "Simulation," so this only
   *  ever returns the two binary system-level choices. */
  export function systemTheme(matches: boolean): Theme {
    return matches ? "dark" : "light"
  }

  /** The theme to render on first load: the user's stored explicit choice if
   *  there is one, otherwise the system preference. Once the user has clicked
   *  a segment even once, their choice is stored and always wins from then on
   *  — the system preference is only ever a first-run fallback. */
  export function resolveInitialTheme(stored: string | null, prefersDark: boolean): Theme {
    if (isTheme(stored)) return stored
    return systemTheme(prefersDark)
  }

  /** Stamps `data-theme` on `<html>`, the element every `:root[data-theme=...]`
   *  selector in tokens.css actually matches. */
  export function applyTheme(theme: Theme): void {
    document.documentElement.dataset.theme = theme
  }

  export function persistTheme(theme: Theme): void {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme)
  }

  export function readStoredTheme(): string | null {
    return window.localStorage.getItem(THEME_STORAGE_KEY)
  }

  export function prefersDarkSystemTheme(): boolean {
    return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches
  }
  ```

  (`toggleTheme` is deleted — a 3-state segmented control sets an exact value per click, it
  never cycles.)

- [ ] **Step 4: Run the test to verify it passes**

  ```bash
  cd frontend && npx vitest run src/lib/theme.test.ts
  ```
  Expected: PASS.

- [ ] **Step 5: Add the Simulation palette to tokens.css**

  In `frontend/src/styles/tokens.css`, after the closing `}` of the existing
  `:root[data-theme="dark"]` block (end of file, currently line 185), append:

  ```css

  /* Simulation theme — a romanticised movie-terminal: deep true blacks, the
   * orbs as the single saturated "hero" element, everything else neutral.
   * See ANTI_CREEP.md's 2026-07-23 entry for why a whole second permanent
   * theme is in scope here rather than being scope creep. */
  :root[data-theme="sim"] {
    --bg:         #000000;
    --bg-warm:    #000000;
    --panel:      #0A0A0C;
    --panel-2:    #121215;
    --line:       #3A3D46;

    --txt:        #E8E9ED;
    --txt-dim:    #6E7280;
    --txt-bright: #FFFFFF;

    /* Luminous jewel tones — the one saturated colour family in this theme.
     * Everything below (grid, MST lines, background, query marker) is
     * deliberately desaturated toward neutral instead. */
    --box-1:      #3B82F6;
    --box-2:      #22D3A5;
    --box-3:      #F5B729;
    --box-4:      #B14DFF;
    --box-5:      #22C7E0;

    --hit:        #22D3A5;
    --miss:       #FF5A6E;
    --warn:       #F5B729;

    /* Desaturated to neutral, unlike light/dark's saturated pink — here the
     * query marker is part of the neutral environment, not an orb. */
    --query:      #C7CAD3;

    --geometry:   #6E7280;
    --reasoning:  #E8E9ED;

    --gated-in:   #E8E9ED;
    --gated-out:  #4A4E5A;

    --glass-fill:      rgba(10,10,12,0.55);
    --glass-fill-2:    rgba(18,18,21,0.72);
    --glass-border:    rgba(255,255,255,0.08);
    --glass-edge:      rgba(0,0,0,0.5);
    --glass-shadow:
      0 12px 40px rgba(0,0,0,0.7),
      0 1px 1px rgba(255,255,255,0.04);

    --scrollbar-thumb:     rgba(232,233,237,0.16);
    --ink-border:          rgba(232,233,237,0.08);
    --query-wash:          rgba(199,202,211,0.10);
    --query-border:        rgba(199,202,211,0.25);
    --query-glow:          rgba(199,202,211,0.30);
    --panel-wash:          rgba(18,18,21,0.7);
    --panel-focus:         rgba(18,18,21,0.85);
    --panel-border-strong: rgba(58,61,70,0.9);
    --turn-shadow:
      0 1px 0 rgba(255,255,255,0.03) inset,
      0 6px 18px rgba(0,0,0,0.5);

    /* Neutral washes rather than tinted — "everything else neutral" applies
     * to the projector's background wash too, even though these two tokens
     * are literally named after --box-1/--box-4. */
    --box-1-wash:    rgba(255,255,255,0.05);
    --box-4-wash:    rgba(255,255,255,0.04);
    --topbar-shadow:
      0 1px 0 rgba(255,255,255,0.03) inset,
      0 8px 24px rgba(0,0,0,0.55);

    /* Sim-only: the floor's infinite shader grid (see buildInfiniteGrid in
     * scene.ts, Task 3) needs a brighter line than --line above, since it
     * fades with distance instead of sitting at one flat opacity the way
     * the classic GridHelper light/dark themes still use. */
    --grid-line: #565A66;
  }
  ```

- [ ] **Step 6: Replace the theme toggle with a segmented control in App.tsx**

  In `frontend/src/App.tsx`:

  Change the icon import (line 1) from:
  ```ts
  import { Moon, Sun, Upload, Wrench } from "lucide-react";
  ```
  to:
  ```ts
  import { Moon, Orbit, Sun, Upload, Wrench } from "lucide-react";
  ```

  Change the theme import block (lines 26-33) from:
  ```ts
  import {
    applyTheme,
    persistTheme,
    prefersDarkSystemTheme,
    readStoredTheme,
    resolveInitialTheme,
    toggleTheme,
    type Theme,
  } from "@/lib/theme";
  ```
  to:
  ```ts
  import {
    applyTheme,
    persistTheme,
    prefersDarkSystemTheme,
    readStoredTheme,
    resolveInitialTheme,
    type Theme,
  } from "@/lib/theme";
  ```

  Replace `handleToggleTheme` (lines 102-111):
  ```ts
    const handleToggleTheme = useCallback(() => {
      setTheme((current) => {
        const next = toggleTheme(current);
        // An explicit click always wins over the system preference from here
        // on — persisting on every toggle (not just the first) is what makes
        // that stick even if the user flips back and forth.
        persistTheme(next);
        return next;
      });
    }, []);
  ```
  with:
  ```ts
    const handleSetTheme = useCallback((next: Theme) => {
      setTheme(next);
      // An explicit click always wins over the system preference from here
      // on — persisting on every selection (not just the first) is what
      // makes that stick even if the user switches back and forth.
      persistTheme(next);
    }, []);
  ```

  Replace the theme-toggle button (lines 263-271):
  ```tsx
          <button
            type="button"
            className="theme-toggle"
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            onClick={handleToggleTheme}
          >
            {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
          </button>
  ```
  with:
  ```tsx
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
  ```

- [ ] **Step 7: Replace `.theme-toggle` styles with `.theme-segmented`/`.theme-segment` in app.css**

  In `frontend/src/styles/app.css`, replace the `.theme-toggle` block and its `:hover`/
  `:focus-visible` rules (lines 92-116):
  ```css
  .theme-toggle {
    flex: 0 0 auto;
    display: flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    padding: 0;
    border-radius: 50%;
    border: 1px solid var(--ink-border);
    background: var(--panel-wash);
    color: var(--txt-dim);
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
  }

  .theme-toggle:hover {
    color: var(--txt);
    background: var(--panel-focus);
  }

  .theme-toggle:focus-visible {
    outline: 2px solid var(--txt);
    outline-offset: 2px;
  }
  ```
  with:
  ```css
  .theme-segmented {
    flex: 0 0 auto;
    display: flex;
    align-items: center;
    padding: 2px;
    border-radius: 18px;
    border: 1px solid var(--ink-border);
    background: var(--panel-wash);
  }

  .theme-segment {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    padding: 0;
    border: none;
    border-radius: 16px;
    background: transparent;
    color: var(--txt-dim);
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease;
  }

  .theme-segment:hover {
    color: var(--txt);
  }

  .theme-segment.active {
    background: var(--panel);
    color: var(--txt);
  }

  .theme-segment:focus-visible {
    outline: 2px solid var(--txt);
    outline-offset: 2px;
  }
  ```

- [ ] **Step 8: Widen Projector's `theme` prop type**

  In `frontend/src/components/Projector.tsx`, add the import (near the existing `@/lib/scene`
  import, line 13-19):
  ```ts
  import type { Theme } from "@/lib/theme"
  ```
  and change the prop type (line 45) from:
  ```ts
    theme: "light" | "dark"
  ```
  to:
  ```ts
    theme: Theme
  ```
  No other change in this file yet — Simulation-specific rendering (the vignette) is Task 6.

- [ ] **Step 9: Manual verification**

  Start the dev server, open the app.
  - Confirm three segments render in the topbar (sun / moon / orbit icons), with the active one
    visibly highlighted.
  - Click each segment; confirm `document.documentElement.dataset.theme` updates, `localStorage`
    (`stash-theme`) updates, and the whole app's colours (topbar, chat panel, projector) switch —
    Simulation should show deep black background, neutral grey/white UI chrome, and jewel-toned
    orbs, still using the classic finite grid (that's expected — the shader grid lands in Task 3).
  - Reload the page; confirm the last-selected theme persists.
  - Screenshot all three states.

- [ ] **Step 10: Run the full test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass.

- [ ] **Step 11: Commit**

  ```bash
  git add frontend/src/lib/theme.ts frontend/src/lib/theme.test.ts frontend/src/styles/tokens.css frontend/src/App.tsx frontend/src/styles/app.css frontend/src/components/Projector.tsx
  git commit -m "feat: add Simulation as a third theme with a 3-state segmented control"
  ```

---

### Task 3: `isSimTheme` helper + infinite shader grid (Simulation only)

**Files:**
- Modify: `frontend/src/lib/scene.ts`
- Test: `frontend/src/lib/scene.test.ts`

**Interfaces:**
- Consumes: `Theme` values are never imported here — `isSimTheme` takes the raw
  `data-theme` string so it stays testable without a DOM.
- Produces: `export function isSimTheme(dataTheme: string | undefined | null): boolean`

- [ ] **Step 1: Write the failing test**

  In `frontend/src/lib/scene.test.ts`, add `isSimTheme` to the import list (alphabetical, next to
  `itemOpacity`) and add this new `describe` block (anywhere after the imports, e.g. right after
  the `hoverLabel` describe block at the end of the file):

  ```ts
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
  ```

- [ ] **Step 2: Run the test to verify it fails**

  ```bash
  cd frontend && npx vitest run src/lib/scene.test.ts -t isSimTheme
  ```
  Expected: FAIL — `isSimTheme` is not exported yet (import error).

- [ ] **Step 3: Implement `isSimTheme`**

  In `frontend/src/lib/scene.ts`, in the pure-logic section (above the `// WebGL scene` divider),
  add this right after the `resolveToken` function (currently ending line 494):

  ```ts
  /** Whether the Simulation theme's sim-only render features (infinite
   *  shader grid, bloom, shimmer) should be active. Takes the raw
   *  `data-theme` attribute value rather than reading `document` itself, so
   *  it's testable without a DOM — its call sites below read the real
   *  attribute via `document.documentElement.dataset.theme`. */
  export function isSimTheme(dataTheme: string | undefined | null): boolean {
    return dataTheme === "sim"
  }
  ```

- [ ] **Step 4: Run the test to verify it passes**

  ```bash
  cd frontend && npx vitest run src/lib/scene.test.ts -t isSimTheme
  ```
  Expected: PASS.

- [ ] **Step 5: Add the infinite grid constants**

  In `frontend/src/lib/scene.ts`, right after the existing `GRID_OPACITY` constant (line 575),
  add:

  ```ts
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
  ```

- [ ] **Step 6: Implement `buildInfiniteGrid` and branch `rebuildGrid`**

  In `frontend/src/lib/scene.ts`, add this function right before the existing `rebuildGrid`
  function (currently starting line 746):

  ```ts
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
  ```

  Change the `grid` variable declaration (line 745) from:
  ```ts
  let grid: THREE.GridHelper | null = null
  ```
  to:
  ```ts
  let grid: THREE.GridHelper | THREE.Mesh | null = null
  ```

  Replace the `rebuildGrid` function body (lines 746-759) from:
  ```ts
  function rebuildGrid(source: TokenSource) {
    if (grid) {
      scene.remove(grid)
      grid.geometry.dispose()
      ;(grid.material as THREE.Material).dispose()
    }
    const gridColor = new THREE.Color(resolveToken(source, "--line"))
    grid = new THREE.GridHelper(VIEW_RADIUS * 2, GRID_DIVISIONS, gridColor, gridColor)
    grid.position.y = -VIEW_RADIUS
    const material = grid.material as THREE.Material
    material.transparent = true
    material.opacity = GRID_OPACITY
    scene.add(grid)
  }
  ```
  to:
  ```ts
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
  ```

  (No change needed to `dispose()` — the existing generic `grid.geometry.dispose()` /
  `(grid.material as THREE.Material).dispose()` already works for a `THREE.Mesh` exactly as it did
  for `THREE.GridHelper`.)

- [ ] **Step 7: Manual verification**

  Start the dev server, open the app, switch to Simulation theme.
  - Confirm the floor grid now extends toward the horizon and fades to nothing with no visible
    edge, even after zooming/panning around.
  - Switch to Light and Dark; confirm both still show the classic finite grid, unchanged.
  - Check the browser console for shader compile errors.

- [ ] **Step 8: Run the full test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass.

- [ ] **Step 9: Commit**

  ```bash
  git add frontend/src/lib/scene.ts frontend/src/lib/scene.test.ts
  git commit -m "feat: infinite fading floor grid for Simulation theme"
  ```

---

### Task 4: Bloom post-processing (Simulation only)

**Files:**
- Modify: `frontend/src/lib/scene.ts`

**Interfaces:**
- Consumes: `isSimTheme` (Task 3).
- Produces: no new exports — internal to `createScene`.

- [ ] **Step 1: Add imports**

  At the top of `frontend/src/lib/scene.ts`, after the existing `RGBELoader` import (line 14),
  add:

  ```ts
  import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js"
  import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js"
  import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js"
  import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js"
  ```

- [ ] **Step 2: Add bloom constants**

  Right after the `INFINITE_GRID_PLANE_SIZE` constant added in Task 3, add:

  ```ts
  /** Simulation-only bloom (UnrealBloomPass) — restrained and uniform on
   *  every orb, not per-orb intensity (that would be a new signal, not
   *  paint). */
  const BLOOM_STRENGTH = 0.5
  const BLOOM_RADIUS = 0.4
  const BLOOM_THRESHOLD = 0.2
  ```

- [ ] **Step 3: Build the composer**

  In `createScene`, right after `renderer.toneMappingExposure = 1.1` (line 619), add:

  ```ts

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
  ```

- [ ] **Step 4: Keep the composer sized with the canvas**

  Replace the `resize()` function (lines 1073-1079):
  ```ts
  function resize() {
    const width = canvas.clientWidth || 1
    const height = canvas.clientHeight || 1
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  ```
  with:
  ```ts
  function resize() {
    const width = canvas.clientWidth || 1
    const height = canvas.clientHeight || 1
    renderer.setSize(width, height, false)
    composer.setSize(width, height)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  ```

- [ ] **Step 5: Render through the composer only in Simulation theme**

  In the `tick()` function, replace the render call (line 1107):
  ```ts
      renderer.render(scene, camera)
  ```
  with:
  ```ts
      if (isSimTheme(document.documentElement.dataset.theme)) {
        composer.render()
      } else {
        renderer.render(scene, camera)
      }
  ```

- [ ] **Step 6: Dispose the composer and its passes**

  In `dispose()`, right before the existing `renderer.dispose()` call (line 1136), add:
  ```ts
    composer.dispose()
    bloomPass.dispose()
    outputPass.dispose()
  ```

- [ ] **Step 7: Manual verification**

  Start the dev server, switch to Simulation theme.
  - Confirm orbs show a soft, uniform glow rim — not per-orb variation, not on Light/Dark.
  - Resize the browser window; confirm the bloom stays correctly proportioned (no stretching or
    resolution mismatch).
  - Check the console for errors (a common bloom mistake is forgetting the renderer's tone mapping
    is already `ACESFilmicToneMapping`, which `UnrealBloomPass` requires — it already is, set at
    line 618, so no change needed there).
  - Reload the page a few times (or trigger Vite HMR by saving the file) and confirm no
    "too many active WebGL contexts" warning appears — that would mean a dispose leak.

- [ ] **Step 8: Run the full test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass (no new pure logic this task).

- [ ] **Step 9: Commit**

  ```bash
  git add frontend/src/lib/scene.ts
  git commit -m "feat: uniform bloom for Simulation theme"
  ```

---

### Task 5: Per-orb shimmer (Simulation only)

**Files:**
- Modify: `frontend/src/lib/scene.ts`
- Test: `frontend/src/lib/scene.test.ts`

**Interfaces:**
- Produces: `export const SHIMMER_AMPLITUDE`, `export function shimmerPhase(index: number): number`,
  `export function shimmerScale(phase: number, timeSeconds: number): number`.

- [ ] **Step 1: Write the failing tests**

  In `frontend/src/lib/scene.test.ts`, add `SHIMMER_AMPLITUDE`, `shimmerPhase`, `shimmerScale` to
  the import list, and add these `describe` blocks (after the `isSimTheme` block from Task 3):

  ```ts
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
  ```

- [ ] **Step 2: Run the tests to verify they fail**

  ```bash
  cd frontend && npx vitest run src/lib/scene.test.ts -t shimmer
  ```
  Expected: FAIL — `shimmerPhase`/`shimmerScale`/`SHIMMER_AMPLITUDE` are not exported yet.

- [ ] **Step 3: Implement the pure shimmer functions**

  In `frontend/src/lib/scene.ts`, in the pure-logic section, right after the `hoverLabel` function
  (currently ending line 504, just before the `// WebGL scene` divider), add:

  ```ts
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
  ```

- [ ] **Step 4: Run the tests to verify they pass**

  ```bash
  cd frontend && npx vitest run src/lib/scene.test.ts -t shimmer
  ```
  Expected: PASS.

- [ ] **Step 5: Track per-orb phase and base scale in setItems**

  In `createScene`'s state section (near the other `let` declarations around line 819-820), add:
  ```ts
    let shimmerPhases: number[] = []
    let shimmerBaseScales: number[] = []
    const shimmerMatrix = new THREE.Matrix4()
    const shimmerPosition = new THREE.Vector3()
    const shimmerScaleVec = new THREE.Vector3()
    const shimmerQuaternion = new THREE.Quaternion()
  ```

  In `setItems`, right before the existing `items.forEach(...)` loop (line 953), add:
  ```ts
    shimmerPhases = items.map((_, i) => shimmerPhase(i))
    shimmerBaseScales = new Array(items.length)
  ```

  Then change the start of that `forEach` body from:
  ```ts
    items.forEach((item, i) => {
      const matched = isMatched(item, matchedIds)
      positionVec.set(placed[i][0], placed[i][1], placed[i][2])
      scaleVec.setScalar(matched ? MATCHED_SCALE : 1)
      matrix.compose(positionVec, identityQuaternion, scaleVec)
  ```
  to:
  ```ts
    items.forEach((item, i) => {
      const matched = isMatched(item, matchedIds)
      const baseScale = matched ? MATCHED_SCALE : 1
      shimmerBaseScales[i] = baseScale
      positionVec.set(placed[i][0], placed[i][1], placed[i][2])
      scaleVec.setScalar(baseScale)
      matrix.compose(positionVec, identityQuaternion, scaleVec)
  ```
  (the rest of the loop body is unchanged).

- [ ] **Step 6: Apply shimmer in the render loop**

  In `tick()`, right after `controls.update()` and before the existing hover-resolution block
  (`const hit = itemAtPointer()`), add:
  ```ts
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
  ```
  (`pickMesh`'s matrix is deliberately left untouched — a stable, slightly larger hit-test target
  regardless of the visual pulse is the right behaviour, not a bug.)

- [ ] **Step 7: Manual verification**

  Start the dev server, switch to Simulation theme.
  - Watch the orbs for ~10 seconds; confirm a subtle, low-amplitude pulse that is visibly
    out-of-sync across different orbs (not all pulsing together).
  - Emulate `prefers-reduced-motion: reduce`, reload, confirm orbs sit perfectly still.
  - Switch to Light/Dark; confirm orbs render at a fixed size with no pulsing (the `isSimTheme`
    guard should make this a no-op there).
  - Confirm clicking/hovering an orb still works correctly while shimmer is running (pick mesh is
    unaffected by design).

- [ ] **Step 8: Run the full test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass.

- [ ] **Step 9: Commit**

  ```bash
  git add frontend/src/lib/scene.ts frontend/src/lib/scene.test.ts
  git commit -m "feat: quiet per-orb shimmer for Simulation theme"
  ```

---

### Task 6: Vignette overlay (Simulation only)

**Files:**
- Modify: `frontend/src/components/Projector.tsx`

Implemented as a plain CSS radial-gradient overlay `<div>`, not a WebGL post-process pass — it's
simpler, costs nothing, and `Projector.tsx` already receives the `theme` prop (widened to `Theme`
in Task 2) needed to gate it. This is a deliberate simplification versus a shader-based vignette;
flag it during review if a shader-driven vignette turns out to be wanted instead, but there's no
technical reason it would need to be.

**Interfaces:**
- Consumes: the existing `theme: Theme` prop (Task 2, Step 8).

- [ ] **Step 1: Add the vignette overlay**

  In `frontend/src/components/Projector.tsx`, right after the `<canvas>` element (line 116),
  add:
  ```tsx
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
  ```

- [ ] **Step 2: Manual verification**

  Start the dev server, switch to Simulation theme.
  - Confirm a subtle darkening toward the canvas edges.
  - Switch to Light/Dark; confirm no overlay appears.
  - Confirm the overlay doesn't block clicking/hovering orbs near the edges (`pointerEvents:
    "none"` should guarantee this — click an item near the canvas edge to be sure).

- [ ] **Step 3: Run the full test suite and build**

  ```bash
  cd frontend && npm test && npm run build
  ```
  Expected: both pass (no test changes — this is presentation-only JSX).

- [ ] **Step 4: Commit**

  ```bash
  git add frontend/src/components/Projector.tsx
  git commit -m "feat: vignette overlay for Simulation theme"
  ```

---

### Task 7: End-to-end verification across themes and dev routes

No code changes — this task exists because the guardrails ask for a full pass across all three
themes and the dev-only routes before calling Track 1 done, not just per-task spot checks.

- [ ] **Step 1: Start the dev server and confirm the full test suite + build are green**

  ```bash
  cd frontend && npm test && npm run build
  ```

- [ ] **Step 2: Verify the main app in all three themes**

  Using the browser preview, for each of Light, Dark, and Simulation:
  - Screenshot the resting state (no search active).
  - Confirm no console errors (`read_console_messages`).
  - For Simulation specifically: confirm the infinite grid, bloom glow, shimmer, and vignette are
    all present together (not just individually, as verified per-task).

- [ ] **Step 3: Verify auto-pan across themes**

  Confirm the Task 1 auto-pan-on-idle behaviour works identically in all three themes (it's
  theme-independent, but Simulation adds the most visual noise — bloom/shimmer — so confirm it
  isn't accidentally suppressed there).

- [ ] **Step 4: Verify `?tune=1` degrades sanely**

  Navigate to `?tune=1`. Confirm:
  - It renders the classic finite grid with no bloom (since `data-theme` is never set on this
    route, `isSimTheme(...)` evaluates `false` throughout — this should require no code changes;
    if it doesn't behave this way, that's a bug in one of Tasks 3-5's `isSimTheme` guards, not a
    gap to patch here).
  - The spacing slider still works.
  - No console errors.

- [ ] **Step 5: Sanity-check `?dev=1` and `?upload=1`**

  Confirm both still load without errors (neither references `Theme` or the projector, so this is
  a quick regression check, not expected to surface anything).

- [ ] **Step 6: No dispose leaks**

  Toggle between all three themes several times in a row, and trigger a few Vite HMR reloads
  (save any frontend file). Confirm no "too many active WebGL contexts" warning appears in the
  console.

---

### Task 8: ANTI_CREEP.md bookkeeping

Per `CLAUDE.md`'s instruction to check `ANTI_CREEP.md` before treating new scope as owed, and per
the 2026-07-23 handoff's explicit ask: log why the Simulation theme is a deliberately-accepted
permanent second render identity — it's a pure aesthetic want (fails the charter's question #1
outright, by the user's own admission during grilling) — not a half-landed feature nobody
reasoned about.

**Files:**
- Modify: `ANTI_CREEP.md`

- [ ] **Step 1: Add the dated log entry**

  In `ANTI_CREEP.md`, append to the end of the "Proposed-and-rejected log" section (after the
  existing 2026-07-22 `?ui=old` entry, currently ending line 119):

  ```markdown
  - **2026-07-23: Simulation theme — a third, permanent render identity for the projector.**
    Started as a pure aesthetic want ("it needs to look more visually impressive," not a fixed
    problem) — fails the charter's question #1 outright, by explicit admission during a grilling
    session. Accepted anyway, as a deliberate one-off exception, because it changes *how the
    system is operated* (question #2): it's a third value on the existing `Theme` type
    (`light`/`dark`/`sim`), delivered through the theme toggle mechanism that already exists —
    zero new backend surface, zero new data, zero new AI judgment calls. Scoped and fully designed
    across two grilling sessions before any code was written (see
    `docs/superpowers/plans/2026-07-23-simulation-theme.md`). Not a precedent for skipping the
    four-question test on future purely-aesthetic asks — this one happened to survive question #2
    cleanly; the next one may not.
  ```

- [ ] **Step 2: Commit**

  ```bash
  git add ANTI_CREEP.md
  git commit -m "docs: log the Simulation theme's anti-creep reasoning"
  ```

---

### Task 9: README.md doc update

Per `CLAUDE.md`'s "keep documentation current as you work" instruction — the theme set becoming
`light`/`dark`/`sim` (and the toggle becoming a 3-state segmented control, not a sun/moon button)
makes two lines in `README.md` inaccurate.

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update the topbar description**

  In `README.md`, replace (currently lines 71-72):
  ```markdown
  draws lines to whatever made the token-budget fill, and types the answer in. A sun/moon toggle in
  the topbar switches between the light (default) and dark theme.
  ```
  with:
  ```markdown
  draws lines to whatever made the token-budget fill, and types the answer in. A 3-state segmented
  control in the topbar switches between Light (default), Dark, and Simulation — a third,
  purely-cosmetic theme with an endless glowing floor grid and a bloom-lit point cloud.
  ```

- [ ] **Step 2: Update the Structure section's frontend bullet**

  In `README.md`, replace (currently line 106):
  ```markdown
  frontend/              Vite/React query UI — 3D projector (real PBR shading, an MST connecting
                          every item), multi-turn ChatPanel, light/dark theme
  ```
  with:
  ```markdown
  frontend/              Vite/React query UI — 3D projector (real PBR shading, an MST connecting
                          every item), multi-turn ChatPanel, light/dark/Simulation theme
  ```

- [ ] **Step 3: Commit**

  ```bash
  git add README.md
  git commit -m "docs: update README for the Simulation theme"
  ```

---

## Self-Review Notes (for whoever executes this plan)

- **Spec coverage:** every locked decision in the 2026-07-23 handoff's §2 table is covered: theme
  name/delivery (Task 2), orb identity (untouched — no vapor/ghosting added, confirmed by Task 5
  only touching scale, never geometry/material), colour model (Task 2's tokens.css block), bloom
  (Task 4), shimmer (Task 5), vignette (Task 6), grid (Task 3), `?ui=old` (untouched — nothing in
  this plan references it), no-brainers for all themes (Task 1).
- **Exact numeric tuning** (bloom strength/radius/threshold, shimmer amplitude/speed, grid fade
  distances) is deliberately given concrete starting values above rather than left as a
  placeholder, per the handoff's "decide during implementation, not a blocker" — treat the
  verification steps in each task as the point to retune these by eye against the real ~2,100-item
  dataset, not as fixed final numbers.
