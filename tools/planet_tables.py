#!/usr/bin/env python3
"""A craft's file made on an older planet table, moved to today's planets (user, 2026-12-28: planets stay where today's
best estimate, JPL DE440, puts them; craft data made on an older table moves to them, never the other way round).

A craft file gives each stretch relative to a centre: the Sun, or a planet. Tracking near a planet ties the craft to that
planet. So with D(p, t) = planet p on DE440 minus planet p on the file's own table, both from the Sun:

- **Planet-centred stretch from p:** the file's own planet-relative state, hung on DE440's p. The craft's place from the Sun moves by D(p, t).
- **Sun-centred stretch between two planets A and B:** the craft moves by x(t), with x = D(A) where the stretch begins and
  D(B) where it ends, and between them as gravity demands:
      x'' = gravity(file + x, DE440 planets) - gravity(file, the file's own planets)
  Two ends fix the place and not the speed, so a small speed step is left at each change of centre (`switches`). It is
  the method's, never a burn: tools/clean_record.py lists it as a break.
- **Before the first planet or after the last one** only one end is known: x starts from that planet's D and its drift and is
  carried on under the same law. That part is EXTRAPOLATED (`extrapolated`).
- **A pass inside a planet's sphere of influence that the file gives relative to the Sun** (a launch, a flyby in a file with
  one centre) is held to that planet too, like a planet-centred stretch.

A file's planet-centred part on one table is never joined to its Sun-centred part on another: that leaves a jump of D at every
change of centre. DE440 itself is used, not the app's planet fixes (up to about 1,100 km from it between encounters).
This repairs the planets, not the file's own errors: where an old path was thousands of km off, it still is.
Raw files are never changed. A converted state is the raw state plus x(t), and nothing else.

    tools/.venv/bin/python tools/planet_tables.py measure FILE.bsp -32       which table was a file made with?

`measure` reads it off the file where it can: the planets it carries (scale, turn of the axes, and distance from
DE440), and how well its stretches meet at each change of centre on every table held. The right table closes them to a millimetre.

The record of each file (data/horizons-check/<craft>/files.json), checked by tools/check_planet_tables.py:

    "madeWith": {"planets": "DE118",                  or "unknown": written down, and the check fails on it
                 "axes": "...", "distanceScale": "...", "from": "how we know",
                 "onDE440": {"how": "same"}           made on DE440 (or DE441, the same for these years)
                         or {"how": "converted"}      clean_record moves it with this tool
                         or {"how": "harmless", "km": 1.4, "where": "399 2007-09-30"}     read as it is: the planet it hangs on (its
                                                      centre, one it passes, else Earth) moved by at most this, 10 km or less
                         or {"how": "unknown", "atMostKm": 1.6}      the same on the worst of the tables since 1997 we hold
                         or {"how": "hung", "km": 332, "where": "..."}}      pathOn "horizons": planet-centred parts on DE440, and
                                                      the path breaks where the centre changes (New Horizons)
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spk_arrays as A  # noqa: E402
from spk_type13 import SPK  # noqa: E402

TODAY = "de440s"
# GM km^3/s^2, DE440 (Park et al. 2021, Table 2), whole systems, by NAIF number. The same for both tables: only the places differ.
GM = {10: 132712440041.279419, 1: 22031.868551, 2: 324858.592, 3: 403503.235625, 4: 42828.375816, 5: 126712764.1, 6: 37940584.8418,
      7: 5794556.4, 8: 6836527.10058, 9: 975.5}
BODY = {1: 199, 2: 299, 3: 399, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8}       # what a craft near each system is relative to
AU_KM, DAY = 149597870.7, 86400.0
CLOSE_KM = 1e-4          # the two-point solution must end this near


def pull(d):
    """Unit gravity towards d."""
    return d / np.linalg.norm(d, axis=-1, keepdims=True) ** 3


def has(planets, system):
    return all(k in planets.seg for k in (10, system, *((399,) if system == 3 else ())))


class Own:
    """One craft's track (spk_arrays.RawTrack) on its own planets, cut where it changes centre or comes near a planet."""

    def __init__(self, track, old, new, start=None, end=None):
        self.track, self.old, self.new = track, old, new
        self.start = track.pieces[0][0] if start is None else max(start, track.pieces[0][0])
        self.end = track.pieces[-1][1] if end is None else min(end, track.pieces[-1][1])
        self.systems = [k for k in range(1, 10) if has(old, k) and has(new, k)]        # an old file can carry only the planets it met
        self._old, self._new = A.Centres(None, old), A.Centres(None, new)

    # -------------------------------------------------------- where the craft is, and how far each planet moved
    def offset(self, body, et):
        """D: today's place of a body minus its place in the file's table, from the Sun [n,6]."""
        return self._new(body, et) - self._old(body, et)

    def from_sun(self, et):
        """The file's own path from the Sun, on its own planets."""
        x = self.track.states(et)
        return x if self.track.centre == 10 else x + self._old(self.track.centre, et)

    def cut(self):
        runs = []
        for a, b, centre, *_ in self.track.pieces:
            a, b = max(a, self.start), min(b, self.end)
            if b <= a:
                continue
            if runs and runs[-1][2] == centre and a - runs[-1][1] < 1:
                runs[-1][1] = b
            else:
                runs.append([a, b, centre])
        out = []
        for i, (a, b, centre) in enumerate(runs):
            near = [] if centre != 10 else self._passes(a, b, runs[i - 1][2] if i else None, runs[i + 1][2] if i + 1 < len(runs) else None)
            at = a
            for lo, hi, body in near:
                if lo > at:
                    out.append((at, lo, 10, None))
                out.append((lo, hi, body, None))
                at = hi
            if b > at:
                out.append((at, b, centre, None))
        return out

    def _passes(self, a, b, before, after):
        """Passes inside a planet's sphere of influence in a Sun-centred stretch: [(from, to, body)]. One that runs into the
        planet-centred stretch next to it is that stretch's: the file's own change of centre stands."""
        ts = np.append(np.arange(a, b, 3600.0), b)
        ts = ts[self.old.inside(ts)]                    # a prediction can run past its own planet file
        if not len(ts):
            return []
        craft, out = self.from_sun(ts)[:, :3], []
        for k in self.systems:
            if k == 9:
                continue
            p = self._old(BODY[k], ts)[:, :3]
            inside = np.linalg.norm(craft - p, axis=1) < np.linalg.norm(p, axis=1) * (GM[k] / GM[10]) ** 0.4
            edge = np.flatnonzero(np.diff(np.r_[False, inside, False].astype(int)))
            for i, j in zip(edge[::2], edge[1::2]):
                if not (i == 0 and before == BODY[k] or j == len(ts) and after == BODY[k]):
                    out.append((ts[i], ts[j - 1], BODY[k]))
        return [q for q in sorted(out) if q[1] > q[0]]

    def worst(self):
        """(km, body, et): the farthest D of the planet the path hangs on: the one it is relative to or passes, and between
        planets Earth, from which it was tracked."""
        out = (0.0, 399, self.start)
        for a, b, body, _ in self.cut():
            body = body if body in BODY.values() or body in (301, 9, 499) else 399
            et = np.linspace(a, b, max(20, int((b - a) / (5 * DAY))))
            et = et[self.old.inside(et) & self.new.inside(et)]
            if len(et):
                d = np.linalg.norm(self.offset(body, et)[:, :3], axis=1)
                out = max(out, (float(d.max()), body, float(et[np.argmax(d)])))
        return out


