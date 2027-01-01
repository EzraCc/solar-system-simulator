#!/usr/bin/env python3
"""A calculated path for a craft with no trajectory data (user, 2026-12-25): anchors first, then the stretches between.

Where a craft met a body we know where it was: the body's real position on that date plus the published distance. Those
are the anchors. The engine flies the craft between them, from both ends, and the unknowns are solved so that the two
halves of every stretch meet in the middle:

- launch and flybys: the speed and direction relative to the body, and the side of the body it passed on (never
  published for most old flybys: the side is the one whose bend leads to the next anchor on its date). The distance
  and the time may move within their published margins.
- ion thrust: a push for each stretch of `days` inside the published on and off dates, the least that does the job
  (thrust squared times time), within the engine's published maximum. Mass goes down with it at the published specific
  impulse. A real craft uses more: it is steered for other reasons too. A fitted total makes it use what was published,
  spread as evenly as the anchors let it.
- corrections: a push at a published date, about the published size.

Everything is calculated, and marked so: never a Horizons fix. Published facts that aren't anchors are distances, and totals
(ion speed change or xenon used from launch to a date). Each is held back, a check, unless the input says `"fit": true` with
its `margin` (maintainer, 2026-12-26: where data is limited, fill in what we can and be honest about it):

- **fitted**: the path is shaped by it, pulled as hard as the margin allows. The anchors come first: the halves must meet
  whatever the facts say, and a distance never pulls harder than the loosest flyby distance. That the path agrees with it
  proves nothing about the path. One it can't reach is listed as NOT REACHED.
- **held back**: listed with its miss, and the only evidence of how good the path is. Keep some back.

The margin is how the figure was published, never what makes a path fit: half of its last digit (1,400 m/s to two digits:
50; 52 million km: 500,000), and for a distance on a date with no hour, half a day of its change as well. A published speed
change is the better total: xenon also hangs on the specific impulse, which is often a round number.
Where several paths meet the same anchors (a one-year loop can go ahead of Earth or behind it), the distances choose, then
the totals, then the least thrust; every other path that fits is listed.

The input file (times UTC, distances from the body's center):

    {"physical": {"mass": [{"t", "kg", "kind": "known"}], "srp": {"cr", "areaM2"}},
     (a launch anchor is the injection, minutes after liftoff. With `"pad": {"liftoff", "lat", "lon", "azimuthDeg",
      "azimuthMarginDeg", "downrangeDeg", "downrangeMarginDeg"}` the path must leave from that place, flown straight up and out
      in that direction, no parking orbit: only the speed is then free. Without it the solver picks any direction)
     "anchors": [{"id": "a1", "kind": "launch", "t", "body": "Earth", "distanceKm": 6563},
                 {"id": "a2", "kind": "flyby", "t", "body": "Earth", "distanceKm": 10096, "marginKm": 10, "marginS": 60,
                  "source": "...", "side": "best guess"},
                 {"id": "a3", "kind": "stay", "t", "body": "itokawa"},             moving with the body
                 {"id": "a4", "kind": "state", "t", "pos": [AU], "vel": [AU/day]}],   where real data begins
     "engine": {"isp": 3000, "on": [{"from", "to", "maxMn": 22, "days": 20}]},
     "burns": [{"t", "sizeMs": 18}],
     "checks": [{"t", "from": "Earth", "km": 7200000, "source": "..."}, {"t", "from": "Sun", "km": ..., "margin": 500000},
                {"t", "ionSpeedMs": 1400, "margin": 50, "fit": true, "source": "..."}, {"t", "xenonKg": 22, "source": "..."}]}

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
from engine_gm import GM  # noqa: E402

AU_KM, DAY, G0 = 149597870.7, 86400.0, 9.80665
GM_SUN = GM["Sun"]
KMS = AU_KM / DAY                          # AU/day -> km/s
MEET_KM, MEET_MS = 100.0, 0.02             # how well two halves must meet: one unit of residual
MET_KM, MET_MS = 1000.0, 1.0               # a path at all: the halves meet, and each leg flown whole reaches its far end
THRUST_MN = 70.0                           # this push for 20 days counts as one unit, like a margin or a correction: in
#                                            mN, not a share of the engine's most, so the answer doesn't hang on the most
SAME_KM = 0.01 * AU_KM                      # two answers nearer than this are one path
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
  const h = 0.02, utc = [];                                    // TT - UTC at the start of every UTC day: leap seconds
  for (let d = Math.floor(lo) - 1.5; d < hi + 2; d++) { const s = PF.ttMinusUtcSeconds(d); utc.push([d + s / 86400, s]); }
  const day = (iso) => E.daysSinceJ2000(E.parseFlightDate(iso));
  const pads = (a.pads || []).map(([lat, lon, iso]) => [E.earthSurfaceDir(lat, lon, day(iso)), E.earthSurfaceDir(90, 0, day(iso))]);
  return { utc, pads, times: a.times.map(tt), bodies: a.bodies.map(([b, iso]) => {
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


def hours(iso):
    return dt.datetime.strptime(iso, ISO).timestamp() / 3600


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
        self.pad = None                                           # launch site at liftoff: (up, east, north), set by Path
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

    def from_pad(self, speed):
        """First guess for a launch anchor with a pad: straight out in the published direction, at this speed."""
        (up, east, north), q = self.pad, self.a["pad"]
        az, down = math.radians(q["azimuthDeg"]), math.radians(q["downrangeDeg"])
        ahead = math.sin(az) * east + math.cos(az) * north
        turn = down + math.acos(-1 / (1 + self.a["distanceKm"] * speed * speed / self.mu))
        s, p = math.cos(turn) * up + math.sin(turn) * ahead, math.cos(down) * up + math.sin(down) * ahead
        self.k = np.eye(3)[int(np.argmin(np.abs(s)))]
        u1, u2 = self.frame(s)
        return [*(speed * s), math.atan2(p @ u2, p @ u1)]

    def launch_angles(self, x):
        """(downrange, azimuth, turn sideways on the way) in degrees: where the injection is, seen from the pad."""
        _, pos, vel = self.state(x)
        up, east, north = self.pad
        p, v = unit(pos - self.p), unit(vel - self.v)
        d = unit(p - (p @ up) * up)
        on = unit(np.cross(np.cross(up, p), p))                    # straight on along the ground track
        return tuple(math.degrees(q) for q in (math.atan2(np.linalg.norm(np.cross(up, p)), up @ p), math.atan2(d @ east, d @ north), math.atan2(np.cross(on, v) @ p, on @ v)))

    def pad_misses(self, x):
        q = self.a["pad"]
        down, az, turn = self.launch_angles(x)
        return [(down - q["downrangeDeg"]) / q["downrangeMarginDeg"], ((az - q["azimuthDeg"] + 180) % 360 - 180) / q["azimuthMarginDeg"], turn / q["azimuthMarginDeg"]]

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
        far, totals = [c for c in doc.get("checks", []) if "km" in c], [c for c in doc.get("checks", []) if "km" not in c]
        for c in doc.get("checks", []):
            if c.get("fit") and not c.get("margin", 0) > 0:
                raise SystemExit(f"the check of {c['t']} is to be fitted: it needs its margin, from how the figure was published")
            if not A[0]["t"] < c["t"] <= A[-1]["t"]:
                raise SystemExit(f"the check of {c['t']} is outside the path, {A[0]['t']} to {A[-1]['t']}")
            if sum(k in c for k in ("km", "ionSpeedMs", "xenonKg")) != 1:
                raise SystemExit(f"the check of {c['t']} needs one of km, ionSpeedMs, xenonKg")
        if any("xenonKg" in c for c in totals) and not (doc.get("engine") or {}).get("isp"):
            raise SystemExit("a check on xenon needs the engine's isp")
        times = [a["t"] for a in A] + [q["from"] for q in on] + [q["to"] for q in on] + [b["t"] for b in burns] + [c["t"] for c in far + totals]
        first, last = A[0]["t"], A[-1]["t"]
        with open(os.path.join(ck.ROOT, "data", "bodies", "small_body_fixes.json")) as f:
            small = json.load(f)
        if doc.get("smallBodyFixes"):
            with open(doc["smallBodyFixes"]) as f:
                small = json.load(f)
        self.setup = {"from": first, "to": last, "times": times, "bodies": [[a["body"], a["t"]] for a in A if a.get("body")], "small": small,
                      "pads": [[a["pad"]["lat"], a["pad"]["lon"], a["pad"]["liftoff"]] for a in A if a.get("pad")]}
        with ck.Engine() as eng:
            got = eng.page.evaluate(SETUP_JS, self.setup)
            self.check_bodies = eng.page.evaluate(SETUP_JS, {**self.setup, "bodies": [[c["from"], c["t"]] for c in far]})["bodies"]
        T = iter(got["times"])
        B = iter(got["bodies"])
        self.anchors = [Anchor(a, next(T), next(B) if a.get("body") else None) for a in A]
        for a, axes in zip([a for a in self.anchors if a.a.get("pad")], got["pads"]):
            up, pole = np.array(axes[0]), np.array(axes[1])
            if a.kind != "launch" or a.a.get("body") != "Earth" or not 0 < (hours(a.a["t"]) - hours(a.a["pad"]["liftoff"])) * 60 < 30:
                raise SystemExit("a pad needs a launch anchor at Earth, up to 30 minutes after liftoff (no parking orbit)")
            a.pad = (up, unit(np.cross(pole, up)), unit(pole - (pole @ up) * up))
        starts, ends = [next(T) for _ in on], [next(T) for _ in on]
        self.kicks = [(next(T), b) for b in burns]
        self.checks = [(next(T), c) for c in far]
        self.totals = [(next(T), c) for c in totals]              # published speed change or xenon used, from launch to then
        # published facts the path is fitted to: (TT day, fact, one unit of miss, the Sun's or body's place). A distance never
        # pulls harder than the loosest flyby distance: the anchors come first
        floor = max([a["marginKm"] if "marginKm" in a else 0.01 * a["distanceKm"] for a in A if a["kind"] == "flyby"] or [0.0])
        self.facts = [(t, c, c["margin"], None) for t, c in self.totals if c.get("fit")]
        self.facts += [(t, c, max(c["margin"], floor), np.array(b["p"][1])) for (t, c), b in zip(self.checks, self.check_bodies) if c.get("fit")]
        self.pull = False                                         # facts pull only once the halves meet: solve()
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
        self.utc = np.array(got["utc"])
        self.pool = cf.ProcessPoolExecutor(jobs, initializer=_start, initargs=(self.setup,))
        self.jobs = jobs

    def iso(self, t):
        """TT day to UTC: the leap seconds of that date, and the nearest whole second (files hold no fraction)."""
        s = self.utc[max(0, np.searchsorted(self.utc[:, 0], t + 1e-9, "right") - 1), 1]
        return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(seconds=round(t * DAY - s))).strftime(ISO)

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
                see = sorted((q for q in self.seen() if ta <= q <= tb and (q <= mid) == (k == n)), reverse=k != n)
                out.append((mine, {"t": t, "pos": p.tolist(), "vel": v.tolist(), "to": [*see, mid], **self.push(x, min(lo, t), max(hi, t))}))
        return out

    def seen(self):
        """The days on which a fitted distance needs the craft's place."""
        return sorted({t for t, _, _, b in self.facts if b is not None}) if self.pull else []

    def fact_misses(self, x, ends):
        """Each fitted fact's miss, in its margins: the totals, then the distances."""
        if not self.pull:
            return []
        place = {}
        for n in range(len(self.anchors) - 1):
            ta, tb = self.anchors[n].t, self.anchors[n + 1].t
            for k in (0, 1):
                see = sorted((q for q in self.seen() if ta <= q <= tb and (q <= (ta + tb) / 2) == (k == 0)), reverse=k == 1)
                place.update(zip(see, ends[2 * n + k]))
        return [*self.total_misses(x), *((float(np.linalg.norm(np.array(place[t][:3]) - body)) * AU_KM - c["km"]) / unit_
                                         for t, c, unit_, body in self.facts if body is not None)]

    def shoot(self, shots):
        n = max(1, math.ceil(len(shots) / (3 * self.jobs)))
        parts = [shots[i::math.ceil(len(shots) / n)] for i in range(math.ceil(len(shots) / n))]
        got = list(self.pool.map(_shoot, [{"phys": self.phys, "shots": p, "most": 60000 * max(len(q["to"]) for q in p)} for p in parts]))
        out = [None] * len(shots)
        for i, g in enumerate(got):
            out[i::len(parts)] = g
        return out

    def residual(self, x, ends):
        """Six for each stretch (the halves' miss), then what should be small: margins, thrust, corrections, and the misses
        of the facts the path is fitted to, each in its margin. The engine's
        most is not in here: descend() holds it as a limit."""
        r = []
        for n in range(len(self.anchors) - 1):
            d = np.array(ends[2 * n][-1]) - np.array(ends[2 * n + 1][-1])
            r += [*(d[:3] * AU_KM / MEET_KM), *(d[3:] * KMS * 1000 / MEET_MS)]
        for a, i in zip(self.anchors, self.at):
            r += [*x[i + 4:i + 6]] if a.kind == "flyby" else []    # margins, one unit each
            r += a.pad_misses(x[i:i + 4]) if a.pad else []
            if a.n and a.a.get("speedKms"):
                r += [(float(np.linalg.norm(x[i:i + 3])) - a.a["speedKms"]) / a.a.get("marginKms", 0.1)]
        for i, (a, b, most) in enumerate(self.segs):               # least thrust
            r += [*(np.array(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3]) * math.sqrt((b - a) / 20) * most / THRUST_MN)]
        for i in range(len(self.kicks)):
            r += [*x[self.kick0 + 3 * i:self.kick0 + 3 * i + 3]]
        r += self.fact_misses(x, ends)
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
        got = [g if g else [[np.nan] * 6] * len(s["to"]) for g, s in zip(self.shoot(jobs), jobs)]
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

    def far(self):
        """The most one step may move each unknown: 1 km/s, half a radian, a whole most thrust, 3 margins."""
        far = np.ones(self.size)
        for a, i in zip(self.anchors, self.at):
            if a.n:
                far[i + 3] = 0.5
            far[i + 4:i + a.n] = 3.0
        return far

    def join(self, x, iters, log):
        """First the halves must meet, with whatever thrust that takes: damped least squares (Levenberg-Marquardt)."""
        lam, x, far = 1e-3, np.array(x, float), self.far()
        r, J = self.evaluate(x, True)
        if not np.isfinite(J).all():
            return x, np.full(len(r), 1e6)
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
            x, lam = x + dx, max(lam / 6, 1e-12)
            log(f"    {it + 1}: cost {q @ q:.4g}, halves miss by {self.meet(q)[0]:,.0f} km")
            r, J = self.evaluate(x, not self.meets(q))
            if self.meets(r) or not np.isfinite(J).all():
                break
        return x, r

    def total_misses(self, x, slopes=False):
        """The misses of the totals the path is fitted to, in their margins, from the thrust alone: no flying. With `slopes`,
        also a row for each by the unknowns, and the bend of the sum of their squares. A push's size has a corner at zero,
        where no step finds its way: it is rounded there by a ten-thousandth of the engine's most."""
        totals = [q for q in self.facts if q[3] is None] if self.pull else []
        out, rows, bend = np.zeros(len(totals)), np.zeros((len(totals), self.size)), np.zeros((self.size, self.size))
        e, kg0 = self.doc.get("engine") or {}, (self.phys.get("mass") or [{"kg": math.nan}])[0]["kg"]
        f = np.reshape(x[self.seg0:self.kick0], (-1, 3))
        size = np.sqrt((f ** 2).sum(axis=1) + 1e-8)
        burn = 1 / (e["isp"] * G0) if e.get("isp") else 0.0
        for k, (t, c, unit_, _) in enumerate(totals):
            each = np.array([most / 1000 * max(0.0, min(b, t) - a) * DAY for a, b, most in self.segs])      # N s at the engine's most
            push = size * each
            kg = kg0 - burn * (np.cumsum(push) - push / 2)
            out[k] = (push.sum() * burn - c["xenonKg"] if "xenonKg" in c else (push / kg).sum() - c["ionSpeedMs"]) / unit_
            if slopes:
                lighter = push / kg ** 2 * burn                    # a push also makes the craft lighter for those after it
                by = each * (burn if "xenonKg" in c else 1 / kg + lighter / 2 + lighter.sum() - np.cumsum(lighter)) / unit_
                rows[k, self.seg0:self.kick0] = (by[:, None] * f / size[:, None]).ravel()
                for i, (v, n, q) in enumerate(zip(f, size, by * max(out[k], 0.0))):
                    at = slice(self.seg0 + 3 * i, self.seg0 + 3 * i + 3)
                    bend[at, at] += q * (np.eye(3) / n - np.outer(v, v) / n ** 3)
        return (out, rows, bend) if slopes else out

    def small_step(self, x, r, J, mu, far, closing=False):
        """The step that makes what should be small least, by the slopes J: the halves meeting exactly, no piece of thrust
        over the engine's most, and no longer than `mu` lets it be. A piece that is over already must come down, by as much
        as a step that long can: all at once is more than the slopes are good for. A few Newton steps on a small
        problem, no flying. Fitted totals are taken as they are, not by a slope: a slope is wrong for a push near zero, which
        adds to the total whichever way it grows, and the path stopped short of the total. `closing`: only meet."""
        m, n = 6 * (len(self.anchors) - 1), len(self.facts) * self.pull
        totals = sum(b is None for *_, b in self.facts) if n else 0
        if closing and n:
            r, J, totals = r[:m], J[:m], 0
        else:                                                      # the totals' own rows aren't used
            keep = np.r_[:len(r) - n, len(r) - n + totals:len(r)]
            r, J = r[keep], J[keep]
        C, c, S, s0 = J[:m], r[:m], J[m:], r[m:]
        size = np.maximum(np.linalg.norm(C, axis=1), 1e-9)
        C, c = C / size[:, None], c / size
        hard, damp = 1e4, mu / far ** 2
        idx = self.seg0 + np.arange(3 * len(self.segs)).reshape(-1, 3)
        most = 1 + np.maximum(np.linalg.norm(x[idx], axis=1) - 1, 0) * mu / (1 + mu) if len(idx) else np.zeros(1)

        def worth(d):
            over = np.maximum(np.linalg.norm((x + d)[idx], axis=1) - most, 0) if len(idx) else np.zeros(1)
            q = s0 + S @ d
            z = self.total_misses(x + d) if totals else np.zeros(1)
            return float(q @ q + z @ z + damp @ d ** 2 + hard * over @ over)
        d = np.linalg.lstsq(C * far, -c, rcond=None)[0] * far     # meets; every step from here keeps that
        SS, now = S.T @ S, None
        for _ in range(60):
            H, g = SS + np.diag(damp), S.T @ (s0 + S @ d) + damp * d
            if totals:
                z, Z, bend = self.total_misses(x + d, True)
                H, g = H + Z.T @ Z + bend, g + Z.T @ z
            for i, top in zip(idx, most):
                f = (x + d)[i]
                n = float(np.linalg.norm(f))
                if n > top:
                    u = f / n
                    H[np.ix_(i, i)] += hard * ((1 - top / n) * np.eye(3) + top / n * np.outer(u, u))
                    g[i] += hard * (n - top) * u
            K = np.block([[H, C.T], [C, np.zeros((m, m))]])
            e = np.linalg.lstsq(K, np.concatenate([-g, -c - C @ d]), rcond=None)[0][:self.size]
            now, k = worth(d), 1.0
            while k > 1e-3 and worth(d + k * e) > now:
                k /= 2
            if k <= 1e-3:
                break
            d = d + k * e
            if now - worth(d) < 1e-9 * (1 + now):
                break
        return d

    def descend(self, x, r, iters, log):
        """Then the least thrust among the paths that meet. Weighing the thrust against the miss doesn't get there: the paths
        that meet are a thin curved valley, and a damped step down it is tiny (Hayabusa stood still with every piece at the
        engine's most, whatever that was). Here a step runs along the valley, the engine's most is a limit inside the
        step, and the halves are made to meet again before the step counts. Ends when no step gains any more."""
        far, mu, x = self.far(), 0.1, np.array(x, float)
        m = 6 * (len(self.anchors) - 1)
        cost = lambda x, r: self.cost(r) + 1e4 * self.over(x)  # noqa: E731
        miss = lambda r: float(np.linalg.norm(r[:m]))  # noqa: E731

        def at(x):
            """The slopes there, and the halves closed with them: only paths that meet can be compared."""
            r, J = self.evaluate(x, True)
            return (*self.close(x, r, J, far), J) if np.isfinite(J).all() else (x, np.full(len(r), 1e6), None)
        self.settled = False
        x, r, J = at(x)
        idle, free = 0, math.inf                                   # steps without a gain, and the least damping tried in them
        for it in range(iters if J is not None else 0):
            free = min(free, mu)
            for _ in range(8):                                     # a trial may miss a little: at() closes it
                d = self.small_step(x, r, J, mu, far)
                y = x + d / max(1.0, float((np.abs(d) / far).max()))
                y, q = self.close(y, self.evaluate(y, False)[0], J, far)
                if np.isfinite(q).all() and miss(q) < max(10.0, 0.5 * miss(r)) and (cost(y, q) < cost(x, r) or miss(r) > 1):
                    y, q, K = at(y)
                    if K is not None and (cost(y, q) < cost(x, r) and miss(q) < 1 or miss(q) < 0.5 * miss(r)):
                        break
                mu *= 6
            else:
                self.settled = miss(r) < 1
                break
            still = miss(r) < 1 and cost(x, r) - cost(y, q) < 1e-5 * cost(y, q) + 1e-9
            idle, free = (idle + 1, free) if still else (0, math.inf)
            x, r, J, mu = y, q, K, max(mu / 6, 1e-7)
            log(f"    {it + 1}: cost {self.cost(r):.5g}, halves miss by {self.meet(r)[0]:,.1f} km, thrust {self.most_thrust(x):.1%}, damping {mu:.1e}")
            if idle >= 2 and free < 0.01:
                self.settled = True
                break
        return x, r

    def close(self, x, r, J, far):
        """Make the halves meet again by the slopes J, moving as little as possible. Once facts pull, that is
        all it does: with their pull in it the halves never quite met, and with the least thrust in it a total was lost again."""
        m = 6 * (len(self.anchors) - 1)
        for _ in range(4):
            if not np.isfinite(r).all() or np.linalg.norm(r[:m]) < 0.001:
                break
            y = x + self.small_step(x, r, J, 1e3, far, closing=True)
            q, _ = self.evaluate(y, False)
            if not np.isfinite(q).all() or np.linalg.norm(q[:m]) >= np.linalg.norm(r[:m]):
                break
            x, r = y, q
        return x, r

    def over(self, x):
        """How far the thrust passes the engine's most, pieces squared and summed."""
        f = np.linalg.norm(np.reshape(x[self.seg0:self.kick0], (-1, 3)), axis=1)
        return float((np.maximum(f - 1, 0) ** 2).sum())

    def solve(self, x, iters, log, fitted=False):
        """The halves meet, then the thrust comes down to its least, then the published facts pull, the craft's mass
        following the thrust. `fitted`: x has the facts in it already, so it doesn't go back to the least thrust first."""
        self.pull = False
        x, r = self.join(x, iters, log)
        self.settled = False
        if self.meet(r)[0] > 50000:
            return x, r
        if not (fitted and self.facts):
            x, r = self.descend(x, r, 3 * iters, log)
        if self.facts and self.meets(r):                           # from the least thrust, so the facts start from a path that meets
            self.pull = True
            x, r = self.descend(x, self.evaluate(x, False)[0], 3 * iters, log)
        for _ in range(8 if self.segs else 0):
            was = self.used(x)[1]
            self.burn_mass(x)
            x, r = self.descend(x, r, iters, log)
            if abs(self.used(x)[1] - was) < 0.01:
                break
        else:
            self.settled = self.settled and not self.segs          # flown with a mass that isn't its own
        return x, r

    def cost(self, r):
        """What should be small, squared and summed: margins, thrust, corrections, misses of fitted facts."""
        q = r[6 * (len(self.anchors) - 1):]
        return float(q @ q)

    def meets(self, r):
        km, ms = self.meet(r)
        return km < MET_KM and ms < MET_MS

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
                    x[self.at[n]:self.at[n] + a.n] = a.from_pad(float(np.linalg.norm(vout))) if a.pad else a.start(vin, vout)
            out.append((x, [a.k for a in self.anchors]))
        return out

    def use(self, ks):
        for a, k in zip(self.anchors, ks):
            a.k = k

    def most_thrust(self, x):
        return max([float(np.linalg.norm(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3])) for i in range(len(self.segs))] or [0.0])

    def used(self, x, until=math.inf):
        """What the thrust has added up to by a TT day: (speed change m/s, xenon kg)."""
        isp = (self.doc.get("engine") or {}).get("isp")
        kg0 = kg = (self.phys.get("mass") or [{"kg": math.nan}])[0]["kg"]
        dv = 0.0
        for i, (a, b, most) in enumerate(self.segs):
            push = float(np.linalg.norm(x[self.seg0 + 3 * i:self.seg0 + 3 * i + 3])) * most / 1000 * max(0.0, min(b, until) - a) * DAY
            burnt = push / (isp * G0) if isp else 0.0
            dv += push / (kg - burnt / 2)
            kg -= burnt
        return dv, kg0 - kg

    def check_misses(self, x):
        """Each published fact beside ours, fitted or held back, and its miss in its margins where it has one. Where several
        paths meet the anchors, these choose."""
        out = []
        for t, c in self.totals:
            key = "ionSpeedMs" if "ionSpeedMs" in c else "xenonKg"
            ours = self.used(x, t)[key == "xenonKg"]
            out.append({**c, "ours": round(ours, 2), "miss": round(ours - c[key], 2), "missShare": round(ours / c[key] - 1, 4)})
        if self.checks:
            for (t, c), q, b in zip(self.checks, self.track(x, [t for t, _ in self.checks]), self.check_bodies):
                ours = float(np.linalg.norm(q[:3] - np.array(b["p"][1])) * AU_KM)
                out.append({**c, "oursKm": round(ours), "missKm": round(ours - c["km"]), "missShare": round(ours / c["km"] - 1, 4)})
        for c in out:
            c["use"] = "fitted" if c.pop("fit", False) else "held back"
            if c.get("margin"):
                c["missMargins"] = round((c["missKm"] if "km" in c else c["miss"]) / c["margin"], 2)
        return out

    def best_start(self, tries, log):
        """The few gentlest guesses after five steps each; the ones worth going on with, best first."""
        rows = []
        for x, ks in self.guesses()[:tries]:
            self.use(ks)
            x, r = self.join(x, 5, lambda *_: None)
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


