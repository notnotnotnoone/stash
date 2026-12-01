# Stash — Architecture

Stash is a personal AI inventory tool for physical storage boxes (attic, shed). It exists for
one core capability: **multi-turn conversation grounded in physical reality**. The user can ask
open-ended questions ("what am I missing?"), and Stash can explore their inventory conversationally.
But Stash never invents—it only names items that actually exist.

The interesting thing about Stash is what it *doesn't* do. It does not use embeddings to
retrieve. It has no top-k, no relevance threshold, no attribute filter. Those were all removed
deliberately, because measurement showed each one was a fix for a problem the previous one
created. Embeddings here are **the map you look at**; the LLM does **all** of the deciding.

**v3 replaces `/search` (single yes/no query) with `/chat` (multi-turn conversation).** Every
turn embeds and fills only the latest user message; prior turns ride along without re-processing,
keeping token cost roughly linear in turn count. The LLM answer is open-ended, but still grounded:
it must name a specific item candidate to claim the user owns something.

Every surprising decision below is sourced from [`OVERHAUL_PLAN.md`](agents/OVERHAUL_PLAN.md) (which
records the measurements that drove them), the pinned contract at
[`.superpowers/sdd/v3-contract.md`](../.superpowers/sdd/v3-contract.md), or code comments. Where
the code and the plan disagree, this document follows the code and says so.

---

## 1. System overview — two processes, one file, one `POST /chat` endpoint

Stash is two programs that never talk to each other. They share exactly one thing: a SQLite file.

**Ingestion** runs inside Claude Desktop. You photograph a box, Claude Desktop does the vision
analysis, and it calls `mcp_server.py` over stdio to persist the result. **Query** is a FastAPI
web app you open in a browser. It reads the same file and serves a single POST endpoint: `/chat`.

**`POST /chat`** accepts a `{messages: [{role, content}]}` payload (like Claude API messages).
The frontend owns session history and resends the full transcript with each turn. The endpoint
embeds and fills only the latest user message; prior turns ride along as plain `{role, content}`
without re-processing, so token growth stays ~linear in turn count rather than quadratic.

This split is not incidental — it's the reason for one of the odder decisions in the codebase
(see §6).

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','secondaryColor':'#f1f5f9','tertiaryColor':'#f8fafc','clusterBkg':'#f8fafc','clusterBorder':'#cbd5e1','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart LR
    subgraph ingest["Process 1 — Ingestion (Claude Desktop + MCP)"]
        direction TB
        user1["You: drop photos in<br/>inbox/BOX_ID/"]
        desktop["Claude Desktop<br/>vision analysis<br/>INGESTION_PROMPT.md"]
        mcp["mcp_server.py<br/>FastMCP stdio<br/>save_box · get_box"]
        dbw["stash/db.py<br/>validate → embed_text → embed"]
        user1 --> desktop --> mcp --> dbw
    end

    subgraph shared["Shared state on disk"]
        direction TB
        sqlite[("stash.db<br/>SQLite + sqlite-vec<br/>items · item_embeddings")]
        photos[/"photos/<br/>moved out of inbox/"/]
    end

    subgraph query["Process 2 — Query (FastAPI web app)"]
        direction TB
        user2["You: 'do I own a screwdriver?'"]
        api["web_app.py<br/>POST /chat · GET /items · GET /projection-status"]
        proj["stash/projection.py<br/>PCA / UMAP → 3D"]
        clust["stash/clustering.py<br/>Ward → k=4 labels"]
        llm["FlexRouter<br/>→ Cerebras / Google / Groq"]
        user2 --> api
        api --> proj
        api --> clust
        api --> llm
    end

    openai["OpenAI<br/>text-embedding-3-small<br/>1536-dim"]

    dbw -->|"write"| sqlite
    dbw -.->|"embed item"| openai
    mcp -->|"shutil.move"| photos
    sqlite -->|"read"| api
    photos -->|"StaticFiles /photos"| api
    api -.->|"embed query"| openai

    classDef proc fill:#e8f0fe,stroke:#4285f4,stroke-width:2px,color:#0f172a
    classDef store fill:#fff4e5,stroke:#f9ab00,stroke-width:2px,color:#0f172a
    classDef ext fill:#f3e8fd,stroke:#a142f4,stroke-width:2px,color:#0f172a
    class ingest,query proc
    class shared store
    class openai,llm ext
