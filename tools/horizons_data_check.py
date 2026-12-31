#!/usr/bin/env python3
"""Check a craft's Horizons record before anything is fitted to it.

Reads the public trajectory files Horizons merges (tools/fetch_trajectory_files.py),
flies every raw row to the next one, and flags each step the flight between
them doesn't explain. Raw rows are never changed or smoothed: the output is
flags plus the continuous stretches between them, each traceable to a file
and row number.

    tools/.venv/bin/python tools/horizons_data_check.py stereo_a            # check, print a summary
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a --write    # also write data/horizons-check/<craft>/flags.json
    tools/.venv/bin/python tools/horizons_data_check.py stereo_a --horizons # also compare with the held Horizons responses

The step test. From row i the state is flown to row i+1 under the gravity of
the Sun, planets and Moon (each craft's own JPL planet file, or each file's own where the manifest names one,
"planets"), the manifest's asteroids ("smallBodies"), the flattening of those, Earth, Mars and
Mercury and the Sun's relativity; near Jupiter, Saturn, Uranus and Neptune their flattening too (J2, J4, J6), and their moons
where the manifest takes the system apart ("systems"), else an allowance for them; the slow remainder (sunlight
pressure, ion thrust) is a running median scaled by distance from the Sun
squared, and may change level where an engine starts or stops. This is a
test of the record only: it has nothing to do with engine/. What is left over is a
position miss dp and a velocity miss dv. A velocity change at any moment
inside a step of length h gives dp = s dv with 0 <= s <= h. So the part of
dp that no such s explains (the gap) can't be a burn: two different orbit
solutions meet there.

Not tested: close to an asteroid (about 800 km from the centre of Vesta or Ceres) the uneven gravity that J2 leaves
out is too strong, so the step test isn't run there (listed as notTested, with the days it covers). File joins, two records of a file that disagree at one moment (marked untested)
and the row faults are still found. Near a planet our model is rough too: an event whose own flagged steps hold far
less than one flight across it is cut to those steps.

Flags
  file-join        the record passes from one file to the next here
  solution-jump    the position jumps in a way no burn can do
  listed-burn      a published burn or unload falls here. With solution-jump: the burn may be real, but the step
                   also holds the change of orbit solution, so neither can be read off it alone
  misplaced-row    one or more rows out of place, then right again (gapKm: how far; secondsLate: the time error
                   that would explain it, 1.000 at two leap seconds)
                   A miss equal to the craft's motion in a whole number of seconds is marked wholeSeconds: a leap second
                   applied where there was none, or the reverse
  rough-rows       many rows in a row with noise on them, back and forth (gapKm, dvMs: the worst single step)
  before-launch    rows from before liftoff (files.json: "liftoff"): the orbit run backwards, not the craft's motion
  possible-burn    a velocity step without a position jump, and nothing published
                   writtenAtOnceS: the file gives a short burn as one instant and moves the craft by the step times this
                   many seconds, half the burn's length. gapKm is that move; it is the burn's, not a jump. Only looked for where
                   files.json says "burnsWrittenAtOnce"
  arc-join         the same, at the regular interval at which the file was put together from separate orbit solutions
                   that meet in position only (files.json: "arcJoins"): a break in the path, not a burn
  horizonsPlanetJumps  jumps only Horizons' serving has, where a file passes from one centre to another and Horizons'
                   planet positions aren't the file's
  overlap between files, gravity pass, continuous thrust, prediction, and
  missing, frozen or zero rows are listed in their own sections.
Some files hold an integrator's own records (type 1): there a jump shows
directly, as two records giving two positions for one moment.
Where no public file exists, the held Horizons rows are checked by themselves
(horizonsOnly). With no public file behind any of it, "cleaned" also holds its gravity passes, the
gaps between the reconstructions ("gaps") and how far Horizons' path is from them ("served"). plannedButServed: a stretch the record calls tracked that is
the plan made before it was flown, compared with the mission's reconstructions or the files the manifest names
("against"). cleaned: the mission's own reconstructions
that we use from there on, checked the same way.
A planet's system can be taken apart (files.json "systems"): the planet and its moons each pull from their own place.
A file may carry its own planets, older than the craft's: "planets" can name the file itself,
or a list where it carries only some of them (a later one counts first). "horizonsPlanets" names the
planets Horizons itself uses for a file, where held rows show they aren't its usual ones (Voyager 2's design file).
"madeWith" records the planet table each file was made with, and what was done about it (tools/planet_tables.py). Where that is
"converted", onDE440 lists the changes of centre, the small speed steps the conversion leaves there, and the file joins as they are
on DE440. The step test itself always reads a file on its own planets.
pathOn "horizons" in files.json: tools/clean_record.py hangs a file's planet-centred parts on Horizons' planet positions,
where the navigation team solved for the planet itself (Pluto, 200 to 330 km from Horizons' own): distances to the planet
stay the file's own, and the path breaks where the file changes centre (horizonsPlanetJumps).
Every solution jump and burn also spoils the interpolation around it (the
files use a 6-row window), so each carries the time window in which
Horizons' own values shouldn't be used, and the largest velocity error there.
"""
import argparse
import concurrent.futures
import datetime as dt
import glob
import json
import math
import multiprocessing
import os
import re
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")      # the work is already split over processes
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fetch_trajectory_files import CHECKS, local_path, manifest_path  # noqa: E402
from spk_arrays import Planets, RawTrack, hermite  # noqa: E402
from spk_type13 import OBLIQUITY_J2000_DEG  # noqa: E402
import horizons_fit as hf  # noqa: E402
import planet_tables  # noqa: E402
import source_store  # noqa: E402

VERSION = 6
AU_KM = 149597870.7
# GM km^3/s^2, DE440 (Park et al. 2021, Table 2); Mars to Neptune with their moons
GM = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592, "Earth": 398600.435507,
      "Moon": 4902.800118, "Mars": 42828.375816, "Jupiter": 126712764.1, "Saturn": 37940584.8418,
      "Uranus": 5794556.4, "Neptune": 6836527.10058}
# Flattening: J2, radius km, pole (equatorial J2000). Mercury: Mazarico et al. 2014 (HgM005) and IAU 2015 pole.
# Mars: JPL's MAR099 header (J402, radius, pole at J2000: ZACPL4 317.6808573, ZDEPL4 52.8864445)
FLAT = {"Mars": (1.956608633534895e-3, 3396.0, (0.4461552, -0.4062426, 0.7974412)),
        "Earth": (1.0826253e-3, 6378.1366, (0., 0., 1.)), "Mercury": (5.03216e-5, 2439.4, (0.0914791, -0.4644894, 0.8808353))}
# Jupiter to Neptune: J2, radius, pole at J2000 (ZACPL, ZDEPL), then J4 and J6, from JPL's satellite files (sources/naif/):
# JUP365, SAT337, URA182, NEP097. Neptune's pole swings half a degree with Triton: as it was in 1989, at its only flyby.
FLAT.update({b: (j2, radius, (math.cos(math.radians(dec)) * math.cos(math.radians(ra)), math.cos(math.radians(dec)) * math.sin(math.radians(ra)),
                              math.sin(math.radians(dec))), {4: j4, 6: j6})
             for b, j2, radius, ra, dec, j4, j6 in (
    ("Jupiter", 1.46965063e-2, 71492.0, 268.0566975, 64.4953388, -5.866085e-4, 3.42007e-5),
    ("Saturn", 1.629077510e-2, 60330.0, 40.5824155, 83.5376055, -9.346909067e-4, 8.990999e-5),
    ("Uranus", 3.508966977e-3, 25559.0, 77.3118637, 15.1714016, -3.579347e-5, 5.75e-7),
    ("Neptune", 3.536297303e-3, 24764.0, 299.3409, 42.9708, -3.595236e-5, 5.461e-7))})
GIANTS = ("Jupiter", "Saturn", "Uranus", "Neptune")
FLAT_LEAST_KMS2 = 1e-13                  # a giant's flattening counts out to where it pulls less than this (engine/coastlegs.js, CLOSE_ACC)
C_KMS = 299792.458
# Gravity left out near a body, as a share of its pull at the surface distance (falls with the square of distance):
# Earth's field past J2, the Moon's lumps. A miss below this is our model's, not the record's.
LUMPS = {"Earth": (3e-5, 6378.1366), "Moon": (3e-4, 1737.4), "Venus": (3e-5, 6051.8), "Mercury": (5e-5, 2439.4),
         "Mars": (1e-3, 3396.0),       # its higher harmonics (MAR099: C22, J3 and on, a few 1e-5 each, times their degree)
         "Jupiter": (3e-5, 71492.0), "Saturn": (1.5e-4, 60330.0),      # J8 and on (JUP365 -2.4e-6, SAT441 -1.4e-5, times 9)
         "Uranus": (3e-5, 25559.0), "Neptune": (3e-5, 24764.0)}        # the pole to a few hundredths of a degree
# The same with the system not taken apart (files.json "systems"): its moons are left out, 3 x the sum of GM x orbit radius squared,
# over the planet's GM x radius squared
MOONS_LEFT_OUT = {"Jupiter": 0.19, "Saturn": 0.33, "Uranus": 0.1, "Neptune": 0.13}
CENTRES = {10: "Sun", 399: "Earth"}
PLANET_NAMES = {"Mercury", "Venus", "Earth", "Moon", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"}
SYSTEMS = []        # bodies of the planet systems taken apart for the craft being checked (files.json "systems")
SMALL = []          # asteroids of the craft being checked (files.json "smallBodies"): mass and J2, or mass alone
AT_ONCE = []        # not empty: the craft being checked has burns written as one instant (files.json "burnsWrittenAtOnce")
UNTESTED_KMS2 = 1e-7     # no step test where J2 leaves out more of an asteroid's pull than this (0.1 mm/s each second)
J2000 = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)
MIN_GAP_KM, MIN_DV_MS = 0.010, 0.001     # smallest jump and velocity step reported
NOISE = 12                               # and at least this many times the file's own scatter
MERGE_S = 3600                           # flagged steps closer than this are one event
THRUST_MS2 = 2e-6                        # steady push, scaled to 1 AU, above any sunlight pressure
THRUST_LEAST_MS2 = 1e-8                  # and above this as it is: far out, a nuclear source's own heat (1e-9) passes the line above
STEADY_MS2 = 1e-3                        # a push above this is a burn, below it can be ion thrust
SAME_S = 0.01                            # rows closer than this are one moment (tools/clean_record.py, own_row, takes them so too)
SEAM_KM = 0.001                          # two integrator records that differ by more than this at one moment: a jump
SERVED_FLOOR = 0.5, 0.01                 # km, m/s: smallest step reported where only Horizons' rows, hours apart, exist
CHUNK = 60000                            # rows per job in files longer than BIG
BIG = 150000


