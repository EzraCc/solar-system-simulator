# Audit record: BepiColombo (`bepicolombo`)

Fourth mission of the full audit (docs/flight-audit-checklist.md; format: docs/audits/lucy.md). The audit work is in `staging/bepicolombo/` (git-ignored).

| | |
|---|---|
| Audit date | 2026-12-19/21; physics, mass, and fix placement redone 2026-12-22 |
| Engine checked against | 0.29.0 (`engine/VERSION`) for the drawn path; the arc fits below ran on 0.17.0 |
| Tools | `tools/thrust_refit.py`, `tools/pull_horizons.py` (coast placement, automatic encounters), `tools/craft_mass.py`, `tools/subcraft_track.py` (Mio), `tools/build_orbit_phases.py`, `tools/arc_fit.py`, `tools/event_points.py` |
| Horizons record | -121, revised 2026-12-15, kernel `bc_mpo_fcp_00253_20181020_20270411_v02`: tracked through 2026-12-14, ESA's prediction to 2027-04-10. It is the whole stack until the separation of 2026-12-09, and the Mercury Planetary Orbiter (MPO) alone after |
| Output | `data/flights/bepicolombo.json` (schema 2) |
| Status | in `data/` |
| Text checked | 2026-12-23, against the mission pages: sunshield text and status now follow ESA's own updates page (read 2026-12-23, newest entry 2026-12-18), replacing two second-hand sources; launch mass in the story given as ESA's 4,100 kg |

## Sections done, deferred, and why

| Section | State |
|---|---|
| §1 identity | aka, COSPAR 2018-080A (repo catalog), Horizons -121, agencies with roles, five craft: the stack (primary, ends at the separation), transfer module, MPO, Mio, sunshield. |
| §2 launch | 2018-10-20 01:45:28 UTC (ESA fact sheet), Ariane 5 ECA, Kourou. No parking orbit: see "Launch" below. |
| §3 physics | done, below. |
| §3 bodies | Earth, Venus, and Mercury, nine gravity assists. No small bodies. |
| §4, §7 | deferred (first pass). |
| §5 narrative | summary, goals, route, findings (5), surprises (3), modelNote, milestones, story; `significance` and `statusNote` moved to `history`. |
| §6 chapters | 9 gravity assists, orbit insertion, separation, descent to the science orbits (a prediction). |
| §8 provenance | Horizons source blocks with kernel, revision, fit-through, and sha256; `calculated` stamped. |

## Launch

It went **straight out**, with no parking orbit. Checked 2026-12-27.

| | Published | Ours |
|---|---|---|
| Wait in parking orbit | none | none |
| Leaves, minutes after liftoff | 24.6 (upper stage fires once, 8.8 to 24.6) | 24.6 (given) |
| Speed when it leaves | 10.99 km/s | 10.99 km/s |
| Height when it leaves | | 963 km |
| Height at separation, 26.8 minutes | 1,449 km | 1,459 km |
| First signal at Ascension, Libreville, and Malindi | 13.4, 17.8, and 22.0 minutes | 2, 7, and 1 degrees above the horizon then |

- **Sources:** planned times, Arianespace launch kit for flight VA245, http://www.arianespace.com/wp-content/uploads/2018/10/VA245-launchkit-EN.pdf (read as the Internet Archive copy of 2018-10-21); speed, ArianeGroup, https://www.ariane.group/en/news/ariane-5-fusee-unique-missions-emblematiques-bepicolombo-2/.
- **How ours is made** (engine 0.39.0): the tracked path from 02:14 UTC is followed back to the published end of the burn. Only that time was given; the speed, height, and stations are checks. The climb before it is an estimate, drawn dashed.
- **Until 2026-12-27** the app showed 8 minutes in a parking orbit that never happened, and a departure at 17.9 minutes.
- **The kit's 1,449 km** is called the height "at orbital injection", but it fits the separation, two minutes after the burn.

## Physics

### What the drawn path is now (2026-12-22)

