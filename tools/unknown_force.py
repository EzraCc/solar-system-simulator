#!/usr/bin/env python3
"""Look for a push that explains why a coast misses the record, before a midway fix is added.

User, 2026-12-28: "if the math says something moved it, let's account for it when/where it happens and make the physics work
rather than keep pulling it back to waypoints", for all craft, labelled an 'unknown force': a cause is named only with a source.
tools/pull_horizons.py --coast calls this for every run of midway fixes; by itself it only reports.

    tools/.venv/bin/python tools/unknown_force.py lucy                    # the midway fixes in data/flights/lucy.json
    tools/.venv/bin/python tools/unknown_force.py lucy --fix f008         # one of them
    tools/.venv/bin/python tools/unknown_force.py psp --from 2024-06-30T18:00Z --to 2024-09-30T00:00Z    # any stretch
        --file FLIGHT.json  --physical FILE  --json OUT

## What is tried

    step     one change of velocity at a time: 4 numbers
    steady   one constant push from a start to an end: 5 numbers, along one of three sets of axes:
             rtn       R away from the Sun, T along the motion, N along r x v, turning with the orbit
             inertial  fixed in space (ecliptic J2000)
             earth     E from the craft to the Earth, H = (ecliptic north) x E, V = E x H: a craft that keeps its antenna on
                       the Earth and its roll on a star near the ecliptic's pole (Canopus)

A midway fix is 6 numbers (a position and a velocity). The pushes that replace a run of fixes have fewer numbers than it, so
one fix can give way to one push, two fixes to two.

## How

1. The coast is flown forward from the record's state at its start and backward from its end, by the engine
   (engine/coastlegs.js), as the app draws it. Their misses at the record's rows are what a push has to explain.
2. The coast is cut into 60 short arcs, each started afresh from the record: the speed the record gains over each beyond our
   forces. That says when something pushed; the misses alone hardly do.
3. A 10 mm/s kick in the middle of each arc gives what a push at that date does to every row. From those, every date and every
   start and end are tried, the misses and the arcs' speeds with an equal say; the best are then fitted with the engine itself.
4. Rows and arcs are cut into 8 blocks of time. The fit sees 4 of them and never the other 4.

## When it counts (all of these)

- On the rows left out, the drawn path is within the bound, and at least half the miss is gone (SHARE).
- It is in the record itself: the speed the record gains over the short arcs it acts in is the push's to within half its size. The same rule as for a burn: one that isn't there was made up to close the path.
- It stays inside one orbit solution: never across a position jump, nor within half a day of one (a step: nor within its own
  uncertainty in time of one).
- It stays outside every planet's encounter distance (planet_encounters.py: where an error of 1,000 km in the planet's place
  pushes by more than 1e-9 m/s2). In there a planet a few km off looks like a push: Juice's first coast ends at the Moon,
  and a step of 2 m/s 40 minutes before it "explained" the whole coast.
- It doesn't undo a burn we fly there already: that burn is wrong then, and is to be fitted again (Deep Space 1's kick of
  1999-11-04, 5.8 m/s, is the step of the jump the day before; a push of 5.7 m/s the other way "explained" it).
- The craft's own ion engine is off (on for at most a tenth of it, UNDER_THRUST). A push while it runs can't be told from an error
  in our thrust or in the record's (Deep Space 1, July 2000: the record has a sideways push the engine could not have made, and
  the next orbit solution drops it).

Otherwise the answer is 'not explained', with the reason, and the midway fix stays.

## How it is flown and stored

A step is one of physical.thrust.kicks, a steady push a stretch of physical.thermal.own, both with kind "unknown force". The
engine's own axes are rtn; the other two are written as rtn steps, each at most 3 degrees of turn. The push itself, its ranges
and its evidence go in calculated.unknownForces. The ranges are what the data allow: every push in them keeps the path within
the bound and is in the record to that same half.
"""
import argparse
import copy
import datetime as dt
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import horizons_fit as hf  # noqa: E402
import planet_encounters as pe  # noqa: E402

KIND = "unknown force"
SHARE = 0.5              # a push explains a miss when this share of it goes, and when it is in the record's own speed to this share
UNDER_THRUST = 0.1       # a push isn't looked for where the craft's own (ion) engine is on for more of it than this
CLEAR_DAYS = 0.5         # kept clear of a position jump
FIX_NUMBERS = 6
NUMBERS = {"step": 4, "steady": 5}
ARCS, ROWS, BLOCKS = 60, 240, 8
KICK_MS = 0.01
TURN_DEG = 3.0
FRAMES = ("rtn", "inertial", "earth")
AXES = {"rtn": "RTN", "inertial": "XYZ", "earth": "EHV"}
D_AU_DAY = hf.AU_KM * 1000 / 86400        # 1 AU/day in m/s

