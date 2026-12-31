# Radiation pressure on real craft: arrays by distance, flat plates, shadow (engine 0.21.0)

User, 2026-12-21: "Let's fix the solar radiation on solar arrays item first before redoing the 3 craft and starting the new ones. We want the physics to be solid so we don't have to redo them again later."

Until 0.20.0 the engine treated a craft as a sphere: light pushes it straight out from the Sun with one effective area (`srp: {cr, areaM2, massKg}`, area and mass as time series from 0.18.0). Real craft carry flat solar arrays that tilt or fold with distance from the Sun: Parker folds its arrays behind the heat shield near the Sun (the "flap angle"), and BepiColombo tilts its arrays up to 75 degrees away from the Sun to keep them cool. A tilted array shows less area to the light and, unless a mirror-image wing cancels it, pushes partly sideways.

## What was added (engine 0.21.0; all optional, free when unused)

| Form | What it is | When it matters |
|---|---|---|
| `areaM2: {byR}` / `{rPoly}` | effective area as a function of distance from the Sun: a smooth monotone curve through a table, or a power series | symmetric arrays that fold or tilt with distance (Parker, BepiColombo's stack) |
| `plates: [...]` | flat plates on a Sun-pointed craft, each with specular and diffuse reflectivity and a tilt (number, time series, `{byR}` or `{rPoly}`) about the craft's N or T axis; `mirror` for a symmetric pair | asymmetric arrays: a single wing (BepiColombo's MPO after the module left), a craft yawed off the Sun |
| `shadow` | the visible fraction of the Sun's disc (umbra, penumbra, annular) dims the light | orbiters: BepiColombo at Mercury, Dawn at Vesta and Ceres; not cruise legs |

Sources: Montenbruck and Gill 2000 (flat plate, eq. 3.73; shadow, sec. 3.4.2); Jones et al. 2017 (AAS 17-576, archived): Parker's navigation models the heat shield and four array panels as flat plates, the panels' flap angle as a power series in solar distance, symmetric so the push is radial. Citations in `docs/CREDITS.md`.

**A table linear in distance was tried first and rejected:** the force has a kink at every table point, and the adaptive integrator steps across kinks badly: 37 m in 180 days on an eccentric orbit between tol 1e-13 and 1e-15, against 0.1 m for a smooth force. The table is now a monotone cubic (Fritsch and Carlson 1980, slopes by Fritsch and Butland 1984): through every point, no overshoot, flat beyond the ends: 0.3 m.

Checks: `tools/check_engine_nbody.py` 31-32 (42 checks, all pass): each form against an independent force written out by hand; shadow fractions against a brute-force count of the Sun's disc (within 2.2e-4); an orbit through a planet's shadow. `tools/check_coast_legs.py` 11 (11 checks): a flight's `physical.srp` with these forms gives the same path as the engine run directly (0.3 m). `tools/check_v2_parity.py`: 117 flights, 0 km (nothing drawn changes).

## Step 1: which force is missing? (diagnostic, existing engine only)

`staging/srp_plates/diagnose.py` (not a tool; staged) fits each of the staged coast legs with a free start state and five light models: the recorded sphere, one fitted beta, beta x (r / 0.5 AU)^k, beta plus constant sideways fractions (T and N) of the Sun's pull, and both.

- **Parker:** on every well-constrained coast the push grows with distance, k = +0.03 to +0.23: arrays opening out away from the Sun. Sideways terms are small and change sign from coast to coast on the tracked legs (the navigation paper's symmetric wings); only the predicted legs of 2028-2029 lean steadily (kt about -3e-7), most likely the planned momentum dumps folded into the planning trajectory.
- **BepiColombo:** every coast already meets the bound with the recorded sphere; no distance trend shows on the short coasts between thrust spans. Clean coasts lean sideways by up to about 20% of the radial push (2024-12; 2026-09 after the transfer module left, when the orbiter flies with a single wing), the size a tilted single wing gives. Three coasts of 2020-2021 lean by several times the whole light force: thrust leaking into them, not light.
- Several of Parker's large coast-leg misses are not light: the 2020-07-19 coast (3,341 km) starts on the day of TCM-15 and holds TCM-16 (0.07 m/s); with a free start state even the sphere fits it to 224 km. That is fix placement (TODO §0), not physics.

## Step 2: one law per craft (`tools/srp_fit.py`)

All coasting arcs of the craft's arc fit (tracked data only: `--until` Horizons' fit-to-tracking date), each with its own start state, one shared law, least squares against the daily Horizons samples. "Failing" uses `arc_fit.py`'s own rule (every sample within 1e-5 r, floor 10 km, except up to two consecutive samples and 1 in 50).

### Parker (14 tracked arcs of 100 days or more; cr 1.667 from navigation's diffuse shield, mass 555 kg)

| Law | Parameters | rms over arcs | arcs failing |
|---|---|---|---|
| recorded sphere (cr 1.667, 4.155 m^2) | 0 | 184.0 km | 5 |
| one fitted area | 4.68 m^2 | 181.5 km | 6 |
| **area linear in distance** | **4.174 + 1.046 r m^2** (r in AU) | **154.0 km** | **5** |
| quadratic in distance | 4.186 + 0.513 r + 0.753 r^2 | 153.9 km | 5 |
| five points in distance | 3.98, 4.15, 3.24, 5.46, 4.65 m^2 at 0.05-0.95 AU | 152.8 km | 4 |

**Replaced 2026-12-31** by a two-point law fitted with `area_fit.py` on engine 0.42.0: 4.1 m^2 at 0.05 AU, 4.8 m^2 at 0.75 AU (`docs/audits/psp.md`). What follows is the choice of 2026-12-21.

