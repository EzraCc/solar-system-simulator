# n-body core against Horizons (engine 0.13.0)

Generated 2026-12-17 by `tools/check_nbody_horizons.py` (`engine/nbody.js`).

Start: Horizons states at 2000-01-01 00:00 TDB, barycentric, ecliptic J2000 (Sun 10, Mercury 1, Venus 2, Earth 399, Moon 301, Mars 4, Jupiter 5, Saturn 6, Uranus 7, Neptune 8, Pluto 9; Earth-Moon barycentre 3; Ceres, Vesta, Pallas, Hygiea; ephemeris DE441, JPL#129, JPL#36, JPL#48, JPL#74). GMs: DE440 (Park et al. 2021, AJ 161, 105, Table 2; the DE440 header for the asteroids and the Kuiper belt); Mars to Pluto are system GMs at their barycentres. Integrated with RKF 7(8) (tol 1e-13) backward to 1955 and forward to 2041 and compared with Horizons every 10 days. Error: heliocentric position (the Moon: geocentric), km.

A consistency test: the engine starts from DE441's own states and is asked to reproduce DE441's motion with less physics. It shows what each piece of physics is worth, not accuracy against observations (Park et al. give that for DE440 itself).

## Summary: maximum error 1955-2041, km

Each column adds to the one before it, except: the three main-belt columns are alternatives (the same mass as one ring, as two, or as two rings of 36 orbiting points; the next four build on two rings), and the last is the Kuiper belt ring with the 30 KBOs' mass lumped into it too (on the Kuiper ring column, without Earth's shape). Earth's shape: its zonal harmonics from DE440 about the mean pole of J2000, J2 alone, then J2 to J5. Main belt: DE440's other 339 asteroids as rings about the Sun. EIH: every body's 1PN terms (the Sun's alone before). Kuiper ring analytic: the same ring as one smooth ring about the Sun instead of 36 orbiting points. + 30 KBOs is the adopted model.

| Body | Newtonian | + Sun's 1PN | + 4 largest asteroids | + Kuiper belt ring | + Earth's J2 | + Earth's J3-J5 | + main belt, one ring | + main belt, two rings | + EIH | + Moon's figure | + Earth's tides | + Sun's J2 | Kuiper ring analytic | + 30 KBOs | two rings as orbiting points | Kuiper ring + KBOs' mass | integrator's own (tol 1e-13 vs 1e-15) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 8,083 | 3.92 | 4.12 | 4.12 | 4.12 | 4.12 | 4.15 | 4.15 | 5.61 | 5.61 | 5.61 | 0.46 | 0.46 | 0.46 | 4.15 | 4.12 | 0.004 |
| Venus | 4,184 | 1.01 | 1.12 | 1.10 | 1.10 | 1.10 | 0.71 | 0.68 | 1.41 | 1.41 | 1.41 | 0.33 | 0.33 | 0.33 | 0.68 | 1.10 | 0.002 |
| Earth | 2,756 | 14 | 11 | 11 | 3.03 | 3.03 | 2.25 | 2.34 | 1.39 | 1.13 | 1.08 | 0.47 | 0.47 | 0.48 | 2.34 | 11 | 0.004 |
| Moon | 861 | 858 | 858 | 858 | 162 | 162 | 162 | 162 | 31 | 5.38 | 0.23 | 0.24 | 0.23 | 0.24 | 162 | 858 | 0.019 |
| Mars | 2,037 | 22 | 11 | 11 | 11 | 11 | 11 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 11 | 0.001 |
| Jupiter | 236 | 20 | 26 | 29 | 29 | 29 | 5.85 | 6.09 | 5.76 | 5.77 | 5.77 | 5.77 | 5.77 | 5.73 | 3.40 | 29 | 0.002 |
| Saturn | 95 | 8.89 | 2.38 | 12 | 12 | 12 | 4.65 | 4.66 | 4.60 | 4.60 | 4.60 | 4.60 | 4.59 | 3.86 | 4.70 | 15 | 0.000 |
| Uranus | 139 | 109 | 72 | 9.08 | 9.08 | 9.08 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 1.66 | 12 | 28 | 0.000 |
| Neptune | 209 | 201 | 174 | 7.76 | 7.76 | 7.76 | 6.34 | 6.34 | 6.33 | 6.33 | 6.33 | 6.33 | 6.32 | 1.49 | 6.34 | 55 | 0.000 |
| Pluto | 140 | 135 | 160 | 13 | 13 | 13 | 16 | 16 | 16 | 16 | 16 | 16 | 16 | 1.19 | 16 | 43 | 0.000 |

