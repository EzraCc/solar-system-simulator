# Local files: what isn't in git, and how to get it

Some checks and tools read large files that we don't keep in git. This page says what they are, where to download them, and where
they go. Everything is public and free, with no account needed. Paths are in the main checkout; git worktrees use the same copies
(`tools/source_store.py`). Set `SS_SOURCES_DIR` to keep `sources/` somewhere else.

The app needs none of this.

| What | Where it goes | Size | How to get it |
|---|---|---|---|
| **GMAT R2025a**, NASA Goddard's mission tool | `tools/.cache/gmat/` | 0.7 GB | below |
| **JPL's planet positions** (`de440s.bsp`) and **Jupiter's moons** (`jup365.bsp`) | `sources/naif/generic/` | 0.2 GB | `fetch_trajectory_files.py new_horizons` |
| **Missions' trajectory files**, the ones JPL Horizons is built from | `sources/naif/<craft>/` | 0.05 to 1.2 GB a craft | `fetch_trajectory_files.py <craft>` |
| **JPL Horizons' answers** | `sources/horizons/` | about 10 GB in ours | the tools ask for what they lack, below |
| **Reports and papers we cite** | `sources/pdfs/` | | links in [its list](../sources/pdfs/CITATIONS.md); no check needs them |

## Python, once

    python3 -m venv tools/.venv
    tools/.venv/bin/pip install -r tools/requirements.txt
    tools/.venv/bin/python -m playwright install chromium

## Trajectory files

    tools/.venv/bin/python tools/fetch_trajectory_files.py lucy             # download what is missing, then check all
    tools/.venv/bin/python tools/fetch_trajectory_files.py lucy --verify    # check only, no network

Each craft's list, `data/horizons-check/<craft>/files.json`, holds every file's address, size, and SHA-256 checksum. A file that
changed at its source is reported and set aside, never used. Craft with a list: the folders in
[data/horizons-check](../data/horizons-check/). Who made each file: [sources/naif/CITATIONS.md](../sources/naif/CITATIONS.md).

## GMAT (Linux)

    mkdir -p tools/.cache/gmat
    curl -L -o /tmp/gmat.tar.gz https://sourceforge.net/projects/gmat/files/GMAT/GMAT-R2025a/gmat-ubuntu-x64-R2025a.tar.gz/download
    md5sum /tmp/gmat.tar.gz        # cf384d6cba58aeb3ec9250c5948f53ff
    tar xzf /tmp/gmat.tar.gz -C tools/.cache/gmat

That gives `tools/.cache/gmat/GMAT/R2025a/bin/GmatConsole`. To keep it elsewhere, or on Windows or a Mac (not tried here), set
`GMAT_HOME` to the folder that holds `bin/`. Messages about missing Python and Matlab libraries when it starts are harmless.

## Horizons' answers

There is no single download. A tool that needs an answer from https://ssd.jpl.nasa.gov/horizons/ looks in `sources/horizons/`
first, asks JPL only if it isn't there, one request at a time, and keeps it. So a first run is slow and a second needs no
network. The rules are in [sources/horizons/CITATIONS.md](../sources/horizons/CITATIONS.md): never ask again for what is held.

- `check_planets_horizons.py` gets the planets and moons, 1955 to 2040.
- `check_earth_moon_coasts.py` gets STEREO-A, Earth, and the Moon for 2006-2007. `check_all.py` skips it until
  `sources/horizons/fit_horizons_path/` exists, so run it once by itself.
- `pull_horizons.py <craft>` gets one craft.

JPL updates some craft's paths, so an answer fetched today can differ from ours; the dates of ours are in the same list.

## What needs what

| Tool or check | Needs | Without it |
|---|---|---|
| `check_engine_gmat.py` | GMAT, `de440s.bsp`, `jup365.bsp` | runs against GMAT's kept answers, and says so |
| `gmat_run.py` (new comparison flights), `physics_gaps.py`, `build_gravity_fields.py` | GMAT, both files above, and the files of lucy, psp, osiris_rex, bepicolombo, new_horizons, and psyche | stops |
| `check_body_data.py` | both files above and Horizons' answers | skipped by `check_all.py`; by itself it checks only what is held |
| `check_earth_moon_coasts.py` | Horizons' answers | fetches them |
| `check_asteroid_gravity.py` | the files of dawn | skipped |
| `horizons_data_check.py <craft>`, `export_clean_spk.py <craft>`, and placing waypoints (`pull_horizons.py`) | that craft's files | stops, or uses Horizons' rows |
| The local page for looking at Horizons' data and our waypoints (planned) | the craft's files and Horizons' answers | to be written with it: add its row here |
