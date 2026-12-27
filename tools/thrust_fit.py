#!/usr/bin/env python3
"""Ion (low-thrust) engines from JPL Horizons states: thrust per day, mass
loss and a check of the result by integration (engine 0.19.0, particle
`thrust`; docs/TODO.md §0 "Ion engines"; plan:
staging/bepicolombo/ion-thrust-plan.md).

Horizons' states of a thrusting craft (ESA's or NASA's reconstructed
trajectory) have the thrust in them. This takes it back out:

1. **One-day thrust.** From each daily Horizons state, integrate the craft
   one day with the engine's n-body physics (engine/nbody.js, RKF 7(8)):
   the Sun with its 1PN term, Mercury, Venus, Earth (J2-J5), the Moon and
   the Mars..Pluto barycentres from Horizons, and radiation pressure from
   the craft's specification (cr, area, and the mass found here). What the
   next Horizons velocity has that the integration lacks is that day's
   push: delta-v, taken as a constant acceleration in the RTN frame (R
   from the Sun, T along the motion, N along r x v) at the middle of the
   day. Each day is then refined (Newton, --iterations): integrated again
   with its own thrust, and what is still missing added, so the gravity of
   the thrust's own displacement is in it too.
2. **Kinds.** A day's push is `ion` (within what the engines can give:
   --max-thrust-n over the mass), `impulse` (more than that in one day: a
   chemical burn) or quiet (under --min-dv). Days after --ion-off are never
   ion (ESA switched BepiColombo's engines off on 2026-06-15). A day whose
   straight line between its two samples passes inside a planet's 1%
   sphere (its pull over 1% of the Sun's, as the audits' event points) is
   `flyby`: no thrust is taken from it, since a one-day step past a close
   flyby misses the bend (false "impulses" of 20-50 m/s at BepiColombo's
   200 km Mercury passes); coast legs keep their fixes there anyway. A span
   of at most --small-days days whose mean thrust is under --min-ion-n
   (the T6's lowest setting, 75 mN) is `small`: a push too weak and short
   to be an ion arc (thruster tests, wheel offloads, trajectory-kernel
   seams); it stays in the thrust table but takes no xenon.
3. **Mass.** The rocket equation day by day, m1 = m0 exp(-dv / (Isp g0)),
   from --mass0 at --mass-at, with the Isp given (default 4,300 s: the T6
   ground test with the optimized neutralizer, Snyder et al. 2010, and
   ESOC's fuel-budget ratios, Jehn et al. 2011: see the plan). The spread
   over --isp-range is reported, since no flight Isp is published. The
   force each day is then F = m a: the check against the hardware (up to
   290 mN for BepiColombo's module, falling with array power).
   Chemical impulses take propellant at --isp-chem if given; otherwise
   they leave the mass alone and are listed.
4. **Spans.** Consecutive ion days (gaps up to --join-gap days) make a
   span: its delta-v, xenon, mean and peak thrust, steering (the angle of
   the push from the velocity in the orbit plane, and out of it) and mean
   distance from the Sun.
5. **Flight block (--physical FILE).** What a flight file's `physical`
   takes (engine/coastlegs.js, data/README.md "Coast legs"): `thrust.rows`
   [from, to, dvR, dvT, dvN] (UTC, m/s) for every ion and small day, and
   `mass` points (`calculated`, with how) at each span's start and end
   plus the known mass. Impulses stay out: a chemical burn spread over a
   day is the wrong shape (they stay fixes, as burns).
6. **Check (--validate).** Each span is integrated in one run from the
   Horizons state the day before it to the day after, with the derived
   thrust table on the particle (acceleration form, RTN) and solar
   pressure, and compared with every daily Horizons position: the largest
   miss against the path bound (60 s along the path, 1,000 km off it;
   arc_fit.of_bound). The same run without thrust shows what
   the thrust does.

Horizons: the same requests as tools/arc_fit.py (archived in
sources/horizons/arc_fit/, not fetched again): ask for the --start/--stop
that the craft's arc fit used, and narrow with --from/--to.

Usage:

    tools/.venv/bin/python tools/thrust_fit.py bepicolombo --start 2018-10-21 --stop 2026-11-19 \\
        --to 2026-09-02 --srp-spec 1.3,30.2 --mass0 4074 --mass-at 2018-10-20T01:45 \\
        --ion-off 2026-06-15T13:24 --validate --json staging/bepicolombo/thrust-fit.json

--checked reads the craft from the record the data check cleaned (tools/clean_record.py) instead: for a craft whose
Horizons path is wrong where its engines ran (Hayabusa2), and wherever solutions jump. A day in which the velocity
jumps by --min-dv or more shows no push of its own: inside a run of the engines it takes the mean of the days on
either side, elsewhere (and where the position jumps by over 100 km) it is `jump`, takes none, and parts two spans.

Report only: nothing under data/ is written.
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arc_fit as af  # noqa: E402  (Horizons requests and cache, the n-body scene, the headless engine)

ROOT = af.ROOT
AU_KM, AU_M, DAY = af.AU_KM, af.AU_KM * 1000.0, af.DAY
ACC_TO_SI = AU_M / DAY ** 2        # AU/day^2 -> m/s^2
G0 = 9.80665
JUMP_PARTS_KM = 100.0              # a position jump this large parts two orbit solutions: no thrust is fitted across it

RUN_JS = r"""
async (a) => {
  const nb = await import('/engine/nbody.js');
  const out = [];
  for (const k of a.tasks) {
    const sc = a.scenes[k.scene];
    const part = {name: 'c', pos: k.pos, vel: k.vel};
    if (k.beta) part.srp = {beta: k.beta};
    if (k.thrust && k.thrust.length) part.thrust = {frame: 'rtn', spans: k.thrust};
    let s = nb.makeSystem({
      star: {name: 'Sun', gm: sc.sunGm, pos: sc.sun[0], vel: sc.sun[1]},
      bodies: sc.bodies.map((b) => ({name: b.name, gm: b.gm, pos: b.pos, vel: b.vel, ...(b.zonal ? {zonal: b.zonal} : {})})),
      particles: [part], epoch: sc.t0, frame: 'barycentric'});
    const P = [], V = [], q = 3 * s.nMassive;
    for (const t of k.times) {
      if (t !== s.t) s = nb.integrate(s, t, {tol: a.tol, relativity: true});
      P.push([s.x[q], s.x[q + 1], s.x[q + 2]]); V.push([s.v[q], s.v[q + 1], s.v[q + 2]]);
    }
    out.push({P, V});
  }
  return out;
}
"""


def run_tasks(eng, model, tasks, chunk=120):
    """tasks: [{jd0, pos, vel, beta, thrust, times (jd)}] -> [{P, V}] (AU, AU/day, barycentric)."""
    res = []
    for c in range(0, len(tasks), chunk):
        part = tasks[c:c + chunk]
        scenes, idx, tk = [], {}, []
        for t in part:
            key = round(t["jd0"], 6)
            if key not in idx:
                idx[key] = len(scenes)
                scenes.append(model.scene(t["jd0"]))
            tk.append({"scene": idx[key], "pos": list(map(float, t["pos"])), "vel": list(map(float, t["vel"])),
                       "beta": t.get("beta", 0.0), "thrust": t.get("thrust") or [],
                       "times": [j - af.J2000_JD for j in t["times"]]})
        eng.calls += 1
        out = eng.page.evaluate(RUN_JS, {"scenes": scenes, "tasks": tk, "tol": 1e-12})
        res.extend({"P": np.array(o["P"]), "V": np.array(o["V"])} for o in out)
    return res


def rtn_axes(r, v):
    """Rows R, T, N for a heliocentric state."""
    R = r / np.linalg.norm(r)
    N = np.cross(r, v); N /= np.linalg.norm(N)
    return np.array([R, np.cross(N, R), N])


def mid_axes(r0, v0, r1, v1):
    """RTN at the middle of a day: the two ends' axes averaged and made orthonormal again."""
    A = rtn_axes(r0, v0) + rtn_axes(r1, v1)
    R = A[0] / np.linalg.norm(A[0])
    N = A[2] - (A[2] @ R) * R; N /= np.linalg.norm(N)
    return np.array([R, np.cross(N, R), N])


