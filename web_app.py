"""Stash query web app — FastAPI server with token-budget fill, multi-turn chat, and
FlexRouter reasoning.

v2 replaced top-k vector retrieval with a token-budget fill: rather than handing the model
5 "nearest" candidates (a design that measurably buries the right answer — see budget_fill),
it hands over every item that fits in TOKEN_BUDGET tokens, nearest-first, and lets the model
make every judgment.

v3 replaces the single-shot yes/no `/search` endpoint with multi-turn `/chat`: the model can
now give open-ended answers ("what am I missing"), not just yes/no, while keeping the same
grounding discipline — it must still name a real candidate to claim the user owns something.
Every turn re-runs the embed/fill/project pipeline against the LATEST message only; prior
turns ride along unchanged (see the candidate re-injection rule in
.superpowers/sdd/v3-contract.md).
"""

import asyncio
import json
import logging
import os
import shutil
import struct
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Literal

import numpy as np
import tiktoken
from fastapi import FastAPI, File, Form, UploadFile, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from demo import demo_seed, demo_seed_large, demo_seed_mega
import stash.db
from stash.db import connect
from stash.config import get as cfg
from stash.clustering import cluster_items
from stash.projection import project_items, project_query

# Optional: FlexRouter for advanced multi-provider routing
try:
    from flexrouter import (
        AttemptEvent,
        AttemptFailedEvent,
        DeltaEvent,
        DoneEvent,
        FlexRouter,
        RouterBusy,
    )
    HAS_FLEXROUTER = True
except ImportError:
    HAS_FLEXROUTER = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("stash.web_app")

app = FastAPI(title="Stash")

BASE_DIR = Path(__file__).parent
INBOX_DIR = BASE_DIR / "inbox"
PHOTOS_DIR = BASE_DIR / "photos"
DIST = BASE_DIR / "frontend" / "dist"
DIST_OLD = BASE_DIR / "frontend" / "dist-old"

TOKEN_BUDGET = 4000
FALLBACK_TOKEN_BUDGET = TOKEN_BUDGET  # the old fixed size — used as the safe second attempt
                                       # when the dynamically-sized first attempt is refused
RESERVED_REPLY_TOKENS = 1000  # flat backstop reserve for the model's own reply; SYSTEM_PROMPT
                               # (see below) instructs concise answers so this rarely gets used

# Loose noise prefilter only — NOT a yes/no gate. Measured: "do I own a kayak?" nearest hit
# was 1.27; real matches sit at 0.62-1.04. This exists only to keep absurd hits out of the
# model's context, never to decide ownership.
DISTANCE_PREFILTER = 1.2

# A tag group whose completion would push total tokens more than this far past TOKEN_BUDGET
# is left incomplete rather than let the fill grow unbounded.
GROUP_OVERAGE_TOLERANCE = 0.2

TOKEN_ENCODING = "cl100k_base"


# Set to False by the test suite (see tests/test_web_app.py's autouse
# _disable_projection_warmup fixture). Every test that builds a TestClient
# runs this same startup handler, and a real background thread calling the
# real get_projection() would race whatever project_items/cluster_items/
# _all_item_vectors patches that specific test has active — proven: it
# silently inflated mock call-counts in the cache tests and flipped the
# idle/ready race in the projection-status test before this flag existed.
# Production always leaves this True.
_ENABLE_STARTUP_WARMUP = True


@app.on_event("startup")
async def startup():
    Path("photos").mkdir(exist_ok=True)
    INBOX_DIR.mkdir(exist_ok=True)
    stash.db.init_db()

    if stash.db.is_empty():
        logger.info("Empty database detected, seeding demo data...")
        demo_seed.main()
        logger.info("Demo data seeded successfully")

    # Auto-build frontend if missing
    frontend_dist = BASE_DIR / "frontend" / "dist"
    frontend_src = BASE_DIR / "frontend" / "src"
    if not frontend_dist.exists() and frontend_src.exists():
        logger.info("Frontend not built, building now...")
        import subprocess
        try:
            subprocess.run(
                ["npm", "install"],
                cwd=BASE_DIR / "frontend",
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["npm", "run", "build"],
                cwd=BASE_DIR / "frontend",
                check=True,
                capture_output=True,
            )
            logger.info("Frontend built successfully")
        except subprocess.CalledProcessError as e:
            logger.error(f"Frontend build failed: {e.stderr.decode()}")
        except FileNotFoundError:
            logger.error("npm not found. Install Node.js to build the frontend.")

    if _ENABLE_STARTUP_WARMUP:
        def _warm_up_projection():
            try:
                get_projection()
            except Exception:
                # Never let a warm-up failure crash the server or block startup —
                # the first real request just pays the cost itself, same as
                # before this plan existed.
                logger.exception("projection warm-up failed; first real request will retry")

        threading.Thread(target=_warm_up_projection, daemon=True, name="projection-warmup").start()

    # Auto-open browser
    def _open_browser():
        import time
        time.sleep(1.5)  # Wait for server to start
        import webbrowser
        webbrowser.open("http://localhost:47821")
    
    threading.Thread(target=_open_browser, daemon=True, name="browser-open").start()

# Mount static and photos directories
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/photos", StaticFiles(directory="photos"), name="photos")

# Initialize LLM client (supports Groq or OpenAI directly, or FlexRouter for advanced routing)
llm_client = None
llm_provider = None

# Try FlexRouter first (if configured)
if HAS_FLEXROUTER:
    try:
        flexrouter_config = cfg("flexrouter_config", default=None)
        if flexrouter_config:
            router = FlexRouter(flexrouter_config)
            llm_client = router
            llm_provider = "flexrouter"
            logger.info("Using FlexRouter for LLM")
    except Exception as e:
        logger.warning(f"FlexRouter initialization failed: {e}")

# Fall back to direct Groq or OpenAI
if llm_client is None:
    groq_key = cfg("groq_api_key", default=None) or os.environ.get("GROQ_API_KEY")
    openai_key = cfg("openai_api_key", default=None) or os.environ.get("OPENAI_API_KEY")
    
    if groq_key:
        import openai
        llm_client = openai.OpenAI(
            api_key=groq_key,
            base_url="https://api.groq.com/openai/v1",
        )
        llm_provider = "groq"
        logger.info("Using Groq for LLM")
    elif openai_key:
        import openai
        llm_client = openai.OpenAI(api_key=openai_key)
        llm_provider = "openai"
        logger.info("Using OpenAI for LLM")
    else:
        logger.warning("No LLM provider configured. AI chat disabled.")

