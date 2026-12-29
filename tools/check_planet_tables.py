#!/usr/bin/env python3
"""Craft files made on an older planet table: the move to today's planets (tools/planet_tables.py), and every file's record of its table.

    tools/.venv/bin/python tools/check_planet_tables.py [--checks DIR]

Part 1 needs no files: a craft flown by gravity between made-up planets, and the same tracking read on another table. The moved
path must be the path that gravity gives on the new planets, and a planet-centred part mixed with an unmoved Sun-centred one must jump.
Part 2 runs where the files are held: Voyager 1 and 2, Pioneer 10 and 11. The changes of centre close (that is how the move is made, so it
proves nothing by itself), and the distances to the tracked files are what they were, the places where the move makes them worse included.
Part 3 reads data/horizons-check/<craft>/files.json (or --checks DIR): each file has "madeWith", its table is known, and a file on an older
table is converted, or harmless with a number (worked out again where the file is held), or its path breaks at each change of centre.
A table nobody states and nothing shows passes where the worst table it could be moves the planets by 10 km or less, as recorded in the
file's "atMostKm" (user, 2026-12-28); any other is listed by name with its reason in UNSETTLED, and one that isn't listed fails.
"""
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch_trajectory_files as F  # noqa: E402
import planet_tables as P  # noqa: E402
import spk_arrays as A  # noqa: E402

FAILS = []
NOT_PUBLIC = "Horizons' rows, from files that aren't public: no table stated and no worst case known"
UNSETTLED = {           # (craft, file, start of the stretch for Horizons' rows): why. Unknown tables that could matter, or have no number
    ("hayabusa", "servedOnly", "2009-01-26T05:00:00"): NOT_PUBLIC,
    ("hayabusa2", "servedOnly", "2014-12-03T07:00:00"): NOT_PUBLIC,
    ("juice", "juice_orbc_000120_230414_310721_v01", None): "up to 68 km at Jupiter in 2031, in the planned part",
    ("juice", "juice_orbc_000121_230414_310721_v01", None): "up to 68 km at Jupiter in 2031, in the planned part",
    ("new_horizons", "servedOnly", "2006-01-19T19:51:00"): NOT_PUBLIC,
    ("new_horizons", "servedOnly", "2007-03-19T00:00:00"): NOT_PUBLIC,
    ("new_horizons", "servedOnly", "2021-10-01T00:00:00"): NOT_PUBLIC,
    ("osiris_rex", "64_pred_20210424_20231001_od317_v0.1", None): "a prediction that isn't public: no worst case known",
    ("psp", "servedOnly", "2025-06-25T06:00:00"): NOT_PUBLIC,
    ("stereo_b", "servedOnly", "2014-09-28T17:00:00"): NOT_PUBLIC,
    ("stereo_b", "servedOnly", "2016-09-12T23:20:00"): NOT_PUBLIC,
}
AU, DAY = 149597870.7, 86400.0


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


# ------------------------------------------------------------ 1: made up
class Circles:
    """Earth, Jupiter and Saturn on circles; another table has them a little farther out and a little turned."""
    R = {3: 1.0, 5: 5.2, 6: 9.5}
    PHASE = {3: 0.0, 5: 0.0, 6: 2.0}

    def __init__(self, scale=1.0, turn=0.0):
        self.scale, self.turn, self.seg = scale, turn, {10: 1, 3: 1, 399: 1, 5: 1, 6: 1}

    def inside(self, et):
        return np.ones(np.shape(et), bool)

    def barycentre_from_sun(self, k, et):
        et, r = np.asarray(et, float), self.R[k] * AU * self.scale
        w = np.sqrt(P.GM[10] / (self.R[k] * AU) ** 3)
        a = w * et + self.PHASE[k] + self.turn * k
        z = 0 * a
        return r * np.stack([np.cos(a), np.sin(a), z], 1), r * w * np.stack([-np.sin(a), np.cos(a), z], 1)

    def state_from_sun(self, name, et):
        return self.barycentre_from_sun({"Earth": 3, "Jupiter": 5, "Saturn": 6}[name], et)

    def place(self, k, t):
        return np.hstack(self.barycentre_from_sun(k, np.array([t])))[0]


