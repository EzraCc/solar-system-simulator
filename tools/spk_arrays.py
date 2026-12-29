#!/usr/bin/env python3
"""SPICE trajectory files as numpy arrays: the raw rows of type 13 files and
fast evaluation at many times, for the Horizons data check. Planets: type 2 (moons: 2 and 3).
Craft: type 1 (integrator records), 5 (two-body arcs between rows), 9 (Lagrange), 13 and 19 (Hermite).

tools/spk_type13.py reads the file structure; this adds nothing to the
format, only speed and access to the stored rows. Times are seconds past
J2000 TDB, km and km/s, equatorial J2000 (NAIF SPK Required Reading). Types 1 and 2 in the older DE-118 frame are turned to J2000.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from spk_type13 import SPK  # noqa: E402


def words(spk, a, b):
    """1-based inclusive double-precision addresses, as an array."""
    return np.frombuffer(spk.data, spk.order + "f8", b - a + 1, (a - 1) * 8).astype(float)


def turned(axis, arcsec):
    """Matrix giving a vector's components in axes turned by the angle about axis 2 (y) or 3 (z): SPICE's [angle]_axis."""
    c, s = np.cos(np.radians(arcsec / 3600)), np.sin(np.radians(arcsec / 3600))
    return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]] if axis == 3 else [[c, 0, -s], [0, 1, 0], [s, 0, c]])


# Frame 4, DE-118 (JPL's planet files of the 1980s, equator of B1950), from J2000: three turns to B1950, then one to DE-118's
# own equinox. As in NAIF's toolkit, pxform("J2000", "DE-118"), to rounding (check_horizons_data.py compares)
J2000_TO_DE118 = turned(3, 0.53155) @ turned(3, 1152.84248596724) @ turned(2, -1002.26108439117) @ turned(3, 1153.04066200330)
J2000_FRAME, DE118_FRAME = 1, 4


class RawTrack:
    """One craft's path in one file: its nodes and the file's own interpolation.

    Nodes t, x [n,6] are the stored rows (types 5, 9, 13, 19) or the ends of the integrator's records (type 1). Where two
    pieces meet, x is the later piece's state and seam (km) how far the earlier piece's is from it: a position jump
    read straight off the file; atOnce (s) is the half-length of a burn that explains it (burn_at_once). A craft given relative to more than one centre is put relative to the Sun with
    `planets` and the small bodies in the file; one centre stays as it is.
    """

    def __init__(self, path, target, planets=None):
        spk = SPK(path)
        segs = [s for s in spk.segments if s["target"] == target and s["et1"] > s["et0"]]
        if not segs:
            raise SystemExit(f"spk_arrays: {path} has no segment for {target}")
        segs.sort(key=lambda s: s["et0"])
        centres = {s["centre"] for s in segs}
        one = len(centres) == 1 and segs[0]["centre"] in (10, 399)
        self.centre = segs[0]["centre"] if one else 10
        self.shift = None if one else Centres(spk, planets)     # anything else is put relative to the Sun
        self.types = sorted({s["type"] for s in segs})
        self.plain = self.types == [13] and self.shift is None      # one table format, one centre: no conversion needed
        self.segs = []          # (epochs, states [n,6], window[, evaluator]), by start time
        self.pieces = []        # (start, end, centre, evaluate(et))
        for s in segs:
            if s["type"] not in (1, 5, 9, 13, 19) or s["frame"] not in ((J2000_FRAME, DE118_FRAME) if s["type"] == 1 else (J2000_FRAME,)):
                raise SystemExit(f"spk_arrays: {path}: segment type {s['type']}, frame {s['frame']}")
            {1: self._records, 5: self._arcs, 9: self._rows, 13: self._rows, 19: self._packed}[s["type"]](spk, s)
        self.start = np.array([p[0] for p in self.pieces])
        self.stop = np.array([p[1] for p in self.pieces])
        if self.plain:
            t = np.concatenate([s[0] for s in self.segs])
            x = np.concatenate([s[1] for s in self.segs])
            self.t, first = np.unique(t, return_index=True)     # segments share their end rows
            self.x, self.seam, self.atOnce = x[first], np.zeros(len(self.t)), np.zeros(len(self.t))
            self.exact = np.zeros(len(self.t), bool)
            return
        t, x, end, exact = [], [], [], []
        for a, b, centre, f, nodes in self.pieces:
            n = nodes[(nodes > a) & (nodes < b)]
            n = np.concatenate([[a], n, [b]])
            right, left = f(n, True), f(n, False)
            t.append(n)
            exact.append(np.full(len(n), f.__name__ == "record"))
            x.append(self._sun(centre, n, right))
            end.append(self._sun(centre, n, left))
        t, x, end = np.concatenate(t), np.concatenate(x), np.concatenate(end)
        last = np.append(np.diff(t) > 0, True)                  # the later piece's state where two meet
        self.t, self.x = t[last], x[last]
        self.exact = np.concatenate(exact)[last]                # from here on the path is an integrator's: it can't jump unseen
        first = np.append(True, np.diff(t) > 0)
        step = x[last] - end[first]
        self.seam, self.atOnce = np.linalg.norm(step[:, :3], axis=1), burn_at_once(step)

    def _sun(self, centre, et, state):
        return state if centre == self.centre else state + self.shift(centre, et)

    def _piece(self, a, b, centre, f, nodes):
        self.pieces.append((a, b, centre, f, nodes))

    def _rows(self, spk, s):
        deg, n = words(spk, s["end"] - 1, s["end"])
        n = int(n)
        w = words(spk, s["begin"], s["begin"] + 7 * n - 1)
        ep, st = w[6 * n:].copy(), w[:6 * n].reshape(n, 6).copy()
        self._table(ep, st, int(deg) + 1, hermite if s["type"] == 13 else lagrange, s["et0"], s["et1"], s["centre"])

    def _table(self, ep, st, w, how, a, b, centre):
        self.segs.append((ep, st, w, how))
        self._piece(a, b, centre, lambda et, right=False: how(ep, st, w, et), ep)

    def _packed(self, spk, s):
        """Type 19: many small tables, each used in its own interval (SPK Required Reading)."""
        flag, n = words(spk, s["end"] - 1, s["end"])
        n = int(n)
        ptr = words(spk, s["end"] - 2 - n, s["end"] - 2).astype(int)
        lead = (n) // 100                          # directory of interval bounds
        iv = words(spk, s["end"] - 2 - n - lead - (n + 1), s["end"] - 2 - n - lead - 1)
        for k in range(n):
            a, z = s["begin"] - 1 + ptr[k], s["begin"] - 1 + ptr[k + 1] - 1
            sub, w, m = (int(q) for q in words(spk, z - 2, z))
            if sub != 2:
                raise SystemExit(f"spk_arrays: type 19 subtype {sub} not supported")
            st = words(spk, a, a + 6 * m - 1).reshape(m, 6).copy()
            ep = words(spk, a + 6 * m, a + 7 * m - 1).copy()
            lo, hi = max(iv[k], s["et0"]), min(iv[k + 1], s["et1"])
            if hi > lo:
                self._table(ep, st, w, hermite, lo, hi, s["centre"])

    def _records(self, spk, s):
        n = int(words(spk, s["end"], s["end"])[0])
        w = words(spk, s["begin"], s["begin"] + 72 * n - 1)
        rec, ep = w[:71 * n].reshape(n, 71).copy(), w[71 * n:].copy()

        def record(et, right=False):
            k = np.clip(np.searchsorted(ep, et, side="right" if right else "left"), 0, n - 1)
            out = integrator_state(rec[k], et)
            if s["frame"] == DE118_FRAME:       # row vectors: x @ M is M's inverse (its transpose) times x
                out = np.hstack([out[:, :3] @ J2000_TO_DE118, out[:, 3:] @ J2000_TO_DE118])
            return out
        self._piece(s["et0"], s["et1"], s["centre"], record, ep)

    def _arcs(self, spk, s):
        """Type 5: rows joined by two-body orbits around the centre, with the GM the file gives."""
        gm, n = words(spk, s["end"] - 1, s["end"])
        n = int(n)
        w = words(spk, s["begin"], s["begin"] + 7 * n - 1)
        ep, st = w[6 * n:].copy(), w[:6 * n].reshape(n, 6).copy()
        self._table(ep, st, 2, lambda ep, st, w, et: two_body_blend(ep, st, gm, et), s["et0"], s["et1"], s["centre"])

    def states(self, et):
        """Interpolated states [n,6] (NaN outside coverage), as SPICE does."""
        et = np.asarray(et, float)
        out = np.full((len(et), 6), np.nan)
        if self.plain:
            for ep, st, w, how in self.segs:
                m = np.where((et >= ep[0]) & (et <= ep[-1]))[0]
                if len(m):
                    out[m] = how(ep, st, w, et[m])
            return out
        i = np.searchsorted(self.start, et, side="right") - 1
        ok = (i >= 0) & (et <= self.stop[np.maximum(i, 0)])
        order = np.where(ok)[0]
        order = order[np.argsort(i[order], kind="stable")]
        for m in np.split(order, np.flatnonzero(np.diff(i[order])) + 1):
            if len(m):
                p = self.pieces[i[m[0]]]
                out[m] = self._sun(p[2], et[m], p[3](et[m]))
        return out

    def table_at(self, t0, t1):
        """The interpolation table (epochs, states, window, evaluator) that covers t0 to t1, or None."""
        for s in self.segs if self.plain else [self.segs[k] for k in self._near(t0)]:
            if s[0][0] <= t0 and t1 <= s[0][-1]:
                return s
        return None

    def _near(self, t0):
        if len(self.segs) != len(self.pieces):      # type 1 in the file: no tables there
            return [k for k, s in enumerate(self.segs) if s[0][0] <= t0 <= s[0][-1]]
        k = int(np.searchsorted(self.start, t0, side="right")) - 1
        return [k] if k >= 0 else []


class Centres:
    """States of the bodies a file's segments are relative to, from the Sun."""

    PLANET = {199: "Mercury", 299: "Venus", 399: "Earth", 301: "Moon", 4: "Mars", 499: "Mars"}
    SYSTEM = {5: "Jupiter", 6: "Saturn", 7: "Uranus", 8: "Neptune", 9: "Pluto"}      # a system's centre of
                                                    # mass, whether or not its bodies are apart

    def __init__(self, spk, planets):
        self.spk, self.planets, self.seg = spk, planets, {}

    def __call__(self, body, et):
        if body in self.PLANET:                     # a craft's file can run on past its planet file: no state there
            out, m = np.full((len(et), 6), np.nan), self.planets.inside(et)
            out[m] = np.hstack(self.planets.state_from_sun(self.PLANET[body], et[m]))
            return out
        if body in self.SYSTEM:
            return np.hstack(self.planets.barycentre_from_sun(body, et))
        if body in (small := {n: name for name, (n, _) in getattr(self.planets, "small", {}).items()}):
            return np.hstack(self.planets.state_from_sun(small[body], et))       # an asteroid's own ephemeris file
        if body not in self.seg:                    # small bodies travel in the craft's own file, type 2, from the Sun
            got = [s for s in self.spk.segments if s["target"] == body and s["type"] == 2 and s["centre"] == 10]
            if not got:
                raise SystemExit(f"spk_arrays: no path for centre {body}")
            self.seg[body] = [(s["et0"], s["et1"], chebyshev_table(self.spk, s)) for s in got]
        out = np.full((len(et), 6), np.nan)
        for a, b, table in self.seg[body]:
            m = (et >= a) & (et <= b)
            if m.any():
                out[m] = np.hstack(chebyshev(table, et[m], True))
        return out


