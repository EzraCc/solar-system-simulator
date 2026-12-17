# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-16 (late). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch (worktree) | Holds | State |
|---|---|---|
| `main` (live v1) | v1, PRs to #55 | live, `app.js?v=131`, v2 at /v2/ |
| `v2/core-data` (this checkout) | v2 app, F1-F22, heliosphere, Moon fix, **PL1-PL1c planets + 21 moons (engine 0.8.0)** | pushed + merged to main 2026-12-16 (v2 live at /v2/), base for merges; engine 0.12.0; all checks pass except Nereid moon fix |
| `v2/planets` (../ss-planets) | merged into core-data 2026-12-13 | can delete |
| `v2/nbody` (../ss-nbody) | merged into core-data 2026-12-13 (engine 0.9.1) | can delete; v2 suite re-run 12-14 on core-data: all pass except Nereid (below) |
| `v2/data-cassini` (../ss-cassini) | Cassini-Huygens data, sub-craft, targets fix, SOI flyby speeds | merged into core-data and main 2026-12-16 as engine 0.13.0 (v1 app.js?v=131); can delete |
| `v2/moon-fix` | merged into core-data | can delete |

## Paused (user, 2026-12-13: usage)
Nothing running. Shell work F13/F14 (mission links, citations) on hold.

## Next actions, in order
Done 12-14: full v2 suite on core-data after the n-body merge (budget, loader 14/14, core 62/62, parity 0 km on 117 flights, render 0 failures, UI 507/507, n-body 17/17). check_moon_fixes never finished before (one huge headless call killed the page; now batched, 00954a4): 20 moons pass, **Nereid fails every decade** (2,600-66,000 km after the fix vs an 80 km bound). Pre-existing, not the merge: the fit samples every ~12 d (1/30 of its period) and its e = 0.75 pericentre pass falls between samples; it needs denser sampling or a different fix form. Engine 0.10.0 (738cdb7): zonal harmonics; Earth's J2 takes the Moon 858 -> 186 km and Earth 11 -> 3 km; J3-J5 add nothing visible.
Done 12-14 (3c44aca): v2 render keeps sampled paths between frames (render/pathcache.js). At a 4x CPU slowdown: Voyager 1 selected 42 -> 20 ms a frame, Saturn system 20 -> 12. What's left: system views spend 40-56% in sphere texture drawImage; the solar view's cost is now projection (rotateWorld) of many points. Not started.
Done 12-14: engine 0.11.0, `rings` (a belt's mass as analytic rings about a host body). DE440's other 339 asteroids as two rings about the Sun (2.58 AU with 42.3%, 3.19 AU; tools/fit_belt_rings.py), with Earth's J2-J5: Jupiter 29 -> 6.1 km, Saturn 12 -> 4.7, Earth 3.2 -> 2.3, Venus 1.1 -> 0.7; Mars 11 -> 12, Uranus 9 -> 12, Pluto 13 -> 16 (cancellations gone). As 36 orbiting points per ring Jupiter is 3.4 (the belt responds to Jupiter; a rigid ring can't), at 3x the cost. Self-checks 20/20, core 62/62.
Done 12-14: main-belt alternatives tested, not adopted (user: a few km over 45 years is under a second along the orbit, not worth more Horizons data, bodies and run time): orbiting point rings (Jupiter 6.1 -> 3.4 km, 3x cost), tracking ten asteroids (Saturn 4.7 -> 0.9, Jupiter 4.5, Mars no better). Record: docs/fit-reports/nbody-belt.md (tools/check_nbody_belt_options.py, names the six). Errors split along/off the path (timing vs path shape): the options shift timing <1 s and paths <=1.5 km. Sol model limits in engine/README.md: Mercury-Saturn <0.5 s along, paths within 0.7 km (Earth 2); Uranus-Pluto 5-14 km off their paths; the Moon ~3 min along, 69 km out of plane.
Done 12-14/16 (f18e788, 3bc3620): engine 0.12.0, the Moon's error split up and closed: 186 -> 0.24 km over 1955-2041. The 69 km out of plane was a bug: the check scripts' Earth pole was tilted the wrong way (-y). Then EIH (`relativity: 'eih'`, every body's 1PN terms; 162 -> 31 km, a mean-motion drift), the Moon's figure (`figure`: J2M, C22M about IAU axes; -> 5.4), Earth's tides (`tides`, DE430 three bands; -> 0.23, ndot -26.2"/cy^2 vs -25.82). The Sun's J2 (existing `zonal`) takes Mercury 5.6 -> 0.46 km (EIH had unmasked it), Earth -> 0.47. Run 18 -> 44 s. Not adopted (record: docs/fit-reports/nbody-moon.md, tools/check_nbody_moon_options.py, tools/nbody_moon_terms.js): Earth's pole precession (0.24 -> 0.04 km on the Moon), a librationless figure, degree 3 about principal axes. Self-checks 25/25, core 62/62; belt record re-run on the new model (deltas same to 0.02 km). Read the DE430 report's equations with the pdf skill (memory: reference_pdf-reading).
Done 12-16 (5b8f4b2): tools/check_frames.py pins frame and sign conventions to Horizons data (every copy of the equatorial-to-ecliptic rotation, every hand-written pole, the Moon's IAU axes; 11/11). History: no sign was ever toggled; each sign bug was fixed once. Run it after touching frame, pole or rotation code (engine/README.md, "Frames and signs").
1a. Nereid moon fix refit (see above).
1b. Open n-body physics (user to pick): WH symplectic correctors (Mercury needs 0.1 d steps without them), belt bodies as an engine option, Uranus-Pluto 5-14 km off their paths (likely the 30 untracked KBOs; untested). Moon and Sun's J2: done (0.12.0).
2. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
3. Done 12-16: v2/data-cassini merged (engine 0.13.0); full suite passes (loader 14/14, core 62/62, schema2, subcraft, planet states, parity 0 km on 117, render 0 failures, UI 507/507).

## Open decisions (user)
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* pushes and merges to main by PR since 2026-12-16 (live at /v2/; v1 files untouched). Code commits before data commits.
- Source archives (git-ignored): sources/pdfs/, sources/horizons/ with tracked CITATIONS.md; Horizons fetches only for active/new craft (tools/source_store.py). Fix v1 too for shared bugs.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
