#!/usr/bin/env python3
"""W1: whole-trajectory arc fit of a spacecraft against JPL Horizons
(docs/v2-port-plan.md "Waypoint policy"; docs/flight-audit-checklist.md §3).

Waypoints are evidence, not truth. Instead of checking each waypoint
against the leg before it, this fits **coasting arcs** of the engine's
n-body physics to many dense Horizons samples at once and reads the
breaks between arcs:

- **burn**: two arcs fit cleanly on either side of one time. Gives the
  time (to the sample spacing) and the delta-v.
- **missing physics**: the arc's own residuals were already growing
  smoothly before it broke, and the delta-v across the break is small:
  a force the model leaves out (solar radiation pressure, a body not
  modelled, thrusting).
- **anomalous point**: one or two samples off while the samples on both
  sides fit the same arc. Flagged, never corrected.

## Physics

engine/nbody.js (RKF 7(8), tol 1e-12), run headless in Chromium (one page
for the whole run). Each arc is its own n-body problem: the Sun, Mercury,
Venus, Earth and the Moon apart, the Mars..Pluto system barycentres, all
from Horizons states (barycentric, ecliptic J2000, TDB) at the arc's first
sample, with DE440 GMs, the Sun's 1PN term and Earth's J2-J5 (constants
from tools/check_nbody_horizons.py). The craft is a massless particle.

With `--srp` the fit also solves for one solar-radiation-pressure
coefficient per arc with the engine's own term (engine 0.16.0, particle
`srp: {beta}`: an outward beta * GM_sun / r^2, the "cannonball" model).

## Fit

Unknowns: the craft's state at the arc's first sample (and beta with
--srp). Residuals: position differences at every sample in the arc, km.
Levenberg-Marquardt with a central-difference Jacobian (the perturbed
starts ride along as extra particles in the same integration, so one
engine call gives the whole Jacobian) and a soft-L1 robust loss, so one
bad sample can't drag the arc. An arc grows from its first sample by a
growing step while every sample stays within the bound, then the last
good end is found by bisection.

The bound for "this arc fits" is the --rel bound times the craft's
distance from the Sun (default 1e-5, the §7.1 relPos bound), with a
--floor-km floor. Which bound to use is what the §0 calibration decides
(docs/fit-reports/audit-bounds.md).

## Horizons

Craft and bodies: daily vector tables, centre 500@0, ecliptic, TDB, AU and
AU/day. Responses are archived in sources/horizons/arc_fit/ (git-ignored;
tools/source_store.py) and not fetched again. The craft header (revision,
fit-to-tracking line, kernel table) goes into the output: it is the
quality tier of the samples.

## Usage

    tools/.venv/bin/python tools/arc_fit.py lucy --start 2021-10-17 --stop 2026-12-01
    tools/.venv/bin/python tools/arc_fit.py lucy --srp --json staging/lucy/arcs.json
    tools/.venv/bin/python tools/arc_fit.py lucy --rel 3e-6 --floor-km 100

Report only: nothing under data/ is written.
"""
import argparse
import contextlib
import datetime as dt
import json
import math
import os
import re
import socket
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fit_horizons_path as h1  # noqa: E402  (hz_get: cache + back-off; parse_header)
from source_store import horizons_dir  # noqa: E402
from check_nbody_horizons import GM, KM3S2, EARTH_RE_KM, EARTH_J, EARTH_POLE  # noqa: E402

h1.CACHE = horizons_dir("arc_fit")
AU_KM = 149597870.7
DAY = 86400.0
J2000_JD = 2451545.0
KMS_TO_AUD = DAY / AU_KM

# Bodies of the craft model, Horizons ids (barycentres for Mars..Pluto).
BODIES = [("Mercury", "1"), ("Venus", "2"), ("Earth", "399"), ("Moon", "301"), ("Mars", "4"),
          ("Jupiter", "5"), ("Saturn", "6"), ("Uranus", "7"), ("Neptune", "8"), ("Pluto", "9")]