def integrator_state(rec, et):
    """States from type 1 records [n,71] at et [n] (SPICE's SPKE01, all rows at once)."""
    out = np.empty((len(et), 6))
    most = rec[:, 67].astype(int)
    for kq in np.unique(most):
        m = np.where(most == kq)[0]
        r, d = rec[m], et[m] - rec[m, 0]
        g = r[:, 1:16]
        fc, wc = np.ones((len(m), 16)), np.zeros((len(m), 16))
        tp = d
        for j in range(kq - 2):
            fc[:, j + 1], wc[:, j] = tp / g[:, j], d / g[:, j]
            tp = d + g[:, j]
        w = np.zeros((len(m), 40))
        w[:, :kq] = 1.0 / np.arange(1, kq + 1)
        ks, jx = kq - 1, 0

        def lower():
            for j in range(jx):
                w[:, j + ks] = fc[:, j + 1] * w[:, j + ks - 1] - wc[:, j] * w[:, j + ks]
        while ks >= 2:
            jx += 1
            lower()
            ks -= 1
        order = r[:, 68:71].astype(int)
        diffs = r[:, 22:67].reshape(-1, 3, 15)
        used = np.arange(15) < order[:, :, None]
        ref, vel = r[:, 16:22:2], r[:, 17:23:2]
        D = d[:, None]
        q = np.einsum("nij,nj->ni", diffs * used, w[:, ks:ks + 15])
        out[m, :3] = ref + D * (vel + D * q)
        lower()
        ks -= 1
        q = np.einsum("nij,nj->ni", diffs * used, w[:, ks:ks + 15])
        out[m, 3:] = vel + D * q
    return out


