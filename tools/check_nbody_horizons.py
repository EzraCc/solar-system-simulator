#!/usr/bin/env python3
"""Verify the engine's n-body core (engine/nbody.js) against JPL Horizons.

Start: Horizons states at 2000-01-01 00:00 TDB (barycentric, ecliptic
J2000) of the Sun, Mercury..Neptune (barycentres; Mercury and Venus are
their centres), Pluto (the Pluto-Charon barycentre), and Earth and the
Moon separately; GMs from DE440 (Park et al. 2021). Integrate backward to
1955 and forward to 2041 and compare with Horizons every 10 days:
heliocentric position error per body (the Moon: geocentric).

Runs (RKF 7(8), tol 1e-13 unless noted):
  newton      Newtonian.
  1pn         the Sun's 1PN term.
  1pn-tight   the same at tol 1e-15: the integrator's own share of the error.
  +ast        1pn plus Ceres, Vesta, Pallas and Hygiea (Horizons states,
              DE440 GMs): 58% of the 343 DE440 asteroids' mass.
  +ast+ring   +ast plus the Kuiper belt ring as DE440 models it: 36 equal
              point masses on a circular orbit of 44 AU in the ecliptic,
              with the DE440 ring's GM.
  +earth      +ast+ring plus Earth's shape: J2-J5 (DE440) about a fixed
              pole, the mean pole of J2000 (+earth-j2: J2 only).
  +mb1        +earth plus the other 339 asteroids of DE440's 343 as one
              ring about the Sun at their mass-weighted mean semi-major
              axis, in the ecliptic (engine `rings`, analytic).
  +mb         the same mass as two rings that keep the 339's moments
              <a>, <a^2> and <a^-3> (tools/fit_belt_rings.py).
  +eih        +mb with every body's 1PN terms (Einstein-Infeld-Hoffmann,
              as DE440) instead of the Sun's alone; 1PN sources: GM >= 1e-12.
  +moon-fig   + the Moon's figure (J2M, C22M about IAU axes).
  +tides      + Earth's tides on the Moon (DE430/DE440 three-band form).
  +sun-j2     + the Sun's J2: the adopted Sol model (engine 0.12.0).
  +kb-ring    +sun-j2 with the Kuiper belt ring as one analytic ring about
              the Sun (engine `rings`) instead of 36 orbiting points: the
              same pull (within 0.1 km) at a third of the run time.
  +kbo        +kb-ring plus DE440's 30 individual KBOs tracked (Horizons
              states, GMs from JPL IOM 392R-21-005): the adopted Sol model.
  +mb-pts     the two rings as 36 point masses each, orbiting (they respond
              to Jupiter, as DE440's asteroids do; the analytic rings are
              rigid and ride on the Sun).
  +ast+kb     the same ring also carrying the GM of DE440's 30 individual
              KBOs (their states aren't used here: lumped into the ring).
              The two bracket the 30 KBOs' effect: most of their mass
              (Eris, ~96 AU now) is farther out than the ring, where it
              pulls on the planets less.
  wh          Wisdom-Holman with the 1PN term, the Earth-Moon barycentre as
              one body (Horizons 3), 0.5 d and 2 d steps, against the same
              bodies with RKF 7(8): the map's own error.
The Sun's own motion: Horizons' Sun about the solar-system barycentre, the
engine's error on it, and how far the integrated bodies' centre of mass is
from the barycentre (Horizons' barycentre includes asteroids and KBOs).

Missing physics (all runs): the other planets' shapes, the Moon's degree
3+ harmonics and its tides, Earth's pole precession (fixed at J2000; 0.2
km, docs/fit-reports/nbody-moon.md), the Sun's Lense-Thirring term, the
339 smaller asteroids as bodies (as smooth rings in +mb1 on), the 30 KBOs
(before +kbo), and the planets' moons other than ours (inside the system barycentres).
Terms tried for the Moon, adopted and not: tools/check_nbody_moon_options.py.

  --md PATH   write the report (default docs/fit-reports/nbody.md)
"""
import argparse
import datetime as dt
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js, AU_KM, rtn  # noqa: E402
from fit_horizons_path import hz_get  # noqa: E402

ENGINE = open(os.path.join(ROOT, "engine", "VERSION")).read().strip()
SEC = 86400.0
KM3S2 = AU_KM ** 3 / SEC ** 2            # AU^3/day^2 -> km^3/s^2
# GM, km^3/s^2: DE440 (Park, Folkner, Williams & Boggs 2021, AJ 161, 105,
# doi:10.3847/1538-3881/abd414, Table 2). Mars..Pluto: system GMs (planet +
# moons), matching their barycentres.
GM = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592000, "Earth": 398600.435507,
      "Moon": 4902.800118, "Mars": 42828.375816, "Jupiter": 126712764.100000, "Saturn": 37940584.841800,
      "Uranus": 5794556.400000, "Neptune": 6836527.100580, "Pluto": 975.500000}
# AU^3/day^2, from the DE440 header constants
# (https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440):
# MA0001 Ceres, MA0004 Vesta, MA0002 Pallas, MA0010 Hygiea; the sum of all
# 343 asteroids; one Kuiper-belt ring point (MA8201..MA8236, 36 equal); the
# sum of the 30 KBOs (MA8001..MA8030).
GM_AST = {"Ceres": 1.396451812308107e-13, "Vesta": 3.8548000225257904e-14, "Pallas": 3.04711463300432e-14,
          "Hygiea": 1.254253076164081e-14}
