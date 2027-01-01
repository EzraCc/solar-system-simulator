#!/usr/bin/env python3
"""How far is a flight's drawn path from JPL Horizons, and what would a
tolerance-driven waypoint fit cost? (docs/v2-port-plan.md §7, work package H1.)

## Why this exists

check_horizons.py samples 16 positions per leg and flags only at 0.05 /
0.15 AU, so anything smaller than ~7 million km goes unseen: course
corrections, the timing of a flyby, a waypoint taken on the wrong time
scale. §7 replaces fixed-rule waypoints (extend_path.py,
split_leg_horizons.py: every N degrees or N days) with error-driven ones,
under a published mathematical bound (§7.1). Before writing any legs (H2),
this report measures the current path against Horizons' dense track and
estimates what each bound would cost in waypoints.

H1 is REPORT ONLY: nothing under data/flights/ is modified.

## What it does

1. Truth: Horizons state vectors (position and velocity, Sun-centred
   500@10, ecliptic J2000, AU and AU/day), 6-hourly over the whole path and
   hourly while the craft is within --near-au of Venus or Earth. The
   header's revision date, "Fit to ... tracking data through" line and
   trajectory-kernel table are recorded: they set the accuracy floor per
   segment (tracked reconstruction vs prediction).
2. Model: the engine (engine/, the v1 port) runs headless in Chromium via
   Playwright, the same way check_v2_core.py does, from its own
   http.server. For every truth time it returns our heliocentric position
   (computeMultiLegPosition, the call the renderer makes) and velocity from
   computeFlightVelocity on the same leg elements computeMultiLegPosition
   uses (patched getGAChain elements after a flyby, else the leg's Lambert
   solve). The analytic velocity is spot-checked against a ±60 s central
   difference of the position.
3. Report, per leg and overall: position error split radial / along-track /
   cross-track, timing error (along-track / speed), speed error, distance
   travelled (path length, ours vs Horizons), the implied speed change at
   every waypoint (velocity jump between the legs that meet there), and
   the non-gravitational speed changes Horizons itself shows (manoeuvres),
   so a waypoint jump can be told apart from a real burn.
4. Tolerance cost: a dry-run greedy refinement in Python (Lambert arcs
   between Horizons points, exactly what a fixedPos leg is) under each §7.1
   bound, counting the waypoints it needs. No legs are written.

## Time scale (read this before trusting a timing number)

Horizons vector tables are on TDB; the catalog's dates are UTC (the engine
parses them as UTC). Every existing waypoint was fetched by
split_leg_horizons.py / extend_path.py with a TDB START_TIME and written
with the same clock reading as a UTC date, so each fixedPos sits ~69 s
late. This tool compares on that same convention (engine t = JD_TDB -
2451545.0, as check_horizons.py does), which isolates the physics error,
and reports separately what the 69 s label offset adds on a true UTC basis.

## Usage

    tools/.venv/bin/python tools/fit_horizons_path.py psp --report
    tools/.venv/bin/python tools/fit_horizons_path.py psp --json /tmp/psp_fit.json
    tools/.venv/bin/python tools/fit_horizons_path.py psp --no-md --skip-cost

Raw Horizons responses are cached in sources/horizons/fit_horizons_path/ (git-ignored),
so reruns make no requests. Requests are sequential, chunked by year, with
a pause between them and back-off on errors; if Horizons keeps failing the
tool stops and says so instead of looping.
"""

import argparse
import bisect
import datetime as dt
import hashlib
import heapq
import json
import math
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
from source_store import horizons_dir  # noqa: E402
from engine_gm import GM  # noqa: E402
CACHE = horizons_dir("fit_horizons_path")
HZ = "https://ssd.jpl.nasa.gov/api/horizons.api"
# Generic client name: no project or personal details in requests.
UA = "horizons-vector-client/1.0 (python-urllib)"
AU_KM = 149597870.7
SEC_PER_DAY = 86400.0
J2000_JD = 2451545.0
# The engine's own GM (tools/engine_gm.py), so the dry-run Lambert arcs are
# the ones the engine would draw.
GM_SUN_KM3_S2 = GM["Sun"]
MU = GM_SUN_KM3_S2 * SEC_PER_DAY ** 2 / AU_KM ** 3  # AU^3/day^2
# TDB - UTC since 2017-01-01 (37 leap s + 32.184 s), the offset between a
# Horizons clock reading and the same reading taken as UTC. Constant over
# every flight this tool fits today; earlier missions would need the
# leap-second table.
TDB_MINUS_UTC_S = 69.184
PLANETS = {"Venus": "299", "Earth": "399"}
# Sphere-of-influence radii (AU), as engine/bodies.js computeSOIAU gives
# them: inside these a heliocentric two-body arc can't follow the flyby bend.
SOI_AU = {"Venus": 0.72333199 * (GM["Venus"] / GM_SUN_KM3_S2) ** 0.4,
          "Earth": 1.00000011 * (GM["Earth"] / GM_SUN_KM3_S2) ** 0.4}
MONTHS = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}

# §7.1 default bounds (maintainer, 2026-12-11).
REL_POS = 1e-5        # |dr| <= 1e-5 * r
TIMING_S = 60.0       # |along| / v <= 60 s
REL_SPEED = 1e-4      # |dv| <= 1e-4 * v
# Source-accuracy floor for the tracked (reconstructed) part. Horizons
# publishes no per-craft number; "km-level" is the plan's working value
# (§7.1). Past the fit-to-tracking date the trajectory is a plan and no
# floor is known, so the predicted part is costed separately.
FLOOR_KM = 1.0
FLOOR_KMS = 1e-6      # 1 mm/s


class HorizonsUnavailable(RuntimeError):
    pass


# ------------------------------------------------------------------ Horizons
_last_request = [0.0]
ZERO_ROWS = []        # JDs Horizons answered with all-zero vectors (coverage holes)
FROZEN_ROWS = []      # JDs where Horizons repeated a state (craft not moving)
REFRESH = [False]     # --refresh: ignore the cache (after a Horizons revision)


def hz_get(params):
    """One Horizons API call, cached on disk by its parameters. Sequential,
    at least 1.5 s apart, three tries with growing back-off on 429/5xx or a
    network error; then HorizonsUnavailable (the caller stops)."""
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()
    path = os.path.join(CACHE, key + ".txt")
    if os.path.exists(path) and not REFRESH[0]:
        with open(path) as f:
            return f.read()
    url = HZ + "?" + urllib.parse.urlencode({"format": "text", **params})
    err = None
    for attempt in range(3):
        wait = 1.5 - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                text = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (429, 500, 502, 503, 504):
                raise HorizonsUnavailable(f"Horizons HTTP {e.code}: {e.reason}") from e
        except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
            err = e
        backoff = 10 * 3 ** attempt
        print(f"  Horizons request failed ({err}); backing off {backoff} s", file=sys.stderr)
        time.sleep(backoff)
    else:
        raise HorizonsUnavailable(f"Horizons unreachable after 3 tries: {err}")
    # Only cache real answers (an ephemeris or a coverage message), never
    # a transient error page.
    if "$$SOE" in text or "No ephemeris" in text or "Revised:" in text:
        with open(path, "w") as f:
            f.write(text)
    return text


def _hz_time(s):
    """'2018-AUG-12 08:17:51.0000' (from a coverage message) -> datetime."""
    s = s.strip()
    date, clock = (s.split(" ") + ["00:00"])[:2]       # a date-only row means 00:00
    y, mon, d = date.split("-")
    parts = clock.split(":")
    sec = float(parts[2]) if len(parts) > 2 else 0.0
    return dt.datetime(int(y), MONTHS[mon.upper()], int(d), int(parts[0]), int(parts[1])) + dt.timedelta(seconds=sec)


def jd_of(d):
    return (d - dt.datetime(2000, 1, 1, 12)).total_seconds() / SEC_PER_DAY + J2000_JD


def dt_of_jd(jd):
    return dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)


def hz_states(target, start, stop, step, header=False):
    """[(jd_tdb, [x,y,z] AU, [vx,vy,vz] AU/day)] from start to stop (datetimes,
    TDB), clipped to the target's coverage the way extend_path.py does.
    With header=True also returns the response text (for its header)."""
    params = {"COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": "'500@10'",
              "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2",
              "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES", "OBJ_DATA": "YES" if header else "NO",
              "START_TIME": f"'{start:%Y-%m-%d %H:%M}'", "STOP_TIME": f"'{stop:%Y-%m-%d %H:%M}'",
              "STEP_SIZE": f"'{step}'"}
    text = hz_get(params)
    if "$$SOE" not in text:
        pr = re.search(r"prior to A\.D\. (\d{4}-[A-Z]{3}-\d{2} [\d:.]+)", text)
        af = re.search(r"after A\.D\. (\d{4}-[A-Z]{3}-\d{2} [\d:.]+)", text)
        if pr:
            first = _hz_time(pr.group(1)) + dt.timedelta(minutes=5)
            # Stay on the requested grid (00:00, 06:00, ...) so samples line
            # up with waypoint and flyby dates.
            n, unit = step.split()
            sec = int(n) * {"h": 3600, "d": 86400, "m": 60}[unit[0]]
            first = start + dt.timedelta(seconds=math.ceil((first - start).total_seconds() / sec) * sec)
            if first < stop:
                return hz_states(target, first, stop, step, header)
        if af:
            last = _hz_time(af.group(1)) - dt.timedelta(minutes=5)
            if last > start:
                return hz_states(target, start, last, step, header)
        if "No ephemeris" in text:
            return ([], text) if header else []
        raise HorizonsUnavailable(f"Horizons gave no vectors for {target}:\n{text[-800:]}")
    rows = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        st = [float(v) for v in p[2:8]]
        if not any(st):
            # Horizons answers all-zero states inside a hole in its kernel
            # coverage (seen for Parker, 2026-Nov-22 .. 2027-Apr-05, in the
            # Dec 8 2026 revision) instead of an error: drop them, note it.
            ZERO_ROWS.append(float(p[0]))
            continue
        rows.append((float(p[0]), st[:3], st[3:]))
    return (rows, text) if header else rows


