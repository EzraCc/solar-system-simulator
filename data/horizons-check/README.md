# Horizons data check

JPL Horizons serves many spacecraft from trajectory files made by the missions' navigation teams, joined end to end.
The joins, and the places inside a file where one orbit solution gives way to the next, make the served path jump in
ways no spacecraft can. This folder lists those places, so nobody reads them as burns.

One folder per craft:

- `files.json`: the public files behind the Horizons record, with address, size, and SHA-256. `cleaned` names files that replace part of it.
  It also names the planet file (or one per file) and any asteroid whose pull is counted.
  `madeWith` on each file (and each `servedOnly` stretch) says which JPL planet table it was made with, its axes and distance
  scale, how we know, and what that means on DE440, where our planets are: `same`, `converted` (`tools/planet_tables.py`),
  `harmless` with the km, `hung` (New Horizons: the path breaks at each change of center), or `unknown`. `approximate` on a
  file says why it isn't a fit to tracking. `"path": "calculated"` on a gap: no row is read there; our own flown path fills it.
- `listed.json`: burns and momentum unloads the mission published.
- `flags.json`: what the check found. `events` are single steps, `stretches` the runs of raw rows with nothing flagged
  inside, `overlaps` how far apart two files are for the same days. Rows are counted from 0 in each file's time order.
  Times are UTC. Nothing is corrected or smoothed: every flag points at its raw rows.
  A craft with converted files also has `onDE440`: the changes of center, the small speed step the conversion leaves at each
  (a break, never a burn), and the joins between files as they are on DE440.
- `header.json`: corrections to the text of the Horizons object page, with evidence.
- `known.json`: errors found by other means, which the check must also find.

## What was found (2026-12-22 to 25)

| Craft | Rows checked | Position jumps | Largest | Burns without a jump | Notes |
|---|---|---|---|---|---|
| STEREO-A | 1.07 million | 408 | 2,974 km | 15 | nearly all inside the files |
| STEREO-B | 420,143 | 162 | 51,990 km | 5 | largest at 2016-08-29, inside the file made from the 2016 recovery |
| Lucy | 628,068 | 26 | 34 km | 80 | every maneuver in Horizons' list found, most within 0.1% of its size; planned from 2026-11-23 |
| BepiColombo | 1,127,278 | 84 | 58 km | 413 | ion thrust in 62 spans of a day or more; each of the six orbit burns from 2026-11-21 to 12-13 ends in a jump of 1.2 to 2.6 km |
| Parker Solar Probe | 392,940 | 38 | 14 km | 252 | all 15 published maneuvers found; jumps are at the monthly joins |
| Psyche | 252,192 | 22 | 31,380 km | 35 | ion thrust in 74 spans of a day or more; the largest is where the plan from 2027-01-05 begins |
| Dawn | 6.31 million | 116 | 542 km | 2,250 | ion thrust in 156 spans; the step test isn't run within about 800 km of the centre of Vesta or Ceres |
| New Horizons | 13,300 integrator records | 3 | 4,719 km | 18 | all 18 published burns found, in the mission's reconstructions; about 500 thruster pulses of 5 cm/s or less |
| OSIRIS-REx / OSIRIS-APEX | 1.11 million | 50 | 2,574 km | 160 | all 12 published burns found, most within 1% of their size; planned from 2025-01-27 |
| Hayabusa2 | 118,824 in JAXA's files, 107,393 of Horizons' | 16 (Horizons: 352 over 5 km) | 0.8 km (Horizons: 846,300 km) | 423 | all 18 published burns found, in JAXA's reconstructions, which replace Horizons' path to 2023-09-05 |
| Deep Space 1 | 78,845 integrator records | 27 | 44,250 km | 297 | 22 of the jumps are in the archive's own list; 5 are not; ion thrust in 11 spans |
| Hayabusa | 12,080 of Horizons' | 4 | 443,700 km | 3 | Horizons has only 2009-01-26 to the end, and all but the last 4.3 days are plans; no public file has the rest |