def flown(planets, t0, y0, t1):
    """Gravity of the Sun and the three planets, written out on its own here: not the code under test."""
    from scipy.integrate import solve_ivp

    def slope(t, y):
        acc = -P.GM[10] * y[:3] / np.linalg.norm(y[:3]) ** 3
        for k in Circles.R:
            p = planets.place(k, t)[:3]
            acc = acc + P.GM[k] * ((p - y[:3]) / np.linalg.norm(p - y[:3]) ** 3 - p / np.linalg.norm(p) ** 3)
        return np.r_[y[3:], acc]
    return solve_ivp(slope, (t0, t1), y0, method="DOP853", rtol=1e-12, atol=1e-6, max_step=2 * DAY, dense_output=True)


def aimed(planets, t0, r0, t1, r1, v):
    for _ in range(12):
        s = flown(planets, t0, np.r_[r0, v], t1)
        miss = s.y[:3, -1] - r1
        if np.linalg.norm(miss) < 1e-3:
            return s
        J = np.stack([(flown(planets, t0, np.r_[r0, v + e], t1).y[:3, -1] - s.y[:3, -1]) / 1e-4 for e in np.eye(3) * 1e-4], 1)
        v = v - np.linalg.solve(J, miss)
    raise SystemExit("check_planet_tables: the made-up flight doesn't reach Jupiter")


class Track:
    centre = 10

    def __init__(self, pieces, path):
        self.pieces, self.states = pieces, path


def made_up():
    """The same tracking read on two tables: the craft at the same places from Earth and from Jupiter, gravity in between."""
    old, new = Circles(1 - 4e-7, 3e-7), Circles()
    t0, t1, t2 = 0.0, 600 * DAY, 900 * DAY
    from_earth, v0 = np.array([2e6, 1e6, 3e5]), new.place(3, t0)[3:] * 1.31 + np.array([0, 0, .3])
    there = flown(new, t0, np.r_[new.place(3, t0)[:3] + from_earth, v0], t1).y[:3, -1]
    w = np.sqrt(P.GM[10] / (Circles.R[5] * AU) ** 3)
    Circles.PHASE[5] = np.arctan2(there[1], there[0]) - w * t1 + 0.08        # Jupiter is a little ahead when the craft comes by
    b = flown(new, t0, np.r_[new.place(3, t0)[:3] + from_earth, v0], t1)
    from_jupiter = b.y[:3, -1] - new.place(5, t1)[:3]
    a = aimed(old, t0, old.place(3, t0)[:3] + from_earth, t1, old.place(5, t1)[:3] + from_jupiter, v0)
    then = flown(old, t1, a.y[:, -1], t2)               # what the old file holds after Jupiter

    def path(et):
        et = np.asarray(et, float)
        return np.where((et <= t1)[:, None], a.sol(np.clip(et, t0, t1)).T, then.sol(np.clip(et, t1, t2)).T)
    day = DAY / 24
    m = P.Moved(Track([(t0, t0 + day, 399), (t0 + day, t1 - day, 10), (t1 - day, t1, 5), (t1, t2, 10)], path), old, new)
    et = np.linspace(t0, t1, 60)
    before, after = (np.linalg.norm((path(et) + x - b.sol(et).T)[:, :3], axis=1).max() for x in (0, m.at(et)))
    ok(before > 100 and after < 1, f"between two planets the moved path is the one gravity gives on the new planets: {before:,.0f} km off before, {after * 1000:,.0f} m after")
    ok(all(q["gapKm"] < 0.001 for q in m.switches) and m.switches[1]["offKm"] > 100,
       f"its changes of centre close, where a planet-centred part on the new planets beside an unmoved one jumps {m.switches[1]['offKm']:,.0f} km")
    ok(len(m.extrapolated) == 1 and m.extrapolated[0] == (t1, t2) and m.is_extrapolated(t1 + DAY) and not m.is_extrapolated(t0 + 2 * DAY),
       "after the last planet it is carried on, and says so; between planets it isn't")
    onward = flown(new, t1, path([t1])[0] + m.offset(5, np.array([t1]))[0], t2)
    et = np.linspace(t1 + 1, t2, 30)
    ok(np.linalg.norm((path(et) + m.at(et) - onward.sol(et).T)[:, :3], axis=1).max() < 1, "carried on, it is the path gravity gives from the last planet's own move")
    same = P.Moved(Track(m.track.pieces, path), new, new)
    ok(np.abs(same.at(np.linspace(t0, t2, 50))).max() < 1e-6, "a file already on today's planets isn't moved")
    for pieces, why in (([(t0, t1, 10)], "comes near no planet"), ([(t0, t0 + day, 399), (t0 + 5 * day, t1, 10)], "has a hole")):
        try:
            P.Moved(Track(pieces, lambda et: np.tile([4 * AU, 4 * AU, 4 * AU, 0, 0, 0.0], (len(et), 1))), old, new)
            ok(False, f"a path that {why} is refused")
        except SystemExit:
            ok(True, f"a path that {why} is refused")


