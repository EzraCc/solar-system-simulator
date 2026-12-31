#!/usr/bin/env python3
"""Test of the Horizons data check (tools/horizons_data_check.py).

Part 1 needs no files: made-up tracks with a known burn, jump, long burn or
nothing wrong. Part 2 runs where the raw files are held (sources/naif/,
fetched by tools/fetch_trajectory_files.py): each craft's committed flags
must come out again, and must cover the cases found by other means
(known.json). Exit code 1 on any failure.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_data_check as C  # noqa: E402
from fetch_trajectory_files import local_path, manifest_path  # noqa: E402

FAILS = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


class CirclePlanets:
    """Planets on circles: enough for flying test rows, no file needed."""

    R = {"Mercury": .39, "Venus": .72, "Earth": 1., "Mars": 1.52, "Jupiter": 5.2, "Saturn": 9.5, "Uranus": 19.2, "Neptune": 30.}

    def from_sun(self, b, et):
        et = np.asarray(et, float)
        if b == "Sun":
            return np.zeros((len(et), 3))
        if b == "Moon":
            w = 2 * np.pi * et / (27.3 * 86400)
            return self.from_sun("Earth", et) + 384400 * np.stack([np.cos(w), np.sin(w), 0 * w], 1)
        r = self.R[b] * C.AU_KM
        w = np.sqrt(C.GM["Sun"] / r ** 3) * et + self.R[b]
        return r * np.stack([np.cos(w), np.sin(w), 0 * w], 1)


def made_up(n=600, kick=None, jump=None, burn=None):
    """n rows 10 minutes apart. kick: (time s, dv km/s); jump: (row, dx km); burn: (from, to, dv)."""
    pl, h = CirclePlanets(), 600.0
    r = 0.95 * C.AU_KM
    s = np.array([[-r, 0, 0, 0, -np.sqrt(C.GM["Sun"] / r) * 1.01, 0.1]])
    t, rows = 0.0, [s[0]]
    for i in range(n - 1):
        cuts = [t, t + h]
        if kick and t < kick[0] < t + h:
            cuts.insert(1, kick[0])
        for a, b in zip(cuts, cuts[1:]):
            s = C.fly(pl, "Sun", np.array([a]), s, np.array([b]))
            if kick and b == kick[0]:
                s[0, 3:] += kick[1]
        if burn and burn[0] <= t < burn[1]:
            dv = np.array(burn[2]) * h / (burn[1] - burn[0])
            s[0, 3:] += dv
            s[0, :3] += dv * h / 2
        t += h
        if jump and i + 1 == jump[0]:
            s[0, :3] += jump[1]
        rows.append(s[0].copy())
    return pl, np.arange(n) * h, np.array(rows)


def found(case):
    pl, t, x = case
    ev, acc, _, limP, _ = C.step_flags(pl, "Sun", t, x)
    out = []
    for a, b in ev:
        dp, dv, s, gap = C.measure(pl, "Sun", t[a], x[a], t[b], x[b], acc[max(0, a - 1)])
        out.append((t[a], t[b], C.is_jump(gap, dv, t[b] - t[a], limP[a:b].max()), gap, np.linalg.norm(dv) * 1000, t[b] - s))
    return out


def part1():
    ok(found(made_up()) == [], "clean track: nothing flagged")
    f = found(made_up(kick=(180250.0, [5e-5, 6e-5, 0])))
    ok(len(f) == 1 and not f[0][2] and abs(f[0][4] - 0.0781) < 1e-3 and abs(f[0][5] - 180250) < 10,
       "0.078 m/s kick inside a step: a burn, with its size and moment")
    f = found(made_up(jump=(300, [0, 40.0, 5.0])))
    ok(len(f) == 1 and f[0][2] and abs(f[0][3] - 40.3) < 0.2, "40 km jump, no velocity step: a solution jump")
    pl, t, x = made_up()
    x[300, :3] -= x[300, 3:]                 # one row a second late
    f = found((pl, t, x))
    ok(len(f) == 1 and not f[0][2] and f[0][4] < 1e-3, "one row a second out of place: neither a jump nor a burn across it")
    f = found(made_up(kick=(180250.0, [5e-5, 6e-5, 0]), jump=(301, [0, 0, 0.5])))
    ok(len(f) == 1 and f[0][2], "kick with a 0.5 km jump: a solution jump (the burn could move it 0.05 km)")
    f = found(made_up(burn=(180000.0, 182400.0, [0.03, -0.03, 0.01])))
    ok(len(f) == 1 and not f[0][2] and abs(f[0][4] - 43.6) < 0.2, "40-minute, 44 m/s burn: one burn, not a jump")
    f = found(made_up(n=1200, burn=(180000.0, 480000.0, [0.0, -0.018, 0.0])))
    ok(f == [], f"3.5 days of steady ion thrust (6e-5 m/s2): neither its start nor its end is a burn or jump {f}")
    q = np.random.default_rng(3).normal(size=(300, 3)) * 1e-5
    ok(C.is_rough(q) and not C.is_rough(np.abs(q)) and not C.is_rough(q[:5]), "noise back and forth over many rows is told from a long burn")
    pl, t, x = made_up()
    seam = np.zeros(len(t))
    seam[200] = 0.05
    ok([e[1] for e in C.step_flags(pl, "Sun", t, x, seam)[0]] == [200], "two pieces of a file 50 m apart at one moment: flagged")
    v = x[10, 3:]
    ok(C.whole_seconds(1.002 * v, v) == 1 and C.whole_seconds(-v, v) == -1 and C.whole_seconds(1.3 * v, v) is None
       and C.whole_seconds(17 * v, v) is None, "a miss of one second of motion is recognized, other sizes aren't")
    ok(C.burn_split(np.array([6.0, 0, 0]), np.array([0.01, 0, 0]), 600)[1] < 1e-9
       and abs(C.burn_split(np.array([7.0, 0, 0]), np.array([0.01, 0, 0]), 600)[1] - 1) < 1e-9
       and C.burn_split(np.array([-1.0, 0, 0]), np.array([0.01, 0, 0]), 600)[1] == 1, "a burn moves a craft between 0 and dv x step, forwards")


def part1_small():
    """An asteroid without a field model: inside its sphere of influence only the file's own records can show a jump."""
    beside = made_up()[2][300]                  # taken now: made_up can't fly with a body it has no orbit for

    class With(CirclePlanets):
        def from_sun(self, b, et):
            if b == "Rock":
                et = np.asarray(et, float)          # beside the track of made_up for its middle rows
                return beside[:3] + [0, 0, 10.0] + np.outer(et - 300 * 600.0, beside[3:])
            return super().from_sun(b, et)
    pl, t, x = made_up(kick=(180250.0, [5e-5, 6e-5, 0]))
    ok(found((pl, t, x)) != [], "kick found before the asteroid is added")
    C.SMALL.append("Rock")
    C.GM["Rock"] = 17.3
    try:
        inside = C.untested(With(), "Sun", t, x)
        ok(inside[300] and not inside[0] and not inside[-1], "steps inside its sphere of influence are told from the rest")
        ok(found((With(), t, x)) == [], "a kick inside it isn't judged")
        seam = np.zeros(len(t))
        seam[301] = 0.05
        ok([e[1] for e in C.step_flags(With(), "Sun", t, x, seam)[0]] == [301], "two records 50 m apart there are still flagged")
        C.LUMPS["Rock"] = (0.04, 265.0)     # with its J2 known, only the lowest part is left out
        low = C.too_low(With(), "Rock", t)
        left_out = 0.04 * C.GM["Rock"] / low[0] ** 2 * (265.0 / low[0]) ** 2
        ok(800 < low[0] < 870 and abs(left_out / C.UNTESTED_KMS2 - 1) < 1e-9 and low[0] < C.sphere(With(), "Rock", t).min(),
           "an asteroid with a known J2 is tested down to where the rest of its gravity matters")
    finally:
        C.SMALL.remove("Rock")
        del C.GM["Rock"]
        C.LUMPS.pop("Rock", None)


