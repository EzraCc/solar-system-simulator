# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-16 (late; Nereid fix done on v2/nereid-fix). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
`main` has v1, the v2 app, engine 0.13.0, Cassini-Huygens schema 2 (PRs #56, #57, #60). In flight: `v2/nereid-fix` (engine 0.14.0, PR open).
| Branch (worktree) | State |
|---|---|
| `main` | live: v1 (`app.js?v=131`) at the root, **v2 at /v2/** (https://ezracc.github.io/solar-system-simulator/v2/) |
| `v2/nereid-fix` (this checkout) | Nereid two-body-arc fix + docs; branched off v2/core-data; PR to main |
| `v2/core-data` | main + docs commits (Nereid diagnosis, inclusion rule); keep as the v2 working branch, branch topics off it or main |
| `v2/planets` (../ss-planets), `v2/nbody` (../ss-nbody), `v2/moon-fix` (../ss-moon-v2), `v2/data-cassini` (../ss-cassini) | fully merged; delete branches + worktrees when the user OKs cleanup |
| `v2/plan` | old plan drafts, superseded by docs/ux-plan.md on main; delete with the cleanup |
| `textured-spheres` | 5 commits not on main, still waiting on the user's real-GPU check; keep |
| `data-pull-2026-12-10`, remote `map-m1`, `fix-hyperbolic-velocity` | merged; delete with the cleanup |

## Done 2026-12-16 (this session)
- v2/nbody-kbo merged to main as PR #60.
- Nereid moon fix rebuilt as two-body arcs about the Neptune barycentre (branch v2/nereid-fix, engine 0.14.0): all decades within bound (0.81-0.87 checked daily through the engine), 714 fixes for 8,451 coefficients; cause was Neptune's 74 km Triton wobble aliased on the 12-d grid plus the e=0.75 pericentre. Record: docs/fit-reports/moons-nereid.md. Full v2 suite passes.
- Inclusion rule (user, 12-16): any body a mission interacted with is drawn, whatever its size (docs/satellite-addition-spec.md §0); Nereid stays (Voyager 2). Audit item in TODO §5.
- n-body item 1 (user picked option 3): DE440's 30 KBOs tracked and the Kuiper ring made analytic in the Sol model: Uranus/Neptune/Pluto 12/6.3/16 -> 1.7/1.5/1.2 km, every path within 1.2 km, run 43 s. Branch v2/nbody-kbo; record in docs/fit-reports/nbody.md, engine/README.md. Not taken: WH correctors (only if long runs need WH), belt bodies option.
- Push policy: PUSH FREELY now includes v2/* (CLAUDE.md). v2 is live so the user can try it on a phone.
- Source archives (git-ignored, `tools/source_store.py`): `sources/horizons/` (all Horizons caches moved there, ~9.7 GB, shared by every worktree) and `sources/pdfs/` (5 cited PDFs). Tracked `CITATIONS.md` in each, with access dates; `tools/source_store.py --citations` refreshes the Horizons table. Horizons policy: fetch only for active and new craft, add files only.
- Merged v2/data-cassini: engine 0.6.1-0.6.3 on that branch renumbered to 0.13.0; it also changes v1 (app.js, index.html, data/flights/cassini.json). Full suite after the merge: loader 14/14, core 62/62, schema2, subcraft, planet states, parity 0 km on 117 flights, render 0 failures, UI 507/507, budgets met.

## Waiting on the user
- PR for v2/nereid-fix (Nereid two-body-arc fix, engine 0.14.0).
- Phone and GPU tests (step 5 below).
- After those, OK to delete the merged branches and worktrees listed above.

## Next actions, in order
Record of the 12-14/16 engine work (n-body 0.9-0.12, belt, Moon, frames check): docs/v2-port-plan.md session log, engine/README.md, docs/fit-reports/nbody-*.md.
1. Bodies plan (user, 12-16; TODO §5, ux-plan §3.1 "Bodies shown"): the mission audit adds every body a craft interacted with; view options with per-kind toggles and a minimum-diameter slider (Sol vs planet views) and a "Mission bodies only" toggle; physics uses all bodies whether shown or not; test the phone cost of hidden bodies later (simplified model as the fallback).
2. Other planet-moon systems: engine 0.12.0 gave the Earth-Moon system the host's zonal harmonics (Earth J2-J5), the moon's figure (J2M, C22M), tides and EIH. Test whether the other systems need the same (Jupiter, Saturn, Uranus, Neptune, Mars, Pluto-Charon): measure each term's effect on the moons against Horizons, as tools/check_nbody_moon_options.py did for the Moon, and adopt only terms needed to bring a moon within its bound (memory: accuracy vs cost).
3. Drawing speed-ups: system views spend 40-56% in sphere texture drawImage; the solar view's cost is projection (rotateWorld) of many points. Profile at 4x CPU.
4. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
5. Verify on real hardware (user): GPU check of `textured-spheres`, phone test of /v2/; then fix what they find.
6. Data pull, not before 2026-12-20 (docs/TODO.md §1): active craft only, new data only, into sources/horizons/. In it: Solar Orbiter Venus flyby 12-24 as flown, Mars orbiter fits end 2027-01-15, BepiColombo Mio (MOSIF ejection 12-16, no Horizons track).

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
