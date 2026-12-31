#!/usr/bin/env python3
"""Clean pass over the planet, moon and small-body data (the counterpart of horizons_data_check.py, which does craft).

Looks for bad rows and bad waypoints before anything is trusted or refitted. Reads only what is held (--elements may ask Horizons).

  1. held rows   every held Horizons response for a body (not craft) in sources/horizons/:
                 - rows out of time order, repeated, or all zeros;
                 - planets, Sun, Moon: each row against JPL's own DE440 file (sources/naif/generic/de440s.bsp),
                   Jupiter's large moons against jup365.bsp. Horizons serves DE441, which agrees with DE440 to metres
                   here, so a misplaced row, a wrong time scale or a wrong centre stands out. secondsOff is the time
                   error that would explain a miss;
                 - bodies no file covers: each row flown to the next by two-body motion about its centre. The miss
                   varies slowly along a good record; a step that misses far more than its neighbours is flagged;
                 - two responses that give the same body at the same moment must agree.
  2. waypoints   data/bodies/planet_fixes.json against DE440, position and velocity; data/bodies/small_body_fixes.json:
                 in order, no repeats, and each waypoint flown to the next with the Sun's, planets' and Moon's pull.
    tools/.venv/bin/python tools/check_body_data.py                  # about 15 s on 12 processes
    tools/.venv/bin/python tools/check_body_data.py --elements       # small bodies drawn from one set of elements
    tools/.venv/bin/python tools/check_body_data.py --write          # also data/body-check/flags.json

Time: Horizons' "UT" is UTC from 1962 (its Earth-rotation file starts 1962-01-20) and UT1 before. 1962 to 1971 uses the
published UTC formulas (they reproduce its rows to a metre); before 1962 the Delta T table engine/planetfixes.js uses,
which is up to 0.76 s off (45 km for Mercury, 23 km for Earth, in 1955), so a miss there is judged by secondsOff.
"""
import argparse
import collections
import glob
import json
import math
import multiprocessing
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HELD = os.path.join(ROOT, "sources", "horizons")
GENERIC = os.path.join(ROOT, "sources", "naif", "generic")
OUT = os.path.join(ROOT, "data", "body-check", "flags.json")
AU, DAY, J2000 = 149597870.7, 86400.0, 2451545.0
OBLIQUITY = math.radians(84381.448 / 3600)     # Horizons' ecliptic of J2000 (IAU 1976)
TO_ECL = np.array([[1, 0, 0], [0, math.cos(OBLIQUITY), math.sin(OBLIQUITY)], [0, -math.sin(OBLIQUITY), math.cos(OBLIQUITY)]])
DE_IDS = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 199, 299, 301, 399}
SAME_AS = {499: 4}                             # Mars and its system's centre: under a metre apart
JUP_IDS = {501, 502, 503, 504, 505, 599}
GM = {10: 132712440041.93938, 0: 132712440041.93938, 399: 398600.435507, 499: 42828.375214, 599: 126686531.9, 699: 37931206.2,
      799: 5793951.3, 899: 6835099.97, 999: 869.6, 5: 126712764.1, 8: 6836527.1, 9: 975.5, 301: 4902.800118}
# A row counts as wrong past these (km). Real disagreement between DE440 and DE441 is far smaller.
LIMIT_KM = {"planet": 5.0, "moon": 1.0}
UT1_UNTIL = 2437684.5                          # 1962-01-20
SECONDS = 0.8                                  # before that
NEAR_EARTH_KM = 3e6
SMALL_KM = 25.0                                # a small body flown from one waypoint to the next (about 60 days)
STEP_RATIO, STEP_FLOOR_KM = 8.0, {"moon": 2.0, "small": 20.0}

LEAPS = [(2441317.5, 10), (2441499.5, 11), (2441683.5, 12), (2442048.5, 13), (2442413.5, 14), (2442778.5, 15), (2443144.5, 16),
         (2443509.5, 17), (2443874.5, 18), (2444239.5, 19), (2444786.5, 20), (2445151.5, 21), (2445516.5, 22), (2446247.5, 23),
         (2447161.5, 24), (2447892.5, 25), (2448257.5, 26), (2448804.5, 27), (2449169.5, 28), (2449534.5, 29), (2450083.5, 30),
         (2450630.5, 31), (2451179.5, 32), (2453736.5, 33), (2454832.5, 34), (2456109.5, 35), (2457204.5, 36), (2457754.5, 37)]
