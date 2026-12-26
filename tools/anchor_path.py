#!/usr/bin/env python3
"""A calculated path for a craft with no trajectory data (user, 2026-12-25): anchors first, then the stretches between.

Where a craft met a body we know where it was: the body's real position on that date plus the published distance. Those
are the anchors. The engine flies the craft between them, from both ends, and the unknowns are solved so that the two
halves of every stretch meet in the middle:

- launch and flybys: the speed and direction relative to the body, and the side of the body it passed on (never
  published for most old flybys: the side is the one whose bend leads to the next anchor on its date). The distance
  and the time may move within their published margins.
- ion thrust: a push for each stretch of `days` inside the published on and off dates, the least that does the job,
  within the engine's published maximum. Mass goes down with it at the published specific impulse.
- corrections: a push at a published date, about the published size.

Everything is calculated, and marked so: never a Horizons fix. Published facts that aren't anchors are checks: the
report lists how far the path misses each. Where several paths meet the same anchors (a one-year loop can go ahead of
Earth or behind it), the checks choose, then the least thrust; every other path that fits is listed.

The input file (times UTC, distances from the body's center):

    {"physical": {"mass": [{"t", "kg", "kind": "known"}], "srp": {"cr", "areaM2"}},
     "anchors": [{"id": "a1", "kind": "launch", "t", "body": "Earth", "distanceKm": 6563},
                 {"id": "a2", "kind": "flyby", "t", "body": "Earth", "distanceKm": 10096, "marginKm": 10, "marginS": 60,
                  "source": "...", "side": "best guess"},
                 {"id": "a3", "kind": "stay", "t", "body": "itokawa"},             moving with the body
                 {"id": "a4", "kind": "state", "t", "pos": [AU], "vel": [AU/day]}],   where real data begins
     "engine": {"isp": 3000, "on": [{"from", "to", "maxMn": 22, "days": 20}]},
     "burns": [{"t", "sizeMs": 18}],
     "checks": [{"t", "from": "Earth", "km": 7200000, "source": "..."}, {"t", "from": "Sun", "km": ...}]}

    tools/.venv/bin/python tools/anchor_path.py staging/pipeline/hayabusa/path/anchors.json --out staging/pipeline/hayabusa/path/anchor_path.json
    ... --against hayabusa2       compare with a checked record that the solver never sees (how good is the method?)
"""
import argparse
import concurrent.futures as cf
import contextlib
import datetime as dt
import itertools
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coast_kicks as ck  # noqa: E402

AU_KM, DAY, G0 = 149597870.7, 86400.0, 9.80665
GM_SUN = 132712440041.94
KMS = AU_KM / DAY                          # AU/day -> km/s
MEET_KM, MEET_MS = 100.0, 0.02             # how well two halves must meet: one unit of residual
ISO = "%Y-%m-%dT%H:%M:%SZ"

