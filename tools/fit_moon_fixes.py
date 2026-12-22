#!/usr/bin/env python3
"""Moon fixes (PL1c, system layer): the moons we draw, on JPL's ephemerides.

Each drawn moon's engine model (computeSatelliteOffsetAnalytic: a
precessing ellipse) is off from Horizons by up to thousands of km. A
correction is fitted per moon and per decade chunk, in the model's own
radial / along-track / normal frame (RTN), as

    q(t) = sum_k B_k(t) * (c0_k + sum_f [a_fk cos 2 pi f (t - T0) + b_fk sin 2 pi f (t - T0)])

with B_k uniform cubic B-splines (knot spacing dk days) and f a short list
of frequencies: the model's own orbital frequency and its double, then the
strongest peaks of the residual's spectrum, added one at a time (the other
moons' pulls, resonances). Slow changes ride on the splines.

Why not point fixes with Hermite or two-body arcs between them (as the
planets): for the inner moons both need a fix every 2-5 hours at the
1e-5 bound (Enceladus 2,900 per year), because the remaining error has
terms at the orbital period and at the other moons' synodic periods
(measured 2026-12-13; docs/fit-reports/moons.md).

Bound: |model - Horizons| <= 1e-5 * r * margin at every sample, r the
moon's distance from the planet's centre (plan: same bound as the
planets, relative to the planet-moon distance). For each chunk the tool
tries knot spacings from long to short and keeps the one with the fewest
coefficients.

Horizons: each moon relative to its planet's centre (500@x99), ecliptic
J2000, TIME_TYPE=UT, sampled at ~1/30 of the moon's period, over each
decade plus a margin.

Nereid (KEPLER_MOONS) uses a second form, two-body arcs, since 2026-12-16:
Horizons states relative to the Neptune system barycentre (500@8) as
fixes, and between two fixes the two-body arcs from both, smoothstep-
blended (as the planets' 'kepler' fixes); the engine adds Neptune's
centre back (planetCentreOffset). Why: relative to Neptune's centre the
moon carries Neptune's 74 km, 5.88-d wobble about the barycentre (Triton),
which a ~12-d grid aliases, and its e = 0.75 pericentre needs harmonics
to ~80 / period; the spline form needed 4,830 coefficients a decade and
still missed the bound 2.8x, the arcs ~73 fixes (measured on the 2010s,
docs/fit-reports/moons-nereid.md). Fixes are placed greedily at the worst
point of a 1-d Horizons grid, then thinned; each decade has a fix at
both of its edges, so neighbouring decades meet exactly.

  --only Saturn[,Jupiter...] or Saturn:Titan,...   systems or moons
  --decades 2000,2010                              chunks (default all)
  --write   write data/bodies/moon_fixes.json (merging with what is
            there; refuses with uncommitted engine/ or tools/ changes)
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
from scipy import linalg, sparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import hz_vectors, run_engine_js, J2000_JD, AU_KM  # noqa: E402

OUT = os.path.join(ROOT, "data", "bodies", "moon_fixes.json")
REL_POS = 1e-5
# (system, moon, Horizons id, planet centre id)
MOONS = [
    ("Earth", "Moon", "301", "399"),
    ("Mars", "Phobos", "401", "499"), ("Mars", "Deimos", "402", "499"),
    ("Jupiter", "Io", "501", "599"), ("Jupiter", "Europa", "502", "599"),
    ("Jupiter", "Ganymede", "503", "599"), ("Jupiter", "Callisto", "504", "599"),
    ("Saturn", "Enceladus", "602", "699"), ("Saturn", "Tethys", "603", "699"), ("Saturn", "Dione", "604", "699"),
    ("Saturn", "Rhea", "605", "699"), ("Saturn", "Titan", "606", "699"), ("Saturn", "Iapetus", "608", "699"),
    ("Uranus", "Miranda", "705", "799"), ("Uranus", "Ariel", "701", "799"), ("Uranus", "Umbriel", "702", "799"),
    ("Uranus", "Titania", "703", "799"), ("Uranus", "Oberon", "704", "799"),
    ("Neptune", "Triton", "801", "899"), ("Neptune", "Nereid", "802", "899"),
    ("Pluto", "Charon", "901", "999"),
]
# Moons fitted as two-body arcs between Horizons states about the system
# barycentre (see the docstring): Horizons centre id, grid step, and the
# system GM (km^3/s^2, DE440: Park et al. 2021, AJ 161, 105, Table 2).
KEPLER_MOONS = {"Nereid": {"centre": "8", "step": "1 d", "gm": 6836527.100580}}
# Small moons a craft observed (engine OBSERVED_MOONS): two-body arcs like Nereid's, in their windows only.
OBSERVED = [("Jupiter", "Himalia", "506", "5"), ("Jupiter", "Elara", "507", "5"), ("Jupiter", "Callirrhoe", "517", "5"),
            ("Pluto", "Styx", "905", "9"), ("Pluto", "Nix", "902", "9"), ("Pluto", "Kerberos", "904", "9"), ("Pluto", "Hydra", "903", "9")]
OBSERVED_STEP = {"Jupiter": "6 h", "Pluto": "30 m"}
OBSERVED_GM = {"Jupiter": 126712764.8, "Pluto": 975.5}      # system GM, km^3/s^2 (engine/constants.js)
DECADES = list(range(1950, 2040, 10))          # chunk ids, as the planet chunks
SPAN = (dt.datetime(1955, 1, 1), dt.datetime(2041, 1, 1))
PAD_DAYS = 20                                    # fit a little past each piece's edges
MIN_PIECE = 90                                   # days: shortest piece when a decade is split
DK_TRY = [360, 180, 90, 45]
F_MAX = 40
MAX_COLS = 4200

ELEMENTS_JS = """async () => {
  const E = await import('/engine/index.js');
  const out = {};
  for (const sys of ['Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto'])
    for (const m of E.systemMoons(sys).concat(E.OBSERVED_MOONS[sys] || [])) {
      const el = m.windows ? { windows: m.windows } : {};
      for (const [k, v] of Object.entries(m.elements)) if (!k.startsWith('_')) el[k] = v;
      out[m.name] = el;
    }
  out.version = (await (await fetch('/engine/VERSION')).text()).trim();
  return out;
}"""

CHECK_JS = """async ({ els, ts }) => {
  const E = await import('/engine/index.js');
  const out = {};
  for (const [name, el] of Object.entries(els)) out[name] = ts.map((t) => { const s = E.computeSatelliteOffsetAnalytic(el, t); return [...s.posAU, ...s.velAU]; });
  return out;
}"""

D2R = math.pi / 180


# ---- the engine's moon model, in numpy (checked against the engine at start)
def ref_basis(radec):
    ra, dec, eps = radec[0] * D2R, radec[1] * D2R, 23.4392911 * D2R
    xq, yq, zq = math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)
    p = np.array([xq, yq * math.cos(eps) + zq * math.sin(eps), -yq * math.sin(eps) + zq * math.cos(eps)])
    xn = math.hypot(p[0], p[1])
    X = np.array([-p[1] / xn, p[0] / xn, 0.0])
    Y = np.cross(p, X)
    return np.array([X, Y, p])


def model_state(el, t):
    """computeSatelliteOffsetAnalytic: (pos km, vel km/day), t days since J2000 (UT)."""
    t = np.asarray(t, float)
    a, e, i = el["aKm"], el["e"], el["iDeg"] * D2R
    Om = (el["OmDeg0"] - 360 * t / el["nodalPeriodDays"]) * D2R if el.get("nodalPeriodDays") else np.full_like(t, el["OmDeg0"] * D2R)
    w = (el["wDeg0"] + 360 * t / el["apsidalPeriodDays"]) * D2R if el.get("apsidalPeriodDays") else np.full_like(t, el["wDeg0"] * D2R)
    n = 2 * math.pi / (el.get("periodAnomalisticDays") or el["periodSiderealDays"])
    M = np.mod(el["M0Deg"] * D2R + n * t, 2 * math.pi)
    E = M.copy() if e < 0.8 else np.full_like(M, math.pi)
    for _ in range(50):
        dE = (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
        E -= dE
        if np.max(np.abs(dE)) < 1e-12:
            break
    nu = 2 * np.arctan2(math.sqrt(1 + e) * np.sin(E / 2), math.sqrt(1 - e) * np.cos(E / 2))
    r = a * (1 - e * np.cos(E))
    xo, yo = r * np.cos(nu), r * np.sin(nu)
    Ed = n / (1 - e * np.cos(E))
    xd, yd = -a * np.sin(E) * Ed, a * math.sqrt(1 - e * e) * np.cos(E) * Ed
    cO, sO, cw, sw, ci, si = np.cos(Om), np.sin(Om), np.cos(w), np.sin(w), math.cos(i), math.sin(i)

    def rot(x, y):
        xw, yw = x * cw - y * sw, x * sw + y * cw
        return np.stack([xw * cO - yw * ci * sO, xw * sO + yw * ci * cO, yw * si], 1)
    p, v = rot(xo, yo), rot(xd, yd)
    if el.get("refPoleRaDec"):
        B = ref_basis(el["refPoleRaDec"])
        p, v = p @ B, v @ B
    return p, v


def rtn(p, v):
    """Rows r^, t^, n^ of the model's frame, and their time derivatives (two-body)."""
    rn = np.linalg.norm(p, axis=1)[:, None]
    rh = p / rn
    h = np.cross(p, v)
    nh = h / np.linalg.norm(h, axis=1)[:, None]
    th = np.cross(nh, rh)
    rhd = (v - np.sum(rh * v, 1)[:, None] * rh) / rn
    thd = np.cross(nh, rhd)
    return np.stack([rh, th, nh], 1), np.stack([rhd, thd, np.zeros_like(rhd)], 1)


