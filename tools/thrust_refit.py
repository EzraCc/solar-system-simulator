#!/usr/bin/env python3
"""Refit a craft's thrust model (tools/thrust_model.py) inside the engine's own coasts.

thrust_model.py fits each span of thrust alone, from the Horizons state just before it and with Horizons' planets.
The app flies one coast from flyby to flyby through many spans, on its own planets, so what each fit leaves (a few
mm/s to cm/s) adds up: BepiColombo left the bound by up to 109 times. Here the spans are fitted in the order they
are flown:

1. Stretches run from anchor to anchor: the start, each closest approach to a planet (where the path has a fix;
   planet_encounters.closest_passes finds them), and the end. Each starts from the Horizons state at its anchor.
2. Inside one, each span is fitted from the state the MODEL has reached, over Horizons' positions through the span
   and the coast after it, to the next span. So a span makes up what the one before left, as navigators do, and
   nothing builds up. A window still over --refine of the bound gets the push that explains it, if one does (the
   detector skips the days near a planet, where navigators correct a flyby), or a steering knot.
3. The numbers are held near the first fit's (a prior: 10 mN, 1 degree, 0.1 day, 0.1 m/s; a burn's time is kept), so a correction can't
   turn into thrust the engines don't have.
4. --fit-area: first, the effective area for light pressure as a law of distance (arrays tilt away from the Sun near
   it), from every thrust-free gap of --gap-days or longer together, with the model's mass history.

A power-limited engine (thrust.power, e.g. Dawn's and Psyche's: thrust_model.py --power) keeps its law: each arc's
magnitude is then a throttle of min(fmax, f1 r^-n), never over 1, and the xenon is counted at the craft's own distance.

After each pass the mass is counted again (thrust_model.advance_mass): a few kilograms move every later arc, so the
fit repeats (--passes). Then every stretch is flown once more, whole, with the
final model. The bound here is the audit's cruise bound (60 s along the path, 1,000 km off it); pull_horizons.py
has the last word when it places the fixes.

    tools/.venv/bin/python tools/thrust_refit.py bepicolombo --physical staging/bepicolombo/thrust-model-physical.json \\
        --srp 1.3,30.2 --module-left 2026-09-03T12:20:00Z,1557.5 --fit-area 0.33,0.45,0.65,1.05 --kick 2026-09-24T13:05:00Z \\
        --out staging/bepicolombo/thrust-refit-physical.json

    tools/.venv/bin/python tools/thrust_refit.py dawn --physical staging/dawn/thrust-model-power-physical.json \\
        --srp 1.3,40 --stop 2011-05-01 --out staging/dawn/thrust-refit-physical.json

Report only: nothing under data/ is written.
"""
import argparse
import concurrent.futures as cf
import contextlib
import copy
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arc_fit as af  # noqa: E402
import clean_record  # noqa: E402
import coast_kicks as ck  # noqa: E402
import horizons_fit as hf  # noqa: E402
import pull_horizons as ph  # noqa: E402
import thrust_fit as tf  # noqa: E402
import thrust_model as tm  # noqa: E402

AU_KM, DAY = af.AU_KM, af.DAY
POS_KM, VEL_MMS = 10.0, 10.0      # residual scales
PRIOR_STEPS = 10.0                # the prior, in thrust_model.Model.vector's steps (1 mN, 0.1 deg, 0.01 d, 0.01 m/s)
SPAN_GAP = 2.0                    # days without thrust that part two spans
TIMING_S, SHAPE_KM = 60.0, 1000.0
SAME = 1.0 / 86400                # days: thrust files hold whole seconds, so an edge this near an anchor is at it

