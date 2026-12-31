#!/usr/bin/env python3
"""v1-vs-v2 parity check (docs/v2-port-plan.md 1.3), headless.

v1: the unmodified index.html and its read-only window.__VERIFY__ hook
(opened at ?date=1900-01-01 so the frame loop doesn't seed v1's per-day
Lagrange cache near any flight date). v2: v2/dev/parity.html, i.e. the v2
core fed through the real loader from v2/data/.

Compares, for every flight:
  (a) heliocentric position at 40 dates across [launch, arrival]: path-only
      (dates inside planet_stay spans skipped but counted) and after
      loadSystem (all dates);
  (b) all bodies at 20 dates (planets, Moon, small bodies, Lagrange points
      at whole days, outer moons with velocity);
  (c) planet-centred offsets at 20 dates per tour (loadSystem) and per
      fitted orbit (loadOrbitYears);
  (d) per-flyby speeds and SOI windows (getGAEvents), and v2's hodograph
      frame options at each flyby midpoint against the options rebuilt from
      v1's exposed parts (v1's getHodographFrameOptions itself reads UI
      globals and isn't on __VERIFY__);
  (e) index `derived` and the fully loaded core against v1: getFlightDates
      (launch from v1's getFlightTimeline().launch; arrival from v1's
      getSolvedFlight / getLegBoundaries, by getFlightDates' own rule --
      v1 doesn't expose getFlightDates), flightActiveSpan, flightColor;
  plus getCurrentOrbitElements at the flight dates.

Pass: positions within 1 km, velocity-derived values within 1e-9
relative, everything else equal. Prints a per-flight table, lists the
failures and exits 1 on any.

Planet fixes (PL1, engine 0.7.0+): the default run loads v2 *without* the
planet fixes (parity.html without ?planetFixes=1) and blocks v1's own
data/bodies/planet_fixes.json, so both sides are the analytic planets and
the 1 km rule stands. --planet-fixes loads them on both sides (v1 has had
them since v1/planet-fixes), with the same 1 km rule and every readout
compared. --planet-fixes --v1-analytic keeps v1 analytic and reports how far
each flight and body moves, failing only past the documented allowance
(PLANET_FIX_* below). Whether the fixes bring v2 closer to the real
trajectories is a separate check: tools/check_horizons.py --v2 with and
without --planet-fixes.

    tools/.venv/bin/python tools/check_v2_parity.py [--only key,key]
    tools/.venv/bin/python tools/check_v2_parity.py --planet-fixes
    tools/.venv/bin/python tools/check_v2_parity.py --planet-fixes --v1-analytic
"""

import argparse
import json
import math
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

from v2_derive import serve_flights_from

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
AU_KM = 149597870.7
POS_TOL_KM = 1.0
REL_TOL = 1e-9
# --planet-fixes: v2 and v1 both with the planet fixes (v1 since v1/planet-fixes,
# 2026-12-20): the normal 1 km rule and every readout compare stand, and all
# 117 flights agree to 0 km. The allowances below are only for
# `--planet-fixes --v1-analytic`, which keeps v1 on the analytic planets (its
# state before that PR) to measure how far the fixes move each flight. There
# a flight (or body) may move by up to PLANET_FIX_ALLOW_FACTOR times the
# largest analytic-model error (max over 1955-2040, docs/fit-reports/planets.md,
# "before") among the bodies its legs name (Earth always counted: launch).
PLANET_FIX_MAX_KM = {"Mercury": 9101, "Venus": 16359, "Earth": 21122, "Mars": 139682, "Jupiter": 1607732,
                     "Saturn": 4535443, "Uranus": 1849657, "Neptune": 1725852, "Pluto": 17188494}
PLANET_FIX_ALLOW_FACTOR = 3.0
# Legs propagated from a flyby (gravity-assist chain, "patched" in
# check_horizons.py) start from the planet's state plus the turned
# v-infinity, so a planet *velocity* change (Earth's centre moves ~12 m/s
# against the Earth-Moon barycentre the elements give) grows along the
# leg. Measured max flight shift (km), --planet-fixes --v1-analytic,
# 2026-12-20 (was 2026-12-12: stereo_b 575,814 and lucy 464,299 fell to
# these once the Moon and small-body fixes landed); allowed 1.25 x this.
PLANET_FIX_PATCHED_KM = {
    "stardust": 382000,     # was 397,214
    "stereo_b": 7730,       # was 575,814
    "lucy": 5190,           # was 464,299
    "messenger": 68000,     # was 74,010
    "bepicolombo": 90300,   # was 105,108
}
# Flights allowed to differ in readouts (v1 none, v2 value) for a known,
# documented reason. Was {new_horizons, psp} for engine 0.6.0's single-pass
# refit rule until v1 adopted it (PR #52).
DIVERGE_0_6_0 = set()  # empty since v1 PR #52 adopted the same rule