SETUP_JS = r"""
async (a) => {
  const E = await import('/engine/index.js'), C = await import('/engine/coastlegs.js'), PF = await import('/engine/planetfixes.js');
  if (a.small) E.setSmallBodyFixes(a.small);
  const tt = (iso) => { const t = E.daysSinceJ2000(E.parseFlightDate(iso)); return t + PF.ttMinusUtcSeconds(t) / 86400; };
  const lo = tt(a.from), hi = tt(a.to);
  window.__t = C.planetTable(lo - 2, hi + 2, C.PLANET_TABLE_DAYS, true, []);
  // the pull reads `close` at every evaluation: count there, so a shot that never gets away from a planet is given up
  Object.defineProperty(window.__t, 'close', { get() { if (++window.__n > window.__most) throw new Error('given up'); return true; } });
  window.__n = 0; window.__most = Infinity;
  const names = C.COAST_BODIES.map((b) => b[0]);
  const at = (body, t) => {
    if (body === 'Sun') return [0, 0, 0];
    const k = names.indexOf(body);
    if (k >= 0) {      // the planet's own center, not its system's (Earth and the Moon are apart in the table)
      const p = Array.from(C.tableBodies(window.__t, t).slice(3 * k, 3 * k + 3));
      if (body === 'Earth' || body === 'Moon') return p;
      const o = PF.planetCentreOffset(body, t - PF.ttMinusUtcSeconds(t) / 86400).pos;
      return p.map((q, j) => q + o[j]);
    }
    if (!E.SMALL_BODIES[body]) throw new Error('no body ' + body);
    return E.missionSmallBodyState(body, t - PF.ttMinusUtcSeconds(t) / 86400).pos;
  };
  window.__at = at;
  const h = 0.02;
  return { times: a.times.map(tt), bodies: a.bodies.map(([b, iso]) => {
    const t = tt(iso), k = names.indexOf(b);
    return { p: [at(b, t - h), at(b, t), at(b, t + h)], gm: k >= 0 ? C.COAST_BODIES[k][1] : 0 };
  }) };
}
"""
SHOOT_JS = r"""
async (a) => {
  const C = await import('/engine/coastlegs.js');
  return a.shots.map((s) => {
    const F = C.coastForces({ physical: a.phys }, { type: 'lambert', model: 'nbody', forces: { thrust: false } });
    if (s.spans.length || s.kicks.length) F.thrust = { frame: 'rtn', spans: s.spans, kicks: s.kicks, massKg: C.massSchedule({ physical: a.phys }) };
    const out = [];
    window.__n = 0; window.__most = a.most;
    try {
    let q = { t: s.t, pos: s.pos, vel: s.vel };
    for (const t of s.to) {
      if (t !== q.t) {
        const r = C.integrateCoast({ ...F, t0: q.t, pos: q.pos, vel: q.vel, t1: t, table: window.__t }), k = t > q.t ? r.ts.length - 1 : (r.ts[0] === t ? 0 : r.ts.length - 1);
        q = { t, pos: r.P[k], vel: r.V[k] };
      }
      out.push([...q.pos, ...q.vel]);
    }
    } catch (e) { if (e.message !== 'given up') throw e; return null; } finally { window.__most = Infinity; }
    return out;
  });
}
"""
LEGS_JS = r"""
async (a) => {
  const E = await import('/engine/index.js');
  E.setSmallBodyFixes(a.small);
  return a.legs.map((l) => E.solveCoast(l, E.coastForces({ physical: a.phys, legs: a.legs }, l)).missKm.map(Math.abs));
}
"""
_ENG = None


def _start(setup):
    global _ENG
    import atexit
    _ENG = ck.Engine()
    _ENG.__enter__()
    atexit.register(_ENG.__exit__)
    _ENG.page.evaluate(SETUP_JS, setup)


def _shoot(arg):
    return _ENG.page.evaluate(SHOOT_JS, arg)


def utc(s):
    return dt.datetime.strptime(s[:19].replace(" ", "T") + "Z" if len(s) >= 19 else s[:16].replace("T", " "),
                                ISO if len(s) >= 19 else "%Y-%m-%d %H:%M")


def unit(v):
    return v / np.linalg.norm(v)


# ------------------------------------------------------------------ the anchors
class Anchor:
    def __init__(self, a, t, body):
        self.a, self.t, self.kind = a, t, a["kind"]
        self.n = {"launch": 4, "flyby": 6, "stay": 0, "state": 0}[self.kind]
        if body:
            p = np.array(body["p"])
            self.p, self.v, self.acc = p[1], (p[2] - p[0]) / 0.04, (p[2] - 2 * p[1] + p[0]) / 0.02 ** 2
            self.mu = body["gm"] * AU_KM ** 3 / DAY ** 2          # km^3/s^2
        self.shift = None                                         # the time's shift once settled on a whole second, days
        self.k = None                                             # fixed direction the side angle is measured from

    def frame(self, s):
        u1 = unit(self.k - (self.k @ s) * s)
        return u1, np.cross(s, u1)

    def start(self, vin, vout):
        """First guess from the speeds in and out (km/s, relative to the body)."""
        s = unit(vout)
        self.k = np.eye(3)[int(np.argmin(np.abs(s)))]
        u1, u2 = self.frame(s)
        side = 0.0
        if vin is not None and np.linalg.norm(unit(vin) - s) > 1e-9:
            w = unit(vin) - s
            side = math.atan2(w @ u2, w @ u1)
        return [*vout, side] + ([0.0, 0.0] if self.kind == "flyby" else [])

    def state(self, x):
        """(TT day, position AU, velocity AU/day) from the unknowns."""
        if self.kind == "state":
            return self.t, np.array(self.a["pos"], float), np.array(self.a["vel"], float)
        if self.kind == "stay":
            return self.t, self.p, self.v
        d = self.shift if self.shift is not None else 0.0 if self.kind == "launch" else x[5] * self.a.get("marginS", 60) / DAY
        rp = self.a["distanceKm"] + (0.0 if self.kind == "launch" else x[4] * self.a.get("marginKm", 0.01 * self.a["distanceKm"]))
        rp = max(rp, 1.0)
        vinf = np.array(x[:3])
        n = np.linalg.norm(vinf)
        s = vinf / n
        u1, u2 = self.frame(s)
        w = math.cos(x[3]) * u1 + math.sin(x[3]) * u2
        c = -1 / (1 + rp * n * n / self.mu) if self.mu > 0 else 0.0      # cosine of the asymptote's angle from closest approach
        q = math.sqrt(1 - c * c)
        r, v = rp * (c * s + q * w), math.sqrt(n * n + 2 * self.mu / rp) * (q * s - c * w)
        return self.t + d, self.p + self.v * d + self.acc * d * d / 2 + r / AU_KM, self.v + self.acc * d + v / KMS