RUN_JS = r"""
async (a) => {
  const C = await import('/engine/coastlegs.js');
  const base = C.coastForces({ physical: a.phys }, { type: 'lambert', model: 'nbody', forces: { thrust: false } });
  const mass = C.massSchedule({ physical: a.phys });
  const lo = Math.min(a.t, ...a.times), hi = Math.max(a.t, ...a.times), key = lo + ':' + hi;
  if (!window.__tab || window.__tab.key !== key) window.__tab = { key, table: C.planetTable(lo - 1, hi + 1, C.PLANET_TABLE_DAYS, true, base.bodies) };
  const P = [], V = [];
  for (const part of a.parts) {
    const F = { ...base, thrust: part.spans.length || part.kicks.length ? { frame: 'rtn', spans: part.spans, kicks: part.kicks, massKg: mass } : null };
    let s = { t: a.t, pos: a.pos, vel: a.vel };
    const p = [], v = [];
    for (const t of a.times) {
      const r = C.integrateCoast({ ...F, t0: s.t, pos: s.pos, vel: s.vel, t1: t, table: window.__tab.table }), k = r.ts.length - 1;
      s = { t, pos: r.P[k], vel: r.V[k] };
      p.push(s.pos); v.push(s.vel);
    }
    P.push(p); V.push(v);
  }
  return { P, V };
}
"""


def tt(jd):
    return float(jd - af.J2000_JD)


def place_small(eng, bodies):
    """Put asteroids where the mission's files have them ({key: rows}), for a craft they pull on (physical.smallBodies)."""
    if bodies:
        eng.page.evaluate("""async (b) => { const E = await import('/engine/index.js'); E.setSmallBodyFixes({ bodies: b }); }""",
                          {k: {"fixes": rows, "windows": [{"from": rows[0][0] - af.J2000_JD, "to": rows[-1][0] - af.J2000_JD, "flight": "", "ca": 0}]}
                           for k, rows in bodies.items()})


def fly(eng, phys, jd0, pos, vel, jds, models):
    """Positions (AU) and velocities (AU/day) [model, time, 3] of each model at jds, from one state."""
    out = eng.page.evaluate(RUN_JS, {"phys": phys, "t": tt(jd0), "pos": list(map(float, pos)), "vel": list(map(float, vel)),
                                     "times": [tt(j) for j in jds], "parts": [m.engine() for m in models]})
    return np.array(out["P"]), np.array(out["V"])


def of_bound(P, pos, vel):
    """Miss as a fraction of the cruise bound: timing along the path over 60 s, the rest over 1,000 km."""
    d = (P - pos) * AU_KM
    v = vel * AU_KM / DAY
    n = np.linalg.norm(v, axis=1)
    along = (d * v).sum(axis=1) / n
    off = np.linalg.norm(d - (along / n)[:, None] * v, axis=1)
    return np.maximum(np.abs(along) / n / TIMING_S, off / SHAPE_KM), np.linalg.norm(d, axis=1)


# ------------------------------------------------------------------ the model as spans
def load_models(thrust):
    """physical.thrust -> spans [(first, last, Model)], parted where nothing fires for SPAN_GAP days."""
    j = lambda s: float(af.parse_utc_to_tdb_jd(s.rstrip("Z").replace("T", " ")))  # noqa: E731
    items = [(min(j(p) for p, _ in a["on"]), max(j(q) for _, q in a["on"]), "arc",
              {"tRef": j(a["tRef"]), "on": sorted([j(p), j(q)] for p, q in a["on"]), "mag": list(a["throttle"] if "throttle" in a else a["thrustMn"]),
               "alpha": list(a["alphaDeg"]), "beta": list(a["betaDeg"])}) for a in thrust.get("arcs", [])]
    items += [(j(q["t"]), j(q["t"]), "kick", {"t": j(q["t"]), "dv": list(q["dvMs"]), "kind": q.get("kind"), "free": bool(q.get("free"))}) for q in thrust.get("kicks", [])]
    spans = []
    for a, b, what, x in sorted(items, key=lambda i: i[0]):
        if not spans or a - spans[-1][1] > SPAN_GAP:
            spans.append([a, b, [], []])
        spans[-1][1] = max(spans[-1][1], b)
        spans[-1][2 if what == "arc" else 3].append(x)
    return [(a, b, tm.Model(arcs, kicks)) for a, b, arcs, kicks in spans]        # intervals in time order


def join(models):
    return tm.Model([a for m in models for a in m.arcs], [q for m in models for q in m.kicks])


