#!/usr/bin/env python3
"""What the physics engine leaves out for a craft, and what each thing would change.

Flies real stretches of audited craft with the forces our coasts use, then once more with one extra force, and gives the
difference at the end: seconds along the path and km off it. For close passes of planets GMAT flies the pair instead, since
it has the full gravity fields, tides, and air. Nothing here is a pass or fail: it says what is worth adding. Report:
docs/physics-tests/what-we-leave-out.md.

    tools/.venv/bin/python tools/physics_gaps.py [--record]

Needs GMAT and the mission files (see tools/gmat_run.py). Run it again when a force is added or a new kind of flight comes.
"""
import argparse
import concurrent.futures
import datetime as dt
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_engine_gmat as G  # noqa: E402
import gmat_run as R  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402
from gmat_cases import CASES  # noqa: E402

REPORT = os.path.join(ROOT, "docs", "physics-tests", "what-we-leave-out.md")
BOUND_S, BOUND_KM = 60.0, 1000.0        # what a real path may miss by
# name: (what, craft, kernels, start, days, (cr, area m2, mass kg))
STRETCHES = {
    "cruise": ("Lucy between planets, a year", *(CASES["lucy-cruise"][k] for k in ("craft", "kernels", "start", "days", "srp"))),
    "near-sun": ("Parker Solar Probe, two passes of the Sun, 180 days", -96, ["psp/spp_recon_20241109_20250203_v001.bsp"], "2024-12-04T00:00:00", 180, (1.6667, 4.2, 555.0)),
    "belt": ("Psyche in the asteroid belt, a year", -255, ["psyche/psyche_ref_270105-290227_261210_v1.bsp"], "2027-08-01T00:00:00", 360, (1.3, 80.0, 2500.0)),
    "earth-pass": ("Lucy 360 km above Earth, and 180 days after", *(CASES["lucy-earth"][k] for k in ("craft", "kernels", "start")), 180, CASES["lucy-earth"]["srp"]),
    "mercury-pass": ("BepiColombo 235 km above Mercury, and 60 days after", *(CASES["bepicolombo-mercury"][k] for k in ("craft", "kernels", "start")), 60, CASES["bepicolombo-mercury"]["srp"]),
}
TERMS = {
    "sunJ2": "The Sun's flattening (J2 2.2e-7, DE440)",
    "sunSpin": "The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s)",
    "drag": "Sunlight's drag on a moving craft (Poynting-Robertson)",
    "wind": "The solar wind's pressure (2e-9 N/m2 at 1 AU)",
    "ceresVesta": "The pull of Ceres and Vesta, on craft that don't name them",
    "de440": "DE440's masses in place of ours (Sun, planets, Moon)",
    "planetRel": "Relativity near the planets (each planet's own term)",
    "shadow": "A planet's shadow switching sunlight off",
    "shine": "Light and heat from the planet passed",
}
# close passes flown by GMAT in pairs: (what, case or stretch, body, days, field file)
PASSES = [("Lucy 360 km above Earth", "earth-pass", "Earth", 180, "JGM2.cof"),
          ("OSIRIS-REx 17,200 km above Earth", "osiris-rex-earth", "Earth", 180, "JGM2.cof"),
          ("Psyche 4,600 km above Mars (2026-05-15)", (-255, ["psyche/psyche_rec_260501-260713_260804_v1.bsp"], "2026-05-12T00:00:00", (1.3, 80.0, 2500.0)), "Mars", 180, "Mars50c.cof"),
          ("BepiColombo 550 km above Venus (2021-08-10)", (-121, ["bepicolombo/bc_mpo_fcp_00253_20181020_20270411_v02.bsp"], "2021-08-08T00:00:00", (1.3, 60.0, 3900.0)), "Venus", 45,   # it meets Mercury 52 days later
            "MGNP180U.cof")]