- **New Horizons:** Horizons serves old predictions for three stretches that the navigation team has since reconstructed: 2006 (up to
  1,159 km off), 2007-03-19 to 2012-05-01 (up to 198 km), and 2019-12-14 to 2021-10-01 (up to 4,760 km). That is where its two large jumps
  come from: 1,205 km on 2007-01-01 and 4,719 km on 2021-10-01. We use the reconstructions from launch to 2025-04-18
  (`cleaned` in `flags.json`); their largest jump is 100 km. After that no newer file is public, and Horizons' own rows hold the
  tracking to 2026-07-20.
  - Near Pluto the files give the craft's path relative to Pluto. The navigation team solved for Pluto's place too, and
    Horizons puts it 193 to 332 km elsewhere, so the served path jumps by that much on 2014-11-29, 2014-12-08, and
    2016-02-17, where the files change centre (54 km at Jupiter on 2007-01-28). Distances to Pluto are right. We keep Horizons'
    Pluto, the one we draw, and break the path there.
  - The files' own notes give the push of the nuclear source's heat: 1.21 to 1.27e-9 m/s^2.
  - `continuousThrust` in its flags is not an engine: it is many small thruster pulses close together.
- **Parker:** from 2024-10-19 to 2025-06-25 Horizons serves the plan made before the last Venus flyby, though its page calls it tracked.
  It is off the mission's own reconstruction by 19,580 km (median) and up to 211,100 km. Don't use those rows.
  The mission's reconstructions replace them, and Horizons' predictions after them, from 2024-10-19 to 2026-09-30 (`cleaned` in
  `flags.json`). Where two reconstructions meet, the path jumps by 0.7 to 19 km (8 km or less before 2025-06-25). Two weak spots are
  flagged: a 16 km jump on 2025-08-29, and rows that wobble by up to 0.4 km at the 2025-09-15 perihelion.
- **STEREO-B:** the predictions after 2014-09-28 shift by one second of motion at the end of June 2015, 2017, 2019 and 2021, and by
  1.57 million km on 2020-10-27.
- **Psyche:** the reconstructions end 2026-10-05 21:00. From there Horizons serves a short-term file made 2026-11-10 (a
  prediction after that day), and from 2027-01-05 a reference plan made 2026-12-10, though its page says data through 2026-12-10.
  The prediction is off the mission's later one by 887 km on 2026-12-01 and 30,880 km on 2027-01-04; no reconstruction of those
  days is public yet. At the 2027-01-05 join the path jumps 31,380 km and 11.65 m/s. The 15 joins between its files are all
  flagged, and no cleaned copy is needed.
- **Dawn:** Vesta and Ceres are counted with their mass and flattening (J2, from the Dawn gravity team's models). That is
  enough down to 835 km from Vesta's centre and 803 km from Ceres's; lower, the rest of their uneven gravity is too strong and
  no step is judged: 207 days at Vesta between 2011-11-04 and 2012-05-31, and the lowest part of each orbit at Ceres from 2018-06-02 (6.5 days in
  all up to 2018-10-31).
  There, only joins between files and places where a file's own records disagree are found (8 of the 64 jumps inside files): a
  burn or a bad solution that breaks neither would be missed. Of the 885 burns found near the two bodies, 837 are over twice
  what J2 could leave out; most are a few mm/s, the size of a momentum unload, and none was matched to a published list.
  In the cruise, Horizons' copy also jumps by 0.2 to 0.7 km on 2007-09-30, 2009-02-15 and 2009-02-20,
  where the file passes from one centre to another and Horizons uses other planet positions than the navigation team.
- **OSIRIS-REx / OSIRIS-APEX:** the three large jumps come where one prediction hands over to the next: 1,125 km on 2023-10-23,
  939 km on 2024-02-09, and 2,574 km on 2024-10-09. The file served from 2024-02-09 to 2024-10-09 was made on 2024-04-10, so its last six
  months are a prediction. No newer public file covers those months, so nothing replaces them yet.
  From 2021-01-15 to 2023-09-17 what Horizons serves is within about 28 km of the mission's merged reconstruction (checked every 15 days).
  - Near Bennu the step test isn't run inside its sphere of influence, 2 to 3 km from the centre: our model has its mass only.
    Joins between files are still checked there.
  - The Horizons page has two wrong dates, leaves out one file, and warns of a jump that is no longer there (`header.json`).
- **Hayabusa2:** none of the files behind the record is public, so Horizons' rows are checked by themselves, one an hour. The record is
  a chain of short solutions and predictions, some made without the ion engines' thrust. It is up to 86,400 km from JAXA's own
  after-the-fact orbit in 2015 and 895,000 km in January 2017, and jumps by 846,300 km on 2016-12-15. We use JAXA's files from launch to 2023-09-05
  (`cleaned` in `flags.json`). After that only Horizons has the path: about one solution a week, with jumps up to 6,689 km (2024-06-04).
  - Two stretches have no usable JAXA file (`gaps`). At Ryugu, from 2018-06-28 to 2019-11-07, Horizons serves the asteroid's own path.
    From the Earth flyby of 2020-12-05 to the next evening JAXA's minute file bulges up to 297 km off the path a coasting craft flies, and
    Horizons' rows are the good ones.
  - JAXA's newest file is made of solutions 35 days long that meet in position but not in velocity: 17 steps of up to 5.4 m/s
    from February 2022 on (`arc-join`), which are not burns. In the first half of May 2023 it also holds a push like an ion engine's that Horizons
    doesn't have; the two are up to 1,434 km apart there, and we can't tell which is closer.
- **Deep Space 1:** Horizons serves the navigation team's final file, 25 orbit solutions end to end; NAIF's archive holds the same
  file (`ds1_radionav`). NAIF listed the jumps where the solutions meet in the file's comments: the check finds all 22, with the same sizes.
  The comments call each solution continuous, but three larger jumps sit inside them: 610 km on 1999-11-03, and 27 km and
  5,861 km on 2001-05-23. (Two of 1 and 2 km, in November 1998, aren't in the list either, and a 128 km one on 2001-05-29 comes 52 minutes
  before a listed jump and is counted with it.)
  - The largest jumps are in the months of ion thrust: 14,710 km on 1999-09-06, 44,250 km on 1999-10-21, 15,500 km on 2000-06-18.
  - 189 steps are short burns that the file writes as one instant: the velocity steps, and the position moves by that step times half the
    burn's length (300 s in most). They are burns, not jumps (`writtenAtOnceS`).
  - At Braille the archive's optical navigation file is right relative to the asteroid (closest 28.4 km; the radio path passes the
    same asteroid orbit at 310 km), but not around the Sun: seen from JPL's present orbit of Braille, the radio path passes at 102 km and the
    optical one at 340 km. So we keep Horizons' path, and take flyby distances from the optical files. At Borrelly they give 2,171.4 km.
  - The last correction before Braille (1999-07-28 22:25) isn't in the radio path.
