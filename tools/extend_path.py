#!/usr/bin/env python3
"""Extends a flight's drawn path past its current end: to its last contact
(a craft that has gone silent) or to the end of the published trajectory
(a craft still operating).

The rule (maintainer, 2026-11-28): "Dashed is for operational but position
calculated. If they lose signal, they disappear." So a craft's path runs as
long as it was in contact; where its position comes from tracking data (JPL
Horizons) the path is solid, and where this tool has to calculate it (two-
body propagation), the legs carry "estimate": true and are drawn dashed. The
app already stops drawing a craft after its lastContact.

The new legs are appended to `legs` as Lambert arcs between fixedPos
waypoints, the same form tools/split_leg_horizons.py writes:

  * Horizons part: 6-hourly heliocentric positions; a waypoint whenever the
    craft has swept --max-sweep degrees around the Sun or --max-days days
    have passed, plus waypoints 5 days either side of every close planetary
    pass (Venus, Earth, Mars inside 0.05 AU, Jupiter inside 0.3 AU) so the
    flyby's bend is kept.
  * Calculated part (dashed): two-body motion around the Sun from a known
    state -- the last Horizons state (a tail after its coverage ends), the
    first Horizons state run backwards (--backprop-to, for a gap before its
    coverage starts), or, with no Horizons at all, the craft's own heliocentric
    state at the path's end as the app computes it (--from-app).
  * --loiter BODY --depart DATE first holds the craft at the body it reached
    (an asteroid stay), then leaves from it.

Each run also appends one sentence to the flight's modelNote (statusNote
on flights not yet audited) saying what was added and from where. Files are edited as text: the new legs are
spliced in before the legs array's closing bracket.

    python3 tools/extend_path.py hayabusa2 --hz -37 --loiter ryugu \\
        --depart 2019-11-13T01:05Z --dry-run
    python3 tools/extend_path.py vega_1 --from-app --to 1987-01-30
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
from source_store import horizons_dir  # noqa: E402
from engine_gm import GM as ENGINE_GM  # noqa: E402
CACHE = horizons_dir("extend_path")
HZ = "https://ssd.jpl.nasa.gov/api/horizons.api"
UA = "solar-simulator-catalog-check/1.0"
AU_KM = 1.495978707e8
GM = ENGINE_GM["Sun"] * 86400.0 ** 2 / AU_KM ** 3  # AU^3/day^2, as the engine
PLANETS = {"Venus": ("299", 0.05), "Earth": ("399", 0.05), "Mars": ("499", 0.05), "Jupiter": ("599", 0.3)}
J2000 = dt.datetime(2000, 1, 1, 12)


# ---------------------------------------------------------------- dates
def parse(s):
    s = s.strip().rstrip("Z")
    for f in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    raise ValueError(s)


def fmt(d):
    if d.hour == d.minute == d.second == 0:
        return d.date().isoformat()
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def days(d):
    return (d - J2000).total_seconds() / 86400.0


# ---------------------------------------------------------------- Horizons
def horizons(target, start, stop, step="6 h"):
    """[(datetime, [x,y,z], [vx,vy,vz])], AU and AU/day, ecliptic J2000.
    Clips to the target's coverage like split_leg_horizons.py does."""
    os.makedirs(CACHE, exist_ok=True)
    # "_UT": responses fetched before the TIME_TYPE fix (TDB) must not be reused.
    key = re.sub(r"[^\w.-]", "_", f"{target}_{start}_{stop}_{step}_UT") + ".txt"
    path = os.path.join(CACHE, key)
    if os.path.exists(path):
        text = open(path).read()
    else:
        p = {"format": "text", "COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS",
             "CENTER": "'500@10'", "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000",
             "VEC_TABLE": "2", "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES", "OBJ_DATA": "NO",
             "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'", "STEP_SIZE": f"'{step}'",
             # UTC, the catalog's time scale (plan §7.6: TDB put waypoints ~69 s late).
             "TIME_TYPE": "UT"}
        req = urllib.request.Request(HZ + "?" + urllib.parse.urlencode(p), headers={"User-Agent": UA})
        text = urllib.request.urlopen(req, timeout=180).read().decode()
        open(path, "w").write(text)
    if "$$SOE" not in text:
        pr = re.search(r"prior to A\.D\. (\d{4}-[A-Z]{3}-\d{2} \d{2}:\d{2})", text)
        af = re.search(r"after A\.D\. (\d{4}-[A-Z]{3}-\d{2} \d{2}:\d{2})", text)
        if pr:
            first = dt.datetime.strptime(pr.group(1).title(), "%Y-%b-%d %H:%M") + dt.timedelta(minutes=5)
            if first < parse(stop):
                return horizons(target, first.strftime("%Y-%m-%dT%H:%M"), stop, step)
        if af:
            last = dt.datetime.strptime(af.group(1).title(), "%Y-%b-%d %H:%M") - dt.timedelta(minutes=5)
            if last > parse(start):
                return horizons(target, start, last.strftime("%Y-%m-%dT%H:%M"), step)
        return []
    out = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        _, day, clock = p[1].split()
        d = dt.datetime.strptime(day + " " + clock[:8], "%Y-%b-%d %H:%M:%S")
        out.append((d, [float(v) for v in p[2:5]], [float(v) for v in p[5:8]]))
    return out