```

Both processes call `stash.db.init_db()` on startup; it's idempotent. `init_db` also acts as a
migration tripwire — if it finds a `category` column it raises rather than limping along, because
`category` is the v1 schema that tags replaced.

### Startup warmup

On startup, `web_app.py` launches a background daemon thread that calls `get_projection()` to
warm up the 3D projection cache. This moves the cost of the first user request's PCA/UMAP fit
into app startup instead. If the database is empty or the warm-up fails for any reason, it is
silent — the first real request pays the cost itself, same as if the warm-up had never existed.

The frontend polls `/projection-status` (~1s interval, via `lib/projectionStatus.ts`'s
`pollProjectionStatus`) to show a loading indicator while the warm-up is in progress. The endpoint
returns `{"stage": "idle" | "reading_inventory" | "computing_layout" | "grouping_items" | "ready"}`
to show what the projection pipeline is currently doing. This is lightweight polling, not full
streaming — it is "is it still working, roughly what's it doing," not incremental data.

`App.tsx`'s mount effect starts this poll alongside its initial `GET /items` call and stops it the
moment that call resolves or errors — polling never runs longer than that first load.
`Projector.tsx`'s empty state (`items.length === 0`) renders the polled stage as human-readable
text with a spinner (`components/ThinkingRow.tsx`, shared with `ChatPanel.tsx`'s in-flight-turn
indicator) whenever the stage is one of the three in-progress values; `"idle"` (nothing has ever
run — a genuinely empty inventory) and `"ready"` (the fit already finished) both fall back to the
plain "No items yet" text instead.

**FlexRouter** (a proprietary tool) fronts several LLM providers, routing requests and failing
over silently between them based on availability and rate limits. That silence is why the `/chat`
response always reports which model actually served the request in the `pipeline[reason].detail`
field. Per `OVERHAUL_PLAN.md` measurement 5: Groq's 6,000 TPM can't sustain a single 4k-token
inventory prompt; Cerebras (60k TPM) reaches ~10 queries/min capacity; Google (1M TPM) is
effectively unlimited for this workload. Which provider you land on changes latency and throughput,
so the UI exposes it. If every provider fails, the endpoint returns an explicit refusal: *"I can't
answer that right now — the reasoning model is unreachable. I won't guess from search distance alone."*

---

## 2. The ingestion path

The vision pass produces coarse names and rich attributes — `"shirt"` with `color=green`, never
`"green Shell shirt"`. Depth belongs in attributes because attributes are gated and names aren't
(§3), and because nothing queries attributes in SQL — the model just reads them.

The hard rule from `INGESTION_PROMPT.md`: **confidence is never 1.0.** "A model claiming certainty
is a model that has stopped thinking." `validate_item` enforces it in Python at write time, since
a JSON column can't carry constraints.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','secondaryColor':'#f1f5f9','tertiaryColor':'#f8fafc','clusterBkg':'#f8fafc','clusterBorder':'#cbd5e1','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart TD
    photo["Photos in inbox/BOX_ID/<br/>location.jpg · contents.jpg"]
    vision["Claude Desktop vision pass<br/>coarse name + tags + attributes<br/>every confidence strictly &lt; 1.0"]
    confirm{"Shown to you<br/>for confirmation"}
    tool["MCP tool save_box<br/>box_id, location, items[]"]

    photo --> vision --> confirm
    confirm -->|"corrections"| vision
    confirm -->|"looks right"| tool

    tool --> movephotos["Move inbox/BOX_ID/*.jpg<br/>→ photos/BOX_ID_location.jpg<br/>missing file = warning, not an error"]
    movephotos --> validate

    subgraph dbpy["stash/db.py :: save_box"]
        direction TB
        validate["validate_item for EVERY item first<br/>reject confidence &gt;= 1.0 or &lt;= 0.0<br/>reject missing key/value/confidence<br/>reject blank name"]
        wipe["DELETE existing rows for box_id<br/>from items AND item_embeddings"]
        loop["for each item"]
        compose["embed_text name, attributes<br/>see the confidence-gate diagram"]
        vec["db.embed → OpenAI<br/>text-embedding-3-small → 1536 floats"]
        insrow["INSERT INTO items<br/>tags + attributes as JSON strings"]
        insvec["INSERT INTO item_embeddings<br/>rowid = items.id, struct.pack"]
        commit["COMMIT"]

        validate --> wipe --> loop --> compose --> vec --> insrow --> insvec
        insvec -->|"next item"| loop
        insvec --> commit
    end

    validate -.->|"any item invalid<br/>ValueError raised"| abort["Nothing written.<br/>Existing box survives intact."]
    insvec -.->|"any exception"| rollback["conn.rollback"]
    commit --> done["{saved: N, box_id}"]

    classDef guard fill:#fce8e6,stroke:#d93025,stroke-width:2px,color:#0f172a
    classDef ok fill:#e6f4ea,stroke:#188038,stroke-width:2px,color:#0f172a
    class validate,abort,rollback guard
    class commit,done ok
```

Two details worth internalising:

- **`save_box` is replace-the-whole-box, not upsert.** It deletes every row for `box_id` from both
  tables, then reinserts. Updating one item means resending all of them — which is why
  `INGESTION_PROMPT.md` tells Claude Desktop to call `get_box` first when editing an existing box.
- **Validation runs over the entire batch before the first `DELETE`.** The comment in `db.py` says
  why: *"so a bad batch doesn't destroy the existing box."* With delete-then-insert semantics,
  validating lazily inside the loop would let a malformed item #7 leave you with a half-written box
  and no way back.

---

## 3. The confidence gate (0.8) and the tag bypass

This is the most consequential twenty lines in the codebase.

`embed_text(name, attributes)` composes the string that becomes the vector. Only the item's
**name** and the **values** of attributes at or above `CONFIDENCE_GATE = 0.8` go in. Everything
else is stored, displayed, and sent to the model — just kept out of the vector.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','secondaryColor':'#f1f5f9','tertiaryColor':'#f8fafc','clusterBkg':'#f8fafc','clusterBorder':'#cbd5e1','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart TD
    item["Item as the vision pass produced it"]

    name["name<br/>'shirt'"]
    tags["tags<br/>clothing 0.98<br/>damaged 0.80"]
    attrs["attributes<br/>color=green 0.99<br/>logo='Shell' 0.60<br/>damage='spill mark' 0.80"]
    meta["quantity · confidence<br/>notes · box_id · location"]

    item --> name
    item --> tags
    item --> attrs
    item --> meta

    gate{"CONFIDENCE_GATE = 0.8<br/>attr.confidence &gt;= 0.8 ?"}
    attrs --> gate

    passed["PASS — value only, key discarded<br/>green · spill mark on shoulder"]
    blocked["BELOW GATE<br/>logo 0.60"]

    gate -->|"yes"| passed
    gate -->|"no"| blocked

    embedtext["embed_text →<br/>'shirt, green, spill mark on shoulder'<br/>name first, then values in given order"]
    name --> embedtext
    passed --> embedtext

    vector["OpenAI 1536-dim vector<br/>→ item_embeddings"]
    embedtext --> vector

    row["items row — JSON columns<br/>tags + attributes stored in FULL"]
    tags --> row
    attrs --> row
    name --> row
    meta --> row

    prompt["serialize_item → the LLM prompt<br/>EVERY tag and EVERY attribute,<br/>gated or not, with its confidence"]
    row --> prompt
    ui["Projector UI + Inspector<br/>shows which attrs passed the gate"]
    row --> ui

    tags -.->|"NEVER embedded — deliberate"| nope(["Embedding tags would pull same-tagged<br/>items together, so tag spheres would look<br/>tight because we put them there.<br/>The geometry is only worth looking at<br/>because it doesn't know what you called things."])

    classDef vec fill:#e8f0fe,stroke:#4285f4,stroke-width:2px,color:#0f172a
    classDef out fill:#e6f4ea,stroke:#188038,stroke-width:2px,color:#0f172a
    classDef stop fill:#fce8e6,stroke:#d93025,stroke-width:2px,color:#0f172a
    classDef note fill:#fff4e5,stroke:#f9ab00,stroke-width:1px,font-style:italic,color:#0f172a
    class embedtext,vector,passed vec
    class prompt,ui,row out
    class blocked stop
    class nope note
