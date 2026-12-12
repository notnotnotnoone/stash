<img src="assets/readme/hero.svg" alt="stash — every box, on the map" width="100%"/>

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![FastAPI + React](https://img.shields.io/badge/stack-FastAPI_%2B_React-green.svg)](web_app.py)

**Stash is a personal AI inventory for storage boxes.** Photograph what's in each box, browse it all on a 3D map, and ask questions in plain English — *"do I own a kayak?"* gets a grounded answer with the box ID, not a vibe.

## Try it in 30 seconds

```bash
uv run web_app.py
```

That's it. It auto-seeds demo inventory, builds the frontend if needed, and opens `http://localhost:47821`. **No API key needed** to browse the 3D map — keys are only for AI chat and adding your own boxes.

![3D inventory map with 2111 demo items across 85 boxes](docs/demo-map-light.png)

## Why it's different

- **Token-budget fill, not top-k.** Instead of handing the model 5 "nearest" vectors (which measurably buries the right answer), it hands over *everything that fits* in the token budget, nearest-first, and lets the model judge.
- **Grounded or silent.** The model must name a real candidate to claim you own something. A box of screws is not a screwdriver — and it will tell you so.
- **Any LLM, including local.** Ollama on your laptop, Groq free tier, OpenAI, OpenRouter — anything OpenAI-compatible. No lock-in, no FlexRouter required (removed).
- **Multi-turn chat.** It's a conversation, not a single yes/no query. Follow-ups ride along without re-dumping the whole inventory.
- **Honest geometry.** The 3D map shows real projection positions; the query plots live with lines to what made the fill.

## How it works

```
photos → vision chatbot (any) → items JSON → SQLite + vectors
                                                    ↓
query → embed → KNN → token-budget fill → 3D project → LLM reasons → answer + highlights
```

The upload page never calls an AI itself — vision analysis happens in whatever chatbot you like (Claude, ChatGPT, Gemini); the page handles file drops and the final save.

## AI chat setup

Pick **one**:

| Option | Config | Cost |
|---|---|---|
| 🏠 Local (Ollama) | `LLM_BASE_URL=http://localhost:11434/v1` `LLM_API_KEY=ollama` `LLM_MODEL=llama3.1` | $0, no signup |
| ⚡ Groq free tier | `GROQ_API_KEY=gsk_...` ([console.groq.com](https://console.groq.com)) | $0, 6k tokens/min |
| ☁️ OpenAI / other | `LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL` | varies |

Set via environment or `config.yaml` (see `config.yaml.example`). Embeddings default to OpenAI's `text-embedding-3-small` and are **only needed when adding your own boxes** — the demo uses pre-computed vectors.

> ⚠️ The vector table is fixed at 1536 dims. Switching embedding models means deleting `stash.db` and re-seeding. Don't mix dims.

## Add your own boxes

Open `http://localhost:47821/?upload=1`:

1. Enter box ID + location, drop in the photos → Upload.
2. Copy the ingestion prompt, paste it + the photos into any vision chatbot.
3. Paste the chatbot's items JSON back into the page → Save.

Photos move to `photos/`; items land in `stash.db`. The old MCP-server path (`mcp_server.py` for Claude Desktop) still works but is optional.

## Hosted demo

```bash
DEMO_MODE=true HOSTED=true PORT=8000 uv run web_app.py
```

Binds `0.0.0.0:$PORT`, skips local-only behavior, and rate-limits `/chat` to 10/hr + 50/day **per browser** (cookie `stash_vid`, falls back to IP). Deploy anywhere Python runs: `uv sync`, `cd frontend && npm install && npm run build`, then run with the env above.

## Frontend dev

```bash
uv run web_app.py          # terminal 1 — API on 127.0.0.1:47821
cd frontend && npm run dev  # terminal 2 — Vite UI with hot reload, proxying /items /chat /photos
```

The map ships Light / Dark / Simulation (endless grid + bloom point cloud) via the topbar segmented control. `?dev=1` reveals the Dev tools (load small/large/mega demo datasets).

Registering the MCP server below is optional — ingestion (see below) now goes through the web
upload page instead, so it works with any vision-capable chatbot, not just Claude Desktop. Skip
this step unless you specifically want `save_box`/`get_box` available as Claude Desktop tools.

Register the MCP server in Claude Desktop (`claude_desktop_config.json`):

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

## Ingestion

To catalog a box, open `http://localhost:47821/?upload=1` (once the app is running):

1. Enter the box ID and location, and drop in the location/contents photos, then click Upload —
   this writes the photos into `inbox/{BOX_ID}/` with the naming convention
   [`docs/INGESTION_PROMPT.md`](docs/INGESTION_PROMPT.md) expects.
2. Click "Copy ingestion prompt" and paste it into any chatbot that can look at photos, then
   show it the same photos. Claude Desktop is the recommended one, but this doesn't require it
   or any special tool access — plain ChatGPT, Gemini, etc. all work the same way.
3. Review the item list the chatbot proposes; once it looks right, ask it for the final JSON
   block.
4. Paste that JSON into the "Items JSON" box on the same upload page and click Save — this
   writes straight to `stash.db`, no MCP tool call involved.

The upload page never calls an AI itself — steps 2 and 3 (the actual vision analysis) always
happen in your chatbot of choice; the page only handles the file drop and the final save.

![Upload flow: photos in, items JSON out](docs/demo-upload.png)

## Query

The query UI is a Vite/React frontend served by the same FastAPI process as the API. Build it
once, then just run the backend:

```bash
cd frontend
npm install
npm run build
cd ..
uv run web_app.py
```

Open `http://localhost:47821`. On startup, the app warms up its 3D projection in the background.
The map loads populated with your whole inventory before you type anything; ask a question in the
chat panel (multi-turn — it's a conversation, not a single yes/no query) and it plots the query,
draws lines to whatever made the token-budget fill, and types the answer in. A 3-state segmented
control in the topbar switches between Light (default), Dark, and Simulation — a third,
purely-cosmetic theme with an endless glowing floor grid and a bloom-lit point cloud.

![3D inventory map, dark theme](docs/demo-map-dark.png)

![Simulation theme: rotating the glowing grid (8 frames, 0.5s each)](docs/demo-sim.gif)

Re-run `npm run build` after changing anything under `frontend/` — `web_app.py` serves
whatever is in `frontend/dist` and does not rebuild it for you. If `frontend/dist` doesn't
exist yet, the backend still boots (API-only, no `/`).

### Demo mode

To share the app with others using your API keys (with rate limiting to prevent abuse), add
`demo_mode: true` to your `config.yaml` (or `DEMO_MODE=true` + `HOSTED=true` + `PORT=8000`
to bind `0.0.0.0` and serve the built frontend publicly):

```yaml
demo_mode: true
```

When enabled, the app enforces per-browser rate limits on the `/chat` endpoint (cookie
`stash_vid`, 10 queries per hour and 50 per day, falling back to IP). This lets you demo the
app without giving away unrestricted API access.

### Frontend development

For iterating on the UI with hot reload, run the backend and the Vite dev server side by side:

```bash
uv run web_app.py           # terminal 1 — API on 127.0.0.1:47821
cd frontend && npm run dev  # terminal 2 — UI on a Vite port, proxying /items, /chat, /photos
```

## Structure

```
stash/db.py          Data layer: SQLite + sqlite-vec embeddings, rate limits, save_box
stash/projection.py  Embeddings -> 3D positions (PCA/UMAP) for the map
stash/clustering.py  Emergent clusters over the raw vectors, for colorMode: "cluster"
mcp_server.py         MCP server exposing save_box and get_box as Claude Desktop tools
web_app.py             FastAPI query server: multi-turn /chat (SSE), /items, /save-items,
                        and the built frontend
frontend/              Vite/React query UI — 3D projector (real PBR shading, an MST connecting
                        every item), multi-turn ChatPanel, light/dark/Simulation theme
frontend/dist/          Built frontend (generated by `npm run build`, gitignored)
docs/INGESTION_PROMPT.md  System prompt to paste into Claude Desktop for inventory sessions
demo/                  Demo inventories and seed scripts (python -m demo.demo_seed)
pyproject.toml/uv.lock Python dependencies (uv-managed; requirements.txt kept for reference)
config.yaml            Your keys (gitignored) — see config.yaml.example
stash.db               SQLite database (created on first run, gitignored)
inbox/                 Drop box photos here before ingestion sessions
photos/                 Saved box photos (referenced in DB, gitignored)
```

## Limits

- Single-user local tool at heart; hosted mode shares one inventory with per-browser chat limits.
- Embeddings are 1536-dim OpenAI-compatible vectors; changing models requires a fresh DB.
- Cold start can take seconds on first projection (UMAP import + fit); the UI polls `/projection-status` meanwhile.

MIT License — built by notnotnotnoone.
