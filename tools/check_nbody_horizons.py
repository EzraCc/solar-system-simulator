#!/usr/bin/env python3
"""Verify the engine's n-body core (engine/nbody.js) against JPL Horizons.

Start: Horizons states at 2000-01-01 00:00 TDB (barycentric, ecliptic
J2000) of the Sun, Mercury..Neptune (barycentres; Mercury and Venus are
their centres), Pluto (the Pluto-Charon barycentre), and Earth and the
Moon separately; GMs from DE440 (Park et al. 2021). Integrate backward to
1955 and forward to 2041 and compare with Horizons every 10 days:
heliocentric position error per body per decade (the Moon: geocentric).

Runs: RKF 7(8) (tol 1e-13) Newtonian; the same with the Sun's 1PN term;
Wisdom-Holman (0.1 d step) Newtonian, for comparison.

Missing physics (all runs): asteroids (Ceres, Vesta, Pallas ... about
4.5e-10 solar masses in the main belt; DE440 includes 343 of them plus a
ring), the planets' and the Sun's shapes (J2: the Moon's orbit feels
Earth's), tides (the Moon's secular recession), relativity beyond the
Sun's 1PN term, and the planets' moons other than the Moon (folded into
their system barycentres).

  --md PATH   write the report (default docs/fit-reports/nbody.md)
"""
import argparse
import datetime as dt
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js, AU_KM  # noqa: E402
from fit_horizons_path import hz_get  # noqa: E402

# GM, km^3/s^2: DE440 (Park, Folkner, Williams & Boggs 2021, AJ 161, 105,
# doi:10.3847/1538-3881/abd414; values as in JPL's DE440 header and the
# SSD "Astrodynamic Parameters" page). Mars..Pluto: system GMs (planet +
# moons), matching their barycentres.
GM = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592000, "Earth": 398600.435507,
      "Moon": 4902.800118, "Mars": 42828.375816, "Jupiter": 126712764.100000, "Saturn": 37940584.841800,
      "Uranus": 5794556.400000, "Neptune": 6836527.100580, "Pluto": 975.500000}
HZ = {"Sun": "10", "Mercury": "1", "Venus": "2", "Earth": "399", "Moon": "301", "Mars": "4", "Jupiter": "5",
      "Saturn": "6", "Uranus": "7", "Neptune": "8", "Pluto": "9"}
EPOCH_JD = 2451544.5                     # 2000-01-01 00:00 TDB
START, STOP, STEP = "1954-12-28", "2041-01-01", "10 d"   # the 10-day grid passes through the epoch
SEC = 86400.0


def hz_states(target):
    """[(jd_tdb, pos AU, vel AU/d)] barycentric, ecliptic J2000, TDB."""
    params = {"format": "text", "COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": "'500@0'",
              "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D",
              "CSV_FORMAT": "YES", "OBJ_DATA": "NO", "START_TIME": f"'{START}'", "STOP_TIME": f"'{STOP}'",
              "STEP_SIZE": f"'{STEP}'"}
    text = hz_get(params)
    m = re.search(r"Target body name:.*?\{source:\s*([^}]+?)\s*\}", text)
    rows = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        st = [float(v) for v in p[2:8]]
        rows.append((float(p[0]), st[:3], st[3:]))
    return rows, (m.group(1) if m else None)