# TAI - UTC before 1972 (USNO tai-utc.dat): from JD, constant, MJD origin, seconds a day
RUBBER = [(2437300.5, 1.4228180, 37300, 0.001296), (2437512.5, 1.3728180, 37300, 0.001296), (2437665.5, 1.8458580, 37665, 0.0011232),
          (2438334.5, 1.9458580, 37665, 0.0011232), (2438395.5, 3.2401300, 38761, 0.001296), (2438486.5, 3.3401300, 38761, 0.001296),
          (2438639.5, 3.4401300, 38761, 0.001296), (2438761.5, 3.5401300, 38761, 0.001296), (2438820.5, 3.6401300, 38761, 0.001296),
          (2438942.5, 3.7401300, 38761, 0.001296), (2439004.5, 3.8401300, 38761, 0.001296), (2439126.5, 4.3131700, 39126, 0.002592),
          (2439887.5, 4.2131700, 39126, 0.002592)]
DELTA_T = [(1955, 31.1), (1960, 33.2), (1965, 35.7)]


def tt_minus_ut(jd):
    """Seconds, for an array of UT Julian dates."""
    jd = np.asarray(jd, float)
    years = 2000 + (jd - J2000) / 365.25
    out = np.interp(years, [y for y, _ in DELTA_T], [s for _, s in DELTA_T])
    for start, c, mjd0, rate in RUBBER:
        out = np.where((jd >= start) & (jd >= UT1_UNTIL), 32.184 + c + (jd - 2400000.5 - mjd0) * rate, out)
    for start, s in LEAPS:
        out = np.where(jd >= start, 32.184 + s, out)
    return out


def to_et(jd, scale):
    """Seconds past J2000 TDB."""
    jd = np.asarray(jd, float)
    if scale == "TDB":
        return (jd - J2000) * DAY
    et = (jd - J2000) * DAY + tt_minus_ut(jd)
    g = 6.239996 + 1.99096871e-7 * et
    return et + 0.001657 * np.sin(g + 0.01671 * np.sin(g))


# ------------------------------------------------------------------ JPL's files
_loaded = []


def jpl(target, centre, et):
    """States (km, km/s), ecliptic J2000, or None if no held file covers the pair."""
    import spiceypy as sp
    target, centre = SAME_AS.get(target, target), SAME_AS.get(centre, centre)
    if target in JUP_IDS or centre in JUP_IDS:
        files = ("jup365.bsp",)
        if not {target, centre} <= JUP_IDS:
            files = ("de440s.bsp", "jup365.bsp")
    else:
        files = ("de440s.bsp",)
    if not ({target, centre} <= DE_IDS | JUP_IDS):
        return None
    for f in ("de440s.bsp", "jup365.bsp"):     # jup365 last: its Jupiter goes with its moons
        p = os.path.join(GENERIC, f)
        if f in files and f not in _loaded:
            if not os.path.exists(p):
                return None
            sp.furnsh(p)
            _loaded.append(f)
    try:
        st = np.array([sp.spkgeo(target, float(e), "J2000", centre)[0] for e in et])
    except sp.utils.exceptions.SpiceyError:
        return None
    return np.hstack([st[:, :3] @ TO_ECL.T, st[:, 3:] @ TO_ECL.T])