SYSTEM_PROMPT = (
    "You are an inventory assistant for Stash, a catalogue of physical storage boxes.\n"
    "\n"
    "Answer using only the candidates listed below and the conversation so far. Never assert "
    "that the user owns something unless you can name a specific candidate line that actually "
    "matches it — owning something merely adjacent or similar does not count (a box of screws "
    "is not a screwdriver, a phone case is not a phone). If a question asks what's missing, "
    "compares items, or asks for a summary, ground the answer in what is and is not listed "
    "below — name real gaps, never invent items that aren't there. Do not hedge toward a "
    "positive claim just to be helpful.\n"
    "\n"
    "Each candidate line ends with a similarity distance (d=...). Distance is evidence, not "
    "proof: a close distance means the item's recorded description resembles the query in "
    "wording, not that it is the item. A far distance doesn't rule an item out either. Judge "
    "each item on its actual name, tags, and attributes — not on the number.\n"
    "\n"
    "Weigh the user's remembered details by how reliably people actually recall them. People "
    "misremember *which* mark, stain, or damage an item has constantly, but they essentially "
    "never misremember colour or basic category. So an item that matches on category and "
    "colour but has a different kind of damage than described is still a plausible match worth "
    "surfacing to the user — while an item with the same damage but a different colour than "
    "described is probably not theirs. When this kind of reasoning drives your answer, say so "
    "briefly.\n"
    "\n"
    "When you name a match, give the box ID and location.\n"
    "\n"
    "Write like you're talking to the person, not filing a report: plain sentences, no markdown "
    "headers, no bold text, no nested bullet sections grouped by category. If you're listing "
    "several items, a simple line per item (name, box ID, location) is fine — but skip the "
    "asterisks, bold labels, and section titles. Read like a helpful person texting back an "
    "answer, not a formatted document.\n"
    "\n"
    "Favor fuller, multi-paragraph answers — even a yes/no question is usually worth expanding "
    "on, not just confirmed. Use the extra room to explain your reasoning, mention nearby or "
    "related items the user might also want to know about, or flag anything uncertain. For "
    "example, instead of 'Yes, it's in GARAGE-04,' write something like: 'Yes — your jack o "
    "lantern is in GARAGE-04, section 20. While I was looking I also noticed a glow stick party "
    "pack in GARAGE-01 and an inflatable yard ghost in GARAGE-03, in case those are part of the "
    "same Halloween haul.' Or for a missing-item question, instead of 'No candy bowls found,' "
    "write something like: 'I don't see a candy bowl anywhere in the listed boxes. You do have a "
    "plastic pumpkin candy bucket in SHED-02 and a couple of trick-or-treat bags in "
    "STORAGEUNIT-08 and BASEMENT-05, so if any of those could stand in for a bowl, that's where "
    "they'd be.' Keep expanding this way whenever there's real, grounded detail to add — just "
    "don't pad with filler or repeat yourself.\n"
)

MATCHED_ITEMS_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "matched_items",
        "schema": {
            "type": "object",
            "properties": {
                "item_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["item_ids"],
            "additionalProperties": False,
        },
    },
}

CLASSIFY_PROMPT = (
    "Below are candidate items (each starting with its id) and an answer that was already "
    "given about them. Return the ids of every candidate the answer actually names or "
    "asserts something about. If the answer names nothing from the candidates, return an "
    "empty list. Do not include ids the answer doesn't actually discuss.\n\n"
    "Candidates:\n{candidates}\n\nAnswer:\n{answer}"
)


def _fmt_conf(confidence: float) -> str:
    """0.98 -> '.98'. Confidences are always < 1.0, so the leading zero is dead weight."""
    return f"{confidence:.2f}"[1:]


def serialize_item(item: dict) -> str:
    """One compact line per item — this is what the model reads.

    Includes every attribute, including those below the embedding confidence gate: the gate
    shapes the vector, not what the model is allowed to read.
    """
    tags = item.get("tags") or []
    attributes = item.get("attributes") or []
    tags_str = " ".join(f"{t['tag']}({_fmt_conf(t['confidence'])})" for t in tags)
    attrs_str = ", ".join(
        f"{a['key']}: {a['value']}({_fmt_conf(a['confidence'])})" for a in attributes
    )
    distance = item.get("distance", 0.0)
    return (
        f"id={item['id']} | {item['name']} | {item['box_id']} | {item['location']} | "
        f"tags: {tags_str} | {attrs_str} | d={distance:.2f}"
    )


def _knn_all(query_vec: list[float]) -> list[dict]:
    """Every item, nearest-first, as full dicts with a 'distance' key. The one DB round trip."""
    conn = connect()
    try:
        total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if total == 0:
            return []
        blob = struct.pack(f"{len(query_vec)}f", *query_vec)
        rows = conn.execute(
            """
            SELECT i.*, e.distance
            FROM item_embeddings e
            JOIN items i ON i.id = e.rowid
            WHERE e.embedding MATCH ?
              AND k = ?
            ORDER BY e.distance
            """,
            (blob, total),
        ).fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        it = dict(row)
        it["tags"] = json.loads(it["tags"]) if it.get("tags") else []
        it["attributes"] = json.loads(it["attributes"]) if it.get("attributes") else []
        if it.get("location_photo") == "":
            it["location_photo"] = None
        if it.get("contents_photo") == "":
            it["contents_photo"] = None
        items.append(it)
    return items


def _all_item_vectors() -> tuple[list[int], np.ndarray]:
    """Every item's raw embedding, id-ordered, for stash.projection.project_items."""
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT rowid, vec_to_json(embedding) AS vec_json FROM item_embeddings ORDER BY rowid"
        ).fetchall()
    finally:
        conn.close()
    ids = [row["rowid"] for row in rows]
    vectors = np.array([json.loads(row["vec_json"]) for row in rows], dtype=np.float32)
    return ids, vectors


