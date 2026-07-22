import path from "path"
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // .hdr isn't one of Vite's built-in binary-asset extensions, so without
  // this it tries to parse the projector's studio-lighting environment map
  // (lib/scene.ts) as UTF-8 source and fails on the raw Radiance bytes.
  assetsInclude: ["**/*.hdr"],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/items": "http://127.0.0.1:47821",
      "/chat": "http://127.0.0.1:47821",
      "/photos": "http://127.0.0.1:47821",
      "/ingest-upload": "http://127.0.0.1:47821",
      "/ingestion-prompt": "http://127.0.0.1:47821",
      "/dev/load-demo": "http://127.0.0.1:47821",
    },
  },
})