class Moved(Own):
    """The move x(t) of one craft's track from its own planets to today's, over [start, end]."""

    def __init__(self, track, old, new, start=None, end=None):
        super().__init__(track, old, new, start, end)
        self.parts = self.cut()                      # [(from, to, body, solution or None)]: body 10 is the Sun
        for a, b, body, _ in self.parts:
            if body not in (10, 399, 301, 199, 299, 499, *range(4, 10)):
                raise SystemExit(f"planet_tables: a stretch relative to {body}: no planet, no rule here")
        if any(q[0] - p[1] > 1 for p, q in zip(self.parts, self.parts[1:])):
            raise SystemExit("planet_tables: the file has a hole; convert each side of it on its own")
        if all(b == 10 for _, _, b, _ in self.parts):
            raise SystemExit("planet_tables: the path comes near no planet, so nothing says how far to move it")
        for i, (a, b, body, _) in enumerate(self.parts):
            if body == 10:
                before = self.parts[i - 1][2] if i else None
                after = self.parts[i + 1][2] if i + 1 < len(self.parts) else None
                self.parts[i] = (a, b, body, self._tie(a, b, before, after))
        self.extrapolated = [(a, b) for i, (a, b, body, _) in enumerate(self.parts) if body == 10 and i in (0, len(self.parts) - 1)]
        self.switches = []
        for (_, t, p, _), (_, _, q, _) in zip(self.parts, self.parts[1:]):
            n = len(self.switches)
            d = self._at(n + 1, np.array([t]))[0] - self._at(n, np.array([t]))[0]
            self.switches.append({"et": t, "from": p, "to": q, "offKm": float(np.linalg.norm(self.offset(q if p == 10 else p, np.array([t]))[0, :3])),
                                  "gapKm": float(np.linalg.norm(d[:3])), "dvMs": float(np.linalg.norm(d[3:])) * 1000})

    # -------------------------------------------------------- between planets
    def _tie(self, a, b, before, after):
        """x(t) over a Sun-centred stretch: from both ends where both are known, else carried on from the one that is."""
        from scipy.integrate import solve_ivp
        from scipy.interpolate import CubicSpline
        ts = np.linspace(a, b, max(80, int((b - a) / DAY)))
        craft = CubicSpline(ts, self.from_sun(ts)[:, :3])
        old = [(GM[k], CubicSpline(ts, self.old.barycentre_from_sun(k, ts)[0])) for k in self.systems]
        new = [CubicSpline(ts, self.new.barycentre_from_sun(k, ts)[0]) for k in self.systems]

        def slope(t, y):
            r, x = craft(t), y[:3]
            acc = -GM[10] * (pull(r + x) - pull(r))
            for (gm, o), n in zip(old, new):        # each planet pulls on the craft and on the Sun
                p, q = o(t), n(t)
                acc = acc + gm * ((pull(q - r - x) - pull(q)) - (pull(p - r) - pull(p)))
            return np.r_[y[3:], acc]

        def run(t0, y0, t1, dense=False):
            return solve_ivp(slope, (t0, t1), y0, method="DOP853", rtol=1e-10, atol=1e-7, dense_output=dense)
        if before is None or after is None:
            t0, t1, body = (a, b, before) if after is None else (b, a, after)
            return run(t0, self.offset(body, np.array([t0]))[0], t1, True).sol
        A0, B0 = self.offset(before, np.array([a]))[0], self.offset(after, np.array([b]))[0]
        v = (B0[:3] - A0[:3]) / (b - a)
        for _ in range(8):
            miss = run(a, np.r_[A0[:3], v], b).y[:3, -1] - B0[:3]
            if np.linalg.norm(miss) < CLOSE_KM:
                break
            J = np.stack([(run(a, np.r_[A0[:3], v + e], b).y[:3, -1] - B0[:3] - miss) / 1e-5 for e in np.eye(3) * 1e-5], axis=1)
            v = v - np.linalg.solve(J, miss)
        else:
            raise SystemExit(f"planet_tables: no path of the correction meets both planets ({np.linalg.norm(miss):.3g} km left)")
        return run(a, np.r_[A0[:3], v], b, True).sol

    def _at(self, i, et):
        _, _, body, sol = self.parts[i]
        return self.offset(body, et) if sol is None else sol(et).T

    def at(self, et):
        """x(t), km and km/s, equatorial [n,6]; NaN outside [start, end]. At a change of centre the later part's."""
        et = np.asarray(et, float)
        out = np.full((len(et), 6), np.nan)
        for i, (a, b, *_) in enumerate(self.parts):
            m = np.where((et >= a) & (et <= b))[0]
            if len(m):
                out[m] = self._at(i, et[m])
        return out

    def is_extrapolated(self, et):
        return any(a <= et <= b for a, b in self.extrapolated)


