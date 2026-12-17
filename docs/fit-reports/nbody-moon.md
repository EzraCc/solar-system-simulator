# The Moon's error, term by term, in the n-body core (engine 0.13.0)

Generated 2026-12-17 by `tools/check_nbody_moon_options.py`. A record of the terms tried for the Moon: which were adopted (engine 0.12.0; also the last columns of `docs/fit-reports/nbody.md`), which were not, and why.

All runs: Horizons states at 2000-01-01 TDB, the Sun, planets, Moon and Pluto, Ceres, Vesta, Pallas, Hygiea, the other 339 of DE440's asteroids as two rings about the Sun, DE440's Kuiper belt ring (analytic, about the Sun) and its 30 KBOs tracked (since 2026-12-16), Earth's J2-J5 (DE440) about the J2000 mean pole; RKF 7(8) (tol 1e-13) 1955-2041, compared with Horizons (DE441) every 10 days. Constants: the DE440 header (https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440); force models: Folkner et al. 2014 (IPN Progress Report 42-196, eq. 27 and 31-32); the Moon's rotation: IAU WGCCRE 2015 (Archinal et al. 2018); principal axes: Williams et al. 2008 (DE421). Details and sources in `engine/README.md` and `docs/CREDITS.md`.

Each option is first added alone to the base (engine 0.11.0's model with Earth's pole fixed) and judged by what it changes: its positions minus the base's, maximum over 1955-2041, split along the body's path (along-track: the same path reached earlier or later, also as seconds), across it in the orbit plane, and out of the plane. Only the along-track part is timing. The along-track change is also fitted as a + b T + c T^2 (T centuries from 2000): b is a mean-motion change (km/century), c a secular acceleration (km/century^2; for the Moon c = 1 km/cy^2 is ndot = 1.07"/cy^2).

## The Moon against Horizons

| Run | total, km | along-track, km | as time, s | across, km | out of plane, km | run time, s |
|---|---|---|---|---|---|---|
| 0.11.0 | 186 | 179 | 165.5 | 8.55 | 69 | 18 |
| base | 162 | 162 | 149.4 | 0.48 | 1.58 | 18 |
| +EIH | 31 | 31 | 29.0 | 0.14 | 1.40 | 37 |
| +EIH all sources | 31 | 31 | 29.0 | 0.14 | 1.40 | 90 |
| +Moon figure | 196 | 196 | 180.5 | 0.63 | 0.36 | 23 |
| +Earth tides | 167 | 167 | 154.3 | 0.49 | 1.59 | 19 |
| +Sun J2 | 162 | 162 | 149.4 | 0.48 | 1.58 | 19 |
| +precession | 162 | 162 | 149.4 | 0.47 | 1.54 | 19 |
| +figure, locked | 191 | 191 | 178.6 | 1.25 | 1.62 | 29 |
| +figure, deg 3 PA | 196 | 196 | 180.4 | 0.63 | 0.36 | 31 |
| adopted | 0.24 | 0.18 | 0.2 | 0.00 | 0.18 | 42 |
| adopted, deg 3 PA figure | 0.20 | 0.13 | 0.1 | 0.01 | 0.18 | 49 |
| adopted + precession | 0.05 | 0.05 | 0.0 | 0.00 | 0.02 | 43 |

Run times: in a headless browser, the whole 1955-2041 span (all bodies).

## What each term changes (option minus base), the Moon

| Option | along-track, km | as time, s | across, km | out of plane, km | b, km/cy | c, km/cy^2 |
|---|---|---|---|---|---|---|
| 0.11.0 | 63 | 59.03 | 8.63 | 68 | -0.2 | -16.69 |
| +EIH | 193 | 178.39 | 0.60 | 0.20 | -403.7 | 0.15 |
| +EIH all sources | 193 | 178.40 | 0.60 | 0.20 | -403.7 | 0.12 |
| +Moon figure | 34 | 31.08 | 0.16 | 1.32 | 63.0 | -4.25 |
| +Earth tides | 5.32 | 4.90 | 0.02 | 0.01 | 0.1 | -24.45 |
| +Sun J2 | 0.00 | 0.00 | 0.00 | 0.00 | -0.0 | 0.01 |
| +precession | 0.15 | 0.14 | 0.01 | 0.17 | -0.1 | 0.14 |
| +figure, locked | 29 | 29.95 | 1.04 | 0.04 | 63.5 | -0.04 |
| +figure, deg 3 PA | 34 | 31.03 | 0.17 | 1.32 | 63.0 | -4.14 |
| adopted | 162 | 149.35 | 0.47 | 1.52 | -349.2 | -24.15 |
| adopted, deg 3 PA figure (vs adopted) | 0.07 | 0.07 | 0.00 | 0.00 | -0.1 | 0.07 |
| adopted + precession (vs adopted) | 0.16 | 0.15 | 0.01 | 0.17 | -0.1 | 0.05 |

## What each term changes, the planets

Largest change of any planet (option minus base), km along-track / off the path (across or out of plane, the larger), and the planet.

| Option | Mercury | Venus | Earth | Mars | Jupiter | Saturn | Uranus-Pluto, largest |
|---|---|---|---|---|---|---|---|
| 0.11.0 | 0.01 / 0.00 | 0.00 / 0.00 | 0.80 / 0.97 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| +EIH | 2.20 / 0.00 | 1.73 / 0.01 | 2.88 / 2.17 | 0.62 / 0.01 | 0.40 / 0.03 | 0.17 / 0.04 | 0.17 / 0.04 (Uranus) |
| +EIH all sources | 2.19 / 0.00 | 1.73 / 0.01 | 2.87 / 2.17 | 0.62 / 0.01 | 0.40 / 0.03 | 0.17 / 0.04 | 0.17 / 0.04 (Uranus) |
| +Moon figure | 0.01 / 0.00 | 0.00 / 0.00 | 0.39 / 0.37 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| +Earth tides | 0.00 / 0.00 | 0.00 / 0.00 | 0.06 / 0.06 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Pluto) |
| +Sun J2 | 5.69 / 0.73 | 1.35 / 0.05 | 0.61 / 0.04 | 0.24 / 0.01 | 0.01 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| +precession | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Neptune) |
| +figure, locked | 0.00 / 0.00 | 0.00 / 0.00 | 0.34 / 0.35 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| +figure, deg 3 PA | 0.00 / 0.00 | 0.00 / 0.00 | 0.39 / 0.37 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| adopted | 4.23 / 0.73 | 0.38 / 0.05 | 1.92 / 1.81 | 0.39 / 0.01 | 0.39 / 0.03 | 0.16 / 0.04 | 0.17 / 0.04 (Uranus) |
| adopted, deg 3 PA figure | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |
| adopted + precession | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 (Uranus) |