Run times in the browser: newton 1.2 s, 1pn 1.3 s, 1pn-tight 2.3 s, +ast 1.8 s, +ast+ring 11.2 s, +earth-j2 12.0 s, +earth 12.6 s, +mb1 15.0 s, +mb 17.5 s, +eih 36.2 s, +moon-fig 42.7 s, +tides 43.4 s, +sun-j2 44.2 s, +kb-ring 13.3 s, +kbo 42.9 s, +mb-pts 54.0 s, +ast+kb 11.2 s, emb-rkf 0.5 s, wh 0.1 d 1.4 s, wh 0.5 d 0.3 s, wh 2 d 0.1 s.

## The Sun moves

Horizons' Sun is 44,470 to 1,459,268 km from the solar-system barycentre over 1955-2041 (0.06 to 2.10 solar radii), mostly from Jupiter's and Saturn's pulls. The engine integrates the Sun as a body like the others, so it carries this motion.

- The engine's Sun against Horizons' (barycentric), at most: Newtonian 20.2 km, with the 1PN term 20.1 km, with the asteroids and the Kuiper ring 3.1 km, with Earth's shape and the main-belt rings too 3.1 km, the engine 0.12.0 model 3.1 km, the adopted model (with the 30 KBOs) 1.0 km.
- Horizons' barycentre includes the asteroids and the Kuiper belt, so the integrated bodies' centre of mass is not quite at it: 118.0 km away at the start, moving at 0.019 mm/s (27.46 km over the span): the missing bodies carry the opposite momentum. The engine keeps Horizons' axes, so this drift is real motion in that frame, part of the Sun's error above; heliocentric errors don't see it. Before engine 0.9.1, Wisdom-Holman assumed the centre of mass was at rest and put the Sun and every velocity off by its drift (self-check: a moving centre of mass).

## Newtonian, by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 8,083 | 7,223 | 5,470 | 3,551 | 1,820 | 1,805 | 3,625 | 5,353 | 7,272 | 7,368 |
| Venus | 4,184 | 3,712 | 2,752 | 1,835 | 919 | 916 | 1,833 | 2,790 | 3,724 | 3,781 |
| Earth | 2,756 | 2,448 | 1,833 | 1,224 | 612 | 612 | 1,221 | 1,835 | 2,438 | 2,506 |
| Moon | 861 | 751 | 566 | 375 | 204 | 166 | 371 | 529 | 738 | 755 |
| Mars | 2,037 | 1,863 | 1,367 | 896 | 446 | 444 | 885 | 1,419 | 1,869 | 1,805 |
| Jupiter | 236 | 203 | 141 | 105 | 59 | 68 | 113 | 148 | 206 | 192 |
| Saturn | 95 | 71 | 74 | 55 | 11 | 19 | 55 | 74 | 86 | 88 |
| Uranus | 139 | 115 | 66 | 28 | 7.17 | 4.03 | 19 | 54 | 110 | 117 |
| Neptune | 209 | 161 | 87 | 38 | 10 | 5.50 | 26 | 68 | 137 | 145 |
| Pluto | 133 | 108 | 67 | 33 | 10 | 5.31 | 26 | 67 | 132 | 140 |