# ------------------------------------------------------------ 2: held files
# craft: (NAIF number, file, end, changes of centre, {(tracked file, near): (km before, km after), the median over its span})
HELD = {
    "voyager_2": (-32, "Voyager_2.m05016u.merged.bsp", "1989-08-29T08:00:00", 8, {
        ("vgr2_jup230.bsp", 5): (942, 1213), ("vgr2_sat337.bsp", 6): (3585, 3810), ("vgr2_sat337.bsp", 10): (5009, 5393),
        ("vgr2.ura182.bsp", 7): (5341, 2207), ("vgr2.ura182.bsp", 10): (7420, 10787),
        ("vgr2_nep097.bsp", 8): (13481, 1464), ("vgr2_nep097.bsp", 10): (13732, 6412)}),
    "voyager_1": (-31, "Voyager_1.a54206u_V0.2_merged.bsp", "1985-12-30T00:00:00", 5, {
        ("vgr1_jup230.bsp", 5): (2746, 2928), ("vgr1_sat337.bsp", 6): (2573, 2976), ("vgr1_sat337.bsp", 10): (9557, 9626)}),
    "pioneer_10": (-23, "p10-a.bsp", "1990-01-01T00:00:00", 3, {}),
    "pioneer_11": (-24, "p11-a.bsp", "1990-01-01T00:00:00", 5, {("p11_sat336.bsp", 6): (1944, 1206)}),
}


def held():
    today = os.path.join(F.SHARED, P.TODAY + ".bsp")
    for craft, (target, name, end, changes, far) in HELD.items():
        path = os.path.join(F.NAIF, craft, name)
        if not (os.path.exists(path) and os.path.exists(today) and all(os.path.exists(os.path.join(F.NAIF, craft, f)) for f, _ in far)):
            print(f"skip {craft}: its files aren't held")
            continue
        old, new = A.Planets(path), A.Planets(today)
        m = P.Moved(A.RawTrack(path, target, old), old, new, end=(dt.datetime.fromisoformat(end) - dt.datetime(2000, 1, 1, 12)).total_seconds())
        off, left, dv = (max(q[k] for q in m.switches) for k in ("offKm", "gapKm", "dvMs"))
        ok(len(m.switches) == changes and left < 0.001 and dv < 0.1,
           f"{craft}: {changes} changes of centre close to {left * 1e5:.0f} cm (up to {off:,.0f} km before), at most {dv:.3f} m/s left")
        for f in sorted({f for f, _ in far}):
            q = A.RawTrack(os.path.join(F.NAIF, craft, f), target, new)
            ts = np.linspace(max(q.t[0], m.start) + 60, min(q.t[-1], m.end) - 60, 240)
            true = q.states(ts)[:, :3] + (new.barycentre_from_sun(q.centre, ts)[0] if q.centre != 10 else 0)
            was = m.from_sun(ts)
            d = [np.linalg.norm(x[:, :3] - true, axis=1) for x in (was, was + m.at(ts))]
            at = np.array([next(k for a, b, k, _ in reversed(m.parts) if a <= t <= b) for t in ts])
            for k in [k for g, k in far if g == f]:
                b, a = (float(np.median(x[at == k])) for x in d)
                wb, wa = far[f, k]
                ok(abs(b - wb) < 2 + wb * 1e-3 and abs(a - wa) < 2 + wa * 1e-3,
                   f"  from {f} {'between planets' if k == 10 else 'near the planet'}: {b:,.0f} km before, {a:,.0f} after: {'better' if a < b else 'WORSE'}, as recorded")