**Thrust fitted again on 2026-12-31, and not used.** Mercury was 6 parts in a million too heavy when the thrust was fitted, so it was fitted again with engine 0.42.1, from the checked files, with two small burns the first fit lacked (2018-10-23 and 2026-10-25). Both versions were then placed the same way, with the same 28 fixes and no midway fix. Over the 19 coasts from 2018-10-23 on:

| | Mean of each coast's largest miss | Worst, as a share of the bound |
|---|---|---|
| Thrust of 2026-12-22 (kept) | 329 km, 6.6 s | 0.48 |
| Fitted again | 413 km, 8.3 s | 0.84 |

The new fit is closer when flown forward from each start (0.34 of the bound at worst, was 0.51), which is what it is fitted on, but not as the path is drawn, flown from both ends. The live file is unchanged.

**Re-placed 2026-12-23 from the checked file** (`pull_horizons.py@5d1d377ab1d7`, engine 0.31.0; the live file). The path is now read from the mission's own trajectory files, inside the stretches the data check left unflagged (`tools/clean_record.py`; `data/horizons-check/bepicolombo/`), instead of Horizons' rows. No burn is flown where the record's position jumps; the path breaks at a jump only where a coast would otherwise leave the bound (user, 2026-12-22). **28 fixes**, 16 n-body coasts, and **no midway fixes**: the path breaks at four position jumps instead (2020-02-26, 2021-04-12, 2022-05-19, and 2023-05-19). Eight of the 33 short firings went because they are such jumps (2020-02-26, 2021-01-27, 2021-04-12, 2021-07-30, 2022-05-19, 2023-02-16, 2023-05-19, 2024-11-08); three real burns ESA's file shows were fitted anew, so 28 stand, with the same 65 engine arcs. At 3,000 random moments the drawn path is a median 225 km and at most 1,553 km from the file, at most 0.48 of the bound. What follows describes the version of 2026-12-22.

**23 Horizons fixes, 15 n-body coast legs, 3 midway fixes.** The staged version of 2026-12-20 had 446 fixes and no coasts. Fixes sit at launch and its first three days (8), closest approaches (11: the nine assists and the distant Mercury passes of 2024-10-12 and 2026-10-26), midway (3), and the end of the cruise, 2026-11-15. All are tracked.

- **Bound:** 60 s along the path and 1,000 km off it. Every fitted leg is inside. The coast with the largest miss is 2023-06-19 to 2024-09-04: 2,218 km, 41.0 s, 0.68 of the bound. The two-body legs of launch day reach 1.00.
- **Midway fixes**, each re-tested and still needed (`tools/check_provisional_fixes.py`): 2019-09-11 (without it 2,594 km, 1.6 times the bound), 2021-03-12 (4,080 km, 1.5), and 2026-02-05 (6,737 km, 2.0).
- **Refit on engine 0.29.0:** the engine now models planets' flattening, which the first refit (0.27.0) had partly taken up as thrust. That version had 24 fixes, 4 of them midway, and a worst coast of 3,209 km. Two coasts are longer now and miss by more, inside the bound: 2022-06-23 to 2023-06-19 is one coast (1,559 km, 0.48; it was two, the worse 588 km, 0.43), and the coast into the 2020 Earth flyby misses by 882 km (0.41) instead of 541 (0.50).
- **Flybys:** flown through with no fix, the engine misses Horizons by 3 km at Earth (77 on 0.27.0), 6 and 32 km at Venus, and 19-278 km at Mercury, where the first three passes are 10-14 km worse than on 0.27.0 (`tools/check_encounters.py`; limits 20, 100, and 300 km).
- **Arrival:** the cruise ends 2026-11-15, and orbit phases fitted to Horizons draw the craft from 2026-11-14 23:57. The last leg, to Mercury at the insertion burn (2026-11-21 18:24), is added by hand; it gives the flight its arrival body and date.

### Ion thrust, sunlight, and mass

`tools/thrust_refit.py` fits the thrust inside the engine's own coasts. ESA's thrust schedule was not found, so nothing here is ESA's.