# ---------------------------------------------------------------- two-body
def stumpff(z):
    if z > 1e-8:
        s = math.sqrt(z)
        return (1 - math.cos(s)) / z, (s - math.sin(s)) / s ** 3
    if z < -1e-8:
        s = math.sqrt(-z)
        return (math.cosh(s) - 1) / -z, (math.sinh(s) - s) / s ** 3
    return 0.5, 1 / 6


def propagate(r0, v0, dt_days):
    """Universal-variable Kepler propagation about the Sun."""
    rn = math.sqrt(sum(x * x for x in r0))
    vr = sum(a * b for a, b in zip(r0, v0)) / rn
    alpha = 2 / rn - sum(x * x for x in v0) / GM
    sq = math.sqrt(GM)
    chi = sq * abs(alpha) * dt_days if alpha > 1e-9 else sq * dt_days / rn
    for _ in range(200):
        z = alpha * chi * chi
        C, S = stumpff(z)
        F = rn * vr / sq * chi * chi * C + (1 - alpha * rn) * chi ** 3 * S + rn * chi - sq * dt_days
        dF = rn * vr / sq * chi * (1 - z * S) + (1 - alpha * rn) * chi * chi * C + rn
        step = F / dF
        chi -= step
        if abs(step) < 1e-12:
            break
    z = alpha * chi * chi
    C, S = stumpff(z)
    f = 1 - chi * chi / rn * C
    g = dt_days - chi ** 3 / sq * S
    r = [f * a + g * b for a, b in zip(r0, v0)]
    rr = math.sqrt(sum(x * x for x in r))
    fd = sq / (rr * rn) * (alpha * chi ** 3 * S - chi)
    gd = 1 - chi * chi / rr * C
    v = [fd * a + gd * b for a, b in zip(r0, v0)]
    return r, v


def lambert_best(r1, r2, tof, v_ref, flyby, v_target=None):
    """Lambert arc r1->r2 in tof days, trying 0..8 revolutions and both
    branches. With no flyby, pick the one departing closest to v_ref; after a
    flyby (v_arr_prev, v_body), pick the one whose outgoing v-infinity
    matches the incoming one (an unpowered flyby keeps its size)."""
    import numpy as np
    from astropy import units as u
    from hapsira.iod import izzo
    best = None
    for M in range(0, 45):
        for low in (True, False):
            if M == 0 and not low:
                continue
            try:
                v1, v2 = izzo.lambert(GM * u.au ** 3 / u.day ** 2, np.array(r1) * u.au, np.array(r2) * u.au,
                                      tof * u.day, M=M, lowpath=low)
            except Exception:
                continue
            v1 = list(v1.to_value(u.au / u.day)); v2 = list(v2.to_value(u.au / u.day))
            if flyby is None:
                cost = math.dist(v1, v_ref) + (math.dist(v2, v_target) if v_target else 0)
            else:
                v_in, vb = flyby
                cost = abs(math.dist(v1, vb) - math.dist(v_in, vb))
            if best is None or cost < best[0]:
                best = (cost, v1, v2, M)
    if best is None:
        sys.exit("no Lambert solution")
    return best[1], best[2], best[3]


GM_KM = {body: ENGINE_GM[body] for body in ("Venus", "Earth", "Mars", "Jupiter")}
R_KM = {"Venus": 6051.8, "Earth": 6378.137, "Mars": 3396.2, "Jupiter": 71492.0}


