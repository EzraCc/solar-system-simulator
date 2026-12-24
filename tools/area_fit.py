#!/usr/bin/env python3
"""Fit a craft's effective area for sunlight pressure by distance from the Sun, from its checked trajectory files.

For a craft with no engine arcs (tools/thrust_refit.py does this for the ones that have them). The path is read through
tools/clean_record.py and parted wherever something else acts: every burn and position jump the data check found that
changes the velocity by 10 mm/s or more, and the days around a planet flyby. Each quiet stretch is flown by the engine
from its first state, and the areas (at the given distances, a smooth curve between) are the ones that leave the smallest
misses over all of them (least squares; a stretch with something unlisted in it counts less, Huber).

The mass is held at the value given: no propellant use is assumed. What the propellant does to the acceleration (area over
mass) is a step in the area's scale at each date in --steps, fitted with it. So the result is an effective area, not a
measured one.

    tools/.venv/bin/python tools/area_fit.py lucy --mass 1550,nssdca-lucy --at 1,1.3,1.8,2.6,4,5.5 \\
        --steps 2024-02-03T22:00:00Z,2027-04-03T23:30:00Z,2028-07-01T17:00:00Z --out staging/lucy/physical.json
"""
import argparse
import concurrent.futures as cf
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clean_record as cr  # noqa: E402
import coast_kicks as ck  # noqa: E402
import horizons_data_check as C  # noqa: E402
import horizons_fit as hf  # noqa: E402
import thrust_fit as tf  # noqa: E402
import thrust_model as tm  # noqa: E402
import thrust_refit as tr  # noqa: E402

MIN_MS, NEAR_DAYS, SHORTEST, LONGEST, SAMPLES = 0.01, 3.0, 20.0, 400.0, 24


def stretches(craft, pull, until, skip=()):
    """[(jd TDB, pos AU, vel AU/day)] of each quiet stretch, SAMPLES states each. `skip`: [(from, to)] UTC left out."""
    flags = cr.checked(craft)
    cuts = [(C.et_of(hf.utc(e["from"])), C.et_of(hf.utc(e["to"]))) for e in cr.in_use(flags)[0] if e.get("dvMs", 0) >= MIN_MS]
    day = 86400.0
    ends = [(a, b) for a, b in pull.cover]
    grid = np.arange(ends[0][0] + NEAR_DAYS * day, min(ends[-1][1], until), day / 4)
    x = pull.states(grid)
    for n, far in (("Venus", 2e6), ("Earth", 3e6)):
        d = np.linalg.norm(x[:, :3] - pull.planets.state_from_sun(n, grid)[0], axis=1)
        for t in grid[np.nan_to_num(d, nan=1e12) < far]:
            cuts.append((t - day, t + day))
    cuts += [(C.et_of(hf.utc(a)), C.et_of(hf.utc(b))) for a, b in skip]
    cuts = sorted(cuts) + [(grid[-1], grid[-1])]
    out, at = [], grid[0]
    for a, b in cuts:
        n = max(1, math.ceil((a - at) / day / LONGEST))
        for k in range(n):
            t0, t1 = at + (a - at) * k / n + 600, at + (a - at) * (k + 1) / n - 600
            if (t1 - t0) / day >= SHORTEST:
                et = np.linspace(t0, t1, SAMPLES)
                s = pull.states(et)
                ok = ~np.isnan(s[:, 0])
                if ok[0] and ok.sum() > SAMPLES / 2:
                    e = math.radians(C.OBLIQUITY_J2000_DEG)
                    m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])
                    out.append((2451545.0 + et[ok] / day, s[ok, :3] @ m.T / hf.AU_KM, s[ok, 3:] @ m.T / hf.AU_KM * day))
        at = max(at, b)
    return out


def srp(cr_, at, areas, steps, scale, first):
    s = {"cr": cr_, "areaM2": {"byR": [[r, float(a)] for r, a in zip(at, areas)]}}
    if steps:
        k, rows = 1.0, [{"t": first, "k": 1.0}]
        for t, q in zip(steps, scale):
            rows += [{"t": t, "k": k}, {"t": t, "k": float(q)}]
            k = float(q)
        s["areaM2"]["scale"] = rows
    return s


