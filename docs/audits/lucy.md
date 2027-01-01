# Audit record: Lucy (`lucy`)

The pilot of the full audit (docs/flight-audit-checklist.md; user, 2026-12-18). This is the first mission done end to end, to learn what the audit takes and to confirm with the maintainer that the result is what they want.

| | |
|---|---|
| Audit date | 2026-12-18/19 |
| Engine checked against | 0.14.0 (`engine/VERSION`) |
| Tools | `tools/arc_fit.py`, `tools/event_points.py`, `tools/pull_horizons.py` (commit e331118) |
| Horizons record | -49, "Lucy_merged_DE430", revised 2026-12-01, data fit through 2026-11-22, prediction after; one kernel, `lcy_211016_330313_260731_OD100-R-DSM3-P-TCM37a-P_v3`, 2021-10-16 to 2033-03-13 |
| Staged output | `staging/lucy/` (git-ignored): `lucy.json` (the flight file as it would ship), `events.json`, `arcs-*.json`, `audit-fields.json`, `story.md`, logs |
| Status | in `data/` |
| Text checked | 2026-12-23, against the mission pages: route names both burns of early 2024; status gives the first Trojan flyby date (NASA, 2026-10-28, still its newest post) |

## Sections done, deferred, and why

| Section | State |
|---|---|
| §0 bounds | partly: see `docs/fit-reports/audit-bounds.md`. Arc fit run at three bounds on Lucy and STEREO-A; the 1% gravity sphere tested on Lucy's three Earth flybys; the small-body window measured on Lucy's seven targets (Nereid not run). The staged fixes used the §7.1 bounds (1e-5 r, 60 s, 1e-3 v), since replaced: the live file uses 60 s along the path and 1,000 km off it. |
| §1 identity | done: aka, COSPAR 2021-093A, Horizons -49, agencies with roles, craft (primary only; Lucy releases nothing), status with a dated source. `related[]` left empty: nothing verified yet. |
| §2 launch | done to the minute: 2021-10-16 09:34 UT, Atlas V 401, SLC-41 (NSSDCA). **The launch second is not in our sources**: flagged. Parking orbit: see "Launch" below. |
| §3 physics | done; see below. **Solar radiation pressure is a large term for Lucy.** It is now an engine term (0.16.0), and Lucy's file records it in `forces.srp` with the evidence and a recheck command (user, 2026-12-19). |
| §3 bodies | the seven targets are drawn (`engine/bodies.js`) and now pinned at each flyby by small-body fixes (staged `staging/lucy/small_body_fixes.json`, below). The four moons (Selam, Queta, Polymele's moon, Menoetius) are not drawn. |
| §4 instruments | deferred (first pass). |
| §5 narrative | done: `summary`, `goals`, `route`, `findings[]`, `surprises[]`, `modelNote`, `milestones[]`, and the story version. |
| §6 chapters | done (data layer only): 3 gravity assists, 7 observations. |
| §7 images | existing images kept; nothing new (first pass). |
| §8 provenance | Horizons source block with revision, fit-through, kernel and sha256; fixes `tracked` / `predicted` from the header; `calculated` stamped with engine and tool commit. `tools/reproduce.py` does not exist yet. |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 27.5 | 33.8 |
| Leaves, after liftoff | 40.7 to 46.7 | 43.8 |

- **Source:** planned times, United Launch Alliance brochure, https://ulalaunch.com/docs/default-source/launch-booklets/lucymobrochure.pdf. Separation at 58.0.
- **Result:** The same kind of launch; our instant falls in the middle of the burn.

## Physics

### What the drawn path is now (staged)

**Placed again 2026-12-31** (`pull_horizons.py@5c92bf702afe`, engine 0.42.1; the live file), looking for a push before adding a midway fix (`tools/unknown_force.py`). **26 fixes, 1 of them midway** (there were 27, with 4), 21 kicks, and three pushes with no known cause. The fixes at the Earth passes and asteroids are the same as before. Every tracked leg is within the bound.

| Unknown force | Size, m/s² | Direction | Coast's miss before and after |
|---|---|---|---|
| 2021-11-12 to 2022-03-02 | 9.6e-8 (8.4e-8 to 1.6e-7) | mostly toward the Sun | 1,329 to 141 km |
| 2024-07-31 to 2024-08-20 | 1.7e-7 (4.9e-8 to 2.5e-7) | mostly toward the Sun | 1,912 to 278 km |
| 2026-05-01 to 2027-06-22 | 4.9e-9 (3.5e-9 to 8.9e-9) | toward the Sun | 1,254 to 468 km |

- The cause isn't known. All three point toward the Sun, so our sunlight may push too hard at those dates; that is a reading, not a finding.
- **The third is mostly in the plan.** The navigation file was made on 2026-07-31, so from then on it is a forecast: the push says what the forecast flies and we don't, not what happened to the craft.
- **What stays:** a midway fix at 2022-04-26. A step would fit the positions, but the record's own speed shows nothing of it, so it isn't flown.
- The path now breaks at the 2024-08-23 jump of the record, with a fix on either side, where the longer coast needed a midway fix.
- The two long coasts of the plan still miss, by up to 32,740 and 8,574 km.

**Placed 2026-12-23 from the checked file** (`pull_horizons.py@5d1d377ab1d7`, engine 0.31.0). The path is read from the mission's own trajectory files, inside the stretches the data check left unflagged (`tools/clean_record.py`; `data/horizons-check/lucy/`), instead of Horizons' rows. No burn is flown where the record's position jumps; the path breaks at a jump only where a coast would otherwise leave the bound (user, 2026-12-22). **27 fixes** (it had 120, joined by two-body arcs), 18 n-body coasts, 4 midway fixes (2022-02-02, 2022-05-03, 2024-06-30, and 2026-11-05), and **21 kicks**, 17 of them named in Horizons' object page and one that no list has: 4.048 m/s on 2024-12-23 17:00 UTC.

- **Light pressure** (`physical.srp`, `tools/area_fit.py@b034b7687193`): an effective area by distance from the Sun, 80.9 m^2 at 1 AU, 70.5 at 2.2, and 100.6 at 5.5 (cr 1.3), 1.395 times that after the burn of 2024-02-03. It is a fit, not a measured area: the mass is held at its launch value, 1,550 kg, so the step carries the propellant used.
- **Bound:** every tracked leg is inside (at 1,327 random moments a median 204 km and at most 724 km off, 0.68 of the bound). In the plan after 2026, two long coasts between flybys miss it: 2028-11-11 to 2030-12-26 by up to 33,073 km, and 2030-12-26 to 2033-02-27 by 8,611 km. No push listed there explains it; something in the plan's last year before Earth differs from our light pressure. Predictions get no extra fixes, and each flyby itself is a fix.

What follows describes the version of 2026-12-19.

120 Horizons fixes, Sun-centred, joined by the engine's two-body Lambert arcs (the same way Cassini's cruise is drawn), with the three Earth passes as flyby markers. Why each fix is there: drift 57, burn 28, flyby 10, encounter 7, SOI 6, gravity sphere 6, fit 4, launch 1, end 1. Every leg meets the §7.1 bounds when the engine is run at all 22,601 Horizons samples, and `check_horizons.py` gives 0.000 AU on every leg. 47 of the 120 fixes are predictions (after 2026-11-22).

