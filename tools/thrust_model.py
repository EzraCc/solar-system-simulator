#!/usr/bin/env python3
"""Thrust as physics: engine arcs and chemical kicks fitted to JPL Horizons
states (engine 0.19.0 thrust laws and kicks; docs/fit-reports/ion-thrust.md).

tools/thrust_fit.py is the detector: a push per day, with its kind (ion,
impulse, small, flyby, quiet). This turns that evidence into a few numbers
per manoeuvre:

- **Arc** (ion engines): on over intervals with pauses between (start and
  end times to the minute), a thrust level with its drift (mN, a polynomial
  in days: the throttle setting and the arrays' power), and steering (the
  angle alpha from the along-track axis toward the Sun-outward axis, and
  beta out of the orbit plane, degrees, polynomials in days). Mass flow
  |F| / (Isp g0). Where the steering can't follow one polynomial, the arc
  splits at a pause (where the attitude was changed).
- **Kick** (chemical burns, small pushes): a time and a delta-v (RTN),
  instantaneous, as the agencies' trajectory files carry them.

Fit: per span, from the Horizons state at the daily sample before it, the
craft integrated with the n-body model (as tools/arc_fit.py: Horizons
planets, the Moon, Earth's J2-J5, the Sun's 1PN term, SRP from the spec)
and the law's thrust in the engine's force form, to the sample after it;
Levenberg-Marquardt on positions (1 km) and velocities (1 mm/s) at every
daily sample in between; finite-difference Jacobian with each perturbed
parameter set as its own particle in one engine run. A span of at most
--kick-max-days days is fitted both as an arc and as one kick per day, and
the better is kept (kicks on a tie: fewer numbers).

The craft's states come from where the detector had them (--checked: the record the data check cleaned).

Check: the fitted model's largest miss in each span against the path
bound (60 s along the path, 1,000 km off it; arc_fit.of_bound), as thrust_fit.py --validate.

    tools/.venv/bin/python tools/thrust_model.py bepicolombo --detector staging/bepicolombo/thrust-fit.json \\
        --json staging/bepicolombo/thrust-model.json --physical staging/bepicolombo/thrust-model-physical.json

Report only: nothing under data/ is written.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arc_fit as af  # noqa: E402
import thrust_fit as tf  # noqa: E402

ROOT = af.ROOT
AU_KM, DAY = af.AU_KM, af.DAY
KMS = AU_KM / DAY                      # AU/day -> km/s
G0 = 9.80665
EDGE_MIN = 1.0 / 1440                  # an on-interval lasts at least a minute
POWER = None   # --power: {fmax, f1, n} (mN, mN at 1 AU, exponent); arcs' magnitudes are then throttles
R_OF = None    # TDB JD -> the craft's distance from the Sun (AU), from Horizons
SHORT_ISP = None   # --short-kick-isp: short kicks take mass at this Isp (a craft with no chemical engine)


def power_cap(r):
    """The most a power-limited engine gives at r AU, mN."""
    return min(POWER["fmax"], POWER["f1"] * r ** -POWER["n"])

RUN_JS = r"""
async (a) => {
  const nb = await import('/engine/nbody.js');
  const sc = a.scene;
  const sys = nb.makeSystem({
    star: {name: 'Sun', gm: sc.sunGm, pos: sc.sun[0], vel: sc.sun[1]},
    bodies: sc.bodies.map((b) => ({name: b.name, gm: b.gm, pos: b.pos, vel: b.vel, ...(b.zonal ? {zonal: b.zonal} : {})})),
    particles: a.parts.map((p, k) => ({name: 'p' + k, pos: a.pos, vel: a.vel, ...(a.beta ? {srp: {beta: a.beta}} : {}),
                                       ...(p.spans.length || p.kicks.length ? {thrust: {frame: 'rtn', spans: p.spans, kicks: p.kicks,
                                           massKg: a.mass, massAt: sc.t0, isp: a.isp, ...(a.r ? {r: a.r} : {})}} : {})})),
    epoch: sc.t0, frame: 'barycentric'});
  let s = sys;
  const nM = s.nMassive, P = [], V = [];
  for (const t of a.times) {
    s = nb.integrate(s, t, {tol: a.tol, relativity: true});
    const pr = [], vr = [];
    for (let k = 0; k < a.parts.length; k++) { const q = 3 * (nM + k); pr.push([s.x[q], s.x[q + 1], s.x[q + 2]]); vr.push([s.v[q], s.v[q + 1], s.v[q + 2]]); }
    P.push(pr); V.push(vr);
  }
  return {P, V};
}
"""


# ------------------------------------------------------------------ the model
class Model:
    """A span's thrust: arcs (laws over on-intervals) and kicks, as a flat
    parameter vector. Times are TDB JD; thrust mN; angles degrees."""

    def __init__(self, arcs, kicks):
        self.arcs, self.kicks = arcs, kicks     # arcs: [{tRef, on: [[a, b]], mag: [...], alpha, beta}]; kicks: [{t, dv}]
        # a join between two arcs (one's end is the next one's start: the engine stays on and only the
        # steering law changes) is a fixed knot, not two free on/off edges
        edges = [(iv[0], iv[1]) for a in arcs for iv in a["on"]]
        starts, ends = {round(p, 9) for p, _ in edges}, {round(q, 9) for _, q in edges}
        # kept by place (arc, interval, end), not by time: a free edge squeezed onto a knot stays free
        both = starts & ends
        self.joints = {(i, j, k) for i, a in enumerate(arcs) for j, iv in enumerate(a["on"]) for k in (0, 1) if round(iv[k], 9) in both}
        self.window = None                      # (a, b) JD: the fit's samples; thrust outside them is unobservable

    def vector(self):
        v, steps = [], []
        for i, a in enumerate(self.arcs):
            for k, c in enumerate(a["mag"]):
                v.append(c); steps.append(([0.004, 0.0004, 2e-5] if POWER else [1.0, 0.1, 0.005])[k])
            for key in ("alpha", "beta"):
                for k, c in enumerate(a[key]):
                    v.append(c); steps.append([0.1, 0.01, 0.0005, 2e-5][k])
            for j, iv in enumerate(a["on"]):
                for k, e in enumerate(iv):
                    if (i, j, k) not in self.joints:
                        v.append(e); steps.append(0.01)
        for q in self.kicks:
            v += [q["t"]] + list(q["dv"]); steps += [0.01, 0.01, 0.01, 0.01]
        return np.array(v, float), np.array(steps, float)

    def with_vector(self, v):
        arcs, kicks, i = [], [], 0
        for ia, a in enumerate(self.arcs):
            n = len(a["mag"]); mag = list(v[i:i + n]); i += n
            na = len(a["alpha"]); al = list(v[i:i + na]); i += na
            nb = len(a["beta"]); be = list(v[i:i + nb]); i += nb
            on = []
            for j, iv in enumerate(a["on"]):
                pair = []
                for k, e in enumerate(iv):
                    if (ia, j, k) in self.joints:
                        pair.append(e)
                    else:
                        pair.append(v[i]); i += 1
                on.append(pair)
            arcs.append({"tRef": a["tRef"], "on": on, "mag": mag, "alpha": al, "beta": be})
        for q in self.kicks:
            kicks.append({"t": v[i], "dv": list(v[i + 1:i + 4]), "kind": q.get("kind")}); i += 4
        out = Model(arcs, kicks)
        out.joints, out.window = self.joints, self.window
        return out.tidy()

    def tidy(self):
        """Keep every on-interval at least a minute long and the intervals in order."""
        lo, hi = self.window or (-1e18, 1e18)
        for q in self.kicks:
            q["t"] = min(max(q["t"], lo), hi)
        if POWER:                           # an engine gives no more than its power allows
            for a in self.arcs:
                a["mag"][0] = min(a["mag"][0], 1.0)
        ivs = sorted([iv for a in self.arcs for iv in a["on"]], key=lambda iv: iv[0])
        prev = lo
        for iv in ivs:                      # forward: in order, each at least a minute
            iv[0] = max(iv[0], prev)
            iv[1] = max(iv[1], iv[0] + EDGE_MIN)
            prev = iv[1]
        nxt = hi
        for iv in reversed(ivs):            # back: inside the window, never past the next one's start
            iv[1] = min(iv[1], nxt)
            iv[0] = min(iv[0], iv[1] - EDGE_MIN)
            nxt = iv[0]
        return self

    def engine(self, isp_chem=None):
        """nbody particle thrust (force form, system time = JD - J2000). A chemical kick takes mass
        at isp_chem (the rocket equation); a short kick (engine unknown) takes none."""
        spans = []
        for a in self.arcs:
            mag = ({"powerN": {"f1": POWER["f1"] / 1000, "fmax": POWER["fmax"] / 1000, "n": POWER["n"], "rRef": 1}, "throttle": list(a["mag"])}
                   if POWER else {"forceN": [c / 1000 for c in a["mag"]]})
            law = {"tRef": a["tRef"] - af.J2000_JD, **mag,
                   "alpha": [math.radians(c) for c in a["alpha"]], "beta": [math.radians(c) for c in a["beta"]]}
            for t0, t1 in a["on"]:
                spans.append({"t0": t0 - af.J2000_JD, "t1": t1 - af.J2000_JD, "law": law})
        spans.sort(key=lambda s: s["t0"])
        kicks = [{"t": q["t"] - af.J2000_JD, "dv": [x / 1000 / KMS for x in q["dv"]],
                  **({"isp": isp_chem} if isp_chem and q.get("kind") == "chemical" else
                     {"isp": SHORT_ISP} if SHORT_ISP and q.get("kind") == "short" else {})}
                 for q in sorted(self.kicks, key=lambda q: q["t"])]
        return {"spans": spans, "kicks": kicks}

    def numbers(self):
        return len(self.vector()[0])


def poly_val(c, x):
    return sum(q * x ** k for k, q in enumerate(c))


# ------------------------------------------------------------------ first guess from the detector
def first_guess(days, jd_of, level_tol=0.97, split_deg=1.5):
    """days: the detector's rows of one span (dicts with jd, F mN, alpha, beta,
    kind). Returns arcs (on-intervals, magnitude and steering polynomials)."""
    F = np.array([d["F"] for d in days])
    full = F >= level_tol * np.percentile(F, 90)
    # the level and its drift from the full days
    t = np.array([d["jd"] for d in days]) + 0.5
    if full.sum() >= 2:
        c = np.polyfit(t[full] - t[0], F[full], 1 if full.sum() >= 5 else 0)[::-1]
        for _ in range(3):          # days within 3% of the drifting level are full
            lvl = np.array([poly_val(c, x) for x in t - t[0]])
            full = F >= level_tol * lvl
            if full.sum() >= 2:
                c = np.polyfit(t[full] - t[0], F[full], 1 if full.sum() >= 5 else 0)[::-1]
    else:
        c = [F.max()]
    lvl = np.array([poly_val(c, x) for x in t - t[0]])
    frac = np.clip(F / lvl, 0, 1)
    # on-blocks per day, placed by the neighbours (a pause sits between full days)
    blocks = []
    n = len(days)
    for i, d in enumerate(days):
        f = 1.0 if full[i] else frac[i]
        if f < 0.02:
            continue
        a = d["jd"]
        prev = full[i - 1] if i else False
        nxt = full[i + 1] if i + 1 < n else False
        if f >= 0.999 or full[i]:
            blocks.append([a, a + 1.0])
        elif prev and nxt:          # a pause in the middle of the day
            blocks += [[a, a + f / 2], [a + 1 - f / 2, a + 1]]
        elif prev:
            blocks.append([a, a + f])
        elif nxt:
            blocks.append([a + 1 - f, a + 1])
        else:
            blocks.append([a + 0.5 - f / 2, a + 0.5 + f / 2])
    on = []
    for b in blocks:
        if on and b[0] - on[-1][1] < 1e-6:
            on[-1][1] = b[1]
        else:
            on.append(list(b))
    # steering: split where one polynomial can't follow (at a pause)
    al = np.unwrap(np.radians([d["alpha"] for d in days])); al = np.degrees(al)
    be = np.array([d["beta"] for d in days])
    w = np.maximum(frac, 0.05)

    def deg_for(m):
        return 2 if m >= 10 else 1 if m >= 4 else 0

    def fit(idx):
        dg = deg_for(len(idx))
        x = t[idx] - t[idx[0]]
        ca = np.polyfit(x, al[idx], dg, w=w[idx])[::-1] if len(idx) > dg else np.array([al[idx].mean()])
        cb = np.polyfit(x, be[idx], dg, w=w[idx])[::-1] if len(idx) > dg else np.array([be[idx].mean()])
        res = np.abs(al[idx] - [poly_val(ca, q) for q in x]) * (frac[idx] > 0.5)
        res = np.maximum(res, np.abs(be[idx] - [poly_val(cb, q) for q in x]) * (frac[idx] > 0.5))
        return ca, cb, res

    def split(idx):
        ca, cb, res = fit(idx)
        if len(idx) < 4 or res.max() <= split_deg:
            return [(idx, ca, cb)]
        # the day boundary that best separates the steering (a pause wins a near tie: the attitude
        # is usually changed while the engines are off)
        best, cut = None, None
        for k in range(2, len(idx) - 1):
            ra, rb = fit(idx[:k])[2], fit(idx[k:])[2]
            score = float((ra ** 2).sum() + (rb ** 2).sum()) * (0.8 if not full[idx[k - 1]] or not full[idx[k]] else 1.0)
            if best is None or score < best:
                best, cut = score, k
        if cut is None:
            return [(idx, ca, cb)]
        return split(idx[:cut]) + split(idx[cut:])

    arcs = []
    for idx, ca, cb in split(np.arange(n)):
        a, b = days[idx[0]]["jd"], days[idx[-1]]["jd"] + 1.0
        ivs = [[max(p, a), min(q, b)] for p, q in on if q > a and p < b]
        ivs = [iv for iv in ivs if iv[1] - iv[0] > EDGE_MIN]
        if not ivs:
            continue
        tref = t[idx[0]]
        # magnitude around this arc: the span's drift, re-centred on its tRef
        m0 = poly_val(c, tref - t[0])
        mag = [m0] + ([c[1]] if len(c) > 1 and len(idx) >= 5 else [])
        arcs.append({"tRef": float(tref), "on": ivs, "mag": mag, "alpha": [float(q) for q in ca], "beta": [float(q) for q in cb]})
    return arcs


# ------------------------------------------------------------------ fitting
class Fitter:
    def __init__(self, eng, model, jd, pos, vel, hpos, hvel, beta_of, isp, isp_kick):
        self.eng, self.model, self.jd, self.pos, self.vel, self.hpos = eng, model, jd, pos, vel, hpos
        self.beta_of, self.isp, self.isp_kick, self.hvel = beta_of, isp, isp_kick, hvel

    def run(self, i0, i1, models, mass):
        """Positions and velocities [nt, nmodels, 3] at samples i0+1..i1 from the state at i0."""
        arg = {"scene": self.model.scene(self.jd[i0]), "pos": list(map(float, self.pos[i0])), "vel": list(map(float, self.vel[i0])),
               "beta": self.beta_of(mass), "mass": float(mass), "isp": self.isp,
               "times": [j - af.J2000_JD for j in self.jd[i0 + 1:i1 + 1]], "tol": 1e-12,
               "r": ([[j - af.J2000_JD, R_OF(j)] for j in self.jd[max(i0 - 1, 0):min(i1 + 2, len(self.jd))]] if POWER else None),
               "parts": [m.engine(self.isp_kick) for m in models]}
        self.eng.calls += 1
        out = self.eng.page.evaluate(RUN_JS, arg)
        return np.array(out["P"]), np.array(out["V"])

    def residual(self, i0, i1, P, V):
        dp = (P - self.pos[i0 + 1:i1 + 1][:, None, :]) * AU_KM              # km
        dv = (V - self.vel[i0 + 1:i1 + 1][:, None, :]) * KMS * 1e6          # mm/s
        return np.concatenate([dp, dv], axis=2)                              # [nt, nm, 6]

    def fit(self, i0, i1, m, mass, iters=None):
        iters = iters or self.iters
        m.window = (float(self.jd[i0]), float(self.jd[i1]))
        m.tidy()
        v, steps = m.vector()
        lam = 1e-2
        P, V = self.run(i0, i1, [m], mass)
        r = self.residual(i0, i1, P, V)[:, 0, :].ravel()
        cost = float(r @ r)
        for it in range(iters):
            trial = [m.with_vector(v + steps * np.eye(len(v))[k]) for k in range(len(v))]
            P, V = self.run(i0, i1, [m] + trial, mass)
            R = self.residual(i0, i1, P, V)
            r0 = R[:, 0, :].ravel()
            J = np.stack([(R[:, 1 + k, :].ravel() - r0) for k in range(len(v))], axis=1)   # per unit step
            H = J.T @ J; g = J.T @ r0
            improved = False
            for _ in range(16):
                try:
                    d = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), g)
                except np.linalg.LinAlgError:
                    lam *= 10; continue
                vt = v + steps * d
                mt = m.with_vector(vt)
                Pt, Vt = self.run(i0, i1, [mt], mass)
                rt = self.residual(i0, i1, Pt, Vt)[:, 0, :].ravel()
                ct = float(rt @ rt)
                if ct < cost:
                    v, m, cost, lam = mt.vector()[0], mt, ct, max(lam / 5, 1e-9)
                    improved = True
                    break
                lam *= 10
            if self.verbose:
                print(f"    iter {it}: cost {cost:.4g}, lambda {lam:.1e}, {len(v)} parameters", file=sys.stderr)
            if not improved or np.max(np.abs(d)) < 1e-3:
                break
        return m, cost

    def check(self, i0, i1, m, mass):
        P, V = self.run(i0, i1, [m], mass)
        d = (P[:, 0, :] - self.pos[i0 + 1:i1 + 1]) * AU_KM
        miss = np.linalg.norm(d, axis=1)
        ratio = af.of_bound(d, self.hvel[i0 + 1:i1 + 1])
        k = int(np.argmax(ratio))
        # where the error starts to grow: the first day past half the worst ratio
        k_start = int(np.argmax(ratio > 0.5 * ratio.max()))
        dvmiss = float(np.linalg.norm(V[-1, 0, :] - self.vel[i1]) * KMS * 1e6)
        return {"maxKm": round(float(miss.max()), 1), "maxOfBound": round(float(ratio.max()), 3),
                "worst": tf.day(self.jd[i0 + 1 + k]), "worstJd": float(self.jd[i0 + 1 + k]),
                "growsFromJd": float(self.jd[i0 + 1 + k_start]), "endVelMissMmS": round(dvmiss, 1)}


def in_order(m):
    """The model with each arc's intervals, and the arcs, in time order: a fit can move an interval past its neighbours."""
    out = Model(sorted([dict(a, on=sorted(a["on"])) for a in m.arcs], key=lambda a: a["on"][0][0]), m.kicks)
    out.window = m.window
    return out


