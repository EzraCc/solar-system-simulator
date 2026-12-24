#!/usr/bin/env python3
"""The startup file, v2/data/startup.<hash>.json (v2/src/data/startup.js): a
few points of each craft's path from a week before the build to a year after
it, so craft are drawn before their paths are loaded and solved.

Runs the app's own loader and engine on the built v2/data (headless), so
tools/build_v2_data.py calls it last; the file's name goes in manifest.json.
Points are as far apart as TOL_AU allows, so they crowd where a path curves.
Dates outside the file, and craft switched off by default, work as before.

    tools/.venv/bin/python tools/build_v2_startup.py            # write it
    tools/.venv/bin/python tools/build_v2_startup.py --check    # every point and gap against the paths
"""
import glob
import gzip
import hashlib
import json
import os
import sys

from check_planets_horizons import run_engine_js

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "v2", "data")
TOL_AU = 0.002          # 0.14 px in the starting view (70 px per AU)
BEFORE, AFTER = 7, 365  # days around the build

SETUP = """
  const E = await import('/engine/index.js'), L = await import('/v2/src/data/loader.js');
  const V = await import('/v2/src/render/visibility.js'), S = await import('/v2/src/data/startup.js');
  const index = await L.init(), vs = V.visStateFrom({ display: 'simple' });
  const at = (k, t) => (V.isFlightVisible(k, t, vs) && t <= E.getFlightDates(k).arrivalDays ? E.flightPositionAt(k, t) : null);
  const ready = async (t0, t1) => {
    for (let t = t0; t <= t1 + 365; t += 365) await L.loadPlanetFixes(E.planetFixesMissing(t));
    const keys = index.order.filter((k) => { for (let t = t0; t <= t1; t++) if (V.isFlightVisible(k, t, vs)) return true; return false; });
    await Promise.all(keys.map((k) => L.loadPath(k)));
    return keys;
  };
  const off = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
"""

BUILD_JS = "async ([tol, before, after]) => {" + SETUP + """
  const now = Math.floor(E.daysSinceJ2000(new Date())), t0 = now - before, t1 = now + after, STEP = 0.25, out = {};
  for (const k of await ready(t0, t1)) {
    const runs = [];
    let run = [];
    for (let i = 0; i <= (t1 - t0) / STEP; i++) {      // quarter-day samples, split where the craft isn't drawn, or its path jumps
      const t = t0 + i * STEP, p = at(k, t), a = p && E.flightPositionAt(k, t - 0.005), b = p && E.flightPositionAt(k, t + 0.005);
      if (a && b) {
        const back = off(p, a) <= off(b, p) ? [a, p] : [p, b];   // the calmer side, should the path jump right here
        const s = [t, ...p.map((x) => +x.toFixed(5)), ...p.map((x, j) => +((back[1][j] - back[0][j]) / 0.005).toFixed(6))], z = run[run.length - 1];
        const mid = z && at(k, t - STEP / 2);
        if (z && (!mid || off(S.hermite(z, s, t - STEP / 2), mid) > tol)) { runs.push(run); run = []; }
        run.push(s);
      }
      else if (run.length) { runs.push(run); run = []; }
    }
    if (run.length) runs.push(run);
    const kept = runs.filter((r) => r.length > 1).map((r) => {
      const keep = [0], fits = (i, j) => { for (let m = i + 1; m < j; m++) if (off(S.hermite(r[i], r[j], r[m][0]), r[m].slice(1, 4)) > tol) return false; return true; };
      while (keep[keep.length - 1] < r.length - 1) {
        const i = keep[keep.length - 1];
        let j = i + 1;
        while (j + 1 < r.length && fits(i, j + 1)) j++;
        keep.push(j);
      }
      return keep.map((m) => r[m]);
    });
    if (kept.length) out[k] = kept;
  }
  return { from: t0, to: t1, tolAU: tol, craft: out };
}"""

CHECK_JS = "async (file) => {" + SETUP + """
  S.setStartup(file);
  const keys = await ready(file.from, file.to), out = [];
  for (const k of keys) {
    let worst = 0, n = 0, missing = 0;
    for (let t = file.from + 0.13; t < file.to; t += 0.37) {
      const p = at(k, t), q = S.startupPos(k, t);
      if (p && !q) missing++;
      if (p && q) { n++; worst = Math.max(worst, off(p, q)); }
    }
    out.push([k, n, missing, worst]);
  }
  return out;
}"""


def manifest():
    with open(os.path.join(DATA, "manifest.json")) as f:
        return json.load(f)


def write():
    data = json.dumps(run_engine_js(BUILD_JS, [TOL_AU, BEFORE, AFTER]), separators=(",", ":")).encode()
    rel = f"startup.{hashlib.sha256(data).hexdigest()[:10]}.json"
    for old in glob.glob(os.path.join(DATA, "startup.*.json")):
        os.remove(old)
    with open(os.path.join(DATA, rel), "wb") as f:
        f.write(data)
    man = {**manifest(), "startup": rel}
    with open(os.path.join(DATA, "manifest.json"), "w") as f:
        json.dump(man, f, separators=(",", ":"))
    craft = json.loads(data)["craft"]
    print(f"startup file: {len(craft)} craft, {sum(len(r) for c in craft.values() for r in c)} points, {len(gzip.compress(data, 9)) / 1024:.1f} KB gzip")


def check():
    with open(os.path.join(DATA, manifest()["startup"])) as f:
        rows = run_engine_js(CHECK_JS, json.load(f))
    bad = 0
    for k, n, missing, worst in rows:
        ok = missing <= 4 and worst <= TOL_AU * 1.5      # up to a day at each end of a run has no point
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {k:20} {n:4} dates, worst {worst * 149597870.7:>9,.0f} km ({worst:.4f} AU){f', {missing} dates without' if missing else ''}")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--check" not in sys.argv:
        write()
    sys.exit(check())