class JupiterApart(CirclePlanets):
    """Jupiter taken apart: a planet and one moon about their centre of mass, on a circle of Ganymede's size."""

    def from_sun(self, b, et):
        if b not in ("Jupiter", "Big moon"):
            return super().from_sun(b, et)
        et = np.asarray(et, float)
        w = 2 * np.pi * et / (7.15 * 86400) + 2.0
        off = 1070400.0 * np.stack([np.cos(w), np.sin(w), 0 * w], 1)
        share = C.GM["Big moon"] / (C.GM["Jupiter"] + C.GM["Big moon"])
        return super().from_sun("Jupiter", et) + off * (1 - share if b == "Big moon" else -share)


def giant_pass(kick=None):
    """Rows of a craft passing Jupiter at about 2.4 radii, an hour apart far out and minutes apart close in. Flown by code of its own:
    the pull is the numerical slope of the potential (points, and J2, J4, J6 written out), in steps of 5 s or less."""
    pl = JupiterApart()
    j2, radius, pole, more = C.FLAT["Jupiter"]
    names = list(C.GM)
    gm = np.array([C.GM[b] for b in names])
    k, pole = names.index("Jupiter"), np.array(pole)

    def pull(at, x):
        p = np.array([pl.from_sun(b, [at])[0] for b in names])

        def shape(q):               # the flattening's part of the potential
            r = np.linalg.norm(q)
            z = (q @ pole / r) ** 2
            return -gm[k] / r * (j2 * (radius / r) ** 2 * (3 * z - 1) / 2 + more[4] * (radius / r) ** 4 * (35 * z * z - 30 * z + 3) / 8
                                 + more[6] * (radius / r) ** 6 * (231 * z ** 3 - 315 * z * z + 105 * z - 5) / 16)
        a = np.sum(gm[:, None] * (p - x) / np.linalg.norm(p - x, axis=1)[:, None] ** 3, axis=0)
        away = [i for i, b in enumerate(names) if b != "Sun"]
        a -= np.sum(gm[away, None] * p[away] / np.linalg.norm(p[away], axis=1)[:, None] ** 3, axis=0)       # the Sun's own fall
        q = x - p[k]
        return a + [(shape(q + d) - shape(q - d)) / 200.0 for d in 100.0 * np.eye(3)]
    c, on = (pl.from_sun("Jupiter", [z])[0] for z in (0.0, 1.0))
    s = np.concatenate([c + [-900000.0, 1100000.0, 150000.0], on - c + [14.0, -9.5, -1.5]])
    t, rows = [0.0], [s]
    while t[-1] < 2.2 * 86400:
        far = np.linalg.norm(s[:3] - pl.from_sun("Jupiter", [t[-1]])[0])
        h = 3600.0 if far > 6e5 else 1200.0 if far > 4e5 else 300.0
        n = int(h / (5.0 if far < 6e5 else 60.0))
        d, at = h / n, t[-1]
        for _ in range(n):
            x, v = s[:3], s[3:]
            a1 = pull(at, x)
            a2 = pull(at + d / 2, x + d / 2 * v)
            a3 = pull(at + d / 2, x + d / 2 * v + d * d / 4 * a1)
            a4 = pull(at + d, x + d * v + d * d / 2 * a2)
            s = np.concatenate([x + d * v + d * d / 6 * (a1 + a2 + a3), v + d / 6 * (a1 + 2 * a2 + 2 * a3 + a4)])
            at += d
            if kick and at - d < kick[0] <= at:
                s[3:] += kick[1]
        t.append(at)
        rows.append(s)
    return pl, np.array(t), np.array(rows)


