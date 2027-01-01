#!/usr/bin/env python3
"""Small-body fixes at a flight's interactions (docs/flight-audit-checklist.md
§3 "Small bodies"; standard audit step, user 2026-12-19): put each asteroid
or comet the craft meets in the right place at the right time, with physics
between the fixes (engine/smallbodyfixes.js).

## Steps

1. **Interactions:** the flight's `timeline[]` entries whose body is in
   SMALL_BODIES (engine/bodies.js), plus bodies whose `targetOfFlights`
   names the flight. Closest approach from Horizons (craft and body,
   Sun-centred) near the timeline date, refined to the second
   (tools/event_points.py). A flight without a Horizons craft id uses the
   timeline date as the interaction time.
   Worlds only **seen from afar** (timeline kind "observation", start to end)
   get the same window either side of the sightings and are shown in it
   alone, with no show interval (user, 2026-12-22: "only bookend the smaller
   objects so that the periods around the interactions are mapped").
   A **stay** (timeline kind "orbit", start to end: Dawn at Vesta and Ceres) is
   one window from --window-days before arrival to as long after departure.
   The app draws no orbit at an asteroid: the craft stands at the body (user,
   2026-12-23). The body is read from the mission's own files, as the craft is
   (tools/clean_record.py), or from Horizons (6-hourly) when they have none of
   it. The bound in 4 follows the craft's distance on the way in and out only,
   where its checked record has it; otherwise it is 1e-5 of the Sun's distance.
   Other meetings with the body between the stay's start and end (landings,
   releases, sightings) belong to the stay; one that reaches outside it is
   refused.
2. **Window:** --window-days either side of closest approach (default 60:
   the approach phase starts 60 days out, NSSDCA's Lucy encounter
   timeline). Inside it the body is `pinned`; outside, `approximate`.
3. **Truth:** the body's Horizons states (Sun-centred, ecliptic J2000,
   AU and AU/day). **Local data first:** every archived response under
   sources/horizons/ for that target and frame is read; only what is
   missing is fetched (sources/horizons/fit_small_body_fixes/). Grid:
   hourly within 3 days of closest approach, 6-hourly within 20 days,
   daily to the window edges.
4. **Bound** at each sample: 2% of the craft's distance from the body,
   but at least 10 km (the drawn moons' floor) and at most 1e-5 of the
   body's distance from the Sun (the drawn bodies' bound). So the body is
   within 10 km of Horizons at closest approach, as seen from the craft,
   and within the general bound far out.
5. **Show interval:** when the body matters to this flight: from the
   flight's previous event (launch, a gravity assist, another flyby) to
   its next (or the end of its data); the window always counts. Outside
   the window the engine integrates the body with the Sun and planets from
   the outer fixes (engine/smallbodyfixes.js `integrateSmallBody`, run
   here headless). The tool checks that against Horizons day by day over
   the whole interval (local archive first, fetching only missing days);
   where the error would pass 1e-5 r the interval is cut there. Two
   numbers per window; beyond them the app hides the body. (Engine 0.16.0
   used a two-body `reach` instead, 71-137 days: audit-bounds.md §3.)
6. **Fixes:** the window's ends and closest approach first; then, while
   any sample is over its bound, a fix at the worst sample. Between fixes
   the model is the engine's: two-body arcs about the Sun from both
   neighbouring fixes, smoothstep-blended (mirrored here; then checked in
   the engine itself, headless).

## Output

    tools/.venv/bin/python tools/fit_small_body_fixes.py lucy                  # report
    tools/.venv/bin/python tools/fit_small_body_fixes.py lucy --out staging/lucy/small_body_fixes.json
    tools/.venv/bin/python tools/fit_small_body_fixes.py lucy --write          # data/bodies/small_body_fixes.json
    tools/.venv/bin/python tools/fit_small_body_fixes.py --self-check          # engine module, no network

The file keeps every flight's bodies (a run replaces only this flight's
windows) with a source block per body (target, orbit solution, query,
fetched, sha256) and a `calculated` block stamped with the engine version
and tool commit. --write refuses uncommitted changes under engine/ or tools/.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fit_horizons_path as h1  # noqa: E402
import horizons_fit as hf  # noqa: E402
from engine_gm import GM  # noqa: E402
from source_store import HORIZONS, horizons_dir  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

AU_KM = 149597870.7
J2000 = 2451545.0
GM_SUN = GM["Sun"] * 86400.0 ** 2 / AU_KM ** 3     # engine/constants.js GM_SUN_AU3_DAY2
OUT_DEFAULT = os.path.join(ROOT, "data", "bodies", "small_body_fixes.json")
IDS = json.load(open(os.path.join(HERE, "horizons_ids.json")))
FRACTION, FLOOR_KM, REL = 0.02, 10.0, 1e-5
SHOW_REL = 1e-5      # the n-body span must stay within this x r of Horizons, every day


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ bodies
def src_line(text, at):
    return text[at:text.index("\n", at)]


def small_bodies():
    """SMALL_BODIES keys -> {name, types, targetOfFlights} from engine/bodies.js."""
    src = open(os.path.join(ROOT, "engine", "bodies.js")).read()
    blk = src[src.index("export const SMALL_BODIES"):]
    out = {}
    for m in re.finditer(r"^  '?([\w-]+)'?: \{\s*\n(?:\s*//[^\n]*\n)*\s*name: '([^']+)'", blk, re.M):
        key, name = m.group(1), m.group(2)
        tail = blk[m.end():m.end() + 3000]
        nxt = re.search(r"^  '?[\w-]+'?: \{", tail, re.M)
        body = tail[:nxt.start()] if nxt else tail
        tf = re.search(r"targetOfFlights: \[([^\]]*)\]", body)
        ty = re.search(r"types: \[([^\]]*)\]", src_line(blk, m.start(2)))
        out[key] = {"name": name, "types": re.findall(r"'([^']+)'", ty.group(1)) if ty else [], "targetOfFlights": re.findall(r"'([^']+)'", tf.group(1)) if tf else []}
    return out


def horizons_id(key, name):
    """horizons_ids.json "smallBodies" first, else the number in the name:
    'Dinkinesh (152830)' -> '152830;' (Horizons' small-body form)."""
    hid = IDS.get("smallBodies", {}).get(key)
    if hid:
        return hid
    m = re.search(r"\((\d+)\)", name)
    if m:
        return m.group(1) + ";"
    raise SystemExit(f"no Horizons id for small body {key!r}: add it to tools/horizons_ids.json smallBodies")


# ------------------------------------------------------------------ Horizons: local first
def number_of(hid):
    """What names the body in its Horizons table: its number, or a comet's designation ('DES=C/2025 N1;CAP' -> 'C/2025 N1')."""
    m = re.match(r"DES=([A-Z]/\d{4} [^;]+);", hid)
    return m.group(1) if m else hid.rstrip(";").strip("'")


def local_states(hid):
    """Every archived Sun-centred, ecliptic, AU-D vector table for this target
    under sources/horizons/: {jdTdb: (pos, vel)} and the files used."""
    num = number_of(hid)
    rows, used = {}, []
    for path in glob.glob(os.path.join(HORIZONS, "**", "*.txt"), recursive=True):
        with open(path, errors="replace") as f:
            text = f.read()
        if "$$SOE" not in text:
            continue
        head = text.split("$$SOE")[0]
        m = re.search(r"Target body name:\s*([^\n{]*)", head)
        if not m or not re.search(r"(^|\D)" + re.escape(num) + r"(\D|$)", m.group(1)):
            continue
        if not re.search(r"Center body name: Sun \(10\)", head) or "Ecliptic of J2000" not in head \
                or not re.search(r"Output units\s*:\s*AU-D", head):
            continue
        cols = [c.strip() for c in head.strip().splitlines()[-2].split(",")]
        if not cols or cols[0] != "JDTDB" or "VX" not in cols:
            continue
        for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            st = [float(v) for v in p[2:8]]
            if any(st):
                rows[round(float(p[0]), 6)] = (st[:3], st[3:])
        used.append(os.path.relpath(path, HORIZONS))
    return rows, used


def fetch(hid, jd0, jd1, step, centre="500@10"):
    """Fetch [jd0, jd1] (TDB) at step; archived in sources/horizons/fit_small_body_fixes/."""
    before, h1.CACHE = h1.CACHE, horizons_dir("fit_small_body_fixes")
    def iso(j):   # to the nearest minute (a float just under the hour must not print as :59)
        d = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=j - J2000) + dt.timedelta(seconds=30)
        return d.strftime("%Y-%m-%d %H:%M")
    params = {"COMMAND": f"'{hid}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'{centre}'", "REF_PLANE": "ECLIPTIC",
              "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES", "OBJ_DATA": "YES",
              "START_TIME": f"'{iso(jd0)}'", "STOP_TIME": f"'{iso(jd1)}'", "STEP_SIZE": f"'{step}'"}
    try:
        text = h1.hz_get(params)
    finally:
        h1.CACHE = before           # the craft's own tables are archived elsewhere (event_points), and looked for there on a rerun
    if "$$SOE" not in text:
        raise h1.HorizonsUnavailable(f"no vectors for {hid}: {text[-400:]}")
    rows = {}
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        st = [float(v) for v in p[2:8]]
        if any(st):
            rows[round(float(p[0]), 6)] = (st[:3], st[3:])
    return rows, text, params


