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
