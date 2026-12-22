# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-21 (night, before a context clear). **#78-#93 merged** (#92 findings doc, #93 coast runs carry audited sources, kick lists cite a source id, provisional retest on the recorded bound) (#89 engine 0.22.0: sub-craft orbit phases, per-craft mass, Mio calculated track; #90 burns as kicks in coast placement). **#91 (STEREO-A Earth zone) left unmerged: the user turned down the stopgap; fix the physics first.**

**Start here next session: Earth and Moon apart in coast legs.** Read `docs/fit-reports/earth-moon-coasts.md` (diagnosis, test numbers, the ten 2006-07 manoeuvres, the 6-hour check gap, where to start). New branch off main (e.g. `engine/earth-moon-coasts`); cherry-pick #91's `cruise_truth` hunk (bc6d957), not its Earth zone. Baselines: STEREO-A `staging/coast/engine-0.22/stereo_a-kicks.json` (172 fixes, 16 provisional, all in the loops); the rejected stopgap 639 fixes, 0 provisional; Parker `staging/coast/engine-0.22/psp-kicks.json` (150 fixes, 0 provisional). Opus for this (physics design). **New order (user, 2026-12-21): lock down Parker, BepiColombo and STEREO-A first, then full Dawn and Psyche audits** (Vesta and Ceres positions and gravity, shadow there). Read this first; open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch | State |
|---|---|
| `main` | live: v1 (deprecated prototype) at the root, **v2 at /v2/**; #78-#93 merged 2026-12-21; engine 0.22.0 |
| `tools/stereo-a-earth-zone` | PR #91, open, **not to merge** (stopgap); keep for its `cruise_truth` fix (bc6d957: drop rows before the plan's start), to cherry-pick into the physics branch |
| `v2/subcraft-short-labels` | PR #94 (open, needs the user's go-ahead): short pane labels ("Transfer module", "MPO", "Mio", "Sunshield"; full names in captions), sunshield release marked failed (no mass step). Staged data: `staging/bepicolombo/bepicolombo-sunshield.json` |
| `textured-spheres` | waiting on the user's real-GPU check (postponed); keep |
| `docs/data-issues` | local only, unpushed: public register of outside-source errors (H1-H4; H4 = STEREO-A position jumps at 31 velocity steps); ask before pushing |
| `v2/core-data` | behind main; branch off main instead |

## Coast placement (2026-12-21; #87)
- `pull_horizons.py --coast --physical FILE`: fixes at events (launch, ends, seams on both sides of a jump, flyby zones, closest approaches, event points, every detected burn over ~0.1 m/s, published manoeuvres `burnsAt`, perihelia where a plan asks), engine n-body coasts between them with the light law and mass. A coast over the bound gets a midway fix, `why: provisional`, listed in `calculated.provisional`; `check_provisional_fixes.py` retests each with the current engine (reproduces the pull's misses to 0.1 km).
- Parker trial (`staging/coast/psp.json`, not a data PR yet): 204 fixes = 55 perihelia, 54 burn brackets (13 manoeuvres from Vaquero et al. 2023 plus detected steps), 63 in Venus zones, 11 seams, 16 zone/launch chain, 4 provisional (1.00-1.13 of the bound, all 2027-2030 planning prediction); 114 coast legs, every leg inside the bound. Coasts over one orbit pass; over two or more perihelia they drift along-track past the 69 km bound.
- Fixed on the way: per-fix reasons were written for the last fix only since ba05200 (schema check added); the engine diagnostic took coast-leg velocity from two-body elements (7 km/s for 188 at perihelion).
- **Bound "event" adopted as a beta (user, 2026-12-21):** timing 60 s, shape 1,000 km, encounters 2% of the body distance (>= 10 km), predictions get event fixes only; reconsider if paths drift too far out of position (`docs/fit-reports/audit-bounds.md` §4). Parker: 0 provisional (was 4). STEREO-A: 16 provisional at engine 0.22.0 with kicks (#93 retest), all in the 2006-07 Earth-Moon loops (physics fix, not a zone). Test only on audited craft (user).
- **Kicks (#90, 2026-12-21):** burns fit as instantaneous kicks need no fixes (tolerance a quarter of the bound, user OK). Parker 201 -> 150 fixes, 0 burn fixes, 16 kicks (published manoeuvres within 0.005 m/s); STEREO-A 505 -> 175, 190 kicks, 39 burns keep fixes (31 have position jumps in the Horizons record: data issue H4). No mass step at kicks: no published Isp; derive where possible, best effort (user).
- **STEREO-A 2006-07 loops: physics first** (user turned down the Earth-zone stopgap). Coast legs model Earth and Moon as one point at the analytic barycentre; Earth and Moon apart fixes the test (12,000-450,000 km down to 1-700 km). Plus ten manoeuvres from the operations reports. All in `docs/fit-reports/earth-moon-coasts.md`; the user starts it.
- Earlier next list (superseded by the items above): Earth zone for STEREO-A's 2006 loops; burns and unloads as kicks (2 fixes each now; STEREO-A has 408), STEREO-A unloads as kicks, BepiColombo (thrust model, separations, sub-craft phases), then the three data PRs.

## Ion engines (2026-12-21; `docs/fit-reports/ion-thrust.md`)
- BepiColombo: 776 ion days in 39 spans, 3,100 m/s, 289 kg xenon at Isp 4,300 s (245-301 kg over the Isp range); thrust tops out at ESA's 250 mN on 2021-2024 arcs and falls after the April 2024 power fault, unprompted. Every span flown with the derived thrust stays within 0.26 of the bound.
- Greedy fix placement (tools' model): 68 fixes with thrust (45 on flyby/impulse days, 2 placed by the bound) against 320 without and 446 staged. Must be redone against the app's coast legs before a data PR (analytic planets: the staged-leg demo had 8 of 18 long legs over the bound).
- **Thrust as physics** (user, 2026-12-21: "The goal is physics, not data tables"): `tools/thrust_model.py` fits each span as an arc (on/off times, thrust level and drift, steering polynomials) or kicks; 37 arcs and 32 kicks, 813 numbers against the table's 2,433, every span within 0.10 of the bound; 64 fixes when flying the model.
- Mass history from the model (user: "do what we can on the mass loss"): 4,074 kg at launch to 3,726 kg at the last burn; xenon 285.5 kg (of 581 loaded), chemical 62.5 kg at 300 s (derived from Jehn 2011). No burn needs a waypoint: all 32 are modelled within the bound.
- Burns checked: 2023-05-19 = two chemical burns (3.4 m/s each, sourced to ESA); 2024-07-31 = a 31 m/s instantaneous kick in one minute, position continuous, no file join (consistent with a real burn, no source names it).

## Radiation pressure on real craft (2026-12-21; `docs/fit-reports/srp-arrays.md`)
- Engine 0.21.0: area by distance (`{byR}` smooth monotone cubic, `{rPoly}`), flat plates with a tilt law (N or T axis, mirror), shadow; `tools/srp_fit.py` (one law per craft over all coasting arcs), `arc_fit.py --srp-model`. Checks 42/42 and 11/11, parity 0 km.
- Parker: area 4.174 + 1.046 r m^2 (shield 4.155 m^2 near the Sun, arrays opening out farther): 33 arcs vs 36 with the sphere, error -16%. Its remaining misses (~1,000 km on 4 arcs) are momentum dumps (thrust), not light.
- BepiColombo stack with the derived mass: 34.9 m^2 (was 30.2), or 3.45 + 38.0 r m^2 (matches ESA's 42 m^2 face-on at 1 AU and Airbus's 75-degree tilt near Mercury). MPO alone: one wing as a plate plus Mercury's shadow, later. Dawn: shadow at Vesta and Ceres.

## Psyche and Dawn (2026-12-21; `docs/fit-reports/electric-thrust-psyche-dawn.md`)
- Thrust is set by solar power: Dawn follows min(91 mN, 338 mN r^-1.90) to 0.6 mN, throttle 0.97-1.00 on every arc; Psyche's operators throttled below its ceiling (0.79-0.96 in 2024 to early 2025, about 1.0 from June 2025). Engine law `powerN`: thrust = throttle x min(fmax, f1 r^-n) from the craft's own distance.
- Fits: Psyche 594 numbers (table 1,419), worst 0.09 of the bound; Dawn to its Vesta approach 751 (table 3,009), worst 0.07. Psyche xenon to 2026-10-22: 360 kg at a derived 1,630 s, against JPL's "about one third" (362 kg).
- Psyche 2026-02-24: a 14-hour Hall burn (3.2 m/s) beside a 2.6 km trajectory seam.
- Next for these two: Dawn's Vesta and Ceres orbits (needs those bodies' gravity); fix placement against the app's coast legs; data PRs.

## Decisions 2026-12-20 (evening)
- **Predicted paths dotted:** solid = tracked, dashed = calculated, dotted = predicted (mission plan past Horizons' fit-to-tracking date), with a small key and words in hover/info. TODO §0; after #80.
- **Parker 2032-11-07 Venus pass** kept, as a predicted event.
- **Time scales:** times people type or read are UTC; TDB stays inside the physics (Horizons queries, engine positions, `jdTdb`). Done in #79.
- **Ion engines next** (BepiColombo keeps 215 fixes in thrust spans until then). Plan: `staging/bepicolombo/ion-thrust-plan.md`.
- **Provisional midway fixes** for coasts over the bound (Parker: 2020-07-19 to 2021-02-19, 2026-06-08 to 2026-09-02), flagged and retested by a tool at each engine bump. TODO §0.
- **Fix placement:** event dates as anchors, physics coasts between, midway fixes only when needed. `pull_horizons.py` to place against coast legs. TODO §0.
- **Mass changes at events per craft** (separations, landers). TODO §0.
- **v1 frozen** on a data snapshot (#81).

## BepiColombo sunshield (2026-12-21)
- **Not released.** Planned 2026-12-16 (ESA, JAXA); ESA Operations said on 12-18 it is still attached (read via press quotes: digg, Starlust; SpaceNews 12-18), update due mid-January. The 125 kg stays on MPO. Recheck after ESA's update; refit MPO's orbit when Horizons revises (still the 12-15 revision, tracked to 12-14).
- Horizons' predicted descent (ESA's pre-failure plan): 11 burns, 615 m/s, from Mio's 590 x 11,640 km to 481 x 1,500 km on 2027-03-04; fuel allows it with the shield on (about 175 kg chemical left). MPO ends about 1,329 kg with the shield (about 1,228 kg without, matching ESA's 1,230 kg).
- Open: the Mio track leaves out the planned 0.13 m/s separation push (MPO's tracked step at separation is 0.19 m/s, mostly unexplained); the pane lists "Cruise -> Sun" before the transfer module's separation (its body is recorded as Sun).

## Next
1. **Lock down Parker, BepiColombo and STEREO-A** (user, 2026-12-21): done: coast placement (#87), kicks (#90), BepiColombo sub-craft phases, per-craft mass and Mio's calculated track (#89; Horizons replaces it when it has Mio). sources and operations-report citation, provisional retest (#93). Now: **Earth and Moon apart in coast legs** (physics branch) -> STEREO-A rerun -> BepiColombo sunshield and short labels (see branch map) -> BepiColombo thrust model flown in coasts -> rerun each audit from committed tools (each records its light law: Parker rPoly, BepiColombo stack rPoly with the derived mass, STEREO-A sphere) -> one data PR per mission.
2. **Then full Dawn and Psyche audits** (thrust physics done in #84: `staging/psyche/`, `staging/dawn/`): Vesta and Ceres positions and gravity, shadow at both, Dawn's Vesta and Ceres orbits, Psyche's Mars flyby; §1 identity, §2 launch, §5 narrative, §6 chapters, §8 provenance, §9 checks. Then Deep Space 1 and Hayabusa2 as further ion tests. The active-first rule is suspended for the audit (CLAUDE.md, Source archives).
3. v2 dotted predicted paths.
- **After the batch:** Solar Orbiter (Venus flyby 2026-12-24: record as flown), Hera arrival, Mars orbiters, Mio, MMX, Tianwen-2, then ended craft with Horizons data. STEREO-B after the active ones. (Order is a guide while the active-first rule is suspended: physics-test craft can go earlier.)
- Earlier decisions for the batch (Parker to 2033, BepiColombo MPO/Mio split, STEREO-A unload list, citations) are in TODO §0 and each `staging/<key>/audit-record.md`.

## Waiting on the user
- Lucy record review items (`docs/audits/lucy.md` end): bounds sign-off (audit-bounds §0); postponed by the user.
- Postponed by the user: `textured-spheres` GPU check; shading-bug permalink.

## Other next actions
1. Engine accuracy only if the user asks: Triton 75 km out of plane, Uranus Ariel-Oberon 200-570 km, Saturn Dione 628 km (with Cassini), Phobos 19 km/yr.
2. Tabled (TODO §5a): shading bug, path-stroke speed-ups, real-hardware checks.
3. Next data pull due after 2026-12-29 (the active-craft audits cover most of it).
4. v2 boot transfer is ~399 KB gzip against the 150 KB target (already 389 KB before #80): worth a look.

## Standing rules (details in CLAUDE.md and memory)
- v2/* pushes and merges to main by PR since 2026-12-16 (live at /v2/). A v2 merge shouldn't touch v1 files unless the change is meant for both (say so in the PR). Code commits before data commits.
- Shell work F13/F14 (mission links, citations) still on hold (paused 2026-12-13).
- Source archives (git-ignored): sources/pdfs/, sources/horizons/ with tracked CITATIONS.md; Horizons fetches only for active/new craft (tools/source_store.py); suspended for the audit, see CLAUDE.md.
- **v1 is a deprecated prototype (user, 2026-12-20):** done: planet fixes ported (#76: worst errors now 543 km Mercury to 38,445 km Pluto, v1 = v2 to 0 km, planet allowances gone) and deprecation notice (#77), both merged 2026-12-20; no v1 updates after. Renumber engine versions at each merge; run tools/check_frames.py after touching frame/pole code.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
- v2 URL: only pane choices write it; the exact view goes out by Share (permalink). Don't make playing or the camera rewrite the URL.
