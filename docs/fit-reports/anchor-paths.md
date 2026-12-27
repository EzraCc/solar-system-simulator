# Calculated paths from anchors: how good are they?

`tools/anchor_path.py`, 2026-12-26, engine 0.37.1 (first version 2026-12-25). Many missions have no published trajectory. Where such a craft met a body we know where it was: the body's real position plus the published distance. Those are the anchors, and the engine flies the stretches between them. To see how far such a path is from the real one, two audited craft were calculated from their anchors alone and compared with their checked records, which the solver never saw.

| Craft, stretch | Anchors | Worst | Median | Share of the distance from the Sun, worst |
|---|---|---:|---:|---:|
| New Horizons, launch to Jupiter | launch time, flyby time and distance, one correction of about 18 m/s | 45,000 km | 30,000 km | 0.03% |
| New Horizons, Jupiter to Pluto | flyby times and distances | 42,000 km | 26,000 km | under 0.01% |
| Hayabusa2, launch to Earth flyby | launch time, flyby time and distance, months with ion thrust | 0.63 million km | 0.32 million km | 0.4% |
| Hayabusa2, Earth to Ryugu | arrival at Ryugu, months with ion thrust | 14.1 million km | 3.7 million km | 10% |
| the same, fitted to its published ion speed change | and 1,015 m/s in all | 1.2 million km | 0.65 million km | under 1% |