# ------------------------------------------------------------------ two-body steps
def drift(gm, r, v, dt):
    """Two-body motion, universal variables, one step per row (arrays)."""
    r0 = np.linalg.norm(r, axis=1); vr = np.einsum("ij,ij->i", r, v) / r0
    alpha = 2 / r0 - np.einsum("ij,ij->i", v, v) / gm
    k = math.sqrt(gm)
    # start at the fraction of a turn (bound) or the straight-line guess
    x = np.where(alpha > 0, k * dt * alpha, np.sign(dt) * k * np.abs(dt) / r0)
    for _ in range(60):
        z = alpha * x * x
        s = np.sqrt(np.abs(z)); small = np.abs(z) < 1e-6
        with np.errstate(all="ignore"):
            C = np.where(small, 0.5 - z / 24 + z * z / 720, np.where(z > 0, (1 - np.cos(s)) / z, (np.cosh(np.minimum(s, 50)) - 1) / -z))
            S = np.where(small, 1 / 6 - z / 120 + z * z / 5040, np.where(z > 0, (s - np.sin(s)) / s ** 3, (np.sinh(np.minimum(s, 50)) - s) / s ** 3))
        F = r0 * vr / k * x * x * C + (1 - alpha * r0) * x ** 3 * S + r0 * x - k * dt
        dF = r0 * vr / k * x * (1 - z * S) + (1 - alpha * r0) * x * x * C + r0
        step = F / dF
        x = x - step
        if np.all(np.abs(step) < 1e-10 * (1 + np.abs(x))):
            break
    z = alpha * x * x
    s = np.sqrt(np.abs(z)); small = np.abs(z) < 1e-6
    with np.errstate(all="ignore"):
        C = np.where(small, 0.5 - z / 24 + z * z / 720, np.where(z > 0, (1 - np.cos(s)) / z, (np.cosh(np.minimum(s, 50)) - 1) / -z))
        S = np.where(small, 1 / 6 - z / 120 + z * z / 5040, np.where(z > 0, (s - np.sin(s)) / s ** 3, (np.sinh(np.minimum(s, 50)) - s) / s ** 3))
    f = 1 - x * x / r0 * C; g = dt - x ** 3 * S / k
    return f[:, None] * r + g[:, None] * v


def step_flags(jd, st, gm, floor):
    """Steps whose two-body miss stands far above their neighbours'. -> [(row, km, usual km)], median km"""
    if len(jd) < 6:
        return [], None
    dt = np.diff(jd) * DAY
    fwd = np.linalg.norm(drift(gm, st[:-1, :3], st[:-1, 3:], dt) - st[1:, :3], axis=1)
    back = np.linalg.norm(drift(gm, st[1:, :3], st[1:, 3:], -dt) - st[:-1, :3], axis=1)
    miss = np.maximum(fwd, back) / dt ** 2 * np.median(dt) ** 2     # the tide's pull grows with the step squared
    bad, w = [], 12
    for i in range(len(miss)):
        near = np.r_[miss[max(0, i - w):max(0, i - 1)], miss[i + 2:i + 2 + w]]
        if len(near) < 4:
            continue
        usual = np.percentile(near, 90)
        if miss[i] > floor and miss[i] > STEP_RATIO * usual:
            bad.append((i, float(miss[i]), float(usual)))
    return bad, float(np.median(miss))


# ------------------------------------------------------------------ held responses
ID = re.compile(r"\((-?\d+)\)\s*$")


def parse(path):
    """A vectors response for a body -> dict, or None (craft, observer tables, errors)."""
    with open(path, encoding="latin1") as f:
        head = f.read(12000)
        m = re.search(r"Target body name: (.*?)\s{2,}\{source: (.*?)\}", head)
        c = re.search(r"Center body name: (.*?)\s{2,}", head)
        if not m or not c or "$$SOE" not in head + f.read(20000):
            return None
        name = m.group(1).strip()
        n = ID.search(name)
        if n and int(n.group(1)) < 0:
            return None
        f.seek(0)
        text = f.read()
    pre, body = text.split("$$SOE", 1)
    cols = [x.strip() for x in re.findall(r"^\s*(JD(?:UT|TDB|CT)\b.*)$", pre, re.M)[-1:]]
    if not cols or "VX" not in cols[0]:
        return None
    scale = "UT" if cols[0].startswith("JDUT") else "TDB"
    ci = ID.search(c.group(1).strip())
    frame = re.search(r"Reference frame\s*: (.*)", pre)
    if not ci or not frame or "Ecliptic" not in frame.group(1):
        return None
    unit = re.search(r"Output units\s*: (\S+)", pre).group(1)
    k, kv = (AU, AU / DAY) if unit.startswith("AU") else (1.0, 1.0 if unit.startswith("KM-S") else 1 / DAY)
    rows = []
    for line in body.split("$$EOE", 1)[0].strip().splitlines():
        p = line.split(",")
        if len(p) < 8:
            return None                         # not CSV
        rows.append([float(p[0]), *(float(x) for x in p[2:8])])
    if not rows:
        return None
    a = np.array(rows)
    small = not n or int(n.group(1)) > 999 or bool(re.match(r"\d+ [A-Z(]", name))
    return {"name": name, "id": None if small else int(n.group(1)), "source": m.group(2).strip(), "centre": int(ci.group(1)), "scale": scale,
            "jd": a[:, 0], "st": np.hstack([a[:, 1:4] * k, a[:, 4:7] * kv])}


