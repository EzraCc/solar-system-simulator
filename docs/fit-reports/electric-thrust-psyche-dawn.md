# Electric thrust on two more craft: Psyche (Hall thrusters) and Dawn (ion engines)

Run 2026-12-21 on branch `engine/hall-thrust`. User, 2026-12-21: "Let's prioritize Psyche and Dawn. We need to verify the physics and get Hall thrusters in the engine early rather than later." The active-first audit order is suspended for this (CLAUDE.md, Source archives). Staged outputs (git-ignored): `staging/psyche/`, `staging/dawn/` (`thrust-fit.*` detector, `thrust-model*.json` physics fits, `power_law.py`, `seam_check.py`).

## Sources

| | Psyche (-255) | Dawn (-203) |
|---|---|---|
| Engines | four SPT-140 Hall thrusters, one at a time, 4.5 kW (Horizons header) | three NSTAR ion engines, one at a time (Horizons header) |
| Horizons | "Post-launch spacecraft trajectory from JPL navigation. Data through December 10, prediction thereafter" (revised 2026-12-10); merged from 16 segments | "Final reconstruction from tracking data 2007-Sep-27 to 2018-Oct-31" (revised 2019-01-03) |
| Launch mass | 2,747 kg including the optical-comms demo ([JPL quick facts](https://www.jpl.nasa.gov/press-kits/psyche/quick-facts/)) | 1,217.7 kg (Horizons header, from JPL's navigation team) |
| Xenon loaded | 1,085 kg ([JPL](https://www.jpl.nasa.gov/press-kits/psyche/mission/spacecraft/)); "nearly ... 1,090 kilograms" ([JPL, 22 Oct 2026](https://www.jpl.nasa.gov/news/pedal-to-the-metal-nasas-psyche-heads-toward-asteroid-belt/)) | 425 kg (Horizons header) |
| Thrust | "up to 240 millinewtons" (press kit); "up to 250 millinewtons" (2026 article) | 19-91 mN (Horizons header) |
| Specific impulse | **derived: 1,630 s.** Not on JPL's pages. "Up to 240 millinewtons" with "0.35 kilograms to 1.3 kilograms of xenon a day" gives 0.24 / (1.3 / 86400 x 9.80665) = 1,627 s. Wikipedia's SPT-140 table says 1,800 s (secondary). Spread 1,500-1,850 s. | 3,100 s (Horizons header); spread to 1,900 s, NSTAR's lowest throttle level (not sourced here) |
| Radiation pressure | cr 1.3, 75 m^2: assumed (no array area found); about 0.2% of the thrust | cr 1.3, 40 m^2: arrays 2 x 8.3 x 2.3 m (Horizons header) plus the bus, assumed |

## Detector (`tools/thrust_fit.py`, commit 05b5389)

```
tools/.venv/bin/python tools/thrust_fit.py psyche --start 2023-10-14 --stop 2030-01-01 --to 2026-12-09 --srp-spec 1.3,75 \
    --mass0 2747 --mass-at 2023-10-13T14:19 --mass-source jpl-press-kit-quick-facts --isp 1630 --isp-range 1500,1850 \
    --max-thrust-n 0.28 --min-ion-n 0.04 --validate --json staging/psyche/thrust-fit.json --physical staging/psyche/thrust-physical.json
tools/.venv/bin/python tools/thrust_fit.py dawn --start 2007-09-28 --stop 2018-11-02 --to 2011-05-01 --srp-spec 1.3,40 \
    --mass0 1217.7 --mass-at 2007-09-27T11:34 --mass-source horizons-203-header --isp 3100 --isp-range 1900,3100 \
    --max-thrust-n 0.10 --min-ion-n 0.015 --validate --json staging/dawn/thrust-fit.json --physical staging/dawn/thrust-physical.json
```

Dawn stops at its Vesta approach (2011-05-01): the model has no Vesta or Ceres gravity yet, and the orbit phases around them are a separate step.

| | Psyche (launch to 2026-12-09) | Dawn (launch to 2011-05-01) |
|---|---|---|
| Thrust days / spans | 456 days in 23 spans | 988 days in 18 spans |
| Delta-v | 2,446 m/s | 6,330 m/s |
| Peak thrust | 253 mN (JPL: "up to 250") | 92 mN (header: 91) |
| Every span flown with its thrust | worst 0.13 of the bound | worst 0.43 of the bound |
| Without thrust | misses up to 798,011 km | misses up to 13,786,598 km |

The hardware shows unprompted. Dawn holds 91 mN through 2008-2010 and falls past 2 AU. Psyche's near-continuous thrusting starts on 2026-09-29; JPL: "On Sept. 28, the spacecraft began to use its propulsion system nearly continuously". Dawn's coast before its February 2009 Mars flyby shows as no thrust.

**2026-02-24 on Psyche: a real burn beside a trajectory seam.** The detector found a lone 3.2 m/s day with odd steering next to the join between two Horizons segments (2026-02-23). At 15-minute steps (`staging/psyche/seam_check.py`): at 20:29 on the 23rd the position jumps 2.6 km with no velocity change (the seam; far inside the bound of about 2,400 km), and from 02:29 to 16:14 on the 24th the craft gains a steady 0.064 m/s every 15 minutes with the position continuous: about 170 mN on 2,400 kg for nearly 14 hours, with a short pause near 10:00, a Hall-thruster correction before the May 2026 Mars flyby.

## Power-limited thrust (engine 0.20.0 `powerN`)

Each fitted arc's thrust level against the craft's distance from the Sun (`staging/psyche/power_law.py`):

| | Best fit F = min(Fmax, F1 r^-n) | Scatter (constant level) | Ceiling used (throttle <= 1) |
|---|---|---|---|
| Dawn, 52 arcs | min(91 mN, 338 mN r^-1.90), knee 1.99 AU | **0.6 mN** (3.6 mN) | min(92, 345 r^-1.90): the best fit with 1% headroom |
| Psyche, 19 arcs | min(242 mN, 444 mN r^-1.05), knee 1.78 AU | 10.9 mN (29.1 mN) | min(253, 398 r^-0.82): the upper envelope |

**Dawn's thrust is set by its arrays' power.** An exponent of 1.9 is what solar arrays give (sunlight falls as r^-2; warmer cells near the Sun do a little better). **Psyche's thrust is set by its operators below that ceiling.** The same distance gave 199-220 mN in 2024 and 245-251 mN in 2026. JPL's 2026 article: "we'll be thrusting at full power before we begin slowly throttling down to approximately half power as the spacecraft moves farther away". So Psyche's ceiling is the envelope the data supports, and its exponent of 0.82 is not array physics: the arrays may allow more than the operators used.

The engine now has this law. A thrust span's law may carry `powerN: {f1, fmax, n, rRef}` with a `throttle` polynomial, and the thrust is throttle x min(fmax, f1 (r/rRef)^-n), with r the craft's own distance from the star at each step. With a specific impulse, the mass schedule takes the craft's distance as a schedule. Coast legs read `physical.thrust.power {f1Mn, fmaxMn, n}` with arcs giving a `throttle`. Checks: engine 30 (an independent force across the knee, mass exact), coast legs 10.

## Physics model (`tools/thrust_model.py`, commit 26ae11a, engine 0.20.0)

```
tools/.venv/bin/python tools/thrust_model.py dawn --detector staging/dawn/thrust-fit.json --power 92,345,1.90 --throttle-const \
    --json staging/dawn/thrust-model-power.json --physical staging/dawn/thrust-model-power-physical.json
tools/.venv/bin/python tools/thrust_model.py psyche --detector staging/psyche/thrust-fit.json --power 253,398,0.82 --throttle-const \
    --short-kick-isp 1630 --json staging/psyche/thrust-model-power.json --physical staging/psyche/thrust-model-power-physical.json
```

| | Psyche | Dawn |
|---|---|---|
| Per-day table | 1,419 numbers | 3,009 numbers |
| Arcs with a thrust level and drift (no power law) | 605 numbers, worst 0.05 of the bound | 797 numbers, worst 0.07 |
| Power law, throttle with a drift | 597, worst 0.03 | 797, worst 0.21 |
| **Power law, one throttle per arc** | **594, worst 0.09** | **751, worst 0.07** |
| Throttles (arcs on at least 2 days) | 0.79-0.96 until March 2025, 0.97-1.00 from June 2025 | 0.97-1.00 (mean 0.989) |
| Xenon | 390.5 kg at 1,630 s (344.5-423.9 kg over 1,850-1,500 s), of 1,085 kg | 228.7 kg at 3,100 s (373 kg at 1,900 s), of 425 kg |

One throttle per arc fits as well as or better than a level with a drift, with fewer numbers: distance explains the drift. Dawn's throttle is within 3% of full power on every arc.

**Psyche's short kicks take xenon.** Its only other thrusters are 12 cold-gas nitrogen units with 46 kg of gas ([JPL](https://www.jpl.nasa.gov/press-kits/psyche/mission/spacecraft/)), which cannot give the 4-6 m/s kicks of early 2024 again and again. They are short Hall-thruster burns, fitted as kicks because daily samples can't resolve hours, and they take xenon at 1,630 s (`--short-kick-isp`). Dawn's kicks (4.8 m/s in all) are left without mass: Dawn also carried 45.6 kg of hydrazine for its attitude thrusters (Horizons header), so their engine is not known.

**Xenon check (Psyche).** JPL, 22 October 2026: "In the three years since launch, it has used about one third of that supply". The model's xenon to 2026-10-22: **360.0 kg** at 1,630 s (317-391 kg over 1,850-1,500 s), against one third of 1,085-1,090 kg = 362-363 kg. The derived specific impulse passes the one check that exists.

## Open

- ~~Dawn after 2011-05~~ Done 2026-12-23: the asteroids pull while the thrust is fitted (`--small-bodies vesta,ceres`, engine 0.32.0), up to capture at each. The orbits themselves are not fitted: the craft follows the asteroid.
- Psyche's true power curve: only its ceiling is seen. An array-power source (kW against distance) would separate the arrays from the operators' throttle.
- Dawn's kicks (0.62 m/s on 2008-11-21, about 1.2 m/s on 2009-04-27 and 05-01): ion or hydrazine.
- Placing fixes against the app's coast legs, and the data PR, as for BepiColombo.
