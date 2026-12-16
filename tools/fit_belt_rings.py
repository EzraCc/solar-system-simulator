#!/usr/bin/env python3
"""The main belt's untracked mass as two rings: radii and mass split.

DE440 integrates 343 asteroids. The n-body check tracks the four largest
(Ceres, Vesta, Pallas, Hygiea) and puts the other 339 into two circular
rings about the Sun (engine/nbody.js `rings`). This finds the two rings
(inner radius a1 with a share f of the mass, outer radius a2 with 1 - f)
that keep three moments of the 339's mass over their semi-major axes a:

  sum m a        the mean radius
  sum m a^2      what a planet outside the belt feels beyond the monopole
                 (Jupiter, Saturn: the quadrupole, the "moment of inertia")
  sum m / a^3    what a planet inside the belt feels (Mars: the tide)

and prints them with how uniform the 339 are: the largest body's share,
and the mass-weighted spread in mean longitude (a smooth ring assumes
none beyond what random phases give).

Sources (cached in sources/horizons/fit_belt_rings/; --refresh to fetch again):
  DE440 header: GMs of the 343 asteroids (MA0001...; Park et al. 2021)
    https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440
  JPL Small-Body Database query API: osculating a, e, i, M, node, peri of
    numbered asteroids with H < 13 (all 343 are among them)
    https://ssd-api.jpl.nasa.gov/sbdb_query.api

    tools/.venv/bin/python tools/fit_belt_rings.py
"""
import argparse
import json
import math
import os
import urllib.parse
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
from source_store import horizons_dir  # noqa: E402
CACHE = horizons_dir("fit_belt_rings")
HEADER_URL = "https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440"
SBDB_URL = "https://ssd-api.jpl.nasa.gov/sbdb_query.api?" + urllib.parse.urlencode(
    {"fields": "pdes,a,e,i,ma,om,w", "sb-kind": "a", "sb-ns": "n", "sb-cdata": '{"AND":["H|LT|13"]}'})
UA = "belt-ring-fit/1.0 (python-urllib)"
TRACKED = {"MA0001", "MA0002", "MA0004", "MA0010"}   # Ceres, Pallas, Vesta, Hygiea
# The next six by DE440 GM, each over 1% of the 343's mass (tested as tracked
# bodies in tools/check_nbody_belt_options.py; not adopted):
# (511) Davida, (704) Interamnia, (52) Europa, (87) Sylvia, (15) Eunomia, (3) Juno
NEXT_SIX = [511, 704, 52, 87, 15, 3]
AU_KM, SEC = 149597870.7, 86400.0


def fetch(url, name, refresh):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if refresh or not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
            open(path, "wb").write(r.read())
    return open(path).read()


def header_constants(text):
    """{name: value} from GROUP 1040 (names) and 1041 (values) of a DE header."""
    names = text.split("GROUP   1040")[1].split("GROUP   1041")[0].split()
    vals = text.split("GROUP   1041")[1].split("GROUP")[0].split()
    names, vals = names[1:1 + int(names[0])], [float(v.replace("D", "E")) for v in vals[1:1 + int(vals[0])]]
    return dict(zip(names, vals))


def two_rings(a, m):
    """f, a1, a2 with f a1^p + (1-f) a2^p = <a^p> for p = 1, 2, -3 (Newton's method)."""
    m = m / m.sum()
    target = np.array([(m * a).sum(), (m * a * a).sum(), (m / a ** 3).sum()])
    def res(x):
        f, p, q = x
        return np.array([f * p + (1 - f) * q, f * p * p + (1 - f) * q * q, f / p ** 3 + (1 - f) / q ** 3]) - target
    x = np.array([0.45, 2.5, 3.3])
    for _ in range(50):
        r = res(x)
        if np.abs(r).max() < 1e-14:
            break
        J = np.column_stack([(res(x + h) - r) / 1e-7 for h in np.eye(3) * 1e-7])
        x = x - np.linalg.solve(J, r)
    assert np.abs(res(x)).max() < 1e-12 and 0 < x[0] < 1 and x[1] < x[2], x
    return x, target


def de440_asteroids(refresh=False):
    """({'MA0001': GM AU^3/d^2, ...} for the 343, {number string: SBDB row})."""
    const = header_constants(fetch(HEADER_URL, "header.440", refresh))
    ma = {k: v for k, v in const.items() if k.startswith("MA") and int(k[2:]) < 8000}
    assert len(ma) == 343, len(ma)
    rows = {r[0]: r for r in json.loads(fetch(SBDB_URL, "sbdb_h13.json", refresh))["data"]}
    return ma, rows


def rings_for(tracked, refresh=False):
    """The untracked asteroids' GM (AU^3/d^2) and their two rings [(a1, f), (a2, 1 - f)]."""
    ma, rows = de440_asteroids(refresh)
    rest = {k: v for k, v in ma.items() if k not in tracked}
    a = np.array([float(rows[str(int(k[2:]))][1]) for k in rest])
    gm = np.array(list(rest.values()))
    (f, a1, a2), _ = two_rings(a, gm)
    return gm.sum(), [(a1, f), (a2, 1 - f)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    ma, rows = de440_asteroids(args.refresh)
    rest = {k: v for k, v in ma.items() if k not in TRACKED}
    el = np.array([[float(x) for x in rows[str(int(k[2:]))][1:]] for k in rest])   # a, e, i, M, node, peri
    a, gm = el[:, 0], np.array(list(rest.values()))
    (f, a1, a2), (m1, m2, m3) = two_rings(a, gm)
    w = gm / gm.sum()
    lam = np.radians(el[:, 3] + el[:, 4] + el[:, 5])
    top = sorted(rest.items(), key=lambda kv: -kv[1])[:3]
    kms = AU_KM ** 3 / SEC ** 2
    print(f"DE440 asteroids: 343, GM {sum(ma.values()):.16e} AU^3/d^2; tracked 4: {sum(ma[k] for k in TRACKED) / sum(ma.values()):.1%}")
    print(f"the other 339: GM {gm.sum():.16e} AU^3/d^2 ({gm.sum() * kms:.2f} km^3/s^2)")
    print(f"  a {a.min():.3f}-{a.max():.3f} AU; moments: <a> {m1:.4f}, <a^2>^1/2 {math.sqrt(m2):.4f}, <a^-3>^-1/3 {m3 ** (-1 / 3):.4f} AU")
    print(f"  largest: " + ", ".join(f"({int(k[2:])}) {v / gm.sum():.1%}" for k, v in top))
    print(f"  mean-longitude spread |sum w e^(i lam)|: {abs((w * np.exp(1j * lam)).sum()):.3f} "
          f"(random phases: {math.sqrt((w * w).sum()):.3f}); mass-weighted i {(w * el[:, 2]).sum():.1f} deg")
    print(f"two rings: inner {a1:.5f} AU with {f:.5f} of the mass, outer {a2:.5f} AU with {1 - f:.5f}")


if __name__ == "__main__":
    main()