def utc(jd):
    import datetime as dt
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=float(jd) - J2000)).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_file(path):
    """-> (summary, flags, thinned rows for the overlap test)"""
    rel = os.path.relpath(path, HELD)
    r = parse(path)
    if r is None:
        return None
    jd, st, flags = r["jd"], r["st"], []
    base = {"body": r["name"], "file": rel}
    d = np.diff(jd)
    for i in np.where(d <= 0)[0]:
        flags.append({**base, "kind": "row-order", "row": int(i + 1), "at": utc(jd[i + 1])})
    for i in np.where(~st.any(axis=1))[0]:
        flags.append({**base, "kind": "zero-row", "row": int(i), "at": utc(jd[i])})
    good = st.any(axis=1)
    good[1:] &= d > 0
    jd, st = jd[good], st[good]
    if not len(jd):
        if r["id"] is not None and r["id"] == r["centre"]:   # a body from itself: zeros, rightly
            flags = []
        return {"body": r["name"], "centre": r["centre"], "source": r["source"], "rows": 0, "scale": r["scale"], "file": rel, "test": "empty"}, flags, None, jd, st
    et = to_et(jd, r["scale"])
    ref = jpl(r["id"], r["centre"], et) if r["id"] is not None else None
    out = {"body": r["name"], "centre": r["centre"], "source": r["source"], "rows": len(jd), "scale": r["scale"], "file": rel}
    if ref is not None:
        dp = st[:, :3] - ref[:, :3]
        miss = np.linalg.norm(dp, axis=1)
        speed = np.linalg.norm(ref[:, 3:], axis=1)
        sec = np.einsum("ij,ij->i", dp, ref[:, 3:]) / speed ** 2
        dv = np.linalg.norm(st[:, 3:] - ref[:, 3:], axis=1) * 1e6
        early = (r["scale"] == "UT") & (jd < UT1_UNTIL)
        limit = LIMIT_KM["moon" if r["id"] in JUP_IDS or r["centre"] in (399, 599) else "planet"]
        # off the path, once the time error allowed before 1961 is taken out
        rest = np.linalg.norm(dp - sec[:, None] * ref[:, 3:], axis=1)
        bad = np.where(early, (np.abs(sec) > SECONDS) | (rest > limit), miss > limit)
        out.update(test="jpl", maxKm=float(np.where(early, rest, miss).max()), maxSec=float(np.abs(sec).max()), maxMmS=float(dv.max()))
        for i in np.where(bad)[0]:
            flags.append({**base, "kind": "off-jpl", "row": int(i), "at": utc(jd[i]), "km": round(float(miss[i]), 3), "secondsOff": round(float(sec[i]), 4)})
    else:
        bad, med = step_flags(jd, st, GM.get(r["centre"], GM[10]), STEP_FLOOR_KM["small" if r["id"] is None else "moon"])
        out.update(test="steps" if med is not None else "too few rows", medianKm=med)
        earth = jpl(399, r["centre"], et) if r["id"] is None else None
        for i, km, usual in bad:
            if earth is not None and np.linalg.norm(st[i:i + 2, :3] - earth[i:i + 2, :3], axis=1).min() < NEAR_EARTH_KM:
                out["earthPass"] = utc(jd[i])               # Earth's pull, not a bad row (Apophis, 2029-04-13)
                continue
            flags.append({**base, "kind": "step", "row": i, "at": utc(jd[i]), "km": round(km, 3), "usualKm": round(usual, 3)})
    # rows on whole hours, for the overlap test
    hour = np.abs(jd * 24 - np.round(jd * 24)) < 1e-6
    key = (r["name"], r["centre"], r["scale"])
    return out, flags, key, jd[hour][:4000], st[hour][:4000, :3]


