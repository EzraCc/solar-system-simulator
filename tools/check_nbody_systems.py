#!/usr/bin/env python3
"""Planet-moon systems in the n-body core, term by term, against JPL Horizons.

The question (docs/NOW.md, 2026-12-16): engine 0.12.0 gave the Earth-Moon
system the host's zonal harmonics, the moon's figure, tides and EIH. Do the
other systems need the same? For each system the terms are first ADDED
ALONE to a base model and judged by what they change (option minus base)
and by the error left against Horizons, split along the moon's path
(timing), radially and out of its plane, against the moon's bound
(max(1e-5 of its distance from the planet's centre, 10 km), as the moon
fixes). "In bound" is how long from the start before the bound is broken.

Truth: the Horizons states of each drawn moon about its planet's centre
that tools/fit_moon_fixes.py already fetched (sources/horizons/, no new
queries: this tool refuses to go online), plus one state at the epoch for
each undrawn moon tracked as a body (--fetch-epoch, 2026-12-17). Compared 1972-2041 (UTC with
leap seconds, so TDB is exact); start 2000-01-01 00:00 UTC.

Constants: each satellite ephemeris' own (NAIF .cmt headers in
sources/naif/: JUP365, SAT441, URA184, NEP098, PLU060, MAR099): moon and
planet GMs, the planet's zonal harmonics J2..Jn and radius, its pole
(RA, Dec, rates, nutation series), the moons' J2/C22, the planet's k2.
The Sun and the other planets: DE440 (system barycentres, Horizons
states at the epoch, as tools/check_nbody_horizons.py).

Models (RKF 7(8), tol 1e-13):
  base      planet + drawn moons as point masses (the planet's own GM
            from the header; the undrawn moons left out: folding their GM
            into the planet put Charon 52 km off in a year, since Nix and
            Hydra orbit outside it; Saturn's ring masses added to it),
            the planet's J2 about its J2000 pole,
            the Sun and the other planets, Newtonian.
  +Jn       the planet's J2..Jn (all the ephemeris has), J2000 pole.
  +pole     J2 about the moving pole (precession, nutation series; engine
            zonal with a rotation).
  +figures  the moons' J2/C22 (where the ephemeris has them), long axis
            locked on the planet (engine figure, rotation {locked}).
  +tides    the planet's k2 tides raised by the moons, no delay (engine `tides`).
  +eih      every body's 1PN terms (engine relativity 'eih').
  -planets  base without the other planets (Sun only).
  +small    the undrawn moons: EXTRA as bodies (one Horizons state each at
            the epoch, fetched with --fetch-epoch), FOLD's GM in the planet.
  +rings    Saturn's rings as annuli (engine `rings`), SAT441's ring GMs.
  +field    the planet's tesseral harmonics (m >= 1) turning with it (Mars,
            MAR099 header to degree 6; engine figure terms).
  +lags     the planet's tides with each moon's time lag (header {id}LAG,
            seconds; Mignard's constant time lag, engine tides {k2, lag}).
  all       base + every term above.
Every term is an engine option (engine 0.15.0); "reach" 0.05 AU keeps the
moving pole, figures and field off the Sun and planets, where they are nil.
Not modelled (the ephemerides have them): the moons' librations, Phobos's
libration, Mars's seasonal J2.

    tools/.venv/bin/python tools/check_nbody_systems.py [--systems Jupiter,Saturn] [--md PATH] [--years 2]
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_nbody_horizons as C  # noqa: E402
import fit_horizons_path as FH  # noqa: E402
from check_planets_horizons import hz_vectors, run_engine_js, AU_KM, rtn  # noqa: E402
from fit_moon_fixes import step_for, SPAN, PAD_DAYS  # noqa: E402
from horizons_fit import tdb_minus_utc_s  # noqa: E402
from source_store import SOURCES  # noqa: E402

NAIF = os.path.join(SOURCES, "naif")
KM3S2 = C.KM3S2          # km^3/s^2 per AU^3/d^2
EPOCH = dt.datetime(2000, 1, 1)                 # UTC
CMP = (dt.datetime(1972, 1, 1), dt.datetime(2041, 1, 1))
REL = 1e-5
FLOOR_KM = 10.0   # bound = max(REL * r, FLOOR_KM), as the drawn moons' fixes (fit_moon_fixes --floor-km; user 2026-12-13)
TOL = [1e-13]


_URLOPEN = urllib.request.urlopen
ONLINE = [False]   # --fetch-epoch only: the undrawn moons' epoch states (user OK, 2026-12-17)


def _offline(*a, **k):
    if ONLINE[0]:
        return _URLOPEN(*a, **k)
    raise RuntimeError("check_nbody_systems: Horizons data not in sources/horizons (run with --fetch-epoch for the "
                       "undrawn moons' epoch states; nothing else is fetched)")


FH.urllib.request.urlopen = _offline
urllib.request.urlopen = _offline

# system: ephemeris header, Sol barycentre id, planet id, digit of the J keys, drawn moons (name, id, period d)
SYSTEMS = {
    "Mars": {"cmt": "mar099", "bary": "4", "planet": "499", "p": "4", "moons": [("Phobos", "401", 0.31903307), ("Deimos", "402", 1.26253539)]},
    "Jupiter": {"cmt": "jup365", "bary": "5", "planet": "599", "p": "5",
                "moons": [("Io", "501", 1.76922367), ("Europa", "502", 3.55126861), ("Ganymede", "503", 7.15538466), ("Callisto", "504", 16.69041380)]},
    "Saturn": {"cmt": "sat441", "bary": "6", "planet": "699", "p": "6",
               "moons": [("Enceladus", "602", 1.37031878), ("Tethys", "603", 1.88790254), ("Dione", "604", 2.73722404),
                         ("Rhea", "605", 4.51748491), ("Titan", "606", 15.94645249), ("Iapetus", "608", 79.336264)]},
    "Uranus": {"cmt": "ura184_part-1", "bary": "7", "planet": "799", "p": "7",
               "moons": [("Miranda", "705", 1.41376261), ("Ariel", "701", 2.52066919), ("Umbriel", "702", 4.14456849),
                         ("Titania", "703", 8.70663399), ("Oberon", "704", 13.46357911)]},
    "Neptune": {"cmt": "nep098_part-1", "bary": "8", "planet": "899", "p": "8", "moons": [("Triton", "801", 5.87696122)]},
    "Pluto": {"cmt": "plu060", "bary": "9", "planet": "999", "p": "9", "moons": [("Charon", "901", 6.38722221)]},
}
# Undrawn moons. EXTRA: tracked as bodies from one Horizons state at the epoch (they orbit outside a drawn moon
# or are in resonance with one: Mimas-Tethys, Titan-Hyperion). FOLD: small moons inside every drawn moon's
# orbit, their GM added to the planet's monopole (no states needed).
# Neptune: none. Proteus as a body, or the inner moons' GM in Neptune, each put Triton 50-90 km further off in a
# year (2026-12-17 trial): NEP098's Triton evidently doesn't feel them. Proteus's state is held (808) for later.
EXTRA = {"Saturn": [("Mimas", "601"), ("Hyperion", "607"), ("Phoebe", "609")],
         "Pluto": [("Nix", "902"), ("Hydra", "903"), ("Kerberos", "904"), ("Styx", "905")]}
# Uranus: Puck's GM in Uranus put Umbriel and Titania 2x further off over 1972-2041 (2026-12-17), as Neptune's
# inner moons did for Triton: left out.
FOLD = {"Jupiter": ["Amalthea", "Thebe", "Adrastea", "Metis"]}
# Moon figure reference radii where the header gives none (km): Iess et al. 2014 (Enceladus),
# mean radii otherwise (Thomas 2010 via JPL Sat. Phys. Par.).
FIG_R = {"Enceladus": 254.2, "Dione": 561.4, "Rhea": 764.3, "Titan": 2574.7}
# Saturn's pole as SAT441 has it: Jacobson 2022 (AJ 164:199) eqs. 1-2, the Fourier series fitted to the
# numerically integrated pole (deg; T Julian centuries from J2000). The header carries only the constant and
# linear terms; the S01 (Titan, ~690 yr) term alone moves the pole ~12" at J2000. Terms: (RA amp, Dec amp,
# phase, rate deg/cy); RA uses sin, Dec cos.
SATURN_POLE = {"poltim": 2451545.0, "ra0": 40.594872, "de0": 83.534351, "dra": -0.0554684758, "dde": -0.0063345961,
               "terms": [{"ra": 0.031424, "de": 0.003627, "faze": 335.808773, "freq": 51.9103094},     # S01
                         {"ra": 0.0, "de": -0.000019, "faze": 348.007386, "freq": 94.9443923},        # S02
                         {"ra": 0.000371, "de": 0.000042, "faze": 9.358404, "freq": 1004.8552318},    # S03
                         {"ra": 0.000093, "de": 0.0, "faze": 129.758867, "freq": 1222.9801079},       # S04
                         {"ra": 0.0, "de": -0.000009, "faze": 219.758867, "freq": 1222.9801079},      # S05
                         {"ra": 0.000508, "de": -0.000057, "faze": 159.835383, "freq": 2445.2110530},  # S06
                         {"ra": 0.0, "de": 0.000005, "faze": 249.835383, "freq": 2445.2110530},       # S07
                         {"ra": 0.000064, "de": -0.000007, "faze": 117.222690, "freq": 3667.7456916},  # S08
                         {"ra": -0.000257, "de": -0.000029, "faze": 280.168047, "freq": 7226.4296474}, # S09
                         {"ra": -0.000018, "de": 0.0, "faze": 7.050371, "freq": 36506.7196194}]}      # S10
# Figures the SAT441 header lacks: Jacobson 2022 Table 7 (C20, C22 x 1e-6; reference radii km). Mimas and
# Tethys from uniform density and shape models; Iapetus from IAU radii (C22 = 0).
EXTRA_FIGS = {"Saturn": [("Mimas", 207.8, 35511e-6, 8385e-6), ("Tethys", 538.4, 8724e-6, 3062e-6),
                         ("Iapetus", 745.7, 17600e-6, 0.0)]}
SAT_NUM = {"Saturn": {"2": "Enceladus", "4": "Dione", "5": "Rhea", "6": "Titan"},
           "Jupiter": {"1": "Io", "2": "Europa", "3": "Ganymede", "4": "Callisto"}}


def parse_cmt(name):
    """The first 'Satellite Ephemeris File Summary' block: {gm: {name: km3/s2}, system, k: {KEY: value}}."""
    text = open(os.path.join(NAIF, name + ".cmt")).read()
    blk = text.split("Satellite Ephemeris File Summary")[1]
    gm, system = {}, None
    body = blk.split("Bodies on the File:")[1].split("Additional Constants on the File:")[0]
    for line in body.splitlines()[2:]:
        p = line.split()
        if len(p) >= 2 and p[0] == "System":
            system = float(p[1])
        elif len(p) >= 6:
            gm[p[0]] = float(p[2])
    consts = blk.split("Additional Constants on the File:")[1].split("Planet gravitational")[0]
    k = {a: float(b.replace("D", "E")) for a, b in re.findall(r"(\S+)\s+(-?\d\.\d+E[+-]\d+)", consts)}
    return {"gm": gm, "system": system, "k": k}


def system_model(name):
    S = SYSTEMS[name]
    h = parse_cmt(S["cmt"])
    k, p = h["k"], S["p"]
    J = []
    for n in range(2, 11):
        J.append(k.get(f"J{p}{n:02d}", 0.0))
    while J and J[-1] == 0.0:
        J.pop()
    terms = []
    for i in range(1, 10):
        if f"RA_AMPL{i}" in k:
            terms.append({"ra": k[f"RA_AMPL{i}"], "de": k[f"DE_AMPL{i}"], "faze": k[f"RA_FAZE{i}"], "freq": k[f"RA_FREQ{i}"]})
    pole = {"poltim": k["POLTIM"], "ra0": k[f"ZACPL{p}"], "de0": k[f"ZDEPL{p}"], "dra": k.get(f"DACPL{p}", 0.0),
            "dde": k.get(f"DDEPL{p}", 0.0), "terms": terms}
    figs = []
    for num, moon in SAT_NUM.get(name, {}).items():
        if f"S{num}J2" in k:
            figs.append({"moon": moon, "R": k.get(f"S{num}RADEQ", FIG_R.get(moon)), "J2": k[f"S{num}J2"], "C22": k[f"S{num}C22"]})
    if name == "Saturn":
        pole = SATURN_POLE
    # tesseral field (m >= 1), MAR099 header keys C4nnmm / S4nnmm (Konopliv et al. 2011), turning with the planet
    tess = [[n, m, k.get(f"C{p}0{n}{m:02d}", 0.0), k.get(f"S{p}0{n}{m:02d}", 0.0)]
            for n in range(2, 11) for m in range(1, n + 1) if f"C{p}0{n}{m:02d}" in k or f"S{p}0{n}{m:02d}" in k]
    rot = {"ra0": k[f"ZACPL{p}"], "de0": k[f"ZDEPL{p}"], "dra": k.get(f"DACPL{p}", 0.0), "dde": k.get(f"DDEPL{p}", 0.0),
           "W0": k.get(f"WPL{p}", 0.0), "Wd": k.get(f"WDP{p}", 0.0)}
    for moon, R_, J2_, C22_ in EXTRA_FIGS.get(name, []):
        figs.append({"moon": moon, "R": R_, "J2": J2_, "C22": C22_})
    if name == "Mars":
        for moon, hid in (("Phobos", "401"), ("Deimos", "402")):
            figs.append({"moon": moon, "R": k[f"{hid}RAD"], "J2": k[f"{hid}J02"], "C22": k[f"{hid}C02_02"]})
    drawn = [m for m, _, _ in S["moons"]]
    planet_name = name
    moon_gm = {m: h["gm"].get(m, 0.0) for m in drawn}
    # Saturn's ring masses (RINGM*, km^3/s^2): in the system GM, not Saturn's. SAT441 models them as gravitating
    # annuli (Krogh et al. 1982; Jacobson 2022 sec. 2, Table 2: C ring 74,500-92,000 km, B 92,000-117,500,
    # A 122,357-136,780; the Cassini Division's 0.0021 isn't in the header). Here: each annulus as 6 uniform
    # circular rings at equal-area radii (engine `rings`), in Saturn's equator.
    RING_SPAN = {"RINGM1": (74500, 92000), "RINGM2": (92000, 117500), "RINGM4": (122357, 136780)}
    ring_list = []
    for key, (r1, r2) in RING_SPAN.items():
        if key in k:
            for i in range(6):
                f0 = (i + 0.5) / 6
                ring_list.append((math.sqrt(r1 * r1 + f0 * (r2 * r2 - r1 * r1)), k[key] / 6))
    rings = sum(g for _, g in ring_list)
    return {"R": k["RADIUS"], "J": J, "pole": pole, "figs": figs, "k2": k.get(f"{p}00K2"), "spin": k.get(f"WDP{p}"),
            "rel": k.get("RELSCL", 0.0), "tess": tess, "rot": rot, "moon_gm": moon_gm, "planet_gm": h["gm"][planet_name], "rings_gm": rings, "rings": ring_list,
            "lags": {m: k[f"{hid}LAG"] / 86400 for m, hid, _ in S["moons"] if k.get(f"{hid}LAG")},
            "planet_gm_file": h["gm"][planet_name], "system_gm": h["system"],
            "undrawn": {n: g for n, g in h["gm"].items() if n not in drawn and n != planet_name and g > 0}}


def iau_rotation(P):
    """The pole series (T centuries from POLTIM) as an engine IAU rotation (T from J2000, periodic terms per day)."""
    Tp = (P["poltim"] - 2451545.0) / 36525
    return {"ra": [P["ra0"] - P["dra"] * Tp, P["dra"]], "dec": [P["de0"] - P["dde"] * Tp, P["dde"]],
            "E": [[q["faze"] - q["freq"] * Tp, q["freq"] / 36525] for q in P["terms"]],
            "raSin": [q["ra"] for q in P["terms"]], "decCos": [q["de"] for q in P["terms"]]}


def pole_vec(P):
    """The pole at POLTIM without the nutation series (the J2000 mean pole), ecliptic J2000."""
    ra, de = math.radians(P["ra0"]), math.radians(P["de0"])
    q = [math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)]
    return [sum(C.ICRF_TO_ECL[r][j] * q[j] for j in range(3)) for r in range(3)]


def jd_utc_to_dt(jd):
    return dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - 2451545.0)


def tdbu(d):
    return tdb_minus_utc_s(d.replace(tzinfo=dt.timezone.utc))


def tdb_days(d):
    """Days since EPOCH on the TDB clock (EPOCH itself is UTC)."""
    e = (d - EPOCH).total_seconds() + tdbu(d) - tdbu(EPOCH)
    return e / 86400


def epoch_state(hid, cid):
    """One Horizons state (AU, AU/d) about the planet's centre at EPOCH (UT), ecliptic J2000; cached in sources/horizons/."""
    rows = hz_vectors(hid, cid, "1 d", start=EPOCH, stop=EPOCH + dt.timedelta(days=1))
    assert abs(rows[0][0] - 2451544.5) < 1e-9, rows[0][0]
    return np.array(rows[0][1]), np.array(rows[0][2])