JS = r"""async ({ s, terms, gm440 }) => {
  const E = await import('/engine/index.js'), C = await import('/engine/coastlegs.js'), N = await import('/engine/nbody.js');
  const mu0 = E.GM_SUN_AU3_DAY2, KM = E.AU_KM, k3 = mu0 / E.GM_SUN_KM3_S2, c = N.C_AU_PER_DAY, names = C.COAST_BODIES.map((q) => q[0]), nb = names.length;
  const tab = { ...s.table, X: Float64Array.from(s.table.X), M: Float64Array.from(s.table.M), np: 9, moon: true, small: [], gms: C.COAST_BODIES.map((q) => q[1]) };
  const buf = new Float64Array(3 * nb), b0 = new Float64Array(3 * nb), b1 = new Float64Array(3 * nb);
  const unit = (ra, de) => { const a = ra * E.D2R, d = de * E.D2R; return E.eqToEcl([Math.cos(d) * Math.cos(a), Math.cos(d) * Math.sin(a), Math.sin(d)]); };
  const sun = unit(286.13, 63.87), beta = N.srpBeta({ cr: s.srp[0], areaM2: s.srp[1], massKg: s.srp[2] }, { gm: mu0 });
  const J = 1.90e41 / 1.98841e30 * 86400 / (KM * 1000) ** 2;                        // the Sun's spin per unit mass, AU^2/day
  const perArea = s.srp[0] * s.srp[1] / s.srp[2] * 86400 ** 2 / (KM * 1000);        // N/m^2 -> AU/day^2, as the light pushes
  const SHAPE = { Earth: [1.08262539e-3, 6378.1366, unit(0, 90)], Mercury: [5.03e-5, 2440.5, unit(281.0103, 61.4155)] };
  const RADIUS = { Mercury: 2439.4, Venus: 6051.8, Earth: 6371 }, ALBEDO = { Mercury: 0.07, Venus: 0.76, Earth: 0.3 };
  const near = s.near ? names.indexOf(s.near) : -1;
  const orbit = (key, t) => { const e = E.SMALL_BODIES[key].elements, R = E.D2R, n = Math.sqrt(mu0 / e.a ** 3);
    return N.elementsToState(mu0, { a: e.a, e: e.e, i: e.iDeg * R, Om: e.OmDeg * R, w: e.wDeg * R, M: ((e.M0Deg * R + n * (t - e.epochDays)) % (2 * Math.PI)) }).pos; };
  const fly = (term) => {
    const gms = term === 'de440' ? names.map((n) => gm440[n] * k3) : tab.gms, mu = term === 'de440' ? gm440.Sun * k3 : mu0;
    const j2 = (g, R, j, pole, d, out) => { const n2 = d[0] ** 2 + d[1] ** 2 + d[2] ** 2, z = d[0] * pole[0] + d[1] * pole[1] + d[2] * pole[2], f = 1.5 * j * g * (R / KM) ** 2 / n2 ** 2.5;
      for (let q = 0; q < 3; q++) out[3 + q] += f * ((5 * z * z / n2 - 1) * d[q] - 2 * z * pole[q]); };
    const force = (t, x, v, out) => {
      const r = [0, 1, 2].map((q) => x[3 + q] - x[q]), u = [0, 1, 2].map((q) => v[3 + q] - v[q]), R = Math.hypot(...r);
      C.tableBodies(tab, t, buf);
      for (let k = 0; k < nb; k++) { const p = [buf[3 * k], buf[3 * k + 1], buf[3 * k + 2]], d = p.map((q, j) => q - r[j]), d3 = Math.hypot(...d) ** 3, p3 = Math.hypot(...p) ** 3;
        for (let j = 0; j < 3; j++) out[3 + j] += gms[k] * (d[j] / d3 - p[j] / p3); }
      if (near >= 0 && SHAPE[s.near]) { const [j, Rk, pole] = SHAPE[s.near]; j2(gms[near], Rk, j, pole, r.map((q, i) => q - buf[3 * near + i]), out); }
      let lit = 1;
      if (term === 'shadow') lit = N.shadowFraction([0, 0, 0], 695700 / KM, [{ pos: [0, 1, 2].map((q) => buf[3 * near + q]), R: RADIUS[s.near] / KM }], r);
      const P = beta * mu0 / (R * R);
      for (let j = 0; j < 3; j++) out[3 + j] += lit * P * r[j] / R;
      if (term === 'sunJ2') j2(mu0, 696000, 2.1961e-7, sun, r, out);
      if (term === 'sunSpin') { const Jv = sun.map((q) => q * J), h = E.vCross(r, u), vj = E.vCross(u, Jv), rj = r[0] * Jv[0] + r[1] * Jv[1] + r[2] * Jv[2];
        for (let j = 0; j < 3; j++) out[3 + j] += 2 * mu0 / (c * c * R ** 3) * (3 / (R * R) * h[j] * rj + vj[j]); }
      if (term === 'drag') { const vr = (r[0] * u[0] + r[1] * u[1] + r[2] * u[2]) / R; for (let j = 0; j < 3; j++) out[3 + j] -= P / c * (vr * r[j] / R + u[j]); }
      if (term === 'wind') for (let j = 0; j < 3; j++) out[3 + j] += 2e-9 * perArea / (R * R) * r[j] / R;
      if (term === 'ceresVesta') for (const [key, g] of [['ceres', 62.6289], ['vesta', 17.2882]]) { const p = orbit(key, t), d = p.map((q, j) => q - r[j]), d3 = Math.hypot(...d) ** 3, p3 = Math.hypot(...p) ** 3;
        for (let j = 0; j < 3; j++) out[3 + j] += g * k3 * (d[j] / d3 - p[j] / p3); }
      if (term === 'planetRel') { C.tableBodies(tab, t - 1e-3, b0); C.tableBodies(tab, t + 1e-3, b1);
        for (let k = 0; k < nb; k++) { const d = r.map((q, j) => q - buf[3 * k + j]), w = u.map((q, j) => q - (b1[3 * k + j] - b0[3 * k + j]) / 2e-3), D = Math.hypot(...d), f = gms[k] / (c * c * D ** 3);
          const A = 4 * gms[k] / D - (w[0] ** 2 + w[1] ** 2 + w[2] ** 2), B = 4 * (d[0] * w[0] + d[1] * w[1] + d[2] * w[2]); for (let j = 0; j < 3; j++) out[3 + j] += f * (A * d[j] + B * w[j]); } }
      if (term === 'shine') { const p = [0, 1, 2].map((q) => buf[3 * near + q]), d = r.map((q, j) => q - p[j]), D = Math.hypot(...d), S = Math.hypot(...p), a = ALBEDO[s.near];
        const flux = 1361 / (S * S) * (RADIUS[s.near] / KM / D) ** 2, day = Math.max(0, -(d[0] * p[0] + d[1] * p[1] + d[2] * p[2]) / D / S);
        const press = flux * (a * 2 / 3 * day + (1 - a) / 4) / 299792458; for (let j = 0; j < 3; j++) out[3 + j] += press * perArea * d[j] / D; }
    };
    const sys = N.makeSystem({ star: { name: 'Sun', gm: mu }, particles: [{ name: 'c', pos: s.pos, vel: s.vel }], epoch: s.t0 });
    // steps short enough near the planet passed to see its shadow
    const cap = (q) => { if (near < 0) return 2; C.tableBodies(tab, q.t, buf); const d = Math.hypot(...[0, 1, 2].map((j) => q.x[3 + j] - q.x[j] - buf[3 * near + j])) * KM; return Math.min(2, Math.max(2e-4, d / 6e7)); };
    const e = N.integrate(sys, s.t0 + s.days, { tol: 1e-14, relativity: true, forces: [force], maxStep: cap });
    return [[0, 1, 2].map((j) => e.x[3 + j] - e.x[j]), [0, 1, 2].map((j) => e.v[3 + j] - e.v[j])];
  };
  return Object.fromEntries(['base', ...terms].map((q) => [q, fly(q)]));
}"""
# DE440 (Park et al. 2021, Table 2; the file header), km^3/s^2: Earth and Moon apart
GM440 = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592, "Earth": 398600.435507, "Mars": 42828.375816, "Jupiter": 126712764.1,
         "Saturn": 37940584.8418, "Uranus": 5794556.4, "Neptune": 6836527.10058, "Pluto": 975.5, "Moon": 4902.800118}


