#!/usr/bin/env python3
"""Phobos's and Deimos's own elements (engine/bodies.js, without the moon fixes) against JPL Horizons, 2001 to 2027.

The planes their orbits precess about are pinned by outside figures: Phobos's is Mars's equator (the IAU pole in
engine/axes.js), Deimos's is JPL's Laplace plane for it (https://ssd.jpl.nasa.gov/sats/elem/, MAR099: 316.6, 53.5). An
orbit fitted about another plane misses by up to that angle at every turn: 277 and 286 km until engine 0.42.2.

The Horizons rows are a few of those held in sources/horizons/ (moons 401 and 402 from 500@499, ecliptic J2000, UT, km),
copied here so the check needs no archive.

    tools/.venv/bin/python tools/check_mars_moons.py
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import AU_KM, J2000_JD, run_engine_js  # noqa: E402

LIMIT_KM = {"Phobos": 35, "Deimos": 100}        # the worst of every held row, 2001 to 2027, is 26 and 86
LAPLACE = {"Deimos": (316.6, 53.5)}             # JPL, to a tenth of a degree
# JD (UT), x, y, z (km)
ROWS = {
    "Phobos": [
        (2451910.500000000, 2996.63, -8541.91, -2195.98),
        (2451997.916666667, 7275.11, -4210.70, -4023.21),
        (2452362.687500000, -1570.83, -9375.00, 340.67),
        (2452814.875000000, -5572.46, -7037.57, 2246.18),
        (2453267.062500000, -7876.26, -3484.65, 3782.91),
        (2453719.260416667, -8458.08, 44.70, 4173.83),
        (2454171.447916667, -7147.36, 4408.08, 3857.82),
        (2454623.635416667, -4185.02, 8115.61, 2625.18),
        (2455075.833333333, -1250.04, 9157.16, 1152.02),
        (2455528.020833333, 2719.24, 8892.83, -726.93),
        (2455980.208333333, 6611.56, 6113.96, -3045.10),
        (2456432.395833333, 8258.28, 1514.34, -3874.29),
        (2456884.593750000, 8296.44, -1132.44, -4370.26),
        (2457336.781250000, 6324.51, -6123.36, -3354.62),
        (2457788.968750000, 2725.55, -8585.61, -2088.98),
        (2458241.166666667, 176.04, -9501.51, -483.04),
        (2458693.354166667, -4439.55, -8029.83, 1520.67),
        (2459145.541666667, -7081.99, -5047.20, 3407.50),
        (2459597.729166667, -8563.97, 42.20, 4111.10),
        (2460049.927083333, -7705.54, 2891.69, 4188.27),
        (2460502.114583333, -5638.81, 6926.69, 3110.48),
        (2460751.989583333, 6468.11, -5995.18, -3539.51),
        (2460954.302083333, -1101.23, 9262.77, 1221.08),
        (2461406.500000000, 1127.18, 9202.19, -80.75),
    ],
    "Deimos": [
        (2451910.500000000, -12446.60, 18384.85, 7594.84),
        (2452362.666666667, -20664.24, -3661.30, 10489.87),
        (2452814.875000000, -3706.71, -23157.67, 272.87),
        (2453267.041666667, 16068.45, -14279.49, -9372.51),
        (2453719.250000000, 17528.82, 13424.21, -7913.58),
        (2454171.416666667, -1307.79, 23275.01, 2626.77),
        (2454623.625000000, -20340.60, 4726.61, 10697.24),
        (2455075.833333333, -10942.76, -20432.71, 3622.88),
        (2455528.000000000, 10282.40, -19901.02, -6954.75),
        (2455980.208333333, 20623.31, 5739.40, -9580.89),
        (2456432.375000000, 6338.52, 22564.56, -914.32),
        (2456884.583333333, -17369.36, 12552.57, 9545.35),
        (2457336.750000000, -19093.47, -11030.74, 8011.89),
        (2457788.958333333, 3115.23, -22966.92, -3626.35),
        (2458241.166666667, 21031.20, -2724.50, -10019.58),
        (2458693.333333333, 13182.19, 18899.51, -4368.22),
        (2459145.541666667, -12093.89, 18790.24, 7129.11),
        (2459597.708333333, -21302.78, -2942.10, 9375.22),
        (2460049.916666667, -4504.26, -23026.20, 210.79),
        (2460502.083333333, 16088.15, -14938.86, -8275.63),
        (2460954.291666667, 18325.60, 12721.44, -7245.32),
        (2461394.875000000, 18786.88, 11847.00, -7546.13),
        (2461400.000000000, 13690.88, 18413.65, -4865.84),
        (2461406.500000000, -5169.81, 22563.35, 3747.35),
    ],
}

JS = """async (jobs) => {
  const E = await import('/engine/index.js'), of = Object.fromEntries(E.systemMoons('Mars').map((m) => [m.name, m.elements]));
  const r = E.BODY_ROTATION.Mars;
  E.setMoonFixes(await (await fetch('/data/bodies/moon_fixes.json')).json());
  return { equator: [r.ra, r.dec], moons: Object.fromEntries(Object.entries(jobs).map(([n, ts]) =>
    [n, { pole: of[n].refPoleRaDec, pos: ts.map((t) => E.computeSatelliteOffsetAnalytic(of[n], t).posAU), drawn: ts.map((t) => E.computeSatelliteOffset(of[n], t).posAU) }])) };
}"""


def apart(a, b):
    """Degrees between two poles (RA, Dec)."""
    u, v = (np.array([math.cos(math.radians(d)) * math.cos(math.radians(r)), math.cos(math.radians(d)) * math.sin(math.radians(r)), math.sin(math.radians(d))])
            for r, d in (a, b))
    return math.degrees(math.acos(min(1.0, float(u @ v))))


def main():
    got = run_engine_js(JS, {n: [r[0] - J2000_JD for r in rows] for n, rows in ROWS.items()})
    bad = 0

    def check(ok, what):
        nonlocal bad
        bad += not ok
        print(("ok   " if ok else "FAIL ") + what)
    for n, rows in ROWS.items():
        m = got["moons"][n]
        off = np.linalg.norm(np.array(m["pos"]) * AU_KM - np.array([r[1:] for r in rows]), axis=1)
        check(off.max() < LIMIT_KM[n], f"{n}: {off.max():.0f} km from Horizons at worst, {len(rows)} dates in 2001 to 2027 (limit {LIMIT_KM[n]})")
        off = np.linalg.norm(np.array(m["drawn"]) * AU_KM - np.array([r[1:] for r in rows]), axis=1)
        check(off.max() < 10, f"{n}, as drawn, with its fixes: {off.max():.1f} km off at worst (limit 10; more means the fixes were fitted to other elements)")
        want, name = (LAPLACE[n], "JPL's Laplace plane") if n in LAPLACE else (got["equator"], "Mars's equator")
        check(apart(m["pole"], want) < 0.1, f"{n}: its orbit is measured from {name} ({apart(m['pole'], want):.3f} deg off)")
    print(f"{'FAILED' if bad else 'passed'}: {3 * len(ROWS) - bad}/{3 * len(ROWS)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
