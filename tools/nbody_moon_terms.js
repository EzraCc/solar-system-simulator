// nbody_moon_terms.js -- Moon force terms tried and NOT adopted in the Sol
// model, kept so tools/check_nbody_moon_options.py can re-run the choice
// (docs/fit-reports/nbody-moon.md). They plug into engine/nbody.js through
// integrate()'s `forces` option (RKF 7(8) only): f(t, x, v, out, sys) adds
// accelerations. The adopted terms (EIH, the Moon's figure, Earth's tides)
// are engine options; see engine/README.md.
//
// Units: AU, days, GM in AU^3/day^2; vectors in ecliptic J2000 (Horizons'
// frame), barycentric. Every term applies the equal and opposite reaction
// (scaled by the masses), so the total momentum is kept. `jd0`: the
// engine's t = 0 as a TDB Julian date.

import { figureAxes } from '../engine/nbody.js';

const SEC = Math.PI / (180 * 3600);
const EPS0 = 84381.448 * SEC;          // J2000 obliquity (IAU 2006)
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const idx = (sys, n) => { const k = sys.names.indexOf(n); if (k < 0) throw new Error('no body ' + n); return k; };
const rel = (arr, i, j) => [arr[3 * i] - arr[3 * j], arr[3 * i + 1] - arr[3 * j + 1], arr[3 * i + 2] - arr[3 * j + 2]];

// ---- Earth's zonal harmonics about its precessing pole
// The mean pole of date in ecliptic J2000: IAU 2006 precession in longitude
// (psi_A = 5038.481507"/cy, Capitaine et al. 2003), the obliquity held at
// J2000 (it changes -46.8"/cy; nutation, 9" over 18.6 years, left out).
// Use with Earth carrying no engine `zonal`: this applies J2..Jn itself,
// as the engine's zonal does (same formula), with the pole of date.
export function earthPole(t, jd0) {
  const psi = 5038.481507 * SEC * (t + jd0 - 2451545.0) / 36525;
  return [Math.sin(psi) * Math.sin(EPS0), Math.cos(psi) * Math.sin(EPS0), Math.cos(EPS0)];
}
export function precessingZonal({ R, J, jd0 }) {
  return (t, x, v, out, sys) => {
    const k = idx(sys, 'Earth'), gk = sys.gm[k], pole = earthPole(t, jd0), n = sys.gm.length;
    for (let i = 0; i < n; i++) {
      if (i === k) continue;
      const r = rel(x, i, k), rn = Math.hypot(...r), u = dot(r, pole) / rn;
      let P0 = 1, P1 = u, D0 = 0, D1 = 1, Rr = R / rn, fac = gk * Rr / (rn * rn), A = 0, B = 0;
      for (let m = 2; m < J.length + 2; m++) {
        const P2 = ((2 * m - 1) * u * P1 - (m - 1) * P0) / m, D2 = D0 + (2 * m - 1) * P1;
        fac *= Rr;
        const c = fac * J[m - 2];
        A += c * ((m + 1) * P2 + u * D2); B += c * D2;
        P0 = P1; P1 = P2; D0 = D1; D1 = D2;
      }
      for (let j = 0; j < 3; j++) {
        const a = A * r[j] / rn - B * pole[j];
        out[3 * i + j] += a;
        if (i < sys.nMassive) out[3 * k + j] -= sys.gm[i] / gk * a;
      }
    }
  };
}

// ---- The Moon's figure, other forms
// Spherical harmonics to degree 3 (unnormalised C_nm, S_nm; keys '20'..'33',
// C20 = -J2), pulling on Earth and the Sun and pulled back. Axes:
//   'pa'     the IAU mean-Earth axes (the engine's figureAxes, with `rot`)
//            turned to DE440's principal axes: v_PA = Rz(c) Ry(b) Rx(a) v_ME,
//            pa = [a, b, c] arcsec (Williams et al. 2008, DE421: 0.30, 78.56, 67.92);
//   'locked' X toward Earth now, Z along the orbit normal: no librations.
// Potential (body axes, lat phi, lon lam):
//   Phi = -GM_M / r sum_n (R/r)^n sum_m P_nm(sin phi) [C_nm cos m lam + S_nm sin m lam],
// gradient by central differences (step 1e-4 r).
function toPA(F, [a, b, c]) {
  const R = (ax, th) => { const C = Math.cos(th * SEC), S = Math.sin(th * SEC);
    return ax === 0 ? [[1, 0, 0], [0, C, S], [0, -S, C]] : ax === 1 ? [[C, 0, -S], [0, 1, 0], [S, 0, C]] : [[C, S, 0], [-S, C, 0], [0, 0, 1]]; };
  const mul = (A, B) => A.map((row) => [0, 1, 2].map((j) => row[0] * B[0][j] + row[1] * B[1][j] + row[2] * B[2][j]));
  return mul(mul(mul(R(2, c), R(1, b)), R(0, a)), F);
}
function figurePotential(p, R, C, S) {   // per unit GM, body axes
  const r = Math.hypot(p[0], p[1], p[2]), sp = p[2] / r, cp = Math.sqrt(Math.max(0, 1 - sp * sp)), lam = Math.atan2(p[1], p[0]);
  const P = { 20: (3 * sp * sp - 1) / 2, 21: 3 * sp * cp, 22: 3 * cp * cp,
    30: (5 * sp ** 3 - 3 * sp) / 2, 31: 1.5 * cp * (5 * sp * sp - 1), 32: 15 * sp * cp * cp, 33: 15 * cp ** 3 };
  let V = 0;
  for (const key of Object.keys(P)) {
    const n = +key[0], m = +key[1];
    V += (R / r) ** n * P[key] * ((C[key] || 0) * Math.cos(m * lam) + (S[key] || 0) * Math.sin(m * lam));
  }
  return -V / r;
}
export function moonFigure({ R, C, S, orient, rot, frame, jd0, pa = [0.30, 78.56, 67.92], bodies = ['Earth', 'Sun'] }) {
  return (t, x, v, out, sys) => {
    const m = idx(sys, 'Moon'), gm = sys.gm;
    let F;
    if (orient === 'pa') F = toPA(figureAxes({ rot, jd0, M: frame }, t), pa);
    else {
      const e = idx(sys, 'Earth'), r = rel(x, e, m), u = rel(v, e, m);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]];
      const X = r.map((q) => q / Math.hypot(...r)), Z = h.map((q) => q / Math.hypot(...h));
      F = [X, [Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0]], Z];
    }
    for (const name of bodies) {
      const b = idx(sys, name), d = rel(x, b, m), hs = 1e-4 * Math.hypot(...d);
      const body = (q) => [dot(F[0], q), dot(F[1], q), dot(F[2], q)];
      for (let j = 0; j < 3; j++) {
        const a = d.slice(), c = d.slice(); a[j] += hs; c[j] -= hs;
        const ab = -gm[m] * (figurePotential(body(a), R, C, S) - figurePotential(body(c), R, C, S)) / (2 * hs);
        out[3 * b + j] += ab; out[3 * m + j] -= gm[b] / gm[m] * ab;
      }
    }
  };
}