# ------------------------------------------------------------------ our waypoints
PULLS = [(1, 22031.868551), (2, 324858.592), (399, 398600.435507), (301, 4902.800118), (4, 42828.375816), (5, 126712764.1),
         (6, 37940584.8418), (7, 5794556.4), (8, 6836527.10058), (9, 975.5)]




WATER_ICE = {"alpha": 0.1112620426, "r0": 2.808, "m": 2.15, "n": 5.093, "k": 4.6142}


def fly(st, t0, t1, steps=240, gas=None, sun=None, delay=0.0):
    """A free body about the Sun with the planets' and the Moon's pull (DE440), RK4. km, km/s, ET seconds.
    gas: a comet's push from its own gas, [A1, A2, A3] in AU/day^2 (away from the Sun, along the motion, out of the plane) by
    the standard law (engine/push.js, 'water-ice') or by the one in sun, its strength by the distance `delay` days earlier.
    Without it Borrelly's 60-day steps miss by 820 km."""
    law = WATER_ICE if sun in (None, "water-ice") else sun
    h = (t1 - t0) / steps
    tab = {i: jpl(i, 10, t0 + h / 2 * np.arange(2 * steps + 1))[:, :3] for i, _ in PULLS}

    def acc(k, r, v):
        a = -GM[10] * r / np.linalg.norm(r) ** 3
        if gas:
            back = drift(GM[10], r[None], v[None], np.array([-delay * DAY]))[0] if delay else r
            q = np.linalg.norm(back) / AU / law["r0"]
            out, n = r / np.linalg.norm(r), np.cross(r, v)
            n = n / np.linalg.norm(n)
            a = a + law["alpha"] * q ** -law["m"] * (1 + q ** law["n"]) ** -law["k"] * AU / DAY ** 2 * (gas[0] * out + gas[1] * np.cross(n, out) + gas[2] * n)
        for i, gm in PULLS:
            p = tab[i][k]; d = p - r
            a = a + gm * (d / np.linalg.norm(d) ** 3 - p / np.linalg.norm(p) ** 3)
        return a
    r, v = st[:3].copy(), st[3:].copy()
    for n in range(steps):
        k = 2 * n
        a1 = acc(k, r, v); v2 = v + h / 2 * a1
        a2 = acc(k + 1, r + h / 2 * v, v2); v3 = v + h / 2 * a2
        a3 = acc(k + 1, r + h / 2 * v2, v3); v4 = v + h * a3
        a4 = acc(k + 2, r + h * v3, v4)
        r = r + h / 6 * (v + 2 * v2 + 2 * v3 + v4); v = v + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4)
    return np.r_[r, v]


def check_small(item):
    """One small body's waypoints: in order, and each flown to the next."""
    name, b = item
    flags, a, push = [], np.array(b["fixes"]), b.get("push") or {}
    for i in np.where(np.diff(a[:, 0]) <= 0)[0]:
        flags.append({"body": name, "kind": "waypoint-order", "row": int(i + 1), "at": utc(a[i + 1, 0])})
    et, st, worst = to_et(a[:, 0], "UT"), np.hstack([a[:, 1:4] * AU, a[:, 4:7] * AU / DAY]), (0.0, None)
    for w in b["windows"]:
        k = np.where((a[:, 0] - J2000 >= w["from"] - 1e-6) & (a[:, 0] - J2000 <= w["to"] + 1e-6))[0]
        if len(k) < 2:
            flags.append({"body": name, "kind": "window-without-waypoints", "at": utc(w["from"] + J2000)})
        for i, j in zip(k[:-1], k[1:]):
            km = float(np.linalg.norm(fly(st[i], et[i], et[j], gas=push.get("accel"), sun=push.get("sun"), delay=push.get("delay", 0.0))[:3] - st[j, :3]))
            worst = max(worst, (km, utc(a[i, 0])))
            if km > SMALL_KM:
                flags.append({"body": name, "kind": "waypoint-step", "at": utc(a[i, 0]), "km": round(km, 1), "days": round(float((et[j] - et[i]) / DAY), 2)})
    return {"body": name, "waypoints": len(a), "worstStepKm": round(worst[0], 2), "at": worst[1]}, flags


