# Audit record: Parker Solar Probe (`psp`)

Third mission of the full audit (docs/flight-audit-checklist.md; format: docs/audits/lucy.md). The audit work is in `staging/psp/` (git-ignored).

| | |
|---|---|
| Audit date | 2026-12-19/20; physics and fix placement redone 2026-12-22 |
| Engine checked against | 0.26.0 (`engine/VERSION`) for the drawn path; the arc fits below ran on 0.17.0 |
| Tools | `tools/pull_horizons.py` (coast placement, kicks, automatic encounters), `tools/arc_fit.py`, `tools/event_points.py`, `tools/srp_fit.py` |
| Horizons record | -96, revised 2026-12-11, fit to tracking through 2026-11-15, planning trajectory after; nine kernel segments, 2018-08-12 to 2033-01-01 |
| Output | `data/flights/psp.json` (schema 2), to the end of Horizons' record, 2033-01-01 |
| Status | in `data/` |
| Text checked | 2026-12-23, against the mission pages: status to 2026-12-07 (beacon on 12-05, telemetry from 12-07), from NASA's post of 2026-12-09 |

## Sections done, deferred, and why
| Section | State |
|---|---|
| §1 identity | aka, Horizons -96, agencies with roles, craft, status. COSPAR 2018-065A (NSSDCA, read 2026-12-20). `related[]` empty (nothing sourced). |
| §2 launch | 2018-08-12 07:31 UTC from the Horizons header; second not published there; the pad name is Horizons' ("Kennedy Space Center Complex 37"), which we read as Cape Canaveral SLC-37. Parking orbit: see "Launch" below. Rocket details: not read. |
| §3 physics | done, below. |
| §3 bodies | Venus only (seven assists); the distant Venus pass of 2026-02-02 (1.51 million km) is not a flyby. No small bodies. The Sun is the observed target. |
| §4, §7 | deferred (first pass). |
| §5 narrative | summary, goals, route, findings (4), surprises (2), modelNote, milestones, story; `significance` and `statusNote` moved to `history` and removed. |
| §6 chapters | 7 gravity assists and 3 observation chapters (first encounters, into the corona, the closest passes); perihelia are in `perihelia[]` and the story, not chapters. |
| §8 provenance | Horizons source block with kernels, revision, fit-through, sha256 of 96 responses; `calculated` stamped; `tools/reproduce.py` does not exist yet. |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 11.8 | 24.2 |
| Leaves, after liftoff | 22.4 to 39.0 (second stage 22.4 to 36.6, third stage 37.5 to 39.0) | 34.2 |

- **Source:** planned times, United Launch Alliance brochure, https://www.ulalaunch.com/docs/default-source/launch-booklets/divh_parkersolarprobe_mob.pdf. Separation at 43.3.
- **Result:** The same kind of launch. The real wait was about 12 minutes shorter, but the burns took 17 minutes, and our single instant falls inside them.

## Physics

### Horizons data screen
Revision 2026-12-11, fit-through 2026-11-15. The 2026-12-08 revision that H1 examined had a frozen state (2026-11-16 to 22) and all-zero rows (to 2027-04-05); **this revision has neither** (5,256 daily rows, 2018-08-13 to 2033-01-01, no zero or repeated rows). Kernel seams listed in the header: 2025-06-25, 2025-10-08, 2025-11-24, 2026-01-15, 2026-01-28, 2026-05-26, 2026-09-02, 2026-09-24. Three seams show up as arc-fit breaks (2025-06-25: 79.8 m/s; 2026-09-02: 7.2 m/s; 2026-05-26: 0.63 m/s). The 2025-06-25 one is the 88 m/s, 78,000 km jump H1 reported; it is a seam between the reconstruction and a prediction kernel, not a burn.

### What the drawn path is now (2026-12-22)