# ---- the correction
def bspline_rows(u):
    """Uniform cubic B-spline: (first index, 4 weights) for u in knot units."""
    i = np.floor(u).astype(int)
    s = u - i
    w = np.stack([(1 - s) ** 3 / 6, (3 * s ** 3 - 6 * s ** 2 + 4) / 6, (-3 * s ** 3 + 3 * s ** 2 + 3 * s + 1) / 6, s ** 3 / 6], 1)
    return i, w


def spline_matrix(t, T0, dk, nb):
    i, w = bspline_rows((t - T0) / dk)
    rows = np.repeat(np.arange(len(t)), 4)
    cols = (i[:, None] + np.arange(4)[None, :]).ravel()
    return sparse.csr_matrix((w.ravel(), (rows, cols)), shape=(len(t), nb))


def design(t, T0, dk, nb, freqs):
    B = spline_matrix(t, T0, dk, nb)
    blocks = [B]
    for f in freqs:
        ph = 2 * math.pi * f * (t - T0)
        blocks += [sparse.diags(np.cos(ph)) @ B, sparse.diags(np.sin(ph)) @ B]
    return sparse.hstack(blocks).tocsr()


def evaluate(t, fit):
    A = design(t, fit["T0"], fit["dk"], fit["nb"], fit["f"])
    C = np.array(fit["c"]).reshape(3, -1).T
    return A @ C


