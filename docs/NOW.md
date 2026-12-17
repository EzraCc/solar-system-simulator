# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-17 (drawing speed-ups part 1 on `v2/draw-speed`, PR open). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
Everything is on `main` (PRs #56, #57, #60, #61, #62): v1, the v2 app, engine 0.15.0 (optional n-body terms), Cassini-Huygens schema 2. In flight: `v2/draw-speed` (render speed-ups).
| Branch (worktree) | State |
|---|---|
| `main` | live: v1 (`app.js?v=131`) at the root, **v2 at /v2/** (https://ezracc.github.io/solar-system-simulator/v2/) |
| `v2/core-data` (this checkout) | behind main (its doc commits went in with #62); keep as the v2 working branch, update from main before use, or branch topics off main |
| `v2/nereid-fix`, `v2/nbody-systems` | merged as #61, #62; delete with the cleanup |
| `v2/planets` (../ss-planets), `v2/nbody` (../ss-nbody), `v2/moon-fix` (../ss-moon-v2), `v2/data-cassini` (../ss-cassini) | fully merged; delete branches + worktrees when the user OKs cleanup |
| `v2/plan` | old plan drafts, superseded by docs/ux-plan.md on main; delete with the cleanup |
| `textured-spheres` | 5 commits not on main, still waiting on the user's real-GPU check; keep |
| `data-pull-2026-12-10`, remote `map-m1`, `fix-hyperbolic-velocity` | merged; delete with the cleanup |

## Done 2026-12-17
- Planet-moon systems tested term by term (tools/check_nbody_systems.py, docs/fit-reports/nbody-systems.md): Mars, Pluto, Neptune, Uranus, Jupiter, Saturn against Horizons, constants from the JPL satellite ephemeris headers (sources/naif/). No system holds max(1e-5 r, 10 km) for decades even with every term (along-track drift from a single start state), so the simulator keeps Horizons fixes for moons.
- Engine 0.15.0 (PR #62): optional terms for others' use (exosystems, teaching): figure.terms (field of any degree, exact gradient), figure.rotation {locked}, zonal.rotation (moving pole), tides {k2, lag}, reach, integrate off. Self-checks 31/31; Sol tables unchanged; Mars field 15x -> 1.8x base cost.
- TODO added: NASA Eyes positions (§5b), physics education layer (§5a).
- Bound for moons is max(1e-5 r, 10 km); short spans for slow systems (Mars ±1 yr took 3.5 min vs 1.5 h).

## Done 2026-12-16
- v2/nbody-kbo merged to main as PR #60.
- Nereid moon fix rebuilt as two-body arcs about the Neptune barycentre (merged as PR #61, engine 0.14.0): all decades within bound (0.81-0.87 checked daily through the engine), 714 fixes for 8,451 coefficients; cause was Neptune's 74 km Triton wobble aliased on the 12-d grid plus the e=0.75 pericentre. Record: docs/fit-reports/moons-nereid.md. Full v2 suite passes.
- Inclusion rule (user, 12-16): any body a mission interacted with is drawn, whatever its size (docs/satellite-addition-spec.md §0); Nereid stays (Voyager 2). Adding missing interacted bodies is now part of the full mission audit (docs/flight-audit-checklist.md §3), not a separate plan item.
- n-body item 1 (user picked option 3): DE440's 30 KBOs tracked and the Kuiper ring made analytic in the Sol model: Uranus/Neptune/Pluto 12/6.3/16 -> 1.7/1.5/1.2 km, every path within 1.2 km, run 43 s. Branch v2/nbody-kbo; record in docs/fit-reports/nbody.md, engine/README.md. Not taken: WH correctors (only if long runs need WH), belt bodies option.
- Push policy: PUSH FREELY now includes v2/* (CLAUDE.md). v2 is live so the user can try it on a phone.
- Source archives (git-ignored, `tools/source_store.py`): `sources/horizons/` (all Horizons caches moved there, ~9.7 GB, shared by every worktree) and `sources/pdfs/` (5 cited PDFs). Tracked `CITATIONS.md` in each, with access dates; `tools/source_store.py --citations` refreshes the Horizons table. Horizons policy: fetch only for active and new craft, add files only.
- Merged v2/data-cassini: engine 0.6.1-0.6.3 on that branch renumbered to 0.13.0; it also changes v1 (app.js, index.html, data/flights/cassini.json). Full suite after the merge: loader 14/14, core 62/62, schema2, subcraft, planet states, parity 0 km on 117 flights, render 0 failures, UI 507/507, budgets met.

## Waiting on the user
- Phone and GPU tests (step 5 below).
- After those, OK to delete the merged branches and worktrees listed above.

## Next actions, in order
Record of the 12-14/16 engine work (n-body 0.9-0.12, belt, Moon, frames check): docs/v2-port-plan.md session log, engine/README.md, docs/fit-reports/nbody-*.md.
1. Planet-moon systems: done (above). Open, engine accuracy only (not the simulator), only if the user asks: Triton 75 km out of plane (pole model), Uranus Ariel-Oberon 200-570 km along-track (GMs, start state), Dione 628 km (Enceladus resonance, Helene), Phobos 19 km/yr (libration, seasonal J2, rotation model).
2. Drawing speed-ups, part 1 done 12-17 (branch `v2/draw-speed`): sphere sprite cache, shared Saturn ring pieces, cached starfield; at 4x CPU Saturn 8.0 -> 4.2 ms, Solar System 17.1 -> 13.0 (tools/profile_v2_frames.py). The old "40-56% in drawImage" did not reproduce: on the main thread drawImage is ~0.1 ms (only queued); the sphere's real cost is on the GPU, which headless WSL can't measure (software GL only), so the sprite cache's gain needs the phone test. Next: the Solar System view's path strokes (strokeWorld 7.5 ms a frame: drop sub-pixel points, no per-point arrays).
3. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
4. Verify on real hardware (user): GPU check of `textured-spheres`, phone test of /v2/; then fix what they find.
5. Data pull, not before 2026-12-20 (docs/TODO.md §1): active craft only, new data only, into sources/horizons/. In it: Solar Orbiter Venus flyby 12-24 as flown, Mars orbiter fits end 2027-01-15, BepiColombo Mio (MOSIF ejection 12-16, no Horizons track).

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
