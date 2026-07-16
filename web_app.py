"""Stash query web app — FastAPI server with semantic search and FlexRouter reasoning."""

import sqlite3
import struct
from pathlib import Path

import sqlite_vec
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import stash.db
from flexrouter import FlexRouter

app = FastAPI(title="Stash")

BASE_DIR = Path(__file__).parent


@app.on_event("startup")
async def startup():
    stash.db.init_db()

# Mount static and photos directories
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/photos", StaticFiles(directory="photos"), name="photos")

# FlexRouter instance — config path passed explicitly
router = FlexRouter("C:/projects/router/flexrouter.yaml")

DB_PATH = Path(__file__).parent / "stash.db"

SYSTEM_PROMPT = (
    "You are an inventory assistant. The user is asking about items stored in labeled boxes.\n"
    "Answer whether they own what they're looking for, which box it's in, and any useful context "
    "(e.g. other items in the same box).\n"
    "Be concise. If nothing matches, say so clearly."
)


def search_items(query: str, k: int = 5) -> list[dict]:
    """Embed query and run KNN search via sqlite-vec."""
    vec = stash.db.embed(query)
    blob = struct.pack(f"{len(vec)}f", *vec)

    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(
            """
            SELECT i.*, e.distance
            FROM item_embeddings e
            JOIN items i ON i.id = e.rowid
            WHERE e.embedding MATCH ?
              AND k = ?
            ORDER BY e.distance
            """,
            (blob, k),
        ).fetchall()
    finally:
        conn.close()

    return [dict(row) for row in rows]


class SearchRequest(BaseModel):
    query: str


@app.get("/")
def index() -> FileResponse:
    """Serve the main HTML UI."""
    return FileResponse("static/index.html")


@app.post("/search")
def search(body: SearchRequest) -> JSONResponse:
    """Embed query, KNN search, LLM reasoning, return answer + results."""
    query = body.query.strip()
    if not query:
        return JSONResponse({"answer": "Please enter a question.", "results": [], "location_photo": None})

    results = search_items(query)

    if not results:
        return JSONResponse({
            "answer": "I don't see anything like that in your inventory.",
            "results": [],
            "location_photo": None,
        })

    # Format candidates for LLM
    lines = []
    for i, r in enumerate(results, 1):
        category = r.get("category") or "unknown"
        confidence = r.get("confidence") or "unknown"
        lines.append(
            f"{i}. {r['name']} — box {r['box_id']}, {r['location']} ({category}, {confidence})"
        )
    candidates_text = "\n".join(lines)

    user_message = (
        f'Query: "{query}"\n\nInventory candidates:\n{candidates_text}'
    )

    system_msg = {"role": "system", "content": SYSTEM_PROMPT}
    user_msg = {"role": "user", "content": user_message}

    try:
        response = router.generate(messages=[system_msg, user_msg], tier="default")
        answer = response["choices"][0]["message"]["content"]
    except Exception:
        # Fallback: describe the top result as plain text
        top = results[0]
        answer = (
            f"Found: {top['name']} in box {top['box_id']}, {top['location']}."
        )

    top_result = results[0]
    photo_path = results[0].get("location_photo") if results else None
    if photo_path and not Path(BASE_DIR / photo_path).exists():
        photo_path = None
    location_photo = photo_path or None

    return JSONResponse({
        "answer": answer,
        "results": [
            {
                "name": r["name"],
                "box_id": r["box_id"],
                "location": r["location"],
                "location_photo": r.get("location_photo") or None,
                "category": r.get("category"),
                "confidence": r.get("confidence"),
            }
            for r in results
        ],
        "location_photo": location_photo,
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
