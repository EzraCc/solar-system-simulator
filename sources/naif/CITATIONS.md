# NAIF satellite-ephemeris headers

Comment (`.cmt`) files of JPL's satellite ephemerides, from NAIF's
generic kernels. Git-ignored except this file. Each header's "Satellite
Ephemeris File Summary" lists the constants of that integration: moon and
planet GMs, the planet's zonal harmonics and radius, its pole (RA, Dec,
rates, nutation series), the moons' J2/C22, Love numbers and tidal lags.
These are the ephemerides behind the Horizons moon states we hold
(`data/bodies/moon_fixes.json`, `moons[*].horizons.ephemeris`).

Used by `tools/check_nbody_systems.py` (report: `docs/fit-reports/nbody-systems.md`).

| File | Ephemeris | Source URL | Accessed |
|---|---|---|---|
| `mar099.cmt` | MAR099 (Mars: Phobos, Deimos) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/mar099.cmt | 2026-12-16 |
| `jup365.cmt` | JUP365 (Jupiter: Galilean and inner moons) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/jup365.cmt | 2026-12-16 |
| `sat441.cmt` | SAT441 (Saturn: major moons) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/sat441.cmt | 2026-12-16 |
| `ura184_part-1.cmt` | URA184 merged (URA182 for the five major moons) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/ura184_part-1.cmt | 2026-12-16 |
| `nep098_part-1.cmt` | NEP098 (Neptune: Triton, Nereid, inner moons) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/nep098_part-1.cmt | 2026-12-16 |
| `plu060.cmt` | PLU060 (Pluto: Charon, Nix, Hydra, Kerberos, Styx) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/plu060.cmt | 2026-12-16 |

Producer: JPL Solar System Dynamics (satellite ephemerides); distributed by
NAIF. Per-file authorship isn't stated in the headers' summaries.

# Mission trajectory files behind Horizons records

Fetched by `tools/fetch_trajectory_files.py <craft>` into `sources/naif/<craft>/`; every file's address, size,
SHA-256 and access date is in `data/horizons-check/<craft>/files.json`. Used by `tools/horizons_data_check.py`.

| Folder | What | Producer | Source URL | Accessed |
|---|---|---|---|---|
| `stereo_a/` | STEREO-A trajectory files, 2006-10-26 to 2027-04-02 (39 that Horizons' -234 record lists, and one more) | NASA Goddard flight dynamics ("FDF STEREO Team" in the files); published by the STEREO Science Center | https://sohoftp.nascom.nasa.gov/solarsoft/stereo/gen/data/spice/ (`depm/ahead/`, `epm/ahead/`) | 2026-12-23 |
| `generic/de440s.bsp` | DE440 positions of the Sun, planets and Moon, 1849-2150 | JPL (Park, Folkner, Williams & Boggs 2021, AJ 161, 105) | https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp | 2026-12-23 |
| `stereo_b/` | STEREO-B trajectory files, 2006-10-26 to 2016-09-12 (9 behind Horizons' -235 record, and three more) | NASA Goddard flight dynamics; published by the STEREO Science Center | https://sohoftp.nascom.nasa.gov/solarsoft/stereo/gen/data/spice/ (`depm/behind/`, `epm/behind/`) | 2026-12-23 |
| `lucy/` | Lucy trajectory, 2021-10-16 to 2033-03-13 (the file Horizons' -49 record names) | Lucy navigation team; archived by NAIF (PDS4 Lucy SPICE archive) | https://naif.jpl.nasa.gov/pub/naif/pds/pds4/lucy/lucy_spice/spice_kernels/spk/ | 2026-12-23 |
| `bepicolombo/` | BepiColombo MPO trajectory, 2018-10-20 to 2027-04-11 (the file Horizons' -121 record names) | ESA flight dynamics (ESOC); converted and published by the ESA SPICE Service | https://spiftp.esac.esa.int/data/SPICE/BEPICOLOMBO/kernels/spk/ | 2026-12-23 |
| `psp/` | Parker Solar Probe: the reference trajectory Horizons' -96 record names to 2025-06-25, and the mission's reconstructions of 2024-07 to 2026-09 | Johns Hopkins APL (reference trajectory: Yanping Guo, in the file) and the navigation team; published by NASA's Space Physics Data Facility | https://spdf.gsfc.nasa.gov/pub/data/psp/ephemeris/spice/ | 2026-12-23 |
| `generic/de430s.bsp` | DE430 planet positions, 1994-2034 (used by Lucy's and Parker's navigation) | JPL | https://naif.jpl.nasa.gov/pub/naif/LUCY/kernels/spk/de430s.bsp | 2026-12-23 |
| `generic/de432s.bsp` | DE432 planet positions (shipped with BepiColombo's files) | JPL; copy of the ESA SPICE Service | https://spiftp.esac.esa.int/data/SPICE/BEPICOLOMBO/kernels/spk/de432s.bsp | 2026-12-23 |
