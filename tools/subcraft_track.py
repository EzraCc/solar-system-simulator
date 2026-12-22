#!/usr/bin/env python3
"""A CALCULATED track for a sub-craft from its separation state: the engine's
n-body physics (engine/nbody.js, RKF 7(8), run headless in Chromium) from
`craft[<key>].separation.state`, optionally compared with a planned
trajectory in an SPK file, cut where it leaves that plan by more than our
bound, and fitted to orbit phases (`craft[<key>].planetOrbit`, flagged
`calculated: true`) that the engine draws (engine 0.22.0).

Written for BepiColombo's Mio (user, 2026-12-20: a track calculated from the
real separation state, compared with JAXA's planned orbit, labelled
calculated, not data). General for any sub-craft whose separation state is
centred on a planet with a known J2 (PLANET_SHAPE below; Mercury today).

Physics: the Sun (star, with its 1PN term) and the eight planets as massive
bodies from the engine's analytic elements at the separation time; the
centre planet's own GM (DE440, as Horizons uses) and its J2 about a fixed
spin axis (zonal; the pole moves ~0.003 deg a century, nothing over months);
the craft's radiation pressure as a sphere (cr x area / mass, assumed unless
the craft entry says) with the centre planet's shadow. Not modelled: the
planet's C22 and higher terms (Mercury's C22 = 8.1e-6, a sixth of J2), the
planet's albedo and thermal glow, and the push the separation itself gives
(unpublished for Mio: JAXA's Spin Ejection Device spins it up and releases
it). Variants (no J2, no light, a 0.1 m/s along-track push) are run too, so
the record says what each term moves.

Comparison with the plan (SPK type 13, tools/spk_type13.py; the plan's own
frame is J2000 equatorial and is turned to ecliptic J2000): at each sample,
the plan time whose position is nearest the track (Newton on the distance,
from the previous one) gives the timing offset; its change since the start
is the timing drift and the distance there is the shape miss. Stop rule
(the small-body rule, "model only until the error passes our own limit,
then stop"): the first sample where the drift passes --bound-timing-s
(60 s, docs/fit-reports/audit-bounds.md §4 "event" beta) or the miss passes
--bound-shape-km (1,000 km), or --days.

    tools/.venv/bin/python tools/subcraft_track.py staging/bepicolombo/bepicolombo.json mio \\
        --compare-spk staging/bepicolombo/kernels/bc_mmo_jlp_20261209_20271210_v01.bsp --spk-target -68 \\
        --days 60 --out staging/bepicolombo/mio-track.json --flight-out staging/bepicolombo/bepicolombo-mio.json

Writes --out (the run, the variants, the comparison, the fitted phases'
errors) and, with --flight-out, the flight file with the sub-craft's
planetOrbit and track fields set (an existing --flight-out is the base).
"""

import argparse
import datetime as dt
import json
import math
import os
import socket
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_orbit_phases as bop  # noqa: E402  (lm, osculating: the phase model the engine draws)
from spk_type13 import SPK, equatorial_to_ecliptic, OBLIQUITY_J2000_DEG  # noqa: E402

TT_MINUS_UTC_S = 69.184     # 2017-2026 (37 leap seconds); TDB - TT < 2 ms, ignored
# Centre planets: DE440 GM (km^3/s^2, as Horizons and tools/build_orbit_phases.py use),
# J2 unnormalised with its reference radius, spin axis at J2000 (RA, Dec, deg),
# mean radius (shadow, altitudes), NAIF id, source.
PLANET_SHAPE = {
    "Mercury": {"gm": 22031.868551, "J2": 5.033e-5, "R": 2440.0, "pole": (281.00975, 61.41828), "radius": 2439.4, "naif": 199,
                "source": "GM: DE440 (Park et al. 2021); J2 (C2,0 = -5.033e-5 unnormalised, R 2440 km) and spin axis: "
                          "Verma & Margot 2016, JGR Planets 121, 1627, doi:10.1002/2016JE005037; mean radius 2439.4 km (IAU)"},
}

