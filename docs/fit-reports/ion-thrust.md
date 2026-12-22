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
| Thrust | median 178 mN; maximum 252 mN on every long arc of 2021-2024; one day read as 312 mN (2023-05-19: chemical burns, see below) |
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

## Thrust as a physics model (`tools/thrust_model.py`)

User, 2026-12-21: "Try to model the thrust by time - start, duration, average thrust, or some other appropriate math model. The goal is physics, not data tables." The per-day table above is the detector. This section turns it into a few numbers per manoeuvre.

**Is ion thrust steady?** Within an arc, yes: it sits on a plateau set by the throttle and the power the arrays give. The xenon feed is pressure-regulated, so the tank pressure falling as xenon is used does not change the thrust. The level drifts slowly instead: 233 to 202 mN through early 2019 as BepiColombo moved sunward (power and thermal limits), and 175 to 167 mN in late 2025 after the April 2024 power fault. The engines pause regularly, about every 7 days for roughly 15 hours in early 2019. Steering changes smoothly, apart from occasional re-points during a pause (a flip on 2024-02-01).

**Model (engine 0.19.0 laws and kicks):**
- **Arc** (ion engines): on over intervals (start and end to the minute; the gaps are pauses), thrust in mN as a polynomial in days (the level and its drift), steering as two angles (alpha from the along-track axis toward the Sun-outward axis, beta out of the orbit plane), also polynomials. Mass flow |F| / (Isp g0). Where one steering law can't follow, the arc splits at the day boundary that best separates the steering (a pause wins a near tie). The engine stays on across a split, so the join is a fixed knot, not two free edges.
- **Kick** (chemical burns, and short pushes fitted better as an impulse): a time and a delta-v along R, T and N, instantaneous, as ESA's trajectory file carries burns.
- **Fit:** per span, Levenberg-Marquardt on every daily Horizons position (1 km) and velocity (1 mm/s), each span flown from the Horizons state before it with the n-body and radiation-pressure model above. The detector's days give the first guess. Spans of at most 2 days are tried both as arcs and as kicks, and the better fit is kept, with kicks favoured on a near tie because they use fewer numbers. On/off edges and kicks stay inside the fit window, since thrust past the last sample is unobservable.

```
tools/.venv/bin/python tools/thrust_model.py bepicolombo --detector staging/bepicolombo/thrust-fit.json \
    --json staging/bepicolombo/thrust-model.json --physical staging/bepicolombo/thrust-model-physical.json
```

| | Model | Per-day table |
|---|---|---|
| Numbers | **813** | 2,433 |
| Spans | 65: 37 arcs (65 steering laws, 147 on-intervals, 709.5 days firing) and 28 kick spans (32 kicks, 72.5 m/s) | 803 rows |
| Ion delta-v / xenon | 3,083 m/s / 287 kg at 4,300 s | 3,100 m/s / 289 kg |
| Worst miss | 0.095 of the bound (80 km, 2023-11-23 to 11-27) | 0.255 |

