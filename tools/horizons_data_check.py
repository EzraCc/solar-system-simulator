#!/usr/bin/env python3
"""Check a craft's Horizons record before anything is fitted to it.

Reads the public trajectory files Horizons merges (tools/fetch_trajectory_files.py),
flies every raw row to the next one, and flags each step the flight between
them doesn't explain. Raw rows are never changed or smoothed: the output is
flags plus the continuous stretches between them, each traceable to a file
and row number.

    tools/.venv/bin/python tools/horizons_data_check.py stereo_a            # check, print a summary
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a --write    # also write data/horizons-check/<craft>/flags.json
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a --horizons # also compare with the held Horizons responses

The step test. From row i the state is flown to row i+1 under the gravity of
the Sun, planets and Moon (JPL DE440) and Earth's flattening; the slow
remainder (sunlight pressure) is a running median. What is left over is a
position miss dp and a velocity miss dv. A velocity change at any moment
inside a step of length h gives dp = s dv with 0 <= s <= h. So the part of
dp that no such s explains (the gap) can't be a burn: two different orbit
solutions meet there.

Flags
  file-join        the record passes from one file to the next here
  solution-jump    the position jumps in a way no burn can do
  listed-burn      a published burn or unload falls here. With solution-jump: the burn may be real, but the step
                   also holds the change of orbit solution, so neither can be read off it alone
  misplaced-row    one or more rows out of place, then right again (gapKm: how far; secondsLate: the time error
                   that would explain it, 1.000 at two leap seconds)
  before-launch    rows from before liftoff (files.json: "liftoff"): the orbit run backwards, not the craft's motion
  possible-burn    a velocity step without a position jump, and nothing published
  overlap between files, gravity pass, continuous thrust, prediction, and
  missing, frozen or zero rows are listed in their own sections.
Every solution jump and burn also spoils the interpolation around it (the
files use a 6-row window), so each carries the time window in which
Horizons' own values shouldn't be used, and the largest velocity error there.
"""
import argparse
import concurrent.futures
import datetime as dt
import glob
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fetch_trajectory_files import CHECKS, local_path, manifest_path  # noqa: E402
from spk_arrays import Planets, RawTrack, hermite  # noqa: E402
from spk_type13 import OBLIQUITY_J2000_DEG  # noqa: E402
import horizons_fit as hf  # noqa: E402
import source_store  # noqa: E402

VERSION = 2
AU_KM = 149597870.7
# GM km^3/s^2, DE440 (Park et al. 2021, Table 2); Mars to Neptune with their moons
GM = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592, "Earth": 398600.435507,
      "Moon": 4902.800118, "Mars": 42828.375816, "Jupiter": 126712764.1, "Saturn": 37940584.8418,
      "Uranus": 5794556.4, "Neptune": 6836527.10058}
EARTH_J2, EARTH_RE = 1.0826253e-3, 6378.1366
# Gravity left out near a body, as a share of its pull at the surface distance (falls with the square of distance):
# Earth's field past J2, the Moon's lumps. A miss below this is our model's, not the record's.
LUMPS = {"Earth": (3e-5, EARTH_RE), "Moon": (3e-4, 1737.4)}
CENTRES = {10: "Sun", 399: "Earth"}
J2000 = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)
MIN_GAP_KM, MIN_DV_MS = 0.010, 0.001     # smallest jump and velocity step reported
NOISE = 12                               # and at least this many times the file's own scatter
MERGE_S = 3600                           # flagged steps closer than this are one event
THRUST_MS2 = 5e-7                        # steady push at 1 AU above any sunlight pressure


def utc(et):
    return hf.utc_of_tdb_jd(et / 86400 + 2451545.0)


def iso(et):
    return (utc(et) + dt.timedelta(milliseconds=500)).strftime("%Y-%m-%dT%H:%M:%SZ")


def et_of(d):
    return (d - J2000).total_seconds() + hf.tdb_minus_utc_s(d)


# ------------------------------------------------------------ flying the rows
def body_table(planets, centre, et):
    """{body: positions from the centre} and the centre's own acceleration from the others."""
    c = planets.from_sun(centre, et)
    pos = {b: planets.from_sun(b, et) - c for b in GM}
    own = sum(GM[b] * q / np.linalg.norm(q, axis=1)[:, None] ** 3 for b, q in pos.items() if b != centre)
    return pos, own