FLY_JS = r"""async (a) => {
  const C = await import('/engine/coastlegs.js'), T = await import('/engine/time.js'), PF = await import('/engine/planetfixes.js');
  const toTT = (iso) => { const t = T.daysSinceJ2000(T.parseFlightDate(iso)); return t + PF.ttMinusUtcSeconds(t) / 86400; };
  const base = a.physical || {}, S = a.states.map((s) => ({ t: toTT(s.t), pos: s.pos, vel: s.vel })), n = S.length;
  const forces = (v) => {
    const p = { ...base };
    if (v.kicks && v.kicks.length) {
      const th = base.thrust || { frame: 'rtn' };
      p.thrust = { ...th, kicks: [...(th.kicks || []), ...v.kicks].sort((x, y) => (x.t < y.t ? -1 : 1)) };
    }
    if (v.own) p.thermal = { ...(base.thermal || {}), own: v.own };
    return C.coastForces({ physical: p }, { type: 'lambert', model: 'nbody' });
  };
  const F0 = forces({}), table = C.planetTable(S[0].t - 1, S[n - 1].t + 1, C.PLANET_TABLE_DAYS, true, F0.bodies);
  const run = (F, A, B) => C.integrateCoast({ ...F, t0: A.t, pos: A.pos, vel: A.vel, t1: B.t, table });
  if (a.arcs) {           // each short arc started afresh from the record: what the record gains beyond our forces
    const F = forces(a.arcs);
    return S.slice(1).map((b, i) => { const r = run(F, S[i], b), k = r.ts.length - 1; return [0, 1, 2].map((j) => b.vel[j] - r.V[k][j]); });
  }
  if (a.earth) { const buf = S.map((s) => [...C.tableBodies(table, s.t)]), k = C.COAST_BODIES.findIndex((q) => q[0] === 'Earth') * 3; return buf.map((q) => q.slice(k, k + 3)); }
  if (a.near) return S.map((s) => {   // inside a body's encounter distance: where an error of posKm in its place pushes by more than aTol
    const buf = C.tableBodies(table, s.t), u = 86400 * 86400 / (a.near.auKm * 1000);
    return table.gms.some((gm, k) => Math.hypot(...s.pos.map((x, j) => x - buf[k * 3 + j])) < Math.cbrt(2 * gm * (a.near.posKm / a.near.auKm) / (a.near.aTol * u)));
  });
  return a.variants.map((v) => {
    const F = forces(v), f = run(F, S[0], S[n - 1]), b = run(F, S[n - 1], S[0]);
    return [f, b].map((r) => S.map((s) => C.coastSample(r, s.t).pos));
  });
}"""


# ------------------------------------------------------------------ axes and pushes
def unit(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def axes(frame, pos, vel, earth):
    """The frame's three axes at each state, as rows: [n, 3, 3] in the ecliptic J2000."""
    pos, vel = np.asarray(pos, float), np.asarray(vel, float)
    if frame == "inertial":
        return np.broadcast_to(np.eye(3), (len(pos), 3, 3)).copy()
    if frame == "rtn":
        r, n = unit(pos), unit(np.cross(pos, vel))
        return np.stack([r, np.cross(n, r), n], axis=1)
    e = unit(np.asarray(earth, float) - pos)
    h = unit(np.cross([0.0, 0.0, 1.0], e))
    return np.stack([e, h, np.cross(e, h)], axis=1)


def iso(d):
    return hf.iso(d.replace(microsecond=0) + dt.timedelta(seconds=round(d.microsecond / 1e6)))


def day(t):
    """Days since J2000 (UTC) to an ISO time, to the second."""
    return iso(hf.EPOCH + dt.timedelta(days=float(t)))


class Path:
    """The record between a coast's two ends: times (days, UTC), states (AU, AU/day), and the axes along it."""

    def __init__(self, ds, pos, vel, earth):
        self.ds, self.t = ds, np.array([hf.engine_days(d) for d in ds])
        self.pos, self.vel, self.earth = (np.asarray(q, float) for q in (pos, vel, earth))

    def at(self, t):
        """Position, velocity, and the Earth at t: enough for a direction."""
        t = np.atleast_1d(t)
        return [np.stack([np.interp(t, self.t, q[:, k]) for k in range(3)], axis=1) for q in (self.pos, self.vel, self.earth)]

    def to_rtn(self, frame, a, t):
        """A push with components `a` along `frame`, in R, T, N at t."""
        p, v, e = self.at(t)
        return np.einsum("nij,nkj,k->ni", axes("rtn", p, v, e), axes(frame, p, v, e), np.asarray(a, float))

    def stretch(self, push):
        """[(t, RTN m/s^2)] of a steady push, held from each t to the next; the last is its end (zero)."""
        t0, t1 = push["t0"], push["t1"]
        cuts = [t0]
        if push["frame"] != "rtn":
            g = np.linspace(t0, t1, 400)
            p, v, e = self.at(g)
            q = np.einsum("nij,nkj->nik", axes("rtn", p, v, e), axes(push["frame"], p, v, e))
            last = 0
            for i in range(1, len(g)):
                if math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(q[last].T @ q[i]) - 1) / 2)))) > TURN_DEG:
                    cuts.append(float(g[i]))
                    last = i
        ends = cuts[1:] + [t1]
        return [(a, self.to_rtn(push["frame"], push["a"], (a + b) / 2)[0]) for a, b in zip(cuts, ends)] + [(t1, np.zeros(3))]


def without(physical):
    """`physical` with every unknown force an earlier run put in taken out again."""
    phys = copy.deepcopy(physical)
    th = phys.get("thrust")
    if th and any(q.get("kind") == KIND for q in th.get("kicks", [])):
        th["kicks"] = [q for q in th["kicks"] if q.get("kind") != KIND]
        if th.get("kickFit"):
            th["kickFit"]["count"] = sum(1 for q in th["kicks"] if "timeFrom" in q)
        if not (th["kicks"] or th.get("arcs") or th.get("rows")):
            del phys["thrust"]
    heat = phys.get("thermal")
    if heat and any(q.get("kind") == KIND for q in heat.get("own", [])):
        own = [{k: v for k, v in {**q, "accMs2": q["ownMs2"]}.items() if k not in ("kind", "ownMs2")} if q.get("ownMs2") else q
               for q in heat["own"] if q.get("kind") != KIND or q.get("ownMs2")]
        if own:
            heat["own"] = own
        else:
            del heat["own"]
        if not heat:
            del phys["thermal"]
    return phys