def parse_header(text):
    """Revision date, fit-to-tracking date and kernel table. The fit line is
    worded per craft ("Fit to post-launch tracking data through
    2026-Nov-15", "Data fit through ..."), so match either."""
    out = {"revised": None, "fitThrough": None, "fitLine": None, "kernels": []}
    m = re.search(r"Revised:\s*([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})", text)
    if m:
        out["revised"] = f"{m.group(3)}-{MONTHS[m.group(1).upper()]:02d}-{int(m.group(2)):02d}"
    m = re.search(r"((?:[Ff]it to|[Dd]ata fit)[^.]*?through\s+(\d{4})-([A-Z][a-z]{2})-(\d{1,2})[^.]*\.(?:[^.]*\.)?)", text, re.S)
    if m:
        out["fitThrough"] = f"{m.group(2)}-{MONTHS[m.group(3).upper()]:02d}-{int(m.group(4)):02d}"
        out["fitLine"] = " ".join(m.group(1).split())
    else:                                             # New Horizons: "tracking data cut-off July 20, 2026 19:11:55 TDB"
        m = re.search(r"(tracking\s+data\s+cut-off\s+([A-Z][a-z]{2})[a-z]*\s+(\d{1,2}),\s*(\d{4})[^).]*)", text)
        if m:
            out["fitThrough"] = f"{m.group(4)}-{MONTHS[m.group(2).upper()]:02d}-{int(m.group(3)):02d}"
            out["fitLine"] = " ".join(m.group(1).split())
    # Rows are "name start stop"; the clock is optional ("ahead_*.depm" of
    # STEREO-A, -234, lists dates only) and "to" may sit between the dates.
    for km in re.finditer(r"^\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s+(?:to\s+)?"
                          r"(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s*$", text, re.M):
        out["kernels"].append({"name": km.group(1), "start": km.group(2), "stop": km.group(3)})
    return out


def fetch_truth(target, t0, t1, step_h, fine_h, near_au):
    """Dense truth: step_h-hourly over [t0, t1] (datetimes, TDB), plus
    fine_h-hourly windows wherever the craft is within near_au of Venus or
    Earth. Returns (jd, pos, vel) arrays sorted by time, the header info,
    the close-pass windows and the planets' fine states."""
    def chunks(a, b, days):
        cur = a
        while cur < b:
            nxt = min(b, cur + dt.timedelta(days=days))
            yield cur, nxt
            cur = nxt

    print(f"Horizons {target}: {step_h} h vectors {t0:%Y-%m-%d} .. {t1:%Y-%m-%d}", file=sys.stderr)
    rows, header = [], None
    for a, b in chunks(t0, t1, 366):
        got = hz_states(target, a, b, f"{step_h} h", header=header is None)
        if header is None:
            got, text = got
            header = parse_header(text)
        rows += got
    if not rows:
        raise HorizonsUnavailable(f"no Horizons coverage for {target} in {t0}..{t1}")

    # Close passes: planets daily, interpolated onto the craft grid. A 0.05 AU
    # sphere takes days to cross, so daily is ample to find the windows.
    jd = np.array([r[0] for r in rows])
    pos = np.array([r[1] for r in rows])
    windows = []
    planets_daily = {}
    for name, pid in PLANETS.items():
        prow = []
        for a, b in chunks(t0 - dt.timedelta(days=1), t1 + dt.timedelta(days=1), 1100):
            prow += hz_states(pid, a, b, "1 d")
        pj = np.array([r[0] for r in prow])
        pp = np.array([r[1] for r in prow])
        planets_daily[name] = (pj, pp, {round(r[0] * 86400): r for r in prow})
        ppi = np.stack([np.interp(jd, pj, pp[:, k]) for k in range(3)], axis=1)
        near = np.linalg.norm(pos - ppi, axis=1) < near_au
        k = 0
        while k < len(near):
            if near[k]:
                s = k
                while k + 1 < len(near) and near[k + 1]:
                    k += 1
                windows.append({"body": name, "jd0": jd[max(s - 1, 0)], "jd1": jd[min(k + 1, len(jd) - 1)]})
            k += 1

    fine = {}
    planet_fine = {}
    for w in windows:
        a, b = dt_of_jd(w["jd0"]), dt_of_jd(w["jd1"])
        print(f"  {fine_h} h near {w['body']}: {a:%Y-%m-%d %H:%M} .. {b:%Y-%m-%d %H:%M}", file=sys.stderr)
        for r in hz_states(target, a, b, f"{fine_h} h"):
            fine[round(r[0] * 24 * 3600)] = r
        prow = hz_states(PLANETS[w["body"]], a, b, f"{fine_h} h")
        w["planet"] = {round(r[0] * 24 * 3600): r for r in prow}
    for r in rows:
        fine.setdefault(round(r[0] * 24 * 3600), r)
    allrows = [fine[k] for k in sorted(fine)]
    # Frozen states: Horizons can also repeat one state for days at a bad
    # kernel (Parker's od270 kernel, Dec 8 2026 revision, 2026-Nov-16 on).
    # A craft moving less than 1% of its own speed x step is not real data.
    keep = [allrows[0]]
    for r in allrows[1:]:
        prev = keep[-1]
        moved = math.dist(r[1], prev[1])
        expect = math.hypot(*r[2]) * (r[0] - prev[0])
        if moved < 0.01 * expect:
            FROZEN_ROWS.append(r[0])
            continue
        keep.append(r)
    allrows = keep
    jd = np.array([r[0] for r in allrows])
    pos = np.array([r[1] for r in allrows])
    vel = np.array([r[2] for r in allrows])
    # Distance to the nearer of Venus/Earth at every sample (daily planet
    # states interpolated: good to ~10,000 km, plenty for screening).
    near_dist = np.full(len(jd), np.inf)
    for pj, pp, _ in planets_daily.values():
        ppi = np.stack([np.interp(jd, pj, pp[:, k]) for k in range(3)], axis=1)
        near_dist = np.minimum(near_dist, np.linalg.norm(pos - ppi, axis=1))
    return jd, pos, vel, header, windows, planets_daily, near_dist


