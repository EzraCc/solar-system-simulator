#!/usr/bin/env python3
"""Place planet fixes (PL1): Horizons states the engine anchors its planets to.

For each of Mercury..Neptune and Pluto:
  1. truth: Horizons vectors (body centre, Sun-centred, ecliptic J2000,
     TIME_TYPE=UT), 1955-2040, every 1 d (Mercury), 2 d (Venus..Mars),
     10 d (Jupiter..Neptune), 20 d (Pluto);
  2. base: the engine's fixes-on base model at the same times
     (planetBaseState: analytic elements at TDB, Earth's geocentre);
  3. correction = truth - base (position and velocity);
  4. greedy: start with the first and last sample as fixes, then add a fix
     at the sample where the cubic Hermite of the correction between its
     two neighbouring fixes is worst against the plan §7.1 bounds
     (|dr| <= 1,000 km, planet_encounters.POS_KM, times --margin; until
     2026-12-22 it was 1e-5 of the Sun distance),
     until every sample meets them; then thin (drop a fix if the merged
     interval still meets them).
The engine interpolates exactly the same way (engine/planetfixes.js), so
fixes chosen here meet the bounds there; check_planets_horizons.py --fixes
verifies it on an independent 5-day grid.

Mission waypoints (engine 0.26.0, user 2026-12-22): around every meeting
between a catalog craft and the planet (tools/planet_encounters.py) the
bound is MISSION_KM instead, and the two samples either side of closest
approach are always fixes: a flyby turns a planet's position error into a
miss hundreds of times bigger (2 km at Mercury: 400 km a day and a half
later), and between two neighbouring samples the error is metres. Every fix inside such a window is marked with the missions it
serves (bodies[name].missionFixes: {jdUt: ["<flight> <event> <date>", ...]}).
A refit starts from the mission waypoints already in the file and never
drops one, then places the general fixes only where the gaps between need
them; tools/check_encounters.py fails if a meeting has lost its own.
Positions and spacing are in TT, as the engine interpolates.

Also reports, per planet, the forward horizon of plain two-body motion
from a Horizons state (the alternative of plan §7.2): how long a Kepler
arc from a fix stays within the bounds.

  --report   (default) print counts and errors
  --write    write data/bodies/planet_fixes.json (refuses with uncommitted
             changes in engine/ or tools/; records HEAD in the tool stamp)
  --only X,Y refit these bodies alone; with --write the others stay as they
             are in planet_fixes.json, each with the stamp it was fitted under
             (calculated.bodies[name].fittedWith)
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import hz_vectors, run_engine_js, J2000_JD, AU_KM, SEC_PER_DAY  # noqa: E402
from fit_horizons_path import kepler_states  # noqa: E402
import planet_encounters as pe  # noqa: E402

POS_KM, TIMING_S = pe.POS_KM, 60.0
MISSION_KM = 2.0      # the bound inside an encounter window
# PL1c (engine 0.8.0): the Sol layer fixes the system barycentres
# (Horizons 1..9; 1 and 2 equal Mercury's and Venus's centres, 3 is the
# Earth-Moon barycentre). Position bound only: the 60 s timing bound was
# dropped for planets (user decision, 2026-12-13).
BODIES = [("Mercury", "1", "1 d"), ("Venus", "2", "2 d"), ("Earth", "3", "2 d"), ("Mars", "4", "2 d"),
          ("Jupiter", "5", "10 d"), ("Saturn", "6", "10 d"), ("Uranus", "7", "10 d"),
          ("Neptune", "8", "10 d"), ("Pluto", "9", "20 d")]
CENTRES = {"Mercury": "199", "Venus": "299", "Earth": "399", "Mars": "499", "Jupiter": "599", "Saturn": "699",
           "Uranus": "799", "Neptune": "899", "Pluto": "999"}
BOUND = "rel"
OUT = os.path.join(ROOT, "data", "bodies", "planet_fixes.json")
# Per body, the cheaper interpolation at the position bound (--compare,
# 2026-12-13, barycentres): two-body arcs for Mercury (306 vs 1,174 fixes),
# Venus (315 vs 621) and the Earth-Moon barycentre (261 vs 346); the
# Hermite correction elsewhere (Mars 266 vs 300, outer planets and Pluto
# 25-73 vs 110-232).
METHOD = {"Mercury": "kepler", "Venus": "kepler", "Earth": "kepler"}
# On short gaps the Hermite correction is far closer than the arcs (Earth over 20 days: 1.2 km against 27,
# medians; arcs ignore the other planets, an error that grows with the square of the gap, the correction's with
# its fourth power). So a two-body planet uses it for gaps up to this many days (2026-12-22, engine 0.26.0:
# where the two cross). Both are exact at every fix, position and velocity, so they join smoothly.
HERMITE_DAYS = {"Mercury": 10, "Venus": 30, "Earth": 60}
# A little past check_planets_horizons.py's 1955-2040 span on both sides,
# so its every sample lies between two fixes.
FIT_START, FIT_STOP = dt.datetime(1954, 12, 1), dt.datetime(2041, 2, 1)

TT_JS = """async (ts) => { const E = await import('/engine/index.js'); return ts.map((t) => E.ttMinusUtcSeconds(t) / 86400); }"""

BASE_JS = """async ({ jobs }) => {
  const E = await import('/engine/index.js');
  const out = {};
  for (const job of jobs) {
    const pos = [], vel = [];
    for (const t of job.ts) { const s = E.planetBaseState(job.name, t); pos.push(s.pos); vel.push(s.vel); }
    out[job.id] = { pos, vel };
  }
  out.version = (await (await fetch('/engine/VERSION')).text()).trim();
  return out;
}"""


def hermite(t0, t1, p0, v0, p1, v1, t):
    h = t1 - t0
    s = (t - t0) / h
    s2, s3 = s * s, s * s * s
    return (np.outer(2 * s3 - 3 * s2 + 1, p0) + np.outer((s3 - 2 * s2 + s) * h, v0)
            + np.outer(-2 * s3 + 3 * s2, p1) + np.outer((s3 - s2) * h, v1))


class Fit:
    def __init__(self, jd, tp, tv, bp, bv, margin, method="hermite", bound=BOUND, tt=0.0, windows=(), hermite_days=0):
        self.hermite_days = hermite_days
        self.method, self.bound = method, bound
        self.t = jd - J2000_JD + tt      # TT days, as the engine interpolates
        self.tp, self.tv = tp, tv
        self.dp, self.dv = tp - bp, tv - bv
        self.r = np.linalg.norm(tp, axis=1)
        self.speed = np.linalg.norm(tv, axis=1)
        self.vhat = tv / self.speed[:, None]
        self.margin = margin
        self.lim = np.full(len(jd), POS_KM * self.margin / AU_KM)  # AU, per sample
        for a, b in windows:                                       # encounter windows (UTC days)
            k = (jd - J2000_JD >= a) & (jd - J2000_JD <= b)
            self.lim[k] = np.minimum(self.lim[k], MISSION_KM / AU_KM)

    def interp(self, i, j, k):
        """Model minus truth (AU) at samples k between fixes i and j."""
        if self.method == "kepler" and self.t[j] - self.t[i] > self.hermite_days:
            # two-body arcs from both fixes' Horizons states, smoothstep-blended
            pl, _ = kepler_states(self.tp[i], self.tv[i], self.t[k] - self.t[i])
            pr, _ = kepler_states(self.tp[j], self.tv[j], self.t[k] - self.t[j])
            s = (self.t[k] - self.t[i]) / (self.t[j] - self.t[i])
            w = (s * s * (3 - 2 * s))[:, None]
            return (1 - w) * pl + w * pr - self.tp[k]
        est = hermite(self.t[i], self.t[j], self.dp[i], self.dv[i], self.dp[j], self.dv[j], self.t[k])
        return est - self.dp[k]

    def ratio(self, i, j):
        """Worst bound ratio over samples i..j with fixes at i and j, and where."""
        if j - i < 2:
            return 0.0, None
        k = np.arange(i + 1, j)
        res = self.interp(i, j, k)                                 # AU, model minus truth
        tot = np.linalg.norm(res, axis=1) / self.lim[k]
        along = np.abs(np.einsum("ij,ij->i", res, self.vhat[k])) / self.speed[k] * SEC_PER_DAY / (TIMING_S * self.margin)
        q = tot if self.bound == "rel" else along if self.bound == "timing" else np.maximum(tot, along)
        m = int(np.argmax(q))
        return float(q[m]), int(k[m])

    def errors(self, fixes):
        """Final errors (km, s) at every sample, the fixes' own samples included (zero there)."""
        res = np.zeros_like(self.dp)
        for a, b in zip(fixes[:-1], fixes[1:]):
            if b - a >= 2:
                k = np.arange(a + 1, b)
                res[k] = self.interp(a, b, k)
        res = res * AU_KM
        tot = np.linalg.norm(res, axis=1)
        timing = np.einsum("ij,ij->i", res, self.vhat) / (self.speed * AU_KM / SEC_PER_DAY)
        return tot, tot / (self.r * AU_KM), timing

    def place(self, keep=()):
        """Fix indices: the ends and `keep` (never dropped), then the worst sample until every bound holds, then thinned."""
        n = len(self.t)
        keep = set(keep) | {0, n - 1}
        fixes = sorted(keep)
        worst = {(i, j): self.ratio(i, j) for i, j in zip(fixes[:-1], fixes[1:])}
        while True:
            (i, j), (q, k) = max(worst.items(), key=lambda kv: kv[1][0])
            if q <= 1.0:
                break
            del worst[(i, j)]
            fixes.append(k)
            worst[(i, k)] = self.ratio(i, k)
            worst[(k, j)] = self.ratio(k, j)
        fixes.sort()
        # thin: drop a fix when the merged interval still meets the bounds
        idx = 1
        while idx < len(fixes) - 1:
            if fixes[idx] not in keep and self.ratio(fixes[idx - 1], fixes[idx + 1])[0] <= 1.0:
                del fixes[idx]
                idx = max(1, idx - 1)      # the neighbour before may go now
            else:
                idx += 1
        return fixes

    def forward_horizon_days(self, starts):
        """Median/min days a two-body arc from a Horizons state stays in bounds."""
        out = []
        for i in starts:
            dts = self.t[i:] - self.t[i]
            dts = dts[dts <= 3650]
            if len(dts) < 3:
                continue
            p, v = kepler_states(self.tp[i], self.tv[i], dts)
            m = len(dts)
            res = p - self.tp[i:i + m]
            q = np.maximum(np.linalg.norm(res, axis=1) * AU_KM / POS_KM,
                           np.abs(np.einsum("ij,ij->i", res, self.vhat[i:i + m])) / self.speed[i:i + m] * SEC_PER_DAY / TIMING_S)
            bad = np.nonzero(q > 1)[0]
            out.append(float(dts[bad[0]]) if len(bad) else float(dts[-1]))
        return (float(np.median(out)), float(np.min(out))) if out else (None, None)