def fit_outgoing(r, v_in, v_body, t, near, body=None, alt_km=None):
    """Outgoing heliocentric velocity after an unpowered flyby at (r, t):
    same v-infinity size as arriving, direction fitted so the craft passes
    as close as possible to each BODY@DATE in `near`."""
    from scipy.optimize import minimize
    vinf = math.dist(v_in, v_body)
    targets = []
    for nb in near:
        body, when = nb.split("@")
        tn = parse(when)
        st = horizons(PLANETS[body][0], fmt_hz(tn), fmt_hz(tn + dt.timedelta(hours=1)), "1 h")[0]
        targets.append(((tn - t).total_seconds() / 86400, st[1]))

    vi = [a - b for a, b in zip(v_in, v_body)]
    ui = [c / vinf for c in vi]
    # basis perpendicular to the incoming v-infinity
    ref = [0, 0, 1] if abs(ui[2]) < 0.9 else [1, 0, 0]
    e1 = [ui[1] * ref[2] - ui[2] * ref[1], ui[2] * ref[0] - ui[0] * ref[2], ui[0] * ref[1] - ui[1] * ref[0]]
    n1 = math.sqrt(sum(c * c for c in e1)); e1 = [c / n1 for c in e1]
    e2 = [ui[1] * e1[2] - ui[2] * e1[1], ui[2] * e1[0] - ui[0] * e1[2], ui[0] * e1[1] - ui[1] * e1[0]]
    turn_fixed = None
    if alt_km is not None:
        vkm = vinf * AU_KM / 86400
        ecc = 1 + (alt_km + R_KM[body]) * vkm * vkm / GM_KM[body]
        turn_fixed = 2 * math.asin(1 / ecc)

    def vel(x):
        if turn_fixed is not None:
            th, ph = turn_fixed, x[0]
        else:
            th, ph = x
        # th: turn angle from the incoming direction, ph: clock angle
        u_ = [math.cos(th) * a + math.sin(th) * (math.cos(ph) * b + math.sin(ph) * c)
              for a, b, c in zip(ui, e1, e2)]
        return [vb + vinf * c for vb, c in zip(v_body, u_)]

    def cost(x):
        v = vel(x)
        return sum(math.dist(propagate(r, v, dtn)[0], rt) ** 2 for dtn, rt in targets)

    if turn_fixed is not None:
        best = min((minimize(cost, [ph], method="Nelder-Mead") for ph in [i * math.pi / 12 for i in range(24)]),
                   key=lambda m: m.fun)
    else:
        best = min((minimize(cost, [th, ph], method="Nelder-Mead") for th in (0.3, 1.0, 2.0)
                    for ph in [i * math.pi / 6 for i in range(12)]), key=lambda m: m.fun)
    v = vel(best.x)
    turn = angle([a - b for a, b in zip(v_in, v_body)], [a - b for a, b in zip(v, v_body)])
    for dtn, rt in targets:
        print(f"    fitted: {math.dist(propagate(r, v, dtn)[0], rt) * AU_KM / 1e6:.1f} million km from the "
              f"target {dtn:.0f} days after the flyby")
    print(f"    flyby turn angle {turn:.0f} deg at v-inf {vinf * AU_KM / 86400:.2f} km/s")
    return v


def fit_distances(r0, v0, t0, specs):
    """Start velocity whose two-body path is at the reported Earth distances
    on the reported dates. Of the exact solutions found, keep the one
    closest to the drawn velocity."""
    import itertools
    from scipy.optimize import least_squares
    obs = []
    for spec in specs:
        d, km = spec.split(":")
        t = parse(d)
        e = horizons("399", fmt_hz(t), fmt_hz(t + dt.timedelta(hours=1)), "1 h")[0][1]
        obs.append(((t - t0).total_seconds() / 86400, e, float(km) / AU_KM, d, float(km)))

    def res(x):
        v = [a + b for a, b in zip(v0, x)]
        return [(math.dist(propagate(r0, v, dd)[0], e) - k) / k for dd, e, k, _, _ in obs]

    sols = []
    for st in itertools.product([-0.003, 0, 0.003], repeat=3):
        m = least_squares(res, st)
        if max(abs(x) for x in res(m.x)) < 1e-4:
            sols.append(m.x)
    if not sols:
        sys.exit("no velocity reproduces those distances")
    best = min(sols, key=lambda x: math.sqrt(sum(c * c for c in x)))
    distinct = {tuple(round(c, 4) for c in x) for x in sols}
    print(f"  distance fit: {len(distinct)} exact solution(s); kept the one closest to the drawn velocity "
          f"({math.sqrt(sum(c * c for c in best)) * AU_KM / 86400:.2f} km/s away)")
    v = [a + b for a, b in zip(v0, best)]
    for dd, e, k, d, km in obs:
        print(f"    {d}: {math.dist(propagate(r0, v, dd)[0], e) * AU_KM / 1e6:.1f} million km (reported {km / 1e6:.1f})")
    return v


