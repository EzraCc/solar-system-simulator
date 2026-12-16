#!/usr/bin/env python3
"""Frame and sign conventions, pinned to data (not to reasoning).

Every place that turns equatorial (ICRF) vectors into ecliptic J2000 ones,
or writes a pole by hand, is checked here against a rotation measured from
JPL Horizons itself: the same state vectors asked for in both frames
(REF_PLANE=FRAME and REF_PLANE=ECLIPTIC). A sign flipped either way fails.
Run it after touching any frame, pole or rotation code (rule in
engine/README.md, "Frames and signs"). Added 2026-12-16, after Earth's pole
in the n-body checks was found tilted the wrong way (engine 0.10.0-0.11.0).

  A. The rotation from Horizons: orthonormal, a pure tilt about x by the
     J2000 obliquity, equatorial z (the north pole) at ecliptic longitude 90.
  B. Copies of the rotation and hand-written poles, against A:
     engine/axes.js eqToEcl; engine/kepler.js refPoleBasis; fit_moon_elements
     pole_basis; fit_moon_fixes ref_basis; check_nbody_horizons ICRF_TO_ECL,
     EARTH_POLE, SUN_POLE; nbody_moon_terms earthPole (at J2000).
  C. Physical anchors (independent of any rotation code):
     - the Sun is north of Earth's equator at the June solstice and south
       at the December one (Horizons, equatorial);
     - the Moon's IAU axes as the engine builds them (figureAxes, with the
       check's MOON_ROT, frame and jd0): its long axis points at Earth on
       average over 1955-2041 and its equator holds Earth within the
       optical librations (|lat| < 7.5 deg).

    tools/.venv/bin/python tools/check_frames.py
"""
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_nbody_horizons as C  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402
from fit_horizons_path import hz_get  # noqa: E402
import fit_moon_elements  # noqa: E402
import fit_moon_fixes  # noqa: E402

RESULTS = []


def check(name, ok, detail):
    RESULTS.append((name, bool(ok), detail))


def vectors(target, center, plane, start, stop, step):
    """[(jd, pos)] from Horizons, ICRF/J2000 axes; plane 'FRAME' (equatorial) or 'ECLIPTIC'."""
    params = {"format": "text", "COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'{center}'",
              "REF_PLANE": plane, "REF_SYSTEM": "J2000", "VEC_TABLE": "1", "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES",
              "OBJ_DATA": "NO", "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'", "STEP_SIZE": f"'{step}'"}
    rows = []
    for line in hz_get(params).split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        rows.append((float(p[0]), np.array([float(v) for v in p[2:5]])))
    return rows


