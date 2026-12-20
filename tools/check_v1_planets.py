#!/usr/bin/env python3
"""v1's planets against JPL Horizons, before and after the planet fixes
(v1/planet-fixes; src/js/app.js "PLANET FIXES", a port of engine/planetfixes.js
0.8.0), and against the v2 engine with the same fixes:

  1. Horizons planet centres (Mercury..Neptune, Pluto), Sun-centred, ecliptic
     J2000, UT, every 5 days over 1955-2040: the same cached responses as
     check_planets_horizons.py (sources/horizons/fit_horizons_path);
  2. v1 with planet_fixes.json blocked ("before": the analytic model) and as
     shipped ("after"): worst distance from Horizons per planet;
  3. v1 as shipped vs the v2 engine with setPlanetFixes at the same dates:
     within 1 km (same data, same arithmetic).
Pass: after <= 1e-5 x the planet's distance from the Sun (the plan's bound) plus
the moon-offset allowance (Earth 28.5 km, Pluto 2.1 km: planets.md), and v1 vs
v2 within 1 km.

    tools/.venv/bin/python tools/check_v1_planets.py
"""
import os
import socket
import subprocess
import sys
import time

import numpy as np
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import PLANETS, hz_vectors, J2000_JD, AU_KM  # noqa: E402

V1_JS = """(jobs) => { const V = window.__VERIFY__, out = {};
  for (const j of jobs) out[j.name] = j.ts.map((t) => (j.name === 'Pluto'
    ? V.computeSmallBodyState(V.SMALL_BODIES.pluto.elements, t) : V.computeStateVector(V.PLANET_ELEMENTS[j.name], t)).pos);
  return out; }"""
V2_JS = """async (a) => { const E = await import('/engine/index.js');
  E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  const out = {};
  for (const j of a) out[j.name] = j.ts.map((t) => (j.name === 'Pluto'
    ? E.computeSmallBodyState(E.SMALL_BODIES.pluto.elements, t) : E.computeStateVector(E.PLANET_ELEMENTS[j.name], t)).pos);
  return out; }"""


def main():
    truth, jobs = {}, []
    for name, hid in PLANETS:
        truth[name] = hz_vectors(hid, "10", "5 d")
        jobs.append({"name": name, "ts": [r[0] - J2000_JD for r in truth[name]]})
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    errors = []
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            res = {}
            for label, block in (("before", True), ("after", False)):
                pg = b.new_page()
                pg.on("pageerror", lambda e: errors.append(str(e)))
                if block:
                    pg.route("**/data/bodies/planet_fixes.json*", lambda r: r.abort())
                pg.goto(f"http://127.0.0.1:{port}/index.html")
                pg.wait_for_function("window.__VERIFY__ && window.__VERIFY__.PLANET_ELEMENTS", timeout=120000)
                res[label] = pg.evaluate(V1_JS, jobs)
            pg = b.new_page()
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/engine/README.md")
            res["v2"] = pg.evaluate(V2_JS, jobs)
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=5)
    fails = 0
    print(f"{'planet':8} {'before km':>14} {'after km':>10} {'after/(1e-5 r)':>15} {'v1 vs v2 km':>12}")
    for name, _ in PLANETS:
        tp = np.array([r[1] for r in truth[name]])
        err = {k: np.linalg.norm((np.array(res[k][name]) - tp) * AU_KM, axis=1) for k in ("before", "after")}
        bound = np.linalg.norm(tp, axis=1) * AU_KM * 1e-5
        extra = {"Earth": 28.5, "Pluto": 2.1}.get(name, 3.0)   # moon-offset closure, planets.md
        ratio = float(np.max(err["after"] / (bound + extra)))
        d12 = float(np.max(np.linalg.norm((np.array(res["after"][name]) - np.array(res["v2"][name])) * AU_KM, axis=1)))
        ok = ratio <= 1.0 and d12 <= 1.0
        fails += not ok
        print(f"{name:8} {err['before'].max():14,.0f} {err['after'].max():10,.0f} {ratio:15.2f} {d12:12.4f}  {'PASS' if ok else 'FAIL'}")
    print(f"dates per planet: {len(jobs[0]['ts'])}; page errors: {'; '.join(errors[:3]) or 'none'}")
    fails += bool(errors)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
