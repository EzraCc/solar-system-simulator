#!/usr/bin/env python3
"""Earth and the Moon apart in coast legs (engine 0.23.0), checked against JPL Horizons.

docs/fit-reports/earth-moon-coasts.md: STEREO-A's 2006-07 phasing loops and
lunar swing-by can't be followed with Earth and the Moon as one point at the
barycentre. This integrates the engine's own coast (engine/coastlegs.js
integrateCoast) from the Horizons state at the start of each stretch with no
manoeuvre and compares it with Horizons at every held sample in the stretch,
for four models:

  one point     Earth and Moon as one point at the analytic barycentre (the engine before 0.23.0)
  one point+H   one point at the barycentre corrected to Horizons' (ephemeris.emb)
  apart         Earth and Moon apart (lunar.js, Meeus ch. 47), analytic barycentre
  apart+H       apart, barycentre corrected to Horizons' (the 0.23.0 coast with ephemeris.emb)

Also: the engine's Moon (lunar.js) against Horizons' Moon minus Earth, hourly.
Forces: the Sun with its 1PN term, the planets, radiation pressure as a
sphere (beta 1.18e-5, the diagnosis's value). The barycentre correction
points are 5 days apart (Horizons body 3 minus the analytic elements).

Horizons responses come from the cache (tools/.cache, sources/horizons);
nothing is fetched that the diagnosis didn't already hold.

    tools/.venv/bin/python tools/check_earth_moon_coasts.py [--strict]

--strict fails if apart+H misses any stretch by more than LIMIT_KM or the
Moon is off by more than MOON_LIMIT_KM.
"""
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_fit as hf  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

UTC = dt.timezone.utc
T0, T1 = dt.datetime(2006, 10, 27, tzinfo=UTC), dt.datetime(2007, 6, 1, tzinfo=UTC)
BETA = 1.18e-5
EMB_STEP_DAYS = 5
LIMIT_KM = 1000.0          # the shape bound of bound mode "event"
MOON_LIMIT_KM = 25.0
# Stretches with no manoeuvre (the operations reports' list), as in the diagnosis.
STRETCHES = [("2006-11-03T00:00", "2006-11-14T00:00"), ("2006-11-18T00:00", "2006-12-06T00:00"),
             ("2006-12-07T00:00", "2006-12-13T00:00"), ("2006-12-17T06:00", "2006-12-21T00:00"),
             ("2006-12-22T00:00", "2007-01-08T00:00"), ("2007-01-09T00:00", "2007-01-18T00:00"),
             ("2007-01-19T00:00", "2007-03-01T00:00")]
MODELS = [("one point", False, False), ("one point+H", False, True), ("apart", True, False), ("apart+H", True, True)]


def pull_body(target, step="1 h"):
    p = hf.Pull(target, "500@10", "AU-D")
    cur = T0
    while cur < T1:
        nxt = min(T1, cur + dt.timedelta(days=60))
        p.fetch(cur, nxt, step)
        cur = nxt
    return p.arrays()


