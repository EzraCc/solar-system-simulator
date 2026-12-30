# JPL Horizons data archive

Raw responses from the JPL Horizons system, kept locally so we never ask
Horizons twice for the same thing. The data files are git-ignored (only
this file is tracked). Every tool reads and writes here through
`tools/source_store.py` (`horizons_dir("<tool>")`), from any git
worktree.

## Citation

Data: JPL Horizons On-Line Ephemeris System, Solar System Dynamics
Group, Jet Propulsion Laboratory, California Institute of Technology,
https://ssd.jpl.nasa.gov/horizons/ (API:
https://ssd.jpl.nasa.gov/api/horizons.api). Reference: J. D. Giorgini
et al., "JPL's On-Line Solar System Data Service", *Bulletin of the
American Astronomical Society* 28(3), 1158 (1996). Planet and moon
states come from the JPL ephemerides Horizons serves (DE440/DE441 and
the satellite solutions); craft states from the JPL navigation
solutions loaded into Horizons. `fit_belt_rings/` also holds the DE440
header file and a JPL Small-Body Database (SBDB) query, same group.

## Policy (user, 2026-12-16)

- Don't poll Horizons again for data we hold. The archive is the
  source; reruns read from it.
- Fetch only for **active craft** (days since the last pull) and **new
  craft**, and only add files. Never overwrite or delete archived
  responses; a corrected solution is a new file beside the old one.
- After any fetch, refresh the table below:
  `tools/.venv/bin/python tools/source_store.py --citations`.

## Access dates

Each response is written once, when fetched, so a file's write time is
its access date. Per-folder first and last access:

<!-- access-table:start -->
Table rebuilt 2026-12-30 by `tools/source_store.py --citations` (dates are file write times, UTC).

| Folder | Written by | Files | Size | First accessed | Last accessed |
|---|---|---:|---:|---|---|
| `arc_fit/` | ? | 855 | 284.1 MB | 2026-12-19 | 2026-12-26 |
| `bepicolombo_audit/` | ? | 11 | 0.1 MB | 2026-12-20 | 2026-12-22 |
| `build_heliosphere_path/` | build_heliosphere_path.py (outer-craft vectors) | 5 | 0.2 MB | 2026-11-28 | 2026-11-29 |
| `build_solar_orbit/` | build_solar_orbit.py, build_solar_orbit_h.py (heliocentric craft) | 9 | 0.0 MB | 2026-11-27 | 2026-11-29 |
| `build_voyager/` | build_voyager.py (Voyager 1/2 vectors) | 163 | 5.7 MB | 2026-11-28 | 2026-11-28 |
| `check_horizons/` | check_horizons.py, build_planet_tour.py, build_orbit_phases.py (JSON, keyed by query hash) | 77489 | 6749.7 MB | 2026-11-17 | 2026-12-30 |
| `event_points/` | ? | 567 | 100.3 MB | 2026-12-19 | 2026-12-25 |
| `extend_path/` | extend_path.py (vector tables past a path's end) | 94 | 80.3 MB | 2026-11-29 | 2026-11-29 |
| `fit_belt_rings/` | fit_belt_rings.py (asteroid elements for the belt rings) | 2 | 0.6 MB | 2026-12-14 | 2026-12-14 |
| `fit_horizons_path/` | fit_horizons_path.py (vector tables for flight path fits) | 4123 | 3389.5 MB | 2026-12-11 | 2026-12-29 |
| `fit_small_body_fixes/` | ? | 300 | 40.5 MB | 2026-12-19 | 2026-12-28 |
| `moon_passes/` | moon_passes.py (lunar flyby passes) | 0 | 0.0 MB | - | - |
| `object_pages/` | ? | 1 | 0.0 MB | 2026-12-27 | 2026-12-27 |
| `pull_horizons_psp/` | ? | 149 | 14.7 MB | 2026-12-20 | 2026-12-22 |
<!-- access-table:end -->

Before 2026-12-16 these folders were `tools/.horizons_cache/` and
`tools/.cache/{horizons,extend,voyager,belt,heliosphere,solar_orbit}/`;
they were moved, not re-fetched, so the dates are the original ones.