BANDS = ((1 / 24, 3, "1 h"), (0.25, 20, "6 h"), (1.0, math.inf, "1 d"))        # step (days), to this far from the middle, Horizons' name


def grid(jdc, half, bands=BANDS):
    """Truth times (TDB JD): hourly to 3 d, 6-hourly to 20 d, daily to the edge."""
    out = set()
    for step, span, _ in bands:
        span = min(span, half)
        k = math.floor(span / step)
        base = round(jdc / step) * step
        for i in range(-k, k + 1):
            t = base + i * step
            if abs(t - jdc) <= half:
                out.add(round(t, 6))
    return sorted(out)


def truth(hid, jdc, half, log_texts, bands=BANDS):
    """The body's states on the grid: local first, then fetch the missing
    pieces (one request per grid band)."""
    have, used = local_states(hid)
    want = grid(jdc, half, bands)
    missing = [t for t in want if t not in have]
    fetched = []
    if missing:
        for step, span, label in bands:
            span = min(span, half)
            band = [t for t in missing if abs(t - jdc) <= span + step + 1e-9 and abs(t / step - round(t / step)) < 1e-3]
            if not band:
                continue
            a, b = min(band), max(band)
            b = max(b, a + step)          # Horizons needs start < stop
            rows, text, params = fetch(hid, a, b, label)
            log_texts.append((text, params))
            have.update(rows)
            fetched.append(label)
            missing = [t for t in missing if t not in have]
    still = [t for t in want if t not in have]
    if still:
        raise SystemExit(f"{hid}: {len(still)} grid times still missing after fetching: {still[:5]}")
    ts = np.array(want)
    P = np.array([have[t][0] for t in want]); V = np.array([have[t][1] for t in want])
    return ts, P, V, used, fetched


# ------------------------------------------------------------------ model (mirror of engine/smallbodyfixes.js)
def model(fix_t, fix_p, fix_v, ts):
    """Blended two-body arcs between neighbouring fixes; coast outside."""
    order = np.argsort(fix_t)
    ft, fp, fv = fix_t[order], fix_p[order], fix_v[order]
    ts = np.asarray(ts, float)
    out = np.empty((len(ts), 3))
    arc = lambda k, t: hf.propagate(fp[k], fv[k], t - ft[k], GM_SUN)[0]  # noqa: E731
    seg = np.searchsorted(ft, ts, side="right")                       # ts lies between fixes seg - 1 and seg
    for hi in np.unique(seg):
        m = seg == hi
        t = ts[m]
        if hi == 0 or hi == len(ft):
            out[m] = arc(0 if hi == 0 else -1, t)
            continue
        lo = hi - 1
        u = (t - ft[lo]) / (ft[hi] - ft[lo]); w = (u * u * (3 - 2 * u))[:, None]
        out[m] = (1 - w) * arc(lo, t) + w * arc(hi, t)
    return out


def place(ts, P, V, bound_km, anchors):
    """Indices of fixes: anchors, then the worst sample over its bound until none is."""
    idx = sorted(set(anchors))
    for _ in range(500):
        m = model(ts[idx], P[idx], V[idx], ts)
        err = np.linalg.norm(m - P, axis=1) * AU_KM
        ratio = err / bound_km
        k = int(np.argmax(ratio))
        if ratio[k] <= 1.0:
            return idx, err, ratio
        idx = sorted(set(idx) | {k})
    raise SystemExit("fix placement did not converge")


# ------------------------------------------------------------------ a stay
def earth_pass(flight, name, a, b):
    """More samples (UTC) where the body itself passes Earth between a and b, bent within hours (Apophis, 2029-04-13):
    hourly inside 3 million km, every 5 minutes inside 300,000 km."""
    import clean_record
    n = int((b - a).total_seconds() // 3600)
    ds = [a.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=k + 1) for k in range(n)]
    if clean_record.has_files(flight):
        planets = clean_record.CleanPull(flight, IDS[flight]["id"], "500@10", "AU-D").planets
    else:                           # the mission has a path of the body, and none of its own craft
        with open(clean_record.manifest_path(flight)) as f:
            planets = clean_record.C.planets_for(clean_record.C.de_path(flight, json.load(f)))
    et = [clean_record.C.et_of(d) for d in ds]
    _, p, _ = clean_record.asteroid_states(flight, name, et)
    q = math.radians(clean_record.C.OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(q), math.sin(q)], [0, -math.sin(q), math.cos(q)]])
    km = np.linalg.norm(p * AU_KM - planets.from_sun("Earth", np.array(et)) @ m.T, axis=1)
    out = {d for d, r in zip(ds, km) if r < 3e6 and d < b}
    return out | {d + dt.timedelta(minutes=5 * k) for d, r in zip(ds, km) if r < 3e5 for k in range(12) if d + dt.timedelta(minutes=5 * k) < b}