**Sunlight and burns fitted again 2026-12-31** (`pull_horizons.py@c7da5a479d0d`, engine 0.42.0, which has sunlight's drag and DE440's masses; the live file). The 82 fixes and 78 coasts are the same points as before. The effective area is now 4.1 m^2 at 0.05 AU and 4.8 m^2 at 0.75 AU, a smooth curve between (`tools/area_fit.py`, from the checked files; planned path after 2026-09-29 left out of the fit). 20 kicks: the same 19, and 0.016 m/s 13 hours after TCM-01.

| Sunlight law, all on engine 0.42.0 | Flown coasts (44): mean, worst | Planned coasts (29), not in the fit: mean, worst |
|---|---|---|
| Before (4.174 + 1.046 r m^2, `srp_fit.py`) | 259 km and 8.1 s, 726 km and 23.8 s | 804 km and 35.3 s, 1,234 km and 62.7 s |
| **Two points (adopted)** | **86 km and 3.4 s**, 551 km and 31.2 s | **376 km and 20.6 s**, 879 km and 65.6 s |
| Three points | 118 km and 4.2 s, 361 km and 25.0 s | 549 km and 26.2 s, 871 km and 61.7 s |
| Four points | 100 km and 3.6 s, 485 km and 29.2 s | 417 km and 22.0 s, 839 km and 64.3 s |

Flown coasts are those from the first Venus assist to 2026-09-29. More points didn't help, so the simplest law is used. Most of the gain is from fitting the checked files the way the coasts are flown, not from the new engine. The coast of 2024-06-30 to 2024-09-30 got worse (now the worst, 551 km and 31.2 s; inside the bound). One planned coast (2029-07-31) misses the bound, by 9%; before it was 14.

**Re-placed 2026-12-23 from the checked files** (`pull_horizons.py@5d1d377ab1d7`, engine 0.31.0). The path is now read from the mission's own trajectory files, inside the stretches the data check left unflagged (`tools/clean_record.py`; `data/horizons-check/psp/`), instead of Horizons' rows. No burn is flown where the record's position jumps; the path breaks at a jump only where a coast would otherwise leave the bound (user, 2026-12-22). From 2024-10-19 to 2026-09-29 that means the mission's reconstructions, where Horizons still serves the plan: 17 of the old fixes were over 1 km off, the worst 237,023 km (2025-06-19). **82 fixes**, 78 n-body coasts, no midway fixes, 19 kicks (18.6 m/s in all). The coast into closest approach at Venus assist 7 now passes 387.1 km up (376.5 in the plan). Points after 2026-09-29 are predictions; the same 14 legs there miss the bound by at most 24%. At 2,999 random moments of the reconstructed span the drawn path is a median 132 km and at most 726 km from the files, at most 0.72 of the bound. What follows describes the version of 2026-12-22.

**81 Horizons fixes, 74 n-body coast legs, no midway fixes.** Fixes sit at events only: launch, 55 perihelia, 10 Venus closest approaches (seven assists, the distant passes of 2026-02-02 and 2031-08-12, and the predicted pass of 2032-11-07), 11 joins in Horizons' record, 3 in the launch window, and the end. The seven other flown legs are two-body arcs at the launch and the joins. The staged version of 2026-12-20 had 197 fixes and no coasts; the first coast placement had 150, 63 of them in hand-typed Venus zones.

- **Venus:** the coasts fly straight through every pass. Flown from 1.5 days before closest approach to 1.5 after with no fix between, the engine misses Horizons by 28-78 km at the seven assists and 5 km at the 2026-02-02 pass (`tools/check_encounters.py`). The planet is held within 2 km there by its mission waypoints.
- **Kicks:** 16 burns flown as instant velocity changes, 13 from the navigation table and 3 later steps, 18.3 m/s in all; the largest leaves 20 km.
- **Light pressure and mass** (`physical`): area 4.174 + 1.046 r m^2 (r in AU), cr 1.667, 555 kg (`docs/fit-reports/srp-arrays.md`).
- **Bound:** 60 s along the path and 1,000 km off it. Every leg in the tracked record is inside. In the prediction, 14 legs from 2027-02-28 on miss it by at most 24% and are listed in `calculated.predictedCoastMisses`; they get no extra fixes, because the prediction shifts with each revision.

