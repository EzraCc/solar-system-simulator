#!/usr/bin/env python3
"""Our physics engine against GMAT, NASA Goddard's mission tool (docs/physics-tests/README.md).

Run it whenever the engine changes: it is in tools/check_all.py, and it also fails when engine/VERSION is not the version
the results were last written down for. Then look at what moved, and record it:

    tools/.venv/bin/python tools/check_engine_gmat.py              # compare; exit code 1 if anything is past its limit
    tools/.venv/bin/python tools/check_engine_gmat.py --record     # the same, and write docs/physics-tests/results.md

Every answer our engine is held against was calculated by GMAT, never by us. Where GMAT is installed (docs/local-files.md) this
flies it again, now, and fails if its answers aren't the kept ones (tools/gmat_reference/). Where it isn't, the kept ones are
used, and the output says so (--kept does that on purpose). GMAT is handed our masses, so those are held against JPL's DE440.

For each flight and each
force added, our engine flies from the same start, with the same planet positions, and is compared at 40 times. The miss is
split into time along the path and distance off it. Then the most complete step is flown once more the way the app does it
("app"): its own planets and Moon, its tables and steps, one run read between its samples.

It fails on: a miss past its limit (a step keeps the differences of the steps before it, so its limit adds to theirs); a
miss that grew to more than twice what was recorded, though still within its limit (MOVED: find out why, then --record); a
known miss (gmat_cases.KNOWN) that grew.

GMAT has no drag of sunlight on a moving craft (Poynting-Robertson), so ours is switched off here, in every row, "app" too.
That term is held against its published orbit-decay rates instead (tools/check_engine_nbody.py, 34).
"""
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gmat_run  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402
from gmat_cases import CASES, GM440, KNOWN, LIMITS, MASS_LIMIT  # noqa: E402

REF = os.path.join(HERE, "gmat_reference")
RECORD = os.path.join(REF, "results.json")
REPORT = os.path.join(ROOT, "docs", "physics-tests", "results.md")
AU_KM = 149597870.7
DAY = 86400.0
FINE = 0.05, 0.02       # days between the planets', and the Moon's, exact positions given to the engine
ORDER = [1, 2, 3, 4, 5, 6, 7, 8, 9]     # COAST_PLANETS: Earth is the Earth-Moon barycentre
OBLIQUITY = np.radians(23.4392911)      # engine/axes.js
ECL = np.array([[1, 0, 0], [0, np.cos(OBLIQUITY), np.sin(OBLIQUITY)], [0, -np.sin(OBLIQUITY), np.cos(OBLIQUITY)]])

JS = r"""async ({ runs, fixes }) => {
  const E = await import('/engine/index.js'), C = await import('/engine/coastlegs.js');
  E.setPlanetFixes(fixes);
  return runs.map((r) => {
    const f = { planets: r.planets, relativity: r.relativity, srp: r.srp, thrust: r.thrust, off: ['drag'] };   // GMAT has no such drag
    let table = null, t = r.t0, pos = r.pos, vel = r.vel;
    if (r.table) {
      const g = C.planetTable(r.t0, r.t0 + 1), T = r.table;   // the engine's own table, for its masses; positions replaced
      table = { ...g, t0: T.t0, step: T.step, n: T.n, X: Float64Array.from(T.X), m0: T.m0, ms: T.ms, mn: T.mn, M: Float64Array.from(T.M), close: r.close };
      return r.times.map((s) => {
        const q = C.integrateCoast({ ...f, t0: t, pos, vel, t1: r.t0 + s, table, tol: 1e-14 }), k = q.ts.length - 1;
        t = r.t0 + s; pos = q.P[k]; vel = q.V[k];
        return pos;
      });
    }
    const seg = C.integrateCoast({ ...f, t0: t, pos, vel, t1: r.t0 + r.times[r.times.length - 1] });
    return r.times.map((s) => C.coastSample(seg, r.t0 + s).pos);
  });
}"""


SAME_KM = 0.02                  # GMAT now against GMAT then: its own error is 0.007 km at worst
GREW, GREW_KM = 2.0, 0.005      # a miss this many times the recorded one, and this much larger, has moved


def engine_version():
    with open(os.path.join(ROOT, "engine", "VERSION")) as f:
        return f.read().strip()


def tdb_minus_tt(t):
    """TDB - TT in days at t (days from J2000), GMAT's formula (its Mathematical Specification, ch. 2)."""
    g = np.radians(357.5277233 + 35999.05034 * np.asarray(t) / 36525)
    return (0.001658 * np.sin(g) + 0.00001385 * np.sin(2 * g)) / DAY