def split_worst(m, t):
    """Split the arc whose on-time holds (or is nearest) t at the middle of its on-time: a new
    steering knot, both halves starting from the old law."""
    def dist(a):
        return min(0 if p <= t <= q else min(abs(t - p), abs(t - q)) for p, q in a["on"])
    if not m.arcs:
        return None
    a = min(m.arcs, key=dist)
    on = sum(q - p for p, q in a["on"])
    if on < 2.0:
        return None
    half, acc, cut = on / 2, 0.0, None
    for p, q in a["on"]:
        if acc + (q - p) >= half:
            cut = p + (half - acc); break
        acc += q - p
    cut = round(cut * 2) / 2 + 0.0     # on a half-day
    left = [[p, min(q, cut)] for p, q in a["on"] if p < cut]
    right = [[max(p, cut), q] for p, q in a["on"] if q > cut]
    if not left or not right:
        return None
    def shifted(c, d):                   # the same polynomial about a new origin d days later
        out = np.zeros(len(c))
        for k, ck in enumerate(c):
            for j in range(k + 1):
                out[j] += ck * math.comb(k, j) * d ** (k - j)
        return list(out)
    d = cut - a["tRef"]
    A = dict(a, on=left)
    B = {"tRef": cut, "on": right, "mag": shifted(a["mag"], d), "alpha": shifted(a["alpha"], d), "beta": shifted(a["beta"], d)}
    arcs = [x for x in m.arcs if x is not a] + [A, B]
    arcs.sort(key=lambda x: x["on"][0][0])
    out = Model(arcs, m.kicks)
    out.window = m.window
    return out


