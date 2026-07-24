# Task 4 report: Bloom post-processing (Simulation theme)

Branch: `v3.2`
Base: `5e13aab` — Head: `fb23562`

## Summary
Implemented all 9 steps from `task-4-brief.md` verbatim in `frontend/src/lib/scene.ts`:
1. Added imports for `EffectComposer`, `RenderPass`, `UnrealBloomPass`, `OutputPass` from
   `three/examples/jsm/postprocessing/*`.
2. Added `BLOOM_STRENGTH = 0.5`, `BLOOM_RADIUS = 0.4`, `BLOOM_THRESHOLD = 0.2` constants right
   after `INFINITE_GRID_PLANE_SIZE`.
3. Built `composer` (EffectComposer + RenderPass + UnrealBloomPass + OutputPass) right after
   `renderer.toneMappingExposure = 1.1`.
4. `resize()` now also calls `composer.setSize(width, height)`.
5. `tick()` renders through `composer.render()` when `isSimTheme(document.documentElement.dataset.theme)`
   is true, otherwise falls back to `renderer.render(scene, camera)` for light/dark.
6. `dispose()` now calls `composer.dispose()`, `bloomPass.dispose()`, `outputPass.dispose()`
   before `renderer.dispose()`.

No new color literals were introduced (bloom constants are numeric tuning params, not colors),
so no `resolveToken` calls were needed. No new exports were added — matches the brief's
"internal to createScene" contract.

## Verification
- `npx vitest run`: 5 test files pass in full, 1 file (`projectionStatus.test.ts`) has the 3
  pre-existing unrelated failures documented in my task instructions (`item_count`/
  `ProjectionStageStatus` type mismatches unrelated to scene.ts). `scene.test.ts` passes in full.
  Totals: 74 pass / 3 fail (baseline) out of 77.
- `npm run build` (tsc -b): fails with the same pre-existing baseline errors in `App.tsx`,
  `api.ts`, `projectionStatus.test.ts`, `DevPage.tsx` — zero errors in `scene.ts`. No new tsc
  errors introduced by this change.
- Manual browser check via `?tune=1` (TunePage, which drives `createScene` directly):
  - Page loaded, scene rendered, only pre-existing warnings appeared in console (RGBELoader
    deprecation notice, GLSL double-precision warnings from the standard shader compile) — no
    new errors from adding the composer/bloom passes.
  - TunePage has no theme-switch UI, so I forced the Simulation branch via
    `document.documentElement.dataset.theme = 'sim'` in the JS console tool. After forcing sim
    theme and letting the scene keep rendering (~1.5s of continued frames), no new console errors
    or exceptions appeared — confirms `composer.render()` executes without throwing across
    multiple frames with the bloom pass active.
  - Did NOT get a literal visual screenshot: the Browser pane's `computer` screenshot action
    timed out after 30s, consistent with the documented sandbox limitation (backgrounded tab
    throttles requestAnimationFrame for animated WebGL content). This was flagged ahead of time as
    an expected limitation, not a new bug. Substituted with the console/exception check above plus
    code-level review of the render branch: the `isSimTheme` gate is exactly right (only `'sim'`
    takes the composer path; light/dark render straight to canvas exactly as before this task).
  - Did not visually confirm the bloom's rim glow, proportional scaling on window resize, or the
    absence of "too many WebGL contexts" warnings across repeated reloads — these require actual
    rendered pixels / multiple reload cycles the sandboxed pane can't reliably produce. The
    dispose symmetry (every construction — `composer`, `bloomPass`, `outputPass` — has a matching
    dispose call, verified by code inspection) is the strongest available evidence against a
    context leak; a human should still eyeball this in a real browser per Step 7 of the brief.

## Commit
`fb23562` on top of `5e13aab` — "feat: uniform bloom for Simulation theme", 1 file changed
(`frontend/src/lib/scene.ts`, 37 insertions, 1 deletion).