GM_AU = {k: v / KM3S2 for k, v in GM.items()}          # AU^3/day^2
IDS = json.load(open(os.path.join(HERE, "horizons_ids.json")))


# ------------------------------------------------------------------ Horizons
def vectors(target, start, stop, step="1 d", header=False, centre="500@0"):
    """States (TDB) from Horizons: (jd, pos AU [n,3], vel AU/d [n,3]) and the
    response text if header. Clipped to the target's coverage."""
    params = {"COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'{centre}'",
              "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D",
              "CSV_FORMAT": "YES", "OBJ_DATA": "YES", "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'",
              "STEP_SIZE": f"'{step}'"}
    text = h1.hz_get(params)
    if "$$SOE" not in text:
        pr = re.search(r"prior to A\.D\. (\d{4}-[A-Z]{3}-\d{2}) ", text)
        af = re.search(r"after A\.D\. (\d{4}-[A-Z]{3}-\d{2}) ", text)
        if pr:
            d = dt.datetime.strptime(pr.group(1).title(), "%Y-%b-%d") + dt.timedelta(days=1)
            return vectors(target, d.strftime("%Y-%m-%d"), stop, step, header, centre)
        if af:
            d = dt.datetime.strptime(af.group(1).title(), "%Y-%b-%d") - dt.timedelta(days=1)
            return vectors(target, start, d.strftime("%Y-%m-%d"), step, header, centre)
        raise h1.HorizonsUnavailable(f"no vectors for {target}:\n{text[-600:]}")
    jd, pos, vel = [], [], []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        st = [float(v) for v in p[2:8]]
        if not any(st):
            continue                     # a coverage hole (all-zero row)
        jd.append(float(p[0])); pos.append(st[:3]); vel.append(st[3:])
    out = (np.array(jd), np.array(pos), np.array(vel))
    return out + (text,) if header else out


def craft_header(text):
    hd = h1.parse_header(text)
    kern = []
    for m in re.finditer(r"^\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{2} \d{2}:\d{2})\s+(?:to\s+)?"
                         r"(\d{4}-[A-Z][a-z]{2}-\d{2} \d{2}:\d{2})\s*$", text.split("$$SOE")[0], re.M):
        kern.append({"name": m.group(1), "start": m.group(2), "stop": m.group(3)})
    hd["kernels"] = kern
    if hd.get("fitLine"):   # parse_header's match can run on into the kernel table
        hd["fitLine"] = re.split(r"\s+Name\s+Start|\s+\*{5}", hd["fitLine"])[0].strip()
    return hd


def jd_iso(jd):
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)).strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ engine
PROP_JS = r"""
async (a) => {
  const nb = await import('/engine/nbody.js');
  const sys = nb.makeSystem({
    star: {name: 'Sun', gm: a.sunGm, pos: a.sun[0], vel: a.sun[1]},
    bodies: a.bodies.map((b) => ({name: b.name, gm: b.gm, pos: b.pos, vel: b.vel,
      ...(b.zonal ? {zonal: b.zonal} : {})})),
    particles: a.parts.map((p, k) => ({name: 'p' + k, pos: p.pos, vel: p.vel,
      ...(p.beta ? {srp: {beta: p.beta}} : {})})),
    epoch: a.t0, frame: 'barycentric'});
  const nM = sys.nMassive;
  const pos = [], vel0 = [];
  let s = sys;
  for (const t of a.times) {
    if (t !== s.t) s = nb.integrate(s, t, {tol: a.tol, relativity: true});
    const row = [];
    for (let k = 0; k < a.parts.length; k++) {
      const q = 3 * (nM + k);
      row.push([s.x[q], s.x[q + 1], s.x[q + 2]]);
    }
    pos.push(row);
    const q = 3 * nM;
    vel0.push([s.v[q], s.v[q + 1], s.v[q + 2]]);
  }
  return {pos, vel0};
}
"""