def add_steady(heat, pushes, path):
    """physical.thermal.own with the steady pushes added to the craft's own heat."""
    own = sorted(copy.deepcopy(heat or []), key=lambda q: q["t"])
    was = lambda t: np.array(next((q["accMs2"] for q in reversed(own) if q["t"] <= t), own[0]["accMs2"] if own else [0.0, 0.0, 0.0]), float)  # noqa: E731
    mine = [[(day(t), a) for t, a in path.stretch(p)] for p in pushes]
    extra = lambda t: sum((next((a for s, a in reversed(m) if s <= t), np.zeros(3)) for m in mine), np.zeros(3))  # noqa: E731
    first = min([m[0][0] for m in mine] + [q["t"] for q in own])
    times = sorted({s for m in mine for s, _ in m} | {q["t"] for q in own})
    held = {q["t"]: q for q in own}
    out = []
    if first not in held:       # the engine holds the first value back in time
        out.append({"t": iso(hf.utc(first) - dt.timedelta(days=1)), "accMs2": [float(x) for x in was(first)], "kind": KIND})
    for t in times:
        push = extra(t)
        row = {**held.get(t, {}), "t": t, "accMs2": [float(f"{x:.6g}") for x in was(t) + push]}
        if t not in held:
            row["kind"] = KIND
        elif push.any() and held[t].get("kind") != KIND:       # an earlier push's row already keeps the craft's own
            row.update(kind=KIND, ownMs2=[float(x) for x in was(t)])
        out.append(row)
    return out


def kick_of(p, path):
    return {"t": day(p["t0"]), "dvMs": [round(float(x), 6) for x in path.to_rtn(p["frame"], p["a"], p["t0"])[0]], "kind": KIND, "timeFrom": "residuals"}


def add(physical, pushes, path, extra=None):
    """`physical` with the pushes in it, as the engine flies them. extra: more keys for each step's kick."""
    phys = copy.deepcopy(physical)
    steps, steady = [p for p in pushes if p["form"] == "step"], [p for p in pushes if p["form"] == "steady"]
    if steps:
        th = phys.setdefault("thrust", {"frame": "rtn"})
        th["kicks"] = sorted(th.get("kicks", []) + [{**kick_of(p, path), **(extra or {})} for p in steps], key=lambda q: q["t"])
    if steady:
        heat = phys.setdefault("thermal", {})
        heat["own"] = add_steady(heat.get("own"), steady, path)
    return phys


