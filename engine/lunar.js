// lunar.js -- the Moon's geocentric position from a lunar theory (engine 0.23.0).
//
// Coast legs (coastlegs.js) need the Moon apart from Earth: a craft in
// Earth's well (STEREO-A's 2006 phasing loops and lunar swing-by) can't be
// followed with Earth and the Moon as one point at their barycentre, even
// at Horizons' own barycentre (docs/fit-reports/earth-moon-coasts.md). The
// drawn Moon's mean elements (bodies.js MOON_ELEMENTS) and the Astronomical
// Almanac's low-precision formulae (planetfixes.js) are off by tens of
// thousands and ~1,750 km; this is the truncated ELP-2000/82 series of
// Meeus, Astronomical Algorithms (2nd ed., 1998), ch. 47: mean arguments
// eqs. 47.1-47.5, the 60 longitude and distance terms of Table 47.A and the
// 60 latitude terms of Table 47.B (with the factor E for terms in the Sun's
// mean anomaly, and the additive terms A1, A2, A3), ecliptic and mean
// equinox of date. Rotated to the fixed ecliptic and equinox of J2000 by
// the rigorous ecliptic precession of Meeus ch. 21 (eqs. 21.5-21.7,
// Lieske et al. 1977). Against Horizons' Moon minus Earth (DE441) over
// 2006-10-27 to 2007-06-01, hourly: max 15.6 km, rms 5.8 km
// (tools/check_coast_legs.py, Horizons section). Geometric (no light time,
// no aberration), as Horizons' state vectors are.
//
// Table values transcribed from Meeus (as also carried by the PyMeeus
// package, LGPL, Moon.py); units 1e-6 deg (longitude, latitude) and 1e-3 km
// (distance). Rows: D, M, M', F, then the coefficients.

import { D2R, DAYS_PER_CENTURY } from './constants.js';

// Table 47.A: [D, M, M', F, sigma_l (1e-6 deg, sine), sigma_r (1e-3 km, cosine)]
const LR = [
  [0, 0, 1, 0, 6288774, -20905355], [2, 0, -1, 0, 1274027, -3699111], [2, 0, 0, 0, 658314, -2955968], [0, 0, 2, 0, 213618, -569925],
  [0, 1, 0, 0, -185116, 48888], [0, 0, 0, 2, -114332, -3149], [2, 0, -2, 0, 58793, 246158], [2, -1, -1, 0, 57066, -152138],
  [2, 0, 1, 0, 53322, -170733], [2, -1, 0, 0, 45758, -204586], [0, 1, -1, 0, -40923, -129620], [1, 0, 0, 0, -34720, 108743],
  [0, 1, 1, 0, -30383, 104755], [2, 0, 0, -2, 15327, 10321], [0, 0, 1, 2, -12528, 0], [0, 0, 1, -2, 10980, 79661],
  [4, 0, -1, 0, 10675, -34782], [0, 0, 3, 0, 10034, -23210], [4, 0, -2, 0, 8548, -21636], [2, 1, -1, 0, -7888, 24208],
  [2, 1, 0, 0, -6766, 30824], [1, 0, -1, 0, -5163, -8379], [1, 1, 0, 0, 4987, -16675], [2, -1, 1, 0, 4036, -12831],
  [2, 0, 2, 0, 3994, -10445], [4, 0, 0, 0, 3861, -11650], [2, 0, -3, 0, 3665, 14403], [0, 1, -2, 0, -2689, -7003],
  [2, 0, -1, 2, -2602, 0], [2, -1, -2, 0, 2390, 10056], [1, 0, 1, 0, -2348, 6322], [2, -2, 0, 0, 2236, -9884],
  [0, 1, 2, 0, -2120, 5751], [0, 2, 0, 0, -2069, 0], [2, -2, -1, 0, 2048, -4950], [2, 0, 1, -2, -1773, 4130],
  [2, 0, 0, 2, -1595, 0], [4, -1, -1, 0, 1215, -3958], [0, 0, 2, 2, -1110, 0], [3, 0, -1, 0, -892, 3258],
  [2, 1, 1, 0, -810, 2616], [4, -1, -2, 0, 759, -1897], [0, 2, -1, 0, -713, -2117], [2, 2, -1, 0, -700, 2354],
  [2, 1, -2, 0, 691, 0], [2, -1, 0, -2, 596, 0], [4, 0, 1, 0, 549, -1423], [0, 0, 4, 0, 537, -1117],
  [4, -1, 0, 0, 520, -1571], [1, 0, -2, 0, -487, -1739], [2, 1, 0, -2, -399, 0], [0, 0, 2, -2, -381, -4421],
  [1, 1, 1, 0, 351, 0], [3, 0, -2, 0, -340, 0], [4, 0, -3, 0, 330, 0], [2, -1, 2, 0, 327, 0],
  [0, 2, 1, 0, -323, 1165], [1, 1, -1, 0, 299, 0], [2, 0, 3, 0, 294, 0], [2, 0, -1, -2, 0, 8752],
];
// Table 47.B: [D, M, M', F, sigma_b (1e-6 deg, sine)]
const LB = [
  [0, 0, 0, 1, 5128122], [0, 0, 1, 1, 280602], [0, 0, 1, -1, 277693], [2, 0, 0, -1, 173237],
  [2, 0, -1, 1, 55413], [2, 0, -1, -1, 46271], [2, 0, 0, 1, 32573], [0, 0, 2, 1, 17198],
  [2, 0, 1, -1, 9266], [0, 0, 2, -1, 8822], [2, -1, 0, -1, 8216], [2, 0, -2, -1, 4324],
  [2, 0, 1, 1, 4200], [2, 1, 0, -1, -3359], [2, -1, -1, 1, 2463], [2, -1, 0, 1, 2211],
  [2, -1, -1, -1, 2065], [0, 1, -1, -1, -1870], [4, 0, -1, -1, 1828], [0, 1, 0, 1, -1794],
  [0, 0, 0, 3, -1749], [0, 1, -1, 1, -1565], [1, 0, 0, 1, -1491], [0, 1, 1, 1, -1475],
  [0, 1, 1, -1, -1410], [0, 1, 0, -1, -1344], [1, 0, 0, -1, -1335], [0, 0, 3, 1, 1107],
  [4, 0, 0, -1, 1021], [4, 0, -1, 1, 833], [0, 0, 1, -3, 777], [4, 0, -2, 1, 671],
  [2, 0, 0, -3, 607], [2, 0, 2, -1, 596], [2, -1, 1, -1, 491], [2, 0, -2, 1, -451],
  [0, 0, 3, -1, 439], [2, 0, 2, 1, 422], [2, 0, -3, -1, 421], [2, 1, -1, 1, -366],
  [2, 1, 0, 1, -351], [4, 0, 0, 1, 331], [2, -1, 1, 1, 315], [2, -2, 0, -1, 302],
  [0, 0, 1, 3, -283], [2, 1, 1, -1, -229], [1, 1, 0, -1, 223], [1, 1, 0, 1, 223],
  [0, 1, -2, -1, -220], [2, 1, -1, -1, -220], [1, 0, 1, 1, -185], [2, -1, -2, -1, 181],
  [0, 1, 2, 1, -177], [4, 0, -2, -1, 176], [4, -1, -1, -1, 166], [1, 0, 1, -1, -164],
  [4, 0, 1, -1, 132], [1, 0, -1, -1, -119], [4, -1, 0, -1, 115], [2, -2, 0, 1, 107],
];
const AS = D2R / 3600;