The old file had 16 legs: Lambert arcs between body positions and Horizons waypoints, three patched gravity assists, and asteroid-to-asteroid arcs to recorded dates.

### Event points (`tools/event_points.py`, Horizons revised 2026-12-01)

| Encounter | Closest approach (UTC) | Horizons distance | Published | Relative speed |
|---|---|---|---|---|
| Earth 1 | 2022-10-16 11:04:31 | 366.8 km alt. (6,737.8 from centre) | ~350 km (NASA) | 12.11 km/s |
| Dinkinesh | 2023-11-01 16:54:34 | 421.6 km | ~430 km (NSSDCA) | 4.49 |
| Earth 2 | 2024-12-13 04:15:46 | 363.5 km alt. | ~360 km (NASA SVS) | 15.23 |
| Donaldjohanson | 2025-04-20 17:51:15 | 966.2 km | 961.4 km (Marchi et al. 2026) | 13.39 |
| Eurybates | 2027-08-11 19:41:17 | 750.2 km (pred.) | | 5.79 |
| Polymele | 2027-09-15 03:12:02 | 440.7 km (pred.) | 399 km planned (NSSDCA) | 6.04 |
| Leucus | 2028-04-18 19:33:06 | 540.4 km (pred.) | | 5.86 |
| Orus | 2028-11-11 20:49:46 | 750.2 km (pred.) | | 7.13 |
| Earth 3 | 2030-12-26 07:43:49 | 728.4 km alt. (pred.) | | 16.34 |
| Patroclus | 2033-02-27 18:39:22 | 1,326.4 km (pred.) | 2 or 3 March 2033 (NSSDCA, NASA) | 8.86 |

