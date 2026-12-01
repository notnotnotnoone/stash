# Stash — instructions for Claude
IF NOT HAVING A CONVERSATION\BACK AND FORTH WITH THE USER, USE THE /CAVEMAN SKILL. 
## Check docs/agents/ANTI_CREEP.md before proposing or building new scope

`docs/agents/ANTI_CREEP.md` is a hard boundary, not a suggestion — it exists because this
project's owner builds agentic frameworks professionally, and that mindset produces unasked-for
infrastructure on personal projects. Before proposing a new feature, a new endpoint, a new
service, or any design doc, read `ANTI_CREEP.md` and run its four-question test. If a feature
doesn't pass, say so directly instead of building it, and suggest logging it in that file's
proposed-and-rejected history instead. Also check `ANTI_CREEP.md`'s "What finished means"
section before treating any new work as owed scope — if all five criteria are already met, the
default answer to "should we build X" is no, not "sure, why not."

## Keep documentation current as you work

`README.md` and `docs/ARCHITECTURE.md` describe the app as it exists today, not as it existed
at some past version. When a change lands that makes either one inaccurate — a changed
endpoint, a renamed/removed frontend concept, a new setup step — update the doc in the same
piece of work, not as a deferred cleanup pass.

This isn't hypothetical: this repo's docs were allowed to drift stale across the `/search` →
`/chat` rewrite (README and `OVERHAUL_PLAN.md` both kept describing the old single-shot
endpoint well after it was gone), and it took a direct question from the user to notice. Don't
let that repeat. If you're mid-way through a larger change and updating the docs now would mean
documenting something twice (e.g. a contract that's about to change again), it's fine to defer
— but say so explicitly and note what's stale and why, rather than leaving it silently wrong.

`docs/agents/OVERHAUL_PLAN.md` is treated as a historical record of the v2 rewrite's measurements and
decisions, not a living doc — don't feel obligated to keep it current, but don't let it
contradict `README.md`/`ARCHITECTURE.md` either.

## Explain things in plain language

The user is not code-savvy. When explaining a design, a tradeoff, or how something works —
in conversation, not in code comments or docs meant for other engineers — explain it like you're
talking to your mom: no jargon, no unexplained acronyms, plain everyday words and concrete
analogies instead of technical terms. If a technical term is unavoidable, define it in the same
breath the first time it's used. This applies to explanations and discussion, not to the code
itself or to technical docs like ARCHITECTURE.md, which should stay precise and technical for
future engineers (including future Claude).
    