- **Hayabusa:** Horizons serves 2009-01-26 to 2010-06-13 only, from four files that aren't public. Its page says older ones
  (2004 to 2007) are "available on request". The archives (NAIF and JAXA's) hold the stay at Itokawa only, relative to the asteroid,
  2005-09-10 to 2005-11-22. So the way out and the first half of the way back have no published path.
  - Two of the four files are plans (`plans` in `files.json`). The first, to 2009-12-04 06:00, thrusts straight through the two weeks of
    November 2009 without a working engine, and ends 443,700 km from the second. The second, to 2010-06-09 06:04, has none
    of the corrections of April and May 2010, and would hit Earth from 2010-03-20 on, when JAXA's own orbit still passed at about
    46,000 km. It ends 1,757 km from the third.
  - Tracking starts 2010-06-09 06:04, 4.3 days before the end. How far the plans are from the path flown can't be known in between.
  - The three steps without a jump, 2010-06-10 to 06-13, are 0.2 m/s or less; one spans the last hours before Earth, where rows an hour apart are too coarse.
- **Parker's planet changes:** Horizons' copy jumps by 0.12 to 0.17 km at 13 changes of centre near Venus and at launch, for the
  same reason (`horizonsPlanetJumps`).
- **Lucy, Parker, BepiColombo:** every jump in the files Horizons uses sits where two pieces or records meet, so nothing is interpolated
  across one. Lucy and BepiColombo need no cleaned copy: use the mission's file with `flags.json`. Parker's cleaned file exists only to
  replace the planned stretch.

All local files, what needs them, and how to get them: [docs/local-files.md](../../docs/local-files.md).

What each flag means is explained at the top of `tools/horizons_data_check.py`.

    tools/.venv/bin/python tools/fetch_trajectory_files.py stereo_a      # fetch the raw files (35 to 360 MB a craft, not in git)
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a         # run the check
    tools/.venv/bin/python tools/check_horizons_data.py                  # test it

## The cleaned file

`tools/export_clean_spk.py <craft>` writes a SPICE trajectory file (`.bsp`) that can replace the merged one as it is,
with a one-page summary, a list of every change and its evidence, and checksums. Its states are the raw rows, bit for
bit. Interpolation stops at each jump, rows shown to be wrong are left out, and where there is no data the file has none.
It goes to `sources/clean/<craft>/`, which isn't in git.

    tools/.venv/bin/python tools/export_clean_spk.py stereo_a            # write it and read it back with NAIF's toolkit

JPL Horizons (https://ssd.jpl.nasa.gov/horizons/) and the missions' own files remain the definitive sources.