## With the Sun's 1PN term, by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 3.92 | 3.48 | 2.56 | 1.70 | 0.82 | 0.80 | 1.61 | 2.38 | 3.11 | 3.19 |
| Venus | 0.70 | 0.63 | 0.51 | 0.36 | 0.19 | 0.21 | 0.45 | 0.73 | 0.99 | 1.01 |
| Earth | 14 | 13 | 9.49 | 6.15 | 3.39 | 2.81 | 6.22 | 9.24 | 13 | 13 |
| Moon | 858 | 748 | 564 | 374 | 203 | 166 | 370 | 526 | 735 | 752 |
| Mars | 14 | 21 | 22 | 16 | 6.97 | 4.85 | 5.35 | 11 | 20 | 17 |
| Jupiter | 20 | 13 | 12 | 8.13 | 6.75 | 0.73 | 6.14 | 7.12 | 9.46 | 11 |
| Saturn | 2.41 | 4.06 | 4.80 | 3.98 | 3.71 | 4.62 | 7.01 | 6.69 | 8.35 | 8.89 |
| Uranus | 109 | 91 | 52 | 22 | 6.04 | 3.56 | 14 | 41 | 85 | 90 |
| Neptune | 201 | 155 | 83 | 36 | 10 | 5.24 | 25 | 65 | 130 | 138 |
| Pluto | 128 | 105 | 65 | 33 | 9.98 | 5.16 | 25 | 65 | 127 | 135 |

## With the Sun's 1PN term, 4 asteroids and the Kuiper belt ring, by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 4.12 | 3.66 | 2.69 | 1.79 | 0.86 | 0.85 | 1.69 | 2.51 | 3.28 | 3.37 |
| Venus | 0.81 | 0.74 | 0.58 | 0.40 | 0.21 | 0.23 | 0.49 | 0.77 | 1.08 | 1.10 |
| Earth | 11 | 9.59 | 7.19 | 4.77 | 2.61 | 2.13 | 4.72 | 6.89 | 9.71 | 9.68 |
| Moon | 858 | 748 | 564 | 374 | 203 | 166 | 370 | 526 | 735 | 752 |
| Mars | 6.47 | 5.21 | 1.97 | 0.65 | 0.39 | 1.82 | 3.62 | 7.18 | 11 | 11 |
| Jupiter | 29 | 22 | 16 | 13 | 7.31 | 6.12 | 12 | 16 | 19 | 19 |
| Saturn | 12 | 9.28 | 8.53 | 6.74 | 1.56 | 2.13 | 6.75 | 8.51 | 10 | 11 |
| Uranus | 9.08 | 8.44 | 5.34 | 2.10 | 0.33 | 0.60 | 1.78 | 2.26 | 2.60 | 2.78 |
| Neptune | 7.76 | 6.12 | 3.23 | 1.33 | 0.30 | 0.51 | 1.82 | 3.50 | 5.42 | 5.65 |
| Pluto | 12 | 8.76 | 5.27 | 2.69 | 0.79 | 1.03 | 3.77 | 7.65 | 12 | 13 |

## With Earth's J2-J5 as well, by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 4.12 | 3.66 | 2.69 | 1.79 | 0.86 | 0.85 | 1.69 | 2.51 | 3.29 | 3.37 |
| Venus | 0.80 | 0.73 | 0.57 | 0.40 | 0.21 | 0.23 | 0.49 | 0.77 | 1.08 | 1.10 |
| Earth | 2.70 | 2.46 | 1.90 | 1.28 | 0.62 | 0.67 | 1.39 | 2.17 | 2.94 | 3.03 |
| Moon | 162 | 145 | 111 | 74 | 36 | 37 | 76 | 115 | 152 | 156 |
| Mars | 6.47 | 5.21 | 1.97 | 0.65 | 0.39 | 1.82 | 3.62 | 7.18 | 11 | 11 |
| Jupiter | 29 | 22 | 16 | 13 | 7.31 | 6.12 | 12 | 16 | 19 | 19 |
| Saturn | 12 | 9.28 | 8.53 | 6.74 | 1.56 | 2.13 | 6.75 | 8.51 | 10 | 11 |
| Uranus | 9.08 | 8.44 | 5.34 | 2.10 | 0.33 | 0.60 | 1.78 | 2.26 | 2.60 | 2.78 |
| Neptune | 7.76 | 6.12 | 3.23 | 1.33 | 0.30 | 0.51 | 1.82 | 3.50 | 5.42 | 5.65 |
| Pluto | 12 | 8.76 | 5.27 | 2.69 | 0.79 | 1.03 | 3.77 | 7.65 | 12 | 13 |

