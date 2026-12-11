# Missions not in the app yet

Generated 2026-11-29 from `data/catalog/missions.json` (the mission list,
`tools/build_mission_list.py`). Of 248 in-scope missions, 117 have a flight in the
app (113 then, plus the four mapped since; see the end); the 131 below don't. Horizons coverage was checked against the
Horizons API on 2026-11-29. "Work" is per mission: **S** about an hour (a
flight file from Horizons waypoints with `tools/extend_path.py`, plus the
write-up, sources and images), **M** a few hours (a calculated, dashed path
from published figures), **L** needs a new view first.

| Group | Missions | Can be drawn today? | Work |
|---|---|---|---|
| Solar orbit, data available | 9 | yes, Solar System view | 2 S, 7 M |
| Lost before leaving Earth's neighbourhood | 7 | nothing to draw (last-contact rule) | catalog note only |
| Sun-Earth L1/L2 | 15 | listed, but hidden in the Solar System view while at the Lagrange point | S each to list; full view needs the Earth-Moon system view |
| Moon | 100 | no: needs the Earth-Moon system view | L (view), then S-M each |

## Why they're missing

- **Moon and Lagrange points:** the app has no Earth-Moon system view yet
  (deferred in `docs/TODO.md` §5). The Solar System view hides craft bound
  to a body (rule of 2026-11-28), so a lunar or L1/L2 mission would show
  only as a list entry. The view needs Moon-centred orbits (the planet
  views only handle craft orbiting the planet) and a scale that fits both
  the Moon (384,000 km) and L1/L2 (1.5 million km).
- **Small solar-orbit probes:** not added yet; they're the backlog offered
  earlier as "the 13 small deep-space probes". Luna 1, Pioneer 4 and Ranger
  3 sat in the lunar group because their target was the Moon, but all three
  missed it or flew past into solar orbit, so they belong here.
- **Nothing to draw:** craft lost before or just after leaving Earth's
  neighbourhood. Under the last-contact rule they'd disappear before
  appearing in the Solar System view. They stay in the mission list.

## Scope changes in this pass

- **Ranger 3** → in scope. Wikipedia lists it as a launch failure, but the
  craft missed the Moon by 36,793 km and entered solar orbit (Siddiqi p. 26).
- **Explorer 33** → out of scope (Earth orbit). It couldn't enter lunar orbit
  and stayed in a 449,174 × 30,550 km Earth orbit (Siddiqi).
- **Chimera-1** → out of scope (Earth orbit). A space tug that rode IM-2's
  trans-lunar trajectory to test a lunar-flyby route to geosynchronous
  orbit; communication failed.
- **Watch list:** nothing launched in 2026 is missing. Chang'e 7, Griffin-1,
  IM-3 and Blue Moon MK1 slipped to 2027; PLATO and Blue Ghost Mission 2
  (with ESA's Lunar Pathfinder) aim for December 2026 at the earliest.
- **Sub-craft with their own paths**, listed under their parent mission and
  worth their own flights later: LICIACube (DART; Horizons -210,
  2022-09-12 to 2023-04-01), Hera's Milani and Juventas (deployed at
  Didymos).

## 1. Solar orbit, data available (9)

Statuses marked "verify" come from general knowledge and need a dated
source before they go in a flight file.