def utc(et):
    return hf.utc_of_tdb_jd(et / 86400 + 2451545.0)


def iso(et):
    return (utc(et) + dt.timedelta(milliseconds=500)).strftime("%Y-%m-%dT%H:%M:%SZ")


def et_of(d):
    return (d - J2000).total_seconds() + hf.tdb_minus_utc_s(d)


# ------------------------------------------------------------ flying the rows
def body_table(planets, centre, et):
    """{body: positions from the centre} and the centre's own acceleration from the others."""
    c = planets.from_sun(centre, et)
    pos = {b: planets.from_sun(b, et) - c for b in GM}
    own = sum(GM[b] * q / np.linalg.norm(q, axis=1)[:, None] ** 3 for b, q in pos.items() if b != centre)
    return pos, own


def accel(x, table, v=None):
    pos, own = table
    a = -own
    for b, q in pos.items():
        d = q - x
        a = a + GM[b] * d / np.linalg.norm(d, axis=1)[:, None] ** 3
    for b, (j2, radius, pole, *more) in FLAT.items():
        r = x - pos[b]
        rr = np.linalg.norm(r, axis=1)
        near = rr < ((1.5 * j2 * GM[b] * radius ** 2 / FLAT_LEAST_KMS2) ** 0.25 if b in GIANTS else 1e6)
        if near.any():
            e, rn = r[near], rr[near][:, None]
            z = (e @ np.array(pole))[:, None]
            k = -1.5 * j2 * GM[b] * radius ** 2 / rn ** 5
            a[near] += k * (e * (1 - 5 * (z / rn) ** 2) + 2 * z * np.array(pole))
            for n, jn in more[0].items() if more else ():
                P = np.polynomial.legendre.Legendre.basis(n)
                p, dp = P(z / rn), P.deriv()(z / rn)
                a[near] += GM[b] * jn * radius ** n / rn ** (n + 2) * (((n + 1) * p + z / rn * dp) * e / rn - dp * np.array(pole))
    if v is not None:           # the Sun's relativity (one body, isotropic coordinates, as in JPL's planet files)
        r = x - pos["Sun"]
        rn = np.linalg.norm(r, axis=1)[:, None]
        mu = GM["Sun"]
        a = a + mu / (C_KMS ** 2 * rn ** 3) * ((4 * mu / rn - np.sum(v * v, axis=1)[:, None]) * r
                                              + 4 * np.sum(r * v, axis=1)[:, None] * v)
    return a


def fly(planets, centre, t0, state, t1, sub=1):
    """States at t1 of rows flown from t0 (fourth-order Runge-Kutta, all rows at once)."""
    x, v = state[:, :3], state[:, 3:]
    h = (t1 - t0) / sub
    H = h[:, None]
    tab = body_table(planets, centre, t0)
    rel = centre == "Sun"
    for k in range(sub):
        t = t0 + k * h
        mid, end = body_table(planets, centre, t + h / 2), body_table(planets, centre, t + h)
        a1 = accel(x, tab, v if rel else None)
        a2 = accel(x + H / 2 * v, mid, v + H / 2 * a1 if rel else None)
        a3 = accel(x + H / 2 * v + H * H / 4 * a1, mid, v + H / 2 * a2 if rel else None)
        a4 = accel(x + H * v + H * H / 2 * a2, end, v + H * a3 if rel else None)
        x, v = x + H * v + H * H / 6 * (a1 + a2 + a3), v + H / 6 * (a1 + 2 * a2 + 2 * a3 + a4)
        tab = end
    return np.hstack([x, v])


def giant_rate(planets, centre, t, x, h):
    """How fast a step can turn about Jupiter to Neptune or a body of a system taken apart, 1/s: at the nearest point of its
    straight line, since a step of hours may start far away and still pass close."""
    rate = np.zeros(len(t))
    for b in (*GIANTS, *(q for q in SYSTEMS if q not in GIANTS)):
        q, on = (planets.from_sun(b, z) - planets.from_sun(centre, z) for z in (t, t + 0.5))
        r, u = x[:, :3] - q, x[:, 3:] - (on - q) / 0.5
        s = np.clip(-np.sum(r * u, axis=1) / np.maximum(np.sum(u * u, axis=1), 1e-30), 0, h)
        rate = np.maximum(rate, np.sqrt(GM[b] / np.linalg.norm(r + s[:, None] * u, axis=1) ** 3))
    return rate


def substeps(planets, centre, t, x, h):
    """1 far from everything; more where the craft turns fast (near a planet, the Moon or the Sun) or the step is long."""
    rate = np.zeros(len(t))
    for b in ("Sun", "Earth", "Moon", "Venus", "Mercury", "Mars", *SMALL):
        # the nearest the step can come: a long step may start far away and end close
        r = np.linalg.norm(x[:, :3] - (planets.from_sun(b, t) - planets.from_sun(centre, t)), axis=1)
        rate = np.maximum(rate, np.sqrt(GM[b] / r ** 3))
    turn = np.maximum(rate, giant_rate(planets, centre, t, x, h)) * h
    return np.where(turn < 0.002, 1, np.where(turn < 0.05, 8, np.where(turn < 0.4, 16, np.where(turn < 1.6, 64, 1024))))


def misses(planets, centre, t0, x0, t1, x1):
    """Row flown minus row stored, [n,6] (km, km/s): what the flight doesn't explain."""
    out = np.empty((len(t0), 6))
    n = substeps(planets, centre, t0, x0, t1 - t0)
    for k in np.unique(n):
        rows = np.where(n == k)[0]
        for c in range(0, len(rows), 4096):          # small pieces stay in the processor's cache: several times faster
            m = rows[c:c + 4096]
            out[m] = x1[m] - fly(planets, centre, t0[m], x0[m], t1[m], int(k))
    return out


def running_median(a, half=72, stride=12):
    """Median of each column over 2 half + 1 rows, taken every `stride` rows and joined by straight lines."""
    n = len(a)
    if n < 3:
        return np.zeros_like(a)
    at = np.unique(np.append(np.arange(0, n, stride), n - 1))
    med = np.array([np.median(a[max(0, i - half):i + half + 1], axis=0) for i in at])
    return np.stack([np.interp(np.arange(n), at, med[:, c]) for c in range(a.shape[1])], axis=1)


def burn_split(dp, dv, h):
    """(s, gap): the moment before the end that best explains dp as s dv, and the distance left, km."""
    vv = float(dv @ dv)
    s = min(max(float(dp @ dv) / vv, 0.0), h) if vv else 0.0
    return s, float(np.linalg.norm(dp - s * dv))


def near_body(planets, centre, t, x, h):
    """Rows close enough to a planet or the Moon for its uneven gravity to show."""
    rate = np.zeros(len(t))
    for b in ("Earth", "Moon", "Venus", "Mercury", "Mars", *SMALL):
        r = np.linalg.norm(x[:, :3] - (planets.from_sun(b, t) - planets.from_sun(centre, t)), axis=1)
        rate = np.maximum(rate, np.sqrt(GM[b] / r ** 3))
    return np.maximum(rate, giant_rate(planets, centre, t, x, h)) * h >= 0.002


def sphere(planets, body, et):
    """Radius of the body's sphere of influence, km, at each time."""
    parent = planets.from_sun(body, et) - (planets.from_sun("Earth", et) if body == "Moon" else 0)
    return np.linalg.norm(parent, axis=1) * (GM[body] / GM["Earth" if body == "Moon" else "Sun"]) ** 0.4


def too_low(planets, body, t):
    """Distance from an asteroid's centre, km, under which the step test isn't run: where what J2 leaves out passes
    UNTESTED_KMS2, or the whole sphere of influence when only the mass is known."""
    if body not in LUMPS:
        return sphere(planets, body, t)
    share, radius = LUMPS[body]
    return np.full(len(t), (share * GM[body] * radius ** 2 / UNTESTED_KMS2) ** 0.25)


def untested(planets, centre, t, x):
    """Steps with an end so low over an asteroid that our shortfall would show as the record's error."""
    here = x[:, :3] + planets.from_sun(centre, t)
    inside = np.zeros(len(t), bool)
    for b in SMALL:
        inside |= np.linalg.norm(here - planets.from_sun(b, t), axis=1) < too_low(planets, b, t)
    return inside[1:] | inside[:-1]


def background(a, r2, skip=None):
    """Slow push of each step, km/s^2: the running median of what's left, scaled by distance from the Sun squared
    (sunlight pressure follows that law, so it stays level through a perihelion). Burns are kept out of it."""
    calm = np.linalg.norm(a, axis=1) * 1000 < STEADY_MS2
    if skip is not None:
        calm &= ~skip
    k = np.arange(len(a))
    q = a * r2
    if not calm.all() and calm.sum() > 2:
        q = np.stack([np.interp(k, k[calm], q[calm, c]) for c in range(3)], axis=1)
    return running_median(q) / r2


def thrust_edges(d, h, r2, bad, limP, limV):
    """Of the steps `bad`, those a steady push explains when it changes level inside or near the step: the level before
    (median of the 12, or 3, steps before) up to some moment, the level after from then on."""
    a = d[:, 3:] / h[:, None] * r2
    good = np.zeros(len(bad), bool)
    for n, i in enumerate(bad):
        for m in (12, 3):
            if i < 1 or i + 1 >= len(a) or good[n]:
                continue
            L = np.median(a[max(0, i - m):i], axis=0) / r2[i]
            R = np.median(a[i + 1:i + 1 + m], axis=0) / r2[i]
            if max(np.linalg.norm(L), np.linalg.norm(R)) * 1000 > STEADY_MS2:
                continue
            H, D = h[i], L - R
            s = min(max(float((d[i, 3:] - R * H) @ D) / max(float(D @ D), 1e-40), 0.0), H)
            dv = d[i, 3:] - L * s - R * (H - s)
            dp = d[i, :3] - L * (s * H - s * s / 2) - R * (H - s) ** 2 / 2
            good[n] = np.linalg.norm(dv) <= limV[i] and np.linalg.norm(dp) <= limP[i]
    return good