def check_waypoints(pool):
    flags, rows = [], []
    with open(os.path.join(ROOT, "data", "bodies", "planet_fixes.json")) as f:
        planets = json.load(f)["bodies"]
    for name, b in planets.items():
        a = np.array(b["fixes"])
        for i in np.where(np.diff(a[:, 0]) <= 0)[0]:
            flags.append({"body": name, "kind": "waypoint-order", "row": int(i + 1), "at": utc(a[i + 1, 0])})
        ref = jpl(int(b["target"]), 10, to_et(a[:, 0], "UT"))
        if ref is None:
            continue
        dp = a[:, 1:4] * AU - ref[:, :3]
        miss = np.linalg.norm(dp, axis=1); v2 = np.einsum("ij,ij->i", ref[:, 3:], ref[:, 3:])
        sec = np.einsum("ij,ij->i", dp, ref[:, 3:]) / v2
        rest = np.linalg.norm(dp - sec[:, None] * ref[:, 3:], axis=1)
        dv = np.linalg.norm(a[:, 4:7] * AU / DAY - ref[:, 3:], axis=1) * 1e6
        early = a[:, 0] < UT1_UNTIL
        bad = np.where(early, (np.abs(sec) > SECONDS) | (rest > LIMIT_KM["planet"]), miss > LIMIT_KM["planet"]) | (~early & (dv > 1))
        rows.append({"body": name, "waypoints": len(a), "maxKm": round(float(miss[~early].max()), 3), "maxMmS": round(float(dv[~early].max()), 4),
                     "secondsOffBefore1962": round(float(np.abs(sec[early]).max()), 3) if early.any() else None})
        for i in np.where(bad)[0]:
            flags.append({"body": name, "kind": "waypoint-off-jpl", "row": int(i), "at": utc(a[i, 0]), "km": round(float(miss[i]), 3),
                          "secondsOff": round(float(sec[i]), 4), "mmS": round(float(dv[i]), 3)})
    with open(os.path.join(ROOT, "data", "bodies", "small_body_fixes.json")) as f:
        small = json.load(f)["bodies"]
    for row, fl in pool.imap(check_small, small.items()):
        rows.append(row); flags += fl
    return rows, flags


COMETS = {"67P": "67P", "tempel1": "9P", "halley": "1P", "grigg_skjellerup": "26P", "giacobini_zinner": "21P", "wild2": "81P", "borrelly": "19P"}
MEETINGS_JS = """async () => {
  const E = await import('/engine/index.js');
  const m = await (await fetch('/data/flights/manifest.json')).json();
  const raws = await Promise.all(m.order.map(async (k) => (await fetch('/data/flights/' + k + '.json')).json()));
  m.order.forEach((k, i) => E.registerFlight(k, raws[i]));
  const out = [];
  for (const [key, b] of Object.entries(E.SMALL_BODIES)) for (const f of b.targetOfFlights) {
    const e = E.hasFlight(f) && E.getFlightTimeline(f).entries.find((x) => x.body === b.name);
    if (e) out.push({ key, name: b.name, flight: f, t: e.t0, epoch: b.elements.epochDays, pos: E.computeSmallBodyState(b.elements, e.t0).pos });
  }
  return out;
}"""


