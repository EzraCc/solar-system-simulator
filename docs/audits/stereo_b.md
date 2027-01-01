# Audit record: STEREO-B (`stereo_b`)

Twin of STEREO-A; the shared launch, sources, and light-pressure model are in `docs/audits/stereo_a.md`.

| | |
|---|---|
| Audit date | 2026-12-22 |
| Engine checked against | 0.31.0 (`engine/VERSION`) |
| Tools | `tools/pull_horizons.py` (coast placement, kicks), `tools/event_points.py`, `tools/arc_fit.py`; the flight file is stamped `pull_horizons.py@e015c9bbbc53` |
| Horizons record | -235, "STEREO-B_merged", revised 2023-02-08, no fit-through line. Tracked to 2014-09-28; predictions after it, except `behind_2016_256_01.depm`, made from the 2016 recovery's tracking |
| Output | `data/flights/stereo_b.json` (schema 2); audit work in `staging/stereo_b/` (git-ignored) |
| Text checked | 2026-12-23, against the mission pages: nothing to change |

## Sections done, deferred, and why

| Section | State |
|---|---|
| §1 identity | done: aka, COSPAR 2006-047B, Horizons -235, agencies with roles, `related` (STEREO-A), status with dated sources |
| §2 launch | done: the shared Delta II, 2006-10-26 00:52 UTC, pad 17-B (as STEREO-A) |
| §3 physics | done, below |
| §3 bodies | the Moon (two passes; Lunar transit) and Earth, both drawn; Earth's waypoints cover 2006-10-26 to 2007-05-12. No small bodies |
| §4 instruments | deferred (first pass) |
| §5 narrative | done: `summary`, `goals`, `route`, `findings[]` (3), `surprises[]` (3), `milestones[]` (1), `modelNote`, story |
| §6 chapters | done (data layer): 2 gravity assists, 3 observations. The loss of contact is in the story, not a chapter (mission end) |
| §7 images | existing kept |
| §8 provenance | Horizons block with sha256; fixes `tracked` or `predicted`; `calculated` stamped |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 5.4 | 8.7 |
| Leaves, after liftoff | 17.2 to 20.1 (second stage off at 17.2, third stage 18.6 to 20.1) | 18.7 |

- **Source:** planned times, https://www.issfd.org/ISSFD_2007/21-3.pdf (Table 1). Separation at 25 minutes agrees with the APL and NASA releases.
- **Result:** The same kind of launch. The real wait was about 3 minutes shorter; we leave as the third stage lights.

## Physics

**Re-placed 2026-12-23 from the checked files** (`pull_horizons.py@5d1d377ab1d7`, engine 0.31.0; the live file). The path is now read from the mission's own trajectory files, inside the stretches the data check left unflagged (`tools/clean_record.py`; `data/horizons-check/stereo_b/`), instead of Horizons' rows. No burn is flown where the record's position jumps; the path breaks at a jump only where a coast would otherwise leave the bound (user, 2026-12-22). **63 fixes**, 33 n-body coasts, 2 midway fixes (2006-11-11 and 2006-11-24), and **3 kicks**: A1 (11.647 m/s), A2+ (28.422 m/s), and P2 (4.945 m/s at 10:02:09 UTC). S1+, A4+, A5+, engineering burn 2, and the dumps come with position jumps, so none is flown. At 2,387 random moments of the tracked span the drawn path is a median 423 km and at most 1,611 km from the files, at most 0.95 of the bound. What follows describes the version of 2026-12-22.

**61 fixes** (51 tracked, 10 predicted), **31 n-body coasts** of 61 legs, **73 kicks**, 3 midway fixes, no leg over the audit bound (60 s along the path, 1,000 km off it). The old file had a straight Earth-to-Moon leg for the first three months.