def part1_giants():
    """A pass of a giant planet: its flattening, its moons, and steps short enough for how fast the craft turns."""
    keep = C.GM["Jupiter"]
    C.GM.update({"Jupiter": keep - 9887.8, "Big moon": 9887.8})
    C.SYSTEMS.extend(["Jupiter", "Big moon"])
    try:
        case = giant_pass()
        near = np.linalg.norm(case[2][:, :3] - case[0].from_sun("Jupiter", case[1]), axis=1).min()
        f = found(case)
        ok(2 < near / 71492 < 6 and f == [], f"a pass of Jupiter at {near:,.0f} km flown by separate code: nothing flagged {f}")
        kicked = giant_pass(kick=(case[1][np.argmin(np.linalg.norm(case[2][:, :3] - case[0].from_sun('Jupiter', case[1]), axis=1))] + 100.0, [2e-4, 1e-4, 0]))
        f = found(kicked)
        ok(len(f) == 1 and not f[0][2] and abs(f[0][4] - 0.2236) < 0.01, f"a 0.22 m/s kick at closest approach is still found, as a burn {f}")
        C.SYSTEMS.clear()
        C.GM.pop("Big moon")
        C.GM["Jupiter"] = keep
        f = found((CirclePlanets(), *case[1:]))
        ok(f == [], f"the same pass with the moon not in the manifest: allowed for, no burn made up {f}")
    finally:
        C.SYSTEMS.clear()
        C.GM.pop("Big moon", None)
        C.GM["Jupiter"] = keep


def part1_one_moment():
    """Two rows of a Hermite table a microsecond apart (JUICE's file, 2024-08-28): the slope between them is all rounding."""
    class Table:
        plain, types = True, [13]

        def __init__(self, t):
            self.t = t
            s = t - 778075269.182684
            v0, a = np.array([10.3888, 22.0133, 9.6331]), np.array([-5.4e-6, 2.4e-6, 1.04e-6])
            self.x = np.hstack([[1.35613546e8, -6.05946365e7, -2.62079867e7] + s[:, None] * v0 + s[:, None] ** 2 / 2 * a, v0 + s[:, None] * a])
            self.exact, self.seam = np.zeros(len(t), bool), np.zeros(len(t))
    gap = 1.1920928955078125e-06
    tr = Table(778075269.182684 + np.array([-2700., -1800, -900, 0, gap, 900, 1800, 2700]))
    at = tr.t[3] + gap * np.array([0.2, 0.5, 0.8])
    raw = C.hermite(tr.t, tr.x, 6, at)
    got = C.between(tr, 0, len(tr.t) - 1, at)
    off = lambda q: np.linalg.norm(q[:, 3:] - tr.x[3, 3:], axis=1).max() * 1000
    ok(off(raw) > 10 and off(got) < 1e-3 and np.linalg.norm(got[:, :3] - tr.x[3, :3], axis=1).max() < 1e-4,
       f"between two rows 1.2 microseconds apart the velocity is the rows' own ({off(got):.1g} m/s off; the table's slope {off(raw):,.0f})")
    away = np.array([tr.t[3] - 0.5, tr.t[4] + 0.5, tr.t[3], tr.t[4]])
    ok(np.array_equal(C.between(tr, 0, len(tr.t) - 1, away), C.hermite(tr.t, tr.x, 6, away)), "outside such a pair nothing changes")


def part1_systems():
    """A planet's system taken apart, and back to one point for the next craft."""
    from spk_arrays import Planets
    pl = Planets.__new__(Planets)
    flat = lambda p: (0.0, 1e9, np.array([[0.0, 1e9, p[0], 0.0, p[1], 0.0, p[2], 0.0]]))      # stands still
    pl.seg, pl.small = {9: flat((1e6, 0, 0)), 10: flat((10.0, 0, 0))}, {}
    pl.apart = {"Pluto": (9, [(0.0, 100.0, flat((-2.0, 0, 0)))])}
    got = pl.from_sun("Pluto", np.array([50.0, 500.0]))
    ok(np.allclose(got, [[1e6 - 12, 0, 0], [1e6 - 10, 0, 0]]), "a planet read about its system's centre; outside its file it stands at the centre")
    whole = dict(C.GM)
    files = [{"name": "none", "shared": True, "file": "none"}]
    read, C.with_small = C.with_small, lambda *a: None
    try:
        C.add_small("none", {"files": files, "systems": [{"bodies": [{"name": "Jupiter", "gmKm3s2": 1.0}, {"name": "Io", "gmKm3s2": 2.0}]}]})
        ok(C.GM["Jupiter"] == 1.0 and C.GM["Io"] == 2.0, "planet and moon pull with their own mass")
        C.add_small("none", {"files": files})
        ok(C.GM == whole and not C.SYSTEMS, "the next craft gets the whole planet back")
    finally:
        C.with_small = read


