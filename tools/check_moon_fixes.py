#!/usr/bin/env python3
"""Check the moon fixes (PL1c system layer) in the engine against Horizons.

1. Every moon and decade in data/bodies/moon_fixes.json: the engine's moon
   (moonfixes.js, so the JavaScript is checked, not the fit tool's numpy)
   against Horizons on a grid the fit never saw (step ~1/7 of the period,
   shifted by a third of a step), before (model) and after (fixes).
   Two-body-arc moons (Nereid) daily instead, shifted by 8 h.
   Pass: after <= max(1e-5 of the moon's distance, 10 km) at every sample
   (bound accepted by the user 2026-12-13).
2. Cassini (read-only, from a v2/data-cassini checkout, --cassini PATH to
   its data/flights/cassini.json): each moon-pinned flyby endpoint
   (moon + offsetKm at the leg's arrival) against Cassini (-82) from
   Horizons, Saturn-centred; and Huygens' jump where its path switches
   from Saturn-centred to Titan-centred legs.

  --only Saturn[:Titan,...]   --decades 2000,2010   --cassini PATH
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import hz_vectors, run_engine_js, J2000_JD, AU_KM  # noqa: E402
from check_horizons import horizons_vectors  # noqa: E402
from fit_moon_fixes import MOONS as DRAWN, OBSERVED, OUT as MOON_FIXES  # noqa: E402

MOONS = DRAWN + [(s, n, h, {"5": "599", "9": "999"}[c]) for s, n, h, c in OBSERVED]

BATCH = 150_000  # samples per headless call (see main)

JS = """async ({ jobs, fixes, endpoints }) => {
  const E = await import('/engine/index.js');
  const run = () => {
    const out = {};
    for (const job of jobs) {
      const m = job.name === 'Moon' ? { elements: E.MOON_ELEMENTS } : E.findOuterMoon(job.system, job.name);
      out[job.id] = job.ts.map((t) => E.computeSatelliteOffset(m.elements, t).posAU);
    }
    out.endpoints = endpoints.map((p) => E.planetocentricEndpointKm(p.primary, p.endpoint, p.t));
    return out;
  };
  E.setMoonFixes(null);
  const before = run();
  E.setMoonFixes(fixes);
  const after = run();
  E.setMoonFixes(null);
  return { before, after };
}"""


def days(iso):
    return (dt.datetime.fromisoformat(iso.replace("Z", "+00:00")) - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--decades")
    ap.add_argument("--fixes", default=MOON_FIXES)
    ap.add_argument("--cassini", help="cassini.json from a v2/data-cassini checkout (read-only)")
    a = ap.parse_args()
    fixes = json.load(open(a.fixes))
    sel = MOONS
    if a.only:
        want = a.only.split(":")
        names = want[1].split(",") if len(want) > 1 else None
        sel = [m for m in MOONS if m[0] in want[0].split(",") and (not names or m[1] in names)]
    decades = a.decades.split(",") if a.decades else None

    jobs, truth = [], {}
    for system, name, hid, cid in sel:
        m = fixes["moons"].get(name)
        if not m:
            continue
        for dec, ch in sorted(m["chunks"].items()):
            if decades and dec not in decades:
                continue
            if ch["pieces"][0].get("form") == "kepler":
                step_min = 47 if system == "Pluto" else 1440  # two-body arcs (Nereid): daily; period / 7 (51 d) never sees the pericentre
            else:
                period = 1 / ch["pieces"][0]["f"][0]
                step_min = max(7, int(period * 1440 / 7))
            lo = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=ch["from"] + step_min / 1440 / 3)
            hi = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=ch["to"])
            rows = hz_vectors(hid, cid, f"{step_min} m", start=lo, stop=hi, chunk_years=2)
            rows = [r for r in rows if ch["from"] <= r[0] - J2000_JD < ch["to"]]
            jid = f"{name}/{dec}"
            truth[jid] = np.array([r[1] for r in rows]) * AU_KM
            jobs.append({"id": jid, "name": name, "system": system, "ts": [r[0] - J2000_JD for r in rows]})

    endpoints, cassini_rows = [], []
    if a.cassini:
        c = json.load(open(a.cassini))
        for leg in c["legs"]:
            tb = leg.get("toBody")
            if leg.get("type") == "planetocentric" and isinstance(tb, dict) and tb.get("moon"):
                endpoints.append({"primary": leg["primaryBody"], "endpoint": tb, "t": days(leg["arrivalDate"]), "moon": tb["moon"],
                                  "date": leg["arrivalDate"]})
        hz = horizons_vectors("-82", [e["t"] + J2000_JD for e in endpoints], center="699", units="KM-S")
        huy = next(cr for cr in c["craft"] if cr["key"] == "huygens")["path"]
        k = next(i for i, leg in enumerate(huy) if leg["primaryBody"] == "Titan")
        sw = huy[k]
        endpoints.append({"primary": "Saturn", "endpoint": "Titan", "t": days(sw["departDate"]), "moon": "Titan", "date": sw["departDate"],
                          "huygens": {"saturn": huy[k - 1]["toBody"]["relPos"], "titan": sw["fromBody"]["relPos"]}})

    # Batches of at most BATCH samples: one call with every moon (Mars alone is
    # 860,000 samples, before and after) returns a result too big for the
    # page, which dies ("Execution context was destroyed") at about 16 s.
    batches, cur, n = [], [], 0
    for job in jobs:
        if cur and n + len(job["ts"]) > BATCH:
            batches.append(cur); cur, n = [], 0
        cur.append(job); n += len(job["ts"])
    batches.append(cur)
    eps = [{k: e[k] for k in ("primary", "endpoint", "t")} for e in endpoints]
    res = {"before": {}, "after": {}}
    for k, batch in enumerate(batches):
        r = run_engine_js(JS, {"jobs": batch, "fixes": fixes, "endpoints": eps if k == 0 else []})
        for tag in ("before", "after"):
            if k == 0:
                res[tag]["endpoints"] = r[tag]["endpoints"]
            res[tag].update({j: v for j, v in r[tag].items() if j != "endpoints"})
    fails = 0
    print("| Moon | Decade | Samples | Before, max km | After, max km | After / bound |")
    print("|---|---|---|---|---|---|")
    for job in jobs:
        tp = truth[job["id"]]
        b = np.linalg.norm(np.array(res["before"][job["id"]]) * AU_KM - tp, axis=1)
        e = np.linalg.norm(np.array(res["after"][job["id"]]) * AU_KM - tp, axis=1)
        q = (e / np.maximum(1e-5 * np.linalg.norm(tp, axis=1), 10.0)).max()
        fails += q > 1
        print(f"| {job['name']} | {job['id'].split('/')[1]}s | {len(tp):,} | {b.max():,.0f} | {e.max():,.2f} | {q:.2f}{' FAIL' if q > 1 else ''} |")
    if a.cassini:
        rows = []
        for i, ep in enumerate(endpoints):
            if "huygens" in ep:
                continue
            key = round(ep["t"] + J2000_JD, 6)
            if key not in hz:
                continue
            tr = np.array(hz[key])
            rows.append((ep["moon"], np.linalg.norm(np.array(res["before"]["endpoints"][i]) - tr),
                         np.linalg.norm(np.array(res["after"]["endpoints"][i]) - tr)))
        print("\nCassini flyby endpoints (moon as drawn + Horizons offset) against Cassini from Horizons, Saturn-centred, km:")
        print("| Moon | Flybys | Before: median / max | After: median / max |")
        print("|---|---|---|---|")
        for moon in sorted({r[0] for r in rows}):
            b = np.array([r[1] for r in rows if r[0] == moon]); e = np.array([r[2] for r in rows if r[0] == moon])
            print(f"| {moon} | {len(b)} | {np.median(b):,.1f} / {b.max():,.1f} | {np.median(e):,.2f} / {e.max():,.2f} |")
        ep = endpoints[-1]
        for tag in ("before", "after"):
            titan = np.array(res[tag]["endpoints"][-1])
            jump = np.linalg.norm(np.array(ep["huygens"]["saturn"]) - (titan + np.array(ep["huygens"]["titan"])))
            print(f"Huygens, switch to Titan-centred legs at {ep['date']}: jump {jump:,.2f} km ({tag})")
    print(f"\n{'PASS' if not fails else f'FAIL ({fails})'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