```

### Why gate the embedding at all?

`OVERHAUL_PLAN.md` measurement 3: `box of ornaments` ↔ `box of assorted screws` scored **0.908** —
the *tightest pair in the entire dataset*, tighter than `power bank` ↔ `USB hub` (1.105). They
matched on the shared words *"box of assorted"*. Christmas ornaments and hardware screws have
nothing in common. **Every extra token in the embedding text is another chance for this**, so what
goes in is rationed.

The gate is also what makes the never-1.0 rule *functional rather than decorative* — uncertainty
actually changes system behaviour. And note what it costs when it's wrong: per decision 10, this
is "mostly a **map** decision." A mis-embedded shirt still survives the budget fill and still
reaches the model; it just sits in the wrong spot on the projector forever.

### Why tags are never embedded — the contamination argument

This is the one to understand. From decision 9:

> **Contamination:** embedding tags pulls same-tagged items together, so tag spheres look
> beautiful — because you put them there. It would kill the cluster toggle and the headlamp
> reveal. *The geometry is only worth looking at because it doesn't know what you called things.*

The UI's whole value is showing you where your labels **disagree** with the geometry. The seeded
`headlamp` is tagged `[camping, electronics, lighting]`, and for the query *"do I have a
flashlight"* it is the nearest item in the entire inventory at 1.053. Any system that retrieved by
label would miss it and tell you that you don't own a flashlight — "the precise failure Stash
exists to prevent."

If tags were embedded, the tag spheres would be tight by construction and would reveal exactly
nothing. Same argument governs clustering (§5): clusters come from vectors alone, never from tags.

Three things go into the vector and it's worth being precise about which:

| Goes into the vector | Stored + shown + sent to the LLM | In the vector? |
|---|---|---|
| `name` | ✅ | ✅ always |
| attribute **value**, confidence ≥ 0.8 | ✅ | ✅ |
| attribute **value**, confidence < 0.8 | ✅ | ❌ |
| attribute **key** (`color`, `damage`) | ✅ | ❌ **never**, at any confidence |
| `tags` | ✅ | ❌ **never**, at any confidence |
| `quantity`, `notes`, `box_id`, `location`, item-level `confidence` | ✅ | ❌ never |

Attribute *keys* are dropped from the vector even when the value passes — `embed_text` appends
`attr["value"]` only. So the worked example embeds `"shirt, green, spill mark on shoulder"`, not
`"shirt, color: green, damage: spill mark on shoulder"`. Consistent with the rationing argument:
`color` is our label, not the item.

---

## 4. The `/chat` pipeline (per-turn)

The heart of the system. Every `/chat` request runs a fresh embedding/fill/project pipeline
against the latest user message only. Read `web_app.py`'s module docstring first — it explains
the progression: v2 replaced top-k with token-budget fill; v3 added multi-turn conversation
while keeping that same fill logic per-turn.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','secondaryColor':'#f1f5f9','tertiaryColor':'#f8fafc','clusterBkg':'#f8fafc','clusterBorder':'#cbd5e1','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart TD
    req["POST /chat  {messages}"]
    blank{"query blank?"}
    req --> blank
    blank -->|"yes"| bail["_blank_response<br/>'Please enter a question.'"]

    embed["<b>STAGE: embed</b> ⏱<br/>stash.db.embed query<br/>detail: text-embedding-3-small"]
    blank -->|"no"| embed

    knn["_knn_all — the ONE DB round trip<br/>SELECT COUNT(*) → total<br/>vec0 MATCH with k = total<br/>ORDER BY distance"]
    embed --> knn

    empty{"inventory empty?"}
    knn --> empty
    empty -->|"yes"| bail2["'I don't have anything<br/>in your inventory yet.'"]

    pre["<b>1. Noise prefilter</b><br/>keep distance &lt;= 1.2<br/>NOISE REMOVAL ONLY —<br/>never a yes/no gate"]
    empty -->|"no"| pre

    walk["<b>2. Budget fill</b><br/>walk nearest-first, add while<br/>tokens + item &lt;= per-turn token budget<br/>tiktoken cl100k_base on serialize_item<br/>break on first overflow — no packing"]
    pre --> walk

    group["<b>3. Tag-group completion</b><br/>for each tag with a foothold in the fill,<br/>pull in its missing members.<br/>Fits within budget × 1.2 → admit all;<br/>else skip → truncated_groups[]<br/>Operates on the PREFILTERED pool only"]
    walk --> group

    fillstage["<b>STAGE: fill</b> ⏱<br/>detail: 'N of M items, X.Xk tok'"]
    group --> fillstage

    geo["geometry_nearest = min distance<br/>over ALL items, not the fill"]
    fillstage --> geo

    project["<b>STAGE: project</b> ⏱<br/>get_projection — fingerprint check,<br/>cache hit or refit. Never project_items direct.<br/>+ project_query on the query vector<br/>detail: 'cached, 23 items' /<br/>'refit umap, 142 items'"]
    geo --> project

    anyfill{"fill empty?<br/>nothing survived 1.2"}
    project --> anyfill

    noLLM["answer = 'No, I don't see that<br/>in your inventory.'<br/>stage reason: 0ms, 'skipped — empty fill'<br/>Free and instant. No LLM call.<br/>(Only for empty fill — multi-turn<br/>/chat can return open-ended answers)"]
    anyfill -->|"yes"| noLLM

    build["_build_user_message<br/>Query + candidate lines, nearest-first,<br/>each ending d=0.62"]
    anyfill -->|"no"| build

    reason["<b>STAGE: reason</b> ⏱<br/>FlexRouter.generate tier=default<br/>SYSTEM_PROMPT: default to NO<br/>detail: the model that actually served it"]
    build --> reason

    fallback["On exception — REFUSES to answer<br/>'I can't answer that right now — the<br/>reasoning model is unreachable.'<br/>detail: 'unreachable — {ExceptionType}'<br/>location_photo withheld<br/>results[] + geometry_nearest still ride along"]
    reason -.->|"every provider failed"| fallback

    resp["JSONResponse<br/>answer · query_xyz · geometry_nearest<br/>results[] with xyz + in_fill<br/>pipeline[] · prompt_sent · location_photo"]
    reason --> resp
    fallback --> resp
    noLLM --> resp

    classDef timed fill:#e8f0fe,stroke:#4285f4,stroke-width:3px,color:#0f172a
    classDef gate fill:#fff4e5,stroke:#f9ab00,stroke-width:2px,color:#0f172a
    classDef exit fill:#e6f4ea,stroke:#188038,stroke-width:2px,color:#0f172a
    classDef display fill:#f3e8fd,stroke:#a142f4,stroke-width:2px,color:#0f172a
    class embed,fillstage,reason,project timed
    class pre,walk,group gate
    class resp,noLLM,bail,bail2,fallback exit
    class geo display
```