def element_pos(s, t):
    """Heliocentric ecliptic J2000 position from one element set."""
    a, e = s["a"], s["e"]
    n = math.sqrt(GM / a ** 3)
    if "epoch_jd" in s:
        t0 = J2000 + dt.timedelta(days=s["epoch_jd"] - 2451545.0)
        M0 = math.radians(s["M"])
    else:
        t0, M0 = parse(s["perihelion"]), 0.0
    M = M0 + n * (t - t0).total_seconds() / 86400
    E = M
    for _ in range(60):
        E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    x, y = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
    w, O, i = (math.radians(s[k]) for k in ("peri", "node", "i"))
    xw, yw = x * math.cos(w) - y * math.sin(w), x * math.sin(w) + y * math.cos(w)
    return [xw * math.cos(O) - yw * math.cos(i) * math.sin(O),
            xw * math.sin(O) + yw * math.cos(i) * math.cos(O), yw * math.sin(i)]


def orbit_qQ(r, v):
    a_ = 1 / (2 / math.sqrt(sum(c * c for c in r)) - sum(c * c for c in v) / GM)
    h = [r[1] * v[2] - r[2] * v[1], r[2] * v[0] - r[0] * v[2], r[0] * v[1] - r[1] * v[0]]
    e = math.sqrt(max(0.0, 1 - sum(c * c for c in h) / GM / a_))
    return a_ * (1 - e), a_ * (1 + e), math.degrees(math.acos(h[2] / math.sqrt(sum(c * c for c in h))))


def fit_flyby_orbit(r, v_in, t, body, alt_km, qQ):
    """Bend the arriving velocity by an unpowered flyby of BODY at ALT_KM
    (turn angle fixed by the v-infinity and the pass distance), choosing the
    bend's plane so the resulting solar orbit best matches the published
    perihelion/aphelion qQ."""
    from scipy.optimize import minimize_scalar
    st = horizons(PLANETS[body][0], fmt_hz(t), fmt_hz(t + dt.timedelta(hours=1)), "1 h")[0]
    vb = st[2]
    vi = [a - b for a, b in zip(v_in, vb)]
    vinf = math.sqrt(sum(c * c for c in vi))
    ui = [c / vinf for c in vi]
    ref = [0, 0, 1] if abs(ui[2]) < 0.9 else [1, 0, 0]
    e1 = [ui[1] * ref[2] - ui[2] * ref[1], ui[2] * ref[0] - ui[0] * ref[2], ui[0] * ref[1] - ui[1] * ref[0]]
    n1 = math.sqrt(sum(c * c for c in e1)); e1 = [c / n1 for c in e1]
    e2 = [ui[1] * e1[2] - ui[2] * e1[1], ui[2] * e1[0] - ui[0] * e1[2], ui[0] * e1[1] - ui[1] * e1[0]]
    vkm = vinf * AU_KM / 86400
    turn = 2 * math.asin(1 / (1 + (alt_km + R_KM[body]) * vkm * vkm / GM_KM[body]))

    def vel(ph):
        u_ = [math.cos(turn) * a + math.sin(turn) * (math.cos(ph) * b + math.sin(ph) * c) for a, b, c in zip(ui, e1, e2)]
        return [x + vinf * c for x, c in zip(vb, u_)]

    def cost(ph):
        q, Q, _ = orbit_qQ(r, vel(ph))
        return (q - qQ[0]) ** 2 + (Q - qQ[1]) ** 2

    best = min((minimize_scalar(cost, bounds=(k * math.pi / 6, (k + 1) * math.pi / 6), method="bounded") for k in range(12)),
               key=lambda m: m.fun)
    v = vel(best.x)
    q0, Q0, _ = orbit_qQ(r, v_in)
    q, Q, inc = orbit_qQ(r, v)
    print(f"  flyby of {body}: v-inf {vkm:.2f} km/s, turn {math.degrees(turn):.1f} deg; orbit without the bend "
          f"{q0:.3f} x {Q0:.3f} AU, fitted {q:.3f} x {Q:.3f} AU (published {qQ[0]} x {qQ[1]}), i {inc:.1f} deg")
    return v