JS = """async (a) => {
  const core = await import('/engine/index.js');
  const nb = await import('/engine/nbody.js');
  const { PLANET_PERTURBERS } = await import('/engine/smallbodyfixes.js');
  const K = core.AU_KM, kms = 86400 / K;
  const T0 = core.daysSinceJ2000(core.parseFlightDate(a.t0));
  const gmC = a.gm * 86400 * 86400 / (K * K * K);
  const st = (n) => core.computeStateVectorAnalytic(core.PLANET_ELEMENTS[n], T0);
  const out = {};
  for (const v of a.variants) {
    const bodies = PLANET_PERTURBERS.map(([n, gm]) => {
      const s = st(n);
      const b = { name: n, gm: n === a.centre ? gmC : gm, pos: s.pos, vel: s.vel };
      if (n === a.centre) {
        b.radius = a.radiusKm / K;
        if (v.j2) b.zonal = { R: a.R / K, J: [a.J2], pole: a.pole };
      }
      return b;
    });
    const c = st(a.centre);
    const push = v.pushMs ? v.pushMs / 1000 : 0, vn = Math.hypot(...a.velKms);
    const p = { name: 'craft', pos: c.pos.map((q, j) => q + a.posKm[j] / K),
                vel: c.vel.map((q, j) => q + (a.velKms[j] + push * a.velKms[j] / vn) * kms) };
    if (v.srp && a.srp) p.srp = { cr: a.srp.cr, areaM2: a.srp.areaM2, massKg: a.srp.massKg, shadow: [a.centre] };
    let s = nb.makeSystem({ star: { name: 'Sun', gm: core.GM_SUN_AU3_DAY2 }, bodies, particles: [p], epoch: T0 });
    const n = Math.round(a.days * 1440 / a.stepMin), rows = [];
    const rel = () => { const q = nb.bodyState(s, 'craft', a.centre); return [s.t, ...q.pos.map((x) => x * K), ...q.vel.map((x) => x / kms)]; };
    rows.push(rel());
    let steps = 0;
    for (let k = 1; k <= n; k++) {
      s = nb.integrate(s, T0 + k * a.stepMin / 1440, { method: 'rkf78', tol: a.tol, relativity: true });
      steps += s.stats ? s.stats.steps : 0;
      rows.push(rel());
    }
    out[v.name] = { rows, steps };
  }
  out.engine = (await (await fetch('/engine/VERSION')).text()).trim();
  return out;
}"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_engine(payload):
    from playwright.sync_api import sync_playwright
    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            page.set_default_timeout(0)
            page.goto(f"http://127.0.0.1:{port}/engine/README.md")
            r = page.evaluate(JS, payload)
            b.close()
        return r
    finally:
        srv.terminate()
        srv.wait(timeout=5)


def pole_ecliptic(ra, dec):
    ra, dec = math.radians(ra), math.radians(dec)
    return equatorial_to_ecliptic([math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)])


def iso_days(t):
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=t)).strftime("%Y-%m-%dT%H:%M:%SZ")


def days_of(s):
    return (dt.datetime.fromisoformat(s.replace("Z", "")) - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400


def elements(r, v, gm, radius):
    a, e, i, Om, w, M = bop.osculating(np.array(r), np.array(v), gm)
    return {"aKm": a, "e": e, "iDeg": i, "OmDeg": Om, "wDeg": w, "MDeg": M, "periKm": a * (1 - e) - radius,
            "apoKm": a * (1 + e) - radius, "periodH": 2 * math.pi * math.sqrt(a ** 3 / gm) / 3600}


class Plan:
    def __init__(self, path, target, centre):
        self.spk, self.target, self.centre = SPK(path), target, centre
        self.cov = self.spk.coverage(target, centre)

    def at(self, t_utc_days):
        """Plan state (ecliptic J2000, km, km/s) at engine UTC days; None outside the file."""
        et = t_utc_days * 86400 + TT_MINUS_UTC_S
        if not self.cov or not (self.cov[0] <= et <= self.cov[1]):
            return None
        p, v = self.spk.state(self.target, self.centre, et)
        return equatorial_to_ecliptic(p), equatorial_to_ecliptic(v)

    def nearest(self, x, t_guess):
        """Plan time (UTC days) nearest the position x, by Newton from t_guess."""
        t = t_guess
        for _ in range(8):
            s = self.at(t)
            if s is None:
                return None, None
            p, v = np.array(s[0]), np.array(s[1])
            d = p - x
            dt_s = -float(d @ v) / float(v @ v)
            t += dt_s / 86400
            if abs(dt_s) < 1e-3:
                break
        s = self.at(t)
        return (t, float(np.linalg.norm(np.array(s[0]) - x))) if s else (None, None)


def compare(rows, plan, gm, radius, every):
    """Timing offset and shape miss of the track against the plan, every `every` samples."""
    out = []
    t0, x0 = rows[0][0], np.array(rows[0][1:4])
    # first guess: the plan time nearest the start, searched over one orbit
    P = elements(rows[0][1:4], rows[0][4:7], gm, radius)["periodH"] / 24
    cand = [(plan.nearest(x0, t0 + k * P / 48)) for k in range(-48, 49)]
    cand = [c for c in cand if c[0] is not None]
    best = min(c[1] for c in cand)
    # the same point recurs every orbit: take the smallest offset among the near-equal minima
    guess = min((c for c in cand if c[1] <= best + 50), key=lambda c: abs(c[0] - t0))[0]
    for k in range(0, len(rows), every):
        t, x = rows[k][0], np.array(rows[k][1:4])
        tp, miss = plan.nearest(x, t + (guess - t0) if not out else t + out[-1]["offsetS"] / 86400)
        if tp is None:
            break
        same = plan.at(t)
        out.append({"t": t, "offsetS": (tp - t) * 86400, "missKm": miss,
                    "sameTimeKm": float(np.linalg.norm(np.array(same[0]) - x)) if same else None})
    for o in out:
        o["driftS"] = o["offsetS"] - out[0]["offsetS"]
    return out


def fit_phases(rows, t_end, gm, tol_km, window_days, min_days):
    t = np.array([r[0] for r in rows if r[0] <= t_end + 1e-9])
    X = np.array([r[1:4] for r in rows if r[0] <= t_end + 1e-9])
    V = np.array([r[4:7] for r in rows if r[0] <= t_end + 1e-9])
    phases, worst, i0 = [], 0.0, 0
    while i0 < len(t) - 1:
        w = min(window_days, t[-1] - t[i0])
        while True:
            sel = (t >= t[i0] - 1e-9) & (t <= t[i0] + w + 1e-9)
            tt, pos = t[sel] - t[i0], X[sel]
            a, e, i, Om, wd, M = bop.osculating(X[i0], V[i0], gm)
            P = 2 * math.pi * math.sqrt(a ** 3 / gm) / 86400
            p = [a, e, i, Om, 0.0, wd, 0.0, M, 360 / P]
            for span in (min(w, 4 * P), w):
                s2 = tt <= span + 1e-9
                p, err = bop.lm(tt[s2], pos[s2], p)
            p, err = bop.lm(tt, pos, p)
            if err.max() <= tol_km or w <= min_days:
                break
            w = max(min_days, w / 2)
        a, e, i, Om0, Omr, w0, wr, M0, n = p
        phases.append({
            "start": iso_days(t[i0]), "end": iso_days(t[i0] + w), "epochDays": round(float(t[i0]), 8),
            "elements": {"aKm": round(a, 2), "e": round(min(max(e, 0), 0.999), 6), "iDeg": round(i, 4),
                         "OmDeg0": round(Om0 % 360, 4), "wDeg0": round(w0 % 360, 4), "M0Deg": round(M0 % 360, 4),
                         "periodSiderealDays": float(f"{360 / n:.10g}"),
                         "nodalPeriodDays": float(f"{360 / Omr:.6g}") if abs(Omr) > 1e-9 else 0,
                         "apsidalPeriodDays": float(f"{360 / wr:.6g}") if abs(wr) > 1e-9 else 0}})
        worst = max(worst, float(err.max()))
        i0 = int(np.searchsorted(t, t[i0] + w - 1e-9))
        if i0 >= len(t) - 1:
            break
    return phases, worst


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("flight_file")
    ap.add_argument("craft")
    ap.add_argument("--days", type=float, default=60)
    ap.add_argument("--step-min", type=float, default=2)
    ap.add_argument("--tol", type=float, default=1e-13)
    ap.add_argument("--compare-spk")
    ap.add_argument("--spk-target", type=int)
    ap.add_argument("--bound-timing-s", type=float, default=60)
    ap.add_argument("--bound-shape-km", type=float, default=1000)
    ap.add_argument("--area-m2", type=float, help="radiation-pressure area (assumed if not in the craft entry)")
    ap.add_argument("--cr", type=float, default=1.3)
    ap.add_argument("--fit-tol-km", type=float, default=10)
    ap.add_argument("--fit-window-days", type=float, default=2)
    ap.add_argument("--out")
    ap.add_argument("--flight-out")
    args = ap.parse_args()

    raw = json.load(open(args.flight_file, encoding="utf-8"))
    craft = next(c for c in raw["craft"] if c["key"] == args.craft)
    st = craft["separation"]["state"]
    centre = st["centre"]
    sh = PLANET_SHAPE[centre]
    if "ecliptic" not in st.get("frame", "").lower():
        raise SystemExit("subcraft_track: the separation state must be ecliptic J2000")
    mass = craft.get("massKg", {}).get("launch")
    srp = {"cr": args.cr, "areaM2": args.area_m2, "massKg": mass} if args.area_m2 and mass else None
    variants = [{"name": "full", "j2": True, "srp": True},
                {"name": "noJ2", "j2": False, "srp": True},
                {"name": "noLight", "j2": True, "srp": False},
                {"name": "push0.1", "j2": True, "srp": True, "pushMs": 0.1}]
    payload = {"t0": st["t"], "posKm": st["posKm"], "velKms": st["velKms"], "centre": centre, "gm": sh["gm"],
               "J2": sh["J2"], "R": sh["R"], "radiusKm": sh["radius"], "pole": pole_ecliptic(*sh["pole"]),
               "srp": srp, "days": args.days, "stepMin": args.step_min, "tol": args.tol, "variants": variants}
    t_start = time.time()
    res = run_engine(payload)
    rows = res["full"]["rows"]
    print(f"engine {res['engine']}: {len(rows)} samples over {args.days:g} days, {res['full']['steps']} steps "
          f"({time.time() - t_start:.0f} s for {len(variants)} runs)")
    gm, R = sh["gm"], sh["radius"]
    report = {"tool": "tools/subcraft_track.py", "engine": res["engine"], "flight": raw["key"], "craft": args.craft,
              "kind": "calculated", "from": {"state": st, "note": "the recorded separation state; the separation push is unpublished and not added"},
              "physics": {"centre": centre, "gmKm3S2": gm, "J2": sh["J2"], "J2RefKm": sh["R"], "poleRaDecJ2000": sh["pole"],
                          "shapeSource": sh["source"], "planets": "Sun (1PN) + 8 planets, engine analytic elements at the separation",
                          "light": (dict(srp, assumed=True, shadow=centre) if srp else None),
                          "notModelled": "C22 and higher terms, planetary albedo and infrared, the separation push",
                          "integrator": f"RKF 7(8), tol {args.tol:g}, samples every {args.step_min:g} min"},
              "variants": {}}
    full = np.array(rows)
    for v in variants[1:]:
        o = np.array(res[v["name"]]["rows"])
        d = np.linalg.norm(o[:, 1:4] - full[:, 1:4], axis=1)
        marks = {}
        for dd in (1, 7, 30, args.days):
            k = min(len(d) - 1, int(round(dd * 1440 / args.step_min)))
            marks[f"{dd:g}d"] = round(float(d[k]), 2)
        report["variants"][v["name"]] = {"diffFromFullKm": marks, "maxKm": round(float(d.max()), 2)}
        print(f"  {v['name']:8s} vs full: " + ", ".join(f"{k} {x:,.2f} km" for k, x in marks.items()))
    el0 = elements(rows[0][1:4], rows[0][4:7], gm, R)
    report["elementsAtStart"] = {k: round(x, 4) for k, x in el0.items()}
    t_end = rows[-1][0]
    stop_reason = f"--days {args.days:g}"
    if args.compare_spk:
        plan = Plan(args.compare_spk, args.spk_target, sh["naif"])
        every = max(1, int(round(30 / args.step_min)))
        cmp_ = compare(rows, plan, gm, R, every)
        stop = next((c for c in cmp_ if abs(c["driftS"]) > args.bound_timing_s or c["missKm"] > args.bound_shape_km), None)
        if stop:
            t_end = stop["t"]
            stop_reason = (f"timing drift {stop['driftS']:+.1f} s > {args.bound_timing_s:g} s" if abs(stop["driftS"]) > args.bound_timing_s
                           else f"shape miss {stop['missKm']:,.1f} km > {args.bound_shape_km:g} km")
        # plan elements at the plan's first epoch, and both at matched phase
        cov0 = plan.cov[0] / 86400 - TT_MINUS_UTC_S / 86400
        p0 = plan.at(cov0)
        k0 = int(np.argmin([abs(r[0] - cov0) for r in rows]))
        first = cmp_[0]
        pm = plan.at(rows[0][0] + first["offsetS"] / 86400) if plan.at(rows[0][0] + first["offsetS"] / 86400) else None

        def el_round(e):
            return {k: round(x, 4) for k, x in e.items()}
        rep = {"file": os.path.basename(args.compare_spk), "target": args.spk_target, "centre": sh["naif"],
               "frame": f"J2000 equatorial in the file, turned to ecliptic J2000 (obliquity {OBLIQUITY_J2000_DEG * 3600:.3f} arcsec)",
               "planFirstEpochUTC": iso_days(cov0),
               "planElementsAtFirstEpoch": el_round(elements(p0[0], p0[1], gm, R)),
               "trackElementsAtThatTime": el_round(elements(rows[k0][1:4], rows[k0][4:7], gm, R)),
               "startOffsetS": round(first["offsetS"], 1), "startMissKm": round(first["missKm"], 2),
               "startSameTimeKm": round(first["sameTimeKm"], 1) if first["sameTimeKm"] else None,
               "startVelDiffMatchedMs": round(1000 * float(np.linalg.norm(np.array(pm[1]) - np.array(rows[0][4:7]))), 3) if pm else None,
               "bound": {"timingS": args.bound_timing_s, "shapeKm": args.bound_shape_km},
               "stop": {"t": iso_days(t_end), "reason": stop_reason, "afterDays": round(t_end - rows[0][0], 3)},
               "series": [{"t": iso_days(c["t"]), "offsetS": round(c["offsetS"], 2), "driftS": round(c["driftS"], 2),
                           "missKm": round(c["missKm"], 2)} for c in cmp_[::4]]}
        # element comparison at matched phase, daily
        daily = []
        for c in cmp_[::48]:
            k = int(round((c["t"] - rows[0][0]) * 1440 / args.step_min))
            pp = plan.at(c["t"] + c["offsetS"] / 86400)
            et, ep = elements(rows[k][1:4], rows[k][4:7], gm, R), elements(pp[0], pp[1], gm, R)
            daily.append({"t": iso_days(c["t"]), "track": el_round(et), "plan": el_round(ep), "driftS": round(c["driftS"], 2), "missKm": round(c["missKm"], 2)})
        rep["dailyMatchedPhase"] = daily
        report["comparison"] = rep
        print(f"  plan {rep['file']}: starts {rep['planFirstEpochUTC']}, offset {rep['startOffsetS']:+.0f} s, matched miss "
              f"{rep['startMissKm']:.1f} km / {rep['startVelDiffMatchedMs']} m/s, same-time {rep['startSameTimeKm']} km")
        for c in cmp_[::48 * 5]:
            print(f"    {iso_days(c['t'])[:16]}  drift {c['driftS']:+8.2f} s  miss {c['missKm']:8.2f} km")
        print(f"  stop: {iso_days(t_end)} ({stop_reason}), {t_end - rows[0][0]:.2f} days")
    phases, worst = fit_phases(rows, t_end, gm, args.fit_tol_km, args.fit_window_days, 0.25)
    report["phases"] = {"n": len(phases), "worstFitKm": round(worst, 2), "tolKm": args.fit_tol_km, "end": iso_days(t_end),
                        "stopReason": stop_reason}
    print(f"  {len(phases)} phases to {iso_days(t_end)}, worst fit {worst:.2f} km")
    if args.out:
        json.dump(report, open(args.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print("wrote", args.out)
    if args.flight_out:
        base = json.load(open(args.flight_out, encoding="utf-8")) if os.path.exists(args.flight_out) else raw
        c = next(x for x in base["craft"] if x["key"] == args.craft)
        c["planetOrbit"] = {
            "primaryBody": centre, "timeScale": "UTC", "calculated": True,
            "_comment": (f"CALCULATED, not data: {args.craft} integrated by tools/subcraft_track.py (engine {res['engine']}) from "
                         f"craft[{args.craft}].separation.state ({st['t']}), Sun + 8 planets, {centre} J2, light as a sphere (assumed area); "
                         f"the separation push is unpublished and not added. Cut at {iso_days(t_end)} ({stop_reason} against "
                         f"{os.path.basename(args.compare_spk) if args.compare_spk else 'no plan'}). {len(phases)} phases, worst fit "
                         f"{worst:.1f} km against the integration."),
            "phases": phases}
        c["track"] = "planetOrbit (calculated)"
        json.dump(base, open(args.flight_out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        open(args.flight_out, "a").write("\n")
        print("wrote", args.flight_out)


if __name__ == "__main__":
    main()