The **bold blue** nodes are the stages timed with `time.perf_counter()` and reported to the UI's
pipeline strip:

```
embed · 180ms · text-embedding-3-small  →  fill · 3ms · 128 of 300, 3.9k tok  →  reason · 420ms · cerebras/zai-glm-4.7
```

The `project` stage sits between `fill` and `reason` and reports its cache state
(`cached, 23 items` vs `refit umap, 142 items`), so a refit you paid for is always visible. It is
appended *after* its work completes, including the `project_query` `RuntimeError` retry — a retry
forces a refit, and reporting `cached, 0ms` before that refit ran would hide the very cost the
stage exists to expose. See §6.

### Why there is no top-k

`OVERHAUL_PLAN.md` measurement 1 is the whole argument. Against the real seeded DB:

| Query | Own it? | Nearest hit | Distance |
|---|---|---|---|
| "do I have a power bank?" | **yes** | power bank | 0.81 |
| "do I have a screwdriver?" | **no** | box of assorted screws | **0.96** |
| "phillips head screwdriver" | **no** | box of assorted screws | **1.00** |
| "something to charge my phone" | **yes** | power bank | **1.04** |
| "do I own a kayak?" | no | tent pegs | 1.27 |

A screwdriver you **don't own** scores *closer* than a power bank you **do own**. Any threshold
strict enough to reject the first rejects the second. **Distance cannot decide yes/no.** But "is a
box of screws a screwdriver?" is trivial for an LLM — it's a semantic judgment, not a numeric one.

So: hand the model everything that fits and let it judge. Per decision 4, **"junk in the fill is
free; a miss is fatal."** An extra item costs ~30 tokens and the model ignores it. A missing item
is a wrong answer you never find out about. *Optimise recall only; precision is worthless here.*

### The four steps

1. **`_knn_all`** — one DB round trip. Note it *is* a KNN query, but with `k = total`: it asks
   sqlite-vec for every item, nearest-first. "No top-k" means nothing is ever *cut*, not that KNN
   is unused. Ordering by distance is what makes the fill nearest-first.

2. **Noise prefilter at 1.2** — the code comment is emphatic: *"Loose noise prefilter only — NOT a
   yes/no gate."* It's calibrated from measurement: "do I own a kayak?" nearest hit was 1.27, real
   matches sit at 0.62–1.04. It drops kayak/elephant-tier absurdity from the model's context and
   nothing else. If **nothing** survives, `/chat` skips the LLM entirely and returns a refusal
   with **no LLM call** — free and instant (decision 5).

3. **Budget fill** — walk the sorted candidates, adding while the running token count fits
   the per-turn token budget, measured with `tiktoken` `cl100k_base` over the exact serialized line
   the model will read. The budget is calculated dynamically for each request: the actual space
   available from the LLM provider after accounting for prior conversation history and reserved
   capacity for the model's reply, capped at the total tokens needed for the entire current
   inventory. It **breaks** at the first item that doesn't fit rather than skipping ahead to
   pack smaller ones — the ordering is the point, so a greedy knapsack would corrupt it. At the
   target scale this typically reaches ~130 of 300 items. Decision 2 puts it bluntly: **"k=5 was the bug;
   k=130 is a different animal."**

4. **Tag-group completion — never split a group.** If one shirt is in, all shirts are in, budget
   permitting. This closes the one case where distance ordering betrays you.

### Why never split a group

Measurement 2, the case the seed data reproduces deliberately. Query: *"do I have a green shirt
with a burn mark"*:

```
0.6234  shirt, green, burn mark      <- correct
0.7496  shirt, BLUE,  burn mark      <- wrong colour, ranked 2nd
0.8730  shirt, green, spill mark     <- the plausible mis-memory, ranked 3rd
```

