# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-19, late (fields retired, cleanup done: #73, #74). **Next: the STEREO-A audit**, set up below; ready for /clear. Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
Everything is on `main` (through PR #74). Merged branches and worktrees were deleted 2026-12-19.
| Branch | State |
|---|---|
| `main` | live: v1 (`app.js?v=132`) at the root, **v2 at /v2/** (https://ezracc.github.io/solar-system-simulator/v2/) |
| `v2/core-data` | behind main; branch topics off main instead |
| `textured-spheres` | 5 commits not on main, waiting on the user's real-GPU check (postponed by the user); keep |
| `v2/now-stereo-a` | this doc; merge it, then delete |

## Done 2026-12-19
- Lucy pilot live (#67-#71, engine 0.17.0): record `docs/audits/lucy.md`, bounds `docs/fit-reports/audit-bounds.md`. Tools: `arc_fit.py` (`--srp`, `--list-srp`), `event_points.py`, `pull_horizons.py --out`, `fit_small_body_fixes.py`, `measure_small_body_reach.py`.
- **`significance`/`statusNote` retired on audited flights (user):** v1 (#73) and v2 (#74) read `summary` + `goals` ("Why it matters") and `modelNote` ("Notes"), with the old fields as fallback for flights not yet audited. An audit removes both (old text into `history`) and keeps `modelNote` current. `extend_path.py` and `refresh_check.py` use `modelNote`.
- User decisions: STEREO-A's 137,288 km parity allowance is **too high, not signed off**: fix it by auditing STEREO-A. Saturn tour refit: yes, done inside the Cassini audit, along with the Cassini cruise calibration and Mimas (under 450 km, imaged by Cassini). Postponed: `textured-spheres` GPU check, shading-bug permalink.

## Next: STEREO-A audit (`stereo_a`)
Same steps as Lucy (docs/flight-audit-checklist.md; follow `docs/audits/lucy.md` as the worked example). Output to `staging/stereo_a/`; record `docs/audits/stereo_a.md`; code PR (if any tool or engine change) before the data PR.
- **Why now:** v1-vs-v2 parity needs a 137,288 km allowance for it (`check_v2_parity.py`), because its Sun-only legs are far off Horizons: leg 2 (Moon flyby 2006-12-15 to 2007-11-15) ~6.9M km, leg 20 (2023-06 to 2024-05) 0.073 AU, leg 4 0.060 AU, leg 3 0.036 AU (`check_horizons stereo_a`, 2026-12-13; TODO §1 items fold in here). **Goal: the allowance goes away** (parity within the normal limits) and the path stays within 1e-5 r of Horizons.
- **State of the file:** schema 1 (no `schemaVersion`, no fixes, no `ids`), 26 legs, ends at a fixed point 2027-02-25 (Horizons' published trajectory ends 2027-02-26). Still has `significance`/`statusNote`.
- **Evidence already held:** the bounds run (engine 0.16, `staging/bounds/stereoa-{nosrp,srp}-1e-5.json` and `.log`): 2007-01-01 to 2026-11-30 fits in 18 arcs without SRP, 17 with (worst arc rms 673 / 480 km); at 3e-6, 34 arcs. Breaks come every 427-496 days at 0.17-0.25 m/s: steady missing physics (momentum dumps or the cannonball SRP model), not burns. Fitted beta about 1.1e-5. The 2023 pass near Earth fits inside one arc (342 km rms). The 2015 solar conjunction is a short odd arc (47 d, beta 3.6e-5). Archived Horizons responses: `sources/horizons/check_horizons/` (736 files), `fit_horizons_path/`, `event_points/`, `arc_fit/`; fetch only what is missing (it is an active craft).
- **Steps:**
  1. Horizons record -234, Sun-centred (`500@10`; lesson from Lucy). Note revision, fit-through, kernels.
  2. `arc_fit.py stereo_a --start 2006-10-26 --stop 2027-02-26 --srp --json staging/stereo_a/arcs-srp.json` (and without `--srp`). Include the launch (2006-10-26) and the Moon flyby (2006-12-15; STEREO-A had one, STEREO-B two) in the span; the bounds run started 2007-01-01.
  3. Decide the cadence breaks: a regular dump schedule makes them real events (record as such) rather than burns; this is the TODO §0 "cadence rule" for `arc_fit.py` (code PR if built). If SRP needs more than the cannonball model, record it and use fixes meanwhile (audit plan: physics first, waypoints as evidence).
  4. `event_points.py` at each encounter (Moon flyby; 2023 Earth pass; conjunction), `pull_horizons.py --out staging/stereo_a/` to write schema 2 with fixes and `forces.srp`. No small bodies to fix.
  5. Narrative (§5): summary, goals, route, findings (3D Sun, CME tracking, Earth-side return 2023), surprises (STEREO-B lost 2014), modelNote; chapters (Moon gravity assist, observations); milestones; story. Structured sources.
  6. `check_v2_parity.py` with the staged file: remove the `stereo_a` allowance once it passes. v2 build, UI checks. v1 reads the same file (fix v1 if parity shows a v1-only bug).
- **After STEREO-A:** Solar Orbiter (Venus flyby 2026-12-24: record as flown), Hera arrival, Mars orbiters (fits end 2027-01-15), Mio, MMX, Tianwen-2, then ended craft with Horizons data. STEREO-B is ended: after the active ones.

## Waiting on the user
- Lucy record review items (`docs/audits/lucy.md` end): v1 bounds sign-off (audit-bounds §0).
- Parity allowances for the planet position fixes (PL1) still unsigned.
- Postponed by the user: `textured-spheres` GPU check; shading-bug permalink.

## Other next actions
1. Engine accuracy only if the user asks: Triton 75 km out of plane, Uranus Ariel-Oberon 200-570 km, Saturn Dione 628 km (with Cassini), Phobos 19 km/yr.
2. Tabled (TODO §5a): shading bug, path-stroke speed-ups, real-hardware checks.
3. Next data pull due after 2026-12-29 (the active-craft audits cover most of it).

## Standing rules (details in CLAUDE.md and memory)
- v2/* pushes and merges to main by PR since 2026-12-16 (live at /v2/). A v2 merge shouldn't touch v1 files unless the change is meant for both (say so in the PR). Code commits before data commits.
- Shell work F13/F14 (mission links, citations) still on hold (paused 2026-12-13).
- Source archives (git-ignored): sources/pdfs/, sources/horizons/ with tracked CITATIONS.md; Horizons fetches only for active/new craft (tools/source_store.py).
- Fix v1 too for shared bugs. Renumber engine versions at each merge; run tools/check_frames.py after touching frame/pole code.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
- v2 URL: only pane choices write it; the exact view goes out by Share (permalink). Don't make playing or the camera rewrite the URL.