Earth passes: SOI (Laplace, ~910,000-922,000 km) crossed about a day either side of closest approach; v-infinity at the SOI edges 5.4 km/s (2022), 10.7 (2024), 12.5 (2030). The 1% gravity sphere (~2.5-2.6 million km) is crossed 3-5 days either side. Each of these times has a craft fix and a precise Earth fix (`events.json`). After the 2022 pass, Lucy came within ~57,000 km of the Moon (2022-10-17 06:05 TDB).

### Burns found in the Horizons track

From the writer's 10-minute burn detector, cross-checked by the arc fit (daily) and matched to published manoeuvres:

| UTC | Δv | Match |
|---|---|---|
| 2022-03-02 17:00 | 1.25 m/s | correction (no published list read) |
| 2022-06-07 17:00 | 4.21 m/s | correction |
| 2022-06-21 17:00 | 1.53 m/s | correction |
| 2023-05-09 17:00 | 3.44 m/s | NSSDCA: "In May 2023 Lucy performed a series of small DSMs" (Dinkinesh targeting) |
| 2024-01-31 17:00 | 100.0 m/s | NSSDCA: one DSM of 898 m/s on 2 February 2024. Horizons shows **two burns**, 100 + 799 = 899 m/s; the arc fit measures 899 m/s across both |
| 2024-02-03 22:00 | 799.3 m/s | (same) |
| 2024-02-24 17:00 | 17.2 m/s | clean-up after the DSM |
| 2025-01-24 17:00 | 2.31 m/s | correction after Earth 2 |
| 2026-03-02 17:00 | 2.29 m/s | correction |
| 2027-04-03 23:30 | 313.1 m/s (planned) | DSM-3, 311 m/s, 3 April 2027 (NSSDCA) |
| 2027-09-28 17:00 | 123.1 m/s (planned) | DSM-4, 122 m/s, 29 September 2027 (NSSDCA) |
| 2028-07-01 17:00 | 278.6 m/s (planned) | not in NSSDCA |
| 2028-11-25 21:00 | 65.1 m/s (planned) | not in NSSDCA |
| 2031-06-26 17:00 | 1.42 m/s (planned) | correction |

