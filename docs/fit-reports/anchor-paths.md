# Calculated paths from anchors: how good are they?

`tools/anchor_path.py`, 2026-12-25, engine 0.37.1. Many missions have no published trajectory. Where such a craft met a body we know where it was: the body's real position plus the published distance. Those are the anchors, and the engine flies the stretches between them. To see how far such a path is from the real one, two audited craft were calculated from their anchors alone and compared with their checked records, which the solver never saw.

| Craft, stretch | Anchors | Worst | Median | Share of the distance from the Sun, worst |
|---|---|---:|---:|---:|
| New Horizons, launch to Jupiter | launch time, flyby time and distance, one correction of about 18 m/s | 43,000 km | 29,000 km | 0.03% |
| New Horizons, Jupiter to Pluto | flyby times and distances | 42,000 km | 25,000 km | under 0.01% |
| Hayabusa2, launch to Earth flyby | launch time, flyby time and distance, months with ion thrust | 3.0 million km | 2.1 million km | 2.0% |
| Hayabusa2, Earth to Ryugu | arrival at Ryugu, months with ion thrust | 9.3 million km | 2.0 million km | 6.6% |

- **A coasting craft comes out well.** Physics leaves little freedom between two flybys. The side it passed on, which was not given, came out right.
- **An ion craft is a few percent off between anchors.** The months of thrust are published, the direction isn't. The solver takes the least thrust that arrives in time; the real one was steered for other reasons too. This is the size of error to state for such stretches (Hayabusa, for one).
- **Two paths can meet the same anchors.** In its first year Hayabusa2 left Earth and came back a year later. It could have done that ahead of Earth or behind it: both fit, 126 million km apart, and least thrust alone picked the wrong one. One distance from the Sun, rounded to 0.01 AU, picked the right one (here taken from the record, as a published figure would give it). So the tool lists every other path that fits, and published distances are gathered as checks.
- **What is not covered:** launch is flown from its closest point to Earth, without the parking orbit; the margins of the anchors are allowed for, not carried through to a margin for each day.

Repeat the New Horizons part against its Horizons fixes: `tools/check_anchor_path.py` (12 s, in `tools/check_all.py`).