def check_elements():
    """Small bodies with no waypoints, drawn from one set of elements: how far they are from Horizons on the day
    their mission met them. Asks Horizons (one request at a time) for any day not held yet."""
    from check_planets_horizons import run_engine_js
    import fit_small_body_fixes as fs
    with open(os.path.join(ROOT, "data", "bodies", "small_body_fixes.json")) as f:
        fixed = set(json.load(f)["bodies"]) | {"pluto"}        # Pluto has the planets' waypoints
    print("| Body | Mission | Meeting | Elements from | Off by, km |\n|---|---|---|---|---|")
    rows = []
    for m in run_engine_js(MEETINGS_JS, None):
        if m["key"] in fixed:
            continue
        jd = m["t"] + J2000 + float(tt_minus_ut(m["t"] + J2000)) / DAY
        hid = f"DES={COMETS[m['key']]};CAP<{int(m['t'] + J2000 + 200)};" if m["key"] in COMETS else fs.horizons_id(m["key"], m["name"])
        got, _, _ = fs.fetch(hid, jd, jd + 1, "1 d")
        t = min(got); p, v = (np.array(x) for x in got[t])
        rows.append((float(np.linalg.norm(np.array(m["pos"]) - (p + v * (jd - t)))) * AU, m))
    for km, m in sorted(rows, key=lambda r: -r[0]):
        print(f"| {m['name']} | {m['flight']} | {utc(m['t'] + J2000)[:10]} | {utc(m['epoch'] + J2000)[:10]} | {km:,.0f} |")
    return 0


def self_test():
    """Made-up faults in a good record must be found, and the good record must pass."""
    import tempfile
    et0, n = 6.0e8, 60
    jd = J2000 + et0 / DAY + np.arange(n) * 0.25
    fails = []

    def run(what, target, centre, st, scale, want):
        name = {4: "Mars Barycenter (4)", 606: "Titan (606)"}[target]
        lines = [f"Target body name: {name}   {{source: test}}", f"Center body name: X ({centre})   {{source: test}}", "Output units    : KM-S",
                 "Reference frame : Ecliptic of J2000.0", f"            JD{scale},   Calendar Date,  X, Y, Z, VX, VY, VZ,", "$$SOE"]
        lines += [f"{t:.9f}, A.D., " + ", ".join(f"{x:.15E}" for x in row) + "," for t, row in zip(jd, st)] + ["$$EOE"]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", dir=HELD if os.path.isdir(HELD) else None, delete=False) as f:
            f.write("\n".join(lines))
        try:
            got = sorted({x["kind"] for x in check_file(f.name)[1]})
        finally:
            os.unlink(f.name)
        ok = got == want
        fails.extend([] if ok else [what])
        print(f"  {'ok  ' if ok else 'FAIL'} {what}: {got or 'no flags'}")
    mars = jpl(4, 10, to_et(jd, "TDB"))
    r0, v0 = np.array([[1.2e6, 1e4, 2e3]]), np.array([[0.02, 5.57, 0.3]])
    t = (jd - jd[0]) * DAY
    pos = np.vstack([drift(GM[699], r0, v0, np.array([x])) for x in t])
    titan = np.hstack([pos, np.vstack([(drift(GM[699], r0, v0, np.array([x + 1.0])) - drift(GM[699], r0, v0, np.array([x - 1.0]))) / 2 for x in t])])
    run("planet, good record", 4, 10, mars, "TDB", [])
    bad = mars.copy(); bad[20] = jpl(4, 10, to_et(jd[20:21], "TDB") + 1.0)[0]
    run("planet, one row a second late", 4, 10, bad, "TDB", ["off-jpl"])
    run("planet, dynamical time labelled UT", 4, 10, mars, "UT", ["off-jpl"])
    bad = mars.copy(); bad[7] = 0
    run("planet, a row of zeros", 4, 10, bad, "TDB", ["zero-row"])
    run("moon, good record", 606, 699, titan, "TDB", [])
    bad = titan.copy(); bad[30, 0] += 40
    run("moon, one row 40 km out", 606, 699, bad, "TDB", ["step"])
    return 1 if fails else 0


