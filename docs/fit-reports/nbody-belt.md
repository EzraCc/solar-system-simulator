# Main belt options in the n-body core (engine 0.13.0)

Generated 2026-12-17 by `tools/check_nbody_belt_options.py`. A record of models tried and not adopted; the adopted one is `rings` (also run +mb in `docs/fit-reports/nbody.md`).

All runs: the rest of the adopted model (EIH, Earth's J2-J5, the Moon's figure, Earth's tides, the Sun's J2, DE440's Kuiper belt ring as an analytic ring and its 30 KBOs tracked); Ceres, Vesta, Pallas and Hygiea tracked; RKF 7(8) from Horizons states at 2000-01-01 TDB, 1955-2041. Asteroid states: Horizons ((511) Davida JPL#128, (704) Interamnia JPL#179, (52) Europa JPL#143, (87) Sylvia JPL#130, (15) Eunomia JPL#109, (3) Juno JPL#144); GMs: DE440 header.

- **rings** (adopted): DE440's other 339 asteroids as two rigid rings about the Sun (2.576 AU with 42.3%, 3.189 AU), `tools/fit_belt_rings.py`.
- **point rings**: the same rings as 36 orbiting point masses each, about the barycentre; **point, Sun**: started about the Sun.
- **10 + rings**: also tracking the next six by GM, each over 1% of the 343's mass: (511) Davida 3.89, (704) Interamnia 2.83, (52) Europa 2.68, (87) Sylvia 2.17, (15) Eunomia 2.02, (3) Juno 1.92 km^3/s^2; the other 333 (55.8 km^3/s^2) as rings at 2.552 AU (44.0%) and 3.166 AU. **10, no rings**: the ten alone.

## Maximum error 1955-2041, km (at 1955 / at 2041)

| Body | rings | point rings | point, Sun | 10 + rings | 10, no rings |
|---|---|---|---|---|---|
| Mercury | 0.46 (0.07 / 0.46) | 0.46 (0.07 / 0.45) | 0.46 (0.07 / 0.46) | 0.46 (0.07 / 0.46) | 0.54 (0.10 / 0.49) |
| Venus | 0.33 (0.06 / 0.31) | 0.33 (0.06 / 0.31) | 0.33 (0.06 / 0.31) | 0.30 (0.07 / 0.29) | 0.65 (0.31 / 0.64) |
| Earth | 0.48 (0.47 / 0.03) | 0.47 (0.47 / 0.03) | 0.47 (0.47 / 0.03) | 0.44 (0.44 / 0.05) | 0.94 (0.55 / 0.94) |
| Moon | 0.24 (0.11 / 0.16) | 0.24 (0.11 / 0.17) | 0.23 (0.11 / 0.17) | 0.23 (0.11 / 0.16) | 0.24 (0.11 / 0.17) |
| Mars | 12 (12 / 5.45) | 12 (12 / 5.87) | 12 (12 / 5.53) | 13 (13 / 1.89) | 8.59 (8.34 / 5.97) |
| Jupiter | 5.73 (1.29 / 5.49) | 3.61 (3.61 / 2.70) | 3.17 (3.17 / 2.17) | 4.80 (1.35 / 4.80) | 25 (25 / 24) |
| Saturn | 3.86 (3.86 / 3.35) | 3.90 (3.90 / 3.37) | 3.80 (3.80 / 3.30) | 0.19 (0.08 / 0.10) | 13 (13 / 11) |
| Uranus | 1.66 (0.40 / 1.66) | 1.66 (0.42 / 1.66) | 1.66 (0.39 / 1.66) | 1.76 (1.76 / 1.21) | 11 (11 / 8.66) |
| Neptune | 1.49 (0.98 / 1.49) | 1.52 (1.03 / 1.52) | 1.47 (0.96 / 1.47) | 0.67 (0.67 / 0.43) | 4.13 (4.13 / 3.13) |
| Pluto | 1.19 (1.19 / 1.11) | 1.25 (1.25 / 1.14) | 1.18 (1.18 / 1.09) | 0.65 (0.65 / 0.58) | 3.93 (3.93 / 1.78) |

Run times in the browser: rings 43.7 s, point rings 118.0 s, point, Sun 117.5 s, 10 + rings 49.5 s, 10, no rings 44.0 s.

## The adopted model against Horizons, by direction

Maximum over 1955-2041, km, split along the body's path (along-track: the same path reached earlier or later; shown also as seconds), across it in the orbit plane, and out of the plane. Only the along-track part is a timing difference; the other two put the body off Horizons' path.

| Body | total | along-track | as time, s | across, in plane | out of plane |
|---|---|---|---|---|---|
| Mercury | 0.46 | 0.46 | 0.01 | 0.05 | 0.01 |
| Venus | 0.33 | 0.33 | 0.01 | 0.01 | 0.01 |
| Earth | 0.48 | 0.48 | 0.02 | 0.03 | 0.02 |
| Moon | 0.24 | 0.18 | 0.17 | 0.00 | 0.18 |
| Mars | 12 | 12 | 0.48 | 0.34 | 0.11 |
| Jupiter | 5.73 | 5.72 | 0.45 | 0.61 | 0.26 |
| Saturn | 3.86 | 3.83 | 0.41 | 0.54 | 0.04 |
| Uranus | 1.66 | 1.64 | 0.23 | 0.47 | 0.07 |
| Neptune | 1.49 | 1.15 | 0.21 | 0.94 | 0.12 |
| Pluto | 1.19 | 0.32 | 0.05 | 1.17 | 0.22 |

## What each option changes, against the adopted model

The option's positions minus the adopted model's (not against Horizons): the difference the choice makes, maximum over 1955-2041, km, split the same way.

**point rings**

| Body | along-track | as time, s | across, in plane | out of plane |
|---|---|---|---|---|
| Mercury | 0.00 | 0.000 | 0.00 | 0.00 |
| Venus | 0.00 | 0.000 | 0.00 | 0.00 |
| Earth | 0.01 | 0.000 | 0.00 | 0.00 |
| Moon | 0.01 | 0.010 | 0.00 | 0.00 |
| Mars | 0.46 | 0.017 | 0.08 | 0.00 |
| Jupiter | 4.57 | 0.352 | 0.52 | 0.00 |
| Saturn | 0.07 | 0.008 | 0.07 | 0.00 |
| Uranus | 0.06 | 0.009 | 0.06 | 0.00 |
| Neptune | 0.06 | 0.011 | 0.07 | 0.00 |
| Pluto | 0.06 | 0.011 | 0.06 | 0.02 |

**point, Sun**

| Body | along-track | as time, s | across, in plane | out of plane |
|---|---|---|---|---|
| Mercury | 0.00 | 0.000 | 0.00 | 0.00 |
| Venus | 0.00 | 0.000 | 0.00 | 0.00 |
| Earth | 0.00 | 0.000 | 0.00 | 0.00 |
| Moon | 0.02 | 0.017 | 0.00 | 0.00 |
| Mars | 0.27 | 0.011 | 0.04 | 0.00 |
| Jupiter | 4.18 | 0.322 | 0.28 | 0.00 |
| Saturn | 0.06 | 0.006 | 0.02 | 0.00 |
| Uranus | 0.02 | 0.003 | 0.01 | 0.00 |
| Neptune | 0.02 | 0.003 | 0.01 | 0.00 |
| Pluto | 0.01 | 0.002 | 0.02 | 0.00 |

**10 + rings**

| Body | along-track | as time, s | across, in plane | out of plane |
|---|---|---|---|---|
| Mercury | 0.01 | 0.000 | 0.00 | 0.00 |
| Venus | 0.03 | 0.001 | 0.00 | 0.00 |
| Earth | 0.04 | 0.001 | 0.01 | 0.01 |
| Moon | 0.01 | 0.011 | 0.00 | 0.00 |
| Mars | 3.57 | 0.143 | 0.28 | 0.06 |
| Jupiter | 10 | 0.825 | 0.48 | 0.16 |
| Saturn | 3.76 | 0.404 | 0.55 | 0.02 |
| Uranus | 1.92 | 0.274 | 0.45 | 0.01 |
| Neptune | 1.36 | 0.252 | 0.64 | 0.01 |
| Pluto | 0.51 | 0.091 | 1.44 | 0.05 |

**10, no rings**

| Body | along-track | as time, s | across, in plane | out of plane |
|---|---|---|---|---|
| Mercury | 0.09 | 0.002 | 0.01 | 0.01 |
| Venus | 0.37 | 0.010 | 0.00 | 0.02 |
| Earth | 1.02 | 0.034 | 0.02 | 0.01 |
| Moon | 0.02 | 0.015 | 0.00 | 0.00 |
| Mars | 4.76 | 0.180 | 0.57 | 0.10 |
| Jupiter | 30 | 2.399 | 1.41 | 0.25 |
| Saturn | 17 | 1.781 | 1.95 | 0.03 |
| Uranus | 11 | 1.505 | 2.58 | 0.01 |
| Neptune | 4.08 | 0.756 | 2.81 | 0.01 |
| Pluto | 2.50 | 0.470 | 1.68 | 0.06 |

## Findings

- What an option changes is almost all along-track: the bodies stay on the same paths and reach points earlier or later. Tracking ten moves Jupiter 10 km along its path (0.83 s), Saturn 3.76 km (0.40 s), Mars 3.57 km (0.14 s); off the path at most 1.44 km for any planet. Point rings: Jupiter 4.57 km (0.35 s), off the path at most 0.52 km.
- The change is not the change in the error: tracking ten moves Jupiter by up to 10 km, but its largest error against Horizons only goes 5.73 -> 4.80 km (Saturn 3.86 -> 0.19, Mars 12 -> 13): the shift helps at one end of the span and hurts or does nothing at the other. Saturn's gain has no clear cause (the tracked bodies' response to Jupiter, or a cancellation).
- Without rings the ten leave Jupiter 30 km along its path from the adopted model: the rings carry the belt's mass; tracked bodies only add its clumps.
- The adopted model against Horizons: Mercury to Saturn are off almost only along-track, with the path itself within 0.61 km, except Earth (0.03 km across, 0.02 out of plane). Uranus, Neptune and Pluto are off their paths by 0.47, 0.94 and 1.17 km across (5-14 km before DE440's 30 KBOs were tracked, 2026-12-16). The Moon is 0.18 km along (0 s) and 0.18 km out of its plane (the Moon's terms: docs/fit-reports/nbody-moon.md).
- Not adopted (user, 2026-12-14): the options shift timing by under a second over 45 years and move no path by more than about 1.5 km; not worth the extra Horizons states, bodies and run time. The adopted model's residuals above are a stated limit of the engine's Sol model.