DE440_AST_SUM = 3.802396865957713e-13
DE440_RING_POINT = 5.522769971698821e-13
DE440_KBO_SUM = 5.162711005565786e-12
HZ = {"Sun": "10", "Mercury": "1", "Venus": "2", "Earth": "399", "Moon": "301", "Mars": "4", "Jupiter": "5",
      "Saturn": "6", "Uranus": "7", "Neptune": "8", "Pluto": "9"}
# Earth's shape, DE440 header: RE (km), J2E..J5E; its axis held at the mean
# pole of J2000, in ecliptic J2000 (obliquity 84381.448", as Horizons' frame).
# The north pole is at ecliptic longitude 90 deg: +y. (Before 2026-12-14 this
# was -y, the pole tilted the wrong way: the Moon 69 km out of its plane;
# docs/fit-reports/nbody-moon.md.) Its precession (0.014 deg/yr) is left out:
# 0.2 km on the Moon (same record).
EARTH_RE_KM = 6378.1366
EARTH_J = [1.08262539e-3, -2.53241e-6, -1.619898e-6, -2.277345e-7]
EPS0 = math.radians(84381.448 / 3600)
EARTH_POLE = [0.0, math.sin(EPS0), math.cos(EPS0)]
ICRF_TO_ECL = [[1.0, 0.0, 0.0], [0.0, math.cos(EPS0), math.sin(EPS0)], [0.0, -math.sin(EPS0), math.cos(EPS0)]]
# Engine 0.12.0 terms (DE440 header constants unless noted):
# - EIH: every body's 1PN terms (relativity 'eih'); 1PN sources the bodies
#   with GM >= EIH_MIN_GM (AU^3/d^2): the Sun, planets, Moon and Pluto, not
#   the asteroids or the Kuiper-ring points (they change nothing, at 2.8x the run time).
# - The Moon's figure: J2M, C22M about the IAU mean-Earth axes (AM = 1738 km);
#   rotation: IAU WGCCRE 2015 (Archinal et al. 2018, Celest Mech Dyn Astr 130:22).
# - Earth's tides on the Moon (Folkner et al. 2014 eq. 31-32): K2E0..2,
#   orbital delays TAUE0..2, rotational TAUER1..2 (days), Earth's spin.
# - The Sun's J2: J2SUN, ASUN (696,000 km) about the IAU solar pole
#   (RA 286.13, Dec 63.87 deg).
EIH_MIN_GM = 1e-12
MOON_R_KM, MOON_J2, MOON_C22 = 1738.0, 2.03214360135e-4, 2.23808505281710e-5
MOON_ROT = {"ra": [269.9949, 0.0031], "dec": [66.5392, 0.0130], "W": [38.3213, 13.17635815, -1.4e-12],
            "E": [[125.045, -0.0529921], [250.089, -0.1059842], [260.008, 13.0120009], [176.625, 13.3407154],
                  [357.529, 0.9856003], [311.589, 26.4057084], [134.963, 13.0649930], [276.617, 0.3287146],
                  [34.226, 1.7484877], [15.134, -0.1589763], [119.743, 0.0036096], [239.961, 0.1643573],
                  [25.053, 12.9590088]],
            "raSin": [-3.8787, -0.1204, 0.0700, -0.0172, 0, 0.0072, 0, 0, 0, -0.0052, 0, 0, 0.0043],
            "decCos": [1.5419, 0.0239, -0.0278, 0.0068, 0, -0.0029, 0.0009, 0, 0, 0.0008, 0, 0, -0.0009],
            "WSin": [3.5610, 0.1208, -0.0642, 0.0158, 0.0252, -0.0066, -0.0047, -0.0046, 0.0028, 0.0052, 0.0040, 0.0019, -0.0044]}
EARTH_TIDES = {"k": [0.335, 0.277, 0.283], "tauO": [0.077, -0.01, -0.209822438268327],
               "tauR": [0.0, 0.0119291228238776, -0.000742362752988307],
               "spin": 2 * math.pi / 0.99726968, "raisers": ["Moon", "Sun"], "on": ["Moon"]}