# ------------------------------------------------------------------ one span
def find_kick(eng, phys, state, jds, pos, vel, m, at=None):
    """A push the model lacks: at each day of the window (or at `at`), the delta-v that leaves least (the misses are
    linear in it). Returns the model with the best one added. It carries free: no prior holds it."""
    ts = [at] if at else list(np.arange(np.ceil(state[0] * 2) / 2 + 0.25, jds[-1] - 1, 1.0))
    if not ts:
        return None
    models = [m] + [tm.Model(m.arcs, m.kicks + [{"t": t, "dv": list(e), "kind": "short"}]) for t in ts for e in np.eye(3)]
    P, _ = fly(eng, phys, *state, jds, models)
    r0 = (P[0] - pos).ravel() * AU_KM
    best = None
    for k, t in enumerate(ts):
        J = np.stack([(P[1 + 3 * k + c] - P[0]).ravel() * AU_KM for c in range(3)], axis=1)
        dv = -np.linalg.lstsq(J, r0, rcond=None)[0]
        left = float(np.sum((r0 + J @ dv) ** 2))
        if best is None or left < best[0]:
            best = (left, t, dv)
    out = tm.Model(copy.deepcopy(m.arcs), copy.deepcopy(m.kicks) + [{"t": float(best[1]), "dv": [float(x) for x in best[2]], "kind": "short", "free": True, "found": at is None}])
    return out


def fit_span(eng, phys, state, jds, pos, vel, m, iters):
    """Levenberg-Marquardt on positions and velocities at jds, from state (jd, pos, vel), with the prior."""
    free = [bool(q.get("free")) for q in m.kicks]
    flags = [{k: q[k] for k in ("free", "found") if q.get(k)} for q in m.kicks]
    m = copy.deepcopy(m)
    m.window = (state[0], float(jds[-1]))
    m.tidy()
    v0, steps = m.vector()
    v = v0.copy()
    hold = np.ones(len(v)) / PRIOR_STEPS
    for k, q in enumerate(m.kicks):       # a kick's four numbers are the vector's last: its time, then R, T, N
        i = len(v) - 4 * (len(free) - k)
        if free[k]:
            hold[i:i + 4] = 1e-6
        if not q.get("found"):
            hold[i] = 1e4                 # the time is known (the step in Horizons' velocity): sliding it would only hide error
    kms = AU_KM / DAY

    def res(P, V, vec):
        return np.concatenate([((P - pos) * AU_KM / POS_KM).ravel(), ((V - vel) * kms * 1e6 / VEL_MMS).ravel(), (vec - v0) / steps * hold])
    P, V = fly(eng, phys, *state, jds, [m])
    r = res(P[0], V[0], v)
    cost, lam = float(r @ r), 1e-3
    for _ in range(iters):
        trial = [m.with_vector(v + steps * e) for e in np.eye(len(v))]
        P, V = fly(eng, phys, *state, jds, trial)
        J = np.stack([res(P[k], V[k], v + steps * e) - r for k, e in enumerate(np.eye(len(v)))], axis=1)
        H, g, gain = J.T @ J, J.T @ r, 0.0
        for _ in range(8):
            d = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), g)
            mt = m.with_vector(v + steps * d)
            vt = mt.vector()[0]
            P, V = fly(eng, phys, *state, jds, [mt])
            rt = res(P[0], V[0], vt)
            if float(rt @ rt) < cost:
                gain = 1 - float(rt @ rt) / cost
                m, v, r, cost, lam = mt, vt, rt, float(rt @ rt), max(lam / 5, 1e-9)
                break
            lam *= 10
        if gain < 0.01:
            break
    for q, was in zip(m.kicks, flags):
        q.update(was)
    return m, cost


