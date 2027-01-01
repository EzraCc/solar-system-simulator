# Audit record: Psyche (`psyche`)

| | |
|---|---|
| Audit date | 2026-12-23 |
| Text checked | 2026-12-23 |
| Engine checked against | 0.31.0 (`engine/VERSION`) |
| Tools | `tools/horizons_data_check.py`, `tools/thrust_fit.py`, `tools/thrust_model.py`, `tools/thrust_refit.py`, `tools/pull_horizons.py`, `tools/event_points.py` |
| Horizons record | -255, "Psyche"; the navigation team's files (JPL), tracked through 2026-11-10, a plan after that, to 2029-02-26 |
| Data check | `data/horizons-check/psyche/`: 22 position jumps, the largest 31,380 km |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 45.6 | 45.6 |
| Leaves, after liftoff | 54.0 to 56.2 | 55.6 |

- **Source:** planned times, NASA launch blog, https://science.nasa.gov/blogs/psyche/2023/10/13/key-milestones-for-todays-psyche-launch. Separation at 62.4.
- **Result:** The same kind of launch, and the same wait; our instant falls inside the burn.

## Path

25 fixes, 16 coasts, 0 midway fixes. 22 fixes are tracked, 3 are predicted.

- **Flown part:** every leg is inside the bound (60 s along the path, 1,000 km to the side); the worst leg is at 1.00 of it, in the first year.
- **Plan, 2027-01-05 to 2029-02-26:** one coast, off by up to 3,309 km (3.3 times the bound, 200 s). Kept without a fix, as the rule for predictions says.
- **31,380 km jump on 2027-01-05**, where the plan's file takes over: the path breaks there. No burn is flown across it.
- The old file's last leg, from the end of the record to a guessed arrival in July 2029, is gone. Capture is in the text only.
- Flown through Mars from Horizons' own state 1.5 days before: 12.2 km off after 3 days (`tools/check_encounters.py`).

## Thrust

37 arcs and 19 short firings, fitted to the record. (A 20th, 0.07 m/s on 2026-05-19, was our error at Mars and is gone since engine 0.40.0.) No thrust schedule is published in what we read.

- **Flown years:** thrust = throttle x min(253, 398 r^-0.82) mN, r in AU (docs/fit-reports/electric-thrust-psyche-dawn.md). NASA gives up to 250 mN (2026-10-22), the press kit 240.
- **The plan uses another curve:** more thrust than ours near 2.1 AU (about 16%), less near 3.1 AU (about 40%). Forcing our curve on it made the fit invent a 15.8 m/s burn. The arcs from 2027-01-05 on therefore carry millinewtons, not a throttle.
- **Mass:** 2,747 kg at launch to about 1,840 kg on 2029-02-26, calculated at 1,630 s specific impulse: about 907 kg of xenon out of up to 1,085 kg. The launch mass is an "up to" value, so all masses are approximate.
- **Sunlight:** 75 m^2 at Cr 1.3, assumed from the size of the arrays, not fitted: ion thrust hides it.

## Mars gravity assist

| | Our track | Published |
|---|---|---|
| Closest approach (UTC) | 2026-05-15 19:28:03 | |
| Altitude | 4,610.7 km | 4,609 km (JPL, 2026-05-19) |
| Speed relative to Mars | 5.51 km/s | |
| Plane of the orbit | 1.59 to 2.63 degrees | about 1 degree of change |
| Speed around the Sun, 2.7 days before and after | 28.59 to 29.05 km/s | 1,000 mph (0.45 km/s) gained |
| Mars's pull above 1% of the Sun's | 2026-05-12 17:25 to 05-18 21:07 | |

## Text

- Sources: NASA's mission, science, and asteroid pages, JPL's press kit, five posts of the mission's blog, and two JPL news releases, all read 2026-12-23.
- Conflicts: thrust 240 mN (press kit) or 250 (NASA, 2026), both given. The principal investigator is listed at Arizona State University in 2023 and at the University of California, Berkeley, in 2026; both noted.
- NASA says the thrusters ran intermittently before Mars, and nearly without pause only since 2026-09-28.
- "Bow shock detected" is a "may have" in the source, and is written that way.

## Not done

- The asteroid orbits: no trajectory is published past 2029-02-26.
- Instruments (first pass), and new images.
- Recheck when a new Horizons revision replaces the plan.