def tables(bsp, t0, days, fine=FINE):
    """The planets from the kept piece of DE440, on the craft's own clock (seconds since the start), as an engine table."""
    from jplephem.spk import SPK
    k = SPK.open(bsp)
    seg = {(s.center, s.target): s for s in k.segments}

    def at(pair, t):
        tdb = t + tdb_minus_tt(t) - tdb_minus_tt(t0)      # GMAT counts atomic seconds; the planets move by TDB
        return ECL @ seg[pair].compute(2451545.0, tdb) / AU_KM

    step, ms = fine
    a, b = t0 - 3 * step, t0 - 3 * ms
    n, mn = int(days / step) + 8, int(days / ms) + 8
    t, tm = a + step * np.arange(n), b + ms * np.arange(mn)
    sun = at((0, 10), t)
    X = np.stack([at((0, i), t) - sun for i in ORDER]).transpose(2, 0, 1)      # n x bodies x 3
    M = (at((3, 301), tm) - at((3, 399), tm)).T
    k.close()
    return {"t0": a, "step": step, "n": n, "X": X.ravel().tolist(), "m0": b, "ms": ms, "mn": mn, "M": M.ravel().tolist()}


def forces(case, s, t0):
    c, f = CASES[case], {"planets": bool(s.get("planets")), "relativity": bool(s.get("relativity")), "srp": None, "thrust": None}
    cr, area, mass = c["srp"]
    if s.get("srp"):
        f["srp"] = {"cr": cr, "areaM2": area, "massKg": mass}
    if s.get("thrust"):
        q = c["thrust"]
        f["thrust"] = {"frame": "inertial", "massKg": mass, "isp": q["isp"], "massAt": t0,
                       "spans": [{"t0": t0 + q["on"], "t1": t0 + q["off"], "forceN": (ECL @ q["force"]).tolist()}], "kicks": []}
    if s.get("kick"):
        q = c["kick"]
        f["thrust"] = {"frame": "rtn", "spans": [], "kicks": [{"t": t0 + q["day"], "dv": [v * DAY / 1000 / AU_KM for v in q["rtn"]]}]}
    return f