### Event points (`tools/event_points.py`, via scratch wrapper)
| Assist | Closest approach (TDB) | Horizons, from centre | Altitude | Speed at CA | v-infinity |
|---|---|---|---|---|---|
| 1 | 2018-10-03 08:45:36 | 8,480.6 km | 2,428.8 | 24.54 km/s | 22.96 |
| 2 | 2019-12-26 18:15:54 | 9,056.5 | 3,004.7 | 24.45 | 22.96 |
| 3 | 2020-07-11 03:24:49 | 6,885.2 | 833.4 | 24.94 | 22.99 |
| 4 | 2021-02-20 20:06:54 | 8,436.6 | 2,384.8 | 24.59 | 22.99 |
| 5 | 2021-10-16 09:31:58 | 9,860.5 | 3,808.7 | 24.35 | 22.98 |
| 6 | 2023-08-21 12:04:03 | 10,057.3 | 4,005.5 | 24.32 | 22.98 |
| 7 | 2024-11-06 18:44:49 | 6,428.3 | 376.5 | 25.07 | 22.99 |

Each has the 1% gravity sphere (radius 1.68-1.72 million km, crossed about 1.7 days either side) and the sphere of influence (radius 619,000-620,000 km, crossed 7.5 hours either side), with craft and Venus fixes in `events.json`. v-infinity in equals out at all seven. Published distances were not found; Horizons' own header gives only the dates, which agree. The event tool needed a clamp in a scratch wrapper (window starts before the record for assist 1).

### Perihelia (`perihelia.json`, 42 to 2029-10)
35.67 solar radii (24.82 million km, 95.3 km/s) for 1-3; 27.87 (4-5); 20.35 (6-7); 15.98 (8-9); 13.28 (10-16); 11.44 (17-21); 9.864 (22-26, 6,862,560 km, 190.77 km/s); 9.854 (27-31); 9.851-9.853 after (planning trajectory). NASA: 6.1 million km above the surface, 692,000 km/h (192 km/s); Guinness: 6,167,590 km, 11:53:48 UTC. Horizons: 6,166,860 km above 695,700 km; 11:41 UTC; 190.8 km/s. Distance agrees to 730 km.

**The time gap is resolved (2026-12-23):** Horizons serves the plan for that pass. The mission's reconstruction gives perihelion 22 at 11:53:47.6 UTC, 6,863,522 km from the centre, 6,167,821 km above 695,700 km: Guinness's time to the second and its distance to 231 km. Perihelia 23 and 24 move by 16 and 20 minutes; 25 falls in a stretch the check left out and keeps Horizons' value. The speed gap (190.76 against 192 km/s) is still unexplained.

### Arc fit (W1; bound 1e-5 r, floor 10 km; 5,256 daily samples; about 4 minutes per full run)
| Run | Arcs | Mean arc | Median rms | Note |
|---|---|---|---|---|
| no SRP | 59 | 88 d | 207 km | 1 skipped sample |
| fitted beta per arc (primary) | 35 | 149 d | 200 km | beta 0.84-1.18e-5 (arcs over 60 d), median 1.09e-5 |
| fixed spec beta, wet mass 685 kg | 36 | 145 d | 170 km | 9.4e-6 (cr 1.8, A 4.67 m2) |
| fixed spec beta, dry mass 555 kg | 34 | 154 d | 214 km | 1.16e-5 |
| fixed beta 1.08e-5 | 34 | 154 d | 205 km | |
Worst arc rms 443 km (the 9-day launch arc with the first correction); worst single sample 1,311 km.

**SRP matters, and the sourced area form holds up** (citations fixed 2026-12-20). The navigation team models the heat shield as a perfectly diffuse reflector, its thermal emission included (Jones et al. 2017, AAS 17-576, p.5), which gives cr = 1 + 2/3 = 1.667 for a Sun-facing plate: derived from their model, not measured; their prior uncertainty on the scale factor is 10% (1 sigma). The shield is 2.3 m across (press kit specification table; NSSDCA), 4.155 m2; NASA's 'eight feet' is a rounded figure. Mass: 685 kg at launch including 130 kg of propellant (NSSDCA), so 555 kg empty; the press kit says about 635 kg after fuelling (unresolved). Fixed-beta arc fits:

