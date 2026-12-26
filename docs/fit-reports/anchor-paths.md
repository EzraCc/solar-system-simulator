# Calculated paths from anchors: how good are they?

`tools/anchor_path.py`, 2026-12-26, engine 0.37.1 (first version 2026-12-25). Many missions have no published trajectory. Where such a craft met a body we know where it was: the body's real position plus the published distance. Those are the anchors, and the engine flies the stretches between them. To see how far such a path is from the real one, two audited craft were calculated from their anchors alone and compared with their checked records, which the solver never saw.

| Craft, stretch | Anchors | Worst | Median | Share of the distance from the Sun, worst |
|---|---|---:|---:|---:|
| New Horizons, launch to Jupiter | launch time, flyby time and distance, one correction of about 18 m/s | 45,000 km | 30,000 km | 0.03% |
| New Horizons, Jupiter to Pluto | flyby times and distances | 42,000 km | 26,000 km | under 0.01% |
| Hayabusa2, launch to Earth flyby | launch time, flyby time and distance, months with ion thrust | 0.63 million km | 0.32 million km | 0.4% |
| Hayabusa2, Earth to Ryugu | arrival at Ryugu, months with ion thrust | 14.1 million km | 3.7 million km | 10% |

- **A coasting craft comes out well.** Physics leaves little freedom between two flybys. The side it passed on, which was not given, came out right.
- **An ion craft can be up to about 10% of its distance from the Sun off, over a long stretch.** The months of thrust are published, the direction and level aren't. This is the size of error to state for such stretches (Hayabusa, for one).
- **The thrust is the least that does the job, so it is a lower bound.** Real craft are steered for other reasons too and use more: Hayabusa2 used 23.7 kg of xenon to Ryugu, the calculated path 18.4; Hayabusa's engines gave [1,400 m/s for 22 kg on the two-year way out](https://www.jstage.jst.go.jp/article/jsts/22/1/22_1_1/_article), the calculated path 785 m/s for 13.4 kg. Never quote the calculated thrust as the craft's.
- **Two paths can meet the same anchors.** In its first year Hayabusa2 left Earth and came back a year later. It could have done that ahead of Earth or behind it: both fit, 129 million km apart, and least thrust alone picks the wrong one. One distance from the Sun, rounded to 0.01 AU, picks the right one (here taken from the record, as a published figure would give it). So the tool lists every other path that fits, and published facts are gathered as checks.
- **Checks are distances or totals:** ion speed change, or xenon used, from launch to a date. None is fitted. All their misses together choose between paths. A total comes out short on every path, so it seldom tells two loops apart; distances do.
- **What is not covered:** launch is flown from its closest point to Earth, without the parking orbit; the margins of the anchors are allowed for, not carried through to a margin for each day.

## What changed on 2026-12-26

- **The first version did not find the least thrust.** It weighed the thrust against the miss between the halves. The paths that meet are a thin curved valley in that sum, so steps along it were tiny, and it stopped with every piece at the engine's most, whatever that was. Now the halves are made to meet first; then each step runs along the paths that meet, with the engine's most as a limit.
- **The answer no longer depends on the engine's most or the start.** Hayabusa to Itokawa, at most 10, 15, 22.8, and 40 mN: 784.8 m/s each time, paths within 1,500 km of the first, thrust peaking at 9.3 mN. Before: 2,707 m/s with 22.8 mN, 2,173 with 18. Some starts still never meet, or end on another loop; that is what several starts and the checks are for.
- **Hayabusa2 moved both ways.** The first stretch went from 3.0 to 0.63 million km at worst, the second from 9.3 to 14.1. The old path wasn't the least and happened to lie nearer the real one there.
- **Written times were off by up to 3 seconds:** fractions were cut, and leap seconds between launch and the date were left out. Legs flown whole from the file missed by up to 6,171 km (New Horizons) and 4.25 million km (Hayabusa). Now 13 km at most in these runs, and a leg that misses by over 1,000 km is reported as NOT A PATH.

Repeat the New Horizons part against its Horizons fixes, and the least thrust on a made-up ion craft: `tools/check_anchor_path.py` (about 45 s, in `tools/check_all.py`).