def day(jd):
    """The date of a daily sample (Horizons' grid is TDB midnight, 69 s before UTC midnight)."""
    return af.jd_iso(jd + 0.002)[:10]


def utc_jd(text):
    """'2026-06-15T13:24' (UTC) -> TDB JD."""
    return af.parse_utc_to_tdb_jd(text if "T" in text else text + "T00:00")


def git_head():
    try:
        sha = subprocess.check_output(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "engine", "tools"], cwd=ROOT).returncode != 0
        return sha + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def record(craft, start, stop, plan=None):
    """The craft's daily states from its checked record, without the plan's stays at a body, and a header like Horizons'.
    plan: the mission's own plan file (pull_horizons.py --plan)."""
    import clean_record
    import pull_horizons as ph
    jd, pos, vel = clean_record.daily(craft, start, stop, ph.stay_gaps(ph.plan_for(craft, plan)["cruise"]))
    with open(clean_record.manifest_path(craft)) as f:
        man = json.load(f)
    return jd, pos, vel, {"revised": man["horizonsRevised"], "fitLine": f"checked record, tracked through {man['trackedThrough']}"}


def jump_days(craft, days, jd, least_ms):
    """{day index: km} of the days in which the checked record's velocity jumps by least_ms or more."""
    import clean_record
    import horizons_fit as hf
    out = {}
    for a, b, km, ms in clean_record.jumps(craft):
        if ms < least_ms:
            continue
        a, b = (hf.tdb_jd(hf.dt_of_jd_utc(q)) for q in (a, b))
        for i in days:
            if a < jd[i + 1] - 1e-4 and b > jd[i] + 1e-4:
                out[i] = max(km, out.get(i, 0.0))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight")
    ap.add_argument("--start", required=True, help="first Horizons sample asked for (as the craft's arc fit, so the archive is reused)")
    ap.add_argument("--stop", required=True, help="last Horizons sample asked for")
    ap.add_argument("--from", dest="frm", help="first day analysed (UTC date; default --start)")
    ap.add_argument("--to", help="last day analysed (UTC date; default --stop)")
    ap.add_argument("--srp-spec", metavar="CR,AREA", help="radiation pressure: cr and area m^2 (mass from the derived history)")
    ap.add_argument("--mass0", type=float, required=True, help="mass at --mass-at, kg")
    ap.add_argument("--mass-at", required=True, help="UTC time of --mass0 (e.g. launch)")
    ap.add_argument("--isp", type=float, default=4300.0, help="ion engine Isp, s (default 4,300: T6 ground test, ESOC budget)")
    ap.add_argument("--isp-range", default="4120,5100", help="Isp spread to report, s")
    ap.add_argument("--isp-chem", type=float, help="chemical Isp, s, for impulses (default: impulses take no mass)")
    ap.add_argument("--max-thrust-n", type=float, default=0.29, help="most the engines give, N (BepiColombo: 290 mN)")
    ap.add_argument("--min-dv", type=float, default=0.02, help="a day under this, m/s, is quiet")
    ap.add_argument("--ion-off", help="UTC time after which no push is ion (engines switched off)")
    ap.add_argument("--min-ion-n", type=float, default=0.075, help="weakest ion thrust, N (T6: 75 mN)")
    ap.add_argument("--small-days", type=int, default=3, help="a span this short and under --min-ion-n is small, not ion")
    ap.add_argument("--sphere", type=float, default=0.01, help="flyby days: inside the sphere where a planet pulls this fraction of the Sun's pull")
    ap.add_argument("--join-gap", type=int, default=1, help="quiet days allowed inside one span")
    ap.add_argument("--iterations", type=int, default=2, help="Newton refinements of each day's thrust")
    ap.add_argument("--small-bodies", metavar="KEY,KEY", help="asteroids that pull on the craft (vesta,ceres), placed from the mission's files")
    ap.add_argument("--planets", metavar="START,STOP", help="dates of a planet table already in the archive that covers the craft's "
                    "(default: the craft's own, which asks Horizons for a new one)")
    ap.add_argument("--checked", action="store_true", help="read the craft from its checked record (tools/clean_record.py), not Horizons")
    ap.add_argument("--plan", metavar="FILE", help="with --checked: the mission's own plan, as pull_horizons.py takes it (default: its entry in PLANS)")
    ap.add_argument("--validate", action="store_true", help="integrate each span with the derived thrust and compare")
    ap.add_argument("--json", help="write the result here")
    ap.add_argument("--physical", metavar="FILE", help="write the flight's physical block (thrust rows, mass points) here")
    ap.add_argument("--mass-source", default="", help="with --physical: where --mass0 comes from (cited in the known point)")
    args = ap.parse_args()
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    commit = git_head()                           # the code this run is: taken before anything can change it

    target = af.IDS[args.flight]["id"]
    if args.checked:
        jd, hpos, hvel, hd = record(args.flight, args.start, args.stop, args.plan)
    else:
        jd, hpos, hvel, text = af.vectors(target, args.start, args.stop, header=True, centre="500@10")
        hd = af.craft_header(text)
    model = af.Model(*(args.planets.split(",") if args.planets else (af.jd_iso(jd[0])[:10], af.jd_iso(jd[-1] + 1)[:10])))
    sun = np.array([model.states["Sun"][round(j, 6)][0] for j in jd])
    sunv = np.array([model.states["Sun"][round(j, 6)][1] for j in jd])
    pos, vel = hpos + sun, hvel + sunv           # barycentric, as the scene
    lo = 0 if not args.frm else int(np.searchsorted(jd, utc_jd(args.frm) - 0.01))
    hi = len(jd) - 1 if not args.to else int(np.searchsorted(jd, utc_jd(args.to) + 0.01)) - 1
    days = list(range(lo, hi))                    # day i: sample i -> i + 1
    days = [i for i in days if abs(jd[i + 1] - jd[i] - 1.0) < 1e-6]
    if args.small_bodies:
        model.add_small(args.flight, args.small_bodies.split(","), jd[max(lo - 2, 0):hi + 3])          # the check starts the day before
    log(f"{args.flight} ({target}): {len(days)} days {af.jd_iso(jd[lo])} .. {af.jd_iso(jd[hi])} UTC; "
        f"Horizons revised {hd['revised']}, {hd['fitLine']}")

    cr = area = None
    if args.srp_spec:
        cr, area = (float(x) for x in args.srp_spec.split(","))
    ve = args.isp * G0
    ion_off = utc_jd(args.ion_off) if args.ion_off else None
    mass_at = utc_jd(args.mass_at)
    dt_s = DAY

    def beta_of(m):
        return af.srp_beta(cr, area, m) if cr else 0.0

    # ---- one-day thrust, refined; mass from the previous pass
    mass = np.full(len(jd), args.mass0)
    acc = np.zeros((len(jd), 3))                  # RTN, AU/day^2, per day i
    axes = {i: mid_axes(hpos[i], hvel[i], hpos[i + 1], hvel[i + 1]) for i in days}
    flyby = flyby_days(days, jd, pos, model, args.sphere)
    jumps = jump_days(args.flight, days, jd, args.min_dv) if args.checked else {}
    if jumps:
        log(f"{len(jumps)} days with a velocity jump of {args.min_dv} m/s or more in the record")
    log(f"flyby days (inside a {args.sphere:.0%} sphere, no thrust taken): "
        + ", ".join(f"{day(jd[i])} {b}" for i, b in sorted(flyby.items())))
    with af.Engine() as eng:
        for it in range(args.iterations + 1):
            tasks = []
            for i in days:
                th = [{"t0": jd[i] - af.J2000_JD, "t1": jd[i + 1] - af.J2000_JD, "acc": acc[i].tolist()}] if it and acc[i].any() else []
                tasks.append({"jd0": jd[i], "pos": pos[i], "vel": vel[i], "beta": beta_of(mass[i]), "thrust": th, "times": [jd[i + 1]]})
            out = run_tasks(eng, model, tasks)
            worst = 0.0
            for i, o in zip(days, out):
                if i in flyby:
                    continue
                dv = vel[i + 1] - o["V"][0]       # AU/day still missing
                d_rtn = axes[i] @ dv
                acc[i] += d_rtn / 1.0             # over one day
                worst = max(worst, float(np.linalg.norm(dv)) * AU_M / DAY)
            # mass: rocket equation over the ion days, forward and back from mass_at
            dvms = np.linalg.norm(acc, axis=1) * ACC_TO_SI * dt_s
            kind = classify(days, jd, dvms, mass, args, ion_off, flyby)
            if jumps:
                over_jumps(jumps, kind, acc)
                dvms = np.linalg.norm(acc, axis=1) * ACC_TO_SI * dt_s
            mass = mass_history(days, jd, dvms, kind, args.mass0, mass_at, ve,
                                args.isp_chem * G0 if args.isp_chem else None)
            log(f"pass {it}: largest velocity still missing after a day {worst:.4f} m/s")
        # position left at each day's end with its own thrust (the shape a constant push can't match)
        tasks = [{"jd0": jd[i], "pos": pos[i], "vel": vel[i], "beta": beta_of(mass[i]),
                  "thrust": [{"t0": jd[i] - af.J2000_JD, "t1": jd[i + 1] - af.J2000_JD, "acc": acc[i].tolist()}] if acc[i].any() else [],
                  "times": [jd[i + 1]]} for i in days]
        out = run_tasks(eng, model, tasks)
        dr_day = {i: float(np.linalg.norm(o["P"][0] - pos[i + 1]) * AU_KM) for i, o in zip(days, out)}

        dvms = np.linalg.norm(acc, axis=1) * ACC_TO_SI * dt_s
        spans = make_spans(days, jd, kind, args.join_gap)
        small = [sp for sp in spans if len(sp) <= args.small_days
                 and np.mean([np.linalg.norm(acc[i]) * ACC_TO_SI * mass[i] for i in sp]) < args.min_ion_n]
        for sp in small:
            for i in sp:
                kind[i] = "small"
        spans = [sp for sp in spans if sp not in small]
        mass = mass_history(days, jd, dvms, kind, args.mass0, mass_at, ve, args.isp_chem * G0 if args.isp_chem else None)
        rows = [span_report(s, jd, hpos, hvel, acc, mass, dvms, axes, dr_day) for s in spans]
        imp = [{"day": day(jd[i]), "dvMs": round(float(dvms[i]), 3),
                "dvRtnMs": [round(float(q) * ACC_TO_SI * dt_s, 3) for q in acc[i]]}
               for i in days if kind[i] == "impulse"]
        smalls = [{"from": day(jd[sp[0]]), "to": day(jd[sp[-1] + 1]), "dvMs": round(float(sum(dvms[i] for i in sp)), 3),
                   "thrustMeanMn": round(float(np.mean([np.linalg.norm(acc[i]) * ACC_TO_SI * mass[i] for i in sp])) * 1000, 1)}
                  for sp in small]
        if args.validate:
            for s, row in zip(spans, rows):
                row["check"] = validate(eng, model, s, jd, pos, vel, hvel, acc, mass, beta_of)
                c = row["check"]
                log(f"  check {row['from']} .. {row['to']}: with thrust max {c['maxKm']:,.0f} km "
                    f"({c['maxOfBound']:.2f} of bound), without {c['noThrustMaxKm']:,.0f} km")

    # ---- summary
    ion_days = [i for i in days if kind[i] == "ion"]
    dv_ion = float(sum(dvms[i] for i in ion_days))
    m_end = float(mass[ion_days[-1] + 1]) if ion_days else args.mass0
    xenon = {}
    for isp in [float(x) for x in args.isp_range.split(",")] + [args.isp]:
        xenon[f"{isp:.0f}"] = round(sum_xenon(days, jd, dvms, kind, args.mass0, mass_at, isp * G0), 1)
    force = [float(np.linalg.norm(acc[i]) * ACC_TO_SI * mass[i]) for i in ion_days]
    log(f"ion: {len(ion_days)} days in {len(spans)} spans, delta-v {dv_ion:,.0f} m/s; xenon at Isp "
        + ", ".join(f"{k} s {v:.0f} kg" for k, v in xenon.items())
        + f"; thrust max {max(force) * 1000 if force else 0:.0f} mN, median {np.median(force) * 1000 if force else 0:.0f} mN")
    log(f"impulses (more than the engines give in a day, or after the engines were switched off): {len(imp)}, "
        f"{sum(x['dvMs'] for x in imp):.1f} m/s: " + ", ".join(f"{x['day']} {x['dvMs']:.1f}" for x in imp))
    log(f"small pushes (<= {args.small_days} d under {args.min_ion_n * 1000:.0f} mN; no xenon): {len(smalls)}, "
        f"{sum(x['dvMs'] for x in smalls):.1f} m/s")
    for r in rows:
        log(f"  {r['from']} .. {r['to']} ({r['days']} d): {r['dvMs']:7.1f} m/s, thrust {r['thrustMeanMn']:.0f} mN "
            f"(max {r['thrustMaxMn']:.0f}), steer {r['steerInPlaneDeg']:+.0f}/{r['steerOutOfPlaneDeg']:+.0f} deg, "
            f"r {r['rSunAu']:.2f} AU, xenon {r['xenonKg']:.1f} kg")
    doc = {
        "flight": args.flight, "target": target, "tool": "tools/thrust_fit.py", "commit": commit,
        "engine": open(os.path.join(ROOT, "engine", "VERSION")).read().strip(),
        "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "command": "tools/.venv/bin/python tools/thrust_fit.py " + " ".join(sys.argv[1:]),
        "horizons": {"revised": hd["revised"], "fitLine": hd["fitLine"]},
        "model": {"srp": {"cr": cr, "areaM2": area} if cr else None, "isp": args.isp, "ispRange": args.isp_range,
                  "ispChem": args.isp_chem, "mass0": args.mass0, "massAt": args.mass_at,
                  "maxThrustN": args.max_thrust_n, "minDvMs": args.min_dv, "ionOff": args.ion_off,
                  "minIonN": args.min_ion_n, "smallDays": args.small_days,
                  **({"smallBodies": args.small_bodies.split(",")} if args.small_bodies else {}),
                  **({"checked": True} if args.checked else {}), **({"plan": args.plan} if args.plan else {}), **({"planets": args.planets} if args.planets else {}), "sphere": args.sphere,
                  "frame": "rtn (R from the Sun, T = N x R, N along r x v), middle of each day",
                  "iterations": args.iterations},
        "summary": {"ionDays": len(ion_days), "spans": len(spans), "ionDvMs": round(dv_ion, 1),
                    "massEndKg": round(m_end, 1), "xenonKgByIsp": xenon,
                    "thrustMaxMn": round(max(force) * 1000, 1) if force else None,
                    "thrustMedianMn": round(float(np.median(force)) * 1000, 1) if force else None,
                    "impulses": len(imp), "impulseDvMs": round(sum(x["dvMs"] for x in imp), 2),
                    "small": len(smalls), "smallDvMs": round(sum(x["dvMs"] for x in smalls), 2),
                    "flybyDays": [f"{day(jd[i])} {b}" for i, b in sorted(flyby.items())]},
        "spans": rows,
        "impulses": imp,
        "small": smalls,
        "days": [{"day": day(jd[i]), "kind": kind[i],
                  "dvRtnMs": [round(float(q) * ACC_TO_SI * dt_s, 4) for q in acc[i]],
                  "massKg": round(float(mass[i]), 2), "endMissKm": round(dr_day[i], 1)} for i in days],
    }
    if args.physical:
        block = physical_block(days, jd, acc, kind, mass, spans, args, commit, doc)
        os.makedirs(os.path.dirname(os.path.abspath(args.physical)), exist_ok=True)
        json.dump(block, open(args.physical, "w"), indent=1)
        log(f"wrote {args.physical}: {len(block['thrust']['rows'])} thrust rows, {len(block['mass'])} mass points")
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        json.dump(doc, open(args.json, "w"), indent=1)
        log(f"wrote {args.json}")
    return 0


