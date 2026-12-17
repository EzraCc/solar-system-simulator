# Nereid moon fix: two-body arcs (2026-12-16, engine 0.14.0)

Nereid (Neptune II, ~340 km, e = 0.75, period 360 d) is drawn because
Voyager 2 imaged it (inclusion rule: docs/satellite-addition-spec.md §0).
Its spline-and-lines moon fix (tools/fit_moon_fixes.py, the form every
other moon uses) failed `tools/check_moon_fixes.py` in every decade:
2,600-66,000 km after the fix against an ~80 km bound.

## Why the spline form failed

Measured on 2010-2020 Horizons states at a 3-hour step (29,217 samples):

- **Neptune's wobble.** The fix was fitted relative to Neptune's centre
  (Horizons 500@899). Neptune's centre circles the Neptune system
  barycentre by about 74 km (Triton's mass ratio 2.09e-4 x 354,759 km)
  every 5.88 days. The fit sampled every 12 days (1/30 of the period), so
  this signal aliased into false low frequencies: the fit matched its
  samples to 40 km and was wrong between them everywhere, not only at
  pericentre.
- **The pericentre.** At e = 0.75 the pericentre pass (1.4 million km)
  takes about 5 days. The residual has harmonics of the orbital frequency
  out to ~80 (still 14 km there); a 12-day grid resolves up to 15.
- **The old fix on the dense grid:** max 9,925 km; over the bound at
  98.6% of times within 2 million km of Neptune and 81.5% beyond
  7 million km.
- **The checker didn't see it fully.** It sampled Nereid at period / 7 =
  51 days, which rarely lands near the pericentre. It now samples
  two-body-arc moons daily.

## Options measured (2010s)

| Form | Fix data per decade | Result on the 3-h grid |
|---|---|---|
| Spline + lines, 12-d samples (the old fix) | 984 coefficients | 9,925 km, 705x the bound |
| Spline + lines about the barycentre, harmonics 1..80 forced, 6-h samples | 4,830 coefficients | 2.8x the bound (more harmonics add nothing; shorter knots would need ~10k coefficients) |
| Osculating elements, fitted as splines | 336-2,484 coefficients | 15-2,600x the bound (pericentre still sharp: Triton's tidal pull and Neptune's J2 peak there) |
| Two-body arcs about Neptune's centre | 1,288 fixes (9,016 numbers) | meets the bound; the wobble forces a fix every ~3 days |
| Cubic Hermite of the correction, about the barycentre | 268 fixes (1,876 numbers) | meets the bound |
| **Two-body arcs about the barycentre (chosen)** | **69-94 fixes (483-658 numbers)** | **meets the bound** |

Fix placement from a 1-, 2- or 6-day Horizons grid gives the same result
(73-77 fixes, 0.82-0.84 of the bound on the 3-h grid), so the fit uses a
1-day grid.

## The form

`data/bodies/moon_fixes.json`, `moons.Nereid.form = "kepler"`, one piece
per decade with Horizons states `s = [x, y, z (km), vx, vy, vz (km/day)]`
at times `t`, relative to the Neptune system barycentre (500@8), and `mu`
= DE440's Neptune system GM (6,836,527.100580 km^3/s^2, Park et al. 2021,
AJ 161, 105) in km^3/day^2. Between two fixes: the two-body arcs from
both (`keplerDrift`, engine/nbody.js), blended with w = s^2 (3 - 2 s),
exact at each fix with continuous velocity. The engine
(engine/moonfixes.js) then takes Neptune's centre off with
`planetCentreOffset` (from the moons' models: Triton's model error moves
it by ~0.2 km). Each decade has a fix on both of its edges, so decades
meet exactly. Fixes are placed greedily at the worst sample, then thinned.

## Result (all decades, 1955-2040)

Bound: max(1e-5 x distance from Neptune's centre, 10 km), 13.4-96.8 km;
fit margin 0.85.

| Decade | Model before, max km | Fixes | Fit, max km (of bound) | Check through the engine, daily, max km (of bound) |
|---|---|---|---|---|
| 1950s (from 1955) | 652,751 | 44 | 80.44 (0.84) | 79.49 (0.83) |
| 1960s | 612,194 | 92 | 71.57 (0.84) | 69.98 (0.87) |
| 1970s | 452,474 | 94 | 73.61 (0.82) | 71.09 (0.85) |
| 1980s | 229,620 | 91 | 72.73 (0.85) | 70.06 (0.85) |
| 1990s | 101,992 | 92 | 81.55 (0.84) | 80.07 (0.83) |
| 2000s | 111,282 | 82 | 75.46 (0.79) | 77.37 (0.81) |
| 2010s | 89,813 | 69 | 76.57 (0.83) | 78.68 (0.85) |
| 2020s | 140,195 | 73 | 79.31 (0.84) | 81.96 (0.86) |
| 2030s | 155,853 | 77 | 67.74 (0.84) | 66.91 (0.81) |

714 fixes in all, 4,998 numbers (the spline fix had 8,451 coefficients).
The fit runs in 15 s. The engine on the 2010s 3-hour grid (29,216
samples, Neptune-centred): max 78.7 km, 0.848 of the bound. Every other
moon is unchanged and still passes. The fit reads the 1-day grid about
500@8 (~33k rows); the checker, the 1-day grid about 500@899.