def moon_truth(hid, cid, period):
    """Horizons rows (jd_ut, pos AU, vel AU/d) about the planet's centre, 1972-2041, exactly as fit_moon_fixes fetched them."""
    step = step_for(period)
    rows = []
    for dec in range(1970, 2040, 10):
        lo_d = max(SPAN[0], dt.datetime(dec, 1, 1))
        hi_d = min(SPAN[1], dt.datetime(dec + 10, 1, 1))
        rows += hz_vectors(hid, cid, step, start=lo_d - dt.timedelta(days=PAD_DAYS), stop=hi_d + dt.timedelta(days=PAD_DAYS),
                           chunk_years=1 if step.endswith(" m") else 20)
    out = {}
    for r in rows:
        d = jd_utc_to_dt(r[0])
        if CMP[0] <= d <= CMP[1]:
            out[round(r[0], 6)] = r
    return [out[k] for k in sorted(out)]


JS = """async ({ ts, runs, planet, moons }) => {
  const N = await import('/engine/nbody.js');
  const out = {};
  for (const run of runs) {
    const sys0 = N.makeSystem({ star: run.bodies[0], bodies: run.bodies.slice(1), epoch: 0, frame: 'barycentric' });
    const opts = run.opts;
    const res = {};
    for (const n of moons) res[n] = new Array(ts.length);
    const i0 = ts.findIndex((t) => t >= 0);
    const t0 = performance.now();
    for (const [from, to, dir] of [[i0, ts.length, 1], [i0 - 1, -1, -1]]) {
      let s = sys0;
      for (let i = from; i !== to; i += dir) {
        s = N.integrate(s, ts[i], opts);
        const pc = N.bodyState(s, planet).pos;
        for (const n of moons) { const q = N.bodyState(s, n).pos; res[n][i] = [q[0] - pc[0], q[1] - pc[1], q[2] - pc[2]]; }
      }
    }
    out[run.id] = { pos: res, ms: performance.now() - t0 };
  }
  return out;
}"""