def lambert(r1, r2, days, revs=2):
    """Two-body transfers (AU, AU/day): [(v1, v2)] for 0 to `revs` turns about the Sun, prograde."""
    from hapsira.core.iod import izzo
    out = []
    for m, low in [(0, True)] + [(m, low) for m in range(1, revs + 1) for low in (True, False)]:
        with contextlib.suppress(Exception):
            v1, v2 = izzo(GM_SUN, r1 * AU_KM, r2 * AU_KM, days * DAY, m, True, low, 60, 1e-9)
            if np.all(np.isfinite(v1)) and np.all(np.isfinite(v2)):
                out.append((v1 / KMS, v2 / KMS))
    return out


# ------------------------------------------------------------------ the whole path
class Path:
    def __init__(self, doc, jobs):
        self.doc, self.phys = doc, json.loads(json.dumps(doc.get("physical", {})))
        A = sorted(doc["anchors"], key=lambda a: a["t"])
        on, burns = (doc.get("engine") or {}).get("on", []), doc.get("burns", [])
        times = [a["t"] for a in A] + [q["from"] for q in on] + [q["to"] for q in on] + [b["t"] for b in burns] + [c["t"] for c in doc.get("checks", [])]
        first, last = A[0]["t"], A[-1]["t"]
        with open(os.path.join(ck.ROOT, "data", "bodies", "small_body_fixes.json")) as f:
            small = json.load(f)
        if doc.get("smallBodyFixes"):
            with open(doc["smallBodyFixes"]) as f:
                small = json.load(f)
        self.setup = {"from": first, "to": last, "times": times, "bodies": [[a["body"], a["t"]] for a in A if a.get("body")], "small": small}
        with ck.Engine() as eng:
            got = eng.page.evaluate(SETUP_JS, self.setup)
            self.check_bodies = eng.page.evaluate(SETUP_JS, {**self.setup, "bodies": [[c["from"], c["t"]] for c in doc.get("checks", [])]})["bodies"]
        T = iter(got["times"])
        B = iter(got["bodies"])
        self.anchors = [Anchor(a, next(T), next(B) if a.get("body") else None) for a in A]
        starts, ends = [next(T) for _ in on], [next(T) for _ in on]
        self.kicks = [(next(T), b) for b in burns]
        self.checks = [(next(T), c) for c in doc.get("checks", [])]
        self.segs = []                                            # (from, to, most mN), never across an anchor
        for q, a, b in zip(on, starts, ends):
            cuts = [a] + [x.t for x in self.anchors if a < x.t < b] + [b]
            for lo, hi in zip(cuts, cuts[1:]):
                n = max(1, math.ceil((hi - lo) / q.get("days", 20)))
                self.segs += [(lo + (hi - lo) * k / n, lo + (hi - lo) * (k + 1) / n, q["maxMn"]) for k in range(n)]
        self.at = np.cumsum([0] + [a.n for a in self.anchors])    # where each anchor's unknowns start
        self.seg0 = int(self.at[-1])
        self.kick0 = self.seg0 + 3 * len(self.segs)
        self.size = self.kick0 + 3 * len(self.kicks)
        self.iso0 = (utc(first), self.anchors[0].t)
        self.pool = cf.ProcessPoolExecutor(jobs, initializer=_start, initargs=(self.setup,))
        self.jobs = jobs

    def iso(self, t):
        return (self.iso0[0] + dt.timedelta(days=t - self.iso0[1])).strftime(ISO)

    def push(self, x, lo, hi):
        """The thrust and corrections between two times, as the engine takes them."""
        spans, kicks = [], []
        for i, (a, b, most) in enumerate(self.segs):
            f = np.array(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3]) * most
            m = float(np.linalg.norm(f))
            if b > lo and a < hi and m > 1e-9:
                spans.append({"t0": a, "t1": b, "law": {"tRef": a, "forceN": [m / 1000], "alpha": [math.atan2(f[0], f[1])], "beta": [math.asin(f[2] / m)]}})
        for i, (t, b) in enumerate(self.kicks):
            v = np.array(x[self.kick0 + 3 * i:self.kick0 + 3 * i + 3]) * b["sizeMs"]
            if lo < t < hi and np.any(v):
                kicks.append({"t": t, "dv": (v / 1000 / KMS).tolist()})
        return {"spans": spans, "kicks": kicks}

    def halves(self, x):
        """The two shots of each stretch: [(unknowns that matter, shot)]."""
        out = []
        S = [a.state(x[i:i + a.n]) for a, i in zip(self.anchors, self.at)]
        for n in range(len(self.anchors) - 1):
            ta, tb = self.anchors[n].t, self.anchors[n + 1].t
            mid = (ta + tb) / 2
            for k, lo, hi in ((n, ta, mid), (n + 1, mid, tb)):
                t, p, v = S[k]
                mine = set(range(self.at[k], self.at[k + 1]))
                mine |= {self.seg0 + 3 * i + j for i, (a, b, _) in enumerate(self.segs) if b > lo and a < hi for j in range(3)}
                mine |= {self.kick0 + 3 * i + j for i, (q, _) in enumerate(self.kicks) if lo < q < hi for j in range(3)}
                out.append((mine, {"t": t, "pos": p.tolist(), "vel": v.tolist(), "to": [mid], **self.push(x, min(lo, t), max(hi, t))}))
        return out

    def shoot(self, shots):
        n = max(1, math.ceil(len(shots) / (3 * self.jobs)))
        parts = [shots[i::math.ceil(len(shots) / n)] for i in range(math.ceil(len(shots) / n))]
        got = list(self.pool.map(_shoot, [{"phys": self.phys, "shots": p, "most": 60000 * max(len(q["to"]) for q in p)} for p in parts]))
        out = [None] * len(shots)
        for i, g in enumerate(got):
            out[i::len(parts)] = g
        return out

    def residual(self, x, ends):
        r = []
        for n in range(len(self.anchors) - 1):
            d = np.array(ends[2 * n]) - np.array(ends[2 * n + 1])
            r += [*(d[:3] * AU_KM / MEET_KM), *(d[3:] * KMS * 1000 / MEET_MS)]
        for a, i in zip(self.anchors, self.at):
            r += [*x[i + 4:i + 6]] if a.kind == "flyby" else []    # margins, one unit each
            if a.n and a.a.get("speedKms"):
                r += [(float(np.linalg.norm(x[i:i + 3])) - a.a["speedKms"]) / a.a.get("marginKms", 0.1)]
        for i, (a, b, _) in enumerate(self.segs):                  # least thrust; hard to pass the most
            f = np.array(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3])
            r += [*(f * math.sqrt((b - a) / 20) * 0.3), 100 * max(0.0, float(np.linalg.norm(f)) - 1)]
        for i in range(len(self.kicks)):
            r += [*x[self.kick0 + 3 * i:self.kick0 + 3 * i + 3]]
        return np.array(r)

    def evaluate(self, x, slopes):
        H = self.halves(x)
        jobs, tags = [s for _, s in H], []
        step = self.steps()
        if slopes:
            for j in range(self.size):
                y = np.array(x, float)
                y[j] += step[j]
                for k, (mine, s) in enumerate(self.halves(y)):
                    if j in mine:
                        tags.append((j, k))
                        jobs.append(s)
        got = [g[-1] if g else [np.nan] * 6 for g in self.shoot(jobs)]
        base = got[:len(H)]
        r = self.residual(x, base)
        if not slopes:
            return r, None
        J = np.zeros((len(r), self.size))
        for j in range(self.size):
            y = np.array(x, float)
            y[j] += step[j]
            ends = list(base)
            for (q, k), g in zip(tags, got[len(H):]):
                if q == j:
                    ends[k] = g
            J[:, j] = (self.residual(y, ends) - r) / step[j]
        return r, J

    def steps(self):
        h = np.full(self.size, 1e-3)
        for a, i in zip(self.anchors, self.at):
            h[i:i + min(a.n, 4)] = 1e-6                            # km/s and radians
        return h

    def solve(self, x, iters, log):
        """Least squares with damping (Levenberg-Marquardt)."""
        lam, x = 1e-3, np.array(x, float)
        r, J = self.evaluate(x, True)
        if not np.isfinite(J).all():
            return x, np.full(len(r), 1e6)
        far = np.ones(self.size)                                   # the most one step may move: 1 km/s, half a radian
        for a, i in zip(self.anchors, self.at):
            if a.n:
                far[i + 3] = 0.5
            far[i + 4:i + a.n] = 3.0
        for it in range(iters):
            D = np.maximum(np.linalg.norm(J, axis=0), 1e-6)
            better = False
            for _ in range(6):
                A = np.vstack([J / D, math.sqrt(lam) * np.eye(self.size)])
                dx = np.linalg.lstsq(A, np.concatenate([-r, np.zeros(self.size)]), rcond=None)[0] / D
                dx /= max(1.0, float((np.abs(dx) / far).max()))
                q, _ = self.evaluate(x + dx, False)
                if np.isfinite(q).all() and q @ q < r @ r:
                    better = True
                    break
                lam = max(lam * 8, 1e-6)
            if not better:
                break
            gain = 1 - (q @ q) / (r @ r)
            x, lam = x + dx, max(lam / 6, 1e-12)
            log(f"    {it + 1}: cost {q @ q:.4g}, halves miss by {self.meet(q)[0]:,.0f} km")
            if gain < 0.01 and self.meet(q)[0] < 10:
                r = q
                break
            r, J = self.evaluate(x, True)
            if not np.isfinite(J).all():
                break
        return x, r

    def meet(self, r):
        n = 6 * (len(self.anchors) - 1)
        d = r[:n].reshape(-1, 6)
        return float(np.linalg.norm(d[:, :3], axis=1).max() * MEET_KM), float(np.linalg.norm(d[:, 3:], axis=1).max() * MEET_MS)

    def guesses(self):
        """First guesses, the gentlest first: two-body transfers with 0 to 2 turns. A loop from a planet back to itself in
        about a whole number of years is a special case (any direction on a cone works, and the two-body answer is to
        never leave): there the speed is the one the next stretch needs, or the published one, in 8 directions."""
        opts = []
        for n, (a, b) in enumerate(zip(self.anchors, self.anchors[1:])):
            (ta, pa, va), (tb, pb, vb) = [(q.t, q.p, q.v) if q.kind != "state" else q.state([]) for q in (a, b)]
            turns = (tb - ta) / 365.25
            if a.a.get("body") and a.a.get("body") == b.a.get("body") and abs(turns - round(turns)) < 0.12:
                opts.append(("loop", (ta, pa, va), (tb, pb, vb)))
            else:
                opts.append([((v1 - va) * KMS, (v2 - vb) * KMS) for v1, v2 in lambert(pa, pb, tb - ta, int((tb - ta) / 300))]
                            or [(va * KMS * 0.1, vb * KMS * 0.1)])
        for n, o in enumerate(opts):
            if o[0] != "loop":
                continue
            (ta, pa, va), (tb, pb, vb) = o[1:]
            speeds = [q.a["speedKms"] for q in self.anchors[n:n + 2] if q.a.get("speedKms")]
            if not speeds and n + 1 < len(opts) and opts[n + 1][0] != "loop":
                speeds = sorted(float(np.linalg.norm(p[0])) for p in opts[n + 1])[:2]
            opts[n] = []
            for V in speeds or [3.0, 5.0]:
                for k in range(8):
                    pair = []
                    for p, v in ((pa, va), (pb, vb)):
                        vb_, r = np.linalg.norm(v) * KMS, np.linalg.norm(p) * AU_KM
                        a0 = (GM_SUN * ((tb - ta) * DAY / round((tb - ta) / 365.25) / 2 / math.pi) ** 2) ** (1 / 3)
                        c = np.clip((GM_SUN * (2 / r - 1 / a0) - vb_ ** 2 - V * V) / (2 * vb_ * V), -1, 1)
                        t = unit(v)
                        e1 = unit(p - (p @ t) * t)
                        e2 = np.cross(t, e1)
                        f = math.pi / 4 * k
                        pair.append(V * (c * t + math.sqrt(1 - c * c) * (math.cos(f) * e1 + math.sin(f) * e2)))
                    opts[n].append(tuple(pair))
        found = []
        for pick in itertools.islice(itertools.product(*opts), 2000):
            cost = sum(np.linalg.norm(p[0]) + np.linalg.norm(p[1]) for p in pick)
            cost += sum(5 * abs(np.linalg.norm(p[1]) - np.linalg.norm(q[0])) for p, q in zip(pick, pick[1:]))
            for a, v in zip(self.anchors, [p[0] for p in pick]):
                cost += 5 * abs(np.linalg.norm(v) - a.a["speedKms"]) if a.a.get("speedKms") else 0
            found.append((cost, pick))
        out = []
        for _, pick in sorted(found, key=lambda f: f[0]):
            x = np.zeros(self.size)
            for n, a in enumerate(self.anchors):
                if a.n:
                    vin, vout = pick[n - 1][1] if n else None, pick[n][0] if n < len(pick) else pick[n - 1][1]
                    x[self.at[n]:self.at[n] + a.n] = a.start(vin, vout)
            out.append((x, [a.k for a in self.anchors]))
        return out

    def use(self, ks):
        for a, k in zip(self.anchors, ks):
            a.k = k

    def most_thrust(self, x):
        return max([float(np.linalg.norm(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3])) for i in range(len(self.segs))] or [0.0])

    def check_misses(self, x):
        """Each published fact beside ours. Never fitted; where several paths meet the anchors, these choose."""
        out = []
        if self.checks:
            for (t, c), q, b in zip(self.checks, self.track(x, [t for t, _ in self.checks]), self.check_bodies):
                ours = float(np.linalg.norm(q[:3] - np.array(b["p"][1])) * AU_KM)
                out.append({**c, "oursKm": round(ours), "missKm": round(ours - c["km"]), "missShare": round(ours / c["km"] - 1, 4)})
        return out

    def best_start(self, tries, log):
        """The few gentlest guesses after five steps each; the ones worth going on with, best first."""
        rows = []
        for x, ks in self.guesses()[:tries]:
            self.use(ks)
            x, r = self.solve(x, 5, lambda *_: None)
            if np.isfinite(r).all():
                rows.append((float(r @ r), x, ks))
        rows.sort(key=lambda q: q[0])
        log("  first guesses, cost after five steps: " + ", ".join(f"{q[0]:.2g}" for q in rows[:8]))
        return rows

    def burn_mass(self, x):
        """Mass from the first known one, less what the thrust uses."""
        e = self.doc.get("engine") or {}
        if not self.segs or not e.get("isp"):
            return
        kg = self.phys["mass"][0]["kg"]
        rows = [dict(self.doc["physical"]["mass"][0])]
        for i, (a, b, most) in enumerate(self.segs):
            f = float(np.linalg.norm(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3])) * most / 1000
            how = f"thrust x time over {e['isp']:g} s x g0"
            if self.iso(a) > rows[-1]["t"]:
                rows.append({"t": self.iso(a), "kg": round(kg, 3), "kind": "calculated", "how": how})
            kg -= f * (b - a) * DAY / (e["isp"] * G0)
            rows.append({"t": self.iso(b), "kg": round(kg, 3), "kind": "calculated", "how": how})
        self.phys["mass"] = rows

    def track(self, x, times):
        """The path at TT days inside it: rows of position and velocity, each half flown from its own anchor."""
        times = np.asarray(times, float)
        out = np.full((len(times), 6), np.nan)
        shots, idx = [], []
        for n, (_, s) in enumerate(self.halves(x)):
            k = n // 2
            ta, tb = self.anchors[k].t, self.anchors[k + 1].t
            mid = (ta + tb) / 2
            sel = np.where((times >= ta) & (times <= mid))[0] if n % 2 == 0 else np.where((times > mid) & (times <= tb))[0][::-1]
            if len(sel):
                s["to"] = times[sel].tolist()
                shots.append(s)
                idx.append(sel)
        for sel, g in zip(idx, self.shoot(shots)):
            out[sel] = g
        return out