def split_stays(timeline):
    """{body: its stay} from timeline entries (kind "orbit", start to end). The body's other entries must lie inside the
    stay, which covers them; one that reaches outside would need a window of its own beside the stay's: refused."""
    out = {}
    for body in dict.fromkeys(e["body"] for e in timeline if e.get("kind") == "orbit" and e.get("end")):
        mine = [(hf.utc(e["start"]), hf.utc(e.get("end") or e["start"]), e) for e in timeline if e.get("body") == body]
        a, b, whole = max((q for q in mine if q[2].get("kind") == "orbit" and q[2].get("end")), key=lambda q: q[1] - q[0])
        past = [f"{e.get('kind')} {e['start']}" + (f" to {e['end']}" if e.get("end") else "") for lo, hi, e in mine if lo < a or hi > b]
        if past:
            raise SystemExit(f"{body}: {', '.join(past)} reaches outside the stay {whole['start']} to {whole['end']}: "
                             "meetings with one body both in and outside a stay aren't supported yet")
        out[body] = whole
    return out


def horizons_stay(hid, a, b, texts):
    """The body's Horizons states over a stay's window (UTC datetimes), 6-hourly, from just before a to just after b; closer
    together where the body passes Earth, as earth_pass has it. (JD TDB, positions, velocities, files used, steps fetched)"""
    lo, hi = hf.tdb_jd(a), hf.tdb_jd(b)
    mid, half = (lo + hi) / 2, (hi - lo) / 2 + 0.25
    ts, P, V, used, fetched = truth(hid, mid, half, texts, ((0.25, half, "6 h"),))
    used, wide = set(used), 0.25
    for step, km, label in ((1 / 24, 3e6, "1 h"), (1 / 288, 3e5, "5 m")):
        earth = run_engine_js("""async (ts) => { const E = await import('/engine/index.js');
          return ts.map((t) => E.computeStateVector(E.PLANET_ELEMENTS.Earth, t).pos); }""", [float(t) - J2000 for t in ts])
        near = ts[np.linalg.norm(P - np.array(earth), axis=1) * AU_KM < km]
        if not len(near):
            break
        span = (near[-1] - near[0]) / 2 + wide
        t, p, v, u, f = truth(hid, (near[0] + near[-1]) / 2, span, texts, ((step, span, label),))
        ts, k = np.unique(np.concatenate([ts, t]), return_index=True)
        P, V = np.concatenate([P, p])[k], np.concatenate([V, v])[k]
        used, fetched, wide = used | set(u), fetched + f, step
    return ts, P, V, used, fetched


def craft_distance(flight, ts, P):
    """The craft's distance (km) from a body at P (AU, ecliptic) at ts (JD TDB), from its checked record: NaN where that
    has nothing."""
    import clean_record
    if not clean_record.has_files(flight):
        return np.full(len(ts), np.nan)
    e = math.radians(clean_record.C.OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])
    x = clean_record.CleanPull(flight, IDS[flight]["id"], "500@10", "AU-D").states((ts - J2000) * 86400)
    return np.linalg.norm(x[:, :3] @ m.T - P * AU_KM, axis=1)


def stay(flight, name, start, end, half, last, hid, texts):
    """A body the craft stayed at from start to end (UTC datetimes): the window, fixes and report, from the mission's files,
    or from Horizons (`hid`; new responses go to `texts`) when they have no path of the body.
    `last`: nothing flies after it, so the window ends with it."""
    day = dt.timedelta(days=1)
    a, b = start - half * day, end if last else end + half * day
    dj = lambda d: round(hf.jd_utc(d) - J2000, 8)  # noqa: E731
    own, used, fetched = in_mission_file(flight, name), set(), []
    if own:
        import clean_record
        while b > end and not clean_record.asteroid_fixes(flight, name, [b]):     # the mission's file of the body ends sooner
            b = max(end, b - day)
        midnight = lambda d: d.replace(hour=0, minute=0, second=0, microsecond=0)  # noqa: E731
        ds = {a, b, start, end}
        for lo, hi, step in ((a, start, 0.25), (start, end, 1), (end, b, 0.25)):   # the pull is felt from the legs either side
            d = midnight(lo) + day
            while d < hi:
                ds.add(d); d += step * day
        ds |= earth_pass(flight, name, a, b)
        ds = sorted(ds)
        rows = clean_record.asteroid_fixes(flight, name, ds)
        if len(rows) != len(ds):
            raise SystemExit(f"{name}: the mission's file doesn't cover {a:%Y-%m-%d} to {b:%Y-%m-%d}")
        ts = np.array([hf.tdb_jd(d) for d in ds]); P, V = np.array(rows)[:, 1:4], np.array(rows)[:, 4:7]
        goes_in, goes_out = np.array([d <= start for d in ds]), np.array([d >= end for d in ds])
        dcraft = np.full(len(ts), np.nan)
        if clean_record.has_files(flight):
            craft = clean_record.CleanPull(flight, IDS[flight]["id"], "500@10", "AU-D")
            for lo, hi in ((a, start), (end, b)):
                if hi > lo:
                    craft.fetch(midnight(lo), midnight(hi) + day, "6 h")
            held = craft.arrays()
            ct = np.array([hf.tdb_jd(d) for d in held[0]])
            k = np.array([int(np.argmin(np.abs(ct - t))) for t in ts])
            near = np.abs(ct[k] - ts) < 0.02                                      # one the check left out has no distance
            dcraft[near] = np.linalg.norm(held[2][k] - P, axis=1)[near] * AU_KM
        at = [ds.index(a), ds.index(start), ds.index(end), ds.index(b)]
        edges = [round(dj(a), 6), round(dj(b), 6)]
    else:
        ts, P, V, used, fetched = horizons_stay(hid, a, b, texts)
        rows = [[round(tdb_to_ut(float(t)), 9), *map(float, p), *map(float, v)] for t, p, v in zip(ts, P, V)]
        t0, t1 = hf.tdb_jd(start), hf.tdb_jd(end)
        goes_in, goes_out = ts <= t0, ts >= t1
        dcraft = craft_distance(flight, ts, P)
        at = [0, int(np.argmin(np.abs(ts - t0))), int(np.argmin(np.abs(ts - t1))), len(ts) - 1]
        edges = [round(rows[0][0] - J2000, 6), round(rows[-1][0] - J2000, 6)]
    bound = REL * np.linalg.norm(P, axis=1) * AU_KM
    for way, leg in (("in", goes_in), ("out", goes_out & (b > end))):
        bare = int(np.sum(leg & np.isnan(dcraft)))
        if bare:
            log(f"{name.lower()}: no distance from a checked record of the craft at {bare} of {int(leg.sum())} samples on the way {way}: "
                f"the bound there is {REL:g} r")
    out = (goes_in | goes_out) & ~np.isnan(dcraft)
    bound[out] = np.minimum(np.maximum(FRACTION * dcraft[out], FLOOR_KM), bound[out])
    # a fix is added at the worst sample; in a mission's file every fourth day will do to find it inside the stay
    some = np.array([not own or o or i in at or i % 4 == 0 for i, o in enumerate(out)])
    where = np.nonzero(some)[0]
    idx, _, _ = place(ts[some], P[some], V[some], bound[some], [int(np.searchsorted(where, i)) for i in at])
    idx = where[idx]
    err = np.linalg.norm(model(ts[idx], P[idx], V[idx], ts) - P, axis=1) * AU_KM
    ratio = err / bound
    if ratio.max() > 1.05:
        raise SystemExit(f"{name}: {ratio.max():.2f} of the bound between the samples used")
    window = {"from": edges[0], "to": edges[1], "flight": flight, "event": "stay", "ca": dj(start), "caDistanceKm": None,
              "stay": [dj(start), dj(end)]}
    log(f"{name.lower()} {start:%Y-%m-%d} .. {end:%Y-%m-%d}: {len(idx)} fixes ({len(ts)} samples of "
        + ("the mission's file" if own else f"Horizons; local files {len(used)}, fetched {fetched or 'none'}")
        + f"), max {err.max():,.0f} km, worst ratio {ratio.max():.2f}"
        + (f"; on the way in and out max {err[out].max():,.0f} km" if out.any() else ""))
    return window, [rows[i] for i in idx], {"fixes": len(idx), "samples": len(ts), "maxKm": float(err.max()), "maxRatio": float(ratio.max()),
                                            "caErrKm": float(err[at[1]]), "ca": hf.iso(start), "caDistanceKm": None,
                                            "local": len(used), "fetched": fetched}, used