# ------------------------------------------------------------------ the search
class Coast:
    """One coast that misses: the record's rows between its ends, and the engine to fly it with pushes."""

    def __init__(self, page, physical, ds, pos, vel, bounds, jumps=(), enc_km=None, frames=FRAMES):
        """ds, pos, vel: the record from the coast's first state to its last (UTC datetimes, AU, AU/day).
        jumps: [(from, to, km, m/s)] JD UTC. enc_km: the distance to a flown-by body at each row, inf elsewhere."""
        self.page, self.phys, self.bounds, self.frames = page, physical, bounds, frames
        n = len(ds)
        keep = sorted({int(round(x)) for x in np.linspace(0, n - 1, min(n, ROWS))})
        ds, pos, vel = [ds[i] for i in keep], np.asarray(pos, float)[keep], np.asarray(vel, float)[keep]
        self.enc = None if enc_km is None else np.asarray(enc_km, float)[keep]
        self.states = [{"t": hf.iso(d), "pos": [float(x) for x in p], "vel": [float(x) for x in v]} for d, p, v in zip(ds, pos, vel)]
        self.path = Path(ds, pos, vel, self.js(earth=True))
        self.t = self.path.t
        self.a, self.b = float(self.t[0]), float(self.t[-1])
        u = (self.t - self.a) / (self.b - self.a)
        self.w = u * u * (3 - 2 * u)                      # how the app blends the two arcs
        block = np.minimum((u * BLOCKS).astype(int), BLOCKS - 1)
        inner = (u > 0) & (u < 1)
        self.seen, self.left = inner & (block % 2 == 0), inner & (block % 2 == 1)
        v = vel * hf.AU_KM / 86400
        speed = np.linalg.norm(v, axis=1)
        along = v / speed[:, None]
        cross = unit(np.cross(pos, vel))
        self.turn = np.stack([along, np.cross(along, cross), cross], axis=1)       # along, in the plane, out of it
        self.size = np.stack([bounds.timing_s * speed, np.full(len(ds), bounds.shape_km), np.full(len(ds), bounds.shape_km)], axis=1)
        if bounds.mode != "event":
            tight = np.minimum(np.maximum(bounds.rel_pos * np.linalg.norm(pos, axis=1) * hf.AU_KM, bounds.floor_km), bounds.timing_s * speed)
            self.size = np.repeat(tight[:, None], 3, axis=1)
        if self.enc is not None:
            near = np.isfinite(self.enc)
            self.size[near] = np.minimum(self.size[near], np.maximum(bounds.enc_frac * self.enc[near], bounds.enc_floor_km)[:, None])
        # the orbit solutions between jumps: a push stays inside one
        ends, at = [], lambda j: j - hf.J2000_JD
        lo = self.a
        for q in sorted(jumps):
            if at(q[1]) + CLEAR_DAYS <= self.a or at(q[0]) - CLEAR_DAYS >= self.b:
                continue
            ends.append((lo, at(q[0]) - CLEAR_DAYS))
            lo = max(lo, at(q[1]) + CLEAR_DAYS)
        # and outside every planet's encounter distance: in there an error in the planet's own place looks like a push
        near, i = self.js(near={"posKm": pe.POS_KM, "aTol": pe.A_TOL, "auKm": hf.AU_KM}), 0
        self.close = []
        while i < len(near):
            j = i
            while near[i] and j + 1 < len(near) and near[j + 1]:
                j += 1
            if near[i]:
                self.close.append((float(self.t[max(i - 1, 0)]) if i else -math.inf, float(self.t[j + 1]) if j + 1 < len(near) else math.inf))
            i = j + 1
        self.windows = [(x, y) for x, y in ends + [(lo, self.b)] if y > x]
        for c0, c1 in self.close:
            self.windows = [(x, y) for w0, w1 in self.windows for x, y in ((w0, min(w1, c0)), (max(w0, c1), w1)) if y > x]
        # those just outside too: a coast often starts right after one
        self.jumps = [(at(q[0]), at(q[1])) for q in jumps if self.a - CLEAR_DAYS < at(q[1]) and at(q[0]) < self.b + CLEAR_DAYS]

    # ---- the engine
    def js(self, states=None, **kw):
        return self.page.evaluate(FLY_JS, {"physical": self.phys, "states": states or self.states, **kw})

    def variant(self, pushes):
        steady = [p for p in pushes if p["form"] == "steady"]
        out = {"kicks": [kick_of(p, self.path) for p in pushes if p["form"] == "step"]}
        if steady:
            out["own"] = add_steady((self.phys.get("thermal") or {}).get("own"), steady, self.path)
        return out

    def misses(self, variants):
        """[v, 2, n, 3]: record minus the forward and the backward arc, in shares of the bound (along, in plane, out of plane)."""
        r = np.array(self.js(variants=variants), float)
        d = (self.path.pos - r) * hf.AU_KM
        return np.einsum("nij,vfnj->vfni", self.turn, d) / self.size

    def of_bound(self, m):
        """The drawn path's share of the bound at each row, from misses [..., 2, n, 3]."""
        e = (1 - self.w)[:, None] * m[..., 0, :, :] + self.w[:, None] * m[..., 1, :, :]
        if self.bounds.mode != "event":
            return np.linalg.norm(e, axis=-1)
        out = np.maximum(np.abs(e[..., 0]), np.hypot(e[..., 1], e[..., 2]))
        return out if self.enc is None else np.where(np.isfinite(self.enc), np.linalg.norm(e, axis=-1), out)

    def km(self, m):
        e = (1 - self.w)[:, None] * m[0] + self.w[:, None] * m[1]
        return np.linalg.norm(e * self.size, axis=1)

    def rows(self, m, which):
        """Misses [..., 2, n, 3] -> [..., k], each arc weighted as it is drawn."""
        w = np.stack([1 - self.w, self.w])[:, :, None]
        q = (m * w)[..., which, :]
        return q.reshape(*q.shape[:-3], -1)

    # ---- what a push at each date does
    def learn(self):
        """The record's own speed gains over the short arcs, and what a kick in the middle of each does to every row."""
        if hasattr(self, "nodes"):
            return
        ix = sorted({int(round(x)) for x in np.linspace(0, len(self.t) - 1, min(ARCS, len(self.t) - 1) + 1)})
        self.arc0, self.arc1 = self.t[ix[:-1]], self.t[ix[1:]]
        self.gain = np.array(self.js(states=[self.states[i] for i in ix], arcs={}), float) * D_AU_DAY       # m/s, ecliptic
        # an arc with a jump in it shows the jump's step
        self.good = np.array([not any(x < z and w < y for w, z in self.jumps + self.close) for x, y in zip(self.arc0, self.arc1)])
        self.nodes = (self.arc0 + self.arc1) / 2
        block = np.minimum(((self.nodes - self.a) / (self.b - self.a) * BLOCKS).astype(int), BLOCKS - 1)
        self.fitted = self.good & (block % 2 == 0)
        n = len(self.nodes)
        variants = [{}] + [{"kicks": [{"t": day(s), "dvMs": [KICK_MS if k == j else 0.0 for k in range(3)]}]} for s in self.nodes for j in range(3)]
        m = np.concatenate([self.misses(variants[i:i + 31]) for i in range(0, len(variants), 31)])
        g = (m[0] - m[1:]) / KICK_MS                      # what the kick takes off the miss, per m/s
        effect = g.reshape(n, 3, *g.shape[1:])            # arc, RTN axis, way flown, row, component
        p, v, e = self.path.at(self.nodes)
        rtn = axes("rtn", p, v, e)
        self.axes = {f: axes(f, p, v, e) for f in FRAMES}
        self.in_frame = {f: np.einsum("nij,nkj,ni...->nk...", rtn, self.axes[f], effect) for f in FRAMES}
        y = self.rows(m[0], self.seen)
        self.weight = math.sqrt((y @ y) / max(float(np.sum(self.gain[self.fitted] ** 2)), 1e-30))       # an equal say

    def acts(self, p):
        """Over each arc: seconds of a steady push, or 1 where a step is."""
        if p["form"] == "step":
            return ((self.arc0 <= p["t0"]) & (p["t0"] < self.arc1)).astype(float)
        return np.maximum(0, np.minimum(self.arc1, p["t1"]) - np.maximum(self.arc0, p["t0"])) * 86400

    def unexplained(self, pushes):
        """The arcs' speed gains with the pushes' own taken off, m/s."""
        self.learn()
        return self.gain - sum((self.acts(p)[:, None] * np.einsum("nkj,k->nj", self.axes[p["frame"]], p["a"]) for p in pushes), np.zeros_like(self.gain))

    def residual(self, m, pushes):
        """What the fit makes small: the misses on the rows it sees, and the speeds of the arcs it sees."""
        return np.concatenate([self.rows(m, self.seen), self.weight * self.unexplained(pushes)[self.fitted].ravel()])

    def guesses(self, m0, others, form, frame):
        """[(cost, i, j, a, missing)] best first: every arc, or every first and last arc, with the best push for it."""
        y, g = self.rows(m0, self.seen), self.rows(self.in_frame[frame], self.seen)
        left = np.einsum("nkj,nj->nk", self.axes[frame], self.unexplained(others))
        long, on, n = (self.arc1 - self.arc0) * 86400, self.fitted, len(self.nodes)
        win = [next((k for k, (x, z) in enumerate(self.windows) if x <= s <= z), -1) for s in self.nodes]
        if form == "step":
            g, h, picks = g, np.ones(n), [(i, i) for i in range(n) if win[i] >= 0]
        else:
            g, h = g * long[:, None, None], long
            picks = [(i, j) for i in range(n) for j in range(i + 1, n) if win[i] >= 0 and win[i] == win[j]]
        sums = lambda x: np.concatenate([np.zeros((1, *x.shape[1:])), np.cumsum(x, axis=0)])  # noqa: E731
        w2 = self.weight ** 2
        G, Gy = sums(g), sums(g @ y)
        hh, hl = sums((h * h * on)[:, None]) * w2, sums(left * (h * on)[:, None]) * w2
        all_h, all_l = sums((h * self.good)[:, None]), sums(left * self.good[:, None])
        total = y @ y + w2 * float(np.sum(left[on] ** 2))
        out = []
        for i, j in picks:
            q = G[j + 1] - G[i]
            A = q @ q.T + (hh[j + 1] - hh[i]) * np.eye(3)
            r = Gy[j + 1] - Gy[i] + hl[j + 1] - hl[i]
            a = np.linalg.solve(A + 1e-12 * np.trace(A) * np.eye(3), r)
            gave = a * (all_h[j + 1] - all_h[i])
            size = np.linalg.norm(gave)
            out.append((float(total - r @ a), i, j, a, float(np.linalg.norm(all_l[j + 1] - all_l[i] - gave) / size) if size > 0 else 1.0))
        return sorted(out, key=lambda q: q[0])

    def clip(self, p):
        """The push with its times inside the orbit solution it began in, or None if nothing is left of it."""
        w = p["win"]
        q = {**p, "t0": min(max(p["t0"], w[0]), w[1]), "t1": min(max(p["t1"], w[0]), w[1])}
        if q["form"] == "step":
            q["t1"] = q["t0"]
            return q
        return q if q["t1"] - q["t0"] > 0.02 * (self.b - self.a) else None

    def refine(self, pushes, steps=12):
        """All pushes together, by least squares with the engine itself (Levenberg-Marquardt), on the rows fitted."""
        span = self.b - self.a
        def pack(ps):
            return np.concatenate([[p["t0"]] + ([p["t1"]] if p["form"] == "steady" else []) + list(p["a"]) for p in ps])
        def unpack(x):
            out, k = [], 0
            for p in pushes:
                n = NUMBERS[p["form"]]
                y = x[k:k + n]
                k += n
                out.append(self.clip({**p, "t0": y[0], "t1": y[1] if n == 5 else y[0], "a": np.array(y[-3:])}))
            return out
        size = np.concatenate([[span * 0.01] * (NUMBERS[p["form"]] - 3) + [max(np.linalg.norm(p["a"]), 1e-12) * 0.05] * 3 for p in pushes])
        x, lam = pack(pushes), 1e-3
        r = self.residual(self.misses([self.variant(pushes)])[0], pushes)
        for _ in range(steps):
            tries = []
            for k in range(len(x)):                # a time at its limit is moved the other way
                for s in (1, -1):
                    y = x.copy()
                    y[k] += s * size[k]
                    u = unpack(y)
                    if None not in u and abs(pack(u)[k] - x[k]) > 0.5 * size[k]:
                        tries.append((k, pack(u), u))
                        break
            m = [self.residual(q, u) for q, (_, _, u) in zip(self.misses([self.variant(u) for _, _, u in tries]), tries)]
            J = np.zeros((len(r), len(x)))
            for (k, y, _), q in zip(tries, m):
                J[:, k] = (q - r) / ((y[k] - x[k]) / size[k])
            H, g, better = J.T @ J, J.T @ r, False
            for _ in range(6):
                dx = -np.linalg.solve(H + lam * np.diag(np.maximum(np.diag(H), 1e-12)), g) * size
                u = unpack(x + dx)
                if None not in u:
                    q = self.residual(self.misses([self.variant(u)])[0], u)
                    if q @ q < r @ r:
                        better = (r @ r - q @ q) > 1e-4 * (r @ r)
                        x, r, lam = pack(u), q, lam / 5
                        break
                lam *= 6
            if not better:
                break
        return unpack(x)

    # ---- is it real
    def missing(self, pushes):
        """For each push, the share of it that the record's own speed doesn't show: 0 when it is all there, 1 when none is."""
        out = []
        for k, p in enumerate(pushes):
            left, on = self.unexplained([q for i, q in enumerate(pushes) if i != k]), self.acts(p)
            use = (on > 0) & self.good
            gave = np.asarray(p["a"]) * on[use].sum()
            seen = np.einsum("nkj,nj->k", self.axes[p["frame"]][use], left[use])          # along the push's own axes
            out.append(float(np.linalg.norm(seen - gave) / np.linalg.norm(gave)) if use.any() and np.any(gave) else 1.0)
        return out

    def ranges(self, pushes, k):
        """The times, and the size and direction, that would do as well: every push of this form that keeps the drawn path
        within the bound and is in the record, with the others as they are."""
        p, others = pushes[k], [q for i, q in enumerate(pushes) if i != k]
        m0 = self.misses([self.variant(others)])[0]
        inner, long = self.seen | self.left, (self.arc1 - self.arc0) * 86400
        G = self.in_frame[p["frame"]] * (1 if p["form"] == "step" else long.reshape(-1, 1, 1, 1, 1))
        ok = [(p["t0"], p["t1"], np.asarray(p["a"]))]
        for _, i, j, a, missing in self.guesses(m0, others, p["form"], p["frame"]):
            if missing <= SHARE and self.of_bound(m0 - np.einsum("k,k...->...", a, G[i:j + 1].sum(axis=0)))[inner].max() <= 1:
                step = p["form"] == "step"                 # a step anywhere in its arc
                ok.append((self.arc0[i], self.arc1[j], a) if not step else (self.arc0[i], self.arc0[i], a))
                if step:
                    ok.append((self.arc1[i], self.arc1[i], a))
        return {"start": [min(q[0] for q in ok), max(q[0] for q in ok)], "end": [min(q[1] for q in ok), max(q[1] for q in ok)],
                "size": [min(np.linalg.norm(q[2]) for q in ok), max(np.linalg.norm(q[2]) for q in ok)],
                "plusMinus": np.max([np.abs(q[2] - p["a"]) for q in ok], axis=0)}

    # ---- the answer
    def explain(self, most):
        """Up to `most` numbers' worth of pushes that explain the miss. {"explained", "pushes", "why", "before", "after", ...}."""
        m0 = self.misses([{}])[0]
        inner = self.seen | self.left
        rms = lambda m: float(np.sqrt(np.mean(self.of_bound(m)[self.left] ** 2)))  # noqa: E731
        base = {"from": self.states[0]["t"], "to": self.states[-1]["t"], "ofBoundBefore": round(float(self.of_bound(m0)[inner].max()), 3),
                "missKmBefore": round(float(self.km(m0)[inner].max()), 1), "tried": []}
        if self.seen.sum() < 8 or self.left.sum() < 8:
            return {**base, "explained": False, "pushes": [], "why": "too few rows of the record to fit some and test on others"}
        self.learn()
        have, found, best = [], None, None
        while found is None:
            room = most - sum(NUMBERS[p["form"]] for p in have)
            m = self.misses([self.variant(have)])[0]
            tries = []
            for form in ("step", "steady"):
                if NUMBERS[form] > room:
                    continue
                for frame in ("rtn",) if form == "step" else self.frames:
                    g = self.guesses(m, have, form, frame)
                    if not g:
                        continue
                    picks = [g[0]] + [q for q in g[1:] if q[4] <= SHARE and q is not g[0]][:1]       # and the best that is in the record
                    done = []
                    for _, i, j, a, _ in picks:
                        w = next(w for w in self.windows if w[0] <= self.nodes[i] <= w[1])
                        ends = (self.nodes[i], self.nodes[i]) if form == "step" else (self.arc0[i], self.arc1[j])
                        p = self.clip({"form": form, "frame": frame, "t0": float(ends[0]), "t1": float(ends[1]), "a": a, "win": w})
                        ps = self.refine(have + [p]) if p else None
                        if ps:
                            q = self.misses([self.variant(ps)])[0]
                            r = self.residual(q, ps)
                            done.append((float(r @ r), ps, q))
                    if done:
                        tries.append(min(done, key=lambda q: q[0]))
            if not tries:
                break
            judged = []
            for cost, ps, q in tries:
                hidden = self.missing(ps)
                t = {"numbers": sum(NUMBERS[p["form"]] for p in ps), "ofBound": float(self.of_bound(q)[self.left].max()),
                     "cut": 1 - rms(q) / max(rms(m0), 1e-12), "notInRecord": max(hidden), "cost": cost, "pushes": ps, "m": q}
                t["why"] = self.against(t)
                judged.append(t)
                base["tried"].append({"pushes": [f"{p['form']} {p['frame']}" for p in ps], "ofBound": round(t["ofBound"], 3),
                                      "cut": round(t["cut"], 3), "notInRecord": round(t["notInRecord"], 2), "why": t["why"]})
            good = [t for t in judged if not t["why"]]
            if good:
                few = min(t["numbers"] for t in good)       # fewest numbers; among equals the closest, rtn unless another is clearly so
                good = [t for t in good if t["numbers"] == few]
                low = min(t["cost"] for t in good)
                found = next((t for t in good if t["pushes"][-1]["frame"] == "rtn" and t["cost"] <= 1.5 * low), min(good, key=lambda t: t["cost"]))
                break
            t = min(judged, key=lambda t: t["cost"])
            best = t if best is None or t["cost"] < best["cost"] else best
            was = self.residual(m, have)
            if t["cost"] > 0.9 * float(was @ was):
                break                                        # one more push changes nothing
            have = t["pushes"]
        if found is None:
            why = "no place for a push between the record's position jumps and the planets it passes" if best is None else \
                f"the best ({', '.join(p['form'] for p in best['pushes'])}): {best['why']}"
            return {**base, "explained": False, "pushes": [], "why": why}
        found["ranges"] = [self.ranges(found["pushes"], k) for k in range(len(found["pushes"]))]
        bad = [k for k, p in enumerate(found["pushes"]) if p["form"] == "step" and any(
            x - CLEAR_DAYS <= found["ranges"][k]["start"][1] and found["ranges"][k]["start"][0] <= z + CLEAR_DAYS for x, z in self.jumps)]
        if bad:
            return {**base, "explained": False, "pushes": [], "why": "the step can't be told from a position jump of the record: the times that fit reach one"}
        for p, r in zip(found["pushes"], found["ranges"]):
            if q := self.undoes(p, r):
                return {**base, "explained": False, "pushes": [], "why": f"it undoes our own burn of {q['t']} ({math.hypot(*q['dvMs']):.3g} m/s): fit that burn again"}
        hidden = self.missing(found["pushes"])
        all_rows = self.of_bound(found["m"])[inner]
        out = {**base, "explained": True, "numbers": found["numbers"], "ofBoundAfter": round(float(all_rows.max()), 3),
               "missKmAfter": round(float(self.km(found["m"])[inner].max()), 1), "ofBoundLeftOut": round(found["ofBound"], 3), "cut": round(found["cut"], 3),
               "pushes": found["pushes"], "why": ""}
        out["records"] = [self.record(p, r, h) for p, r, h in zip(found["pushes"], found["ranges"], hidden)]
        return out

    def undoes(self, p, r):
        """A kick already in physical.thrust, within a day of the times that fit a step, that the step takes back at least half of."""
        if p["form"] != "step":
            return None
        for q in (self.phys.get("thrust") or {}).get("kicks", []):
            t, was = hf.engine_days(hf.utc(q["t"])), np.array(q["dvMs"], float)
            if r["start"][0] - 1 <= t <= r["start"][1] + 1 and np.linalg.norm(was + self.path.to_rtn(p["frame"], p["a"], p["t0"])[0]) <= SHARE * np.linalg.norm(was):
                return q
        return None

    def under_thrust(self, t0, t1):
        """The share of t0..t1 in which physical.thrust's engine is on."""
        th = self.phys.get("thrust") or {}
        spans = [iv for a in th.get("arcs", []) for iv in a["on"]] + [r[:2] for r in th.get("rows", [])]
        d = lambda x: hf.engine_days(hf.utc(x))  # noqa: E731
        return sum(max(0.0, min(t1, d(b)) - max(t0, d(a))) for a, b in spans) / (t1 - t0)

    def against(self, t):
        if t["ofBound"] > 1:
            return f"on the rows left out it is still {t['ofBound']:.2f} of the bound"
        if t["cut"] < SHARE:
            return f"it takes away {100 * t['cut']:.0f}% of the miss on the rows left out"
        if t["notInRecord"] > SHARE:
            return f"it isn't in the record's own speed ({100 * t['notInRecord']:.0f}% of it is missing there)"
        # a step has no length: the day before and after it
        on = max(self.under_thrust(*((p["t0"], p["t1"]) if p["form"] == "steady" else (p["t0"] - 1, p["t1"] + 1))) for p in t["pushes"])
        if on > UNDER_THRUST:
            return f"the craft's own engine is on for {100 * on:.0f}% of it, so it may be an error in the thrust"
        return ""

    def record(self, p, r, hidden):
        """The push as data (calculated.unknownForces)."""
        step, a = p["form"] == "step", np.asarray(p["a"], float)
        num = lambda x: float(f"{x:.4g}")  # noqa: E731
        out = {"kind": KIND, "form": p["form"], "axes": p["frame"]}
        if step:
            out |= {"t": day(p["t0"]), "tRange": [day(x) for x in r["start"]], "dvMs": [num(x) for x in a]}
        else:
            slack = 0.03 * (self.b - self.a)
            out |= {"from": day(p["t0"]), "to": day(p["t1"]), "fromRange": [day(x) for x in r["start"]], "toRange": [day(x) for x in r["end"]],
                    "accMs2": [num(x) for x in a], "gaveMs": num(np.linalg.norm(a) * (p["t1"] - p["t0"]) * 86400)}
            if p["t0"] <= p["win"][0] + slack:
                out["mayStartEarlier"] = True             # it began at the coast's start, or at a jump: the data can't say since when
            if p["t1"] >= p["win"][1] - slack:
                out["mayEndLater"] = True
        size = "sizeMs" if step else "sizeMs2"
        return {**out, size: num(np.linalg.norm(a)), size + "Range": [num(x) for x in r["size"]],
                "plusMinus": [num(x) for x in r["plusMinus"]], "inRecord": round(1 - hidden, 2), "cause": "not known"}


