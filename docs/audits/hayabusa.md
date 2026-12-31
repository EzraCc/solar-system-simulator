# Audit record: Hayabusa (`hayabusa`)

| | |
|---|---|
| Audit date | 2026-12-27 |
| Text checked | 2026-12-27, by a reviewer that saw only the output and the sources |
| Engine checked against | 0.38.0 (`engine/VERSION`); the way out solved again with 0.40.0 on 2026-12-31 (Earth's gravity field): the same path, every figure here unchanged |
| Tools | `tools/horizons_data_check.py`, `tools/anchor_path.py`, `tools/thrust_fit.py`, `tools/thrust_model.py`, `tools/thrust_pieces.py`, `tools/fit_small_body_fixes.py`, `tools/pull_horizons.py`, `tools/assemble_flight.py` |
| Record | JPL Horizons, 2009-01-26 to 2010-06-13 13:00 UTC only: plans until 2010-06-09 06:04, tracked through June 12, a prediction on June 13 |
| Data check | `data/horizons-check/hayabusa/`: jumps of 443,709 km and 1,757 km where the files meet |

## Path

**Most of this flight has no public path, so most of it is calculated** and drawn dashed.

| From | To | What |
|---|---|---|
| 2003-05-09 | 2005-09-12 | calculated from the launch pad, the Earth flyby, and the arrival; seven published figures fitted |
| 2005-09-12 | 2007-04-25 | drawn at Itokawa's center, though it stayed kilometers to thousands of kilometers away |
| 2007-04-25 | 2009-01-26 | calculated from Itokawa to the first Horizons position; nothing fitted |
| 2009-01-26 | 2010-06-13 13:00 | Horizons |

- **The path ends at 13:00 UTC on 2010-06-13**, with the Horizons data. The entry at 13:51 is in the text, not drawn (maintainer, 2026-12-27).
- **Horizons part:** 10 fixes, every leg inside the bound (60 s along the path, 1,000 km to the side); the worst is 922 km and 39 s. Three fixes are provisional. No burn or leg crosses either jump.
- **Fitted, so they prove nothing:** 52 and 75 million km from Earth (2003-09-12, 2003-12-26), 0.86 AU from the Sun (2004-02-15), 1,400 m/s and 22 kg of xenon by 2005-08-28, and 40,000 and 1,900 km from Itokawa (2005-07-29, 2005-09-01).

## Published figures the path was not told

| | Our path | Published |
|---|---|---|
| Over 0.1 AU from Earth | 2003-06-26 | "early July" 2003 |
| Ten distances from Earth and the Moon, May 2004 | 1.8 to 6.3% too far | 60,000 to 2,500,000 km |
| From the Sun, 2005-02-15 | -0.4% | 1.70 AU |
| From Earth, 2005-08-23 | +1.6% | 330 million km |
| From Itokawa, 2005-08-28 | 2,843 km | about 3,500 km |
| 2005-09-04 | 1,249 km | 1,000 km |
| 2005-09-05 | 1,030 km | under 700 km |
| 2005-09-07 16:00 | 652 km | 220 km |
| 2005-09-09 | 347 km | 70 km |
| 2005-09-10 | 206 km | 30 km |
| Three distances, 2007 and 2008 | 0.2 to 0.8% off | 0.95 to 2.5 AU |
| Speed change to October 2007 | 1,777 m/s | 1,700 m/s |
| Xenon, whole mission | 33 kg | 47 kg |

**The last week before Itokawa is braked too gently.** The solver can't use a published speed yet. The misses are inside 1,000 km.

**Error to expect:** a few million km on the way out, up to about 10 million on the way back.

## Assumed

- The craft was put on its way 450 s after liftoff, 200 km up, 12 degrees around Earth from the pad.
- The engines restarted on 2004-05-26, and in late January 2004, both from plans.
- Four braking burns in September 2005 (0.07, 0.59, 0.20, and 1.72 m/s); neither dates nor sizes are published.
- 423 kg leaving Itokawa: 380 kg of craft and 42 to 44 kg of xenon in March 2006. Some xenon was used before April 2007, so it may be up to about 13 kg less.

## Forces

- **The thrust on the calculated parts is not as flown.** It is near zero from 2004-02-27 to 03-31 and from 2005-06-09 to 08-08, when the engines were reported on.
- **Ion engine:** 3,200 s, at most 22.8 mN. 1,390 m/s on the way out, 387 to January 2009, 436 in the Horizons part.
- Two pushes in the plan on 2010-06-05 and 06-06 (3.9 and 3.3 m/s) nearly cancel. They follow a feature of the plan; JAXA reported no such maneuvers.
- **Sunlight:** 15 m², reflectivity factor 1.3; no published figure found.

## Not explained

- NASA's first orbit after launch, 0.860 by 1.138 AU, needs 3.8 km/s from this pad; ours is 3.0 (`docs/fit-reports/anchor-paths.md`).
- JAXA's 7.2 million km from Earth on 2003-11-06 fits no path that meets the other figures. Left out.

## Not done

- Images of Itokawa beyond the one we have, and instruments.
- The full papers behind the *Science*, IEEE, and JSTS citations: read as abstracts only.