def compare(P, x, craft):
    """Our path against a checked record that the solver never saw."""
    import clean_record
    a, b = P.doc["anchors"][0]["t"], P.doc["anchors"][-1]["t"]
    jd, pos, vel = clean_record.daily(craft, a, b)
    t = jd - 2451545.0
    keep = (t > P.anchors[0].t + 1) & (t < P.anchors[-1].t - 1)
    t, pos, vel = t[keep], pos[keep], vel[keep]
    d = (P.track(x, t)[:, :3] - pos) * AU_KM
    v = vel * KMS
    n = np.linalg.norm(v, axis=1)
    along = (d * v).sum(axis=1) / n
    off = np.linalg.norm(d - (along / n)[:, None] * v, axis=1)
    rows = []
    for p, q in zip(P.anchors, P.anchors[1:]):
        s = (t >= p.t) & (t < q.t)
        if s.any():
            far = np.linalg.norm(d[s], axis=1)
            rows.append({"from": p.a["id"], "to": q.a["id"], "days": int(s.sum()), "worstKm": round(float(far.max())), "worstOn": P.iso(t[s][far.argmax()])[:10],
                         "medianKm": round(float(np.median(far))), "alongHours": round(float(np.abs(along[s] / n[s]).max() / 3600), 2),
                         "offKm": round(float(off[s].max())), "shareOfSunDistance": round(float((far / np.linalg.norm(pos[s] * AU_KM, axis=1)).max()), 5)})
    return rows