def part1_range():
    """No planet position outside the planet file: an error, or no state for a craft's rows beyond it."""
    from spk_arrays import Centres, Planets
    pl = Planets.__new__(Planets)
    flat = lambda x: (0.0, 100.0, np.array([[50.0, 50.0, x, 1.0, 0.0, 0.0, 0.0, 0.0]] * 2))      # 0 to 200 s
    pl.seg, pl.small = {3: flat(5.0), 399: flat(1.0), 10: flat(0.0)}, {}
    try:
        pl.state_from_sun("Earth", np.array([50.0, 900.0]))
        stopped = False
    except ValueError:
        stopped = True
    ok(stopped, "a time outside the planet file is an error, not a made-up position")
    got = Centres(None, pl)(399, np.array([50.0, 900.0]))
    ok(np.isfinite(got[0]).all() and np.isnan(got[1]).all(), "a craft's row outside its planet file has no state")
    ok(pl.covers(0.0, 200.0) and not pl.covers(0.0, 900.0), "whether a planet file covers a span")


def part1_at_once():
    """A burn written as one instant moves the craft along its own velocity step; a change of orbit solution doesn't."""
    from spk_arrays import burn_at_once
    dv = np.array([3e-5, -4e-5, 0.0])           # 5 cm/s
    s = burn_at_once(np.array([[*(300 * dv), *dv], [*(300 * dv + [0, 0, 1e-3]), *dv], [*(-300 * dv), *dv], [*(1e5 * dv), *dv], [0.0] * 6]))
    ok(abs(s[0] - 300) < 1e-6, "a ten-minute burn written as one instant is recognised, with its half-length")
    ok(not s[1:].any(), "a move off the velocity step, against it, or a day long is a jump")


def part1_apart():
    """A long event close to a planet: a miss that only adds up across it is our model's, not the record's."""
    pl, h = CirclePlanets(), 60.0
    e = pl.from_sun("Earth", np.array([-1.0, 0.0, 1.0]))
    r = 20000.0
    s = np.hstack([e[1] + [r, 0, 0], (e[2] - e[0]) / 2 + [0, np.sqrt(C.GM["Earth"] / r), 0]])[None]
    t, rows = np.arange(21) * h, [s[0]]
    for i in range(20):
        s = C.fly(pl, "Sun", t[i:i + 1], s, t[i + 1:i + 2], 8)
        if i == 5:
            s[0, 3:] += [0, 0, 1e-5]                       # a real 0.01 m/s step
        s[0, 3:] += [2e-6, 0, 0]                           # 2 mm/s a step we don't model
        s[0, :3] += np.array([2e-6, 0, 0]) * h / 2
        rows.append(s[0].copy())
    x, none, acc = np.array(rows), np.zeros(21), np.zeros((20, 3))
    lim = np.full(20, 0.001), np.full(20, 5e-6)            # 5 mm/s a step
    got = C.flown_apart(pl, "Sun", t, x, none, acc, *lim, 2, 20)
    ok(got == [(5, 6)], f"an event near a planet is cut to its own step when the rest is unmodelled gravity {got}")
    far = made_up(kick=(180250.0, [5e-5, 6e-5, 0]))
    z, a = np.zeros(600), np.zeros((599, 3))
    got = C.flown_apart(far[0], "Sun", far[1], far[2], z, a, np.full(599, 0.01), np.full(599, 1e-6), 298, 304)
    ok(got == [(298, 304)], "far from every body an event stays whole")


def part1_chain():
    """A chain of reconstructions with a file used in two parts and a stretch none covers; and solutions that meet in
    position only."""
    class Track:
        def __init__(self, a, b):
            self.t, self.centre = np.arange(a, b + 1, 3600.0), 10
    at = lambda s: C.iso(float(s))
    tdb = lambda s: C.utc(float(s)).replace(tzinfo=None) + C.dt.timedelta(seconds=C.hf.tdb_minus_utc_s(C.utc(float(s))))
    a = 6e8
    tracks = {"long": Track(a, a + 40 * 3600), "fine": Track(a + 10 * 3600, a + 20 * 3600)}
    entry = lambda name, file, **k: {"name": name, "file": file, "kind": "tracked", **k}
    man = {"horizonsId": "1", "files": [entry("one", "long", partTo=tdb(a + 10 * 3600).isoformat()), entry("two", "fine", usedFrom=at(a + 15 * 3600), usedTo=tdb(a + 16 * 3600).isoformat()),
                                        entry("three", "long", partFrom=at(a + 30 * 3600))],
           "cleaned": {"from": at(a), "files": ["one", "two", "three"], "gaps": [{"from": at(a + 20 * 3600), "to": at(a + 30 * 3600)}]}}
    keep = C.track_for, C.local_path, C.file_planets
    C.track_for, C.local_path, C.file_planets = lambda p, *_: tracks[p], lambda _, e: e["file"], lambda *_: "none"
    try:
        got = [(round((s["start"] - a) / 3600), round((s["end"] - a) / 3600), s["afterGap"]) for s in C.cleaned_files(man, "none")]
        ok(got == [(0, 10, False), (10, 20, False), (30, 40, True)], f"one file in two parts, with another and a declared gap in between {got}")
        man["cleaned"]["gaps"] = []
        try:
            C.cleaned_files(man, "none")
            stopped = False
        except SystemExit:
            stopped = True
        ok(stopped, "a gap nobody declared is an error")
    finally:
        C.track_for, C.local_path, C.file_planets = keep
    C.ENDS.clear()
    C.ENDS["long"] = [(0, 10), (30, 40)]
    ok(C.job_ends(None, ("long", 1, 32, 38, "")) == (30, 40) and C.job_ends(None, ("long", 1, 0, 9, "")) == (0, 10), "each part of a file keeps its own first and last row")
    C.ENDS.clear()
    _, t, x = made_up(n=12)

    class Table:
        plain = True
        table_at = lambda self, *_: (t, x, 6, C.hermite)
    Table.t = t
    np.full(x.shape[0] * 600, 1e9)              # memory with something in it
    e = C.spoiled(Table(), 10, 11, None)
    ok(e[2] < 1e-3, f"a step at a file's last row: no velocity error made up from nothing ({e[2]:.2g} m/s)")
    day = 86400.0
    ev = [{"et": a + q * day, "flags": [f]} for q, f in ((0.2, "possible-burn"), (35.1, "possible-burn"), (17, "possible-burn"), (70, "listed-burn"), (-35, "possible-burn"))]
    C.mark_arc_joins(ev, {"at": at(a), "from": at(a - 5 * day), "everyDays": 35, "withinHours": 12})
    ok([e["flags"][0] for e in ev] == ["arc-join", "arc-join", "possible-burn", "listed-burn", "possible-burn"],
       "steps at the solutions' own interval are told from burns, published burns and steps before it")


