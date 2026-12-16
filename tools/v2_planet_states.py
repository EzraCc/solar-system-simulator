"""Exact planet states per flight for the v2 build (PL1b).

For each flight, finds the planet states its legs use at fixed dates
(Lambert endpoints at a planet, gravity-assist states, the flat-schema
launch and arrival, Moon and Lagrange endpoints through their planet) and
computes them from data/bodies/planet_fixes.json with the v2 engine,
stored as the difference from the analytic model (position always,
velocity only where the legs read it, i.e. gravity assists),
headless (Playwright + Chromium from tools/.venv; never re-implemented in
Python).

How the dates are found: the engine records every (planet, t) it evaluates
(recordPlanetQueries) while the flight's path is sampled on two unrelated
time grids (the whole span, plus points inside every leg so short legs
are solved too). Queries that depend on the sample time (a planet_stay drawn on
the planet, planet-centred legs, Lagrange loiters) differ between the
grids; the fixed-date ones appear in both, and those are kept. Both leg
sets are sampled: the path file's (planet_stay placeholders) and v1's full
legs (with the planet-centred runs).

build_v2_data.py calls planet_states(); the CLI prints a summary.

    tools/.venv/bin/python tools/v2_planet_states.py [key ...]
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
SAMPLES = 400

JS = """async ([flights, n]) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  const out = {};
  const grid = (a, b, phase) => Array.from({ length: n }, (_, i) => a + (b - a) * (i + phase) / n);
  for (const [key, variants] of Object.entries(flights)) {
    const fixed = new Set(), velRead = new Set();
    for (const raw of variants) {
      E.registerFlight(key, raw);
      const { launchDays: a, arrivalDays: b } = E.getFlightDates(key);
      const lo = a - 30, hi = b + 30, sets = [];
      for (const phase of [0.5, 0.2360679775]) {
        E.clearCaches();
        E.recordPlanetQueries(true);
        // the whole span, plus points inside every leg (short legs too)
        const ts = grid(lo, hi, phase);
        if (raw.legs) for (const l of E.getLegBoundaries(key)) if (l.aDays > l.dDays) ts.push(...grid(l.dDays, l.aDays, phase).filter((_, i) => i % 50 === 0));
        for (const t of ts) E.flightPositionAt(key, t);
        const r = E.recordPlanetQueries(false);
        sets.push(new Set(r.all));
        for (const q of r.vel) velRead.add(q);
      }
      for (const q of sets[0]) if (sets[1].has(q)) fixed.add(q);
    }
    const states = {};
    for (const q of [...fixed].sort()) {
      const at = q.lastIndexOf('@'), name = q.slice(0, at), t = Number(q.slice(at + 1));
      const pl = name === 'Pluto', el = pl ? E.SMALL_BODIES.pluto.elements : E.PLANET_ELEMENTS[name];
      const s = pl ? E.computeSmallBodyState(el, t) : E.computeStateVector(el, t);
      const a = pl ? E.computeSmallBodyStateAnalytic(el, t) : E.computeStateVectorAnalytic(el, t);
      // delta from the analytic model (position always, velocity where the
      // legs read it), unrounded (see planet_states)
      const row = [0, 1, 2].map((j) => s.pos[j] - a.pos[j]);
      if (velRead.has(q)) row.push(...[0, 1, 2].map((j) => s.vel[j] - a.vel[j]));
      states[q] = row;
    }
    out[key] = states;
  }
  return { out, version: E.VERSION || null };
}"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def planet_states(flights, timeout_ms=600000):
    """flights: {key: [raw variant, ...]} -> ({key: {"<name>@<t>": [6 floats]}}, engine version)."""
    from playwright.sync_api import sync_playwright

    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/engine/README.md", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(timeout_ms)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/engine/README.md")
            res = page.evaluate(JS, [flights, SAMPLES])
            browser.close()
    finally:
        srv.terminate()
        srv.wait()
    if errors:
        raise RuntimeError("v2_planet_states: " + "; ".join(errors))
    with open(os.path.join(REPO_ROOT, "engine", "VERSION")) as f:
        version = f.read().strip()
    # Unrounded: some Lambert legs are near-degenerate (Rosetta's leg 6,
    # BepiColombo's 49) and turn a 1e-16 AU endpoint change into km.
    out = res["out"]
    return out, version


def main():
    src = os.path.join(REPO_ROOT, "data", "flights")
    keys = sys.argv[1:] or json.load(open(os.path.join(src, "manifest.json")))["order"]
    flights = {k: [json.load(open(os.path.join(src, k + ".json")))] for k in keys}
    out, version = planet_states(flights)
    for k in keys:
        s = out[k]
        print(f"{k:<22}{len(s):>4}  {', '.join(sorted(s))[:110]}")
    print(f"engine {version}; {sum(len(v) for v in out.values())} states")


if __name__ == "__main__":
    main()
