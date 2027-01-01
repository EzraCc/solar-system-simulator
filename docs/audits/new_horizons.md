# Audit record: New Horizons (`new_horizons`)

Fifth mission of the full audit (docs/flight-audit-checklist.md; format: docs/audits/lucy.md), and the engine's test craft at Jupiter and Pluto. The work is in `staging/new_horizons/` (git-ignored).

| | |
|---|---|
| Audit date | 2026-12-22; Horizons data checked, path placed again, and text checked 2026-12-23 |
| Engine | placed on 0.29.0; drawn in the planet views since 0.30.0 |
| Tools | `tools/pull_horizons.py` (coasts, kicks, automatic encounters), `tools/fit_small_body_fixes.py`, `tools/check_encounters.py` |
| Horizons record | -98, revised 2026-09-01; nine navigation-team files (KinetX) joined by Horizons; tracking data to 2026-07-20, prediction after |
| Output | `data/flights/new_horizons.json` (schema 2) to 2026-12-01, then the estimate in `heliospherePath` |

## Sections
| Section | State |
|---|---|
| §1 identity | aka, COSPAR 2006-001A, Horizons -98, agencies with roles, masses, status |
| §2 launch | 2006-01-19 19:00 UTC, Atlas V 551 with a STAR 48B third stage |
| §3 physics | done, below |
| §3 bodies | asteroid 132524 APL and Arrokoth added and held at their flybys; Jupiter and Pluto have mission waypoints. More to add, below |
| §4, §7 | instruments and new images: deferred (first pass) |
| §5 narrative | rewritten from sources; the old `significance` and `statusNote` are in `history` |
| §6 chapters | six in the file: APL, Jupiter, the ice giants from afar, Pluto, Kuiper Belt neighbors, Arrokoth |
| §8 provenance | 47 sources, every citation resolves |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 22.3 | 27.8 |
| Leaves, after liftoff | 32.4 to 44.3 (Centaur from 32.4, third stage 42.9 to 44.3) | 37.8 |

- **Source:** planned times for a launch on 17 January (it flew on the 19th), NASA launch press kit, p. 30 (`sources/pdfs/nh-nasa-2006-launch-press-kit.pdf`). Separation at 47.4.
- **Result:** The same kind of launch; our instant falls inside the burns.

## Physics

**Placed again 2026-12-31** (`pull_horizons.py@5c92bf702afe`, engine 0.42.1; the live file), looking for a push before adding a midway fix (`tools/unknown_force.py`). **23 fixes, 2 of them midway** (there were 27, with 6), 15 coasts, the same 18 burns, and four pushes with no known cause. The fixes at the flybys are the same as before. Every leg is within the bound (worst coast 0.93 of it).

| Unknown force | Size | Coast's miss before and after |
|---|---|---|
| 2007-09-08 to 2008-01-14 | 2.8e-9 m/s² (3e-10 to 6.7e-9) | 1,098 to 127 km |
| 2012-05-16 to 2012-06-11 | 3.8e-8 m/s² (2.0e-9 to 3.8e-8) | 2,339 to 692 km, with the next |
| 2014-07-23 | a step of 0.028 m/s | |
| 2019-02-15 to 2021-07-27 | 2.2e-9 m/s² (1.8e-9 to 9.9e-9) | 1,644 to 288 km |

- The cause isn't known. The first two are loose: the record allows sizes more than ten times apart.
- **What stays:** two midway fixes, one before Pluto (half of the best push is missing from the record's own speed) and one before Arrokoth (the best push fails on rows it hadn't seen, 3.15 times the bound).

**Placed 2026-12-23 from the checked files** (`pull_horizons.py`, engine 0.31.0). The path is read from the navigation team's reconstructions (`data/horizons-check/new_horizons/`), not Horizons' rows, until 2025-04-18. **27 fixes, 19 coasts, 18 burns, 6 midway fixes**, every leg within the bound (worst two-body leg 0.99 of it on day one, worst coast 0.93). The same 18 burns come out of the reconstructions, 86.5 m/s in all.
- Horizons serves predictions where reconstructions are public: 2006 (up to 1,159 km off), 2007-03-19 to 2012-05-01 (198 km), 2019-12-14 to 2021-10-01 (4,760 km). Its jumps of 1,205 and 4,719 km come from there and are gone from our path; the largest left is 100 km (2015-09-27).
- Near Pluto the path hangs on Horizons' Pluto, the one we draw, so the flyby distance is the navigation team's (13,676.3 km); the navigation team put Pluto itself 193 to 332 km elsewhere.
- The light and heat model is the one fitted on 2026-12-22 to Horizons' rows. It holds on the reconstructions, so it was not refitted.

What follows describes the version of 2026-12-22.

**24 Horizons fixes, 20 coasts, 18 burns.** Four fixes are the flybys, nine sit at joins between navigation files, seven are midway fixes, and the rest are launch and end. Before the audit the file had about two dozen two-body legs after Pluto and no burns.