# ------------------------------------------------------------------ one stretch, anchor to anchor
def stretch(job):
    """Fit (or only fly) the spans between two anchors. Runs in its own process with its own browser."""
    phys, (jd, pos, vel), spans, opt = job
    tm.POWER, tm.SHORT_ISP = opt["power"], opt["shortIsp"]          # a worker has its own copy of the module
    with ck.Engine() as eng:
        place_small(eng, opt["small"])
        def ratio_of(models, i0, state, idx):
            P, _ = fly(eng, phys, *state, jd[idx], [join(models)])
            r, km = of_bound(P[0], pos[idx], vel[idx])
            k = int(np.argmax(r))
            return float(r[k]), float(km.max()), float(jd[idx][k])
        whole = np.arange(1, len(jd))
        start = (float(jd[0]), pos[0], vel[0])
        out = {"from": af.jd_iso(jd[0]), "to": af.jd_iso(jd[-1]), "before": ratio_of([s[2] for s in spans], 0, start, whole)}
        if opt["flyOnly"]:
            return out, [s[2] for s in spans]
        state, done, rows = start, [], []
        for k, (a, b, m) in enumerate(spans):
            nxt = spans[k + 1][0] - 0.5 if k + 1 < len(spans) else jd[-1]
            idx = np.nonzero((jd > state[0] + 1e-6) & (jd <= nxt))[0]
            if not len(idx):
                raise SystemExit(f"no Horizons samples for the span at {af.jd_iso(a)}")
            for q in [q for q in m.kicks if q.get("free") and not any(q["dv"])]:       # a burn known by its date only
                m = find_kick(eng, phys, state, jd[idx], pos[idx], vel[idx], tm.Model(m.arcs, [x for x in m.kicks if x is not q]), q["t"])
                m.kicks[-1]["kind"] = q["kind"]
            m1, cost = fit_span(eng, phys, state, jd[idx], pos[idx], vel[idx], m, opt["iters"])
            knots, found = 0, []
            for _ in range(opt["knots"]):
                P, _ = fly(eng, phys, *state, jd[idx], [m1])
                r, _ = of_bound(P[0], pos[idx], vel[idx])
                if r.max() <= opt["refine"]:
                    break
                # a push the detector never saw (it skips the days near a planet), or steering that needs a knot
                cands = [("kick", find_kick(eng, phys, state, jd[idx], pos[idx], vel[idx], m1)), ("knot", tm.split_worst(m1, float(jd[idx][int(np.argmax(r))])))]
                fits = [(what, *fit_span(eng, phys, state, jd[idx], pos[idx], vel[idx], c, opt["iters"])) for what, c in cands if c is not None]
                if not fits:
                    break
                what, m2, c2 = min(fits, key=lambda f: f[2])
                if c2 > 0.3 * cost:
                    break
                if what == "kick":
                    q = m2.kicks[-1]
                    found.append([af.jd_iso(q["t"]), round(float(np.linalg.norm(q["dv"])), 3)])
                else:
                    knots += 1
                m1, cost = m2, c2
            P, V = fly(eng, phys, *state, jd[idx], [m1])
            r, km = of_bound(P[0], pos[idx], vel[idx])
            rows.append({"from": af.jd_iso(a), "to": af.jd_iso(b), "ofBound": round(float(r.max()), 3), "maxKm": round(float(km.max()), 1), "knots": knots, "found": found})
            state = (float(jd[idx][-1]), P[0][-1], V[0][-1])
            done.append(tm.in_order(m1))
        out["after"] = ratio_of(done, 0, start, whole)
        out["spans"] = rows
        return out, done


def gap_misses(job):
    """A thrust-free gap flown from its Horizons state: the misses (km) with the law's areas, and with each raised by
    a tenth, over the gap's days squared, so a long gap doesn't drown the short ones."""
    phys, (jd, pos, vel), byr = job
    with ck.Engine() as eng:
        def run(tab):
            p = dict(phys, srp=dict(phys["srp"], areaM2={"byR": tab}))
            return (fly(eng, p, jd[0], pos[0], vel[0], jd[1:], [tm.Model([], [])])[0][0] - pos[1:]).ravel() * AU_KM
        r0 = run(byr)
        J = [(run([[r, a * 1.1 if k == n else a] for k, (r, a) in enumerate(byr)]) - r0) / (0.1 * byr[n][1]) for n in range(len(byr))]
    return r0, np.array(J).T