def flyby_days(days, jd, pos, model, frac):
    """{day index: body} for days whose straight line between the two samples
    passes inside the body's sphere (its pull over frac of the Sun's)."""
    gm_sun = af.GM_AU["Sun"]
    out = {}
    for name, _ in af.BODIES:
        if name == "Moon":
            continue                                    # inside Earth's sphere whenever it matters
        gm = af.GM_AU[name]
        for i in days:
            b0 = np.array(model.states[name][round(jd[i], 6)][0]); b1 = np.array(model.states[name][round(jd[i + 1], 6)][0])
            s0 = np.array(model.states["Sun"][round(jd[i], 6)][0])
            d0, d1 = pos[i] - b0, pos[i + 1] - b1
            seg = d1 - d0
            u = float(np.clip(-(d0 @ seg) / max(seg @ seg, 1e-30), 0, 1))
            dmin = float(np.linalg.norm(d0 + u * seg))
            rsun = float(np.linalg.norm(b0 - s0))
            if dmin < rsun * math.sqrt(gm / (frac * gm_sun)):
                out[i] = name
    return out


def utc_iso(jd_tdb):
    """A TDB JD as a UTC ISO time to the second (the row edges sit on Horizons' TDB grid)."""
    import horizons_fit as hf  # noqa: E402
    return (hf.utc_of_tdb_jd(jd_tdb) + dt.timedelta(microseconds=500000)).strftime("%Y-%m-%dT%H:%M:%SZ")


