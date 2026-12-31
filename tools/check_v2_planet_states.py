#!/usr/bin/env python3
"""Checks the exact planet states the v2 build puts with each flight (PL1b:
path files' planetStates, index records' for flat-schema flights).

For every flight and both leg sets (the path file's, with planet_stay
placeholders, and v1's full legs), the v2 engine samples the drawn path
(200 dates over the span plus 9 inside every leg) in four set-ups:

  A  all planet fixes loaded (the whole file = every chunk), no states
  B  all fixes + the flight's states            must equal A to 1e-9 AU
  C  no chunks (but those its coasts need,
     index coastPlanets), only its states       equals A where the path
                                                depends only on leg ends
                                                and flyby states
  D  no chunks, no states                       the jump PL1b removes

C's differences are listed per flight and leg type: they are where the
path follows a planet continuously (planet_stay, planet-centred legs,
loiters at Lagrange points, between legs), which the planet chunk of the
view date supplies, and Lambert legs ending at a Lagrange point (the
engine's per-day Lagrange cache is shared with those loiters). Exit 1 if B fails, or C differs on a Lambert or
flat-schema stretch by more than 1e-9 AU.

    tools/.venv/bin/python tools/check_v2_planet_states.py [--only key,key]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

AU_KM = 149597870.7
TOL_AU = 1e-9
# The chunks round the planet fixes to 1e-11 AU; a coast flown on them carries that 1.2 m through flybys
# and perihelia (Parker: 0.35 km by December 2019, 2026-12-22; the coasts' own bound is 1,000 km).
# BepiColombo's coasts start at closest approach, 165-236 km above Mercury, where 1.2 m counts for more: 23.9 km at the
# end of the 443 days from 2023-06-19. Rounding the whole planet table the same way gives 24.1 km there (2026-12-22),
# so it is the rounding, not a missing chunk (that would be thousands of km).
# Lucy's coasts start and end at Earth flybys, in 2030 at 7,099 km from its centre: the same rounding alone gives 29.4 km at the
# end of 2031 and 6.4 km in December 2024 (2026-12-23); this check's own dates see 21.5 km.
# OSIRIS-REx's coast from its 2025 flyby of Earth, 3,443 km up: the same rounding alone gives 11.9 km by March 2027, and
# this check sees 11.9 km (2026-12-24).
# Hayabusa's calculated way out starts 200 km above Earth: the same rounding alone gives 10.9 km in October 2003, and this
# check sees 10.8 km (2026-12-27).
# Dawn's coast from November 2008 ends 549 km above Mars: the same rounding alone gives 2.05 km on the way there, and this
# check sees 2.03 km (2026-12-31).
COAST_TOL_KM = {"dawn": 5.0, "hayabusa": 15.0, "bepicolombo": 30.0, "lucy": 30.0, "osiris_rex": 15.0}

JS = """async (only) => {
  const E = await import('/engine/index.js');
  const man = await (await fetch('/v2/data/manifest.json')).json();
  const index = await (await fetch('/v2/data/' + man.index)).json();
  const whole = await (await fetch('/data/bodies/planet_fixes.json')).json();
  const table = index.planets.chunks;
  // a coast is flown on the planet fixes: the loader brings its chunks with the path (engine 0.26.0)
  const chunks = {};
  const coastChunks = async (rec) => { for (const id of rec.coastPlanets || []) {
    chunks[id] = chunks[id] || await (await fetch('/v2/data/' + table.find((c) => c.id === id).file)).json();
    E.addPlanetFixChunk(chunks[id]); } };
  const res = {};
  for (const key of index.order) {
    if (only && !only.includes(key)) continue;
    const { planetStates: recStates, ...rec } = index.flights[key];
    const variants = [];
    let states = recStates || {};
    if (rec.files.path) {
      const p = await (await fetch('/v2/data/' + rec.files.path)).json();
      states = p.planetStates || {};
      variants.push(['path legs', { ...rec, legs: p.legs, ...(p.physical && { physical: p.physical }) }]);     // as the loader does: a coast without its thrust is another path
    }
    variants.push(['full legs', await (await fetch('/data/flights/' + key + '.json')).json()]);
    res[key] = { states: Object.keys(states).length, variants: {} };
    for (const [vname, raw] of variants) {
      E.registerFlight(key, raw);
      const { launchDays: a, arrivalDays: b } = E.getFlightDates(key);
      const ts = Array.from({ length: 200 }, (_, i) => a - 10 + (b - a + 20) * (i + 0.5) / 200);
      const bounds = raw.legs ? E.getLegBoundaries(key) : [];
      for (const l of bounds) if (l.aDays > l.dDays) for (let i = 1; i < 10; i++) ts.push(l.dDays + (l.aDays - l.dDays) * i / 10);
      const kind = (t) => {
        if (!raw.legs) return 'flat';
        const l = bounds.find((x) => t >= x.dDays && t <= x.aDays);
        if (!l) return t < a || t > b ? 'outside span' : 'between legs';
        // A Lambert leg ending at a Lagrange point takes the point from the
        // engine's once-per-day Lagrange cache (v1's), filled by whichever
        // query of that day comes first (often a loiter sample, which
        // follows the planet continuously): listed apart.
        const lg = raw.legs[l.index] || {}, lp = (x) => typeof x === 'string' && /_L[1245]$/.test(x);
        return l.type === 'lambert' && (lp(lg.fromBody) || lp(lg.toBody)) ? 'lambert (L-point end)' : lg.model === 'nbody' ? 'coast' : l.type;
      };
      const sample = () => ts.map((t) => { const p = E.flightPositionAt(key, t); return p ? [p[0], p[1], p[2]] : null; });
      E.setPlanetFixes(whole); const A = sample();
      E.addPlanetStates(states); const B = sample();
      E.declarePlanetFixChunks(table); await coastChunks(rec); E.addPlanetStates(states); const C = sample();
      E.declarePlanetFixChunks(table); await coastChunks(rec); const D = sample();
      const d = (x, y) => (x && y) ? Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]) : ((x == null) === (y == null) ? 0 : Infinity);
      const out = { n: ts.length, B: 0, C: 0, D: 0, cByKind: {} };
      ts.forEach((t, i) => {
        out.B = Math.max(out.B, d(A[i], B[i]));
        const c = d(A[i], C[i]), k = kind(t);
        out.C = Math.max(out.C, c); out.D = Math.max(out.D, d(A[i], D[i]));
        out.cByKind[k] = Math.max(out.cByKind[k] || 0, c);
      });
      res[key].variants[vname] = out;
    }
  }
  E.setPlanetFixes(null);
  return res;
}"""

EXACT_KINDS = {"lambert", "flat", "gravity_assist"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", help="comma-separated flight keys")
    a = ap.parse_args()
    res = run_engine_js(JS, a.only.split(",") if a.only else None)
    fails, listed = [], []
    worst_b = worst_c_exact = worst_d = 0.0
    print(f"{'flight':<22}{'states':>7}  {'variant':<10}{'B km':>9}{'C km':>12}{'D km':>12}  C by leg type (km, > 1e-9 AU only)")
    for key, r in res.items():
        for vname, v in r["variants"].items():
            worst_b = max(worst_b, v["B"])
            worst_d = max(worst_d, v["D"])
            over = {k: x for k, x in v["cByKind"].items() if x > TOL_AU}
            exact_bad = {k: x for k, x in over.items() if k in EXACT_KINDS or (k == "coast" and x > COAST_TOL_KM.get(key, 1.0) / AU_KM)}
            worst_c_exact = max([worst_c_exact] + [x for k, x in v["cByKind"].items() if k in EXACT_KINDS])
            if v["B"] > TOL_AU:
                fails.append(f"{key} ({vname}): states change the all-chunks path by {v['B'] * AU_KM:.3g} km")
            if exact_bad:
                fails.append(f"{key} ({vname}): no-chunk path differs on " + ", ".join(f"{k} {x * AU_KM:.3g} km" for k, x in exact_bad.items()))
            if over:
                listed.append((key, vname, over))
            print(f"{key:<22}{r['states']:>7}  {vname:<10}{v['B'] * AU_KM:>9.2g}{v['C'] * AU_KM:>12,.0f}{v['D'] * AU_KM:>12,.0f}  "
                  + ", ".join(f"{k} {x * AU_KM:,.0f}" for k, x in sorted(over.items(), key=lambda kv: -kv[1])))
    n_states = sum(r["states"] for r in res.values())
    print(f"\n{len(res)} flights, {n_states} states. B (all chunks, with vs without states): max {worst_b:.1e} AU. "
          f"C on Lambert / flyby / flat-schema stretches: max {worst_c_exact:.1e} AU. D (no chunks, no states): max {worst_d * AU_KM:,.0f} km.")
    kinds = {}
    for key, vname, over in listed:
        for k in over:
            kinds.setdefault(k, set()).add(key)
    if kinds:
        print("C differs (needs the view date's chunk) on: " + "; ".join(f"{k}: {len(v)} flights" for k, v in sorted(kinds.items())))
    if fails:
        print(f"\n{len(fails)} FAILURE(S):")
        for f in fails:
            print("  " + f)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