- **Thrust:** 65 arcs, 2018-11-28 to 2026-06-15, 710 days with the engines on (a quarter of the cruise), at most 252 mN against 290 mN published. ESA switched the engines off for the last time on 2026-06-15 at 13:24 UTC; the fit ends within 20 minutes of that.
- **Short firings:** 33, 85 m/s in all. Five are taken as chemical: 2023-05-19 (6.8 m/s, confirmed by ESA), 2024-07-31 (31.0 m/s, no ESA text found), 2026-07-24 (5.9), 2026-08-12 (4.0), and 2026-09-24 (11.9). Four just after flybys (2021-08-20, 2021-10-31, 2023-07-09, and 2023-07-10) looked like corrections for the flybys, but **they are real** (checked 2026-12-23): ESA's file shows the ion engine's steady push, about 0.22 m/s an hour, at each date, 0.73, 0.68, and 5.46 m/s in all against the fitted 0.67, 0.87, and 5.53.
- **Sunlight:** cr 1.3 is assumed. The fitted area grows with distance from the Sun: 27.7 m^2 at 0.33 AU, 32.2 at 0.45, 32.4 at 0.65, 46.2 at 1.05. ESA gives 42 m^2 for the module's two wings, turned away from the Sun close in. The bodies and MPO's own array may account for the rest; that was not tested. Without the module, 42.6% of it.
- **Before the refit**, a constant 30.2 m^2 and 580 kg of xenon used were assumed. Both are replaced.

| When (UTC) | Craft | Mass, kg | How |
|---|---|---|---|
| 2018-10-20 | stack | 4,074 | Airbus; ESA says 4,100 |
| to 2026-08-12 | stack | 3,726.0 | 285.5 kg of xenon at a specific impulse of 4,300 s, and chemical burns at 300 s |
| 2026-09-03 12:20 | transfer module leaves | -1,557.5 | 1,843 kg (Airbus) less the xenon; the stack is left with 2,168.5 |
| 2026-09-24 | stack | 2,153.5 | 77.6 kg of chemical propellant in the cruise |
| 2026-11-21 to 12-07 | stack | 1,880.2 | five orbit burns, 399.3 m/s, 273.3 kg |
| 2026-12-09 22:47 | split | 1,625.2 + 255 | MPO is the remainder; Mio is JAXA's figure |
| to 2027-03-04 | MPO | 1,318.5 | 11 burns, 615.2 m/s, 306.5 kg; all but the first are predictions |

Without the 125 kg sunshield, MPO would end at 1,217 kg; ESA's brochure says 1,230 kg in Mercury orbit, its fact sheet 1,150. Chemical propellant comes to 657 kg of about 825 loaded.

### Event points (`tools/event_points.py`)

| Assist | Closest approach (UTC) | Altitude, km | Published | Speed at closest approach |
|---|---|---|---|---|
| Earth | 2020-04-10 04:24:57 | 12,693.1 | 12,700 (ESA, before the flyby) | 7.59 km/s |
| Venus 1 | 2020-10-15 03:58:31 | 10,721.9 | 10,720 (ESA) | 10.10 |
| Venus 2 | 2021-08-10 13:51:53 | 552.6 | 552 (JAXA) | 12.74 |
| Mercury 1 | 2021-10-01 23:34:41 | 199.9 | 199 (ESA) | 7.78 |
| Mercury 2 | 2022-06-23 09:44:22 | 199.2 | 200 | 7.53 |
| Mercury 3 | 2023-06-19 19:34:25 | 235.9 | 236 (ESA) | 5.45 |
| Mercury 4 | 2024-09-04 21:48:49 | 164.5 | 165 (ESA) | 4.97 |
| Mercury 5 | 2024-12-01 14:23:41 | 37,626.7 | 37,626 (ESA) | 2.86 |
| Mercury 6 | 2025-01-08 05:58:51 | 296.1 | 295 (ESA) | 4.43 |

The Mercury 6 second is good to a few seconds only. After Venus 2 a 0.2-0.3 m/s difference has no known cause.

### Mercury

