#!/usr/bin/env python3
"""Sub-craft checks (engine/subcraft.js, docs/ux-plan.md §3.9), headless.

For every flight with a `craft[]` sub-craft that has a path, a landed
state or its own orbit phases (Cassini > Huygens; BepiColombo > MPO and Mio
in the staged audit file, engine 0.22.0):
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
     orbiter such as BepiColombo's MPO or Mio has no landing to show);
     separation titles use craft[].shortName where given, their captions
     the full name, and a planned or failed release is not titled
     "separates";
  6. orbit phases (craft[].planetOrbit, engine 0.22.0): the sub-craft's
     position at its recorded separation state's time against that state
     (fail over 2,000 km, the phase fitter's tolerance scale), against the
     primary's flight-level orbit at that instant (reported), its phases
     contiguous, listed with the system view's orbiters (getPlanetOrbiters)
     and nowhere before the separation;
  7. mass is kept at separations (craft physical.mass, engine 0.22.0): where
     a sub-craft leaves a primary that flies on, the primary's step down
     equals the sub-craft's first mass; where the primary ends at the
     separation, its mass there equals the sum of the sub-craft starting
     then (within 0.5 kg).

    tools/.venv/bin/python tools/check_subcraft.py [flight ...]
    tools/.venv/bin/python tools/check_subcraft.py --file staging/bepicolombo/bepicolombo-subcraft.json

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

JS = """async ({ key, given }) => {
  const core = await import('/engine/index.js');
  const raw = given || await (await fetch('/data/flights/' + key + '.json')).json();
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
    const orb = core.subcraftOrbit(key, c.key);
    if (orb) {
      const sep = c.separation || {};
      r.orbit = { phases: orb.phases.length, start: core.dateFromDaysSinceJ2000(orb.tStart).toISOString().slice(0, 19),
                  end: core.dateFromDaysSinceJ2000(orb.tEnd).toISOString().slice(0, 19), calculated: orb.calculated,
                  listed: core.getPlanetOrbiters(orb.primary).some((o) => o.key === key && o.craftKey === c.key) };
      let gap = 0;
      for (let i = 0; i + 1 < orb.phases.length; i++) gap = Math.max(gap, Math.abs(orb.phases[i + 1].t0 - orb.phases[i].t1) * 86400);
      r.orbit.maxGapS = gap;
      const s0 = core.subcraftStateKm(key, c.key, orb.tStart);
      r.orbit.firstPhase = s0 && s0.phase;
      if (sep.state && sep.state.posKm) {
        const ts = day(sep.state.t || sep.t);
        const s = core.subcraftStateKm(key, c.key, Math.max(ts, orb.tStart));
        r.orbit.sepStateKm = s ? Math.hypot(...[0, 1, 2].map((k) => s.offsetKm[k] - sep.state.posKm[k])) : null;
        r.orbit.sepStateOffsetS = (orb.tStart - ts) * 86400;
      }
      const prim = core.getPlanetOrbiters(orb.primary).find((o) => o.key === key && !o.craftKey);
      if (prim) {
        const tp = Math.min(orb.tStart, prim.tEnd);
        const ph = core.orbiterPhaseAt(prim, tp), s = core.subcraftStateKm(key, c.key, orb.tStart);
        if (ph && s) {
          const p = core.orbiterOffsetKm(ph, tp);
          r.orbit.vsPrimaryKm = Math.hypot(...[0, 1, 2].map((k) => s.offsetKm[k] - p[k]));
        }
      }
      r.beforeSeparation = core.subcraftStateKm(key, c.key, orb.tStart - 0.01);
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
  // 7. mass kept at separations (engine 0.22.0: craftMassAt / craftMassSeries)
  out.mass = [];
  const primM = core.craftMassSeries(key);
  const endT = (raw.craft || []).find((c) => c.role === 'primary' && c.end && c.end.t);
  const tEndP = endT ? day(endT.end.t) : null;
  if (primM) {
    const bySep = {};
    for (const c of core.listSubcraft(key)) {
      const m = core.craftMassSeries(key, c.key);
      if (!m || !c.separation || !c.separation.t) continue;
      (bySep[c.separation.t] = bySep[c.separation.t] || []).push({ key: c.key, kg: m[0].kg, t0: m[0].t });
    }
    for (const [t, subs] of Object.entries(bySep)) {
      const ts = day(t);
      const before = core.craftMassAt(key, null, ts - 1e-7), after = core.craftMassAt(key, null, ts);
      const sum = subs.reduce((a, s) => a + s.kg, 0);
      const ends = tEndP !== null && Math.abs(ts - tEndP) < 1e-6;
      out.mass.push({ t, subs, before, after, sum, ends, startsAtSep: subs.every((s) => Math.abs(day(s.t0) - ts) < 1e-6),
                      diff: ends ? before - sum : (before - after) - sum });
    }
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
    const chs = ch.buildChapters(key, raw);
    out.labels = core.listSubcraft(key).filter((c) => c.separation && c.separation.t).map((c) => {
      const short = c.shortName || c.name || c.key, st = c.separation.status;
      const what = st === 'failed' ? 'release failed' : st === 'planned' ? 'release planned' : 'separates';
      const hit = chs.find((p) => p.kind === 'separation' && p.title === short + ' ' + what);
      return { title: short + ' ' + what, ok: !!hit && hit.caption.includes(c.name || c.key) };
    });
    out.phases = chs.map((c) => ({ title: c.title, kind: c.kind, scope: c.scope,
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
    args = sys.argv[1:]
    given = {}
    while "--file" in args:   # a staged flight file (audit staging), registered in place of data/flights/<key>.json
        i = args.index("--file")
        raw = json.load(open(args[i + 1], encoding="utf-8"))
        given[raw["key"]] = raw
        del args[i:i + 2]
    keys = args + [k for k in given if k not in args]
    if not keys:
        d = os.path.join(ROOT, "data", "flights")
        for f in sorted(os.listdir(d)):
            if f.endswith(".json") and f != "manifest.json":
                raw = json.load(open(os.path.join(d, f), encoding="utf-8"))
                if any(c.get("role") == "sub-craft" and (c.get("path") or c.get("landed") or c.get("planetOrbit"))
                       for c in raw.get("craft", [])):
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
                r = page.evaluate(JS, {"key": key, "given": given.get(key)})
                print(f"== {key}" + (" (given file)" if key in given else ""))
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
                    o = s.get("orbit")
                    if o:
                        ok = o["listed"] and o["firstPhase"] == "orbit" and o["maxGapS"] < 2
                        fails += not ok
                        print(f"  [{'ok' if ok else 'FAIL'}] {s['name']}: {o['phases']} orbit phases{' (calculated)' if o['calculated'] else ''} "
                              f"{o['start']} .. {o['end']}, contiguous (max gap {o['maxGapS']:.1f} s), drawn as an orbiter: {o['listed']}")
                        if o.get("sepStateKm") is not None:
                            big = o["sepStateKm"] > 2000
                            fails += big
                            print(f"  [{'FAIL' if big else 'ok'}] {s['name']} at the separation state's time: {o['sepStateKm']:,.1f} km from the recorded state"
                                  f" (orbit starts {o['sepStateOffsetS']:+.0f} s from it)")
                        if o.get("vsPrimaryKm") is not None:
                            print(f"  [note] {s['name']} first position vs the primary's last orbit phase: {o['vsPrimaryKm']:,.1f} km (fit errors of the two blocks)")
                    if s.get("beforeSeparation") is not None:
                        print("  [FAIL] sub-craft has a position before its path starts")
                        fails += 1
                for m in r["mass"]:
                    ok = abs(m["diff"]) < 0.5 and m["startsAtSep"]
                    fails += not ok
                    who = " + ".join(f"{x['key']} {x['kg']:,.1f}" for x in m["subs"])
                    if m["ends"]:
                        print(f"  [{'ok' if ok else 'FAIL'}] mass at {m['t']} (primary ends): {m['before']:,.1f} kg = {who} (diff {m['diff']:+.2f} kg)")
                    else:
                        print(f"  [{'ok' if ok else 'FAIL'}] mass at {m['t']}: primary {m['before']:,.1f} -> {m['after']:,.1f} kg, leaves {who} (diff {m['diff']:+.2f} kg)")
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
                    for lb in r["labels"]:
                        fails += not lb["ok"]
                        print(f"  [{'ok' if lb['ok'] else 'FAIL'}] phase title '{lb['title']}', full name in its caption")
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