def poly_integral(c, a, b):
    return sum(q * (b ** (k + 1) - a ** (k + 1)) / (k + 1) for k, q in enumerate(c))


def mass_events(m):
    """The model's burns in time order: ('arc', t0, t1, newton-days) and ('kick', t, |dv| m/s, kind)."""
    ev = []
    for a in m.arcs:
        for t0, t1 in a["on"]:
            if POWER:     # throttle x cap(r(t)), Simpson at most 0.05 d
                n = max(8, 2 * math.ceil((t1 - t0) / 0.1)); ts = np.linspace(t0, t1, n + 1)
                f = np.array([abs(poly_val(a["mag"], t - a["tRef"])) * power_cap(R_OF(t)) for t in ts])
                w = np.ones(n + 1); w[1:-1:2] = 4; w[2:-1:2] = 2
                ev.append(("arc", t0, t1, float((w * f).sum() * (t1 - t0) / n / 3) / 1000))
            else:
                ev.append(("arc", t0, t1, poly_integral(a["mag"], t0 - a["tRef"], t1 - a["tRef"]) / 1000))
    for q in m.kicks:
        ev.append(("kick", q["t"], q["t"], float(np.linalg.norm(q["dv"])), q.get("kind")))
    return sorted(ev, key=lambda e: e[1])