def accel(x, table):
    pos, own = table
    a = -own
    for b, q in pos.items():
        d = q - x
        a = a + GM[b] * d / np.linalg.norm(d, axis=1)[:, None] ** 3
    r = x - pos["Earth"]
    rr = np.linalg.norm(r, axis=1)
    near = rr < 1e6
    if near.any():
        e, rn = r[near], rr[near][:, None]
        k = -1.5 * EARTH_J2 * GM["Earth"] * EARTH_RE ** 2 / rn ** 5
        z2 = 5 * (e[:, 2:] / rn) ** 2
        a[near] += k * e * np.hstack([1 - z2, 1 - z2, 3 - z2])
    return a


def fly(planets, centre, t0, state, t1, sub=1):
    """States at t1 of rows flown from t0 (fourth-order Runge-Kutta, all rows at once)."""
    x, v = state[:, :3], state[:, 3:]
    h = (t1 - t0) / sub
    H = h[:, None]
    tab = body_table(planets, centre, t0)
    for k in range(sub):
        t = t0 + k * h
        mid, end = body_table(planets, centre, t + h / 2), body_table(planets, centre, t + h)
        a1 = accel(x, tab)
        a2 = accel(x + H / 2 * v, mid)
        a3 = accel(x + H / 2 * v + H * H / 4 * a1, mid)
        a4 = accel(x + H * v + H * H / 2 * a2, end)
        x, v = x + H * v + H * H / 6 * (a1 + a2 + a3), v + H / 6 * (a1 + 2 * a2 + 2 * a3 + a4)
        tab = end
    return np.hstack([x, v])


def substeps(planets, centre, t, x, h):
    """1 far from everything; more where the craft turns fast (near Earth or the Moon)."""
    rate = np.zeros(len(t))
    for b in ("Earth", "Moon", "Venus"):
        r = np.linalg.norm(x[:, :3] - (planets.from_sun(b, t) - planets.from_sun(centre, t)), axis=1)
        rate = np.maximum(rate, np.sqrt(GM[b] / r ** 3))
    return np.where(rate * h < 0.002, 1, np.where(rate * h < 0.05, 8, 64))


def misses(planets, centre, t0, x0, t1, x1):
    """Row flown minus row stored, [n,6] (km, km/s): what the flight doesn't explain."""
    out = np.empty((len(t0), 6))
    n = substeps(planets, centre, t0, x0, t1 - t0)
    for k in np.unique(n):
        rows = np.where(n == k)[0]
        for c in range(0, len(rows), 4096):          # small pieces stay in the processor's cache: several times faster
            m = rows[c:c + 4096]
            out[m] = x1[m] - fly(planets, centre, t0[m], x0[m], t1[m], int(k))
    return out


def running_median(a, half=72, stride=12):
    """Median of each column over 2 half + 1 rows, taken every `stride` rows and joined by straight lines."""
    n = len(a)
    if n < 3:
        return np.zeros_like(a)
    at = np.unique(np.append(np.arange(0, n, stride), n - 1))
    med = np.array([np.median(a[max(0, i - half):i + half + 1], axis=0) for i in at])
    return np.stack([np.interp(np.arange(n), at, med[:, c]) for c in range(a.shape[1])], axis=1)


def burn_split(dp, dv, h):
    """(s, gap): the moment before the end that best explains dp as s dv, and the distance left, km."""
    vv = float(dv @ dv)
    s = min(max(float(dp @ dv) / vv, 0.0), h) if vv else 0.0
    return s, float(np.linalg.norm(dp - s * dv))