def fit_area(pool, phys, gaps, byr):
    """Areas at the law's distances, by least squares over every gap (the misses are linear in them), robust to a gap
    with an unlisted push in it (Huber weights)."""
    out = list(pool.map(gap_misses, [(phys, g, byr) for g in gaps]))
    w0 = [1 / (g[0][-1] - g[0][0]) ** 2 for g in gaps]
    a = np.array([q[1] for q in byr])
    d = np.zeros(len(byr))
    hub = np.ones(len(gaps))
    for _ in range(20):
        H = sum(h * w * w * J.T @ J / len(r) for h, w, (r, J) in zip(hub, w0, out))
        g = sum(h * w * w * J.T @ r / len(r) for h, w, (r, J) in zip(hub, w0, out))
        d = -np.linalg.solve(H + 1e-9 * np.trace(H) * np.eye(len(d)), g)
        rms = np.array([w * np.sqrt(np.mean((r + J @ d) ** 2)) for w, (r, J) in zip(w0, out)])
        hub = np.minimum(1, 1.5 * np.median(rms) / np.maximum(rms, 1e-12))
    peak = lambda x: float(np.linalg.norm(x.reshape(-1, 3), axis=1).max())  # noqa: E731
    rows = [{"from": af.jd_iso(g[0][0]), "to": af.jd_iso(g[0][-1]), "rAu": [round(float(f(np.linalg.norm(g[1], axis=1))), 2) for f in (np.min, np.max)],
             "missKm": round(peak(r), 1), "leftKm": round(peak(r + J @ d), 1), "weight": round(float(h), 2)} for g, (r, J), h in zip(gaps, out, hub)]
    return [[r, round(float(x), 2)] for (r, _), x in zip(byr, a + d)], rows


