# Audit record: Dawn (`dawn`)

| | |
|---|---|
| Audit date | 2026-12-23 |
| Text checked | 2026-12-23 |
| Engine checked against | 0.33.0 (`engine/VERSION`) |
| Tools | `tools/horizons_data_check.py`, `tools/thrust_fit.py`, `tools/thrust_model.py`, `tools/thrust_refit.py`, `tools/fit_small_body_fixes.py`, `tools/pull_horizons.py`, `tools/event_points.py` |
| Horizons record | -203, "Dawn", revised 2019-01-03; JPL navigation's final reconstruction, 2007-09-27 to 2018-10-31 |
| Data check | `data/horizons-check/dawn/`: position jumps between orbit solutions, the largest on the drawn cruises 542 km (2014-09-15) |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 42.6 | 45.4 |
| Leaves, after liftoff | 51.6 to 57.2 (second stage 51.6 to 54.2, third stage 55.8 to 57.2) | 55.4 |

- **Source:** planned times, NASA press kit of September 2007, https://www.jpl.nasa.gov/news/press_kits/dawn-launch.pdf.
- **Result:** The same kind of launch; our instant falls between the two burns, half a minute before the third stage lights.

## Path

44 fixes, 32 coasts, 1 midway fix (45, 33, and 2 until engine 0.40.0). All fixes are from the tracked record.

- Every coast is inside the bound (60 s along the path, 1,000 km to the side): the worst is at 0.83 of it, 948 km.
- **Midway fix:** 2014-11-10, between two jumps of the record (without it, 1.58 of the bound).
- **Mars, corrected 2026-12-31 (engine 0.40.0):** a 1.38 m/s push three hours after the pass, and a midway fix on 2009-01-31, were taken out. They stood for our errors at Mars: its pole was 1.6 degrees off and only its flattening pulled. Without them the path is 36 km off ten days after the pass (1,198 km with the old engine).
- **Jumps:** the path breaks at them. No burn is flown across one.
- **Vesta and Ceres:** the craft follows the asteroid from capture to escape (user, 2026-12-23). The path ends about 3 days before each capture and starts again 3 days after leaving Vesta. The plain curves that join them are off the record by up to 2,279 km.
- Vesta has 9 fixes and Ceres 10, from the mission's own files, at most 2,196 and 3,581 km off (0.65 and 0.87 of the bound).
- After the last contact the craft stays drawn at Ceres. Ceres is shown from 2011-10-08 to 2018-10-31 and Vesta from 2009-02-18 to 2014-10-30, and both are hidden outside those dates: minor bodies are part of a mission, not tracked on their own (user, 2026-12-23).
- **Mars:** one more waypoint for the flyby in `data/bodies/planet_fixes.json` (2009-02-20), found missing by `tools/check_encounters.py`.

## Thrust

111 arcs and 14 short firings, fitted to the record with Vesta and Ceres pulling. No thrust schedule is published in what we read.

- **Law:** throttle x min(92, 345 r^-1.90) mN, r in AU (docs/fit-reports/electric-thrust-psyche-dawn.md). Published: 19 to 91 mN (NASA), 92 (NSSDCA).
- **First cruise**, launch to Vesta: worst 0.18 of the bound. **Second**, fitted whole: worst 0.76.
- **Mass:** 1,217.7 kg at launch, 976 at Vesta, 952 on leaving, 827 at Ceres. The 952 is 1,217.7 less about 260 kg of xenon used by mid-2012, so it is approximate, and later masses with it.

| Xenon used | Ours | Published |
|---|---|---|
| By the end of October 2008 | 72.5 kg | 71.7 kg (Garner 2010) |
| By January 2013 (the start mass of 952 kg already rests on published xenon) | about 284 kg | about 280 kg (Garner 2013) |

- **Specific impulse:** 3,100 s to Vesta, 2,600 s after it, chosen from published xenon totals; NSSDCA gives 3,200 to 1,900.
- **Sunlight:** 40 m^2 at Cr 1.3, assumed from the size of the arrays, not fitted: ion thrust hides it.

## Events

| | Our track | Published |
|---|---|---|
| Mars closest approach (UTC) | 2009-02-18 00:27:58 | 2009-02-18 00:27:58 (NSSDCA) |
| Altitude at Mars | 549 km | 542 km (NSSDCA, 337 miles from NASA) |
| Speed relative to Mars | 5.31 km/s | |
| Plane of the orbit | 1.84 to 6.18 degrees | "plane change" |
| Capture at Vesta | 2011-07-16 04:52, 16,290 km out | 2011-07-16 |
| Escape from Vesta | 2012-09-05 06:21, 17,466 km out | 06:26, 17,200 km (Rayman) |
| Capture at Ceres | 2015-03-06 12:47, 61,104 km out | 12:29 (NSSDCA) |

Capture and escape are the minute the craft's speed relative to the asteroid crosses escape speed. Thrust runs through both, so a different definition gives a time some minutes away.

## Text

- Sources: NASA's quick facts, Vesta, Ceres, and objectives pages, NASA's history article, NSSDCA's page, and four paper abstracts, read 2026-12-23. JPL's site refused our requests, so its news release and blog post were read as archived copies.
- NASA's Vesta page gives "Vesta Departure" as 2017, a typo for 2012, and Ceres arrival as March 5, against March 6 elsewhere. Neither is used.
- How long the orbit at Ceres lasts: "several hundred years" (NSSDCA), or at least 20 years with more than 99% confidence for 50 (JPL, 2018). JPL's is used.

## Not done

- The orbits at Vesta and Ceres: no asteroid view exists or is planned.
- Instruments, and new images.