def part1_centres():
    """A craft's path relative to any outer planet's system, and the older DE-118 axes."""
    import spk_arrays as A
    pl = A.Planets.__new__(A.Planets)
    still = lambda x: (0.0, 1e9, np.array([[0.0, 1e9, x, 0.0, 0.0, 0.0, 0.0, 0.0]]))
    pl.seg, pl.small = {**{k: still(k * 100.0) for k in range(5, 10)}, 10: still(3.0)}, {}
    got = [A.Centres(None, pl)(k, np.array([50.0]))[0] for k in range(5, 10)]
    ok(np.allclose(got, [[k * 100 - 3, 0, 0, 0, 0, 0] for k in range(5, 10)]), "a file relative to Jupiter's, Saturn's, Uranus's, Neptune's or Pluto's system is put on that system")
    # NAIF's toolkit (N67), pxform("DE-118", "J2000"): the first index is J2000's
    naif = [[9.9992567914061581e-01, -1.1181514973402329e-02, -4.8590038153592703e-03],
            [1.1181514992482714e-02, 9.9993748453824161e-01, -2.7162594714247041e-05],
            [4.8590037714515812e-03, -2.7170448043105613e-05, 9.9998819460237420e-01]]
    ok(np.abs(A.J2000_TO_DE118.T - naif).max() < 1e-15, "DE-118 to J2000: the matrix NAIF's toolkit has")

    class File:
        def __init__(self, path):
            self.segments = [{"target": 5, "centre": 0, "type": 2, "frame": 17, "et0": 0.0, "et1": 1.0}]
    keep, A.SPK = A.SPK, File
    try:
        A.Planets("made up")
        stopped = False
    except SystemExit:
        stopped = True
    finally:
        A.SPK = keep
    ok(stopped, "planets in another frame are an error, not read as J2000")


def part1_own_planets():
    """The planets a craft's own file carries: DE-118 axes, and two time segments for each planet."""
    import spk_arrays as A
    data, segs = [], []
    for a, x in ((0.0, 1e6), (100.0, 2e6)):             # Jupiter at x + 10 km/s from the segment's start, the Sun at 0
        for k in (5, 10):                               # the one record reaches 50 s past the segment on both sides
            begin = len(data) + 1
            data += [a + 50, 100.0, *((x + 500, 1000.0) if k == 5 else (0.0, 0.0)), 0.0, 0.0, 0.0, 0.0, a - 50, 200.0, 8.0, 1.0]
            segs.append({"target": k, "centre": 0, "type": 2, "frame": 4, "et0": a, "et1": a + 100, "begin": begin, "end": len(data)})

    class File:
        def __init__(self, path):
            self.segments, self.order, self.data = segs, "<", np.array(data, "<f8").tobytes()
    keep, A.SPK = A.SPK, File
    try:
        pl = A.Planets("made up")
        p, v = pl.barycentre_from_sun(5, np.array([20.0, 90.0, 120.0, 190.0]))
        axis = A.J2000_TO_DE118[0]                      # DE-118's x axis in J2000
        ok(np.allclose(p, np.outer([1e6 + 200, 1e6 + 900, 2e6 + 200, 2e6 + 900], axis), rtol=0, atol=1e-6) and np.allclose(v, np.outer([10.0] * 4, axis)),
           "planets in DE-118 axes and two time segments: each time read from its own segment, turned to J2000")
        ok(pl.covers(0.0, 200.0) and not pl.covers(0.0, 210.0), "the segments together are what the planet file covers")
        try:
            pl.barycentre_from_sun(5, np.array([20.0, 210.0]))
            stopped = False
        except ValueError:
            stopped = True
        ok(stopped, "a time in none of the segments is an error")
        own = segs[2:]                                  # the craft's file: later times only
        File.__init__ = lambda self, path: vars(self).update(segments=own if path == "own" else [{**s, "frame": 1} for s in segs[:2]], order="<", data=np.array(data, "<f8").tobytes())
        p, _ = A.Planets("whole", "own").barycentre_from_sun(5, np.array([20.0, 120.0]))
        ok(np.allclose(p, [[1e6 + 200, 0, 0], (2e6 + 200) * axis], rtol=0, atol=1e-6), "a craft's own planets where it has them, the whole planet file elsewhere")
    except SystemExit as e:
        ok(False, f"planets in DE-118 axes and two time segments ({e})")
    finally:
        A.SPK = keep


