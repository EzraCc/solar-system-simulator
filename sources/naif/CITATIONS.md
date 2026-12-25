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
| `psyche/` | Psyche trajectory, 2023-10-13 to 2029-02-27: the 16 files Horizons' -255 record lists, and one later prediction to compare | Psyche navigation team (JPL); published by NAIF | https://naif.jpl.nasa.gov/pub/naif/PSYCHE/kernels/spk/ | 2026-12-23 |
| `dawn/` | Dawn trajectory, 2007-09-27 to 2018-10-31 reconstructed, and the Ceres prediction to 2043 | Dawn navigation team (JPL); archived by NAIF (PDS3 Dawn SPICE archive), two files from NAIF's DAWN folder | https://naif.jpl.nasa.gov/pub/naif/pds/data/dawn-m_a-spice-6-v1.0/dawnsp_1000/data/spk/ and https://naif.jpl.nasa.gov/pub/naif/DAWN/kernels/spk/ | 2026-12-23 |
| `generic/de421.bsp` | DE421 planet positions (most of Dawn's navigation) | JPL (Folkner, Williams & Boggs 2009, IPN Progress Report 42-178) | https://naif.jpl.nasa.gov/pub/naif/pds/data/dawn-m_a-spice-6-v1.0/dawnsp_1000/data/spk/de421.bsp | 2026-12-23 |
| `generic/de405s.bsp` | DE405 planet positions (Dawn's files delivered 2008-12-18) | JPL | https://naif.jpl.nasa.gov/pub/naif/DAWN/kernels/spk/de405s.bsp | 2026-12-23 |
| `generic/sb_vesta_grv_221108.bsp`, `generic/sb_ceres_grv_171219.bsp` | Vesta's and Ceres's paths | JPL (Dawn gravity team); Dawn SPICE archive | https://naif.jpl.nasa.gov/pub/naif/pds/data/dawn-m_a-spice-6-v1.0/dawnsp_1000/data/spk/ | 2026-12-23 |
| `new_horizons/` | New Horizons: the navigation team's reconstructions of 2006-01-19 to 2025-04-18 and the files behind Horizons' -98 record that are public | KinetX Aerospace (navigation) for Johns Hopkins APL; archived by NAIF (PDS New Horizons SPICE archive, NH-J/P/SS-SPICE-6-V1.0) | https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/nhsp_1000/data/spk/ | 2026-12-23 |
| `generic/nh_de433_od161.bsp`, `generic/de413.bsp` | DE433 and DE413 planet positions, as used by New Horizons' navigation | JPL; the same archive | https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/nhsp_1000/data/spk/ | 2026-12-23 |
| `generic/jup365.bsp` | JUP365: Jupiter and its moons, 2000-2100 | JPL Solar System Dynamics; the same archive | https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/nhsp_1000/data/spk/ | 2026-12-23 |
| `generic/nh_plu047_od122.bsp` | PLU047 with navigation solution OD122: Pluto and its moons, 2013-2019 | JPL and KinetX; the same archive | https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/nhsp_1000/data/spk/ | 2026-12-23 |
| `osiris_rex/` | OSIRIS-REx / OSIRIS-APEX trajectory, 2016-09-08 to 2030-03-22: the public files behind Horizons' -64 record, one it leaves out, and two reconstructions to compare | KinetX Aerospace (navigation) with NASA Goddard; published and archived by NAIF | https://naif.jpl.nasa.gov/pub/naif/ORX/kernels/spk/ and https://naif.jpl.nasa.gov/pub/naif/pds/pds4/orex/orex_spice/spice_kernels/spk/ | 2026-12-23 |
| `generic/de424.bsp`, `generic/sb-101955-118.bsp`, `generic/sb-99942-220.bsp` | DE424 planet positions; orbits of Bennu (solution 118) and Apophis (solution 220) | JPL Solar System Dynamics; published with the OSIRIS-REx files by NAIF | addresses in `data/horizons-check/osiris_rex/files.json` | 2026-12-23 |
| `hayabusa2/` | Hayabusa2 trajectory, 2014-12-03 to 2023-09-05 reconstructed (8 files), and positions of Hayabusa2 and Ryugu around the stay there | ISAS orbit determination group and Hayabusa2 project, JAXA; archived by NAIF (PDS4 Hayabusa2 SPICE archive) | https://naif.jpl.nasa.gov/pub/naif/pds/pds4/hyb2/hyb2_spice/spice_kernels/spk/ | 2026-12-24 |
| `deep_space_1/` | Deep Space 1 trajectory, 1998-10-24 to 2003-12-30 (radio navigation, the file behind Horizons' -30 record), and the optical navigation paths and target orbits at Braille and Borrelly | Deep Space 1 navigation teams (JPL: B. Kennedy, S. Bhaskaran); archived by NAIF (DS1-A/C-SPICE-6-V1.0) | https://naif.jpl.nasa.gov/pub/naif/pds/data/ds1-a_c-spice-6-v1.0/ds1sp_1000/data/spk/ | 2026-12-25 |