def solve(A, q, wts):
    Aw = sparse.diags(wts) @ A
    AtA = (Aw.T @ Aw).toarray()
    Atb = Aw.T @ (q * wts[:, None])
    AtA[np.diag_indices_from(AtA)] += 1e-9 * np.trace(AtA) / len(AtA)
    try:
        return linalg.solve(AtA, Atb, assume_a="pos")
    except linalg.LinAlgError:
        return linalg.lstsq(AtA, Atb)[0]


def lstsq_fit(t, q, tol, T0, dk, nb, freqs):
    A = design(t, T0, dk, nb, freqs)
    C = solve(A, q, 1 / tol)
    return C, q - A @ C


def next_line(t, res, tol, freqs, dk):
    """The strongest remaining line in the bound-weighted residual (FFT peak, refined)."""
    S = sum(np.abs(np.fft.rfft(res[:, c] / tol)) ** 2 for c in range(3))
    fr = np.fft.rfftfreq(len(t), t[1] - t[0])
    S[fr < 2.5 / dk] = 0
    for f in freqs:
        S[np.abs(fr - f) < 1.5 / (t[-1] - t[0])] = 0
    k = int(np.argmax(S))
    if 0 < k < len(S) - 1 and S[k - 1] > 0 and S[k + 1] > 0:
        y0, y1, y2 = np.log(S[k - 1]), np.log(S[k]), np.log(S[k + 1])
        return float(fr[k] + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) * (fr[1] - fr[0]))
    return float(fr[k])