def physical_block(days, jd, acc, kind, mass, spans, args, commit, doc):
    """The flight file's physical.thrust and physical.mass from this run."""
    rows = [[utc_iso(jd[i]), utc_iso(jd[i + 1])] + [round(float(q) * ACC_TO_SI * DAY, 4) for q in acc[i]]
            for i in days if kind[i] in ("ion", "small") and acc[i].any()]
    how = (f"rocket equation over the derived ion thrust (tools/thrust_fit.py, commit {commit}), Isp {args.isp:.0f} s; "
           f"xenon by Isp {doc['summary']['xenonKgByIsp']}")
    pts = [{"t": args.mass_at if "T" in args.mass_at else args.mass_at + "T00:00",
            "kg": args.mass0, "kind": "known", "source": args.mass_source or "given"}]
    for sp in spans:
        for i in (sp[0], sp[-1] + 1):
            pts.append({"t": utc_iso(jd[i]), "kg": round(float(mass[i]), 1), "kind": "calculated", "how": how})
    for p in pts:
        if len(p["t"]) == 16:
            p["t"] += ":00Z"
    return {
        "thrust": {"frame": "rtn", "rows": rows, "source": "derived", "tool": "tools/thrust_fit.py", "commit": commit,
                   "engine": doc["engine"], "isp": args.isp, "command": doc["command"],
                   "how": "one-day n-body propagation of Horizons states with SRP; the missing delta-v per day as a "
                          "constant RTN push, Newton-refined; flyby days and chemical impulses left out (fixes)"},
        "mass": pts,
    }


