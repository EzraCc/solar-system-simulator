# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-20. **First audit batch (STEREO-A, Parker, BepiColombo) is staged**; user decisions recorded; next is the tools code PR (TODO §0 "First batch"). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
Everything is on `main` (through PR #74). Merged branches and worktrees were deleted 2026-12-19.
| Branch | State |
|---|---|
| `main` | live: v1 (`app.js?v=133`, deprecated prototype) at the root, **v2 at /v2/** (https://ezracc.github.io/solar-system-simulator/v2/) |
| `v2/core-data` | behind main; branch topics off main instead |
| `textured-spheres` | 5 commits not on main, waiting on the user's real-GPU check (postponed by the user); keep |
| `v2/now-stereo-a` | this doc and TODO (PR #75); merge it, then delete |

## Done 2026-12-19
- Lucy pilot live (#67-#71, engine 0.17.0): record `docs/audits/lucy.md`, bounds `docs/fit-reports/audit-bounds.md`. Tools: `arc_fit.py` (`--srp`, `--list-srp`), `event_points.py`, `pull_horizons.py --out`, `fit_small_body_fixes.py`, `measure_small_body_reach.py`.
- **`significance`/`statusNote` retired on audited flights (user):** v1 (#73) and v2 (#74) read `summary` + `goals` ("Why it matters") and `modelNote` ("Notes"), with the old fields as fallback for flights not yet audited. An audit removes both (old text into `history`) and keeps `modelNote` current. `extend_path.py` and `refresh_check.py` use `modelNote`.
- User decisions: STEREO-A's 137,288 km parity allowance is **too high, not signed off**: fix it by auditing STEREO-A. Saturn tour refit: yes, done inside the Cassini audit, along with the Cassini cruise calibration and Mimas (under 450 km, imaged by Cassini). Postponed: `textured-spheres` GPU check, shading-bug permalink.

## Next: first audit batch (staged 2026-12-19/20)
Staged in `staging/{stereo_a,psp,bepicolombo}/` (git-ignored), each with `audit-record.md`; nothing in `data/` yet. Work list: `docs/TODO.md` §0 "First batch".
1. **Tools code PR** (Sonnet): Horizons plans and event points for the three, the Moon and Mercury, fixed-beta and mass-history options in `arc_fit.py`, staged-file parity, orbit-phase `--out`.
2. **Engine leg type: coasts drawn by n-body + SRP** (Opus, own PR; user: "good physics rather than constant data polling"), with thermal re-radiation optional.
3. **Ion engines** (thrust and mass loss), BepiColombo first.
4. Rerun the three audits from committed tools, then a data PR per mission.
- **User decisions 2026-12-20:** Parker maps to 2033 (Horizons end; predicted fixes labelled projected), the 2026-02-02 Venus pass is shown (event points; not a gravity assist), assumed reflectivity is fine where none is published. Launch second never needed (all flights). BepiColombo: area-form SRP recorded; Mercury orbit phases refit to the latest kernel; MPO and Mio split as sub-craft, the stack ends at separation and MPO continues from its state; look for JAXA data for Mio (Japanese sources too). Always fix citations inside the audit; tier sources (navigation > primary > secondary). Active craft: pull fresh data and sources as needed.
- **Parker citations fixed 2026-12-20:** the navigation papers (Jones 2017, Vaquero 2023, in `sources/pdfs/`) give the shield's reflectivity (diffuse, cr 1.667) and a manoeuvre table matching every Horizons step through 2022. Sourced SRP model holds (36 arcs vs 35 fitted).
- **More decisions 2026-12-20:** STEREO-A unloads as a dated list (190 known from the mission's weekly reports); Parker mass from NSSDCA, the press-kit conflict noted; Parker's 2026-02-02 Venus pass left out of the phases (1.51 million km, ~18 m/s, no findings); Mio track calculated from the separation state (matches JAXA's planned orbit within 14 km once timing is matched); BepiColombo separation altitude 8,489 km from Horizons' states. Finish the fixes before moving staged to data. Near-term: a local-only review pipeline (TODO). Postponed: Lucy sign-off, textured-spheres GPU check, shading-bug permalink.
- **Done 2026-12-20 (background agents):** STEREO-A fresh pull, Horizons error email with CSV (`contacts/stereo_a-horizons/`), mass-loss test, citations; BepiColombo parity run, engine rerun, MPO/Mio split, orbit-phase refit, Mio data search, citations, ion-thrust plan.
- **After the batch:** Solar Orbiter (Venus flyby 2026-12-24: record as flown), Hera arrival, Mars orbiters, Mio, MMX, Tianwen-2, then ended craft with Horizons data. STEREO-B after the active ones.

## Waiting on the user
- Lucy record review items (`docs/audits/lucy.md` end): bounds sign-off (audit-bounds §0); postponed by the user.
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
- **v1 is a deprecated prototype (user, 2026-12-20):** done: planet fixes ported (#76: worst errors now 543 km Mercury to 38,445 km Pluto, v1 = v2 to 0 km, planet allowances gone) and deprecation notice (#77), both merged 2026-12-20; no v1 updates after. Renumber engine versions at each merge; run tools/check_frames.py after touching frame/pole code.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
- v2 URL: only pane choices write it; the exact view goes out by Share (permalink). Don't make playing or the camera rewrite the URL.