The fitted levels match the hardware unprompted: 249-252 mN on every arc from 2020 to early 2024 (ESA's "250 mN guaranteed"), 220-223 mN from May 2024, 191-204 mN in early 2025, 172-178 mN in late 2025, and 120-174 mN in 2026.

**Fixes needed** (same greedy placement, flying the model; kicks are now physics, so impulse days no longer end a leg): **64 fixes** (42 in flyby spheres, 4 placed by the bound, 21 physics legs), against 68 with the per-day table and 320 without thrust. The same caveat applies: this counts against the tools' model, not the app's coast legs.

## Mass history (from the model)

User, 2026-12-21: "Do what we can on the mass loss part of it." `thrust_model.py` now carries the craft's mass through the mission: each span is fitted at the mass the model has left by then, xenon is |F| dt / (Isp g0) per arc (exact for the polynomial thrust), and a chemical kick takes mass by the rocket equation. The flight file gets the mass points (`physical.mass`, `calculated`, each with how it was made), so radiation pressure and the thrust's acceleration F / m see the same mass.

```
tools/.venv/bin/python tools/thrust_model.py bepicolombo --detector staging/bepicolombo/thrust-fit.json \
    --isp-chem 300 --isp-chem-range 290,330 --isp-chem-source "Jehn et al. 2011 (ISSFD): ..." --chemical 2023-05-19 \
    --json staging/bepicolombo/thrust-model.json --physical staging/bepicolombo/thrust-model-physical.json
```

| | Value | Spread | Bound from sources |
|---|---|---|---|
| Launch | 4,074 kg (Airbus module sum) | ESA says 4,100 kg | |
| Xenon used | 285.5 kg at 4,300 s | 240.7-297.9 kg at 5,100-4,120 s | 581 kg loaded ([ESA](https://www.esa.int/ESA_Multimedia/Images/2018/07/MTM_after_xenon_loading)) |
| Chemical used (4 sourced or impulse burns, 47.6 m/s) | 62.5 kg at 300 s | 56.9-64.7 kg at 330-290 s | about 825 kg loaded for the transfer module and the orbiter (Airbus fact sheet); Jehn 2011 budgets 80 kg for cruise navigation |
| Short kicks (24.9 m/s, engine unknown) | none taken | 2.2 kg if ion, 31.7 kg if chemical | |
| Mass at the last burn (2026-08-12) | **3,726 kg** | | |

**Chemical specific impulse, derived:** no figure is published for the transfer module's 10 N thrusters, but ESOC's navigation paper (Jehn et al. 2011, navigation tier) gives two consistent ones. The xenon engines' specific impulse is "14 times higher" (4,300 / 14 = 307 s), and "the 32 m/s TCM requires 40 kg of fuel" (294-326 s at 3,600-4,000 kg). We use 300 s, spread 290-330 s. The same paper budgets about 70 m/s of chemical corrections for the cruise; the burns found here total 47.6 m/s, or 72.5 m/s if every short kick was chemical.

**No published mass checkpoint** after launch was found (searched 2026-12-21), so the history is checked only against the propellant loaded and the budget. The xenon used (49% of the load) and chemical used are inside both.

**Waypoints at burns:** none needed. Every velocity change in the data is modelled (a time and a velocity change for each kick, fitted to Horizons), and every span flies within 0.10 of the bound with it. The user's rule (2026-12-21): where a burn can't be modelled from data, a waypoint keeps the physics either side accurate. No BepiColombo burn needs one. Daily samples can merge two burns hours apart (2023-05-19) into one kick, still within the bound.

## The two burns the user asked about

**2023-05-19 (6.8 m/s): a real chemical manoeuvre.** BepiColombo's transfer module carries 24 bipropellant thrusters (10 N) besides its ion engines ([ESA, 2017](https://www.esa.int/ESA_Multimedia/Images/2017/07/Mercury_Transfer_Module_thruster_detail), accessed 2026-12-21). ESA called the 19 May 2023 burn "the largest chemical propulsion manoeuvre the mission has seen". It corrected the errors left by thruster outages in the preceding electric arc; without it BepiColombo would have been "24 000 km too far from Mercury and on the wrong side of the planet" at the third flyby ([ESA, 14 June 2023](https://www.esa.int/Science_Exploration/Space_Science/BepiColombo/BepiColombo_braces_for_third_Mercury_flyby), accessed 2026-12-21). Horizons at one-minute steps shows two kicks, 3.39 m/s at 02:12 and 3.40 m/s at 05:31 UTC, with the ion engines off. So the "312 mN" day was never ion thrust: it was chemical burns averaged over a day, which is why the excess over the engines' maximum looked like only 22 mN. Daily samples can't separate the two burns, so the model fits them as one 6.79 m/s kick at 03:52, inside the bound.

**2024-07-31 (31.0 m/s): consistent with a real manoeuvre.** The whole velocity change lands within one minute (21:47 UTC), the position stays continuous, and the ion engines are off for two days either side. A data gap after the power fault would show as a jump in position, or a join between trajectory files; Horizons uses one merged ESA file (`bc_mpo_fcp_00253_20181020_20270411_v02`), with no join there. The power fault began on 26 April 2024 and about 90% of the thrust was back by 7 May ([ESA, 15 May 2024](https://www.esa.int/Enabling_Support/Operations/Glitch_on_BepiColombo_work_ongoing_to_restore_spacecraft_to_full_thrust), accessed 2026-12-21), well before this date. With 10 N thrusters, 31 m/s on about 4,000 kg takes about 25-50 minutes, which the file stores as one instantaneous kick. No source naming this burn has been found.

(2025-07-31 has no thrust; the ion engines resume on 2025-08-02 at 06:44.)

## Open questions

- 2024-07-31: no published source names the manoeuvre yet.
- The chemical Isp is derived (300 s from Jehn 2011), not published; short kicks take no mass until their engine is known.
- Short pushes fitted as kicks (`kind: "short"`, e.g. 0.35 m/s on 2019-08-09, 2020-02-26, 2021-01-27 and 2021-04-07; 1.7-3.6 m/s in June-July 2021): their engine is not known.
- Steering: in-plane angles near 0 deg (accelerating) or about 180 deg (braking), as expected for a spiral toward Mercury, with out-of-plane components on some arcs (2023-08 +47 deg, 2023-11 +72 deg). These are untested against any published thrust-arc schedule, which has not been found (plan §4).
- SRP: the mass is now derived. Re-fitting the coasting arcs' effective area with it moves A_eff by about 8% (to be done).
- Placement against the app's own coast legs (analytic planets) before any data PR.

## Refit inside the engine's coasts (engine 0.27.0, 2026-12-22)

The model above was fitted span by span, each from Horizons' own state, on Horizons' planets. The app flies one coast from flyby to flyby through many spans. Flown that way it left the audit bound (60 s along the path, 1,000 km off it) by up to 109 times. Four causes, in the order found:

1. **Light pressure was missing from the staged file.** The thrust was fitted with it on, and the coasts were flown without it. Adding it cut the midway fixes from 22 to 13.
2. **The effective area depends on distance from the Sun.** One constant (30.2 m^2) missed by up to 2,587 km over a five-month gap near 1 AU. Fitted over 22 thrust-free gaps together: 46.2 m^2 at 1.05 AU, 32.4 at 0.65, 32.2 at 0.45, 27.7 at 0.33 (cr 1.3 assumed). That gap now misses by about 200 km. It fits arrays that tilt away from the Sun as the craft nears it (Airbus: up to 75 degrees). After the transfer module left: 13.7 m^2 at 0.45 AU, from two gaps.
3. **Small leftovers added up.** `tools/thrust_refit.py` fits each span from the state the model has reached, over the span and the coast after it, and repeats with the new mass. The numbers are held near the first fit's.
4. **The engine's planet table was too coarse for Mercury near perihelion** (one point a day). It turned the 2024-09-04 flyby wrongly by 1.8 m/s; with a point every half day, 0.2 m/s. Fixed for every craft in engine 0.27.0.

```
tools/.venv/bin/python tools/thrust_refit.py bepicolombo --physical staging/bepicolombo/thrust-model-physical.json \
    --srp 1.3,30.2 --module-left 2026-09-03T12:20:00Z,1557.5 --fit-area 0.33,0.45,0.65,1.05 --kick 2026-09-24T13:05:00Z \
    --out staging/bepicolombo/thrust-refit-physical.json --report staging/bepicolombo/thrust-refit.json
```

| | Before | Refitted |
|---|---|---|
| Worst miss flown forward, flyby to flyby | up to 37 times the bound | 0.51 of it (2020-04-23, after the Earth flyby) |
| Fixes `pull_horizons.py` places (midway ones) | 46 (22) | **24 (4)** |
| Legs flown by physics | 37 | 16, longer |
| Numbers in the thrust model | 859 | 863 (one more burn, 2026-09-24, 11.9 m/s) |
| Thrust level | | median change 0.04 mN, largest 4 mN; most thrust 253 mN |
| Xenon / chemical propellant | 285.5 / 62.5 kg | 285.5 / 77.6 kg (the added burn) |

**The four midway fixes** (2020-02-23, 2021-03-12, 2023-03-21, 2026-02-05) are on long coasts that end at a flyby. The drawn path blends a run forward from one fix with one backward from the next, and a small error in the turn at the flyby grows on the way back over hundreds of days. At Earth in 2020 that error is about 0.5 m/s, probably Earth's flattening, which coasts don't model. At Venus in 2021 it is 0.2-0.3 m/s; cause not found.

**Burns that took up some of that error:** four short pushes changed by 0.2 to 0.8 m/s (2021-08-20, 2021-10-31, 2023-07-09, 2023-07-10), each the first push after a flyby. Read those as the push plus the flyby's leftover error, not as the burn alone.

## Refit on engine 0.29.0 (2026-12-22)

Engine 0.28.0 takes a planet apart close up: its centre, its moons, and its flattening (`docs/fit-reports/close-planets.md`). The refit above had taken up some of Earth's missing flattening in the thrust, so flown on the new engine it missed by more: forward, 4,275 km instead of 293 between the 2020 Earth flyby and Venus. Same inputs and flags, burn times kept:

```
tools/.venv/bin/python tools/thrust_refit.py bepicolombo --physical staging/bepicolombo/thrust-model-physical.json \
    --srp 1.3,30.2 --module-left 2026-09-03T12:20:00Z,1557.5 --fit-area 0.33,0.45,0.65,1.05 --kick 2026-09-24T13:05:00Z \
    --out staging/bepicolombo/thrust-refit-physical-0.29.json --report staging/bepicolombo/thrust-refit-0.29.json
```

| | Engine 0.27.0 | Engine 0.29.0 |
|---|---|---|
| Worst miss flown forward, flyby to flyby | 0.51 of the bound (2020-04-23) | 0.29 (409 km, 2021-11-01) |
| After the 2020 Earth flyby | 521 km | 61 km |
| Fixes `pull_horizons.py` places (midway ones) | 24 (4) | **23 (3)** |
| Worst coast as drawn | 3,209 km, 0.96 of the bound | 2,218 km, 0.68 |
| Area, m^2 at 0.33 / 0.45 / 0.65 / 1.05 AU | 27.7 / 32.2 / 32.4 / 46.2 | the same |
| Xenon / chemical propellant | 285.5 / 77.6 kg | the same |
| Most thrust | 253 mN | 252 mN (largest change in an arc 3.0 mN) |

Of the 33 short firings, three changed by more than 0.05 m/s: 2021-10-31 (0.10), 2023-07-09 (0.44), and 2023-07-10 (0.13), all just after a Mercury flyby. They still hold some of the flyby's error.

**The three midway fixes** are 2019-09-11 (without it 2,594 km, 1.6 times the bound; it was 18,763 km, 11.7 times, on 0.27.0), 2021-03-12 (4,080 km, 1.5), and 2026-02-05 (6,737 km, 2.0). So Earth's flattening was most of the 2020 error, as supposed above. The one of 2023-03-21 is no longer needed.