def at_midnight(d):
    """0h UTC, or 0h TDB: the grid of a record read from held rows."""
    return any(abs((q - dt.timedelta(hours=12)).timestamp() % 86400 - 43200) < 0.01 for q in (d, d + dt.timedelta(seconds=hf.tdb_minus_utc_s(d))))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("flight")
    ap.add_argument("--physical", required=True, help="thrust_model.py's --physical file (mass, thrust)")
    ap.add_argument("--srp", required=True, metavar="CR,AREA", help="light pressure: reflectivity and first-guess effective area, m^2")
    ap.add_argument("--module-left", metavar="T,KG", help="a module of KG leaves at T (UTC): the mass drops, and the area after it is fitted as a share of the law's")
    ap.add_argument("--fit-area", metavar="R,R,...", help="fit the area as a law of distance: its values at these distances, AU, from the thrust-free gaps")
    ap.add_argument("--gap-days", type=float, default=30.0)
    ap.add_argument("--kick", action="append", default=[], metavar="T", help="a burn the first fit doesn't cover, at T (UTC): its delta-v is fitted freely")
    ap.add_argument("--passes", type=int, default=3, help="fits, each with the mass the last one left")
    ap.add_argument("--start", help="first anchor, UTC (default: 3 days after the plan's start)")
    ap.add_argument("--checked", action="store_true", help="read the record from the mission's checked files (tools/clean_record.py), "
                                                                  "between --start and --stop even outside the plan")
    ap.add_argument("--plan", metavar="FILE", help="the mission's own plan, as pull_horizons.py takes it (default: its entry in PLANS)")
    ap.add_argument("--small-bodies", metavar="KEY,KEY", help="asteroids that pull on the craft (vesta,ceres), placed a fix a day from the mission's files (with --checked)")
    ap.add_argument("--stop", help="last anchor, UTC (default: the plan's end); needed where the thrust model ends sooner")
    ap.add_argument("--short-kick-isp", type=float, help="short kicks take xenon at this Isp (s): a craft with no chemical engine, as thrust_model.py")
    ap.add_argument("--refine", type=float, default=0.6, help="add a missed push or a steering knot where a span is over this fraction of the bound")
    ap.add_argument("--knots", type=int, default=3)
    ap.add_argument("--iters", type=int, default=10)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    args = ap.parse_args()
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    commit = tf.git_head()
    src = json.load(open(args.physical))
    T = src["thrust"]
    if T.get("power"):
        tm.POWER = {"fmax": T["power"]["fmaxMn"], "f1": T["power"]["f1Mn"], "n": T["power"]["n"]}
    if any(bool(tm.POWER) != ("throttle" in a) for a in T["arcs"]):
        raise SystemExit("thrust.power goes with arcs that have a throttle, and only with those")
    tm.SHORT_ISP = args.short_kick_isp

    # Horizons, as pull_horizons.py samples it (archived responses): 6-hourly, and the anchors' own states
    plan = ph.plan_for(args.flight, args.plan)
    cruise = dict(plan["cruise"])
    if args.checked:        # the mission's own files hold any stretch: a second cruise past the plan's end too
        cruise.update({k: v for k, v in (("start", args.start), ("stop", args.stop)) if v})
        a, b = hf.utc(cruise["start"]), hf.utc(cruise["stop"])
        cruise["breaks"] = [x for x in cruise.get("breaks", []) if a < hf.utc(x["t"]) < b]      # a piece ends at a break: the jump isn't in it
    pull, zones, t_h = ph.cruise_truth(cruise, plan["target"], True, args.flight if args.checked else None)
    ds, _, pos, vel = pull.arrays(until=min(t_h, hf.utc(args.stop)) if args.stop else t_h)
    cas = ph.closest_approaches(ds, pos, zones, vel)
    t0 = hf.utc(args.start) if args.start else next(d for d in ds if (d - ds[0]).days >= 3 and d.hour % 6 == 0 and d.minute == 0)
    t0 = min(ds, key=lambda d: abs(d - t0)) if min(abs(d - t0) for d in ds) < dt.timedelta(seconds=90) else t0       # rows held on TDB
    anchors = [t0] + [c["tGrid"] for c in cas if t0 < c["tGrid"] < ds[-1]] + [ds[-1]]
    keep = [i for i, d in enumerate(ds) if d in anchors or (d >= t0 and at_midnight(d))]
    jd = np.array([hf.tdb_jd(ds[i]) for i in keep]); pos, vel = pos[keep], vel[keep]
    dist = np.linalg.norm(pos, axis=1)
    tm.R_OF = lambda j: float(np.interp(j, jd, dist))
    for k in args.kick:
        T["kicks"].append({"t": k, "dvMs": [0.0, 0.0, 0.0], "kind": "chemical", "free": True})
    firing = load_models(T)
    anchors = [d for d in anchors if not any(a + SAME < hf.tdb_jd(d) < b - SAME for a, b, _ in firing)]     # a distant pass under thrust
    aj = [hf.tdb_jd(d) for d in anchors]
    log(f"{args.flight}: {len(aj) - 1} stretches, anchors " + ", ".join(f"{d:%Y-%m-%d}" for d in anchors))

    cr, area = (float(x) for x in args.srp.split(","))
    left = (args.module_left.split(",")[0], float(args.module_left.split(",")[1])) if args.module_left else None
    spans = load_models(T)
    law, share = ([[float(r), area] for r in args.fit_area.split(",")] if args.fit_area else None), 0.5

    def srp_now():
        if not left:
            return {"cr": cr, "areaM2": {"byR": law} if law else area}
        first = src["mass"][0]["t"]
        return {"cr": cr, "areaM2": {"byR": law or [[1.0, area]], "scale": [{"t": first, "k": 1}, {"t": left[0], "k": 1}, {"t": left[0], "k": share}]}}

    def with_module(rows):
        """The mass points with the module's step in them."""
        if not left:
            return rows
        a, b = [p for p in rows if p["t"] <= left[0]], [p for p in rows if p["t"] > left[0]]
        how = f"a module of {left[1]:g} kg leaves"
        return a + [{"t": left[0], "kg": a[-1]["kg"], "kind": "calculated", "how": how}, {"t": left[0], "kg": round(a[-1]["kg"] - left[1], 2), "kind": "calculated", "how": how}] \
            + [dict(p, kg=round(p["kg"] - left[1], 2)) for p in b]
    phys = {"mass": with_module(src["mass"]), "srp": srp_now()}
    small = {}
    if args.small_bodies:
        if args.fit_area or not args.checked:
            raise SystemExit("--small-bodies goes with --checked, and not with --fit-area")
        phys["smallBodies"] = args.small_bodies.split(",")
        days = [ds[0] + k * dt.timedelta(days=1) for k in range(-5, (ds[-1] - ds[0]).days + 7)]
        small = {k: clean_record.asteroid_fixes(args.flight, k.capitalize(), days) for k in phys["smallBodies"]}
        small = {k: rows for k, rows in small.items() if rows}      # none in its file: too far away to matter
    pool = cf.ProcessPoolExecutor(max_workers=args.jobs)
    gaps = []
    if law:
        end = hf.tdb_jd(hf.utc(left[0])) if left else jd[-1]
        edges = sorted([(a, b) for a, b, _ in spans] + [(a - 3, a + 3) for a in aj] + ([(end, end)] if left else []) )
        old, new, prev = [], [], None
        for a, b in edges:
            if prev is not None and a - prev >= (args.gap_days if prev < end else 15):
                sel = (jd >= prev + 0.5) & (jd <= a - 0.5)
                sel &= (np.arange(len(jd)) % 4 == 0)
                (new if prev >= end else old).append((jd[sel], pos[sel], vel[sel]))
            prev = b if prev is None else max(prev, b)
        for _ in range(2):          # the smooth curve through the points isn't quite linear in them
            law, gaps = fit_area(pool, phys, old, law)
        for g in gaps:
            log(f"  gap {g['from'][:10]} .. {g['to'][:10]}, {g['rAu'][0]:.2f}-{g['rAu'][1]:.2f} AU: {g['missKm']:,.0f} km off, {g['leftKm']:,.0f} left, weight {g['weight']}")
        if new:
            flat, rows = fit_area(pool, phys, new, [[0.4, area * share]])
            at = float(np.median([np.median(np.linalg.norm(g[1], axis=1)) for g in new]))
            share = round(flat[0][1] / float(np.interp(at, [q[0] for q in law], [q[1] for q in law])), 3)
            gaps += rows
            log(f"after the module left: {flat[0][1]} m^2 at {at:.2f} AU, {share} of the law ({'; '.join(str(g['missKm']) + ' km off, ' + str(g['leftKm']) + ' left' for g in rows)})")
        log("effective area by distance: " + ", ".join(f"{a:.1f} m^2 at {r} AU" for r, a in law))
        phys["srp"] = srp_now()

    def jobs_for(models, p, fly_only):
        out = []
        for a, b in zip(aj, aj[1:]):
            sel = (jd >= a - 1e-9) & (jd <= b + 1e-9)
            mine = [s for s in models if a <= s[0] < b]
            for s in mine:
                if s[1] > b + SAME:
                    raise SystemExit(f"thrust from {af.jd_iso(s[0])} runs through the anchor at {af.jd_iso(b)}")
            out.append((p, (jd[sel], pos[sel], vel[sel]), mine, {"flyOnly": fly_only, "iters": args.iters, "knots": args.knots, "refine": args.refine,
                                                                          "power": tm.POWER, "shortIsp": tm.SHORT_ISP, "small": small}))
        return out
    dropped = [s[2] for s in spans if s[0] < aj[0]]
    if dropped:
        log(f"{len(dropped)} spans before the first anchor kept as they were")
    begun = lambda m: min([a["on"][0][0] for a in m.arcs] + [q["t"] for q in m.kicks])  # noqa: E731
    ended = lambda m: max([a["on"][-1][1] for a in m.arcs] + [q["t"] for q in m.kicks])  # noqa: E731
    first, news = None, []
    how = next((p["how"] for p in src["mass"] if p.get("how")), "")
    for n in range(args.passes):
        done = list(pool.map(stretch, jobs_for(spans, phys, False)))
        first = first or [r for r, _ in done]
        news += [f for r, _ in done for q in r["spans"] for f in q["found"]]
        models = dropped + [m for _, ms in done for m in ms]
        # the mass, counted again with the refitted thrust
        mass, points, used = src["mass"][0]["kg"], [], {"xenon": 0.0, "chemical": 0.0}
        for m in models:
            mass, pts, u = tm.advance_mass(m, mass, T["isp"], T.get("ispChem"))
            points += pts
            for k in used:
                used[k] += u[k]
        rows, last = [src["mass"][0]], src["mass"][0]["kg"]
        for k, (t, kg) in enumerate(points):
            if abs(kg - last) > 0.005 or k == len(points) - 1:
                rows += [{"t": tf.utc_iso(points[k - 1][0]), "kg": round(last, 2), "kind": "calculated", "how": how}] if k and rows[-1]["t"] != tf.utc_iso(points[k - 1][0]) else []
                rows.append({"t": tf.utc_iso(t), "kg": round(kg, 2), "kind": "calculated", "how": how})
                last = kg
        rows = with_module(rows)
        phys["mass"] = rows
        log(f"pass {n + 1}: worst {max(r['after'][0] for r, _ in done):.2f} of the bound with the mass before it; {rows[-1]['kg']:.1f} kg at the end")
        spans = [(begun(m), ended(m), m) for m in models if begun(m) >= aj[0]]
    final = [r for r, _ in pool.map(stretch, jobs_for(spans, phys, True))]
    pool.shutdown()
    for r, f in zip(first, final):
        log(f"  {r['from'][:10]} .. {r['to'][:10]}: {r['before'][0]:7.2f} of the bound -> {f['before'][0]:5.2f} ({f['before'][1]:,.0f} km, worst {af.jd_iso(f['before'][2])[:10]}); "
            f"{len(r['spans'])} spans, {sum(q['knots'] for q in r['spans'])} new knots")
    for t, dv in news:
        log(f"  a push the first fit had missed: {t} UTC+69 s, {dv} m/s")
    arcs = sorted([a for m in models for a in m.arcs], key=lambda a: a["on"][0][0])
    kicks = sorted([q for m in models for q in m.kicks], key=lambda q: q["t"])
    peak = max((abs(tm.poly_val(a["mag"], t - a["tRef"])) * (tm.power_cap(tm.R_OF(t)) if tm.POWER else 1) for a in arcs for iv in a["on"] for t in iv), default=0.0)
    log(f"{len(arcs)} arcs, {len(kicks)} kicks; most thrust {peak:.0f} mN; xenon {used['xenon']:.1f} kg, chemical {used['chemical']:.1f} kg; {rows[-1]['kg']:.1f} kg at the end")
    cmd = "tools/.venv/bin/python tools/thrust_refit.py " + " ".join(sys.argv[1:])
    thrust = {"frame": "rtn", **({"power": T["power"]} if tm.POWER else {}),
              "arcs": [{"tRef": tf.utc_iso(a["tRef"]), "on": [[tf.utc_iso(p), tf.utc_iso(q)] for p, q in a["on"]],
                        **({"throttle": [round(c, 7) for c in a["mag"]]} if tm.POWER else {"thrustMn": [round(c, 4) for c in a["mag"]]}), "alphaDeg": [round(c, 6) for c in a["alpha"]],
                        "betaDeg": [round(c, 6) for c in a["beta"]]} for a in arcs],
              "kicks": [{"t": tf.utc_iso(q["t"]), "dvMs": [round(x, 4) for x in q["dv"]], "kind": q["kind"]} for q in kicks],
              "isp": T["isp"], "ispChem": T.get("ispChem"), "source": "derived", "tool": "tools/thrust_refit.py", "commit": commit, "command": cmd,
              "refitted": [[hf.iso(anchors[0]), hf.iso(anchors[-1])]],          # no other tool adds a push in here (pull_horizons.py)
              "how": "engine arcs and kicks refitted in flight order inside the engine's own coasts, each from the state the model had reached; "
                     f"first fit: {T['tool']} at {T['commit']}"}
    json.dump({"mass": rows, "massSummary": {"startKg": rows[0]["kg"], "endKg": rows[-1]["kg"], "xenonKg": round(used["xenon"], 1), "chemicalKg": round(used["chemical"], 1)},
               "srp": phys["srp"], **({"smallBodies": phys["smallBodies"]} if small else {}), "thrust": thrust}, open(args.out, "w"), indent=1)
    if args.report:
        with contextlib.suppress(OSError):
            os.makedirs(os.path.dirname(args.report) or ".", exist_ok=True)
        json.dump({"flight": args.flight, "commit": commit, "engine": hf.engine_version(), "command": cmd, "gaps": gaps, "srp": phys["srp"],
                   "stretches": [dict(r, before=b["before"], final=f["before"]) for b, (r, _), f in zip(first, done, final)], "found": news}, open(args.report, "w"), indent=1)
    log(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
