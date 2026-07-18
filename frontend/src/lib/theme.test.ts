import { describe, expect, it } from "vitest"

import { isTheme, resolveInitialTheme, systemTheme, toggleTheme } from "@/lib/theme"

describe("isTheme", () => {
  it("accepts only the two valid theme strings", () => {
    expect(isTheme("light")).toBe(true)
    expect(isTheme("dark")).toBe(true)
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

  it("falls back to the system preference when nothing is stored", () => {
    expect(resolveInitialTheme(null, true)).toBe("dark")
    expect(resolveInitialTheme(null, false)).toBe("light")
  })

  it("falls back to the system preference when the stored value is invalid", () => {
    expect(resolveInitialTheme("not-a-theme", true)).toBe("dark")
  })
})

describe("toggleTheme", () => {
  it("flips between light and dark", () => {
    expect(toggleTheme("light")).toBe("dark")
    expect(toggleTheme("dark")).toBe("light")
  })
})