The linear law is adopted: it cuts the error by 16% overall and by half or more on the arcs with the widest distance range (2018-12 to 2019-08: 494 to 203 km; 2020-01 to 2020-07: 458 to 216 km; 2024-09 to 2025-03: 271 to 78 km). It is physically sensible: 4.17 m^2 near the Sun is the heat shield's 4.155 m^2 (2.3 m across), and the extra 0.76 m^2 at aphelion (0.73 AU) is about half of the arrays' 1.6 m^2 (press kit) partly opened out. The quadratic gains nothing; five free points overfit (the dip at 0.35 AU is not physical).

The arcs still failing (2020-07 to 2021-03, 2022-11 to 2023-05, 2023-05 to 2023-11, 2025-06 to 2025-11) miss by up to about 1,000 km whatever the law. The navigation paper names the other main force: autonomous momentum dumps on unbalanced thrusters inside 0.25 AU (residual about [1.5, 0, 9.6] mm/s each, Jones et al. 2017 p. 5). That is thrust, for the thrust tools (TODO).

Full arc fit, 2018-08 to 2033-01 (`arc_fit.py --srp-model`, the law fixed; "tracked" = arcs ending by Horizons' fit-to-tracking date, 2026-11-15):

| Light model | numbers | arcs | tracked arcs | mean tracked arc | median rms, tracked arcs of 100 d or more |
|---|---|---|---|---|---|
| none | 0 | 59 | 33 | 90 d | 239 km |
| fitted beta per arc | 35 | 35 | 19 | 154 d | 174 km |
| recorded sphere (cr 1.667, 4.155 m^2) | 0 | 36 | 20 | 146 d | 166 km |
| **area linear in distance** | **2** | **33** | **18** | **162 d** | **155 km** |

The law with two numbers for the whole mission beats a fitted beta for every arc: fewer, longer arcs, so fewer fixes in the drawn path.

### BepiColombo (27 coasting arcs of 20 days or more before the module left, 2026-09-03; cr 1.3 assumed; mass from the thrust model, `staging/bepicolombo/thrust-model-physical.json`)

| Law | Parameters | rms over arcs | arcs failing |
|---|---|---|---|
| staged sphere (cr 1.3, 30.2 m^2, the old mass history) | 0 | 172.9 km | 0 |
| one fitted area, derived mass | 34.9 m^2 | 172.8 km | 0 |
| area linear in distance, derived mass | 3.45 + 38.0 r m^2 | 172.1 km | 0 |

The coasts barely respond (their residuals are set by other things), but both numbers move: with the derived mass (3,726-4,074 kg, not the staged 3,494-4,074 kg) the effective area is 34.9 m^2, not 30.2 m^2 (+16%). The distance law is the physics the sources describe: about 15 m^2 near Mercury's distance (0.3 AU), where Airbus says the arrays tilt up to 75 degrees away from the Sun (cos 75 degrees x 42 m^2 = 11 m^2), rising to 41.5 m^2 at 1 AU, almost exactly ESA's 42 m^2 for both wings face-on (BR-335). One arc (2024-11-03 to 2025-01-21, across two Mercury flybys) is set aside: no coast fits it (3 million km), it holds unmarked events.

## Decisions for the craft (what each audit records)

- **Parker:** `physical.srp: {cr: 1.6667, areaM2: {rPoly: [4.174, 1.046]}}` with mass 555 kg; the momentum dumps go to the thrust tools.
- **BepiColombo stack:** `{cr: 1.3, areaM2: {rPoly: [3.45, 38.0]}}` with the derived mass history; the MPO after 2026-09-03 needs one wing as a tilted plate and Mercury's shadow in its orbit phase (engine ready; fit after its Mercury arrival data).
- **STEREO-A:** arrays fixed and Sun-facing; the sphere holds (its arcs are set by the momentum unloads, not by light).
- **Psyche, Dawn:** arrays track the Sun on one axis; the sphere holds in cruise; Dawn needs `shadow` at Vesta and Ceres (orbit phases).

## Reproduce

```
tools/.venv/bin/python tools/check_engine_nbody.py
tools/.venv/bin/python tools/check_coast_legs.py
tools/.venv/bin/python tools/srp_fit.py psp --start 2018-08-13 --stop 2033-01-01 --model-range 2018-08-13,2033-01-02 \
    --arcs staging/psp/arcs-srp.json --min-days 100 --until 2026-11-15 --cr 1.6667 --mass 555 --form rpoly:1 \
    --spec 1.6667,4.155 --iters 8 --out staging/srp_plates/psp-law-rpoly_1.json
tools/.venv/bin/python tools/srp_fit.py bepicolombo --start 2018-10-21 --stop 2026-11-19 --model-range 2018-10-21,2026-11-20 \
    --arcs staging/bepicolombo/arcs-fixedSpec.json --min-days 20 --until 2026-09-02 --cr 1.3 \
    --mass-history staging/srp_plates/bepi-mass-derived.json --form rpoly:1 --spec 1.3,30.2 --iters 8 \
    --out staging/srp_plates/bepi-law-rpoly_1.json
tools/.venv/bin/python tools/arc_fit.py psp --start 2018-08-13 --stop 2033-01-01 \
    --srp-model staging/srp_plates/psp-law-rpoly_1.json --json staging/srp_plates/psp-arcs-law.json
```

The law fits above ran on uncommitted code (marked `-dirty` in their outputs); the data PRs rerun them from the committed tools (code first, then data).