def advance_mass(m, mass, isp, isp_chem):
    """Mass after a model's burns: xenon |F| dt / (isp g0) per arc (exact for the polynomial),
    the rocket equation for a chemical kick at isp_chem; short kicks take none."""
    points, used = [], {"xenon": 0.0, "chemical": 0.0}
    for e in mass_events(m):
        if e[0] == "arc":
            dm = e[3] * DAY / (isp * G0)
            points.append((e[1], mass)); mass -= dm; used["xenon"] += dm
            points.append((e[2], mass))
        elif e[4] == "chemical" and isp_chem:
            dm = mass * (1 - math.exp(-e[3] / (isp_chem * G0)))
            points.append((e[1], mass)); mass -= dm; used["chemical"] += dm
            points.append((e[1], mass))
        elif e[4] == "short" and SHORT_ISP:     # a short engine burn (the craft has no chemical engine)
            dm = mass * (1 - math.exp(-e[3] / (SHORT_ISP * G0)))
            points.append((e[1], mass)); mass -= dm; used["xenon"] += dm
            points.append((e[1], mass))
    return mass, points, used


def burned(m, isp, isp_kick):
    """Propellant used by a model (kg per kg of start mass is not linear; this is |F| dt / ve in kg)."""
    kg = 0.0
    for a in m.arcs:
        for t0, t1 in a["on"]:
            xs = np.linspace(t0, t1, 33)
            Fv = np.array([poly_val(a["mag"], x - a["tRef"]) for x in xs]) / 1000
            kg += np.trapezoid(Fv, xs) * DAY / (isp * G0)
    return kg


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight")
    ap.add_argument("--detector", required=True, help="tools/thrust_fit.py JSON (the per-day pushes and kinds)")
    ap.add_argument("--start", default=None, help="Horizons request start (default: the detector's)")
    ap.add_argument("--stop", default=None, help="Horizons request stop (default: the detector's)")
    ap.add_argument("--kick-max-days", type=int, default=2, help="spans this short are also tried as kicks")
    ap.add_argument("--isp-chem", type=float, help="chemical Isp, s: chemical kicks take mass by the rocket equation (default: none)")
    ap.add_argument("--chemical", default="", help="comma list of days (YYYY-MM-DD) whose kicks a source names as chemical burns")
    ap.add_argument("--isp-chem-range", help="LO,HI chemical Isp for the reported spread")
    ap.add_argument("--isp-chem-source", help="where the chemical Isp comes from (written with the mass points)")
    ap.add_argument("--short-kick-isp", type=float, help="short kicks take mass at this Isp, s (a craft whose only thrusters "
                    "that can give them are its electric ones; default: none)")
    ap.add_argument("--throttle-const", action="store_true", help="with --power: one throttle per arc (no drift term)")
    ap.add_argument("--power", metavar="FMAX,F1,N", help="power-limited engine: thrust = throttle x min(FMAX, F1 r^-N) mN, r in AU "
                    "(arcs fit a throttle); from the craft's arcs' levels against distance")
    ap.add_argument("--refine", type=int, default=4, help="steering knots added at most per span while it misses")
    ap.add_argument("--refine-above", type=float, default=0.5, help="refine a span whose worst miss is over this fraction of the bound")
    ap.add_argument("--iters", type=int, default=30, help="Levenberg-Marquardt iterations at most")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--only", help="comma list of span start dates to fit (for trials)")
    ap.add_argument("--json")
    ap.add_argument("--physical", metavar="FILE", help="write physical.thrust (arcs, kicks) and mass points here")
    args = ap.parse_args()
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    commit = tf.git_head()
    det = json.load(open(args.detector))
    cmd = det["command"].split()
    start = args.start or cmd[cmd.index("--start") + 1]
    stop = args.stop or cmd[cmd.index("--stop") + 1]
    M = det["model"]
    chem_days = {d for d in args.chemical.split(",") if d}
    if "--mass-source" in cmd and not M.get("massSource"):
        M["massSource"] = cmd[cmd.index("--mass-source") + 1]
    isp = M["isp"]
    cr, area = (M["srp"]["cr"], M["srp"]["areaM2"]) if M.get("srp") else (None, None)

    def beta_of(m):
        return af.srp_beta(cr, area, m) if cr else 0.0

    target = af.IDS[args.flight]["id"]
    jd, hpos, hvel = tf.record(args.flight, start, stop, M.get("plan"))[:3] if M.get("checked") else af.vectors(target, start, stop, centre="500@10")
    model = af.Model(*(M["planets"].split(",") if M.get("planets") else (af.jd_iso(jd[0])[:10], af.jd_iso(jd[-1] + 1)[:10])))
    sun = np.array([model.states["Sun"][round(j, 6)][0] for j in jd]); sunv = np.array([model.states["Sun"][round(j, 6)][1] for j in jd])
    pos, vel = hpos + sun, hvel + sunv
    global POWER, R_OF, SHORT_ISP
    SHORT_ISP = args.short_kick_isp
    rr = np.linalg.norm(hpos, axis=1)
    R_OF = lambda j: float(np.interp(j, jd, rr))  # noqa: E731
    if args.power:
        fmax, f1, n = (float(x) for x in args.power.split(","))
        POWER = {"fmax": fmax, "f1": f1, "n": n}
    idx = {tf.day(j): k for k, j in enumerate(jd)}
    if M.get("smallBodies"):          # as the detector had them
        first, last = idx[det["days"][0]["day"]], idx[det["days"][-1]["day"]]
        model.add_small(args.flight, M["smallBodies"], jd[max(first - 2, 0):last + 4])

    # the detector's days -> spans of pushes (ion, small, impulse) with F (mN) and angles
    rows = []
    for r in det["days"]:
        k = idx[r["day"]]
        dv = np.array(r["dvRtnMs"]); n = float(np.linalg.norm(dv))
        rows.append({"k": k, "jd": jd[k], "kind": r["kind"], "mass": r["massKg"], "dvn": n, "dv": dv,
                     "F": n / DAY * r["massKg"] * 1000, "alpha": math.degrees(math.atan2(dv[0], dv[1])) if n else 0.0,
                     "beta": math.degrees(math.asin(dv[2] / n)) if n else 0.0})
    pushes = [r for r in rows if r["kind"] in ("ion", "small", "impulse")]
    spans, cur = [], []
    parts = [r["k"] for r in rows if r["kind"] == "jump"]       # the record's velocity jumps there, with no engine running around it
    for r in pushes:
        if cur and (any(cur[-1]["k"] < k < r["k"] for k in parts) or r["jd"] - cur[-1]["jd"] > r["k"] - cur[-1]["k"] + 0.5 or r["k"] - cur[-1]["k"] > 2 or r["kind"] == "impulse" or cur[-1]["kind"] == "impulse"
                    or (r["kind"] == "small") != (cur[-1]["kind"] == "small")):
            spans.append(cur); cur = []
        cur.append(r)
    if cur:
        spans.append(cur)
    if args.only:
        keep = set(args.only.split(","))
        spans = [s for s in spans if tf.day(s[0]["jd"]) in keep]
    log(f"{args.flight}: {len(spans)} spans of pushes from {args.detector}")

    results, all_arcs, all_kicks = [], [], []
    with af.Engine() as eng:
        F = Fitter(eng, model, jd, pos, vel, hpos, hvel, beta_of, isp, args.isp_chem)
        F.iters, F.verbose = args.iters, args.verbose
        run_mass = M["mass0"]
        mass_points = [(af.parse_utc_to_tdb_jd(M["massAt"].replace("T", " ")), run_mass)]
        all_models = []
        for sp in spans:
            k0, k1 = sp[0]["k"], sp[-1]["k"]
            i0, i1 = k0, k1 + 1                                     # samples bracketing the span
            # fill the span's days (quiet days inside too) for the first guess
            days = [r for r in rows if k0 <= r["k"] <= k1]
            mass = run_mass                                  # the model's own mass at the span's start
            label = f"{tf.day(jd[k0])} .. {tf.day(jd[k1 + 1])}"
            cands = []
            if all(r["kind"] != "impulse" for r in sp):
                arc_days = [dict(r, F=(r["F"] if r["kind"] in ("ion", "small") else 0.0)) for r in days]
                arcs = first_guess(arc_days, jd)
                if POWER:          # the level in mN becomes a throttle of the power cap at tRef
                    for a in arcs:
                        cap = power_cap(R_OF(a["tRef"]))
                        a["mag"] = [min(c / cap, 1.0) if k == 0 else c / cap for k, c in enumerate(a["mag"])]
                        if args.throttle_const:   # the hypothesis: distance explains the drift, the throttle holds
                            a["mag"] = a["mag"][:1]
                if arcs:
                    m, cost = F.fit(i0, i1, Model(arcs, []), mass)
                    for _ in range(args.refine):        # add a steering knot where the fit still misses
                        chk = F.check(i0, i1, m, mass)
                        if chk["maxOfBound"] <= args.refine_above:
                            break
                        m2 = split_worst(m, chk["worstJd"])
                        if m2 is None:
                            break
                        m2, c2 = F.fit(i0, i1, m2, mass)
                        if c2 >= cost:
                            break
                        m, cost = m2, c2
                    cands.append(("arc", m, cost))
            if len(days) <= args.kick_max_days or any(r["kind"] == "impulse" for r in sp):
                # an impulse day (over what the engines give) is a chemical burn; a short push fitted
                # better as a kick stays "short" (its engine is not known)
                kicks = [{"t": r["jd"] + 0.5, "dv": list(r["dv"]),
                          "kind": "chemical" if r["kind"] == "impulse" or tf.day(r["jd"]) in chem_days else "short"} for r in sp]
                m, cost = F.fit(i0, i1, Model([], kicks), mass)
                cands.append(("kick", m, cost))
            if not cands:
                continue
            # the better fit; kicks on a near tie (fewer numbers)
            cands.sort(key=lambda c: c[2] * (0.9 if c[0] == "kick" else 1.0))
            kind, m, cost = cands[0]
            m = in_order(m)
            chk = F.check(i0, i1, m, mass)
            nums = m.numbers()
            run_mass, pts, used = advance_mass(m, mass, isp, args.isp_chem)
            mass_points += pts
            all_models.append(m)
            row = {"from": tf.day(jd[k0]), "to": tf.day(jd[k1 + 1]), "model": kind, "numbers": nums,
                   "perDayNumbers": 3 * len([r for r in days if r["dvn"] > 0]), "check": chk,
                   "alternatives": {c[0]: round(c[2], 1) for c in cands},
                   "massKg": [round(mass, 2), round(run_mass, 2)], "xenonKg": round(used["xenon"], 2), "chemicalKg": round(used["chemical"], 2)}
            if kind == "arc":
                row["arcs"] = [{"tRef": af.jd_iso(a["tRef"]), "on": [[af.jd_iso(p), af.jd_iso(q)] for p, q in a["on"]],
                                "onDays": round(sum(q - p for p, q in a["on"]), 3),
                                **({"throttle": [round(c, 6) for c in a["mag"]], "rAu": round(R_OF(a["tRef"]), 4),
                                    "thrustMnAtTRef": round(a["mag"][0] * power_cap(R_OF(a["tRef"])), 2)} if POWER
                                   else {"thrustMn": [round(c, 4) for c in a["mag"]]}),
                                "alphaDeg": [round(c, 5) for c in a["alpha"]],
                                "betaDeg": [round(c, 5) for c in a["beta"]]} for a in m.arcs]
                row["dvMs"] = round(sum(r["dvn"] for r in days), 1)
                all_arcs += m.arcs
            else:
                row["kicks"] = [{"t": af.jd_iso(q["t"]), "kind": q["kind"], "dvMs": [round(x, 4) for x in q["dv"]],
                                 "size": round(float(np.linalg.norm(q["dv"])), 3)} for q in m.kicks]
                all_kicks += m.kicks
            results.append(row)
            desc = (", ".join(f"{len(a['on'])} on, " + (f"throttle {a['mag'][0]:.3f} ({a['mag'][0] * power_cap(R_OF(a['tRef'])):.0f} mN at {R_OF(a['tRef']):.2f} AU)"
                                                          if POWER else f"{a['mag'][0]:.0f} mN") for a in m.arcs) if kind == "arc"
                    else ", ".join(f"{af.jd_iso(q['t'])} {np.linalg.norm(q['dv']):.2f} m/s" for q in m.kicks))
            log(f"  {label}: {kind} ({nums} numbers vs {row['perDayNumbers']} per-day): max {chk['maxKm']:,.0f} km "
                f"({chk['maxOfBound']:.2f} of bound); {desc}")

    def totals(isp_x, isp_c):
        mass, out = M["mass0"], {"xenon": 0.0, "chemical": 0.0, "shortKickMs": 0.0}
        for mm in all_models:
            mass, _, u = advance_mass(mm, mass, isp_x, isp_c)
            out["xenon"] += u["xenon"]; out["chemical"] += u["chemical"]
            out["shortKickMs"] += sum(float(np.linalg.norm(q["dv"])) for q in mm.kicks if q.get("kind") != "chemical")
        return mass, out
    lo_x, hi_x = (float(x) for x in (M.get("ispRange") or f"{isp},{isp}").split(","))
    lo_c, hi_c = (float(x) for x in (args.isp_chem_range or f"{args.isp_chem or 0},{args.isp_chem or 0}").split(","))
    end, tot = totals(isp, args.isp_chem)
    mass_summary = {"startKg": M["mass0"], "startAt": M["massAt"], "endKg": round(end, 1),
                    "xenonKg": round(tot["xenon"], 1), "chemicalKg": round(tot["chemical"], 1),
                    "xenonRangeKg": [round(totals(hi_x, args.isp_chem)[1]["xenon"], 1), round(totals(lo_x, args.isp_chem)[1]["xenon"], 1)],
                    "chemicalRangeKg": [round(totals(isp, hi_c or None)[1]["chemical"], 1), round(totals(isp, lo_c or None)[1]["chemical"], 1)],
                    "shortKicksMs": round(tot["shortKickMs"], 2),
                    "shortKicksKgIfChemical": round(end * (math.exp(tot["shortKickMs"] / ((args.isp_chem or 300) * G0)) - 1), 1),
                    "shortKicksKgIfIon": round(end * (math.exp(tot["shortKickMs"] / (isp * G0)) - 1), 2),
                    "isp": isp, "ispRange": [lo_x, hi_x], "ispChem": args.isp_chem, "ispChemRange": [lo_c, hi_c],
                    "ispChemSource": args.isp_chem_source}
    log(f"mass: {M['mass0']:.0f} kg at {M['massAt']} -> {end:.1f} kg; xenon {tot['xenon']:.1f} kg (Isp {lo_x:.0f}-{hi_x:.0f} s: "
        f"{mass_summary['xenonRangeKg'][0]}-{mass_summary['xenonRangeKg'][1]}), chemical {tot['chemical']:.1f} kg "
        f"(Isp {lo_c:.0f}-{hi_c:.0f} s: {mass_summary['chemicalRangeKg'][0]}-{mass_summary['chemicalRangeKg'][1]}); "
        + (f"short kicks {tot['shortKickMs']:.1f} m/s at {SHORT_ISP:.0f} s, in the xenon" if SHORT_ISP else
         f"short kicks {tot['shortKickMs']:.1f} m/s take none ({mass_summary['shortKicksKgIfIon']} kg if ion, {mass_summary['shortKicksKgIfChemical']} kg if chemical)"))
    tot_n = sum(r["numbers"] for r in results); tot_d = sum(r["perDayNumbers"] for r in results)
    worst = max((r["check"]["maxOfBound"] for r in results), default=0)
    over = [r for r in results if r["check"]["maxOfBound"] > 1]
    log(f"{len(results)} spans: {sum(1 for r in results if r['model'] == 'arc')} arcs, {sum(1 for r in results if r['model'] == 'kick')} kick spans; "
        f"{tot_n} numbers (per-day table: {tot_d}); worst {worst:.2f} of bound; over the bound: {len(over)}")
    doc = {"flight": args.flight, "tool": "tools/thrust_model.py", "commit": commit,
           "engine": open(os.path.join(ROOT, "engine", "VERSION")).read().strip(),
           "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "command": "tools/.venv/bin/python tools/thrust_model.py " + " ".join(sys.argv[1:]),
           "detector": {"file": args.detector, "commit": det.get("commit")},
           "model": {"isp": isp, "ispChem": args.isp_chem, "power": POWER, "srp": M.get("srp"), "bound": af.BOUND_JSON,
                     "weights": "positions 1 km, velocities 1 mm/s"},
           "summary": {"spans": len(results), "numbers": tot_n, "perDayNumbers": tot_d, "worstOfBound": worst, "overBound": len(over)},
           "mass": mass_summary,
           "spans": results}
    if args.json:
        json.dump(doc, open(args.json, "w"), indent=1)
        log(f"wrote {args.json}")
    if args.physical:
        arcs = [{"tRef": tf.utc_iso(a["tRef"]), "on": [[tf.utc_iso(p), tf.utc_iso(q)] for p, q in a["on"]],
                 **({"throttle": [round(c, 7) for c in a["mag"]]} if POWER else {"thrustMn": [round(c, 4) for c in a["mag"]]}),
                 "alphaDeg": [round(c, 6) for c in a["alpha"]],
                 "betaDeg": [round(c, 6) for c in a["beta"]]} for a in sorted(all_arcs, key=lambda a: a["on"][0][0])]
        kicks = [{"t": tf.utc_iso(q["t"]), "dvMs": [round(x, 4) for x in q["dv"]], "kind": q["kind"]}
                 for q in sorted(all_kicks, key=lambda q: q["t"])]
        how = (f"from {M['mass0']:.0f} kg at {M['massAt']}: xenon |F| dt / (Isp g0) per arc at {isp:.0f} s"
               + (f", chemical kicks by the rocket equation at {args.isp_chem:.0f} s ({args.isp_chem_source})" if args.isp_chem else "")
               + (f"; short kicks at {SHORT_ISP:.0f} s (electric)" if SHORT_ISP else "; short kicks (engine unknown) take none"))
        pts = [mass_points[0]] + [p for k, p in enumerate(mass_points[1:], 1) if abs(p[1] - mass_points[k - 1][1]) > 0.005 or k == len(mass_points) - 1]
        mass_doc = [{"t": tf.utc_iso(pts[0][0]), "kg": round(pts[0][1], 2), "kind": "known", "source": M.get("massSource") or "launch mass (thrust_fit.py --mass-source)"}]
        mass_doc += [{"t": tf.utc_iso(t), "kg": round(kg, 2), "kind": "calculated", "how": how} for t, kg in pts[1:]]
        json.dump({"mass": mass_doc, "massSummary": mass_summary,
                   "thrust": {"frame": "rtn", **({"power": {"fmaxMn": POWER["fmax"], "f1Mn": POWER["f1"], "n": POWER["n"]}} if POWER else {}),
                              "arcs": arcs, "kicks": kicks, "isp": isp, "ispChem": args.isp_chem,
                              "source": "derived", "tool": "tools/thrust_model.py", "commit": commit, "command": doc["command"],
                              "how": "engine arcs (on-intervals, thrust level and drift, steering polynomials) and kicks fitted to "
                                     "Horizons positions and velocities per span; thrust_fit.py's per-day pushes as the first guess"}},
                  open(args.physical, "w"), indent=1)
        log(f"wrote {args.physical}: {len(arcs)} arcs, {len(kicks)} kicks, {len(mass_doc)} mass points")
    return 0


if __name__ == "__main__":
    sys.exit(main())