# ------------------------------------------------------------ 3: the records
def problems(man, moved_by=None, craft=None, listed=UNSETTLED):
    """What is wrong with the records of one files.json: [(file, why)]. moved_by(entry): km its planet moved, where the file is held.
    listed: the unknown tables known by name."""
    out = []
    rows = [e for e in man["files"] if not e.get("shared") and not e.get("body")] + [{"name": "servedOnly", **z} for z in man.get("servedOnly", [])]
    for e in rows:
        r = e.get("madeWith")
        if not r:
            out.append((e["name"], "no record of the planets it was made with (madeWith)"))
            continue
        if lost := [k for k in ("planets", "axes", "distanceScale", "from", "onDE440") if not r.get(k)]:
            out.append((e["name"], "madeWith lacks " + ", ".join(lost)))
            continue
        q, table = r["onDE440"], r["planets"]
        how, km = q.get("how"), q.get("km")
        today = table in ("DE440", "DE441")
        if table == "unknown":
            most = q.get("atMostKm")
            small = isinstance(most, (int, float)) and most <= P.HARMLESS_KM
            if how != "unknown" or not small and (craft, e["name"], e.get("from")) not in listed:
                out.append((e["name"], "planets unknown" + (f", at most {most} km" if most is not None else "") + ", and not listed in UNSETTLED"))
        elif how == "same" and today or how == "converted" and not today:
            pass
        elif how == "harmless" and not today and isinstance(km, (int, float)) and km <= P.HARMLESS_KM:
            real = moved_by(e) if moved_by else None
            if real is not None and abs(real - km) > 0.02 + 0.01 * km:
                out.append((e["name"], f"called harmless at {km} km, and it is {real:.2f}"))
        elif how == "hung" and not today and isinstance(km, (int, float)) and man.get("pathOn") == "horizons":
            pass
        else:
            out.append((e["name"], f"made on {table} and {how!r}{f' ({km} km)' if km is not None else ''}: neither converted nor shown harmless ({P.HARMLESS_KM:.0f} km or less)"))
    return out


def rules():
    def man(planets="DE405", **q):
        kw = {k: q.pop(k) for k in ("pathOn",) if k in q}
        return {"files": [{"name": "f", "madeWith": {"planets": planets, "axes": "a", "distanceScale": "d", "from": "w", "onDE440": q}}, {"name": "de440s", "shared": True}], **kw}
    good = [man("DE440", how="same"), man(how="converted"), man(how="harmless", km=1.4), man(how="hung", km=300, pathOn="horizons"), man("unknown", how="unknown", atMostKm=1.5)]
    bad = [{"files": [{"name": "f"}]}, man("unknown", how="unknown", atMostKm=68), man("unknown", how="unknown"), man("unknown", how="harmless", km=1, atMostKm=1), man(how="same"), man(how="harmless"),
           man(how="harmless", km=400), man(how="hung", km=300), man(how=None), man("DE118", how="unknown"), {"files": [], "servedOnly": [{}]}]
    ok(not any(problems(m) for m in good) and all(problems(m) for m in bad),
       "a record is right when the file is on DE440, converted, harmless with a number, or breaks at its changes; missing, or an older table left as it is, fails")
    far = man("unknown", how="unknown", atMostKm=68)
    ok(not problems(far, craft="x", listed={("x", "f", None): "why"}) and problems(far, craft="y", listed={("x", "f", None): "why"}),
       "an unknown table passes at 10 km or less; above that, or with no number, only where it is listed by name for that craft")
    ok(problems(man(how="harmless", km=1.4), lambda e: 3.0) and not problems(man(how="harmless", km=1.4), lambda e: 1.4), "a harmless number that isn't the file's own fails")


def records(folder):
    import horizons_data_check as C
    today = A.Planets(os.path.join(F.SHARED, P.TODAY + ".bsp")) if os.path.exists(os.path.join(F.SHARED, P.TODAY + ".bsp")) else None
    for craft in sorted(os.listdir(folder)):
        path = os.path.join(folder, craft, "files.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            man = json.load(f)

        def moved_by(e):
            file, table = F.local_path(craft, e), P.file_table(e, F.SHARED)
            if not today or not os.path.exists(file):
                return None
            try:
                own = C.file_planets(craft, man, e)
                old = A.Planets(table) if table and e.get("planets") != e["name"] else C.planets_for(own)
                return P.Own(C.track_for(file, int(man["horizonsId"]), own), old, today).worst()[0]
            except FileNotFoundError:
                return None
        C.add_small(craft, man)
        why = {}
        for name, q in problems(man, moved_by, craft):
            why.setdefault(q, []).append(name)
        n = sum(1 for e in man["files"] if not e.get("shared") and not e.get("body"))
        ok(not why, f"{craft}: {n} files" + ("".join(f"; {len(v)} x {k}: {', '.join(v[:3])}{' ...' if len(v) > 3 else ''}" for k, v in why.items())
                                             or ", each converted, on DE440, near enough, or listed"))
        for (c, name, start), q in UNSETTLED.items():
            if c == craft:
                print(f"     listed, table unknown: {name}{f' from {start[:10]}' if start else ''}: {q}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--checks", default=F.CHECKS, help="folder of the crafts' files.json")
    a = ap.parse_args()
    made_up()
    rules()
    held()
    records(a.checks)
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
