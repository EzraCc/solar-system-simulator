# Audit record: OSIRIS-REx, now OSIRIS-APEX (`osiris_rex`)

| | |
|---|---|
| Audit date | 2026-12-24 |
| Text checked | 2026-12-24 |
| Engine checked against | 0.34.0 (`engine/VERSION`) |
| Tools | `tools/horizons_data_check.py`, `tools/area_fit.py`, `tools/fit_small_body_fixes.py`, `tools/pull_horizons.py`, `tools/fit_planet_fixes.py`, `tools/check_encounters.py` |
| Horizons record | -64, revised 2025-09-18, 46 files; tracked through 2025-01-27, predicted after |
| Data check | `data/horizons-check/osiris_rex/`: jumps of 1,125, 939, and 2,574 km (2023-10-23, 2024-02-09, 2024-10-09) |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 21.4 | 31.1 |
| Leaves, after liftoff | 33.8 to 40.6 | 41.1 |

- **Source:** planned times, United Launch Alliance brochure, https://www.ulalaunch.com/docs/default-source/default-document-library/av_osirisrex_mob.pdf. Separation at 55.6.
- **Result:** The same kind of launch; we leave half a minute after the planned burn ends.

## Path

32 fixes, 20 coasts, 1 midway fix (2023-06-23). 27 fixes are from the tracked record and 5 are predicted.

- **Every coast up to September 2025 is inside the bound** (60 s along the path, 1,000 km to the side); the worst are at 1.00 of it, just after launch.
- **Two planned coasts are over it:** 2025-09-23 to 2027-03-16 (1,778 km, 1.07 of the bound) and 2027-03-16 to 2029-01-01 (4,548 km, 2.10). They are predictions, so they get no extra fixes.
- **Jumps:** the path breaks at the three above. No burn is flown across one.
- **Bennu and Apophis:** the craft follows the asteroid while it is there. The last three days before each arrival, and the day after leaving Bennu, are plain connecting curves.
- Bennu has 17 fixes and Apophis 43, from the mission's own files, at most 1,373 and 1,432 km off (0.69 and 0.95 of the bound). Apophis needs more because its own pass of Earth bends its orbit. Bennu is shown from Earth's flyby in September 2017 to the capsule's return in September 2023, and Apophis from 2029-04-05, just before it passes Earth, to the end of the stay (engine 0.39.1); both are hidden outside those dates.
- **Earth:** four more waypoints for its flybys in `data/bodies/planet_fixes.json` (2023, 2025, 2027, 2029). No existing waypoint changed.

## Found on the way

- **The planet file for this craft ends in January 2025, and our reader carried on past its end without saying so.** Earth came out far outside the Solar System, so the flybys of 2025, 2027, and 2029 were missed. The reader now refuses dates outside a file and picks one that covers the whole record. The committed data checks were not affected: this craft's rerun is identical.
- **`tools/check_encounters.py` flew every craft without sunlight.** With each flight's own sunlight, the worst miss falls from 278 to 15 km at Mercury and from 80 to 14 km at Venus.

## Forces

- **Sunlight** (reflectivity factor 1.3): 10.4 m² at 0.5 AU, 12.1 at 0.75, 12.7 at 1.0, and 11.8 at 1.4, scaled by 1.31 from 2016-12-28, 2.08 from 2021-05-10, 1.92 from 2023-09-24, and 1.76 from 2027-06-20. The dip near the Sun fits the tilted panels that the team calls the fig leaf.
- **Burns:** 24 fitted, 1,238 m/s in total: 12 at published dates, 12 found in what the path left over. The largest is 431 m/s on 2016-12-28. TCM-9 (2022-09-21) sits between two fixes and is not flown.
- **Mass:** 2,110 kg at launch (NASA). NSSDCA's 1,529 kg does not fit: our burns take 2,110 kg down to about 1,240 by 2023, and navigation had 1,190 plus the 50 kg capsule (Wibben 2024).

## Events

| | Our track | Published |
|---|---|---|
| Earth, 2017 (UTC) | 09-22 16:51:46, 17,221 km up, 8.52 km/s | 16:52, 17,237 km (NSSDCA) |
| Arrival at Bennu | within 18.6 km at 2018-12-03 17:10 | 17:00 (Antreasian 2019) |
| Touch-and-go | 2020-10-20 21:49:50 | signal at Earth 22:08, 18.5 light-minutes later (NSSDCA) |
| Departure from Bennu | | 2021-05-10 20:00 |
| Earth, 2023 | 09-24 14:44:48, 781 km up, 12.26 km/s | "nearly 800 km" (Wibben 2024) |
| Earth, 2025 | 09-23 17:00:03, 3,443 km up, 10.96 km/s | 1:00 p.m. EDT, 3,438 km (NASA) |
| Earth, 2027 (planned) | 03-16 03:29:33, 4,187 km up | "next March" (University of Arizona) |
| Earth, 2029 (planned) | 04-13 23:05:28, 1,152 km up | |
| Arrival at Apophis (planned) | within 18.6 km at 2029-06-04 01:10 | June 2029 (NASA) |

- The craft crosses Bennu's escape speed about 50 times, so escape speed can't mark arrival or departure. The published times are drawn. Apophis's arrival is the first time the plan comes as close as OSIRIS-REx was when it arrived at Bennu.
- **Earth flybys and the orbit:** 2017 tilted it from 0.2 to 6.3 degrees. 2023 moved its closest point to the Sun from 0.90 to 0.50 AU, 2025 back out to 0.82, and 2027 is to bring it in to 0.51 again.

## Text

- The old text gave the mission one Earth gravity assist. There are five, two still to come.
- Sources: NASA's mission, science, capsule, sample, and flyby pages, its press kit, NSSDCA's page, the University of Arizona's news of 2026-10-12, and three navigation papers, read 2026-12-23 and 2026-12-24.
- Still operating as of 2026-10-12 (University of Arizona).

## Not done

- The orbits at Bennu and Apophis: no asteroid view exists or is planned.
- An image of Apophis, instruments, and new images.
- The capsule's own path: it left the craft four hours before entry.