# ------------------------------------------------------------ which table was a file made with?
def compare(old, new, t0, t1):
    """The inner planets of one table against another's: (scale - 1, turn about x, y, z in arcseconds), from old to new."""
    et = np.linspace(t0, t1, 800)
    ks = [k for k in (1, 2, 3, 4) if has(old, k) and has(new, k)]
    p, q = (np.vstack([pl.barycentre_from_sun(k, et)[0] for k in ks]) for pl in (old, new))
    r = np.linalg.norm(p, axis=1)[:, None]
    X = np.stack([p / r, *(np.cross(e, p) / r for e in np.eye(3))], axis=2).reshape(-1, 4)
    c = np.linalg.lstsq(X, ((q - p) / r).ravel(), rcond=None)[0]
    return float(c[0]), [float(v) for v in np.degrees(c[1:]) * 3600]


TABLES = {"DE405": "de405s", "DE413": "de413", "DE418": "de418", "DE421": "de421", "DE424": "de424", "DE430": "de430s", "DE432": "de432s",
          "DE440": "de440s", "DE441": "de440s"}       # on disk; the first is of 1997. DE441 is DE440 for these years
HARMLESS_KM = 10.0       # as near a planet as a path is asked to be there (pull_horizons.py: 2% of the distance, or 10 km)


