# Horizons fit report: Parker Solar Probe (`psp`)

Generated 2026-12-11 by `tools/fit_horizons_path.py psp --report` (docs/v2-port-plan.md §7, H1). Report only: no flight data was changed.

## Summary

- **Truth:** JPL Horizons target -96, revised 2026-12-08; Fit to post-launch tracking data through 2026-Nov-15. Reference planning trajectory for subsequent times. 17,463 states, 2018-08-12 12:00 to 2029-12-31 18:00 TDB, 6-hourly plus 1-hourly near Venus/Earth.
- **Horizons defect:** all-zero vectors 2026-11-22 18:00 to 2027-04-05 00:00 TDB (534 rows); no truth there, so those dates are not scored.
- **Horizons defect:** frozen (repeated) state 2026-11-16 06:00 to 2026-11-22 12:00 TDB (26 rows); no truth there, so those dates are not scored.
- **Position:** max 10,789,642 km (2020-06-07 00:00, leg 4), median 26,413 km, 90th percentile 2,024,970 km. Relative to the Sun distance: max 5.6e-01, median 3.0e-04; 61% of samples exceed the 1e-5·r bound.
- **Stored waypoints vs today's Horizons:** 158 fixedPos points, median 0 km, max 997,279 km; 59 have moved more than 10 km since they were fetched (table below).
- **Timing** (along-track / speed): max 1,920.4 min, median 930 s; 59% of samples over 60 s. On a true UTC basis (the catalog's dates) the ~69 s TDB label offset of every waypoint adds to this: median -74 s, 92% over 60 s.
- **Speed:** max error 12,075 m/s (relative 1.5e-01), median 9.55 m/s; 59% of samples over the 1e-4·v velocity bound.
- **Distance travelled:** Horizons 12.4179 billion km, ours 12.4226 billion km; drift at the end 4,695,710 km (3.8e-04), largest 7,400,317 km.
- **Implied speed changes:** 161 plain waypoints sum to 254.9 m/s (median 0.96 m/s); the 2 ends of patched post-flyby legs to 23,521 m/s; the 5 waypoints next to a leg pinned to Venus to 3,021 m/s; the 7 flybys to 21,621 m/s. Horizons' own track shows 12 impulsive non-gravitational steps (candidate manoeuvres) summing to 7.55 m/s.
- **Waypoint cost** (dry run from scratch, Venus SOI passes excluded; today 175 waypoints in 176 lambert legs): 1e-5·r: 148 (114 tracked + 34 predicted); 60 s: 136 (101 tracked + 35 predicted); 1e-4·v: 1390 (1292 tracked + 98 predicted); all three: 1247 (1203 tracked + 44 predicted).

<!-- notes -->
### Analysis (H1, 2026-12-11)

**Where we're off and why.** The errors fall into four groups:

1. **Venus-to-Venus legs 2, 4 and 6 (2018-10 to 2021-02): 4 to 11 million km.**
   - Each leg is one patched-conic propagation from the engine's flyby model, spanning 2 to 3 orbits with no waypoints.
   - The flyby model's v∞ is up to 0.5 km/s off. Our GA time is midnight, while the true closest approach is 3 to 20 h later. Our analytic Venus is 1,500 to 12,000 km from DE441.
   - The error grows over each orbit and peaks at the perihelia (the worst is 2020-06-07, 10.8 million km, +27 h). Legs 2 and 4 also miss their arrival at Venus by 0.8 and 3.4 million km. The next leg starts at our Venus anyway, so the drawn path jumps there.
   - This is the physics being clearly wrong. These legs need Horizons waypoints like the later ones.
2. **Other legs that touch Venus (8, 15, 17, 43, 45, 63, 65): 0.8 to 3.4 million km, 8 to 32 h of timing error.**
   - Each one is pinned to our analytic Venus at midnight on the flyby date.
   - The pin is wrong by about v × (CA hour) in time, plus the planet-position error.
   - Leg 17 (patched, after the 2021-10-16 flyby) misses its 2021-11-20 waypoint by 3.4 million km and ends with a 17 km/s seam.
3. **Waypoint-to-waypoint legs in the tracked span (96 legs): already good.**
   - Median of per-leg maximum error: 36 km. Median timing: 0.3 s.
   - Only 8 of the 96 exceed 1e-5·r (about 1,100 to 1,450 km on legs of 58 to 82 days).
   - Two outliers have a cause outside our physics. Leg 82 (73,000 km) spans Horizons' own kernel seam on 2025-06-25 06:00, a 88 m/s and 78,000 km jump between the RO8 and od242 kernels. Leg 66 (11,000 km) is the departure from Venus.
4. **The predicted tail (2027-04 on): 0.1 to 1 million km, timing drifting from −4 min (2027-05) to −91 min (2029-10).**
   - The stored waypoints were fetched by extend_path.py on 2026-11-28. Horizons was revised on 2026-12-08.
   - The planning trajectory has since shifted by about 4.4 minutes per 88-day orbit.
   - This is not a physics error. Any waypoint in a prediction goes stale at the next revision.

**Horizons defect (today's revision):**
- Kernel od270 returns one frozen state from 2026-11-16 06:00 to 11-22 12:00, then all-zero vectors until 2027-04-05.
- The kernel table also lists od268 as ending on 2027-Nov-16, which looks like a typo for 2026.
- The tool drops those rows. Rerun with `--refresh` after the next revision.
- Separately, `refresh_check.py`'s regex (`[Dd]ata fit through`) does not match Parker's wording, "Fit to post-launch tracking data through 2026-Nov-15". The baseline has probably never recorded Parker's fit date.

**Time scale:**
- Every stored waypoint in the tracked span sits exactly on Horizons' TDB state for its clock reading (median 0 km). The waypoints were fetched in TDB and labelled as UTC.
- On a true UTC basis the model is therefore about 69 s late everywhere. That alone fails the 60 s timing bound on 92% of samples.
- At 190 km/s at perihelion, 69 s is about 13,000 km.

**Burns:**
- Horizons' own track shows impulsive steps that match published TCMs:
  - 2019-12-08 (0.34 m/s; NASA: TCM on Dec. 8 ahead of the 2nd Venus flyby);
  - 2021-05-15 (0.89 m/s; NASA: the May 15, 2021 manoeuvre corrected errors from the February flyby);
  - the step flagged "near planet" on 2018-08-19/21 (8.7 m/s), which is TCM-1 (NASA: 2018-08-20 06:07 EDT).
- The other impulsive steps are uncited candidates for H4: 2018-08-31, 2018-12-09, 2020-01-10, 2020-06-22, 2020-07-19, 2022-03-12, 2023-06-07, 2023-10-13 and 2024-08-26.
- The 2023-08-03 burn NASA reports ahead of the 6th flyby was not detected. It is probably under the 0.098 m/s threshold.
- Each close perihelion shows about 1.7 to 2.1 m/s of continuous non-two-body push over about 3 days, mostly sunlight pressure. A 1e-5·r bound (about 69 km at 9.9 R☉) is sensitive to this.
- Sources:
  - [NASA blog, TCM-1](https://blogs.nasa.gov/parkersolarprobe/page/6/?ilink=1)
  - [NASA blog, Dec 2019 TCM](https://blogs.nasa.gov/parkersolarprobe/page/4)
  - [NASA blog, May 2021](https://blogs.nasa.gov/parkersolarprobe/2021/05)
  - [NASA, Aug 2023](https://science.nasa.gov/blogs/parker-solar-probe/2023/08/10/course-correction-keeps-parker-solar-probe-on-track-for-venus-flyby)
  - [Ryne et al., flight path control for PSP (NTRS 20210006380)](https://ntrs.nasa.gov/citations/20210006380), which plans 42 TCMs. Not yet read in full.

**Waypoint cost:**
- Position (1e-5·r) and timing (60 s) are cheap. A fit from scratch needs about 130 to 150 waypoints against 175 today. About 105 of those are only the ≤150° sweep seeds the zero-revolution solver needs.
- Velocity (1e-4·v, taken as the |Δv| vector) is the expensive bound: about 1,400 waypoints. About 1,090 of them are hourly points inside the 0.05 AU Venus approaches, where the planet bends the path.
- If the whole 0.05 AU zone around each flyby goes to one planet-centred leg, velocity costs 488 and all three bounds together cost 350. About 170 of those are still at the Earth departure and the 2026-02-02 distant Venus pass.
- At 1e-3·v the velocity bound costs 256.
- Inside the SOI, a heliocentric arc between hourly samples is still 5,000 to 8,500 km off. Flybys need planet-centred legs or sub-hourly points.
- The greedy is heuristic: the "all three" count can come in below the velocity-only count.
<!-- /notes -->

## Inputs

- Flight file `data/flights/psp.json`: 183 legs, 176 lambert.
- Model: the engine (`engine/`) headless in Chromium; position from `computeMultiLegPosition`. Velocity: analytic computeFlightVelocity on the leg's own elements; max relative difference from a +-60 s central difference of computeMultiLegPosition = 1.6e-07. Position from the leg elements vs the rendered call: max 0.0e+00 km.
- Time: engine t = JD(TDB) − 2451545.0, the convention the waypoints were built on (see the tool's docstring); UTC-basis numbers shift the truth by 69.184 s along its velocity.
- Close passes sampled hourly: Venus 2018-09-29–2018-10-07, Venus 2019-12-22–2019-12-30, Venus 2020-07-07–2020-07-15, Venus 2021-02-17–2021-02-24, Venus 2021-10-12–2021-10-20, Venus 2023-08-17–2023-08-25, Venus 2024-11-03–2024-11-10, Venus 2026-01-30–2026-02-06, Earth 2018-08-12–2018-08-19.

Horizons trajectory segments (the accuracy floor: `nom ... RO` = reconstructed, `pred ... od` = orbit-determination solutions, a later `nom` = reference planning trajectory):

| kernel | start (TDB) | stop (TDB) |
|---|---|---|
| spp_nom_20180812_20251001_v041_RO8 | 2018-Aug-12 08:17 | 2025-Jun-25 06:00 |
| spp_pred_20250625_20251030_od242_V0.2 | 2025-Jun-25 06:00 | 2025-Oct-08 12:00 |
| spp_pred_20251008_20251231_od247_V0.1 | 2025-Oct-08 12:00 | 2025-Nov-24 18:00 |
| spp_pred_20251124_20260526_od254_V0.1 | 2025-Nov-24 18:00 | 2026-Jan-15 00:00 |
| spp_pred_20260115_20260409_od257_V0.1 | 2026-Jan-15 00:00 | 2026-Jan-28 16:44 |
| spp_pred_20260128_20260617_od258_V0.1 | 2026-Jan-28 16:44 | 2026-May-26 00:00 |
| spp_pred_20260526_20261013_od263_V0.1 | 2026-May-26 00:00 | 2026-Sep-02 00:00 |
| spp_pred_20260902_20270120_od267_V0.1 | 2026-Sep-02 00:00 | 2026-Sep-30 00:00 |
| spp_pred_20260930_20270217_od268_v001 | 2026-Sep-30 00:00 | 2027-Nov-16 00:00 |
| spp_pred_20261116_20270405_od270_v001 | 2026-Nov-16 00:00 | 2027-Apr-05 00:00 |
| spp_nom_20260924_20330101_v45_PostV7 | 2027-Apr-05 00:00 | 2033-Jan-01 00:00 |

## Worst legs (max position error)

| leg | depart | arrive | from→to | patched | max km | max/r | radial | along | cross | timing | speed m/s | worst at |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 2019-12-26 | 2020-07-11 | Venus→Venus | yes | 10,789,642 | 5.6e-01 | -1,973,754 | 10,608,511 | -2,899,914 | +1656.4 min | +9931.8 | 2020-06-07 00:00 |
| 6 | 2020-07-11 | 2021-02-20 | Venus→Venus | yes | 8,665,558 | 5.4e-01 | 964,147 | 8,007,403 | 7,867,892 | +1842.4 min | -12075.2 | 2020-09-08 18:00 |
| 2 | 2018-10-03 | 2019-12-26 | Venus→Venus | yes | 4,132,308 | 1.7e-01 | -753,406 | 4,109,073 | -288,190 | +782.9 min | +2776.9 | 2019-09-02 06:00 |
| 17 | 2021-10-16 | 2021-11-20 | Venus→waypoint | yes | 3,380,296 | 2.2e-01 | -790,249 | 3,364,329 | -7,292 | +453.4 min | +10471.6 | 2021-11-20 00:00 |
| 8 | 2021-02-20 | 2021-04-26T18:00 | Venus→waypoint | yes | 1,679,374 | 1.5e-02 | 1,644,532 | -1,623,686 | 712 | -1920.4 min | -3278.6 | 2021-02-27 18:00 |
| 65 | 2024-11-06 | 2024-11-06T18:00 | Venus→waypoint | yes | 1,583,792 | 1.5e-02 | 1,244,792 | -1,045,886 | 2,816 | -1166.1 min | +1901.2 | 2024-11-06 18:00 |
| 63 | 2024-10-01T18:00 | 2024-11-06 | waypoint→Venus |  | 1,564,635 | 1.4e-02 | 1,195,116 | -1,049,312 | -290 | -1168.3 min | -46.2 | 2024-11-06 00:00 |
| 179 | 2029-10-27T12:00 | 2029-10-28T06:00 | waypoint→waypoint |  | 1,036,460 | 1.5e-01 | -41,737 | -1,035,619 | -17 | -91.3 min | -3526.0 | 2029-10-28 00:00 |
| 43 | 2023-06-24T06:00 | 2023-08-21 | waypoint→Venus |  | 1,005,906 | 9.2e-03 | -833,488 | -976,983 | 188 | -1223.9 min | -108.5 | 2023-08-17 00:00 |
| 45 | 2023-08-21 | 2023-09-27 | Venus→waypoint |  | 1,000,554 | 9.2e-03 | -828,016 | -698,206 | -357 | -798.1 min | -2052.0 | 2023-08-21 01:00 |
| 180 | 2029-10-28T06:00 | 2029-10-29T06:00 | waypoint→waypoint |  | 910,720 | 1.0e-01 | -22,866 | -910,433 | 48 | -91.6 min | +4240.6 | 2029-10-28 12:00 |
| 178 | 2029-10-24T06:00 | 2029-10-27T12:00 | waypoint→waypoint |  | 904,990 | 1.0e-01 | -22,631 | -904,707 | -74 | -90.2 min | -4226.1 | 2029-10-27 12:00 |
| 173 | 2029-07-30T06:00 | 2029-07-31T12:00 | waypoint→waypoint |  | 849,976 | 1.2e-01 | -27,662 | -849,526 | -45 | -74.5 min | -3371.1 | 2029-07-31 12:00 |
| 174 | 2029-07-31T12:00 | 2029-08-01 | waypoint→waypoint |  | 843,301 | 1.2e-01 | -26,481 | -842,885 | 18 | -75.5 min | +3457.6 | 2029-07-31 18:00 |
| 15 | 2021-08-13 | 2021-10-16 | waypoint→Venus |  | 804,850 | 7.3e-03 | -738,051 | -769,848 | -130 | -911.1 min | +113.6 | 2021-10-11 12:00 |

## Stored waypoints that no longer sit on Horizons

fixedPos against today's Horizons state at the same clock reading (TDB). A move here means Horizons was refit or re-planned after the point was fetched; timing = the move along the path / speed.

| date | leg | moved km | timing | predicted |
|---|---|---|---|---|
| 2027-05-11 12:00 | 124 | 8,760 | -4.4 min | yes |
| 2027-05-26 12:00 | 125 | 31,528 | -4.3 min | yes |
| 2027-05-27 18:00 | 126 | 48,498 | -4.3 min | yes |
| 2027-05-28 06:00 | 127 | 45,207 | -4.3 min | yes |
| 2027-05-29 12:00 | 128 | 29,389 | -4.3 min | yes |
| 2027-06-19 00:00 | 129 | 6,200 | -4.0 min | yes |
| 2027-08-20 06:00 | 130 | 32,752 | -7.2 min | yes |
| 2027-08-23 18:00 | 131 | 70,199 | -7.1 min | yes |
| 2027-08-24 12:00 | 132 | 79,552 | -7.1 min | yes |
| 2027-08-25 12:00 | 133 | 55,174 | -7.1 min | yes |
| 2027-09-05 00:00 | 134 | 17,871 | -7.0 min | yes |
| 2027-11-14 06:00 | 135 | 40,252 | -11.2 min | yes |
| 2027-11-20 00:00 | 136 | 102,187 | -11.1 min | yes |
| 2027-11-20 18:00 | 137 | 127,184 | -11.1 min | yes |
| 2027-11-21 12:00 | 138 | 99,431 | -11.1 min | yes |
| 2027-11-25 12:00 | 139 | 46,608 | -11.1 min | yes |
| 2028-01-30 12:00 | 140 | 30,887 | -16.4 min | yes |
| 2028-02-15 18:00 | 141 | 118,847 | -16.2 min | yes |
| 2028-02-17 00:00 | 142 | 183,138 | -16.2 min | yes |
| 2028-02-17 12:00 | 143 | 170,969 | -16.2 min | yes |
| 2028-02-18 18:00 | 144 | 111,312 | -16.2 min | yes |
| 2028-03-10 00:00 | 145 | 24,286 | -15.7 min | yes |
| 2028-05-11 12:00 | 146 | 102,554 | -22.4 min | yes |
| 2028-05-15 00:00 | 147 | 220,202 | -22.3 min | yes |
| 2028-05-15 18:00 | 148 | 249,618 | -22.4 min | yes |
| 2028-05-16 18:00 | 149 | 173,270 | -22.4 min | yes |
| 2028-05-27 00:00 | 150 | 57,304 | -22.2 min | yes |
| 2028-08-05 06:00 | 151 | 105,897 | -29.9 min | yes |
| 2028-08-11 06:00 | 152 | 274,991 | -29.8 min | yes |
| 2028-08-12 00:00 | 153 | 341,942 | -29.9 min | yes |
| 2028-08-12 18:00 | 154 | 267,178 | -30.0 min | yes |
| 2028-08-16 18:00 | 155 | 125,496 | -29.8 min | yes |
| 2028-10-21 18:00 | 156 | 73,453 | -39.0 min | yes |
| 2028-11-07 00:00 | 157 | 284,821 | -38.6 min | yes |
| 2028-11-08 06:00 | 158 | 438,775 | -38.6 min | yes |
| 2028-11-08 18:00 | 159 | 407,814 | -38.9 min | yes |
| 2028-11-10 00:00 | 160 | 265,975 | -38.8 min | yes |
| 2028-11-30 12:00 | 161 | 58,006 | -38.0 min | yes |
| 2029-01-31 18:00 | 162 | 224,835 | -49.0 min | yes |
| 2029-02-04 06:00 | 163 | 485,267 | -48.7 min | yes |
| 2029-02-05 00:00 | 164 | 544,442 | -49.3 min | yes |
| 2029-02-06 00:00 | 165 | 377,785 | -49.3 min | yes |
| 2029-02-16 12:00 | 166 | 123,943 | -48.8 min | yes |
| 2029-04-27 18:00 | 167 | 220,773 | -61.0 min | yes |
| 2029-05-03 12:00 | 168 | 565,805 | -60.5 min | yes |
| 2029-05-04 06:00 | 169 | 696,928 | -61.1 min | yes |
| 2029-05-05 00:00 | 170 | 541,285 | -61.5 min | yes |
| 2029-05-09 00:00 | 171 | 255,862 | -61.0 min | yes |
| 2029-07-14 00:00 | 172 | 141,657 | -75.1 min | yes |
| 2029-07-30 06:00 | 173 | 553,463 | -74.3 min | yes |
| 2029-07-31 12:00 | 174 | 849,976 | -74.5 min | yes |
| 2029-08-01 00:00 | 175 | 780,602 | -75.5 min | yes |
| 2029-08-02 06:00 | 176 | 510,770 | -75.2 min | yes |
| 2029-08-23 00:00 | 177 | 111,077 | -73.7 min | yes |
| 2029-10-24 06:00 | 178 | 429,066 | -90.2 min | yes |
| 2029-10-27 12:00 | 179 | 904,990 | -89.4 min | yes |
| 2029-10-28 06:00 | 180 | 997,279 | -91.3 min | yes |
| 2029-10-29 06:00 | 181 | 691,922 | -91.4 min | yes |
| 2029-11-09 00:00 | 182 | 225,622 | -90.2 min | yes |

## Flybys

True closest approach from Horizons (hourly); v∞ from the craft-minus-planet velocity at the edges of the 0.05 AU window. Ours: the legs either side of the gravity_assist against the engine's own analytic planet.

| body | true CA (TDB) | CA dist km | true v∞ in/out km/s | our GA time | our v∞ in/out km/s | our arrival miss km | out-leg patched | our planet vs DE441 km |
|---|---|---|---|---|---|---|---|---|
| Venus | 2018-10-03 09:00 | 22,045 | 23.078 / 23.104 | 2018-10-03 00:00 | 23.073 / 23.073 | 0 | yes | 1,529 |
| Venus | 2019-12-26 18:00 | 24,227 | 23.054 / 23.064 | 2019-12-26 00:00 | 23.101 / 23.101 | 796,233 | yes | 5,273 |
| Venus | 2020-07-11 03:00 | 35,770 | 23.086 / 22.972 | 2020-07-11 00:00 | 22.576 / 22.576 | 3,421,574 | yes | 3,393 |
| Venus | 2021-02-20 19:59 | 12,953 | 23.013 / 22.925 | 2021-02-20 00:00 | 22.655 / 22.992 | 1,343,291 | yes | 10,961 |
| Venus | 2021-10-16 10:00 | 40,592 | 22.913 / 22.906 | 2021-10-16 00:00 | 22.953 / 22.953 | 0 | yes | 12,385 |
| Venus | 2023-08-21 12:00 | 11,583 | 22.873 / 22.866 | 2023-08-21 00:00 | 22.938 / 22.770 | 0 |  | 1,874 |
| Venus | 2024-11-06 19:00 | 22,542 | 22.888 / 22.835 | 2024-11-06 00:00 | 23.311 / 23.311 | 0 | yes | 11,566 |
| Venus | 2026-02-02 18:00 | 1,514,980 | 23.317 / 23.412 |  |  |  |  |  |
| Earth (path start: departure) | 2018-08-12 12:00 | 180,122 | 12.516 / 12.237 |  |  |  |  |  |

## Implied speed change at waypoints (largest 20)

The velocity jump between the incoming and outgoing legs at each shared point. With exact Horizons points and pure two-body motion between them it would be zero, so it measures what the arcs leave out (planet pulls, burns, a flyby). `seam` is the position gap between the two legs at that time.

| date | kind | legs | Δv m/s | along m/s | seam km | r AU | Horizons burn ±3 d |
|---|---|---|---|---|---|---|---|
| 2021-11-20 00:00 | post-flyby | 17→18 | 17,039.55 | -11,145.16 | 3,380,296 | 0.088 |  |
| 2024-11-06 18:00 | post-flyby | 65→66 | 6,481.15 | -4,778.61 | 1,583,792 | 0.732 |  |
| 2021-02-20 00:00 | flyby | 6→8 | 3,952.76 | -3,385.63 | 1,343,291 | 0.721 |  |
| 2020-07-11 00:00 | flyby | 4→6 | 3,825.89 | -3,059.93 | 3,421,574 | 0.740 |  |
| 2018-10-03 00:00 | flyby | 0→2 | 3,109.43 | -2,553.10 | 0 | 0.727 |  |
| 2023-08-21 00:00 | flyby | 43→45 | 2,932.61 | -2,257.26 | 0 | 0.728 |  |
| 2019-12-26 00:00 | flyby | 2→4 | 2,916.46 | -2,749.64 | 796,233 | 0.731 |  |
| 2021-10-16 00:00 | flyby | 15→17 | 2,698.30 | -2,445.52 | 0 | 0.728 |  |
| 2024-11-06 00:00 | flyby | 63→65 | 2,186.04 | +1,752.27 | 0 | 0.728 |  |
| 2021-04-26 18:00 | planet-anchored | 8→9 | 809.75 | -53.17 | 0 | 0.153 |  |
| 2024-10-01 18:00 | planet-anchored | 62→63 | 775.19 | +43.28 | 0 | 0.109 |  |
| 2023-06-24 06:00 | planet-anchored | 42→43 | 534.90 | -27.38 | 0 | 0.134 |  |
| 2023-09-27 00:00 | planet-anchored | 45→46 | 534.47 | +20.06 | 0 | 0.083 |  |
| 2021-08-13 00:00 | planet-anchored | 14→15 | 366.84 | -26.39 | 0 | 0.175 |  |
| 2025-07-11 12:00 | waypoint | 82→83 | 42.64 | +37.31 | 0 | 0.605 |  |
| 2024-11-11 18:00 | waypoint | 66→67 | 28.49 | +13.36 | 0 | 0.731 |  |
| 2025-06-21 00:00 | waypoint | 81→82 | 21.80 | -7.32 | 0 | 0.115 |  |
| 2026-02-02 18:00 | waypoint | 95→96 | 15.80 | -10.68 | 0 | 0.718 |  |
| 2026-02-07 18:00 | waypoint | 96→97 | 3.50 | +0.44 | 0 | 0.694 |  |
| 2026-01-28 18:00 | waypoint | 94→95 | 3.05 | -3.05 | 0 | 0.730 |  |

## Manoeuvres seen in Horizons' own track

Velocity left over after two-body propagation between consecutive Horizons states (outside the close-pass windows). The median step residual is 4.89 mm/s (planets, relativity, the Sun's barycentric wobble, sunlight pressure); steps over 0.098 m/s are listed. `seam`: at a join between Horizons kernels; `near planet`: within 0.1 AU of Venus or Earth; `continuous`: spread over more than a day (sunlight pressure and relativity near perihelion), not a burn; `impulsive`: a candidate manoeuvre.

| from | to | kind | Δv m/s | along-velocity m/s | max position step km | min r AU |
|---|---|---|---|---|---|---|
| 2018-08-19 18:00 | 2018-08-21 00:00 | near planet | 8.678 | -8.162 | 63 | 1.005 |
| 2018-08-31 12:00 | 2018-08-31 18:00 | impulsive | 0.757 | +0.721 | 4 | 0.974 |
| 2018-10-07 12:00 | 2018-10-07 18:00 | near planet | 0.103 | -0.023 | 1 | 0.675 |
| 2018-12-09 18:00 | 2018-12-10 00:00 | impulsive | 1.100 | +0.375 | 14 | 0.725 |
| 2019-12-08 18:00 | 2019-12-09 06:00 | impulsive | 0.339 | +0.040 | 3 | 0.871 |
| 2020-01-10 18:00 | 2020-01-11 00:00 | impulsive | 0.910 | +0.807 | 11 | 0.524 |
| 2020-06-22 18:00 | 2020-06-23 00:00 | impulsive | 0.156 | +0.087 | 3 | 0.470 |
| 2020-07-06 18:00 | 2020-07-07 00:00 | near planet | 0.102 | +0.012 | 1 | 0.681 |
| 2020-07-19 12:00 | 2020-07-19 18:00 | impulsive | 1.496 | -1.405 | 32 | 0.783 |
| 2020-09-26 00:00 | 2020-09-28 18:00 | continuous | 1.153 | +0.571 | 2 | 0.095 |
| 2021-01-16 12:00 | 2021-01-19 00:00 | continuous | 1.072 | +0.504 | 1 | 0.095 |
| 2021-02-15 18:00 | 2021-02-16 00:00 | near planet | 0.339 | +0.066 | 7 | 0.680 |
| 2021-02-16 12:00 | 2021-02-16 18:00 | near planet | 0.103 | -0.002 | 1 | 0.688 |
| 2021-04-27 18:00 | 2021-05-01 00:00 | continuous | 1.531 | +1.042 | 2 | 0.075 |
| 2021-05-15 18:00 | 2021-05-16 00:00 | impulsive | 0.894 | +0.302 | 19 | 0.512 |
| 2021-08-08 06:00 | 2021-08-11 12:00 | continuous | 1.539 | +1.068 | 2 | 0.074 |
| 2021-09-29 18:00 | 2021-09-30 00:00 | impulsive | 0.102 | -0.038 | 1 | 0.783 |
| 2021-10-20 12:00 | 2021-10-20 18:00 | near planet | 0.102 | +0.033 | 1 | 0.700 |
| 2021-11-19 18:00 | 2021-11-23 00:00 | continuous | 1.721 | +1.306 | 4 | 0.062 |
| 2022-02-24 00:00 | 2022-02-27 06:00 | continuous | 1.723 | +1.301 | 4 | 0.062 |
| 2022-03-12 18:00 | 2022-03-13 00:00 | impulsive | 0.775 | +0.742 | 17 | 0.494 |
| 2022-05-31 06:00 | 2022-06-03 12:00 | continuous | 1.722 | +1.290 | 4 | 0.062 |
| 2022-09-04 12:00 | 2022-09-08 00:00 | continuous | 1.712 | +1.331 | 4 | 0.062 |
| 2022-12-10 00:00 | 2022-12-13 06:00 | continuous | 1.705 | +1.309 | 3 | 0.062 |
| 2023-03-16 06:00 | 2023-03-19 12:00 | continuous | 1.727 | +1.325 | 4 | 0.062 |
| 2023-06-07 18:00 | 2023-06-08 00:00 | impulsive | 0.244 | +0.244 | 5 | 0.476 |
| 2023-06-20 12:00 | 2023-06-23 18:00 | continuous | 1.718 | +1.283 | 3 | 0.062 |
| 2023-09-26 06:00 | 2023-09-29 18:00 | continuous | 1.874 | +1.554 | 5 | 0.053 |
| 2023-10-13 18:00 | 2023-10-14 00:00 | impulsive | 0.409 | -0.221 | 5 | 0.510 |
| 2023-12-27 12:00 | 2023-12-30 18:00 | continuous | 1.835 | +1.510 | 5 | 0.053 |
| 2024-03-28 12:00 | 2024-03-31 18:00 | continuous | 1.836 | +1.495 | 5 | 0.054 |
| 2024-06-28 12:00 | 2024-07-01 18:00 | continuous | 1.875 | +1.514 | 5 | 0.054 |
| 2024-08-26 18:00 | 2024-08-27 00:00 | impulsive | 0.367 | +0.294 | 8 | 0.712 |
| 2024-09-28 12:00 | 2024-10-02 00:00 | continuous | 1.873 | +1.558 | 5 | 0.053 |
| 2024-11-02 12:00 | 2024-11-02 18:00 | near planet | 0.105 | -0.053 | 1 | 0.707 |
| 2024-12-22 18:00 | 2024-12-26 06:00 | continuous | 1.924 | +1.672 | 7 | 0.046 |
| 2025-03-21 06:00 | 2025-03-24 12:00 | continuous | 1.917 | +1.629 | 6 | 0.046 |
| 2025-06-17 18:00 | 2025-06-21 00:00 | continuous | 1.917 | +1.638 | 7 | 0.047 |
| 2025-06-25 06:00 | 2025-06-25 12:00 | seam | 88.151 | +78.866 | 78,148 | 0.282 |
| 2025-09-14 06:00 | 2025-09-17 12:00 | continuous | 1.918 | +1.643 | 7 | 0.046 |
| 2025-12-11 18:00 | 2025-12-15 00:00 | continuous | 1.924 | +1.656 | 7 | 0.046 |
| 2026-02-06 18:00 | 2026-02-07 00:00 | near planet | 0.098 | +0.037 | 1 | 0.699 |
| 2026-03-10 06:00 | 2026-03-13 06:00 | continuous | 1.840 | +1.543 | 6 | 0.046 |
| 2026-05-26 00:00 | 2026-05-26 06:00 | seam | 0.907 | +0.823 | 1,446 | 0.460 |
| 2026-06-06 12:00 | 2026-06-09 18:00 | continuous | 1.935 | +1.644 | 6 | 0.046 |
| 2026-09-02 00:00 | 2026-09-02 06:00 | seam | 4.218 | +3.303 | 1,590 | 0.150 |
| 2026-09-03 00:00 | 2026-09-06 06:00 | continuous | 1.937 | +1.658 | 7 | 0.047 |
| 2027-05-26 06:00 | 2027-05-29 12:00 | continuous | 1.926 | +1.613 | 7 | 0.047 |
| 2027-08-22 18:00 | 2027-08-25 18:00 | continuous | 1.972 | +1.615 | 7 | 0.046 |
| 2027-11-19 00:00 | 2027-11-22 06:00 | continuous | 1.958 | +1.631 | 6 | 0.046 |
| 2028-02-15 12:00 | 2028-02-18 18:00 | continuous | 1.972 | +1.656 | 7 | 0.047 |
| 2028-05-14 00:00 | 2028-05-17 00:00 | continuous | 2.015 | +1.654 | 7 | 0.046 |
| 2028-08-10 06:00 | 2028-08-13 12:00 | continuous | 2.003 | +1.669 | 7 | 0.046 |
| 2028-11-06 18:00 | 2028-11-10 00:00 | continuous | 2.020 | +1.695 | 7 | 0.047 |
| 2029-02-03 06:00 | 2029-02-06 06:00 | continuous | 2.068 | +1.695 | 7 | 0.046 |
| 2029-05-02 12:00 | 2029-05-05 18:00 | continuous | 2.058 | +1.713 | 7 | 0.046 |
| 2029-07-30 00:00 | 2029-08-02 06:00 | continuous | 2.079 | +1.741 | 7 | 0.046 |
| 2029-10-26 06:00 | 2029-10-29 12:00 | continuous | 2.104 | +1.733 | 7 | 0.046 |

## Perihelia (largest error within ±2 days)

| perihelion (TDB) | r (R☉) | speed km/s | max km | timing | leg | predicted |
|---|---|---|---|---|---|---|
| 2020-06-07 06:00 | 27.89 | 109.1 | 10,789,642 | +97507 s | 4 |  |
| 2020-01-29 12:00 | 27.89 | 109.1 | 8,076,284 | +73170 s | 4 |  |
| 2020-09-27 12:00 | 20.39 | 129.5 | 8,012,458 | +67163 s | 6 |  |
| 2021-01-17 18:00 | 20.35 | 129.6 | 7,354,658 | +62400 s | 6 |  |
| 2019-09-01 18:00 | 35.67 | 95.3 | 4,132,308 | +43250 s | 2 |  |
| 2019-04-05 00:00 | 35.68 | 95.3 | 4,054,341 | +42464 s | 2 |  |
| 2018-11-06 06:00 | 35.68 | 95.3 | 3,966,472 | +41575 s | 2 |  |
| 2021-11-21 06:00 | 13.35 | 162.5 | 3,380,296 | +27201 s | 17 |  |
| 2029-10-28 00:00 | 9.86 | 190.8 | 1,036,460 | -5428 s | 179 | yes |
| 2029-07-31 12:00 | 9.93 | 190.1 | 849,976 | -4469 s | 173 | yes |
| 2029-05-04 06:00 | 9.93 | 190.1 | 696,928 | -3665 s | 168 | yes |
| 2029-02-04 18:00 | 9.86 | 190.9 | 561,340 | -2940 s | 163 | yes |
| 2028-11-08 06:00 | 10.02 | 189.2 | 438,775 | -2318 s | 157 | yes |
| 2028-08-12 00:00 | 9.88 | 190.6 | 341,942 | -1794 s | 152 | yes |
| 2028-05-15 12:00 | 9.88 | 190.6 | 256,088 | -1343 s | 147 | yes |
| 2028-02-17 06:00 | 10.05 | 188.9 | 183,633 | -972 s | 142 | yes |
| 2027-11-20 18:00 | 9.87 | 190.7 | 127,184 | -667 s | 136 | yes |
| 2027-08-24 06:00 | 9.88 | 190.6 | 81,623 | -428 s | 131 | yes |
| 2027-05-28 00:00 | 10.04 | 189.0 | 48,588 | -257 s | 126 | yes |
| 2023-09-28 00:00 | 11.44 | 176.4 | 47,084 | -80 s | 45 |  |
| 2024-09-30 06:00 | 11.44 | 176.4 | 33,578 | -14 s | 63 |  |
| 2025-06-19 12:00 | 10.05 | 188.9 | 928 | -4 s | 82 |  |
| 2026-09-04 12:00 | 10.00 | 189.4 | 52 | -0 s | 108 |  |
| 2023-12-29 00:00 | 11.45 | 176.3 | 50 | -0 s | 49 |  |
| 2024-06-30 06:00 | 11.52 | 175.8 | 45 | +0 s | 59 |  |
| 2022-06-02 00:00 | 13.30 | 162.9 | 45 | -0 s | 25 |  |
| 2024-03-30 00:00 | 11.53 | 175.7 | 44 | +0 s | 55 |  |
| 2022-09-06 06:00 | 13.28 | 163.0 | 42 | -0 s | 29 |  |
| 2022-12-11 12:00 | 13.30 | 162.9 | 40 | +0 s | 35 |  |
| 2026-06-08 06:00 | 9.92 | 190.2 | 36 | -0 s | 103 |  |
| 2025-12-13 06:00 | 9.89 | 190.5 | 36 | -0 s | 89 |  |
| 2025-03-23 00:00 | 9.92 | 190.2 | 35 | -0 s | 73 |  |
| 2022-02-25 18:00 | 13.35 | 162.6 | 34 | -0 s | 21 |  |
| 2025-09-15 18:00 | 9.98 | 189.5 | 29 | +0 s | 87 |  |
| 2024-12-24 12:00 | 9.87 | 190.7 | 28 | +0 s | 71 |  |
| 2023-03-17 18:00 | 13.36 | 162.5 | 27 | -0 s | 37 |  |
| 2021-08-09 18:00 | 15.99 | 147.6 | 27 | +0 s | 14 |  |
| 2026-03-11 18:00 | 9.85 | 190.9 | 27 | +0 s | 101 |  |
| 2021-04-29 06:00 | 16.04 | 147.4 | 23 | -0 s | 9 |  |
| 2023-06-22 06:00 | 13.34 | 162.6 | 22 | -0 s | 41 |  |

## Distance travelled (cumulative path length)

Speed integrated over the truth grid, ours and Horizons' alike; Horizons holes add nothing to either.

| through | Horizons km | ours km | drift km | drift rel |
|---|---|---|---|---|
| 2018-12-31 | 442,534,457 | 441,825,497 | -708,960 | -1.6e-03 |
| 2019-12-31 | 1,453,714,233 | 1,451,483,826 | -2,230,407 | -1.5e-03 |
| 2020-12-31 | 2,592,551,462 | 2,595,015,571 | +2,464,109 | +9.5e-04 |
| 2021-12-31 | 3,796,759,133 | 3,801,831,339 | +5,072,206 | +1.3e-03 |
| 2022-12-31 | 4,968,806,042 | 4,973,881,976 | +5,075,934 | +1.0e-03 |
| 2023-12-31 | 6,088,353,908 | 6,092,970,353 | +4,616,445 | +7.6e-04 |
| 2024-12-31 | 7,260,540,304 | 7,265,321,031 | +4,780,727 | +6.6e-04 |
| 2025-12-31 | 8,409,778,079 | 8,414,486,331 | +4,708,252 | +5.6e-04 |
| 2026-11-16 | 9,329,812,202 | 9,334,524,804 | +4,712,601 | +5.1e-04 |
| 2027-12-31 | 10,167,661,442 | 10,172,382,622 | +4,721,180 | +4.6e-04 |
| 2028-12-31 | 11,290,340,886 | 11,295,072,017 | +4,731,131 | +4.2e-04 |
| 2029-12-31 | 12,417,884,239 | 12,422,579,949 | +4,695,710 | +3.8e-04 |

## Waypoint cost of the §7.1 bounds (dry run)

Greedy refinement on Horizons' own points: each piece is a Lambert arc between two Horizons positions (what a fixedPos leg is), split at its worst sample until the bound holds everywhere. `scratch` starts from the path ends, the Venus SOI entry/exit points and splits every ≤150° around the Sun (105 points before any error split); `current+` starts from today's 175 waypoints and only adds. Samples inside a Venus SOI are not scored (a planet-centred leg's job); `flyby zone excluded` leaves the whole 0.05 AU approach and departure around each flyby to such a leg (7 flybys, 2 anchor points each). Floors: 1 km and 1 mm/s. `unmet`: pieces with no sample left to split at.

| bound | start | waypoints | tracked | predicted | within 0.05 AU of Venus/Earth | inside 0.25 AU of the Sun | unmet |
|---|---|---|---|---|---|---|---|
| position (default) | scratch | 148 | 114 | 34 | 16 | 69 | 0 |
| position (default) | current+ | 222 | 158 | 64 | 24 | 123 | 0 |
| timing (default) | scratch | 136 | 101 | 35 | 17 | 67 | 0 |
| timing (default) | current+ | 205 | 141 | 64 | 25 | 113 | 0 |
| velocity (default) | scratch | 1390 | 1292 | 98 | 1086 | 67 | 0 |
| velocity (default) | current+ | 1599 | 1538 | 61 | 973 | 117 | 0 |
| all three (default) | scratch | 1247 | 1203 | 44 | 1082 | 69 | 0 |
| all three (default) | current+ | 1159 | 1095 | 64 | 946 | 123 | 0 |
| position rel_pos=0.0001 | scratch | 110 | 82 | 28 | 16 | 67 | 0 |
| position rel_pos=1e-06 | scratch | 586 | 442 | 144 | 56 | 260 | 0 |
| timing timing_s=600 | scratch | 115 | 86 | 29 | 15 | 67 | 0 |
| timing timing_s=10 | scratch | 199 | 153 | 46 | 33 | 69 | 0 |
| velocity rel_speed=0.001 | scratch | 256 | 201 | 55 | 35 | 67 | 0 |
| velocity rel_speed=1e-05 | scratch | 6901 | 5510 | 1391 | 1468 | 69 | 0 |
| position (default) | scratch, flyby zone excluded | 132 | 98 | 34 | 1 | 65 | 0 |
| timing (default) | scratch, flyby zone excluded | 130 | 95 | 35 | 1 | 63 | 0 |
| velocity (default) | scratch, flyby zone excluded | 488 | 390 | 98 | 169 | 63 | 0 |
| all three (default) | scratch, flyby zone excluded | 350 | 306 | 44 | 169 | 65 | 0 |

Inside each Venus SOI, the worst error of a heliocentric Lambert arc spanning just two hourly samples: 2018-10-03 6,555 km, 2019-12-26 6,073 km, 2020-07-11 7,230 km, 2021-02-20 6,953 km, 2021-10-16 4,995 km, 2023-08-21 5,907 km, 2024-11-06 8,446 km, 2018-08-12 94 km.

## All legs

| leg | depart | arrive | n | max km | median km | max/r | timing | speed m/s | rel speed |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2018-08-12 | 2018-10-03 | 417 | 726,579 | 487,647 | 6.6e-03 | -22417 s | +165.73 | 5.6e-03 |
| 2 | 2018-10-03 | 2019-12-26 | 1946 | 4,132,308 | 774,774 | 1.7e-01 | +46974 s | +2776.89 | 7.5e-02 |
| 4 | 2019-12-26 | 2020-07-11 | 962 | 10,789,642 | 3,128,804 | 5.6e-01 | +99384 s | +9931.76 | 1.1e-01 |
| 6 | 2020-07-11 | 2021-02-20 | 1036 | 8,665,558 | 4,531,384 | 5.4e-01 | +110546 s | -12075.23 | 1.5e-01 |
| 8 | 2021-02-20 | 2021-04-26T18:00 | 358 | 1,679,374 | 1,615,524 | 1.5e-02 | -115221 s | -3278.59 | 1.5e-01 |
| 9 | 2021-04-26T18:00 | 2021-04-29T06:00 | 10 | 23 | 17 | 1.6e-06 | -0 s | +0.35 | 2.4e-06 |
| 10 | 2021-04-29T06:00 | 2021-05-01T06:00 | 8 | 19 | 15 | 1.5e-06 | +0 s | +0.21 | 1.4e-06 |
| 11 | 2021-05-01T06:00 | 2021-06-09T18:00 | 158 | 1,131 | 666 | 1.5e-05 | +12 s | +0.62 | 1.2e-05 |
| 12 | 2021-06-09T18:00 | 2021-08-07T12:00 | 235 | 466 | 364 | 4.8e-06 | -20 s | +0.59 | 9.3e-06 |
| 13 | 2021-08-07T12:00 | 2021-08-10 | 10 | 25 | 19 | 1.9e-06 | -0 s | +0.33 | 2.3e-06 |
| 14 | 2021-08-10 | 2021-08-13 | 12 | 27 | 20 | 1.7e-06 | +0 s | +0.30 | 2.1e-06 |
| 15 | 2021-08-13 | 2021-10-16 | 326 | 804,850 | 745,167 | 7.3e-03 | -54666 s | +113.56 | 6.0e-03 |
| 17 | 2021-10-16 | 2021-11-20 | 225 | 3,380,296 | 796,556 | 2.2e-01 | +27201 s | +10471.63 | 1.2e-01 |
| 18 | 2021-11-20 | 2021-11-21T12:00 | 6 | 16 | 12 | 1.6e-06 | -0 s | +0.30 | 1.8e-06 |
| 19 | 2021-11-21T12:00 | 2021-11-23T18:00 | 9 | 22 | 18 | 1.7e-06 | +0 s | +0.30 | 1.9e-06 |
| 20 | 2021-11-23T18:00 | 2022-01-31T18:00 | 276 | 523 | 402 | 4.7e-06 | +20 s | +0.53 | 1.6e-05 |
| 21 | 2022-01-31T18:00 | 2022-02-24T12:00 | 95 | 151 | 119 | 2.9e-06 | -3 s | +0.64 | 7.3e-06 |
| 22 | 2022-02-24T12:00 | 2022-02-26 | 6 | 17 | 13 | 1.7e-06 | -0 s | +0.24 | 1.5e-06 |
| 23 | 2022-02-26 | 2022-03-01T12:00 | 14 | 31 | 24 | 1.9e-06 | +0 s | +0.38 | 2.5e-06 |
| 24 | 2022-03-01T12:00 | 2022-05-21T18:00 | 325 | 1,142 | 918 | 1.2e-05 | +77 s | +0.83 | 2.0e-05 |
| 25 | 2022-05-21T18:00 | 2022-06-01T06:00 | 42 | 71 | 55 | 2.4e-06 | -1 s | +0.63 | 4.4e-06 |
| 26 | 2022-06-01T06:00 | 2022-06-02T12:00 | 5 | 14 | 9 | 1.5e-06 | -0 s | +0.11 | 7.3e-07 |
| 27 | 2022-06-02T12:00 | 2022-06-08 | 22 | 43 | 33 | 2.1e-06 | +0 s | +0.43 | 3.0e-06 |
| 28 | 2022-06-08 | 2022-08-30T18:00 | 335 | 611 | 458 | 5.5e-06 | -28 s | +0.51 | 8.2e-06 |
| 29 | 2022-08-30T18:00 | 2022-09-05T18:00 | 24 | 47 | 36 | 2.2e-06 | -0 s | +0.59 | 3.9e-06 |
| 30 | 2022-09-05T18:00 | 2022-09-07 | 5 | 14 | 9 | 1.5e-06 | +0 s | +0.11 | 7.0e-07 |
| 31 | 2022-09-07 | 2022-09-16T06:00 | 37 | 61 | 46 | 2.2e-06 | +1 s | +0.47 | 3.5e-06 |
| 32 | 2022-09-16T06:00 | 2022-12-07T12:00 | 329 | 1,200 | 896 | 1.1e-05 | +86 s | +0.43 | 1.3e-05 |
| 33 | 2022-12-07T12:00 | 2022-12-11T06:00 | 15 | 34 | 27 | 2.1e-06 | -0 s | +0.54 | 3.4e-06 |
| 34 | 2022-12-11T06:00 | 2022-12-12T12:00 | 5 | 13 | 9 | 1.4e-06 | +0 s | +0.15 | 8.9e-07 |
| 35 | 2022-12-12T12:00 | 2022-12-27T18:00 | 61 | 95 | 75 | 2.5e-06 | +1 s | +0.52 | 5.7e-06 |
| 36 | 2022-12-27T18:00 | 2023-03-15 | 309 | 1,174 | 912 | 1.0e-05 | +85 s | +0.57 | 1.6e-05 |
| 37 | 2023-03-15 | 2023-03-17T18:00 | 11 | 27 | 20 | 2.0e-06 | -0 s | +0.50 | 3.1e-06 |
| 38 | 2023-03-17T18:00 | 2023-03-19T06:00 | 6 | 16 | 12 | 1.6e-06 | +0 s | +0.21 | 1.3e-06 |
| 39 | 2023-03-19T06:00 | 2023-04-23T06:00 | 140 | 176 | 140 | 2.8e-06 | +5 s | +0.53 | 7.1e-06 |
| 40 | 2023-04-23T06:00 | 2023-06-20T06:00 | 232 | 489 | 370 | 5.1e-06 | +21 s | +0.54 | 2.1e-05 |
| 41 | 2023-06-20T06:00 | 2023-06-22T06:00 | 8 | 22 | 17 | 2.0e-06 | -0 s | +0.40 | 2.5e-06 |
| 42 | 2023-06-22T06:00 | 2023-06-24T06:00 | 8 | 20 | 15 | 1.6e-06 | +0 s | +0.28 | 1.7e-06 |
| 43 | 2023-06-24T06:00 | 2023-08-21 | 301 | 1,005,906 | 935,768 | 9.2e-03 | -73437 s | -108.46 | 6.5e-03 |
| 45 | 2023-08-21 | 2023-09-27 | 238 | 1,000,554 | 868,961 | 9.2e-03 | -47888 s | -2052.01 | 1.2e-01 |
| 46 | 2023-09-27 | 2023-09-28T06:00 | 5 | 16 | 11 | 1.9e-06 | -0 s | +0.29 | 1.7e-06 |
| 47 | 2023-09-28T06:00 | 2023-10-01 | 11 | 27 | 21 | 2.0e-06 | +0 s | +0.38 | 2.4e-06 |
| 48 | 2023-10-01 | 2023-12-19 | 316 | 806 | 626 | 9.5e-06 | -15 s | +0.34 | 5.9e-06 |
| 49 | 2023-12-19 | 2023-12-28T12:00 | 38 | 67 | 51 | 2.5e-06 | -1 s | +0.70 | 4.4e-06 |
| 50 | 2023-12-28T12:00 | 2023-12-29T12:00 | 4 | 13 | 9 | 1.6e-06 | -0 s | +0.11 | 6.4e-07 |
| 51 | 2023-12-29T12:00 | 2024-01-03T12:00 | 20 | 41 | 31 | 2.1e-06 | +0 s | +0.46 | 3.0e-06 |
| 52 | 2024-01-03T12:00 | 2024-03-25T06:00 | 327 | 348 | 282 | 3.2e-06 | +21 s | +0.37 | 5.3e-06 |
| 53 | 2024-03-25T06:00 | 2024-03-29T18:00 | 18 | 39 | 30 | 2.2e-06 | -0 s | +0.65 | 3.9e-06 |
| 54 | 2024-03-29T18:00 | 2024-03-30T18:00 | 4 | 12 | 9 | 1.5e-06 | +0 s | +0.13 | 7.3e-07 |
| 55 | 2024-03-30T18:00 | 2024-04-09T06:00 | 38 | 65 | 50 | 2.4e-06 | +1 s | +0.51 | 3.6e-06 |
| 56 | 2024-04-09T06:00 | 2024-06-27T06:00 | 316 | 249 | 216 | 2.6e-06 | +10 s | +0.46 | 5.2e-06 |
| 57 | 2024-06-27T06:00 | 2024-06-30 | 11 | 27 | 21 | 2.1e-06 | -0 s | +0.59 | 3.4e-06 |
| 58 | 2024-06-30 | 2024-07-01T06:00 | 5 | 15 | 11 | 1.8e-06 | +0 s | +0.22 | 1.2e-06 |
| 59 | 2024-07-01T06:00 | 2024-08-01T18:00 | 126 | 203 | 159 | 3.1e-06 | +4 s | +0.57 | 4.6e-06 |
| 60 | 2024-08-01T18:00 | 2024-09-28T18:00 | 232 | 779 | 507 | 7.3e-06 | +27 s | +0.69 | 2.8e-05 |
| 61 | 2024-09-28T18:00 | 2024-09-30T06:00 | 6 | 18 | 13 | 1.8e-06 | -0 s | +0.43 | 2.5e-06 |
| 62 | 2024-09-30T06:00 | 2024-10-01T18:00 | 6 | 17 | 13 | 1.7e-06 | +0 s | +0.27 | 1.6e-06 |
| 63 | 2024-10-01T18:00 | 2024-11-06 | 201 | 1,564,635 | 1,241,380 | 1.4e-02 | -70095 s | -46.15 | 1.7e-03 |
| 65 | 2024-11-06 | 2024-11-06T18:00 | 18 | 1,583,792 | 1,573,382 | 1.5e-02 | -69963 s | +1901.17 | 1.3e-01 |
| 66 | 2024-11-06T18:00 | 2024-11-11T18:00 | 100 | 11,252 | 6,971 | 1.0e-04 | -208 s | +534.48 | 4.5e-02 |
| 67 | 2024-11-11T18:00 | 2024-12-22T06:00 | 162 | 468 | 375 | 5.1e-06 | +20 s | +1.06 | 8.8e-05 |
| 68 | 2024-12-22T06:00 | 2024-12-24 | 7 | 15 | 11 | 1.1e-06 | -0 s | +0.46 | 2.8e-06 |
| 69 | 2024-12-24 | 2024-12-24T18:00 | 3 | 9 | 9 | 1.3e-06 | -0 s | +0.16 | 8.8e-07 |
| 70 | 2024-12-24T18:00 | 2024-12-25T18:00 | 4 | 10 | 7 | 9.2e-07 | +0 s | -0.18 | 1.4e-06 |
| 71 | 2024-12-25T18:00 | 2025-01-06T12:00 | 47 | 71 | 54 | 1.9e-06 | +1 s | +0.44 | 3.9e-06 |
| 72 | 2025-01-06T12:00 | 2025-03-17 | 278 | 513 | 395 | 4.7e-06 | -35 s | +0.41 | 6.8e-06 |
| 73 | 2025-03-17 | 2025-03-22T06:00 | 21 | 39 | 30 | 1.8e-06 | -0 s | +0.59 | 3.8e-06 |
| 74 | 2025-03-22T06:00 | 2025-03-23 | 3 | 8 | 8 | 1.2e-06 | -0 s | +0.27 | 1.4e-06 |
| 75 | 2025-03-23 | 2025-03-23T18:00 | 3 | 8 | 7 | 9.9e-07 | +0 s | -0.14 | 9.4e-07 |
| 76 | 2025-03-23T18:00 | 2025-03-28T06:00 | 18 | 32 | 24 | 1.5e-06 | +0 s | +0.37 | 2.7e-06 |
| 77 | 2025-03-28T06:00 | 2025-06-04 | 271 | 311 | 248 | 3.0e-06 | -17 s | +0.35 | 6.9e-06 |
| 78 | 2025-06-04 | 2025-06-18T06:00 | 57 | 79 | 61 | 2.1e-06 | -1 s | +0.58 | 4.4e-06 |
| 79 | 2025-06-18T06:00 | 2025-06-19T06:00 | 4 | 11 | 8 | 1.1e-06 | -0 s | +0.40 | 2.1e-06 |
| 80 | 2025-06-19T06:00 | 2025-06-19T18:00 | 2 | 5 | 3 | 7.4e-07 | +0 s | +0.05 | 2.7e-07 |
| 81 | 2025-06-19T18:00 | 2025-06-21 | 5 | 11 | 8 | 9.9e-07 | +0 s | +0.19 | 1.7e-06 |
| 82 | 2025-06-21 | 2025-07-11T12:00 | 82 | 73,179 | 21,817 | 1.7e-03 | +1175 s | -90.79 | 1.5e-03 |
| 83 | 2025-07-11T12:00 | 2025-09-12 | 250 | 798 | 592 | 7.7e-06 | -58 s | +0.52 | 1.2e-05 |
| 84 | 2025-09-12 | 2025-09-15T06:00 | 13 | 26 | 19 | 1.5e-06 | -0 s | +0.54 | 3.4e-06 |
| 85 | 2025-09-15T06:00 | 2025-09-16 | 3 | 9 | 8 | 1.2e-06 | -0 s | +0.23 | 1.2e-06 |
| 86 | 2025-09-16 | 2025-09-16T18:00 | 3 | 7 | 6 | 8.5e-07 | +0 s | -0.16 | 1.1e-06 |
| 87 | 2025-09-16T18:00 | 2025-09-22T06:00 | 22 | 38 | 29 | 1.6e-06 | +0 s | +0.39 | 3.0e-06 |
| 88 | 2025-09-22T06:00 | 2025-12-01 | 279 | 430 | 344 | 4.0e-06 | -24 s | +0.36 | 8.2e-06 |
| 89 | 2025-12-01 | 2025-12-12T06:00 | 45 | 68 | 53 | 2.0e-06 | -1 s | +0.58 | 4.3e-06 |
| 90 | 2025-12-12T06:00 | 2025-12-13T06:00 | 4 | 12 | 9 | 1.3e-06 | -0 s | +0.40 | 2.1e-06 |
| 91 | 2025-12-13T06:00 | 2025-12-13T18:00 | 2 | 5 | 3 | 6.9e-07 | +0 s | -0.06 | 3.7e-07 |
| 92 | 2025-12-13T18:00 | 2025-12-15T12:00 | 7 | 15 | 11 | 1.2e-06 | +0 s | +0.25 | 2.0e-06 |
| 93 | 2025-12-15T12:00 | 2026-01-20T12:00 | 144 | 254 | 189 | 3.3e-06 | -5 s | +0.43 | 2.3e-05 |
| 94 | 2026-01-20T12:00 | 2026-01-28T18:00 | 33 | 67 | 51 | 6.1e-07 | -6 s | +0.58 | 4.7e-05 |
| 95 | 2026-01-28T18:00 | 2026-02-02T18:00 | 95 | 485 | 401 | 4.5e-06 | -37 s | +9.39 | 6.9e-04 |
| 96 | 2026-02-02T18:00 | 2026-02-07T18:00 | 95 | 495 | 410 | 4.6e-06 | +4 s | +1.06 | 7.5e-05 |
| 97 | 2026-02-07T18:00 | 2026-03-10 | 121 | 330 | 257 | 4.1e-06 | -3 s | +0.55 | 1.7e-05 |
| 98 | 2026-03-10 | 2026-03-11T12:00 | 6 | 14 | 11 | 1.3e-06 | -0 s | +0.48 | 2.6e-06 |
| 99 | 2026-03-11T12:00 | 2026-03-12 | 2 | 5 | 3 | 7.4e-07 | +0 s | +0.05 | 2.5e-07 |
| 100 | 2026-03-12 | 2026-03-13 | 4 | 9 | 7 | 8.8e-07 | +0 s | -0.17 | 1.4e-06 |
| 101 | 2026-03-13 | 2026-03-24T12:00 | 46 | 68 | 52 | 1.8e-06 | +1 s | +0.42 | 4.1e-06 |
| 102 | 2026-03-24T12:00 | 2026-06-02 | 278 | 1,221 | 181 | 1.8e-05 | +31 s | +1.08 | 2.8e-05 |
| 103 | 2026-06-02 | 2026-06-07T12:00 | 22 | 41 | 31 | 1.8e-06 | -0 s | +0.61 | 3.9e-06 |
| 104 | 2026-06-07T12:00 | 2026-06-08T06:00 | 3 | 8 | 8 | 1.2e-06 | -0 s | +0.28 | 1.5e-06 |
| 105 | 2026-06-08T06:00 | 2026-06-09 | 3 | 8 | 7 | 9.9e-07 | +0 s | -0.14 | 9.7e-07 |
| 106 | 2026-06-09 | 2026-06-13T12:00 | 18 | 32 | 25 | 1.5e-06 | +0 s | +0.37 | 2.8e-06 |
| 107 | 2026-06-13T12:00 | 2026-08-20T06:00 | 271 | 578 | 441 | 5.3e-06 | -40 s | +0.42 | 1.2e-05 |
| 108 | 2026-08-20T06:00 | 2026-09-03T06:00 | 56 | 1,445 | 425 | 6.0e-05 | +15 s | +3.61 | 3.9e-05 |
| 109 | 2026-09-03T06:00 | 2026-09-04T12:00 | 5 | 14 | 11 | 1.5e-06 | -0 s | +0.48 | 2.5e-06 |
| 110 | 2026-09-04T12:00 | 2026-09-05 | 2 | 5 | 3 | 7.4e-07 | +0 s | +0.05 | 2.5e-07 |
| 111 | 2026-09-05 | 2026-09-06T12:00 | 6 | 13 | 10 | 1.1e-06 | +0 s | +0.23 | 1.8e-06 |
| 112 | 2026-09-06T12:00 | 2026-10-04T12:00 | 112 | 145 | 104 | 2.4e-06 | +4 s | +0.47 | 1.1e-05 |
| 113 | 2026-10-04T12:00 | 2026-11-29 | 170 | 285 | 248 | 3.1e-06 | -14 s | +0.17 | 9.3e-06 |
| 114 | 2026-11-29 | 2026-12-01T12:00 | 0 |  |  |  |  |  |  |
| 115 | 2026-12-01T12:00 | 2026-12-02T06:00 | 0 |  |  |  |  |  |  |
| 116 | 2026-12-02T06:00 | 2026-12-03T06:00 | 0 |  |  |  |  |  |  |
| 117 | 2026-12-03T06:00 | 2026-12-14T06:00 | 0 |  |  |  |  |  |  |
| 118 | 2026-12-14T06:00 | 2027-02-22T06:00 | 0 |  |  |  |  |  |  |
| 119 | 2027-02-22T06:00 | 2027-02-27T18:00 | 0 |  |  |  |  |  |  |
| 120 | 2027-02-27T18:00 | 2027-02-28T12:00 | 0 |  |  |  |  |  |  |
| 121 | 2027-02-28T12:00 | 2027-03-01T06:00 | 0 |  |  |  |  |  |  |
| 122 | 2027-03-01T06:00 | 2027-03-05T12:00 | 0 |  |  |  |  |  |  |
| 123 | 2027-03-05T12:00 | 2027-05-11T12:00 | 146 | 8,760 | 6,158 | 1.1e-04 | -424 s | -2.92 | 9.8e-05 |
| 124 | 2027-05-11T12:00 | 2027-05-26T12:00 | 60 | 31,528 | 13,288 | 2.0e-03 | -263 s | -102.80 | 8.4e-04 |
| 125 | 2027-05-26T12:00 | 2027-05-27T18:00 | 5 | 48,498 | 40,802 | 6.9e-03 | -258 s | -195.98 | 1.2e-03 |
| 126 | 2027-05-27T18:00 | 2027-05-28T06:00 | 2 | 48,588 | 46,897 | 7.0e-03 | -257 s | +195.32 | 1.1e-03 |
| 127 | 2027-05-28T06:00 | 2027-05-29T12:00 | 5 | 40,893 | 33,960 | 4.3e-03 | -257 s | +192.25 | 1.2e-03 |
| 128 | 2027-05-29T12:00 | 2027-06-19 | 82 | 27,659 | 10,395 | 1.5e-03 | -256 s | +73.33 | 6.8e-04 |
| 129 | 2027-06-19 | 2027-08-20T06:00 | 249 | 32,752 | 6,923 | 1.0e-03 | -469 s | -44.34 | 5.8e-04 |
| 130 | 2027-08-20T06:00 | 2027-08-23T18:00 | 14 | 70,199 | 43,539 | 7.7e-03 | -430 s | -328.61 | 2.0e-03 |
| 131 | 2027-08-23T18:00 | 2027-08-24T12:00 | 3 | 81,623 | 79,552 | 1.2e-02 | -428 s | -300.99 | 1.7e-03 |
| 132 | 2027-08-24T12:00 | 2027-08-25T12:00 | 4 | 72,977 | 62,976 | 8.6e-03 | -428 s | +335.60 | 2.0e-03 |
| 133 | 2027-08-25T12:00 | 2027-09-05 | 42 | 51,250 | 25,263 | 3.2e-03 | -427 s | +163.93 | 1.4e-03 |
| 134 | 2027-09-05 | 2027-11-14T06:00 | 281 | 40,252 | 11,052 | 8.9e-04 | -689 s | -37.69 | 6.3e-04 |
| 135 | 2027-11-14T06:00 | 2027-11-20 | 23 | 102,187 | 54,842 | 9.9e-03 | -669 s | -465.08 | 3.0e-03 |
| 136 | 2027-11-20 | 2027-11-20T18:00 | 3 | 127,184 | 123,350 | 1.9e-02 | -667 s | -521.27 | 3.1e-03 |
| 137 | 2027-11-20T18:00 | 2027-11-21T12:00 | 3 | 120,859 | 109,893 | 1.6e-02 | -667 s | +516.60 | 3.1e-03 |
| 138 | 2027-11-21T12:00 | 2027-11-25T12:00 | 16 | 90,765 | 59,159 | 7.1e-03 | -667 s | +359.37 | 2.6e-03 |
| 139 | 2027-11-25T12:00 | 2028-01-30T12:00 | 264 | 45,415 | 15,746 | 1.2e-03 | -998 s | +53.45 | 7.8e-04 |
| 140 | 2028-01-30T12:00 | 2028-02-15T18:00 | 65 | 118,847 | 47,702 | 7.7e-03 | -985 s | -389.51 | 3.2e-03 |
| 141 | 2028-02-15T18:00 | 2028-02-17 | 5 | 183,138 | 153,896 | 2.6e-02 | -971 s | -742.53 | 4.5e-03 |
| 142 | 2028-02-17 | 2028-02-17T12:00 | 2 | 183,633 | 177,301 | 2.6e-02 | -973 s | +736.06 | 4.2e-03 |
| 143 | 2028-02-17T12:00 | 2028-02-18T18:00 | 5 | 154,740 | 128,585 | 1.6e-02 | -973 s | +725.56 | 4.6e-03 |
| 144 | 2028-02-18T18:00 | 2028-03-10 | 81 | 104,809 | 40,248 | 5.5e-03 | -971 s | +276.02 | 2.6e-03 |
| 145 | 2028-03-10 | 2028-05-11T12:00 | 250 | 102,554 | 21,778 | 3.1e-03 | -1378 s | -140.34 | 1.8e-03 |
| 146 | 2028-05-11T12:00 | 2028-05-15 | 14 | 220,202 | 136,394 | 2.4e-02 | -1345 s | -1032.90 | 6.3e-03 |
| 147 | 2028-05-15 | 2028-05-15T18:00 | 3 | 256,088 | 249,618 | 3.7e-02 | -1346 s | -944.37 | 5.2e-03 |
| 148 | 2028-05-15T18:00 | 2028-05-16T18:00 | 4 | 229,042 | 197,720 | 2.7e-02 | -1347 s | +1051.66 | 6.2e-03 |
| 149 | 2028-05-16T18:00 | 2028-05-27 | 41 | 160,997 | 80,499 | 1.0e-02 | -1345 s | +513.16 | 4.3e-03 |
| 150 | 2028-05-27 | 2028-08-05T06:00 | 281 | 105,897 | 32,888 | 2.3e-03 | -1881 s | -96.98 | 1.6e-03 |
| 151 | 2028-08-05T06:00 | 2028-08-11T06:00 | 24 | 274,991 | 144,929 | 2.7e-02 | -1796 s | -1254.53 | 8.2e-03 |
| 152 | 2028-08-11T06:00 | 2028-08-12 | 3 | 341,942 | 331,892 | 5.0e-02 | -1794 s | -1402.19 | 8.2e-03 |
| 153 | 2028-08-12 | 2028-08-12T18:00 | 3 | 324,731 | 295,243 | 4.3e-02 | -1800 s | +1387.43 | 8.5e-03 |
| 154 | 2028-08-12T18:00 | 2028-08-16T18:00 | 16 | 243,963 | 159,215 | 1.9e-02 | -1798 s | +963.21 | 7.1e-03 |
| 155 | 2028-08-16T18:00 | 2028-10-21T18:00 | 264 | 122,315 | 40,206 | 3.2e-03 | -2358 s | +142.52 | 2.1e-03 |
| 156 | 2028-10-21T18:00 | 2028-11-07 | 65 | 284,821 | 113,731 | 1.9e-02 | -2341 s | -939.19 | 7.6e-03 |
| 157 | 2028-11-07 | 2028-11-08T06:00 | 5 | 438,775 | 369,327 | 6.3e-02 | -2318 s | -1768.24 | 1.1e-02 |
| 158 | 2028-11-08T06:00 | 2028-11-08T18:00 | 2 | 438,721 | 423,268 | 6.2e-02 | -2335 s | +1770.38 | 1.0e-02 |
| 159 | 2028-11-08T18:00 | 2028-11-10 | 5 | 369,078 | 306,993 | 3.8e-02 | -2335 s | +1726.47 | 1.1e-02 |
| 160 | 2028-11-10 | 2028-11-30T12:00 | 82 | 250,534 | 96,166 | 1.3e-02 | -2329 s | +656.01 | 6.1e-03 |
| 161 | 2028-11-30T12:00 | 2029-01-31T18:00 | 249 | 224,835 | 49,681 | 6.9e-03 | -2984 s | -309.58 | 4.0e-03 |
| 162 | 2029-01-31T18:00 | 2029-02-04T06:00 | 14 | 485,267 | 299,477 | 5.5e-02 | -2940 s | -2275.37 | 1.4e-02 |
| 163 | 2029-02-04T06:00 | 2029-02-05 | 3 | 561,340 | 544,442 | 8.2e-02 | -2956 s | -2015.64 | 1.1e-02 |
| 164 | 2029-02-05 | 2029-02-06 | 4 | 498,589 | 430,612 | 5.7e-02 | -2962 s | +2303.82 | 1.4e-02 |
| 165 | 2029-02-06 | 2029-02-16T12:00 | 42 | 351,262 | 174,589 | 2.2e-02 | -2955 s | +1109.90 | 9.3e-03 |
| 166 | 2029-02-16T12:00 | 2029-04-27T18:00 | 281 | 220,773 | 67,718 | 4.9e-03 | -3689 s | -209.96 | 3.5e-03 |
| 167 | 2029-04-27T18:00 | 2029-05-03T12:00 | 23 | 565,805 | 301,350 | 5.7e-02 | -3659 s | -2598.61 | 1.7e-02 |
| 168 | 2029-05-03T12:00 | 2029-05-04T06:00 | 3 | 696,928 | 680,942 | 1.0e-01 | -3665 s | -2856.85 | 1.7e-02 |
| 169 | 2029-05-04T06:00 | 2029-05-05 | 3 | 658,353 | 597,798 | 8.5e-02 | -3690 s | +2810.16 | 1.7e-02 |
| 170 | 2029-05-05 | 2029-05-09 | 16 | 494,740 | 324,192 | 3.8e-02 | -3684 s | +1931.42 | 1.4e-02 |
| 171 | 2029-05-09 | 2029-07-14 | 264 | 249,416 | 80,091 | 6.5e-03 | -4532 s | +288.82 | 4.2e-03 |
| 172 | 2029-07-14 | 2029-07-30T06:00 | 65 | 553,463 | 219,637 | 3.7e-02 | -4508 s | -1847.40 | 1.5e-02 |
| 173 | 2029-07-30T06:00 | 2029-07-31T12:00 | 5 | 849,976 | 719,618 | 1.2e-01 | -4469 s | -3371.15 | 2.1e-02 |
| 174 | 2029-07-31T12:00 | 2029-08-01 | 2 | 843,301 | 811,951 | 1.2e-01 | -4530 s | +3457.61 | 2.0e-02 |
| 175 | 2029-08-01 | 2029-08-02T06:00 | 5 | 706,176 | 588,536 | 7.1e-02 | -4532 s | +3286.69 | 2.1e-02 |
| 176 | 2029-08-02T06:00 | 2029-08-23 | 83 | 481,432 | 184,554 | 2.5e-02 | -4510 s | +1247.63 | 1.2e-02 |
| 177 | 2029-08-23 | 2029-10-24T06:00 | 249 | 429,066 | 93,535 | 1.4e-02 | -5486 s | -627.30 | 7.9e-03 |
| 178 | 2029-10-24T06:00 | 2029-10-27T12:00 | 13 | 904,990 | 569,603 | 1.0e-01 | -5413 s | -4226.07 | 2.5e-02 |
| 179 | 2029-10-27T12:00 | 2029-10-28T06:00 | 3 | 1,036,460 | 997,279 | 1.5e-01 | -5480 s | -3525.97 | 1.9e-02 |
| 180 | 2029-10-28T06:00 | 2029-10-29T06:00 | 4 | 910,720 | 787,269 | 1.0e-01 | -5499 s | +4240.56 | 2.6e-02 |
| 181 | 2029-10-29T06:00 | 2029-11-09 | 43 | 644,001 | 318,648 | 3.9e-02 | -5476 s | +2007.94 | 1.7e-02 |
| 182 | 2029-11-09 | 2029-12-31T18:00 | 211 | 222,480 | 101,742 | 3.3e-03 | -6548 s | +144.11 | 3.5e-03 |