# Asteroids and comets drawn by n-body: v1 pulls them with the giant planets alone, the engine (0.25.0)
# with the planets and their moons, up to 19 km apart over Lucy's mission.
SMALL_BODY_TOL_KM = 25.0

V1_INFO_JS = """(order) => {
  const V = window.__VERIFY__, info = {};
  for (const k of order) {
    const raw = V.FLIGHTS_RAW[k];
    const multi = V.isMultiLeg(raw);
    const launch = V.getFlightTimeline(k).launch;
    let arrival;
    if (multi) {
      const b = V.getLegBoundaries(k).filter((x) => x.type === 'lambert' || x.type === 'planetocentric');
      arrival = b[b.length - 1].aDays;
    } else arrival = V.getSolvedFlight(k).arrivalDays;
    const span = V.flightActiveSpan(k);
    const tours = {};
    if (multi) for (const b of V.getLegBoundaries(k)) {
      if (b.type !== 'planetocentric') continue;
      const P = raw.legs[b.index].primaryBody;
      if (!tours[P]) tours[P] = [b.dDays, b.aDays];
      tours[P][0] = Math.min(tours[P][0], b.dDays); tours[P][1] = Math.max(tours[P][1], b.aDays);
    }
    const orbits = {};
    const po = raw.planetOrbit;
    if (po && po.phases && po.phases.length) {
      const o = V.getPlanetOrbiters(po.primaryBody).find((x) => x.key === k);
      if (o) orbits[po.primaryBody] = [o.tStart, o.tEnd];
    }
    const ga = multi ? V.getGAEvents(k).filter((e) => e.soiWindow).map((e) => ({ legIndex: e.legIndex, t: (e.soiWindow.tStart + e.soiWindow.tEnd) / 2 })) : [];
    // Bodies the flight's legs name (for --planet-fixes allowances).
    const bodies = new Set();
    const nm = (b) => (typeof b === 'string' ? b.replace(/_L[1245]$/, '') : null);
    for (const l of raw.legs || []) for (const b of [l.fromBody, l.toBody, l.body, l.primaryBody, l.location]) { const n = nm(b); if (n) bodies.add(n === 'Moon' ? 'Earth' : n); }
    if (raw.launchBody) bodies.add(raw.launchBody);
    if (raw.destinationBody) bodies.add(nm(raw.destinationBody));
    info[k] = { launch, arrival, span: [span[0], span[1] === Infinity ? null : span[1]], color: V.flightColor(k), tours, orbits, ga, bodies: [...bodies] };
  }
  return info;
}"""