def part1_takes_over():
    """The reconstructions join on to the served file in use where they start, not the last one served."""
    spans = [{"name": n, "start": a, "end": b} for n, a, b in (("design", 0.0, 100.0), ("later", 100.0, 900.0))]
    got = [(C.in_use_at(spans, t) or {}).get("name") for t in (50.0, 100.0, 500.0, 0.0)]
    ok(got == ["design", "design", "later", None], f"the file in use where the reconstructions start {got}")
    ok(C.in_use_at([], 5.0) is None, "nothing served: no join")
    seen, keep = [], (C.cleaned_files, C.check_spans, C.planet_jumps)
    C.cleaned_files = lambda *_: [{"name": "ours", "start": 50.0, "end": 60.0}]
    C.check_spans = lambda craft, man, ours, jobs, before=None: seen.append(before) or ([{"rows": [0, 0]}], [], [], [], [])
    C.planet_jumps = lambda *_: []
    try:
        C.cleaned_part("none", {"cleaned": {"why": ""}}, spans, 1)
    finally:
        C.cleaned_files, C.check_spans, C.planet_jumps = keep
    ok(seen == [spans[0]], "cleaned_part joins from that file")


def part1_positions():
    """Held Horizons rows that give positions only: read when asked for, never taken for states."""
    import tempfile
    text = """Ephemeris / API_USER Fri Nov 27 19:06:00 2026 Pasadena, USA
Center body name: Sun (10)
Start time      : A.D. 1979-Jul-05 12:00:00.0000 UT
Output units    : AU-D
Output type     : GEOMETRIC cartesian states
Reference frame : Ecliptic of J2000.0
$$SOE
2444060.0, A.D. 1979-Jul-05 12:00:00.0000, -3.0E+00,  0.0E+00,  0.0E+00,
$$EOE
"""
    keep = C.source_store.HORIZONS
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "build_voyager"))
        with open(os.path.join(d, "build_voyager", "-99_x.txt"), "w") as f:
            f.write(text)
        C.source_store.HORIZONS = d
        try:
            et, x = C.held_rows(-99, "2022-08-19", positions=True)
            ok(len(et) == 1 and np.allclose(x[0, :3], [-3 * C.AU_KM, 0, 0]) and np.isnan(x[0, 3:]).all(), "a row with positions only has no velocity")
            ok(len(C.held_rows(-99, "2022-08-19")[0]) == 0 and len(C.held_rows(-98, "2022-08-19", positions=True)[0]) == 0,
               "it isn't read where states are asked for, nor for another craft")
        finally:
            C.source_store.HORIZONS = keep


def part2_own_planets():
    """Voyager 2's design file on the DE-118 planets it carries: the planets as NAIF's toolkit reads them, no jump where it changes
    centre, and every held Sun-centred Horizons row of it, near the planets too."""
    import spk_arrays as A
    p = os.path.join(C.source_store.SOURCES, "naif", "voyager_2", "Voyager_2.m05016u.merged.bsp")
    if not os.path.exists(p):
        print("skip own-planets test: Voyager 2's design file not held")
        return
    pl = A.Planets(p)
    tr = A.RawTrack(p, -32, pl)
    ends = [(a, k) for a, _, k, _, _ in tr.pieces[1:-1]]                 # the last piece is a different solution, after Horizons leaves the file
    seams = [float(tr.seam[np.argmin(np.abs(tr.t - a))]) for a, _ in ends]
    ok(len(seams) == 9 and max(seams) < 1e-5, f"design path: its {len(seams)} centre changes meet on the file's own planets (worst {max(seams) * 1e6:.1f} mm)")
    et, x = C.held_rows(-32, "2022-08-19", positions=True)
    m = (et > tr.t[0]) & (et < C.et_of(C.dt.datetime(1989, 8, 29, 7, tzinfo=C.dt.timezone.utc)))
    if m.any():
        worst = float(np.linalg.norm(tr.states(et[m])[:, :3] - x[m, :3], axis=1).max())
        ok(worst < 0.002, f"design path on its own planets: {m.sum()} held Horizons rows, near the planets too (worst {worst * 1000:.2f} m)")
    else:
        print("skip design path against Horizons: no rows held")
    try:
        import spiceypy as sp
    except ImportError:
        return
    sp.kclear()
    sp.furnsh(p)
    worst = 0.0
    for lo, hi in ((tr.t[0], tr.pieces[-1][0]), (tr.pieces[-1][0], tr.t[-1])):
        et = np.linspace(lo + 1, hi - 1, 150)
        for name, number in (("Earth", 399), ("Moon", 301), ("Jupiter", 5), ("Saturn", 6), ("Uranus", 7), ("Neptune", 8)):
            ref = np.array([sp.spkgeo(number, t, "J2000", 10)[0] for t in et])
            got = np.hstack(pl.state_from_sun(name, et))
            worst = max(worst, float(np.linalg.norm(got[:, :3] - ref[:, :3], axis=1).max()), 1e4 * float(np.linalg.norm(got[:, 3:] - ref[:, 3:], axis=1).max()))
    sp.kclear()
    ok(worst < 2e-5, f"planets in the design file, both time segments: read as NAIF's toolkit reads them (worst {worst * 1e5:.2f} cm)")