def split(p, v, q):
    """(seconds along the path, km off it) between two end points, km and km/s."""
    d, speed = np.asarray(q) - p, np.linalg.norm(v)
    along = d @ v / speed
    return abs(along) / speed, float(np.linalg.norm(d - along * np.asarray(v) / speed))


def start(craft, kernels, begin):
    import spiceypy as sp
    sp.kclear()
    for k in ["generic/de440s.bsp", *kernels]:
        sp.furnsh(os.path.join(R.NAIF, k))
    et = (dt.datetime.fromisoformat(begin) - dt.datetime(2000, 1, 1, 12)).total_seconds()
    s, _ = sp.spkgeo(craft, et, "J2000", 10)
    return et / G.DAY, np.array(s)


def long_stretches():
    def one(item):
        key, (craft, days, srp, t0, s) = item
        near = {"earth-pass": "Earth", "mercury-pass": "Mercury"}.get(key)
        terms = [t for t in TERMS if near or t not in ("shadow", "shine")]
        arg = {"t0": t0, "days": days, "srp": srp, "near": near, "pos": (G.ECL @ s[:3] / G.AU_KM).tolist(), "vel": (G.ECL @ s[3:] * G.DAY / G.AU_KM).tolist(),
               "table": G.tables(os.path.join(R.NAIF, "generic", "de440s.bsp"), t0, days, (0.25, 0.1))}
        out = run_engine_js(JS, {"s": arg, "terms": terms, "gm440": GM440})
        p, v = np.array(out["base"][0]) * G.AU_KM, np.array(out["base"][1]) * G.AU_KM / G.DAY
        return key, {t: split(p, v, np.array(out[t][0]) * G.AU_KM) for t in terms}
    jobs = {k: (craft, days, srp, *start(craft, kern, begin)) for k, (_, craft, kern, begin, days, srp) in STRETCHES.items()}
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        return dict(pool.map(one, jobs.items()))


