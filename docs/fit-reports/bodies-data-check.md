# Data check: planets, moons, and small bodies (2026-12-24)

The craft records have their own check (`data/horizons-check/README.md`). This one covers everything else the app
draws or flies past. Tool: `tools/check_body_data.py`; results by body: `data/horizons-check/bodies/flags.json`.

## Held rows and waypoints: clean

- **Every held Horizons row for a body was read:** 1.66 million rows in 1,431 answers. No row is misplaced, repeated, or
  out of order, and the 644,000 rows held twice agree.
- **Planets, Sun, Moon, and Jupiter's large moons** were compared with JPL's own files (DE440, JUP365), which are a
  separate download. The worst row is 4 m off.
- **Other moons and asteroids** have no such file here, so each row was flown to the next. No step stands out, apart
  from Apophis on 2029-04-13, which is its real pass of Earth.
- **Our waypoints:** the 2,927 planet waypoints match DE440 within 2 m from 1962 on. Asteroid waypoints, each flown to
  the next with the planets pulling, land within 13 km (Bennu, over months), most within 1 km.
- **The engine's moons** pass in every decade (`tools/check_moon_fixes.py`).

## Found

**1. Small bodies without waypoints are far from where their missions met them.** They are drawn from one set of
elements, most of them for 2026, carried back by two-body motion. `tools/check_body_data.py --elements`:

| Body | Mission | Meeting | Elements from | Off by, km |
|---|---|---|---|---|
| Toutatis (4179) | chunge2_toutatis | 2012-12-13 | 2026-06-09 | 20,394,913 |
| Ida (243) | galileo | 1993-08-28 | 2026-06-09 | 14,546,992 |
| Ryugu (162173) | hayabusa2 | 2018-06-27 | 2026-06-09 | 4,030,715 |
| Annefrank (5535) | stardust | 2002-11-02 | 2026-06-09 | 3,050,121 |
| Eros (433) | near_shoemaker | 2000-02-14 | 2026-06-09 | 2,747,236 |
| Psyche (16) | psyche | 2029-07-31 | 2026-06-09 | 1,574,100 |
| Itokawa (25143) | hayabusa | 2005-09-12 | 2026-06-09 | 1,404,013 |
| Gaspra (951) | galileo | 1991-10-29 | 2026-06-09 | 1,346,392 |
| Wild 2 (81P) | stardust | 2004-01-02 | 2019-11-21 | 1,226,050 |
| Didymos (65803) | dart | 2022-09-26 | 2026-06-09 | 298,571 |
| Borrelly (19P) | deep_space_1 | 2001-09-22 | 2001-09-22 | 38,714 |
| Churyumov–Gerasimenko (67P) | rosetta | 2014-08-06 | 2015-10-10 | 28,171 |
| Didymos (65803) | hera | 2026-10-29 | 2026-06-09 | 5,318 |
| Giacobini–Zinner (21P) | isee3 | 1985-09-11 | 1985-09-12 | 2,115 |
| Braille (9969) | deep_space_1 | 1999-07-29 | 1999-07-29 | 1,987 |
| Kamoʻoalewa (469219) | tianwen2 | 2026-06-07 | 2026-06-09 | 1,924 |
| Tempel 1 (9P) | deep_impact | 2005-07-04 | 2005-07-04 | 1,920 |
| Halley (1P) | giotto | 1986-03-14 | 1986-03-10 | 3 |
| Halley (1P) | vega_1 | 1986-03-06 | 1986-03-10 | 3 |
| Halley (1P) | suisei | 1986-03-08 | 1986-03-10 | 2 |
| Halley (1P) | vega_2 | 1986-03-09 | 1986-03-10 | 2 |
| Halley (1P) | sakigake | 1986-03-11 | 1986-03-10 | 2 |
| Grigg–Skjellerup (26P) | giotto | 1992-07-10 | 1992-07-10 | 1 |

Each gets waypoints in its craft's audit, the standard step (`docs/flight-audit-checklist.md`). Until then those craft
fly to the drawn body, so the picture agrees with itself but not with the sky.

**2. Horizons has two positions for Uranus and Neptune.** It takes the planet's centre from the newer moon solutions
(URA184, NEP098) and the system's barycentre from DE441. They agree near Voyager 2's flybys and drift apart elsewhere:
Uranus by up to about 3,000 km (2040), Neptune by 700 km. The app follows DE441's barycentres throughout, so
`check_planets_horizons.py --fixes` shows Uranus up to 3,625 km from Horizons' centre, over the 1,000 km bound. This isn't
an error in our waypoints, and nothing was changed.

**3. Before 1962, "UT" in Horizons is UT1.** The engine's table for those years is up to 0.76 s different: at most 45 km
for Mercury and 23 km for Earth, in 1955. From 1962 the two match. Left as it is: too small to see.