- **Stack:** 17 orbit phases to the separation, worst 1,501 km, across the insertion burn.
- **MPO:** 44 phases to 2027-04-10, worst 1,708 km, in the predicted descent. The prediction was made before the sunshield failed to release.
- **Mio is calculated, not data.** Horizons has no record for it. `tools/subcraft_track.py` flies it from the stack's Horizons state at the separation: the Sun, the planets, Mercury's J2, and sunlight on an assumed 2 m^2. The rerun on engine 0.29.0 gives the same track as 0.22.0: 43 phases to 2027-03-04, where it drifts 60 s from JAXA's plan made before arrival. The shape agrees with that plan within 27 km (checked to 2027-02-20), but the plan runs 5,583 s behind. The push at separation is not published and matters most: 0.1 m/s moves Mio 124 km in a week. **When Horizons adds Mio, its record replaces this track** (user, 2026-12-21).

### Arc fit (2026-12-20, engine 0.17.0)

Daily samples from 2018-10-21 to 2026-11-19 gave 108 arcs, broken mostly by ion thrust. Modelling sunlight lowered the median error of the 2022-2026 coasting arcs from 123 to 71 km. The refit above replaces this work.

## Narrative: what changed

- The 2026-12-22 pass rewrote `modelNote`, dropped the old `forces` block (now `physical`, and `craft[mtm].propulsion` for the engines), and corrected three statements. The engines did not run "for most of the journey" but for about a quarter of it. The insertion-burn entry said both that no ESA page gives the 77 percent figure and that ESA gives it; ESA does (2026-11-23). The separation altitude is about 8,490 km, not 8,847.
- `craft[mtm].separation.t` is 12:20 UTC, to match the step in the mass and area models; it was the planned 12:00.

## Sources consulted

Structured in the flight file's `sources[]` (43 entries), each with a `tier`. The higher tier wins and conflicts are written next to the value.
- Navigation: Horizons -121; ESA's SPICE kernels; Jehn et al. 2011 (ISSFD).
- Primary: ESA, JAXA/ISAS, DLR, Airbus, and QinetiQ pages; ESA BR-335; JAXA's Mio fact sheet and its briefing of 2026-12-04; Snyder et al. 2010 (T6 ground test); Hadid et al. 2024 (abstract only).
- Secondary: digg.com, Starlust, and SpaceNews, for the sunshield only; Wikipedia, for the flight number VA245 only.
- Dropped: Wikipedia's BepiColombo article (nothing rests on it).

## Conflicts, and what is used

- **Separation altitude:** 8,489 km from Horizons' positions at 22:47 UTC. Horizons' header says 8,847, which its track reaches about nine minutes earlier. DLR says 11,640, the orbit's highest point.
- **Transfer module's separation:** ESA's article puts the first Doppler sign at 12:20 UTC, its updates page at 12:41. The models use 12:20.
- **Mio's mass:** 255 kg (JAXA, the operator); ESA's fact sheet and Airbus say 275.

## Still unverified

- The sunshield's failed release (2026-12-16): cause, effect, and next steps. ESA's post was read only as quoted by news sites; an update is due by mid-January. No mass step is taken.
- Airbus's figures: module masses, 4,074 kg at launch, 825 kg of chemical propellant. The site blocks automated requests, and the archived PDF is its block page.
- The insertion burn's 635 km altitude and planned 37 minutes: from the title of an ESA post on X.
- ESA's switch-off time for the ion engines (2026-06-15 13:24 UTC): read through a search summary; the page gave no text.
- No specific impulse in flight, and no reflectivity, is published; 4,300 s and cr 1.3 are assumptions.
- COSPAR 2018-080A: from the repo catalog; NSSDCA's page returned no data.
- ESA has newer kernels (00257 and 00258) that Horizons does not carry yet. The predicted part will change.

## Decisions made

- The stack is the primary and ends at the separation; MPO and Mio continue as separate craft from the same state (user, 2026-12-20).
- Mio's path is calculated until Horizons has one (user, 2026-12-20/21).