def close_passes():
    K = R.constants()
    os.makedirs(R.WORK, exist_ok=True)
    folder = {"Earth": "earth", "Mars": "mars", "Venus": "venus"}
    jobs = []
    for i, (what, src, body, days, field) in enumerate(PASSES):
        if isinstance(src, tuple):
            craft, kernels, begin, srp = src
        elif src in STRETCHES:
            _, craft, kernels, begin, _, srp = STRETCHES[src]
        else:
            craft, kernels, begin, srp = (CASES[src][k] for k in ("craft", "kernels", "start", "srp"))
        _, s = start(craft, kernels, begin)
        case = f"pass{i}"
        CASES[case] = {"start": begin, "days": days, "srp": srp, "_state": (list(s[:3]), list(s[3:]))}
        pot = f"../data/gravity/{folder[body]}/{field}"
        variants = {"flat": (2, 0, ""), "field": (20, 20, "")}
        if body == "Earth":
            variants["tides"] = (20, 20, "tide")
            if src == "earth-pass":
                variants["noair"], variants["air"] = (20, 20, "noair"), (20, 20, "air")   # GMAT has air only about the central body
        jobs += [(what, case, body, pot, n, v) for n, v in variants.items()]

    def one(job):
        what, case, body, pot, name, (deg, order, extra) = job
        about = extra in ("noair", "air")
        step = (name, "", {"planets": True, "relativity": not about})
        out = os.path.join(R.WORK, f"{case}-{name}.txt")
        text, _ = R.script(case, step, K, ("RungeKutta89", 1e-12 if about else 1e-13), out)
        text = text.replace("FM.PrimaryBodies = {}", f"FM.PrimaryBodies = {{{body}}}")
        if about:
            text = text.replace("FM.CentralBody = Sun", f"FM.CentralBody = {body}")
        lines = [f"GMAT FM.GravityField.{body}.Degree = {deg}", f"GMAT FM.GravityField.{body}.Order = {order}", f"GMAT FM.GravityField.{body}.PotentialFile = '{pot}'",
                 f"GMAT FM.GravityField.{body}.TideModel = '{'SolidAndPole' if extra == 'tide' else 'None'}'"]
        if extra == "air":
            lines += ["GMAT FM.Drag.AtmosphereModel = JacchiaRoberts", "GMAT FM.Drag.F107 = 130", "GMAT FM.Drag.F107A = 130", "GMAT FM.Drag.MagneticIndex = 3"]
            text = text.replace("GMAT Sat.Cr", f"GMAT Sat.Cd = 2.2\nGMAT Sat.DragArea = {CASES[case]['srp'][1]}\nGMAT Sat.Cr")
        pm = next(ln for ln in text.splitlines() if "FM.PointMasses" in ln)
        text = text.replace(pm, pm.replace(f", {body}", "")).replace("GMAT FM.RelativisticCorrection", "\n".join(lines) + "\nGMAT FM.RelativisticCorrection")
        return (what, name), R.launch(f"{case}-{name}", text, out)[-1]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        ends = dict(pool.map(one, jobs))
    res = {}
    for (what, name), row in ends.items():
        base = {"field": "flat", "tides": "field", "air": "noair"}.get(name)
        if base:
            b = ends[(what, base)]
            res[(what + f", and {next(q[3] for q in PASSES if q[0] == what)} days after", name)] = split(np.array(b[1:4]), np.array(b[4:7]), row[1:4])
    return res