def step_flags(planets, centre, t, x):
    """Flagged steps of one run of rows: ([(first row, last row)], background acceleration km/s^2, noise)."""
    h = np.diff(t)
    d = misses(planets, centre, t[:-1], x[:-1], t[1:], x[1:])
    acc = running_median(d[:, 3:] / h[:, None])
    dp, dv = d[:, :3] - acc * h[:, None] ** 2 / 2, d[:, 3:] - acc * h[:, None]
    P, V = np.linalg.norm(dp, axis=1), np.linalg.norm(dv, axis=1)
    near = substeps(planets, centre, t[:-1], x[:-1], h) > 1
    far = ~near if (~near).sum() > 100 else np.ones(len(P), bool)
    noise = float(np.median(P[far])), float(np.median(V[far]))
    limP = np.full(len(P), max(MIN_GAP_KM, NOISE * noise[0]))
    limV = np.full(len(P), max(MIN_DV_MS / 1000, NOISE * noise[1]))
    if near.any():      # close to a planet or the Moon the files' own force model differs from ours: use the local scatter
        lp, lv = (running_median(q[:, None], 18, 3)[:, 0] for q in (P, V))
        limP[near] = np.maximum(limP, NOISE * lp)[near]
        limV[near] = np.maximum(limV, NOISE * lv)[near]
        for b, (share, radius) in LUMPS.items():
            r = np.linalg.norm(x[:-1, :3] - (planets.from_sun(b, t[:-1]) - planets.from_sun(centre, t[:-1])), axis=1)[near]
            r = np.minimum(r, np.linalg.norm(x[1:, :3] - (planets.from_sun(b, t[1:]) - planets.from_sun(centre, t[1:])), axis=1)[near])
            a = share * GM[b] / r ** 2 * (radius / r) ** 2
            limP[near] += a * h[near] ** 2 / 2
            limV[near] += a * h[near]
    bad = np.where((P > limP) | (V > limV))[0]
    events = []
    for i in bad:
        if events and t[i] - t[events[-1][1]] <= MERGE_S:
            events[-1][1] = i + 1
        else:
            events.append([i, i + 1])
    return events, acc, noise, limP, limV


def rtn(state, v):
    r = state[:3] / np.linalg.norm(state[:3])
    n = np.cross(state[:3], state[3:])
    n /= np.linalg.norm(n)
    return [float(v @ r), float(v @ np.cross(n, r)), float(v @ n)]


def measure(planets, centre, t0, x0, t1, x1, acc):
    """Miss over a whole event, from the last good row before it to the first after it."""
    d = misses(planets, centre, np.array([t0]), x0[None], np.array([t1]), x1[None])[0]
    h = t1 - t0
    dp, dv = d[:3] - acc * h * h / 2, d[3:] - acc * h
    s, gap = burn_split(dp, dv, h)
    return dp, dv, s, gap


def is_jump(gap, dv, h, lim):
    """A gap over the noise, and over a quarter of the distance the velocity step covers in the step itself
    (a long burn that turns leaves a little)."""
    return gap > max(lim, 0.25 * float(np.linalg.norm(dv)) * h)