class Engine:
    """One headless Chromium page with the repo served, kept open."""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        self.srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                                    cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True)
        self.page = self.browser.new_page()
        self.page.goto(f"http://127.0.0.1:{port}/engine/README.md")
        self.calls = 0
        return self

    def __exit__(self, *exc):
        with contextlib.suppress(Exception):
            self.browser.close(); self.pw.stop()
        self.srv.terminate(); self.srv.wait(timeout=5)

    def run(self, arg):
        self.calls += 1
        return self.page.evaluate(PROP_JS, arg)


class Model:
    """The n-body scene: body states on the daily grid, from Horizons."""

    def __init__(self, start, stop):
        self.jd = None
        self.states = {}
        for name, hid in [("Sun", "10")] + BODIES:
            jd, p, v = vectors(hid, start, stop)
            self.states[name] = {round(j, 6): (pp.tolist(), vv.tolist()) for j, pp, vv in zip(jd, p, v)}

    def scene(self, jd0):
        k = round(jd0, 6)
        bodies = []
        for name, _ in BODIES:
            p, v = self.states[name][k]
            b = {"name": name, "gm": GM_AU[name], "pos": p, "vel": v}
            if name == "Earth":
                b["zonal"] = {"R": EARTH_RE_KM / AU_KM, "J": EARTH_J, "pole": EARTH_POLE}
            bodies.append(b)
        return {"sunGm": GM_AU["Sun"], "sun": self.states["Sun"][k], "bodies": bodies, "t0": jd0 - J2000_JD}


# ------------------------------------------------------------------ fit
DPOS_KM, DVEL_MMS, DBETA = 1.0, 0.1, 1e-7   # finite-difference steps


def propagate(eng, model, jd0, state, beta, times_jd, jac=True, srp=False):
    """Positions (AU) of the arc and, with jac, of its central-difference
    perturbations: array [nt, np, 3]; vel of the nominal [nt, 3]."""
    r0, v0 = np.array(state[:3]), np.array(state[3:])
    parts = [{"pos": r0.tolist(), "vel": v0.tolist(), "beta": beta}]
    if jac:
        for i in range(6 + (1 if srp else 0)):
            for sgn in (1, -1):
                r, v, b = r0.copy(), v0.copy(), beta
                if i < 3:
                    r[i] += sgn * DPOS_KM / AU_KM
                elif i < 6:
                    v[i - 3] += sgn * DVEL_MMS * 1e-6 * KMS_TO_AUD
                else:
                    b += sgn * DBETA
                parts.append({"pos": r.tolist(), "vel": v.tolist(), "beta": b})
    arg = dict(model.scene(jd0), parts=parts, times=[t - J2000_JD for t in times_jd], tol=1e-12)
    out = eng.run(arg)
    return np.array(out["pos"]), np.array(out["vel0"])


def fit_arc(eng, model, jd, pos, i0, i1, guess=None, srp=False, scale_km=100.0, iters=8, exclude=()):
    """Fit one coasting arc to samples i0..i1 (inclusive). Returns dict with
    the state at jd[i0], beta, residual vectors (km) at every sample i0..i1."""
    idx = np.arange(i0, i1 + 1)
    keep = np.array([i not in exclude for i in idx])
    if guess is None:
        guess = (np.concatenate([pos[i0], VEL[i0]]), 0.0)
    state, beta = np.array(guess[0], float), float(guess[1])
    npar = 7 if srp else 6
    lam = 1e-3
    times = jd[idx]
    last = None
    for it in range(iters):
        P, _ = propagate(eng, model, jd[i0], state, beta, times, jac=True, srp=srp)
        res = (P[:, 0, :] - pos[idx]) * AU_KM                          # km, [n,3]
        J = np.empty((len(idx), 3, npar))
        steps = [DPOS_KM] * 3 + [DVEL_MMS] * 3 + [DBETA * 1e7]
        for i in range(npar):
            J[:, :, i] = (P[:, 1 + 2 * i, :] - P[:, 2 + 2 * i, :]) * AU_KM / (2 * steps[i])
        nrm = np.linalg.norm(res, axis=1)
        w = 1.0 / np.sqrt(np.sqrt(1.0 + (nrm / scale_km) ** 2))      # sqrt of soft-L1 IRLS weight
        w = w * keep
        r = (res * w[:, None]).ravel()
        A = (J * w[:, None, None]).reshape(-1, npar)
        cost = float(r @ r)
        if last is not None and cost > last[0] * (1 + 1e-9):
            state, beta = last[1], last[2]                            # reject: more damping
            lam *= 10
            if lam > 1e8:
                break
            continue
        last = (cost, state.copy(), beta)
        H = A.T @ A
        g = A.T @ r
        try:
            step = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-12), g)
        except np.linalg.LinAlgError:
            break
        lam = max(lam / 3, 1e-9)
        dstate = np.concatenate([step[:3] / AU_KM, step[3:6] * 1e-6 * KMS_TO_AUD])
        if np.max(np.abs(step[:3])) < 1e-3 and np.max(np.abs(step[3:6])) < 1e-4 and (not srp or abs(step[6]) < 1e-4):
            break
        state = state + dstate
        if srp:
            beta += step[6] * 1e-7
    P, V = propagate(eng, model, jd[i0], state, beta, times, jac=False, srp=srp)
    res = (P[:, 0, :] - pos[idx]) * AU_KM
    return {"i0": i0, "i1": i1, "state": state, "beta": beta, "res": res, "vel": V, "keep": keep}


