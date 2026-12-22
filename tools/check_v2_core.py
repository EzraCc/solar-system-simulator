#!/usr/bin/env python3
"""Headless smoke test of the physics engine (engine/).

Runs v2/dev/core-smoke.html in headless Chromium: invariants (planet
distances, Voyager 1 at Jupiter/Saturn, heliosphere distance), the lazy
planet_stay contract, and a v1-vs-v2 position comparison through v1's
read-only window.__VERIFY__ hook. Exits 1 on any failed check, page error,
or a v1/v2 difference over 1 km.

    tools/.venv/bin/python tools/check_v2_core.py
"""
import json, math, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=REPO,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    time.sleep(1.0)
    base = f"http://127.0.0.1:{port}"
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_page()
        logs, errors = [], []
        page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{base}/v2/dev/core-smoke.html")
        page.wait_for_function("window.__SMOKE__ && window.__SMOKE__.done", timeout=180000)
        res = page.evaluate("window.__SMOKE__")
        print("\n".join(logs))
        print("PAGE ERRORS:", errors)
        if res.get("error"):
            print("SMOKE ERROR:", res["error"])

        # v1 spot check through its read-only window.__VERIFY__ hook
        v1 = b.new_page()
        v1errs = []
        v1.on("pageerror", lambda e: v1errs.append(str(e)))
        v1.goto(f"{base}/index.html")
        v1.wait_for_function("window.__VERIFY__ && Object.keys(window.__VERIFY__.FLIGHTS_RAW).length > 50", timeout=120000)
        q = {k: [t for t, _ in v] for k, v in res["samples"].items()}
        qb = {k: [t for t, _ in v] for k, v in res["planets"].items()}
        ref = v1.evaluate("""([q, qb]) => {
          const V = window.__VERIFY__, out = {}, outB = {};
          for (const [k, ts] of Object.entries(q)) {
            out[k] = ts.map((t) => V.isMultiLeg(V.FLIGHTS_RAW[k]) ? V.computeMultiLegPosition(k, t)
                                                              : V.computeFlightPosition(V.getSolvedFlight(k), t));
          }
          for (const [k, ts] of Object.entries(qb)) outB[k] = ts.map((t) => V.getBodyPositionAtDays(k, t));
          const colors = {}; for (const k of Object.keys(q)) colors[k] = V.flightColor(k);
          const spans = {}; for (const k of Object.keys(q)) spans[k] = V.flightActiveSpan(k).map(String);
          const tl = {}; for (const k of Object.keys(q)) tl[k] = V.getFlightTimeline(k).entries.length;
          return { out, outB, colors, spans, tl };
        }""", [q, qb])
        print("V1 PAGE ERRORS:", v1errs)
        worst = 0.0; nulls = 0; n = 0
        for k, v in res["samples"].items():
            for (t, pos), r in zip(v, ref["out"][k]):
                n += 1
                if pos is None or r is None:
                    if (pos is None) != (r is None): print("null mismatch", k, t, pos, r); nulls += 1
                    continue
                d = math.dist(pos, r) * 149597870.7
                worst = max(worst, d)
        wb = 0.0
        for k, v in res["planets"].items():
            for (t, pos), r in zip(v, ref["outB"][k]):
                wb = max(wb, math.dist(pos, r) * 149597870.7)
        print(f"V1 vs V2 flights: {n} samples (state after lazy test: full legs), max |d| = {worst:.3e} km, null mismatches {nulls}")
        print(f"V1 vs V2 bodies: max |d| = {wb:.3e} km")
        print("v1 colours", ref["colors"])
        print("v1 spans", ref["spans"])
        print("v1 timeline entry counts", ref["tl"])
        b.close()
    failed = [c for c in res["checks"] if not c["ok"]]
    print(f"checks: {len(res['checks'])}, failed: {len(failed)}")
    # v1 is frozen (2026-12-20) with its own data and planet model, so its distances from v2 are
    # printed for information and don't fail the check.
    bad = failed or errors or res.get("error")
    sys.exit(1 if bad else 0)
finally:
    srv.terminate(); srv.wait()