LONGEST_HALF_S = 7200       # half the longest burn read as one instant


def burn_at_once(step):
    """Half-length (s) of the burn behind each step [n,6], or 0. Navigation software can write a short burn as one instant:
    the velocity steps by dv and the position by dv times half the burn's length, the way the craft moved meanwhile.
    Two orbit solutions never differ along dv this exactly (to a millimetre, or a thousandth of the step)."""
    dp, dv = step[:, :3], step[:, 3:]
    s = np.sum(dp * dv, axis=1) / np.maximum(np.sum(dv * dv, axis=1), 1e-30)
    off = np.linalg.norm(dp - s[:, None] * dv, axis=1)
    return np.where((s > 0) & (s <= LONGEST_HALF_S) & (off <= np.maximum(1e-6, 1e-3 * np.linalg.norm(dp, axis=1))), s, 0.0)


def two_body(st, gm, dt):
    """States [n,6] flown for dt [n] seconds on their two-body orbits (universal variable, Newton's method)."""
    r0, v0 = st[:, :3], st[:, 3:]
    r, k = np.linalg.norm(r0, axis=1), np.sqrt(gm)
    rv, al = np.sum(r0 * v0, axis=1) / k, 2 / r - np.sum(v0 * v0, axis=1) / gm

    def stumpff(z):
        c, s = 0.5 - z / 24 + z * z / 720, 1 / 6 - z / 120 + z * z / 5040       # near zero: the series
        p, m = z > 1e-3, z < -1e-3
        q, h = np.sqrt(z[p]), np.sqrt(-z[m])
        c[p], s[p] = (1 - np.cos(q)) / z[p], (q - np.sin(q)) / q ** 3
        c[m], s[m] = (np.cosh(h) - 1) / -z[m], (np.sinh(h) - h) / h ** 3
        return c, s
    x = k * dt / r
    for _ in range(20):
        c, s = stumpff(al * x * x)
        far = x * x * c + rv * x * (1 - al * x * x * s) + r * (1 - al * x * x * c)      # distance at x
        step = (rv * x * x * c + (1 - al * r) * x ** 3 * s + r * x - k * dt) / far
        x = x - step
        if np.all(np.abs(step) <= 1e-13 * (1 + np.abs(x))):
            break
    c, s = stumpff(al * x * x)
    p = (1 - x * x / r * c)[:, None] * r0 + (dt - x ** 3 / k * s)[:, None] * v0
    d = np.linalg.norm(p, axis=1)
    return np.hstack([p, (k / (d * r) * (al * x ** 3 * s - x))[:, None] * r0 + (1 - x * x / d * c)[:, None] * v0])