| Mission | Launch | Status | Data | Work | Note |
|---|---|---|---|---|---|
| [Luna 1 (E-1 No.4)](https://en.wikipedia.org/wiki/Luna_1) | 1959-01-02 | last contact 1959-01-05 | no Horizons; orbit about 0.98 × 1.32 AU (Wikipedia; to verify) | M | first craft to reach solar orbit; missed the Moon |
| [Pioneer 4](https://en.wikipedia.org/wiki/Pioneer_4) | 1959-03-03 | contact lost at 655,000 km, 1959-03-06 (Siddiqi) | no Horizons; lunar flyby date published | M | first US craft in solar orbit |
| [Ranger 3 (P-34)](https://en.wikipedia.org/wiki/Ranger_3) | 1962-01-26 | missed the Moon 1962-01-28; solar orbit | no Horizons; miss distance published | M | was listed as a launch failure; reclassified |
| [IKAROS](https://en.wikipedia.org/wiki/IKAROS) | 2010-05-20 | telemetry to 2013-09-12 (Siddiqi); later contacts to verify | no Horizons; Venus flyby date and distance published | M | first solar sail; dashed calculated orbit |
| [Shin'en 2](https://en.wikipedia.org/wiki/Shin%27en_2) | 2014-12-03 | signals into Dec 2014 (verify) | no Horizons; shares Hayabusa2's departure | M | amateur-radio probe |
| [DESPATCH](https://en.wikipedia.org/wiki/DESPATCH_%28spacecraft%29) | 2014-12-03 | still transmitting 2014-12-14 in a 0.7 × 1.3 AU orbit (Siddiqi); batteries ~7 days | no Horizons; orbit size from Siddiqi | M | art probe (ArtSat-2) |
| PROCYON | 2014-12-03 | contact lost 2016 (verify) | no Horizons; launched with Hayabusa2 | M | planned Earth swing-by failed (ion engine) |
| [BioSentinel](https://en.wikipedia.org/wiki/BioSentinel) | 2022-11-16 | status to verify | Horizons -70007, 2022–2027 | S | solar orbit after a lunar flyby |
| [Lunar Flashlight](https://en.wikipedia.org/wiki/Lunar_Flashlight) | 2022-12-11 | mission ended 2023-05 (verify) | Horizons -164, 2022–2037 | S | thruster failure; sent past the Moon into solar orbit |

## 2. Nothing to draw (7)

| Mission | Launch | Why |
|---|---|---|
| [CONTOUR](https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=2002-034A) | 2002-07-03 | broke apart during its Earth-departure burn (2002-08-15); contact was lost while it was still in Earth orbit, so there's nothing to draw beyond Earth orbit under the last-contact rule |
| [Shin'en](https://en.wikipedia.org/wiki/Shin%27en_%28spacecraft%29) | 2010-05-20 | beacon tracked only to 2010-05-31, 11 days after launch (Siddiqi), while still near Earth |
| [CuSP](https://en.wikipedia.org/wiki/CubeSat_for_Solar_Particles) | 2022-11-16 | failed after deployment (NSSDCA: failure); how long it was in contact is still to check |
| [LunIR](https://en.wikipedia.org/wiki/LunIR) | 2022-11-16 | spacecraft failure after deployment |
| [Team Miles](https://en.wikipedia.org/wiki/Team_Miles) | 2022-11-16 | sources conflict (NSSDCA: failure; Wikipedia's Moon list: success); to check before deciding |
| [NEA Scout](https://en.wikipedia.org/wiki/Near-Earth_Asteroid_Scout) | 2022-11-16 | never contacted after deployment |
| [Odin](https://en.wikipedia.org/wiki/AstroForge) | 2025-02-27 | lost shortly after deployment (Horizons -10001001 has a predicted path to 2026-03) |

## 3. Sun-Earth L1 and L2 (15)

All S to add as list entries (launch, transfer, a stay at the point, end of
mission); they stay hidden in the Solar System view while at the point.
Craft moved to solar orbit at the end (WMAP, Herschel, Planck, Gaia) were
no longer in contact, so nothing is drawn after that. Statuses are from
general knowledge as of mid-2026, not yet checked against a dated source;
confirm each when it is added, as with operatingAsOf.

| Mission | Launch | Status | Data |
|---|---|---|---|
| [WIND](https://en.wikipedia.org/wiki/WIND_%28spacecraft%29) | 1994-11-01 | operating | Horizons -8, 1994–2027 |
| [SOHO](https://en.wikipedia.org/wiki/Solar_and_Heliospheric_Observatory) | 1995-12-02 | operating | Horizons -21, 1995–2026 |
| [ACE](https://en.wikipedia.org/wiki/Advanced_Composition_Explorer) | 1997-08-25 | operating | Horizons -92, 1997– |
| [WMAP](https://en.wikipedia.org/wiki/WMAP) | 2001-06-30 | ended 2010; moved to solar orbit | Horizons -165, 2001–2009 |
| [Herschel](https://en.wikipedia.org/wiki/Herschel_Space_Observatory) | 2009-05-14 | ended 2013; moved to solar orbit | Horizons -486, 2009–2049 |
| [Planck](https://en.wikipedia.org/wiki/Planck_%28spacecraft%29) | 2009-05-14 | ended 2013; moved to solar orbit | Horizons -489, 2009–2049 |
| [Gaia](https://en.wikipedia.org/wiki/Gaia_%28spacecraft%29) | 2013-12-19 | retired 2025-03-27; moved to solar orbit | Horizons -139479, 2013– |
| [DSCOVR](https://en.wikipedia.org/wiki/Deep_Space_Climate_Observatory) | 2015-02-11 | status to verify | Horizons -78, 2015–2026 |
| [LISA Pathfinder](https://en.wikipedia.org/wiki/LISA_Pathfinder) | 2015-12-03 | ended 2017-07-18 | Horizons -141043, 2015–2017 |
| [Spektr-RG](https://en.wikipedia.org/wiki/Spektr-RG) | 2019-07-13 | operating (ART-XC) | no Horizons (only Spektr-R, a different craft) |
| [James Webb Space Telescope](https://en.wikipedia.org/wiki/James_Webb_Space_Telescope) | 2021-12-25 | operating | Horizons -170, 2021–2031 |
| [Euclid](https://en.wikipedia.org/wiki/Euclid_%28spacecraft%29) | 2023-07-01 | operating | Horizons -680, 2023–2031 |
| [IMAP](https://en.wikipedia.org/wiki/Interstellar_Mapping_and_Acceleration_Probe) | 2025-09-24 | operating | Horizons -43, 2025–2026 |
| [SWFO-L1](https://en.wikipedia.org/wiki/Space_Weather_Follow_On-Lagrange_1) | 2025-09-24 | operating | Horizons -231, 2025–2028 |
| [Carruthers Geocorona Observatory](https://en.wikipedia.org/wiki/Carruthers_Geocorona_Observatory) | 2025-09-24 | operating | Horizons -171, 2025–2028 |

## 4. Moon (100)

All wait for the Earth-Moon system view. Data: 27 have a JPL Horizons
trajectory (listed); for the rest, Siddiqi's *Beyond Earth* (to 2016) gives
lunar orbit sizes, impact and landing times and sites, and agency pages
cover later missions. Rough cost once the view exists: S for Horizons-
tracked craft, S-M for the others with a batch tool that reads Siddiqi's
orbit figures and landing sites.

| Mission | Launch | Agency | Horizons |
|---|---|---|---|
| [Luna 2 (E-1A No.2)](https://en.wikipedia.org/wiki/Luna_2) | 1959-09-12 | OKB-1 | — |
| [Luna 3 (E-2A No.1)](https://en.wikipedia.org/wiki/Luna_3) | 1959-10-04 | OKB-1 | — |
| [Ranger 4 (P-35)](https://en.wikipedia.org/wiki/Ranger_4) | 1962-04-23 | NASA | — |
| [Ranger 5 (P-36)](https://en.wikipedia.org/wiki/Ranger_5) | 1962-10-18 | NASA | — |
| [Luna 4 (E-6 No.4)](https://en.wikipedia.org/wiki/Luna_4) | 1963-04-02 | OKB-1 | — |
| [Ranger 6 (P-54)](https://en.wikipedia.org/wiki/Ranger_6) | 1964-01-30 | NASA | — |
| [Ranger 7](https://en.wikipedia.org/wiki/Ranger_7) | 1964-07-28 | NASA | — |
| [Ranger 8](https://en.wikipedia.org/wiki/Ranger_8) | 1965-02-17 | NASA | — |
| [Ranger 9](https://en.wikipedia.org/wiki/Ranger_9) | 1965-03-21 | NASA | — |
| [Luna 5 (E-6 No.10)](https://en.wikipedia.org/wiki/Luna_5) | 1965-05-09 | Lavochkin | — |
| [Luna 6 (E-6 No.7)](https://en.wikipedia.org/wiki/Luna_6) | 1965-06-08 | Lavochkin | — |
| [Luna 7 (E-6 No.11)](https://en.wikipedia.org/wiki/Luna_7) | 1965-10-04 | Lavochkin | — |
| [Luna 8 (E-6 No.12)](https://en.wikipedia.org/wiki/Luna_8) | 1965-12-03 | Lavochkin | — |
| [Luna 9 (E-6 No.13)](https://en.wikipedia.org/wiki/Luna_9) | 1966-01-31 | Lavochkin | — |
| [Luna 10 (E-6S No.206)](https://en.wikipedia.org/wiki/Luna_10) | 1966-03-31 | Lavochkin | — |
| [Surveyor 1](https://en.wikipedia.org/wiki/Surveyor_1) | 1966-05-30 | NASA | — |
| [Lunar Orbiter 1](https://en.wikipedia.org/wiki/Lunar_Orbiter_1) | 1966-08-10 | NASA | — |
| [Luna 11 (E-6LF No.101)](https://en.wikipedia.org/wiki/Luna_11) | 1966-08-24 | Lavochkin | — |
| [Surveyor 2](https://en.wikipedia.org/wiki/Surveyor_2) | 1966-09-20 | NASA | -54054450 |
| [Luna 12 (E-6LF No.102)](https://en.wikipedia.org/wiki/Luna_12) | 1966-10-22 | Lavochkin | — |
| [Lunar Orbiter 2](https://en.wikipedia.org/wiki/Lunar_Orbiter_2) | 1966-11-06 | NASA | — |
| [Luna 13 (E-6M No.205)](https://en.wikipedia.org/wiki/Luna_13) | 1966-12-21 | Lavochkin | — |
| [Lunar Orbiter 3](https://en.wikipedia.org/wiki/Lunar_Orbiter_3) | 1967-02-05 | NASA | — |
| [Surveyor 3](https://en.wikipedia.org/wiki/Surveyor_3) | 1967-04-17 | NASA | — |
| [Lunar Orbiter 4](https://en.wikipedia.org/wiki/Lunar_Orbiter_4) | 1967-05-04 | NASA | — |
| [Surveyor 4](https://en.wikipedia.org/wiki/Surveyor_4) | 1967-07-14 | NASA | — |
| [Explorer 35 (AIMP-E)](https://en.wikipedia.org/wiki/Explorer_35) | 1967-07-19 | NASA | — |
| [Lunar Orbiter 5](https://en.wikipedia.org/wiki/Lunar_Orbiter_5) | 1967-08-01 | NASA | — |
| [Surveyor 5](https://en.wikipedia.org/wiki/Surveyor_5) | 1967-09-08 | NASA | — |
| [Surveyor 6](https://en.wikipedia.org/wiki/Surveyor_6) | 1967-11-07 | NASA | — |
| [Surveyor 7](https://en.wikipedia.org/wiki/Surveyor_7) | 1968-01-07 | NASA | — |
| [Luna 14 (E-6LS No.113)](https://en.wikipedia.org/wiki/Luna_14) | 1968-04-07 | Lavochkin | — |
| [Zond 5 (7K-L1 No.9L)](https://en.wikipedia.org/wiki/Zond_5) | 1968-09-14 | Lavochkin | — |
| [Zond 6 (7K-L1 No.12L)](https://en.wikipedia.org/wiki/Zond_6) | 1968-11-10 | Lavochkin | — |
| [Apollo 8](https://en.wikipedia.org/wiki/Apollo_8) | 1968-12-21 | NASA | -399080 |
| [Apollo 10](https://en.wikipedia.org/wiki/Apollo_10) | 1969-05-18 | NASA | -399100 |
| [Luna 15 (E-8-5 No.401)](https://en.wikipedia.org/wiki/Luna_15) | 1969-07-13 | Lavochkin | — |
| [Apollo 11](https://en.wikipedia.org/wiki/Apollo_11) | 1969-07-16 | NASA | -399101, -399110 |
| [Zond 7 (7K-L1 No.11L)](https://en.wikipedia.org/wiki/Zond_7) | 1969-08-07 | Lavochkin | — |
| [Apollo 12](https://en.wikipedia.org/wiki/Apollo_12) | 1969-11-14 | NASA | -399120 |
| [Apollo 13](https://en.wikipedia.org/wiki/Apollo_13) | 1970-04-11 | NASA | — |
| [Luna 16 (E-8-5 No.406)](https://en.wikipedia.org/wiki/Luna_16) | 1970-09-12 | Lavochkin | — |
| [Zond 8 (7K-L1 No.14L)](https://en.wikipedia.org/wiki/Zond_8) | 1970-10-20 | Lavochkin | — |
| [Luna 17 (E-8 No.203)](https://en.wikipedia.org/wiki/Luna_17) | 1970-11-10 | Lavochkin | — |
| [Apollo 14](https://en.wikipedia.org/wiki/Apollo_14) | 1971-01-31 | NASA | — |
| [Apollo 15](https://en.wikipedia.org/wiki/Apollo_15) | 1971-07-26 | NASA | — |
| [Luna 18 (E-8-5 No.407)](https://en.wikipedia.org/wiki/Luna_18) | 1971-09-02 | Lavochkin | — |
| [Luna 19 (E-8LS No.202)](https://en.wikipedia.org/wiki/Luna_19) | 1971-09-28 | Lavochkin | — |
| [Luna 20 (E-8-5 No.408)](https://en.wikipedia.org/wiki/Luna_20) | 1972-02-14 | Lavochkin | — |
| [Apollo 16](https://en.wikipedia.org/wiki/Apollo_16) | 1972-04-16 | NASA | — |
| [Apollo 17](https://en.wikipedia.org/wiki/Apollo_17) | 1972-12-07 | NASA | — |
| [Luna 21 (E-8 No.204)](https://en.wikipedia.org/wiki/Luna_21) | 1973-01-08 | Lavochkin | — |
| [Explorer 49 (RAE-B)](https://en.wikipedia.org/wiki/Explorer_49) | 1973-06-10 | NASA | — |
| [Luna 22 (E-8LS No.206)](https://en.wikipedia.org/wiki/Luna_22) | 1974-05-29 | Lavochkin | — |
| [Luna 23 (E-8-5M No.410)](https://en.wikipedia.org/wiki/Luna_23) | 1974-10-28 | Lavochkin | — |
| [Luna 24 (E-8-5M No.413)](https://en.wikipedia.org/wiki/Luna_24) | 1976-08-09 | Lavochkin | — |
| [Hiten (MUSES-A)](https://en.wikipedia.org/wiki/Hiten_%28spacecraft%29) | 1990-03-18 | ISAS | — |
| [Clementine (DSPSE)](https://en.wikipedia.org/wiki/Clementine_%28spacecraft%29) | 1994-01-25 | USAF/NASA | -40, -40000 |
| [Lunar Prospector (Discovery 3)](https://en.wikipedia.org/wiki/Lunar_Prospector) | 1998-01-07 | NASA | -25 |
| [SMART-1](https://en.wikipedia.org/wiki/SMART-1) | 2003-09-27 | ESA | — |
| [ARTEMIS](https://en.wikipedia.org/wiki/ARTEMIS) | 2007-02-17 | NASA | -192, -193 |
| [SELENE](https://en.wikipedia.org/wiki/SELENE) | 2007-09-14 | JAXA | -39 |
| [Chang'e 1](https://en.wikipedia.org/wiki/Chang%27e_1) | 2007-10-24 | CNSA | — |
| [Chandrayaan-1](https://en.wikipedia.org/wiki/Chandrayaan-1) | 2008-10-22 | ISRO | -86 |
| [Lunar Reconnaissance Orbiter](https://en.wikipedia.org/wiki/Lunar_Reconnaissance_Orbiter) | 2009-06-18 | NASA | -85 |
| [LCROSS](https://en.wikipedia.org/wiki/LCROSS) | 2009-06-18 | NASA | -18 |
| [GRAIL](https://en.wikipedia.org/wiki/Ebb_%28spacecraft%29) | 2011-09-10 | NASA | -176, -177, -181 |
| [LADEE](https://en.wikipedia.org/wiki/Lunar_Atmosphere_and_Dust_Environment_Explorer) | 2013-09-07 | NASA | -12 |
| [Chang'e 3](https://en.wikipedia.org/wiki/Chang%27e_3) | 2013-12-01 | CNSA | -139459 |
| [Chang'e 5-T1](https://en.wikipedia.org/wiki/Chang%27e_5-T1) | 2014-10-23 | CNSA | -78000 |
| [Longjiang-1](https://en.wikipedia.org/wiki/Chang%27e_4) | 2018-05-20 | CNSA | — |
| [Longjiang-2](https://en.wikipedia.org/wiki/Chang%27e_4) | 2018-05-20 | CNSA | — |
| [Queqiao](https://en.wikipedia.org/wiki/Queqiao_relay_satellite) | 2018-05-20 | CNSA | — |
| [Chang'e 4](https://en.wikipedia.org/wiki/Chang%27e_4) | 2018-12-07 | CNSA | -143846 |
| [Beresheet](https://en.wikipedia.org/wiki/Beresheet) | 2019-02-22 | SpaceIL | — |
| [Chandrayaan-2](https://en.wikipedia.org/wiki/Chandrayaan-2) | 2019-07-22 | ISRO | — |
| [Chang'e 5](https://en.wikipedia.org/wiki/Chang%27e_5) | 2020-11-23 | CNSA | — |
| [CAPSTONE](https://en.wikipedia.org/wiki/CAPSTONE_%28spacecraft%29) | 2022-06-28 | NASA | -1176 |
| [Danuri](https://en.wikipedia.org/wiki/Danuri) | 2022-08-04 | KARI | -155 |
| [ArgoMoon](https://en.wikipedia.org/wiki/ArgoMoon) | 2022-11-16 | ASI | — |
| [Artemis I](https://en.wikipedia.org/wiki/Artemis_I) | 2022-11-16 | NASA | -125, -1023 |
| [Lunar IceCube](https://en.wikipedia.org/wiki/Lunar_IceCube) | 2022-11-16 | NASA | — |
| [OMOTENASHI](https://en.wikipedia.org/wiki/OMOTENASHI) | 2022-11-16 | JAXA | -75 |
| [EQUULEUS](https://en.wikipedia.org/wiki/EQUULEUS) | 2022-11-16 | JAXA | -101 |
| [LunaH-Map](https://en.wikipedia.org/wiki/LunaH-Map) | 2022-11-16 | NASA | — |
| [Hakuto-R M1](https://en.wikipedia.org/wiki/Hakuto-R) | 2022-12-11 | ispace | — |
| [Chandrayaan-3](https://en.wikipedia.org/wiki/Chandrayaan-3) | 2023-07-14 | ISRO | -158 |
| [Luna 25](https://en.wikipedia.org/wiki/Luna_25) | 2023-08-10 | Roscosmos | — |
| [SLIM](https://en.wikipedia.org/wiki/Smart_Lander_for_Investigating_Moon) | 2023-09-06 | JAXA | -240 |
| [Peregrine Mission One](https://en.wikipedia.org/wiki/Peregrine_Mission_One) | 2024-01-08 | Astrobotic Technology | — |
| [IM-1](https://en.wikipedia.org/wiki/Intuitive_Machines_Nova-C) | 2024-02-15 | Intuitive Machines | — |
| DRO A/B | 2024-03-13 | CAS | — |
| [Queqiao-2](https://en.wikipedia.org/wiki/Queqiao-2) | 2024-03-20 | CNSA | — |
| [Chang'e 6](https://en.wikipedia.org/wiki/Chang%27e_6) | 2024-05-03 | CNSA | — |
| [ICUBE-Q](https://en.wikipedia.org/wiki/ICUBE-Q) | 2024-05-03 | SUPARCO | — |
| [Hakuto-R Mission 2](https://en.wikipedia.org/wiki/Hakuto) | 2025-01-15 | ispace | — |
| [Blue Ghost M1](https://en.wikipedia.org/wiki/Blue_Ghost_M1) | 2025-01-15 | Firefly Aerospace | -162719 |
| [IM-2](https://en.wikipedia.org/wiki/Intuitive_Machines_Nova-C) | 2025-02-27 | Intuitive Machines | — |
| [Lunar Trailblazer](https://en.wikipedia.org/wiki/Lunar_Trailblazer) | 2025-02-27 | NASA | -242 |
| [Artemis II](https://en.wikipedia.org/wiki/Orion_%28spacecraft%29) | 2026-04-01 | NASA | -1024 |

## Mapped since this list

| Mission | Launch | Flight | Added | Path |
|---|---|---|---|---|
| [Spitzer Space Telescope](https://en.wikipedia.org/wiki/Spitzer_Space_Telescope) | 2003-08-25 | `spitzer` | 2026-12-11 | Horizons -79, solid to the final safe mode 2020-01-30 22:30 UTC |
| [Kepler](https://en.wikipedia.org/wiki/Kepler_space_telescope) | 2009-03-07 | `kepler` | 2026-12-11 | Horizons -227, solid to 2018-10-30, dashed (Horizons prediction) to the final commands 2018-11-15 |
| [MarCO-A](https://en.wikipedia.org/wiki/Mars_Cube_One) | 2018-05-05 | `marco_a` | 2026-12-11 | Horizons -65, solid to last contact 2019-01-04 (NASA) |
| [MarCO-B](https://en.wikipedia.org/wiki/Mars_Cube_One) | 2018-05-05 | `marco_b` | 2026-12-11 | Horizons -66, solid to 2018-11-24, dashed (Horizons planning prediction) through the Mars flyby to last contact 2018-12-29 (NASA) |

## Sources

- Mission list: `data/catalog/missions.json` and `sources.html` (NSSDCA,
  Siddiqi, JPL Horizons, Wikipedia).
- JPL Horizons API, spacecraft coverage queried 2026-11-29:
  https://ssd.jpl.nasa.gov/horizons/
- A. A. Siddiqi, *Beyond Earth* (NASA SP-2018-4041):
  https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf
- 2026 launches: Wikipedia, Chang'e 7 (https://en.wikipedia.org/wiki/Chang'e_7),
  Griffin Mission One (https://en.wikipedia.org/wiki/Griffin_Mission_One),
  Blue Ghost Mission 2 (https://en.wikipedia.org/wiki/Blue_Ghost_Mission_2),
  2027 in spaceflight (https://en.wikipedia.org/wiki/2027_in_spaceflight);
  NASASpaceFlight, 2026 preview
  (https://www.nasaspaceflight.com/2026/01/space-science-2026-preview/).
