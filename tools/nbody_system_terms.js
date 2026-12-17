// nbody_system_terms.js -- force terms for the planet-moon system checks
// (tools/check_nbody_systems.py): terms JPL's satellite ephemerides model
// (JUP365, SAT441, URA184, NEP098, PLU060, MAR099; constants from their
// NAIF .cmt headers) that engine/nbody.js has no option for. Trials only:
// they plug into integrate()'s `forces` (RKF 7(8)), f(t, x, v, out, sys).
//
// Units: AU, days, GM in AU^3/day^2; ecliptic J2000. Every term applies
// the equal and opposite reaction, so the total momentum is kept.
// `jd0`: the engine's t = 0 as a TDB Julian date.

const D2R = Math.PI / 180;
const EPS0 = 84381.448 / 3600 * D2R;   // J2000 obliquity (Horizons' ecliptic)
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const idx = (sys, n) => { const k = sys.names.indexOf(n); if (k < 0) throw new Error('no body ' + n); return k; };
const rel = (arr, i, j) => [arr[3 * i] - arr[3 * j], arr[3 * i + 1] - arr[3 * j + 1], arr[3 * i + 2] - arr[3 * j + 2]];

// ---- the planet's pole, as the satellite ephemerides give it
// RA = ZACPL + DACPL T + sum RA_AMPL sin(FAZE + FREQ T), Dec = ZDEPL + DDEPL T
// + sum DE_AMPL cos(...), T in Julian centuries from POLTIM (deg, deg/cy);
// the same form as the IAU WGCCRE models. ICRF unit vector, then ecliptic.
export function poleAt(P, jdTdb) {
  const T = (jdTdb - P.poltim) / 36525;
  let ra = P.ra0 + P.dra * T, de = P.de0 + P.dde * T;
  for (const k of P.terms || []) {
    const a = (k.faze + k.freq * T) * D2R;
    ra += k.ra * Math.sin(a); de += k.de * Math.cos(a);
  }
  const c = Math.cos(de * D2R), q = [c * Math.cos(ra * D2R), c * Math.sin(ra * D2R), Math.sin(de * D2R)];
  return [q[0], Math.cos(EPS0) * q[1] + Math.sin(EPS0) * q[2], -Math.sin(EPS0) * q[1] + Math.cos(EPS0) * q[2]];
}

// ---- the planet's zonal harmonics about its moving pole
// Use with the planet carrying no engine `zonal`: the same formula as the
// engine's zonal (Legendre recurrences), with the pole of date.
export function movingZonal({ planet, R, J, pole, jd0 }) {
  return (t, x, v, out, sys) => {
    const k = idx(sys, planet), gk = sys.gm[k], p = poleAt(pole, t + jd0), n = sys.gm.length;
    for (let i = 0; i < n; i++) {
      if (i === k) continue;
      const r = rel(x, i, k), rn = Math.hypot(r[0], r[1], r[2]);
      if (rn > 0.05) continue;   // the Sun and the other planets: J's pull is nil there (and DE440 has it already)
      const u = dot(r, p) / rn;
      let P0 = 1, P1 = u, D0 = 0, D1 = 1, Rr = R / rn, fac = gk * Rr / (rn * rn), A = 0, B = 0;
      for (let m = 2; m < J.length + 2; m++) {
        const P2 = ((2 * m - 1) * u * P1 - (m - 1) * P0) / m, D2 = D0 + (2 * m - 1) * P1;
        fac *= Rr;
        const c = fac * J[m - 2];
        A += c * ((m + 1) * P2 + u * D2); B += c * D2;
        P0 = P1; P1 = P2; D0 = D1; D1 = D2;
      }
      for (let j = 0; j < 3; j++) {
        const a = A * r[j] / rn - B * p[j];
        out[3 * i + j] += a;
        if (i < sys.nMassive) out[3 * k + j] -= sys.gm[i] / gk * a;
      }
    }
  };
}

