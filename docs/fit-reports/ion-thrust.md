# Ion thrust from JPL Horizons states: BepiColombo (engine 0.19.0)

Run 2026-12-21 on branch `engine/ion-thrust`. User, 2026-12-20: "we need to fix our ion engines, both mass loss and velocity change". Plan: `staging/bepicolombo/ion-thrust-plan.md` (git-ignored). Staged outputs (git-ignored): `staging/bepicolombo/thrust-fit.json`, `thrust-fit.log`, `thrust-physical.json`, `thrust-legs/`.

## Method

`tools/thrust_fit.py` (commit `ec887f65849a`, engine 0.19.0):

```
tools/.venv/bin/python tools/thrust_fit.py bepicolombo --start 2018-10-21 --stop 2026-11-19 --to 2026-09-02 \
    --srp-spec 1.3,30.2 --mass0 4074 --mass-at 2018-10-20T01:45 --mass-source airbus-fact-2018 \
    --ion-off 2026-06-15T13:24 --validate --json staging/bepicolombo/thrust-fit.json \
    --physical staging/bepicolombo/thrust-physical.json
```

- Horizons -121, revised 2026-12-15 ("Data fit through 2026-Dec-14"), daily states, the arc-fit archive (no new requests).
- Each day: the Horizons state integrated one day with the n-body model (Sun with 1PN, Mercury, Venus, Earth with J2-J5, the Moon, the Mars..Pluto barycentres, all from Horizons) and solar pressure (cr 1.3 assumed, 30.2 m^2 effective from the arc fit, mass from this run). The velocity that the next Horizons state has and the integration lacks is that day's push, as a constant acceleration in RTN at mid-day. Two Newton passes put each day's own thrust into the integration: the largest velocity still missing after a day is under 0.0001 m/s.
- Days inside a planet's 1% sphere (50 days: launch, Earth, two Venus and six Mercury flybys) take no thrust. A one-day step past a 200 km Mercury pass can't follow the bend, and the first run read those passes as 20-50 m/s "impulses". Coast legs keep fixes there anyway.
- Mass: the rocket equation per ion day from 4,074 kg at launch (Airbus module sum; ESA says 4,100 kg), Isp 4,300 s (T6 ground test with the optimized neutralizer, Snyder et al. 2010; ESOC's fuel-budget ratios, Jehn et al. 2011). No flight Isp is published, so the spread is reported.

## Result

| | |
|---|---|
| Ion days / spans | 776 days in 39 spans (2018-12-17 to 2026-06-16) |
| Ion delta-v | 3,100 m/s (design for the original 2014-launch trajectory: 3,717 m/s, Jehn 2011) |
| Xenon | 289 kg at 4,300 s; 301 kg at 4,120 s; 245 kg at 5,100 s (581 kg loaded) |
| Mass at the end of thrust | 3,785 kg (the staged SRP history assumed 3,494 kg) |
| Thrust | median 178 mN; maximum 252 mN on every long arc of 2021-2024; one day at 312 mN (2023-05-19, see below) |
| Impulses | 3 days over what the engines give: 2024-07-31 (31.0 m/s), 2026-07-24 (5.8), 2026-08-12 (4.0) |
| Small pushes | 23 short pushes (at most 3 days, under the T6's 75 mN), 14.2 m/s in all: thruster tests in late 2018, a recurring 0.35 m/s / 16 mN push (2019-08-09, 2020-02-26, 2021-01-27, 2021-04-07), others. They stay in the thrust table but take no xenon. |

**The thrust matches the hardware without being told to.** Every long arc of 2021 to 2024 tops out at 250-252 mN, which is ESA's "250 mN guaranteed with two thrusters" (the engines can give up to 290 mN). After the April 2024 power fault (stray currents between the arrays and the power unit) the peak falls: 223 mN in May-June 2024, 148-204 mN through 2025, 120-174 mN in 2026. Mean thrust by year: 2022 206 mN, 2023 210, 2024 206, 2025 170, 2026 138.

**Flown with the derived thrust, every span stays well inside the bound.** Each span is integrated in one run, from the Horizons state the day before it to the day after, with the derived table on the craft. The worst miss against any daily Horizons position is 0.255 of max(1e-5 r, 10 km), on 2025-11-13 to 12-24 (176 km). The same runs without thrust miss by up to 1,954,763 km (2025-08-02 to 10-10).

## Fixes needed (greedy placement, `staging/bepicolombo/scratch/greedy_legs.py`)

The rule: event fixes as anchors, physics between them, and a midway fix only where the drawn leg would leave the bound (user, 2026-12-20). From each fix, the longest leg (at most 200 days) whose blended forward and backward integrations stay within the bound at every daily Horizons position. Flyby and impulse days are anchors, with one fix per day for now.

| | Fixes | Of which flyby/impulse days | Placed by the bound | Physics legs (median length) |
|---|---|---|---|---|
| Staged today (two-body legs) | 446 (358 drift) | | | |
| n-body + SRP, no thrust | 320 | 45 | 261 | 274 (4 d) |
| **n-body + SRP + derived thrust** | **68** | 45 | **2** | 22 (177 d) |

Caveats:
- **This counts against the tools' model** (Horizons planets, the Moon apart, Earth's J2-J5). The app's coast legs use the analytic planets and no separate Moon. The coast-leg run on the same staged data (`staging/coast_legs/thrust_demo.py`) had legs of up to 521 days, and 8 of its 18 legs left the bound. So the placement must run against the app's own leg integration (the `pull_horizons.py` item in docs/TODO.md §0) before any data PR.
- **The thrust table is data too.** 803 rows of 3 numbers each, against 6 numbers per fix: 68 fixes plus the table hold about as many numbers as the 446 fixes. What changes is what the numbers mean. The path between fixes is a physical one (mass, xenon, thrust in mN, steering), and those are numbers others can use. Merging days with nearly the same push would shrink the table; not done.
- The 45 flyby-day fixes come from one fix per day inside each sphere. Sub-daily samples near the flybys (as `arc_fit.py --fine-events`) should replace most of them.

## Open questions

- 2023-05-19: one day at 312 mN (6.8 m/s), over the 290 mN that the module can give. Probably a small chemical trim on the same day as an ion arc. Not separable at daily sampling.
- 2024-07-31: 31 m/s in one day, mostly along the motion. A chemical manoeuvre in the replanning after the April 2024 fault? No source found yet.
- Steering: in-plane angles near 0 deg (accelerating) or about 180 deg (braking), as expected for a spiral toward Mercury, with out-of-plane components on some arcs (2023-08 +47 deg, 2023-11 +72 deg). These are untested against any published thrust-arc schedule, which has not been found (plan §4).
- SRP: the mass is now derived. Re-fitting the coasting arcs' effective area with it moves A_eff by about 8% (to be done).