def miss(ref, ours):
    """(worst seconds along the path, worst km off it, worst km in all)."""
    p, v = ref[:, 1:4], ref[:, 4:7]
    d = np.asarray(ours) @ ECL * AU_KM - p          # ecliptic to equatorial: the transpose, on rows
    speed = np.linalg.norm(v, axis=1)
    along = np.einsum("ij,ij->i", d, v) / speed
    off = np.linalg.norm(d - along[:, None] * v / speed[:, None], axis=1)
    return float(np.max(np.abs(along) / speed)), float(off.max()), float(np.linalg.norm(d, axis=1).max())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--record", action="store_true", help="write the results down for this engine version")
    ap.add_argument("--kept", action="store_true", help="use GMAT's kept answers even if it is installed")
    a = ap.parse_args()
    version = engine_version()
    with open(os.path.join(ROOT, "data", "bodies", "planet_fixes.json")) as f:
        fixes = json.load(f)
    lack = gmat_run.missing()
    live = None if a.kept or lack else gmat_run.fly_now()
    failed = 0
    print("GMAT: " + ("flown now" if live else "its kept answers" + (", not installed here: no " + ", ".join(os.path.basename(p) for p in lack) if lack else "")))
    gm = gmat_run.constants()["gm"]
    worst = max(GM440, key=lambda n: abs(gm[n] / GM440[n] - 1))
    off = abs(gm[worst] / GM440[worst] - 1)
    failed += off > MASS_LIMIT
    print(f"{'ok' if off <= MASS_LIMIT else 'FAIL':5} our masses against JPL's DE440: {worst} is furthest, off by {off:.1g} of itself (limit {MASS_LIMIT:g})")
    runs, keys = [], []
    for case, c in CASES.items():
        with open(os.path.join(REF, case + ".json")) as f:
            ref = json.load(f)
        s0 = np.array(ref["stateKmKmS"])
        t0 = (dt.datetime.fromisoformat(ref["startTdb"]) - dt.datetime(2000, 1, 1, 12)).total_seconds() / DAY
        base = {"t0": t0, "pos": (ECL @ s0[:3] / AU_KM).tolist(), "vel": (ECL @ s0[3:] * DAY / AU_KM).tolist()}
        tab = tables(os.path.join(REF, case + ".bsp"), t0, c["days"])
        most = np.zeros(2)
        for name, limit, s in c["steps"]:
            most = most + LIMITS[limit][:2]
            rows = np.array(ref["steps"][name]["rows"])
            if live:
                now = np.array(live[(case, name)])
                apart = float(np.linalg.norm(now[:, 1:4] - rows[:, 1:4], axis=1).max())
                if apart > SAME_KM:
                    failed += 1
                    print(f"FAIL  {case} {name}: GMAT now is {apart:.3g} km from its kept answer. A number we hand it changed, or the file did: "
                          "find out which, then run tools/gmat_run.py")
            run = {**base, **forces(case, s, t0), "times": (rows[:, 0] / DAY).tolist()}
            runs.append({**run, "table": tab, "close": bool(s.get("shape"))})
            keys.append((case, name, most.tolist(), rows, ref["steps"][name]["ownErrorKm"]))
        runs.append({**run, "table": None})
        keys.append((case, "app", list(LIMITS["app"][:2]), rows, ref["steps"][name]["ownErrorKm"]))
    got = run_engine_js(JS, {"runs": runs, "fixes": fixes})
    old = {}
    if os.path.exists(RECORD):
        with open(RECORD) as f:
            old = json.load(f)
    results, moved = [], 0
    for (case, name, (ls, lkm), rows, own), ours in zip(keys, got):
        s, off, km = miss(rows, ours)
        ok, known = s <= ls and off <= lkm, KNOWN.get((case, name))
        was = next((q for q in old.get("results", []) if q["case"] == case and q["step"] == name), None)
        word = "ok" if ok else "FAIL"
        if known:
            word = "FAIL" if s > known[0] or off > known[1] else "KNOWN" if not ok else "GONE"     # GONE: take it out of KNOWN
        if word in ("ok", "KNOWN") and was and km > GREW * was["missKm"] and km - was["missKm"] > GREW_KM:
            word, moved = "MOVED", moved + 1
        failed += word in ("FAIL", "GONE")
        results.append({"case": case, "step": name, "limitS": round(ls, 6), "limitKm": round(lkm, 6), "alongS": float(f"{s:.3g}"), "offKm": float(f"{off:.3g}"),
                        "missKm": float(f"{km:.3g}"), "gmatOwnKm": float(f"{own:.2g}"), "how": "ok" if ok else "known" if word == "KNOWN" else "past"})
        print(f"{word:5} {case:21} {name:11} {s:8.2g} s along (limit {ls:g})  {off:8.2g} km off (limit {lkm:g})  GMAT's own {own:.1g} km"
              + (f"  [{old['engine']}: {was['missKm']:g} km in all, now {km:.3g}]" if was else ""))
    n = sum(r["how"] == "ok" for r in results)
    print(f"\nengine {version} against GMAT R2025a: {n}/{len(results)} within their limits, {sum(r['how'] == 'known' for r in results)} known misses, {moved} moved")
    for (case, name), (_, _, why) in KNOWN.items():
        print(f"known: {case} {name}: {why}")
    if a.record:
        with open(RECORD, "w") as f:
            json.dump({"engine": version, "gmat": "R2025a", "date": dt.date.today().isoformat(), "gmatFlown": bool(live), "results": results}, f, indent=1)
            f.write("\n")
        write_report(version, results, bool(live))
        print("written:", os.path.relpath(REPORT, ROOT))
    elif old.get("engine") != version:
        print(f"FAIL results were last written down for engine {old.get('engine')}: look at what moved, then run with --record")
        return 1
    if moved and not a.record:
        print("FAIL a miss grew since the last record: find out why, then run with --record")
    return 1 if failed or (moved and not a.record) else 0


def num(q):
    """Two digits, never in powers of ten: < 0.00001 for anything smaller."""
    return "< 0.00001" if q < 1e-5 else f"{q:.1f}" if q >= 10 else np.format_float_positional(float(f"{q:.2g}"), trim="-")


def write_report(version, results, live):
    L = [f"# Results: engine {version} against GMAT R2025a", "",
         f"Written {dt.date.today().isoformat()} by `tools/check_engine_gmat.py --record`. Don't edit by hand. What the limits mean and why: [README](README.md).", "",
         ("GMAT was flown again for this record." if live else "GMAT was not flown again for this record: its kept answers were used.") + " Every row is our engine against GMAT.", "",
         "The worst of 40 times along each flight. \"app\" is the same flight the way the app draws it.", "",
         "GMAT has no drag of sunlight on a moving craft (Poynting-Robertson, in our engine since 0.42.0), so ours is off in every row, \"app\" too. "
         "It is checked against published orbit-decay rates instead (`tools/check_engine_nbody.py`, check 34).", "",
         "| Flight | Force added | Along the path | Limit | Off the path | Limit | |", "|---|---|---|---|---|---|---|"]
    for r in results:
        word = {"ok": "ok", "known": "known miss, below", "past": "**past its limit**"}[r["how"]]
        L.append(f"| {CASES[r['case']]['what']} | {r['step']} | {num(r['alongS'])} s | {r['limitS']:g} s | {num(r['offKm'])} km | {r['limitKm']:g} km | {word} |")
    if KNOWN:
        L += ["", "**Known misses**", ""] + [f"- {CASES[c]['what']}, {n}: {why}" for (c, n), (_, _, why) in KNOWN.items()]
    with open(REPORT, "w") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