def worst(e):
    return round(max([abs(q["missShare"]) for q in e["checks"]] or [0]), 2)


def apart(a, b):
    return float(np.nanmax(np.linalg.norm(a["path"] - b["path"], axis=1)) * AU_KM)


def choose(ends):
    """Of the paths that meet, the one with the smallest misses of the published distances, all of them together; the totals
    only where those say the same. A total that isn't fitted, or can't be reached, is missed by much on every loop, and the
    little it differs would hide the distance that tells them apart. The same path found from several starts: the one that
    came down furthest."""
    miss = lambda e, far: round(math.sqrt(sum(q["missShare"] ** 2 for q in e["checks"] if ("km" in q) == far)), 2)  # noqa: E731
    e = min(ends, key=lambda e: (not e["ok"], miss(e, True), miss(e, False), e["cost"]))
    return min([q for q in ends if q["ok"] and apart(q, e) < SAME_KM] or [e], key=lambda q: q["cost"])


def report(P, x, r, args, commit):
    S = [a.state(x[i:i + a.n]) for a, i in zip(P.anchors, P.at)]
    wps = []
    for a, i, (t, p, v) in zip(P.anchors, P.at, S):
        w = {"id": a.a["id"], "t": P.iso(t), "pos": [round(float(q), 12) for q in p], "vel": [round(float(q), 14) for q in v], "kind": a.kind,
             **{k: a.a[k] for k in ("body", "side", "source") if k in a.a}, "generator": f"anchor_path.py@{commit}"}
        if a.kind == "flyby":
            w.update(distanceKm=round(float(a.a["distanceKm"] + x[i + 4] * a.a.get("marginKm", 0.01 * a.a["distanceKm"])), 1),
                     publishedKm=a.a["distanceKm"], marginKm=a.a.get("marginKm", 0.01 * a.a["distanceKm"]), marginS=a.a.get("marginS", 60),
                     anchorMargins=round(float(np.abs(x[i + 4:i + 6]).max()), 2))
        if a.pad:
            down, az, turn = a.launch_angles(x[i:i + 4])
            w.update(liftoff=a.a["pad"]["liftoff"], downrangeDeg=round(down, 2), azimuthDeg=round(az, 2), turnDeg=round(turn, 2))
        if a.n:
            w["speedKms"] = round(float(np.linalg.norm(x[i:i + 3])), 3)
        wps.append(w)
    arcs = []
    for i, (a, b, most) in enumerate(P.segs):
        f = np.array(x[P.seg0 + 3 * i:P.seg0 + 3 * i + 3]) * most
        m = float(np.linalg.norm(f))
        if round(m, 7) == 0:                                      # a push of 0.01 mN left out was 1,300 km by the next flyby
            continue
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
    out = {"tool": f"anchor_path.py@{commit}", "legsMissKm": whole, "met": P.meets(r) and P.most_thrust(x) < 1.02 and max(whole) < MET_KM, "settled": P.settled, "halvesMissKm": round(km, 1), "halvesMissMs": round(ms, 4),
           "mostThrustShare": round(P.most_thrust(x), 3),
           "ionSpeedMs": round(P.used(x)[0], 1), "xenonKg": round(P.used(x)[1], 2), "endKg": P.phys["mass"][-1]["kg"] if P.phys.get("mass") else None,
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
        e = {"x": x, "r": r, "ks": ks, "phys": P.phys, "cost": P.cost(r), "meetKm": P.meet(r)[0], "thrust": P.most_thrust(x), "settled": P.settled, "ms": P.used(x)[0]}
        e["ok"] = P.meets(r) and e["thrust"] < 1.02
        e["checks"] = P.check_misses(x) if e["ok"] else []
        e["path"] = P.track(x, np.linspace(P.anchors[0].t, P.anchors[-1].t, 40))[:, :3]
        log(f"  start {n + 1}: halves miss by {e['meetKm']:,.0f} km, thrust {e['thrust']:.0%} of the most, {P.used(x)[0]:,.0f} m/s, cost {e['cost']:.4g}{'' if P.settled else ' (not settled)'}"
            + "".join(f"; {q['t'][:10]} {q['missShare']:+.1%}" for q in e["checks"]))
        ends.append(e)
    if not ends:
        raise SystemExit("no first guess flies")
    # what flies first; among those, the published facts choose, then the least thrust and correction
    e = choose(ends)
    others = []
    for q in ends:
        far = apart(q, e)
        if q["ok"] and far > SAME_KM and all(abs(far - o["farthestKm"]) > 0.005 * AU_KM for o in others):
            others.append({"farthestKm": round(far), "cost": round(q["cost"], 2), "mostThrustShare": round(q["thrust"], 3), "ionSpeedMs": round(q["ms"]), "worstCheck": worst(q)})
    x, r = e["x"], e["r"]
    P.use(e["ks"])
    P.phys = e["phys"]
    # files hold whole seconds, and a flyby magnifies half a second into millions of km: settle the times, solve again
    for a, i in zip(P.anchors, P.at):
        if a.kind == "flyby":
            m = a.a.get("marginS", 60)
            a.shift = round(x[i + 5] * m) / DAY
            x[i + 5] = a.shift * DAY / m
    x, r = P.solve(x, 12, lambda *_: None, fitted=True)
    out = report(P, x, r, args, thrust_fit.git_head())
    out.update(cost=round(P.cost(r), 2), otherPaths=others)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    P.pool.shutdown()
    print(f"halves meet within {out['halvesMissKm']:,} km and {out['halvesMissMs']} m/s" + ("" if out["met"] else ": NOT A PATH"))
    print("each leg flown whole by the app's solver misses its far end by " + ", ".join(f"{q:,}" for q in out["legsMissKm"]) + " km"
          + ("" if max(out["legsMissKm"]) < MET_KM else f": NOT A PATH, the limit is {MET_KM:,.0f} km"))
    if P.segs and not out["settled"]:
        print("the thrust was still coming down when the steps ran out: not the least (more --iters)")
    if P.segs:
        print(f"ion thrust: {out['ionSpeedMs']:,} m/s in all, at most {out['mostThrustShare']:.0%} of the engine's; {out['endKg']} kg at the end")
    for o in others:
        print(f"  ANOTHER PATH FITS: up to {o['farthestKm']:,} km from this one, cost {o['cost']} (this one {out['cost']}), worst check {o['worstCheck']:.0%}")
    for w in out["waypoints"]:
        print(f"  {w['id']}: {w['t']} {w['kind']} {w.get('body', '')} {w.get('distanceKm', '')} {w.get('speedKms', '')}")
    for c in out["checks"]:
        if "km" in c:
            what, ours, key, u = f"from {c['from']}", c["oursKm"], "km", "km"
        else:
            key, u = ("ionSpeedMs", "m/s of ion thrust") if "ionSpeedMs" in c else ("xenonKg", "kg of xenon")
            what, ours = "since launch", c["ours"]
        by = f", {c['missMargins']:+.1f} margins of {c['margin']:,}" if "missMargins" in c else ""
        print(f"  {c['use']}: {c['t'][:10]} {what}: published {c[key]:,} {u}, ours {ours:,} ({c['missShare']:+.1%}{by})"
              + (": NOT REACHED, it disagrees with the anchors, the engine, or another fact" if c["use"] == "fitted" and abs(c["missMargins"]) > 1 else ""))
    for w in out["waypoints"] if P.facts else []:
        if w.get("anchorMargins", 0) > 1:
            print(f"  {w['id']}: the solution moves this anchor by {w['anchorMargins']} of its margins: a fitted fact may be wrong, or its margin too small")
    for s in out.get("against", {}).get("stretches", []):
        print(f"  {s['from']} to {s['to']}: at worst {s['worstKm']:,} km off on {s['worstOn']} (median {s['medianKm']:,}); up to {s['alongHours']} h along, {s['offKm']:,} km to the side; {s['shareOfSunDistance']:.2%} of the distance from the Sun")
    sys.exit(0 if out["met"] else 1)


if __name__ == "__main__":
    main()
