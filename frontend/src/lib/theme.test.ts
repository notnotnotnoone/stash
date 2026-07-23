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