**Not found:** NSSDCA lists "a small deep space maneuver with a delta-V of 14 m/s on 15 November 2021". The Horizons track shows no step then: the two-body residual falls smoothly through November 2021 (0.14 m/s per day on the 15th, Earth's fading pull). Unverified; the merged reference trajectory may not carry it.

### Arc fit (W1) and solar radiation pressure

`tools/arc_fit.py`, n-body model (Sun, planets, Moon, Earth J2-J5, 1PN), bound 1e-5 r:
- without SRP: 26 arcs (25 breaks), arc rms 280-1,700 km;
- with a fitted cannonball SRP term (beta per arc; first a trial force, now the engine's `srp` term, which gives the same 16 arcs with betas equal to 7e-7): 16 arcs (15 breaks); on the predicted span arcs of 363 and 601 days fit to **28 and 48 km rms**; without it, the nearest arcs (359 and 492 days) fit at 570 and 1,739 km. The fitted beta, 5-9e-5, matches a rough estimate from the arrays (about 84 m² on ~1,100-1,500 kg) and rises after the big 2024 burn, as a lighter craft should.
- How the breaks (SRP on) compare with the burns above:
  - burns of 17 m/s and up: found 1-3 days after the burn (the daily grid plus the break search), Δv within 0.5%;
  - small burns (1-5 m/s): Δv close (1.30 vs 1.25, 3.50 vs 3.44, 2.29 vs 2.29 m/s), but the break comes **5-35 days late**, because a small burn takes that long to push the residual past the bound; one (2022-06-21, 1.5 m/s) is absorbed into its neighbour;
  - three breaks match no burn: 2023-01-23 (0.7 m/s, classed as missing physics), 2025-01-08 (4.2 m/s, two weeks after Earth 2) and 2030-11-20 (1.6 m/s, predicted span).
  So the arc fit's break *times* are not burn times for small burns. The writer's 10-minute detector gives those; a later version of the arc fit should search for the burn epoch inside the arc that broke.

So SRP dominates Lucy's coasting residuals. **Done 2026-12-19 (engine 0.16.0):** the engine has an optional radiation-pressure term (particle `srp: {beta}` or `{cr, areaM2, massKg}`; cannonball, no shadow or attitude), self-checked against Kepler with (1 - beta) GM, and the arc fit uses it. Lucy's staged file records it:

- `forces.srp`: `matters: true`, the model, engine 0.16.0, beta 3.5-8.6e-5 overall, beta and rms per arc, the evidence above, and `recheck` (when: any change to the SRP model or a new Lucy Horizons revision; command; expected 16 arcs).
- `tools/arc_fit.py --list-srp` lists every flight with `forces.srp.matters` and its recheck command, so a later SRP model (shadow, attitude, box-wing) can be rechecked on Lucy and the rest.
- The drawn path is still fixes plus two-body arcs within the bounds; SRP is in the dynamics test, not the drawing.

### The drawn asteroids are far from where Lucy meets them

`engine/bodies.js` draws each target from one set of SBDB elements (epoch 2026-06-08) by two-body Kepler. At the flyby times that puts them this far from Horizons:

| Dinkinesh | Donaldjohanson | Eurybates | Polymele | Leucus | Orus | Patroclus |
|---|---|---|---|---|---|---|
| 596,544 km | 54,335 | 95,588 | 111,952 | 257,498 | 614,667 | 5,795,492 |

On screen Lucy missed every target by that much. Measured window: a two-body arc from Horizons' state at closest approach stays within 1e-5 r for about ±70-130 days, within 100 km for ±11-15 days, and within 10 km for ±3-4 days (Sun-only, as the engine draws).

**Fixed 2026-12-19 (engine 0.16.0, `engine/smallbodyfixes.js`; `tools/fit_small_body_fixes.py`, now a standard audit step).** Around each flyby, ±60 days, the body gets Horizons fixes. Between them it moves on two-body arcs about the Sun from both neighbouring fixes, blended (exact at each fix, velocity continuous). The tool read 13-15 archived Horizons files per body first and fetched only the missing times (none on the final run). Bound: 2% of the craft's distance, at least 10 km, at most 1e-5 r. Each flyby needed **4 fixes** (the window's ends, the nearest grid time, and the exact closest approach); the worst sample used 0.06-0.16 of the bound. Drawn craft-to-body distance at closest approach, staged flight file plus staged fixes, in the engine:

| | Dinkinesh | Donaldjohanson | Eurybates | Polymele | Leucus | Orus | Patroclus |
|---|---|---|---|---|---|---|---|
| before | 596,368 km | 53,942 | 95,771 | 112,055 | 257,874 | 615,412 | 5,795,232 |
| now | 421.6 km | 966.4 | 750.3 | 440.7 | 540.5 | 750.3 | 1,326.5 |
| Horizons | 421.6 km | 966.2 | 750.2 | 440.7 | 540.4 | 750.2 | 1,326.4 |

The orbit line was off too (10,000 km for Dinkinesh to 1.4 million km for Patroclus from the body's own fixed position), so v2 now draws it from the nearest fix's orbit. Outside the windows a body is `approximate` while Lucy is heading to it or leaving it (its `show` interval: the previous event to the next, 0.7-2.7 years per body), moved by the engine's n-body integration from the outer fixes (engine 0.17.0; worst 429 km against Horizons daily, 0.11 of 1e-5 r), and hidden beyond. Dinkinesh, for example, shows from Earth flyby 1 (2022-10-16) to Earth flyby 2 (2024-12-13).

## Narrative: what changed

- `significance` and `statusNote` each retold the mission and contradicted each other. One said eight bodies, the other seven; one called Dinkinesh main-belt, the other near-Earth (it is main-belt). Both now hold text from the new fields (summary + goals; modelNote), so v1 and v2 keep showing a card. The old text is kept under `history`. **Retired 2026-12-19 (user):** both removed from Lucy; v1 and v2 read `summary` + `goals` and `modelNote` instead (PRs #73 and the v2 follow-up). `modelNote` rewritten to say what is now modelled (small-body fixes, n-body asteroids) and that SRP is measured but not applied to the drawn path.
- New fields, each fact in one place: `summary`, `goals`, `route`, `findings[]` (3), `surprises[]` (2), `modelNote`, `milestones[]` (5), `chapters[]` (10), `story` (markdown, one subheading per chapter).
- `timeline[]` now has all seven asteroid flybys (it had only Patroclus), each with Horizons' closest approach, distance from centre, relative speed, its fix, and the published distance where there is one.

## Sources consulted

Structured in the staged file's `sources[]` (authors, year, title, venue, DOI, URL, accessed date): NSSDCA 2021-093A; NASA mission and science pages; NASA blog posts (launch, solar arrays 2021 and 2022, Selam's name, Trojan region 2026); NASA Goddard (Polymele's moon, Queta); SwRI (Queta's name); NASA SVS (Earth 2); Levison et al. 2024 (Nature); Marchi et al. 2026 (Science); Wikipedia (secondary: organisational roles only).

## Still unverified, with reasons

- Launch second (NSSDCA and NASA give the minute only).
- The 2021-11-15 14 m/s DSM (in NSSDCA, not in Horizons' track).
- Patroclus date: Horizons predicts 2033-02-27; NSSDCA says 2 March and NASA says 3 March 2033 (Eastern Time). Likely a newer plan than the Horizons reference trajectory, or the other way round; unresolved.
- Marchi et al. 2026 DOI and pages: taken from the Oxford repository record, not the journal page.
- Agencies' roles (Goddard management, Lockheed Martin builder and operator, ULA): from Wikipedia; replace with a NASA source.
- No published list of Lucy's correction burns was found, so the small burns are matched by date only.
- `related[]`: empty. Candidates (New Horizons instrument heritage for L'LORRI and L'Ralph) are not sourced.

## Decisions for the maintainer

1. Accept the staged flight file into `data/` (data PR), or ask for changes.
2. Accept the staged small-body fixes (`staging/lucy/small_body_fixes.json` into `data/bodies/`, then the v2 build) in the same data PR.
3. Engine 0.16.0 (SRP term and small-body fixes) is in the code commits on this branch; review with PR #67.
4. ~~Keep `significance` / `statusNote` filled from the new fields until the UI switches, or retire them now.~~ Retired (user, 2026-12-19).
5. ~~Bounds: keep §7.1 for fixes and use 1e-5 r for the arc fit.~~ Replaced: 60 s along the path and 1,000 km off it, for the fixes (2026-12-21) and the arc fit (2026-12-24) (`docs/fit-reports/audit-bounds.md` §1 and §4).
