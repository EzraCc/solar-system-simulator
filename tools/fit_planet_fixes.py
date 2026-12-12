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
     (|dr| <= 1e-5 r and |along| / speed <= 60 s, each times --margin),
     until every sample meets them; then thin (drop a fix if the merged
     interval still meets them).
The engine interpolates exactly the same way (engine/planetfixes.js), so
fixes chosen here meet the bounds there; check_planets_horizons.py --fixes
verifies it on an independent 5-day grid.

Also reports, per planet, the forward horizon of plain two-body motion
from a Horizons state (the alternative of plan §7.2): how long a Kepler
arc from a fix stays within the bounds.

  --report   (default) print counts and errors
  --write    write data/bodies/planet_fixes.json (refuses with uncommitted
             changes in engine/ or tools/; records HEAD in the tool stamp)
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import hz_vectors, run_engine_js, J2000_JD, AU_KM, SEC_PER_DAY  # noqa: E402
from fit_horizons_path import kepler_states  # noqa: E402

REL_POS, TIMING_S = 1e-5, 60.0
BODIES = [("Mercury", "199", "1 d"), ("Venus", "299", "2 d"), ("Earth", "399", "2 d"), ("Mars", "499", "2 d"),
          ("Jupiter", "599", "10 d"), ("Saturn", "699", "10 d"), ("Uranus", "799", "10 d"),
          ("Neptune", "899", "10 d"), ("Pluto", "999", "20 d")]