def bound_km(r_au, rel, floor):
    return np.maximum(rel * r_au * AU_KM, floor)


def check(fit, rsun, rel, floor, max_out=2):
    """(fits, outliers): fits if every sample is within the bound except
    up to max_out consecutive samples with good samples on both sides."""
    n = np.linalg.norm(fit["res"], axis=1)
    b = bound_km(rsun[fit["i0"]:fit["i1"] + 1], rel, floor)
    bad = np.where(n > b)[0]
    if not len(bad):
        return True, []
    if bad[-1] >= len(n) - 3 or bad[0] < 1:
        return False, []
    runs = np.split(bad, np.where(np.diff(bad) > 1)[0] + 1)
    if all(len(rn) <= max_out for rn in runs) and len(bad) <= max(2, len(n) // 50):
        return True, [int(fit["i0"] + i) for i in bad]
    return False, []


def segment(eng, model, jd, pos, rsun, rel, floor, srp, log, min_len=5):
    arcs = []
    a = 0
    N = len(jd)
    while a < N - min_len:
        b = min(a + min_len, N - 1)
        f = fit_arc(eng, model, jd, pos, a, b, srp=srp)
        ok, outl = check(f, rsun, rel, floor)
        if not ok:   # too short to fit at all: the arc starts in a burn; skip a sample
            log(f"  {jd_iso(jd[a])}: no {min_len}-day arc fits; skipping one sample")
            arcs.append({"skip": int(a)})
            a += 1
            continue
        good, gfit, gout = b, f, outl
        stepn = max(min_len, 8)
        bad = None
        while good < N - 1:
            b = min(good + stepn, N - 1)
            f = fit_arc(eng, model, jd, pos, a, b, guess=(gfit["state"], gfit["beta"]), srp=srp, exclude=gout)
            ok, outl = check(f, rsun, rel, floor)
            if ok:
                good, gfit, gout = b, f, outl
                stepn = int(stepn * 1.6) + 1
            else:
                bad = b
                break
        while bad is not None and bad - good > 1:
            m = (good + bad) // 2
            f = fit_arc(eng, model, jd, pos, a, m, guess=(gfit["state"], gfit["beta"]), srp=srp, exclude=gout)
            ok, outl = check(f, rsun, rel, floor)
            if ok:
                good, gfit, gout = m, f, outl
            else:
                bad = m
        n = np.linalg.norm(gfit["res"], axis=1)
        log(f"  arc {len([x for x in arcs if 'i0' in x]) + 1}: {jd_iso(jd[a])} .. {jd_iso(jd[good])} "
            f"({good - a} d), max {n.max():,.0f} km, rms {math.sqrt((n ** 2).mean()):,.0f} km"
            + (f", beta {gfit['beta']:.3e}" if srp else "") + (f", {len(gout)} outlier(s)" if gout else ""))
        arcs.append({"i0": int(a), "i1": int(good), "fit": gfit, "outliers": gout})
        a = good + 1
    return arcs


def classify(eng, model, jd, pos, rsun, arcs, rel, floor, srp):
    """Each break between consecutive arcs: delta-v from arc A propagated to
    the first sample of arc B; the shape of A's residuals before it."""
    real = [x for x in arcs if "i0" in x]
    out = []
    for A, B in zip(real, real[1:]):
        fa, fb = A["fit"], B["fit"]
        t = [jd[A["i0"]], jd[B["i0"]]]
        P, V = propagate(eng, model, jd[A["i0"]], fa["state"], fa["beta"], t, jac=False, srp=srp)
        dv = (np.array(fb["state"][3:]) - V[-1]) / KMS_TO_AUD * 1000.0          # m/s
        dr = (np.array(fb["state"][:3]) - P[-1, 0]) * AU_KM
        n = np.linalg.norm(fa["res"], axis=1)
        b = bound_km(rsun[A["i0"]:A["i1"] + 1], rel, floor)
        k = max(3, len(n) // 5)
        tail = float(np.sqrt((n[-k:] ** 2).mean()) / b[-k:].mean())
        head = float(np.sqrt((n[:-k] ** 2).mean()) / b[:-k].mean()) if len(n) > k else 0.0
        gap = B["i0"] - A["i1"]
        dvn = float(np.linalg.norm(dv))
        # An impulsive burn leaves A flat to the end and B starts clean; a
        # missing force shows up as A's residuals climbing toward the bound.
        kind = "burn" if (tail < 0.6 and dvn >= 0.05) else "missing physics"
        out.append({"after": jd_iso(jd[A["i1"]]), "before": jd_iso(jd[B["i0"]]), "gapDays": int(gap),
                    "dvMs": round(dvn, 3), "dv": [round(float(q), 3) for q in dv], "drKm": round(float(np.linalg.norm(dr)), 1),
                    "tailOfBound": round(tail, 2), "headOfBound": round(head, 2), "kind": kind})
    return out


VEL = None


def list_srp(folder):
    """Flights where solar radiation pressure matters (their file's
    forces.srp.matters): rechecked whenever the engine's SRP model changes."""
    import glob as _glob
    found = 0
    for path in sorted(_glob.glob(os.path.join(folder, "**", "*.json"), recursive=True)):
        try:
            d = json.load(open(path))
        except (ValueError, OSError):
            continue
        srp = isinstance(d, dict) and (d.get("forces") or {}).get("srp")
        if not (srp and srp.get("matters")):
            continue
        found += 1
        r = srp.get("recheck", {})
        print(f"{os.path.relpath(path, ROOT)}: {srp.get('model')}, engine {srp.get('engine')}, "
              f"beta {srp.get('betaRange')}; {srp.get('evidence', {}).get('summary', '')}")
        if r.get("command"):
            print(f"  recheck: {r['command']}")
    print(f"{found} flight(s) with forces.srp.matters", file=sys.stderr)
    return 0


def main():
    global VEL
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight", nargs="?")
    ap.add_argument("--start", help="first sample, YYYY-MM-DD (TDB)")
    ap.add_argument("--stop", help="last sample, YYYY-MM-DD (TDB)")
    ap.add_argument("--list-srp", nargs="?", const=os.path.join(ROOT, "data", "flights"), metavar="DIR",
                    help="list flights whose file records forces.srp.matters (default data/flights; or a folder"
                         " such as staging) with the command that rechecks each, and exit")
    ap.add_argument("--rel", type=float, default=1e-5, help="bound: this times the distance from the Sun")
    ap.add_argument("--floor-km", type=float, default=10.0)
    ap.add_argument("--srp", action="store_true", help="fit a cannonball SRP coefficient per arc (engine srp term)")
    ap.add_argument("--json", help="write arcs, breaks, outliers and the header here")
    args = ap.parse_args()
    if args.list_srp:
        sys.exit(list_srp(args.list_srp))
    if not (args.flight and args.start and args.stop):
        ap.error("flight, --start and --stop are required")

    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    target = IDS[args.flight]["id"]
    # The craft Sun-centred, then put on DE441's barycentre with Horizons'
    # own Sun: a craft kernel built on an older ephemeris (Lucy:
    # "Lucy_merged_DE430") asked for directly about the barycentre (500@0)
    # sits on that ephemeris' barycentre, ~70 km from DE441's for Lucy in
    # 2022, while the planets are DE441's. Sun-centred states agree with
    # the planets to ~0.2 km.
    jd, hpos, hvel, text = vectors(target, args.start, args.stop, header=True, centre="500@10")
    hd = craft_header(text)
    log(f"{args.flight} ({target}): {len(jd)} daily samples {jd_iso(jd[0])} .. {jd_iso(jd[-1])} TDB; "
        f"Horizons revised {hd['revised']}, {hd['fitLine']}")
    model = Model(jd_iso(jd[0])[:10], jd_iso(jd[-1] + 1)[:10])
    sun = np.array([model.states["Sun"][round(j, 6)][0] for j in jd])
    sunv = np.array([model.states["Sun"][round(j, 6)][1] for j in jd])
    pos, vel = hpos + sun, hvel + sunv
    VEL = vel
    rsun = np.linalg.norm(hpos, axis=1)
    t0 = time.time()
    with Engine() as eng:
        arcs = segment(eng, model, jd, pos, rsun, args.rel, args.floor_km, args.srp, log)
        breaks = classify(eng, model, jd, pos, rsun, arcs, args.rel, args.floor_km, args.srp)
        calls = eng.calls
    log(f"{len([a for a in arcs if 'i0' in a])} arcs, {len(breaks)} breaks, {calls} engine calls, {time.time() - t0:.0f} s")
    for b in breaks:
        log(f"  {b['after']} -> {b['before']}: {b['kind']}, dv {b['dvMs']} m/s, tail {b['tailOfBound']} of bound")
    if args.json:
        real = [a for a in arcs if "i0" in a]
        out = {
            "flight": args.flight, "target": target, "engine": open(os.path.join(ROOT, "engine", "VERSION")).read().strip(),
            "tool": "tools/arc_fit.py", "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bound": {"rel": args.rel, "floorKm": args.floor_km}, "srp": args.srp,
            "model": "engine/nbody.js rkf78 tol 1e-12; Sun 1PN; Sun, Mercury, Venus, Earth (J2-J5), Moon, "
                     "Mars-Pluto barycentres from Horizons at each arc start; DE440 GMs"
                     + ("; SRP (engine srp, cannonball), beta fitted per arc" if args.srp else ""),
            "horizons": {"revised": hd["revised"], "fitThrough": hd["fitThrough"], "fitLine": hd["fitLine"],
                         "kernels": hd["kernels"], "centre": "500@10 (craft) + Horizons Sun about 500@0", "step": "1 d", "timeScale": "TDB"},
            "samples": {"first": jd_iso(jd[0]), "last": jd_iso(jd[-1]), "n": int(len(jd))},
            "arcs": [{"start": jd_iso(jd[a["i0"]]), "end": jd_iso(jd[a["i1"]]), "days": int(a["i1"] - a["i0"]),
                      "stateAU": [float(q) for q in a["fit"]["state"]], "epochJdTdb": float(jd[a["i0"]]),
                      "beta": float(a["fit"]["beta"]),
                      "maxKm": round(float(np.linalg.norm(a["fit"]["res"], axis=1).max()), 1),
                      "rmsKm": round(float(np.sqrt((np.linalg.norm(a["fit"]["res"], axis=1) ** 2).mean())), 1),
                      "outliers": [jd_iso(jd[i]) for i in a["outliers"]]} for a in real],
            "skipped": [jd_iso(jd[a["skip"]]) for a in arcs if "skip" in a],
            "breaks": breaks,
        }
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        log(f"wrote {args.json}")


if __name__ == "__main__":
    main()