def two_body_blend(ep, st, gm, et):
    """Type 5: the rows on both sides flown to et, weighted by a cosine (SPK Required Reading)."""
    i = np.clip(np.searchsorted(ep, et, side="right") - 1, 0, len(ep) - 2)
    a, b = two_body(st[i], gm, et - ep[i]), two_body(st[i + 1], gm, et - ep[i + 1])
    turn = np.pi / (ep[i + 1] - ep[i])
    w = 0.5 + 0.5 * np.cos(turn * (et - ep[i]))
    out = w[:, None] * a + (1 - w)[:, None] * b
    out[:, 3:] += (-0.5 * turn * np.sin(turn * (et - ep[i])))[:, None] * (a[:, :3] - b[:, :3])
    return out


def lagrange(ep, st, w, et):
    """Type 9: position and velocity each interpolated on their own over w rows."""
    n = len(ep)
    w = min(w, n)
    i = np.searchsorted(ep, et, side="right") - 1
    if w % 2:                                       # odd window: centred on the nearest row
        i = np.clip(i, 0, n - 1)
        near = np.where((i + 1 < n) & (np.abs(ep[np.minimum(i + 1, n - 1)] - et) < np.abs(et - ep[i])), i + 1, i)
        lo = np.clip(near - w // 2, 0, n - w)
    else:
        lo = np.clip(i - w // 2 + 1, 0, n - w)
    idx = lo[:, None] + np.arange(w)
    t, q = ep[idx], st[idx].copy()
    for k in range(1, w):                           # Neville
        a, b = t[:, :w - k], t[:, k:]
        q = (((et[:, None] - b)[:, :, None] * q[:, :-1] + (a - et[:, None])[:, :, None] * q[:, 1:]) / (a - b)[:, :, None])
    return q[:, 0]


def hermite(ep, st, w, et):
    n = len(ep)
    w = min(w, n)
    i = np.searchsorted(ep, et, side="right") - 1
    lo = np.clip(i - w // 2 + 1, 0, n - w)
    idx = lo[:, None] + np.arange(w)
    t0 = ep[lo + w // 2]
    z = np.repeat(ep[idx] - t0[:, None], 2, axis=1)               # [k, 2w]
    p, v = st[idx, :3], st[idx, 3:]                                # [k, w, 3]
    q = np.repeat(p, 2, axis=1)                                    # divided differences, order 0
    coef = [q[:, 0]]
    d = np.empty((len(et), 2 * w - 1, 3))
    d[:, 0::2] = v
    d[:, 1::2] = (p[:, 1:] - p[:, :-1]) / (z[:, 2::2] - z[:, 1:-1:2])[:, :, None]
    coef.append(d[:, 0])
    for k in range(2, 2 * w):
        d = (d[:, 1:] - d[:, :-1]) / (z[:, k:] - z[:, :-k])[:, :, None]
        coef.append(d[:, 0])
    x = (et - t0)[:, None]
    val, dval = coef[-1], np.zeros_like(coef[-1])
    for k in range(2 * w - 2, -1, -1):
        s = x - z[:, k:k + 1]
        dval = dval * s + val
        val = val * s + coef[k]
    return np.hstack([val, dval])


class Planets:
    """Positions of the Sun, planets and Moon from a DE file, or from the planets a craft's own file carries (type 2).
    Of several files a later one counts first: a craft's file can carry only some planets, and the DE file has the rest."""

    CHAIN = {"Sun": [10], "Mercury": [1], "Venus": [2], "Earth": [3, 399], "Moon": [3, 301], "Mars": [4],
             "Jupiter": [5], "Saturn": [6], "Uranus": [7], "Neptune": [8]}
    # Bodies of a planet's system taken apart: {name: (system's centre, (from, to, table) relative to it)} (add_system)
    apart = {}

    def __init__(self, *paths):
        parts = {}
        for path in paths:
            spk = SPK(path)
            for s in spk.segments:
                if not 0 < s["target"] < 1000 or s["centre"] > 10 or s["type"] == 3:
                    continue                        # a craft's file can carry its own planets: skip the craft and the moons
                if s["target"] > 500 and s["frame"] not in (J2000_FRAME, DE118_FRAME):
                    continue                        # a moon in axes not read here (Saturn's in Pioneer 11's file): never asked for
                if s["type"] != 2:
                    raise SystemExit(f"spk_arrays: {path}: type {s['type']} not supported")
                if s["frame"] not in (J2000_FRAME, DE118_FRAME):
                    raise SystemExit(f"spk_arrays: {path}: planets in frame {s['frame']} not supported")
                parts.setdefault(s["target"], []).append((s["et0"], s["et1"], chebyshev_table(spk, s)))
        self.seg = {k: q[0][2] if len(q) == 1 else q for k, q in parts.items()}     # one table, or several with their times
        self.small = {}         # asteroids from their own files: {name: (NAIF id, [(from, to, table) relative to the Sun])}

    def inside(self, et):
        """Which of the times (ET) the file has every planet for."""
        et = np.asarray(et)
        ok = np.ones(et.shape, bool)
        for q in self.seg.values():
            spans = [(a, b) for a, b, _ in q] if isinstance(q, list) else [(q[0], q[0] + q[1] * len(q[2]))]
            ok &= np.any([(et >= a) & (et <= b) for a, b in spans], axis=0)
        return ok

    def covers(self, t0, t1):
        return bool(self.inside([t0, t1]).all())

    def add_small(self, name, naif_id, *paths):
        """An asteroid from its own Sun-centred files (types 2 and 9). Where two cover a time, the later one named counts."""
        parts = []
        for path in paths:
            spk = SPK(path)
            got = [s for s in spk.segments if s["target"] == naif_id and s["type"] in (2, 9) and s["centre"] == 10 and s["frame"] == 1]
            if not got:
                raise SystemExit(f"spk_arrays: {path} has no Sun-centred type 2 or 9 path for {naif_id}")
            parts += [(s["et0"], s["et1"], chebyshev_table(spk, s) if s["type"] == 2 else lagrange_table(spk, s)) for s in got]
        self.small[name] = naif_id, parts

    def add_system(self, centre, bodies, path):
        """Take a planet's system apart: {name: NAIF id} read relative to its centre of mass from a satellite file
        (types 2 and 3). Outside the file every body stands at the centre of mass, so the pull is the system's."""
        spk, self.apart = SPK(path), dict(self.apart)
        for name, naif_id in bodies.items():
            got = [s for s in spk.segments if s["target"] == naif_id and s["centre"] == centre and s["type"] in (2, 3)]
            if not got:
                raise SystemExit(f"spk_arrays: {path} has no path for {naif_id} about {centre}")
            self.apart[name] = centre, [(s["et0"], s["et1"], chebyshev_table(spk, s)) for s in got]

    def barycentre_from_sun(self, centre, et):
        (a, b), s = chebyshev(self.seg[centre], et, True), chebyshev(self.seg[10], et, True)
        return a - s[0], b - s[1]

    def _apart(self, name, et):
        centre, tables = self.apart[name]
        pos, vel = self.barycentre_from_sun(centre, et)
        for a, b, table in tables:
            m = (et >= a) & (et <= b)
            if m.any():
                p, v = chebyshev(table, et[m], True)
                pos[m] += p
                vel[m] += v
        return pos, vel

    def _small(self, name, et, velocity=False):
        """Outside its file an asteroid is put very far away: no pull, and no state to hang a path on."""
        pos, vel = np.full((len(et), 3), 1e20), np.full((len(et), 3), np.nan)
        for a, b, table in self.small[name][1]:
            m = (et >= a) & (et <= b)
            if m.any():
                pos[m], vel[m] = np.split(table(et[m]), 2, axis=1) if callable(table) else chebyshev(table, et[m], True)
        return (pos, vel) if velocity else pos

    def from_sun(self, body, et):
        et = np.asarray(et, float)
        if body in self.small:
            return self._small(body, et)
        if body in self.apart:
            return self._apart(body, et)[0]
        return sum(chebyshev(self.seg[k], et) for k in self.CHAIN[body]) - chebyshev(self.seg[10], et)

    def state_from_sun(self, body, et):
        et = np.asarray(et, float)
        if body in self.small:
            return self._small(body, et, True)
        if body in self.apart:
            return self._apart(body, et)
        q = [chebyshev(self.seg[k], et, True) for k in self.CHAIN[body]]
        s = chebyshev(self.seg[10], et, True)
        return sum(a for a, _ in q) - s[0], sum(b for _, b in q) - s[1]


def lagrange_table(spk, s):
    """A type 9 segment as a function of time: states [n,6]."""
    deg, n = (int(q) for q in words(spk, s["end"] - 1, s["end"]))
    w = words(spk, s["begin"], s["begin"] + 7 * n - 1)
    ep, st = w[6 * n:].copy(), w[:6 * n].reshape(n, 6).copy()
    return lambda et: lagrange(ep, st, deg + 1, et)


def chebyshev_table(spk, s):
    init, step, rsize, n = words(spk, s["end"] - 3, s["end"])
    rec = words(spk, s["begin"], s["end"] - 4).reshape(int(n), int(rsize))
    if s["type"] == 3:                              # position and velocity series: the velocity is the position's slope
        rec = rec[:, :2 + (int(rsize) - 2) // 2]
    if s["frame"] == DE118_FRAME:                   # the axes are fixed, so turning the series turns position and velocity
        c = rec[:, 2:].reshape(len(rec), 3, -1)
        rec = np.hstack([rec[:, :2], np.einsum("ij,nik->njk", J2000_TO_DE118, c).reshape(len(rec), -1)])
    return init, step, rec


def chebyshev(table, et, velocity=False):
    """Position, or (position, velocity), from type 2 records: one table, or a list of (from, to, table), of which a later
    one counts first, as in SPICE."""
    if isinstance(table, list):
        out, left = np.empty((len(et), 6)), np.ones(len(et), bool)
        for a, b, part in reversed(table):
            m = left & (et >= a) & (et <= b)
            if m.any():
                out[m] = np.hstack(chebyshev(part, et[m], True))
                left &= ~m
        if left.any():
            raise ValueError(f"spk_arrays: asked for {et[left][0] / 31557600 + 2000:.2f}, the file has "
                             + ", ".join(f"{a / 31557600 + 2000:.2f} to {b / 31557600 + 2000:.2f}" for a, b, _ in table))
        return (out[:, :3], out[:, 3:]) if velocity else out[:, :3]
    init, step, rec = table
    if len(et) and (np.nanmin(et) < init - 1 or np.nanmax(et) > init + step * len(rec) + 1):
        raise ValueError(f"spk_arrays: asked for {(np.nanmin(et) if np.nanmin(et) < init - 1 else np.nanmax(et)) / 31557600 + 2000:.2f}, "
                         f"the file covers {init / 31557600 + 2000:.2f} to {(init + step * len(rec)) / 31557600 + 2000:.2f}")
    i = np.clip(((et - init) // step).astype(int), 0, len(rec) - 1)
    x = (et - rec[i, 0]) / rec[i, 1]
    n = (rec.shape[1] - 2) // 3
    T = np.empty((n, len(et)))
    T[0], T[1] = 1.0, x
    for k in range(2, n):
        T[k] = 2 * x * T[k - 1] - T[k - 2]
    # times come in order, so runs of them share one record
    cut = np.flatnonzero(np.diff(i)) + 1
    ends = np.concatenate([[0], cut, [len(i)]]) if len(i) else np.zeros(1, int)
    if len(ends) > len(i) // 4 + 2:                 # few times per record: all at once
        c = rec[i, 2:].reshape(len(i), 3, n)
        def total(B):
            return np.einsum("kn,nck->nc", B, c)
    else:
        def total(B):
            out = np.empty((len(i), 3))
            for a, b in zip(ends, ends[1:]):
                out[a:b] = (rec[i[a], 2:].reshape(3, n) @ B[:, a:b]).T
            return out
    if not velocity:
        return total(T)
    D = np.zeros_like(T)
    D[1] = 1.0
    for k in range(2, n):
        D[k] = 2 * T[k - 1] + 2 * x * D[k - 1] - D[k - 2]
    return total(T), total(D) / rec[i, 1][:, None]
