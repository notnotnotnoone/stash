# Stash v2 — Vector Projector + Visible Pipeline

Design settled by interview, 2026-07-16. Every claim marked **[measured]** was tested against
the real 20-item database, not assumed.

---

## Thesis

The original Stash used embeddings to **retrieve** and hid everything behind a search box.
Both were wrong.

Measurement showed top-k vector retrieval is actively harmful at this scale, and the LLM can
simply read the whole relevant neighbourhood and reason. So the embeddings stop being search
infrastructure and become **the map** — the thing you look at. The model does the thinking.
The app shows you both, including when they disagree.

---

## The measurements that drove this

Run against the seeded DB with real `text-embedding-3-small` vectors. These are the load-bearing
facts; if you revisit a decision, revisit these first.

### 1. No distance threshold can separate "present" from "absent" **[measured]**

| Query | Present? | Nearest hit | Distance |
|---|---|---|---|
| "do I have a power bank?" | yes | power bank | 0.81 |
| "thing for boiling water when camping" | yes | camping stove | 0.85 |
| "portable charger" | yes | power bank | 0.91 |
| **"do I have a screwdriver?"** | **no** | box of assorted screws | **0.96** |
| **"phillips head screwdriver"** | **no** | box of assorted screws | **1.00** |
| "something to charge my phone" | yes | power bank | **1.04** |
| "do I own a kayak?" | no | tent pegs | 1.27 |

A screwdriver you don't own scores **closer** than a power bank you do own. Any threshold strict
enough to reject the first rejects the second. **Distance cannot decide yes/no.** An LLM answers
"is a box of screws a screwdriver?" trivially. That's a semantic judgment, not a numeric one.

### 2. Geometry is anti-correlated with human memory error **[measured]**

Query: *"do I have a green shirt with a burn mark"*

```
0.6234  shirt, green, burn mark      <- correct
0.7496  shirt, BLUE, burn mark       <- wrong colour ranked 2nd
0.8730  shirt, green, spill mark     <- the plausible mis-memory ranked 3rd
```

Pairwise: `green+burn ↔ blue+burn = 0.514` is **closer** than `green+burn ↔ green+spill = 0.658`.
The encoder weights "burn mark" above "green" — an artifact you don't control.

But people misremember *which kind of mark* constantly and **never** call a blue shirt green.
So the correct ranking is `green+burn > green+spill > blue+burn` — the exact inverse of the
geometry at positions 2 and 3. The model knows this about people. The vectors never will.

**Consequence:** vector ranking must never pre-filter, because it cuts away exactly the
memory-error candidate that is most likely the real answer.

### 3. Lexical shells hijack position **[measured]**

`box of ornaments` ↔ `box of assorted screws` = **0.908** — the tightest pair in the dataset,
tighter than `power bank ↔ USB hub` (1.105). They matched on the words *"box of assorted"*.
Christmas ornaments and hardware screws have nothing in common.

**Consequence:** every extra token in the embedding text is another chance for this. Gate what
goes in.

### 4. The taxonomy disagrees with the geometry 35% of the time **[measured]**

7 of 20 items have their nearest neighbour under a different category label. Sometimes the
geometry is smarter (`headlamp → Christmas lights`: both are *lights*, split across camping and
seasonal). Sometimes dumber (the "box of" artifact above).

Decisive case: for **"do I have a flashlight"**, the nearest item in the whole inventory is the
**headlamp at 1.053** — filed under `camping`. Any system that retrieves by label misses it and
reports "you don't have a flashlight." That is the precise failure Stash exists to prevent.

### 5. Groq is unusable for this workload **[measured, from flexrouter.yaml]**

Groq's TPM is **6,000**. A 4k-token inventory prompt plus overhead approaches or exceeds the
entire per-minute budget in a single request. Cerebras (60k TPM) gives ~10 queries/min. Google
(1M TPM) is effectively unlimited. FlexRouter will fail over silently — which is why the
pipeline strip shows the provider.

### 6. 2D PCA explains only 21.5% of variance **[measured]**

11.3% + 10.2%. Any flat projection is a heavy shadow of 1536 dimensions. 3D recovers more, never
all. Surface this number in the UI — it's an honest caveat, not a footnote.

---

## Architecture

```
INGEST  (Claude Desktop → MCP)
  photo → coarse name + dynamic attributes (each with confidence, never 1.0) + tags (multi-label)
  embed( name + attributes above 0.8 gate )        <- NOT tags. see "contamination" below.
  → SQLite + sqlite-vec

QUERY  (web app)
  embed(query)
  ├─ KNN ──────────────► neighbour lines + geometry's opinion   (display only, never gates)
  ├─ budget fill ──────► nearest-first until ~4k tokens, never splitting a group
  └─ FlexRouter ───────► model reads the whole fill, does 100% of the discrimination

DISPLAY
  3D projector · pipeline strip · divergence panel · collapsed inspector
```

---

## Decisions

