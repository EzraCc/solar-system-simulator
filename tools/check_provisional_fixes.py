#!/usr/bin/env python3
"""Retest provisional midway fixes against the current engine.

A provisional fix (`why: provisional`, listed in `calculated.provisional`
by tools/pull_horizons.py --coast) was added because the engine's n-body
coast between two event fixes missed the bound. Physics improves; this
tool asks, for each such fix, whether it is still needed:

  1. drop the fix: join the coast leg that ends at it and the one that
     starts at it into one coast leg (same forces, blend join);
  2. draw the flight with the current engine (headless, the call the apps
     use) at every held Horizons sample inside the joined coast;
  3. compare with those samples on the bound the flight file records
     (`calculated.tolerances`: "event", or the earlier position 1e-5 r +
     timing 60 s), as tools/pull_horizons.py scores coast legs.

Verdict per fix: "still needed" (the joined coast misses: worst sample
over the bound, with its miss), or "physics covers it now" (remove it in
the flight's next data PR, old fix into `history`). Fixes whose
neighbours are not both coast legs are reported as "not a coast pair".

Held samples only: the Horizons responses archived by the pull (every
folder under sources/horizons/, matched by target, centre, UT time scale
and the flight source's revision). No new pulls.

Re-examination policy (TODO §0): run over every audited flight at each
engine minor version bump.

    tools/.venv/bin/python tools/check_provisional_fixes.py [--flights-dir DIR] [flight ...] [--file FLIGHT.json] [--json OUT]
"""
import argparse
import copy
import datetime as dt
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fit_horizons_path as h1  # noqa: E402
import horizons_fit as hf  # noqa: E402
import source_store  # noqa: E402

CAND_DIR = os.path.join(HERE, ".cache", "candidate")
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def held_samples(target, centre, revision):
    """{utc datetime: (pos AU, vel AU/d)} from every archived response of target about centre, UT, of that revision."""
    rows = {}
    for f in glob.glob(os.path.join(source_store.HORIZONS, "*", "*.txt")):
        with open(f, encoding="utf-8", errors="replace") as fh:
            txt = fh.read()      # the header follows the kernel list, often past 1,500 lines
        if "$$SOE" not in txt:
            continue
        head = txt.split("$$SOE")[0]
        tb = re.search(r"Target body name:.*", head)
        cb = re.search(r"Center body name:.*", head)
        if not tb or f"({target})" not in tb.group(0) or not cb or f"({centre})" not in cb.group(0):
            continue
        rev = re.search(r"Revised:\s*(\w{3}) (\d{1,2}), (\d{4})", head)
        if revision and (not rev or f"{rev.group(3)}-{MONTHS[rev.group(1)]:02d}-{int(rev.group(2)):02d}" != revision):
            continue
        if "JDUT" not in head or not re.search(r"Start time.*\bUT\b", head):
            continue
        au = "AU-D" in head or "au/day" in head.lower()
        for line in txt.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            try:
                st = [float(v) for v in p[2:8]]
            except ValueError:
                continue
            if not any(st):
                continue
            jd = float(p[0])
            d = hf.EPOCH + dt.timedelta(days=jd - 2451545.0)
            d = d.replace(microsecond=round(d.microsecond / 1000) * 1000 % 1000000) if d.microsecond else d
            if not au:
                st = [x / hf.AU_KM for x in st[:3]] + [x * hf.SEC_PER_DAY / hf.AU_KM for x in st[3:]]
            rows[round(jd, 8)] = (d, np.array(st[:3]), np.array(st[3:]))
    return rows


def coast_pairs(rec):
    """{fix id: (index of the coast leg ending at it, index of the one starting at it)}."""
    end_at, start_at = {}, {}
    for i, lg in enumerate(rec["legs"]):
        if lg.get("type") == "lambert" and lg.get("model") == "nbody":
            end_at[lg["toBody"].get("fix")] = i
            start_at[lg["fromBody"].get("fix")] = i
    return end_at, start_at


def joined(rec, a, b):
    """The flight with coast legs a and a + 1 (= b) joined into one."""
    out = copy.deepcopy(rec)
    la, lb = out["legs"][a], out["legs"][b]
    lj = {**la, "toBody": lb["toBody"], "arrivalDate": lb["arrivalDate"]}
    out["legs"] = out["legs"][:a] + [lj] + out["legs"][b + 1:]
    return out


def recorded_bounds(rec):
    """The bound the flight was placed with (calculated.tolerances), so the retest matches the pull."""
    t = (rec.get("calculated") or {}).get("tolerances")
    if not t:
        return hf.Bounds()
    if t.get("mode") == "event":
        return hf.Bounds(mode="event", rel_vel=t["relVel"], timing_s=t["timingS"], shape_km=t["shapeKm"],
                         enc_frac=t["encounter"]["fracOfBodyDistance"], enc_floor_km=t["encounter"]["floorKm"])
    return hf.Bounds(rel_pos=t["relPos"], timing_s=t["timingS"], rel_vel=t["relVel"], floor_km=t.get("floorKm", 1.0))


