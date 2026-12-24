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

The bound for "this arc fits" is the craft path bound
(docs/fit-reports/audit-bounds.md §4): 60 s along the path and 1,000 km
off it (`of_bound`; srp_fit.py, thrust_fit.py and thrust_model.py use the
same one). Until 2026-12-24 it was 1e-5 of the distance from the Sun.

## Horizons

Craft and bodies: daily vector tables, centre 500@0, ecliptic, TDB, AU and
AU/day. Responses are archived in sources/horizons/arc_fit/ (git-ignored;
tools/source_store.py) and not fetched again. The craft header (revision,
fit-to-tracking line, kernel table) goes into the output: it is the
quality tier of the samples.

## Usage

    tools/.venv/bin/python tools/arc_fit.py lucy --start 2021-10-17 --stop 2026-12-01
    tools/.venv/bin/python tools/arc_fit.py lucy --srp --json staging/lucy/arcs.json

## Options added for the first audit batch (STEREO-A, Parker, BepiColombo)

- `--srp-spec CR,AREA,MASS`: solar pressure from the craft's specification
  in the engine's own form (particle `srp: {cr, areaM2, massKg}`, beta =
  cr A / m x L / (4 pi c GM_sun)); beta is **not fitted**. A published
  specification then fixes the coefficient and the fit shows what is left.
- `--srp-model FILE` (engine 0.21.0): solar pressure fixed from a law, in
  the engine's newer forms: a `physical.srp` block (cr with an area by
  distance `{byR}`/`{rPoly}`, flat plates) or a `tools/srp_fit.py` output
  (its `physicalSrp`). Mass from `--mass-history` or the block's `massKg`
  (or the fit's `mass`). Not fitted: the arcs show how long the law holds.
- `--mass-history FILE`: the mass (and facing area) as a step table: points
  that are `known` (published masses and areas) or `calculated` (a burn's
  propellant from its delta-v and a sourced specific impulse, rocket
  equation, or a given `dmKg`). Each arc takes beta from the mass and area
  at its first sample. The resolved table goes into the JSON.
- `--thrust-spans`: spans where no coasting arc of `--coast-min-days` (20)
  or more fits, with the sum of the arc-fit break delta-vs inside each
  (a lower-bound indicator of thrust, not a measured delta-v): the ion-engine
  spans of BepiColombo.
- `--cadence`: one-day propagation residuals find impulsive steps; evenly
  spaced steps of similar size are reported as a cadence (STEREO-A's
  momentum unloads, 40-48 days apart, 0.06-0.1 m/s). `--impulses FILE` takes
  a dated list of known impulses that the propagation applies, so arcs run
  through them.
- `--screen-velocity`: single-sample velocity glitches (served velocity
  against the five-point difference of the served positions) are listed, and
  their start-state guess is replaced.
- `--fine-around DATES` / `--fine-events FILE`: sub-daily samples (default 1 h,
  +-1 day) near close flybys, where a daily sample cannot follow the bend
  (Parker's Venus 3 at 835 km).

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
    for m in re.finditer(r"^\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s+(?:to\s+)?"
                         r"(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s*$", text.split("$$SOE")[0], re.M):
        kern.append({"name": m.group(1), "start": m.group(2), "stop": m.group(3)})
    hd["kernels"] = kern
    if hd.get("fitLine"):   # parse_header's match can run on into the kernel table
        hd["fitLine"] = re.split(r"\s+Name\s+Start|\s+\*{5}", hd["fitLine"])[0].strip()
    return hd


def jd_iso_tdb(jd):
    """A TDB JD as Horizons' 'YYYY-MM-DD HH:MM' (TDB): for queries only."""
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)).strftime("%Y-%m-%d %H:%M")


