# Physics tests: our engine against GMAT

GMAT is NASA Goddard's open-source mission design tool. This folder says how our physics engine compares with it, on
flights of craft we have already audited. Started 2026-12-30 with engine 0.39.1 and GMAT R2025a.

Both programs start from the same point with the same speed, masses, and planet positions (JPL's DE440). Forces are
switched on one at a time, so a difference points at one force.

- **[Results](results.md):** every flight, for the engine version named at its top.
- **[What we leave out](what-we-leave-out.md):** each force we don't have, and what it would change.

## What we found (engine 0.39.1, 2026-12-30)

**The mathematics is right.** With the same inputs the two programs agree to within 20 m on every flight, and to a few
centimeters or better on most: a year between planets, Parker's closest pass of the Sun, passes 360 km above Earth and
235 km above Mercury, an ion engine, and a burn. The one larger difference in this group, 88 m at the Sun, is a force GMAT
has and we don't (the Sun's spin); with it added, the difference is 0.2 m.

**Where the models differ, the difference is small:** 1 km for Jupiter's moons on New Horizons' pass. (It was 7 km for Earth's
flattening on Lucy's; with the turning gravity field of engine 0.40.0 it is 0.09 km.)

**One bug found, fixed in engine 0.39.2: the path was drawn wrongly beside an engine switch.** When an ion engine goes on or
off, the app reads the path between two calculated points up to 4 days apart, and it used the push from after the switch for
the time before it. The calculated points were right. In between, the drawn craft was off by up to 550 km on the audited missions (Dawn
94 steps over 100 km, Psyche 66, Deep Space 1 25, Hayabusa2 20; Hayabusa and BepiColombo stayed under 100 km). Now each side of a switch
has its own push: at most 7 km off on those missions, and 0.02 km in the comparison with GMAT (684 km before). The calculated
points are the same to the last digit, so no waypoint changed.

**Four things we leave out are big enough to consider** (a tenth or more of the 60 s and 1,000 km a path may miss by):

| What | Where it matters | What it changes | Our recommendation |
|---|---|---|---|
| A planet's full gravity field, not only its flattening | Low passes: Psyche at Mars, Lucy at Earth | 30 s and 940 km, and 21 s and 220 km, after 180 days | **Added in engine 0.40.0**, to degree 8, for Earth, Mars, and Venus; what is left is under 1 s and 20 km |
| The air, at the lowest passes | Lucy, 360 km above Earth | about 25 s and 790 km after 180 days, for a guess at the craft's size and drag | Don't model the air; let the pass carry one fitted "unknown force" |
| Sunlight's drag on a moving craft (the light comes slightly from ahead) | Parker | 14 s in 180 days | Add: two lines, no new data, and it needs Parker's sunlight fitted again |
| The latest masses (JPL's DE440) | BepiColombo at Mercury (ours is 6 parts in a million too heavy) | 6 s and 75 km after 60 days | Change the numbers |

**A second bug, found while adding the field: our Mars pole was 1.6 degrees off,** so its flattening pushed craft the wrong way.
Fixed in 0.40.0; Psyche's pass of Mars now agrees with GMAT, which has its own Mars, to 30 m. Two small "burns" we had fitted
right after Mars were these errors and are gone: Dawn's 1.38 m/s in 2009, and Psyche's 0.07 m/s in 2026.

**The waypoints just after a pass, tried without (0.40.0):** Lucy needs its one of 2022-10-17 (5,200 km off without it: the air is
still missing). OSIRIS-REx (2017-09-23) and Hayabusa2 (2015-12-13) stay well within the limit without theirs, before and after
this change; they stand where the mission's record joins two solutions, and keep them for that.

**Safe to leave out for craft:** the Sun's flattening and spin, Ceres and Vesta for craft that only pass through the belt,
relativity near the planets, tides, and light from a planet. The solar wind and a planet's shadow are small; the solar wind
pushes like sunlight, so the sunlight we fit to each craft already holds it.

**What GMAT does that this didn't test:** other air models, full craft shapes under sunlight (we have flat plates, GMAT has
its own), and engines whose power changes with distance. **What we do that GMAT can't check here:** planets and moons moving
under each other's pull (checked against JPL Horizons, [nbody.md](../fit-reports/nbody.md)), the push of a comet's gas, a
craft's own heat, and asteroids' gravity (checked against Dawn's record).

## When the engine changes

`tools/check_all.py` runs the comparison every time. It fails if a flight is past its limit, if a difference more than doubled
since the last record, or if `engine/VERSION` is newer than the recorded results. Then:

1. Run `tools/.venv/bin/python tools/check_engine_gmat.py` and find out why anything moved.
2. Write it down with `--record`: this updates [results.md](results.md) and the version in it. Commit both with the change.
3. New force in the engine: add a step for it in `tools/gmat_cases.py`, with its limit and reason first, then fly GMAT
   (`tools/gmat_run.py`), then compare.

**What each row compares.** Always our engine's answer with GMAT's, never with an earlier answer of our own. Where GMAT is
installed, the check flies it again each time. GMAT is given nothing but the start, the masses, the planets' positions, and the
settings; it works out the path with its own code. Its answers are also kept in `tools/gmat_reference/`, for two reasons: the
check can run where GMAT isn't installed (it then says "kept answers"), and a live run that differs from them shows that a
number we hand to GMAT changed. How to install GMAT: [local-files.md](../local-files.md).

**What GMAT can't tell us.** It uses the masses, flattening, and sunlight we give it. If one of those is wrong, both programs are
wrong together. So the check also holds our masses against JPL's DE440, and real craft are held against their own records by other
checks (`check_encounters.py`, `check_earth_moon_coasts.py`, `check_asteroid_gravity.py`).

**Does it notice mistakes?** Tested with 7 small errors planted in the engine, such as 0.03% more sunlight and a relativity factor
of 3.99 for 4, and with a new version number: it caught all of them.

## How close is close enough

These limits were written down, with their reasons, and committed before the first comparison. The rule is the
maintainer's: "math is a lot less messy than the solar system. We should have things right there, then broaden the
tolerance as we get to terms that are less controlled or that we aren't modeling."

**Changed after the first run:** limits now add up. Each flight adds one force at a time, so a step still holds the
differences of the steps before it. Parker's sunlight step went past its own limit (88 m, limit 50 m) only by the 88 m that
the relativity step had already shown and was allowed. No number in this table was changed.

A real craft's path may miss its record by 60 seconds along the path and 1,000 km off it. These limits are for the
engine alone, so they are much tighter.

| Kind | Along the path | Off the path | Why |
|---|---|---|---|
| math | 0.001 s | 0.02 km | Same equations and same inputs. All that is left is rounding and the step size: under 0.02 m a step, a few hundred steps. 0.001 s is 0.03 km at 30 km/s. |
| math-flyby | 0.01 s | 0.2 km | As above, but a close pass bends the path, and whatever small difference came before grows with the days after it: about 200 times for Lucy, 360 km above Earth. |
| relativity | 0.01 s | 0.5 km | The same formula for the Sun's main term. GMAT may add the drag of the Sun's own spin on space (Lense-Thirring), which we leave out: at Parker's closest, about 1e-9 m/s2 for a day and a half. |
| sunlight | 0.002 s | 0.05 km | The same formula, with the Sun's output, the speed of light, and the area and mass made equal. Twice the first limit, for the constants' last digits. |
| thrust | 0.01 s | 0.2 km | The same push and fuel use. Our mass falls in straight lines between points, GMAT's step by step. |
| field | 0.1 s | 3 km | The same field, degree 8, but each program turns the planet its own way: ours by the IAU's straight-line formulas, GMAT Earth by its full rotation, with a nod of up to 0.005 degrees that we leave out. That is 0.8 mm/s on Lucy's push of some 10 m/s: under 1 km after 5 days, a few with what the pass adds. Until 0.40.0 this was "shape", flattening alone about a fixed pole: 1 s and 30 km. |
| moons | 0.5 s | 10 km | Not the same positions. Ours come from simple orbits, a few hundred km off; GMAT's from JPL's file JUP365. About 0.1% of a push of 0.2 m/s. |
| app | 6 s | 100 km | What the app really flies: its own planet positions (up to 1,000 km off away from encounters), its own Moon, coarser tables and steps, and the path read between samples. A tenth of what a real path may miss by (60 s, 1,000 km). |

## The flights

| Flight | Forces added, in order | Limit used |
|---|---|---|
| A quiet year between planets (Lucy, 2026-2027) | sun, planets, relativity, sunlight | math, math, relativity, sunlight |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sun, planets, relativity, sunlight | math, math, relativity, sunlight |
| Lucy 360 km above Earth (2022-10-16) | planets, relativity, field | math-flyby, math-flyby, field |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | planets, field | math-flyby, field |
| Psyche 4,600 km above Mars (2026-05-15) | planets, field | math-flyby, field |
| BepiColombo 550 km above Venus (2021-08-10) | planets, field | math-flyby, field |
| BepiColombo 235 km above Mercury (2023-06-19) | planets, shape | math-flyby, math-flyby |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | planets, moons | math-flyby, moons |
| An ion engine on for 50 of 60 days (Psyche, 2025) | thrust | thrust |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | kick | math |
