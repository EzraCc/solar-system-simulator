#!/usr/bin/env python3
"""Ion thrust fitted one orbit solution at a time, then joined. Replaces the scripts each ion craft's audit used to copy.

A navigation record is a chain of solutions that jump where they meet. Thrust fitted across a jump would explain the
jump as a push, so each solution is fitted alone (tools/thrust_refit.py), side by side, and the pieces are joined with
one mass history.

    thrust_pieces.py split plan.json --dir staging/X/path        write in-NN.json per solution, and list them
    thrust_pieces.py fit plan.json --dir ... [--only 3 5]        run thrust_refit.py on them (offline)
    thrust_pieces.py join plan.json --dir ... --out physical.json

plan.json: {"craft": "deep_space_1", "from", "to": UTC, "jumpKm": 250,
  "models": [{"until": UTC, "file": thrust_model.py's --physical output, "isp": 2960}, ...]   in time order
  "mass": {"t", "kg", "source"},                       the published mass at the start
  "chemical": [[UTC, kg left], ...],                   published amounts; straight lines between (leave out if none)
  "srp": {"cr", "areaM2"}, "maxMn": 92,
  "leaveOut": [{"from", "to", "why"}],                 days whose fitted push is an error of the record: not flown
  "addArcs": [an arc for such days, with "why"], "engineRange"?: free text for the report,
  "plan"?: the mission's own plan file (pull_horizons.py --plan)}
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G0 = 9.80665
ISO = "%Y-%m-%dT%H:%M:%SZ"
GRID = 6 * 3600                 # the refit's own samples are 6 hours apart


def when(s):
    return dt.datetime.strptime(s[:19].rstrip("Z") + ("T00:00:00" if len(s) == 10 else ""), "%Y-%m-%dT%H:%M:%S")


def snap(t, up):
    s = (t - dt.datetime(1970, 1, 1)).total_seconds() / GRID
    return dt.datetime(1970, 1, 1) + dt.timedelta(seconds=GRID * (math.ceil(s) if up else math.floor(s)))


def solutions(plan, events=None):
    """[(from, to)]: the stretches between jumps of jumpKm or more, over a day long."""
    if events is None:
        with open(os.path.join(ROOT, "data", "horizons-check", plan["craft"], "flags.json")) as f:
            flags = json.load(f)
        # a craft with no public file has all its jumps in the part checked on Horizons' rows alone
        events = flags["events"] + ([] if flags["files"] else [e for z in flags.get("horizonsOnly", []) for e in z.get("events", [])])
    a, b = when(plan["from"]), when(plan["to"])
    edges = [a]
    for e in sorted(events, key=lambda e: e["from"]):
        if "solution-jump" in e["flags"] and (e.get("gapKm") or 0) >= plan.get("jumpKm", 250) and a < when(e["from"]) < b:
            edges += [snap(when(e["from"]), False), snap(when(e["to"]), True)]
    edges.append(b)
    return [(p, q) for p, q in zip(edges[::2], edges[1::2]) if (q - p).total_seconds() > 86400]


def chemical_left(plan, t):
    rows = [(when(a), kg) for a, kg in plan.get("chemical") or []]
    if not rows:
        return 0.0
    if t <= rows[0][0]:
        return rows[0][1]
    for (a, x), (b, y) in zip(rows, rows[1:]):
        if t <= b:
            return x + (y - x) * ((t - a) / (b - a))
    return rows[-1][1]


def mass_at(plan, t, xenon):
    start = plan["mass"]
    return start["kg"] - xenon - (chemical_left(plan, when(start["t"])) - chemical_left(plan, t))


def used(arcs, isp):
    return sum(abs(a["thrustMn"][0]) * 1e-3 / (isp * G0) * (when(q) - when(p)).total_seconds() for a in arcs for p, q in a["on"])


def left_out(plan, p, q):
    return any(when(x["from"]) <= when(p) < when(x["to"]) for x in plan.get("leaveOut", []))


def split(plan, folder):
    out, xenon = [], 0.0
    for n, (a, b) in enumerate(solutions(plan)):
        m = next(m for m in plan["models"] if a < when(m["until"]))
        with open(m["file"]) as f:
            T = json.load(f)["thrust"]
        lo, hi = a.strftime(ISO), b.strftime(ISO)
        arcs = []
        for arc in T["arcs"]:
            on = [[max(p, lo), min(q, hi)] for p, q in arc["on"] if q > lo and p < hi]
            on = [o for o in on if o[0] < o[1] and not left_out(plan, *o)]
            if on:
                arcs.append({**arc, "on": on})
        T.update(arcs=arcs, isp=m["isp"], kicks=[k for k in T.get("kicks", []) if lo < k["t"] < hi and not left_out(plan, k["t"], k["t"])])
        kg = round(mass_at(plan, a, xenon), 2)
        with open(os.path.join(folder, f"in-{n:02d}.json"), "w") as f:
            json.dump({"mass": [{"t": lo, "kg": kg, "kind": "calculated", "how": "published mass less what the thrust used"}], "srp": plan["srp"], "thrust": T}, f, indent=1)
        added = [x for x in plan.get("addArcs", []) if lo <= x["on"][0][0] < hi]
        xenon += used(arcs + added, m["isp"])
        out.append((n, a, b, len(arcs), len(T["kicks"]), kg))
    return out


def fit(plan, folder, only, side_by_side):
    rows = [r for r in split(plan, folder) if (not only or r[0] in only)]
    srp = plan["srp"]

    def go(r):
        n, a, b, arcs, kicks, _ = r
        if not arcs + kicks:
            return r, "no thrust"
        # a piece that holds days left out is fitted up to them
        stop = min([when(x["from"]) for x in plan.get("leaveOut", []) if a < when(x["from"]) < b] + [b])
        q = subprocess.run([sys.executable, os.path.join(HERE, "pipeline.py"), "offline", "--", os.path.join(HERE, "thrust_refit.py"), plan["craft"], "--checked", *(["--plan", plan["plan"]] if plan.get("plan") else []),
                            "--physical", os.path.join(folder, f"in-{n:02d}.json"), "--srp", f"{srp['cr']},{srp['areaM2']}", "--start", a.strftime(ISO),
                            "--stop", stop.strftime(ISO), "--jobs", "2", "--out", os.path.join(folder, f"refit-{n:02d}.json")], cwd=ROOT, capture_output=True, text=True)
        with open(os.path.join(folder, f"refit-{n:02d}.log"), "w") as f:
            f.write(q.stderr + q.stdout)
        return r, ("" if q.returncode == 0 else "FAILED: ") + "\n    ".join((q.stderr + q.stdout).strip().split("\n")[-4:])
    ok = True
    with cf.ThreadPoolExecutor(side_by_side) as ex:
        for r, text in ex.map(go, rows):
            ok &= not text.startswith("FAILED")
            print(f"{r[0]:2d} {r[1]:%Y-%m-%d} to {r[2]:%Y-%m-%d}: {r[3]} arcs, {r[4]} kicks, {r[5]} kg\n    {text}", flush=True)
    return ok


def join(plan, folder):
    start = plan["mass"]
    mass = [{"t": start["t"], "kg": start["kg"], "kind": "known", "source": start["source"]}]
    how = "published mass less xenon at the fitted thrust" + (" and other propellant between its published amounts" if plan.get("chemical") else "")
    arcs, kicks, fitted, commands, base, xenon = [], [], [], [], None, 0.0

    def point(t):
        mass.append({"t": t.strftime(ISO), "kg": round(mass_at(plan, t, xenon), 2), "kind": "calculated", "how": how})
    for n, (a, b) in enumerate(solutions(plan)):
        done = os.path.join(folder, f"refit-{n:02d}.json")
        had = os.path.exists(done)
        with open(done if had else os.path.join(folder, f"in-{n:02d}.json")) as f:
            T = json.load(f)["thrust"]
        if not had and T["arcs"] + T["kicks"]:
            raise SystemExit(f"piece {n} ({a:%Y-%m-%d}) has thrust and no refit: run fit --only {n}")
        mine = T["arcs"] + [{k: v for k, v in x.items() if k != "why"} for x in plan.get("addArcs", []) if a.strftime(ISO) <= x["on"][0][0] < b.strftime(ISO)]
        flow = T["isp"] * G0
        for p, q, f in sorted((when(p), when(q), abs(x["thrustMn"][0]) * 1e-3 / flow) for x in mine for p, q in x["on"]):
            if (p - when(mass[-1]["t"])).total_seconds() > 86400 * 3:
                point(p)
            xenon += f * (q - p).total_seconds()
            if (q - when(mass[-1]["t"])).total_seconds() > 86400 * 3:
                point(q)
        arcs += mine
        kicks += T["kicks"]
        fitted.append([a.strftime(ISO), b.strftime(ISO)])
        if had:
            commands.append(T["command"])
            base = T
    end = when(plan["to"])
    if (end - when(mass[-1]["t"])).total_seconds() > 0:
        point(end)
    arcs.sort(key=lambda x: x["on"][0][0])
    kicks.sort(key=lambda k: k["t"])
    on = sorted(o for x in arcs for o in x["on"])
    for p, q in zip(on, on[1:]):
        if p[1] > q[0]:
            raise SystemExit(f"thrust overlaps: {p} and {q}")
    over = [x for x in arcs if abs(x["thrustMn"][0]) > plan["maxMn"]]
    for x in over:
        print(f"MORE THAN THE ENGINE GIVES: {x['thrustMn'][0]} mN from {x['on'][0][0]}")
    thrust = {**(base or {}), "arcs": arcs, "kicks": kicks, "refitted": fitted, "command": "; ".join(commands)}
    if len({m["isp"] for m in plan["models"]}) > 1:
        thrust["ispBy"] = [{"from": f, "isp": float(m["isp"])} for f, m in zip([start["t"]] + [m["until"] for m in plan["models"]], plan["models"])]
    burned = chemical_left(plan, when(start["t"])) - chemical_left(plan, end)
    phys = {"mass": mass, "massSummary": {"startKg": start["kg"], "endKg": mass[-1]["kg"], "xenonKg": round(xenon, 1), "chemicalKg": round(burned, 1)},
            "srp": plan["srp"], "thrust": thrust}
    print(f"{len(arcs)} arcs, {len(kicks)} kicks, {len(mass)} mass points; xenon {xenon:.1f} kg; {mass[-1]['kg']} kg at the end; most {max([abs(x['thrustMn'][0]) for x in arcs] or [0]):.1f} mN")
    return phys, not over


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("split", "fit", "join"))
    ap.add_argument("plan")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--only", type=int, nargs="*")
    ap.add_argument("--side-by-side", type=int, default=6)
    ap.add_argument("--out")
    a = ap.parse_args()
    with open(a.plan) as f:
        plan = json.load(f)
    if a.what == "split":
        for r in split(plan, a.dir):
            print(f"{r[0]:2d} {r[1]:%Y-%m-%d %H:%M} to {r[2]:%Y-%m-%d %H:%M}: {r[3]} arcs, {r[4]} kicks, {r[5]} kg")
    elif a.what == "fit":
        sys.exit(0 if fit(plan, a.dir, a.only, a.side_by_side) else 1)
    else:
        if not a.out:
            ap.error("join needs --out")
        phys, ok = join(plan, a.dir)
        with open(a.out, "w") as f:
            json.dump(phys, f, indent=1)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
