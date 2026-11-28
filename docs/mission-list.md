# Mission list

**Status:** list built 2026-11-28 from four sources, all years. The list
is checked for completeness only. Dates, times and mission details will
be audited separately.

- **Data:** `data/catalog/missions.json`, built by
  `tools/build_mission_list.py`.
- **Page:** `sources.html`. Opened from the simulator's Flights list
  ("Mission list and sources") and from each flight's info panel.
  It shows every mission with a link to each source that lists it, so a
  reader can check where a mission comes from.

This replaces `docs/post-1988-missions.md` and `docs/pre-1988-missions.md`.
The 1988 split was arbitrary, from the first pass, and is gone.

## Scope (maintainer, 2026-11-28)

**In scope:**
- Every mission that left Earth orbit, or tried to, from 1958 on.
- Destinations: planets, moons (our Moon included), small bodies, the
  Sun, and the Sun–Earth and Earth–Moon Lagrange points.

**Out of scope:**
- Earth-orbit missions. There are too many, and NSSDCA's chronology alone
  lists hundreds.

**No date cutoff.**

Each mission in the list has one of these statuses:

| Status | Meaning | Count |
|---|---|---|
| `in` | In scope. Mapped in the simulator when it has app `flights`. | 249 (113 mapped, 136 not yet) |
| `no-escape` | Launched but never left Earth orbit: a launch failure, or stranded in parking orbit. Listed for completeness; there's no path to draw. | 68 |
| `earth-orbit` | An Earth-orbit mission that one of the sources lists, e.g. Geotail, TESS, IUE, or Surveyor mass-model tests. Out of scope. | 13 |

Counts are from the 2026-11-28 build. The page shows the live numbers.

## Sources

### Definitive

| Source | Covers | Limits |
|---|---|---|
| **NASA NSSDCA, Chronology of Lunar and Planetary Exploration**: page https://nssdc.gsfc.nasa.gov/planetary/chrono.html, data file https://nssdc.gsfc.nasa.gov/planetary/chronology.xml | Lunar and planetary launches from 1957, each linked to its NSSDCA record | Lists many Earth-orbit flights too (ISS, Shuttle); the builder filters them out. Leaves out most solar and astronomy craft. Some statuses and targets are wrong (see Discrepancies). |
| **A. A. Siddiqi, *Beyond Earth: A Chronicle of Deep Space Exploration, 1958–2016*** (NASA SP-2018-4041), https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf | All 245 missions beyond Earth orbit from 1958 to 2016, attempted or flown, one entry each | **Ends in 2016.** Combines some missions into one entry (Mars Polar Lander with Deep Space 2, Hiten with Hagoromo, STEREO A and B). |

### Cross-check