- **Bound** (60 s along the path, 1,000 km off it): every leg is inside. Worst two-body leg 2,597 km, 59.7 s (day one). Worst coast 967 km, 56.3 s.
- **Burns:** all 18 were found from the track alone, and all 18 fall on the published dates: 86.5 m/s in all. Where a start time and length are published (2015-10-22 to 11-04), ours falls at the middle of the burn. The largest leaves 10.6 km.
- **Flybys flown straight through** from 1.5 days before to 1.5 after with no fix between: Jupiter 6 km, Pluto 13 km.

| Flyby | Closest approach (UTC) | From centre | Published |
|---|---|---|---|
| 132524 APL | 2006-06-13 04:04:48 | 102,171 km | 101,867 km (NSSDCA) |
| Jupiter | 2007-02-28 05:43:40 | 2,304,505 km | the same (Guo et al. 2015) |
| Pluto | 2015-07-14 11:48:28.9 | 13,676.3 km | 11:48:28.8, 13,673.8 km (Guo et al. 2015) |
| Arrokoth | 2019-01-01 05:33:22 | 3,536.9 km | 3,538.5 km (Stern et al. 2019) |

**What this craft made the engine fix**
- Jupiter and Pluto had to be taken apart close up: planet, moons, and flattening (engine 0.28.0).
- **A steady push toward the Sun of 1.23 to 1.34e-9 m/s^2**, in every file from 2007 on. It doesn't fade with distance, so it isn't sunlight. It matches heat radiated unevenly by the nuclear power source; the navigation team's own files use 1.21 to 1.27e-9 (their notes: OD077, OD157A, OD164), and Guerra et al. 2017 (a preprint) estimate about 1.15e-9. Left out, the path drifts 600 km in a year and 9,700 km in four (engine 0.29.0).
- Pluto turned the craft by only 10 m/s, so it is marked as a flyby, not a gravity assist.
- The planet views only knew planet-centred legs, so a flyby on a Sun-centred path wasn't drawn there (engine 0.30.0).

**Horizons' own record**
- It jumps by 1,205 km on 2007-01-01 and 4,719 km on 2021-10-01. These are joins between files, not burns.
- Its header starts the second file on "2007-Dec-31", after its own stop. We read 2006-Dec-31.
- The file carried `measuredUntil` 2026-11-28; tracking stops on 2026-07-20.

## Corrected
| Was | Now | Source |
|---|---|---|
| Evidence of an ocean "on Charon" | the evidence for a present ocean is for Pluto, and indirect; not repeated in the text | Weaver et al. 2023 |
| Mountains "up to 3,500 meters" | several kilometers | Weaver et al. 2023 |
| "Left the solar system faster than any prior spacecraft" | removed: no source. The sourced record is the fastest launch | press kit 2007 |
| Woke in July 2026 | 2026-06-23 | NASA 2026 |
| Pluto at 11:48:00, altitude 12,494 km | 11:48:28, 12,489 km (radius 1,187 km) | Horizons; Guo et al. 2015 |
| No Arrokoth flyby | added | Horizons; Stern et al. 2019 |

## Conflicts settled by source tier
- Launch mass: 478.1 kg (Hersman et al. 2023, itemised) over 465 kg (NSSDCA, Horizons header).
- Pluto speed: 13.78 km/s (navigation) over 11 km/s (NSSDCA).
- The July 2014 burn: 15 July (navigation) over 14 July (press kit). Horizons agrees with 15 July.

## Not verified, and why
- Whether the two solar wind instruments, SWAP and PEPSSI, were switched off from 2026-10-01 as planned. Several reports give the plan (Planetary Society, 2026-09-15, and others), none its outcome. The lead scientist's update of 2026-12-18 says both returned data in 2026 and names new leads for both, without mentioning a shutdown.
- The planned end of mission, and any next target: nothing primary found.
- The masses after launch are read from a graph (Hersman et al. 2023, Fig. 10).
- The navigation team's own value for sunlight: not published in anything we could read (several AAS papers are paywalled). Their heat recoil is in the notes of their trajectory files (found 2026-12-23).
- Spencer et al. 2007 (Io): title and DOI checked, paper not read; the facts come from the mission site.
- When Neptune was imaged.

## Worlds it watched (added 2026-12-22, engine 0.31.0)
Added: Styx, Nix, Kerberos, and Hydra at Pluto; Himalia, Elara, and Callirrhoe at Jupiter; and 23 Kuiper Belt objects seen from afar, from Eris to 2018 MG13. Each is mapped to Horizons only around the sightings (60 days either side) and is hidden the rest of the time, as Lucy's asteroids are. Moons: `engine/bodies.js` `OBSERVED_MOONS`, `data/bodies/moon_fixes.json`. Far worlds: `SMALL_BODIES`, `data/bodies/small_body_fixes.json`, windows from the `observation` entries in the flight's timeline.

Left out: Metis, Adrastea, Amalthea, and Thebe (no source we read confirms an observation), and about 8 small Kuiper Belt objects that Weaver et al. 2023 counts but no source we read names.