OUT = os.path.join(ROOT, "data", "bodies", "planet_fixes.json")
# Per body, the cheaper interpolation at both bounds (--compare, 2026-12-12):
# two-body arcs for Mercury (317 vs 1,197 fixes) and Venus (324 vs 636);
# the Hermite correction elsewhere (Earth 351 vs 4,444; outer planets
# 147-224 vs 776-2,045, where the moons' pull on the planet's centre and
# the other planets' perturbations defeat two-body arcs).
METHOD = {"Mercury": "kepler", "Venus": "kepler"}
# A little past check_planets_horizons.py's 1955-2040 span on both sides,
# so its every sample lies between two fixes.
FIT_START, FIT_STOP = dt.datetime(1954, 12, 1), dt.datetime(2041, 2, 1)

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
    def __init__(self, jd, tp, tv, bp, bv, margin, method="hermite", bound="both"):
        self.method, self.bound = method, bound
        self.t = jd - J2000_JD
        self.tp, self.tv = tp, tv
        self.dp, self.dv = tp - bp, tv - bv
        self.r = np.linalg.norm(tp, axis=1)
        self.speed = np.linalg.norm(tv, axis=1)
        self.vhat = tv / self.speed[:, None]
        self.margin = margin

    def interp(self, i, j, k):
        """Model minus truth (AU) at samples k between fixes i and j."""
        if self.method == "kepler":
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
        tot = np.linalg.norm(res, axis=1) / (REL_POS * self.margin * self.r[k])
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

    def place(self):
        n = len(self.t)
        fixes = [0, n - 1]
        worst = {(0, n - 1): self.ratio(0, n - 1)}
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
        changed = True
        while changed:
            changed = False
            for idx in range(1, len(fixes) - 1):
                if self.ratio(fixes[idx - 1], fixes[idx + 1])[0] <= 1.0:
                    del fixes[idx]; changed = True
                    break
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
            q = np.maximum(np.linalg.norm(res, axis=1) / (REL_POS * self.r[i:i + m]),
                           np.abs(np.einsum("ij,ij->i", res, self.vhat[i:i + m])) / self.speed[i:i + m] * SEC_PER_DAY / TIMING_S)
            bad = np.nonzero(q > 1)[0]
            out.append(float(dts[bad[0]]) if len(bad) else float(dts[-1]))
        return (float(np.median(out)), float(np.min(out))) if out else (None, None)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--margin", type=float, default=0.85, help="fraction of each bound to fit to (default 0.85)")
    ap.add_argument("--only", help="comma-separated bodies")
    ap.add_argument("--out", default=OUT, help="with --write: a scratch path skips the clean-tree rule (stamped 'uncommitted')")
    ap.add_argument("--compare", action="store_true", help="also cost the alternatives (bounds alone; two-body arcs)")
    a = ap.parse_args()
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
    out_bodies, summary = {}, {}
    print("| Body | Fixes | Mean spacing (d) | Max km after | Max / r | Max timing | Two-body horizon median / min (d) | Before: max km |")
    print("|---|---|---|---|---|---|---|---|")
    for name, hid, step in bodies:
        rows = truth[name]
        jd = np.array([r[0] for r in rows]); tp = np.array([r[1] for r in rows]); tv = np.array([r[2] for r in rows])
        fit = Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin)
        method = METHOD.get(name, "hermite")
        if method != "hermite":
            fit = Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, method=method)
        fixes = fit.place()
        if a.compare:
            alt = {}
            for bound in ("rel", "timing"):
                alt[bound] = len(Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, bound=bound).place())
            alt["kepler"] = len(Fit(jd, tp, tv, np.array(base[name]["pos"]), np.array(base[name]["vel"]), a.margin, method="kepler").place())
            print(f"  {name}: Hermite, 1e-5 r alone {alt['rel']}, 60 s alone {alt['timing']}; two-body arcs (both bounds) {alt['kepler']}", file=sys.stderr)
        tot, rel, timing = fit.errors(fixes)
        before = np.linalg.norm(fit.dp, axis=1) * AU_KM
        hz_med, hz_min = fit.forward_horizon_days(np.linspace(0, len(jd) - 2, 40).astype(int))
        spacing = (jd[-1] - jd[0]) / max(1, len(fixes) - 1)
        print(f"| {name} | {len(fixes)} | {spacing:,.0f} | {tot.max():,.0f} | {rel.max():.1e} | {np.abs(timing).max():.0f} s | "
              f"{hz_med:,.0f} / {hz_min:,.0f} | {before.max():,.0f} |")
        summary[name] = {"fixes": len(fixes), "meanSpacingDays": round(spacing, 1),
                         "maxKm": round(float(tot.max()), 1), "maxRel": float(f"{rel.max():.3g}"),
                         "maxTimingS": round(float(np.abs(timing).max()), 1),
                         "baseMaxKm": round(float(before.max()), 1),
                         "twoBodyHorizonDays": {"median": round(hz_med, 1), "min": round(hz_min, 1)}}
        summary[name]["method"] = method
        out_bodies[name] = {"target": hid, "source": f"hz-{hid}", "method": method,
                            "fixes": [[jd[i], *rows[i][1], *rows[i][2]] for i in fixes]}
    if not a.write:
        return
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {
        "schemaVersion": 2,
        "about": "Planet fixes (PL1): JPL Horizons states of the planets' centres that the engine anchors its analytic planets to "
                 "(engine/planetfixes.js). Between fixes the engine adds a cubic Hermite of (Horizons - base model) to the base model. "
                 "Without this file every planet is the analytic model, as in v1.",
        "sources": [{"id": f"hz-{hid}", "type": "horizons", "target": hid,
                     "fetched": now, "query": {"CENTER": "500@10", "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2",
                                               "OUT_UNITS": "AU-D", "TIME_TYPE": "UT", "STEP_SIZE": step,
                                               "START_TIME": f"{FIT_START:%Y-%m-%d}", "STOP_TIME": f"{FIT_STOP:%Y-%m-%d}"},
                     "sha256": hashlib.sha256("".join(texts[name]).encode()).hexdigest()}
                    for name, hid, step in bodies],
        "frame": {"centre": "Sun", "plane": "ecliptic", "epoch": "J2000", "posUnit": "AU", "velUnit": "AU/day", "time": "UT (Julian date)"},
        "fixColumns": ["jdUt", "x", "y", "z", "vx", "vy", "vz"],
        "bodies": out_bodies,
        "calculated": {
            "engine": base["version"], "tool": f"fit_planet_fixes.py@{head}", "generated": now,
            "model": "hermite: base (analytic elements at TDB; Earth's geocentre via the AA low-precision Moon; outer planets' centres via their moons) plus a cubic Hermite of Horizons - base through the fixes. kepler: two-body arcs from the two neighbouring fixes, smoothstep-blended. Outside the fixes: base plus the end correction, held.",
            "tolerances": {"relPos": REL_POS, "timingS": TIMING_S, "margin": a.margin, "floor": "Horizons (DE440/441), below the bounds"},
            "bodies": summary,
        },
    }
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {out} ({os.path.getsize(out) / 1024:.1f} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