def classify(days, jd, dvms, mass, args, ion_off, flyby):
    kind = {}
    for i in days:
        if i in flyby:
            kind[i] = "flyby"
            continue
        most = args.max_thrust_n / mass[i] * DAY * 1.15      # m/s in a day at full thrust, 15% margin
        if dvms[i] < args.min_dv:
            kind[i] = "quiet"
        elif dvms[i] > most or (ion_off and jd[i] >= ion_off):
            kind[i] = "impulse"
        else:
            kind[i] = "ion"
    return kind


def over_jumps(jumps, kind, acc):
    """A day with a jump: the mean push of the days on either side inside a run of the engines, else none."""
    for i, km in jumps.items():
        a, b = (next((j for j in (i + s, i + 2 * s) if j in kind and j not in jumps), None) for s in (-1, 1))
        if km <= JUMP_PARTS_KM and a is not None and b is not None and kind[a] == kind[b] == "ion":
            kind[i], acc[i] = "ion", (acc[a] + acc[b]) / 2
        else:
            kind[i], acc[i] = "jump", 0.0


def mass_history(days, jd, dvms, kind, m0, mass_at, ve, ve_chem):
    """Mass at every sample: rocket equation over ion days (and impulses with ve_chem)."""
    n = len(jd)
    mass = np.full(n, m0, float)
    k0 = int(np.searchsorted(jd, mass_at))         # first sample after the known mass
    dayset = set(days)

    def factor(i):
        if i not in dayset:
            return 1.0
        if kind[i] == "ion":
            return math.exp(-dvms[i] / ve)
        if kind[i] == "impulse" and ve_chem:
            return math.exp(-dvms[i] / ve_chem)
        return 1.0
    if k0 < n:
        mass[k0] = m0
        for i in range(k0, n - 1):
            mass[i + 1] = mass[i] * factor(i)
    for i in range(min(k0, n - 1) - 1, -1, -1):
        mass[i] = mass[i + 1] / factor(i)
    return mass


