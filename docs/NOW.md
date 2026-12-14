# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-14. Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch (worktree) | Holds | State |
|---|---|---|
| `main` (live v1) | v1, PRs to #55 | live, `app.js?v=130` |
| `v2/core-data` (this checkout) | v2 app, F1-F22, heliosphere, Moon fix, **PL1-PL1c planets + 21 moons (engine 0.8.0)** | local only, base for merges; engine 0.10.0; all checks pass except Nereid moon fix |
| `v2/planets` (../ss-planets) | merged into core-data 2026-12-13 | can delete |
| `v2/nbody` (../ss-nbody) | merged into core-data 2026-12-13 (engine 0.9.1) | can delete; v2 suite re-run 12-14 on core-data: all pass except Nereid (below) |
| `v2/data-cassini` (../ss-cassini) | Cassini-Huygens data, sub-craft, targets fix, SOI flyby speeds (engine 0.6.3) | ready, merges after v2/planets |
| `v2/moon-fix` | merged into core-data | can delete |

## Paused (user, 2026-12-13: usage)
Nothing running. Shell work F13/F14 (mission links, citations) on hold.

## Next actions, in order
Done 12-14: full v2 suite on core-data after the n-body merge (budget, loader 14/14, core 62/62, parity 0 km on 117 flights, render 0 failures, UI 507/507, n-body 17/17). check_moon_fixes never finished before (one huge headless call killed the page; now batched, 00954a4): 20 moons pass, **Nereid fails every decade** (2,600-66,000 km after the fix vs an 80 km bound). Pre-existing, not the merge: the fit samples every ~12 d (1/30 of its period) and its e = 0.75 pericentre pass falls between samples; it needs denser sampling or a different fix form. Engine 0.10.0 (738cdb7): zonal harmonics; Earth's J2 takes the Moon 858 -> 186 km and Earth 11 -> 3 km; J3-J5 add nothing visible.
Done 12-14 (3c44aca): v2 render keeps sampled paths between frames (render/pathcache.js). At a 4x CPU slowdown: Voyager 1 selected 42 -> 20 ms a frame, Saturn system 20 -> 12. What's left: system views spend 40-56% in sphere texture drawImage; the solar view's cost is now projection (rotateWorld) of many points. Not started.
1. Main-belt ring, tested 12-14 with scratch scripts (not in the repo). DE440's other 339 asteroids (71.3 km^3/s^2) as 36-point rings, plus the 4 big asteroids and the Kuiper ring. Max error 1955-2041 with one ring at 2.9 AU: Jupiter 28.5 -> 5.3 km, Saturn 11.9 -> 4.7, Venus 1.10 -> 0.69; Mars 10.8 -> 11.4, Uranus 9.1 -> 11.6, Pluto 12.7 -> 15.7. Two rings split by moments (best: 2.58 AU and 3.19 AU, 42.3% inside, matching the mean radius, sum m a^2 and sum m/a^3): Jupiter 3.4, Mars 11.9, the rest unchanged. Scaling the 4 big asteroids' GM up instead made every planet worse. The rest of the belt is azimuthally uniform at random-phase level; its largest body, (511) Davida, is 5.5% of it. Plan: an analytic ring force in the engine (36 point masses cost 2.5x run time), then a report column. (Numbers are without Earth's J2: rerun.)
1a. Nereid moon fix refit (see above).
1b. Open n-body physics (user to pick): the Moon's remaining 186 km (its own figure and librations, Earth tides, Earth's pole precession, Earth-Moon 1PN; not split up), the Sun's J2 (now one `zonal` line), WH symplectic correctors (Mercury needs 0.1 d steps without them), belt bodies as an engine option.
2. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
3. Merge v2/data-cassini. Renumber engine versions at each merge.

## Open decisions (user)
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* stays local. Code commits before data commits. Fix v1 too for shared bugs.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