def misses(job):
    """One stretch: its misses (km) with the areas and scales given, and their slope with each."""
    (jd, pos, vel), mass, cr_, at, v, steps, first = job
    n = len(at)
    with ck.Engine() as eng:
        def run(w):
            phys = {"mass": mass, "srp": srp(cr_, at, w[:n], steps, w[n:], first)}
            return (tr.fly(eng, phys, jd[0], pos[0], vel[0], jd[1:], [tm.Model([], [])])[0][0] - pos[1:]).ravel() * hf.AU_KM
        r = run(v)
        J = [(run(v * np.where(np.arange(len(v)) == k, 1.05, 1.0)) - r) / (0.05 * v[k]) for k in range(len(v))]
    return r, np.array(J).T


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("craft")
    ap.add_argument("--mass", required=True, metavar="KG,SOURCE", help="launch mass and the flight file's source id for it")
    ap.add_argument("--cr", type=float, default=1.3)
    ap.add_argument("--at", required=True, help="distances from the Sun, AU")
    ap.add_argument("--steps", default="", help="dates (UTC) at which the area's scale may step: the large burns")
    ap.add_argument("--skip", action="append", default=[], metavar="FROM/TO", help="UTC dates to leave out: a stay at an asteroid (repeatable)")
    ap.add_argument("--first", type=float, default=80.0, help="first guess, m^2")
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    man = json.load(open(cr.manifest_path(args.craft)))
    pull = cr.CleanPull(args.craft, "0")
    at, steps = [float(x) for x in args.at.split(",")], [s for s in args.steps.split(",") if s]
    kg, src = args.mass.split(",")
    first = man["liftoff"]["utc"] if man.get("liftoff") else hf.iso(C.utc(pull.cover[0][0]))
    mass = [{"t": first, "kg": float(kg), "kind": "known", "source": src}]
    legs = stretches(args.craft, pull, math.inf, [s.split("/") for s in args.skip])
    v = np.array([args.first] * len(at) + [1.0] * len(steps))
    w0 = np.array([1 / (g[0][-1] - g[0][0]) ** 2 for g in legs])
    peak = lambda x: float(np.linalg.norm(x.reshape(-1, 3), axis=1).max())  # noqa: E731
    with cf.ProcessPoolExecutor(max_workers=args.jobs) as pool:
        go = lambda u: list(pool.map(misses, [(g, mass, args.cr, at, u, steps, first) for g in legs]))  # noqa: E731
        for _ in range(args.passes):
            out, hub, d = go(v), np.ones(len(legs)), np.zeros(len(v))
            hold = np.diag((0.3 * v) ** -2.0)            # a distance the craft hardly visits stays near its neighbours' first guess
            for _ in range(20):
                sz = np.array([w * np.sqrt(np.mean((r + J @ d) ** 2)) for w, (r, J) in zip(w0, out)])
                s2 = max(np.median(sz), 1e-12) ** 2
                hub = np.minimum(1, 1.5 * np.median(sz) / np.maximum(sz, 1e-12))
                H = sum(h * w * w * J.T @ J / len(r) for h, w, (r, J) in zip(hub, w0, out)) / s2
                g = sum(h * w * w * J.T @ r / len(r) for h, w, (r, J) in zip(hub, w0, out)) / s2
                d = -np.linalg.solve(H + 0.01 * hold, g)
            v = np.maximum(v + d, 0.2 * v)
        out = go(v)
    for g, (r, _), h in zip(legs, out, hub):
        R = np.linalg.norm(g[1], axis=1)
        print(f"  {hf.iso(C.utc((g[0][0] - 2451545.0) * 86400))[:10]} {g[0][-1] - g[0][0]:5.0f} days, {R.min():.2f}-{R.max():.2f} AU: {peak(r):9,.0f} km off, weight {h:.2f}")
    n = len(at)
    print("area by distance: " + ", ".join(f"{a:.1f} m^2 at {r:g} AU" for r, a in zip(at, v[:n])) + ("; scale " + ", ".join(f"{q:.3f} from {t[:10]}" for t, q in zip(steps, v[n:])) if steps else ""))
    how = ("effective area by distance from the Sun, fitted to the checked trajectory files (tools/area_fit.py at " + tf.git_head() + "); the mass is held at "
           "its launch value, so the scale's steps carry the propellant used")
    doc = {"physical": {"mass": mass, "srp": {**srp(args.cr, at, [round(x, 1) for x in v[:n]], steps, [round(x, 3) for x in v[n:]], first), "how": how}}}
    with open(args.out, "w") as f:
        json.dump(doc, f, indent=1)
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