## The adopted model against Horizons, by direction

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

## Findings

- Earth's pole: the check scripts had it tilted the wrong way (ecliptic longitude 270 deg, not 90). Fixing it moves the Moon 68 km out of its plane and 8.63 km across its path: out-of-plane error 69 -> 1.58 km. What was left, 162 km, was nearly all along-track: a drift of 349 km/century (the pull between Earth and Moon effectively too weak) and 23.8 km/century^2 (ndot 25.6"/cy^2: the missing tidal deceleration, -25.82"/cy^2 in DE430).
- EIH: -404 km/century, 193 km (178 s) along the path by 1955 and 2041: the Earth-Moon pair's own 1PN terms and their coupling to the Sun's potential and to their barycentric speed (~30 km/s) make their mutual pull effectively ~5e-8 stronger than Newton's in these coordinates. Cost: 37 s against 18 s (with every asteroid and KBO as a 1PN source 90 s, changing the Moon 0.01 km). Adopted.
- The Moon's figure: 63 km/century, 34 km (31 s) along and 1.32 km out of plane. Its axes matter: locked on Earth (no librations) 29 km and the Moon ends 4.79 km from where the IAU axes put it; the time origin too (half a day off turns the long axis 6.6 deg off Earth and C22's torque moves the Moon thousands of km). Degree 2 and 3 about the principal axes (DE440's form) changes the adopted model by 0.07 km: the principal axes sit 68" and 79" from the mean-Earth ones, where C22's torque cancels degree 3's, so degree 2 about the IAU axes stands in for both. Adopted (degree 2).
- Earth's tides: c = -24.5 km/century^2 (ndot -26.2"/cy^2; DE430 -25.82), 5.32 km (4.9 s) along by the ends of the span; 1 s more run time. Adopted.
- The Sun's J2 is not a Moon term but showed up here: with EIH, Mercury's error rose 4.15 -> 5.61 km; the J2 moves Mercury 5.69 km and the adopted model has it at 0.46 km (the two missing terms had partly cancelled). No new code (`zonal` on the Sun). Adopted.
- Not adopted: Earth's precessing pole (0.15 km along, 0.17 km out of plane alone; on the adopted model it takes the Moon 0.24 -> 0.05 km, most of what is left, but that is under a second along and a fifth of a km off the path over 86 years): the pole moves 0.6 deg over the span, and J2's pull on the Moon barely notices. The locked figure (worse than the IAU axes, no cheaper in run time). Degree 3 about the principal axes (no gain over degree 2; seven more constants and a frame rotation).
- Left in the adopted model: the Moon 0.24 km over 1955-2041 (0.18 km along, 0.17 s; 0.18 km out of plane), from 186 km. Earth 0.48 km, Mercury 0.46 km. A stated limit of the engine's Sol model: mostly Earth's pole precession (above), then the Moon's degree 3+ field, its integrated librations and tides, nutation, the Sun's Lense-Thirring term.