def _all_items() -> list[dict]:
    """Every item, id-ordered, as full dicts. Used by GET /items — no KNN, no distance."""
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        it = dict(row)
        it["tags"] = json.loads(it["tags"]) if it.get("tags") else []
        it["attributes"] = json.loads(it["attributes"]) if it.get("attributes") else []
        items.append(it)
    return items


# {"fingerprint": (count, max_id), "ids": [...], "positions": ndarray, "meta": {...},
#  "clusters": [...]}. Populated and read only through get_projection(). Not a per-request
# cache: it lives for the process's lifetime, which is exactly the fix — project_items() (and,
# at >=100 items, the UMAP fit it runs) used to refit on every /chat call.
_projection_cache: dict | None = None

# Stage strings for the polled /projection-status endpoint (see Task 2's
# frontend) — coarse-grained (import-vs-fit isn't distinguished live; that
# level of detail only shows up in the log line _refit_projection emits,
# via meta["import_ms"]/meta["fit_ms"]).
STAGE_IDLE = "idle"
STAGE_READING_INVENTORY = "reading_inventory"
STAGE_COMPUTING_LAYOUT = "computing_layout"
STAGE_GROUPING_ITEMS = "grouping_items"
STAGE_READY = "ready"

_projection_stage = STAGE_IDLE
# Guards the check-and-refit section of get_projection(). Without this, the
# startup warm-up thread and a real request racing in at the same moment could
# both see "no cache yet" and both trigger a redundant, racing fit — this lock
# makes the second caller wait for the first's result instead.
_projection_lock = threading.Lock()


def _db_fingerprint() -> tuple[int, int]:
    """(item count, max item id) — a ~1ms staleness check for the projection cache.

    Not full change-tracking: save_box deletes+reinserts rows for a box, so max_id moves on
    any real edit, but a hypothetical edit that touched neither row count nor max id would be
    missed. This is a single-user local tool; that gap isn't worth building change-tracking
    for.
    """
    conn = connect()
    try:
        row = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM items").fetchone()
    finally:
        conn.close()
    return (row[0], row[1])


def _refit_projection(fingerprint: tuple[int, int]) -> dict:
    """Fetch vectors, fit positions + clusters over the whole inventory, and cache them.

    Only ever called with _projection_lock held (see get_projection). Updates
    _projection_stage as it goes, for GET /projection-status to report, and
    logs a stage-by-stage timing breakdown once the fit that most needs
    explaining (the UMAP path) completes — see
    docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md for
    why this exists: a cold start here has measured 17-79 seconds, almost
    entirely one-time JIT compilation on `import umap`, and there was
    previously no way to see that breakdown outside an ad-hoc investigation.
    """
    global _projection_cache, _projection_stage
    t_total = time.perf_counter()

    _projection_stage = STAGE_READING_INVENTORY
    t0 = time.perf_counter()
    ids, vectors = _all_item_vectors()
    db_fetch_ms = _elapsed_ms(t0)

    _projection_stage = STAGE_COMPUTING_LAYOUT
    positions, meta = project_items(vectors)

    _projection_stage = STAGE_GROUPING_ITEMS
    t0 = time.perf_counter()
    clusters = cluster_items(vectors)
    cluster_ms = _elapsed_ms(t0)

    logger.info(
        "projection cold-start: db_fetch=%.0fms import_umap=%.0fms fit=%.0fms cluster=%.0fms "
        "total=%.0fms (%d items, %s)",
        db_fetch_ms, meta.get("import_ms", 0.0), meta.get("fit_ms", 0.0), cluster_ms,
        _elapsed_ms(t_total), meta["n_items"], meta["method"],
    )

    _projection_cache = {
        "fingerprint": fingerprint,
        "ids": ids,
        "positions": positions,
        "meta": meta,
        "clusters": clusters,
    }
    _projection_stage = STAGE_READY
    return _projection_cache


def get_projection() -> dict:
    """Cached {ids, positions, meta, clusters, hit} for the whole inventory.

    Refits only when _db_fingerprint() has changed since the last call — otherwise returns the
    cached positions/meta/clusters untouched. Both /chat and GET /items go through this;
    neither calls project_items or cluster_items directly.

    Why a fingerprint rather than stash.projection.invalidate(): the MCP server that writes
    items runs in a different process from this web app, so an in-process invalidate() would
    never be seen here. A DB fingerprint checked per request is correct across processes.
    invalidate() is left alone for tests to use directly.

    "hit" tells callers whether this call paid for a refit, so the /chat pipeline can report
    it honestly (a UMAP refit at >=100 items takes seconds; a cache hit is ~1ms).

    Locked only on the refit path — a cache hit (the common case) never takes
    _projection_lock, so warm-cache calls pay no new overhead. The re-check
    inside the lock matters: two callers can both fail the first (unlocked)
    check at nearly the same moment (e.g. the startup warm-up thread racing a
    real request), and without re-checking after acquiring the lock, both
    would redundantly refit instead of the second one reusing the first's
    result.
    """
    fingerprint = _db_fingerprint()
    if _projection_cache is not None and _projection_cache["fingerprint"] == fingerprint:
        return {**_projection_cache, "hit": True}
    with _projection_lock:
        if _projection_cache is not None and _projection_cache["fingerprint"] == fingerprint:
            return {**_projection_cache, "hit": True}
        return {**_refit_projection(fingerprint), "hit": False}