def angle(a, b):
    c = sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def thin(samples, max_sweep, max_days, forced=()):
    """Pick waypoints from [(t, r)] by heliocentric sweep / elapsed time."""
    forced = sorted(forced)
    keep = [samples[0]]
    for s in samples[1:]:
        last = keep[-1]
        hit = any(last[0] < f <= s[0] for f in forced)
        if hit or angle(last[1], s[1]) >= max_sweep or (s[0] - last[0]).total_seconds() / 86400 >= max_days:
            keep.append(s)
    if keep[-1] is not samples[-1]:
        keep.append(samples[-1])
    return keep


def close_passes(samples, t0, t1):
    """Dates of close planetary passes along Horizons samples."""
    out = []
    for name, (pid, lim) in PLANETS.items():
        pl = horizons(pid, fmt_hz(t0), fmt_hz(t1))
        pm = {d: r for d, r, _ in pl}
        dist = [(d, math.dist(r, pm[d])) for d, r, _ in samples if d in pm]
        for i in range(1, len(dist) - 1):
            if dist[i][1] < lim and dist[i][1] <= dist[i - 1][1] and dist[i][1] <= dist[i + 1][1]:
                out.append((name, dist[i][0], dist[i][1]))
    return out


def fmt_hz(d):
    return d.strftime("%Y-%m-%dT%H:%M")


# ---------------------------------------------------------------- app state
def app_state(key, when):
    """Heliocentric position/velocity the app draws for KEY at WHEN (finite
    difference of window.__VERIFY__.computeMultiLegPosition)."""
    import mimetypes
    from playwright.sync_api import sync_playwright

    def handle(route):
        p = route.request.url.split("://app/")[1].split("?")[0] or "index.html"
        f = os.path.join(ROOT, p)
        if os.path.isfile(f):
            route.fulfill(body=open(f, "rb").read(), content_type=mimetypes.guess_type(f)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404, body="")

    t = days(when)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        pg.route("http://app/**", handle)
        pg.goto("http://app/index.html")
        pg.wait_for_function("() => window.__VERIFY__ && window.__VERIFY__.FLIGHTS_RAW")
        pts = pg.evaluate("""([k, t]) => { const V = window.__VERIFY__; const out = [];
            for (const dd of [-0.2001, -0.1001, -0.0001]) { const raw = V.FLIGHTS_RAW[k]; const p = raw.legs ? V.computeMultiLegPosition(k, t + dd) : V.computeFlightPosition(V.getSolvedFlight(k), t + dd);
              out.push(p ? (Array.isArray(p) ? p : [p.x, p.y, p.z]) : null); } return out; }""", [key, t])
        b.close()
    if any(p is None for p in pts):
        sys.exit(f"app has no position for {key} at {when}")
    p0, p1, p2 = pts
    v = [(3 * c - 4 * b_ + a) / (2 * 0.1) for a, b_, c in zip(p0, p1, p2)]
    return p2, v


# ---------------------------------------------------------------- file edit
def legs_close_index(text):
    """Index of the ']' closing the "legs" array."""
    i = text.index('"legs"')
    i = text.index("[", i)
    depth, instr, esc = 0, False, False
    for j in range(i, len(text)):
        c = text[j]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return j
    raise ValueError("legs array not closed")


def leg_json(leg):
    return "    " + json.dumps(leg, ensure_ascii=False)


def last_endpoint(legs):
    """(fromBody value for the next leg, date the path ends)."""
    for leg in reversed(legs):
        t = leg["type"]
        if t == "lambert":
            return leg["toBody"], parse(leg["arrivalDate"])
        if t == "gravity_assist":
            return leg["body"], parse(leg["date"])
        if t == "loiter":
            return leg["location"], parse(leg["departure"])
        if t == "planetocentric":
            return None, parse(leg["arrivalDate"])
    raise ValueError("no usable last leg")


def via_text(v):
    p = v.split("@")
    if p[0].startswith("hz:"):
        return f"its Horizons position (spacecraft {p[0][3:]}) on {p[1]}"
    return f"{p[0]} on {p[1]}" + (f" ({float(p[2]):,.0f} km)" if len(p) > 2 else "")


