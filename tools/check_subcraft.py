#!/usr/bin/env python3
"""Sub-craft checks (engine/subcraft.js, docs/ux-plan.md §3.9), headless.

For every flight with a `craft[]` sub-craft that has a path or a landed
state (today: Cassini > Huygens):
  1. landed: at landing + 1 h the sub-craft's position equals the moon's
     position (the engine's own moon, as drawn) plus the surface offset
     (bodySurfaceOffsetKm), and lies one moon radius from the moon's centre;
  2. the path is continuous: each path leg ends where the next begins
     (same-centre seams within 1 km, the Kepler solver's precision; a
     moon-centred leg after a planet-centred one may differ by the
     engine's moon-model error, reported, flagged over 2,000 km);
  3. separation: the sub-craft's first position against the primary
     craft's at that time (reported);
  4. the primary craft is unchanged by craft[]: computeMultiLegPosition and
     planetocentricStateAt agree to 0 km with craft[] removed;
  5. the v2 phase bar (v2/src/ui/chapters.js buildChapters) has a
     separation phase, and a landing phase when a sub-craft lands (an
     orbiter such as BepiColombo's MPO or Mio has no landing to show).

    tools/.venv/bin/python tools/check_subcraft.py [flight ...]

Exit 1 on any failure.
"""

import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

