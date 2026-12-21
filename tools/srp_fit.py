#!/usr/bin/env python3
"""Fit one radiation-pressure law per craft to all its coasting arcs at once.

The engine's cannonball area (engine 0.16.0) gives each coasting arc its
own fitted beta; real craft have arrays that tilt or fold with distance
from the Sun (engine 0.21.0: srp areaM2 {byR} / {rPoly}, flat plates).
This tool solves for ONE law shared by every coasting arc, each arc with
its own starting state (6 numbers), by least squares against the daily
Horizons samples (Gauss-Newton with the arc states eliminated block by
block, Levenberg damping on the law).

Law forms (--form; cr is fixed, so the fit gives cr x area):
  area             one effective area (m^2): the cannonball, as a check
  rpoly:N          area = c0 + c1 r + ... + cN r^N (r in AU; engine rPoly)
  byr:R1,R2,...    area at those distances (AU), a smooth monotone curve
                   through them (engine byR)
  + --plate AREA,SPEC,DIFF,AXIS   also a flat plate of that area whose tilt
                   (degrees, about N or T) is fitted: a sideways push (one
                   plate, not mirrored)

Arcs: the coasting arcs of a tools/arc_fit.py JSON (--arcs; each arc is a
stretch with no burn), optionally only those of at least --min-days.
Mass: --mass KG, or --mass-history FILE (arc_fit.py's format), the mass
at each arc's start.

Reports, per arc, the worst residual against the bound (1e-5 r, floor
10 km) with the arc's own fitted beta (arc_fit's result), with the
recorded fixed area form (--spec CR,AREA) and with the fitted law; writes
the law as a `physical.srp` block (--out) with how it was got.

Archived samples only: a Horizons query that is not cached stops the run
(no re-polling; CLAUDE.md, Source archives).

    tools/.venv/bin/python tools/srp_fit.py psp --start 2018-08-13 --stop 2033-01-01 \\
        --model-range 2018-08-13,2033-01-02 --arcs staging/psp/arcs-srp.json --min-days 30 \\
        --cr 1.6667 --mass 555 --form rpoly:2 --spec 1.6667,4.155 --out staging/psp/srp-law.json
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import arc_fit as af  # noqa: E402
import fit_horizons_path as h1  # noqa: E402

_get = h1.hz_get


def offline_get(params):
    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()
    if not os.path.exists(os.path.join(h1.CACHE, key + ".txt")):
        raise SystemExit("not in the archive (this tool does not poll Horizons): " + json.dumps(params)[:240])
    return _get(params)


h1.hz_get = offline_get
AU_KM = af.AU_KM

PROP = r"""
async (a) => {
  const nb = await import('/engine/nbody.js');
  const sys = nb.makeSystem({
    star: {name: 'Sun', gm: a.sunGm, pos: a.sun[0], vel: a.sun[1]},
    bodies: a.bodies.map((b) => ({name: b.name, gm: b.gm, pos: b.pos, vel: b.vel, ...(b.zonal ? {zonal: b.zonal} : {})})),
    particles: a.parts.map((p, k) => ({name: 'p' + k, pos: p.pos, vel: p.vel, ...(p.srp ? {srp: p.srp} : {})})),
    epoch: a.t0, frame: 'barycentric'});
  const nM = sys.nMassive, pos = [];
  let s = sys;
  for (const t of a.times) {
    if (t !== s.t) s = nb.integrate(s, t, {tol: a.tol, relativity: true});
    pos.push(a.parts.map((_, k) => [s.x[3 * (nM + k)], s.x[3 * (nM + k) + 1], s.x[3 * (nM + k) + 2]]));
  }
  return pos;
}
"""


class Law:
    """The law's parameters -> the engine's srp block (without massKg)."""

    def __init__(self, form, cr, area0, plate=None):
        self.cr, self.plate = cr, plate
        if form == "area":
            self.kind, self.names, self.p0 = "area", ["areaM2"], [area0]
        elif form.startswith("rpoly:"):
            n = int(form.split(":")[1])
            self.kind, self.names, self.p0 = "rpoly", [f"c{k}" for k in range(n + 1)], [area0] + [0.0] * n
        elif form.startswith("byr:"):
            self.nodes = [float(x) for x in form.split(":")[1].split(",")]
            self.kind, self.names, self.p0 = "byr", [f"A@{r:g}" for r in self.nodes], [area0] * len(self.nodes)
        else:
            raise SystemExit(f"unknown --form {form}")
        if plate:
            self.names.append("tiltDeg")
            self.p0.append(10.0)
        self.step = [max(0.01, 0.01 * abs(v)) if n != "tiltDeg" else 0.5 for n, v in zip(self.names, self.p0)]

    def srp(self, p):
        p = list(p)
        tilt = p.pop() if self.plate else None
        if self.kind == "area":
            area = max(1e-6, p[0])
        elif self.kind == "rpoly":
            area = {"rPoly": p}
        else:
            area = {"byR": [[r, max(0.0, v)] for r, v in zip(self.nodes, p)]}
        out = {"cr": self.cr, "areaM2": area}
        if self.plate:
            A, sp, df, axis = self.plate
            out["plates"] = [{"areaM2": A, "specular": sp, "diffuse": df, "axis": axis, "tiltDeg": tilt}]
        return out


def load(args):
    target = af.IDS[args.flight]["id"]
    jd, hpos, hvel = af.vectors(target, args.start, args.stop, centre="500@10")
    m0, m1 = args.model_range.split(",")
    model = af.Model(m0, m1)
    sun = np.array([model.states["Sun"][round(j, 6)][0] for j in jd])
    sunv = np.array([model.states["Sun"][round(j, 6)][1] for j in jd])
    return target, jd, hpos + sun, hvel + sunv, np.linalg.norm(hpos, axis=1), model


def arcs_from(args, jd):
    doc = json.load(open(args.arcs))
    out = []
    for a in doc["arcs"]:
        i0 = int(np.argmin(np.abs(jd - a["epochJdTdb"])))
        i1 = i0 + int(round(a["days"]))
        if a["days"] < args.min_days or i1 >= len(jd) or abs(jd[i0] - a["epochJdTdb"]) > 1e-4 or (args.until and a["end"][:10] > args.until):
            continue
        out.append({"i0": i0, "i1": i1, "start": a["start"], "end": a["end"], "days": a["days"],
                    "state0": np.array(a["stateAU"], float), "betaArc": a["beta"], "maxArc": a["maxKm"]})
    return out


class Fitter:
    def __init__(self, eng, model, jd, pos, rsun, law, mass_at, rel, floor):
        self.eng, self.model, self.jd, self.pos, self.rsun = eng, model, jd, pos, rsun
        self.law, self.mass_at, self.rel, self.floor = law, mass_at, rel, floor

    def run(self, arc, parts):
        t = [j - af.J2000_JD for j in self.jd[arc["i0"]:arc["i1"] + 1]]
        arg = dict(self.model.scene(self.jd[arc["i0"]]), parts=parts, times=t, tol=1e-12)
        self.eng.calls += 1
        return np.array(self.eng.page.evaluate(PROP, arg))

    def part(self, x, srp, mass):
        return {"pos": list(map(float, x[:3])), "vel": list(map(float, x[3:])), "srp": {**srp, "massKg": mass} if srp else None}

    def jac(self, arc, x, p):
        """Residuals (km) and Jacobians wrt the arc state (per km, per 0.1 mm/s) and the law (per step)."""
        mass = self.mass_at(self.jd[arc["i0"]])
        srp = self.law.srp(p)
        sx = [1.0 / AU_KM] * 3 + [1e-7 * af.KMS_TO_AUD] * 3
        parts = [self.part(x, srp, mass)]
        for i in range(6):
            for s in (1, -1):
                y = x.copy(); y[i] += s * sx[i]; parts.append(self.part(y, srp, mass))
        for j, h in enumerate(self.law.step):
            for s in (1, -1):
                q = list(p); q[j] += s * h; parts.append(self.part(x, self.law.srp(q), mass))
        P = self.run(arc, parts)
        obs = self.pos[arc["i0"]:arc["i1"] + 1]
        res = (P[:, 0] - obs).reshape(-1) * AU_KM
        Js = np.array([(P[:, 1 + 2 * i] - P[:, 2 + 2 * i]).reshape(-1) * AU_KM / 2 for i in range(6)]).T
        Jg = np.array([(P[:, 13 + 2 * j] - P[:, 14 + 2 * j]).reshape(-1) * AU_KM / 2 for j in range(len(p))]).T if len(p) else np.zeros((len(res), 0))
        return res, Js, Jg, sx

    def residual(self, arc, x, srp):
        mass = self.mass_at(self.jd[arc["i0"]])
        P = self.run(arc, [self.part(x, srp, mass)])
        d = (P[:, 0] - self.pos[arc["i0"]:arc["i1"] + 1]) * AU_KM
        r = np.linalg.norm(d, axis=1)
        b = np.array([af.bound_km(q, self.rel, self.floor) for q in self.rsun[arc["i0"]:arc["i1"] + 1]])
        ok, _ = af.check({"res": d, "i0": arc["i0"], "i1": arc["i1"]}, self.rsun, self.rel, self.floor)
        return r, b, ok

    def summary(self, arc, x, srp):
        r, b, ok = self.residual(arc, x, srp)
        return {"maxKm": round(float(r.max()), 1), "rmsKm": round(float(np.sqrt((r ** 2).mean())), 1),
                "worstOfBound": round(float((r / b).max()), 3), "samplesOver": int((r > b).sum()), "passesArcFitRule": bool(ok)}

    def fit_states(self, arcs, srp, iters=6):
        """Each arc's state alone, for a fixed srp block (None = no light)."""
        out = []
        for arc in arcs:
            x = arc["state0"].copy()
            mass = self.mass_at(self.jd[arc["i0"]])
            sx = [1.0 / AU_KM] * 3 + [1e-7 * af.KMS_TO_AUD] * 3
            lam, best = 1e-4, None
            for _ in range(iters):
                parts = [self.part(x, srp, mass)]
                for i in range(6):
                    for s in (1, -1):
                        y = x.copy(); y[i] += s * sx[i]; parts.append(self.part(y, srp, mass))
                P = self.run(arc, parts)
                obs = self.pos[arc["i0"]:arc["i1"] + 1]
                res = (P[:, 0] - obs).reshape(-1) * AU_KM
                c = float(res @ res)
                if best is not None and c > best[0]:
                    x, lam = best[1].copy(), lam * 10
                    continue
                best = (c, x.copy())
                J = np.array([(P[:, 1 + 2 * i] - P[:, 2 + 2 * i]).reshape(-1) * AU_KM / 2 for i in range(6)]).T
                A = J.T @ J
                d = np.linalg.lstsq(A + lam * np.diag(np.diag(A)), -J.T @ res, rcond=None)[0]
                x = x + d * np.array(sx)
                lam = max(lam / 10, 1e-8)
            out.append(best[1])
        return out

    def fit_law(self, arcs, p0, states, iters=12, log=print):
        p = np.array(p0, float)
        xs = [s.copy() for s in states]
        lam, best = 1e-3, None
        for it in range(iters):
            H = np.zeros((len(p), len(p))); g = np.zeros(len(p)); cost = 0.0
            blocks = []
            for arc, x in zip(arcs, xs):
                res, Js, Jg, sx = self.jac(arc, x, p)
                cost += float(res @ res)
                A = Js.T @ Js; B = Js.T @ Jg; C = Jg.T @ Jg
                Ai = np.linalg.pinv(A + 1e-9 * np.trace(A) * np.eye(6))
                H += C - B.T @ Ai @ B
                g += Jg.T @ res - B.T @ Ai @ (Js.T @ res)
                blocks.append((Ai, B, Js.T @ res, sx))
            if best is not None and cost > best[0]:
                p, xs, lam = best[1].copy(), [s.copy() for s in best[2]], lam * 10
                log(f"  law iter {it + 1}: cost up ({cost:.4g} > {best[0]:.4g}), damping {lam:.0e}")
                continue
            best = (cost, p.copy(), [s.copy() for s in xs])
            log(f"  law iter {it + 1}: rms {np.sqrt(cost / sum(3 * (a['i1'] - a['i0'] + 1) for a in arcs)):.2f} km, "
                + ", ".join(f"{n} {v:.6g}" for n, v in zip(self.law.names, p)))
            dg = -np.linalg.lstsq(H + lam * np.diag(np.diag(H)) + 1e-12 * np.eye(len(p)), g, rcond=None)[0]
            for k, (Ai, B, Jr, sx) in enumerate(blocks):
                ds = -Ai @ (Jr + B @ dg)
                xs[k] = xs[k] + ds * np.array(sx)
            p = p + dg * np.array(self.law.step)
            lam = max(lam / 10, 1e-7)
            if np.all(np.abs(dg) < 1e-3):
                break
        return best[1], best[2], H


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight")
    ap.add_argument("--start", required=True)
    ap.add_argument("--stop", required=True)
    ap.add_argument("--model-range", required=True, help="START,STOP of the archived body tables (as arc_fit.py fetched them)")
    ap.add_argument("--arcs", required=True, help="tools/arc_fit.py JSON: its arcs are the coasting stretches")
    ap.add_argument("--min-days", type=float, default=30.0)
    ap.add_argument("--until", help="YYYY-MM-DD: only arcs that end by then (e.g. Horizons' fit-to-tracking date)")
    ap.add_argument("--cr", type=float, required=True)
    ap.add_argument("--mass", type=float, help="kg, constant")
    ap.add_argument("--mass-history", help="arc_fit.py mass history JSON (mass at each arc's start)")
    ap.add_argument("--form", default="rpoly:1")
    ap.add_argument("--area0", type=float, help="starting area, m^2 (default the --spec area)")
    ap.add_argument("--plate", help="AREA,SPECULAR,DIFFUSE,AXIS: add a flat plate with a fitted tilt")
    ap.add_argument("--spec", help="CR,AREA: the recorded area form, for comparison")
    ap.add_argument("--rel", type=float, default=1e-5)
    ap.add_argument("--floor-km", type=float, default=10.0)
    ap.add_argument("--iters", type=int, default=12)
    ap.add_argument("--drop-over", type=float, default=5.0, help="set aside arcs whose state-only fit is this many times the bound")
    ap.add_argument("--out")
    args = ap.parse_args()
    if not (args.mass or args.mass_history):
        ap.error("--mass or --mass-history")
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    if args.mass_history:
        mh = af.MassHistory(None, json.load(open(args.mass_history)))
        mass_at = lambda j: mh.at(j)[0]  # noqa: E731
    else:
        mass_at = lambda j: args.mass  # noqa: E731
    spec = [float(x) for x in args.spec.split(",")] if args.spec else None
    area0 = args.area0 or (spec[1] * spec[0] / args.cr if spec else 5.0)
    plate = None
    if args.plate:
        a, s, d, ax = args.plate.split(",")
        plate = (float(a), float(s), float(d), ax)
    law = Law(args.form, args.cr, area0, plate)
    target, jd, pos, vel, rsun, model = load(args)
    arcs = arcs_from(args, jd)
    log(f"{args.flight}: {len(arcs)} coasting arcs of {args.min_days:g} d or more from {args.arcs}; form {args.form}"
        + (f" + plate {args.plate}" if plate else ""))
    t0 = time.time()
    with af.Engine() as eng:
        F = Fitter(eng, model, jd, pos, rsun, law, mass_at, args.rel, args.floor_km)
        spec_srp = {"cr": spec[0], "areaM2": spec[1]} if spec else None
        start = F.fit_states(arcs, law.srp(law.p0))
        # an arc no coast fits (a flyby or a burn the arc file did not mark): set aside, said in the log and the output
        dropped, keep = [], []
        for arc, x in zip(arcs, start):
            q = F.summary(arc, x, law.srp(law.p0))
            if q["worstOfBound"] > args.drop_over:
                dropped.append({"start": arc["start"], "end": arc["end"], "worstOfBound": q["worstOfBound"], "maxKm": q["maxKm"]})
                log(f"  set aside {arc['start'][:10]} .. {arc['end'][:10]}: {q['maxKm']:.0f} km, {q['worstOfBound']:.1f} x the bound with the starting law")
            else:
                keep.append((arc, x))
        arcs, start = [a for a, _ in keep], [x for _, x in keep]
        xs_spec = F.fit_states(arcs, spec_srp) if spec else None
        p, xs, H = F.fit_law(arcs, law.p0, start, iters=args.iters, log=log)
        try:
            cov = np.linalg.inv(H)
        except np.linalg.LinAlgError:
            cov = np.full_like(H, np.nan)
        rows = []
        for k, arc in enumerate(arcs):
            row = {"start": arc["start"], "end": arc["end"], "days": arc["days"],
                   "rAu": [round(float(rsun[arc["i0"]:arc["i1"] + 1].min()), 4), round(float(rsun[arc["i0"]:arc["i1"] + 1].max()), 4)],
                   "perArcBeta": {"beta": arc["betaArc"], "maxKm": arc["maxArc"]},
                   "law": F.summary(arc, xs[k], law.srp(p))}
            if spec:
                row["spec"] = F.summary(arc, xs_spec[k], spec_srp)
            rows.append(row)
            fmt = lambda q: f"{q['maxKm']:7.1f} km, rms {q['rmsKm']:5.1f}, {q['samplesOver']:2d} over{'' if q['passesArcFitRule'] else ' FAIL'}"  # noqa: E731
            log(f"  {arc['start'][:10]} .. {arc['end'][:10]} ({arc['days']:4.0f} d, r {row['rAu'][0]:.3f}-{row['rAu'][1]:.3f} AU): "
                + (f"spec {fmt(row['spec'])} | " if spec else "") + f"law {fmt(row['law'])}")
        calls = eng.calls
    sig = np.sqrt(np.abs(np.diag(cov))) * np.array(law.step)
    log(f"law: " + ", ".join(f"{n} {v:.6g} +- {s:.2g}" for n, v, s in zip(law.names, p, sig)) + f"; {calls} engine calls, {time.time() - t0:.0f} s")
    over = lambda key: sum(1 for r in rows if not r[key]["passesArcFitRule"])  # noqa: E731
    rms = lambda key: float(np.sqrt(np.mean([r[key]["rmsKm"] ** 2 for r in rows])))  # noqa: E731
    log(f"arcs failing arc_fit's rule: law {over('law')} of {len(rows)}" + (f", spec {over('spec')}" if spec else "")
        + f"; rms over arcs: law {rms('law'):.1f} km" + (f", spec {rms('spec'):.1f} km" if spec else ""))
    if args.out:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "engine", "tools"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
        srp = law.srp(p)
        out = {"flight": args.flight, "target": target, "tool": "tools/srp_fit.py", "commit": commit + ("-dirty" if dirty else ""),
               "engine": open(os.path.join(ROOT, "engine", "VERSION")).read().strip(),
               "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "command": " ".join(["tools/.venv/bin/python", "tools/srp_fit.py"] + sys.argv[1:]),
               "form": args.form, "plate": args.plate, "cr": args.cr, "mass": args.mass, "massHistory": args.mass_history,
               "params": {n: float(v) for n, v in zip(law.names, p)}, "sigma": {n: float(s) for n, s in zip(law.names, sig)},
               "physicalSrp": srp, "arcs": rows, "setAside": dropped, "dropOver": args.drop_over, "arcsSource": args.arcs, "minDays": args.min_days, "until": args.until,
               "failingArcFitRule": {"law": over("law"), **({"spec": over("spec")} if spec else {}), "of": len(rows)},
               "rmsKm": {"law": round(rms("law"), 2), **({"spec": round(rms("spec"), 2)} if spec else {})},
               "bound": {"rel": args.rel, "floorKm": args.floor_km}}
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        json.dump(out, open(args.out, "w"), indent=1)
        log(f"wrote {args.out}")


if __name__ == "__main__":
    main()
