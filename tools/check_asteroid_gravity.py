#!/usr/bin/env python3
"""Vesta's and Ceres's gravity in coasts (engine 0.32.0, physical.smallBodies), against Dawn's own record.

The coast engine flies Dawn from one checked state (tools/clean_record.py) for a day through quiet stretches near each
asteroid, where neither engine nor thruster fired and the record doesn't jump, and is compared every hour. The
asteroid is where the mission's file has it, given to the engine as small-body fixes. Each stretch is flown three times:
without the asteroid, with its mass alone, and with its flattening J2 (what the app flies). J2 leaves out the lumps:
up to 4% of Vesta's pull at the surface and 0.3% of Ceres's, falling with distance, so low orbits drift most.

Needs the mission's files (tools/fetch_trajectory_files.py dawn); skipped without them.

    tools/.venv/bin/python tools/check_asteroid_gravity.py [--list]     # --list: every quiet day found, by distance
"""
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clean_record  # noqa: E402
import horizons_data_check as C  # noqa: E402
import horizons_fit as hf  # noqa: E402
from check_planets_horizons import ROOT, run_engine_js  # noqa: E402
from fetch_trajectory_files import local_path, manifest_path  # noqa: E402

FIX_H = 6                   # the asteroid's fixes, hours apart: this checks the pull, not how sparse fixes may be
SRP = {"cr": 1.3, "areaM2": 40}     # as tools/thrust_refit.py flies Dawn
WINDOWS = {"vesta": ("2011-05-05", "2012-09-10"), "ceres": ("2015-01-05", "2018-10-20")}
# asteroid, start (UTC), mass (kg, near enough for light pressure), most the day may miss by (km): measured 2026-12-23, rounded up
DAYS = [("vesta", "2011-06-28T00:00:00Z", 1000, 0.1), ("vesta", "2011-08-12T00:00:00Z", 1000, 1), ("vesta", "2011-10-15T00:00:00Z", 1000, 3),
        ("vesta", "2012-08-12T00:00:00Z", 1000, 0.2), ("vesta", "2012-08-27T00:00:00Z", 1000, 0.5), ("ceres", "2015-05-03T00:00:00Z", 800, 1),
        ("ceres", "2015-09-13T00:00:00Z", 800, 4), ("ceres", "2016-01-31T00:00:00Z", 800, 8), ("ceres", "2018-10-18T00:00:00Z", 800, 2)]

JS = r"""async ({ fixes, bodies, runs }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(fixes);
  E.setSmallBodyFixes({ bodies });
  const tt = (t) => t + E.ttMinusUtcSeconds(t) / 86400;
  return runs.map((r) => {
    const s = r.rows[0], end = r.rows[r.rows.length - 1], out = [];
    for (const how of ['none', 'mass', 'full']) {
      const small = how === 'none' ? [] : [r.body];
      const table = E.planetTable(tt(s[0]), tt(end[0]), E.PLANET_TABLE_DAYS, true, small);
      if (how === 'mass') for (const q of table.small) q.reach = 0;
      const seg = E.integrateCoast({ t0: tt(s[0]), pos: s[1], vel: s[2], t1: tt(end[0]), table, bodies: small, srp: { ...r.srp, massKg: r.kg } });
      let worst = 0;
      for (const q of r.rows) {
        const p = E.coastSample(seg, tt(q[0])).pos;
        worst = Math.max(worst, Math.hypot(p[0] - q[1][0], p[1] - q[1][1], p[2] - q[1][2]) * E.AU_KM);
      }
      out.push(worst);
    }
    return out;
  });
}"""


def quiet(flags, a, b):
    """No thrust, burn, or jump flagged between two ISO times (low down, and on the spirals, the check can miss thrust)."""
    return not any(e["from"] < b and e["to"] > a for e in flags["events"] + flags["continuousThrust"])


def days_since(d):
    return hf.jd_utc(d) - 2451545.0


e_ = np.radians(C.OBLIQUITY_J2000_DEG)
ECL = np.array([[1, 0, 0], [0, np.cos(e_), np.sin(e_)], [0, -np.sin(e_), np.cos(e_)]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    with open(manifest_path("dawn")) as f:
        man = json.load(f)
    if any(not os.path.exists(local_path("dawn", e)) for e in man["files"] if e.get("url")):
        print("skip  Dawn's trajectory files aren't here (tools/fetch_trajectory_files.py dawn)")
        return 0
    flags = clean_record.checked("dawn")
    pull = clean_record.CleanPull("dawn", "-203")
    pl = C.with_small("dawn", man, C.de_path("dawn", man))
    hour, day = dt.timedelta(hours=1), dt.timedelta(days=1)
    todo = DAYS
    if args.list:
        todo = []
        for body, (a, b) in WINDOWS.items():
            d, end = hf.utc(a + "T00:00:00Z"), hf.utc(b + "T00:00:00Z")
            while d < end:
                if quiet(flags, hf.iso(d), hf.iso(d + day)):
                    todo.append((body, hf.iso(d), 1000 if body == "vesta" else 800, None))
                d += day
    runs, fixes = [], {}
    for body, start, kg, limit in todo:
        t0 = hf.utc(start)
        ds = [t0 + k * hour for k in range(25)]
        et = np.array([C.et_of(d) for d in ds])
        x = pull.states(et) @ np.kron(np.eye(2), ECL).T
        if np.isnan(x).any():
            continue
        fd = [t0 + k * FIX_H * hour for k in range(-16, 21)]
        p, v = pl.state_from_sun(body.capitalize(), np.array([C.et_of(d) for d in fd]))
        p, v = p @ ECL.T / hf.AU_KM, v @ ECL.T / hf.AU_KM * 86400
        fixes.setdefault(body, {}).update({hf.jd_utc(d): [hf.jd_utc(d), *map(float, q), *map(float, w)] for d, q, w in zip(fd, p, v)})
        r = np.linalg.norm(x[:, :3] - pl.from_sun(body.capitalize(), et) @ ECL.T, axis=1)
        runs.append({"body": body, "kg": kg, "srp": SRP, "start": start, "limit": limit, "r": [float(r.min()), float(r.max())],
                     "rows": [[days_since(d), list(map(float, q[:3] / hf.AU_KM)), list(map(float, q[3:] / hf.AU_KM * 86400))] for d, q in zip(ds, x)]})
    bodies = {b: {"fixes": [q[k] for k in sorted(q)], "windows": [{"from": min(q) - 2451545, "to": max(q) - 2451545, "flight": "dawn", "ca": 0}]}
              for b, q in fixes.items()}
    with open(os.path.join(ROOT, "data", "bodies", "planet_fixes.json")) as f:
        planets = json.load(f)
    fails = 0
    for r, (none, mass, full) in zip(runs, run_engine_js(JS, {"fixes": planets, "bodies": bodies, "runs": runs})):
        ok = r["limit"] is None or full <= r["limit"]
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {r['body'].capitalize()} {r['start'][:10]}, {r['r'][0]:,.0f} to {r['r'][1]:,.0f} km from its centre: a day flown to "
              f"{full:,.3f} km ({mass:,.3f} by mass alone, {none:,.1f} without it" + (f"; limit {r['limit']})" if r["limit"] else ")"))
    print(f"checks: {len(runs)}, failed: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