def main():
    # A. the rotation, measured: Moon about Earth and Mars about the Sun, both frames (Kabsch fit)
    eq, ec = [], []
    for target, center in (("301", "500@399"), ("4", "500@10")):
        a = vectors(target, center, "FRAME", "2000-01-01", "2001-01-01", "15 d")
        b = vectors(target, center, "ECLIPTIC", "2000-01-01", "2001-01-01", "15 d")
        eq += [r[1] / np.linalg.norm(r[1]) for r in a]; ec += [r[1] / np.linalg.norm(r[1]) for r in b]
    A, B = np.array(eq), np.array(ec)
    U, _, Vt = np.linalg.svd(A.T @ B)
    R = (U @ Vt).T                                   # ecl = R @ eq
    resid = np.abs(A @ R.T - B).max()
    eps = math.atan2(R[1, 2], R[1, 1])
    pole = R @ [0, 0, 1]
    check("A. Horizons' rotation: a tilt about x by the J2000 obliquity, fits both frames",
          resid < 1e-9 and abs(math.degrees(eps) - 23.4392911) < 1e-6 and abs(R[0, 0] - 1) < 1e-12,
          f"fit residual {resid:.1e}, obliquity {math.degrees(eps):.7f} deg")
    lon = math.degrees(math.atan2(pole[1], pole[0])) % 360
    check("A. Earth's north pole (equatorial z) is at ecliptic longitude 90 deg, latitude 66.56", abs(lon - 90) < 1e-6,
          f"longitude {lon:.6f} deg, latitude {math.degrees(math.asin(pole[2])):.4f} deg, pole {np.round(pole, 9).tolist()}")

    # B. copies, in Python
    def radec(ra, dec):
        ra, dec = math.radians(ra), math.radians(dec)
        return np.array([math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)])
    for name, got in (("check_nbody_horizons ICRF_TO_ECL", np.array(C.ICRF_TO_ECL)),):
        check(f"B. {name} = Horizons' rotation", np.abs(got - R).max() < 1e-9, f"max diff {np.abs(got - R).max():.1e}")
    check("B. check_nbody_horizons EARTH_POLE = R z", np.abs(np.array(C.EARTH_POLE) - pole).max() < 1e-9,
          f"{np.abs(np.array(C.EARTH_POLE) - pole).max():.1e}")
    sp = R @ radec(286.13, 63.87)
    check("B. check_nbody_horizons SUN_POLE = R (IAU RA 286.13, Dec 63.87)", np.abs(np.array(C.SUN_POLE) - sp).max() < 1e-9,
          f"{np.abs(np.array(C.SUN_POLE) - sp).max():.1e}")
    tests = [(40.0, 60.0), (268.057, 64.495), (257.311, -15.175), (0.0, 90.0)]
    d1 = max(np.abs(fit_moon_elements.pole_basis(*t)[2] - R @ radec(*t)).max() for t in tests)
    d2 = max(np.abs(fit_moon_fixes.ref_basis(t)[2] - R @ radec(*t)).max() for t in tests)
    check("B. fit_moon_elements.pole_basis and fit_moon_fixes.ref_basis poles = R (RA, Dec)", d1 < 1e-9 and d2 < 1e-9,
          f"{d1:.1e}, {d2:.1e}")

    # B and C in JS (the engine and the trial module)
    js = r"""async ({ R, tests, rot, frame, jd0, ts, earth }) => {
      const A = await import('/engine/axes.js'), K = await import('/engine/kepler.js');
      const N = await import('/engine/nbody.js'), M = await import('/tools/nbody_moon_terms.js');
      const D = Math.PI / 180, out = {};
      const rd = (ra, dec) => [Math.cos(dec * D) * Math.cos(ra * D), Math.cos(dec * D) * Math.sin(ra * D), Math.sin(dec * D)];
      const mul = (v) => R.map((row) => row[0] * v[0] + row[1] * v[1] + row[2] * v[2]);
      const diff = (a, b) => Math.max(...a.map((q, j) => Math.abs(q - b[j])));
      out.eqToEcl = Math.max(...[[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.3, -0.5, 0.8]].map((v) => diff(A.eqToEcl(v), mul(v))));
      out.refPole = Math.max(...tests.map(([ra, dec]) => diff(K.refPoleBasis({ refPoleRaDec: [ra, dec] })[2], mul(rd(ra, dec)))));
      out.earthPole = diff(M.earthPole(0, 2451545.0), mul([0, 0, 1]));
      // the Moon's axes: Earth's direction in them (lon from the long axis, lat from the equator)
      const lon = [], lat = [];
      ts.forEach((t, i) => {
        const [X, Y, Z] = N.figureAxes({ rot, jd0, M: frame }, t), e = earth[i], n = Math.hypot(...e), u = e.map((q) => q / n);
        const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        lon.push(Math.atan2(dot(u, Y), dot(u, X)) / D); lat.push(Math.asin(dot(u, Z)) / D);
      });
      out.lon = lon; out.lat = lat;
      return out;
    }"""
    moon = vectors("399", "500@301", "ECLIPTIC", "1955-01-01", "2041-01-01", "7 d")   # Earth from the Moon
    jd0 = C.EPOCH_JD
    res = run_engine_js(js, {"R": R.tolist(), "tests": tests, "rot": C.MOON_ROT, "frame": C.ICRF_TO_ECL, "jd0": jd0,
                             "ts": [r[0] - jd0 for r in moon], "earth": [r[1].tolist() for r in moon]})
    check("B. engine/axes.js eqToEcl = Horizons' rotation", res["eqToEcl"] < 1e-9, f"{res['eqToEcl']:.1e}")
    check("B. engine/kepler.js refPoleBasis pole = R (RA, Dec)", res["refPole"] < 1e-9, f"{res['refPole']:.1e}")
    check("B. nbody_moon_terms earthPole at J2000 = R z", res["earthPole"] < 1e-9, f"{res['earthPole']:.1e}")

    # C. physical anchors
    sun = {d: vectors("10", "500@399", "FRAME", d, d.replace("-21", "-22"), "1 d")[0][1] for d in ("2010-06-21", "2010-12-21")}
    dec = {d: math.degrees(math.asin(v[2] / np.linalg.norm(v))) for d, v in sun.items()}
    check("C. the Sun is north of the equator in June, south in December (Horizons, equatorial)",
          dec["2010-06-21"] > 23.3 and dec["2010-12-21"] < -23.3, f"June {dec['2010-06-21']:+.2f} deg, December {dec['2010-12-21']:+.2f} deg")
    lon, lat = np.array(res["lon"]), np.array(res["lat"])
    check("C. the Moon's IAU axes (engine figureAxes, check's MOON_ROT and jd0): long axis at Earth on average, Earth within the librations",
          abs(lon.mean()) < 0.5 and np.abs(lon).max() < 9 and np.abs(lat).max() < 7.5,
          f"Earth's longitude mean {lon.mean():+.2f} deg (range {lon.min():+.1f} to {lon.max():+.1f}), latitude {lat.min():+.1f} to {lat.max():+.1f}")

    fails = 0
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
        fails += not ok
    print(f"checks: {len(RESULTS)}, failed: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