def bodies_only(path):
    """Cheap first look: is this a response for a body? (most of the archive is craft)"""
    with open(path, "rb") as f:
        m = re.search(rb"Target body name: (.*?)\s{2,}", f.read(9000))
    return path if m and not re.search(rb"\(-\d+\)\s*$", m.group(1)) else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=min(12, (os.cpu_count() or 4) - 2))
    ap.add_argument("--write", action="store_true", help="write data/body-check/flags.json")
    ap.add_argument("--self-test", action="store_true", help="made-up faults only")
    ap.add_argument("--elements", action="store_true", help="small bodies without waypoints, against Horizons on the day of each meeting")
    a = ap.parse_args()
    if a.elements:
        return check_elements()
    if a.self_test:
        return self_test()
    paths = [p for p in glob.glob(os.path.join(HELD, "**", "*.txt"), recursive=True)]
    results, flags, seen = [], [], collections.defaultdict(list)
    with multiprocessing.get_context("fork").Pool(max(1, a.jobs)) as pool:
        paths = [p for p in pool.imap_unordered(bodies_only, paths, chunksize=256) if p]
        for res in pool.imap_unordered(check_file, sorted(paths), chunksize=8):
            if res is None:
                continue
            out, fl, key, jd, pos = res
            results.append(out); flags += fl
            if len(jd):
                seen[key].append((out["file"], out["source"], jd, pos))
    # the same body at the same moment in two responses
    overlaps = 0
    for (name, centre, scale), parts in seen.items():
        at = {}
        for file, source, jd, pos in sorted(parts, key=lambda x: x[0]):
            worst = None
            for t, p in zip(np.round(jd * 24).astype(np.int64).tolist(), pos):
                if t not in at:
                    at[t] = (p, file, source); continue
                overlaps += 1
                km = float(np.linalg.norm(p - at[t][0]))
                if km > 0.01 and (worst is None or km > worst["km"]):
                    worst = {"body": name, "kind": "responses-differ", "at": utc(t / 24), "km": round(km, 4), "file": file, "other": at[t][1],
                             "sources": sorted({source, at[t][2]}), "scale": scale}
            if worst:
                flags.append(worst)
    with multiprocessing.get_context("fork").Pool(max(1, a.jobs)) as pool:
        way, wf = check_waypoints(pool)
    flags += wf
    groups = collections.defaultdict(list)
    for r in results:
        groups[(r["body"], r["centre"], r["source"], r["test"])].append(r)
    print(f"{len(results)} responses for bodies, {sum(r['rows'] for r in results):,} rows, {overlaps:,} rows held twice\n")
    print("| Body | Centre | JPL solution | Responses | Rows | Test | Worst km | Worst s |\n|---|---|---|---|---|---|---|---|")
    summary = []
    for (body, centre, source, test), rs in sorted(groups.items(), key=lambda kv: (kv[0][3], kv[0][0])):
        worst = max((r.get("maxKm") or 0) for r in rs) if test == "jpl" else max((r.get("medianKm") or 0) for r in rs)
        sec = max((r.get("maxSec") or 0) for r in rs)
        summary.append({"body": body, "centre": centre, "solution": source, "responses": len(rs), "rows": sum(r["rows"] for r in rs), "test": test,
                        **({"worstKm": round(worst, 4), "worstSeconds": round(sec, 4)} if test == "jpl" else {"usualStepKm": round(worst, 4)})})
        print(f"| {body} | {centre} | {source} | {len(rs)} | {sum(r['rows'] for r in rs):,} | {test} | {worst:.3f} | {sec:.4f} |")
    print("\nWaypoints:")
    for r in way:
        print("  ", json.dumps(r))
    kinds = collections.Counter((f["kind"], f["body"]) for f in flags)
    print(f"\n{len(flags)} flags")
    for (kind, body), n in kinds.most_common():
        ex = max((f for f in flags if f["kind"] == kind and f["body"] == body), key=lambda f: f.get("km", 0))
        print(f"  {kind:<26}{body:<34}{n:>5}  worst: { {k: v for k, v in ex.items() if k not in ('body', 'kind')} }")
    if a.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as f:
            json.dump({"about": "tools/check_body_data.py: held body data against JPL's own files, and step by step", "records": summary,
                       "waypoints": way, "flags": flags}, f, indent=1)
            f.write("\n")
        print("wrote", os.path.relpath(OUT, ROOT))
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