def step_flags(planets, centre, t, x, seam=None, floor=(MIN_GAP_KM, MIN_DV_MS)):
    """Flagged steps of one run of rows: ([(first row, last row)], background acceleration km/s^2, noise, limits)."""
    h = np.diff(t)
    d = misses(planets, centre, t[:-1], x[:-1], t[1:], x[1:])
    r2 = (np.linalg.norm(x[:-1, :3] + planets.from_sun(centre, t[:-1]), axis=1)[:, None] / AU_KM) ** 2
    blind = untested(planets, centre, t, x)
    acc = background(d[:, 3:] / h[:, None], r2, blind)
    acc[blind] = 0
    dp, dv = d[:, :3] - acc * h[:, None] ** 2 / 2, d[:, 3:] - acc * h[:, None]
    P, V = np.linalg.norm(dp, axis=1), np.linalg.norm(dv, axis=1)
    near = near_body(planets, centre, t[:-1], x[:-1], h)
    far = ~near & ~blind
    far = far if far.sum() > 100 else ~blind
    noise = (float(np.median(P[far])), float(np.median(V[far]))) if far.any() else (0.0, 0.0)
    limP = np.full(len(P), max(floor[0], NOISE * noise[0]))
    limV = np.full(len(P), max(floor[1] / 1000, NOISE * noise[1]))
    long = h > 2 * np.median(h)         # a longer step gathers more of a slow push we don't model
    if long.any() and far.any():
        drift = NOISE * np.median((V / h)[far])
        limP[long] = np.maximum(limP, drift * h ** 2 / 2)[long]
        limV[long] = np.maximum(limV, drift * h)[long]
    # we know that push to a few percent; over a step of a day or more (planned paths) not even that well
    push = np.linalg.norm(acc, axis=1)
    slow = np.clip(h / 86400, 0.05, 1) * np.maximum(push, np.median(push * r2[:, 0]) / r2[:, 0])
    limP, limV = limP + slow * h ** 2 / 2, limV + slow * h
    if near.any():      # close to a planet or the Moon the files' own force model differs from ours: use the local scatter
        k = np.arange(len(h))
        calm = (V / h * 1000 < STEADY_MS2) & ~blind  # a long burn mustn't raise the scatter that hides it
        lp, lv = (running_median((np.interp(k, k[calm], q[calm]) if 2 < calm.sum() < len(k) else q)[:, None], 18, 3)[:, 0]
                  for q in (P, V))
        limP[near] = np.maximum(limP, NOISE * lp)[near]
        limV[near] = np.maximum(limV, NOISE * lv)[near]
        for b, (share, radius) in LUMPS.items():
            if b in GIANTS and b not in SYSTEMS:
                share = MOONS_LEFT_OUT[b]
            r = np.linalg.norm(x[:-1, :3] - (planets.from_sun(b, t[:-1]) - planets.from_sun(centre, t[:-1])), axis=1)[near]
            r = np.minimum(r, np.linalg.norm(x[1:, :3] - (planets.from_sun(b, t[1:]) - planets.from_sun(centre, t[1:])), axis=1)[near])
            a = share * GM[b] / r ** 2 * (radius / r) ** 2
            limP[near] += a * h[near] ** 2 / 2
            limV[near] += a * h[near]
    miss = ((P > limP) | (V > limV)) & ~blind      # there only the file's own records can show a jump
    bad = np.where(miss)[0]
    miss[bad[thrust_edges(d, h, r2, bad, limP, limV)]] = False
    if seam is not None:
        miss |= seam[1:] > SEAM_KM
    events = []
    for i in np.where(miss)[0]:
        if events and t[i] - t[events[-1][1]] <= MERGE_S:
            events[-1][1] = i + 1
        else:
            events.append([i, i + 1])
    return events, acc, noise, limP, limV


def flown_apart(planets, centre, t, x, seam, acc, limP, limV, a, b):
    """The event a to b as it stands, or cut to its own flagged steps. Close to a body our model of its gravity is
    rough: each step stays inside its allowance, but the miss adds up over a long event, and one flight across it then
    finds far more than the flagged steps hold. That surplus is ours, not the record's."""
    if b - a < 2 or not near_body(planets, centre, t[a:b], x[a:b], np.diff(t[a:b + 1])).any():
        return [(a, b)]
    m = misses(planets, centre, t[a:b], x[a:b], t[a + 1:b + 1], x[a + 1:b + 1])
    h = np.diff(t[a:b + 1])[:, None]
    dp, dv = m[:, :3] - acc[a:b] * h ** 2 / 2, m[:, 3:] - acc[a:b] * h
    own = (np.linalg.norm(dp, axis=1) > limP[a:b]) | (np.linalg.norm(dv, axis=1) > limV[a:b]) | (seam[a + 1:b + 1] > SEAM_KM)
    whole_dv = measure(planets, centre, t[a], x[a], t[b], x[b], acc[max(0, a - 1)])[1]
    surplus = float(np.linalg.norm(whole_dv - dv[own].sum(axis=0)))
    if not own.any() or surplus <= max(float(np.median(limV[a:b])), float(np.linalg.norm(dv[own].sum(axis=0)))):
        return [(a, b)]
    out = []
    for i in np.where(own)[0] + a:
        if out and out[-1][1] == i:
            out[-1] = (out[-1][0], int(i) + 1)
        else:
            out.append((int(i), int(i) + 1))
    return out


def rtn(state, v):
    r = state[:3] / np.linalg.norm(state[:3])
    n = np.cross(state[:3], state[3:])
    n /= np.linalg.norm(n)
    return [float(v @ r), float(v @ np.cross(n, r)), float(v @ n)]


def measure(planets, centre, t0, x0, t1, x1, acc):
    """Miss over a whole event, from the last good row before it to the first after it."""
    d = misses(planets, centre, np.array([t0]), x0[None], np.array([t1]), x1[None])[0]
    h = t1 - t0
    dp, dv = d[:3] - acc * h * h / 2, d[3:] - acc * h
    s, gap = burn_split(dp, dv, h)
    return dp, dv, s, gap


def whole_seconds(dp, v):
    """n if the miss is the craft's own motion in a whole number of seconds (a leap second wrongly applied), or None."""
    n = float(dp @ v) / float(v @ v)
    k = round(n)
    return k if abs(k) in (1, 2) and abs(n - k) < 0.05 and np.linalg.norm(dp - n * v) < 0.05 * np.linalg.norm(dp) else None


def is_rough(dv):
    """Velocity misses [n,3] of a long run of steps that point back and forth: rows with noise on them. The steps of a
    burn add up instead."""
    return len(dv) >= 12 and np.linalg.norm(dv.sum(axis=0)) < 0.5 * np.linalg.norm(dv, axis=1).sum()


def is_jump(gap, dv, h, lim):
    """A gap over the noise, and over a quarter of the distance the velocity step covers in the step itself
    (a long burn that turns leaves a little)."""
    return gap > max(lim, 0.25 * float(np.linalg.norm(dv)) * h)


def spoiled(track, i0, i1, planets):
    """The interpolation around rows i0 -> i1: (from, to, largest velocity error m/s, of it, at)."""
    table = track.table_at(track.t[i0], track.t[i1])
    if table is None:
        return None                     # the break is at a segment end: the window never crosses it
    ep, st, w, how = table
    a, b = np.searchsorted(ep, track.t[i0]), np.searchsorted(ep, track.t[i1])
    lo, hi = max(0, a - w // 2 + 1), min(len(ep) - 1, b + w // 2 - 1)
    et = np.arange(ep[lo], ep[hi] + 1, max(30.0, (ep[hi] - ep[lo]) / 5000))
    mid = (ep[a] + ep[b]) / 2
    served = how(ep, st, w, et)
    clean = np.full_like(served, np.nan)        # stays so where a side has a single row: nothing to compare with
    m = et <= mid
    if not track.plain:             # rows at uneven spacing don't extrapolate: fly from the last good row on each side
        for k, side in ((a, m), (b, ~m)):
            t0, x0, t1 = np.full(side.sum(), ep[k]), np.repeat(st[k:k + 1], side.sum(), axis=0), et[side]
            n = substeps(planets, "Sun", t0, x0, np.abs(t1 - t0))
            got = np.empty((len(t1), 6))
            for q in np.unique(n):
                j = n == q
                got[j] = fly(planets, "Sun", t0[j], x0[j], t1[j], int(q))
            clean[side] = got
        m = np.zeros(len(et), bool)
        a, b = -1, len(ep)
    if a + 1 >= 2 and m.any():
        clean[m] = how(ep[max(0, a - 5):a + 1], st[max(0, a - 5):a + 1], w, et[m])
    if len(ep) - b >= 2 and (~m).any():
        clean[~m] = how(ep[b:b + 6], st[b:b + 6], w, et[~m])
    e = np.linalg.norm(served[:, 3:] - clean[:, 3:], axis=1) * 1000
    if not track.plain and i1 - i0 > 1:
        e[(et > track.t[i0]) & (et < track.t[i1])] = 0          # a burn with rows of its own: the file follows it
    e[~np.isfinite(e)] = 0
    k = int(np.argmax(e))
    return ep[lo], ep[hi], float(e[k]), et[k]


# ------------------------------------------------------------ one craft
def used_to(entry, key="usedTo"):
    """The moment (ET) a file is used to, where the manifest names one."""
    return (dt.datetime.fromisoformat(entry[key]) - J2000.replace(tzinfo=None)).total_seconds() if entry.get(key) else math.inf


def used_files(man, craft):
    """Files in Horizons' order. Each takes over at its first row, or where the one before ends if it reaches back
    over the header's own start day (the prediction file does)."""
    add_small(craft, man)
    es = [e for e in man["files"] if e.get("url") and e.get("horizonsStart")]
    spans = []
    for e in es:
        tr = track_for(local_path(craft, e), int(man["horizonsId"]), file_planets(craft, man, e))
        day = et_of(dt.datetime.strptime(e["horizonsStart"], "%Y-%b-%d").replace(tzinfo=dt.timezone.utc))
        if e.get("usedFrom"):           # Horizons starts using the file inside it, after a file that isn't public
            start = et_of(hf.utc(e["usedFrom"]))
        else:
            start = tr.t[0] if tr.t[0] >= day - 86400 else spans[-1]["end"]
        if spans and man.get("filesRunToTheirEnd"):     # this record keeps each file to its last row (found by matching served rows)
            start = max(start, spans[-1]["end"])
        spans.append({"name": e["name"], "file": e["file"], "kind": e["kind"], "start": start, "end": tr.t[-1], "track": tr,
                      "headerStart": e["horizonsStart"], "de": file_planets(craft, man, e)})
        if e.get("usedTo"):             # the header gives the hour the next file takes over
            spans[-1]["end"] = min(tr.t[-1], used_to(e))
    for a, b in zip(spans, spans[1:]):
        a["end"] = min(a["end"], b["start"])
    return spans


PLANETS, TRACKS, MOVED = {}, {}, {}
WHOLE = {id(q): dict(q) for q in (GM, FLAT, LUMPS)}     # as they are for every craft, before a manifest adds to them


def de_path(craft, man):
    """The planet file named in the manifest: the one the craft's navigation used, where we know it."""
    return next(local_path(craft, e) for e in man["files"] if e.get("shared"))


def file_planets(craft, man, entry):
    """The planet file one source file was made with: its own where the manifest names one ("planets"), else the craft's.
    Several names (a tuple of files comes back): a later one counts first, for a file that carries only some planets."""
    name = entry.get("planets")
    path = lambda n: local_path(craft, next(e for e in man["files"] if e["name"] == n))
    return tuple(map(path, name)) if isinstance(name, list) else path(name) if name else de_path(craft, man)


def ephemerides(b):
    """The files of one of the manifest's asteroids; "ephemeris" names one, or several of which a later one counts first."""
    return b["ephemeris"] if isinstance(b["ephemeris"], list) else [b["ephemeris"]]


def with_small(craft, man, path):
    """A planet file with the manifest's asteroids added."""
    pl = planets_for(path)
    pl.small = {}
    for b in man.get("smallBodies", []):
        pl.add_small(b["name"], b["naifId"], *(local_path(craft, next(e for e in man["files"] if e["name"] == n)) for n in ephemerides(b)))
    pl.apart = {}
    for q in man.get("systems", []):
        e = next(e for e in man["files"] if e["name"] == q["ephemeris"])
        pl.add_system(q["centre"], {b["name"]: b["naifId"] for b in q["bodies"]}, local_path(craft, e))
    return pl


def add_small(craft, man):
    """The manifest's asteroids, put where the planet positions are kept and into the pull on the craft. Likewise the
    planet systems it takes apart: planet and moons, each with its own mass, instead of one point."""
    for b in SMALL + SYSTEMS:
        for table in (GM, FLAT, LUMPS):
            if b in WHOLE.get(id(table), {}):
                table[b] = WHOLE[id(table)][b]
            else:
                table.pop(b, None)
    SMALL.clear()
    AT_ONCE[:] = [craft] if man.get("burnsWrittenAtOnce") else []
    SYSTEMS.clear()
    for q in man.get("systems", []):
        for b in q["bodies"]:
            GM[b["name"]] = b["gmKm3s2"]
            SYSTEMS.append(b["name"])
    for b in man.get("smallBodies", []):
        GM[b["name"]] = b["gmKm3s2"]
        SMALL.append(b["name"])
        if "j2" in b:
            ra, dec = np.radians(b["poleRaDecDeg"])
            FLAT[b["name"]] = (b["j2"], b["radiusKm"], (np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)))
            LUMPS[b["name"]] = (b["leftOutShare"], b["radiusKm"])
    for path in {file_planets(craft, man, e) for e in man["files"]}:
        with_small(craft, man, path)


