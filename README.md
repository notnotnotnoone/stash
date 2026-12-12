<div align="center">

<img src="assets/readme/hero.svg" alt="stash — every box, on the map" width="100%" />

<br />

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Stack: FastAPI + React](https://img.shields.io/badge/stack-FastAPI_%2B_React-009688)](web_app.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

**Personal AI inventory for storage boxes.**<br />
Photograph what's in each box, explore everything on a 3D map, and ask in plain English — *"do I own a kayak?"* gets a grounded answer with the exact box ID, not a guess.

[Try in 30s](#try-it-in-30-seconds) · [Why Stash](#why-stash-is-different) · [Add Your Boxes](#add-your-own-boxes) · [AI Setup](#ai-chat--embeddings-setup) · [Reference](#reference)

</div>

---

## Try It in 30 Seconds

```bash
uv run web_app.py
```

Stash auto-seeds **2,111 demo items across 85 boxes**, builds the frontend if needed, and opens `http://localhost:47821`. **No API key is required** to explore the 3D map — keys are only needed for AI chat and cataloging your own boxes.

<table>
  <tr>
    <td width="50%">
      <img src="docs/demo-map-light.png" alt="Stash 3D inventory map in Light theme" width="100%" />
      <div align="center"><sub>Light theme</sub></div>
    </td>
    <td width="50%">
      <img src="docs/demo-map-dark.png" alt="Stash 3D inventory map in Dark theme" width="100%" />
      <div align="center"><sub>Dark theme</sub></div>
    </td>
  </tr>
</table>

<details>
<summary><strong>Preview the Simulation theme</strong> (endless glowing grid + bloom point cloud)</summary>
<br />
<p align="center">
  <img src="docs/demo-sim.gif" alt="Stash Simulation theme rotating around the glowing 3D point cloud" width="100%" />
</p>
</details>

---

## Why Stash Is Different

- **Token-budget fill, not brittle top-k:** Instead of handing the LLM only 5 nearest vectors (which often buries the right item), Stash fills the entire context budget nearest-first and lets the model reason over real candidates.
- **Grounded or silent:** The model must cite an actual item in your database to claim you own it. A box of screws is not a screwdriver — and Stash will tell you so.
- **Bring any LLM (including local):** Works with Ollama, Groq, OpenAI, OpenRouter, or any OpenAI-compatible API. Zero vendor lock-in.
- **Multi-turn chat:** Follow-up questions stay in conversation without re-dumping your entire inventory.
- **Honest 3D geometry:** Every point is a real PCA/UMAP projection of item embeddings; each query plots live in 3D space with lines drawn to every item included in the fill.

---

## How It Works

```text
Ingestion:  box photos ─► any vision chatbot ─► items JSON ─► SQLite + sqlite-vec
Query:      question   ─► embed ─► KNN ─► token-budget fill ─► 3D plot + grounded LLM answer
```

---

## Add Your Own Boxes

Open `http://localhost:47821/?upload=1` while Stash is running:

1. Enter a **Box ID** and **Location**, drop in photos of the box and its contents, and click **Upload** (saves photos into `inbox/{BOX_ID}/`).
2. Click **Copy ingestion prompt** and paste it with those photos into *any* vision-capable chatbot (Claude, ChatGPT, Gemini, etc.).
3. Review the proposed item list and ask the chatbot for the final JSON block.
4. Paste the JSON into **Items JSON** on the upload page and click **Save** — photos move to `photos/` and items are indexed into `stash.db`.

> [!NOTE]
> The upload page never calls an AI API itself — vision analysis happens in whichever chatbot you already use.

<p align="center">
  <img src="docs/demo-upload.png" alt="Stash box upload flow: drop photos, copy prompt, paste items JSON" width="90%" />
</p>

---

## AI Chat & Embeddings Setup

Point Stash at any OpenAI-compatible endpoint via environment variables or `config.yaml` (see [`config.yaml.example`](config.yaml.example)):

- **Chat model:** `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`
- **Embeddings:** `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`

> [!IMPORTANT]
> The vector table is fixed at **1536 dimensions**. If you switch embedding models, delete `stash.db` and re-seed.

---

## Reference

<details>
<summary><strong>Hosted Demo Mode & Rate Limiting</strong></summary>

Expose a shared demo instance with built-in per-browser rate limiting (10 queries/hour, 50/day via `stash_vid` cookie with IP fallback):

```bash
uv sync
cd frontend && npm install && npm run build && cd ..
DEMO_MODE=true HOSTED=true PORT=8000 uv run web_app.py
```

You can also set `demo_mode: true` in `config.yaml` for local testing.

</details>

<details>
<summary><strong>Frontend Development</strong></summary>

Run the FastAPI backend and Vite dev server side by side for hot reload:

```bash
uv run web_app.py          # Terminal 1 — API on http://127.0.0.1:47821
cd frontend && npm run dev # Terminal 2 — Vite UI proxying /items, /chat, /photos
```

- Append `?dev=1` to unlock Dev tools (load small, large, or mega demo datasets).
- Re-run `npm run build` inside `frontend/` whenever updating production assets served by `web_app.py`.

</details>

<details>
<summary><strong>Optional: Claude Desktop MCP Server</strong></summary>

Ingestion now works directly through `/?upload=1` with any chatbot, so MCP is completely optional. If you still want `save_box` and `get_box` as Claude Desktop tools, add this to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "stash": {
      "command": "python",
      "args": ["<path-to-repo>/mcp_server.py"]
    }
  }
}
```

</details>

<details>
<summary><strong>Project Structure & Limits</strong></summary>

```text
stash/
├── db.py                 # SQLite + sqlite-vec storage, embeddings, rate limits
├── projection.py         # Embedding → 3D projection (PCA/UMAP)
└── clustering.py         # Vector clustering for cluster color mode
web_app.py                # FastAPI server: multi-turn /chat (SSE), /items, /save-items, static UI
mcp_server.py             # Optional MCP server for Claude Desktop
frontend/                 # Vite + React 3D map (Light / Dark / Simulation themes) & ChatPanel
docs/INGESTION_PROMPT.md  # Vision chatbot prompt template
demo/                     # Demo datasets & seed scripts (python -m demo.demo_seed)
config.yaml.example       # Sample configuration (copy to config.yaml)
```

**Limits:**
- Designed as a single-user local tool (hosted mode shares one inventory with per-browser chat caps).
- First startup can take a few seconds while UMAP imports and fits the initial 3D projection (the UI polls `/projection-status` automatically).

</details>

---

## License

[MIT License](LICENSE) © notnotnotnoone