def in_mission_file(flight, name):
    """Whether the craft's checked record (files.json "smallBodies") has the mission's own path of this body."""
    from fetch_trajectory_files import manifest_path
    path = manifest_path(flight)
    return os.path.exists(path) and any(b["name"] == name for b in json.load(open(path)).get("smallBodies", []))


def met(flight, name, jd_guess, half):
    """A body flown past, read from the mission's own path of it (Borrelly in 2001: JPL's present orbit of the comet, fitted
    to 2014-2025, is 230,000 km from where Deep Space 1 met it): closest approach (JD TDB), its distance (km), the grid and states where the
    file covers it, the craft's distance (km), and the state at closest approach. The craft's path is its checked record."""
    import clean_record
    e = math.radians(clean_record.C.OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])
    pull = clean_record.CleanPull(flight, IDS[flight]["id"], "500@10", "AU-D")
    et = lambda jd: (np.asarray(jd, float) - J2000) * 86400  # noqa: E731
    body = lambda jd: clean_record.asteroid_states(flight, name, et(jd))[1:]  # noqa: E731

    def distance(jd):
        return np.linalg.norm(pull.states(et(jd))[:, :3] @ m.T - body(jd)[0] * AU_KM, axis=1)
    jdc = jd_guess
    for span, step in ((1.5, 600), (900 / 86400, 5), (6 / 86400, 0.05)):
        t = jdc + np.arange(-span, span, step / 86400)
        jdc = float(t[int(np.nanargmin(distance(t)))])
    ts = np.array(grid(jdc, half))
    P, V = body(ts)
    ok = ~np.isnan(P).any(axis=1) & ~np.isnan(V).any(axis=1)
    ts, P, V = ts[ok], P[ok], V[ok]
    d = distance(ts)
    good = ~np.isnan(d)                 # the check leaves out steps in the craft's path
    at = body([jdc])
    return jdc, float(distance([jdc])[0]), ts, P, V, np.interp(ts, ts[good], d[good]), [*at[0][0], *at[1][0]]


def stay_source(flight, name, text):
    """The sources[] entry of a body read from the mission's own file of it."""
    import clean_record
    from fetch_trajectory_files import manifest_path
    man = json.load(open(manifest_path(flight)))
    b = next(q for q in man["smallBodies"] if q["name"] == name)
    names = clean_record.C.ephemerides(b)
    es = [next(q for q in man["files"] if q["name"] == n) for n in names]
    return {"id": f"{flight}-{name.lower()}-{names[0]}", "type": "spice", "target": str(b["naifId"]), "centre": "500@10",
            "files": [{q: e[q] for q in ("name", "url", "sha256", "accessed") if q in e} for e in es],
            "statesSha256": hashlib.sha256(text.encode()).hexdigest(),
            "note": "the mission's own path of the body, as the craft's path is read; Horizons' daily states check the n-body span over the show interval"}


def horizons_source(hid, texts, local_used, steps):
    """The sources[] entry of a body read from Horizons, and the responses its states came from: fetched now, then
    archived (sorted by path)."""
    blobs = [t for t, _ in texts] + [open(os.path.join(HORIZONS, f), "rb").read().decode("utf-8", "replace") for f in sorted(local_used)]
    sol = next((m.group(1).strip() for m in (re.search(r"Target body name:[^\n]*\{source:\s*([^}]+)\}", t) for t in blobs) if m), None)
    return {"id": f"hz-{re.sub(r'[^\w=]+', '-', number_of(hid))}-{dt.date.today():%Y-%m-%d}", "type": "horizons", "target": hid, "centre": "500@10", "solution": sol,
            "fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "query": {"CENTER": "500@10", "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2",
                      "OUT_UNITS": "AU-D", "steps": steps},
            "sha256": hashlib.sha256("".join(blobs).encode()).hexdigest(), "archived": sorted(local_used), "fetchedNow": len(texts),
            "note": "states read from the local archive (sources/horizons/, files listed) first; only missing times fetched"}, blobs