def _fill_from_items(
    all_items: list[dict], token_budget: int | None = None
) -> tuple[list[dict], dict]:
    """The budget-fill algorithm over an already-fetched item list. See budget_fill.

    token_budget defaults to the fixed TOKEN_BUDGET constant, but callers that have computed
    a per-turn dynamic budget (see _dynamic_token_budget) pass that instead.
    """
    if token_budget is None:
        token_budget = TOKEN_BUDGET

    considered = len(all_items)
    by_distance = sorted(all_items, key=lambda it: it["distance"])

    # Step 2: loose noise prefilter (not a yes/no gate).
    candidates = [it for it in by_distance if it["distance"] <= DISTANCE_PREFILTER]

    enc = tiktoken.get_encoding(TOKEN_ENCODING)
    token_cache: dict[int, int] = {}

    def token_count(item: dict) -> int:
        if item["id"] not in token_cache:
            token_cache[item["id"]] = len(enc.encode(serialize_item(item)))
        return token_cache[item["id"]]

    # Step 3: walk the sorted list, filling the budget.
    filled: list[dict] = []
    filled_ids: set = set()
    tokens = 0
    for item in candidates:
        t = token_count(item)
        if tokens + t > token_budget:
            break
        filled.append(item)
        filled_ids.add(item["id"])
        tokens += t

    # Step 4: never split a tag group — completion pass over the (prefiltered) candidate pool.
    truncated_groups: list[str] = []
    tag_members: dict[str, list[dict]] = defaultdict(list)
    for item in candidates:
        for tag in item.get("tags") or []:
            tag_members[tag["tag"]].append(item)

    for tag_name, members in tag_members.items():
        member_ids = {m["id"] for m in members}
        if not (member_ids & filled_ids):
            continue  # this tag has no foothold in the fill; leave it alone
        missing = [m for m in members if m["id"] not in filled_ids]
        if not missing:
            continue
        added = sum(token_count(m) for m in missing)
        if tokens + added <= token_budget * (1 + GROUP_OVERAGE_TOLERANCE):
            for m in missing:
                filled.append(m)
                filled_ids.add(m["id"])
                tokens += token_count(m)
        else:
            truncated_groups.append(tag_name)

    filled.sort(key=lambda it: it["distance"])

    stats = {
        "considered": considered,
        "filled": len(filled),
        "tokens": tokens,
        "truncated_groups": truncated_groups,
    }
    return filled, stats


def budget_fill(query_vec: list[float], token_budget: int | None = None) -> tuple[list[dict], dict]:
    """KNN over all items, nearest-first, filling token_budget (defaults to TOKEN_BUDGET).

    -> (items, stats). items are full rows, nearest-first, filling token_budget.
    stats = {"considered": int, "filled": int, "tokens": int, "truncated_groups": [str]}
    """
    if token_budget is None:
        token_budget = TOKEN_BUDGET
    return _fill_from_items(_knn_all(query_vec), token_budget=token_budget)


def _history_tokens(system_msg: dict, history_msgs: list[dict]) -> int:
    """Exact token cost of the system prompt plus every prior turn already in the
    conversation — measured directly (the real text is already in hand), not estimated.
    Reserved off the top of a turn's available room before any items get considered, so a
    long-running conversation never loses earlier turns to make room for the item basket."""
    enc = tiktoken.get_encoding(TOKEN_ENCODING)
    return sum(len(enc.encode(m["content"])) for m in [system_msg, *history_msgs])


def _inventory_ceiling() -> int:
    """Enough tokens to hold the entire current inventory — the upper bound on how big a
    turn's item basket should ever grow, even on a minute with unlimited spare capacity.
    Cheap: token_count (stash.db.save_box) is measured once per item at save time, so this
    is just an aggregate SUM, not a re-tokenize of every item on every turn."""
    conn = connect()
    try:
        row = conn.execute("SELECT COALESCE(SUM(token_count), 0) FROM items").fetchone()
        return row[0]
    finally:
        conn.close()


def _dynamic_token_budget(system_msg: dict, history_msgs: list[dict]) -> int:
    """This turn's item-basket budget. For FlexRouter, uses actual capacity. For direct
    Groq/OpenAI, uses a fixed budget (Groq's free tier is 6k TPM, so 4k is safe).
    """
    if llm_provider == "flexrouter":
        try:
            capacity = llm_client.remaining_capacity(tier="default")
            tpm_remaining = min(v["tpm_remaining"] for v in capacity.values())
            available = tpm_remaining - _history_tokens(system_msg, history_msgs) - RESERVED_REPLY_TOKENS
            available = max(0, available)
            return min(available, _inventory_ceiling())
        except Exception as exc:
            logger.warning("remaining_capacity unavailable (%s), using a fixed token budget", exc)
    
    return FALLBACK_TOKEN_BUDGET