def check_system(name, years=None):
    S = SYSTEMS[name]
    M = system_model(name)
    au = AU_KM
    # truth
    truth = {}
    for moon, hid, per in S["moons"]:
        truth[moon] = moon_truth(hid, S["planet"], per)
    # common sample times: the slowest moon's grid thinned to ~1/8 of the fastest period
    fastest = min(per for _, _, per in S["moons"])
    ref = truth[S["moons"][0][0]]
    jd_all = np.array([r[0] for r in ref])
    step = max(1, int(round(fastest / 8 / np.median(np.diff(jd_all)))))
    ie = int(np.argmin(np.abs(jd_all - 2451544.5)))
    keep_jd = set(round(j, 6) for j in jd_all[ie % step::step])
    if years:
        lo, hi = 2451544.5 - 365.25 * years, 2451544.5 + 365.25 * years
        keep_jd = {j for j in keep_jd if lo <= j <= hi}
    tr = {m: [r for r in truth[m] if round(r[0], 6) in keep_jd] for m in truth}
    jds = sorted(keep_jd & set.intersection(*[set(round(r[0], 6) for r in tr[m]) for m in tr]))
    tr = {m: [r for r in tr[m] if round(r[0], 6) in set(jds)] for m in tr}
    ts = [tdb_days(jd_utc_to_dt(j)) for j in jds]
    k0 = int(np.argmin(np.abs(np.array(jds) - 2451544.5)))
    assert abs(jds[k0] - 2451544.5) < 1e-6, "no truth row at the epoch"
    # Sol states at 2000-01-01 00:00 TDB, moved to the epoch (00:00 UTC = 00:01:04.184 TDB)
    shift = tdbu(EPOCH) / 86400
    sol = {}
    for n, hid in C.HZ.items():
        if n in ("Earth", "Moon"):
            continue
        rows, _ = C.hz_states(hid)
        jd = np.array([r[0] for r in rows])
        kk = int(np.argmin(np.abs(jd - C.EPOCH_JD)))
        assert abs(jd[kk] - C.EPOCH_JD) < 1e-6
        p, v = np.array(rows[kk][1]), np.array(rows[kk][2])
        sol[n] = (p + v * shift, v)
    emb, _ = C.hz_states("3")
    jd = np.array([r[0] for r in emb]); kk = int(np.argmin(np.abs(jd - C.EPOCH_JD)))
    sol["EMB"] = (np.array(emb[kk][1]) + np.array(emb[kk][2]) * shift, np.array(emb[kk][2]))
    bary_name = {"4": "Mars", "5": "Jupiter", "6": "Saturn", "7": "Uranus", "8": "Neptune", "9": "Pluto"}[S["bary"]]
    bp, bv = sol.pop(bary_name)
    # the planet's centre and moons, barycentric
    rel_p = {m: np.array(tr[m][k0][1]) for m in tr}
    rel_v = {m: np.array(tr[m][k0][2]) for m in tr}
    mu = {m: M["moon_gm"][m] / M["system_gm"] for m in tr}
    cp = bp - sum(mu[m] * rel_p[m] for m in tr)
    cv = bv - sum(mu[m] * rel_v[m] for m in tr)
    gm_sol = {n: g / KM3S2 for n, g in C.GM.items()}
    gm_sol["EMB"] = (C.GM["Earth"] + C.GM["Moon"]) / KM3S2

    fold_gm = sum(M["undrawn"].get(n, 0.0) for n in FOLD.get(name, []))
    extra = {n: epoch_state(hid, S["planet"]) for n, hid in EXTRA.get(name, [])}

    jd0 = 2451544.5 + tdbu(EPOCH) / 86400
    ECL = C.ICRF_TO_ECL
    REACH = 0.05   # AU: the planet's and moons' shapes act within the system only
    fig_of = {f["moon"]: f for f in M["figs"] if f["R"]}

    def bodies(planets=True, zonal_J=None, tides=False, small=False, rings=False, moving=False, figs=False, field=False, lags=False):
        out = [{"name": "Sun", "gm": gm_sol["Sun"], "pos": list(sol["Sun"][0]), "vel": list(sol["Sun"][1])}]
        if planets:
            for n, (p, v) in sol.items():
                if n != "Sun":
                    out.append({"name": n, "gm": gm_sol[n], "pos": list(p), "vel": list(v)})
        pl = {"name": name, "gm": (M["planet_gm"] + (fold_gm if small else 0.0)) / KM3S2, "pos": list(cp), "vel": list(cv)}
        if rings and M["rings"]:
            pl["rings"] = [{"a": a / au, "gm": g / KM3S2, "pole": pole_vec(M["pole"])} for a, g in M["rings"]]
        if zonal_J and moving:
            pl["zonal"] = {"R": M["R"] / au, "J": zonal_J, "rotation": iau_rotation(M["pole"]), "frame": ECL, "jd0": jd0, "reach": REACH}
        elif zonal_J:
            pl["zonal"] = {"R": M["R"] / au, "J": zonal_J, "pole": pole_vec(M["pole"])}
        if field and M["tess"]:
            r = M["rot"]
            pl["figure"] = {"R": M["R"] / au, "terms": M["tess"], "frame": ECL, "jd0": jd0, "reach": REACH,
                            "rotation": {"ra": [r["ra0"], r["dra"]], "dec": [r["de0"], r["dde"]], "W": [r["W0"], r["Wd"]]}}
        if tides and M["k2"]:
            pl["tides"] = {"R": M["R"] / au, "k2": M["k2"], "spin": math.radians(M["spin"]), "pole": pole_vec(M["pole"]), "on": list(tr),
                           "lag": {m: v for m, v in M["lags"].items() if m in tr} if lags else 0}
        out.append(pl)
        moons = [(m, M["moon_gm"][m], cp + rel_p[m], cv + rel_v[m]) for m in tr]
        if small:
            moons += [(n, M["undrawn"][n], cp + p, cv + v) for n, (p, v) in extra.items()]
        for m, g, p, v in moons:
            b = {"name": m, "gm": g / KM3S2, "pos": list(p), "vel": list(v)}
            if figs and m in fig_of:
                f_ = fig_of[m]
                b["figure"] = {"R": f_["R"] / au, "J2": f_["J2"], "C22": f_["C22"], "rotation": {"locked": name}, "reach": REACH}
            out.append(b)
        return out

    has_figs = any(m in fig_of for m in tr)
    base_opts = {"method": "rkf78", "tol": TOL[0]}
    eih = {**base_opts, "relativity": "eih", "eihMinGM": 0}
    # 'all' has relativity where the ephemeris does: RELSCL in the header, or (SAT441) Jacobson 2022 sec. 2,
    # "a post-Newtonian ... correction (Moyer 1968) including the Lense-Thirring effect". PLU060: none stated,
    # and Charon fits better without (2026-12-17 trial).
    full_opts = eih if (M["rel"] or name == "Saturn") else base_opts
    J2 = M["J"][:1]
    runs = [
        {"id": "base", "bodies": bodies(zonal_J=J2), "opts": base_opts},
        {"id": "+Jn", "bodies": bodies(zonal_J=M["J"]), "opts": base_opts},
        {"id": "+pole", "bodies": bodies(zonal_J=J2, moving=True), "opts": base_opts},
        {"id": "+figures", "bodies": bodies(zonal_J=J2, figs=True), "opts": base_opts},
        {"id": "+tides", "bodies": bodies(zonal_J=J2, tides=True), "opts": base_opts},
        {"id": "+eih", "bodies": bodies(zonal_J=J2), "opts": eih},
        {"id": "-planets", "bodies": bodies(planets=False, zonal_J=J2), "opts": base_opts},
        {"id": "+small", "bodies": bodies(zonal_J=J2, small=True), "opts": base_opts},
        {"id": "+field", "bodies": bodies(zonal_J=J2, field=True), "opts": base_opts},
        {"id": "+rings", "bodies": bodies(zonal_J=J2, rings=True), "opts": base_opts},
        {"id": "+lags", "bodies": bodies(zonal_J=J2, tides=True, lags=True), "opts": base_opts},
        {"id": "all", "bodies": bodies(zonal_J=M["J"], moving=True, figs=True, tides=True, lags=True, small=True, rings=True, field=True),
         "opts": full_opts},
    ]
    drop = {"+figures": not has_figs, "+tides": not M["k2"], "+field": not M["tess"], "+rings": not M["rings"],
            "+lags": not (M["lags"] and M["k2"]), "+small": not extra and not fold_gm, "+Jn": len(M["J"]) < 2}
    runs = [r for r in runs if not drop.get(r["id"])]
    t0 = time.time()
    res = run_engine_js(JS, {"ts": ts, "runs": runs, "planet": name, "moons": list(tr)})
    wall = time.time() - t0
    out = {"name": name, "model": M, "runs": [r["id"] for r in runs], "ms": {r: res[r]["ms"] for r in res}, "wall": wall,
           "span": (jd_utc_to_dt(jds[0]).date(), jd_utc_to_dt(jds[-1]).date()), "n": len(jds), "moons": {}}
    for m in tr:
        tp = np.array([r[1] for r in tr[m]]); tv = np.array([r[2] for r in tr[m]])
        r_km = np.linalg.norm(tp, axis=1) * au
        bound = np.maximum(REL * r_km, FLOOR_KM)
        row = {"bound": (bound.min(), bound.max())}
        base = np.array(res["base"]["pos"][m])
        for rid in res:
            mp = np.array(res[rid]["pos"][m])
            tot, rad, along, cross, timing = rtn(tp, tv, mp)
            dlt = np.linalg.norm(mp - base, axis=1) * au
            ts_arr = np.array(ts)
            over = np.abs(ts_arr)[tot > bound]
            row[rid] = {"max": tot.max(), "ofBound": (tot / bound).max(),
                        "inBoundDays": float(over.min()) if len(over) else float(np.abs(ts_arr).max()), "along": np.abs(along).max(),
                        "radial": np.abs(rad).max(), "normal": np.abs(cross).max(), "timing": np.abs(timing).max(),
                        "vsBase": dlt.max()}
        out["moons"][m] = row
    return out


