# Planet positions against JPL Horizons (with planet fixes)

Generated 2026-12-22 by `tools/check_planets_horizons.py --fixes` (PL1).

- **Truth:** JPL Horizons vectors, body centres (199 … 899, 999), Sun-centred, ecliptic J2000, `TIME_TYPE=UT`, every 5 days, 1955-01-01 to 2040-12-31. Moons: planet-centred, every 10,511 min (~7.3 d).
- **Model:** the engine as the apps draw it: `computeStateVector(PLANET_ELEMENTS[p], t)` (JPL's "Approximate Positions of the Planets" elements with rates), Pluto's osculating elements (`SMALL_BODIES.pluto`), `computeSatelliteOffset` for moons. Velocity: `planetVelocityAtDays` (the derivative of the drawn position).
- **Error split** on Horizons' own state: radial, along-track, cross-track; timing = along-track / speed (positive: model ahead).
- **Bounds (plan §7.1):** planets |Δr| ≤ 1,000 km; moons |Δr| ≤ 1e-5 · r (r from the planet) and |timing| ≤ 60 s. "Within bound" = share of samples inside.
- **Floor:** Horizons' planetary ephemeris (DE440/441; R. S. Park et al., *Astron. J.* 161, 105, 2021) is far below these bounds for every planet over this span, so the bounds bind, not the floor.

## Planets (Sun-centred) with planet fixes

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 6283 | 822 | 179 | 1.8e-05 | 463 | 820 | 66 | 20 s | 3 s | 100% | 1955.81 |
| Venus | 6283 | 840 | 179 | 7.8e-06 | 818 | 797 | 122 | 23 s | 3 s | 100% | 2028.36 |
| Earth | 6283 | 845 | 121 | 5.7e-06 | 815 | 811 | 116 | 28 s | 2 s | 100% | 2037.27 |
| Mars | 6283 | 840 | 104 | 4.0e-06 | 796 | 831 | 158 | 36 s | 2 s | 100% | 2028.95 |
| Jupiter | 6283 | 846 | 123 | 1.1e-06 | 834 | 811 | 63 | 59 s | 4 s | 100% | 2014.99 |
| Saturn | 6283 | 845 | 185 | 5.9e-07 | 828 | 815 | 60 | 86 s | 9 s | 100% | 1990.40 |
| Uranus | 6283 | 3,625 | 702 | 1.3e-06 | 1,624 | 3,455 | 92 | 491 s | 65 s | 64% | 2040.11 |
| Neptune | 6283 | 1,394 | 284 | 3.1e-07 | 988 | 1,035 | 61 | 189 s | 26 s | 99% | 2039.67 |
| Pluto | 6283 | 850 | 204 | 1.8e-07 | 828 | 727 | 230 | 145 s | 17 s | 100% | 2038.41 |

## Planets, analytic model (fixes off; what v1 draws)

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 6283 | 9,101 | 2,597 | 2.0e-04 | 1,288 | 9,100 | 484 | 155 s | 56 s | 15% | 1981.58 |
| Venus | 6283 | 16,359 | 5,463 | 1.5e-04 | 5,347 | 16,354 | 506 | 470 s | 136 s | 1% | 2021.71 |
| Earth | 6283 | 21,122 | 6,967 | 1.4e-04 | 11,751 | 21,057 | 2,441 | 710 s | 166 s | 1% | 1960.17 |
| Mars | 6283 | 139,682 | 31,316 | 6.7e-04 | 37,279 | 139,599 | 7,466 | 5,280 s | 1,124 s | 0% | 2005.49 |
| Jupiter | 6283 | 1,607,732 | 634,041 | 2.2e-03 | 646,482 | 1,607,397 | 50,762 | 117,504 s | 40,206 s | 0% | 1988.09 |
| Saturn | 6283 | 4,535,443 | 2,279,799 | 3.3e-03 | 2,495,862 | 4,167,822 | 132,375 | 423,353 s | 214,522 s | 0% | 1999.37 |
| Uranus | 6283 | 1,849,657 | 851,349 | 6.3e-04 | 1,181,884 | 1,841,521 | 336,775 | 278,713 s | 82,515 s | 0% | 2021.60 |
| Neptune | 6283 | 1,725,852 | 980,067 | 3.8e-04 | 1,719,560 | 1,303,804 | 165,973 | 237,929 s | 96,277 s | 0% | 1984.36 |
| Pluto | 6283 | 17,188,494 | 8,995,272 | 3.4e-03 | 12,051,671 | 17,093,051 | 1,196,450 | 3,137,252 s | 1,008,648 s | 0% | 1959.67 |

## Planet fixes (`data/bodies/planet_fixes.json`)

| Body | Method | Fixes | Mean spacing | Raw KB | Gzip KB |
|---|---|---|---|---|---|
| Mercury | kepler | 316 | 100 d | 41.3 | 18.7 |
| Venus | kepler | 473 | 67 d | 62.3 | 27.9 |
| Earth | kepler | 848 | 37 d | 113.5 | 50.3 |
| Mars | hermite | 439 | 72 d | 57.6 | 26.0 |
| Jupiter | hermite | 245 | 129 d | 32.2 | 14.9 |
| Saturn | hermite | 168 | 188 d | 22.0 | 10.3 |
| Uranus | hermite | 142 | 223 d | 18.6 | 8.7 |
| Neptune | hermite | 147 | 216 d | 19.2 | 8.9 |
| Pluto | hermite | 141 | 225 d | 18.4 | 8.5 |
| **All** | | **2919** | | 385.1 | 174.0 |

Whole file (with sources and the calculated layer): 462 KB raw, 186 KB gzip. Engine 0.26.0, tool `fit_planet_fixes.py@72787cfc10c5`.

### Largest error per decade (km)

| Body | 1950 | 1960 | 1970 | 1980 | 1990 | 2000 | 2010 | 2020 | 2030 | 2040 |
|---|---|---|---|---|---|---|---|---|---|---|
| Mercury | 822 | 810 | 820 | 813 | 819 | 781 | 813 | 799 | 788 | 728 |
| Venus | 787 | 745 | 806 | 711 | 779 | 814 | 814 | 840 | 829 | 430 |
| Earth | 821 | 819 | 842 | 791 | 809 | 843 | 825 | 832 | 845 | 672 |
| Mars | 711 | 800 | 818 | 834 | 824 | 827 | 699 | 840 | 833 | 474 |
| Jupiter | 469 | 780 | 836 | 815 | 716 | 802 | 846 | 750 | 783 | 675 |
| Saturn | 768 | 782 | 752 | 530 | 845 | 739 | 796 | 815 | 802 | 672 |
| Uranus | 2,694 | 2,118 | 1,197 | 956 | 1,112 | 1,095 | 1,224 | 1,982 | 3,484 | 3,625 |
| Neptune | 708 | 760 | 830 | 672 | 829 | 797 | 1,026 | 1,141 | 1,394 | 1,019 |
| Pluto | 752 | 805 | 735 | 804 | 812 | 832 | 772 | 751 | 850 | 733 |

## Moons (planet-centred)

Not fixed (PL1 leaves moons analytic; they ride on their planet, so the planet fixes move them by the planet's correction only). No moon meets 1e-5 · r: for the Moon that would be ~4 km. The Moon's large error is a rate bug in `computeSatelliteOffset`: it advances the mean anomaly with the sidereal period (27.3217 d; the anomalistic is 27.5546 d) and the argument of perigee with the 8.85-year apsidal period (the period of the longitude of perigee; ω's own is ~6.0 years), so its mean longitude drifts by ~0.06°/day away from the elements' epoch (2000). Fixing it changes what v1 draws; left for a decision.

| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | Within bound | Worst (year) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Moon | 4304 | 15,131 | 6,560 | 4.2e-02 | 6,982 | 15,111 | 1,197 | 13,983 s | 5,145 s | 0% | 1955.84 |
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