## With the main belt as two rings as well, by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 4.15 | 3.68 | 2.71 | 1.80 | 0.87 | 0.86 | 1.71 | 2.52 | 3.31 | 3.40 |
| Venus | 0.33 | 0.32 | 0.27 | 0.20 | 0.11 | 0.13 | 0.28 | 0.46 | 0.66 | 0.68 |
| Earth | 2.34 | 2.05 | 1.56 | 1.03 | 0.50 | 0.46 | 0.89 | 1.41 | 1.90 | 1.98 |
| Moon | 162 | 145 | 111 | 74 | 36 | 37 | 76 | 115 | 152 | 156 |
| Mars | 12 | 9.77 | 4.78 | 2.31 | 0.90 | 0.57 | 1.53 | 3.26 | 5.40 | 5.77 |
| Jupiter | 3.37 | 3.32 | 2.71 | 1.40 | 0.47 | 1.52 | 2.36 | 3.83 | 6.09 | 5.90 |
| Saturn | 4.66 | 3.61 | 2.99 | 2.48 | 0.94 | 0.59 | 2.11 | 3.02 | 3.35 | 3.46 |
| Uranus | 3.62 | 1.93 | 0.47 | 0.36 | 0.28 | 0.27 | 1.24 | 4.39 | 11 | 12 |
| Neptune | 3.80 | 2.89 | 1.47 | 0.72 | 0.28 | 0.35 | 1.35 | 2.97 | 5.92 | 6.34 |
| Pluto | 16 | 12 | 6.95 | 3.40 | 0.97 | 1.15 | 4.20 | 8.39 | 13 | 13 |

## With EIH, the Moon's figure, Earth's tides and the Sun's J2 as well (engine 0.12.0's model), by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 0.14 | 0.10 | 0.10 | 0.09 | 0.06 | 0.08 | 0.18 | 0.30 | 0.45 | 0.46 |
| Venus | 0.06 | 0.03 | 0.03 | 0.03 | 0.02 | 0.04 | 0.12 | 0.21 | 0.32 | 0.33 |
| Earth | 0.47 | 0.40 | 0.30 | 0.20 | 0.10 | 0.03 | 0.07 | 0.07 | 0.09 | 0.09 |
| Moon | 0.24 | 0.23 | 0.13 | 0.10 | 0.06 | 0.05 | 0.10 | 0.13 | 0.19 | 0.17 |
| Mars | 12 | 10 | 5.04 | 2.49 | 0.99 | 0.50 | 1.39 | 3.04 | 5.11 | 5.45 |
| Jupiter | 3.03 | 2.99 | 2.45 | 1.25 | 0.44 | 1.41 | 2.18 | 3.62 | 5.77 | 5.58 |
| Saturn | 4.60 | 3.51 | 2.85 | 2.42 | 0.90 | 0.53 | 2.10 | 3.04 | 3.26 | 3.39 |
| Uranus | 3.50 | 1.86 | 0.50 | 0.35 | 0.28 | 0.28 | 1.23 | 4.34 | 11 | 12 |
| Neptune | 3.83 | 2.92 | 1.49 | 0.72 | 0.28 | 0.35 | 1.36 | 2.97 | 5.90 | 6.33 |
| Pluto | 16 | 12 | 6.93 | 3.40 | 0.97 | 1.15 | 4.20 | 8.39 | 13 | 13 |

