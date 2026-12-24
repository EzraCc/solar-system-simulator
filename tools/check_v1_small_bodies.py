#!/usr/bin/env python3
"""v1's small-body fixes (src/js/app.js, "SMALL-BODY FIXES", a port of
engine/smallbodyfixes.js 0.17.0) against the v2 engine, headless:

  1. positions: every fixed body at dates across its windows and show
     intervals (v1 RK4 vs the engine's RKF 7(8)). Printed, not judged:
     they agreed to 0.014 km when v1 was frozen (ae783ff), and v2's engine
     and planet positions have improved since, which v1 doesn't follow;
  2. shown / hidden: the same answer at every date;
  3. Lucy in v1: the drawn craft-to-body distance at each flyby against
     the timeline's Horizons distance (within 1 km);
  4. without fixes the old elements are used (a body with none).

v1 is frozen (2026-12-20): the data are its own snapshot in v1/data/, so
bodies and fixes added to data/ since are not looked for in v1.

    tools/.venv/bin/python tools/check_v1_small_bodies.py
"""
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1_DATA = os.path.join(ROOT, "v1", "data")       # v1 is frozen and reads this snapshot, not data/
AU = 149597870.7
J2000 = 2451545.0


def main():
    data = json.load(open(os.path.join(V1_DATA, "bodies", "small_body_fixes.json")))
    lucy = json.load(open(os.path.join(V1_DATA, "flights", "lucy.json")))
    times = {}
    for k, b in data["bodies"].items():
        ts = []
        for w in b["windows"]:
            lo = min(w["show"][0], w["from"]) - 40
            hi = max(w["show"][1], w["to"]) + 40
            n = 400
            ts += [lo + (hi - lo) * i / n for i in range(n + 1)] + [w["ca"]]
        times[k] = ts
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails, errors = 0, []
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            v1 = b.new_page()
            v1.on("pageerror", lambda e: errors.append(str(e)))
            v1.goto(f"http://127.0.0.1:{port}/index.html")
            v1.wait_for_function("window.__VERIFY__ && window.__VERIFY__.SMALL_BODIES.dinkinesh.elements._fix", timeout=120000)
            t0 = time.time()
            r1 = v1.evaluate("""(a) => { const V = window.__VERIFY__, out = {};
                const s = performance.now();
                for (const [k, ts] of Object.entries(a.times)) out[k] = ts.map((t) => [V.computeSmallBodyState(V.SMALL_BODIES[k].elements, t).pos, V.smallBodyShown(k, t)]);
                out._ms = performance.now() - s;
                out._lucy = a.tl.map(([k, t]) => { const c = V.computeMultiLegPosition('lucy', t), q = V.computeSmallBodyState(V.SMALL_BODIES[k].elements, t).pos;
                  return Math.hypot(...q.map((x, j) => x - c[j])) * 149597870.7; });
                out._plain = V.SMALL_BODIES.bennu ? (V.SMALL_BODIES.bennu.elements._fix ? 'fixed' : 'elements') : 'none';
                return out; }""", {"times": times, "tl": [[e["body"], (time_days(e["start"]))] for e in lucy["timeline"]]})
            v2 = b.new_page()
            v2.on("pageerror", lambda e: errors.append(str(e)))
            v2.goto(f"http://127.0.0.1:{port}/engine/")   # any same-origin page; the engine is imported below
            r2 = v2.evaluate("""async (a) => { const E = await import('/engine/index.js'); E.setSmallBodyFixes({bodies: a.bodies});
                const out = {};
                for (const [k, ts] of Object.entries(a.times)) out[k] = ts.map((t) => [E.computeSmallBodyState(E.SMALL_BODIES[k].elements, t).pos, E.smallBodyShown(k, t)]);
                return out; }""", {"times": times, "bodies": data["bodies"]})
            b.close()
    finally:
        srv.terminate()
    worst, mism = 0.0, 0
    for k in times:
        for (p1, s1), (p2, s2) in zip(r1[k], r2[k]):
            worst = max(worst, sum((x - y) ** 2 for x, y in zip(p1, p2)) ** 0.5 * AU)
            mism += s1 != s2
    def check(name, ok, detail):
        nonlocal_fail[0] += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    nonlocal_fail = [0]
    n = sum(len(v) for v in times.values())
    print(f"note  v1 (RK4) vs today's v2 engine: {n} dates, worst {worst:.3f} km apart, v1 {r1['_ms']:.0f} ms for all (0.014 km at the freeze, ae783ff)")
    check("shown / hidden: v1 and v2 agree at every date", mism == 0, f"{mism} differ")
    dk = [abs(d - e["distanceKm"]) for d, e in zip(r1["_lucy"], lucy["timeline"])]
    check("Lucy in v1: drawn craft-to-body distance at each flyby vs Horizons", max(dk) < 1.0,
          ", ".join(f"{e['body']} {d:,.1f} km" for d, e in zip(r1["_lucy"], lucy["timeline"])) + f" (worst off by {max(dk):.2f} km)")
    check("a body without fixes keeps its elements", r1["_plain"] in ("elements", "none"), r1["_plain"])
    check("no page errors", not errors, "; ".join(errors[:3]) or "none")
    print(f"checks: 4, failed: {nonlocal_fail[0]}")
    sys.exit(1 if nonlocal_fail[0] else 0)


def time_days(iso):
    import datetime as dt
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (d - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400


if __name__ == "__main__":
    main()