V1_RUN_JS = """(q) => {
  const V = window.__VERIFY__;
  const res = { flights: {}, tours: {}, orbits: {}, bodies: {}, moons: {}, ga: {}, frameRef: {}, orbitEls: {}, errors: [] };
  const pick = (el) => el && { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M0, epochDays: el.epochDays };
  for (const k of q.order) {
    try {
      res.flights[k] = q.flights[k].map((t) => V.isMultiLeg(V.FLIGHTS_RAW[k]) ? V.computeMultiLegPosition(k, t)
                                                   : V.computeFlightPosition(V.getSolvedFlight(k), t));
    } catch (err) { res.errors.push(`${k} positions: ${err.stack || err}`); }
  }
  for (const [k, byP] of Object.entries(q.tours)) {
    res.tours[k] = {};
    for (const [P, ts] of Object.entries(byP))
      res.tours[k][P] = ts.map((t) => { const s = V.planetocentricStateAt(k, t); return s ? s.offsetKm : null; });
  }
  for (const [k, byP] of Object.entries(q.orbits)) {
    res.orbits[k] = {};
    for (const [P, ts] of Object.entries(byP)) {
      const orb = V.getPlanetOrbiters(P).find((o) => o.key === k);
      res.orbits[k][P] = ts.map((t) => { const ph = orb && V.orbiterPhaseAt(orb, t); return ph ? V.orbiterOffsetKm(ph, t) : null; });
    }
  }
  for (const [b, ts] of Object.entries(q.bodies)) {
    try { res.bodies[b] = ts.map((t) => V.getBodyPositionAtDays(b, t)); }
    catch (err) { res.errors.push(`body ${b}: ${err.stack || err}`); }
  }
  for (const [P, ts] of Object.entries(q.moons)) {
    res.moons[P] = V.OUTER_MOONS[P].map((m) => ts.map((t) => { const s = V.computeSatelliteOffset(m.elements, t); return [...s.posAU, ...s.velAU]; }));
  }
  for (const k of q.order) {
    if (!V.isMultiLeg(V.FLIGHTS_RAW[k])) continue;
    const ev = V.getGAEvents(k);
    if (!ev.length) continue;
    res.ga[k] = ev.map((e) => ({ legIndex: e.legIndex, body: e.body, speedInKmS: e.speedInKmS, speedOutKmS: e.speedOutKmS ?? null,
      eHyp: e.eHyp, rPeriKm: e.rPeriKm, soi: e.soiWindow ? [e.soiWindow.tStart, e.soiWindow.tEnd] : null }));
    // v1's getHodographFrameOptions(t) with this flight selected and paused,
    // rebuilt from the exposed parts it calls (same rules, line ~2734).
    res.frameRef[k] = (q.gaMid[k] || []).map(({ t }) => {
      const info = V.getCurrentOrbitElements(k, t);
      const primary = { key: 'default', label: (info && info.influenceBody) || 'Sol' };
      const extras = ev.map((e) => e.soiWindow).filter(Boolean)
        .filter((w) => t >= w.tStart && t <= w.tEnd).map((w) => ({ key: `flyby:${w.legIndex}`, label: w.body }));
      if (info && info.legType === 'geocentric_orbit') extras.push({ key: 'sol', label: 'Sol' });
      return { primary, extras };
    });
  }
  for (const k of q.order) {
    try {
      res.orbitEls[k] = q.flights[k].map((t) => {
        const o = V.getCurrentOrbitElements(k, t);
        return o ? { legType: o.legType, legLabel: o.legLabel, el: pick(o.elements), center: o.centerAU } : null;
      });
    } catch (err) { res.errors.push(`${k} orbit elements: ${err.stack || err}`); }
  }
  return res;
}"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def dist_km(a, b):
    return math.dist(a, b) * AU_KM


def rel(a, b):
    if a == b:
        return 0.0
    if a is None or b is None:
        return math.inf
    return abs(a - b) / max(abs(a), abs(b), 1e-300)


def interior(t0, t1, n):
    return [t0 + (i + 0.5) / n * (t1 - t0) for i in range(n)]


def same_as_v1_snapshot(key):
    """True if data/flights/<key>.json is byte-identical to v1's frozen copy in v1/data/flights/."""
    a = os.path.join(REPO_ROOT, "data", "flights", f"{key}.json")
    b = os.path.join(REPO_ROOT, "v1", "data", "flights", f"{key}.json")
    if not (os.path.exists(a) and os.path.exists(b)):
        return os.path.exists(a) == os.path.exists(b)
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def same_masses(route):
    """v1's code with the engine's masses of today. v1 is frozen and keeps the ones from before DE440 (engine 0.42.0);
    this check is about the code, so both sides get the same numbers."""
    r = route.fetch()
    text = r.text()
    with open(os.path.join(REPO_ROOT, "engine", "constants.js")) as f:
        masses = re.findall(r"^export const (GM_\w+_KM3_S2)\s*=\s*([\d.e+]+);", f.read(), re.M)
    for name, value in masses:
        text, n = re.subn(rf"(const {name}\s*=\s*)[\d.e+]+;", rf"\g<1>{value};", text)
        if n != 1:
            raise SystemExit(f"check_v2_parity: {name} is in v1's app.js {n} times, not once")
    route.fulfill(response=r, body=text)