## The adopted model (the Kuiper ring analytic, the 30 KBOs tracked), by decade

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 0.14 | 0.10 | 0.10 | 0.09 | 0.05 | 0.08 | 0.18 | 0.30 | 0.45 | 0.46 |
| Venus | 0.06 | 0.03 | 0.03 | 0.03 | 0.02 | 0.04 | 0.12 | 0.21 | 0.32 | 0.33 |
| Earth | 0.48 | 0.40 | 0.30 | 0.20 | 0.10 | 0.03 | 0.07 | 0.07 | 0.08 | 0.08 |
| Moon | 0.24 | 0.23 | 0.13 | 0.10 | 0.06 | 0.05 | 0.10 | 0.13 | 0.19 | 0.17 |
| Mars | 12 | 10 | 5.04 | 2.49 | 0.99 | 0.50 | 1.39 | 3.04 | 5.11 | 5.45 |
| Jupiter | 2.99 | 2.94 | 2.43 | 1.24 | 0.43 | 1.40 | 2.18 | 3.58 | 5.73 | 5.56 |
| Saturn | 3.86 | 2.98 | 2.73 | 2.22 | 0.64 | 0.60 | 2.10 | 2.70 | 3.20 | 3.35 |
| Uranus | 0.49 | 0.61 | 0.61 | 0.45 | 0.26 | 0.23 | 0.64 | 1.13 | 1.62 | 1.66 |
| Neptune | 0.98 | 0.90 | 0.69 | 0.44 | 0.25 | 0.21 | 0.53 | 0.89 | 1.42 | 1.49 |
| Pluto | 1.19 | 0.96 | 0.61 | 0.39 | 0.24 | 0.21 | 0.47 | 0.72 | 1.05 | 1.11 |

## The adopted model, by direction

Maximum over 1955-2041, km, split along the body's path (along-track: the same path reached earlier or later; also as seconds), across it in the orbit plane, and out of the plane, on Horizons' heliocentric orbit (the Moon: geocentric). Only the along-track part is timing.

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

## Wisdom-Holman against RKF 7(8)

Same bodies (the Earth-Moon barycentre as one body, Horizons 3), both with the Sun's 1PN term: the map's own error, maximum 1955-2041, km.

| Body | 0.1 d step | 0.5 d step | 2 d step | 2 d: along-track | 2 d: off the path |
|---|---|---|---|---|---|
| Mercury | 118 | 2,947 | 47,142 | 47,142 | 55 |
| Venus | 35 | 863 | 13,802 | 13,802 | 46 |
| EMB | 7.36 | 184 | 2,946 | 2,946 | 24 |
| Mars | 5.03 | 126 | 2,015 | 2,015 | 21 |
| Jupiter | 0.02 | 0.38 | 6.06 | 6.02 | 1.31 |
| Saturn | 0.07 | 1.63 | 26 | 26 | 3.64 |
| Uranus | 0.00 | 0.09 | 1.51 | 1.50 | 1.02 |
| Neptune | 0.00 | 0.08 | 1.36 | 1.18 | 1.16 |
| Pluto | 0.01 | 0.15 | 2.33 | 1.81 | 1.81 |

The error grows as the step squared and is the map's own (the 1PN kick adds nothing measurable): plain Wisdom-Holman needs about 0.05 d for Mercury to stay within tens of km, but is good to a few km for the outer planets at 2 d. It is almost all along-track: the bodies keep their paths and drift in time, the mean-motion offset that symplectic correctors (Wisdom, Holman & Touma 1996) remove. Without them it is no faster than RKF 7(8) for the Sol model: RKF 0.5 s, Wisdom-Holman at 0.1 d 1.4 s. Correctors not done (not needed while no long or many-particle runs use Wisdom-Holman; the Sol model needs RKF anyway for EIH, figures and tides).

## Notes