def file_table(entry, folder):
    """The planets a file was made with, by its "madeWith" record: from disk, or None (a table we hold only inside a craft's file)."""
    name = TABLES.get((entry.get("madeWith") or {}).get("planets"))
    path = name and os.path.join(folder, name + ".bsp")
    return path if path and os.path.exists(path) else None


def seams(path, target, planets):
    """km between a file's stretches at each change between Sun and planet, on the given planets; NaN where they don't cover it."""
    segs = sorted((s for s in SPK(path).segments if s["target"] == target and s["et1"] > s["et0"]), key=lambda s: s["et0"])
    at = [b["et0"] for a, b in zip(segs, segs[1:]) if a["centre"] != b["centre"] and abs(a["et1"] - b["et0"]) < 1 and max(a["centre"], b["centre"]) < 1000]
    if not at:
        return []
    try:
        tr = A.RawTrack(path, target, planets)
    except (ValueError, KeyError):
        return [float("nan")] * len(at)
    return [float(tr.seam[np.argmin(np.abs(tr.t - t))]) for t in at]


def measure(path, target, folder):
    held = sorted(f for f in os.listdir(folder) if f.startswith("de4") and f.endswith(".bsp"))
    tables = {f[:-4]: A.Planets(os.path.join(folder, f)) for f in held}
    new, segs = tables[TODAY], [s for s in SPK(path).segments if s["target"] == target]
    t0, t1 = min(s["et0"] for s in segs), max(s["et1"] for s in segs)
    print(f"centres {sorted({s['centre'] for s in segs})}, axes {sorted({s['frame'] for s in segs})} (1 J2000, 4 DE-118)")
    own = A.Planets(path)
    if 10 in own.seg and any(has(own, k) for k in range(1, 10)):
        spans = own.seg[10] if isinstance(own.seg[10], list) else [(own.seg[10][0], own.seg[10][0] + own.seg[10][1] * len(own.seg[10][2]))]
        lo, hi = max(t0, min(q[0] for q in spans)), min(t1, max(q[1] for q in spans), 9.4e8)
        if any(has(own, k) for k in (1, 2, 3, 4)):
            s, w = compare(own, new, lo + 60, hi - 60)
            print(f"its own planets against DE440: distances x (1 {s:+.2e}), axes turned by {', '.join(f'{v:.4f}' for v in w)} arcsec")
        et = np.linspace(lo + 60, hi - 60, 400)
        for k in [k for k in range(1, 10) if has(own, k)]:
            d = np.linalg.norm(own.barycentre_from_sun(k, et)[0] - new.barycentre_from_sun(k, et)[0], axis=1)
            print(f"  system {k}: {np.median(d):,.2f} km median, {d.max():,.2f} at most")
        tables["its own planets"] = own
    for name, pl in tables.items():
        q = seams(path, target, pl)
        if q:
            print(f"  changes of centre on {name:16} " + " ".join(f"{v:.3g}" for v in q) + " km")
    if not seams(path, target, new):
        print("no change between Sun and planet in the file: nothing to tell the tables apart by")


def main():
    from fetch_trajectory_files import SHARED
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["measure"])
    ap.add_argument("file")
    ap.add_argument("target", type=int, help="the craft's NAIF number")
    ap.add_argument("--tables", default=SHARED, help="folder with JPL's planet files")
    a = ap.parse_args()
    measure(a.file, a.target, a.tables)


if __name__ == "__main__":
    main()