| Source | Covers | Limits |
|---|---|---|
| **JPL Horizons spacecraft list** (`COMMAND='MB'` on https://ssd.jpl.nasa.gov/api/horizons.api) | Craft JPL has a trajectory for, with COSPAR IDs | Most Soviet and older craft are absent. Some craft Horizons does track (IMAP -43, Webb -170, Spitzer -79) are missing from the list itself. Includes many Earth satellites. |
| **Wikipedia, "List of Solar System probes"** and **"List of missions to the Moon"** (MediaWiki API) | Organised by target; includes recent and private missions | Not authoritative; used to catch omissions. The per-target tables date encounters rather than launches, and some rows lack COSPAR IDs. |

## How the list is built

`tools/build_mission_list.py` fetches the four sources once and caches
them in `tools/.cache/missionlist/` (gitignored). Then it:

1. **Merges by COSPAR ID** (international designator). One launch is one
   mission, except the rideshares in its `SPLIT` table, e.g. LRO and
   LCROSS, the Artemis I cubesats, and IMAP with SWFO-L1 and Carruthers.
2. **Matches records without a COSPAR ID** by launch date (within a day)
   and name. Rare words count for more than common ones ("IKAROS" against
   "Luna"). This covers Siddiqi, the Moon list and launch failures.
3. **Classifies scope** from the sources' own words, such as "failed to
   reach Earth orbit" or "never left parking orbit". Launch failures
   before 1990 that NSSDCA catalogues without an international designator
   count as `no-escape`.
4. **Applies reviewed fixes**, each with its reason:
   - `ALIAS`: records the automatic match gets wrong.
   - `SCOPE`: reviewed scope calls.
   - `TARGET`: destinations where the per-target tables mislead.
   - `KNOWN_DISCREPANCIES`: source errors found by hand.
5. **Maps app flights** (`data/flights/manifest.json`) through
   `check_nssdca.py`'s COSPAR IDs, then by date and name. `APP_IDS` holds
   the exceptions. All 113 flights match.

Rebuild:

```
tools/.venv/bin/python tools/build_mission_list.py --report    # cached sources
tools/.venv/bin/python tools/build_mission_list.py --refresh   # refetch first
```

`--report` prints:
- unmatched app flights;
- Horizons craft that matched nothing (mostly Earth satellites);
- in-scope missions that only NSSDCA or Siddiqi lists, which are the
  ones most likely to be Earth-orbit.

Review those after a refresh, before committing the rebuilt JSON. A
refresh belongs with the regular data pull (`docs/data-pulls.md`).

## In scope, not mapped yet (136)

### Planets, small bodies and deep space (13)

| Mission | Launch | Agency | Destination |
|---|---|---|---|
| CONTOUR | 2002 | APL | Comet Encke. Broke apart during its Earth-departure burn; Horizons tracks three fragments. |
| IKAROS | 2010 | JAXA | Venus flyby, solar sail |
| Shin'en (UNITEC-1) | 2010 | UNISEC | Venus flyby |
| Shin'en 2 | 2014 | Kyushu Inst. of Technology | Solar orbit |
| DESPATCH (ArtSat-2) | 2014 | Tama Art University | Solar orbit |
| PROCYON | 2014 | Univ. of Tokyo / JAXA | Asteroid flyby (abandoned) |
| MarCO-A, MarCO-B | 2018 | NASA JPL | Mars flyby (relayed InSight's landing) |
| CuSP | 2022 | NASA | Solar orbit (Artemis I cubesat) |
| Team Miles | 2022 | Fluid & Reason | Solar orbit (Artemis I cubesat) |
| BioSentinel | 2022 | NASA | Solar orbit (Artemis I cubesat) |
| NEA Scout | 2022 | NASA | Asteroid 2020 GE (planned flyby; never contacted) |
| Odin (Brokkr-2) | 2025 | AstroForge | Asteroid 2022 OB5 (planned flyby) |

LICIACube (2021) is listed with DART, which carried and released it. It
could become its own flight.

### Sun–Earth Lagrange points and Earth-trailing orbits (19)

Wind, SOHO, ACE, WMAP, Spitzer, Kepler, Herschel, Planck, Gaia, DSCOVR,
LISA Pathfinder, Spektr-RG, Webb, Euclid, IMAP, SWFO-L1, Carruthers, and
the Chang'e 5 and Chang'e 6 orbiters, which went on to L1 and L2 after
their lunar sample missions.

The simulator already has Genesis, Aditya-L1 and Roman at L1 and L2. At
the Solar System view's scale, L1 and L2 (0.01 AU from Earth) sit on top
of Earth. These missions need an Earth–Moon view to show their orbits.

### The Moon (104)

Every lunar mission that left Earth orbit:
- Luna, Ranger, Surveyor, Lunar Orbiter and Zond;
- Apollo 8 and 10–17, and Artemis I and II;
- Explorer 33, 35 and 49;
- every lunar mission since 1990, including CLPS landers, cubesats, and
  Earth–Moon Lagrange-point missions (Hiten, ARTEMIS P1/P2, Chang'e 5-T1,
  Queqiao, EQUULEUS, CAPSTONE).

The `sources.html` "Moon" filter lists them all. Like the Lagrange-point
group, they need the Earth–Moon system view, which is deferred
(`docs/TODO.md`).

## Not counted

- **Carried craft** are listed under the mission that carried them, not
  as missions of their own. Examples: Huygens, Philae, Beagle 2, Galileo
  Probe, Venera and Vega landers, Apollo lunar modules and subsatellites,
  Hagoromo, Okina and Ouna, Jinchan, and the Hera cubesats. Their names
  appear in the row's details.
- **Not launched yet:** the builder lists only what a source dates. Watch
  for Dragonfly, VERITAS, DAVINCI, EnVision, ExoMars Rosalind Franklin,
  DESTINY+, Mangalyaan-2, Shukrayaan, Tianwen-3 and Tianwen-4, from
  NSSDCA's "in development" entries and the phase-1 catalog.
- **The phase-1 catalog** (`data/catalog/interplanetary_missions.json`, 44
  first-pass entries) is superseded by `missions.json`. It's kept for
  history.

## Discrepancies between sources

The page shows these too, from `missions.json`'s `discrepancies` list:

- **Siddiqi** gives Helios 1's launch as 10 November 1974, in both its
  entry and its data table. NSSDCA and the other sources give 10
  December 1974.
- **Wikipedia's Moon list** gives Luna 11's launch as 21 August 1966.
  NSSDCA and Siddiqi give 24 August 1966.
- **Wikipedia's probe list** gives ISEE-3 the COSPAR ID of Helios B
  (1976-003A). ISEE-3's is 1978-079A.
- **NSSDCA's chronology:**
  - It leaves out most solar and astronomy craft (Ulysses, SOHO, ACE,
    Wind, STEREO, Parker Solar Probe, Solar Orbiter, Aditya-L1, Roman),
    and also Deep Space 1.
  - It lists MMX as "TBD / In development"; MMX launched 2026-10-19.
  - It marks Mars Express, Hayabusa and Genesis "Failure".
  - It gives Cassini's target as "Earth", Voyager 1's as "Energetic
    Particles" and Galileo's as "Jovian Atmosphere".
  - It has entries for missions that never flew under that name (Mars 94,
    which flew as Mars 96) or never flew at all (CRAF).
- **Horizons' spacecraft list** leaves out IMAP, Webb and Spitzer, though
  Horizons tracks them. Search for a craft by name before deciding
  Horizons lacks it.
- **Siddiqi** combines some missions into one entry (above).
- **Venera 1965A** (26 November 1965): NSSDCA and Wikipedia list a launch
  failure; Siddiqi has no entry for that date. Listed as `no-escape`.

## Not yet verified

These fields come straight from the sources and haven't been checked:
- agency and destination wording;
- the fate notes Wikipedia gives;
- each source's launch date. `launch` takes NSSDCA's date first, then
  Siddiqi's, then the Moon list's. For Wikipedia-only missions it may be
  an encounter date.

Scope calls were reviewed by hand for every mission that only NSSDCA or
Siddiqi lists. Calls the source wording made automatically weren't
reviewed one by one.