# ------------------------------------------------------------------ engine
ENGINE_JS = """async ({ flightUrl, key, ts, fdIdx, gaBodies }) => {
  const core = await import('/engine/index.js');
  core.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());   // the planets as drawn, and as coasts fly them (engine 0.26.0)
  const raw = await (await fetch(flightUrl)).json();
  core.registerFlight(key, raw);
  const legs = raw.legs;
  const hasGA = legs.some((l) => l.type === 'gravity_assist');
  const segs = hasGA ? core.getGAChain(key) : [];
  const bounds = core.getLegBoundaries(key);
  const lam = bounds.filter((b) => b.type === 'lambert');
  // The elements computeMultiLegPosition itself uses for a lambert leg.
  const elOf = {};
  const legInfo = [];
  const nm = (b) => (b && typeof b === 'object') ? 'waypoint' : b;
  for (const b of lam) {
    const seg = segs.find((s) => s.legIndex === b.index);
    const el = seg ? seg.elements : core.getSolvedLeg(key, b.index).elements;
    elOf[b.index] = el;
    const st = (t) => ({ pos: core.computeFlightPosition({ elements: el }, t), vel: core.computeFlightVelocity(el, t) });
    legInfo.push({ index: b.index, dDays: b.dDays, aDays: b.aDays, patched: seg ? !!seg.isPatched : false,
                   from: nm(legs[b.index].fromBody), to: nm(legs[b.index].toBody),
                   departDate: legs[b.index].departDate, arrivalDate: legs[b.index].arrivalDate,
                   a: el.a, e: el.e, start: st(b.dDays), end: st(b.aDays) });
  }
  const other = bounds.filter((b) => b.type !== 'lambert' && b.type !== 'gravity_assist' && b.type !== 'deepspace_maneuver');
  // Same lookup order as computeMultiLegPosition: first lambert window holding t.
  const legAt = (t) => { for (const b of lam) if (t >= b.dDays && t <= b.aDays) return b.index; return -1; };
  const pos = [], vel = [], leg = [], agree = [];
  for (const t of ts) {
    const p = core.computeMultiLegPosition(key, t);
    const i = legAt(t);
    pos.push(p);
    leg.push(i);
    if (i >= 0 && legs[i].model === 'nbody') {
      // n-body coast leg (engine 0.18.0+): the app's own velocity; its two-body
      // Lambert elements say nothing about the coast (over a perihelion they
      // gave 7 km/s for 188).
      const v = core.getCraftVelocity(key, t);
      vel.push(v ? v.au : null);
      agree.push(0);
    } else if (i >= 0) {
      vel.push(core.computeFlightVelocity(elOf[i], t));
      const q = core.computeFlightPosition({ elements: elOf[i] }, t);
      agree.push(p ? Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) : null);
    } else { vel.push(null); agree.push(null); }
  }
  // Central difference of the rendered position over +-60 s at a subset.
  const h = 60 / 86400, fd = [];
  for (const k of fdIdx) {
    const t = ts[k];
    const a = core.computeMultiLegPosition(key, t - h), b = core.computeMultiLegPosition(key, t + h);
    if (a && b && leg[k] >= 0 && legAt(t - h) === leg[k] && legAt(t + h) === leg[k])
      fd.push([k, (b[0] - a[0]) / (2 * h), (b[1] - a[1]) / (2 * h), (b[2] - a[2]) / (2 * h)]);
  }
  const ga = core.getGAEvents(key).map((e) => ({ legIndex: e.legIndex, body: e.body, speedInKmS: e.speedInKmS,
    speedOutKmS: e.speedOutKmS ?? null, rPeriKm: e.rPeriKm ?? null, eHyp: e.eHyp ?? null }));
  // Our planet state at each flyby time, for v-infinity in/out.
  const gaState = {};
  for (const [t, body] of gaBodies) {
    const s = core.computeStateVector(core.PLANET_ELEMENTS[body], t);
    gaState[t] = { pos: s.pos, vel: s.vel };
  }
  return { pos, vel, leg, agree, fd, legInfo, ga, gaState, otherTypes: other.map((b) => b.type) };
}"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SMALL_BODY_FIXES = None      # serve-relative path of a small_body_fixes.json the engine loads first (a flight that stays at an asteroid)
LOAD_SMALL_JS = "async (u) => { const E = await import('/engine/index.js'); E.setSmallBodyFixes(await (await fetch(u)).json()); }"


def run_engine(key, ts, ga_bodies, flight_url=None):
    """flight_url: serve-relative path of the flight JSON (default
    /data/flights/<key>.json); pull_horizons.py points it at a candidate."""
    from playwright.sync_api import sync_playwright

    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            # Any same-origin page will do: the engine is imported dynamically.
            page.goto(f"http://127.0.0.1:{port}/engine/README.md")
            if SMALL_BODY_FIXES:
                page.evaluate(LOAD_SMALL_JS, SMALL_BODY_FIXES)
            fd_idx = list(range(0, len(ts), max(1, len(ts) // 400)))
            res = page.evaluate(ENGINE_JS, {"flightUrl": flight_url or f"/data/flights/{key}.json", "key": key,
                                            "ts": list(map(float, ts)), "fdIdx": fd_idx, "gaBodies": ga_bodies})
            b.close()
        if errors:
            raise RuntimeError("engine page errors: " + "; ".join(errors))
        return res
    finally:
        srv.terminate()
        srv.wait(timeout=5)


# ------------------------------------------------------------------ two-body (numpy)
def kepler_states(r0, v0, dts):
    """Two-body states at r0, v0 propagated by dts (days, array), elliptic
    orbits only (every heliocentric arc in scope). Returns (pos, vel)."""
    r0 = np.asarray(r0, float)
    v0 = np.asarray(v0, float)
    dts = np.atleast_1d(np.asarray(dts, float))
    rn = np.linalg.norm(r0)
    v2 = v0 @ v0
    a = 1.0 / (2.0 / rn - v2 / MU)
    if a <= 0:
        raise ValueError("hyperbolic arc")
    hvec = np.cross(r0, v0)
    evec = ((v2 - MU / rn) * r0 - (r0 @ v0) * v0) / MU
    e = np.linalg.norm(evec)
    W = hvec / np.linalg.norm(hvec)
    if e < 1e-10:
        P = r0 / rn
    else:
        P = evec / e
    Q = np.cross(W, P)
    n = math.sqrt(MU / a ** 3)
    cosE0 = (1 - rn / a) / max(e, 1e-12)
    sinE0 = (r0 @ v0) / (max(e, 1e-12) * math.sqrt(MU * a))
    E0 = math.atan2(sinE0, cosE0)
    M = E0 - e * math.sin(E0) + n * dts
    E = M + e * np.sign(np.sin(M)) * 0.85  # Danby's start: converges for any e < 1
    for _ in range(60):
        f = E - e * np.sin(E) - M
        dE = f / (1 - e * np.cos(E))
        E -= dE
        if np.max(np.abs(dE)) < 1e-14:
            break
    cE, sE = np.cos(E), np.sin(E)
    b = a * math.sqrt(1 - e * e)
    x, y = a * (cE - e), b * sE
    r = a * (1 - e * cE)
    xd, yd = -math.sqrt(MU * a) / r * sE, math.sqrt(MU * a) / r * math.sqrt(1 - e * e) * cE
    pos = np.outer(x, P) + np.outer(y, Q)
    vel = np.outer(xd, P) + np.outer(yd, Q)
    return pos, vel


def _stumpff(z):
    if z > 1e-6:
        s = math.sqrt(z)
        return (1 - math.cos(s)) / z, (s - math.sin(s)) / s ** 3
    if z < -1e-6:
        s = math.sqrt(-z)
        return (math.cosh(s) - 1) / -z, (math.sinh(s) - s) / s ** 3
    return 0.5 - z / 24 + z * z / 720, 1 / 6 - z / 120 + z * z / 5040


def lambert(r1, r2, tof):
    """Zero-revolution universal-variable Lambert, prograde branch chosen
    the way engine/multileg.js getSolvedLeg chooses it (sweep from the
    ecliptic z of r1 x r2). Same formulation as engine/lambert.js; the
    bracket search differs (tof(z) is monotonic, so step out from z=0)."""
    r1n, r2n = np.linalg.norm(r1), np.linalg.norm(r2)
    cosd = float(r1 @ r2) / (r1n * r2n)
    short = (r1[0] * r2[1] - r1[1] * r2[0]) >= 0
    A = (1 if short else -1) * math.sqrt(r1n * r2n * (1 + cosd))
    sq = math.sqrt(MU)

    def tof_of(z):
        C, S = _stumpff(z)
        y = r1n + r2n + A * (z * S - 1) / math.sqrt(C)
        if y < 0:
            return None, y
        chi = math.sqrt(y / C)
        return (chi ** 3 * S + A * math.sqrt(y)) / sq, y

    zpole = 4 * math.pi ** 2
    t0, _ = tof_of(0.0)
    if t0 is not None and t0 < tof:
        lo, k = 0.0, 1
        hi = zpole * (1 - 0.5 ** k)
        while True:
            th, _ = tof_of(hi)
            if th is not None and th > tof:
                break
            lo = hi
            k += 1
            hi = zpole * (1 - 0.5 ** k)
            if k > 60:
                raise ValueError("lambert: no bracket (tof beyond 0-rev)")
    else:
        hi, lo = 0.0, -1.0
        while True:
            tl, _ = tof_of(lo)
            if tl is None:
                # y<0: walk back up to the valid edge, then it brackets.
                bad, good = lo, hi
                for _ in range(80):
                    mid = (bad + good) / 2
                    tm, _ = tof_of(mid)
                    if tm is None:
                        bad = mid
                    else:
                        good = mid
                lo = good
                break
            if tl < tof:
                break
            hi = lo
            lo *= 2
            if lo < -1e6:
                raise ValueError("lambert: no bracket")
    for _ in range(200):
        mid = (lo + hi) / 2
        tm, _ = tof_of(mid)
        if tm is None or tm < tof:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-14 * max(1.0, abs(mid)):
            break
    z = (lo + hi) / 2
    C, S = _stumpff(z)
    y = r1n + r2n + A * (z * S - 1) / math.sqrt(C)
    f = 1 - y / r1n
    g = A * math.sqrt(y / MU)
    return (r2 - f * r1) / g


# ------------------------------------------------------------------ analysis helpers
def rtn_errors(tp, tv, mp, mv):
    """Model-minus-truth position split on the TRUE state's frame: along =
    along the velocity, cross = orbit normal, radial = the in-plane
    direction perpendicular to the velocity (equal to r-hat on a circle).
    Returns km arrays (total, radial, along, cross), timing in s (along /
    speed; positive = model ahead), speed error m/s, |dv| m/s, speed km/s."""
    d = (mp - tp) * AU_KM
    vhat = tv / np.linalg.norm(tv, axis=1)[:, None]
    h = np.cross(tp, tv)
    hhat = h / np.linalg.norm(h, axis=1)[:, None]
    rhat = np.cross(vhat, hhat)
    along = np.einsum("ij,ij->i", d, vhat)
    cross = np.einsum("ij,ij->i", d, hhat)
    radial = np.einsum("ij,ij->i", d, rhat)
    speed = np.linalg.norm(tv, axis=1) * AU_KM / SEC_PER_DAY
    mspeed = np.linalg.norm(mv, axis=1) * AU_KM / SEC_PER_DAY
    dv = np.linalg.norm(mv - tv, axis=1) * AU_KM / SEC_PER_DAY * 1000
    return np.linalg.norm(d, axis=1), radial, along, cross, along / speed, (mspeed - speed) * 1000, dv, speed


def fmt_day(jd):
    return dt_of_jd(jd).strftime("%Y-%m-%d %H:%M")


def cum_trapz(t_days, speed_kms, max_gap_days=0.3):
    """Path length by integrating speed. Steps longer than max_gap_days
    (holes in Horizons' coverage) add nothing to either side, so the
    drift compares like with like."""
    dtd = np.diff(t_days)
    seg = 0.5 * (speed_kms[1:] + speed_kms[:-1]) * np.where(dtd > max_gap_days, 0.0, dtd) * SEC_PER_DAY
    return np.concatenate([[0.0], np.cumsum(seg)])


def detect_burns(jd, pos, vel, quiet_mask, min_ms, seams_jd, near_dist):
    """Non-gravitational speed changes in Horizons' own track: propagate each
    truth state two-body to the next sample and difference the state.
    What's left is everything that isn't the Sun's point-mass gravity:
    planets (screened out by quiet_mask: close passes), relativity, the
    Sun's barycentric wobble and sunlight pressure (mm/s per step, but
    building to ~2 m/s over a close perihelion), joins between Horizons'
    trajectory kernels, and manoeuvres. Consecutive steps over the
    threshold are merged into one event, then classified:
      seam        within 6 h of a kernel boundary (a Horizons-internal join)
      continuous  longer than a day (sunlight pressure / relativity near
                  perihelion), not a burn
      impulsive   one short event: a candidate manoeuvre (TCM)."""
    n = len(jd) - 1
    res = np.zeros(n)
    vec = np.zeros((n, 3))
    dpos = np.zeros(n)
    for i in range(n):
        p1, v1 = kepler_states(pos[i], vel[i], [jd[i + 1] - jd[i]])
        vec[i] = (vel[i + 1] - v1[0]) * AU_KM / SEC_PER_DAY * 1000  # m/s
        res[i] = np.linalg.norm(vec[i])
        dpos[i] = np.linalg.norm(pos[i + 1] - p1[0]) * AU_KM
    quiet = quiet_mask[:-1] & quiet_mask[1:] & (np.diff(jd) < 0.26)
    floor = float(np.median(res[quiet])) if quiet.any() else 0.0
    thr = max(min_ms, 20 * floor)
    events = []
    i = 0
    while i < n:
        if quiet[i] and res[i] > thr:
            j = i
            tot = vec[i].copy()
            while j + 1 < n and quiet[j + 1] and res[j + 1] > thr:
                j += 1
                tot += vec[j]
            vhat = vel[i] / np.linalg.norm(vel[i])
            ev = {"jd0": float(jd[i]), "jd1": float(jd[j + 1]), "dv_ms": float(np.linalg.norm(tot)),
                  "along_ms": float(tot @ vhat), "maxJumpKm": float(dpos[i:j + 1].max()),
                  "rAU": float(np.linalg.norm(pos[i:j + 2], axis=1).min())}
            if any(jd[i] - 0.26 <= sj <= jd[j + 1] + 0.26 for sj in seams_jd):
                ev["kind"] = "seam"
            elif near_dist[i:j + 2].min() < 0.1:
                # Venus pulls ~0.1 m/s per 6 h at 0.05 AU; still a planet.
                ev["kind"] = "near planet"
            elif jd[j + 1] - jd[i] > 1.0:
                ev["kind"] = "continuous"
            else:
                ev["kind"] = "impulsive"
            events.append(ev)
            i = j + 1
        else:
            i += 1
    return events, floor, thr


# ------------------------------------------------------------------ dry-run refinement
def make_cost_model(jd, pos, vel, excluded):
    """Error of a fixedPos Lambert arc between truth samples i and j at every
    sample in between, against the three §7.1 quantities."""
    t = jd - J2000_JD
    rnorm = np.linalg.norm(pos, axis=1) * AU_KM
    speed = np.linalg.norm(vel, axis=1) * AU_KM / SEC_PER_DAY

    def seg_errors(i, j):
        if j - i < 2:
            return None
        v1 = lambert(pos[i], pos[j], t[j] - t[i])
        mp, mv = kepler_states(pos[i], v1, t[i + 1:j] - t[i])
        tot, _, along, _, timing, _, dv, _ = rtn_errors(pos[i + 1:j], vel[i + 1:j], mp, mv)
        return tot, timing, dv

    return t, rnorm, speed, seg_errors


def greedy_cost(anchor_idx, seg_errors, rnorm, speed, excluded, predicted, bound,
                rel_pos=REL_POS, timing_s=TIMING_S, rel_speed=REL_SPEED, max_iter=20000):
    """Greedy refinement under one bound ('pos' | 'timing' | 'speed' |
    'all'): split the segment with the worst ratio (error / allowed) at its
    worst sample until every ratio is <= 1. Segments whose interior is
    all in an excluded (SOI) span are skipped -- H2 handles those with a
    planet-centred leg. Returns the sorted waypoint index list and the
    number of segments that couldn't meet the bound with the samples there."""
    floor_km = np.full(len(rnorm), FLOOR_KM)

    def ratio(i, j):
        try:
            e = seg_errors(i, j)
        except (ValueError, ZeroDivisionError, FloatingPointError):
            # Degenerate arc (hyperbolic, or no zero-rev bracket): split it.
            return (math.inf, (i + j) // 2) if j - i >= 2 else (0.0, None)
        if e is None:
            return 0.0, None
        tot, timing, dv = e
        sl = slice(i + 1, j)
        r = np.zeros(j - i - 1)
        if bound in ("pos", "all"):
            r = np.maximum(r, tot / np.maximum(rel_pos * rnorm[sl], floor_km[sl]))
        if bound in ("timing", "all"):
            r = np.maximum(r, np.abs(timing) / np.maximum(timing_s, floor_km[sl] / speed[sl]))
        if bound in ("speed", "all"):
            r = np.maximum(r, dv / 1000 / np.maximum(rel_speed * speed[sl], FLOOR_KMS))
        r[excluded[sl]] = 0.0
        k = int(np.argmax(r))
        return float(r[k]), i + 1 + k

    pts = sorted(set(anchor_idx))
    heap = []
    for a, b in zip(pts, pts[1:]):
        rr, k = ratio(a, b)
        if rr > 1:
            heapq.heappush(heap, (-rr, a, b, k))
    stuck = 0
    it = 0
    while heap and it < max_iter:
        it += 1
        rr, a, b, k = heapq.heappop(heap)
        if k is None or k <= a or k >= b:
            stuck += 1
            continue
        bisect.insort(pts, k)
        for x, y in ((a, k), (k, b)):
            r2, k2 = ratio(x, y)
            if r2 > 1:
                heapq.heappush(heap, (-r2, x, y, k2))
    return pts, stuck + len(heap)


def sweep_seeds(pos, lo, hi, max_deg):
    """Indices splitting [lo, hi] so no piece sweeps more than max_deg around
    the Sun (the zero-revolution Lambert solver needs < 360, and is well
    conditioned well below 180)."""
    out = []
    acc = 0.0
    for k in range(lo + 1, hi):
        u, w = pos[k - 1], pos[k]
        acc += math.degrees(math.acos(max(-1.0, min(1.0, float(u @ w) / (np.linalg.norm(u) * np.linalg.norm(w))))))
        if acc >= max_deg:
            out.append(k)
            acc = 0.0
    return out


# ------------------------------------------------------------------ report
def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def km(x):
    return f"{x:,.0f}"


NOTES_RE = re.compile(r"<!-- notes -->.*?<!-- /notes -->", re.S)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight", help="flight key (data/flights/<key>.json), e.g. psp")
    ap.add_argument("--report", action="store_true", help="print the report (the only mode in H1; default)")
    ap.add_argument("--write", action="store_true", help="H2: not implemented")
    ap.add_argument("--json", default=None, help="write all numbers here")
    ap.add_argument("--md", default=None, help="markdown report path (default docs/fit-reports/<flight>.md)")
    ap.add_argument("--no-md", action="store_true", help="don't write the markdown report")
    ap.add_argument("--step-hours", type=int, default=6)
    ap.add_argument("--fine-hours", type=int, default=1)
    ap.add_argument("--near-au", type=float, default=0.05, help="hourly sampling inside this distance of Venus/Earth")
    ap.add_argument("--burn-min-ms", type=float, default=0.02, help="smallest Horizons residual step reported as a manoeuvre (m/s)")
    ap.add_argument("--skip-cost", action="store_true", help="skip the dry-run waypoint cost")
    ap.add_argument("--refresh", action="store_true", help="refetch from Horizons, ignoring the cache")
    args = ap.parse_args()
    REFRESH[0] = args.refresh
    if args.write:
        sys.exit("--write is work package H2; H1 only reports.")

    with open(os.path.join(HERE, "horizons_ids.json")) as f:
        ids = json.load(f)
    if not (ids.get(args.flight) or {}).get("id"):
        sys.exit(f"no Horizons id for {args.flight!r} in tools/horizons_ids.json")
    target = ids[args.flight]["id"]
    with open(os.path.join(ROOT, "data", "flights", args.flight + ".json")) as f:
        raw = json.load(f)
    legs = raw.get("legs") or []
    lam = [l for l in legs if l.get("type") == "lambert"]
    if not lam:
        sys.exit(f"{args.flight}: no lambert legs; nothing to fit")
    if any(l.get("type") in ("planetocentric", "geocentric_orbit", "loiter") for l in legs):
        print("note: planet-centred / loiter legs are skipped (heliocentric lambert legs only)", file=sys.stderr)

    def pdate(s):
        s = s.rstrip("Z")
        return dt.datetime.fromisoformat(s if "T" in s else s + "T00:00:00")

    t_first, t_last = pdate(lam[0]["departDate"]), pdate(lam[-1]["arrivalDate"])
    step = dt.timedelta(hours=args.step_hours)
    start = dt.datetime(t_first.year, t_first.month, t_first.day)
    while start < t_first:
        start += step

    try:
        jd, pos, vel, header, windows, planets_daily, near_dist = fetch_truth(target, start, t_last, args.step_hours, args.fine_hours, args.near_au)
    except HorizonsUnavailable as e:
        sys.exit(f"stopping: {e}\n(cached responses are kept in {CACHE}; rerun later)")
    t = jd - J2000_JD
    holes = []
    for kind, zs in (("all-zero vectors", ZERO_ROWS), ("frozen (repeated) state", FROZEN_ROWS)):
        run = []
        for z in sorted(set(zs)):
            if run and z - run[-1][1] <= args.step_hours / 24 + 1e-6:
                run[-1][1] = z
                run[-1][2] += 1
            else:
                run.append([z, z, 1])
        holes += [{"kind": kind, "from": fmt_day(a), "to": fmt_day(b), "rows": n} for a, b, n in run]
    fit_jd = jd_of(dt.datetime.fromisoformat(header["fitThrough"])) + 1 if header.get("fitThrough") else None
    predicted = (jd > fit_jd) if fit_jd else np.zeros(len(jd), bool)

    # Close-pass geometry: CA, SOI span, true v-infinity in/out (at the
    # window edges, ~0.05 AU out, where the planet's pull is negligible).
    in_soi = np.zeros(len(jd), bool)
    flybys = []
    for w in windows:
        pl = w["planet"]
        ks = [i for i in range(len(jd)) if w["jd0"] <= jd[i] <= w["jd1"] and round(jd[i] * 86400) in pl]
        if not ks:
            continue
        d = np.array([np.linalg.norm(pos[i] - np.array(pl[round(jd[i] * 86400)][1])) for i in ks])
        kmin = ks[int(np.argmin(d))]
        soi = SOI_AU[w["body"]]
        for i, dd in zip(ks, d):
            if dd < soi:
                in_soi[i] = True
        vin = (vel[ks[0]] - np.array(pl[round(jd[ks[0]] * 86400)][2])) * AU_KM / SEC_PER_DAY
        vout = (vel[ks[-1]] - np.array(pl[round(jd[ks[-1]] * 86400)][2])) * AU_KM / SEC_PER_DAY
        flybys.append({"body": w["body"], "caJd": float(jd[kmin]), "caKm": float(d.min() * AU_KM),
                       "vinfIn": float(np.linalg.norm(vin)), "vinfOut": float(np.linalg.norm(vout)),
                       "soiIdx": [i for i in ks if in_soi[i]], "caIdx": kmin, "atStart": bool(kmin == 0)})

    # ---- engine
    ga_bodies = []
    for k, l in enumerate(legs):
        if l.get("type") == "gravity_assist" and k > 0 and legs[k - 1].get("type") == "lambert":
            gt = (pdate(legs[k - 1]["arrivalDate"]) - dt.datetime(2000, 1, 1, 12)).total_seconds() / SEC_PER_DAY
            ga_bodies.append([gt, l.get("body", "Venus")])
    print(f"engine: {len(t)} samples", file=sys.stderr)
    eng = run_engine(args.flight, t, ga_bodies)
    leg_of = np.array(eng["leg"])
    ok = np.array([p is not None and v is not None for p, v in zip(eng["pos"], eng["vel"])])
    mp = np.array([p if (p is not None and o) else [np.nan] * 3 for p, o in zip(eng["pos"], ok)])
    mv = np.array([v if (v is not None and o) else [np.nan] * 3 for v, o in zip(eng["vel"], ok)])
    agree = max((a for a in eng["agree"] if a is not None), default=0.0) * AU_KM
    fd_err = []
    for k, *v in eng["fd"]:
        fd_err.append(np.linalg.norm(np.array(v) - mv[k]) / np.linalg.norm(mv[k]))
    fd_max = max(fd_err) if fd_err else float("nan")

    tot, radial, along, cross, timing, dspeed, dvec, speed = rtn_errors(pos[ok], vel[ok], mp[ok], mv[ok])
    idx = np.nonzero(ok)[0]
    r_km = np.linalg.norm(pos, axis=1) * AU_KM
    rel = tot / r_km[ok]

    # ---- per leg
    legrows = []
    info_by = {li["index"]: li for li in eng["legInfo"]}
    for li in eng["legInfo"]:
        m = leg_of[ok] == li["index"]
        if not m.any():
            legrows.append({"leg": li["index"], "n": 0, **{k: li[k] for k in ("departDate", "arrivalDate", "from", "to", "patched")}})
            continue
        sel = np.nonzero(m)[0]
        w = sel[np.argmax(tot[m])]
        legrows.append({
            "leg": li["index"], "n": int(m.sum()), "departDate": li["departDate"], "arrivalDate": li["arrivalDate"],
            "from": li["from"], "to": li["to"], "patched": li["patched"],
            "maxKm": float(tot[m].max()), "medKm": float(np.median(tot[m])), "worstAt": fmt_day(jd[idx[w]]),
            "maxRel": float(rel[m].max()),
            "radialKm": float(radial[m][np.argmax(np.abs(radial[m]))]),
            "alongKm": float(along[m][np.argmax(np.abs(along[m]))]),
            "crossKm": float(cross[m][np.argmax(np.abs(cross[m]))]),
            "timingS": float(timing[m][np.argmax(np.abs(timing[m]))]),
            "speedMs": float(dspeed[m][np.argmax(np.abs(dspeed[m]))]),
            "dvMs": float(dvec[m].max()),
            "relSpeed": float((np.abs(dspeed[m]) / 1000 / speed[m]).max()),
            "predicted": bool(predicted[idx[sel]].any()),
            "rMinAU": float(r_km[idx[sel]].min() / AU_KM),
        })

    # ---- distance travelled (integrated speed, trapezoid on the truth grid)
    tt = t[ok]
    cum_true = cum_trapz(tt, speed)
    cum_model = cum_trapz(tt, np.linalg.norm(mv[ok], axis=1) * AU_KM / SEC_PER_DAY)
    drift = cum_model - cum_true
    yearly = []
    for y in range(dt_of_jd(jd[0]).year, dt_of_jd(jd[-1]).year + 1):
        k = np.searchsorted(jd[ok], jd_of(dt.datetime(y + 1, 1, 1)), side="left") - 1
        k = min(max(k, 0), len(tt) - 1)
        yearly.append({"to": fmt_day(jd[ok][k])[:10], "trueKm": float(cum_true[k]), "modelKm": float(cum_model[k]),
                       "driftKm": float(drift[k]), "driftRel": float(drift[k] / cum_true[k]) if cum_true[k] else 0.0})

    # ---- waypoints: velocity / position jump between consecutive lambert legs
    li_list = eng["legInfo"]
    waypoints = []
    for a, b in zip(li_list, li_list[1:]):
        if abs(a["aDays"] - b["dDays"]) > 1e-9:
            continue
        between = legs[a["index"] + 1:b["index"]]
        kind = "flyby" if any(l.get("type") == "gravity_assist" for l in between) else "waypoint"
        # A patched (post-flyby) leg doesn't end on its waypoint: the jump
        # there is the flyby model's miss, not a property of the waypoint.
        dr_km = float(np.linalg.norm((np.array(b["start"]["pos"]) - np.array(a["end"]["pos"])) * AU_KM))
        if kind == "waypoint" and dr_km > 1.0:
            kind = "post-flyby"
        # A leg with a planet endpoint is pinned to our analytic planet at a
        # midnight date, not to the craft: its jump says more about that pin
        # than about the waypoint.
        elif kind == "waypoint" and any(x != "waypoint" for x in (a["from"], b["to"])):
            kind = "planet-anchored"
        dv = (np.array(b["start"]["vel"]) - np.array(a["end"]["vel"])) * AU_KM / SEC_PER_DAY
        dr = (np.array(b["start"]["pos"]) - np.array(a["end"]["pos"])) * AU_KM
        vhat = np.array(a["end"]["vel"]) / np.linalg.norm(a["end"]["vel"])
        jdw = a["aDays"] + J2000_JD
        waypoints.append({"jd": jdw, "date": fmt_day(jdw), "kind": kind, "legIn": a["index"], "legOut": b["index"],
                          "dvMs": float(np.linalg.norm(dv) * 1000), "dvAlongMs": float(dv @ vhat * 1000),
                          "seamKm": float(np.linalg.norm(dr)), "rAU": float(np.linalg.norm(a["end"]["pos"])),
                          "speedKms": float(np.linalg.norm(a["end"]["vel"]) * AU_KM / SEC_PER_DAY)})

    # The stored waypoints themselves against today's Horizons: a waypoint
    # fetched from an older Horizons revision has moved if the trajectory
    # was refit or re-planned since (every error downstream inherits it).
    wp_drift = []
    for li in li_list:
        fp = legs[li["index"]].get("fromBody")
        if not (isinstance(fp, dict) and fp.get("fixedPos")):
            continue
        k = int(np.argmin(np.abs(t - li["dDays"])))
        if abs(t[k] - li["dDays"]) > 30 / SEC_PER_DAY:
            continue
        d = (np.array(fp["fixedPos"]) - pos[k]) * AU_KM
        sp = np.linalg.norm(vel[k])
        wp_drift.append({"date": fmt_day(jd[k]), "leg": li["index"], "km": float(np.linalg.norm(d)),
                         "timingS": float(d @ (vel[k] / sp)) / (sp * AU_KM / SEC_PER_DAY),
                         "predicted": bool(predicted[k])})

    # Our flybys: v-infinity in/out against our own Venus (the engine's
    # analytic planet), the pure-gravity-assist self-check of §7.2.
    model_flybys = []
    for wp in [w for w in waypoints if w["kind"] == "flyby"]:
        tg = wp["jd"] - J2000_JD
        st = next((v for k, v in eng["gaState"].items() if abs(float(k) - tg) < 1e-6), None)
        if not st:
            continue
        a, b = info_by[wp["legIn"]], info_by[wp["legOut"]]
        vin = (np.array(a["end"]["vel"]) - st["vel"]) * AU_KM / SEC_PER_DAY
        vout = (np.array(b["start"]["vel"]) - st["vel"]) * AU_KM / SEC_PER_DAY
        miss_in = np.linalg.norm(np.array(a["end"]["pos"]) - st["pos"]) * AU_KM
        body = next((g[1] for g in ga_bodies if abs(g[0] - tg) < 1e-6), "Venus")
        hzp = planets_daily.get(body, (None, None, {}))[2].get(round(wp["jd"] * 86400))
        planet_err = float(np.linalg.norm(np.array(st["pos"]) - hzp[1]) * AU_KM) if hzp else None
        model_flybys.append({"date": wp["date"], "vinfIn": float(np.linalg.norm(vin)), "vinfOut": float(np.linalg.norm(vout)),
                             "legOutPatched": b["patched"], "arrivalMissKm": float(miss_in), "planetErrKm": planet_err})

    # ---- manoeuvres in Horizons' own track
    seams = []
    for k in header.get("kernels", [])[1:]:
        seams.append(jd_of(_hz_time(k["start"])))
    quiet = ~np.array([any(w["jd0"] <= x <= w["jd1"] for w in windows) for x in jd])
    burns, burn_floor, burn_thr = detect_burns(jd, pos, vel, quiet, args.burn_min_ms, seams, near_dist)
    for wp in waypoints:
        near = [bn for bn in burns if bn["kind"] == "impulsive" and bn["jd0"] - 3 <= wp["jd"] <= bn["jd1"] + 3]
        wp["burnNear"] = [fmt_day(bn["jd0"])[:10] + f" ({bn['dv_ms']:.2f} m/s)" for bn in near]

    # ---- perihelia (local minima of r on the truth grid) and the error there
    rr = np.linalg.norm(pos, axis=1)
    peri = []
    for i in range(1, len(rr) - 1):
        if rr[i] < rr[i - 1] and rr[i] <= rr[i + 1] and rr[i] < 0.5:
            win = ok & (np.abs(jd - jd[i]) <= 2.0)
            wk = np.nonzero(win[ok])[0]
            if len(wk) == 0:
                continue
            j = wk[np.argmax(tot[wk])]
            peri.append({"date": fmt_day(jd[i]), "rAU": float(rr[i]), "rRsun": float(rr[i] * AU_KM / 695700.0),
                         "speedKms": float(np.linalg.norm(vel[i]) * AU_KM / SEC_PER_DAY),
                         "maxKm": float(tot[j]), "timingS": float(timing[j]), "leg": int(leg_of[ok][j]),
                         "predicted": bool(predicted[i])})

    # ---- UTC basis: what the 69 s label offset adds (truth shifted by v*dt)
    shift = TDB_MINUS_UTC_S / SEC_PER_DAY
    utc_true = pos[ok] + vel[ok] * shift
    tot_u, _, along_u, _, timing_u, _, _, _ = rtn_errors(utc_true, vel[ok], mp[ok], mv[ok])

    # ---- dry-run cost
    cost = None
    if not args.skip_cost:
        print("dry-run refinement ...", file=sys.stderr)
        excluded = in_soi.copy()
        _, rnorm, spd, seg_errors = make_cost_model(jd, pos, vel, excluded)
        anchors = {0, len(jd) - 1}
        for fb in flybys:
            if fb["soiIdx"]:
                anchors |= {fb["soiIdx"][0] - 1 if fb["soiIdx"][0] > 0 else 0, min(fb["soiIdx"][-1] + 1, len(jd) - 1)}
        anchors = sorted(anchors)
        seeds = set(anchors)
        for a, b in zip(anchors, anchors[1:]):
            seeds |= set(sweep_seeds(pos, a, b, 150.0))
        # The current waypoints, snapped to the nearest truth sample.
        cur = set(anchors)
        for li in li_list:
            for tday in (li["dDays"], li["aDays"]):
                cur.add(int(np.argmin(np.abs(t - tday))))
        recon_end = int(np.searchsorted(jd, fit_jd)) if fit_jd else len(jd)
        cost = {"anchors": len(anchors), "sweepSeeds": len(seeds), "currentLegs": len(li_list),
                "currentWaypoints": len(li_list) - 1, "fitIdx": recon_end, "runs": []}

        near_pass = near_dist < args.near_au

        def count(pts):
            p = np.array(pts)
            inner = p[(p > 0) & (p < len(jd) - 1)]
            return (int(len(inner)), int((inner < recon_end).sum()), int((inner >= recon_end).sum()),
                    int(near_pass[inner].sum()), int((rr[inner] < 0.25).sum()))

        variants = [("pos", {}), ("timing", {}), ("speed", {}), ("all", {}),
                    ("pos", {"rel_pos": 1e-4}), ("pos", {"rel_pos": 1e-6}),
                    ("timing", {"timing_s": 600.0}), ("timing", {"timing_s": 10.0}),
                    ("speed", {"rel_speed": 1e-3}), ("speed", {"rel_speed": 1e-5})]
        # Variant: the whole 0.05 AU zone around each flyby left to a
        # planet-centred leg (anchored at its edges), not just the SOI.
        zone = np.zeros(len(jd), bool)
        anchors_z = {0, len(jd) - 1}
        k = 0
        while k < len(jd):
            if near_pass[k]:
                j = k
                while j + 1 < len(jd) and near_pass[j + 1]:
                    j += 1
                if in_soi[k:j + 1].any():
                    zone[k:j + 1] = True
                    anchors_z |= {max(k - 1, 0), min(j + 1, len(jd) - 1)}
                k = j + 1
            else:
                k += 1
        anchors_z = sorted(anchors_z)
        seeds_z = set(anchors_z)
        for a, b in zip(anchors_z, anchors_z[1:]):
            seeds_z |= set(sweep_seeds(pos, a, b, 150.0))
        variants += [("pos", "zone"), ("timing", "zone"), ("speed", "zone"), ("all", "zone")]
        for bound, kw in variants:
            starts = ((seeds, "scratch"), (cur, "current+"))
            exc = excluded
            if kw == "zone":
                starts, exc, kw = ((seeds_z, "scratch, flyby zone excluded"),), excluded | zone, {}
            for start_set, label in starts:
                if label == "current+" and kw:
                    continue
                t0c = time.time()
                pts, stuck = greedy_cost(sorted(start_set), seg_errors, rnorm, spd, exc, predicted, bound, **kw)
                n, nr, npred, nnear, nperi = count(pts)
                cost["runs"].append({"bound": bound, "params": kw, "start": label, "waypoints": n,
                                     "reconstructed": nr, "predicted": npred, "nearPlanet": nnear,
                                     "nearPerihelion": nperi, "unmet": stuck,
                                     "seconds": round(time.time() - t0c, 1)})
                print(f"  {bound:6s} {kw} {label}: {n} waypoints ({nr} tracked, {npred} predicted), unmet {stuck}",
                      file=sys.stderr)
        # Best a heliocentric arc can do inside the SOI at this sampling.
        soi_best = []
        for fb in flybys:
            s = fb["soiIdx"]
            if len(s) < 3:
                continue
            worst = 0.0
            for a, b in zip(s, s[1:]):
                try:
                    e = seg_errors(a - 1, b + 1) if b + 1 < len(jd) else None
                except ValueError:
                    e = None
                if e is not None:
                    worst = max(worst, float(e[0].max()))
            soi_best.append({"date": fmt_day(fb["caJd"]), "hourlyArcMaxKm": worst})
        cost["soiHourlyArcs"] = soi_best

    # ------------------------------------------------------------------ text
    worst_i = int(np.argmax(tot))
    med = float(np.median(tot))
    tracked = ~predicted[ok]
    head = {
        "flight": args.flight, "name": raw.get("name"), "horizonsId": target, "generated": dt.date.today().isoformat(),
        "horizons": header, "samples": int(len(jd)), "modelSamples": int(ok.sum()),
        "span": [fmt_day(jd[0]), fmt_day(jd[-1])], "stepHours": args.step_hours, "fineHours": args.fine_hours,
        "closePasses": [{"body": w["body"], "from": fmt_day(w["jd0"]), "to": fmt_day(w["jd1"])} for w in windows],
        "velocityMethod": "analytic computeFlightVelocity on the leg's own elements; max relative difference "
                          f"from a +-60 s central difference of computeMultiLegPosition = {fd_max:.1e}",
        "positionCrossCheckKm": agree,
        "legs": len(legs), "lambertLegs": len(li_list), "horizonsHoles": holes,
    }
    overall = {
        "maxKm": float(tot.max()), "maxAt": fmt_day(jd[idx[worst_i]]), "maxLeg": int(leg_of[ok][worst_i]),
        "medianKm": med, "p90Km": float(np.percentile(tot, 90)),
        "trackedMaxKm": float(tot[tracked].max()) if tracked.any() else None,
        "trackedMedianKm": float(np.median(tot[tracked])) if tracked.any() else None,
        "maxRel": float(rel.max()), "medianRel": float(np.median(rel)),
        "fracOverRelPos": float((rel > REL_POS).mean()),
        "maxTimingS": float(np.abs(timing).max()), "medianTimingS": float(np.median(np.abs(timing))),
        "fracOverTiming": float((np.abs(timing) > TIMING_S).mean()),
        "maxSpeedMs": float(np.abs(dspeed).max()), "medianSpeedMs": float(np.median(np.abs(dspeed))),
        "maxRelSpeed": float((np.abs(dspeed) / 1000 / speed).max()),
        "fracOverRelSpeed": float((dvec / 1000 / speed > REL_SPEED).mean()),
        "maxDvMs": float(dvec.max()),
        "distanceTrueKm": float(cum_true[-1]), "distanceModelKm": float(cum_model[-1]),
        "distanceDriftKm": float(drift[-1]), "maxAbsDriftKm": float(np.abs(drift).max()),
        "utcBasis": {"maxKm": float(tot_u.max()), "medianKm": float(np.median(tot_u)),
                     "medianTimingS": float(np.median(timing_u)), "fracOverTiming": float((np.abs(timing_u) > TIMING_S).mean())},
    }
    if wp_drift:
        dk = np.array([w["km"] for w in wp_drift])
        overall["waypointDrift"] = {"n": len(dk), "medianKm": float(np.median(dk)), "maxKm": float(dk.max()),
                                    "over10km": int((dk > 10).sum())}
    wp_plain = [w for w in waypoints if w["kind"] == "waypoint"]
    overall["waypointDvSumMs"] = float(sum(w["dvMs"] for w in wp_plain))
    overall["waypointDvMedianMs"] = float(np.median([w["dvMs"] for w in wp_plain])) if wp_plain else 0.0
    overall["anchoredDvSumMs"] = float(sum(w["dvMs"] for w in waypoints if w["kind"] == "planet-anchored"))
    overall["postFlybyDvSumMs"] = float(sum(w["dvMs"] for w in waypoints if w["kind"] == "post-flyby"))
    overall["flybyDvSumMs"] = float(sum(w["dvMs"] for w in waypoints if w["kind"] == "flyby"))
    overall["horizonsBurnSumMs"] = float(sum(b["dv_ms"] for b in burns if b["kind"] == "impulsive"))
    overall["horizonsBurnCount"] = sum(1 for b in burns if b["kind"] == "impulsive")
    overall["burnResidualFloorMs"] = burn_floor
    overall["burnThresholdMs"] = burn_thr

    result = {"head": head, "overall": overall, "legs": legrows, "distance": yearly, "waypoints": waypoints,
              "flybysTrue": [{k: v for k, v in f.items() if k not in ("soiIdx", "caIdx")} | {"caDate": fmt_day(f["caJd"])} for f in flybys],
              "flybysModel": model_flybys, "gaEvents": eng["ga"], "horizonsBurns": [b | {"date": fmt_day(b["jd0"])} for b in burns],
              "perihelia": peri, "cost": cost, "waypointDrift": wp_drift}

    md = render_md(result)
    print(md)
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=1, default=float)
    if not args.no_md:
        path = args.md or os.path.join(ROOT, "docs", "fit-reports", args.flight + ".md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Hand-written analysis between <!-- notes --> markers survives a rerun.
        if os.path.exists(path):
            m = NOTES_RE.search(open(path).read())
            if m:
                md = NOTES_RE.sub(lambda _: m.group(0), md, count=1)
        with open(path, "w") as f:
            f.write(md)
        print(f"wrote {os.path.relpath(path, ROOT)}", file=sys.stderr)
    return 0


def render_md(R):
    h, o, c = R["head"], R["overall"], R["cost"]
    hz = h["horizons"]
    L = []
    L.append(f"# Horizons fit report: {h['name']} (`{h['flight']}`)\n")
    L.append(f"Generated {h['generated']} by `tools/fit_horizons_path.py {h['flight']} --report` "
             f"(docs/v2-port-plan.md §7, H1). Report only: no flight data was changed.\n")
    L.append("## Summary\n")
    L.append(f"- **Truth:** JPL Horizons target {h['horizonsId']}, revised {hz.get('revised')}; "
             f"{hz.get('fitLine') or 'no fit-to-tracking line found'} "
             f"{h['samples']:,} states, {h['span'][0]} to {h['span'][1]} TDB, {h['stepHours']}-hourly plus "
             f"{h['fineHours']}-hourly near Venus/Earth.")
    for hole in h.get("horizonsHoles", []):
        L.append(f"- **Horizons defect:** {hole['kind']} {hole['from']} to {hole['to']} TDB ({hole['rows']} rows); "
                 f"no truth there, so those dates are not scored.")
    L.append(f"- **Position:** max {km(o['maxKm'])} km ({o['maxAt']}, leg {o['maxLeg']}), median {km(o['medianKm'])} km, "
             f"90th percentile {km(o['p90Km'])} km. Relative to the Sun distance: max {o['maxRel']:.1e}, median "
             f"{o['medianRel']:.1e}; {100 * o['fracOverRelPos']:.0f}% of samples exceed the 1e-5·r bound.")
    if o.get("waypointDrift"):
        w = o["waypointDrift"]
        L.append(f"- **Stored waypoints vs today's Horizons:** {w['n']} fixedPos points, median {km(w['medianKm'])} km, "
                 f"max {km(w['maxKm'])} km; {w['over10km']} have moved more than 10 km since they were fetched "
                 f"(table below).")
    L.append(f"- **Timing** (along-track / speed): max {o['maxTimingS'] / 60:,.1f} min, median {o['medianTimingS']:.0f} s; "
             f"{100 * o['fracOverTiming']:.0f}% of samples over 60 s. On a true UTC basis (the catalog's dates) the "
             f"~69 s TDB label offset of every waypoint adds to this: median {o['utcBasis']['medianTimingS']:.0f} s, "
             f"{100 * o['utcBasis']['fracOverTiming']:.0f}% over 60 s.")
    L.append(f"- **Speed:** max error {o['maxSpeedMs']:,.0f} m/s (relative {o['maxRelSpeed']:.1e}), median "
             f"{o['medianSpeedMs']:.2f} m/s; {100 * o['fracOverRelSpeed']:.0f}% of samples over the 1e-4·v velocity bound.")
    L.append(f"- **Distance travelled:** Horizons {o['distanceTrueKm'] / 1e9:.4f} billion km, ours "
             f"{o['distanceModelKm'] / 1e9:.4f} billion km; drift at the end {km(o['distanceDriftKm'])} km "
             f"({o['distanceDriftKm'] / o['distanceTrueKm']:.1e}), largest {km(o['maxAbsDriftKm'])} km.")
    L.append(f"- **Implied speed changes:** {sum(1 for w in R['waypoints'] if w['kind'] == 'waypoint')} plain "
             f"waypoints sum to {o['waypointDvSumMs']:,.1f} m/s (median {o['waypointDvMedianMs']:.2f} m/s); the "
             f"{sum(1 for w in R['waypoints'] if w['kind'] == 'post-flyby')} ends of patched post-flyby legs to "
             f"{o['postFlybyDvSumMs']:,.0f} m/s; the {sum(1 for w in R['waypoints'] if w['kind'] == 'planet-anchored')} "
             f"waypoints next to a leg pinned to Venus to {o['anchoredDvSumMs']:,.0f} m/s; the {sum(1 for w in R['waypoints'] if w['kind'] == 'flyby')} "
             f"flybys to {o['flybyDvSumMs']:,.0f} m/s. Horizons' own track shows "
             f"{o['horizonsBurnCount']} impulsive non-gravitational steps (candidate manoeuvres) summing to "
             f"{o['horizonsBurnSumMs']:.2f} m/s.")
    if c:
        def find(b, start="scratch", **kw):
            return next((r for r in c["runs"] if r["bound"] == b and r["start"] == start and r["params"] == kw), None)
        parts = []
        for b, lab in (("pos", "1e-5·r"), ("timing", "60 s"), ("speed", "1e-4·v"), ("all", "all three")):
            r = find(b)
            if r:
                parts.append(f"{lab}: {r['waypoints']} ({r['reconstructed']} tracked + {r['predicted']} predicted)")
        L.append(f"- **Waypoint cost** (dry run from scratch, Venus SOI passes excluded; today {c['currentWaypoints']} "
                 f"waypoints in {c['currentLegs']} lambert legs): " + "; ".join(parts) + ".")
    L.append("")
    L.append("<!-- notes -->\n(analysis notes go here; kept across reruns)\n<!-- /notes -->\n")

    L.append("## Inputs\n")
    L.append(f"- Flight file `data/flights/{h['flight']}.json`: {h['legs']} legs, {h['lambertLegs']} lambert.")
    L.append(f"- Model: the engine (`engine/`) headless in Chromium; position from `computeMultiLegPosition`. "
             f"Velocity: {h['velocityMethod']}. Position from the leg elements vs the rendered call: "
             f"max {h['positionCrossCheckKm']:.1e} km.")
    L.append(f"- Time: engine t = JD(TDB) − 2451545.0, the convention the waypoints were built on "
             f"(see the tool's docstring); UTC-basis numbers shift the truth by 69.184 s along its velocity.")
    L.append(f"- Close passes sampled hourly: " + ", ".join(f"{p['body']} {p['from'][:10]}–{p['to'][:10]}" for p in h["closePasses"]) + ".")
    if hz.get("kernels"):
        L.append("\nHorizons trajectory segments (the accuracy floor: `nom ... RO` = reconstructed, `pred ... od` = "
                 "orbit-determination solutions, a later `nom` = reference planning trajectory):\n")
        L.append(table(["kernel", "start (TDB)", "stop (TDB)"], [[k["name"], k["start"], k["stop"]] for k in hz["kernels"]]))
    L.append("")

    L.append("## Worst legs (max position error)\n")
    rows = sorted([r for r in R["legs"] if r.get("n")], key=lambda r: -r["maxKm"])[:15]
    L.append(table(["leg", "depart", "arrive", "from→to", "patched", "max km", "max/r", "radial", "along", "cross",
                    "timing", "speed m/s", "worst at"],
                   [[r["leg"], r["departDate"][:16], r["arrivalDate"][:16], f"{r['from']}→{r['to']}", "yes" if r["patched"] else "",
                     km(r["maxKm"]), f"{r['maxRel']:.1e}", km(r["radialKm"]), km(r["alongKm"]), km(r["crossKm"]),
                     f"{r['timingS'] / 60:+.1f} min", f"{r['speedMs']:+.1f}", r["worstAt"]] for r in rows]))
    L.append("")

    if R.get("waypointDrift"):
        moved = sorted([w for w in R["waypointDrift"] if w["km"] > 10], key=lambda w: w["date"])
        L.append("## Stored waypoints that no longer sit on Horizons\n")
        L.append("fixedPos against today's Horizons state at the same clock reading (TDB). A move here means Horizons "
                 "was refit or re-planned after the point was fetched; timing = the move along the path / speed.\n")
        L.append(table(["date", "leg", "moved km", "timing", "predicted"],
                       [[w["date"], w["leg"], km(w["km"]), f"{w['timingS'] / 60:+.1f} min", "yes" if w["predicted"] else ""]
                        for w in moved]) if moved else "(none: every stored waypoint is within 10 km)")
        L.append("")

    L.append("## Flybys\n")
    L.append("True closest approach from Horizons (hourly); v∞ from the craft-minus-planet velocity at the edges of the "
             "0.05 AU window. Ours: the legs either side of the gravity_assist against the engine's own analytic planet.\n")
    mf = {m["date"][:10]: m for m in R["flybysModel"]}
    rows = []
    for f in R["flybysTrue"]:
        m = next((v for k, v in mf.items() if abs((dt.date.fromisoformat(k) - dt.date.fromisoformat(f["caDate"][:10])).days) <= 1), None)
        rows.append([f["body"] + (" (path start: departure)" if f.get("atStart") else ""), f["caDate"], km(f["caKm"]), f"{f['vinfIn']:.3f} / {f['vinfOut']:.3f}",
                     m["date"] if m else "", f"{m['vinfIn']:.3f} / {m['vinfOut']:.3f}" if m else "",
                     km(m["arrivalMissKm"]) if m else "", "yes" if m and m["legOutPatched"] else "",
                     km(m["planetErrKm"]) if m and m.get("planetErrKm") is not None else ""])
    L.append(table(["body", "true CA (TDB)", "CA dist km", "true v∞ in/out km/s", "our GA time", "our v∞ in/out km/s",
                    "our arrival miss km", "out-leg patched", "our planet vs DE441 km"], rows))
    L.append("")

    L.append("## Implied speed change at waypoints (largest 20)\n")
    L.append("The velocity jump between the incoming and outgoing legs at each shared point. With exact Horizons "
             "points and pure two-body motion between them it would be zero, so it measures what the arcs leave out "
             "(planet pulls, burns, a flyby). `seam` is the position gap between the two legs at that time.\n")
    rows = sorted(R["waypoints"], key=lambda w: -w["dvMs"])[:20]
    L.append(table(["date", "kind", "legs", "Δv m/s", "along m/s", "seam km", "r AU", "Horizons burn ±3 d"],
                   [[w["date"], w["kind"], f"{w['legIn']}→{w['legOut']}", f"{w['dvMs']:,.2f}", f"{w['dvAlongMs']:+,.2f}",
                     km(w["seamKm"]), f"{w['rAU']:.3f}", "; ".join(w["burnNear"])] for w in rows]))
    L.append("")
    L.append("## Manoeuvres seen in Horizons' own track\n")
    L.append(f"Velocity left over after two-body propagation between consecutive Horizons states (outside the close-pass "
             f"windows). The median step residual is {o['burnResidualFloorMs'] * 1000:.2f} mm/s (planets, relativity, "
             f"the Sun's barycentric wobble, sunlight pressure); steps over {o['burnThresholdMs']:.3f} m/s are listed. "
             f"`seam`: at a join between Horizons kernels; `near planet`: within 0.1 AU of Venus or Earth; `continuous`: spread over more than a "
             f"day (sunlight pressure and relativity near perihelion), not a burn; `impulsive`: a candidate manoeuvre.\n")
    L.append(table(["from", "to", "kind", "Δv m/s", "along-velocity m/s", "max position step km", "min r AU"],
                   [[fmt_day(b["jd0"]), fmt_day(b["jd1"]), b["kind"], f"{b['dv_ms']:.3f}", f"{b['along_ms']:+.3f}",
                     km(b["maxJumpKm"]), f"{b['rAU']:.3f}"] for b in R["horizonsBurns"]])
             if R["horizonsBurns"] else "(none above the threshold)")
    L.append("")

    L.append("## Perihelia (largest error within ±2 days)\n")
    rows = sorted(R["perihelia"], key=lambda p: -p["maxKm"])
    L.append(table(["perihelion (TDB)", "r (R☉)", "speed km/s", "max km", "timing", "leg", "predicted"],
                   [[p["date"], f"{p['rRsun']:.2f}", f"{p['speedKms']:.1f}", km(p["maxKm"]), f"{p['timingS']:+.0f} s",
                     p["leg"], "yes" if p["predicted"] else ""] for p in rows]))
    L.append("")

    L.append("## Distance travelled (cumulative path length)\n")
    L.append("Speed integrated over the truth grid, ours and Horizons' alike; Horizons holes add nothing to either.\n")
    L.append(table(["through", "Horizons km", "ours km", "drift km", "drift rel"],
                   [[y["to"], km(y["trueKm"]), km(y["modelKm"]), f"{y['driftKm']:+,.0f}", f"{y['driftRel']:+.1e}"] for y in R["distance"]]))
    L.append("")

    if c:
        L.append("## Waypoint cost of the §7.1 bounds (dry run)\n")
        L.append(f"Greedy refinement on Horizons' own points: each piece is a Lambert arc between two Horizons positions "
                 f"(what a fixedPos leg is), split at its worst sample until the bound holds everywhere. `scratch` starts "
                 f"from the path ends, the Venus SOI entry/exit points and splits every ≤150° around the Sun "
                 f"({c['sweepSeeds'] - 2} points before any error split); `current+` starts from today's "
                 f"{c['currentWaypoints']} waypoints and only adds. Samples inside a Venus SOI are not scored (a "
                 f"planet-centred leg's job); `flyby zone excluded` leaves the whole 0.05 AU approach and departure around each "
                 f"flyby to such a leg ({sum(1 for f in R['flybysTrue'] if f['body'] == 'Venus' and f['caKm'] < 2e5)} flybys, "
                 f"2 anchor points each). Floors: {FLOOR_KM:g} km and {FLOOR_KMS * 1e6:g} mm/s. `unmet`: pieces "
                 f"with no sample left to split at.\n")
        L.append(table(["bound", "start", "waypoints", "tracked", "predicted", "within 0.05 AU of Venus/Earth",
                        "inside 0.25 AU of the Sun", "unmet"],
                       [[{"pos": "position", "timing": "timing", "speed": "velocity", "all": "all three"}[r["bound"]]
                         + (" " + ", ".join(f"{k}={v:g}" for k, v in r["params"].items()) if r["params"] else " (default)"),
                         r["start"], r["waypoints"], r["reconstructed"], r["predicted"], r["nearPlanet"],
                         r["nearPerihelion"], r["unmet"]] for r in c["runs"]]))
        if c.get("soiHourlyArcs"):
            L.append("\nInside each Venus SOI, the worst error of a heliocentric Lambert arc spanning just two hourly "
                     "samples: " + ", ".join(f"{s['date'][:10]} {km(s['hourlyArcMaxKm'])} km" for s in c["soiHourlyArcs"]) + ".")
        L.append("")

    L.append("## All legs\n")
    L.append(table(["leg", "depart", "arrive", "n", "max km", "median km", "max/r", "timing", "speed m/s", "rel speed"],
                   [[r["leg"], r["departDate"][:16], r["arrivalDate"][:16], r["n"],
                     km(r["maxKm"]) if r.get("n") else "", km(r["medKm"]) if r.get("n") else "",
                     f"{r['maxRel']:.1e}" if r.get("n") else "", f"{r['timingS']:+.0f} s" if r.get("n") else "",
                     f"{r['speedMs']:+.2f}" if r.get("n") else "", f"{r['relSpeed']:.1e}" if r.get("n") else ""]
                    for r in R["legs"]]))
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