// ---- a synchronous moon's figure (J2, C22), long axis locked on the planet
// Body axes: X toward the planet, Z along the orbit normal (no librations,
// as a first form). Degree-2 potential per unit GM_moon in body axes:
//   Phi = -(R^2 / r^3) [ -J2 (3 z^2/r^2 - 1)/2 + 3 C22 (x^2 - y^2)/r^2 ],
// gradient analytic. Pulls on every massive body within 0.05 AU (the
// planet and the other moons) and takes the reaction.
export function lockedFigure({ moon, planet, R, J2, C22 }) {
  return (t, x, v, out, sys) => {
    const m = idx(sys, moon), pl = idx(sys, planet), gm = sys.gm;
    const r0 = rel(x, pl, m), u0 = rel(v, pl, m);
    const h = [r0[1] * u0[2] - r0[2] * u0[1], r0[2] * u0[0] - r0[0] * u0[2], r0[0] * u0[1] - r0[1] * u0[0]];
    const X = r0.map((q) => q / Math.hypot(...r0)), Z = h.map((q) => q / Math.hypot(...h));
    const Y = [Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0]];
    for (let b = 0; b < sys.nMassive; b++) {
      if (b === m) continue;
      const d = rel(x, b, m), dn = Math.hypot(d[0], d[1], d[2]);
      if (dn > 0.05) continue;
      const px = dot(X, d), py = dot(Y, d), pz = dot(Z, d), r2 = dn * dn, r5 = r2 * r2 * dn, r7 = r5 * r2;
      // V = -GM R^2 [ -J2 (3 z^2 - r^2) / (2 r^5) + 3 C22 (x^2 - y^2) / r^5 ]; a = -grad V
      const R2 = R * R, g = gm[m] * R2;
      const s = -J2 * (3 * pz * pz - r2) / 2 + 3 * C22 * (px * px - py * py);  // V = -g s / r^5
      const ds = [-J2 * (-px) + 6 * C22 * px, -J2 * (-py) - 6 * C22 * py, -J2 * (2 * pz)];
      // grad(s / r^5) = ds / r^5 - 5 s p / r^7 ; a = +g grad(s / r^5)
      const ab = [0, 1, 2].map((j) => g * (ds[j] / r5 - 5 * s * [px, py, pz][j] / r7));
      for (let j = 0; j < 3; j++) {
        const aj = ab[0] * X[j] + ab[1] * Y[j] + ab[2] * Z[j];
        out[3 * b + j] += aj; out[3 * m + j] -= gm[b] / gm[m] * aj;
      }
    }
  };
}

// ---- tidal dissipation: each moon's tide on the planet, lagging by Δt
// Mignard (1979, 1980) constant time lag, the delayed part only (use with
// the engine's zero-lag `tides` for the static part). For moon j with
// time lag dt (days), r = moon - planet, v = its velocity relative to the
// planet, w the planet's spin vector (rad/day):
//   a_j = -(3 k2 GM_j R^5 / r^10) dt [ 2 r (r.v) + r^2 (r x w + v) ],
// the planet takes the reaction (-GM_j/GM_p a_j). A moon outside the
// synchronous orbit is pushed forward along its path and slowly moves out.
// The ephemerides' per-moon lags (SAT441 601LAG..606LAG, seconds: Jacobson
// 2022 Table 10) enter here.
export function tidalLag({ planet, k2, R, pole, spin, lags }) {
  return (t, x, v, out, sys) => {
    const p = idx(sys, planet), gp = sys.gm[p];
    const w = pole.map((q) => q * spin);
    for (const [moon, dt] of Object.entries(lags)) {
      const j = idx(sys, moon), gj = sys.gm[j];
      const r = rel(x, j, p), u = rel(v, j, p), r2 = dot(r, r), rv = dot(r, u);
      const rw = [r[1] * w[2] - r[2] * w[1], r[2] * w[0] - r[0] * w[2], r[0] * w[1] - r[1] * w[0]];
      const c = -3 * k2 * gj * R ** 5 / (r2 ** 5) * dt;
      for (let q = 0; q < 3; q++) {
        const a = c * (2 * r[q] * rv + r2 * (rw[q] + u[q]));
        out[3 * j + q] += a; out[3 * p + q] -= gj / gp * a;
      }
    }
  };
}