The encoder weights "burn mark" above "green" — an artifact you don't control. But **people
misremember which kind of mark constantly and never call a blue shirt green.** So the correct
ranking is the inverse of the geometry at positions 2 and 3. The model knows this about people;
the vectors never will (and `SYSTEM_PROMPT` tells the model exactly this, in as many words).

Group completion guarantees that if any shirt makes the fill, they all do — so the mis-memory
candidate can never be the one cut. Mechanically: a tag needs a **foothold** (≥1 member already
filled) before completion considers it, and completion may overshoot the budget by up to
`GROUP_OVERAGE_TOLERANCE = 0.2` (20% of the calculated per-turn budget). A group that would blow past that is left
incomplete and named in `stats["truncated_groups"]` rather than letting the fill grow unbounded.

Completion operates on the **post-prefilter pool only** — it can never resurrect an item the 1.2
filter dropped. This was raised in review and explicitly adjudicated in the 3b brief: otherwise a
single `misc`-tagged item would drag the entire `misc` group past the noise filter and defeat it.
"The never-split rule exists to stop distance ordering betraying us *within a plausible
neighbourhood* — not to resurrect noise."

### `geometry_nearest` is display-only

`geometry_nearest` is the single closest item across the **whole inventory** — computed *after*
the fill, feeding *nothing*. It gates nothing, filters nothing, and never influences the answer.
From the contract:

> `geometry_nearest` is **display only** — it never gates anything. It exists so the UI can show
> the geometry being confidently wrong while the model is right.

This powers the **divergence panel**, which decision 13 makes first-class:

```
geometry's nearest  →  box of assorted screws    0.96   ATTIC-02
model's answer      →  "No. Screws aren't a screwdriver."
```

The divergence is a **feature, not an error**. It is "the *justification for the LLM existing*,
made visible" — watch "screwdriver" land right beside your tools on the projector and the app
still say no.

### The LLM decides, not the distance

`SYSTEM_PROMPT` encodes the whole philosophy. In v3 (multi-turn), the answer is open-ended
("what am I missing?", "where's my stuff?"), but still grounded in the candidates:

- **Ground truth in candidates.** The model can only claim the user owns something if it names
  a specific candidate from the fill. "A box of screws is not a screwdriver, a phone case is
  not a phone." *"Do not hedge toward a positive claim just to be helpful."*
- **Compare items, summarize gaps.** For questions like "what am I missing?" or "what have I got
  in the camping category?", ground the answer in what is and is not in the candidate list.
  Never invent items that aren't there.
- Distances are passed to the model (`d=0.62` on each line) as **evidence, not proof**: "a close
  distance means the item's recorded description resembles the query in wording, not that it is the
  item. A far distance doesn't rule an item out either."
- The memory-error prior from measurement 2 is stated outright: people misremember marks and
  damage, but essentially never colour or category — so weigh accordingly, and say when that
  reasoning drove the answer.

Note `serialize_item` sends **every** attribute including sub-gate ones, with confidences. Its
docstring: *"the gate shapes the vector, not what the model is allowed to read."* The 0.60 "Shell"
logo is invisible to the geometry and fully visible to the model. Each candidate line is prefixed
with `id={item['id']} | ` so the classification call (see §4) can map answer claims back to
specific items.

**Response shape.** The `/chat` response includes:
- `answer`: the LLM's open-ended text (no longer constrained to yes/no)
- `query_xyz`: the query's 3D position on the projector
- `geometry_nearest`: single closest item (display only, never gates decisions)
- `results`: all items in the fill, with xyz coords and cluster
- `pipeline`: timing breakdown [embed, fill, project, reason]
- `prompt_sent`: the exact text sent to the LLM (query + serialized candidates)
- `location_photo`: box location photo for positive matches (or null if model unreachable)
- `matched_item_ids`: ids of items the answer actually names, determined by a second classification
  call (forced `response_format: json_schema`) that runs after the main reasoning call completes;
  `[]` if no items were named or the classification call failed — a failure here never affects
  `answer`
- `error`: if all LLM providers failed, the exception type; else null

---

## 5. Projection and clustering

`stash/projection.py` is deliberately **pure**: numpy in, numpy out. It never touches the DB, the
OpenAI API, or config. That purity is load-bearing — it's why the cache fix in §6 goes in
`web_app.py` instead.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','secondaryColor':'#f1f5f9','tertiaryColor':'#f8fafc','clusterBkg':'#f8fafc','clusterBorder':'#cbd5e1','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart TD
    vectors["item_embeddings<br/>N × 1536 float32<br/>ORDER BY rowid"]
    n{"N = ?"}
    vectors --> n

    zero["N = 0<br/>no fit possible<br/>positions = empty 0×3<br/>explained_variance = None<br/>_cache model = None"]
    n -->|"0"| zero

    small["N = 1 or 2<br/>PCA n_components = N<br/>right-pad columns with 0.0 → width 3<br/>explained_variance = None<br/>3 components were not fitted, so<br/>reporting a 3-vector would be fabricated"]
    n -->|"1–2"| small

    pca["N &lt; UMAP_THRESHOLD 100<br/>PCA n_components=3, random_state=0<br/>explained_variance = 3 real ratios<br/>measured: 2D PCA explains only 21.5%"]
    n -->|"3 – 99"| pca

    umap["N &gt;= 100<br/>umap.UMAP n_components=3<br/>random_state=0, n_jobs=1<br/>imported lazily — ~2s import cost<br/>explained_variance = None"]
    n -->|">= 100"| umap

    cache["_cache = {model, output_dim}<br/>module global, single-user local tool"]
    small --> cache
    pca --> cache
    umap --> cache
    zero --> cache

    positions["positions N×3 — RAW, not normalized<br/>the frontend scales<br/>+ meta {method, n_items, explained_variance}"]
    cache --> positions

    pq["project_query 1536-vec → 3-vec<br/>model.transform — NEVER refits.<br/>Refitting on one point would move every<br/>item's position out from under the frontend."]
    cache --> pq
    pq -.->|"_cache is None<br/>or model is None"| err["RuntimeError<br/>/chat catches it, refits once, retries"]

    ward["stash/clustering.py :: cluster_items<br/>Ward linkage → fcluster k=4<br/>SAME vectors, SAME order"]
    vectors --> ward
    ward --> labels["N cluster labels, 1-indexed<br/>never derived from tags —<br/>that would show you your own labels twice"]

    inv["invalidate — drops _cache.<br/>Contract says 'called after any write',<br/>but the writer is a DIFFERENT PROCESS,<br/>so nothing in the web app can call it<br/>usefully. Kept for tests."]
    inv -.-> cache

    classDef branch fill:#e8f0fe,stroke:#4285f4,stroke-width:2px,color:#0f172a
    classDef degen fill:#fff4e5,stroke:#f9ab00,stroke-width:2px,color:#0f172a
    classDef out fill:#e6f4ea,stroke:#188038,stroke-width:2px,color:#0f172a
    classDef note fill:#f3e8fd,stroke:#a142f4,stroke-width:1px,color:#0f172a
    class pca,umap branch
    class zero,small,err degen
    class positions,labels out
    class inv note