| # | Decision | Why |
|---|---|---|
| 1 | **No top-k, no threshold, no query decomposition, no attribute filter** | Every one of these was a fix for a problem top-k created. Measurements 1 + 2. |
| 2 | **Fill ~4k tokens by distance, nearest-first** | ~130 of 300 items. The mis-memory candidate sat at rank 3 — nowhere near a 130-item cut. **k=5 was the bug; k=130 is a different animal.** |
| 3 | **Never split a group** | If one shirt is in, all shirts are in, budget permitting. Closes the one case where distance ordering betrays you (measurement 2). |
| 4 | **Junk in the fill is free; a miss is fatal** | Extra item ≈ 30 tokens, model ignores it. A missing item is a wrong answer you never find out about. Optimise recall only; precision is worthless here. |
| 5 | **Loose prefilter ~1.2** | Only to drop kayak/elephant-tier noise. If nothing survives → return NO with **no LLM call**. Free and instant. |
| 6 | **NO is the default in the prompt** | YES requires naming the specific matching item. Category adjacency is explicitly not a match. Distances passed as *evidence*, never as a gate. |
| 7 | **Tags replace categories, multi-label, free-form** | Fixes the headlamp at the source: `[camping, electronics, lighting]`. The labels stop being wrong because they stop having to choose. |
| 8 | **Attributes: dynamic keys, JSON column, per-attribute confidence, never 1.0** | Nothing queries attributes in SQL — the model reads them in the prompt. So key drift (`color`/`colour`) is harmless and normalisation buys nothing but migration work. JSON1 is the escape hatch. |
| 9 | **Embed name + attributes above 0.8. Never tags.** | **Contamination:** embedding tags pulls same-tagged items together, so tag spheres look beautiful — because you put them there. It would kill the cluster toggle and the headlamp reveal. *The geometry is only worth looking at because it doesn't know what you called things.* |
| 10 | **Confidence gates the embedding** | Makes the never-1.0 rule *functional* rather than decorative — uncertainty changes system behaviour. Limits the blast radius of measurement 3. Mostly a **map** decision: a mis-placed shirt still survives the budget fill, it just sits in the wrong spot forever. |
| 11 | **Nothing is ever a hard filter** | Falls out of the never-1.0 rule. Colour is 0.99, not 1.0 — so it's a strong prior, not a `WHERE` clause. The ingestion rule dictates the retrieval architecture. |
| 12 | **PCA now → UMAP above ~100 items**, behind one `project(vectors) -> Nx3` | UMAP on 20 points is noise dressed as structure — its neighbourhood is the whole dataset. PCA is honest at any N. UI shows which is active + explained variance. |
| 13 | **Divergence is first-class** | `geometry's nearest` vs `model's answer`, always on screen. Free (KNN is 3ms, parallel). This is the *justification for the LLM existing*, made visible. |

---

## Data model

```sql
ALTER TABLE items ADD COLUMN attributes TEXT;   -- JSON array
ALTER TABLE items ADD COLUMN tags       TEXT;   -- JSON array
-- `category` is dropped (superseded by tags)
```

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

Embedded text for this item: `"shirt, green, spill mark on shoulder"` — the 0.60 logo is
excluded from the vector but still displayed and still sent to the model in the prompt.

**Ingestion rules:** name stays coarse (`shirt`, not `green Shell shirt`). Depth lives in
attributes. ~15 items/box unchanged. **Confidence is never 1.0** — a model claiming certainty
is a model that stopped thinking. Validate in Python at write time (JSON column has no
constraints).

---

## UI

Full-viewport, laptop-targeted. Three.js, orbit controls.

**Default view** — points coloured by `box_id`, no spheres. Raw geometry, nothing editorialised.

**"Color by:" picker** — the TF Projector control. Pick 1–3 tags; each becomes a translucent
sphere around its members, others dim. Scales to 80 tags because *you* choose which overlap to
look at.

**Query** — the marker drops in at its real projected position, lines to its nearest neighbours,
camera eases toward it. Watch "screwdriver" land beside your tools and the app still say no.

**Divergence panel** (first-class):
```
geometry's nearest  →  box of assorted screws    0.96   ATTIC-02
model's answer      →  "No. Screws aren't a screwdriver."
```

**Pipeline strip** (ambient, always visible):
```
embed · 180ms · text-embedding-3-small  →  fill · 3ms · 128 of 300, 3.9k tok  →  reason · 420ms · cerebras/zai-glm-4.7
```

**Inspector** (collapsed by default) — exact prompt sent; per-item attributes with confidence and
which passed the gate; raw 1536-d vector as a heatmap strip. *The heatmap is honest but not
readable — it makes the abstraction concrete, it isn't for analysis.*

**Cluster toggle** — flip spheres from your tags to emergent clusters. Shows you the headlamp
hugging electronics, and screws sitting in the Christmas cluster. The fastest way to understand
what this thing actually does.

---

## Build order

1. **Schema + ingestion** — tags/attributes columns, confidence-gated `embed_text()`, rewrite
   `INGESTION_PROMPT.md`. Wipe and reseed the 20 demo items with the richer shape.
2. **Projection service** — `project(vectors) -> Nx3`, PCA with the UMAP switch, cached, invalidated on write.
3. **`/search` rewrite** — budget fill, distances to the model, NO-default prompt, divergence payload.
4. **3D projector** — Three.js, orbit, box colours, query marker, neighbour lines.
5. **Color-by picker + cluster toggle.**
6. **Pipeline strip + divergence panel.**
7. **Inspector.**

## Mechanical / not yet decided

- Frontend is scaffolded: Vite + React + TS + Tailwind v4 + motion, `@/` alias, dev proxy to `:47821`.
  shadcn CLI wouldn't init (fought Tailwind v4) — `cn` and `components/ui/` were set up by hand.
  `GooeyInput` is in place at `frontend/src/components/ui/gooey-input.tsx`.
- Production serving: `npm run build` → FastAPI serves `frontend/dist`, or just run Vite dev. Undecided.
- `static/index.html` is superseded and should be deleted once the React app lands.
- Demo data gets wiped and reseeded — it has no tags or attributes.