def report(P, x, r, args, commit):
    S = [a.state(x[i:i + a.n]) for a, i in zip(P.anchors, P.at)]
    wps = []
    for a, i, (t, p, v) in zip(P.anchors, P.at, S):
        w = {"id": a.a["id"], "t": P.iso(t), "pos": [round(float(q), 12) for q in p], "vel": [round(float(q), 14) for q in v], "kind": a.kind,
             **{k: a.a[k] for k in ("body", "side", "source") if k in a.a}, "generator": f"anchor_path.py@{commit}"}
        if a.kind == "flyby":
            w.update(distanceKm=round(float(a.a["distanceKm"] + x[i + 4] * a.a.get("marginKm", 0.01 * a.a["distanceKm"])), 1),
                     publishedKm=a.a["distanceKm"], marginKm=a.a.get("marginKm", 0.01 * a.a["distanceKm"]), marginS=a.a.get("marginS", 60))
        if a.n:
            w["speedKms"] = round(float(np.linalg.norm(x[i:i + 3])), 3)
        wps.append(w)
    arcs, dv = [], 0.0
    for i, (a, b, most) in enumerate(P.segs):
        f = np.array(x[P.seg0 + 3 * i:P.seg0 + 3 * i + 3]) * most
        m = float(np.linalg.norm(f))
        if m < 0.01:
            continue
        kg = next((q["kg"] for q in reversed(P.phys["mass"]) if q["t"] <= P.iso(a)), P.phys["mass"][0]["kg"])
        dv += m / 1000 / kg * (b - a) * DAY
        arcs.append({"tRef": P.iso(a), "on": [[P.iso(a), P.iso(b)]], "thrustMn": [round(m, 7)],
                     "alphaDeg": [round(math.degrees(math.atan2(f[0], f[1])), 7)], "betaDeg": [round(math.degrees(math.asin(f[2] / m)), 7)]})
    kicks = [{"t": P.iso(t), "dvMs": [round(float(q) * b["sizeMs"], 8) for q in x[P.kick0 + 3 * i:P.kick0 + 3 * i + 3]], "kind": "chemical"} for i, (t, b) in enumerate(P.kicks)]
    phys = dict(P.phys)
    if arcs or kicks:
        phys["thrust"] = {"frame": "rtn", "arcs": arcs, "kicks": kicks, "source": "calculated", "tool": "tools/anchor_path.py", "commit": commit,
                          **({"isp": P.doc["engine"]["isp"]} if arcs else {})}
        if not arcs:
            phys["thrust"].pop("arcs")
    checks = P.check_misses(x)
    km, ms = P.meet(r)
    legs = [{"type": "lambert", "model": "nbody", "estimate": True, "fromBody": {"fixedPos": a["pos"], "fixedVel": a["vel"], "wp": a["id"]},
             "toBody": {"fixedPos": b["pos"], "fixedVel": b["vel"], "wp": b["id"]}, "departDate": a["t"], "arrivalDate": b["t"]} for a, b in zip(wps, wps[1:])]
    with ck.Engine() as eng:                                   # as the app will fly them: whole legs, from what is written here
        solved = eng.page.evaluate(LEGS_JS, {"legs": legs, "phys": phys, "small": P.setup["small"]})
    whole = [round(max(q)) for q in solved]
    out = {"tool": f"anchor_path.py@{commit}", "legsMissKm": whole, "met": km < 1000 and ms < 1 and P.most_thrust(x) < 1.02, "halvesMissKm": round(km, 1), "halvesMissMs": round(ms, 4),
           "mostThrustShare": round(P.most_thrust(x), 3),
           "ionSpeedMs": round(dv, 1), "endKg": P.phys["mass"][-1]["kg"] if P.phys.get("mass") else None,
           "checks": checks, "waypoints": wps, "legs": legs, "physical": phys}
    if args.against:
        out["against"] = {"craft": args.against, "stretches": compare(P, x, args.against)}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", required=True)
    ap.add_argument("--against", metavar="CRAFT", help="compare with this craft's checked record; the solver never sees it")
    ap.add_argument("--starts", type=int, default=6, help="starts followed to the end")
    ap.add_argument("--tries", type=int, default=16, help="first guesses flown for a few steps to choose the starts")
    ap.add_argument("--iters", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args()
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    import thrust_fit
    with open(args.input) as f:
        P = Path(json.load(f), args.jobs)
    log(f"{len(P.anchors)} anchors, {len(P.segs)} pieces of thrust, {len(P.kicks)} corrections, {P.size} unknowns")
    ends = []
    for n, (_, x0, ks) in enumerate(P.best_start(args.tries, log)[:args.starts]):
        P.use(ks)
        P.phys = json.loads(json.dumps(P.doc.get("physical", {})))
        x, r = P.solve(x0, args.iters, lambda *_: None)
        for _ in range(2 if P.segs and P.meet(r)[0] < 5000 else 0):      # the mass follows the thrust
            P.burn_mass(x)
            x, r = P.solve(x, 8, lambda *_: None)
        e = {"x": x, "r": r, "ks": ks, "phys": P.phys, "cost": float(r @ r), "meetKm": P.meet(r)[0], "thrust": P.most_thrust(x)}
        e["ok"] = e["meetKm"] < 1000 and e["thrust"] < 1.02
        e["checks"] = P.check_misses(x) if e["ok"] else []
        e["path"] = P.track(x, np.linspace(P.anchors[0].t, P.anchors[-1].t, 40))[:, :3]
        log(f"  start {n + 1}: halves miss by {e['meetKm']:,.0f} km, thrust {e['thrust']:.0%} of the most, cost {e['cost']:.4g}"
            + "".join(f"; {q['t'][:10]} {q['missShare']:+.1%}" for q in e["checks"]))
        ends.append(e)
    if not ends:
        raise SystemExit("no first guess flies")
    # what flies first; among those, the published facts choose, then the least thrust and correction
    worst = lambda e: round(max([abs(q["missShare"]) for q in e["checks"]] or [0]), 2)  # noqa: E731
    ends.sort(key=lambda e: (not e["ok"], worst(e), e["cost"]))
    e = ends[0]
    others = []
    for q in ends[1:]:
        far = float(np.nanmax(np.linalg.norm(q["path"] - e["path"], axis=1)) * AU_KM)
        if q["ok"] and far > 0.01 * AU_KM and all(abs(far - o["farthestKm"]) > 0.005 * AU_KM for o in others):
            others.append({"farthestKm": round(far), "cost": round(q["cost"], 2), "mostThrustShare": round(q["thrust"], 3), "worstCheck": worst(q)})
    x, r = e["x"], e["r"]
    P.use(e["ks"])
    P.phys = e["phys"]
    # files hold whole seconds, and a flyby magnifies half a second into millions of km: settle the times, solve again
    for a, i in zip(P.anchors, P.at):
        if a.kind == "flyby":
            m = a.a.get("marginS", 60)
            a.shift = round(x[i + 5] * m) / DAY
            x[i + 5] = a.shift * DAY / m
    x, r = P.solve(x, 12, lambda *_: None)
    out = report(P, x, r, args, thrust_fit.git_head())
    out.update(cost=round(e["cost"], 2), otherPaths=others)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    P.pool.shutdown()
    print(f"halves meet within {out['halvesMissKm']:,} km and {out['halvesMissMs']} m/s" + ("" if out["met"] else ": NOT A PATH"))
    print("each leg flown whole by the app's solver misses its far end by " + ", ".join(f"{q:,}" for q in out["legsMissKm"]) + " km")
    if P.segs:
        print(f"ion thrust: {out['ionSpeedMs']:,} m/s in all, at most {out['mostThrustShare']:.0%} of the engine's; {out['endKg']} kg at the end")
    for o in others:
        print(f"  ANOTHER PATH FITS: up to {o['farthestKm']:,} km from this one, cost {o['cost']} (this one {out['cost']}), worst check {o['worstCheck']:.0%}")
    for w in out["waypoints"]:
        print(f"  {w['id']}: {w['t']} {w['kind']} {w.get('body', '')} {w.get('distanceKm', '')} {w.get('speedKms', '')}")
    for c in out["checks"]:
        print(f"  check {c['t'][:10]} from {c['from']}: published {c['km']:,} km, ours {c['oursKm']:,} ({c['missShare']:+.1%})")
    for s in out.get("against", {}).get("stretches", []):
        print(f"  {s['from']} to {s['to']}: at worst {s['worstKm']:,} km off on {s['worstOn']} (median {s['medianKm']:,}); up to {s['alongHours']} h along, {s['offKm']:,} km to the side; {s['shareOfSunDistance']:.2%} of the distance from the Sun")
    sys.exit(0 if out["met"] else 1)


if __name__ == "__main__":
    main()