SUN_R_KM, SUN_J2 = 696000.0, 2.1961391516529825e-07
_a0, _d0 = math.radians(286.13), math.radians(63.87)
_sp = [math.cos(_d0) * math.cos(_a0), math.cos(_d0) * math.sin(_a0), math.sin(_d0)]
SUN_POLE = [sum(ICRF_TO_ECL[r][j] * _sp[j] for j in range(3)) for r in range(3)]
# The other 339 of DE440's asteroids as rings about the Sun, in the ecliptic
# (tools/fit_belt_rings.py: DE440 header GMs, SBDB semi-major axes): their
# GM is DE440_AST_SUM less the four tracked; one ring at <a>, or two rings
# keeping <a>, <a^2> and <a^-3>.
MB_ONE_AU = 2.9292
MB_TWO = [(2.57555, 0.42327), (3.18881, 0.57673)]   # (AU, share of the mass)
HZ_AST = {"Ceres": "1;", "Vesta": "4;", "Pallas": "2;", "Hygiea": "10;"}
EPOCH_JD = 2451544.5                     # 2000-01-01 00:00 TDB
START, STOP, STEP = "1954-12-28", "2041-01-01", "10 d"   # the 10-day grid passes through the epoch
R_SUN_KM = 695700.0                      # IAU 2015 Resolution B3 nominal solar radius
RING_AU, RING_N = 44.0, 36
# DE440's 30 individual Kuiper-belt objects (MA8001-MA8030 in the header):
# name, NAIF id, GM (AU^3/d^2), from D. Farnocchia, "Small-Body Perturber
# Files SB441-N16 and SB441-N343", JPL IOM 392R-21-005 (2021), Table 1
# (https://ssd.jpl.nasa.gov/ftp/eph/small_bodies/asteroids_de441/
# SB441_IOM392R-21-005_perturbers.pdf; sources/pdfs/). Their GMs sum to
# DE440_KBO_SUM exactly. Start states: Horizons at the epoch.
KBOS = [("Orcus", 2090482, 9.4096246431561093e-14), ("2002 MS4", 2307261, 7.6535017490671978e-14),
        ("2006 QH181", 3361580, 6.9916025897378817e-14), ("Salacia", 2120347, 6.5117020793631265e-14),
        ("2003 UZ413", 2455502, 6.4838580755817233e-14), ("2003 AZ84", 2208996, 6.0821235283947692e-14),
        ("2002 AW197", 2055565, 6.0247324245997600e-14), ("Haumea", 2136108, 5.9616300545042843e-13),
        ("Varuna", 2020000, 5.4950752234118650e-14), ("Ixion", 2028978, 4.5176656225097590e-14),
        ("Varda", 2174567, 3.9657768869641912e-14), ("2004 GV9", 2090568, 3.7193502373824432e-14),
        ("2004 XA192", 2230965, 3.6450226020091094e-15), ("2005 RN43", 2145452, 3.6285479917789626e-14),
        ("Makemake", 2136472, 3.4318555006292089e-13), ("2010 KZ39", 3525142, 2.9579875156960054e-14),
        ("2004 XR190", 3308265, 2.9040995181884837e-14), ("2001 UR163", 2042301, 2.7251938920337723e-14),
        ("2007 JJ43", 2278361, 2.6769158975337699e-14), ("Gonggong", 2225088, 2.5856788277090390e-13),
        ("2010 FX86", 3515022, 2.5710342570810209e-14), ("Chaos", 2019521, 2.5383796456297310e-14),
        ("Eris", 2136199, 2.4854480302873160e-12), ("2002 TC302", 2084522, 2.2819963431204538e-13),
        ("2008 ST291", 2528381, 2.1338903510045792e-14), ("2010 RE64", 2523639, 1.9128866968694360e-14),
        ("2002 UX25", 2055637, 1.8603512445448687e-14), ("2010 RF43", 3545742, 1.7561425934907343e-14),
        ("Quaoar", 2050000, 1.5294877459751145e-13), ("Sedna", 2090377, 1.4934867884244863e-13)]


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


def kbo_states():
    """The 30 KBOs as bodies at the epoch: Horizons barycentric ecliptic J2000 states, IOM GMs."""
    out = []
    for name, naif, gm in KBOS:
        params = {"format": "text", "COMMAND": f"'DES={naif};'", "EPHEM_TYPE": "VECTORS", "CENTER": "'500@0'",
                  "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES",
                  "OBJ_DATA": "NO", "TLIST": f"'{EPOCH_JD}'", "TLIST_TYPE": "JD", "TIME_TYPE": "TDB"}
        text = hz_get(params)
        row = [x.strip() for x in text.split("$$SOE")[1].split("$$EOE")[0].strip().split(",")]
        assert abs(float(row[0]) - EPOCH_JD) < 1e-6, (name, row[0])
        st = [float(v) for v in row[2:8]]
        out.append({"name": name, "gm": gm, "pos": st[:3], "vel": st[3:]})
    assert abs(sum(k[2] for k in KBOS) / DE440_KBO_SUM - 1) < 1e-12
    return out


def kuiper(bodies, kbos=None):
    """The Kuiper belt as the adopted Sol model has it: DE440's ring as one analytic ring about the Sun (appended to
    the Sun's rings), plus the 30 KBOs as bodies when given."""
    kb = {"a": RING_AU, "gm": RING_N * DE440_RING_POINT, "pole": [0, 0, 1]}
    out = [{**b, "rings": b.get("rings", []) + [kb]} if b["name"] == "Sun" else b for b in bodies]
    return out + (kbos or [])


JS = """async ({ ts, runs }) => {
  const N = await import('/engine/nbody.js');
  const out = {};
  for (const run of runs) {
    const sys0 = N.makeSystem({ star: run.bodies[0], bodies: run.bodies.slice(1), epoch: 0, frame: 'barycentric' });
    const res = { com: new Array(ts.length) };
    for (const n of run.record) res[n] = new Array(ts.length);
    const i0 = ts.findIndex((t) => t >= 0);
    const t0 = performance.now();
    for (const [from, to, dir] of [[i0, ts.length, 1], [i0 - 1, -1, -1]]) {
      let s = sys0;
      for (let i = from; i !== to; i += dir) {
        s = N.integrate(s, ts[i], run.opts);
        for (const n of run.record) res[n][i] = N.bodyState(s, n).pos;
        res.com[i] = N.centreOfMass(s).pos;
      }
    }
    out[run.id] = { pos: res, ms: performance.now() - t0 };
  }
  return out;
}"""