def verdict(s, km):
    q = max(s / BOUND_S, km / BOUND_KM)
    return "**worth adding**" if q >= 0.1 else "small" if q >= 0.01 else "no"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--record", action="store_true", help="write docs/physics-tests/what-we-leave-out.md")
    a = ap.parse_args()
    num = lambda q: f"{q:.2g}" if q < 100 else f"{q:,.0f}"  # noqa: E731
    rows = []
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        f1 = pool.submit(close_passes)
        long = long_stretches()
        near = f1.result()
    for key, got in long.items():
        for t, (s, km) in got.items():
            rows.append((TERMS[t], STRETCHES[key][0], s, km, "our engine, with and without"))
    label = {"field": "The planet's full gravity field (20 x 20), past its flattening", "tides": "Earth's tides", "air": "The air at the lowest point (Jacchia-Roberts, medium Sun)"}
    for (what, name), (s, km) in near.items():
        rows.append((label[name], what, s, km, "GMAT, with and without"))
    rows.sort(key=lambda q: -max(q[2] / BOUND_S, q[3] / BOUND_KM))
    for r in rows:
        print(f"{verdict(r[2], r[3]).strip('*'):13} {r[2]:10.3g} s {r[3]:10.3g} km  {r[0]} | {r[1]}")
    if a.record:
        L = [f"# What we leave out, and what it would change (engine {G.engine_version()})", "",
             f"Written {dt.date.today().isoformat()} by `tools/physics_gaps.py --record`. Don't edit by hand. Our reading of it: [README](README.md).", "",
             "Each row is one real stretch flown twice, with the force and without it, and compared at the end. \"Worth adding\" is a tenth or more of what",
             "a real path may miss by (60 s along it, 1,000 km off it), \"small\" a hundredth or more.", "",
             "| Force | Stretch | Along the path | Off the path | Worth it? | Flown by |", "|---|---|---|---|---|---|"]
        L += [f"| {t} | {w} | {num(s)} s | {num(km)} km | {verdict(s, km)} | {by} |" for t, w, s, km, by in rows]
        with open(REPORT, "w") as f:
            f.write("\n".join(L) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
