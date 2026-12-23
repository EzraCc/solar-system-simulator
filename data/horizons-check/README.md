# Horizons data check

JPL Horizons serves many spacecraft from trajectory files made by the missions' navigation teams, joined end to end.
The joins, and the places inside a file where one orbit solution gives way to the next, make the served path jump in
ways no spacecraft can. This folder lists those places, so nobody reads them as burns.

One folder per craft:

- `files.json`: the public files behind the Horizons record, with address, size, and SHA-256.
- `listed.json`: burns and momentum unloads the mission published.
- `flags.json`: what the check found. `events` are single steps, `stretches` the runs of raw rows with nothing flagged
  inside, `overlaps` how far apart two files are for the same days. Rows are counted from 0 in each file's time order.
  Times are UTC. Nothing is corrected or smoothed: every flag points at its raw rows.
- `header.json`: corrections to the text of the Horizons object page, with evidence.
- `known.json`: errors found by other means, which the check must also find.

What each flag means is explained at the top of `tools/horizons_data_check.py`.

    tools/.venv/bin/python tools/fetch_trajectory_files.py stereo_a      # fetch the raw files (about 170 MB, not in git)
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a         # run the check
    tools/.venv/bin/python tools/check_horizons_data.py                  # test it

## The cleaned file

`tools/export_clean_spk.py <craft>` writes a SPICE trajectory file (`.bsp`) that can replace the merged one as it is,
with a one-page summary, a list of every change and its evidence, and checksums. Its states are the raw rows, bit for
bit. Interpolation stops at each jump, rows shown to be wrong are left out, and where there is no data the file has none.
It goes to `sources/clean/<craft>/`, which isn't in git.

    tools/.venv/bin/python tools/export_clean_spk.py stereo_a            # write it and read it back with NAIF's toolkit

JPL Horizons (https://ssd.jpl.nasa.gov/horizons/) and the missions' own files remain the definitive sources.
