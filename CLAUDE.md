# Stash — instructions for Claude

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

`OVERHAUL_PLAN.md` is treated as a historical record of the v2 rewrite's measurements and
decisions, not a living doc — don't feel obligated to keep it current, but don't let it
contradict `README.md`/`ARCHITECTURE.md` either.