JS = """async ({ key }) => {
  const core = await import('/engine/index.js');
  const raw = await (await fetch('/data/flights/' + key + '.json')).json();
  core.registerFlight(key, raw);
  const bare = JSON.parse(JSON.stringify(raw)); delete bare.craft;
  core.registerFlight(key + '__nocraft', bare);
  const out = { subs: [], primaryMaxKm: 0, primarySamples: 0, phases: null, phaseError: null,
                anyLanded: core.listSubcraft(key).some((c) => c.landed) };
  const day = (s) => core.daysSinceJ2000(core.parseFlightDate(s));
  for (const c of core.listSubcraft(key)) {
    const r = { key: c.key, name: c.name };
    if (c.landed) {
      const tl = day(c.landed.t), t = tl + 1 / 24;
      const st = core.subcraftStateKm(key, c.key, t);
      const m = core.findOuterMoon(core.systemOfCentre(c.landed.body), c.landed.body);
      const mo = core.computeSatelliteOffset(m.elements, t).posAU.map((v) => v * core.AU_KM);
      const sf = core.bodySurfaceOffsetKm(c.landed.body, c.landed.latDeg, c.landed.lonDegW, t, c.landed.altKm || 0);
      r.landedPhase = st && st.phase;
      r.landedDiffKm = st ? Math.hypot(...[0, 1, 2].map((k) => st.offsetKm[k] - mo[k] - sf[k])) : null;
      r.landedRadiusKm = st ? Math.hypot(...[0, 1, 2].map((k) => st.offsetKm[k] - mo[k])) : null;
      r.moonRadiusKm = m.meta.radiusKm;
      // The landing site seen from the planet: angle from the sub-planet point.
      const toP = mo.map((v) => -v / Math.hypot(...mo)), sfn = sf.map((v) => v / Math.hypot(...sf));
      r.angleFromSubPlanetDeg = Math.acos(toP[0] * sfn[0] + toP[1] * sfn[1] + toP[2] * sfn[2]) * 180 / Math.PI;
    }
    const path = c.path || [];
    r.seams = [];
    for (let i = 0; i + 1 < path.length; i++) {
      const t = day(path[i].arrivalDate);
      const a = core.subcraftStateKm(key, c.key, t - 1e-9), b = core.subcraftStateKm(key, c.key, t + 1e-9);
      if (a && b) r.seams.push({ i, t: path[i].arrivalDate, km: Math.hypot(...[0, 1, 2].map((k) => a.offsetKm[k] - b.offsetKm[k])),
                                 centres: path[i].primaryBody + '>' + path[i + 1].primaryBody });
    }
    if (path.length) {
      const t0 = day(path[0].departDate);
      const s = core.subcraftStateKm(key, c.key, t0);
      const p = core.planetocentricStateAt(key, t0);
      r.separationKm = s && p && p.primary === s.primary ? Math.hypot(...[0, 1, 2].map((k) => s.offsetKm[k] - p.offsetKm[k])) : null;
      r.beforeSeparation = core.subcraftStateKm(key, c.key, t0 - 0.01);
    }
    out.subs.push(r);
  }
  const { launchDays } = core.getFlightDates(key);
  const [, end] = core.flightActiveSpan(key);
  const tEnd = Number.isFinite(end) ? end : launchDays + 3650;
  for (let k = 0; k <= 4000; k++) {
    const t = launchDays + 0.001 + (k / 4000) * (tEnd - launchDays - 0.002);
    const a = core.computeMultiLegPosition(key, t), b = core.computeMultiLegPosition(key + '__nocraft', t);
    if (a && b) out.primaryMaxKm = Math.max(out.primaryMaxKm, Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) * core.AU_KM);
    const pa = core.planetocentricStateAt(key, t), pb = core.planetocentricStateAt(key + '__nocraft', t);
    if (pa && pb) out.primaryMaxKm = Math.max(out.primaryMaxKm, Math.hypot(...[0, 1, 2].map((i) => pa.offsetKm[i] - pb.offsetKm[i])));
    if ((a && !b) || (!a && b)) out.primaryMaxKm = Infinity;
    out.primarySamples++;
  }
  try {
    const ch = await import('/v2/src/ui/chapters.js');
    out.phases = ch.buildChapters(key, raw).map((c) => ({ title: c.title, kind: c.kind, scope: c.scope,
      start: core.dateFromDaysSinceJ2000(c.start).toISOString().slice(0, 16), end: Number.isFinite(c.end) ? core.dateFromDaysSinceJ2000(c.end).toISOString().slice(0, 16) : 'now' }));
  } catch (e) { out.phaseError = String(e); }
  return out;
}"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    from playwright.sync_api import sync_playwright
    keys = sys.argv[1:]
    if not keys:
        d = os.path.join(ROOT, "data", "flights")
        for f in sorted(os.listdir(d)):
            if f.endswith(".json") and f != "manifest.json":
                raw = json.load(open(os.path.join(d, f), encoding="utf-8"))
                if any(c.get("role") == "sub-craft" and (c.get("path") or c.get("landed")) for c in raw.get("craft", [])):
                    keys.append(f[:-5])
    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/engine/README.md")
            for key in keys:
                r = page.evaluate(JS, {"key": key})
                print(f"== {key}")
                for s in r["subs"]:
                    if "landedDiffKm" in s:
                        ok = s["landedPhase"] == "landed" and s["landedDiffKm"] is not None and s["landedDiffKm"] < 1e-6 \
                            and abs(s["landedRadiusKm"] - s["moonRadiusKm"]) < 1e-6
                        fails += not ok
                        print(f"  [{'ok' if ok else 'FAIL'}] {s['name']} landed+1h = moon + surface offset: diff "
                              f"{s['landedDiffKm']:.2e} km, {s['landedRadiusKm']:.3f} km from centre (radius "
                              f"{s['moonRadiusKm']}), {s['angleFromSubPlanetDeg']:.1f} deg from the sub-planet point")
                    for sm in s["seams"]:
                        big = sm["km"] > (2000 if sm["centres"].split(">")[0] != sm["centres"].split(">")[1] else 1.0)
                        if big or sm["centres"].split(">")[0] != sm["centres"].split(">")[1]:
                            print(f"  [{'FAIL' if big else 'note'}] path seam {sm['t']} ({sm['centres']}): {sm['km']:,.1f} km")
                        fails += big
                    if s.get("separationKm") is not None:
                        print(f"  [note] separation: sub-craft vs primary {s['separationKm']:,.1f} km (primary's tour leg error)")
                    if s.get("beforeSeparation") is not None:
                        print("  [FAIL] sub-craft has a position before its path starts")
                        fails += 1
                ok = r["primaryMaxKm"] == 0
                fails += not ok
                print(f"  [{'ok' if ok else 'FAIL'}] primary unchanged by craft[]: max {r['primaryMaxKm']} km over {r['primarySamples']} times")
                if r["phaseError"]:
                    print(f"  [FAIL] phases: {r['phaseError']}")
                    fails += 1
                else:
                    kinds = [c["kind"] for c in r["phases"]]
                    ok = "separation" in kinds and ("landing" in kinds or not r["anyLanded"])
                    fails += not ok
                    what = "separation and landing" if r["anyLanded"] else "separation (no sub-craft lands: no landing required)"
                    print(f"  [{'ok' if ok else 'FAIL'}] phases include {what} ({len(kinds)} phases):")
                    for c in r["phases"]:
                        print(f"      {c['start']} .. {c['end']}  {c['title']}  [{c['kind']}, {c['scope']}]")
            b.close()
        if errs:
            print("page errors:", errs)
            fails += 1
    finally:
        srv.terminate()
        srv.wait(timeout=5)
    print("PASS" if not fails else f"FAIL ({fails})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
