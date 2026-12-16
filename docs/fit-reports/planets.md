# Planet positions against JPL Horizons (with planet fixes)

Generated 2026-12-12 by `tools/check_planets_horizons.py --fixes` (PL1).

- **Truth:** JPL Horizons vectors, body centres (199 … 899, 999), Sun-centred, ecliptic J2000, `TIME_TYPE=UT`, every 5 days, 1955-01-01 to 2040-12-31. Moons: planet-centred, every 10,511 min (~7.3 d).
- **Model:** the engine as the apps draw it: `computeStateVector(PLANET_ELEMENTS[p], t)` (JPL's "Approximate Positions of the Planets" elements with rates), Pluto's osculating elements (`SMALL_BODIES.pluto`), `computeSatelliteOffset` for moons. Velocity: `planetVelocityAtDays` (the derivative of the drawn position).
- **Error split** on Horizons' own state: radial, along-track, cross-track; timing = along-track / speed (positive: model ahead).
- **Bounds (plan §7.1):** |Δr| ≤ 1e-5 · r (r from the Sun for planets, from the planet for moons) and |timing| ≤ 60 s. "Within bound" = share of samples meeting both.
- **Floor:** Horizons' planetary ephemeris (DE440/441; R. S. Park et al., *Astron. J.* 161, 105, 2021) is far below these bounds for every planet over this span, so the bounds bind, not the floor.

## Planets (Sun-centred) with planet fixes

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 6283 | 543 | 121 | 8.5e-06 | 381 | 539 | 42 | 14 s | 2 s | 100% | 1961.98 |
| Venus | 6283 | 916 | 209 | 8.4e-06 | 875 | 867 | 121 | 25 s | 4 s | 100% | 1964.51 |
| Earth | 6283 | 1,253 | 157 | 8.4e-06 | 1,239 | 1,183 | 489 | 40 s | 3 s | 100% | 1965.75 |
| Mars | 6283 | 1,724 | 210 | 8.0e-06 | 1,692 | 1,312 | 437 | 50 s | 4 s | 100% | 1979.69 |
| Jupiter | 6283 | 4,941 | 174 | 6.2e-06 | 4,935 | 673 | 71 | 49 s | 6 s | 100% | 1955.64 |
| Saturn | 6283 | 1,604 | 112 | 1.2e-06 | 1,603 | 486 | 49 | 50 s | 4 s | 100% | 2005.68 |
| Uranus | 6283 | 570 | 70 | 1.9e-07 | 569 | 339 | 86 | 51 s | 3 s | 100% | 2000.26 |
| Neptune | 6283 | 885 | 61 | 2.0e-07 | 884 | 274 | 49 | 51 s | 4 s | 100% | 2011.36 |
| Pluto | 6283 | 954 | 69 | 1.9e-07 | 941 | 310 | 156 | 51 s | 4 s | 100% | 1963.97 |

## Planets, analytic model (fixes off; what v1 draws)

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 6283 | 9,101 | 2,597 | 2.0e-04 | 1,288 | 9,100 | 484 | 155 s | 56 s | 7% | 1981.58 |
| Venus | 6283 | 16,359 | 5,463 | 1.5e-04 | 5,347 | 16,354 | 506 | 470 s | 136 s | 1% | 2021.71 |
| Earth | 6283 | 21,122 | 6,967 | 1.4e-04 | 11,751 | 21,057 | 2,441 | 710 s | 166 s | 2% | 1960.17 |
| Mars | 6283 | 139,682 | 31,316 | 6.7e-04 | 37,279 | 139,599 | 7,466 | 5,280 s | 1,124 s | 0% | 2005.49 |
| Jupiter | 6283 | 1,607,732 | 634,041 | 2.2e-03 | 646,482 | 1,607,397 | 50,762 | 117,504 s | 40,206 s | 0% | 1988.09 |
| Saturn | 6283 | 4,535,443 | 2,279,799 | 3.3e-03 | 2,495,862 | 4,167,822 | 132,375 | 423,353 s | 214,522 s | 0% | 1999.37 |
| Uranus | 6283 | 1,849,657 | 851,349 | 6.3e-04 | 1,181,884 | 1,841,521 | 336,775 | 278,713 s | 82,515 s | 0% | 2021.60 |
| Neptune | 6283 | 1,725,852 | 980,067 | 3.8e-04 | 1,719,560 | 1,303,804 | 165,973 | 237,929 s | 96,277 s | 0% | 1984.36 |
| Pluto | 6283 | 17,188,494 | 8,995,272 | 3.4e-03 | 12,051,671 | 17,093,051 | 1,196,450 | 3,137,252 s | 1,008,648 s | 0% | 1959.67 |

## Planet fixes (`data/bodies/planet_fixes.json`)

| Body | Method | Fixes | Mean spacing | Raw KB | Gzip KB |
|---|---|---|---|---|---|
| Mercury | kepler | 306 | 103 d | 39.9 | 18.1 |
| Venus | kepler | 315 | 100 d | 41.5 | 18.9 |
| Earth | hermite | 348 | 91 d | 46.6 | 21.3 |
| Mars | hermite | 279 | 113 d | 36.6 | 16.8 |
| Jupiter | hermite | 145 | 218 d | 19.0 | 8.9 |
| Saturn | hermite | 170 | 186 d | 22.2 | 10.4 |
| Uranus | hermite | 209 | 151 d | 27.3 | 12.6 |
| Neptune | hermite | 217 | 146 d | 28.3 | 13.0 |
| Pluto | hermite | 207 | 153 d | 26.9 | 12.4 |
| **All** | | **2196** | | 288.6 | 132.4 |

Whole file (with sources and the calculated layer): 295 KB raw, 130 KB gzip. Engine 0.7.0, tool `fit_planet_fixes.py@4fd8d773f48d`.

### Largest error per decade (km)

| Body | 1950 | 1960 | 1970 | 1980 | 1990 | 2000 | 2010 | 2020 | 2030 | 2040 |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 499 | 543 | 539 | 539 | 509 | 516 | 509 | 493 | 524 | 371 |
| Venus | 886 | 916 | 878 | 865 | 903 | 853 | 909 | 893 | 862 | 414 |
| Earth | 1,183 | 1,253 | 1,212 | 1,232 | 1,226 | 1,199 | 1,150 | 1,250 | 1,110 | 815 |
| Mars | 1,339 | 1,548 | 1,724 | 1,268 | 1,331 | 1,604 | 1,444 | 1,665 | 1,414 | 1,449 |
| Jupiter | 4,941 | 1,346 | 1,848 | 1,709 | 1,670 | 1,174 | 3,365 | 2,627 | 1,228 | 351 |
| Saturn | 459 | 533 | 753 | 1,238 | 497 | 1,604 | 749 | 552 | 536 | 245 |
| Uranus | 351 | 334 | 357 | 391 | 426 | 570 | 528 | 499 | 400 | 205 |
| Neptune | 292 | 397 | 407 | 448 | 397 | 484 | 885 | 271 | 441 | 408 |
| Pluto | 278 | 954 | 403 | 459 | 405 | 496 | 563 | 514 | 536 | 300 |

## Moons (planet-centred)

Not fixed (PL1 leaves moons analytic; they ride on their planet, so the planet fixes move them by the planet's correction only). No moon meets 1e-5 · r: for the Moon that would be ~4 km. The Moon's large error is a rate bug in `computeSatelliteOffset`: it advances the mean anomaly with the sidereal period (27.3217 d; the anomalistic is 27.5546 d) and the argument of perigee with the 8.85-year apsidal period (the period of the longitude of perigee; ω's own is ~6.0 years), so its mean longitude drifts by ~0.06°/day away from the elements' epoch (2000). Fixing it changes what v1 draws; left for a decision.

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Moon | 4304 | 810,626 | 549,702 | 2.1e+00 | 810,501 | 427,679 | 1,428 | 423,484 s | 268,079 s | 0% | 2009.52 |
| Phobos | 4304 | 644 | 236 | 7.0e-02 | 25 | 597 | 274 | 275 s | 40 s | 0% | 1955.12 |
| Deimos | 4304 | 1,870 | 293 | 8.0e-02 | 78 | 232 | 1,868 | 171 s | 47 s | 0% | 1957.14 |
| Io | 4304 | 4,102 | 2,740 | 9.7e-03 | 1,794 | 4,093 | 354 | 236 s | 141 s | 0% | 1955.04 |
| Europa | 4304 | 15,492 | 10,643 | 2.3e-02 | 6,700 | 14,052 | 8,326 | 1,022 s | 640 s | 0% | 1975.14 |
| Ganymede | 4304 | 11,182 | 1,809 | 1.0e-02 | 2,422 | 5,327 | 10,757 | 490 s | 93 s | 0% | 1957.54 |
| Callisto | 4304 | 5,166 | 1,373 | 2.7e-03 | 871 | 3,043 | 4,744 | 373 s | 87 s | 0% | 1955.32 |
| Enceladus | 4304 | 7,011 | 2,002 | 2.9e-02 | 1,230 | 7,011 | 71 | 555 s | 143 s | 0% | 1960.85 |
| Tethys | 4304 | 56,731 | 9,652 | 1.9e-01 | 5,504 | 56,350 | 6,046 | 4,963 s | 774 s | 0% | 1955.12 |
| Dione | 4304 | 2,303 | 1,282 | 6.1e-03 | 1,051 | 2,295 | 316 | 229 s | 114 s | 0% | 2024.59 |
| Rhea | 4304 | 2,533 | 599 | 4.8e-03 | 432 | 1,484 | 2,213 | 175 s | 18 s | 0% | 1955.08 |
| Titan | 4304 | 1,401 | 449 | 1.2e-03 | 287 | 1,326 | 855 | 232 s | 50 s | 0% | 1955.14 |
| Iapetus | 4304 | 35,755 | 9,185 | 1.0e-02 | 2,620 | 13,496 | 34,897 | 4,024 s | 942 s | 0% | 1955.16 |
| Miranda | 4304 | 14,642 | 5,041 | 1.1e-01 | 1,002 | 14,622 | 82 | 2,191 s | 754 s | 0% | 2040.99 |
| Ariel | 4304 | 1,292 | 294 | 6.8e-03 | 289 | 1,291 | 192 | 234 s | 47 s | 0% | 1955.14 |
| Umbriel | 4304 | 1,050 | 234 | 4.0e-03 | 394 | 1,028 | 286 | 220 s | 40 s | 0% | 1961.69 |
| Titania | 4304 | 1,553 | 629 | 3.6e-03 | 699 | 1,508 | 676 | 414 s | 127 s | 0% | 2040.13 |
| Oberon | 4304 | 2,499 | 823 | 4.3e-03 | 998 | 2,493 | 758 | 791 s | 206 s | 0% | 2040.17 |
| Triton | 4304 | 212 | 30 | 6.0e-04 | 0.47 | 126 | 171 | 29 s | 5 s | 4% | 1955.12 |
| Nereid | 4304 | 651,329 | 49,473 | 4.7e-01 | 105,687 | 646,225 | 16,328 | 229,770 s | 47,805 s | 0% | 1955.04 |
| Charon | 4304 | 18 | 5.49 | 8.9e-04 | 3.20 | 18 | 1.02 | 78 s | 22 s | 0% | 1955.10 |