def ring(gm_total, gm_inside, R=RING_AU, n=RING_N, tag="ring"):
    """n equal point masses on a circular orbit of R in the ecliptic, about the barycentre (default: the Kuiper ring)."""
    v = math.sqrt(gm_inside / R)
    out = []
    for k in range(n):
        a = 2 * math.pi * k / n
        out.append({"name": f"{tag}{k}", "gm": gm_total / n,
                    "pos": [R * math.cos(a), R * math.sin(a), 0.0], "vel": [-v * math.sin(a), v * math.cos(a), 0.0]})
    return out


def earth_shape(b, J=None, pole=None):
    """Earth with its zonal harmonics (default J2-J5 about the J2000 mean pole)."""
    return {**b, "zonal": {"R": EARTH_RE_KM / AU_KM, "J": EARTH_J if J is None else J, "pole": pole or EARTH_POLE}}


def moon_terms(bodies, figure=True, tides=True, sun_j2=True):
    """Engine 0.12.0 Sol terms on a body list (Earth keeps whatever zonal it has)."""
    out = []
    for b in bodies:
        if figure and b["name"] == "Moon":
            b = {**b, "figure": {"R": MOON_R_KM / AU_KM, "J2": MOON_J2, "C22": MOON_C22, "rotation": MOON_ROT,
                                 "frame": ICRF_TO_ECL, "jd0": EPOCH_JD}}
        if tides and b["name"] == "Earth":
            b = {**b, "tides": {**EARTH_TIDES, "R": EARTH_RE_KM / AU_KM, "pole": EARTH_POLE}}
        if sun_j2 and b["name"] == "Sun":
            b = {**b, "zonal": {"R": SUN_R_KM / AU_KM, "J": [SUN_J2], "pole": SUN_POLE}}
        out.append(b)
    return out


ADOPTED_OPTS = {"method": "rkf78", "tol": 1e-13, "relativity": "eih", "eihMinGM": EIH_MIN_GM}