def say(r):
    """One push in words."""
    names = AXES[r["axes"]]
    vec = r["dvMs"] if r["form"] == "step" else r["accMs2"]
    parts = " ".join(f"{n} {x:+.3g}" for n, x in zip(names, vec))
    if r["form"] == "step":
        return f"step {r['t']} ({r['tRange'][0][:10]} .. {r['tRange'][1][:10]}): {r['sizeMs']:.3g} m/s ({parts}); {100 * r['inRecord']:.0f}% seen in the record"
    return (f"steady {r['from'][:16]} .. {r['to'][:16]} (start {r['fromRange'][0][:10]} .. {r['fromRange'][1][:10]}, end {r['toRange'][0][:10]} .. "
            f"{r['toRange'][1][:10]}): {r['sizeMs2']:.3g} m/s2, {r['axes']} ({parts}), {r['gaveMs']:.3g} m/s in all; {100 * r['inRecord']:.0f}% seen in the record")


# ------------------------------------------------------------------ a flight file's midway fixes
def runs(flight):
    """[[fix ids: the event before, the midway fixes, the event after]] of each run of midway fixes joined by coasts."""
    midway = {p["fix"] for p in (flight.get("calculated") or {}).get("provisional") or []}
    legs = [(g["fromBody"].get("fix"), g["toBody"].get("fix")) for g in flight["legs"] if g.get("model") == "nbody"]
    out = []
    for a, b in legs:
        if out and out[-1][-1] == a and a in midway:
            out[-1].append(b)
        elif b in midway:
            out.append([a, b])
    return out