```

### Why PCA below 100 and UMAP at or above

`UMAP_THRESHOLD = 100`. Decision 12: **"UMAP on 20 points is noise dressed as structure — its
neighbourhood is the whole dataset."** UMAP works by building a neighbourhood graph; when your N is
smaller than a sensible neighbourhood, that graph carries no information, and you get beautiful
separated clusters that mean nothing. PCA's axes are honest directions of variance at any N. So PCA
holds the fort until there's enough data for UMAP's cluster separation to be worth having.

The UI shows which method is live and the explained variance, because measurement 6 is a caveat
worth surfacing: **2D PCA explains only 21.5% of variance** (11.3% + 10.2%). Any flat projection is
a heavy shadow of 1536 dimensions; 3D recovers more, never all. *"Surface this number in the UI —
it's an honest caveat, not a footnote."*

`random_state=0` on both keeps the layout stable across reloads. `umap` is imported lazily inside
the branch so PCA-path callers and the test suite don't pay its ~2s import cost.

### Degenerate N, and honest `None`

A fresh inventory hits N=0/1/2, and `PCA(n_components=3)` requires N ≥ 3 (with 1536-dim vectors,
`n_samples` is always the binding constraint). The contract addendum handles it: fit with
`n_components=min(3, N)` and right-pad to width 3 so callers' shapes hold. `explained_variance` is
`None` there — *"three components were not fitted, so reporting a 3-vector would be fabricated."*
`None` therefore uniformly means "no meaningful 3-component variance to report": always for UMAP,
and for PCA below N=3. Callers already handle `None`, so this adds no new case.

`project_query` **always** uses `.transform()` on the cached fit, never refits — refitting on a
single point would be meaningless and would move every item's position out from under the frontend.
`/chat` takes `results[].xyz` and `query_xyz` from the same fitted transform within one request,
so the query point and the items it is compared against always share a coordinate space. It catches
the `RuntimeError` and refits once if a concurrent write raced it — and that forced refit is
reported in the `project` stage as `refit … (query retry)` rather than as a cache hit (§6).

### Why clusters are computed, not read from tags

Same contamination argument as §3. Per the 3b brief, the cluster toggle exists to show where your
labels disagree with the geometry — the headlamp tagged `camping` sitting inside the electronics
cluster; `box of assorted screws` landing in the Christmas cluster because its vector matched `box
of ornaments` at 0.908 on the words *"box of assorted"*. Both real, both measured, both
instructive. Deriving clusters from tags "would make the toggle show the user their own labels
twice and reveal nothing."

---

## 6. Two processes, one file — why the cache uses a DB fingerprint

The contract defines `invalidate()` with the docstring *"Called after any write to items."*
**Nothing calls it, and nothing usefully can.** This diagram is why.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','actorBkg':'#eef2f8','actorTextColor':'#0f172a','actorBorder':'#64748b','actorLineColor':'#94a3b8','signalColor':'#334155','signalTextColor':'#0f172a','noteBkg':'#fff4e5','noteTextColor':'#0f172a','noteBorderColor':'#f9ab00','labelBoxBkgColor':'#eef2f8','labelBoxBorderColor':'#64748b','labelTextColor':'#0f172a','loopTextColor':'#0f172a','sequenceNumberColor':'#ffffff','background':'#ffffff'}}}%%
sequenceDiagram
    autonumber
    participant D as Claude Desktop
    participant M as mcp_server.py<br/>(process 1)
    participant DB as stash.db<br/>(file on disk)
    participant W as web_app.py<br/>(process 2)
    participant P as stash/projection.py<br/>_cache (in process 2)

    Note over M,W: Two OS processes. No shared memory. No IPC. Only the file.

    W->>DB: SELECT COUNT(*), MAX(id)
    Note right of W: fingerprint (23, 23)
    W->>P: project_items(vectors)
    P-->>W: positions + fitted model cached

    D->>M: save_box("SHED-03", …)
    M->>DB: DELETE + INSERT rows and vectors
    M--xP: invalidate() can NEVER reach here
    Note over M,P: Different process. The contract's<br/>invalidate() is unreachable from the writer —<br/>this is why it is not the invalidation mechanism.

    W->>DB: SELECT COUNT(*), MAX(id)
    Note right of W: fingerprint (28, 28) ≠ (23, 23)<br/>~1ms, correct across processes
    W->>P: project_items(vectors) — refit
    P-->>W: new positions + meta
    Note right of W: pipeline stage "project"<br/>detail: "refit pca, 28 items"

    W->>DB: SELECT COUNT(*), MAX(id)
    Note right of W: fingerprint unchanged → cache hit,<br/>no refit. detail: "cached, 28 items"
```