// ---- a planet's tesseral field, turning with the planet
// The m >= 1 harmonics (C_nm, S_nm, unnormalised, no Condon-Shortley
// phase) in the planet's body-fixed axes; use with a zonal term for m = 0.
//   Phi = -(GM/r) sum_n sum_m (R/r)^n P_nm(sin lat) [C_nm cos m lon + S_nm sin m lon]
// Body axes from the IAU-style rotation in the ephemeris header: pole
// (RA0 + dRA T, Dec0 + dDec T), node at RA + 90 deg, prime meridian
// W = W0 + Wd d (deg; T centuries, d days from J2000 TDB). Gradient by
// central differences (step 1e-5 r). Pulls on every massive body within
// 0.05 AU (the moons) and takes the reaction.
// Why: Mars's field to degree 6 (MAR099 header; Konopliv et al. 2011)
// shakes Phobos at 2.8 Mars radii; without it Phobos drifts ~10 km/day.
function legendre(nmax, x) {   // P[n][m], unnormalised, no Condon-Shortley phase
  const P = [], s = Math.sqrt(Math.max(0, 1 - x * x));
  for (let n = 0; n <= nmax; n++) P.push(new Array(nmax + 1).fill(0));
  P[0][0] = 1;
  for (let m = 1; m <= nmax; m++) P[m][m] = P[m - 1][m - 1] * (2 * m - 1) * s;
  for (let m = 0; m < nmax; m++) P[m + 1][m] = x * (2 * m + 1) * P[m][m];
  for (let m = 0; m <= nmax; m++) for (let n = m + 2; n <= nmax; n++) P[n][m] = ((2 * n - 1) * x * P[n - 1][m] - (n + m - 1) * P[n - 2][m]) / (n - m);
  return P;
}
export function bodyAxes(rot, jdTdb) {   // rows X, Y, Z of the body frame, ecliptic J2000
  const d = jdTdb - 2451545.0, T = d / 36525;
  const ra = (rot.ra0 + rot.dra * T) * D2R, de = (rot.de0 + rot.dde * T) * D2R, W = (rot.W0 + rot.Wd * d) * D2R;
  const Z = [Math.cos(de) * Math.cos(ra), Math.cos(de) * Math.sin(ra), Math.sin(de)];
  const N = [-Math.sin(ra), Math.cos(ra), 0];
  const Y0 = [Z[1] * N[2] - Z[2] * N[1], Z[2] * N[0] - Z[0] * N[2], Z[0] * N[1] - Z[1] * N[0]];
  const X = [0, 1, 2].map((j) => Math.cos(W) * N[j] + Math.sin(W) * Y0[j]);
  const Y = [Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0]];
  const ecl = (q) => [q[0], Math.cos(EPS0) * q[1] + Math.sin(EPS0) * q[2], -Math.sin(EPS0) * q[1] + Math.cos(EPS0) * q[2]];
  return [ecl(X), ecl(Y), ecl(Z)];
}
export function tesseralField({ planet, R, terms, rot, jd0 }) {   // terms: [[n, m, C, S], ...]
  const nmax = Math.max(...terms.map((q) => q[0]));
  const pot = (p) => {   // per unit GM, body frame
    const r = Math.hypot(p[0], p[1], p[2]), P = legendre(nmax, p[2] / r), lam = Math.atan2(p[1], p[0]);
    let V = 0;
    for (const [n, m, C, S] of terms) V += (R / r) ** n * P[n][m] * (C * Math.cos(m * lam) + S * Math.sin(m * lam));
    return -V / r;
  };
  return (t, x, v, out, sys) => {
    const k = idx(sys, planet), gk = sys.gm[k], A = bodyAxes(rot, t + jd0);
    for (let i = 0; i < sys.nMassive; i++) {
      if (i === k) continue;
      const r = rel(x, i, k), rn = Math.hypot(r[0], r[1], r[2]);
      if (rn > 0.05) continue;
      const pb = [dot(A[0], r), dot(A[1], r), dot(A[2], r)], hs = 1e-5 * rn, g = [0, 0, 0];
      for (let j = 0; j < 3; j++) {
        const a = pb.slice(), b = pb.slice(); a[j] += hs; b[j] -= hs;
        g[j] = -gk * (pot(a) - pot(b)) / (2 * hs);
      }
      for (let j = 0; j < 3; j++) {
        const aj = g[0] * A[0][j] + g[1] * A[1][j] + g[2] * A[2][j];
        out[3 * i + j] += aj; out[3 * k + j] -= sys.gm[i] / gk * aj;
      }
    }
  };
}