def v1_page(browser, base, planet_fixes=False, flights_dir=None):
    page = browser.new_page()
    page.route("**/src/js/app.js*", same_masses)
    serve_flights_from(page, flights_dir)
    if not planet_fixes:
        # v1 loads data/bodies/planet_fixes.json itself (v1/planet-fixes); the default run
        # compares the analytic planets on both sides, so block it here.
        page.route("**/data/bodies/planet_fixes.json*", lambda r: r.abort())
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/index.html?date=1900-01-01")
    page.wait_for_function("window.__VERIFY__ && Object.keys(window.__VERIFY__.FLIGHTS_RAW).length > 50", timeout=120000)
    return page, errs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", help="comma-separated flight keys (default: all)")
    ap.add_argument("--data", default="v2/data", help="v2 data directory, relative to the repo root (default v2/data)")
    ap.add_argument("--flights-dir", help="staged flight files <key>.json that v1 reads in place of data/flights/<key>.json; "
                    "build the matching v2 data with tools/build_v2_data.py --flights-dir DIR --out SCRATCH and pass "
                    "--data SCRATCH (relative to the repo root), so a staged flight is checked without copying it into data/")
    ap.add_argument("--planet-fixes", action="store_true",
                    help="v2 and v1 both with the planet fixes loaded (v1 since v1/planet-fixes): the normal 1 km rule stands")
    ap.add_argument("--v1-analytic", action="store_true",
                    help="with --planet-fixes: keep v1 on the analytic planets (its state before v1/planet-fixes) and report how far "
                         "each flight moves, against the PLANET_FIX_* allowances")
    args = ap.parse_args()
    flights_dir = os.path.abspath(args.flights_dir) if args.flights_dir else None
    relaxed = args.planet_fixes and args.v1_analytic  # the old shift-measuring mode
    t_start = time.time()

    data_dir = os.path.join(REPO_ROOT, args.data)
    with open(os.path.join(data_dir, "manifest.json")) as f:
        index_rel = json.load(f)["index"]
    with open(os.path.join(data_dir, index_rel)) as f:
        order = json.load(f)["order"]
    if args.only:
        keep = set(args.only.split(","))
        order = [k for k in order if k in keep]

    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = []
    diverged = []
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/v2/data/manifest.json", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            # 1. v1 dates and windows (a page of its own, so its caches don't
            #    affect the measured run's call order).
            info_page, errs_a = v1_page(browser, base, args.planet_fixes and not args.v1_analytic, flights_dir)
            v1keys = info_page.evaluate("Object.keys(window.__VERIFY__.FLIGHTS_RAW)")
            if not args.only and v1keys != order:
                fails.append(f"flight order differs: v1 {len(v1keys)} keys, v2 index {len(order)}")
            info = info_page.evaluate(V1_INFO_JS, order)
            info_page.close()

            q = {"order": order, "flights": {}, "tours": {}, "orbits": {}, "gaMid": {}, "bodies": {}, "moons": {}}
            for k in order:
                a, b = info[k]["launch"], info[k]["arrival"]
                q["flights"][k] = [a + i / 39 * (b - a) for i in range(40)]
                if info[k]["tours"]:      # an audited flight may fly past on its Sun-centred path now: no planet-centred legs left
                    with open(os.path.join(REPO_ROOT, "data", "flights", k + ".json")) as f:
                        now = {l.get("primaryBody") for l in json.load(f).get("legs", []) if l.get("type") == "planetocentric"}
                    info[k]["tours"] = {P: w for P, w in info[k]["tours"].items() if P in now}
                if info[k]["tours"]:
                    q["tours"][k] = {P: interior(t0, t1, 20) for P, (t0, t1) in info[k]["tours"].items()}
                if info[k]["orbits"]:
                    q["orbits"][k] = {P: interior(t0, t1, 20) for P, (t0, t1) in info[k]["orbits"].items()}
                if info[k]["ga"]:
                    q["gaMid"][k] = info[k]["ga"]
            body_days = [round(-36525 + i * (54787 / 19)) for i in range(20)]  # 1900..2050, whole days
            planets = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]

            # 2. v2
            v2 = browser.new_page()
            v2errs = []
            v2.on("pageerror", lambda e: v2errs.append(str(e)))
            v2.goto(base + "/v2/dev/parity.html?data=" + urllib.parse.quote("/" + args.data.strip("/") + "/")
                    + ("&planetFixes=1" if args.planet_fixes else ""))
            v2.wait_for_function("window.__PARITY_READY__", timeout=60000)
            # v1 draws asteroids from data/bodies/small_body_fixes.json at every date; the
            # v2 app loads each flight's share with its path. Here both sides use the whole file.
            v2.evaluate("""async () => { const r = await fetch('/data/bodies/small_body_fixes.json');
                if (r.ok) window.__CORE__.setSmallBodyFixes(await r.json()); }""")
            small = v2.evaluate("Object.keys(window.__CORE__.SMALL_BODIES)")
            # v1 is frozen (2026-12-20): bodies added to the engine since have nothing to compare with
            with open(os.path.join(REPO_ROOT, "src", "js", "app.js")) as f:
                v1_src = f.read()
            # and it reads its own snapshot (v1/data): the same for bodies whose fixes came later (Vesta, Ceres)
            with open(os.path.join(REPO_ROOT, "data", "bodies", "small_body_fixes.json")) as f, \
                    open(os.path.join(REPO_ROOT, "v1", "data", "bodies", "small_body_fixes.json")) as g:
                later = set(json.load(f)["bodies"]) - set(json.load(g)["bodies"])
            small = [k for k in small if k not in later and re.search(r"^\s+%s: \{" % re.escape(k), v1_src, re.M)]
            for bname in planets + ["Moon", "Sun"] + small + [f"{P}_{L}" for P in planets for L in ("L1", "L2", "L4", "L5")]:
                q["bodies"][bname] = body_days
            for P in ["Jupiter", "Saturn", "Uranus", "Neptune"]:
                q["moons"][P] = [d + 0.37 for d in body_days]
            r2 = v2.evaluate("(q) => window.runParity(q)", q)

            # 3. v1, fresh page, same call order
            v1, errs_b = v1_page(browser, base, args.planet_fixes and not args.v1_analytic, flights_dir)
            r1 = v1.evaluate(V1_RUN_JS, q)
            browser.close()
        for e in errs_a + errs_b:
            fails.append(f"v1 page error: {e}")
        for e in v2errs:
            fails.append(f"v2 page error: {e}")
        fails += [f"v2: {e}" for e in r2["errors"]] + [f"v1: {e}" for e in r1["errors"]]
    finally:
        srv.terminate()
        srv.wait()

    # ------------------------------------------------------------ compare
    rows = []
    worst_all = 0.0

    def allowance(k):
        """--planet-fixes: how far a flight (or body) may move, km."""
        if k in PLANET_FIX_PATCHED_KM:
            return 1.25 * PLANET_FIX_PATCHED_KM[k]
        names = BODIES_OF.get(k) or {k.split(" ")[0].split("_")[0].capitalize().replace("Moon", "Earth")}
        return PLANET_FIX_ALLOW_FACTOR * max([PLANET_FIX_MAX_KM.get(n, 0) for n in names] + [PLANET_FIX_MAX_KM["Earth"]])

    BODIES_OF = {}
    for k in order:
        BODIES_OF[k] = set(info[k].get("bodies") or [])

    def cmp_pos(label, k, a, b, tol=POS_TOL_KM):
        """-> (max km, compared, nulls ok); records failures."""
        if relaxed:
            tol = allowance(k)
        worst, n = 0.0, 0
        for i, (x, y) in enumerate(zip(a, b)):
            if x is None or y is None:
                if (x is None) != (y is None):
                    fails.append(f"{k} {label}[{i}]: v1 {'null' if y is None else 'pos'}, v2 {'null' if x is None else 'pos'}")
                continue
            d = dist_km(x[:3], y[:3])
            n += 1
            worst = max(worst, d)
            if len(x) > 3 and not relaxed:  # velocity too
                for c in range(3, 6):
                    if rel(x[c], y[c]) > REL_TOL and abs(x[c] - y[c]) * AU_KM > 1e-9:
                        fails.append(f"{k} {label}[{i}] velocity rel {rel(x[c], y[c]):.2e}")
                        break
        if worst > tol:
            fails.append(f"{k} {label}: max {worst:.3f} km")
        return worst, n

    for k in order:
        f2, f1 = r2["flights"].get(k), r1["flights"].get(k)
        row = {"key": k, "path": 0.0, "pathN": 0, "stay": 0, "full": 0.0, "fullN": 0, "planeto": 0.0, "planetoN": 0}
        if f2 and f1:
            po = [None if x == "stay" else x for x in f2["pathOnly"]]
            row["stay"] = sum(1 for x in f2["pathOnly"] if x == "stay")
            mask = [x != "stay" for x in f2["pathOnly"]]
            row["path"], row["pathN"] = cmp_pos("path-only", k, [x for x, m in zip(po, mask) if m], [y for y, m in zip(f1, mask) if m])
            row["full"], row["fullN"] = cmp_pos("full", k, f2["full"], f1)
        for kind in ("tours", "orbits"):
            for P, a in (r2[kind].get(k) or {}).items():
                w, n = cmp_pos(f"{kind[:-1]} {P} (planet-centred km)", k, [None if v is None else [c / AU_KM for c in v] for v in a],
                               [None if v is None else [c / AU_KM for c in v] for v in r1[kind][k][P]])
                row["planeto"] = max(row["planeto"], w)
                row["planetoN"] += n
        # (d) GA
        # Engine 0.6.0 accepts single-pass refits of rejected flyby legs
        # (gravityAssist.js): where v1 has no value and v2 has one, for
        # these flights only, that's the intended divergence, not a
        # failure. Positions are still compared exactly.
        known = k in DIVERGE_0_6_0 or relaxed
        g2, g1 = r2["ga"].get(k), r1["ga"].get(k)
        if g1 or g2:
            if not g1 or not g2 or len(g1) != len(g2):
                fails.append(f"{k} GA events: v1 {len(g1 or [])}, v2 {len(g2 or [])}")
            else:
                for e2, e1 in zip(g2, g1):
                    for fld in ("speedInKmS", "speedOutKmS", "eHyp", "rPeriKm"):
                        if known and e1[fld] is None and e2[fld] is not None:
                            diverged.append(f"{k} GA leg {e1['legIndex']} {fld}: v2 {e2[fld]:.3f}")
                            continue
                        if relaxed:
                            continue  # flyby speeds change with the planets; counts and bodies still compared
                        if rel(e2[fld], e1[fld]) > REL_TOL:
                            fails.append(f"{k} GA leg {e1['legIndex']} {fld}: v1 {e1[fld]} v2 {e2[fld]}")
                    if e2["legIndex"] != e1["legIndex"] or e2["body"] != e1["body"]:
                        fails.append(f"{k} GA event mismatch {e1['legIndex']}/{e1['body']} vs {e2['legIndex']}/{e2['body']}")
                    if not relaxed and ((e1["soi"] is None) != (e2["soi"] is None) or (e1["soi"] and max(abs(a - b) for a, b in zip(e1["soi"], e2["soi"])) > 1e-9)):
                        fails.append(f"{k} GA leg {e1['legIndex']} SOI window differs")
            if not relaxed and json.dumps(r2["frames"].get(k, [])) != json.dumps(r1["frameRef"].get(k, [])):
                fails.append(f"{k} hodograph frame options differ: v2 {r2['frames'].get(k)} v1 {r1['frameRef'].get(k)}")
            row["ga"] = len(g1 or [])
        # orbit elements
        for i, (o2, o1) in enumerate(zip(r2["orbitEls"].get(k) or [], r1["orbitEls"].get(k) or [])):
            if known and o1 is None and o2 is not None:
                diverged.append(f"{k} current orbit [{i}]")
                continue
            if (o2 is None) != (o1 is None):
                fails.append(f"{k} current orbit [{i}]: v1 {o1 and o1['legType']} v2 {o2 and o2['legType']}")
                continue
            if o1 is None:
                continue
            if o1["legType"] != o2["legType"] or o1["legLabel"] != o2["legLabel"]:
                fails.append(f"{k} current orbit [{i}] label: {o1['legLabel']} vs {o2['legLabel']}")
            for fld in (() if relaxed else ("a", "e", "i", "Om", "w", "M0", "epochDays")):
                x, y = o1["el"].get(fld), o2["el"].get(fld)
                if x is None and y is None:
                    continue
                if rel(x, y) > REL_TOL and abs(x - y) > 1e-12:
                    fails.append(f"{k} current orbit [{i}] {fld}: rel {rel(x, y):.2e} (v1 {x!r}, |d| {abs(x - y):.2e})")
                    break
        # (e) derived / dates / span / colour
        dv, af, iv = r2["derivedIndex"].get(k), r2["after"].get(k), info[k]
        if not dv:
            fails.append(f"{k}: index has no derived")
        else:
            for src, d in (("index derived", dv), ("loaded core", af)):
                if not d:
                    fails.append(f"{k}: no {src}")
                    continue
                if d["launchDays"] != iv["launch"] or d["arrivalDays"] != iv["arrival"]:
                    fails.append(f"{k} {src} dates {d['launchDays']}..{d['arrivalDays']} vs v1 {iv['launch']}..{iv['arrival']}")
                if d["span"] != iv["span"]:
                    fails.append(f"{k} {src} span {d['span']} vs v1 {iv['span']}")
            color = r2["palette"][dv["colorIndex"]]
            if color != iv["color"] or (af and af["color"] != iv["color"]):
                fails.append(f"{k} colour {color} vs v1 {iv['color']}")
        worst_all = max(worst_all, row["path"], row["full"], row["planeto"])
        rows.append(row)

    body_worst = {}
    with open(os.path.join(REPO_ROOT, "data", "bodies", "small_body_fixes.json")) as f:
        small_body_fixes = json.load(f)["bodies"]
    for b, a in r2["bodies"].items():
        body_worst[b] = cmp_pos("body", b, a, r1["bodies"].get(b, []),
                                tol=SMALL_BODY_TOL_KM if b in small_body_fixes else POS_TOL_KM)[0]
    for P, moons in r2["moons"].items():
        for m, (a, c) in enumerate(zip(moons, r1["moons"][P])):
            body_worst[f"{P} moon {m}"] = cmp_pos("moon", f"{P} moon {m}", a, c)[0]

    print(f"{'flight':<22}{'path km':>10}{'n':>4}{'stay':>5}{'full km':>10}{'n':>4}{'planet km':>11}{'n':>5}{'GA':>4}")
    for r in rows:
        print(f"{r['key']:<22}{r['path']:>10.3g}{r['pathN']:>4}{r['stay']:>5}{r['full']:>10.3g}{r['fullN']:>4}"
              f"{r['planeto']:>11.3g}{r['planetoN']:>5}{r.get('ga', ''):>4}")
    worst5 = sorted(rows, key=lambda r: -max(r["path"], r["full"], r["planeto"]))[:5]
    print("\nworst flights: " + ", ".join(f"{r['key']} {max(r['path'], r['full'], r['planeto']):.3g} km" for r in worst5))
    if diverged:
        print(f"known engine-0.6.0 divergences (v1 none, v2 value): {len(diverged)}; e.g. {diverged[0]}; {diverged[-1]}")
    print(f"bodies: {len(body_worst)} compared, max {max(body_worst.values()):.3g} km")
    n_ga = sum(len(v) for v in r1["ga"].values())
    n_fr = sum(len(v) for v in r1["frameRef"].values())
    n_el = sum(1 for v in r1["orbitEls"].values() for o in v if o)
    print(f"gravity assists: {n_ga} events (speeds, SOI windows), {n_fr} hodograph frame-option checks; "
          f"{n_el} current-orbit element sets; derived/dates/span/colour for {len(rows)} flights")
    print(f"flights: {len(rows)}, positions {sum(r['pathN'] + r['fullN'] for r in rows)}, "
          f"planet-centred {sum(r['planetoN'] for r in rows)}, stay dates skipped {sum(r['stay'] for r in rows)}, "
          f"max {worst_all:.3g} km; {time.time() - t_start:.0f} s")
    # v1 is a deprecated prototype frozen on its own data snapshot (v1/data/, 2026-12-20). A flight
    # whose data/flights file has changed since that snapshot (e.g. an audited flight with coast legs,
    # which v1 can't draw) can't match v1: its differences are reported, not failed. Colours are
    # allotted from every flight's span, so a changed span can move other flights' colours too:
    # colour differences are reported, not failed, while any flight has changed.
    if not flights_dir:
        changed = sorted(r["key"] for r in rows if not same_as_v1_snapshot(r["key"]))
        if changed:
            noted = [f_ for f_ in fails if f_.split(" ", 1)[0].rstrip(":") in changed or " colour " in f_]
            fails = [f_ for f_ in fails if f_ not in noted]
            print(f"\nchanged since the v1 snapshot (v1/data/flights): {', '.join(changed)}; "
                  f"{len(noted)} difference(s) reported, not failed:")
            for f_ in noted[:40]:
                print("  " + f_)
            if len(noted) > 40:
                print(f"  ... and {len(noted) - 40} more")
    if fails:
        print(f"\n{len(fails)} FAILURE(S):")
        for f_ in fails[:200]:
            print("  " + f_)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