- Relativity: Newtonian to 1PN, Mercury 8,083 -> 3.92 km, Venus 4,184 -> 1.01, Earth 2,756 -> 14. Mostly not the perihelion advance (Mercury's 43"/century moves it about 2,000 km in 45 years, Venus's nearly circular orbit about 14 km): started from the same position and velocity, a Newtonian orbit has a slightly different period from the relativistic one, and the planet drifts along its orbit.
- Asteroids: DE440 integrates 343 main-belt asteroids (about 90% of the belt's mass) and no main-belt ring; their GMs total 170.5 km^3/s^2 (1.3e-09 solar masses). Ceres, Vesta, Pallas and Hygiea are 58% of that.
- Main belt: the other 339 (71.3 km^3/s^2) as rings about the Sun in the ecliptic (`rings` in engine/nbody.js: a uniform ring's pull from elliptic integrals, attached to the Sun, which takes the reaction). None of the 339 is more than 5.5% of their mass ((511) Davida) and their spread in mean longitude is near what random phases give, so a smooth ring fits; they spread from 1.46 to 3.94 AU (tools/fit_belt_rings.py). One ring at their mean semi-major axis (2.9292 AU), or two (2.57555 AU with 42.3% of the mass, 3.18881 AU with the rest) that keep <a>, <a^2> (what Jupiter and Saturn feel past the monopole) and <a^-3> (the tide Mars feels). Jupiter 29 -> 5.85 (one) -> 6.09 km (two), Saturn 12 -> 4.66; Mars 11 -> 12: a smooth belt can't give Mars its passes near single asteroids. Before the rings, the missing asteroids (acting as extra mass inside Saturn's orbit) and the Kuiper ring (pulling outward) had partly cancelled at Saturn; with the Kuiper ring alone Saturn looked worse. The analytic rings are rigid and ride on the Sun; as 36 orbiting points each (144 change nothing, nor does centring them on the Sun) they respond to Jupiter's pull and pull back: Jupiter 3.40 km, the rest within a few tenths of a km. DE440's asteroids respond too; the size of that response depends on the belt's real eccentricities and inclinations, which a cold ring doesn't have.
- Kuiper belt: DE440 adds 30 individual KBOs (2,315 km^3/s^2) and a ring of 36 equal point masses at 44 AU in the ecliptic (8,917 km^3/s^2, estimated in the fit): together 12 times the Pluto system's GM. As 36 orbiting points at an arbitrary phase or as one analytic ring about the Sun the pull is the same (Pluto 16 vs 16 km; turning the points by half their spacing moves Pluto 0.2 km), so the adopted model uses the analytic ring (44 -> 13 s). The 30 KBOs (JPL IOM 392R-21-005, Table 1: Eris, Haumea, Makemake, Gonggong, 2002 TC302, Quaoar, Sedna and 23 smaller), tracked from their Horizons states, take Uranus 12 -> 1.66 km, Neptune 6.32 -> 1.49, Pluto 16 -> 1.19, Saturn 4.59 -> 3.86: before, these three were off their paths by 5-14 km (a shape error). Lumping their mass into the ring instead makes it worse (last column but one): most of it is far from the ring (Eris ~97 AU).
- Earth's shape: J2 (DE440 1.082625e-03, R 6378.1366 km) about the mean pole of J2000 takes the Moon 858 -> 162 km and Earth 11 -> 3.03 km (the Earth-Moon pair now moves as DE441's does); J3-J5 then give the Moon 162 km. The GMs match the DE440 header (GMB, EMRAT) to 1e-8 km^3/s^2, so the rest is physics, split up in docs/fit-reports/nbody-moon.md.
- The Moon, by term (each column adds one): EIH 162 -> 31 km (the Earth-Moon pair's 1PN terms in the Sun's field: the pull between them is effectively ~5e-8 stronger, a mean-motion drift); the Moon's figure -> 5.38 (its J2M and C22M pull on Earth, ~1e-8); Earth's tides -> 0.23 (the secular deceleration, -25.8"/cy^2). Earth's precessing pole and the Moon's degree-3 field change it by a few tenths of a km (not adopted; the record).
- The Sun's J2 (DE440 2.1961e-07, R 696,000 km, IAU pole): Mercury 5.61 -> 0.46 km, Earth 1.08 -> 0.47. With the Sun's 1PN term alone Mercury was 4.15 km: the missing J2 and the missing EIH terms had partly cancelled.
- Still missing: the Sun's Lense-Thirring term, the other planets' shapes, the Moon's degree 3+ field, librations as integrated (here an IAU rotation model) and tides, Earth's pole precession and nutation.