def hz_ephemeris(texts):
    """The ephemeris Horizons names for the target ('DE441', 'sat441', ...)."""
    for t in texts:
        m = re.search(r"Target body name:.*?\{source:\s*([^}]+?)\s*\}", t)
        if m:
            return m.group(1)
    return None


CLOSURE_JS = """async ({ jobs }) => {
  const E = await import('/engine/index.js');
  const out = {};
  for (const job of jobs) out[job.id] = job.ts.map((t) => E.planetCentreOffset(job.name, t).pos);
  return out;
}"""


def closure(bodies):
    """Planet centre minus barycentre: Horizons (x99 @ barycentre) against the engine's moons."""
    jobs, truth = [], {}
    for name, hid, _ in bodies:
        truth[name] = hz_vectors(CENTRES[name], hid, "5 d", start=dt.datetime(1955, 1, 1), stop=dt.datetime(2041, 1, 1), chunk_years=30)
        if truth[name]:
            jobs.append({"id": name, "name": name, "ts": [r[0] - J2000_JD for r in truth[name]]})
    eng = run_engine_js(CLOSURE_JS, {"jobs": jobs})
    print("| System | Horizons centre - barycentre, max km | Engine offset error, max km | by decade (km) |")
    print("|---|---|---|---|")
    for name, hid, _ in bodies:
        if not truth[name]:  # hz_vectors drops all-zero rows: the centre is the barycentre
            print(f"| {name} | 0 (Horizons: centre = barycentre at every date) | 0 | |")
            continue
        tp = np.array([r[1] for r in truth[name]]) * AU_KM
        ep = np.array(eng[name]) * AU_KM
        err = np.linalg.norm(tp - ep, axis=1)
        yrs = np.array([(dt.datetime(2000, 1, 1) + dt.timedelta(days=r[0] - 2451544.5)).year // 10 * 10 for r in truth[name]])
        bydec = ", ".join(f"{d}s {err[yrs == d].max():.1f}" for d in sorted(set(yrs)) if d <= 2040)
        print(f"| {name} | {np.linalg.norm(tp, axis=1).max():,.1f} | {err.max():,.2f} | {bydec} |")


def keep_others(doc, held):
    """A refit of some bodies: every other body of the held file goes into doc unchanged, with its source and summary.
    doc's stamp is this run's, so a kept body carries the one it was fitted under (fittedWith)."""
    if not held:
        return
    was, now = held["calculated"], doc["calculated"]
    kept = [n for n in held["bodies"] if n not in doc["bodies"]]
    order = [b[0] for b in BODIES]
    in_order = lambda d: dict(sorted(d.items(), key=lambda kv: order.index(kv[0])))
    doc["bodies"] = in_order({**doc["bodies"], **{n: held["bodies"][n] for n in kept}})
    ids = {held["bodies"][n]["source"] for n in kept}
    doc["sources"] = sorted(doc["sources"] + [s for s in held["sources"] if s["id"] in ids], key=lambda s: int(s["target"]))
    stamp = {k: was[k] for k in ("engine", "tool", "generated", "tolerances")}
    now["bodies"] = in_order({**now["bodies"], **{n: {"fittedWith": stamp, **was["bodies"][n]} for n in kept}})


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--margin", type=float, default=0.85, help="fraction of each bound to fit to (default 0.85)")
    ap.add_argument("--only", help="comma-separated bodies")
    ap.add_argument("--out", default=OUT, help="with --write: a scratch path skips the clean-tree rule (stamped 'uncommitted')")
    ap.add_argument("--compare", action="store_true", help="also cost the alternatives (bounds alone; two-body arcs)")
    ap.add_argument("--closure", action="store_true", help="check the planet centres against the barycentres (system layer) and exit")
    ap.add_argument("--mission-km", type=float, help=f"try another bound inside the encounter windows (default {MISSION_KM:g})")
    a = ap.parse_args()
    if a.mission_km:
        globals()["MISSION_KM"] = a.mission_km
    if a.closure:
        closure([b for b in BODIES if not a.only or b[0] in a.only.split(",")])
        return
    dirty = git("status", "--porcelain", "--", "engine", "tools")
    if a.write and os.path.abspath(a.out) == OUT:
        if dirty:
            sys.exit("refusing --write: uncommitted changes in engine/ or tools/ (code first, then data):\n" + dirty)
    head = git("rev-parse", "--short=12", "HEAD") + ("+uncommitted" if dirty else "")

    bodies = [b for b in BODIES if not a.only or b[0] in a.only.split(",")]
    truth, texts, jobs = {}, {}, []
    for name, hid, step in bodies:
        texts[name] = []
        truth[name] = hz_vectors(hid, "10", step, start=FIT_START, stop=FIT_STOP, chunk_years=30, texts=texts[name])
        jobs.append({"id": name, "name": name, "ts": [r[0] - J2000_JD for r in truth[name]]})
        print(f"  {name}: {len(truth[name])} Horizons rows ({step})", file=sys.stderr)
    base = run_engine_js(BASE_JS, {"jobs": jobs})
    enc = pe.encounters()
    held_doc = None
    if os.path.exists(OUT):
        with open(OUT) as f:
            held_doc = json.load(f)
    held = {n: b.get("missionFixes") or {} for n, b in held_doc["bodies"].items()} if held_doc else {}
    out_bodies, summary = {}, {}
    print("| Body | Fixes | Mean spacing (d) | Max km after | Max / r | Max timing | Two-body horizon median / min (d) | Before: max km |")
    print("|---|---|---|---|---|---|---|---|")
    for name, hid, step in bodies:
        rows = truth[name]
        jd = np.array([r[0] for r in rows]); tp = np.array([r[1] for r in rows]); tv = np.array([r[2] for r in rows])
        method = METHOD.get(name, "hermite")
        tt = np.array(run_engine_js(TT_JS, (jd - J2000_JD).tolist()))
        meet = [e for e in enc[name] if e["to"] >= jd[0] - J2000_JD and e["from"] <= jd[-1] - J2000_JD]
        fit = Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, method=method, tt=tt, hermite_days=HERMITE_DAYS.get(name, 0),
                  windows=[(e["from"], e["to"]) for e in meet])
        near = lambda t: int(np.argmin(np.abs(jd - J2000_JD - t)))
        around = lambda e: {max(0, int(np.searchsorted(jd - J2000_JD, e["at"] + 1e-6)) - 1),
                            min(len(jd) - 1, int(np.searchsorted(jd - J2000_JD, e["at"] + e["day"] - 1e-6)))}
        old = {near(float(j) - J2000_JD) for j in held.get(name, {})}
        fixes = fit.place(keep=old.union(*(around(e) for e in meet)))
        mission = {}
        for i in fixes:
            t = jd[i] - J2000_JD
            who = [f"{e['flight']} {e['event']} {pe.iso(e['at'])}" for e in meet
                   if e["from"] <= t <= e["to"] or i in around(e)]
            who += [w for w in held.get(name, {}).get(repr(float(jd[i])), []) if w not in who]
            if who:
                mission[repr(float(jd[i]))] = who
        if a.compare:
            alt = {}
            for bound in ("rel", "timing"):
                alt[bound] = len(Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, bound=bound).place())
            alt["kepler"] = len(Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, method="kepler").place())
            alt["hermite"] = len(Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, method="hermite").place())
            print(f"  {name} ({POS_KM:g} km): Hermite {alt['hermite']}, two-body arcs {alt['kepler']}", file=sys.stderr)
        tot, rel, timing = fit.errors(fixes)
        before = np.linalg.norm(fit.dp, axis=1) * AU_KM
        hz_med, hz_min = fit.forward_horizon_days(np.linspace(0, len(jd) - 2, 40).astype(int))
        spacing = (jd[-1] - jd[0]) / max(1, len(fixes) - 1)
        inside = np.zeros(len(jd), bool)
        for e in meet:
            inside |= (jd - J2000_JD >= e["from"]) & (jd - J2000_JD <= e["to"])
        print(f"  {name}: {len(meet)} encounters, {len(mission)} mission waypoints, {len(fixes) - len(mission)} general; "
              f"worst inside the encounter windows {tot[inside].max() if inside.any() else 0:.1f} km", file=sys.stderr)
        print(f"| {name} | {len(fixes)} | {spacing:,.0f} | {tot.max():,.0f} | {rel.max():.1e} | {np.abs(timing).max():.0f} s | "
              f"{hz_med:,.0f} / {hz_min:,.0f} | {before.max():,.0f} |")
        summary[name] = {"fixes": len(fixes), "missionFixes": len(mission), "encounters": len(meet),
                         "encounterMaxKm": round(float(tot[inside].max()), 1) if inside.any() else None, "meanSpacingDays": round(spacing, 1),
                         "maxKm": round(float(tot.max()), 1), "maxRel": float(f"{rel.max():.3g}"),
                         "maxTimingS": round(float(np.abs(timing).max()), 1),
                         "baseMaxKm": round(float(before.max()), 1),
                         "twoBodyHorizonDays": {"median": round(hz_med, 1), "min": round(hz_min, 1)}}
        summary[name]["method"] = method
        yr = [dt.datetime(2000, 1, 1) + dt.timedelta(days=float(j - 2451544.5)) for j in jd]
        dec = np.array([y.year // 10 * 10 for y in yr])
        summary[name]["byDecadeKm"] = {str(d): {"before": round(float(before[dec == d].max()), 1), "after": round(float(tot[dec == d].max()), 2)}
                                       for d in sorted(set(dec)) if 1950 <= d <= 2040}
        out_bodies[name] = {"target": hid, "source": f"hz-{hid}", "method": method,
                            **({"hermiteDays": HERMITE_DAYS[name]} if name in HERMITE_DAYS else {}),
                            "bound": {"km": POS_KM, "maxKm": summary[name]["maxKm"]}, "byDecadeKm": summary[name]["byDecadeKm"],
                            "missionFixes": mission,
                            "fixes": [[jd[i], *rows[i][1], *rows[i][2]] for i in fixes]}
    if not a.write:
        return
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {
        "schemaVersion": 2,
        "about": "Planet fixes (PL1c Sol layer): JPL Horizons states of the system barycentres (1..9) that the engine anchors its analytic "
                 "planets to (engine/planetfixes.js). Between fixes the engine adds a cubic Hermite of (Horizons - base model) to the base "
                 "model; the planet centre is the barycentre plus the offset its moons give (planetCentreOffset). "
                 "Without this file every planet is the analytic model, as in v1. Close, not definitive: each barycentre is within 1,000 km "
                 "of JPL Horizons (bodies[name].bound; around every craft's meeting with it, within a few km: the mission waypoints, bodies[name].missionFixes, "
                 "which a refit never drops; target, centre and ephemeris in sources). For definitive "
                 "positions use Horizons: https://ssd.jpl.nasa.gov/horizons/",
        "sources": [{"id": f"hz-{hid}", "type": "horizons", "target": hid, "centre": "500@10",
                     "ephemeris": hz_ephemeris(texts[name]), "fetched": now, "query": {"CENTER": "500@10", "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2",
                                               "OUT_UNITS": "AU-D", "TIME_TYPE": "UT", "STEP_SIZE": step,
                                               "START_TIME": f"{FIT_START:%Y-%m-%d}", "STOP_TIME": f"{FIT_STOP:%Y-%m-%d}"},
                     "sha256": hashlib.sha256("".join(texts[name]).encode()).hexdigest()}
                    for name, hid, step in bodies],
        "frame": {"centre": "Sun", "plane": "ecliptic", "epoch": "J2000", "posUnit": "AU", "velUnit": "AU/day", "time": "UT (Julian date)"},
        "fixColumns": ["jdUt", "x", "y", "z", "vx", "vy", "vz"],
        "bodies": out_bodies,
        "calculated": {
            "engine": base["version"], "tool": f"fit_planet_fixes.py@{head}", "generated": now,
            "model": "hermite: base (analytic elements at TDB = the system barycentre) plus a cubic Hermite of Horizons - base through the fixes. kepler: two-body arcs from the two neighbouring fixes, smoothstep-blended; where the two are at most hermiteDays apart, the hermite form. Time in TT. Outside the fixes: base plus the end correction, held. Planet centre = barycentre + planetCentreOffset (moons).",
            "tolerances": {"posKm": POS_KM, "margin": a.margin, "missionKm": MISSION_KM, "aTolMs2": pe.A_TOL, "windowDays": pe.WINDOW_DAYS, "timing": "none (dropped for planets, 2026-12-13)", "floor": "Horizons (DE441), below the bound"},
            "bodies": summary,
        },
    }
    keep_others(doc, held_doc)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {out} ({os.path.getsize(out) / 1024:.1f} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