- **A coasting craft comes out well.** Physics leaves little freedom between two flybys. The side it passed on, which was not given, came out right.
- **An ion craft can be up to about 10% of its distance from the Sun off, over a long stretch.** The months of thrust are published, the direction and level aren't. This is the size of error to state for such stretches (Hayabusa, for one).
- **Without a fitted total, never quote the calculated thrust as the craft's.** It is the least thrust squared times time that does the job. Real craft are steered for other reasons too and use more: Hayabusa2 used 23.7 kg of xenon to Ryugu, the calculated path 18.4; Hayabusa's engines gave [1,400 m/s for 22 kg on the two-year way out](https://www.jstage.jst.go.jp/article/jsts/22/1/22_1_1/_article), the calculated path 785 m/s. It isn't a strict lower bound either: a made-up craft that takes 897 m/s this way can get there on about 700 with fewer, harder pushes.
- **Two paths can meet the same anchors.** In its first year Hayabusa2 left Earth and came back a year later. It could have done that ahead of Earth or behind it: both fit, 129 million km apart, and least thrust alone picks the wrong one. One distance from the Sun, rounded to 0.01 AU, picks the right one (here taken from the record, as a published figure would give it). So the tool lists every other path that fits, and published facts are gathered as checks.
- **Published facts are distances or totals** (ion speed change, or xenon used, from launch to a date). Each is held back as a check, or fitted if the input says so: see below. The distances choose between paths, then the totals.
- **What is not covered:** a launch with a real parking orbit (a direct one is: see "Launch from the pad"); the margins of the anchors are allowed for, not carried through to a margin for each day.

## Fitting published facts

The rule (maintainer, 2026-12-26): where data is limited, fill in what we can and be honest about it. So a published fact that isn't an anchor may shape the path. It opts in with `"fit": true` and its `margin`; the default stays a check.

- **It pulls as hard as its margin allows, never harder than the anchors.** The halves of the path must meet whatever the facts say.
- **The margin is how the figure was published**, never what makes a path fit: half its last digit (1,400 m/s: 50; 52 million km: 500,000). A distance on a date with no hour also gets half a day of its change.
- **The output says for each fact:** fitted or held back, published, ours, and the miss. A fitted fact that can't be reached says NOT REACHED.
- **Agreement with a fitted fact proves nothing.** Only the facts held back do. Keep some back, and say in the mission's text which were fitted.

### Hayabusa2 against its record, which the solver never saw

All facts are JAXA's own published figures: 1,015 m/s and 24 kg ([June 2018, slide 7](https://www.hayabusa2.jaxa.jp/en/enjoy/material/press/Hayabusa2_Press20180607e.pdf)); the speed change of each period and the distances of 2017-07-10 ([July 2017, slides 4 and 11](https://fanfun.jaxa.jp/jaxatv/files/20170712_hayabusa2.pdf)); the distances of 2017-12-14 ([December 2017, slide 4](https://fanfun.jaxa.jp/jaxatv/files/20171214_hayabusa2.pdf)). Worst and median miss in million km:

| Fitted | Launch to Earth: worst | median | Earth to Ryugu: worst | median |
|---|---:|---:|---:|---:|
| nothing | 0.63 | 0.32 | 14.13 | 3.67 |
| speed change, 1,015 m/s | 0.69 | 0.42 | 1.22 | 0.65 |
| the same, as if published as 1,000 (margin 50) | 0.59 | 0.39 | 1.65 | 0.63 |
| speed change by the end of each period | 0.62 | 0.28 | **0.80** | 0.43 |
| xenon, 24 kg, at the 2,800 s in the input | 0.69 | 0.40 | 5.45 | 1.47 |
| xenon, 24 kg, at the 2,574 s that JAXA's two totals give | 0.68 | 0.42 | 1.21 | 0.65 |
| four distances | 2.02 | 1.50 | 1.47 | 0.42 |
| speed change and four distances | 1.36 | 0.96 | 1.44 | 0.38 |
| speed change by period and four distances | 1.28 | 0.87 | 1.03 | **0.27** |
| speed change and three of the record's distances, rounded to 1 million km | 1.60 | 1.14 | 1.12 | 0.64 |

- **Fit a published ion speed change.** It takes most of the error out, even rounded to two digits. The total by the end of each period, where published, is better still.
- **Fit xenon only where the specific impulse is known for the same stretch.** At a round 2,800 s, 24 kg becomes 1,103 m/s, 9% too much.
- **Distances help the stretch they are in, and can harm the one before.** The four lie between Earth and Ryugu: the median there gets better, and the first year gets worse, as the least thrust takes the rest of the total away from it.
- **Several paths cost nearly the same,** so differences of about half a million km between rows mean little.
- One craft was tested. The size of the gain elsewhere isn't known.

### Hayabusa on the way out

It has no record here, only published figures. Fitted to its total (1,400 m/s, margin 50; 22 kg, margin 0.5; specific impulse 3,200 s) and three distances:

| Published | Nothing fitted | Totals | Totals and three distances | Three distances |
|---|---:|---:|---:|---:|
| 1,400 m/s | 785 | 1,388, fitted | 1,389, fitted | 1,525 |
| 22 kg | 12.6 | 22.1, fitted | 22.1, fitted | 24.2 |
| 52 million km from Earth, 2003-09-12 | +14% | +15% | +0.2%, fitted | +0.1%, fitted |
| 75 million km from Earth, 2003-12-26 | +2% | +4% | -0.2%, fitted | -0.1%, fitted |
| 0.86 AU from the Sun, 2004-02-15 | -1% | -1% | -0.2%, fitted | -0.1%, fitted |
| 15.0 million km from Earth, 2003-07-05, never used | +49% | +48% | +20% | +20% |
| 340,000 km from the Moon, 2004-05-17, never used | -8% | -9% | +4% | +6% |
| 910,000 km from Earth, 2004-05-16, never used | 0% | -1% | +4% | +5% |

- **The totals alone give the right thrust, not a better path.** Together with the distances they do.
- **The distances alone lead to about the published thrust,** which they were never told: 1,525 m/s and 24 kg.
- **The wrong loop is ruled out:** with the facts fitted it misses the perihelion by 29%.

## What changed on 2026-12-26

- **The first version did not find the least thrust.** It weighed the thrust against the miss between the halves. The paths that meet are a thin curved valley in that sum, so steps along it were tiny, and it stopped with every piece at the engine's most, whatever that was. Now the halves are made to meet first; then each step runs along the paths that meet, with the engine's most as a limit.
- **The answer no longer depends on the engine's most or the start.** Hayabusa to Itokawa, at most 10, 15, 22.8, and 40 mN: 784.8 m/s each time, paths within 1,500 km of the first, thrust peaking at 9.3 mN. Before: 2,707 m/s with 22.8 mN, 2,173 with 18. Some starts still never meet, or end on another loop; that is what several starts and the checks are for.
- **Hayabusa2 moved both ways.** The first stretch went from 3.0 to 0.63 million km at worst, the second from 9.3 to 14.1. The old path wasn't the least and happened to lie nearer the real one there.
- **Written times were off by up to 3 seconds:** fractions were cut, and leap seconds between launch and the date were left out. Legs flown whole from the file missed by up to 6,171 km (New Horizons) and 4.25 million km (Hayabusa). Now 13 km at most in these runs, and a leg that misses by over 1,000 km is reported as NOT A PATH.

- **A push under 0.01 mN was left out of the file.** Fitted paths have more of them, and one left out put the written leg 1,441 km off at the next flyby. Now all are written.

Repeat the New Horizons part against its Horizons fixes, and the least thrust and the fitted facts on a made-up ion craft: `tools/check_anchor_path.py` (about a minute, in `tools/check_all.py`).

## Launch from the pad (2026-12-27)

A launch anchor alone lets the solver leave Earth in any direction. Hayabusa's came out over 12.5 N 85.1 E, 200 km up at the liftoff second, where no rocket from Japan could be. With `pad` in the anchor, the path must leave from the launch site in the published direction; only the speed is free.

**Hayabusa went straight out, with no parking orbit:**
- Liftoff 04:29:25 UTC. The fourth stage was separated at 350 s, and its later steps put the craft on its way between the planets. Goldstone heard it 23 minutes after liftoff ([ISAS](https://www.isas.jaxa.jp/j/japan_s_history/chapter09/06/03.shtml), and ISAS News 266).
- Launch direction 90.2 degrees, due east ([secondary source](https://www.wdic.org/w/SCI/%CE%9C-%E2%85%A4%E3%83%AD%E3%82%B1%E3%83%83%E3%83%885%E5%8F%B7%E6%A9%9F)).
- The physics agrees. On the way out it rises over Goldstone's horizon at about 20 minutes. In a 200 km orbit it would have been over 20 degrees below it.
- One tracker's note of May 2003 says it was "probably" in Earth orbit before the fourth stage fired, and that the third stage may not have been. A few minutes between two stages is not a parking orbit in the sense used here.

**Assumed:** injection 450 s after liftoff (separation at 350 s, then a burn of about 90 s), 12 degrees downrange (margin 4), 200 km up.

| | Free direction | From the pad | Published |
|---|---:|---:|---:|
| Start over | 12.5 N 85.1 E | 12.4 degrees east of the pad | |
| Speed leaving Earth, km/s | 2.95 | 3.01 | |
| Ion speed change, m/s (fitted) | 1,389 | 1,389 | 1,400 |
| Distances fitted | within 0.3% | within 0.4% | |
| Earth, 2003-07-05 (held back) | 0.121 AU | 0.122 AU | "0.1 AU in early July" |
| Moon, 2004-05-17 (held back) | +3.5% | +6.7% | 340,000 km |
| Earth, 2005-08-23 (held back) | +1.6% | +1.6% | 330 million km |

So the pad makes the start right, and hardly changes the rest of the path. **Not explained:** the first orbit given as 0.860 x 1.138 AU (NASA SP-2018-4041) needs 3.8 km/s from this pad, not 3.0. That would take the craft still farther from Earth by July 2003, against the mission's own distances.