def track_for(path, target, de):
    """Read once; the worker processes inherit it."""
    if path not in TRACKS:
        TRACKS[path] = RawTrack(path, target, planets_for(de))
    return TRACKS[path]


def planets_for(path):
    if path not in PLANETS:
        PLANETS[path] = Planets(*path) if isinstance(path, tuple) else Planets(path)
    return PLANETS[path]


def rows_check(tr, i0, i1):
    """Missing, repeated or empty rows between i0 and i1."""
    t, x = tr.t[i0:i1 + 1], tr.x[i0:i1 + 1]
    h = np.diff(t)
    step = float(np.median(h))
    out = []
    even = float(np.mean(np.abs(h - step) < 0.01 * step)) > 0.9       # integrator records come at any spacing
    for i in np.where(h > 1.5 * step)[0] if even else []:
        out.append({"flag": "missing-rows", "from": iso(t[i]), "to": iso(t[i + 1]), "row": int(i + i0)})
    for i in np.where(np.all(np.diff(x[:, :3], axis=0) == 0, axis=1))[0]:
        out.append({"flag": "frozen-row", "from": iso(t[i]), "to": iso(t[i + 1]), "row": int(i + i0)})
    for i in np.where(~np.any(x, axis=1))[0]:
        out.append({"flag": "empty-row", "from": iso(t[i]), "to": iso(t[i]), "row": int(i + i0)})
    return step, out


def check_file(job):
    """Rows i0 to i1 of one file: events, background push, noise and row faults. A long file comes in several jobs, each
    read with some rows to spare on both sides."""
    path, target, i0, i1, de = job
    tr, pl = track_for(path, target, de), planets_for(de)
    centre = CENTRES[tr.centre]
    first, final = job_ends(tr, job)
    lo, hi = max(first, i0 - 400), min(final, i1 + 400)
    t, x, seam = tr.t[lo:hi + 1], tr.x[lo:hi + 1], tr.seam[lo:hi + 1]
    events, acc, noise, limP, limV = step_flags(pl, centre, t, x, seam)
    out = []
    for a, b in (q for e in events for q in flown_apart(pl, centre, t, x, seam, acc, limP, limV, *e)):
        if not (i0 <= a + lo < i1 or (a + lo == i1 == final)):
            continue
        at_once = tr.atOnce[a + lo + 1:b + lo + 1] if AT_ONCE else np.zeros(b - a)
        # a move that belongs to a burn written as one instant is no jump
        step = float(np.where(at_once > 0, 0.0, seam[a + 1:b + 1]).max())
        if untested(pl, centre, t[a:b + 1], x[a:b + 1]).any():       # no flight: two records of the file at one moment
            out.append({"t0": t[a], "t1": t[b], "rows": [int(a + lo), int(b + lo)], "jump": True, "gapKm": step, "dvMs": None,
                        "spoiled": None, "back": None, "rough": None, "seconds": None, "atSeam": True})
            continue
        dp, dv, s, gap = measure(pl, centre, t[a], x[a], t[b], x[b], acc[max(0, a - 1)])
        once = None
        big = is_jump(gap, dv, t[b] - t[a], limP[a:b].max())
        if tr.exact[a + lo:b + lo + 1].all():       # an integrator's path only jumps between two records, and there we see it
            big, gap = step > SEAM_KM, step if step > SEAM_KM else gap
            if not big and seam[a + 1:b + 1].max() > SEAM_KM:
                k = int(np.argmax(seam[a + 1:b + 1]))
                once, gap, s = float(at_once[k]), float(seam[a + 1 + k]), t[b] - t[a + 1 + k] + float(at_once[k])
        elif step > max(MIN_GAP_KM, 2 * SEAM_KM):   # two pieces of the file disagree at their shared moment
            big, gap = True, max(step, gap) if big else step
        back, rough = None, None
        if not big and b - a >= 12:
            k = np.arange(a, b)
            m = misses(pl, centre, t[k], x[k], t[k + 1], x[k + 1])
            h = (t[k + 1] - t[k])[:, None]
            e = m[:, 3:] - acc[k] * h
            if is_rough(e):                 # flown across, such noise grows and says nothing: give the worst single step
                q = int(np.argmax(np.linalg.norm(m[:, :3] - acc[k] * h ** 2 / 2, axis=1)))
                dp, dv = m[q, :3] - acc[k[q]] * h[q] ** 2 / 2, e[q]
                gap, rough = float(np.linalg.norm(dp)), True
        if not big and not rough and np.linalg.norm(dv) < limV[a:b].max():     # rows out of place, then right again
            if b - a < 2:
                continue
            m = misses(pl, centre, np.full(b - a - 1, t[a]), np.repeat(x[a:a + 1], b - a - 1, axis=0), t[a + 1:b], x[a + 1:b])
            k = int(np.argmax(np.linalg.norm(m[:, :3], axis=1)))
            v = x[a + 1 + k, 3:]
            gap = float(np.linalg.norm(m[k, :3]))
            back = {"rowTime": t[a + 1 + k], "secondsLate": -float(m[k, :3] @ v) / float(v @ v)}
        whole_s = whole_seconds(dp, x[a, 3:]) if big else None
        sp = spoiled(tr, a + lo, b + lo, pl)
        out.append({"t0": t[a], "t1": t[b], "rows": [int(a + lo), int(b + lo)], "jump": bool(big), "gapKm": gap,
                    "missKm": float(np.linalg.norm(dp)), "dvMs": float(np.linalg.norm(dv)) * 1000,
                    "rtnMs": [q * 1000 for q in rtn(x[a], dv)], "burnAt": t[b] - s, "spoiled": sp, "back": back, "rough": rough,
                    "seconds": whole_s, "once": once})
    step, faults = rows_check(tr, i0, i1)
    own = slice(i0 - lo, i1 - lo + 1)
    t, x, acc = t[own], x[own], acc[i0 - lo:i1 - lo]
    r_au = np.linalg.norm(x[:-1, :3] + pl.from_sun(centre, t[:-1]), axis=1) / AU_KM
    push = np.linalg.norm(acc, axis=1) * 1000
    push = np.where(push > THRUST_LEAST_MS2, push * r_au ** 2, 0.0)
    push[near_body(pl, centre, t[:-1], x[:-1], np.diff(t)) | untested(pl, centre, t, x)] = 0   # there it is our model's miss
    return {"rows": [i0, i1], "stepS": step, "centre": centre, "events": out, "faults": faults,
            "noise": [noise[0] * 1000, noise[1] * 1e6], "smallest": [float(np.median(limP)), float(np.median(limV)) * 1000],
            "thrust": runs(t, push > THRUST_MS2), "passes": passes(pl, centre, t, x)}


ENDS = {}


def job_ends(tr, job):
    """First and last row used of the whole file this job is part of. A file can be used in two parts, with another in between."""
    return next(((a, b) for a, b in ENDS.get(job[0], []) if a <= job[2] and job[3] <= b), (job[2], job[3]))


def whole(parts):
    """The jobs of one file put together again."""
    g = dict(parts[0])
    g["rows"] = [parts[0]["rows"][0], parts[-1]["rows"][1]]
    for k in ("events", "faults", "passes"):
        g[k] = [q for p in parts for q in p[k]]
    for k in ("noise", "smallest"):
        g[k] = [float(np.median([p[k][i] for p in parts])) for i in (0, 1)]
    g["stepS"] = float(np.median([p["stepS"] for p in parts]))
    th = []
    for a, b in (q for p in parts for q in p["thrust"]):
        if th and a - th[-1][1] < 1:
            th[-1][1] = b
        else:
            th.append([a, b])
    g["thrust"] = [q for q in th if q[1] - q[0] >= 86400]
    return g


def runs(t, mask, shortest=0):
    k = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    n = len(t) - 1
    return [[t[a], t[min(b, n)]] for a, b in zip(k[::2], k[1::2]) if t[min(b, n)] - t[a] >= shortest]


def passes(pl, centre, t, x):
    """Time inside a planet's or the Moon's sphere of influence, with the closest row."""
    out = []
    here = x[:, :3] + pl.from_sun(centre, t)
    for b in GM:
        if b == "Sun" or b in SYSTEMS and b not in PLANET_NAMES:       # a moon's own sphere isn't a pass
            continue
        q = pl.from_sun(b, t)
        r = np.linalg.norm(here - q, axis=1)
        for a, z in runs(t, r < sphere(pl, b, t)):
            m = (t >= a) & (t <= z)
            k = np.where(m)[0][np.argmin(r[m])]
            out.append({"body": b, "from": a, "to": z, "closest": t[k], "km": float(r[k])})
            if b in SMALL:
                low = runs(t, m & (r < too_low(pl, b, t)))
                out[-1]["low"] = [low[0][0], low[-1][1], sum(q - p for p, q in low)] if low else None
    return out