def part2_de118():
    """Voyager 2's design path (type 1, DE-118) against the Horizons rows we hold of the same path: relative to Uranus and
    Neptune, where no planet's place comes in, and relative to the Sun, where the frame's smallest turn (0.53") is thousands of km."""
    import glob
    import spk_arrays as A
    folder = os.path.join(C.source_store.SOURCES, "naif", "voyager_2")
    design, moons = os.path.join(folder, "Voyager_2.m05016u.merged.bsp"), {7: (799, "vgr2.ura182.bsp"), 8: (899, "nep097.bsp")}
    de = os.path.join(C.source_store.SOURCES, "naif", "generic", "de440s.bsp")
    daily = os.path.join(C.source_store.HORIZONS, "build_voyager", "-32_1977-08-21_1999-01-01_1d.txt")
    if not all(map(os.path.exists, (design, de, daily, *(os.path.join(folder, f) for _, f in moons.values())))):
        print("skip DE-118 test: Voyager 2's design file or its Horizons rows not held")
        return
    e = np.radians(C.OBLIQUITY_J2000_DEG)
    ecliptic = np.array([[1, 0, 0], [0, np.cos(e), np.sin(e)], [0, -np.sin(e), np.cos(e)]])        # x @ this: to the equator

    def rows(text):
        q = [z.split(",") for z in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()]
        at = [C.dt.datetime.strptime(z[1].strip()[5:25], "%Y-%b-%d %H:%M:%S").replace(tzinfo=C.dt.timezone.utc) for z in q]
        return np.array([C.et_of(t) for t in at]), np.array([[float(v) for v in z[2:5]] for z in q]) @ ecliptic
    pieces = A.RawTrack(design, -32, A.Planets(de)).pieces
    tables = []
    for p in glob.glob(os.path.join(C.source_store.HORIZONS, "check_horizons", "tour_*.txt")):
        with open(p) as f:
            tables.append(f.read())
    # The planet's own offset from its system's centre comes from a satellite file: at Uranus of the solution Horizons uses to
    # the metre, at Neptune an older one (Triton moves it by up to 0.25 km). The 0.53" turn is 11 km in the farthest rows.
    for centre, limit in ((7, 0.001), (8, 0.5)):
        planet, name = moons[centre]
        spk = A.SPK(os.path.join(folder, name))
        offs = [(s["et0"], s["et1"], A.chebyshev_table(spk, s)) for s in spk.segments if s["target"] == planet and s["centre"] == centre]
        path, n, worst = next(q[3] for q in pieces if q[2] == centre), 0, 0.0
        for text in tables:
            head = text.split("$$SOE")[0]
            if "(-32)" not in head or f"({planet})" not in head or "KM-S" not in head or "Ecliptic of J2000" not in head:
                continue
            et, x = rows(text)
            off = next(A.chebyshev(table, et) for a, b, table in offs if a <= et[0] and et[-1] <= b)
            n, worst = n + len(et), max(worst, float(np.linalg.norm(path(et)[:, :3] - off - x, axis=1).max()))
        ok(n and worst < limit, f"DE-118 path about {planet}: {n} held Horizons rows relative to the planet (worst {worst * 1000:.2f} m)")
    with open(daily) as f:
        et, x = rows(f.read())
    x *= C.AU_KM
    last, n, worst = C.et_of(C.dt.datetime(1989, 8, 29, tzinfo=C.dt.timezone.utc)), 0, 0.0      # Horizons changes files that day
    for a, b, centre, path, _ in pieces:
        m = (et > a) & (et < min(b, last))
        if centre == 10 and m.any():
            n, worst = n + int(m.sum()), max(worst, float(np.linalg.norm(path(et[m])[:, :3] - x[m], axis=1).max()))
    ok(n and worst < 0.002, f"DE-118 path about the Sun: {n} held Horizons rows (worst {worst * 1000:.2f} m)")
    try:
        import spiceypy as sp
    except ImportError:
        return
    sp.kclear()
    sp.furnsh(design)
    worst = 0.0
    for a, b, centre, path, _ in pieces:
        et = np.linspace(a + 1, b - 1, 200)
        ref = np.array([sp.spkgeo(-32, t, "J2000", centre)[0] for t in et])
        worst = max(worst, float(np.linalg.norm(path(et)[:, :3] - ref[:, :3], axis=1).max()))
    sp.kclear()
    ok(worst < 2e-5, f"DE-118 path: all {len(pieces)} pieces read as NAIF's toolkit reads them (worst {worst * 1e5:.2f} cm)")