def f(v):
    return f"{v:,.3g}" if v < 10 else f"{v:,.0f}"


SUMMARY_MARK = "<!-- summary: written by hand, kept on regeneration -->"


def report(results, md):
    L = ["# Planet-moon systems: which terms the n-body core needs", "",
         f"Generated by `tools/check_nbody_systems.py` on {dt.date.today()}. Truth: the Horizons moon states already held "
         "(sources/horizons/, fetched by tools/fit_moon_fixes.py), about each planet's centre, compared over the span "
         "each system's section gives (start 2000-01-01 00:00 UTC); constants from each satellite ephemeris' NAIF header (sources/naif/). "
         "Bound: max(1e-5 of the moon's distance from the planet's centre, 10 km), as the drawn moons' fixes. Each term is added alone to the base model; "
         "'vs base' is how far it moves the moon.", ""]
    for R in results:
        M = R["model"]
        L += [f"## {R['name']}", "",
              f"{R['n']} samples, {R['span'][0]} to {R['span'][1]}; run {R['wall']:.0f} s "
              f"({', '.join(f'{k} {v / 1000:.0f} s' for k, v in R['ms'].items())}). "
              f"J2..J{len(M['J']) + 1} = {', '.join(f'{j:.4g}' for j in M['J'])}; R {M['R']:,.0f} km; k2 {M['k2']}; "
              f"figures: {', '.join(x['moon'] for x in M['figs']) or 'none'}; undrawn moons (left out): "
              f"{', '.join(f'{n} {g:.3g}' for n, g in M['undrawn'].items()) or 'none'} km^3/s^2.", ""]
        L += ["| Moon | bound km | " + " | ".join(R["runs"]) + " |", "|---|---|" + "---|" * len(R["runs"])]
        for m, row in R["moons"].items():
            cells = []
            for rid in R["runs"]:
                c = row[rid]
                s = f"{f(c['max'])} ({c['ofBound']:.2g}x; in bound {c['inBoundDays'] / 365.25:.2g} yr)"
                if rid != "base":
                    s += f"<br>vs base {f(c['vsBase'])}"
                cells.append(s)
            L.append(f"| {m} | {row['bound'][0]:.2g}-{row['bound'][1]:.2g} | " + " | ".join(cells) + " |")
        L += ["", "Error split for 'base' and 'all' (km max; timing s):", "",
              "| Moon | run | along | radial | normal | timing s |", "|---|---|---|---|---|---|"]
        for m, row in R["moons"].items():
            for rid in ("base", "all"):
                c = row[rid]
                L.append(f"| {m} | {rid} | {f(c['along'])} | {f(c['radial'])} | {f(c['normal'])} | {c['timing']:.3g} |")
        L.append("")
    text = "\n".join(L) + "\n"
    keep = SUMMARY_MARK
    if md and os.path.exists(md) and keep in open(md).read():
        old = open(md).read()
        a = old.index(keep)
        b = old.index(keep, a + 1) + len(keep)
        head, rest = text.split("\n\n## ", 1)
        text = head + "\n\n" + old[a:b] + "\n\n## " + rest
    if md:
        os.makedirs(os.path.dirname(md), exist_ok=True)
        open(md, "w").write(text)
    print(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="Pluto,Neptune,Uranus,Jupiter,Saturn,Mars")
    ap.add_argument("--md", default=os.path.join(ROOT, "docs", "fit-reports", "nbody-systems.md"))
    ap.add_argument("--years", type=float, default=None, help="only +-N years about 2000 (quick trial)")
    ap.add_argument("--tol", type=float, default=1e-13)
    ap.add_argument("--save", default=None, help="folder: save each system's result as it finishes; reuse saved ones")
    ap.add_argument("--fetch-epoch", action="store_true", help="fetch the EXTRA moons' epoch states, then exit")
    a = ap.parse_args()
    TOL[0] = a.tol
    if a.fetch_epoch:
        ONLINE[0] = True
        for sysname, lst in {**EXTRA, "Neptune": [("Proteus", "808")]}.items():
            for n, hid in lst:
                p, v = epoch_state(hid, SYSTEMS[sysname]["planet"])
                print(f"{sysname} {n} ({hid}): |r| {np.linalg.norm(p) * AU_KM:,.0f} km")
        return
    results = []
    for name in [x.strip() for x in a.systems.split(",")]:
        path = os.path.join(a.save, name + ".json") if a.save else None
        if path and os.path.exists(path):
            results.append(json.load(open(path)))
            print(f"{name}: loaded {path}", flush=True)
            continue
        R = check_system(name, a.years)
        if path:
            os.makedirs(a.save, exist_ok=True)
            json.dump(R, open(path, "w"), default=lambda o: o.item() if hasattr(o, "item") else str(o))
            print(f"{name}: saved {path}", flush=True)
        results.append(R)
    report(results, a.md if not a.years else None)


if __name__ == "__main__":
    main()

