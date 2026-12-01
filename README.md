# Stash

Personal AI inventory for storage boxes. Catalog what's in each box with Claude Desktop; query
it through a 3D map of your inventory in a web app.

## Quick Start

One command to try it out:

```bash
uv run web_app.py
```

This will:
- Auto-seed demo inventory data (no API key needed)
- Auto-build the frontend if needed
- Open your browser to http://localhost:47821

You can immediately browse the 3D map and see your inventory.

**To enable AI chat** (ask questions in natural language), you need a free Groq API key:

1. Sign up at https://console.groq.com (free, no credit card)
2. Go to API Keys → Create API Key
3. Set it as an environment variable:
   ```bash
   export GROQ_API_KEY=gsk_...
   ```
4. Restart the app: `uv run web_app.py`

That's it. Groq's free tier (6,000 tokens/minute) is plenty for personal use.

## Full Setup

For ingestion (adding your own boxes via Claude Desktop):

```bash
uv sync
```

Create `config.yaml` (gitignored) at the repo root:

```yaml
# Required for AI chat
groq_api_key: gsk-your-groq-key-here

# Optional: OpenAI key for embeddings (only needed if you're adding your own inventory)
# If you skip this, you can only use the demo data
openai_api_key: sk-your-openai-key-here
```

Or use environment variables (they take precedence):

```bash
export GROQ_API_KEY=gsk_...
export OPENAI_API_KEY=sk-...  # optional, only for ingestion
```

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

Re-run `npm run build` after changing anything under `frontend/` — `web_app.py` serves
whatever is in `frontend/dist` and does not rebuild it for you. If `frontend/dist` doesn't
exist yet, the backend still boots (API-only, no `/`).

### Demo mode

To share the app with others using your API keys (with rate limiting to prevent abuse), add
`demo_mode: true` to your `config.yaml`:

```yaml
demo_mode: true
```

When enabled, the app enforces per-IP rate limits on the `/chat` endpoint: 10 queries per hour
and 50 queries per day. This lets you demo the app without giving away unrestricted API access.

### Frontend development

For iterating on the UI with hot reload, run the backend and the Vite dev server side by side:

```bash
uv run web_app.py           # terminal 1 — API on 127.0.0.1:47821
cd frontend && npm run dev  # terminal 2 — UI on a Vite port, proxying /items, /chat, /photos
```

## Structure

```
stash/db.py          Data layer: SQLite + sqlite-vec embeddings, save_box, get_box
stash/projection.py  Embeddings -> 3D positions (PCA/UMAP) for the map
stash/clustering.py  Emergent clusters over the raw vectors, for colorMode: "cluster"
mcp_server.py         MCP server exposing save_box and get_box as Claude Desktop tools
web_app.py             FastAPI query server: multi-turn /chat, FlexRouter reasoning, and the
                        built frontend
frontend/              Vite/React query UI — 3D projector (real PBR shading, an MST connecting
                        every item), multi-turn ChatPanel, light/dark/Simulation theme
frontend/dist/          Built frontend (generated by `npm run build`, gitignored)
docs/INGESTION_PROMPT.md  System prompt to paste into Claude Desktop for inventory sessions
demo/                  Demo inventories and seed scripts (python -m demo.demo_seed)
pyproject.toml/uv.lock Python dependencies (uv-managed; requirements.txt kept for reference)
config.yaml            openai_api_key + flexrouter_config (gitignored, not in env vars)
stash.db               SQLite database (created on first run, gitignored)
inbox/                 Drop box photos here before ingestion sessions
photos/                 Saved box photos (referenced in DB, gitignored)
```