def sum_xenon(days, jd, dvms, kind, m0, mass_at, ve):
    m = mass_history(days, jd, dvms, kind, m0, mass_at, ve, None)
    ion = [i for i in days if kind[i] == "ion"]
    return float(sum(m[i] - m[i + 1] for i in ion))


def make_spans(days, jd, kind, gap):
    spans, cur, quiet, last = [], [], 0, None
    for i in days:
        if cur and (kind[i] == "jump" or i != last + 1):        # a jump, or days without a record
            spans.append(cur); cur, quiet = [], 0
        last = i
        if kind[i] == "ion":
            cur.append(i); quiet = 0
        elif cur:
            quiet += 1
            if quiet > gap:
                spans.append(cur); cur = []; quiet = 0
    if cur:
        spans.append(cur)
    return spans


def span_report(s, jd, hpos, hvel, acc, mass, dvms, axes, dr_day):
    a_si = np.array([acc[i] * ACC_TO_SI for i in s])            # m/s^2, RTN
    force = np.linalg.norm(a_si, axis=1) * np.array([mass[i] for i in s])
    dv = float(sum(dvms[i] for i in s))
    # steering: in-plane angle of the push from T toward R; out of plane toward N (delta-v weighted)
    w = np.linalg.norm(a_si, axis=1)
    inpl = np.degrees(np.arctan2(a_si[:, 0], a_si[:, 1]))
    outp = np.degrees(np.arcsin(np.clip(a_si[:, 2] / np.maximum(w, 1e-30), -1, 1)))
    r = np.linalg.norm(hpos[s[0]:s[-1] + 2], axis=1).mean()
    return {"from": day(jd[s[0]]), "to": day(jd[s[-1] + 1]), "days": len(s),
            "dvMs": round(dv, 2), "thrustMeanMn": round(float(force.mean()) * 1000, 1),
            "thrustMaxMn": round(float(force.max()) * 1000, 1),
            "steerInPlaneDeg": round(float(np.average(inpl, weights=w)), 1),
            "steerOutOfPlaneDeg": round(float(np.average(outp, weights=w)), 1),
            "rSunAu": round(float(r), 3),
            "massStartKg": round(float(mass[s[0]]), 1), "massEndKg": round(float(mass[s[-1] + 1]), 1),
            "xenonKg": round(float(mass[s[0]] - mass[s[-1] + 1]), 2),
            "dayEndMissKmMax": round(max(dr_day[i] for i in s), 1)}