The MCP server that writes boxes is a **different OS process** from the web app that reads them. An
in-process `invalidate()` call in the writer would never reach the reader's module-level `_cache`.
You'd have to restart the web app after every ingest.

So the design (task 3b §3) replaces it with a **DB fingerprint**: `SELECT COUNT(*), COALESCE(MAX(id),
0) FROM items`, checked per request. ~1ms, and correct across processes because the file is the only
shared state there is. `invalidate()` stays in the contract and stays useful for tests.

The fingerprint is `(count, max_id)`, which in principle misses an edit changing neither — but
`save_box` deletes and reinserts, so `max_id` moves on any real edit, and this is a single-user
local tool. The brief is explicit: *don't build change-tracking; note the limitation and move on.*

This also matters for latency, which is why the `project` stage exists. `project_items` refits from
scratch on every call. Below 100 items that's a cheap PCA; **at or above 100 it's a UMAP fit that
takes seconds — on every search.** The `project` stage's `detail` must distinguish `"cached, 23
items"` from `"refit umap, 142 items"`, because "a pipeline strip that reports `embed 180ms → fill
3ms → reason 420ms` while the request actually took four seconds is worse than no strip at all."

The cache goes in `web_app.py`, **not** `stash/projection.py`: deciding *when* a refit is needed
requires knowing the DB changed, which is the web app's business, not the pure numpy module's.

---

## 7. Data model