def score(key, rec, t0, t1, samples, bounds):
    os.makedirs(CAND_DIR, exist_ok=True)
    path = os.path.join(CAND_DIR, key + "-provisional.json")
    hf.write_json(path, rec)
    sel = sorted((d, p, v) for d, p, v in samples.values() if t0 < d < t1)
    if not sel:
        return None
    ts = [hf.engine_days(d) for d, _, _ in sel]
    eng = h1.run_engine(key, ts, [], flight_url="/" + os.path.relpath(path, ROOT).replace(os.sep, "/"))
    ok = [k for k, (p, v) in enumerate(zip(eng["pos"], eng["vel"])) if p is not None and v is not None]
    tp = np.array([sel[k][1] for k in ok]) * hf.AU_KM
    tv = np.array([sel[k][2] for k in ok]) * hf.AU_KM / hf.SEC_PER_DAY
    mp = np.array([eng["pos"][k] for k in ok]) * hf.AU_KM
    mv = np.array([eng["vel"][k] for k in ok]) * hf.AU_KM / hf.SEC_PER_DAY
    e = hf.errors(tp, tv, mp, mv)
    rr = hf.ratio(e, np.linalg.norm(tp, axis=1), bounds, np.zeros(len(ok), bool))
    w = int(np.argmax(rr))
    return {"samples": len(ok), "maxKm": round(float(e["tot"].max()), 1), "ofBound": round(float(rr.max()), 3),
            "worst": hf.iso(sel[ok[w]][0]), "alongKm": round(float(e["along"][w]), 1), "timingS": round(float(e["timing"][w]), 1)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flights", nargs="*", help="flight keys (default: every flight in the folder with provisional fixes)")
    ap.add_argument("--flights-dir", default=os.path.join(ROOT, "data", "flights"))
    ap.add_argument("--file", action="append", default=[], help="a staged flight file to retest (repeatable)")
    ap.add_argument("--json")
    args = ap.parse_args()
    files = ([os.path.join(args.flights_dir, k + ".json") for k in args.flights] if args.flights
             else [] if args.file else sorted(glob.glob(os.path.join(args.flights_dir, "*.json")))) + args.file
    report, engine = [], hf.engine_version()
    for f in files:
        rec = json.load(open(f))
        prov = (rec.get("calculated") or {}).get("provisional") or []
        if not prov:
            continue
        key = rec.get("key") or os.path.splitext(os.path.basename(f))[0]
        cols = rec["fixColumns"]
        fixes = {r[0]: dict(zip(cols, r)) for r in rec["fixes"]}
        src = {s["id"]: s for s in rec.get("sources", [])}
        end_at, start_at = coast_pairs(rec)
        cache = {}
        bounds = recorded_bounds(rec)
        print(f"{key} ({os.path.relpath(f, ROOT)}): {len(prov)} provisional fix(es), engine {engine}, "
              f"{bounds.mode} bound")
        for p in prov:
            fid = p["fix"]
            row = {"flight": key, "fix": fid, "addedWithEngine": p.get("engine"), "missKmThen": p.get("missKm")}
            if fid not in end_at or fid not in start_at or start_at[fid] != end_at[fid] + 1:
                row["verdict"] = "not a coast pair"
                report.append(row)
                print(f"  {fid}: not between two coast legs")
                continue
            a, b = end_at[fid], start_at[fid]
            s = src[fixes[fid]["source"]]
            ck = (s["target"], s["revision"])
            if ck not in cache:
                cache[ck] = held_samples(s["target"], "10", s["revision"])
            t0 = hf.utc(rec["legs"][a]["departDate"])
            t1 = hf.utc(rec["legs"][b]["arrivalDate"])
            sc = score(key, joined(rec, a, b), t0, t1, cache[ck], bounds)
            if sc is None:
                row["verdict"] = "no held samples"
            else:
                row.update(sc)
                row["verdict"] = "physics covers it now" if sc["ofBound"] <= 1 else "still needed"
            report.append(row)
            print(f"  {fid} ({rec['legs'][a]['departDate'][:10]} .. {rec['legs'][b]['arrivalDate'][:10]}): {row['verdict']}"
                  + (f": joined coast worst {sc['maxKm']:,.1f} km, {sc['ofBound']:.2f} of the bound at {sc['worst']} "
                     f"({sc['samples']} samples; {p.get('missKm')} km when added, engine {p.get('engine')})" if sc else ""))
    if args.json:
        json.dump({"engine": engine, "run": hf.iso(dt.datetime.now(dt.timezone.utc).replace(microsecond=0)), "fixes": report},
                  open(args.json, "w"), indent=1)
    if not report:
        print("no provisional fixes in", ", ".join(args.file) or args.flights_dir)


if __name__ == "__main__":
    main()