def r3(v):
    return [round(x, 9) for x in v]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("key")
    ap.add_argument("--hz", help="Horizons spacecraft ID (e.g. -37)")
    ap.add_argument("--to", help="end date (default: lastContact, else the end of Horizons coverage)")
    ap.add_argument("--from-app", action="store_true", help="no Horizons: propagate the app's end state")
    ap.add_argument("--start-hz", action="store_true",
                    help="start from Horizons' position at the path end (when the last leg is planetocentric)")
    ap.add_argument("--loiter", help="hold at this body first")
    ap.add_argument("--depart", help="date the craft leaves the loiter body")
    ap.add_argument("--backprop-to", help="propagate Horizons' first state back to this date (dashed bridge)")
    ap.add_argument("--via", action="append", default=[], metavar="BODY@DATE",
                    help="with --from-app: pass through this planet on this date (a dated flyby)")
    ap.add_argument("--near", action="append", default=[], metavar="BODY@DATE",
                    help="with --via: after the last flyby, keep its v-infinity size and fit the "
                         "outgoing direction so the craft passes closest to these (distant passes)")
    ap.add_argument("--fit-dist", action="append", default=[], metavar="DATE:KM",
                    help="with --from-app: replace the start velocity by the one whose path is this far "
                         "from Earth on these dates (reported tracking distances)")
    ap.add_argument("--elements", action="store_true",
                    help="positions from the flight's element sets in tools/orbit_elements.json (dashed)")
    ap.add_argument("--convert-flat", action="store_true",
                    help="first turn a single-arc flight (launchBody/destinationBody/launchDate/arrival) into one leg")
    ap.add_argument("--flyby-alt", type=float, help="with --from-app: the path ends at a flyby of this "
                    "altitude (km) over the endpoint planet; bend the velocity by that flyby")
    ap.add_argument("--orbit", help="with --flyby-alt: published post-flyby perihelion,aphelion (AU); the "
                    "bend's plane is fitted to it")
    ap.add_argument("--max-sweep", type=float, default=60.0)
    ap.add_argument("--max-days", type=float, default=120.0)
    ap.add_argument("--note", default="", help="extra text for the modelNote/statusNote sentence")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    fpath = os.path.join(ROOT, "data", "flights", a.key + ".json")
    text = open(fpath).read()
    d = json.loads(text)
    if a.convert_flat:
        if "legs" in d:
            sys.exit("already has legs")
        leg0 = {"type": "lambert", "fromBody": d["launchBody"], "toBody": d["destinationBody"],
                "departDate": d["launchDate"], "arrivalDate": d["arrival"]}
        if d.get("estimate"):
            leg0["estimate"] = True
        for k in ("launchBody", "destinationBody", "launchDate", "arrival", "estimate"):
            m = re.search(r'\n  "' + k + r'": (?:"(?:[^"\\]|\\.)*"|true|false),?\n', text)
            if m:
                text = text[:m.start()] + "\n" + text[m.end():]
        text = text.rstrip()
        assert text.endswith("}")
        text = text[:-1].rstrip().rstrip(",") + ',\n  "legs": [\n' + leg_json(leg0) + "\n  ]\n}\n"
        d = json.loads(text)
    prev, t_end_path = last_endpoint(d["legs"])
    new = []
    t_cur = t_end_path

    if a.loiter:
        new.append({"type": "loiter", "location": a.loiter, "departure": a.depart})
        prev, t_cur = a.loiter, parse(a.depart)

    t_to = parse(a.to) if a.to else (parse(d["lastContact"]) if d.get("lastContact") else None)
    if t_to is None and not a.hz:
        sys.exit("give --to (no lastContact and no Horizons ID)")

    wp = []          # [(datetime, r, estimate)]
    sources = []
    if a.hz:
        stop = t_to or dt.datetime(2050, 1, 1)
        hz = horizons(a.hz, fmt_hz(t_cur), fmt_hz(stop))
        if not hz:
            sys.exit("Horizons has nothing in that span")
        h0, h1 = hz[0][0], hz[-1][0]
        if a.start_hz and prev is None:
            prev = {"fixedPos": r3(hz[0][1])}
        if a.backprop_to and (h0 - t_cur).total_seconds() > 86400:
            tb = parse(a.backprop_to)
            span = (h0 - tb).total_seconds() / 86400
            n = max(1, math.ceil(span / 45))
            for i in range(n):
                tt = tb + dt.timedelta(days=span * i / n)
                r, _ = propagate(hz[0][1], hz[0][2], -(h0 - tt).total_seconds() / 86400)
                wp.append((tt, r, True))
            sources.append(f"{fmt(tb)} to {fmt(h0)} calculated: Horizons' first state run back on two-body motion")
        passes = close_passes(hz, h0, h1)
        forced = []
        for name, when, dist in passes:
            forced += [when - dt.timedelta(days=5), when, when + dt.timedelta(days=5)]
            print(f"  close pass: {name} {when:%Y-%m-%d %H:%M} at {dist * AU_KM:,.0f} km")
        picks = thin([(s[0], s[1]) for s in hz], a.max_sweep, a.max_days, forced)
        # the first piece starts at the previous endpoint; skip a Horizons point
        # that sits on top of it
        for t, r in picks:
            if (t - t_cur).total_seconds() < 3600 and not wp and not a.start_hz:
                continue
            wp.append((t, r, False))
        sources.append(f"{fmt(h0)} to {fmt(h1)} from JPL Horizons (spacecraft {a.hz})")
        if t_to and (t_to - h1).total_seconds() > 86400:
            span = (t_to - h1).total_seconds() / 86400
            n = max(1, math.ceil(span / 45))
            for i in range(1, n + 1):
                tt = h1 + dt.timedelta(days=span * i / n)
                r, _ = propagate(hz[-1][1], hz[-1][2], span * i / n)
                wp.append((tt, r, True))
            sources.append(f"{fmt(h1)} to {fmt(t_to)} calculated: Horizons' last state run on two-body motion")
    elif a.from_app:
        r0, v0 = app_state(a.key, t_cur)
        if a.fit_dist:
            v0 = fit_distances(r0, v0, t_cur, a.fit_dist)
        if a.flyby_alt is not None:
            v0 = fit_flyby_orbit(r0, v0, t_cur, prev, a.flyby_alt, [float(x) for x in a.orbit.split(",")])
        a_ax = 1 / (2 / math.sqrt(sum(x * x for x in r0)) - sum(x * x for x in v0) / GM)
        period = 2 * math.pi * math.sqrt(a_ax ** 3 / GM) if a_ax > 0 else 1e9
        # arcs: (start time, r, v, end time); each is sampled every ~1/12
        # orbit (at most 45 days) so every Lambert piece is well under 180 deg
        arcs, t_a, r_a, v_a, v_in = [], t_cur, r0, v0, None
        for via in a.via:
            body, when = via.split("@")[:2]
            t_b = parse(when)
            hid = body[3:] if body.startswith("hz:") else PLANETS[body][0]
            st = horizons(hid, fmt_hz(t_b), fmt_hz(t_b + dt.timedelta(hours=1)), "1 h")[0]
            r_b, vb = st[1], st[2]
            v_target = None
            if body.startswith("hz:"):
                v_target, vb = vb, None   # a tracked point on the craft's own path, not a flyby
            v_dep, v_arr, M = lambert_best(r_a, r_b, (t_b - t_a).total_seconds() / 86400, v_a,
                                           v_in if v_in and v_in[1] is not None else None, v_target)
            arcs.append((t_a, r_a, v_dep, t_b))
            print(f"  arc to {body} {fmt(t_b)}: {M} revolutions")
            if v_in is None or v_in[1] is None:
                print(f"    departure differs from the drawn state by {math.dist(v_dep, v_a) * AU_KM / 86400:.2f} km/s"
                      + (f", arrival from Horizons' by {math.dist(v_arr, v_target) * AU_KM / 86400:.2f} km/s" if v_target else ""))
            else:
                print(f"    flyby v-inf in {math.dist(v_a_in, vbody_a) * AU_KM / 86400:.2f} km/s, "
                      f"out {math.dist(v_dep, vbody_a) * AU_KM / 86400:.2f} km/s")
            t_a, r_a, v_a_in, vbody_a = t_b, r_b, v_arr, vb
            v_in = (v_arr, vb)
            v_a = v_arr   # after the last flyby the bend is unknown: keep the arrival velocity
        if a.near and a.via:
            last = a.via[-1].split("@")
            v_a = fit_outgoing(r_a, v_a_in, vbody_a, t_a, a.near, last[0],
                               float(last[2]) if len(last) > 2 else None)
        if t_a < t_to:
            arcs.append((t_a, r_a, v_a, t_to))
        step = min(60.0, period / 6)
        for (ta, ra, va, tb) in arcs:
            tb = min(tb, t_to)   # a --via anchor may lie past the end (last contact)
            if tb <= ta:
                continue
            span = (tb - ta).total_seconds() / 86400
            n = max(1, math.ceil(span / step))
            for i in range(1, n + 1):
                r, _ = propagate(ra, va, span * i / n)
                wp.append((ta + dt.timedelta(days=span * i / n), r, True))
        print(f"  start state: r={r3(r0)} AU, |v|={math.sqrt(sum(x*x for x in v0)) * AU_KM / 86400:.2f} km/s, "
              f"orbit a={a_ax:.3f} AU, period {period:.0f} d")
        sources.append(f"{fmt(t_cur)} to {fmt(t_to)} calculated: two-body motion from the craft's drawn position at {fmt(t_cur)}"
                       + (" with the velocity that puts it at the reported Earth distances ("
                          + ", ".join(f"{float(x.split(':')[1]) / 1e6:g} million km on {x.split(':')[0]}" for x in a.fit_dist)
                          + ")" if a.fit_dist else "")
                       + (f", bent by the {a.flyby_alt:,.0f} km flyby in the plane that best gives the published "
                          f"{a.orbit.replace(',', ' x ')} AU solar orbit" if a.flyby_alt is not None else "")
                       + (", through " + ", ".join(via_text(v) for v in a.via)
                          + " (multi-revolution Lambert arcs between those dated points"
                          + ("; after the last, the flyby bend for its pass distance, in the plane that best fits the later passes near "
                             + ", ".join(v.replace("@", " in ") for v in a.near) if a.near else "; the bend at the last one is not modelled")
                          + ")"
                          if a.via else ""))
    elif a.elements:
        sets = json.load(open(os.path.join(HERE, "orbit_elements.json")))[a.key]
        def pick(t):
            ok = [x for x in sets if parse(x["from"]) <= t]
            return ok[-1] if ok else sets[0]
        a0 = pick(t_cur)["a"]
        step = min(60.0, 2 * math.pi * math.sqrt(a0 ** 3 / GM) / 6)
        span = (t_to - t_cur).total_seconds() / 86400
        n = max(1, math.ceil(span / step))
        for i in range(1, n + 1):
            tt = t_cur + dt.timedelta(days=span * i / n)
            wp.append((tt, element_pos(pick(tt), tt), True))
        used = sorted({(x["from"], x["to"]) for x in sets if parse(x["from"]) <= t_to and (x["to"] is None or parse(x["to"]) >= t_cur)})
        sources.append(f"{fmt(t_cur)} to {fmt(t_to)} calculated from published orbital elements "
                       f"({len(used)} set{'s' if len(used) > 1 else ''}; tools/orbit_elements.json, from "
                       "https://www.projectpluto.com/probes.htm)")
    else:
        sys.exit("give --hz, --from-app or --elements")

    if prev is None:
        sys.exit("path ends on a planetocentric leg: pass --start-hz")
    # a fixedPos start when the loiter/endpoint is skipped by --start-hz
    for i, (t, r, est) in enumerate(wp):
        if t <= t_cur and not (a.start_hz and i == 0):
            continue
        if a.start_hz and i == 0 and isinstance(prev, dict) and t <= t_cur + dt.timedelta(hours=1):
            continue
        leg = {"type": "lambert", "fromBody": prev, "toBody": {"fixedPos": r3(r)},
               "departDate": fmt(t_cur), "arrivalDate": fmt(t)}
        if est:
            leg["estimate"] = True
        new.append(leg)
        prev, t_cur = leg["toBody"], t
    if a.start_hz and new and new[0].get("type") == "lambert" and isinstance(new[0]["fromBody"], dict):
        pass

    first_lambert = next(l for l in new if l["type"] == "lambert")
    first_lambert["_comment"] = ("Added by tools/extend_path.py (" + dt.date.today().isoformat() + "): "
                                 + "; ".join(sources) + ". Calculated legs are estimate (dashed)."
                                 + (" " + a.note if a.note else ""))
    nl = sum(1 for l in new if l["type"] == "lambert")
    ne = sum(1 for l in new if l.get("estimate"))
    print(f"{a.key}: path ended {fmt(t_end_path)}; +{len(new)} legs ({ne} dashed) to {fmt(t_cur)}")
    for s in sources:
        print("  " + s)
    if a.dry_run:
        return
    j = legs_close_index(text)
    head = text[:j].rstrip()
    ins = ",\n" + ",\n".join(leg_json(l) for l in new) + "\n  "
    text = head + ins + text[j:]
    sentence = (" Extended " + fmt(t_end_path) + " to " + fmt(t_cur) + " (tools/extend_path.py): "
                + "; ".join(sources) + "." + (" " + a.note if a.note else ""))
    # Audited flights keep the model notes in modelNote (statusNote retired).
    m = (re.search(r'("modelNote": ")((?:[^"\\]|\\.)*)(")', text)
         or re.search(r'("statusNote": ")((?:[^"\\]|\\.)*)(")', text))
    if m:
        text = text[:m.end(2)] + json.dumps(sentence, ensure_ascii=False)[1:-1] + text[m.end(2):]
    json.loads(text)
    open(fpath, "w").write(text)
    print("  written", os.path.relpath(fpath, ROOT))


if __name__ == "__main__":
    main()