def spoiled(track, i0, i1):
    """The interpolation around rows i0 -> i1: (from, to, largest velocity error m/s, of it, at)."""
    for ep, st, w in track.segs:
        if ep[0] <= track.t[i0] and track.t[i1] <= ep[-1]:
            break
    else:
        return None                     # the break is at a segment end: the window never crosses it
    a, b = np.searchsorted(ep, track.t[i0]), np.searchsorted(ep, track.t[i1])
    lo, hi = max(0, a - w // 2 + 1), min(len(ep) - 1, b + w // 2 - 1)
    et = np.arange(ep[lo], ep[hi] + 1, 30.0)
    mid = (ep[a] + ep[b]) / 2
    served = hermite(ep, st, w, et)
    clean = np.empty_like(served)
    m = et <= mid
    if a + 1 >= 2 and m.any():
        clean[m] = hermite(ep[max(0, a - 5):a + 1], st[max(0, a - 5):a + 1], w, et[m])
    if len(ep) - b >= 2 and (~m).any():
        clean[~m] = hermite(ep[b:b + 6], st[b:b + 6], w, et[~m])
    e = np.linalg.norm(served[:, 3:] - clean[:, 3:], axis=1) * 1000
    e[~np.isfinite(e)] = 0
    k = int(np.argmax(e))
    return ep[lo], ep[hi], float(e[k]), et[k]


# ------------------------------------------------------------ one craft
def used_files(man, craft):
    """Files in Horizons' order. Each takes over at its first row, or where the one before ends if it reaches back
    over the header's own start day (the prediction file does)."""
    es = [e for e in man["files"] if e.get("url") and e.get("horizonsStart")]
    spans = []
    for e in es:
        tr = RawTrack(local_path(craft, e), int(man["horizonsId"]))
        day = et_of(dt.datetime.strptime(e["horizonsStart"], "%Y-%b-%d").replace(tzinfo=dt.timezone.utc))
        start = tr.t[0] if tr.t[0] >= day - 86400 else spans[-1]["end"]
        spans.append({"name": e["name"], "file": e["file"], "kind": e["kind"], "start": start, "end": tr.t[-1], "track": tr,
                      "headerStart": e["horizonsStart"]})
    for a, b in zip(spans, spans[1:]):
        a["end"] = min(a["end"], b["start"])
    return spans


PLANETS = {}


def planets_for(path):
    if path not in PLANETS:
        PLANETS[path] = Planets(path)
    return PLANETS[path]


def rows_check(tr, i0, i1):
    """Missing, repeated or empty rows between i0 and i1."""
    t, x = tr.t[i0:i1 + 1], tr.x[i0:i1 + 1]
    h = np.diff(t)
    step = float(np.median(h))
    out = []
    for i in np.where(h > 1.5 * step)[0]:
        out.append({"flag": "missing-rows", "from": iso(t[i]), "to": iso(t[i + 1]), "row": int(i + i0)})
    for i in np.where(np.all(np.diff(x[:, :3], axis=0) == 0, axis=1))[0]:
        out.append({"flag": "frozen-row", "from": iso(t[i]), "to": iso(t[i + 1]), "row": int(i + i0)})
    for i in np.where(~np.any(x, axis=1))[0]:
        out.append({"flag": "empty-row", "from": iso(t[i]), "to": iso(t[i]), "row": int(i + i0)})
    return step, out


def check_file(job):
    """One file's used rows: its events, background push, noise and row faults."""
    path, target, start, end, de = job
    tr, pl = RawTrack(path, target), planets_for(de)
    centre = CENTRES[tr.centre]
    i0, i1 = int(np.searchsorted(tr.t, start - 1)), int(np.searchsorted(tr.t, end + 1, side="right")) - 1
    t, x = tr.t[i0:i1 + 1], tr.x[i0:i1 + 1]
    events, acc, noise, limP, limV = step_flags(pl, centre, t, x)
    out = []
    for a, b in events:
        dp, dv, s, gap = measure(pl, centre, t[a], x[a], t[b], x[b], acc[max(0, a - 1)])
        big = is_jump(gap, dv, t[b] - t[a], limP[a:b].max())
        back = None
        if not big and np.linalg.norm(dv) < limV[a:b].max():     # rows out of place, then right again
            m = misses(pl, centre, np.full(b - a - 1, t[a]), np.repeat(x[a:a + 1], b - a - 1, axis=0), t[a + 1:b], x[a + 1:b])
            if not len(m):
                continue
            k = int(np.argmax(np.linalg.norm(m[:, :3], axis=1)))
            v = x[a + 1 + k, 3:]
            gap = float(np.linalg.norm(m[k, :3]))
            back = {"rowTime": t[a + 1 + k], "secondsLate": -float(m[k, :3] @ v) / float(v @ v)}
        sp = spoiled(tr, a + i0, b + i0)
        out.append({"t0": t[a], "t1": t[b], "rows": [int(a + i0), int(b + i0)], "jump": bool(big), "gapKm": gap,
                    "missKm": float(np.linalg.norm(dp)), "dvMs": float(np.linalg.norm(dv)) * 1000,
                    "rtnMs": [q * 1000 for q in rtn(x[a], dv)], "burnAt": t[b] - s, "spoiled": sp, "back": back})
    step, faults = rows_check(tr, i0, i1)
    r_au = np.linalg.norm(x[:-1, :3] + pl.from_sun(centre, t[:-1]), axis=1) / AU_KM
    push = np.linalg.norm(acc, axis=1) * 1000 * r_au ** 2
    push[substeps(pl, centre, t[:-1], x[:-1], np.diff(t)) > 1] = 0       # near a planet it is our model's miss
    return {"rows": [i0, i1], "stepS": step, "centre": centre, "events": out, "faults": faults,
            "noise": [noise[0] * 1000, noise[1] * 1e6], "smallest": [float(np.median(limP)), float(np.median(limV)) * 1000],
            "thrust": runs(t, push > THRUST_MS2, 86400), "passes": passes(pl, centre, t, x)}


def runs(t, mask, shortest=0):
    k = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    n = len(t) - 1
    return [[t[a], t[min(b, n)]] for a, b in zip(k[::2], k[1::2]) if t[min(b, n)] - t[a] >= shortest]


def passes(pl, centre, t, x):
    """Time inside a planet's or the Moon's sphere of influence, with the closest row."""
    out = []
    here = x[:, :3] + pl.from_sun(centre, t)
    for b in GM:
        if b == "Sun":
            continue
        q = pl.from_sun(b, t)
        r = np.linalg.norm(here - q, axis=1)
        parent = np.linalg.norm(q - pl.from_sun("Earth", t), axis=1) if b == "Moon" else np.linalg.norm(q, axis=1)
        soi = parent * (GM[b] / GM["Earth" if b == "Moon" else "Sun"]) ** 0.4
        for a, z in runs(t, r < soi):
            m = (t >= a) & (t <= z)
            k = np.where(m)[0][np.argmin(r[m])]
            out.append({"body": b, "from": a, "to": z, "closest": t[k], "km": float(r[k])})
    return out


def join(pl, a, b):
    """Where the record passes from file a to file b: both evaluated at b's first moment."""
    t = b["start"]
    sa = a["track"].states([t])[0]
    if np.isnan(sa[0]):                # no overlap: fly a's last row forward
        ta = a["track"].t[-1]
        sa = fly(pl, CENTRES[a["track"].centre], np.array([ta]), a["track"].x[-1:], np.array([t]), 8)[0]
    sb = b["track"].states([t])[0]
    if a["track"].centre != b["track"].centre:       # Earth-centred to Sun-centred: Earth's state from the planet file
        for s, tr in ((sa, a["track"]), (sb, b["track"])):
            if tr.centre != 10:
                e = pl.from_sun("Earth", np.array([t - 30.0, t, t + 30.0]))
                s[:3] += e[1]
                s[3:] += (e[2] - e[0]) / 60
    d = sb - sa
    return float(np.linalg.norm(d[:3])), float(np.linalg.norm(d[3:])) * 1000


def overlap(a, b):
    """Both files at their shared rows: how far apart two solutions for the same days are."""
    ta, tb = a["track"], b["track"]
    if ta.centre != tb.centre:
        return None
    _, i, k = np.intersect1d(np.round(ta.t, 1), np.round(tb.t, 1), return_indices=True)
    if len(i) < 2:
        return None
    d = np.linalg.norm(ta.x[i, :3] - tb.x[k, :3], axis=1)
    m = int(np.argmax(d))
    return {"files": [a["name"], b["name"]], "from": iso(ta.t[i[0]]), "to": iso(ta.t[i[-1]]), "rows": len(i),
            "withinMetre": round(float((d < 1e-3).mean()), 3), "medianKm": sig(np.median(d)), "maxKm": sig(d[m]), "maxAt": iso(ta.t[i[m]])}


def sig(v, n=4):
    return float(f"{float(v):.{n}g}")


def listed_burns(craft):
    p = os.path.join(CHECKS, craft, "listed.json")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        out = json.load(f)["burns"]
    for b in out:
        s = b["utc"]
        d = dt.datetime.fromisoformat(s.replace("Z", "") + ("" if "T" in s else "T12:00:00")).replace(tzinfo=dt.timezone.utc)
        b["et"], b["halfWidth"] = et_of(d), 86400.0 if "T" in s else 1.5 * 86400
    return out


def match_listed(listed, events):
    """Give each published burn the one step it fits best: near in time and, where a size is published, near in size.
    Sets e["listed"]; returns the burns left without a step."""
    pairs = []
    for i, b in enumerate(listed):
        for k, e in enumerate(events):
            if e["flags"] and e["flags"][0] in ("misplaced-row", "before-launch"):
                continue
            off = abs(e["et"] - b["et"])
            if off > b["halfWidth"]:
                continue
            size = max(e["dvMs"], 1e-6)
            pairs.append(((abs(math.log(size / b["dvMs"])) if b.get("dvMs") else -math.log(size)) + off / 43200, i, k))
    got = {}
    for _, i, k in sorted(pairs):
        if i not in got and "listed" not in events[k]:
            got[i] = k
            events[k]["listed"] = {q: listed[i][q] for q in ("utc", "name", "dvMs") if listed[i].get(q) is not None}
    return [{q: b[q] for q in ("utc", "name", "dvMs") if b.get(q) is not None} for i, b in enumerate(listed) if i not in got]


JOBS = max(1, min(10, (os.cpu_count() or 2) // 2))


def run_check(craft, jobs=JOBS):
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    de = next(local_path(craft, e) for e in man["files"] if e.get("shared"))
    spans = used_files(man, craft)
    pl = planets_for(de)
    todo = [(local_path(craft, s), int(man["horizonsId"]), s["start"], s["end"], de) for s in spans]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        got = list(pool.map(check_file, todo))
    listed = listed_burns(craft)
    tracked = et_of(dt.datetime.fromisoformat(man["trackedThrough"]).replace(tzinfo=dt.timezone.utc)) + 86400
    events, files, faults, thrust, passed = [], [], [], [], []
    for k, (s, g) in enumerate(zip(spans, got)):
        files.append({"name": s["name"], "file": s["file"], "used": [iso(s["start"]), iso(s["end"])], "rows": g["rows"],
                      "stepS": g["stepS"], "centre": g["centre"], "noiseM": sig(g["noise"][0], 2), "noiseMmS": sig(g["noise"][1], 2),
                      "smallestFlagged": {"km": sig(g["smallest"][0], 2), "ms": sig(g["smallest"][1], 2)}})
        head = dt.datetime.strptime(s["headerStart"], "%Y-%b-%d").date()
        if abs((utc(s["start"]).date() - head).days) > 1:
            files[-1]["headerSays"] = head.isoformat()
        if k:
            gap, dv = join(pl, spans[k - 1], s)
            events.append({"flags": ["file-join"], "from": iso(s["start"]), "to": iso(s["start"]), "et": s["start"],
                           "files": [spans[k - 1]["name"], s["name"]], "gapKm": sig(gap), "dvMs": sig(dv)})
        for e in g["events"]:
            v = {"flags": [], "from": iso(e["t0"]), "to": iso(e["t1"]), "et": e["t0"], "file": s["name"], "rows": e["rows"],
                 "gapKm": sig(e["gapKm"]), "dvMs": sig(e["dvMs"]), "rtnMs": [sig(q, 3) for q in e["rtnMs"]]}
            if e["back"]:
                v["flags"].append("misplaced-row")
                v["rowAt"], v["secondsLate"] = iso(e["back"]["rowTime"]), sig(e["back"]["secondsLate"])
            elif e["jump"]:
                v["flags"].append("solution-jump")
            else:
                v["burnAt"] = iso(e["burnAt"])
            if e["spoiled"]:
                a, z, worst, at = e["spoiled"]
                v["dontInterpolate"] = {"from": iso(a), "to": iso(z), "worstMs": sig(worst), "at": iso(at)}
            events.append(v)
        faults += [{**q, "file": s["name"]} for q in g["faults"]]
        thrust += [{"from": iso(a), "to": iso(b), "file": s["name"]} for a, b in g["thrust"]]
        passed += g["passes"]
    if man.get("liftoff"):                  # rows from before the craft left the ground
        s, up = spans[0], et_of(hf.utc(man["liftoff"]["utc"]))
        k = int(np.searchsorted(s["track"].t, up))
        if s["track"].t[0] < up:
            events = [e for e in events if e["et"] >= s["track"].t[k - 1]]
            events.append({"flags": ["before-launch"], "from": iso(s["track"].t[0]), "to": iso(s["track"].t[k]), "et": s["track"].t[0],
                           "file": s["name"], "rows": [0, k], "gapKm": 0.0, "dvMs": 0.0, "liftoff": man["liftoff"]["utc"]})
    events.sort(key=lambda e: e["et"])
    no_step = match_listed(listed, events)
    for e in events:
        if "listed" in e:
            e["flags"].append("listed-burn")
        elif not e["flags"]:
            e["flags"].append("possible-burn")
    for n, e in enumerate(events, 1):
        if e.pop("et") >= tracked:
            e["flags"].append("prediction")
        e["id"] = f"e{n:03d}"
    laps = [q for a, b in zip(spans, spans[1:]) if (q := overlap(a, b))]
    used = {s["name"] for s in spans}
    for e in man["files"]:          # public files Horizons doesn't list, against each listed one they overlap
        if e.get("url") and not e.get("shared") and e["name"] not in used:
            x = {"name": e["name"], "track": RawTrack(local_path(craft, e), int(man["horizonsId"]))}
            laps += [q for s in spans if (q := overlap(s, x))]
    merged = []
    for p in sorted(passed, key=lambda p: (p["body"], p["from"])):
        if merged and merged[-1]["body"] == p["body"] and p["from"] - merged[-1]["to"] < 1200:
            m = merged[-1]
            m["to"] = p["to"]
            if p["km"] < m["km"]:
                m.update(km=p["km"], closest=p["closest"])
        else:
            merged.append(dict(p))
    merged.sort(key=lambda p: p["from"])
    result = {"craft": craft, "horizonsId": man["horizonsId"], "record": man["record"], "horizonsRevised": man["horizonsRevised"],
              "tool": f"tools/horizons_data_check.py v{VERSION}", "timeScale": "UTC", "trackedThrough": man["trackedThrough"],
              "files": files, "events": events, "stretches": stretches(spans, files, events), "listedWithNoStep": no_step, "overlaps": laps,
              "gravityPasses": [{"body": p["body"], "from": iso(p["from"]), "to": iso(p["to"]), "closestRow": iso(p["closest"]),
                                 "fromCentreKm": round(p["km"])} for p in merged],
              "continuousThrust": thrust, "rowFaults": faults}
    return result, spans


def stretches(spans, files, events):
    """The runs of raw rows with nothing flagged inside: the only parts a path may be fitted across."""
    out = []
    for s, f in zip(spans, files):
        at = f["rows"][0]
        for e in [e for e in events if e.get("file") == s["name"]] + [None]:
            last = e["rows"][0] if e else f["rows"][1]
            if last > at:
                out.append({"file": s["name"], "rows": [at, last], "from": iso(s["track"].t[at]), "to": iso(s["track"].t[last])})
            if e:
                at = e["rows"][1]
    return out


# ------------------------------------------------------------ against Horizons itself
def held_rows(target, revised):
    """(times ET, states km, km/s, equatorial) of every Sun-centred table we hold for the target, fetched since the
    record's revision date."""
    tag = f"({target})".encode()

    def is_ours(p):
        with open(p, "rb") as f:
            b = f.read(65536)
        i = b.find(b"Target body name:")
        return i >= 0 and tag in b[i:i + 160]

    paths = [p for d in ("arc_fit", "event_points", "extend_path", "fit_horizons_path")
             for p in glob.glob(os.path.join(source_store.HORIZONS, d, "*.txt"))]
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        ours = [p for p, ok in zip(paths, ex.map(is_ours, paths)) if ok]
    rows = {}
    for p in ours:
        with open(p) as f:
            s = f.read()
        head = s.split("$$SOE")[0]
        if "$$EOE" not in s or "Sun (10)" not in head or "AU-D" not in head or "Ecliptic of J2000" not in head \
                or "GEOMETRIC" not in head:
            continue
        ran = re.search(r"Ephemeris / \S+ \w{3} (\w{3} +\d+) [\d:]+ (\d{4})", head)
        if not ran or dt.datetime.strptime(" ".join(ran.groups()), "%b %d %Y").date().isoformat() < revised:
            continue
        ut = " UT" in re.search("Start time.*", head).group(0)
        for line in s.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            q = [z.strip() for z in line.split(",")]
            c = q[1].replace("A.D. ", "")
            d = dt.datetime.strptime(c[:20], "%Y-%b-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
            et = (d - J2000).total_seconds() + (float("0" + c[20:]) if len(c) > 20 else 0) + (hf.tdb_minus_utc_s(d) if ut else 0)
            rows[round(et, 3)] = (et, [float(z) for z in q[2:8]])
    et = np.array([rows[k][0] for k in sorted(rows)])
    x = np.array([rows[k][1] for k in sorted(rows)]) * AU_KM
    x[:, 3:] /= 86400
    e = math.radians(OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
    return et, np.hstack([x[:, :3] @ m.T, x[:, 3:] @ m.T])


def clean_states(spans, result, et):
    """States from the raw rows, interpolated inside each stretch only (NaN inside a flagged step)."""
    out = np.full((len(et), 6), np.nan)
    tracks = {s["name"]: (s["track"], s) for s in spans}
    for k in result["stretches"]:
        tr, s = tracks[k["file"]]
        a, b = k["rows"]
        m = np.where((et >= max(tr.t[a], s["start"])) & (et <= min(tr.t[b], s["end"])))[0]
        if len(m) and b > a:
            out[m] = hermite(tr.t[a:b + 1], tr.x[a:b + 1], 6, et[m])
    return out


def compare_horizons(spans, result, target):
    et, x = held_rows(target, result["horizonsRevised"])
    sun = [s for s in spans if s["track"].centre == 10]
    m = (et > sun[0]["start"]) & (et < sun[-1]["end"])
    et, x = et[m], x[m]
    served = np.full((len(et), 6), np.nan)
    for s in sun:
        k = (et >= s["start"]) & (et <= s["end"])
        served[k] = s["track"].states(et[k])
    clean = clean_states(spans, result, et)
    d = np.linalg.norm(served[:, :3] - x[:, :3], axis=1)
    dv = np.linalg.norm(clean[:, 3:] - x[:, 3:], axis=1) * 1000
    dp = np.linalg.norm(clean[:, :3] - x[:, :3], axis=1)
    win = [(e["dontInterpolate"]["from"], e["dontInterpolate"]["to"]) for e in result["events"] if "dontInterpolate" in e]
    lab = [iso(t) for t in et]
    spoil = np.array([any(a <= q <= b for a, b in win) for q in lab])
    wrong = (dv > 0.05) | (dp > 0.05)
    return {"et": et, "rows": len(et), "sameAsFiles": int((d < 1e-3).sum()), "worstKm": float(np.nanmax(d)),
            "worstAt": lab[int(np.nanargmax(d))], "spoiled": int((wrong & spoil).sum()),
            "inJump": int(np.isnan(dv).sum()), "unexplained": [lab[i] for i in np.where(wrong & ~spoil)[0]],
            "maxMs": float(np.nanmax(dv)), "velocityErrorMs": dv, "spoiledMask": spoil}


def summary(r):
    ev = r["events"]
    n = lambda f: [e for e in ev if f in e["flags"]]
    print(f"{r['craft']}: {len(r['files'])} files, {sum(f['rows'][1] - f['rows'][0] + 1 for f in r['files'])} rows, "
          f"{r['files'][0]['used'][0]} to {r['files'][-1]['used'][1]}")
    for f in ("file-join", "solution-jump", "listed-burn", "possible-burn", "misplaced-row", "before-launch"):
        q = n(f)
        if q:
            g = sorted(e["gapKm"] for e in q)
            print(f"  {f:14}{len(q):4}   position gap km: median {g[len(g) // 2]:.3g}, largest {g[-1]:.4g}")
    j = n("solution-jump")
    print(f"  solution jumps at a listed burn: {sum('listed' in e for e in j)} of {len(j)}; "
          f"listed burns with no step: {len(r['listedWithNoStep'])}")
    s = r["stretches"]
    print(f"  {len(s)} continuous stretches; {len(r['gravityPasses'])} gravity passes; continuous thrust {len(r['continuousThrust'])}; "
          f"row faults {len(r['rowFaults'])}")
    for f in r["files"]:
        if "headerSays" in f:
            print(f"  header says {f['name']} starts {f['headerSays']}; its first row is {f['used'][0]}")


def dump(r, path):
    """One event, stretch or file per line, so a change shows as a line in git."""
    with open(path, "w") as f:
        f.write("{\n")
        for i, (k, v) in enumerate(r.items()):
            if isinstance(v, list) and v:
                body = "[\n" + ",\n".join("  " + json.dumps(q, ensure_ascii=False) for q in v) + "\n ]"
            else:
                body = json.dumps(v, ensure_ascii=False)
            f.write(f' {json.dumps(k)}: {body}{"," if i < len(r) - 1 else ""}\n')
        f.write("}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("craft")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--out", help="write the flags here instead")
    ap.add_argument("--horizons", action="store_true", help="compare with the held Horizons responses (no network)")
    ap.add_argument("--jobs", type=int, default=JOBS)
    a = ap.parse_args()
    r, spans = run_check(a.craft, a.jobs)
    summary(r)
    if a.horizons:
        c = compare_horizons(spans, r, r["horizonsId"])
        print(f"  Horizons: {c['sameAsFiles']} of {c['rows']} held rows are the files' own values within 1 m (worst {c['worstKm']:.3g} km, "
              f"{c['worstAt']})\n  {c['spoiled']} served rows are wrong because they interpolate across a flagged step (up to {c['maxMs']:.4g} m/s); "
              f"{c['inJump']} fall inside a step; {len(c['unexplained'])} differ with nothing flagged {c['unexplained'][:8]}")
    if a.write or a.out:
        path = a.out or os.path.join(CHECKS, a.craft, "flags.json")
        dump(r, path)
        print("  wrote", os.path.relpath(path))


if __name__ == "__main__":
    main()
