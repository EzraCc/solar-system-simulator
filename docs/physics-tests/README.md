# Physics tests: our engine against GMAT

GMAT is NASA Goddard's open-source mission design tool. This folder says how our physics engine compares with it, on
flights of craft we have already audited. Started 2026-12-30 with engine 0.39.1 and GMAT R2025a.

Both programs start from the same point with the same speed, masses, and planet positions (JPL's DE440). Forces are
switched on one at a time, so a difference points at one force.

## How close is close enough

These limits were written down, with their reasons, and committed before the first comparison. The rule is the
maintainer's: "math is a lot less messy than the solar system. We should have things right there, then broaden the
tolerance as we get to terms that are less controlled or that we aren't modeling."

A real craft's path may miss its record by 60 seconds along the path and 1,000 km off it. These limits are for the
engine alone, so they are much tighter.

| Kind | Along the path | Off the path | Why |
|---|---|---|---|
| math | 0.001 s | 0.02 km | Same equations and same inputs. All that is left is rounding and the step size: under 0.02 m a step, a few hundred steps. 0.001 s is 0.03 km at 30 km/s. |
| math-flyby | 0.01 s | 0.2 km | As above, but a close pass bends the path, and whatever small difference came before grows with the days after it: about 200 times for Lucy, 350 km above Earth. |
| relativity | 0.01 s | 0.5 km | The same formula for the Sun's main term. GMAT may add the drag of the Sun's own spin on space (Lense-Thirring), which we leave out: at Parker's closest, about 1e-9 m/s2 for a day and a half. |
| sunlight | 0.002 s | 0.05 km | The same formula, with the Sun's output, the speed of light, and the area and mass made equal. Twice the first limit, for the constants' last digits. |
| thrust | 0.01 s | 0.2 km | The same push and fuel use. Our mass falls in straight lines between points, GMAT's step by step. |
| shape | 1 s | 30 km | Not the same model. Ours holds a planet's pole still at its place in the year 2000; GMAT turns it. Earth's has moved 0.13 degrees by 2022, about 0.3% of a push of some 10 m/s: a few cm/s, 20 km after 5 days. |
| moons | 0.5 s | 10 km | Not the same positions. Ours come from simple orbits, a few hundred km off; GMAT's from JPL's file JUP365. About 0.1% of a push of 0.2 m/s. |
| app | 6 s | 100 km | What the app really flies: its own planet positions (up to 1,000 km off away from encounters), its own Moon, coarser tables and steps, and the path read between samples. A tenth of what a real path may miss by (60 s, 1,000 km). |

## The flights

| Flight | Forces added, in order | Limit used |
|---|---|---|
| A quiet year between planets (Lucy, 2026-2027) | sun, planets, relativity, sunlight | math, math, relativity, sunlight |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sun, planets, relativity, sunlight | math, math, relativity, sunlight |
| Lucy 350 km above Earth (2022-10-16) | planets, relativity, shape | math-flyby, math-flyby, shape |
| OSIRIS-REx 17,000 km above Earth (2017-09-22) | planets, shape | math-flyby, shape |
| BepiColombo 236 km above Mercury (2023-06-19) | planets, shape | math-flyby, math-flyby |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | planets, moons | math-flyby, moons |
| An ion engine on for 50 of 60 days (Psyche, 2025) | thrust | thrust |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | kick | math |