def fit_chunk(t, q, tol, period, lo, hi):
    """Fewest-coefficient (dk, freqs, coefficients) meeting |resid| <= tol.
    The fit uses every stride-th sample (still uniform, >= 20 per orbit);
    the bound is checked at every sample."""
    stride = max(1, int((period / 20) / (t[1] - t[0])))   # Nyquist at 10x the orbital frequency
    ts, qs, tols = t[::stride], q[::stride], tol[::stride]
    # knot spacings at least 3 periods (shorter splines would mimic the
    # orbital lines themselves; Iapetus, Nereid)
    dks = [d for d in DK_TRY if d >= 3 * period] or [float(math.ceil(3 * period))]
    # 1. lines, strongest first, found once (at the middle knot spacing)
    dk0 = dks[len(dks) // 2]
    T0 = lo - 1.5 * dk0
    nb = int(math.floor((hi - T0) / dk0)) + 4
    freqs = [1 / period, 2 / period, 3 / period]
    hist = []
    while len(freqs) < F_MAX and nb * (1 + 2 * len(freqs)) <= MAX_COLS:
        _, res = lstsq_fit(ts, qs, tols, T0, dk0, nb, freqs)
        worst = (np.linalg.norm(res, axis=1) / tols).max()
        if worst <= 0.9:
            break
        hist.append(worst)
        if len(hist) > 6 and worst > 0.95 * hist[-7]:
            break  # stalled: more lines won't do (shorter pieces will)
        freqs.append(next_line(ts, res, tols, freqs, dk0))
        if len(freqs) < F_MAX:
            freqs.append(next_line(ts, res, tols, freqs, dk0))  # two lines per round: fewer solves
    # 2. per knot spacing, the fewest lines that meet the bound everywhere
    # (bisection on the number of lines, strongest first)
    best = None

    def attempt(dk, T0, nb, nf):
        C, _ = lstsq_fit(ts, qs, tols, T0, dk, nb, freqs[:nf])
        res = q - design(t, T0, dk, nb, freqs[:nf]) @ C
        return C, float((np.linalg.norm(res, axis=1) / tol).max())

    for dk in dks:
        T0 = lo - 1.5 * dk
        nb = int(math.floor((hi - T0) / dk)) + 4
        nmax = min(len(freqs), (MAX_COLS // nb - 1) // 2)
        if best:
            nmax = min(nmax, (best["n"] // (3 * nb) - 1) // 2)
        if nmax < 3:
            continue
        C, ratio = attempt(dk, T0, nb, nmax)
        if ratio > 1:
            continue
        good = (nmax, C, ratio)
        lo_n, hi_n = 2, nmax          # lo_n fails (or is below the floor), hi_n passes
        while hi_n - lo_n > 1:
            mid = (lo_n + hi_n) // 2
            C, ratio = attempt(dk, T0, nb, mid)
            if ratio <= 1:
                hi_n, good = mid, (mid, C, ratio)
            else:
                lo_n = mid
        nf, C, ratio = good
        n = 3 * nb * (1 + 2 * nf)
        if not best or n < best["n"]:
            best = {"T0": T0, "dk": dk, "nb": nb, "f": freqs[:nf], "C": C, "n": n, "max": ratio}
    if best is None:  # best effort: the shortest knots, every line that fits
        dk = dks[-1]
        T0 = lo - 1.5 * dk
        nb = int(math.floor((hi - T0) / dk)) + 4
        nf = max(3, min(len(freqs), (MAX_COLS // nb - 1) // 2))
        C, ratio = attempt(dk, T0, nb, nf)
        best = {"T0": T0, "dk": dk, "nb": nb, "f": freqs[:nf], "C": C, "n": 3 * nb * (1 + 2 * nf), "max": ratio, "unmet": True}
    return best


# ---- two-body arcs (KEPLER_MOONS)
def state_to_el(p, v, mu):
    r = np.linalg.norm(p, axis=1)
    h = np.cross(p, v)
    hn = np.linalg.norm(h, axis=1)
    ev = np.cross(v, h) / mu - p / r[:, None]
    e = np.linalg.norm(ev, axis=1)
    a = 1 / (2 / r - np.sum(v * v, 1) / mu)
    i = np.arccos(h[:, 2] / hn)
    Om = np.arctan2(h[:, 0], -h[:, 1])
    nv = np.stack([np.cos(Om), np.sin(Om), 0 * Om], 1)
    w = np.arctan2(np.sum(np.cross(nv, ev) * h, 1) / hn, np.sum(nv * ev, 1))
    nu = np.arctan2(np.sum(np.cross(ev, p) * h, 1) / hn, np.sum(ev * p, 1))
    E = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(nu / 2), np.sqrt(1 + e) * np.cos(nu / 2))
    return np.stack([a, e, i, Om, w, E - e * np.sin(E)], 1)


def el_pos(el, M):
    """Position (km) on the ellipse el = (a, e, i, Om, w, -) at mean anomalies M."""
    a, e, i, Om, w = el[:5]
    E = np.where(e < 0.8, M, math.pi)
    for _ in range(60):
        E = E - (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    xo, yo = a * (np.cos(E) - e), a * math.sqrt(1 - e * e) * np.sin(E)
    cO, sO, cw, sw, ci, si = math.cos(Om), math.sin(Om), math.cos(w), math.sin(w), math.cos(i), math.sin(i)
    xw, yw = xo * cw - yo * sw, xo * sw + yo * cw
    return np.stack([xw * cO - yw * ci * sO, xw * sO + yw * ci * cO, yw * si], 1)


def arcs_pos(t, tf, el, mu, k0, k1):
    """Blended two-body arcs between fixes k0 and k1 at times t (engine moonfixes.js arcState)."""
    s = (t - tf[k0]) / (tf[k1] - tf[k0])
    w = s * s * (3 - 2 * s)
    pl = el_pos(el[k0], el[k0][5] + math.sqrt(mu / el[k0][0] ** 3) * (t - tf[k0]))
    pr = el_pos(el[k1], el[k1][5] + math.sqrt(mu / el[k1][0] ** 3) * (t - tf[k1]))
    return (1 - w)[:, None] * pl + w[:, None] * pr


def place_arcs(t, p, v, tol, mu):
    """Fix indices into t (first and last always): split at the worst
    sample until every sample is within tol, then drop fixes whose removal
    keeps the bound."""
    el = state_to_el(p, v, mu)

    def worst(k0, k1):
        return np.linalg.norm(arcs_pos(t[k0:k1 + 1], t, el, mu, k0, k1) - p[k0:k1 + 1], axis=1) / tol[k0:k1 + 1]

    fixes, todo = [0, len(t) - 1], [(0, len(t) - 1)]
    while todo:
        k0, k1 = todo.pop()
        if k1 - k0 < 2:
            continue
        q = worst(k0, k1)
        if q.max() <= 1:
            continue
        km = k0 + int(np.argmax(q[1:-1])) + 1
        fixes.append(km)
        todo += [(k0, km), (km, k1)]
    fixes.sort()
    j = 1
    while j < len(fixes) - 1:
        if worst(fixes[j - 1], fixes[j + 1]).max() <= 1:
            fixes.pop(j)
        else:
            j += 1
    return fixes


def arcs_error(t, p, piece):
    """|arcs - p| (km) at t, from a stored (rounded) piece."""
    tf = np.array(piece["t"])
    st = np.array(piece["s"])
    el = state_to_el(st[:, :3], st[:, 3:], piece["mu"])
    out = np.zeros(len(t))
    k = np.clip(np.searchsorted(tf, t, side="right") - 1, 0, len(tf) - 2)
    for j in np.unique(k):
        m = k == j
        out[m] = np.linalg.norm(arcs_pos(t[m], tf, el, piece["mu"], j, j + 1) - p[m], axis=1)
    return out


def fit_kepler_decade(name, el_model, hid, kc, lo_d, hi_d, rel, floor_km, margin, now):
    """One decade of a KEPLER_MOONS moon: (piece, source entry, distances)."""
    texts = []
    rows = hz_vectors(hid, kc["centre"], kc["step"], start=lo_d, stop=hi_d, chunk_years=20, texts=texts)
    t = np.array([r[0] for r in rows]) - J2000_JD
    p = np.array([r[1] for r in rows]) * AU_KM
    v = np.array([r[2] for r in rows]) * AU_KM
    lo = (lo_d - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    hi = (hi_d - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    if abs(t[0] - lo) > 1e-6 or abs(t[-1] - hi) > 1e-6:
        sys.exit(f"{name}: Horizons grid does not start and end on the decade's edges ({t[0]}..{t[-1]} vs {lo}..{hi})")
    mu = kc["gm"] * 86400 ** 2  # km^3/day^2
    r = np.linalg.norm(p, axis=1)
    bound = np.maximum(rel * r, floor_km)
    fixes = place_arcs(t, p, v, bound * margin, mu)
    piece = {"from": round(lo, 6), "to": round(hi, 6), "form": "kepler", "centre": "barycentre", "mu": mu,
             "t": [round(float(t[k]), 6) for k in fixes],
             "s": [[round(float(x), 3) for x in p[k]] + [round(float(x), 6) for x in v[k]] for k in fixes]}
    err = arcs_error(t, p, piece)
    inside = t < hi
    bp, _ = model_state(el_model, t)
    piece.update({"maxKm": round(float(err[inside].max()), 3), "maxRel": float(f"{(err / r)[inside].max():.3g}"),
                  "maxOfBound": round(float((err / bound)[inside].max()), 3),
                  "beforeMaxKm": round(float(np.linalg.norm(p - bp, axis=1)[inside].max()), 1)})
    sid = f"hz-{hid}@{kc['centre']}-{lo_d.year // 10 * 10}"
    src = {"id": sid, "type": "horizons", "target": hid, "centre": f"500@{kc['centre']}", "ephemeris": hz_ephemeris(texts),
           "fetched": now, "query": {"REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D",
                                     "TIME_TYPE": "UT", "STEP_SIZE": kc["step"],
                                     "START_TIME": f"{lo_d:%Y-%m-%d}", "STOP_TIME": f"{hi_d:%Y-%m-%d}"},
           "sha256": hashlib.sha256("".join(texts).encode()).hexdigest()}
    return piece, src, r


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def hz_ephemeris(texts):
    for tx in texts:
        m = re.search(r"Target body name:.*?\{source:\s*([^}]+?)\s*\}", tx)
        if m:
            return m.group(1)
    return None


def step_for(period):
    """~1/30 of the period, on a grid that stays uniform across the yearly
    requests (the spectrum needs uniform samples): a divisor of a day in
    minutes, or whole days (then fetched in one request)."""
    m = period * 1440 / 30
    if m >= 1440:
        return f"{int(m // 1440)} d"
    return f"{max(d for d in range(10, 1441) if 1440 % d == 0 and d <= max(m, 10))} m"


def jd_to_date(jd):
    return dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--decades")
    ap.add_argument("--margin", type=float, default=0.85)
    ap.add_argument("--rel", type=float, default=REL_POS, help="relative bound (default 1e-5)")
    ap.add_argument("--floor-km", type=float, default=10.0, help="bound = max(rel * r, floor); default 10 km = half a pixel at the system view's closest zoom (20 km/px). 1e-5 alone for the inner moons (2-5 km) costs ~3x the data and is not met everywhere (Enceladus); accepted by the user 2026-12-13")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--restamp", action="store_true",
                    help="no fitting: rewrite the existing file's descriptive fields (about, per-moon bound and ephemeris) with --write")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    dirty = git("status", "--porcelain", "--", "engine", "tools")
    if a.write and os.path.abspath(a.out) == OUT and dirty:
        sys.exit("refusing --write: uncommitted changes in engine/ or tools/ (code first, then data):\n" + dirty)
    head = git("rev-parse", "--short=12", "HEAD") + ("+uncommitted" if dirty else "")

    allm = MOONS + [(s, n, h, {"5": "599", "9": "999"}[c]) for s, n, h, c in OBSERVED]
    sel = allm
    if a.only:
        want = a.only.split(":")
        systems = want[0].split(",")
        names = want[1].split(",") if len(want) > 1 else None
        sel = [m for m in allm if m[0] in systems and (not names or m[1] in names)]
    decades = [int(d) for d in a.decades.split(",")] if a.decades else DECADES

    els = run_engine_js(ELEMENTS_JS, None)
    version = els.pop("version")
    # the numpy model must be the engine's
    ts = list(np.linspace(-16000, 15000, 97))
    chk = run_engine_js(CHECK_JS, {"els": {m[1]: {k: v for k, v in els[m[1]].items() if k != "windows"} for m in sel}, "ts": ts})
    for _, name, _, _ in sel:
        p, v = model_state(els[name], ts)
        e = np.array(chk[name]) * AU_KM
        dp = np.abs(p - e[:, :3]).max()
        if dp > 1e-6:
            sys.exit(f"numpy moon model differs from the engine's for {name}: {dp} km")

    if a.restamp:
        sel = []
    old = {}
    if a.write and os.path.exists(a.out):
        old = json.load(open(a.out))
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc_moons = old.get("moons", {})
    sources = {s["id"]: s for s in old.get("sources", [])}
    print("| Moon | Decade | Bound km (min-max) | Model before, max km | After, max km | After / bound | Knots (d) | Frequencies | Coefficients |")
    print("|---|---|---|---|---|---|---|---|---|")
    for system, name, hid, cid in sel:
        el = els[name]
        period = el.get("periodSiderealDays") or el.get("periodAnomalisticDays")
        step = step_for(period)
        obs = el.pop("windows", None)
        kc = KEPLER_MOONS.get(name)
        if obs:
            bary = next(c for s, n, h, c in OBSERVED if n == name)
            kc = {"centre": bary, "step": OBSERVED_STEP[system], "gm": OBSERVED_GM[system]}
            entry = doc_moons.setdefault(name, {"system": system, "target": hid})
            entry.update({"centre": f"500@{bary}", "form": "kepler", "observedWindows": obs, "chunks": {}})
            for wlo, whi in obs:
                lo_d, hi_d = (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=x) for x in (wlo, whi))
                piece, src, r = fit_kepler_decade(name, el, hid, kc, lo_d, hi_d, a.rel, a.floor_km, a.margin, now)
                sources[src["id"]] = src
                dec = str(lo_d.year // 10 * 10)
                ch = entry["chunks"].setdefault(dec, {"from": piece["from"], "to": piece["to"], "source": src["id"], "pieces": []})
                ch["pieces"].append(piece)
                ch["from"], ch["to"] = min(ch["from"], piece["from"]), max(ch["to"], piece["to"])
                print(f"| {name} | {lo_d:%Y-%m-%d} to {hi_d:%Y-%m-%d} | {a.rel * r.min():,.1f}-{a.rel * r.max():,.1f} | "
                      f"{piece['beforeMaxKm']:,.0f} | {piece['maxKm']:,.2f} | {piece['maxOfBound']:.2f} | two-body arcs | - | "
                      f"{len(piece['t'])} fixes ({7 * len(piece['t']):,} numbers) |", flush=True)
            continue
        entry = doc_moons.setdefault(name, {"system": system, "target": hid, "centre": f"500@{cid}", "chunks": {}})
        if kc:
            entry.update({"centre": f"500@{kc['centre']}", "form": "kepler"})
        for dec in decades:
            lo_d = max(SPAN[0], dt.datetime(dec, 1, 1))
            hi_d = min(SPAN[1], dt.datetime(dec + 10, 1, 1))
            if kc:
                piece, src, r = fit_kepler_decade(name, el, hid, kc, lo_d, hi_d, a.rel, a.floor_km, a.margin, now)
                sources[src["id"]] = src
                sources.pop(f"hz-{hid}@{cid}-{dec}", None)  # the spline form's source, replaced
                entry["chunks"][str(dec)] = {"from": piece["from"], "to": piece["to"], "source": src["id"], "pieces": [piece]}
                print(f"| {name} | {dec}s | {a.rel * r.min():,.1f}-{a.rel * r.max():,.1f} | {piece['beforeMaxKm']:,.0f} | "
                      f"{piece['maxKm']:,.2f} | {piece['maxOfBound']:.2f} | two-body arcs | - | "
                      f"{len(piece['t'])} fixes ({7 * len(piece['t']):,} numbers) |", flush=True)
                continue
            texts = []
            rows = hz_vectors(hid, cid, step, start=lo_d - dt.timedelta(days=PAD_DAYS), stop=hi_d + dt.timedelta(days=PAD_DAYS),
                              chunk_years=1 if step.endswith(" m") else 20, texts=texts)
            jd = np.array([r[0] for r in rows])
            gaps = np.diff(jd)
            if gaps.max() - gaps.min() > 1e-6:
                sys.exit(f"{name} {dec}: Horizons samples not uniform ({gaps.min()}..{gaps.max()} d)")
            t_all = jd - J2000_JD
            tp_all = np.array([r[1] for r in rows]) * AU_KM
            lo = (lo_d - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400
            hi = (hi_d - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400
            sid = f"hz-{hid}@{cid}-{dec}"
            sources[sid] = {"id": sid, "type": "horizons", "target": hid, "centre": f"500@{cid}", "ephemeris": hz_ephemeris(texts),
                            "fetched": now, "query": {"REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D",
                                                      "TIME_TYPE": "UT", "STEP_SIZE": step,
                                                      "START_TIME": f"{lo_d - dt.timedelta(days=PAD_DAYS):%Y-%m-%d}",
                                                      "STOP_TIME": f"{hi_d + dt.timedelta(days=PAD_DAYS):%Y-%m-%d}"},
                            "sha256": hashlib.sha256("".join(texts).encode()).hexdigest()}
            # Fit the decade in one piece; where the bound isn't met, halve
            # (pieces of at least MIN_PIECE days; each meets the bound on its
            # own [from, to), so the joins step by at most twice the bound).
            pieces, todo = [], [(lo, hi)]
            while todo:
                plo, phi = todo.pop(0)
                pad = min(PAD_DAYS, (phi - plo) / 10)
                m = (t_all >= plo - pad) & (t_all <= phi + pad)
                t, tp = t_all[m], tp_all[m]
                bp, bv = model_state(el, t)
                R, _ = rtn(bp, bv)
                q = np.einsum("nij,nj->ni", R, tp - bp)
                r = np.linalg.norm(tp, axis=1)
                tol = np.maximum(a.rel * r, a.floor_km) * a.margin
                best = fit_chunk(t, q, tol, period, t[0], t[-1])
                if best.get("unmet") and phi - plo >= 2 * MIN_PIECE:
                    mid = plo + math.floor((phi - plo) / 2) + 0.5          # split at a midnight UT
                    todo[:0] = [(plo, mid), (mid, phi)]
                    continue
                C = np.round(best["C"], 3)                       # 1 m
                fit = {"from": round(plo, 6), "to": round(phi, 6), "T0": round(best["T0"], 6), "dk": best["dk"], "nb": best["nb"],
                       "f": [round(f, 10) for f in best["f"]], "c": C.T.ravel().tolist()}
                after = np.linalg.norm(evaluate(t, fit) - q, axis=1)   # as stored (rounded), as the engine evaluates it
                inside = (t >= plo) & (t < phi)
                fit.update({"maxKm": round(float(after[inside].max()), 3), "maxRel": float(f"{(after / r)[inside].max():.3g}"),
                            "maxOfBound": round(float((after / (tol / a.margin))[inside].max()), 3),
                            "beforeMaxKm": round(float(np.linalg.norm(tp - bp, axis=1)[inside].max()), 1)})
                if best.get("unmet"):
                    fit["unmet"] = True
                pieces.append(fit)
            pieces.sort(key=lambda p: p["from"])
            entry["chunks"][str(dec)] = {"from": round(lo, 6), "to": round(hi, 6), "source": sid, "pieces": pieces}
            n = sum(len(p["c"]) for p in pieces)
            worst = max(p["maxOfBound"] for p in pieces)
            print(f"| {name} | {dec}s | {a.rel * min(np.linalg.norm(tp_all, axis=1)):,.1f}-{a.rel * max(np.linalg.norm(tp_all, axis=1)):,.1f} | "
                  f"{max(p['beforeMaxKm'] for p in pieces):,.0f} | {max(p['maxKm'] for p in pieces):,.2f} | {worst:.2f}"
                  f"{' UNMET' if any(p.get('unmet') for p in pieces) else ''} | {'/'.join(str(p['dk']) for p in pieces)} | "
                  f"{'/'.join(str(len(p['f'])) for p in pieces)} | {n:,} ({len(pieces)} piece{'s' if len(pieces) > 1 else ''}) |", flush=True)
    if not a.write:
        return
    eph = {}
    for src in sources.values():
        eph.setdefault((src["target"], src["centre"]), set()).add(src.get("ephemeris") or "?")
    for name, m in doc_moons.items():
        m["horizons"] = {"target": m["target"], "centre": m["centre"],
                         "ephemeris": sorted(eph.get((m["target"], m["centre"]), []))}
        m["bound"] = {"relPos": a.rel, "floorKm": a.floor_km, "km": "max(relPos * distance from the planet's centre, floorKm)",
                      "maxKm": max(p["maxKm"] for ch in m["chunks"].values() for p in ch["pieces"])}
    calc = {"engine": version, "tool": f"fit_moon_fixes.py@{head}", "generated": now}
    if a.restamp and old.get("calculated"):
        calc = {**old["calculated"], "restamped": now, "restampTool": f"fit_moon_fixes.py@{head}"}
    doc = {
        "schemaVersion": 1,
        "about": "Moon fixes (PL1c system layer): per moon and decade (in one or more pieces), a correction to the engine's moon model fitted to JPL Horizons "
                 "(engine/moonfixes.js). Positions are relative to the planet's centre, ecliptic J2000, km; t in days since J2000 (UT). "
                 "Close, not definitive: each moon is within its bound (moons[name].bound: max(1e-5 x distance, 10 km)) of JPL Horizons "
                 "(target, centre and ephemeris in moons[name].horizons, queries in sources). For definitive positions use Horizons: "
                 "https://ssd.jpl.nasa.gov/horizons/",
        "kepler": "pieces with form 'kepler' (moons[name].form): Horizons states s = [x, y, z (km), vx, vy, vz (km/day)] at times t, "
                  "relative to the system barycentre (moons[name].centre); between two fixes the two-body arcs about mu (km^3/day^2) from "
                  "both, blended with w = s^2 (3 - 2 s); the planet's centre is then taken off (engine planetCentreOffset).",
        "model": "pos = model + R^T q, R the model's (radial, along-track, normal) frame; q(t) = sum_k B_k(u) (c0 + sum_f a cos(2 pi f (t-T0)) "
                 "+ b sin(2 pi f (t-T0))), B_k uniform cubic B-splines, u = (t - T0) / dk. c: 3 components (R, T, N) x (1 + 2 len(f)) "
                 "blocks (constant, then cos, sin per frequency) x nb spline coefficients, flattened in that order.",
        "sources": sorted(sources.values(), key=lambda s: s["id"]),
        "moons": doc_moons,
        "calculated": {**calc, "tolerances": {"relPos": a.rel, "floorKm": a.floor_km, "margin": a.margin,
                                              "of": "the moon's distance from the planet's centre (bound = max(relPos * r, floorKm))"}},
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {a.out} ({os.path.getsize(a.out) / 1024:.1f} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