def _elapsed_ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def _sse_frame(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _blank_done_event(answer: str, pipeline: list[dict] | None = None) -> dict:
    """Same payload _blank_response used to return directly as JSON, now tagged as a `done`
    SSE event so early-exit paths (empty query, empty inventory) use the exact same transport
    as every other /chat response. pipeline defaults to [] for the pre-pipeline empty-query
    guard, but callers past that point (e.g. an empty inventory) must pass their
    already-measured stages — see task 3 review finding (i): hardcoding [] here silently threw
    away real embed/fill timings."""
    return {
        "type": "done",
        "answer": answer,
        "query_xyz": [0.0, 0.0, 0.0],
        "geometry_nearest": None,
        "results": [],
        "pipeline": pipeline or [],
        "prompt_sent": "",
        "location_photo": None,
        "error": None,
        "matched_item_ids": [],
    }


def _serialize_results(
    all_items: list[dict], filled_ids: set, xyz_by_id: dict, cluster_by_id: dict
) -> list[dict]:
    return [
        {
            "id": it["id"],
            "name": it["name"],
            "box_id": it["box_id"],
            "location": it["location"],
            "tags": it.get("tags") or [],
            "attributes": it.get("attributes") or [],
            "distance": it["distance"],
            "xyz": xyz_by_id.get(it["id"], [0.0, 0.0, 0.0]),
            "cluster": cluster_by_id.get(it["id"]),
            "in_fill": it["id"] in filled_ids,
        }
        for it in all_items
    ]


def _parse_matched_item_ids(raw_content: str, valid_ids: set) -> list[int]:
    """Parse the classification call's forced-JSON reply into a list of item ids.

    On any parse or shape failure, falls back to [] rather than raising — this call's only
    job is producing the highlight signal; a failure here must never affect the answer
    text already determined by the main call. item_ids not present in valid_ids are
    dropped: the classification call should only ever cite ids from the candidates it was
    actually shown, so anything else is either a hallucination or stale and cannot be
    resolved on the projector.
    """
    try:
        parsed = json.loads(raw_content)
        raw_ids = parsed["item_ids"]
        if not isinstance(raw_ids, list):
            raise ValueError("malformed shape")
        return [i for i in raw_ids if isinstance(i, int) and i in valid_ids]
    except Exception:
        logger.warning(
            "matched_item_ids parse failed, falling back to no highlights: %r", raw_content[:200]
        )
        return []


def _build_user_message(query: str, filled: list[dict]) -> str:
    lines = [serialize_item(it) for it in filled]
    candidates_text = "\n".join(lines)
    return f'Query: "{query}"\n\nCandidates (nearest first):\n{candidates_text}'


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


class LoadDemoRequest(BaseModel):
    dataset: Literal["small", "large", "mega"]
    confirm: bool = False


_DEMO_DATASETS = {
    "small": demo_seed.BOXES,
    "large": demo_seed_large.BOXES,
    "mega": demo_seed_mega.BOXES,
}

# Polled by the Dev tools page while /dev/load-demo is in flight (the POST itself
# gives no feedback until it fully completes, which is minutes for mega). "stage"
# distinguishes the pre-embedding delete from actually embedding, since done=0
# during both. Reset at the start of every /dev/load-demo call.
_load_demo_progress = {"stage": "idle", "done": 0, "total": 0}


@app.get("/projection-status")
def projection_status() -> JSONResponse:
    """Lightweight polling target for the frontend's loading indicator (see
    ChatPanel-adjacent loading state in Projector.tsx) — reports what the
    warm-up/refit path is currently doing. Deliberately not full streaming:
    this is "is it still working, roughly what's it doing," not incremental
    data — a ~1s poll is the right weight for that.
    """
    item_count, max_id = _db_fingerprint()

    cache_state = {
        "has_cache": _projection_cache is not None,
        "is_ready": _projection_stage == STAGE_READY,
    }
    if _projection_cache:
        cache_state.update({
            "cached_item_count": _projection_cache["meta"]["n_items"],
            "cached_fingerprint": _projection_cache["fingerprint"],
            "projection_method": _projection_cache["meta"].get("method", "unknown"),
            "projection_import_ms": _projection_cache["meta"].get("import_ms"),
            "projection_fit_ms": _projection_cache["meta"].get("fit_ms"),
            "cluster_count": len(set(_projection_cache.get("clusters", []))),
        })

    return JSONResponse({
        "stage": _projection_stage,
        "current_inventory": {
            "item_count": item_count,
            "max_id": max_id,
        },
        "cache": cache_state,
        "stage_descriptions": {
            "idle": "No projection activity",
            "reading_inventory": "Fetching items from database",
            "computing_layout": "Computing 3D positions (UMAP fit + import)",
            "grouping_items": "Clustering items into groups",
            "ready": "Projection ready for queries",
        },
    })


@app.post("/ingest-upload")
async def ingest_upload(
    box_id: str = Form(default=""),
    location: UploadFile | None = File(None),
    contents: UploadFile | None = File(None),
    contents_1: UploadFile | None = File(None),
    contents_2: UploadFile | None = File(None),
    contents_3: UploadFile | None = File(None),
) -> JSONResponse:
    """Writes uploaded photos straight to inbox/{box_id}/ using the naming
    convention INGESTION_PROMPT.md expects. No DB write, no vision call --
    this only replaces the manual file-drop step; ingestion review still
    happens in Claude Desktop. See ANTI_CREEP.md's non-goals."""
    box_id = box_id.strip()
    if not box_id:
        return JSONResponse({"detail": "box_id is required"}, status_code=400)
    if "/" in box_id or "\\" in box_id or ".." in box_id:
        return JSONResponse({"detail": "box_id contains invalid characters"}, status_code=400)

    uploads = {
        "location": location,
        "contents": contents,
        "contents_1": contents_1,
        "contents_2": contents_2,
        "contents_3": contents_3,
    }
    provided = {name: f for name, f in uploads.items() if f is not None and f.filename}
    if not provided:
        return JSONResponse({"detail": "at least one photo file is required"}, status_code=400)

    box_dir = INBOX_DIR / box_id
    box_dir.mkdir(parents=True, exist_ok=True)

    saved_files = []
    for field_name, upload in provided.items():
        ext = Path(upload.filename).suffix or ".jpg"
        dest_name = f"{field_name}{ext}"
        dest_path = box_dir / dest_name
        dest_path.write_bytes(await upload.read())
        saved_files.append(dest_name)

    return JSONResponse({"box_id": box_id, "saved_files": saved_files})


class SaveItemsRequest(BaseModel):
    box_id: str
    location: str
    items: list[dict]
    location_photo: str | None = None
    contents_photo: str | None = None


@app.post("/save-items")
def save_items(body: SaveItemsRequest) -> JSONResponse:
    """Saves an item list pasted back from any vision-capable chatbot — not
    just Claude Desktop, and without needing MCP tool access. Moves the
    already-uploaded inbox photos into photos/ the same way mcp_server.py's
    save_box tool does, then writes to the DB directly."""
    box_id = body.box_id.strip()
    if not box_id:
        return JSONResponse({"detail": "box_id is required"}, status_code=400)
    if "/" in box_id or "\\" in box_id or ".." in box_id:
        return JSONResponse({"detail": "box_id contains invalid characters"}, status_code=400)
    if not body.items:
        return JSONResponse({"detail": "items is required"}, status_code=400)

    resolved_location_photo: str | None = None
    resolved_contents_photo: str | None = None

    if body.location_photo:
        src = INBOX_DIR / box_id / body.location_photo
        if src.exists():
            dest = PHOTOS_DIR / f"{box_id}_location{src.suffix}"
            shutil.move(str(src), str(dest))
            resolved_location_photo = str(dest)

    if body.contents_photo:
        src = INBOX_DIR / box_id / body.contents_photo
        if src.exists():
            dest = PHOTOS_DIR / f"{box_id}_contents{src.suffix}"
            shutil.move(str(src), str(dest))
            resolved_contents_photo = str(dest)

    try:
        result = stash.db.save_box(
            box_id,
            body.location,
            body.items,
            location_photo=resolved_location_photo,
            contents_photo=resolved_contents_photo,
        )
    except (ValueError, KeyError) as e:
        return JSONResponse({"detail": str(e)}, status_code=400)

    return JSONResponse(result)


@app.get("/ingestion-prompt")
def ingestion_prompt() -> Response:
    """Serves INGESTION_PROMPT.md's fenced prompt block as plain text, so the
    frontend's Copy button doesn't duplicate the prompt text at build time."""
    path = BASE_DIR / "docs" / "INGESTION_PROMPT.md"
    text = path.read_text(encoding="utf-8")
    fence_start = text.find("```\n")
    fence_end = text.find("```", fence_start + 4)
    if fence_start == -1 or fence_end == -1:
        return Response("INGESTION_PROMPT.md has no fenced prompt block", status_code=500)
    prompt_text = text[fence_start + 4 : fence_end]
    return Response(prompt_text, media_type="text/plain")


@app.post("/dev/load-demo")
def dev_load_demo(body: LoadDemoRequest) -> JSONResponse:
    """Dev-only reset-to-demo-data button's backend. Refuses to touch anything
    if real boxes already exist unless confirm=true -- the frontend only ever
    sends that after the user types DELETE (see ANTI_CREEP.md Part B
    guardrails). Never reachable from the normal query UI; the frontend gates
    this whole feature behind ?dev=1."""
    global _load_demo_progress

    current = stash.db.counts()
    if current["boxes"] > 0 and not body.confirm:
        return JSONResponse(
            {
                "detail": "Boxes already exist. Pass confirm=true to overwrite.",
                "boxes": current["boxes"],
                "items": current["items"],
            },
            status_code=409,
        )

    dataset = _DEMO_DATASETS[body.dataset]
    grand_total = sum(len(box["items"]) for box in dataset)
    _load_demo_progress = {"stage": "clearing", "done": 0, "total": grand_total}

    stash.db.clear_all()

    _load_demo_progress["stage"] = "embedding"

    def on_progress(done: int, total: int) -> None:
        _load_demo_progress["done"] = done
        _load_demo_progress["total"] = total

    try:
        result = stash.db.seed_boxes_batched(dataset, on_progress=on_progress)
    finally:
        _load_demo_progress["stage"] = "idle"
    return JSONResponse(result)


@app.get("/dev/load-demo-status")
def dev_load_demo_status() -> JSONResponse:
    """Lightweight polling target for the Dev tools page while /dev/load-demo is
    in flight — same shape of fix as GET /projection-status for the main page's
    cold-start indicator (see docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md)."""
    return JSONResponse(_load_demo_progress)


@app.get("/items")
def get_items() -> JSONResponse:
    """The whole inventory, positioned in 3D — the projector's initial state."""
    all_items = _all_items()
    if not all_items:
        return JSONResponse({"items": [], "boxes": [], "tags": [], "projection": None})

    proj = get_projection()
    xyz_by_id = {
        item_id: [float(x) for x in pos] for item_id, pos in zip(proj["ids"], proj["positions"])
    }
    cluster_by_id = dict(zip(proj["ids"], proj["clusters"]))

    boxes = sorted({it["box_id"] for it in all_items})
    tags = sorted({tag["tag"] for it in all_items for tag in it.get("tags") or []})

    items = [
        {
            "id": it["id"],
            "name": it["name"],
            "box_id": it["box_id"],
            "location": it["location"],
            "tags": it.get("tags") or [],
            "attributes": it.get("attributes") or [],
            # xyz is None — not [0, 0, 0] — for an item with no embedding row (an interrupted
            # ingest, a half-written box). Defaulting to the origin would render a phantom
            # point indistinguishable from an item that genuinely projects near the centre;
            # None lets the frontend skip it, and matches the cluster: None it already gets.
            "xyz": xyz_by_id.get(it["id"]),
            "cluster": cluster_by_id.get(it["id"]),
        }
        for it in all_items
    ]

    return JSONResponse({
        "items": items,
        "boxes": boxes,
        "tags": tags,
        "projection": proj["meta"],
    })


@app.post("/chat")
async def chat(request: Request, body: ChatRequest) -> StreamingResponse:
    """Embed the latest message, fill the token budget, reason over the whole conversation,
    but now streamed: retry-attempt progress and the answer text arrive as separate SSE frames
    instead of one blocking JSON body. See
    docs/superpowers/specs/2026-07-17-sse-streaming-retry-progress-design.md for the full event
    contract.

    The frontend owns history and resends the full transcript every call — this endpoint holds
    no session state. Every turn re-embeds and re-fills against the LATEST user message only;
    prior turns ride along as plain {role, content} pairs with no candidate dump re-attached, so
    token growth stays roughly linear in turn count rather than turn count x TOKEN_BUDGET.

    The item-basket size itself is computed fresh each turn (see _dynamic_token_budget) rather
    than using the fixed TOKEN_BUDGET directly — TOKEN_BUDGET now exists only as
    FALLBACK_TOKEN_BUDGET's value and as _fill_from_items'/budget_fill's default parameter.

    Every request ends in exactly one `done` or one `failed` frame — never silence, even on the
    early-exit paths below.
    """
    async def event_stream():
        # Assigned before anything else so `_fail`'s `_elapsed_ms(t0)` never NameErrors if the
        # outer backstop below fires early. Note this alone doesn't make the backstop airtight
        # for a raise in the two checks immediately below: `_fail` and `query` are themselves
        # bound later in this scope, so an exception before that point would still escape
        # unhandled. That's accepted as unreachable in practice (validated Pydantic input,
        # `.strip()`) — flagged here rather than left implicit.
        t0 = time.perf_counter()
        try:
            if not body.messages or body.messages[-1].role != "user":
                yield _sse_frame(_blank_done_event("Please enter a question."))
                return

            query = body.messages[-1].content.strip()
            if not query:
                yield _sse_frame(_blank_done_event("Please enter a question."))
                return

            # Rate limiting for demo mode
            demo_mode = cfg("demo_mode", default="false").lower() == "true"
            if demo_mode:
                client_ip = request.client.host if request.client else "unknown"
                allowed, message = stash.db.check_rate_limit(client_ip)
                if not allowed:
                    yield _sse_frame({"type": "failed", "error": message})
                    return

            # Check if LLM is configured
            if llm_client is None:
                yield _sse_frame({
                    "type": "failed",
                    "error": "LLM features not configured. Set GROQ_API_KEY environment variable or add groq_api_key to config.yaml to enable AI chat."
                })
                return

            pipeline = []

            system_msg = {"role": "system", "content": SYSTEM_PROMPT}
            # Prior turns ride along exactly as the client sent them — no candidate dump re-attached.
            history_msgs = [{"role": m.role, "content": m.content} for m in body.messages[:-1]]

            async def _fail(exc, log_msg, *log_args, stage="reason", error=(
                "I can't answer that right now — the reasoning model is unreachable. "
                "I won't guess from search distance alone."
            )):
                """Log an unrecoverable failure, record it in the pipeline, and yield the terminal
                `failed` SSE frame. Shared by every failure branch in event_stream — the reasoning
                stage's router failures and the pre-reason pipeline's outer safety net — so the frame
                shape and error text can't drift between them. `stage`/`error` let each caller
                customize the pipeline entry and user-facing message; only the log message otherwise
                differs per caller. Uses whatever `t0` was most recently set to, so the reported `ms`
                reflects elapsed time within the stage that actually failed."""
                logger.exception(log_msg, *log_args)
                pipeline.append({
                    "stage": stage,
                    "ms": _elapsed_ms(t0),
                    "detail": f"unreachable — {type(exc).__name__}: {exc}",
                })
                yield _sse_frame({"type": "failed", "error": error})

            try:
                t0 = time.perf_counter()
                query_vec = stash.db.embed(query)
                pipeline.append({
                    "stage": "embed",
                    "ms": _elapsed_ms(t0),
                    "detail": "text-embedding-3-small",
                })

                t0 = time.perf_counter()
                token_budget = _dynamic_token_budget(system_msg, history_msgs)
                all_items = _knn_all(query_vec)
                filled, stats = _fill_from_items(all_items, token_budget=token_budget)
                filled_ids = {it["id"] for it in filled}
                pipeline.append({
                    "stage": "fill",
                    "ms": _elapsed_ms(t0),
                    "detail": (
                        f"{stats['filled']} of {stats['considered']} items, {stats['tokens'] / 1000:.1f}k "
                        f"tok (budget {token_budget})"
                    ),
                })

                if not all_items:
                    yield _sse_frame(
                        _blank_done_event("I don't have anything in your inventory yet.", pipeline)
                    )
                    return

                geometry_nearest_item = min(all_items, key=lambda it: it["distance"])
                geometry_nearest = {
                    "name": geometry_nearest_item["name"],
                    "box_id": geometry_nearest_item["box_id"],
                    "distance": geometry_nearest_item["distance"],
                }

                # Positions for the projector UI, via the shared cache (see get_projection): refits
                # only when the DB changed since the last call, instead of every /chat re-running
                # PCA/UMAP.
                t0 = time.perf_counter()
                proj = get_projection()
                forced_refit = False
                try:
                    query_xyz = project_query(np.array(query_vec))
                except RuntimeError:
                    # Nothing fitted since the last invalidate() (e.g. a concurrent write raced us,
                    # or something outside this module dropped stash.projection's fitted model
                    # without our cache knowing) — force a fresh fit, bypassing our cache, and retry
                    # once. If this retry also fails, it propagates out to the outer except below,
                    # which turns it into a `failed` frame same as any other pre-reason failure.
                    forced_refit = True
                    proj = _refit_projection(_db_fingerprint())
                    query_xyz = project_query(np.array(query_vec))

                if forced_refit:
                    proj_detail = f"refit {proj['meta']['method']} (query retry), {proj['meta']['n_items']} items"
                elif proj["hit"]:
                    proj_detail = f"cached, {proj['meta']['n_items']} items"
                else:
                    proj_detail = f"refit {proj['meta']['method']}, {proj['meta']['n_items']} items"
                pipeline.append({"stage": "project", "ms": _elapsed_ms(t0), "detail": proj_detail})

                xyz_by_id = {
                    item_id: [float(x) for x in pos]
                    for item_id, pos in zip(proj["ids"], proj["positions"])
                }
                cluster_by_id = dict(zip(proj["ids"], proj["clusters"]))

                results = _serialize_results(all_items, filled_ids, xyz_by_id, cluster_by_id)
            except Exception as exc:
                # Safety net for the whole embed/fill/project/results section above, which runs
                # after StreamingResponse has already committed the 200 text/event-stream headers —
                # any uncaught exception here would otherwise kill the generator with no terminal
                # frame at all, leaving the frontend's turn stuck in streaming:true forever (see
                # docs/superpowers/plans/2026-07-17-sse-streaming-chat.md's "every request ends in
                # exactly one done or failed event" constraint). The inner project_query
                # RuntimeError/retry above is a separate, legitimate two-attempt retry for a specific
                # recoverable case (cache miss) and is left untouched; this only catches what's left
                # uncaught, including a second failure of that retry.
                async for frame in _fail(
                    exc,
                    "pre-reason pipeline failed for query %r",
                    query,
                    stage="pipeline",
                    error=(
                        "I hit an internal error preparing your answer. Please try again."
                    ),
                ):
                    yield frame
                return

            if not filled:
                # Nothing survived the noise prefilter. NO, free and instant — no LLM call.
                pipeline.append({"stage": "reason", "ms": 0, "detail": "skipped — empty fill"})
                yield _sse_frame({
                    "type": "done",
                    "answer": "No, I don't see that in your inventory.",
                    "query_xyz": [float(x) for x in query_xyz],
                    "geometry_nearest": geometry_nearest,
                    "results": results,
                    "pipeline": pipeline,
                    "prompt_sent": "",
                    "location_photo": None,
                    "error": None,
                    "matched_item_ids": [],
                })
                return

            prompt_sent = _build_user_message(query, filled)
            # Only the final user message (this turn's) gets prompt_sent (query + fill) as its content.
            final_user_msg = {"role": "user", "content": prompt_sent}
            llm_messages = [system_msg, *history_msgs, final_user_msg]

            t0 = time.perf_counter()
            answer_parts: list[str] = []
            model_detail = "unknown"

            async def _stream_direct(messages):
                """Stream from direct OpenAI/Groq API."""
                nonlocal model_detail
                try:
                    stream = await asyncio.to_thread(
                        lambda: llm_client.chat.completions.create(
                            model="llama-3.3-70b-versatile" if llm_provider == "groq" else "gpt-4o-mini",
                            messages=messages,
                            stream=True,
                        )
                    )
                    for chunk in stream:
                        if chunk.choices and chunk.choices[0].delta.content:
                            answer_parts.append(chunk.choices[0].delta.content)
                            yield _sse_frame({"type": "delta", "text": chunk.choices[0].delta.content})
                    model_detail = "llama-3.3-70b-versatile" if llm_provider == "groq" else "gpt-4o-mini"
                except Exception as e:
                    raise

            async def _stream_flexrouter(messages):
                """Stream from FlexRouter."""
                nonlocal model_detail
                async for event in llm_client.agenerate_stream(messages=messages, tier="default"):
                    if isinstance(event, AttemptEvent):
                        yield _sse_frame({
                            "type": "attempt",
                            "attempt": event.attempt,
                            "max_attempts": event.max_attempts,
                            "provider": event.provider,
                            "model": event.model,
                        })
                    elif isinstance(event, AttemptFailedEvent):
                        yield _sse_frame({
                            "type": "attempt_failed",
                            "attempt": event.attempt,
                            "max_attempts": event.max_attempts,
                            "provider": event.provider,
                            "model": event.model,
                            "reason": event.reason,
                        })
                    elif isinstance(event, DeltaEvent):
                        answer_parts.append(event.text)
                        yield _sse_frame({"type": "delta", "text": event.text})
                    elif isinstance(event, DoneEvent):
                        model_detail = (
                            event.result.get("model", "unknown")
                            if isinstance(event.result, dict) else "unknown"
                        )

            try:
                if llm_provider == "flexrouter":
                    async for frame in _stream_flexrouter(llm_messages):
                        yield frame
                else:
                    async for frame in _stream_direct(llm_messages):
                        yield frame
            except Exception as exc:
                async for frame in _fail(exc, "LLM call failed for query %r", query):
                    yield frame
                return

            answer = "".join(answer_parts)
            pipeline.append({"stage": "reason", "ms": _elapsed_ms(t0), "detail": model_detail})

            # A second, blocking call that asks which of the candidates the just-completed
            # answer actually names. Runs only on this success path.
            matched_item_ids: list[int] = []
            try:
                candidate_lines = "\n".join(serialize_item(it) for it in filled)
                classify_messages = [{
                    "role": "user",
                    "content": CLASSIFY_PROMPT.format(candidates=candidate_lines, answer=answer),
                }]
                
                if llm_provider == "flexrouter":
                    classify_response = await llm_client.agenerate(
                        messages=classify_messages,
                        tier="default",
                        response_format=MATCHED_ITEMS_RESPONSE_FORMAT,
                    )
                else:
                    classify_response = await asyncio.to_thread(
                        lambda: llm_client.chat.completions.create(
                            model="llama-3.3-70b-versatile" if llm_provider == "groq" else "gpt-4o-mini",
                            messages=classify_messages,
                            response_format=MATCHED_ITEMS_RESPONSE_FORMAT,
                        )
                    )
                
                raw_content = classify_response["choices"][0]["message"]["content"]
                matched_item_ids = _parse_matched_item_ids(raw_content, filled_ids)
            except Exception as exc:
                logger.warning("classification call failed, falling back to no highlights: %s", exc)
                matched_item_ids = []

            # The location photo is the UI's "here it is" — the whole payoff of a positive answer.
            # We only reach this point once something actually judged the candidates (a total
            # failure returns above, via the `failed` frame, without ever getting here) — so there
            # is always a real find to point at.
            location_photo = None
            photo_path = filled[0].get("location_photo")
            if photo_path and Path(BASE_DIR / photo_path).exists():
                location_photo = photo_path

            # Record usage for rate limiting in demo mode
            if demo_mode:
                client_ip = request.client.host if request.client else "unknown"
                stash.db.record_usage(client_ip)

            yield _sse_frame({
                "type": "done",
                "answer": answer,
                "query_xyz": [float(x) for x in query_xyz],
                "geometry_nearest": geometry_nearest,
                "results": results,
                "pipeline": pipeline,
                "prompt_sent": prompt_sent,
                "location_photo": location_photo,
                "error": None,
                "matched_item_ids": matched_item_ids,
            })
        except Exception as exc:
            # Backstop for the two remaining gaps identified in the second-round review: the
            # `_build_user_message` call on the main path (after the pipeline try/except above
            # closes, before the reasoning try/except opens) and the re-fill/re-serialize/
            # `_build_user_message` calls at the top of the RouterBusy fallback branch (before
            # its own inner try/except). Both run outside any narrower handler, so an exception
            # there would otherwise kill the generator with no terminal frame at all. This is a
            # true last resort: every other `except` above already calls `_fail(...)` and
            # `return`s on its own, so by the time control would reach here, either a frame was
            # already yielded and the generator already returned (never falling through to this
            # `except`), or nothing was caught below at all — this only fires for exceptions in
            # the previously-unguarded gaps themselves.
            async for frame in _fail(
                exc, "unhandled error in /chat event_stream for query %r", query
            ):
                yield frame
            return

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# Serve the built frontend, mounted last. Starlette matches routes in registration order, so a
# catch-all mount at "/" registered before /chat, /items, /photos, /static would swallow
# every one of them and the API would start returning the SPA's index.html instead of JSON
# (see test_static_mount_does_not_shadow_api_routes). Guarded on .exists() so the backend
# still boots — API-only — before a first `npm run build`.
#
# The frontend can be switched between new (default) and old (?ui=old) for comparison during development.
@app.get("/")
def serve_index(ui: str = Query("new")) -> FileResponse:
    dist = DIST_OLD if ui == "old" else DIST
    index_path = dist / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    # Fallback if neither exists
    return FileResponse(DIST / "index.html") if DIST.exists() else JSONResponse({"error": "frontend not built"}, status_code=500)

if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
if DIST_OLD.exists():
    app.mount("/", StaticFiles(directory=DIST_OLD, html=True), name="frontend-old")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=47821)