JS = r"""async (a) => {
  const C = await import('/engine/coastlegs.js');
  const L = await import('/engine/lunar.js');
  const K = await import('/engine/kepler.js');
  const B = await import('/engine/bodies.js');
  const T = await import('/engine/time.js');
  const P = await import('/engine/planetfixes.js');
  const AU = 149597870.7;
  const utc = (s) => T.daysSinceJ2000(T.parseFlightDate(s));
  const toTT = (t) => t + P.ttMinusUtcSeconds(t) / 86400;
  const moon = a.moonT.map((t) => L.moonGeocentricKm(t));
  // barycentre correction points: Horizons minus the analytic elements (at the TT time of each UTC sample)
  const an = (t) => K.computeStateVectorAnalytic(B.PLANET_ELEMENTS.Earth, t).pos;
  const points = a.emb.map((q) => {
    const t = toTT(utc(q.iso)), h = 0.01, p = an(t), m = an(t - h), n = an(t + h);
    return [q.iso, ...[0, 1, 2].map((j) => (q.pos[j] - p[j]) * AU), ...[0, 1, 2].map((j) => (q.vel[j] - (n[j] - m[j]) / (2 * h)) * AU / 86400)];
  });
  const emb = C.embSpec({ points });
  const out = [];
  for (const s of a.stretches) {
    const t0 = toTT(utc(s.iso[0])), tts = s.iso.map((x) => toTT(utc(x))), t1 = tts[tts.length - 1];
    const row = { from: s.iso[0], to: s.iso[s.iso.length - 1], models: [] };
    for (const [name, moonOn, h] of a.models) {
      const t = performance.now();
      const seg = C.integrateCoast({ t0, pos: s.pos[0], vel: s.vel[0], t1, planets: true, relativity: true,
        srp: { beta: a.beta }, emb: h ? emb : null, moon: moonOn, ...(a.opts || {}) });
      let worst = 0, at = null;
      for (let k = 0; k < tts.length; k++) {
        const q = C.coastSample(seg, tts[k]).pos;
        const d = Math.hypot(q[0] - s.pos[k][0], q[1] - s.pos[k][1], q[2] - s.pos[k][2]) * AU;
        if (d > worst) { worst = d; at = s.iso[k]; }
      }
      row.models.push({ name, worstKm: worst, at, samples: seg.ts.length, nearSamples: seg.near.filter((x) => x >= 0).length,
                        ms: performance.now() - t });
    }
    out.push(row);
  }
  return { moon, points: points.length, out };
}"""


def main():
    strict = "--strict" in sys.argv
    sc = hf.Pull("-234", "500@10", "AU-D")
    g0 = dt.datetime(2006, 10, 26, 12, tzinfo=UTC)
    sc.fetch(g0, g0 + dt.timedelta(days=366), "6 h")
    ds, _, P, V = sc.arrays(since=T0, until=T1)
    eds, _, PE, _ = pull_body("399")
    _, _, PM, _ = pull_body("301")
    bds, _, PB, VB = pull_body("3")

    # the engine's Moon against Horizons, hourly
    moon_t = [hf.tdb_jd(d) - 2451545.0 for d in eds]
    emb_pts = [{"iso": hf.iso(d), "pos": PB[i].tolist(), "vel": VB[i].tolist()}
               for i, d in enumerate(bds) if (d - bds[0]).total_seconds() % (EMB_STEP_DAYS * 86400) == 0]
    stretches = []
    for a, b in STRETCHES:
        i0, i1 = ds.index(hf.utc(a + ":00Z")), ds.index(hf.utc(b + ":00Z"))
        stretches.append({"iso": [hf.iso(d) for d in ds[i0:i1 + 1]], "pos": P[i0:i1 + 1].tolist(), "vel": V[i0:i1 + 1].tolist()})
    res = run_engine_js(JS, {"moonT": moon_t, "emb": emb_pts, "stretches": stretches, "models": MODELS, "beta": BETA,
                                   "opts": json.loads(os.environ.get("COAST_OPTS", "{}"))})

    geo = (PM - PE) * hf.AU_KM
    merr = np.linalg.norm(np.array(res["moon"]) - geo, axis=1)
    print(f"Moon (lunar.js, Meeus ch. 47) vs Horizons 301 - 399, {len(merr)} hourly samples 2006-10-27 .. 2007-06-01: "
          f"max {merr.max():.1f} km, rms {np.sqrt((merr ** 2).mean()):.1f} km")
    print(f"barycentre correction: {res['points']} points, {EMB_STEP_DAYS} days apart\n")
    print(f"{'stretch (UTC)':34s}" + "".join(f"{m[0]:>14s}" for m in MODELS) + "   samples (near a body), ms")
    worst = 0.0
    for r in res["out"]:
        cells = "".join(f"{m['worstKm']:>11,.1f} km" for m in r["models"])
        last = r["models"][-1]
        worst = max(worst, last["worstKm"])
        print(f"{r['from'][:16]} .. {r['to'][:16]}{cells}   {last['samples']} ({last['nearSamples']}), {last['ms']:.0f}")
    ok = worst <= LIMIT_KM and merr.max() <= MOON_LIMIT_KM
    print(f"\napart+H worst {worst:,.1f} km (limit {LIMIT_KM:,.0f}); Moon worst {merr.max():.1f} km (limit {MOON_LIMIT_KM:.0f}): "
          + ("PASS" if ok else "FAIL"))
    if strict and not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