- **Fix reasons:** seam 20, burn 16, drift 13, flyby 7, provisional 3, launch 1, end 1.
- **Midway fixes:** 2006-11-02, 2006-11-12, and 2006-11-24, all in the Earth phasing orbits. `check_provisional_fixes.py` finds each still needed.
- **Mass and light pressure:** 589 kg (547 kg dry and about 42 kg of hydrazine, the amount left at the last contact); sphere, cr 1.3, area 7.0 m^2 (STEREO-A's estimate).

### Early manoeuvres

| Burn | Fitted time (UTC) | Fitted | Published (weekly status reports) |
|---|---|---|---|
| Engineering burn 1 | 2006-10-28 17:23 | 0.204 m/s | 0.2 m/s |
| A1, perigee raising | 2006-10-30 21:05 | 11.65 m/s | 11.7 m/s |
| Engineering burn 2 | 2006-11-02 21:01 | 0.200 m/s | size not given |
| A2+ | 2006-11-14 16:13 | 28.42 m/s | 28 m/s, 25 minutes |
| P2 | 2006-11-17 10:02 | 5.28 m/s | "just prior to perigee" (11:18); size not given |
| A4+ | 2006-12-06 19:57 | 0.204 m/s | 0.201 m/s |
| S1+ | 2006-12-21 16:07 | 11.068 m/s | 11.065 m/s |
| A5+ | 2007-01-08 18:42 | 0.792 m/s | 0.786 m/s |

P2 was first fitted 33 minutes after perigee at 10.1 m/s, 154 km off. The tool now looks at each sample interval of a published day first, and the burn shows in the 2-minute samples of 10:00 to 10:06.

### Joins in the record

Six steps move the craft further than their velocity change could, so they are joins between trajectory files, not burns: 2014-01-09 (626 km), 2014-01-20 (375 km), 2014-02-05 (671 km), 2014-02-27 (601 km), 2016-08-30 (51,994 km), and 2016-09-12 (76,606 km).

The two of 2016 are the recovery. The header dates the tracked file from 2016-08-21, but the vectors change over between 2016-08-29 23:50 and 08-30 00:00. The operations report of 2016-08-29 says the prediction in use was about 40,000 km off, which is the size of the first jump. After 2016-09-12 the record returns to the older prediction, though the later tracking shows that to be wrong: positions after that date are probably 50,000 to 80,000 km off.

### Event points

| Encounter | Closest approach (UTC) | From centre | Altitude | APL release |
|---|---|---|---|---|
| Moon, first pass | 2006-12-15 21:03:11 | 11,775.6 km | 10,038.2 km | 11,776 km "above the lunar surface" |
| Moon, gravity assist | 2007-01-21 09:03:46 | 8,820.5 km | 7,083.1 km | 8,818 km "of the surface" |

APL's distances match the Moon's centre, as for STEREO-A.

**Transit of the Moon, 2007-02-25:** computed from Horizons and the engine's Moon, the disc touches the Sun from 06:50 to 18:50 UTC (10-minute steps), closest to the centre at 13:10, at 1.72 million km from the Moon. NASA's article gives the date and a Moon 4.4 times smaller than from Earth.

### Arc fit (2007-01-24 to 2014-09-27, daily samples, bound 1e-5 of the Sun distance)

| Run | Arcs | Median rms | Worst rms | Breaks |
|---|---|---|---|---|
| no light pressure | 6 | 609 km | 759 km | 5 |
| fitted per arc | 6 | 451 km | 576 km | 5 |
| fixed: cr 1.3, 7.0 m^2, 589 kg | 6 | 547 km | 768 km | 5 |

Light pressure helps but doesn't change the arc count, as for STEREO-A. The fitted beta falls from 1.13e-5 in 2007 to 0.77e-5 in 2014 (median 0.97e-5); the fixed form gives 1.18e-5, about 20% above that median. The breaks are 0.13 to 0.50 m/s steps where the momentum dumps add up; the file flies those as kicks.

## Sources and citation errors fixed

| Item | Was | Now |
|---|---|---|
| Last contact, 2016-09-23 | Wikipedia | NASA's Behind status page and the operations report of 2018-10-22 |
| Cause of the loss | "an uncontrolled spin" from the reset | star tracker and inertial unit failed together (same report); the reset was a planned test |

NSSDCA's text swaps the two craft (it has B leading Earth); not used for that. The reports also disagree with each other on the battery: 2 of 11 cells out in 2016, 3 bypassed in the 2018 summary. The text says "dead battery cells".

## Still unverified, with reasons

- P2 and engineering burn 2 sizes: not in the weekly reports.
- Light-pressure area and coefficient: an estimate, as for STEREO-A.
- The path after 2014-09-28 outside the recovery: prediction. Nothing was heard, and the 2023 optical search found nothing.
- Specific findings from STEREO-B alone: the pages read credit the pair.
