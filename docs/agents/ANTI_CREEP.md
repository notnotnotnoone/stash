# Stash — Anti-Creep Charter

This file exists because Stash's owner builds agentic frameworks for a living, and knows that
mindset leaks into personal projects as unasked-for infrastructure. This is a hard boundary, not
a suggestion. Read it before proposing or accepting new scope, and before declaring the project
"done."

## The one-sentence mission

**Let one person catalog what's in their storage boxes with an AI, and quickly check what's in
them from wherever they're standing.**

Everything Stash does should trace back to that sentence. If a feature doesn't, it's a candidate
for cutting, not building — regardless of how technically interesting it is.

## The test before adding anything

Before writing a design doc, a plan, or a line of code for a new feature, answer these in order.
If you can't answer #1 with a specific, real, already-experienced problem, stop — don't proceed
to #2.

1. **What specific, already-experienced problem does this fix?** Not a hypothetical, not "this
   would be more robust," not "this is what the pattern usually looks like." A concrete moment
   where the current thing failed you. Name it. (Compare: the `/search` → `/chat` rewrite turned
   out to have a real answer — "list all my camping gear" genuinely couldn't be answered by a
   yes/no endpoint — but that reasoning was never written down at the time, which is why it took
   a direct question to surface it later. Write the reasoning down *when the decision is made*,
   not after.)
2. **Does this change what the system decides, or just how you operate it?** Changes to the
   second category (a faster way to do something you already do manually) are cheap and rarely
   creep. Changes to the first category (new judgment calls, new AI calls, new code paths) are
   where creep lives — scrutinize those harder.
3. **Would a single sentence added to `SYSTEM_PROMPT` solve this instead of a new endpoint,
   service, or subsystem?** Stash's own standing philosophy (see `docs/ARCHITECTURE.md`) is that
   the LLM makes every judgment call, never a fragile heuristic or a bespoke routing layer. The
   question-length instruction in `SYSTEM_PROMPT` (`web_app.py`) is the model for how to add a
   capability without adding infrastructure. Prefer that shape by default.
4. **Am I reaching for this because it's the actual smallest fix, or because it's the shape I
   already know how to build?** Multi-provider routing, streaming protocols, structured
   classification calls, retry/fallback machinery — these are correct answers for
   many-users-at-scale systems. Stash serves one person asking occasional questions. If the
   honest failure mode of *not* building something is "it's mildly annoying sometimes," that's
   not the same failure mode a production agentic system has, and it doesn't earn the same fix.

If a feature survives all four questions, it's probably legitimate. Write down the answer to #1
in the design doc's Problem section, the same way `OVERHAUL_PLAN.md` and the AI-tier-overhaul
spec both do. No exceptions — a design doc without a named, real problem is a symptom, not a
plan.

## Known creep already in the codebase (don't repeat the pattern)

- **Mobile/voice access quietly disappeared.** v1's whole pitch was "query by voice or text in a
  mobile web app" — check your inventory standing in the garage. v3's README never mentions
  mobile or voice, and the 3D WebGL projector is not something you'd want to open on a phone.
  Nobody decided to drop this; it eroded as later features (the projector, streaming, theming)
  were each individually reasonable but collectively assumed a desktop browser. If a future
  change makes this worse, say so explicitly rather than letting it happen silently.
- **The AI pipeline has grown production-scale resilience machinery for a single-user tool**:
  multi-provider capacity-aware routing, a two-attempt fallback, a live SSE retry-progress UI,
  and a second structured LLM call per turn just to classify what the first call said. Each has
  a design doc with a stated problem, which is good discipline — but the cumulative effect is a
  system engineered for uptime-critical, many-caller use, serving one person who could tolerate
  "try again in a second" instead.
- **Undocumented feature additions bypass the design-doc discipline the rest of the codebase
  uses.** The `/search` → `/chat` rewrite (commit `bb21699`) shipped with no design doc, no
  stated problem, unlike every other major change before or after it — even though, in
  hindsight, it did have a real justification. Don't let "the reasoning turned out fine anyway"
  become an excuse to skip writing it down next time; the point of writing it down is finding out
  *before* you build, not being lucky after.

## Non-goals, permanently

These have been proposed or half-considered and are deliberately not happening unless the
mission sentence itself changes:

- Multi-user support, accounts, or auth. Stash is for one person.
- A general-purpose ingestion UI that reimplements vision analysis or conversational review
  inside the web app — Claude Desktop already does this well; don't duplicate it. (A thin
  upload-and-copy-prompt convenience page is fine — see the distinction drawn in the
  ingestion-page discussion; it doesn't touch AI logic, just the two manual steps.)
- Pooling AI-provider capacity across models, predicting reply length with an extra AI call
  before every question, or any other cross-cutting AI-infrastructure feature that isn't tied to
  a named, currently-felt problem (see the AI-tier-overhaul spec's own Non-goals section for the
  precedent).
- Anything whose primary justification is "this is the shape a real system would have."

## What "finished" means

Stash is **finished**, full stop, no further scope owed, when all of the following are true.
This list is meant to be reached, not endlessly amended — resist adding to it without applying
the four-question test above first.

1. You can drop photos in `inbox/{BOX_ID}/`, paste the ingestion prompt into Claude Desktop, and
   get a saved, queryable box. (Done today.)
2. You can ask "do I have X?" and "what am I missing / list all my Y" and get a grounded answer
   that never invents an item. (Done today.)
3. The 3D map loads and reflects the real inventory, with a loading indicator that's honest about
   cold starts instead of looking broken or empty. (Backend done; frontend indicator open — see
   `docs/superpowers/specs/2026-07-18-reduce-cold-start-warmup-design.md` §3.)
4. There is one place (this file, plus `README.md`/`docs/ARCHITECTURE.md`) that accurately
   describes what the app does, with no stale claims.
5. There is no unfinished, half-landed feature sitting in the tree — every plan in
   `.superpowers/sdd/progress.md` is closed out (tests re-run, manual verification done, final
   review done) or explicitly abandoned and removed from scope.

When all five are true: **stop.** Do not open a sixth. New ideas go in this file's "proposed and
rejected" history (add a dated note below) before they go in the codebase, and only get built if
they pass the four-question test and change the mission sentence's own scope, not just add to it.

## Proposed-and-rejected log

*(Add a dated one-line entry here whenever a feature idea is deliberately not built, so future
sessions don't re-propose it without knowing it was already considered.)*

- **2026-07-22: Dual UI version serving via ?ui=old query param.** Temporary development tool
  only — allows comparing old and new frontends at the same backend URL during active
  development. Will be removed once the new UI is finalized. Not exposed in the UI (no toggle
  button), no documentation, purely a dev convenience. The moment the old version is no longer
  useful, delete `frontend/dist-old/` and remove the dual-mount logic from `web_app.py`.
- **2026-07-23: Simulation theme — a third, permanent render identity for the projector.**
  Started as a pure aesthetic want ("it needs to look more visually impressive," not a fixed
  problem) — fails the charter's question #1 outright, by explicit admission during a grilling
  session. Accepted anyway, as a deliberate one-off exception, because it changes *how the
  system is operated* (question #2): it's a third value on the existing `Theme` type
  (`light`/`dark`/`sim`), delivered through the theme toggle mechanism that already exists —
  zero new backend surface, zero new data, zero new AI judgment calls. Scoped and fully designed
  across two grilling sessions before any code was written (see
  `docs/superpowers/plans/2026-07-23-simulation-theme.md`). Not a precedent for skipping the
  four-question test on future purely-aesthetic asks — this one happened to survive question #2
  cleanly; the next one may not.