def fmt(v):
    return f"{v:,.0f}" if v >= 10 else f"{v:.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", default=os.path.join(ROOT, "docs", "fit-reports", "nbody.md"))
    a = ap.parse_args()
    kbos = kbo_states()
    truth, ephem = {}, {}
    for name, hid in {**HZ, "EMB": "3", **HZ_AST}.items():
        truth[name], ephem[name] = hz_states(hid)
    jd = np.array([r[0] for r in truth["Sun"]])
    k0 = int(np.argmin(np.abs(jd - EPOCH_JD)))
    assert abs(jd[k0] - EPOCH_JD) < 1e-6
    gm_au = {n: g / KM3S2 for n, g in GM.items()}
    gm_au["EMB"] = gm_au["Earth"] + gm_au["Moon"]
    gm_au.update(GM_AST)

    def st(n):
        return {"name": n, "gm": gm_au[n], "pos": truth[n][k0][1], "vel": truth[n][k0][2]}
    base = [st(n) for n in HZ]
    def shaped(bodies, J):
        return [{**b, "zonal": {"R": EARTH_RE_KM / AU_KM, "J": J, "pole": EARTH_POLE}} if b["name"] == "Earth" else b
                for b in bodies]
    emb = [st(n) for n in HZ if n not in ("Earth", "Moon")]
    emb.insert(3, st("EMB"))
    ast = base + [st(n) for n in HZ_AST]
    ring_gm = RING_N * DE440_RING_POINT
    gm_in = sum(gm_au[b["name"]] for b in ast)
    kb, rg = ring(ring_gm + DE440_KBO_SUM, gm_in), ring(ring_gm, gm_in)
    gm_mb = DE440_AST_SUM - sum(GM_AST.values())
    def belt(bodies, rings):
        return [{**b, "rings": [{"a": r, "gm": gm_mb * f, "pole": [0, 0, 1]} for r, f in rings]} if b["name"] == "Sun" else b
                for b in bodies]
    gm_inner = sum(gm_au[n] for n in ("Sun", "Mercury", "Venus", "Earth", "Moon", "Mars"))
    mb_pts = sum((ring(gm_mb * f, gm_inner, r, RING_N, f"mb{r}-") for r, f in MB_TWO), [])
    planets = [n for n in HZ if n != "Sun"]
    rec_emb = [b["name"] for b in emb]
    one = {"method": "rkf78", "tol": 1e-13, "relativity": True}
    runs = [{"id": "newton", "bodies": base, "record": list(HZ), "opts": {"method": "rkf78", "tol": 1e-13}},
            {"id": "1pn", "bodies": base, "record": list(HZ), "opts": one},
            {"id": "1pn-tight", "bodies": base, "record": list(HZ), "opts": {**one, "tol": 1e-15}},
            {"id": "+ast", "bodies": ast, "record": list(HZ), "opts": one},
            {"id": "+ast+ring", "bodies": ast + rg, "record": list(HZ), "opts": one},
            {"id": "+earth-j2", "bodies": shaped(ast, EARTH_J[:1]) + rg, "record": list(HZ), "opts": one},
            {"id": "+earth", "bodies": shaped(ast, EARTH_J) + rg, "record": list(HZ), "opts": one},
            {"id": "+mb1", "bodies": belt(shaped(ast, EARTH_J), [(MB_ONE_AU, 1.0)]) + rg, "record": list(HZ), "opts": one},
            {"id": "+mb", "bodies": belt(shaped(ast, EARTH_J), MB_TWO) + rg, "record": list(HZ), "opts": one},
            {"id": "+eih", "bodies": belt(shaped(ast, EARTH_J), MB_TWO) + rg, "record": list(HZ), "opts": ADOPTED_OPTS},
            {"id": "+moon-fig", "bodies": moon_terms(belt(shaped(ast, EARTH_J), MB_TWO), tides=False, sun_j2=False) + rg,
             "record": list(HZ), "opts": ADOPTED_OPTS},
            {"id": "+tides", "bodies": moon_terms(belt(shaped(ast, EARTH_J), MB_TWO), sun_j2=False) + rg, "record": list(HZ),
             "opts": ADOPTED_OPTS},
            {"id": "+sun-j2", "bodies": moon_terms(belt(shaped(ast, EARTH_J), MB_TWO)) + rg, "record": list(HZ), "opts": ADOPTED_OPTS},
            {"id": "+kb-ring", "bodies": kuiper(moon_terms(belt(shaped(ast, EARTH_J), MB_TWO))), "record": list(HZ),
             "opts": ADOPTED_OPTS},
            {"id": "+kbo", "bodies": kuiper(moon_terms(belt(shaped(ast, EARTH_J), MB_TWO)), kbos), "record": list(HZ),
             "opts": ADOPTED_OPTS},
            {"id": "+mb-pts", "bodies": shaped(ast, EARTH_J) + rg + mb_pts, "record": list(HZ), "opts": one},
            {"id": "+ast+kb", "bodies": ast + kb, "record": list(HZ), "opts": one},
            {"id": "emb-rkf", "bodies": emb, "record": rec_emb, "opts": one},
            {"id": "wh 0.1 d", "bodies": emb, "record": rec_emb, "opts": {"method": "wh", "step": 0.1, "relativity": True}},
            {"id": "wh 0.5 d", "bodies": emb, "record": rec_emb, "opts": {"method": "wh", "step": 0.5, "relativity": True}},
            {"id": "wh 2 d", "bodies": emb, "record": rec_emb, "opts": {"method": "wh", "step": 2, "relativity": True}}]
    ts = list(jd - EPOCH_JD)
    res = run_engine_js(JS, {"ts": ts, "runs": runs})

    years = np.array([(dt.datetime(2000, 1, 1) + dt.timedelta(days=j - EPOCH_JD)).year for j in jd])
    years = np.clip(years, 1955, 2040)          # the grid's first days (Dec 1954) and last (Jan 2041) join their neighbours
    decades = sorted({y // 10 * 10 for y in years})
    T = {n: np.array([r[1] for r in truth[n]]) for n in truth}
    P = {rid: {n: np.array(v) for n, v in res[rid]["pos"].items()} for rid in res}

    def helio_err(rid, n, ref_run=None):
        ref = "Earth" if n == "Moon" else "Sun"
        Q, R = P[rid], (P[ref_run] if ref_run else T)
        return np.linalg.norm((Q[n] - Q[ref]) - (R[n] - R[ref]), axis=1) * AU_KM

    def decade_table(rid):
        out = ["| Body | " + " | ".join(f"{d}s" for d in decades) + " |", "|---|" + "---|" * len(decades)]
        for n in planets:
            err = helio_err(rid, n)
            out.append(f"| {n} | " + " | ".join(fmt(err[(years // 10 * 10) == d].max()) for d in decades) + " |")
        return out

    mx = {rid: {n: helio_err(rid, n).max() for n in planets} for rid in ("newton", "1pn", "+ast", "+ast+ring", "+earth-j2", "+earth", "+mb1", "+mb", "+eih", "+moon-fig", "+tides", "+sun-j2", "+kb-ring", "+kbo", "+mb-pts", "+ast+kb")}
    integ = {n: helio_err("1pn", n, "1pn-tight").max() for n in planets}

    # the Sun about the barycentre
    sun_r = np.linalg.norm(T["Sun"], axis=1) * AU_KM
    gsum = sum(gm_au[b["name"]] for b in base)
    com0 = sum(gm_au[b["name"]] * np.array(b["pos"]) for b in base) / gsum
    comv = sum(gm_au[b["name"]] * np.array(b["vel"]) for b in base) / gsum
    com = P["1pn"]["com"]
    com_drift = np.linalg.norm(com - com[k0], axis=1) * AU_KM
    sun_err = {rid: np.linalg.norm(P[rid]["Sun"] - T["Sun"], axis=1).max() * AU_KM for rid in ("newton", "1pn", "+ast+ring", "+mb", "+sun-j2", "+kbo")}

    lines = [f"# n-body core against Horizons (engine {ENGINE})", "",
             f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} by `tools/check_nbody_horizons.py` (`engine/nbody.js`).", "",
             "Start: Horizons states at 2000-01-01 00:00 TDB, barycentric, ecliptic J2000 ("
             + ", ".join(f"{n} {HZ[n]}" for n in HZ) + "; Earth-Moon barycentre 3; Ceres, Vesta, Pallas, Hygiea; ephemeris "
             + ", ".join(sorted({e for e in ephem.values() if e})) + "). GMs: DE440 (Park et al. 2021, AJ 161, 105, Table 2; "
             "the DE440 header for the asteroids and the Kuiper belt); Mars to Pluto are system GMs at their barycentres. "
             "Integrated with RKF 7(8) (tol 1e-13) backward to 1955 and forward to 2041 and compared with Horizons every 10 days. "
             "Error: heliocentric position (the Moon: geocentric), km.", "",
             "A consistency test: the engine starts from DE441's own states and is asked to reproduce DE441's motion with less "
             "physics. It shows what each piece of physics is worth, not accuracy against observations (Park et al. give that "
             "for DE440 itself).", "",
             "## Summary: maximum error 1955-2041, km", "",
             "Each column adds to the one before it, except: the three main-belt columns are alternatives (the same mass as one "
             "ring, as two, or as two rings of 36 orbiting points; the next four build on two rings), and the last is the Kuiper belt ring with the 30 KBOs' mass lumped into it too (on the Kuiper "
             "ring column, without Earth's shape). Earth's shape: its zonal harmonics from DE440 about the mean pole of J2000, "
             "J2 alone, then J2 to J5. Main belt: DE440's other 339 asteroids as rings about the Sun. EIH: every body's 1PN terms "
             "(the Sun's alone before). Kuiper ring analytic: the same ring as one smooth ring about the Sun instead of 36 "
             "orbiting points. + 30 KBOs is the adopted model.", "",
             "| Body | Newtonian | + Sun's 1PN | + 4 largest asteroids | + Kuiper belt ring | + Earth's J2 | + Earth's J3-J5 | + main belt, one ring | + main belt, two rings | + EIH | + Moon's figure | + Earth's tides | + Sun's J2 | Kuiper ring analytic | + 30 KBOs | two rings as orbiting points | Kuiper ring + KBOs' mass | integrator's own (tol 1e-13 vs 1e-15) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in planets:
        lines.append(f"| {n} | {fmt(mx['newton'][n])} | {fmt(mx['1pn'][n])} | {fmt(mx['+ast'][n])} | {fmt(mx['+ast+ring'][n])} "
                     f"| {fmt(mx['+earth-j2'][n])} | {fmt(mx['+earth'][n])} | {fmt(mx['+mb1'][n])} | {fmt(mx['+mb'][n])} | {fmt(mx['+eih'][n])} "
                     f"| {fmt(mx['+moon-fig'][n])} | {fmt(mx['+tides'][n])} | {fmt(mx['+sun-j2'][n])} | {fmt(mx['+kb-ring'][n])} "
                     f"| {fmt(mx['+kbo'][n])} | {fmt(mx['+mb-pts'][n])} "
                     f"| {fmt(mx['+ast+kb'][n])} | {integ[n]:.3f} |")
    lines += ["", "Run times in the browser: " + ", ".join(f"{r['id']} {res[r['id']]['ms'] / 1000:.1f} s" for r in runs) + ".", ""]

    lines += ["## The Sun moves", "",
              f"Horizons' Sun is {sun_r.min():,.0f} to {sun_r.max():,.0f} km from the solar-system barycentre over 1955-2041 "
              f"({sun_r.min() / R_SUN_KM:.2f} to {sun_r.max() / R_SUN_KM:.2f} solar radii), mostly from Jupiter's and Saturn's "
              "pulls. The engine integrates the Sun as a body like the others, so it carries this motion.", "",
              f"- The engine's Sun against Horizons' (barycentric), at most: Newtonian {sun_err['newton']:,.1f} km, with the 1PN "
              f"term {sun_err['1pn']:,.1f} km, with the asteroids and the Kuiper ring {sun_err['+ast+ring']:,.1f} km, with "
              f"Earth's shape and the main-belt rings too {sun_err['+mb']:,.1f} km, the engine 0.12.0 model {sun_err['+sun-j2']:,.1f} km, "
              f"the adopted model (with the 30 KBOs) {sun_err['+kbo']:,.1f} km.",
              "- Horizons' barycentre includes the asteroids and the Kuiper belt, so the integrated bodies' centre of mass is not "
              f"quite at it: {np.linalg.norm(com0) * AU_KM:,.1f} km away at the start, moving at "
              f"{np.linalg.norm(comv) * AU_KM / SEC * 1e6:.3f} mm/s ({com_drift.max():,.2f} km over the span): the missing bodies "
              "carry the opposite momentum. The engine keeps Horizons' axes, so this drift is real motion in that frame, part of the "
              "Sun's error above; heliocentric errors don't see it. Before engine 0.9.1, Wisdom-Holman assumed the centre of mass was at rest and put the Sun "
              "and every velocity off by its drift (self-check: a moving centre of mass).", ""]

    lines += ["## Newtonian, by decade", ""] + decade_table("newton") + [""]
    lines += ["## With the Sun's 1PN term, by decade", ""] + decade_table("1pn") + [""]
    lines += ["## With the Sun's 1PN term, 4 asteroids and the Kuiper belt ring, by decade", ""] + decade_table("+ast+ring") + [""]

    lines += ["## With Earth's J2-J5 as well, by decade", ""] + decade_table("+earth") + [""]
    lines += ["## With the main belt as two rings as well, by decade", ""] + decade_table("+mb") + [""]
    lines += ["## With EIH, the Moon's figure, Earth's tides and the Sun's J2 as well (engine 0.12.0's model), by decade", ""] + decade_table("+sun-j2") + [""]
    lines += ["## The adopted model (the Kuiper ring analytic, the 30 KBOs tracked), by decade", ""] + decade_table("+kbo") + [""]
    Vh = {n: np.array([r[2] for r in truth[n]]) for n in truth}
    lines += ["## The adopted model, by direction", "",
              "Maximum over 1955-2041, km, split along the body's path (along-track: the same path reached earlier or later; "
              "also as seconds), across it in the orbit plane, and out of the plane, on Horizons' heliocentric orbit (the Moon: "
              "geocentric). Only the along-track part is timing.", "",
              "| Body | total | along-track | as time, s | across, in plane | out of plane |", "|---|---|---|---|---|---|"]
    for n in planets:
        ref = "Earth" if n == "Moon" else "Sun"
        tot, acr, alo, nor, secs = rtn(T[n] - T[ref], Vh[n] - Vh[ref], P["+kbo"][n] - P["+kbo"][ref])
        lines.append(f"| {n} | {fmt(tot.max())} | {fmt(np.abs(alo).max())} | {np.abs(secs).max():.2f} | {fmt(np.abs(acr).max())} "
                     f"| {fmt(np.abs(nor).max())} |")
    lines += [""]
    lines += ["## Wisdom-Holman against RKF 7(8)", "",
              "Same bodies (the Earth-Moon barycentre as one body, Horizons 3), both with the Sun's 1PN term: the map's own "
              "error, maximum 1955-2041, km.", "",
              "| Body | 0.1 d step | 0.5 d step | 2 d step | 2 d: along-track | 2 d: off the path |", "|---|---|---|---|---|---|"]
    for n in rec_emb[1:]:
        e = [np.linalg.norm((P[w][n] - P[w]["Sun"]) - (P["emb-rkf"][n] - P["emb-rkf"]["Sun"]), axis=1).max() * AU_KM
             for w in ("wh 0.1 d", "wh 0.5 d", "wh 2 d")]
        _, acr, alo, nor, _ = rtn(P["emb-rkf"][n] - P["emb-rkf"]["Sun"], Vh[n] - Vh["Sun"], P["wh 2 d"][n] - P["wh 2 d"]["Sun"])
        lines.append(f"| {n} | {fmt(e[0])} | {fmt(e[1])} | {fmt(e[2])} | {fmt(np.abs(alo).max())} "
                     f"| {fmt(np.hypot(acr, nor).max())} |")
    lines += ["", "The error grows as the step squared and is the map's own (the 1PN kick adds nothing measurable): plain "
              f"Wisdom-Holman needs about 0.05 d for Mercury to stay within tens of km, but is good to a few km for the outer "
              "planets at 2 d. It is almost all along-track: the bodies keep their paths and drift in time, the mean-motion "
              "offset that symplectic correctors (Wisdom, Holman & Touma 1996) remove. Without them it is no faster than RKF "
              f"7(8) for the Sol model: RKF {res['emb-rkf']['ms'] / 1000:.1f} s, Wisdom-Holman at 0.1 d "
              f"{res['wh 0.1 d']['ms'] / 1000:.1f} s. Correctors not done (not needed while no long or many-particle runs use "
              "Wisdom-Holman; the Sol model needs RKF anyway for EIH, figures and tides).", ""]

    m0, m1 = mx["newton"], mx["1pn"]
    ast4 = sum(GM_AST.values())
    lines += ["## Notes", "",
              f"- Relativity: Newtonian to 1PN, Mercury {fmt(m0['Mercury'])} -> {fmt(m1['Mercury'])} km, Venus "
              f"{fmt(m0['Venus'])} -> {fmt(m1['Venus'])}, Earth {fmt(m0['Earth'])} -> {fmt(m1['Earth'])}. Mostly not the "
              "perihelion advance (Mercury's 43\"/century moves it about 2,000 km in 45 years, Venus's nearly circular orbit about "
              "14 km): started from the same position and velocity, a Newtonian orbit has a slightly different period from the "
              "relativistic one, and the planet drifts along its orbit.",
              f"- Asteroids: DE440 integrates 343 main-belt asteroids (about 90% of the belt's mass) and no main-belt ring; their "
              f"GMs total {DE440_AST_SUM * KM3S2:,.1f} km^3/s^2 ({DE440_AST_SUM / gm_au['Sun']:.2g} solar masses). Ceres, Vesta, "
              f"Pallas and Hygiea are {ast4 / DE440_AST_SUM:.0%} of that.",
              f"- Main belt: the other 339 ({gm_mb * KM3S2:.1f} km^3/s^2) as rings about the Sun in the ecliptic (`rings` in "
              "engine/nbody.js: a uniform ring's pull from elliptic integrals, attached to the Sun, which takes the reaction). "
              "None of the 339 is more than 5.5% of their mass ((511) Davida) and their spread in mean longitude is near what "
              "random phases give, so a smooth ring fits; they spread from 1.46 to 3.94 AU (tools/fit_belt_rings.py). One ring "
              f"at their mean semi-major axis ({MB_ONE_AU} AU), or two ({MB_TWO[0][0]} AU with {MB_TWO[0][1]:.1%} of the mass, "
              f"{MB_TWO[1][0]} AU with the rest) that keep <a>, <a^2> (what Jupiter and Saturn feel past the monopole) and "
              "<a^-3> (the tide Mars feels). Jupiter "
              f"{fmt(mx['+earth']['Jupiter'])} -> {fmt(mx['+mb1']['Jupiter'])} (one) -> {fmt(mx['+mb']['Jupiter'])} km (two), "
              f"Saturn {fmt(mx['+earth']['Saturn'])} -> {fmt(mx['+mb']['Saturn'])}; Mars {fmt(mx['+earth']['Mars'])} -> "
              f"{fmt(mx['+mb']['Mars'])}: a smooth belt can't give Mars its passes near single asteroids. Before the rings, "
              "the missing asteroids (acting as extra mass inside Saturn's orbit) and the Kuiper ring (pulling outward) had "
              "partly cancelled at Saturn; with the Kuiper ring alone Saturn looked worse. The analytic rings are rigid and ride "
              "on the Sun; as 36 orbiting points each (144 change nothing, nor does centring them on the Sun) they "
              f"respond to Jupiter's pull and pull back: Jupiter {fmt(mx['+mb-pts']['Jupiter'])} km, the rest within a few "
              "tenths of a km. DE440's asteroids respond too; the size of that response depends on the belt's real "
              "eccentricities and inclinations, which a cold ring doesn't have.",
              f"- Kuiper belt: DE440 adds 30 individual KBOs ({DE440_KBO_SUM * KM3S2:,.0f} km^3/s^2) and a ring of 36 equal point "
              f"masses at 44 AU in the ecliptic ({ring_gm * KM3S2:,.0f} km^3/s^2, estimated in the fit): together "
              f"{(ring_gm + DE440_KBO_SUM) * KM3S2 / GM['Pluto']:.0f} times the Pluto system's GM. As 36 orbiting points at an arbitrary "
              f"phase or as one analytic ring about the Sun the pull is the same (Pluto {fmt(mx['+sun-j2']['Pluto'])} vs "
              f"{fmt(mx['+kb-ring']['Pluto'])} km; turning the points by half their spacing moves Pluto 0.2 km), so the adopted "
              f"model uses the analytic ring ({res['+sun-j2']['ms'] / 1000:.0f} -> {res['+kb-ring']['ms'] / 1000:.0f} s). The 30 "
              "KBOs (JPL IOM 392R-21-005, Table 1: Eris, Haumea, Makemake, Gonggong, 2002 TC302, Quaoar, Sedna and 23 smaller), "
              "tracked from their Horizons states, take Uranus "
              f"{fmt(mx['+kb-ring']['Uranus'])} -> {fmt(mx['+kbo']['Uranus'])} km, Neptune {fmt(mx['+kb-ring']['Neptune'])} -> "
              f"{fmt(mx['+kbo']['Neptune'])}, Pluto {fmt(mx['+kb-ring']['Pluto'])} -> {fmt(mx['+kbo']['Pluto'])}, Saturn "
              f"{fmt(mx['+kb-ring']['Saturn'])} -> {fmt(mx['+kbo']['Saturn'])}: before, these three were off their paths by "
              "5-14 km (a shape error). Lumping their mass into the ring instead makes it worse (last column but one): most "
              "of it is far from the ring (Eris ~97 AU).",
              f"- Earth's shape: J2 (DE440 {EARTH_J[0]:.6e}, R {EARTH_RE_KM} km) about the mean pole of J2000 takes the Moon "
              f"{fmt(mx['+ast+ring']['Moon'])} -> {fmt(mx['+earth-j2']['Moon'])} km and Earth {fmt(mx['+ast+ring']['Earth'])} -> "
              f"{fmt(mx['+earth-j2']['Earth'])} km (the Earth-Moon pair now moves as DE441's does); J3-J5 then give the Moon "
              f"{fmt(mx['+earth']['Moon'])} km. The GMs match the DE440 header (GMB, EMRAT) to 1e-8 km^3/s^2, so the rest is "
              "physics, split up in docs/fit-reports/nbody-moon.md.",
              f"- The Moon, by term (each column adds one): EIH {fmt(mx['+mb']['Moon'])} -> {fmt(mx['+eih']['Moon'])} km (the "
              "Earth-Moon pair's 1PN terms in the Sun's field: the pull between them is effectively ~5e-8 stronger, a mean-motion "
              f"drift); the Moon's figure -> {fmt(mx['+moon-fig']['Moon'])} (its J2M and C22M pull on Earth, ~1e-8); Earth's tides -> "
              f"{fmt(mx['+tides']['Moon'])} (the secular deceleration, -25.8\"/cy^2). Earth's precessing pole and the Moon's degree-3 "
              "field change it by a few tenths of a km (not adopted; the record).",
              f"- The Sun's J2 (DE440 {SUN_J2:.4e}, R {SUN_R_KM:,.0f} km, IAU pole): Mercury {fmt(mx['+tides']['Mercury'])} -> "
              f"{fmt(mx['+sun-j2']['Mercury'])} km, Earth {fmt(mx['+tides']['Earth'])} -> {fmt(mx['+sun-j2']['Earth'])}. With the "
              f"Sun's 1PN term alone Mercury was {fmt(mx['+mb']['Mercury'])} km: the missing J2 and the missing EIH terms had "
              "partly cancelled.",
              "- Still missing: the Sun's Lense-Thirring term, the other planets' shapes, the Moon's degree 3+ field, librations "
              "as integrated (here an IAU rotation model) and tides, Earth's pole precession and nutation.", ""]
    os.makedirs(os.path.dirname(a.md), exist_ok=True)
    with open(a.md, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
