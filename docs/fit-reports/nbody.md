# n-body core against Horizons (engine 0.9.0)

Generated 2026-12-13 by `tools/check_nbody_horizons.py` (`engine/nbody.js`).

Start: Horizons states at 2000-01-01 00:00 TDB, barycentric, ecliptic J2000 (Sun 10, Mercury 1, Venus 2, Earth 399, Moon 301, Mars 4, Jupiter 5, Saturn 6, Uranus 7, Neptune 8, Pluto 9; ephemeris DE441). GMs: DE440 (Park et al. 2021, AJ 161, 105); Mars to Pluto are system GMs at their barycentres. Integrated backward to 1955 and forward to 2041, compared with Horizons every 10 days. Error: heliocentric position (the Moon: geocentric), km, maximum in each decade.

## rkf78 (1.4 s in the browser)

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

## rkf78+1PN (1.7 s in the browser)

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 3.92 | 3.48 | 2.55 | 1.70 | 0.82 | 0.80 | 1.60 | 2.37 | 3.10 | 3.19 |
| Venus | 0.73 | 0.66 | 0.52 | 0.37 | 0.19 | 0.22 | 0.46 | 0.74 | 1.02 | 1.04 |
| Earth | 14 | 13 | 9.49 | 6.15 | 3.39 | 2.81 | 6.21 | 9.24 | 13 | 13 |
| Moon | 858 | 748 | 564 | 374 | 203 | 166 | 370 | 526 | 735 | 752 |
| Mars | 14 | 21 | 22 | 16 | 6.94 | 4.84 | 5.32 | 11 | 20 | 17 |
| Jupiter | 20 | 13 | 12 | 8.03 | 6.70 | 0.74 | 6.04 | 7.00 | 9.32 | 11 |
| Saturn | 2.74 | 4.48 | 5.25 | 3.91 | 3.68 | 4.68 | 7.29 | 7.02 | 8.86 | 9.42 |
| Uranus | 110 | 91 | 52 | 22 | 6.07 | 3.57 | 14 | 41 | 85 | 90 |
| Neptune | 201 | 155 | 83 | 36 | 10 | 5.22 | 25 | 65 | 130 | 138 |
| Pluto | 128 | 105 | 65 | 33 | 9.99 | 5.15 | 25 | 65 | 127 | 134 |

## wh (1.7 s in the browser)

| Body | 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s | 2030s | 2040s |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 7,946 | 7,101 | 5,377 | 3,491 | 1,789 | 1,775 | 3,565 | 5,263 | 7,150 | 7,244 |
| Venus | 4,172 | 3,701 | 2,744 | 1,830 | 917 | 914 | 1,828 | 2,782 | 3,713 | 3,770 |
| Earth | 5,599 | 4,995 | 3,607 | 2,384 | 1,237 | 1,185 | 2,384 | 3,696 | 5,025 | 5,039 |
| Moon | 244,076 | 216,777 | 161,547 | 109,964 | 54,646 | 53,942 | 109,878 | 162,372 | 216,564 | 222,483 |
| Mars | 2,015 | 1,843 | 1,352 | 886 | 442 | 439 | 875 | 1,403 | 1,849 | 1,785 |
| Jupiter | 227 | 197 | 137 | 102 | 57 | 65 | 108 | 141 | 199 | 184 |
| Saturn | 98 | 73 | 73 | 58 | 15 | 16 | 52 | 73 | 81 | 84 |
| Uranus | 102 | 85 | 51 | 23 | 7.69 | 5.45 | 16 | 41 | 84 | 88 |
| Neptune | 192 | 149 | 81 | 36 | 11 | 7.34 | 28 | 67 | 131 | 138 |
| Pluto | 128 | 106 | 68 | 36 | 12 | 5.56 | 27 | 71 | 141 | 149 |

## Notes

- Mercury, Newtonian vs with the Sun's 1PN term: 8,083 -> 4 km in the 1950s, 7,368 -> 3 km in the 2040s. Relativity (43"/century of perihelion advance) dominates Mercury's Newtonian error; with the 1PN term the rest is the missing physics below.
- Missing physics: asteroids (DE440 integrates 343 and a belt ring; Mars feels them most), the planets' and the Sun's shapes (Earth's J2 on the Moon), tides (the Moon's recession), 1PN terms other than the Sun's, and moons other than ours (inside the system barycentres).
- Wisdom-Holman treats the Moon as a planet of the Sun with Earth's pull as a kick: it needs small steps (0.1 d here) and is the wrong tool for a tight pair; use RKF 7(8) for the Earth-Moon system.