# ------------------------------------------------------------------ show interval
def flight_events(flight):
    """Days since J2000 (UT) of the flight's events: launch, gravity
    assists, timeline encounters, and the end of its legs."""
    days = lambda iso: (hf.utc(iso) - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400
    ev = []
    la = flight.get("launch")
    la = la.get("t") if isinstance(la, dict) else la
    if la:
        ev.append(days(la))
    legs = flight.get("legs") or []
    for l in legs:
        if l.get("type") == "gravity_assist" and l.get("date"):
            ev.append(days(l["date"]))
    for e in flight.get("timeline", []):
        if e.get("kind") == "observation":  # seen from afar: not a place on the way
            continue
        if e.get("start"):
            ev.append(days(e["start"]))
    end = None
    for l in legs:
        end = l.get("arrivalDate") or l.get("date") or end
    if end:
        ev.append(days(end))
    return sorted(set(round(x, 6) for x in ev))


def show_interval(events, ca):
    """[previous event, next event] around closest approach (days)."""
    prev = [e for e in events if e < ca - 1]
    nxt = [e for e in events if e > ca + 1]
    return [prev[-1] if prev else ca, nxt[0] if nxt else ca]


def truth_daily(hid, d0, d1, texts):
    """Horizons daily (00:00 TDB) from d0 to d1 (days since J2000): local first."""
    have, used = local_states(hid)
    want = [round(j, 6) for j in np.arange(math.floor(d0 + J2000 - 0.5) + 0.5, d1 + J2000 + 1, 1.0)]
    missing = [t for t in want if t not in have]
    if missing:
        rows, text, params = fetch(hid, min(missing), max(max(missing), min(missing) + 1), "1 d")
        texts.append((text, params)); have.update(rows)
    ok = [t for t in want if t in have]
    return np.array(ok), np.array([have[t][0] for t in ok]), used


def mission_push(flight, name, until=3.0, step=20.0):
    """A comet's push from its own gas, as the mission's path of it holds it: A1, A2, A3 of the standard law (engine/push.js,
    'water-ice'; AU/day^2), least squares over `step`-day flights with the Sun, planets, and Moon wherever the comet is
    within `until` AU. Returns the fixes file's `push`, or None where it moves the comet less than 10 km in every step."""
    import check_body_data as cb
    import clean_record
    et = np.arange(-1000, 5000, step) * 86400.0
    _, P, V = clean_record.asteroid_states(flight, name, et)
    X, rows, miss, used = np.hstack([P * AU_KM, V * AU_KM / 86400]), [], [], []
    for i in range(len(et) - 1):
        if np.isnan(X[i:i + 2]).any() or np.linalg.norm(P[i]) > until:
            continue
        end = [cb.fly(X[i], et[i], et[i + 1], 80, g)[:3] for g in (None, (1e-9, 0, 0), (0, 1e-9, 0), (0, 0, 1e-9))]
        rows.append(np.stack([(q - end[0]) / 1e-9 for q in end[1:]], axis=1))
        miss.append(X[i + 1, :3] - end[0])
        used.append(i)
    if not rows or max(map(np.linalg.norm, miss)) < 10:
        return None
    a = np.linalg.lstsq(np.concatenate(rows), np.concatenate(miss), rcond=None)[0]
    left = max(float(np.linalg.norm(m - r @ a)) for r, m in zip(rows, miss))
    log(f"{name}: its own gas pushes it: A1 {a[0]:.3e}, A2 {a[1]:.3e}, A3 {a[2]:.1e} AU/day^2; {step:.0f}-day flights miss by "
        f"{max(map(np.linalg.norm, miss)):,.0f} km without it, {left:.1f} with it")
    return {"accel": [float(f"{q:.3e}") if abs(q) > 5e-12 else 0.0 for q in a], "sun": "water-ice",
            "how": f"fitted to the mission's path of the comet within {until:g} AU of the Sun, {hf.iso(C_utc(et[used[0]]))[:10]} to "
                   f"{hf.iso(C_utc(et[used[-1] + 1]))[:10]}, in {step:.0f}-day flights: {max(map(np.linalg.norm, miss)):.0f} km off without it, {left:.1f} with it",
            "law": "Marsden, Sekanina, and Yeomans 1973, AJ 78, 211"}


def C_utc(et):
    return hf.dt_of_jd_utc(J2000 + et / 86400)


def horizons_push(text):
    """The same from a Horizons header (A1, A2, A3, DT, and the law's constants where they aren't the standard ones), or None."""
    v = {k: float(m.group(1)) for k in ("A1", "A2", "A3", "DT", "ALN", "NK", "NM", "NN", "R0")
         if (m := re.search(rf"\b{k}=\s*([-+.\dE]+)", text))}
    if not any(v.get(k) for k in ("A1", "A2", "A3")):
        return None
    sun = "water-ice"
    if any(abs(v.get(k, 0) / q - 1) > 1e-6 for k, q in (("ALN", 0.1112620426), ("NK", 4.6142), ("NM", 2.15), ("NN", 5.093), ("R0", 2.808))):
        if any(k not in v for k in ("ALN", "NK", "NM", "NN", "R0")):
            raise SystemExit(f"a gas law with constants missing ({v})")
        sun = {"alpha": v["ALN"], "r0": v["R0"], "m": v["NM"], "n": v["NN"], "k": v["NK"]}      # 3I/ATLAS: 1/r^2
    return {"accel": [v.get(k, 0.0) for k in ("A1", "A2", "A3")], "sun": sun, **({"delay": v["DT"]} if v.get("DT") else {}),
            "how": "JPL Horizons' own terms for this orbit", "law": "Marsden, Sekanina, and Yeomans 1973, AJ 78, 211"}


def check_show(key, hid, fixes, w, texts, own=None, push=None):
    """Integrate from the window's outer fixes to the show edges (the
    engine's own code, headless) and cut the interval where it passes
    SHOW_REL x r of Horizons. Returns (show, maxRatio, maxKm, used).
    own: (flight, name) where the fixes come from the mission's path of the body: the span is measured against that file, not
    Horizons, and cut where the file ends. push: the body's own (a comet's gas)."""
    inside = [f for f in fixes if w["from"] - 1e-6 <= f[0] - J2000 <= w["to"] + 1e-6]
    lo, hi = inside[0], inside[-1]
    show = list(w["show"])
    if own:
        import clean_record
        jd = np.arange(math.floor(show[0] + J2000 - 0.5) + 0.5, show[1] + J2000 + 1, 1.0)
        P, V = clean_record.asteroid_states(*own, (jd - J2000) * 86400)[1:]
        ok, used = ~np.isnan(P).any(axis=1) & ~np.isnan(V).any(axis=1), set()
        jd, P = jd[ok], P[ok]
        show = [max(show[0], jd[0] - J2000), min(show[1], jd[-1] - J2000)]
    else:
        jd, P, used = truth_daily(hid, show[0], show[1], texts)
    tu = jd - J2000 - np.array([hf.tdb_minus_utc_s(hf.EPOCH + dt.timedelta(days=float(j - J2000))) for j in jd]) / 86400
    res = run_engine_js("""async (a) => {
      const E = await import('/engine/index.js');
      const side = (f, t1, ts) => { if (!ts.length) return [];
        const g = E.integrateSmallBody(f[0] - 2451545, f.slice(1, 4), f.slice(4), t1, a.push);
        return ts.map((t) => E.hermiteSample(g, t).pos); };
      return {before: side(a.lo, a.s0, a.tb), after: side(a.hi, a.s1, a.ta)}; }""",
        {"push": push, "lo": lo, "hi": hi, "s0": show[0], "s1": show[1],
         "tb": [float(t) for t in tu if t < lo[0] - J2000], "ta": [float(t) for t in tu if t > hi[0] - J2000]})
    worst, worst_km = 0.0, 0.0
    for name, sel, sign in (("before", tu < lo[0] - J2000, -1), ("after", tu > hi[0] - J2000, 1)):
        if not sel.any():
            continue
        err = np.linalg.norm(np.array(res[name]) - P[sel], axis=1) * AU_KM
        ratio = err / (SHOW_REL * np.linalg.norm(P[sel], axis=1) * AU_KM)
        t = tu[sel]
        order = np.argsort(sign * t)                    # outward from the fix
        over = np.where(ratio[order] > 1)[0]
        if len(over):
            cut = t[order][over[0] - 1] if over[0] else (lo if sign < 0 else hi)[0] - J2000
            log(f"{key}: n-body passes {SHOW_REL:g} r {name} the window on {hf.iso(hf.dt_of_jd_utc(t[order][over[0]] + J2000))[:10]}: show cut there")
            show[0 if sign < 0 else 1] = float(cut)
            keep = (sign * t) <= sign * cut
            ratio, err = ratio[keep], err[keep]
        if len(ratio):
            worst, worst_km = max(worst, float(ratio.max())), max(worst_km, float(err.max()))
    return [round(show[0], 6), round(show[1], 6)], worst, worst_km, used


# ------------------------------------------------------------------ self-check
SELF_CHECK_JS = """async () => {
  const E = await import('/engine/index.js');
  const key = 'dinkinesh', el = E.SMALL_BODIES[key].elements, out = [];
  const check = (name, ok, detail) => out.push({name, ok, detail});
  const t0 = 8700, base = (t) => E.computeSmallBodyStateAnalytic(el, t);
  // fixes: the analytic orbit nudged off by a few thousand km, so blending has work to do
  const nudge = (s, k) => s.pos.map((q, j) => q + 2e-5 * Math.sin(k + j)).concat(s.vel.map((q, j) => q + 1e-7 * Math.cos(k + j)));
  const ts = [t0, t0 + 20, t0 + 45, t0 + 90];
  const fixes = ts.map((t, k) => [t + 2451545, ...nudge(base(t), k)]);
  E.setSmallBodyFixes({bodies: {[key]: {fixes, windows: [{from: t0, to: t0 + 90, flight: 'test', show: [t0 - 30, t0 + 240]}]}}});
  const at = (t) => E.computeSmallBodyState(el, t);
  const exact = Math.max(...fixes.map((f) => Math.hypot(...at(f[0] - 2451545).pos.map((q, j) => q - f[1 + j]))));
  // velocity: reported vs a central difference, inside a span and across a fix
  let dv = 0;
  for (const t of [t0 + 7.3, t0 + 20, t0 + 33, t0 + 70]) {
    const h = 1e-3, a = at(t - h).pos, b = at(t + h).pos, v = at(t).vel;
    dv = Math.max(dv, Math.hypot(...v.map((q, j) => q - (b[j] - a[j]) / (2 * h))) / Math.hypot(...v));
  }
  // outside the window, within show: the n-body span from the outer fix (lazy), continuous at the fix
  const before = E.smallBodyFixesInfo()[key].integrated;
  const g = E.integrateSmallBody(t0 + 90, fixes[3].slice(1, 4), fixes[3].slice(4), t0 + 240);
  const coast = Math.hypot(...at(t0 + 150.3).pos.map((q, j) => q - E.hermiteSample(g, t0 + 150.3).pos[j]));
  const lazy = before === 0 && E.smallBodyFixesInfo()[key].integrated === 1;
  const v90 = at(t0 + 90).vel;
  const jump = Math.hypot(...at(t0 + 90 + 1e-7).pos.map((q, j) => q - at(t0 + 90 - 1e-7).pos[j] - 2e-7 * v90[j]));
  const kick = Math.hypot(...at(t0 + 90 + 1e-7).vel.map((q, j) => q - at(t0 + 90 - 1e-7).vel[j])) / Math.hypot(...at(t0 + 90).vel);
  // the planets' pull matters: the span is not the two-body coast
  const kep = E.keplerDrift(E.GM_SUN_AU3_DAY2, fixes[3].slice(1, 4), fixes[3].slice(4), 150);
  const pull = Math.hypot(...at(t0 + 240).pos.map((q, j) => q - kep.pos[j]));
  const tiers = [E.smallBodyTier(key, t0 + 10), E.smallBodyTier(key, t0 + 200), E.smallBodyTier('eurybates', t0),
                 E.smallBodyTier(key, t0 - 29), E.smallBodyTier(key, t0 - 31), E.smallBodyTier(key, t0 + 241)];
  const shown = [E.smallBodyShown(key, t0 + 239), E.smallBodyShown(key, t0 + 241)];
  const orb = E.smallBodyOrbitElements(key, t0 + 44), orbOk = orb !== el && Math.abs(orb.epochDays - (t0 + 45)) < 1e-9
    && Math.hypot(...E.computeSmallBodyStateAnalytic(orb, orb.epochDays).pos.map((q, j) => q - fixes[2][1 + j])) < 1e-12;
  E.setSmallBodyFixes(null);
  const back = Math.hypot(...E.computeSmallBodyState(el, t0 + 10).pos.map((q, j) => q - base(t0 + 10).pos[j]));
  check('exact at every fix', exact < 1e-13, exact.toExponential(1) + ' AU');
  check('velocity is the derivative of position (inside a span and at a fix)', dv < 1e-6, dv.toExponential(1));
  check('past the window: the n-body span from the outer fix, integrated on first use, continuous at the fix, not two-body',
        coast < 1e-15 && lazy && jump < 1e-12 && kick < 1e-6 && pull > 1e-6,
        `vs integrateSmallBody ${coast.toExponential(1)} AU, lazy ${lazy}, jump ${jump.toExponential(1)} AU, velocity ${kick.toExponential(1)}, planets moved it ${(pull * 149597870.7).toFixed(0)} km in 150 d`);
  check('tier: pinned in a window, approximate within its show interval, hidden beyond, null without fixes',
        tiers.join() === 'pinned,approximate,,approximate,hidden,hidden' && shown.join() === 'true,false', tiers.join() + ' / ' + shown.join());
  check("orbit line: the nearest fix's elements pass through it", orbOk, String(orbOk));
  check('setSmallBodyFixes(null) gives the elements back', back === 0, String(back));
  return out;
}"""


def self_check():
    res = run_engine_js(SELF_CHECK_JS, None)
    fails = 0
    for r in res:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']}: {r['detail']}")
        fails += not r["ok"]
    print(f"checks: {len(res)}, failed: {fails}")
    return 1 if fails else 0


# ------------------------------------------------------------------ main
def tdb_to_ut(jd_tdb):
    d = hf.EPOCH + dt.timedelta(days=jd_tdb - J2000)
    return jd_tdb - hf.tdb_minus_utc_s(d) / 86400.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight", nargs="?")
    ap.add_argument("--self-check", action="store_true", help="check engine/smallbodyfixes.js on made-up fixes and exit")
    ap.add_argument("--window-days", type=float, default=60.0)
    ap.add_argument("--flight-file", help="read the flight from here (e.g. staging/<flight>/<flight>.json)")
    ap.add_argument("--out", help="write the merged fix file here instead of data/bodies/small_body_fixes.json")
    ap.add_argument("--write", action="store_true", help="write data/bodies/small_body_fixes.json (or --out)")
    ap.add_argument("--json", help="write the run's report here")
    args = ap.parse_args()
    if args.self_check:
        sys.exit(self_check())
    if not args.flight:
        ap.error("flight is required")
    head, dirty = hf.git_head_and_clean()
    if args.write and dirty and not args.out:
        sys.exit("refusing --write: uncommitted changes under engine/ or tools/:\n  " + "\n  ".join(dirty))
    ffile = args.flight_file or os.path.join(ROOT, "data", "flights", args.flight + ".json")
    flight = json.load(open(ffile))
    sb = small_bodies()
    # Pluto is in SMALL_BODIES, but its waypoints are the planets' (tools/fit_planet_fixes.py)
    pf = os.path.join(ROOT, "data", "bodies", "planet_fixes.json")
    for n in json.load(open(pf))["bodies"] if os.path.exists(pf) else []:
        sb.pop(n.lower(), None)
    # 1. interactions
    inter = {}
    for e in flight.get("timeline", []):
        if e.get("body") in sb:
            # seen from afar (kind "observation"): the window is the sightings, padded, not a closest approach
            seen = e.get("kind") == "observation"
            inter.setdefault(e["body"], []).append((e["start"], e.get("end") or e["start"], seen))
    for k, v in sb.items():
        if args.flight in v["targetOfFlights"] and k not in inter:
            log(f"{k}: target of {args.flight} but no timeline entry: skipped (add the interaction to the timeline)")
    craft = (IDS.get(args.flight) or {}).get("id")
    import event_points as ep
    ep.h1.CACHE = horizons_dir("event_points")
    report, bodies_out, sources_out, show_texts = [], {}, [], {}
    for key, e in split_stays([e for e in flight.get("timeline", []) if e.get("body") in inter]).items():
        del inter[key]                          # the body's other meetings are inside the stay
        name, hid, texts = key.capitalize(), horizons_id(key, sb[key]["name"]), []
        start, end = hf.utc(e["start"]), hf.utc(e["end"])
        last = not any(q > hf.jd_utc(end) - J2000 + 1 for q in flight_events(flight))       # the flight ends there
        w, rows, r, used = stay(args.flight, name, start, end, args.window_days, last, hid, texts)
        push = None
        if in_mission_file(args.flight, name):
            src = stay_source(args.flight, name, json.dumps(rows))
        else:
            src, blobs = horizons_source(hid, texts, used, "6 h over the window, 1 h and 5 min where the body passes Earth")
            if "comet" in sb[key].get("types", []):
                push = next(filter(None, map(horizons_push, blobs)), None)
        report.append({"body": key, "horizons": hid, **r})
        sources_out.append(src)
        bodies_out[key] = {**({"push": push} if push else {}), "source": src["id"], "fixColumns": ["jdUt", "x", "y", "z", "vx", "vy", "vz"],
                           "fixes": sorted(rows), "windows": [w]}
    for key, dates in inter.items():
        hid = horizons_id(key, sb[key]["name"])
        own = in_mission_file(args.flight, key.capitalize())
        windows, all_ts, all_P, all_V, all_err, all_ratio, fix_idx = [], [], [], [], [], [], []
        texts, local_used = [], set()
        for d, d_end, seen in dates:
            t0 = hf.utc(d)
            jd_guess = hf.tdb_jd(t0)
            half = args.window_days
            if seen:
                span = hf.tdb_jd(hf.utc(d_end)) - jd_guess
                jdc, dmin, vrel = round(jd_guess + span / 2, 6), None, None
                half += math.ceil(span / 2)
            elif own:
                jdc, dmin, ts, P, V, dcraft, ca_state = met(args.flight, key.capitalize(), jd_guess, half)
            elif craft:
                jdc, dmin, vrel = ep.refine_min(craft, hid, jd_guess)
            else:
                jdc, dmin, vrel = jd_guess, None, None
            if own:
                used, fetched = [], []
            else:
                ts, P, V, used, fetched = truth(hid, jdc, half, texts)
            local_used.update(used)
            # craft distance for the bound
            if own:
                pass
            elif craft:
                cj, cp, _ = ep.window(craft, ts[0], ts[-1], "1 h")
                cpi = np.stack([np.interp(ts, cj, cp[:, j]) for j in range(3)], axis=1)
                dcraft = np.linalg.norm(cpi - P, axis=1) * AU_KM
            else:
                dcraft = np.full(len(ts), np.inf)
            rsun = np.linalg.norm(P, axis=1) * AU_KM
            bound = np.clip(FRACTION * dcraft, FLOOR_KM, REL * rsun)
            ca_i = int(np.argmin(np.abs(ts - jdc)))
            idx, err, ratio = place(ts, P, V, bound, [0, len(ts) - 1, ca_i])
            # exact closest-approach state as a fix too (TLIST)
            if not own:
                ca_state = ep.states_at(hid, [jdc])[0] if craft else None
            ts_f = list(ts[idx]); P_f = list(P[idx]); V_f = list(V[idx])
            if ca_state is not None:
                ts_f.append(jdc); P_f.append(np.array(ca_state[:3])); V_f.append(np.array(ca_state[3:]))
            o = np.argsort(ts_f)
            ts_f = np.array(ts_f)[o]; P_f = np.array(P_f)[o]; V_f = np.array(V_f)[o]
            m = model(ts_f, P_f, V_f, ts)
            err = np.linalg.norm(m - P, axis=1) * AU_KM; ratio = err / bound
            from_d, to_d = tdb_to_ut(ts[0]) - J2000, tdb_to_ut(ts[-1]) - J2000
            windows.append({"from": round(from_d, 6), "to": round(to_d, 6), "flight": args.flight, "event": "observation" if seen else "flyby",
                            "ca": round(tdb_to_ut(jdc) - J2000, 8), "caDistanceKm": round(dmin, 1) if dmin else None})
            for t, p, v in zip(ts_f, P_f, V_f):
                fix_idx.append([round(tdb_to_ut(float(t)), 9), *map(float, p), *map(float, v)])
            caerr = float(err[np.argmin(np.abs(ts - jdc))])
            report.append({"body": key, "horizons": hid, "ca": hf.iso(hf.dt_of_jd_utc(tdb_to_ut(jdc))),
                           "caDistanceKm": dmin, "fixes": len(ts_f), "samples": len(ts), "maxKm": float(err.max()),
                           "maxRatio": float(ratio.max()), "caErrKm": caerr, "local": len(used), "fetched": fetched})
            log(f"{key} {report[-1]['ca']}: {len(ts_f)} fixes over +-{half:.0f} d ({len(ts)} samples; local files {len(used)}, "
                f"fetched {fetched or 'none'}), max {err.max():,.1f} km, worst ratio {ratio.max():.2f}, at CA {caerr:.2f} km")
        src, blobs = horizons_source(hid, texts, local_used, "1 h within 3 d, 6 h within 20 d, 1 d to the window edge")
        sources_out.append(src)
        sid = src["id"]
        if own:
            src = {**stay_source(args.flight, key.capitalize(), json.dumps(sorted(fix_idx))),
                   "note": "the mission's own path of the body; it also checks the n-body span over the show interval"}
            sources_out[-1], sid = src, src["id"]
        bodies_out[key] = {"source": sid, "fixColumns": ["jdUt", "x", "y", "z", "vx", "vy", "vz"],
                           "fixes": sorted(fix_idx), "windows": windows}
        if "comet" in sb[key].get("types", []):
            push = mission_push(args.flight, key.capitalize()) if own else next(filter(None, map(horizons_push, blobs)), None)
            if push:
                bodies_out[key] = {"push": push, **bodies_out[key]}
    # show interval: previous to next flight event, checked against Horizons
    events = flight_events(flight)
    for k, b in bodies_out.items():
        hid = horizons_id(k, sb[k]["name"])
        for w, r in zip(b["windows"], [x for x in report if x["body"] == k]):
            if w["event"] == "observation":      # shown in its window only (user, 2026-12-22)
                w["show"] = [w["from"], w["to"]]
                r.update({"show": w["show"]})
                continue
            w["show"] = show_interval(events, w["ca"])
            if w["event"] == "stay":             # to the next event after it leaves
                w["show"][1] = min([e for e in events if e > w["stay"][1]], default=w["to"])
                w["show"] = [min(w["show"][0], w["from"]), max(w["show"][1], w["to"])]
            w["show"], ratio, km, used = check_show(k, hid, sorted(b["fixes"]), w, show_texts.setdefault(k, []),
                                                  own=(args.flight, k.capitalize()) if w["event"] != "stay" and in_mission_file(args.flight, k.capitalize()) else None,
                                                  push=b.get("push"))
            r.update({"show": w["show"], "showMaxRatio": ratio, "showMaxKm": km})
            src = next(x for x in sources_out if x["id"] == b["source"])
            src["archived"] = sorted(set(src.get("archived", [])) | set(used))
            src["fetchedNow"] = src.get("fetchedNow", 0) + len(show_texts[k])
            src["note"] = src["note"] if src["type"] == "spice" else ("states read from the local archive (sources/horizons/, files listed) first; only missing times fetched; "
                           "daily states over each show interval check the n-body span")
            yrs = (w["show"][1] - w["show"][0]) / 365.25
            log(f"{k}: shown {w['from'] - w['show'][0]:.0f} d before and {w['show'][1] - w['to']:.0f} d after the window "
                f"({yrs:.1f} yr in all); n-body vs Horizons daily: max {km:,.0f} km, {ratio:.2f} of {SHOW_REL:g} r")
    # verify in the engine itself
    eng = run_engine_js("""async (a) => {
        const E = await import('/engine/index.js');
        E.setSmallBodyFixes({bodies: a.bodies});
        const out = {};
        for (const [k, ts] of Object.entries(a.times)) out[k] = ts.map((t) => E.computeSmallBodyState(E.SMALL_BODIES[k].elements, t).pos);
        return out; }""", {"bodies": bodies_out, "times": {k: [f[0] - J2000 for f in b["fixes"]] for k, b in bodies_out.items()}})
    worst = 0.0
    for k, b in bodies_out.items():
        d = np.linalg.norm(np.array(eng[k]) - np.array([f[1:4] for f in b["fixes"]]), axis=1) * AU_KM
        worst = max(worst, float(d.max()))
    log(f"engine check: the engine reproduces every fix within {worst * 1000:.3f} m")
    # merge into the file
    dest = os.path.abspath(args.out) if args.out else OUT_DEFAULT
    if args.write or args.out:
        old = json.load(open(dest)) if os.path.exists(dest) else (json.load(open(OUT_DEFAULT)) if os.path.exists(OUT_DEFAULT) else None)
        data = old or {"schemaVersion": 2,
                       "about": ("Small-body fixes (engine/smallbodyfixes.js): JPL Horizons states of asteroids and comets in a window "
                                 "around each craft interaction, so a body is where the craft met it. Between fixes the engine moves the "
                                 "body on two-body arcs about the Sun from both neighbouring fixes, blended. Close, not definitive: within "
                                 "the bound below of JPL Horizons, which is the definitive source: https://ssd.jpl.nasa.gov/horizons/"),
                       "bound": {"fractionOfCraftDistance": FRACTION, "floorKm": FLOOR_KM, "maxRel": REL,
                                 "rule": "min(max(0.02 x craft distance, 10 km), 1e-5 x distance from the Sun) at every sample in a window"},
                       "sources": [], "bodies": {}, "calculated": {}}
        data.pop("reach", None)
        data["about"] = ("Small-body fixes (engine/smallbodyfixes.js): JPL Horizons states of asteroids and comets in a window "
                         "around each craft interaction, so a body is where the craft met it. Inside a window the engine moves the "
                         "body on two-body arcs about the Sun from both neighbouring fixes, blended; outside it, within the window's "
                         "show interval, it integrates the body with the Sun and planets from the outer fixes; beyond, the app hides "
                         "it. Close, not definitive: within the bounds below of JPL Horizons, which is the definitive source: "
                         "https://ssd.jpl.nasa.gov/horizons/")
        data["show"] = {"maxRel": SHOW_REL, "rule": ("windows[].show = [from, to] (days since J2000, UT): the flight's previous event "
                        "(launch, gravity assist, flyby) to its next (or the end of its data); cut where the engine's n-body span "
                        "would pass 1e-5 r of Horizons (checked daily). The window always counts as shown.")}
        for k, b in bodies_out.items():
            prev = data["bodies"].get(k)
            if prev:   # replace this flight's windows only
                keep_w = [w for w in prev["windows"] if w["flight"] != args.flight]
                keep_f = [f for f in prev["fixes"] if not any(w["from"] - 1e-6 <= f[0] - J2000 <= w["to"] + 1e-6
                                                                for w in prev["windows"] if w["flight"] == args.flight)]
                b = {**({"push": prev["push"]} if prev.get("push") else {}), **b, "fixes": sorted(keep_f + b["fixes"]), "windows": keep_w + b["windows"]}
            data["bodies"][k] = b
        data["sources"] = [s for s in data["sources"] if s["id"] not in {x["id"] for x in sources_out}] + sources_out
        data["calculated"][args.flight] = {"engine": hf.engine_version(), "tool": f"fit_small_body_fixes.py@{head}" + ("+dirty" if dirty else ""),
                                           "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                           "windowDays": args.window_days,
                                           "bodies": {r["body"] + "@" + r["ca"][:10]: {"fixes": r["fixes"], "maxKm": round(r["maxKm"], 2),
                                                      "maxRatio": round(r["maxRatio"], 3), "caErrKm": round(r["caErrKm"], 3)} for r in report}}
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        hf.write_json(dest, data)
        log(f"wrote {os.path.relpath(dest, ROOT)}")
    if args.json:
        json.dump(report, open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
