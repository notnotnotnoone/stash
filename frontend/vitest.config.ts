import path from "path"
import { defineConfig } from "vitest/config"

// Standalone rather than a `test` block inside vite.config.ts: that file is
// shared with the agent composing App.tsx, and this keeps the two from
// colliding. Vitest prefers this file when it exists.
export default defineConfig({
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
})