def join(pl, a, b):
    """Where the record passes from file a to file b: both evaluated at b's first moment."""
    t = b["start"]
    if t - a["track"].t[-1] > 86400:
        return None                     # nothing in between: see horizonsOnly
    sa = a["track"].states([t])[0]
    if np.isnan(sa[0]):                # no overlap: fly a's last row forward
        ta = a["track"].t[-1]
        sa = fly(pl, CENTRES[a["track"].centre], np.array([ta]), a["track"].x[-1:], np.array([t]), 8)[0]
    sb = b["track"].states([t])[0]
    if a["track"].centre != b["track"].centre:       # Earth-centred to Sun-centred: Earth's state from the planet file
        for s, tr in ((sa, a["track"]), (sb, b["track"])):
            if tr.centre != 10:
                e = pl.from_sun("Earth", np.array([t - 30.0, t, t + 30.0]))
                s[:3] += e[1]
                s[3:] += (e[2] - e[0]) / 60
    d = sb - sa
    return float(np.linalg.norm(d[:3])), float(np.linalg.norm(d[3:])) * 1000


def overlap(a, b):
    """Both files at their shared rows: how far apart two solutions for the same days are."""
    ta, tb = a["track"], b["track"]
    if ta.centre != tb.centre:
        return None
    _, i, k = np.intersect1d(np.round(ta.t, 1), np.round(tb.t, 1), return_indices=True)
    if len(i) < 2:
        return None
    d = np.linalg.norm(ta.x[i, :3] - tb.x[k, :3], axis=1)
    m = int(np.argmax(d))
    return {"files": [a["name"], b["name"]], "from": iso(ta.t[i[0]]), "to": iso(ta.t[i[-1]]), "rows": len(i),
            "withinMetre": round(float((d < 1e-3).mean()), 3), "medianKm": sig(np.median(d)), "maxKm": sig(d[m]), "maxAt": iso(ta.t[i[m]])}


def sig(v, n=4):
    return float(f"{float(v):.{n}g}")


def listed_burns(craft):
    p = os.path.join(CHECKS, craft, "listed.json")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        out = json.load(f)["burns"]
    for b in out:
        s = b["utc"]
        d = dt.datetime.fromisoformat(s.replace("Z", "") + ("" if "T" in s else "T12:00:00")).replace(tzinfo=dt.timezone.utc)
        b["et"], b["halfWidth"] = et_of(d), 86400.0 if "T" in s else 1.5 * 86400
    return out


def match_listed(listed, events):
    """Give each published burn the one step it fits best: near in time and, where a size is published, near in size.
    Sets e["listed"]; returns the burns left without a step."""
    pairs = []
    for i, b in enumerate(listed):
        for k, e in enumerate(events):
            if e["flags"] and e["flags"][0] in ("misplaced-row", "rough-rows", "before-launch"):
                continue
            off = abs(e["et"] - b["et"])
            if off > b["halfWidth"]:
                continue
            size = max(e.get("dvMs", 0), 1e-6)
            if b.get("dvMs") and not 0.02 < size / b["dvMs"] < 50:      # not the same thing at all
                continue
            pairs.append(((abs(math.log(size / b["dvMs"])) if b.get("dvMs") else -math.log(size)) + off / 43200, i, k))
    got = {}
    for _, i, k in sorted(pairs):
        if i not in got and "listed" not in events[k]:
            got[i] = k
            events[k]["listed"] = {q: listed[i][q] for q in ("utc", "name", "dvMs") if listed[i].get(q) is not None}
    return [{q: b[q] for q in ("utc", "name", "dvMs") if b.get(q) is not None} for i, b in enumerate(listed) if i not in got]