| beta from | beta | arcs | median rms, arcs >= 100 d |
|---|---|---|---|
| fitted per arc | 0.84-1.18e-5 (median 1.095e-5) | 35 | 168 km |
| sourced, 555 kg (empty) | 9.55e-6 | 36 | 165 km |
| sourced, 685 kg (launch) | 7.74e-6 | 40 | 145 km |
| no SRP | 0 | 59 | 229 km |

The recorded model is the sourced `{cr: 1.667, areaM2: 4.155, massKg: 555}` (beta 9.55e-6), with the fitted betas beside it. The fit is 15% stronger than that, close to navigation's 10% prior; the solar panels and bus, which navigation models with shadowing and our cannonball does not, are a likely share. The data prefer the lighter mass; how much propellant remains is not published in what was read.

**Effect at perihelion 22 (2024-12-24, 9.86 R_sun), 42 days from a post-Venus start, in km** (`term-effects-post-venus.json`): along-track / in-plane cross-track / out-of-plane

| Term removed or changed | at perihelion | perihelion + 7 d |
|---|---|---|
| no SRP (beta 9.5e-6 to 0) | 3,660 / 74 / 0 | 1,411 / 151 / 0 |
| beta +10% | -366 / -7 / 0 | -141 / -15 / 0 |
| no 1PN | 36 / -4 / 0 | -29 / -89 / 0 |
| Sun J2 = 2.2e-7 added | 0 / 0 / 0 | 0.1 / 0.2 / 0 |

Bound at perihelion is 69 km. SRP is 50 times the bound, 1PN half of it in 42 days and over it within one orbit (160 km at +68 d), oblateness under 1 km. The orbit is nearly in the ecliptic and the Sun's equator, so out-of-plane is zero to the shown digits. From a start before Venus assist 7 the same terms are amplified about 100 times by the flyby (no 1PN: 790,000 km along-track at perihelion), so 1PN decides which side of Venus the craft passes. The detector shows the SRP as "continuous" pushes of 1.7-2.4 m/s over 3 days at each close perihelion.

### Breaks (SRP run): 34, grouped
- **Burns against the navigation team's manoeuvre table** (Vaquero et al. 2023, SpaceOps-2023 ID 147, Table 5, through 2022). Every executed manoeuvre above the detector's 0.098 m/s threshold is found in Horizons' track, on its date:

| Manoeuvre | Date | Published dv (m/s) | Horizons step (m/s) |
|---|---|---|---|
| TCM-01 | 2018-08-19 | 1.000 + 9.231 (two parts) | 8.7 (19-21 Aug; arc-fit break 2018-08-22, 9.3) |
| TCM-02 | 2018-08-31 | 0.733 | 0.76 |
| TCM-04c | 2018-09-29 | 0.069 | below threshold |
| TCM-06 | 2018-12-09 | 1.101 | 1.10 |
| TCM-09a + 09b | 2019-12-08 | 0.301 + 0.141 | 0.34 |
| TCM-11 | 2020-01-10 | 0.912 | 0.91 |
| TCM-13 | 2020-06-22 | 0.158 | 0.16 |
| TCM-15 | 2020-07-19 | 1.505 | 1.51 |
| TCM-16 | 2020-12-28 | 0.070 | below threshold |
| TCM-18 | 2021-02-15 | 0.411 | 0.34 |
| TCM-20 | 2021-05-15 | 0.911 | 0.89 |
| TCM-22 | 2021-09-29 | 0.097 | 0.10 |
| TCM-25 | 2022-03-12 | 0.774 | 0.78 |

  The table ends in 2022. Three later steps have no published match read: 2023-06-07 (0.20), 2023-10-13 (0.41), 2024-08-26 (0.37 m/s; press reports a short manoeuvre in August 2024 ahead of Venus 7, not yet read in a NASA source). The 2023-08-03 burn NASA reports is below the threshold. Published propellant at launch: 135 m/s of dv; the table's executed total through 2022 is about 17 m/s.
