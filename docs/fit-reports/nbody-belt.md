# Main belt options in the n-body core (engine 0.11.0)

Generated 2026-12-15 by `tools/check_nbody_belt_options.py`. A record of models tried and not adopted; the adopted one is `rings` (also run +mb in `docs/fit-reports/nbody.md`).

All runs: the Sun's 1PN term, Earth's J2-J5, DE440's Kuiper belt ring; Ceres, Vesta, Pallas and Hygiea tracked; RKF 7(8) from Horizons states at 2000-01-01 TDB, 1955-2041. Asteroid states: Horizons ((511) Davida JPL#128, (704) Interamnia JPL#179, (52) Europa JPL#143, (87) Sylvia JPL#130, (15) Eunomia JPL#109, (3) Juno JPL#144); GMs: DE440 header.

- **rings** (adopted): DE440's other 339 asteroids as two rigid rings about the Sun (2.576 AU with 42.3%, 3.189 AU), `tools/fit_belt_rings.py`.
- **point rings**: the same rings as 36 orbiting point masses each, about the barycentre; **point, Sun**: started about the Sun.
- **10 + rings**: also tracking the next six by GM, each over 1% of the 343's mass: (511) Davida 3.89, (704) Interamnia 2.83, (52) Europa 2.68, (87) Sylvia 2.17, (15) Eunomia 2.02, (3) Juno 1.92 km^3/s^2; the other 333 (55.8 km^3/s^2) as rings at 2.552 AU (44.0%) and 3.166 AU. **10, no rings**: the ten alone.

## Maximum error 1955-2041, km (at 1955 / at 2041)

| Body | rings | point rings | point, Sun | 10 + rings | 10, no rings |
|---|---|---|---|---|---|
| Mercury | 4.15 (4.10 / 3.22) | 4.15 (4.10 / 3.22) | 4.15 (4.10 / 3.22) | 4.15 (4.09 / 3.22) | 4.12 (4.07 / 3.19) |
| Venus | 0.68 (0.33 / 0.66) | 0.68 (0.33 / 0.66) | 0.67 (0.33 / 0.66) | 0.65 (0.31 / 0.64) | 1.00 (0.70 / 0.98) |
| Earth | 2.28 (1.07 / 1.63) | 2.28 (1.07 / 1.62) | 2.28 (1.07 / 1.63) | 2.28 (1.08 / 1.63) | 2.98 (1.83 / 1.86) |
| Moon | 186 (114 / 136) | 186 (114 / 136) | 186 (114 / 136) | 186 (114 / 136) | 186 (114 / 136) |
| Mars | 12 (12 / 5.77) | 12 (12 / 6.20) | 12 (12 / 5.85) | 13 (13 / 2.21) | 8.28 (7.96 / 6.30) |
| Jupiter | 6.09 (1.67 / 5.84) | 3.40 (3.22 / 3.04) | 3.37 (2.77 / 2.52) | 4.46 (0.94 / 4.46) | 24 (24 / 24) |
| Saturn | 4.66 (4.66 / 3.46) | 4.70 (4.70 / 3.49) | 4.60 (4.60 / 3.42) | 0.88 (0.88 / 0.08) | 12 (12 / 11) |
| Uranus | 12 (3.62 / 12) | 12 (3.56 / 12) | 12 (3.61 / 12) | 12 (2.82 / 12) | 8.62 (8.61 / 4.77) |
| Neptune | 6.34 (3.80 / 6.34) | 6.34 (3.75 / 6.34) | 6.35 (3.81 / 6.35) | 6.71 (5.16 / 6.71) | 8.32 (8.32 / 5.40) |
| Pluto | 16 (16 / 13) | 16 (16 / 13) | 16 (16 / 13) | 16 (16 / 14) | 13 (13 / 13) |

Run times in the browser: rings 16.6 s, point rings 51.1 s, point, Sun 51.1 s, 10 + rings 19.7 s, 10, no rings 14.1 s.

## The adopted model's error as time along the orbit

The largest error divided by the body's speed (heliocentric; the Moon's about Earth) at that moment: how early or late the body would be if all the error were along its path.

| Body | max error, km | as time, s |
|---|---|---|
| Mercury | 4.15 | 0.11 |
| Venus | 0.68 | 0.02 |
| Earth | 2.28 | 0.08 |
| Moon | 186 | 172.56 |
| Mars | 12 | 0.47 |
| Jupiter | 6.09 | 0.47 |
| Saturn | 4.66 | 0.50 |
| Uranus | 12 | 1.66 |
| Neptune | 6.34 | 1.16 |
| Pluto | 16 | 2.95 |

## Findings

- Orbiting point rings respond to Jupiter: Jupiter 6.09 -> 3.40 km; everything else within a few tenths of a km. Where they start (barycentre or Sun) hardly matters (3.37 km); 144 points per ring gave the same as 36 (12-14 test). About 3x the run time.
- Tracking ten: Saturn 4.66 -> 0.88 km, Jupiter 6.09 -> 4.46; Mars, the planet it was meant to help, 12 -> 13 (its 2041 end better, its 1955 end worse). Moving mass from the rings to six bodies keeps the total, so Saturn's gain has no clear cause (possibly the tracked bodies' response to Jupiter, as with the point rings, possibly a cancellation).
- Without rings the ten leave Jupiter at 24 km: the rings carry the belt's mass; tracked bodies only add its clumps.
- Not adopted (user, 2026-12-14): what the alternatives change is a few km over 45 years, under a second along the orbit (table above); not worth the extra Horizons states, bodies and run time. The adopted model's residuals are a stated limit of the engine's Sol model: under a second for Mercury to Saturn, 1-3 s for Uranus to Pluto (mostly the Kuiper belt model: DE440's 30 individual KBOs aren't tracked), and about 3 minutes for the Moon (its own figure, tides and Earth's precessing pole aren't modelled).