JOBS = max(1, min(10, (os.cpu_count() or 2) // 2))


def check_spans(craft, man, spans, jobs, before=None):
    """Every file of a chain checked over the rows it is used for: (files, events, row faults, thrust, gravity passes).
    before: the file the first one takes over from, if any."""
    pl = planets_for(de_path(craft, man))
    todo, owner = [], []
    ENDS.clear()
    for k, s in enumerate(spans):
        p, t = local_path(craft, s), s["track"].t
        i0, i1 = int(np.searchsorted(t, s["start"] - 1)), int(np.searchsorted(t, s["end"] + 1, side="right")) - 1
        ENDS.setdefault(p, []).append((i0, i1))
        cuts = [i0, i1] if i1 - i0 < BIG else [*range(i0, i1 - CHUNK // 2, CHUNK), i1]
        for a, b in zip(cuts, cuts[1:]):
            todo.append((p, int(man["horizonsId"]), a, b, s["de"]))
            owner.append(k)
    with concurrent.futures.ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("fork")) as pool:
        parts = list(pool.map(check_file, todo))
    got = [whole([p for p, o in zip(parts, owner) if o == k]) for k in range(len(spans))]
    events, files, faults, thrust, passed = [], [], [], [], []
    for k, (s, g) in enumerate(zip(spans, got)):
        files.append({"name": s["name"], "file": s["file"], "used": [iso(s["start"]), iso(s["end"])], "rows": g["rows"],
                      "stepS": g["stepS"], "centre": g["centre"], "noiseM": sig(g["noise"][0], 2), "noiseMmS": sig(g["noise"][1], 2),
                      "smallestFlagged": {"km": sig(g["smallest"][0], 2), "ms": sig(g["smallest"][1], 2)}})
        head = dt.datetime.strptime(s["headerStart"], "%Y-%b-%d").date() if s.get("headerStart") else None
        if head and abs((utc(s["start"]).date() - head).days) > 1:
            files[-1]["headerSays"] = head.isoformat()
        last = spans[k - 1] if k else before
        if last and not s.get("afterGap"):
            gap, dv = join(pl, last, s) or (None, None)
            if gap is not None:
                events.append({"flags": ["file-join"], "from": iso(s["start"]), "to": iso(s["start"]), "et": s["start"],
                           "files": [last["name"], s["name"]], "gapKm": sig(gap), "dvMs": sig(dv)})
        for e in g["events"]:
            v = {"flags": [], "from": iso(e["t0"]), "to": iso(e["t1"]), "et": e["t0"], "file": s["name"], "rows": e["rows"],
                 "gapKm": sig(e["gapKm"])}
            if not e.get("atSeam"):
                v.update(dvMs=sig(e["dvMs"]), rtnMs=[sig(q, 3) for q in e["rtnMs"]])
            if e.get("atSeam"):
                v["flags"].append("solution-jump")
                v["untested"] = True
            elif e["back"]:
                v["flags"].append("misplaced-row")
                v["rowAt"], v["secondsLate"] = iso(e["back"]["rowTime"]), sig(e["back"]["secondsLate"])
            elif e["rough"]:
                v["flags"].append("rough-rows")
            elif e["jump"]:
                v["flags"].append("solution-jump")
                if e["seconds"]:
                    v["wholeSeconds"] = e["seconds"]
            else:
                v["burnAt"] = iso(e["burnAt"])
                if e.get("once"):
                    v["writtenAtOnceS"] = sig(e["once"])
            if e["spoiled"]:
                a, z, worst, at = e["spoiled"]
                v["dontInterpolate"] = {"from": iso(a), "to": iso(z), "worstMs": sig(worst), "at": iso(at)}
            events.append(v)
        faults += [{**q, "file": s["name"]} for q in g["faults"]]
        thrust += [{"from": iso(a), "to": iso(b), "file": s["name"]} for a, b in g["thrust"]]
        passed += g["passes"]
    return files, events, faults, thrust, passed


def named(events, listed):
    """Match published burns; what is left without a flag is a possible burn. Returns the burns with no step."""
    events.sort(key=lambda e: e["et"])
    no_step = match_listed(listed, events)
    for e in events:
        if "listed" in e:
            e["flags"].append("listed-burn")
        elif not e["flags"]:
            e["flags"].append("possible-burn")
    return no_step


def cleaned_files(man, craft):
    """The mission's reconstructions that replace the served path from man["cleaned"]["from"] on, in order. Each runs to
    its own end, or to its "partTo", where the next takes over ("partFrom", "partTo": one part of a file, apart from
    "usedFrom" and "usedTo", which say when Horizons uses it); the last to man["cleaned"]["to"] where given (the end of
    its tracking). man["cleaned"]["gaps"] names the stretches none covers; the next file starts at its own first row."""
    out, at = [], et_of(hf.utc(man["cleaned"]["from"]))
    last = et_of(hf.utc(man["cleaned"]["to"])) if man["cleaned"].get("to") else math.inf
    for name in man["cleaned"]["files"]:
        e = next(e for e in man["files"] if e["name"] == name)
        tr = track_for(local_path(craft, e), int(man["horizonsId"]), file_planets(craft, man, e))
        begin = et_of(hf.utc(e["partFrom"])) if e.get("partFrom") else tr.t[0]
        gap = any(abs(et_of(hf.utc(g["from"])) - at) < 2 and abs(et_of(hf.utc(g["to"])) - begin) < 2 for g in man["cleaned"].get("gaps", []))
        if gap:
            at = begin
        if begin > at + 1e-3 or tr.t[-1] <= at:
            raise SystemExit(f"{craft}: {name} doesn't carry on from {iso(at)}")
        out.append({"name": name, "file": e["file"], "kind": e["kind"], "start": at, "end": min(tr.t[-1], last, used_to(e, "partTo")), "track": tr, "afterGap": gap,
                    "de": file_planets(craft, man, e)})
        at = out[-1]["end"]
    return out


def made_with(man, name):
    """The manifest's record of the planet table a file was made with ("madeWith": tools/planet_tables.py)."""
    return next(e for e in man["files"] if e["name"] == name).get("madeWith") or {}


def path_spans(craft, man):
    """The files the path we use is read from, in order: the served ones up to where the reconstructions take over, then
    those. A file made on another planet table carries its move to DE440 ("moved": planet_tables.Moved)."""
    spans = used_files(man, craft)
    if man.get("cleaned"):
        ours = cleaned_files(man, craft)
        spans = [s for s in spans if s["start"] < ours[0]["start"]]
        if spans:
            spans[-1]["end"] = min(spans[-1]["end"], ours[0]["start"])
        spans += ours
    for s in spans:
        if made_with(man, s["name"]).get("onDE440", {}).get("how") == "converted":
            key = (s["file"], s["start"], s["end"])
            if (craft, key) not in MOVED:
                today = local_path(craft, next(e for e in man["files"] if e["name"] == planet_tables.TODAY))
                MOVED[craft, key] = planet_tables.Moved(s["track"], planets_for(s["de"]), planets_for(today), s["start"], s["end"])
            s["moved"] = MOVED[craft, key]
    return spans


def span_states(s, et):
    """The file's own states [n,6] from the Sun, moved to today's planets where it was made on others."""
    x = s["track"].states(et)
    if s["track"].centre != 10:
        x = x + np.hstack(planets_for(s["de"]).state_from_sun(CENTRES[s["track"].centre], et))
    return x + s["moved"].at(et) if s.get("moved") else x


def moved_part(craft, man):
    """For a craft with converted files: what the conversion did, and how far apart the files are where one takes over from
    the next, both on DE440 (the events above have each file on its own planets). {} for any other craft."""
    if not any(made_with(man, e["name"]).get("onDE440", {}).get("how") == "converted" for e in man["files"]):
        return {}
    spans, joins = path_spans(craft, man), []
    for a, b in zip(spans, spans[1:]):
        if b["start"] - a["end"] > 1:
            continue                    # a hole, not a join
        t = np.array([b["start"]])
        d = span_states(b, t)[0] - span_states(a, np.minimum(t, a["end"]))[0]
        joins.append({"at": iso(b["start"]), "files": [a["name"], b["name"]], "gapKm": sig(np.linalg.norm(d[:3])), "dvMs": sig(np.linalg.norm(d[3:]) * 1000)})
    done = [(s, s["moved"]) for s in spans if s.get("moved")]
    return {"onDE440": {"tool": "tools/planet_tables.py", "files": [
        {"file": s["name"], "madeWith": made_with(man, s["name"])["planets"], "from": iso(m.start), "to": iso(m.end),
         "changes": [{"at": iso(q["et"]), "from": q["from"], "to": q["to"], "planetOffKm": sig(q["offKm"]), "leftMs": sig(q["dvMs"], 3)} for q in m.switches],
         **({"extrapolated": [[iso(a), iso(b)] for a, b in m.extrapolated]} if m.extrapolated else {})} for s, m in done], "joins": joins}}


def in_use_at(spans, t):
    """The served file the path comes from just before t, or None. join() leaves it out where its rows end long before."""
    return next((s for s in reversed(spans) if s["start"] < t), None)


def cleaned_part(craft, man, spans, jobs, listed=()):
    """The same check on the files that replace the served path. listed: the published burns not found in the served one."""
    ours = cleaned_files(man, craft)
    files, events, faults, thrust, passed = check_spans(craft, man, ours, jobs, in_use_at(spans, ours[0]["start"]))
    left = named(events, list(listed))
    mark_arc_joins(events, man["cleaned"].get("arcJoins"))
    for n, e in enumerate(events, 1):
        e.pop("et")
        e["id"] = f"c{n:03d}"
    return {"from": iso(ours[0]["start"]), "to": iso(ours[-1]["end"]), "why": man["cleaned"]["why"], "files": files, "events": events,
            "stretches": stretches(ours, files, events), "continuousThrust": thrust, "rowFaults": faults,
            **({"horizonsPlanetJumps": q} if (q := planet_jumps(craft, man, ours)) else {}),
            **({} if spans else {"gaps": man["cleaned"].get("gaps", []), "gravityPasses": pass_list(passed), "served": served_off(man, ours)})}, left


def mark_arc_joins(events, rule):
    """Velocity steps at the regular interval at which a file was put together from separate orbit solutions that meet in
    position only (man["cleaned"]["arcJoins"]): breaks, not burns. Only steps nothing published explains."""
    if not rule:
        return
    at, first = et_of(hf.utc(rule["at"])), et_of(hf.utc(rule["from"]))
    for e in events:
        off = (e["et"] - at + rule["everyDays"] * 43200) % (rule["everyDays"] * 86400) - rule["everyDays"] * 43200
        if e["flags"] == ["possible-burn"] and e["et"] >= first and abs(off) <= rule["withinHours"] * 3600:
            e["flags"] = ["arc-join"]


def on_table(et, every):
    """Rows of the one regular table held of the whole record (`every` seconds, counted from 0h TDB, as a daily table
    starts): rows asked for later, at other times, don't join it."""
    return np.round(et, 1) % every == 0


def served_off(man, ours):
    """How far the path Horizons serves is from the reconstructions, on the Horizons rows we hold: where no file behind the
    record is public, this is all that shows which of the two to use. Yearly, with the largest in each."""
    et, x = held_rows(int(man["horizonsId"]), man["horizonsRevised"])
    every = next((z["rowsEveryS"] for z in man.get("servedOnly", []) if z.get("rowsEveryS")), None)
    if every:
        et, x = et[on_table(et, every)], x[on_table(et, every)]
    d = np.full(len(et), np.nan)
    for s in ours:
        m = (et >= s["start"]) & (et <= s["end"])
        q = s["track"].states(et[m])[:, :3]
        if s["track"].centre != 10:
            q += planets_for(s["de"]).from_sun(CENTRES[s["track"].centre], et[m])
        d[m] = np.linalg.norm(q - x[m, :3], axis=1)
    et, d = et[~np.isnan(d)], d[~np.isnan(d)]
    year = np.array([utc(t).year for t in et])
    out = []
    for y in np.unique(year):
        t, q = et[year == y], d[year == y]
        out.append({"year": int(y), "rows": len(t), "medianKm": sig(np.median(q)), "maxKm": sig(q.max()), "maxAt": iso(t[np.argmax(q)])})
    return out


def merge_passes(passed):
    """The passes of each body, those of neighbouring files put together."""
    merged = []
    for p in sorted(passed, key=lambda p: (p["body"], p["from"])):
        if merged and merged[-1]["body"] == p["body"] and p["from"] - merged[-1]["to"] < 1200:
            m = merged[-1]
            m["to"] = p["to"]
            if p.get("low"):
                m["low"] = [m["low"][0], p["low"][1], m["low"][2] + p["low"][2]] if m.get("low") else p["low"]
            if p["km"] < m["km"]:
                m.update(km=p["km"], closest=p["closest"])
        else:
            merged.append(dict(p))
    merged.sort(key=lambda p: p["from"])
    return merged


def pass_list(passed):
    return [{"body": p["body"], "from": iso(p["from"]), "to": iso(p["to"]), "closestRow": iso(p["closest"]), "fromCentreKm": round(p["km"])}
            for p in merge_passes(passed)]


def run_check(craft, jobs=JOBS):
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    de = de_path(craft, man)
    spans = used_files(man, craft)
    pl = planets_for(de)
    files, events, faults, thrust, passed = check_spans(craft, man, spans, jobs) if spans else ([], [], [], [], [])
    listed = listed_burns(craft)
    tracked = et_of(dt.datetime.fromisoformat(man["trackedThrough"]).replace(tzinfo=dt.timezone.utc)) + 86400
    if man.get("liftoff"):                  # rows from before the craft left the ground
        s, up = spans[0], et_of(hf.utc(man["liftoff"]["utc"]))
        k = int(np.searchsorted(s["track"].t, up))
        if s["track"].t[0] < up:
            events = [e for e in events if e["et"] >= s["track"].t[k - 1]]
            events.append({"flags": ["before-launch"], "from": iso(s["track"].t[0]), "to": iso(s["track"].t[k]), "et": s["track"].t[0],
                           "file": s["name"], "rows": [0, k], "gapKm": 0.0, "dvMs": 0.0, "liftoff": man["liftoff"]["utc"]})
    no_step = named(events, listed)
    planned = {e["name"]: et_of(hf.utc(e["plannedFrom"]["utc"])) for e in man["files"] if e.get("plannedFrom")}
    for n, e in enumerate(events, 1):
        t = e.pop("et")
        if t >= tracked or t >= planned.get(e.get("file"), math.inf):
            e["flags"].append("prediction")
        e["id"] = f"e{n:03d}"
    laps = [q for a, b in zip(spans, spans[1:]) if (q := overlap(a, b))]
    used = {s["name"] for s in spans}
    for e in man["files"]:          # public files Horizons doesn't list, against each listed one they overlap
        if e.get("url") and not e.get("shared") and not e.get("body") and e["name"] not in used:
            x = {"name": e["name"], "track": track_for(local_path(craft, e), int(man["horizonsId"]), file_planets(craft, man, e))}
            laps += [q for s in spans if (q := overlap(s, x))]
    merged = merge_passes(passed)
    only = served_only(craft, man, spans, pl)
    result = {"craft": craft, "horizonsId": man["horizonsId"], "record": man["record"], "horizonsRevised": man["horizonsRevised"],
              "tool": f"tools/horizons_data_check.py v{VERSION}", "timeScale": "UTC", "trackedThrough": man["trackedThrough"],
              "files": files, "events": events, "stretches": stretches(spans, files, events), "listedWithNoStep": no_step, "overlaps": laps,
              "gravityPasses": pass_list(passed),
              "continuousThrust": thrust, "rowFaults": faults}
    if only:
        result["horizonsOnly"] = only
    if jumps := planet_jumps(craft, man, spans):
        result["horizonsPlanetJumps"] = jumps
    blind = [p for p in merged if p.get("low")]
    if blind:           # where only file joins, the file's own records and the row faults are checked
        result["notTested"] = [{"body": p["body"], "from": iso(p["low"][0]), "to": iso(p["low"][1]), "days": round(p["low"][2] / 86400, 1),
                                "underKm": round(float(too_low(pl, p["body"], np.array([p["closest"]]))[0])), "why": "this close to its centre, "
                                "the uneven gravity past J2 is too strong for the step test"} for p in blind]
    plans = [planned_part(craft, man, e, tr, de) for e in man["files"] if e.get("plannedFrom") for tr in [next(s for s in spans if s["name"] == e["name"])]]
    if plans:
        result["plannedButServed"] = plans
    if man.get("cleaned"):
        result["cleaned"], result["listedWithNoStep"] = cleaned_part(
            craft, man, spans, jobs, [b for b in listed if (b.get("utc"), b.get("name")) in {(q.get("utc"), q.get("name")) for q in no_step}])
    result.update(moved_part(craft, man))
    return result, spans


def planned_part(craft, man, entry, span, de):
    """A stretch the header calls tracked that is the plan made before it was flown: how far it is from the mission's own
    later reconstructions, day by day."""
    a, b = et_of(hf.utc(entry["plannedFrom"]["utc"])), span["end"]
    days = np.arange(a, b, 86400.0)
    d, who = np.full(len(days), np.nan), [None] * len(days)
    names = entry["plannedFrom"].get("against")
    for e in man["files"]:
        if e["name"] in names if names else "recon" in e["name"]:
            q = np.linalg.norm(track_for(local_path(craft, e), int(man["horizonsId"]), de).states(days)[:, :3] - span["track"].states(days)[:, :3], axis=1)
            for i in np.where(~np.isnan(q))[0]:
                d[i], who[i] = q[i], e["name"]
    k = int(np.nanargmax(d))
    return {"file": entry["name"], "from": iso(a), "to": iso(b), "why": entry["plannedFrom"]["why"], "days": len(days),
            "daysCompared": int((~np.isnan(d)).sum()), "medianKm": sig(np.nanmedian(d)), "maxKm": sig(d[k]), "maxAt": iso(days[k]), "against": who[k],
            "every10Days": [[iso(days[i])[:10], sig(d[i], 3)] for i in range(0, len(days), 10) if not np.isnan(d[i])]}


def stretches(spans, files, events):
    """The runs of raw rows with nothing flagged inside: the only parts a path may be fitted across."""
    out = []
    for s, f in zip(spans, files):
        at = f["rows"][0]
        for e in [e for e in events if e.get("file") == s["name"]] + [None]:
            last = e["rows"][0] if e else f["rows"][1]
            if last > at:
                out.append({"file": s["name"], "rows": [at, last], "from": iso(s["track"].t[at]), "to": iso(s["track"].t[last])})
            if e:
                at = e["rows"][1]
    return out


# ------------------------------------------------------------ where only Horizons has the path
def served_only(craft, man, spans, pl):
    """The stretches of the record no public file covers, checked on the Horizons rows we hold. Rows are hours apart, so
    a small jump can pass for a burn there: such steps are only 'step', never a burn. None if no rows are held."""
    zones, at = [], None
    for z in man.get("servedOnly", []):
        zones.append((et_of(hf.utc(z["from"] + "Z")), et_of(hf.utc(z["to"] + "Z")), z))
    if not zones:
        return None
    rows = held_rows(int(man["horizonsId"]), man["horizonsRevised"])
    out = []
    for a, b, z in zones:
        m = (rows[0] >= a - 1) & (rows[0] <= b + 1)
        t, x = rows[0][m], rows[1][m]
        if z.get("rowsEveryS"):         # first: a later row within a minute of the table's must not push that one out
            on = on_table(t, z["rowsEveryS"])
            t, x = t[on], x[on]
        keep = np.append(True, np.diff(t) > 60)         # rows asked for twice in different time scales
        t, x = t[keep], x[keep]
        v = {**{k: q for k, q in z.items() if k != "madeWith"}, "rows": len(t)}         # the planet table is the manifest's to say
        out.append(v)
        if len(t) < 20:
            continue
        events, acc, noise, limP, limV = step_flags(pl, "Sun", t, x, floor=SERVED_FLOOR)
        joins = [et_of(hf.utc(q + "Z")) for q in z.get("joins", [])]
        v["medianStepH"] = sig(np.median(np.diff(t)) / 3600, 3)
        v["smallestFlagged"] = {"km": sig(np.median(limP), 2), "ms": sig(np.median(limV) * 1000, 2)}
        v["events"] = []
        for i, k in events:
            dp, dv, s, gap = measure(pl, "Sun", t[i], x[i], t[k], x[k], acc[max(0, i - 1)])
            here = [q for q in joins if t[i] - 60 <= q <= t[k] + 60]
            jump = is_jump(gap, dv, t[k] - t[i], limP[i:k].max())
            v["events"].append({"flags": (["file-join"] if here else []) + (["solution-jump"] if jump else [] if here else ["step"]),
                                "from": iso(t[i]), "to": iso(t[k]), "missKm": sig(np.linalg.norm(dp)), "gapKm": sig(gap),
                                "dvMs": sig(np.linalg.norm(dv) * 1000)})
            if jump and (n := whole_seconds(dp, x[i, 3:])):
                v["events"][-1]["wholeSeconds"] = n
    return out


# ------------------------------------------------------------ against Horizons itself
INDEX = {}


def held_index(paths):
    """{held response: the craft's Horizons number}, kept in a file beside them: opening thousands of files is slow."""
    if INDEX:
        return INDEX
    keep = os.path.join(source_store.HORIZONS, ".targets.json")
    if os.path.exists(keep):
        with open(keep) as f:
            INDEX.update(json.load(f))
    new = [p for p in paths if os.path.relpath(p, source_store.HORIZONS) not in INDEX]

    def whose(p):
        with open(p, "rb") as f:
            b = f.read(65536)
        i = b.find(b"Target body name:")
        m = re.search(rb"\((-?\d+)\)", b[i:i + 160]) if i >= 0 else None
        return int(m.group(1)) if m else 0
    if new:
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            INDEX.update(zip((os.path.relpath(p, source_store.HORIZONS) for p in new), ex.map(whose, new)))
        with open(keep + ".part", "w") as f:
            json.dump(INDEX, f)
        os.replace(keep + ".part", keep)
    return INDEX


def held_tables(target, revised, positions=False):
    """Every Sun-centred table we hold for the target, fetched since the record's revision date: (path, response,
    [(time as printed, whether it is UT, the row's six numbers as received: AU, AU/day, ecliptic J2000)]).
    positions: instead, those that give positions only (tools/build_voyager.py's), NaN for the velocity."""
    if positions:                       # named by the craft's number: no index needed
        ours = sorted(glob.glob(os.path.join(source_store.HORIZONS, "build_voyager", f"{target}_*.txt")))
    else:
        paths = [p for d in ("arc_fit", "event_points", "extend_path", "fit_horizons_path", "pull_horizons_psp", "bepicolombo_audit")
                 for p in glob.glob(os.path.join(source_store.HORIZONS, d, "*.txt"))]
        ours = [p for p in paths if held_index(paths).get(os.path.relpath(p, source_store.HORIZONS)) == target]
    for p in ours:
        with open(p) as f:
            s = f.read()
        head = s.split("$$SOE")[0]
        if "$$EOE" not in s or "Sun (10)" not in head or "AU-D" not in head or "Ecliptic of J2000" not in head \
                or "GEOMETRIC" not in head:
            continue
        ran = re.search(r"Ephemeris / \S+ \w{3} (\w{3} +\d+) [\d:]+ (\d{4})", head)
        if not ran or dt.datetime.strptime(" ".join(ran.groups()), "%b %d %Y").date().isoformat() < revised:
            continue
        ut = " UT" in re.search("Start time.*", head).group(0)
        out = []
        for line in s.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            q = [z.strip() for z in line.split(",")]
            c = q[1].replace("A.D. ", "")
            d = dt.datetime.strptime(c[:20], "%Y-%b-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
            out.append((d + dt.timedelta(seconds=float("0" + c[20:]) if len(c) > 20 else 0), ut, [float(z) for z in q[2:5]] + [math.nan] * 3 if positions else [float(z) for z in q[2:8]]))
        yield p, s, out


def held_rows(target, revised, positions=False):
    """(times ET, states km, km/s, equatorial) of held_tables, in time order."""
    rows = {}
    for _, _, table in held_tables(target, revised, positions):
        for d, ut, x in table:
            et = (d - J2000).total_seconds() + (hf.tdb_minus_utc_s(d) if ut else 0)
            rows[round(et, 3)] = (et, x)
    et = np.array([rows[k][0] for k in sorted(rows)])
    x = np.array([rows[k][1] for k in sorted(rows)]).reshape(-1, 6) * AU_KM
    x[:, 3:] /= 86400
    e = math.radians(OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
    return et, np.hstack([x[:, :3] @ m.T, x[:, 3:] @ m.T])


def one_moment(tr, et, x):
    """The states x, with those between two rows of one moment (closer than SAME_S) read from the rows' own velocities instead.
    A Hermite table's velocity is the slope of its positions. Times past J2000 are only stored to 1e-7 s, so between rows a
    microsecond apart that slope is wrong by up to the craft's whole speed. The files' own reading (RawTrack.states) has this too."""
    if not {13, 19} & set(tr.types):    # the other tables give the velocity rows of their own
        return x
    k = np.clip(np.searchsorted(tr.t, et, side="right") - 1, 0, len(tr.t) - 2)
    h = tr.t[k + 1] - tr.t[k]
    # not an integrator's records (they have velocities of their own) nor where two pieces of the file disagree
    m = np.where((h < SAME_S) & (et > tr.t[k]) & (et < tr.t[k + 1]) & ~tr.exact[k] & ~tr.exact[k + 1] & (tr.seam[k + 1] <= SEAM_KM)
                 & ~np.isnan(x[:, 0]))[0]
    if len(m):
        k, d = k[m], (et[m] - tr.t[k[m]])[:, None]
        a, b = tr.x[k], tr.x[k + 1]
        x[m] = np.hstack([a[:, :3] + d * a[:, 3:], a[:, 3:] + d / h[m][:, None] * (b[:, 3:] - a[:, 3:])])
    return x


def between(tr, a, b, et, less=0):
    """rows_between, with the times that fall between two rows of one moment put right."""
    return one_moment(tr, et, rows_between(tr, a, b, et, less))


def rows_between(tr, a, b, et, less=0):
    """The file's path from row a to row b, using no row outside them. less: that many rows fewer in each interpolation
    (what the two disagree by is about the error of the smaller one)."""
    if not tr.plain:
        out = tr.states(et)                         # its pieces end at most breaks; where one runs across, redo it
        table = tr.table_at(tr.t[a], tr.t[b])
        if table is not None:
            ep, st, w, how = table
            i, j = np.searchsorted(ep, tr.t[a]), np.searchsorted(ep, tr.t[b])
            out = how(ep[i:j + 1], st[i:j + 1], max(w - less, 2), et)
        return out
    return hermite(tr.t[a:b + 1], tr.x[a:b + 1], 6 - less, et)


def clean_states(spans, result, et, less=0):
    """States from the raw rows, interpolated inside each stretch only (NaN inside a flagged step)."""
    out = np.full((len(et), 6), np.nan)
    tracks = {s["name"]: (s["track"], s) for s in spans}
    for k in result["stretches"]:
        tr, s = tracks[k["file"]]
        a, b = k["rows"]
        m = np.where((et >= max(tr.t[a], s["start"])) & (et <= min(tr.t[b], s["end"])))[0]
        if len(m) and b > a:
            out[m] = between(tr, a, b, et[m], less)
    return out


def served_on(craft, man, span, usual):
    """The planets Horizons adds to a file's planet-centred parts: the usual ones, or those files.json names ("horizonsPlanets")."""
    name = next(e for e in man["files"] if e["name"] == span["name"]).get("horizonsPlanets")
    return with_small(craft, man, local_path(craft, next(e for e in man["files"] if e["name"] == name))) if name else usual


def on_horizons_planets(craft, spans, as_served=False):
    """The same path on Horizons' planets. Where a file gives the craft relative to Earth or Venus, Horizons adds its own
    planet positions (DE441; DE440 is the same here), not the ones the navigation team used. as_served: with the
    exceptions files.json names, to compare with held rows; without, every file is on the planets we draw."""
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    e = next((e for e in man["files"] if e.get("role", "").startswith("Horizons' planet")), None)
    if not e:
        return spans, 0.0
    pl, out, off = with_small(craft, man, local_path(craft, e)), [], 0.0
    for s in spans:
        tr = RawTrack(local_path(craft, s), int(man["horizonsId"]), served_on(craft, man, s, pl) if as_served else pl)
        off = max(off, float(np.linalg.norm(tr.x[:, :3] - s["track"].x[:, :3], axis=1).max()))
        out.append({**s, "track": tr})
    return out, off


def planet_jumps(craft, man, spans):
    """Jumps only Horizons' serving has: where a file passes from one centre to another, Horizons adds its own planet
    positions, not the ones the file was made with, and the two halves no longer meet."""
    e = next((e for e in man["files"] if e.get("role", "").startswith("Horizons' planet")), None)
    if not e:
        return []
    pl, out = with_small(craft, man, local_path(craft, e)), []
    for s in spans:
        if s["track"].shift is None:
            continue
        tr = RawTrack(local_path(craft, s), int(man["horizonsId"]), served_on(craft, man, s, pl))
        for i in np.where(np.abs(tr.seam - s["track"].seam) > MIN_GAP_KM)[0]:
            if s["start"] <= tr.t[i] <= s["end"]:
                out.append({"at": iso(tr.t[i]), "file": s["name"], "servedKm": sig(tr.seam[i]), "inFileKm": sig(s["track"].seam[i])})
    return out


def compare_horizons(spans, result, target):
    spans, offset = on_horizons_planets(result["craft"], spans, as_served=True)
    et, x = held_rows(int(target), result["horizonsRevised"])
    if not len(et):
        et, x = held_rows(int(target), result["horizonsRevised"], positions=True)
    if not len(et):
        raise SystemExit(f"{result['craft']}: no Sun-centred Horizons rows held since {result['horizonsRevised']}")
    sun = [s for s in spans if s["track"].centre == 10]
    m = np.zeros(len(et), bool)
    for s in sun:
        m |= (et > s["start"]) & (et < s["end"] - 0.01)
    et, x = et[m], x[m]
    served = np.full((len(et), 6), np.nan)
    for s in sun:
        k = (et >= s["start"]) & (et <= s["end"])
        served[k] = s["track"].states(et[k])
    for s in sun:                       # a row at the very moment two pieces meet may be either one's
        tr = s["track"]
        k = np.clip(np.searchsorted(tr.t, et), 1, len(tr.t) - 1)
        k = np.where(np.abs(tr.t[k - 1] - et) < np.abs(tr.t[k] - et), k - 1, k)
        here = (np.abs(tr.t[k] - et) < 1e-3) & (tr.seam[k] > SEAM_KM)
        served[here] = np.nan
    clean = clean_states(spans, result, et)
    clean[np.isnan(served[:, 0])] = np.nan
    # where the manifest says Horizons serves something we don't hold: how far, instead of row by row
    differs = []
    for w in json.load(open(manifest_path(result["craft"]))).get("servedDiffers", []):
        k = (et >= et_of(hf.utc(w["from"]))) & (et <= et_of(hf.utc(w["to"])))
        far = np.linalg.norm(served[k, :3] - x[k, :3], axis=1)
        differs.append({"from": w["from"], "to": w["to"], "rows": int(k.sum()), "km": float(np.nanmax(far)) if k.any() else 0.0, "maxKm": w["maxKm"]})
        served[k], clean[k] = np.nan, np.nan
    # Horizons prints times to 0.1 ms, so a fast craft's row can be that much of its motion off
    speed = np.linalg.norm(np.where(np.isnan(x[:, 3:]), served[:, 3:], x[:, 3:]), axis=1)
    d = np.maximum(0, np.linalg.norm(served[:, :3] - x[:, :3], axis=1) - 1e-4 * speed)
    dv = np.linalg.norm(clean[:, 3:] - x[:, 3:], axis=1) * 1000
    dp = np.linalg.norm(clean[:, :3] - x[:, :3], axis=1)
    win = [(e["dontInterpolate"]["from"], e["dontInterpolate"]["to"]) for e in result["events"] if "dontInterpolate" in e]
    lab = [iso(t) for t in et]
    spoil = np.array([any(a <= q <= b for a, b in win) for q in lab])
    wrong = (dv > 0.05) | (dp > 0.05)
    return {"et": et, "planetOffsetKm": offset, "atJoin": int(np.isnan(d).sum()), "rows": len(et) - sum(w["rows"] for w in differs), "differs": differs, "sameAsFiles": int((d < 1e-3).sum()), "worstKm": float(np.nanmax(d)),
            "worstAt": lab[int(np.nanargmax(d))], "spoiled": int((wrong & spoil).sum()),
            "inJump": int(np.isnan(dp).sum()), "unexplained": [lab[i] for i in np.where(wrong & ~spoil)[0]],
            "maxMs": float(np.nanmax(dv)) if np.isfinite(dv).any() else None, "velocityErrorMs": dv, "spoiledMask": spoil}


def summary(r):
    ev = r["events"]
    n = lambda f: [e for e in ev if f in e["flags"]]
    print(f"{r['craft']}: " + (f"{len(r['files'])} files, {sum(f['rows'][1] - f['rows'][0] + 1 for f in r['files'])} rows, "
          f"{r['files'][0]['used'][0]} to {r['files'][-1]['used'][1]}" if r["files"] else "no file behind the Horizons record is public"))
    for f in ("file-join", "solution-jump", "listed-burn", "possible-burn", "misplaced-row", "rough-rows", "before-launch"):
        q = n(f)
        if q:
            g = sorted(e["gapKm"] for e in q)
            print(f"  {f:14}{len(q):4}   position gap km: median {g[len(g) // 2]:.3g}, largest {g[-1]:.4g}")
    j = n("solution-jump")
    if r["files"]:
        print(f"  solution jumps at a listed burn: {sum('listed' in e for e in j)} of {len(j)}; "
          f"listed burns with no step: {len(r['listedWithNoStep'])}")
    for q in (r.get("cleaned") or {}).get("served", []):
        print(f"  Horizons is off the reconstructions in {q['year']} by {q['medianKm']:,.4g} km (median), {q['maxKm']:,.4g} at most ({q['maxAt']})")
    s = r["stretches"]
    print(f"  {len(s)} continuous stretches; {len(r['gravityPasses'])} gravity passes; continuous thrust {len(r['continuousThrust'])}; "
          f"row faults {len(r['rowFaults'])}")
    for z in r.get("plannedButServed", []):
        print(f"  PLANNED, not tracked: {z['file']} from {z['from'][:10]} to {z['to'][:10]}; off the mission's later files by "
              f"{z['medianKm']:,.0f} km (median), {z['maxKm']:,.0f} km at most ({z['maxAt'][:10]})")
    z = r.get("cleaned")
    if z:
        g = {f: [e["gapKm"] for e in z["events"] if f in e["flags"]] for f in ("file-join", "solution-jump", "arc-join", "possible-burn", "rough-rows")}
        print(f"  REPLACED from {z['from'][:10]} to {z['to'][:10]} by {len(z['files'])} reconstructions: " + ", ".join(
            f"{len(q)} {f} (largest gap {max(q or [0]):.3g} km)" for f, q in g.items() if q or f != "arc-join") + f"; row faults {len(z['rowFaults'])}")
    for z in r.get("horizonsPlanetJumps", []):
        print(f"  Horizons only: {z['servedKm']:.3g} km jump at {z['at']} from its planet positions ({z['inFileKm']:.3g} km in the file)")
    for z in r.get("notTested", []):
        print(f"  step test not run within {z['underKm']} km of {z['body']}'s centre: {z['days']} days, {z['from'][:10]} to {z['to'][:10]}")
    for z in r.get("horizonsOnly", []):
        ev = z.get("events", [])
        print(f"  Horizons only, {z['from'][:10]} to {z['to'][:10]}: {z['rows']} rows held; " + (f"{sum('file-join' in e['flags'] for e in ev)} joins and "
              f"{sum('file-join' not in e['flags'] for e in ev)} other steps, largest gap {max([e['gapKm'] for e in ev] or [0]):.4g} km" if ev else "nothing flagged"))
    for f in r["files"]:
        if "headerSays" in f:
            print(f"  header says {f['name']} starts {f['headerSays']}; its first row is {f['used'][0]}")


def dump(r, path):
    """One event, stretch or file per line, so a change shows as a line in git."""
    with open(path, "w") as f:
        f.write("{\n")
        for i, (k, v) in enumerate(r.items()):
            if isinstance(v, list) and v:
                body = "[\n" + ",\n".join("  " + json.dumps(q, ensure_ascii=False) for q in v) + "\n ]"
            else:
                body = json.dumps(v, ensure_ascii=False)
            f.write(f' {json.dumps(k)}: {body}{"," if i < len(r) - 1 else ""}\n')
        f.write("}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("craft")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--out", help="write the flags here instead")
    ap.add_argument("--horizons", action="store_true", help="compare with the held Horizons responses (no network)")
    ap.add_argument("--jobs", type=int, default=JOBS)
    a = ap.parse_args()
    r, spans = run_check(a.craft, a.jobs)
    summary(r)
    if a.horizons and not spans:
        print("  no public file to compare Horizons with; its rows are checked by themselves above")
    elif a.horizons:
        c = compare_horizons(spans, r, r["horizonsId"])
        print(f"  Horizons: {c['sameAsFiles']} of {c['rows']} held rows are the files' own values within 1 m (worst {c['worstKm']:.3g} km, "
              f"{c['worstAt']})\n  {c['spoiled']} served rows are wrong because they interpolate across a flagged step ("
              + ("only positions held" if c["maxMs"] is None else f"up to {c['maxMs']:.4g} m/s") + "); "
              f"{c['inJump']} fall inside a step; {len(c['unexplained'])} differ with nothing flagged {c['unexplained'][:8]}")
        if c["planetOffsetKm"] > 1e-3 or c["atJoin"]:
            print(f"  {c['atJoin']} rows fall on a join, where the file has two answers; Horizons' planet positions move the path by up to "
                  f"{c['planetOffsetKm'] * 1000:.0f} m where the file is relative to a planet")
    if a.write or a.out:
        path = a.out or os.path.join(CHECKS, a.craft, "flags.json")
        dump(r, path)
        print("  wrote", os.path.relpath(path))


if __name__ == "__main__":
    main()