def sub_runs(n):
    """Which of a run's n midway fixes to replace together: all of them first, then fewer; each as (first, last), 0-based."""
    return [(i, i + k - 1) for k in range(n, 0, -1) for i in range(n - k + 1)]


def replace_run(n, attempt):
    """Try to replace a run's n midway fixes by pushes, the longest stretches first. attempt(i, j, lo, hi) -> an explain() answer for
    the coast without fixes i..j, from fix lo to fix hi: the nearest still in place (-1 and n: the events at the run's ends). One
    replaced lengthens its neighbours' coasts, so they are tried again. Returns ([(i, j, answer)] accepted, [answers for the
    single fixes left])."""
    gone, good, left, tried, again = [False] * n, [], {}, set(), True
    while again:
        again = False
        for i, j in sub_runs(n):
            if any(gone[i:j + 1]):
                continue
            lo, hi = max((k for k in range(i) if not gone[k]), default=-1), min((k for k in range(j + 1, n) if not gone[k]), default=n)
            if (i, j, lo, hi) in tried:
                continue
            tried.add((i, j, lo, hi))
            r = attempt(i, j, lo, hi)
            if r["explained"]:
                gone[i:j + 1] = [True] * (j - i + 1)
                good.append((i, j, r))
                again = True
            elif i == j:
                left[i] = r
    return sorted(good, key=lambda q: q[0]), [left[k] for k in sorted(left) if not gone[k]]