def reader(craft):
    """Our reading of each file against NAIF's own toolkit at 1,500 moments, for every file type we meet."""
    try:
        import spiceypy as sp
    except ImportError:
        print("skip reader test: spiceypy not installed")
        return
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    entries = [e for e in man["files"] if e.get("url") and not e.get("shared") and not e.get("body")]      # "body": an asteroid's path
    paths = [local_path(craft, e) for e in entries]
    if not all(map(os.path.exists, paths)):
        return
    C.add_small(craft, man)
    target = int(man["horizonsId"])
    named = [n for b in man.get("smallBodies", []) for n in C.ephemerides(b)]
    bodies = [local_path(craft, next(e for e in man["files"] if e["name"] == n)) for n in named]
    rng, worst, types = np.random.default_rng(1), 0.0, set()
    for p, e in zip(paths, entries):
        de = C.file_planets(craft, man, e)
        tr = C.track_for(p, target, de)
        types |= set(tr.types)
        de = de if isinstance(de, tuple) else (de,)
        cover = sp.stypes.SPICEDOUBLE_CELL(2000)
        sp.spkcov(de[0], 3, cover)         # a prediction can run past its own planet file
        end = min(tr.t[-1], sp.wnfetd(cover, sp.wncard(cover) - 1)[1])
        et = np.sort(rng.uniform(tr.t[0] + 1, end - 1, 1500 // len(paths) + 50))
        sp.kclear()
        # The manifest's asteroid orbit wins over the one a file carries, as in our reading; but one that holds a path of the
        # craft too (Deep Space 1's optical file at Borrelly) mustn't cover the path under test, so it goes in first.
        for q in (*de, *(b for b in bodies if b in paths), p, *(b for b in bodies if b not in paths)):
            sp.furnsh(q)
        ref = np.array([sp.spkgeo(target, t, "J2000", tr.centre)[0] for t in et])
        worst = max(worst, float(np.nanmax(np.linalg.norm(tr.states(et)[:, :3] - ref[:, :3], axis=1))))
    for b in man.get("smallBodies", []):
        for _, (a, z, _) in zip(range(6), C.planets_for(C.file_planets(craft, man, e)).small[b["name"]][1]):
            et = np.linspace(a + 1, z - 1, 60)
            ref = np.array([sp.spkgeo(b["naifId"], t, "J2000", 10)[0] for t in et])
            worst = max(worst, float(np.linalg.norm(C.planets_for(C.file_planets(craft, man, e)).state_from_sun(b["name"], et)[0] - ref[:, :3], axis=1).max()))
    sp.kclear()
    ok(worst < 2e-5, f"{craft}: file types {sorted(types)} read as NAIF's toolkit reads them (worst {worst * 1e5:.2f} cm)")


def part2(craft):
    folder = os.path.join(C.CHECKS, craft)
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    if not all(os.path.exists(local_path(craft, e)) for e in man["files"] if e.get("url")):
        print(f"skip {craft}: raw files not held (tools/fetch_trajectory_files.py {craft})")
        return
    r, spans = C.run_check(craft, 3)
    with open(os.path.join(folder, "flags.json")) as f:
        ok(json.loads(json.dumps(r)) == json.load(f), f"{craft}: committed flags come out again")
    ev = r["events"]
    p = os.path.join(folder, "known.json")
    if os.path.exists(p):
        with open(p) as f:
            known = json.load(f)
        if "velocitySpikes" in known:
            win = [(e["dontInterpolate"]["from"], e["dontInterpolate"]["to"]) for e in ev if "dontInterpolate" in e]
            miss = [t for t in known["velocitySpikes"]["epochsUtc"] if not any(a <= t <= b for a, b in win)]
            ok(not miss, f"{craft}: all {len(known['velocitySpikes']['epochsUtc'])} known velocity spikes are in a flagged window {miss}")
        miss, joins = [], [e for e in ev if e["flags"][0] in ("solution-jump", "file-join")]
        for c in known["positionJumps"]["cases"]:
            day = c["from"][:10] if c["from"] in known["positionJumps"].get("exceptions", {}) else None
            q = [e["gapKm"] for e in joins if (e["from"][:10] == day if day else c["from"] <= e["to"] and e["from"] <= c["to"])]
            if not q or max(q) < 0.5 * c["gapKm"]:
                miss.append((c["from"], c["gapKm"], q))
        ok(not miss, f"{craft}: all {len(known['positionJumps']['cases'])} known position jumps found {miss}")
    if not spans:           # no file behind the record is public: the served rows were checked by themselves, and against the reconstructions
        if "cleaned" in r:
            ok(all(q["rows"] for q in r["cleaned"]["served"]), f"{craft}: Horizons' rows compared with the reconstructions in every year")
        else:               # nor is any reconstruction (Hayabusa): only the served rows can be tested
            ok(all(z["rows"] and "events" in z for z in r["horizonsOnly"]), f"{craft}: Horizons' rows held and checked by themselves")
    elif os.path.isdir(os.path.join(C.source_store.HORIZONS, "fit_horizons_path")):
        h = C.compare_horizons(spans, r, r["horizonsId"])
        ok(h["rows"] and h["worstKm"] < 0.002, f"{craft}: {h['rows']} held Horizons rows are the files' own values (worst {h['worstKm'] * 1000:.1f} m)")
        for w in h["differs"]:
            ok(w["km"] <= w["maxKm"], f"{craft}: {w['from'][:10]} to {w['to'][:10]}, {w['rows']} rows of a file we don't hold, within {w['km']:.1f} km (limit {w['maxKm']})")
        ok(not h["unexplained"], f"{craft}: every wrong Horizons row ({h['spoiled']}) is in a flagged window {h['unexplained'][:5]}")


def part3(craft):
    """The exported file, where one is held, read back with NAIF's toolkit."""
    import export_clean_spk as X
    if os.path.exists(os.path.join(X.CLEAN, craft, "SHA256SUMS")):
        FAILS.extend(X.verify(craft))


if __name__ == "__main__":
    if len(sys.argv) > 1:               # one craft, in its own process
        reader(sys.argv[1])
        part2(sys.argv[1])
        part3(sys.argv[1])
        sys.exit(1 if FAILS else 0)
    part1()
    part1_small()
    part1_giants()
    part1_one_moment()
    part1_systems()
    part1_range()
    part1_apart()
    part1_at_once()
    part1_chain()
    part1_centres()
    part1_own_planets()
    part1_takes_over()
    part1_positions()
    part2_de118()
    part2_own_planets()
    craft = [c for c in sorted(os.listdir(C.CHECKS)) if os.path.exists(os.path.join(C.CHECKS, c, "flags.json"))]
    with ThreadPoolExecutor(5) as pool:
        for c, r in zip(craft, pool.map(lambda c: subprocess.run([sys.executable, __file__, c], capture_output=True, text=True), craft)):
            print(r.stdout, end="")
            if r.returncode:
                print(r.stderr, end="")
                FAILS.append(c)
    print(f"{len(FAILS)} failed" if FAILS else "all passed")
    sys.exit(1 if FAILS else 0)