def jd_iso(jd):
    """A TDB JD as a UTC label 'YYYY-MM-DD HH:MM'. Everything people read or
    record is UTC (user, 2026-12-20); TDB stays inside the Horizons queries and
    the jd numbers kept for provenance."""
    import horizons_fit as hf  # noqa: E402
    return (hf.utc_of_tdb_jd(jd) + dt.timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ engine
PROP_JS = r"""
async (a) => {
  const nb = await import('/engine/nbody.js');
  const sys = nb.makeSystem({
    star: {name: 'Sun', gm: a.sunGm, pos: a.sun[0], vel: a.sun[1]},
    bodies: a.bodies.map((b) => ({name: b.name, gm: b.gm, pos: b.pos, vel: b.vel,
      ...(b.zonal ? {zonal: b.zonal} : {})})),
    particles: a.parts.map((p, k) => ({name: 'p' + k, pos: p.pos, vel: p.vel,
      ...(p.srp ? {srp: p.srp} : p.beta ? {srp: {beta: p.beta}} : {})})),
    epoch: a.t0, frame: 'barycentric'});
  const nM = sys.nMassive;
  const pos = [], vel0 = [];
  let s = sys;
  const kicks = a.kicks || [];   // known impulses {t, dv: [x, y, z] AU/day}, sorted: the same on every particle
  let ki = 0;
  for (const t of a.times) {
    while (ki < kicks.length && kicks[ki].t <= t) {
      const k = kicks[ki++];
      if (k.t > s.t) s = nb.integrate(s, k.t, {tol: a.tol, relativity: true});
      for (let p = 0; p < a.parts.length; p++) {
        const q = 3 * (nM + p);
        s.v[q] += k.dv[0]; s.v[q + 1] += k.dv[1]; s.v[q + 2] += k.dv[2];
      }
    }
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

    def __init__(self, start, stop, fine=()):
        """fine: (start, stop, step) windows with sub-daily body states too
        (the sub-daily craft samples near close flybys start arcs there)."""
        self.jd = None
        self.states = {}
        self.small = {}                       # asteroids that pull too: {name: GM, AU^3/day^2} (add_small)
        for name, hid in [("Sun", "10")] + BODIES:
            jd, p, v = vectors(hid, start, stop)
            self.states[name] = {round(j, 6): (pp.tolist(), vv.tolist()) for j, pp, vv in zip(jd, p, v)}
            for a, b, step in fine:
                jd, p, v = vectors(hid, a, b, step)
                self.states[name].update({round(j, 6): (pp.tolist(), vv.tolist()) for j, pp, vv in zip(jd, p, v)})

    def add_small(self, craft, keys, jds):
        """Asteroids that pull on the craft as points (Dawn: vesta, ceres), at jds (TDB), from the mission's own files of them.
        Outside its file an asteroid is far from the craft and left out; a time not given here is an error."""
        import clean_record
        for key in keys:
            name = key.capitalize()
            gm, p, v = clean_record.asteroid_states(craft, name, (np.asarray(jds) - J2000_JD) * DAY)
            self.small[name] = gm * DAY ** 2 / AU_KM ** 3
            self.states[name] = {}
            for j, pp, vv in zip(jds, p, v):
                sp, sv = self.states["Sun"][round(j, 6)]
                self.states[name][round(j, 6)] = None if np.isnan(pp).any() else ((pp + sp).tolist(), (vv + sv).tolist())

    def scene(self, jd0):
        k = round(jd0, 6)
        bodies = []
        for name, _ in BODIES:
            p, v = self.states[name][k]
            b = {"name": name, "gm": GM_AU[name], "pos": p, "vel": v}
            if name == "Earth":
                b["zonal"] = {"R": EARTH_RE_KM / AU_KM, "J": EARTH_J, "pole": EARTH_POLE}
            bodies.append(b)
        bodies += [{"name": n, "gm": gm, "pos": self.states[n][k][0], "vel": self.states[n][k][1]} for n, gm in self.small.items() if self.states[n][k]]
        return {"sunGm": GM_AU["Sun"], "sun": self.states["Sun"][k], "bodies": bodies, "t0": jd0 - J2000_JD}


# ------------------------------------------------------------------ fit
DPOS_KM, DVEL_MMS, DBETA = 1.0, 0.1, 1e-7   # finite-difference steps
BETA_AT = lambda jd: 0.0   # noqa: E731  beta of an arc starting at jd (--srp-spec / --mass-history; 0 = none)
KICKS = []                 # known impulses [(jd_tdb, [dvx, dvy, dvz] AU/day)], sorted (--impulses)
SRP_MODEL = None           # engine srp block without massKg (--srp-model; engine 0.21.0 forms), or None
MASS_AT = None             # jd -> kg for SRP_MODEL (the mass history, or the model's massKg)


def propagate(eng, model, jd0, state, beta, times_jd, jac=True, srp=False):
    """Positions (AU) of the arc and, with jac, of its central-difference
    perturbations: array [nt, np, 3]; vel of the nominal [nt, 3]."""
    r0, v0 = np.array(state[:3]), np.array(state[3:])
    model_srp = {**SRP_MODEL, "massKg": MASS_AT(jd0)} if SRP_MODEL else None
    parts = [{"pos": r0.tolist(), "vel": v0.tolist(), "beta": beta, "srp": model_srp}]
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
                parts.append({"pos": r.tolist(), "vel": v.tolist(), "beta": b, "srp": model_srp})
    arg = dict(model.scene(jd0), parts=parts, times=[t - J2000_JD for t in times_jd], tol=1e-12)
    if KICKS:
        tmax = max(times_jd)
        arg["kicks"] = [{"t": kt - J2000_JD, "dv": list(map(float, kv))} for kt, kv in KICKS if jd0 < kt <= tmax]
    out = eng.run(arg)
    return np.array(out["pos"]), np.array(out["vel0"])


def fit_arc(eng, model, jd, pos, i0, i1, guess=None, srp=False, scale_km=100.0, iters=8, exclude=()):
    """Fit one coasting arc to samples i0..i1 (inclusive). Returns dict with
    the state at jd[i0], beta, residual vectors (km) at every sample i0..i1."""
    idx = np.arange(i0, i1 + 1)
    keep = np.array([i not in exclude for i in idx])
    if guess is None:
        guess = (np.concatenate([pos[i0], VEL[i0]]), BETA_AT(jd[i0]))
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


TIMING_S, SHAPE_KM = 60.0, 1000.0      # the craft path bound: along the path (seconds), off it (km)
BOUND_JSON = {"timingS": TIMING_S, "shapeKm": SHAPE_KM}


def of_bound(miss_km, vel):
    """Each sample's miss as a fraction of the path bound (1 = at it): the part along the path as time over
    TIMING_S, the part off it over SHAPE_KM, whichever is larger. miss_km [n, 3]; vel [n, 3] about the Sun, AU/day."""
    v = np.asarray(vel) * AU_KM / DAY
    speed = np.linalg.norm(v, axis=1)
    along = (miss_km * v).sum(axis=1) / speed
    off = np.linalg.norm(miss_km - (along / speed)[:, None] * v, axis=1)
    return np.maximum(np.abs(along) / speed / TIMING_S, off / SHAPE_KM)


def check(fit, vsun, max_out=2):
    """(fits, outliers): fits if every sample is within the bound except
    up to max_out consecutive samples with good samples on both sides."""
    n = of_bound(fit["res"], vsun[fit["i0"]:fit["i1"] + 1])
    bad = np.where(n > 1)[0]
    if not len(bad):
        return True, []
    if bad[-1] >= len(n) - 3 or bad[0] < 1:
        return False, []
    runs = np.split(bad, np.where(np.diff(bad) > 1)[0] + 1)
    if all(len(rn) <= max_out for rn in runs) and len(bad) <= max(2, len(n) // 50):
        return True, [int(fit["i0"] + i) for i in bad]
    return False, []


def segment(eng, model, jd, pos, vsun, srp, log, min_len=5):
    arcs = []
    a = 0
    N = len(jd)
    while a < N - min_len:
        b = min(a + min_len, N - 1)
        f = fit_arc(eng, model, jd, pos, a, b, srp=srp)
        ok, outl = check(f, vsun)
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
            ok, outl = check(f, vsun)
            if ok:
                good, gfit, gout = b, f, outl
                stepn = int(stepn * 1.6) + 1
            else:
                bad = b
                break
        while bad is not None and bad - good > 1:
            m = (good + bad) // 2
            f = fit_arc(eng, model, jd, pos, a, m, guess=(gfit["state"], gfit["beta"]), srp=srp, exclude=gout)
            ok, outl = check(f, vsun)
            if ok:
                good, gfit, gout = m, f, outl
            else:
                bad = m
        n = np.linalg.norm(gfit["res"], axis=1)
        log(f"  arc {len([x for x in arcs if 'i0' in x]) + 1}: {jd_iso(jd[a])} .. {jd_iso(jd[good])} "
            f"({jd[good] - jd[a]:.0f} d), max {n.max():,.0f} km, rms {math.sqrt((n ** 2).mean()):,.0f} km"
            + (f", beta {gfit['beta']:.3e}" if srp else "") + (f", {len(gout)} outlier(s)" if gout else ""))
        arcs.append({"i0": int(a), "i1": int(good), "fit": gfit, "outliers": gout})
        a = good + 1
    return arcs


def classify(eng, model, jd, pos, vsun, arcs, srp):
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
        n = of_bound(fa["res"], vsun[A["i0"]:A["i1"] + 1])
        k = max(3, len(n) // 5)
        tail = float(np.sqrt((n[-k:] ** 2).mean()))
        head = float(np.sqrt((n[:-k] ** 2).mean())) if len(n) > k else 0.0
        gap = round(jd[B["i0"]] - jd[A["i1"]])
        dvn = float(np.linalg.norm(dv))
        # An impulsive burn leaves A flat to the end and B starts clean; a
        # missing force shows up as A's residuals climbing toward the bound.
        kind = "burn" if (tail < 0.6 and dvn >= 0.05) else "missing physics"
        out.append({"after": jd_iso(jd[A["i1"]]), "before": jd_iso(jd[B["i0"]]), "gapDays": int(gap),
                    "dvMs": round(dvn, 3), "dv": [round(float(q), 3) for q in dv], "drKm": round(float(np.linalg.norm(dr)), 1),
                    "tailOfBound": round(tail, 2), "headOfBound": round(head, 2), "kind": kind})
    return out



# ------------------------------------------------------------------ solar pressure from a specification
G0 = 9.80665                      # m/s^2 (standard gravity, for Isp)
SOLAR_LUMINOSITY_W = 3.828e26     # IAU 2015 nominal, as engine/nbody.js
C_SI = 299792458.0


def srp_beta(cr, area_m2, mass_kg):
    """beta of engine/nbody.js srpBeta: cr A / m x L / (4 pi c GM_sun)."""
    gm_si = GM_AU["Sun"] * (149597870700.0 ** 3) / (86400.0 ** 2)
    return cr * area_m2 / mass_kg * SOLAR_LUMINOSITY_W / (4 * math.pi * C_SI * gm_si)


def parse_utc_to_tdb_jd(text, scale="UTC"):
    """'2026-06-15T13:24:00Z' (or a date) -> TDB JD. scale 'TDB' is taken as it is."""
    t = dt.datetime.fromisoformat(text.replace("Z", "")).replace(tzinfo=dt.timezone.utc)
    if scale.upper() == "TDB":
        return J2000_JD + (t - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / DAY
    import horizons_fit as hf  # noqa: E402  (leap seconds, TDB-UTC)
    return hf.tdb_jd(t)


class MassHistory:
    """Mass and facing area as step functions of time, from `points`.

    File (JSON): {"cr": 1.3, "areaM2": 42.0, "massKg": 4074,
                  "ispS": 4300, "ispSource": "...",
                  "points": [{"t": "...Z", "kind": "calculated", "dvMs": 12.3},
                             {"t": "...Z", "kind": "calculated", "dmKg": 3.1},
                             {"t": "...Z", "kind": "known", "massKg": 2238, "areaM2": 15.9}]}
    A `known` point (a published mass, and an area if given) sets the value. A
    `calculated` point loses propellant: `dmKg` as given, else from its
    `dvMs` by the rocket equation with the point's or the file's `ispS`
    (m_after = m exp(-dv / (g0 Isp)); dm = m - m_after). Each resolved point
    keeps its epoch, dv, Isp source and dm, so the table says how it was got.
    A specification on the command line (--srp-spec) overrides the file's
    cr, area and initial mass."""

    def __init__(self, spec, doc=None):
        doc = doc or {}
        self.cr = spec[0] if spec else doc["cr"]
        self.area0 = spec[1] if spec else doc["areaM2"]
        self.mass0 = spec[2] if spec else doc["massKg"]
        self.points = []
        m, a = self.mass0, self.area0
        for p in sorted(doc.get("points", []), key=lambda q: parse_utc_to_tdb_jd(q["t"], q.get("scale", "UTC"))):
            r = {"t": p["t"], "kind": p.get("kind", "calculated"), "jdTdb": parse_utc_to_tdb_jd(p["t"], p.get("scale", "UTC"))}
            if "massKg" in p:
                r["dmKg"] = round(m - p["massKg"], 4)
                m = p["massKg"]
            else:
                if "dmKg" in p:
                    dm = p["dmKg"]
                else:
                    isp = p.get("ispS", doc.get("ispS"))
                    if not isp or "dvMs" not in p:
                        raise SystemExit(f"mass history point {p['t']}: needs massKg, dmKg, or dvMs with ispS")
                    dm = m * (1 - math.exp(-p["dvMs"] / (G0 * isp)))
                    r["ispS"] = isp
                    r["ispSource"] = p.get("ispSource", doc.get("ispSource"))
                if "dvMs" in p:
                    r["dvMs"] = p["dvMs"]
                r["dmKg"] = round(dm, 4)
                m -= dm
            if "areaM2" in p:
                a = p["areaM2"]
            r["massKg"], r["areaM2"] = round(m, 3), a
            self.points.append(r)
        self._jd = [r["jdTdb"] for r in self.points]

    def at(self, jd):
        """(massKg, areaM2) in force at jd (TDB)."""
        k = int(np.searchsorted(self._jd, jd, side="right")) - 1
        return (self.mass0, self.area0) if k < 0 else (self.points[k]["massKg"], self.points[k]["areaM2"])

    def beta(self, jd):
        m, a = self.at(jd)
        return srp_beta(self.cr, a, m)

    def table(self):
        return {"cr": self.cr, "areaM2": self.area0, "massKg": self.mass0,
                "points": [{k: v for k, v in r.items() if k != "jdTdb"} for r in self.points]}


# ------------------------------------------------------------------ thrust spans, steps, cadence
def thrust_spans(jd, arcs, breaks, min_days=20.0, min_gap=2.0, short_days=10.0):
    """Spans between consecutive coasting arcs of at least min_days where nothing
    that long fits: the ion-thrust spans. breakDvMs sums the arc-fit break
    delta-vs inside (a lower-bound indicator, not a measured delta-v)."""
    coast = [a for a in arcs if "i0" in a and jd[a["i1"]] - jd[a["i0"]] >= min_days]
    out = []
    for a, b in zip(coast, coast[1:]):
        gap = jd[b["i0"]] - jd[a["i1"]]
        if gap <= min_gap:
            continue
        t0, t1 = jd_iso(jd[a["i1"]]), jd_iso(jd[b["i0"]])
        dv = sum(x["dvMs"] for x in breaks if t0 <= x["after"] < t1)
        out.append({"from": t0[:10], "to": t1[:10], "days": int(round(gap)), "breakDvMs": round(dv, 1),
                    "short": bool(gap <= short_days)})
    return out


def rtn_frame(r, v):
    rh = r / np.linalg.norm(r)
    nh = np.cross(r, v)
    nh = nh / np.linalg.norm(nh)
    return rh, np.cross(nh, rh), nh


def detect_steps(eng, model, jd, pos, vel, hpos, hvel, min_ms=0.05):
    """Impulsive steps from one-day propagation residuals: each sample's state
    propagated to the next (one day apart) and compared with the next's
    served velocity (true - model, m/s), in the radial-tangential-normal frame.
    A single-sample velocity glitch in the served table shows as two equal and
    opposite residuals on consecutive days; such pairs are dropped and counted
    apart. Steps over min_ms are returned: {jd (the pair's midpoint), dvMs, rtn};
    the second value is the number of glitch pairs dropped."""
    rows = []
    for i in range(len(jd) - 1):
        if abs(jd[i + 1] - jd[i] - 1.0) > 1e-6:
            continue
        P, V = propagate(eng, model, jd[i], list(pos[i]) + list(vel[i]), BETA_AT(jd[i]), [jd[i + 1]], jac=False, srp=False)
        dv = (vel[i + 1] - V[0]) / KMS_TO_AUD * 1000.0
        rh, th, nh = rtn_frame(hpos[i], hvel[i])
        rows.append((i, dv, [float(dv @ u) for u in (rh, th, nh)]))
    drop, glitches = set(), 0
    for (i, dv, _), (k, dv2, _) in zip(rows, rows[1:]):
        m = float(np.linalg.norm(dv))
        if k == i + 1 and m >= min_ms and np.linalg.norm(dv + dv2) < 0.3 * m:
            drop.update((i, k))
            glitches += 1
    out = []
    for i, dv, rtn in rows:
        m = float(np.linalg.norm(dv))
        if m >= min_ms and i not in drop:
            out.append({"jd": float(jd[i] + 0.5), "dvMs": round(m, 4), "rtn": [round(x, 4) for x in rtn]})
    return out, glitches


def cadence_runs(steps, min_count=4, spacing_tol=0.35, dv_ratio=3.0, min_gap=10.0, max_gap=200.0):
    """Evenly spaced steps of similar size (momentum unloads: STEREO-A's 40-48 day
    spacing, 0.06-0.1 m/s, one direction). From each seed pair a chain grows over
    later steps whose gap from the chain's last member is within spacing_tol of
    the seed gap (or of twice it, a missed one) and whose size is within dv_ratio
    of the seed's; other steps in between are skipped, not chain-breaking. The
    longest chain of min_count or more is reported, its members removed, and the
    search repeats."""
    pool = sorted(steps, key=lambda x: x["jd"])
    runs = []
    while True:
        best = []
        for a in range(len(pool)):
            for b in range(a + 1, len(pool)):
                g = pool[b]["jd"] - pool[a]["jd"]
                if g > max_gap:
                    break
                if g < min_gap or not (pool[a]["dvMs"] / dv_ratio <= pool[b]["dvMs"] <= pool[a]["dvMs"] * dv_ratio):
                    continue
                chain = [a, b]
                for c in range(b + 1, len(pool)):
                    gap = pool[c]["jd"] - pool[chain[-1]]["jd"]
                    if gap > 2 * g * (1 + spacing_tol):
                        break
                    ok = abs(gap - g) <= spacing_tol * g or abs(gap - 2 * g) <= spacing_tol * g
                    if ok and pool[a]["dvMs"] / dv_ratio <= pool[c]["dvMs"] <= pool[a]["dvMs"] * dv_ratio:
                        chain.append(c)
                if len(chain) > len(best):
                    best = chain
        if len(best) < min_count:
            break
        runs.append([pool[i] for i in best])
        pool = [x for i, x in enumerate(pool) if i not in set(best)]
    out = []
    for r in sorted(runs, key=lambda r: r[0]["jd"]):
        gaps = np.diff([c["jd"] for c in r])
        dvs = [c["dvMs"] for c in r]
        out.append({"from": jd_iso(r[0]["jd"]), "to": jd_iso(r[-1]["jd"]), "count": len(r),
                    "medianSpacingDays": round(float(np.median(gaps)), 1),
                    "spacingRangeDays": [round(float(gaps.min()), 1), round(float(gaps.max()), 1)],
                    "dvMsRange": [min(dvs), max(dvs)], "medianDvMs": round(float(np.median(dvs)), 4),
                    "meanRtnMs": [round(float(np.mean([c["rtn"][k] for c in r])), 4) for k in range(3)],
                    "members": [jd_iso(c["jd"]) for c in r]})
    return out


def load_impulses(path, jd, hpos, hvel):
    """Known impulses -> KICKS. File: {"impulses": [{"t": "2006-12-13T..Z" or a date,
    "dvMs": 0.08, "rtn": [-0.86, -0.17, 0.0] (direction; unit vector or components,
    scaled to dvMs), "scale": "UTC"}], "rtn": default direction, "dvMs": default size}.
    The direction is in the radial-tangential-normal frame at the nearest sample."""
    doc = json.load(open(path))
    kicks, used = [], []
    for e in doc["impulses"]:
        dv = e.get("dvMs", doc.get("dvMs"))
        d = e.get("rtn", doc.get("rtn"))
        if dv is None or d is None:
            raise SystemExit(f"impulse {e.get('t')}: needs dvMs and an rtn direction (here or at file level)")
        d = np.array(d, float)
        d = d / np.linalg.norm(d) * dv
        t = parse_utc_to_tdb_jd(e["t"], e.get("scale", doc.get("scale", "UTC")))
        i = int(np.argmin(abs(jd - t)))
        rh, th, nh = rtn_frame(hpos[i], hvel[i])
        vec = (d[0] * rh + d[1] * th + d[2] * nh) * 1e-3 * KMS_TO_AUD        # m/s -> AU/day
        if jd[0] < t <= jd[-1]:
            kicks.append((t, vec))
            used.append({"t": e["t"], "dvMs": round(float(np.linalg.norm(d)), 4)})
    kicks.sort(key=lambda k: k[0])
    return kicks, used


def screen_velocity(jd, pos, vel, thr_ms=1.0, isolation=3.0):
    """Single-sample velocity glitches: the served velocity against the five-point
    central difference of the served positions (daily grid; ordinary days agree to
    ~1e-4 m/s). A sample is flagged if the difference is over thr_ms m/s and over
    `isolation` times each neighbour's (an isolated spike, not a burn or a flyby).
    Returns (flags, velocity with each flagged sample replaced by the difference)."""
    n = len(jd)
    v5 = np.full_like(vel, np.nan)
    for i in range(2, n - 2):
        if abs(jd[i + 2] - jd[i - 2] - 4.0) < 1e-6:
            v5[i] = (8 * (pos[i + 1] - pos[i - 1]) - (pos[i + 2] - pos[i - 2])) / 12.0
    mag = np.linalg.norm(np.nan_to_num(vel - v5, nan=0.0), axis=1) / KMS_TO_AUD * 1000.0   # m/s
    flags, fixed = [], vel.copy()
    for i in range(3, n - 3):
        if np.isnan(v5[i, 0]) or mag[i] < thr_ms:
            continue
        if mag[i] > isolation * max(mag[i - 1], mag[i + 1]):
            flags.append({"t": jd_iso(jd[i]), "velocityErrorMs": round(float(mag[i]), 3)})
            fixed[i] = v5[i]
    return flags, fixed


def fine_windows(dates, days, step):
    """(start, stop, step) strings around each ISO date."""
    out = []
    for d in dates:
        t = dt.datetime.fromisoformat(d.replace("Z", "").replace(" ", "T"))
        out.append(((t - dt.timedelta(days=days)).strftime("%Y-%m-%d %H:%M"),
                    (t + dt.timedelta(days=days)).strftime("%Y-%m-%d %H:%M"), step))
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
    global VEL, BETA_AT, KICKS, SRP_MODEL, MASS_AT
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight", nargs="?")
    ap.add_argument("--start", help="first sample, YYYY-MM-DD (UTC date; samples sit on Horizons' daily TDB grid, 69 s before UTC midnight)")
    ap.add_argument("--stop", help="last sample, YYYY-MM-DD (UTC date)")
    ap.add_argument("--list-srp", nargs="?", const=os.path.join(ROOT, "data", "flights"), metavar="DIR",
                    help="list flights whose file records forces.srp.matters (default data/flights; or a folder"
                         " such as staging) with the command that rechecks each, and exit")
    ap.add_argument("--srp", action="store_true", help="fit a cannonball SRP coefficient per arc (engine srp term)")
    ap.add_argument("--srp-spec", metavar="CR,AREA,MASS",
                    help="fixed solar pressure from the specification (cr, area m^2, mass kg), not fitted")
    ap.add_argument("--srp-model", metavar="FILE",
                    help="fixed radiation pressure in the engine's 0.21.0 forms: a JSON physical.srp block (cr, areaM2 as a"
                         " number, {byR} or {rPoly}, plates) or a tools/srp_fit.py output (its physicalSrp); mass from"
                         " --mass-history or the block's massKg; not fitted")
    ap.add_argument("--mass-history", metavar="FILE",
                    help="JSON mass/area step table (known and calculated points); beta per arc from the mass at its start")
    ap.add_argument("--thrust-spans", action="store_true", help="report the spans where no long coasting arc fits")
    ap.add_argument("--coast-min-days", type=float, default=20.0, help="with --thrust-spans: a coasting arc is at least this long")
    ap.add_argument("--cadence", action="store_true", help="find impulsive steps (one-day residuals) and report evenly spaced runs")
    ap.add_argument("--cadence-min-ms", type=float, default=0.05, help="with --cadence: smallest step, m/s")
    ap.add_argument("--impulses", metavar="FILE", help="dated list of known impulses to apply in the propagation")
    ap.add_argument("--screen-velocity", action="store_true",
                    help="list single-sample velocity glitches and replace their start-state velocity")
    ap.add_argument("--fine-around", help="comma list of ISO dates: sub-daily craft samples around each")
    ap.add_argument("--fine-events", metavar="FILE", help="tools/event_points.py JSON: sub-daily samples around its closest approaches")
    ap.add_argument("--fine-km", type=float, default=50000.0, help="with --fine-events: only passes within this distance of the body")
    ap.add_argument("--fine-days", type=float, default=1.0, help="half-width of each sub-daily window, days")
    ap.add_argument("--fine-step", default="1 h", help="sample step inside the windows")
    ap.add_argument("--json", help="write arcs, breaks, outliers and the header here")
    args = ap.parse_args()
    if args.list_srp:
        sys.exit(list_srp(args.list_srp))
    if not (args.flight and args.start and args.stop):
        ap.error("flight, --start and --stop are required")

    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    if args.srp and (args.srp_spec or args.mass_history or args.srp_model):
        ap.error("--srp fits beta; --srp-spec, --srp-model and --mass-history fix it: choose one")
    if args.srp_model and args.srp_spec:
        ap.error("--srp-model and --srp-spec: choose one")
    srp_model_doc = None
    if args.srp_model:
        srp_model_doc = json.load(open(args.srp_model))
        block = srp_model_doc.get("physicalSrp", srp_model_doc)
        SRP_MODEL = {k: v for k, v in block.items() if k != "massKg"}
        if args.mass_history:
            mh_doc = json.load(open(args.mass_history))
            mh_doc.setdefault("cr", SRP_MODEL.get("cr", 1.0)); mh_doc.setdefault("areaM2", 1.0)
            _mh = MassHistory(None, mh_doc)
            MASS_AT = lambda jd: _mh.at(jd)[0]  # noqa: E731
        elif block.get("massKg") or srp_model_doc.get("mass"):
            _m = float(block.get("massKg") or srp_model_doc.get("mass"))
            MASS_AT = lambda jd: _m  # noqa: E731
        else:
            ap.error("--srp-model needs a mass: massKg in the block, mass in the srp_fit output, or --mass-history")
        log(f"radiation pressure model (fixed): {json.dumps(SRP_MODEL)}, mass {MASS_AT(2451545.0):.1f} kg at J2000 lookup")
    spec = tuple(float(x) for x in args.srp_spec.split(",")) if args.srp_spec else None
    if spec and len(spec) != 3:
        ap.error("--srp-spec takes CR,AREA,MASS")
    mass_hist = None
    if (args.mass_history or spec) and not args.srp_model:
        doc = json.load(open(args.mass_history)) if args.mass_history else {}
        mass_hist = MassHistory(spec, doc)
        BETA_AT = mass_hist.beta
        log(f"fixed solar pressure: cr {mass_hist.cr}, area {mass_hist.area0} m^2, mass {mass_hist.mass0} kg, "
            f"beta {mass_hist.beta(-1e9):.4e} at start, {len(mass_hist.points)} mass point(s)")
    target = IDS[args.flight]["id"]
    # The craft Sun-centred, then put on DE441's barycentre with Horizons'
    # own Sun: a craft kernel built on an older ephemeris (Lucy:
    # "Lucy_merged_DE430") asked for directly about the barycentre (500@0)
    # sits on that ephemeris' barycentre, ~70 km from DE441's for Lucy in
    # 2022, while the planets are DE441's. Sun-centred states agree with
    # the planets to ~0.2 km.
    jd, hpos, hvel, text = vectors(target, args.start, args.stop, header=True, centre="500@10")
    hd = craft_header(text)
    log(f"{args.flight} ({target}): {len(jd)} daily samples {jd_iso(jd[0])} .. {jd_iso(jd[-1])} UTC; "
        f"Horizons revised {hd['revised']}, {hd['fitLine']}")
    screened = []
    if args.screen_velocity:
        screened, hvel = screen_velocity(jd, hpos, hvel)
        log(f"velocity screen: {len(screened)} isolated single-sample glitch(es)")
    fine, n_fine = [], 0
    if args.fine_around or args.fine_events:
        dates = [d for d in (args.fine_around or "").split(",") if d]
        if args.fine_events:
            for e in json.load(open(args.fine_events))["events"]:
                if e["closestApproach"]["fromCentreKm"] <= args.fine_km:
                    dates.append(jd_iso_tdb(e["closestApproach"]["jdTdb"]).replace(" ", "T"))
        fine = fine_windows(dates, args.fine_days, args.fine_step)
        extra = [vectors(target, a, b, st, centre="500@10") for a, b, st in fine]
        have = {round(j, 6) for j in jd}
        add = [(j, p, v) for ej, ep, ev in extra for j, p, v in zip(ej, ep, ev) if round(j, 6) not in have and jd[0] < j < jd[-1]]
        add = sorted({round(a[0], 6): a for a in add}.values(), key=lambda a: a[0])
        if add:
            jd = np.concatenate([jd, [a[0] for a in add]])
            hpos = np.concatenate([hpos, [a[1] for a in add]])
            hvel = np.concatenate([hvel, [a[2] for a in add]])
            order = np.argsort(jd, kind="stable")
            jd, hpos, hvel = jd[order], hpos[order], hvel[order]
        n_fine = len(add)
        log(f"sub-daily samples: {len(add)} added in {len(fine)} window(s) ({args.fine_step}, +-{args.fine_days} d)")
    model = Model(jd_iso(jd[0])[:10], jd_iso(jd[-1] + 1)[:10], fine)
    sun = np.array([model.states["Sun"][round(j, 6)][0] for j in jd])
    sunv = np.array([model.states["Sun"][round(j, 6)][1] for j in jd])
    pos, vel = hpos + sun, hvel + sunv
    VEL = vel
    impulses_used = []
    if args.impulses:
        KICKS, impulses_used = load_impulses(args.impulses, jd, hpos, hvel)
        log(f"known impulses applied: {len(KICKS)} of the file's list inside the samples")
    t0 = time.time()
    steps, glitch_pairs = [], 0
    with Engine() as eng:
        arcs = segment(eng, model, jd, pos, hvel, args.srp, log)
        breaks = classify(eng, model, jd, pos, hvel, arcs, args.srp)
        if args.cadence:
            steps, glitch_pairs = detect_steps(eng, model, jd, pos, vel, hpos, hvel, args.cadence_min_ms)
        calls = eng.calls
    log(f"{len([a for a in arcs if 'i0' in a])} arcs, {len(breaks)} breaks, {calls} engine calls, {time.time() - t0:.0f} s")
    for b in breaks:
        log(f"  {b['after']} -> {b['before']}: {b['kind']}, dv {b['dvMs']} m/s, tail {b['tailOfBound']} of bound")
    spans = thrust_spans(jd, arcs, breaks, args.coast_min_days) if args.thrust_spans else None
    if spans is not None:
        log(f"{len(spans)} thrust span(s) (no coasting arc of {args.coast_min_days:g} d or more), "
            f"{sum(x['days'] for x in spans)} d, break dv {sum(x['breakDvMs'] for x in spans):.1f} m/s")
        for x in spans:
            log(f"  {x['from']} .. {x['to']} ({x['days']} d){' short' if x['short'] else ''}: break dv {x['breakDvMs']} m/s")
    cadence = cadence_runs(steps) if args.cadence else None
    if cadence is not None:
        log(f"{len(steps)} impulsive step(s) of {args.cadence_min_ms} m/s or more ({glitch_pairs} single-sample "
            f"velocity glitch pair(s) set aside), {len(cadence)} cadence run(s)")
        for c in cadence:
            log(f"  {c['from']} .. {c['to']}: {c['count']} steps, every {c['medianSpacingDays']} d "
                f"({c['spacingRangeDays'][0]}-{c['spacingRangeDays'][1]}), median {c['medianDvMs']} m/s")
    if args.json:
        real = [a for a in arcs if "i0" in a]
        out = {
            "flight": args.flight, "target": target, "engine": open(os.path.join(ROOT, "engine", "VERSION")).read().strip(),
            "tool": "tools/arc_fit.py", "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bound": BOUND_JSON, "srp": args.srp,
            "model": "engine/nbody.js rkf78 tol 1e-12; Sun 1PN; Sun, Mercury, Venus, Earth (J2-J5), Moon, "
                     "Mars-Pluto barycentres from Horizons at each arc start; DE440 GMs"
                     + ("; SRP (engine srp, cannonball), beta fitted per arc" if args.srp else ""),
            "horizons": {"revised": hd["revised"], "fitThrough": hd["fitThrough"], "fitLine": hd["fitLine"],
                         "kernels": hd["kernels"], "centre": "500@10 (craft) + Horizons Sun about 500@0", "step": "1 d", "timeScale": "times UTC; samples on Horizons' daily TDB grid"},
            "samples": {"first": jd_iso(jd[0]), "last": jd_iso(jd[-1]), "n": int(len(jd))},
            "arcs": [{"start": jd_iso(jd[a["i0"]]), "end": jd_iso(jd[a["i1"]]), "days": int(round(jd[a["i1"]] - jd[a["i0"]])),
                      "stateAU": [float(q) for q in a["fit"]["state"]], "epochJdTdb": float(jd[a["i0"]]),
                      "beta": float(a["fit"]["beta"]),
                      "maxKm": round(float(np.linalg.norm(a["fit"]["res"], axis=1).max()), 1),
                      "rmsKm": round(float(np.sqrt((np.linalg.norm(a["fit"]["res"], axis=1) ** 2).mean())), 1),
                      "outliers": [jd_iso(jd[i]) for i in a["outliers"]]} for a in real],
            "skipped": [jd_iso(jd[a["skip"]]) for a in arcs if "skip" in a],
            "breaks": breaks,
        }
        # Options added for the first audit batch: keys appear only when the option was used.
        if mass_hist:
            out["srpSpec"] = {"cr": mass_hist.cr, "areaM2": mass_hist.area0, "massKg": mass_hist.mass0,
                              "betaAtStart": mass_hist.beta(-1e9), "fitted": False}
            if mass_hist.points:
                out["massHistory"] = mass_hist.table()
            out["model"] += "; SRP fixed from the specification (beta not fitted)"
        if SRP_MODEL:
            out["srpModel"] = {"block": SRP_MODEL, "file": args.srp_model, "massHistory": args.mass_history,
                               "fittedBy": srp_model_doc.get("tool"), "fitCommit": srp_model_doc.get("commit"), "fitted": False}
            out["model"] += "; SRP fixed from a law (engine 0.21.0 srp forms; not fitted per arc)"
        if spans is not None:
            out["thrustSpans"] = {"coastMinDays": args.coast_min_days, "spans": spans}
        if args.cadence:
            out["steps"] = {"minMs": args.cadence_min_ms, "count": len(steps), "glitchPairsDropped": glitch_pairs, "list": [
                dict(t=jd_iso(x["jd"]), **{k: x[k] for k in ("dvMs", "rtn")}) for x in steps], "cadence": cadence}
        if args.impulses:
            out["impulsesApplied"] = impulses_used
        if args.screen_velocity:
            out["velocityScreen"] = screened
        if fine:
            out["fineSamples"] = {"windows": [{"start": a, "stop": b, "step": st} for a, b, st in fine], "n": n_fine}
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        log(f"wrote {args.json}")


if __name__ == "__main__":
    main()