- **Kernel seams (not burns):** 2025-06-25 (79.8 m/s), 2026-09-02 (7.2), 2026-05-26 (0.63), 2025-11-30 (0.42, six days after the 2025-11-24 seam).
- **The break at Venus assist 3 (2020-07-11): not in the craft's path (2026-12-22).** The arc fit priced it at 199 m/s and mispredicted the path after the flyby by 47,000 km. The engine now coasts from the perihelion before (2020-06-07) to closest approach and on to the next perihelion (2020-09-27) with misses of 50 and 229 km, and straight through the flyby with 41 km. It needs no burn there, so the break was the arc fit's. Its daily samples around a pass 835 km up are the likely cause; that was not tested.
- **Missing physics at the 1e-5 level**: breaks with the residual climbing (tail over 0.6 of the bound) in 2021-2023 and in the planning trajectory 2028-2029; the predicted span's arcs are ordinary at 0.2-0.7 m/s apart.

## Narrative: what changed
New fields: `summary`, `goals`, `route`, `routeSource`, `findings[4]`, `surprises[2]`, `modelNote`, `milestones[5]`, `chapters[10]`, `story`, `perihelia`, `timeline[7]`, `forces.srp`, `history`, `auditRecord`; `significance` and `statusNote` removed (text under `history`). Findings are reported as of their publication.

## Sources consulted (citations fixed 2026-12-20)
Structured in the flight file's `sources[]`, each with a `tier`: **navigation** (how the craft is actually flown), **primary** (agency and peer-reviewed), **secondary**. Where tiers disagree, the higher one wins and the conflict is noted.
- Navigation: Horizons -96 (revised 2026-12-11) and its header; Jones et al. 2017, AAS 17-576 (read in full; SRP and desaturation model); Vaquero et al. 2023, SpaceOps-2023 ID 147 (read in full; manoeuvre table, Venus targets, propellant); Ryne et al. 2019, NTRS 20210006380 (abstract only). The two papers are archived in `sources/pdfs/`.
- Primary: NASA press kit, August 2018 (archived); NSSDCA 2018-065A; NASA SVS heat-shield article (2018-07-05); NASA releases of 2024-12-27 and 2026-12-09; Fox et al. 2016; Kasper et al. 2019; Bale et al. 2019; Howard et al. 2019; Kasper et al. 2021; Wood et al. 2022 (all six DOIs checked against Crossref).
- Secondary: Guinness World Records (closest-approach figures, beside NASA's).
- Dropped: Wikipedia (masses now from NSSDCA and the press kit), the generic NASA blog entry (manoeuvres now from the navigation table), the APL mission page (did not load).

## Still unverified
- Mass: NSSDCA 685 kg with 130 kg propellant vs the press kit's 635 kg after fuelling; propellant remaining.
- JPL's navigation role is inferred from the papers' authors and subject; no role statement read.
- Manoeuvres after 2022 (the navigation table ends there) and the August 2024 one (press only).
- Published Venus flyby altitudes are approximate (NSSDCA) for V1, V2, V6 and V7; V3-V5 come from the navigation paper.
- The perihelion speed gap (190.8 vs NASA 192 km/s; 190.8 is what a 9.86 R_sun pass on this orbit gives). The time gap was the plan Horizons serves (resolved 2026-12-23, above).
- Horizons predictions after 2026-11-15 shift with each revision.
- The APL mission page did not load on 2026-12-20; status comes from NASA's 2026-12-09 post instead.
- Not needed: the launch second (user, 2026-12-20: the first waypoint fixes the path).

## Decisions made

- The path runs to the end of Horizons' record, 2033-01-01, with the 2032-11-07 Venus pass as a predicted event (user, 2026-12-21).
