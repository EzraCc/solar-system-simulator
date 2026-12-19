# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-19 (Lucy pilot staged, waiting on review; before that: speed-ups #64 and Share/permalink #65 merged and live; UI, display and shading tabled by the user; **next: mission work**; ready for /clear). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
Everything is on `main` (PRs #56, #57, #60-#65): v1, the v2 app, engine 0.15.0, Cassini-Huygens schema 2, render speed-ups, Share. Nothing in flight except this doc PR (`v2/now-after-65`).
| Branch (worktree) | State |
|---|---|
| `main` | live: v1 (`app.js?v=131`) at the root, **v2 at /v2/** (https://ezracc.github.io/solar-system-simulator/v2/) |
| `v2/core-data` | behind main; keep as the v2 working branch, update from main before use, or branch topics off main |
| `v2/nereid-fix`, `v2/nbody-systems`, `v2/draw-speed`, `v2/camera-url`, `v2/now-after-65` (once merged) | merged; delete with the cleanup |
| `v2/planets` (../ss-planets), `v2/nbody` (../ss-nbody), `v2/moon-fix` (../ss-moon-v2), `v2/data-cassini` (../ss-cassini) | fully merged; delete branches + worktrees when the user OKs cleanup |
| `v2/plan` | old plan drafts, superseded by docs/ux-plan.md on main; delete with the cleanup |
| `textured-spheres` | 5 commits not on main, still waiting on the user's real-GPU check; keep |
| `data-pull-2026-12-10`, remote `map-m1`, `fix-hyperbolic-velocity` | merged; delete with the cleanup |

## Done 2026-12-17/18
- PR #64, drawing speed-ups part 1: sphere sprite cache (impostors: reuse a body's last WebGL rendering until it would change by 0.5 device px), shared Saturn ring pieces (`saturnRingQuads`, LOD by size), cached starfield. At 4x CPU: Saturn 8.0 -> 4.2 ms, Solar System 17.1 -> 13.0. New `tools/profile_v2_frames.py`. The old "40-56% in drawImage" did not reproduce (main-thread drawImage is only queued; GPU cost unmeasurable on headless WSL).
- PR #65, URL rules + Share (user): the URL changes only on pane choices (tab, flight, body, viewer, scope, chapter jump, date picker); never on play, playhead or camera. "Share this view" (Display menu, More tab) gives a permalink: selection, `date=YYYY-MM-DDTHH:MM` (UTC), camera (`yaw`, `pitch`, `zoom`, `hold`/`camx`/`camy`, system `skm`/`spx`/`spy`). UI checks 510/510.
- Tabled by the user 12-18 (UI later, phone speed fine, display waits): Solar System view shading bug (Jupiter/Saturn lit on the far side, likely `drawBody` ignoring a Sun behind the planet), speed-ups part 2 (path strokes), sprite-cache GPU measure. All in docs/TODO.md §5a "Tabled 2026-12-18".

## Lucy pilot, 2026-12-19 (branch `v2/audit-tools`)
- Tools: `tools/arc_fit.py` (W1), `tools/event_points.py`; `pull_horizons.py` handles flights without a tour and writes to staging (`--out`).
- Staged: `staging/lucy/lucy.json` (120 Horizons fixes, all legs within §7.1; narrative, chapters, timeline, structured sources). Record: `docs/audits/lucy.md`. Bounds v1: `docs/fit-reports/audit-bounds.md`.
- Findings: SRP dominates Lucy's coasting residuals; the drawn asteroids missed Lucy by 54,000 km to 5.8M km; craft records on DE430 sit ~70 km off DE441's barycentre (ask Sun-centred).
- Engine 0.16.0 merged (#67): optional SRP term (`srp: {beta}`), used by `arc_fit.py --srp`; Lucy records `forces.srp` (recheck via `arc_fit.py --list-srp`). Small-body fixes (`engine/smallbodyfixes.js`, `tools/fit_small_body_fixes.py`, standard audit step): Lucy's targets within 0.2 km of Horizons at every flyby.
- Lucy data merged (#68), reach (#69). Engine 0.17.0 on `v2/small-body-nbody`: small bodies moved by n-body physics while a mission heads to them (previous to next flight event), fixes in each flight's path file. Next: the same for v1.

## Waiting on the user
- Merge the engine 0.17.0 PR. Still open from the Lucy record: the significance/statusNote handling, the v1 bounds, v1 asteroid positions, the n-body extension option.
- A Share permalink of the shading bug, when they come back to the UI.
- OK to delete the merged branches and worktrees listed above.

## Next actions, in order
Record of the engine work: docs/v2-port-plan.md session log, engine/README.md, docs/fit-reports/nbody-*.md.
1. **Mission work = the full audit, one mission at a time (user, 12-18).** Plan, scope and order: docs/flight-audit-checklist.md (rewritten 12-18; TODO §0).
   - First pass: narrative (database + story versions) and physics (per-mission arc fit, which is W1 run mission by mission, plus event points at each encounter). Instruments and new images deferred.
   - Steps: §0 calibrate bounds (STEREO-A, Cassini cruise, a clean coast; 1% gravity fraction; Nereid window), then **the pilot, Lucy** (user, 12-18), end to end for the user's OK, then parallel.
   - Order: active interplanetary craft (covers the data pull for them: Solar Orbiter Venus flyby 12-24, Hera arrival, Mars orbiter fits end 2027-01-15, Mio, MMX, Tianwen-2), then ended craft with Horizons data, then backwards.
   - STEREO-A is just another mission (TODO §1 items fold in). Moon and Lagrange-point missions deferred (TODO §5).
   - Output to `staging/<flight>/` (git-ignored), moved into data/ when accepted.
2. Engine accuracy only, if the user asks: Triton 75 km out of plane, Uranus Ariel-Oberon 200-570 km, Dione 628 km, Phobos 19 km/yr.
3. Tabled (TODO §5a): shading bug, path-stroke speed-ups, real-hardware checks (`textured-spheres` GPU, phone).

Not scheduled (TODO §5): "Bodies shown" view options (ux-plan §3.1) and the phone cost of hidden bodies.

## Open decisions (user)
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* pushes and merges to main by PR since 2026-12-16 (live at /v2/). A v2 merge shouldn't touch v1 files unless the change is meant for both (say so in the PR). Code commits before data commits.
- Shell work F13/F14 (mission links, citations) still on hold (paused 2026-12-13).
- Source archives (git-ignored): sources/pdfs/, sources/horizons/ with tracked CITATIONS.md; Horizons fetches only for active/new craft (tools/source_store.py).
- Fix v1 too for shared bugs. Renumber engine versions at each merge; run tools/check_frames.py after touching frame/pole code.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
- v2 URL: only pane choices write it; the exact view goes out by Share (permalink). Don't make playing or the camera rewrite the URL.