def validate(eng, model, s, jd, pos, vel, hvel, acc, mass, beta_of):
    """Integrate the span in one run (from the day before to the day after) with the derived thrust."""
    a, b = max(s[0] - 1, 0), min(s[-1] + 2, len(jd) - 1)
    times = list(jd[a + 1:b + 1])
    thrust = [{"t0": jd[i] - af.J2000_JD, "t1": jd[i + 1] - af.J2000_JD, "acc": acc[i].tolist()}
              for i in range(a, b) if acc[i].any() and abs(jd[i + 1] - jd[i] - 1) < 1e-6]
    beta = beta_of(float(np.mean(mass[a:b + 1])))
    with_t, without = run_tasks(eng, model, [
        {"jd0": jd[a], "pos": pos[a], "vel": vel[a], "beta": beta, "thrust": thrust, "times": times},
        {"jd0": jd[a], "pos": pos[a], "vel": vel[a], "beta": beta, "times": times}])
    want = pos[a + 1:b + 1]
    miss = np.linalg.norm(with_t["P"] - want, axis=1) * AU_KM
    miss0 = np.linalg.norm(without["P"] - want, axis=1) * AU_KM
    ratio = af.of_bound((with_t["P"] - want) * AU_KM, hvel[a + 1:b + 1])
    k = int(np.argmax(ratio))
    return {"maxKm": round(float(miss.max()), 1), "maxOfBound": round(float(ratio.max()), 3),
            "worstDay": day(jd[a + 1 + k]), "noThrustMaxKm": round(float(miss0.max()), 0)}


if __name__ == "__main__":
    sys.exit(main())