// The Moon's geocentric position, km, ecliptic and equinox of J2000, at
// tTT days since J2000 (TT).
export function moonGeocentricKm(tTT) {
  const t = tTT / DAYS_PER_CENTURY;
  const Lp = 218.3164477 + (481267.88123421 + (-0.0015786 + (1 / 538841 - t / 65194000) * t) * t) * t;
  const D = 297.8501921 + (445267.1114034 + (-0.0018819 + (1 / 545868 - t / 113065000) * t) * t) * t;
  const M = 357.5291092 + (35999.0502909 + (-0.0001536 + t / 24490000) * t) * t;
  const Mp = 134.9633964 + (477198.8675055 + (0.0087414 + (1 / 69699.9 + t / 14712000) * t) * t) * t;
  const F = 93.2720950 + (483202.0175233 + (-0.0036539 + (-1 / 3526000 + t / 863310000) * t) * t) * t;
  const A1 = (119.75 + 131.849 * t) * D2R, A2 = (53.09 + 479264.290 * t) * D2R, A3 = (313.45 + 481266.484 * t) * D2R;
  const E = 1 + (-0.002516 - 0.0000074 * t) * t, EE = [1, E, E * E];
  const d = (D % 360) * D2R, m = (M % 360) * D2R, mp = (Mp % 360) * D2R, f = (F % 360) * D2R, lp = (Lp % 360) * D2R;
  let sl = 0, sr = 0, sb = 0;
  for (const q of LR) {
    const a = q[0] * d + q[1] * m + q[2] * mp + q[3] * f, e = EE[Math.abs(q[1])];
    sl += q[4] * e * Math.sin(a); sr += q[5] * e * Math.cos(a);
  }
  for (const q of LB) sb += q[4] * EE[Math.abs(q[1])] * Math.sin(q[0] * d + q[1] * m + q[2] * mp + q[3] * f);
  sl += 3958 * Math.sin(A1) + 1962 * Math.sin(lp - f) + 318 * Math.sin(A2);
  sb += -2235 * Math.sin(lp) + 382 * Math.sin(A3) + 175 * Math.sin(A1 - f) + 175 * Math.sin(A1 + f)
    + 127 * Math.sin(lp - mp) - 115 * Math.sin(lp + mp);
  const lam = lp + sl * 1e-6 * D2R, bet = sb * 1e-6 * D2R, r = 385000.56 + sr / 1000;
  // ecliptic of date -> ecliptic J2000: Meeus 21.5-21.7 from epoch T (date) over -T
  const T = t, u = -t;
  const eta = ((47.0029 - 0.03302 * T + 0.000060 * T * T) * u + (-0.03302 + 0.000598 * T) * u * u + 0.000060 * u * u * u) * AS;
  const Pi = 174.876384 * D2R + (3289.4789 * T + 0.60622 * T * T - (869.8089 + 0.50491 * T) * u + 0.03536 * u * u) * AS;
  const p = ((5029.0966 + 2.22226 * T - 0.000042 * T * T) * u + (1.11113 - 0.000042 * T) * u * u - 0.000006 * u * u * u) * AS;
  const ce = Math.cos(eta), se = Math.sin(eta), cb = Math.cos(bet), sbt = Math.sin(bet), s = Math.sin(Pi - lam);
  const A = ce * cb * s - se * sbt, B = cb * Math.cos(Pi - lam), C = ce * sbt + se * cb * s;
  const L0 = p + Pi - Math.atan2(A, B), B0 = Math.asin(C);
  return [r * Math.cos(B0) * Math.cos(L0), r * Math.cos(B0) * Math.sin(L0), r * Math.sin(B0)];
}
