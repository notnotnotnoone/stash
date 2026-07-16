# Stash

Personal AI inventory for storage boxes. Catalog what's in each box with Claude Desktop; query by voice or text in a mobile web app.

## Setup

```bash
pip install -r requirements.txt
```

Set your OpenAI API key:

```bash
export OPENAI_API_KEY=sk-...
```

Optionally, set the FlexRouter config path (defaults to `C:/projects/router/flexrouter.yaml`):

```bash
export FLEXROUTER_CONFIG=/path/to/your/flexrouter.yaml
```

Register the MCP server in Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "stash": {
      "command": "python",
      "args": ["C:/projects/boxes/mcp_server.py"]
    }
  }
}
```

## Ingestion

To catalog a box:

1. Drop photos into `C:\projects\boxes\inbox\{BOX_ID}\`:
   - `location.jpg` — box in its spot
   - `contents.jpg` — box contents (add `_1`, `_2` suffixes for multiple shots)
2. Open Claude Desktop
3. Paste the contents of `INGESTION_PROMPT.md` into the system prompt field
4. Start a new conversation — Claude will ask which box to inventory
5. Show it the photos; review the item list; confirm to save

## Query

Start the web app:

```bash
python web_app.py
```

Open `http://<your-machine-ip>:8000` on your phone or browser.

Type or dictate a question like "do I have a camping stove?" and get an AI answer with the box location and photo.

## Structure

```
stash/db.py          Data layer: SQLite + sqlite-vec embeddings, save_box, get_box
mcp_server.py        MCP server exposing save_box and get_box as Claude Desktop tools
web_app.py           FastAPI query server: semantic search + FlexRouter LLM reasoning
static/index.html    Mobile-friendly query UI
INGESTION_PROMPT.md  System prompt to paste into Claude Desktop for inventory sessions
requirements.txt     Python dependencies
stash.db             SQLite database (created on first run, gitignored)
inbox/               Drop box photos here before ingestion sessions
photos/              Saved box photos (referenced in DB, gitignored)
```
