#!/usr/bin/env python3
"""Launches near Earth against JPL (engine/departure.js, 0.43.0). Rows from the files JPL's Horizons uses (NAIF kernels held
in sources/naif, sources/clean; Earth-centred, ecliptic J2000, km, UTC), which nothing here was fitted to:

- After a departure meets its path, the path goes on under Earth's pull, through the same known points. It was an arc about
  the Sun alone, 1,000 to 2,600 km off New Horizons, Parker, and STEREO-A for hours to days.
- The craft leaves its parking orbit where its own path was lowest: inside the published burn, for an escape and for
  STEREO-A's orbit still bound to Earth alike. (Published times: docs/audits/*.md, "Launch".)
- The known points don't move, nothing jumps, the Solar System view's path is untouched, and a stretch is left alone where
  its points are made up (an `estimate`) or where it hides a burn (Pioneer 11: worked back, it comes out of the Earth).

    tools/.venv/bin/python tools/check_launch_jpl.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_v2_data import flight_agencies  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402
from launch_report import load  # noqa: E402

# spkezr(craft, t, ECLIPJ2000, NONE, Earth): nh_recon_e2j_v1.bsp, spp_nom_20180812_20251001_v041_RO8.bsp, stereo_a_clean.bsp
ROWS = {
    "new_horizons": [
        ("2006-01-19T19:51:00Z", [-12037.1, -787.6, -5546.0]),
        ("2006-01-19T20:30:00Z", [-39949.1, -16736.2, -4310.2]),
        ("2006-01-19T22:00:00Z", [-100422.1, -52078.2, -845.6]),
        ("2006-01-20T01:00:00Z", [-219000.0, -121560.7, 6132.9]),
        ("2006-01-21T00:00:00Z", [-1118404.1, -648638.3, 59332.6]),
        ("2006-01-23T00:00:00Z", [-2988134.8, -1744339.4, 170021.3]),
    ],
    "psp": [
        ("2018-08-12T08:16:00Z", [-9674.6, -1361.2, -6237.4]),
        ("2018-08-12T09:00:00Z", [-33231.1, -27887.5, -11594.2]),
        ("2018-08-12T16:00:00Z", [-237578.5, -265240.7, -54993.0]),
        ("2018-08-13T12:00:00Z", [-813281.2, -934759.3, -176969.0]),
        ("2018-08-15T00:00:00Z", [-1846221.7, -2136574.3, -395923.3]),
    ],
    "stereo_a": [
        ("2006-10-26T01:13:00Z", [4965.7, 4239.3, -1214.6]),
        ("2006-10-26T01:30:00Z", [-1884.8, 7216.0, -7605.2]),
        ("2006-10-26T02:15:00Z", [-18132.5, 6083.9, -15268.3]),
        ("2006-10-26T06:00:00Z", [-66412.5, -9893.3, -26503.0]),
        ("2006-10-27T00:00:00Z", [-181319.0, -69339.4, -33674.4]),
        ("2006-10-28T12:00:00Z", [-292902.1, -145273.3, -24061.3]),
    ],
}
WAY_OUT_KM, AFTER_KM = 150, 20      # off the rows before and after the first known point (measured: 124 and 14 at most)
# minutes after liftoff: the published burn that left the parking orbit, first ignition to last burnout
BURNS = {"new_horizons": (32.4, 44.3), "psp": (22.4, 39.0), "stereo_a": (17.2, 20.1), "stereo_b": (17.2, 20.1), "dawn": (51.6, 57.2), "hayabusa2": (99.4, 103.5)}
ESTIMATE, BURN_INSIDE = "tianwen2", "pioneer_11"

JS = r"""async ({ planets, small, table, flights, rows }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(planets); E.setSmallBodyFixes(small);
  const day = (s) => E.daysSinceJ2000(E.parseFlightDate(s)), d3 = (a, b) => Math.hypot(...a.map((q, j) => q - b[j])), out = {};
  const earth = (t) => E.computeStateVector(E.PLANET_ELEMENTS.Earth, t).pos, km = (p, t) => p.map((q, j) => (q - earth(t)[j]) * E.AU_KM);
  for (const f of flights) {
    E.registerFlight(f.key, f);
    const m = E.getDepartureModel(f.key, { table }), sun = (t) => km(E.flightPositionAt(f.key, t), t), join = m.tJoin ?? m.tEnd;
    const drawn = (t) => m.posKm(t) || sun(t);             // what the Earth view draws
    const o = out[f.key] = { kind: m.kind, leaves: (m.tDep - m.tL) * 1440, joins: (join - m.tL) * 24, ends: (m.tEnd - m.tL) * 24, c3: m.c3KmS2 ?? null, n: (m.stretches || []).length,
      rows: (rows[f.key] || []).map(([t, p]) => [t, day(t) < join, d3(drawn(day(t)), p), d3(sun(day(t)), p)]) };
    o.points = 0; o.fast = 0; o.low = Infinity;
    for (const l of f.legs) {
      if (!l.toBody || !l.toBody.fixedPos) break;
      const t = day(l.arrivalDate);
      if (t >= join - 1e-9 && t <= m.tEnd + 1e-9) o.points = Math.max(o.points, d3(drawn(Math.min(t, m.tEnd)), km(l.toBody.fixedPos, t)));
    }
    o.handover = d3(m.posKm(m.tEnd), sun(m.tEnd));
    let was = null;                                       // a jump shows as speed
    for (let k = 0; k <= 20000; k++) {
      const t = m.tI + (k / 20000) ** 3 * (m.tEnd - m.tI), p = m.posKm(t);
      o.low = Math.min(o.low, Math.hypot(...p));
      if (was && t - was[0] > 1e-7) o.fast = Math.max(o.fast, d3(p, was[1]) / (t - was[0]) / 86400);
      was = [t, p];
    }
    const t0 = performance.now(); for (let k = 0; k < 500; k++) m.posKm(m.tL + (k / 500) * (m.tEnd - m.tL));
    o.perPos = (performance.now() - t0) / 500; o.kept = E.getDepartureModel(f.key, { table }) === m && o.perPos < 1;
  }
  return out;
}"""


def main():
    bad = []

    def ok(what, good):
        print(("ok   " if good else "FAIL ") + what)
        if not good:
            bad.append(what)

    names = flight_agencies()
    keys = [*BURNS, ESTIMATE, BURN_INSIDE]
    got = run_engine_js(JS, {"planets": load("bodies", "planet_fixes.json"), "small": load("bodies", "small_body_fixes.json"), "table": load("catalog", "launch_sites.json"),
                             "rows": ROWS, "flights": [{**load("flights", k + ".json"), "agencies": names.get(k) or ["NASA"], "key": k} for k in keys]})
    for k, (lo, hi) in BURNS.items():
        r = got[k]
        ok(f"{k}: leaves {r['leaves']:.1f} min after liftoff, inside the published burn ({lo} to {hi})", r["kind"] == "fix" and lo <= r["leaves"] <= hi)
        for t, before, off, sun in r["rows"]:
            ok(f"  {t} {'way out' if before else 'after  '}: {off:6.1f} km from JPL (the arc about the Sun: {sun:,.0f})", off < (WAY_OUT_KM if before else AFTER_KM))
        ok(f"  {r['n']} stretches, {r['joins']:.2f} to {r['ends']:.1f} h: every known point kept ({r['points']:.4f} km at most), handed over {r['handover']:.3f} km off",
           r["n"] >= 2 and r["points"] < 0.01 and r["handover"] < 1)
        ok(f"  no jump and never underground (at most {r['fast']:.1f} km/s, {r['low'] - 6371:.0f} km up at the lowest); worked out once", r["fast"] < 17 and r["low"] > 6370.5 and r["kept"])
    for k in ("stereo_a", "stereo_b"):
        ok(f"{k}: still bound to Earth, c3 {got[k]['c3'] or 0:.2f} km2/s2 (JPL -1.88)", got[k]["c3"] is not None and abs(got[k]["c3"] + 1.88) < 0.1)
    c3 = got["new_horizons"]["c3"] or 0
    ok(f"New Horizons: c3 {c3:.2f} km2/s2 (JPL 157.75)", abs(c3 - 157.75) < 0.2)
    ok(f"{ESTIMATE}: its points are made up, so its stretches are left alone", got[ESTIMATE]["n"] == 0)
    r = got[BURN_INSIDE]
    ok(f"{BURN_INSIDE}: a burn inside its stretch, left as it was ({r['points']:.3f} km from the known points)", r["points"] < 10 and r["fast"] < 17)
    print(f"{len(bad)} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