JS = """async ({ bodies, ts, runs }) => {
  const N = await import('/engine/nbody.js');
  const def = { star: bodies[0], bodies: bodies.slice(1), epoch: 0, frame: 'barycentric' };
  const out = {};
  for (const run of runs) {
    const sys0 = N.makeSystem(def);
    const res = {};
    for (const b of bodies) res[b.name] = new Array(ts.length);
    const i0 = ts.findIndex((t) => t >= 0);
    const t0 = performance.now();
    for (const [from, to, dir] of [[i0, ts.length, 1], [i0 - 1, -1, -1]]) {
      let s = sys0;
      for (let i = from; i !== to; i += dir) {
        s = N.integrate(s, ts[i], run.opts);
        for (const b of bodies) res[b.name][i] = N.bodyState(s, b.name).pos;
      }
    }
    out[run.id] = { pos: res, ms: performance.now() - t0 };
  }
  return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", default=os.path.join(ROOT, "docs", "fit-reports", "nbody.md"))
    a = ap.parse_args()
    truth, ephem = {}, {}
    for name, hid in HZ.items():
        truth[name], ephem[name] = hz_states(hid)
    jd = np.array([r[0] for r in truth["Sun"]])
    k0 = int(np.argmin(np.abs(jd - EPOCH_JD)))
    assert abs(jd[k0] - EPOCH_JD) < 1e-6
    gm_au = {n: g * SEC * SEC / AU_KM ** 3 for n, g in GM.items()}
    bodies = [{"name": n, "gm": gm_au[n], "pos": truth[n][k0][1], "vel": truth[n][k0][2]} for n in HZ]
    ts = list(jd - EPOCH_JD)
    runs = [{"id": "rkf78", "opts": {"method": "rkf78", "tol": 1e-13}},
            {"id": "rkf78+1PN", "opts": {"method": "rkf78", "tol": 1e-13, "relativity": True}},
            {"id": "wh", "opts": {"method": "wh", "step": 0.1}}]
    res = run_engine_js(JS, {"bodies": bodies, "ts": ts, "runs": runs})

    years = np.array([(dt.datetime(2000, 1, 1) + dt.timedelta(days=j - EPOCH_JD)).year for j in jd])
    decades = sorted({y // 10 * 10 for y in years if 1955 <= y <= 2040})
    T = {n: np.array([r[1] for r in truth[n]]) for n in HZ}
    lines = ["# n-body core against Horizons (engine 0.9.0)", "",
             f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} by `tools/check_nbody_horizons.py` (`engine/nbody.js`).", "",
             "Start: Horizons states at 2000-01-01 00:00 TDB, barycentric, ecliptic J2000 ("
             + ", ".join(f"{n} {HZ[n]}" for n in HZ) + "; ephemeris "
             + ", ".join(sorted({e for e in ephem.values() if e})) + "). GMs: DE440 (Park et al. 2021, AJ 161, 105); "
             "Mars to Pluto are system GMs at their barycentres. Integrated backward to 1955 and forward to 2041, compared with "
             "Horizons every 10 days. Error: heliocentric position (the Moon: geocentric), km, maximum in each decade.", ""]
    summary = {}
    for run in runs:
        rid = run["id"]
        P = {n: np.array(res[rid]["pos"][n]) for n in HZ}
        lines += [f"## {rid} ({res[rid]['ms'] / 1000:.1f} s in the browser)", "",
                  "| Body | " + " | ".join(f"{d}s" for d in decades) + " |", "|---|" + "---|" * len(decades)]
        for n in HZ:
            if n == "Sun":
                continue
            ref = "Earth" if n == "Moon" else "Sun"
            err = np.linalg.norm((P[n] - P[ref]) - (T[n] - T[ref]), axis=1) * AU_KM
            row = [err[(years // 10 * 10) == d].max() for d in decades]
            summary.setdefault(rid, {})[n] = row
            lines.append(f"| {n} | " + " | ".join(f"{v:,.0f}" if v >= 10 else f"{v:.2f}" for v in row) + " |")
        lines.append("")
    # Mercury: what relativity does
    i1955, i2040 = 0, len(decades) - 1
    m0, m1 = summary["rkf78"]["Mercury"], summary["rkf78+1PN"]["Mercury"]
    lines += ["## Notes", "",
              f"- Mercury, Newtonian vs with the Sun's 1PN term: {m0[i1955]:,.0f} -> {m1[i1955]:,.0f} km in the 1950s, "
              f"{m0[i2040]:,.0f} -> {m1[i2040]:,.0f} km in the 2040s. Relativity (43\"/century of perihelion advance) "
              "dominates Mercury's Newtonian error; with the 1PN term the rest is the missing physics below.",
              "- Missing physics: asteroids (DE440 integrates 343 and a belt ring; Mars feels them most), the planets' and "
              "the Sun's shapes (Earth's J2 on the Moon), tides (the Moon's recession), 1PN terms other than the Sun's, and "
              "moons other than ours (inside the system barycentres).",
              "- Wisdom-Holman treats the Moon as a planet of the Sun with Earth's pull as a kick: it needs small steps (0.1 d "
              "here) and is the wrong tool for a tight pair; use RKF 7(8) for the Earth-Moon system.", ""]
    os.makedirs(os.path.dirname(a.md), exist_ok=True)
    with open(a.md, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
