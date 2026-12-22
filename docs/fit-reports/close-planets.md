# Planets taken apart close up (engine 0.28.0)

Question: when does a coast have to stop treating a planet and its moons as one point at their barycentre?

## The rule

A system of moons (S = sum of moon GM x orbit radius^2) and a flattened planet (J2, radius R) push a craft at distance d by up to `(3 S + 1.5 J2 GM R^2) / d^4` more than one point would. The planet is taken apart where that passes 1e-9 m/s^2, the size at which `tools/planet_encounters.py` calls a pass an encounter. The radius comes from mass, moon orbits, and shape. The distance from the Sun plays no part.

| Planet | Taken apart inside (million km) | Moons used |
|---|---|---|
| Mercury | 0.056 | none |
| Venus | 0.094 | none |
| Earth | 0.40 | the Moon is always apart |
| Mars | 0.20 | none |
| Jupiter | 19.1 | Io, Europa, Ganymede, Callisto |
| Saturn | 14.8 | Enceladus, Tethys, Dione, Rhea, Titan, Iapetus |
| Uranus | 4.4 | Miranda, Ariel, Umbriel, Titania, Oberon |
| Neptune | 5.2 | Triton, Nereid |
| Pluto | 0.59 | Charon |

## Why not wait until one point misses by 1,000 km during the pass

That was the plan, and New Horizons shows it is the wrong test. One point stays within about 600 km of Horizons for 40 days either side of its 2007 Jupiter pass (closest approach 2.30 million km). But the push it gets wrong stays with the craft: 0.10-0.19 m/s from the moons and 0.05-0.08 m/s from the flattening, 60 days later. Uncorrected, 0.10 m/s is about 27,000 km by Pluto.

## Evidence: flown through the engine from one Horizons state, no fixes between

| Pass | One point, worst km | Taken apart, worst km |
|---|---|---|
| New Horizons, Jupiter 2007, 15 days either side | 310 | 106 |
| New Horizons, Jupiter 2007, 40 days either side | 555 | 400 |
| New Horizons, Pluto 2015, 1.5 days either side | 81 | 13 |
| New Horizons, Pluto 2015, 6 hours before to 7 days after | 362 | 29 |
| BepiColombo, Earth 2020, 1.5 days either side | 77 | 3.4 |
| BepiColombo, Venus 2021, 1.5 days either side | 35 | 32 |
| BepiColombo, Mercury 2023, 1.5 days either side | 264 | 278 |

Parker's eight Venus passes move by about 2 km or less. At Mercury three passes get 10-14 km worse, one 8 km better, and two stay the same: J2 is not what limits them.

What is left at Jupiter is mostly the craft: its track carries 5-22 mm/s a day of leftover push on many days between 2007-02-17 and 03-19, against 1.1 on a median day.

## Sources

J2 and its radius: the headers of JPL's satellite solutions MAR099, JUP365, SAT441, URA184, and NEP098 (`sources/naif`, NAIF generic kernels); Earth: DE440 (Park et al. 2021); Mercury and Venus: NSSDCA planetary fact sheets, read 2026-12-22. Poles: IAU 2015 (Archinal et al. 2018), as drawn. Moon GMs and orbits: as in `planetCentreOffset`.

Checks: `tools/check_encounters.py` flies the passes at every run.