def main():
    import clean_record as cr
    import coast_kicks as ck
    import fit_horizons_path as h1
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight")
    ap.add_argument("--file", help="the flight file (default data/flights/<flight>.json)")
    ap.add_argument("--physical", metavar="FILE", help="the craft's forces from here instead (a `physical` block, or a file with one)")
    ap.add_argument("--fix", action="append", help="only the run of midway fixes with this one in it (repeatable)")
    ap.add_argument("--from", dest="start", help="with --to: this stretch of the record, instead of the file's midway fixes")
    ap.add_argument("--to", dest="stop")
    ap.add_argument("--step", default="6 h", help="the record's rows (default 6 h)")
    ap.add_argument("--fixes", type=int, default=1, help="with --from: how many midway fixes the stretch would take (the pushes get fewer numbers)")
    ap.add_argument("--json")
    a = ap.parse_args()
    path = a.file or os.path.join(ROOT, "data", "flights", a.flight + ".json")
    with open(path, encoding="utf-8") as f:
        flight = json.load(f)
    phys = flight.get("physical") or {}
    if a.physical:
        with open(a.physical, encoding="utf-8") as f:
            phys = json.load(f)
        phys = phys.get("physical", phys)
    phys = without(phys)
    if phys.get("smallBodies"):
        h1.SMALL_BODY_FIXES = "/data/bodies/small_body_fixes.json"
    bounds, jumps = hf.Bounds(mode="event"), cr.jumps(a.flight)
    pull = cr.record_pull(a.flight, "0")
    report = []
    with ck.Engine() as eng:
        def look(A, B, fixes, name):
            """A, B: (time, pos, vel) at the coast's ends. A push found is flown from then on."""
            nonlocal phys
            # rows on the grid the placement uses, from 12:00 UTC
            g = A[0].replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(hours=12)
            pull.fetch(g, B[0], a.step)
            ds, _, pos, vel = pull.arrays(since=A[0], until=B[0])
            rows = [(d, p, v) for d, p, v in zip(ds, pos, vel) if A[0] < d < B[0]]
            c = Coast(eng.page, phys, [A[0]] + [r[0] for r in rows] + [B[0]], [A[1]] + [r[1] for r in rows] + [B[1]],
                      [A[2]] + [r[2] for r in rows] + [B[2]], bounds, jumps)
            r = c.explain(FIX_NUMBERS * fixes - 1)
            r["fixes"] = name
            print(f"{a.flight} {'+'.join(name) or 'stretch'}  {r['from'][:16]} .. {r['to'][:16]}: misses by {r['missKmBefore']:,.0f} km, "
                  f"{r['ofBoundBefore']:.2f} of the bound", end="")
            if r["explained"]:
                print(f" -> {r['missKmAfter']:,.0f} km, {r['ofBoundAfter']:.2f} ({r['ofBoundLeftOut']:.2f} on the rows left out, {100 * r['cut']:.0f}% of the miss gone)")
                for q in r["records"]:
                    print("    " + say(q))
            else:
                print(f": not explained. {r['why']}")
            sys.stdout.flush()
            if r["explained"]:
                phys = add(phys, r["pushes"], c.path)
            report.append({k: v for k, v in r.items() if k != "pushes"})
            return r

        if a.start:
            ends = []
            for t in (a.start, a.stop):
                d = hf.utc(t)
                pull.fetch(d, d + dt.timedelta(minutes=1), "1 m")
                ends.append((d, *pull.rows[round((d - hf.EPOCH).total_seconds() * 1000)][2:]))
            look(*ends, a.fixes, [])
        else:
            fix = {f["id"]: f for f in hf.unpack_fixes(flight)}
            state = lambda f: (hf.utc(fix[f]["t"]), fix[f]["pos"], fix[f]["vel"])  # noqa: E731
            for run in runs(flight):
                if a.fix and not set(a.fix) & set(run[1:-1]):
                    continue
                replace_run(len(run) - 2, lambda i, j, lo, hi: look(state(run[lo + 1]), state(run[hi + 1]), j - i + 1, run[i + 1:j + 2]))  # noqa: B023
        if eng.errors:
            raise RuntimeError("engine page errors: " + "; ".join(eng.errors))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"flight": a.flight, "engine": hf.engine_version(), "coasts": report}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