One real table plus one vec0 virtual table. There is **no `boxes` table** — `box_id` and `location`
are denormalized onto every item row, and `get_box` reconstructs box-level fields from the first
row it reads.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'ui-sans-serif, system-ui, sans-serif','fontSize':'15px','primaryColor':'#eef2f8','primaryTextColor':'#0f172a','primaryBorderColor':'#64748b','lineColor':'#475569','textColor':'#0f172a','mainBkg':'#eef2f8','attributeBackgroundColorOdd':'#f8fafc','attributeBackgroundColorEven':'#eef2f8','background':'#ffffff'}}}%%
erDiagram
    items ||--|| item_embeddings : "items.id = item_embeddings.rowid"
    items }o--|| box : "denormalized onto every row"
    items ||--o{ tag_json : "tags TEXT — JSON array"
    items ||--o{ attribute_json : "attributes TEXT — JSON array"

    items {
        INTEGER id PK "autoincrement; also the vec0 rowid"
        TEXT name "NOT NULL. Coarse — 'shirt', not 'green Shell shirt'"
        TEXT box_id "NOT NULL. 'SHED-01'. save_box deletes by this"
        TEXT location "NOT NULL. 'shed, top shelf'"
        TEXT location_photo "nullable. 'photos/SHED-01_location.jpg'"
        TEXT contents_photo "nullable"
        TEXT tags "JSON array of tag objects. NEVER embedded"
        TEXT attributes "JSON array of attribute objects"
        INTEGER quantity "DEFAULT 1"
        TEXT confidence "DEFAULT 'confirmed' — item-level, a STRING"
        TEXT notes "nullable. 'possibly broken'"
        TEXT added_at "DEFAULT date('now')"
        INTEGER token_count "computed at save time — the token cost of this item's serialized line"
    }

    item_embeddings {
        INTEGER rowid PK "= items.id"
        FLOAT_1536 embedding "vec0 virtual table. embed_text output only"
    }

    tag_json {
        string tag "'clothing' — free-form, multi-label"
        float confidence "0.0 < c < 1.0, never exactly 1.0"
    }

    attribute_json {
        string key "dynamic — color, damage, logo, brand, ports…"
        string value "'green' — only the VALUE is ever embedded"
        float confidence "0.0 < c < 1.0. >= 0.8 enters the vector"
    }

    box {
        string box_id "not a real table — no boxes table exists"
        string location "reconstructed by get_box from the first row"
    }
```

The canonical item shape, from `OVERHAUL_PLAN.md` (and reproduced in `demo_seed.py`'s `ATTIC-03`):

```json
{
  "name": "shirt",
  "box_id": "ATTIC-01",
  "tags": [
    {"tag": "clothing", "confidence": 0.98},
    {"tag": "damaged",  "confidence": 0.80}
  ],
  "attributes": [
    {"key": "color",  "value": "green",                  "confidence": 0.99},
    {"key": "logo",   "value": "text reading 'Shell'",   "confidence": 0.60},
    {"key": "damage", "value": "spill mark on shoulder", "confidence": 0.80}
  ]
}
```

Embedded text: **`"shirt, green, spill mark on shoulder"`** — the 0.60 logo is excluded from the
vector but still displayed and still sent to the model.

Every item row also carries `token_count`, computed once at save time using `tiktoken`'s `cl100k_base`
encoding over the serialized line the model reads (`serialize_item` output). This makes budget-fill
computation fast: rather than retokenizing every candidate on every request, the fill walks items
nearest-first and accumulates their pre-computed `token_count` values until the per-turn budget runs out.

### Two confidences, two types — a real trap

`confidence` means two unrelated things depending on where you are:

- **Item-level `confidence`** is a **TEXT** column: `"confirmed"` or `"uncertain"`, defaulting to
  `"confirmed"`. It's how sure the vision pass was that it identified the object at all (see the
  seeded `stud finder`, `"uncertain"`, notes `"possibly broken"`).
- **Tag and attribute `confidence`** are **floats** strictly between 0.0 and 1.0. These are what
  `validate_item` polices and what `CONFIDENCE_GATE` reads.

`validate_item` never inspects the item-level string field — only the tag/attribute floats.

### Why dynamic attribute keys with no normalization

Decision 8: **nothing queries attributes in SQL.** The model reads them out of the prompt. So key
drift (`color` vs `colour`) is harmless, and normalisation "buys nothing but migration work." JSON1
is the escape hatch if that ever changes.

### Why nothing is ever a hard filter

Decision 11 ties the ingestion rule to the retrieval architecture: it falls out of never-1.0.
Colour is 0.99, not 1.0 — **so it's a strong prior, not a `WHERE` clause.** There is no code path
anywhere that filters items by an attribute value. *The ingestion rule dictates the retrieval
architecture.*

---

## Appendix — where the code and the docs currently disagree

Recorded as of `v2-projector`. None of these are blockers.

**Resolved — 1–6 landed with task 3b, 7 with `7c31cc6`.** Kept rather than deleted so the numbering
used by earlier reviews still resolves.

1. ~~**No projection cache.**~~ **Fixed (3b).** `_db_fingerprint()` and `get_projection()` are in
   `web_app.py`; both `/chat` and `GET /items` go through the latter, and no route calls
   `project_items` directly. §6 describes the shipped design, not a plan.
2. ~~**No `project` pipeline stage.**~~ **Fixed (3b).** The projection block is timed and reported
   between `fill` and `reason`, with a `detail` distinguishing `cached, N items` from
   `refit {method}, N items`. The stage is appended *after* its work resolves — including the
   `project_query` `RuntimeError` retry, which forces a refit and reports `refit … (query retry)`
   rather than a cache hit.
3. ~~**`_blank_response` discards measured pipeline data.**~~ **Fixed (3b).** It now accepts an
   optional `pipeline` and the empty-inventory path passes the `embed`/`fill` stages it already
   measured. It still defaults to `[]` for the pre-pipeline blank-query guard, which genuinely has
   no stages yet.
4. ~~**`GET /items` does not exist.**~~ **Fixed (3b).** Shape as in the brief. An item with no
   embedding row comes back `xyz: null` / `cluster: null` rather than planted at the origin, where
   it would be indistinguishable from a real point.
5. ~~**`cluster_items` imported but unused.**~~ **Stale.** `_refit_projection()` calls it over the
   same vectors, in the same order, as `project_items`. `stash/clustering.py` is tracked.
6. ~~**`invalidate` imported and never called.**~~ **Fixed (3b)** — the import was dropped from
   `web_app.py`. `stash/projection.py` still defines `invalidate()`: it is in the contract and
   `tests/test_projection.py` calls it directly. §6 explains why the web app cannot use it.
7. ~~**The FlexRouter exception fallback contradicts the NO-default philosophy.**~~ **Fixed in
   `7c31cc6`** — *"never answer from distance alone when the model is unreachable"*. The
   `Found: {name} in box {box_id}` fallback is gone. Every provider failing now produces an explicit
   refusal — *"I can't answer that right now — the reasoning model is unreachable. I won't guess
   from search distance alone."* — with `reason` detail `unreachable — {ExceptionType}` and
   `location_photo` withheld, because a photo would assert in pictures the find the text just
   declined to assert in words. `results[]` and `geometry_nearest` still ride along for the
   divergence panel. Note it asserts neither yes **nor** no: the empty-fill branch can say NO
   because nothing came close, but here candidates *did* come close and nothing judged them.

10. ~~**`static/index.html` is still served at `/`.**~~ **Fixed (task 6, `bfe8158`).** Deleted.
    `web_app.py` mounts the built `frontend/dist` at `/`, guarded on `.exists()` and registered
    last — after `/search`, `/items`, `/photos`, `/static` — so the catch-all can never shadow an
    API route. Proven with a test that mounted it early, watched `/items` 404 against the SPA
    instead of returning JSON, then moved the mount to the end.
12. ~~**`/search` results carried no `cluster`, unlike `GET /items`.**~~ **Fixed.** Flagged by the
    task 6 implementer as a known gap (`colorMode: "cluster"` fell back to "uncategorized" for
    anything on screen after a search) and confirmed by the whole-branch final review as the one
    real functional gap on the branch. `_serialize_results` now takes a `cluster_by_id` map built
    the same way `GET /items` already builds one — `dict(zip(proj["ids"], proj["clusters"]))` —
    and `Item` in `types.ts` carries `cluster: number | null`. v3 carries this forward: `/chat`
    returns `results[]` with cluster included, no different from the v2 fix.

**Outstanding — worth a look:**

8. **`OVERHAUL_PLAN.md` says "20-item database"; `demo_seed.py` now seeds 23** (5+5+4+6+3). The 3b
   brief's example payload also says 23. The measurement tables were presumably taken at 20 items,
   pre-reseed. Distances quoted throughout are still the best evidence available, just noting the
   drift.
9. **`demo_seed.py:292` prints `http://localhost:8000`; the app serves on `127.0.0.1:47821`**
   (`web_app.py:539`, matching the frontend dev proxy). Copy-paste dead end.
11. **`@app.on_event("startup")` is deprecated** in current FastAPI in favour of `lifespan`. Works
    today, emits a `DeprecationWarning`.

**Corrections to how the system is sometimes described:**

12. **"There is no top-k" is true in spirit, not literally.** `_knn_all` issues a real KNN query —
    it just passes `k = total`. Nothing is ever cut; the ranking is used only for ordering the fill.
13. **The gate embeds attribute *values*, not attributes.** Attribute *keys* are dropped from the
    vector at every confidence level, so the embedded text is `"shirt, green, spill mark on
    shoulder"` — no `color:` / `damage:` prefixes. Consistent with the token-rationing rationale,
    but easy to state imprecisely.
14. **Group completion has an overage allowance.** The fill can exceed the per-turn budget by up to
    `GROUP_OVERAGE_TOLERANCE = 0.2` (20%) to complete a group. The per-turn budget is not a hard ceiling.
