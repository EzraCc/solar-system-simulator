// kepler.js -- Kepler solvers, state vector <-> elements, small-body and satellite propagation.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 952-985, 1143-1279, 1281-1341, 3463-3557.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { AU_KM, D2R, DAYS_PER_CENTURY, GM_SUN_AU3_DAY2 } from './constants.js';

// Solve Kepler's equation M = E - e sin(E) for eccentric anomaly E, given
// mean anomaly M (radians) and eccentricity e. Newton-Raphson.
export function solveKepler(M, e) {
  M = ((M % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
  let E = e < 0.8 ? M : Math.PI;
  for (let iter = 0; iter < 50; iter++) {
    const dE = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
    E -= dE;
    if (Math.abs(dE) < 1e-12) break;
  }
  return E;
}

// Solve the HYPERBOLIC Kepler equation M = e sinh(H) - H for hyperbolic
// anomaly H, given mean anomaly M and eccentricity e > 1. Needed once a
// flight's own Lambert-solved or GA-derived orbit turns out to be
// genuinely hyperbolic relative to the Sun -- e.g. New Horizons after
// its Jupiter assist (e~1.03, correctly escaping the solar system) --
// which ordinary elliptical solveKepler can't represent (sqrt(1-e)
// above goes complex for e>1). Unlike M for an ellipse, hyperbolic M is
// unbounded (not periodic), so no 2π wrapping here. Newton-Raphson with
// an asymptotic seed for large |M| so it doesn't diverge on a distant
// start point (M=H is only a good seed near periapsis).
export function solveKeplerHyperbolic(M, e) {
  let H = Math.abs(M) > 1
    ? Math.sign(M) * Math.log(2 * Math.abs(M) / e + 1.8)
    : M;
  for (let iter = 0; iter < 100; iter++) {
    const dH = (e * Math.sinh(H) - H - M) / (e * Math.cosh(H) - 1);
    H -= dH;
    if (Math.abs(dH) < 1e-12) break;
  }
  return H;
}

// Converts a heliocentric position+velocity (AU, AU/day) into the
// classical orbital elements this file already knows how to propagate
// forward in time (same representation computeStateVector-family
// functions use): a, e, i, Om, w, plus the true/mean anomaly AT THE
// GIVEN STATE, so a caller can reconstruct "mean anomaly at epoch" for
// later propagation.
export function stateVectorToElements(r, v) {
  function vSub(a, b) { return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]; }
  function vScale(a, s) { return [a[0]*s, a[1]*s, a[2]*s]; }
  function vDot(a, b) { return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]; }
  function vCross(a, b) { return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]; }
  function vNorm(a) { return Math.sqrt(vDot(a, a)); }

  const rmag = vNorm(r);
  const vmag = vNorm(v);
  const h = vCross(r, v);
  const hmag = vNorm(h);
  const energy = vmag * vmag / 2 - GM_SUN_AU3_DAY2 / rmag;
  const a = -GM_SUN_AU3_DAY2 / (2 * energy);

  const eVec = vSub(vScale(vCross(v, h), 1 / GM_SUN_AU3_DAY2), vScale(r, 1 / rmag));
  const e = vNorm(eVec);

  const i = Math.acos(Math.max(-1, Math.min(1, h[2] / hmag)));

  const nodeLine = [-h[1], h[0], 0]; // cross([0,0,1], h)
  const nodeMag = vNorm(nodeLine);
  let Om;
  if (nodeMag < 1e-12) {
    Om = 0; // equatorial-ish transfer; node undefined, arbitrary reference
  } else {
    Om = Math.atan2(nodeLine[1], nodeLine[0]);
  }

  let w;
  if (nodeMag < 1e-12 || e < 1e-12) {
    w = 0;
  } else {
    const cosW = vDot(nodeLine, eVec) / (nodeMag * e);
    w = Math.acos(Math.max(-1, Math.min(1, cosW)));
    if (eVec[2] < 0) w = 2 * Math.PI - w;
  }

  let nu;
  if (e < 1e-12) {
    nu = 0;
  } else {
    const cosNu = vDot(eVec, r) / (e * rmag);
    nu = Math.acos(Math.max(-1, Math.min(1, cosNu)));
    if (e < 1) {
      // Elliptical: nu is periodic, wrap into [0, 2pi) using the
      // inbound/outbound sign (r.v < 0 means approaching periapsis).
      if (vDot(r, v) < 0) nu = 2 * Math.PI - nu;
    } else {
      // Hyperbolic: nu is bounded within (-nu_inf, +nu_inf), NOT
      // periodic -- wrapping it into [0, 2pi) the same way the
      // elliptical branch does would be physically wrong (there is no
      // "the other side" to wrap around to). Just carry the sign
      // through instead: negative while inbound, positive outbound.
      if (vDot(r, v) < 0) nu = -nu;
    }
  }

  // True anomaly -> eccentric/hyperbolic anomaly -> mean anomaly, so the
  // result can be propagated forward with the same solveKepler (e<1) or
  // solveKeplerHyperbolic (e>=1) machinery used everywhere else.
  let M;
  if (e < 1) {
    const E = 2 * Math.atan2(Math.sqrt(1 - e) * Math.sin(nu / 2), Math.sqrt(1 + e) * Math.cos(nu / 2));
    M = E - e * Math.sin(E);
  } else {
    // tanh(H/2) = sqrt((e-1)/(e+1)) * tan(nu/2)
    const H = 2 * Math.atanh(Math.sqrt((e - 1) / (e + 1)) * Math.tan(nu / 2));
    M = e * Math.sinh(H) - H;
  }

  return { a, e, i, Om, w, M };
}

// Given mean orbital elements at J2000 and centennial rates, compute the
// instantaneous element set at time t (days since J2000), then return
// heliocentric position (AU) and velocity (AU/day) in the ecliptic frame.
// v2 (engine 0.7.0, PL1): a planet whose elements carry a `_fix` hook
// (installed by planetfixes.js setPlanetFixes, from Horizons planet fixes)
// is drawn from that hook; without planet fixes this is the analytic model,
// unchanged (computeStateVectorAnalytic).
export function computeStateVector(elements, daysSinceEpoch) {
  return elements._fix ? elements._fix(daysSinceEpoch) : computeStateVectorAnalytic(elements, daysSinceEpoch);
}
export function computeStateVectorAnalytic(elements, daysSinceEpoch) {
  const T = daysSinceEpoch / DAYS_PER_CENTURY; // Julian centuries since J2000

  const a = elements.a + elements.aDot * T; // AU
  const e = elements.e + elements.eDot * T;
  const i = (elements.i + (elements.iDot / 3600) * T) * D2R;
  const Om = (elements.Om + (elements.OmDot / 3600) * T) * D2R;
  const varpi = (elements.varpi + (elements.varpiDot / 3600) * T) * D2R;
  const L = (elements.L + (elements.LDot / 3600) * T) * D2R;

  const w = varpi - Om;       // argument of perihelion
  const M = L - varpi;        // mean anomaly (rad), will be normalized in solveKepler

  const E = solveKepler(M, e); // eccentric anomaly

  // True anomaly
  const nu = 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2));

  // Distance from focus
  const r = a * (1 - e * Math.cos(E));

  // Position in orbital plane (perifocal coords)
  const xOrb = r * Math.cos(nu);
  const yOrb = r * Math.sin(nu);

  // Mean motion (rad/day) and speed in perifocal frame via vis-viva-consistent
  // derivative of Kepler's equation:
  const n = Math.sqrt(GM_SUN_AU3_DAY2 / (a * a * a)); // rad/day
  const Edot = n / (1 - e * Math.cos(E));
  const xOrbDot = -a * Math.sin(E) * Edot;
  const yOrbDot = a * Math.sqrt(1 - e * e) * Math.cos(E) * Edot;

  // Rotate perifocal -> ecliptic using standard 3-1-3 rotation (w, i, Om)
  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);

  function rotate(x, y) {
    // Rz(Om) * Rx(i) * Rz(w) applied to (x,y,0)
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    const X = xi * cosOm - yi * sinOm;
    const Y = xi * sinOm + yi * cosOm;
    const Z = zi;
    return [X, Y, Z];
  }

  const pos = rotate(xOrb, yOrb);
  const vel = rotate(xOrbDot, yOrbDot);

  return { pos, vel, a, e, i, Om, w, M, nu, r };
}

// Same shape and math as computeStateVector, for a SMALL_BODIES entry --
// asteroids/comets carry a single osculating epoch (see the SMALL_BODIES
// comment above) instead of the planets' mean-elements-plus-centennial-
// rates, so there's no T/DAYS_PER_CENTURY correction step here. Returns
// the identical { pos, vel, a, e, i, Om, w, M, nu, r } shape so a small
// body's bodies[] record, and its locked panel, are built exactly the
// same way any other heliocentric body's already are.
export function computeSmallBodyState(elements, t) {
  return elements._fix ? elements._fix(t) : computeSmallBodyStateAnalytic(elements, t); // v2 (PL1): Pluto's fixes
}
export function computeSmallBodyStateAnalytic(elements, t) {
  const a = elements.a, e = elements.e;
  const i = elements.iDeg * D2R, Om = elements.OmDeg * D2R, w = elements.wDeg * D2R;
  let nu, r, xOrbDot, yOrbDot, M;
  if (e < 1) {
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / (a * a * a)); // rad/day
    M = (elements.M0Deg * D2R) + n * (t - elements.epochDays);
    const E = solveKepler(M, e);
    nu = 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2));
    r = a * (1 - e * Math.cos(E));
    const Edot = n / (1 - e * Math.cos(E));
    xOrbDot = -a * Math.sin(E) * Edot;
    yOrbDot = a * Math.sqrt(1 - e * e) * Math.cos(E) * Edot;
  } else {
    // Hyperbolic (e>=1, a<0 by convention -- see stateVectorToElements /
    // computeFlightPosition's own hyperbolic branch, which this mirrors
    // for position). Used by long-period comets like the three Ulysses
    // flew through the tail of (SMALL_BODIES.hyakutake/mcnaught_hartley/
    // mcnaught) -- unlike computeFlightPosition, this function also needs
    // velocity (for the locked-panel speed readout), computed via the
    // branch-agnostic p=a(1-e^2)/h relations rather than re-deriving a
    // hyperbolic-anomaly-based xOrbDot/yOrbDot analogous to the E-based
    // ones above (p stays positive for e>=1 since (1-e^2) flips sign the
    // same way a<0 does -- simpler and less sign-error-prone here).
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / (-a * -a * -a)); // rad/day
    M = (elements.M0Deg * D2R) + n * (t - elements.epochDays);
    const H = solveKeplerHyperbolic(M, e);
    nu = 2 * Math.atan2(Math.sqrt(e + 1) * Math.sinh(H / 2), Math.sqrt(e - 1) * Math.cosh(H / 2));
    r = a * (1 - e * Math.cosh(H));
    const p = a * (1 - e * e);
    const h = Math.sqrt(GM_SUN_AU3_DAY2 * p);
    const rDot = (h * e * Math.sin(nu)) / p;
    const nuDot = h / (r * r);
    xOrbDot = rDot * Math.cos(nu) - r * Math.sin(nu) * nuDot;
    yOrbDot = rDot * Math.sin(nu) + r * Math.cos(nu) * nuDot;
  }
  const xOrb = r * Math.cos(nu);
  const yOrb = r * Math.sin(nu);

  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);
  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    return [xi * cosOm - yi * sinOm, xi * sinOm + yi * cosOm, zi];
  }
  const pos = rotate(xOrb, yOrb);
  const vel = rotate(xOrbDot, yOrbDot);
  return { pos, vel, a, e, i, Om, w, M, nu, r };
}

// Generic satellite position relative to its primary: returns the
// satellite's offset FROM ITS PRIMARY (not an absolute position), in AU,
// plus its own local orbital elements for display. Used for the Moon
// (relative to Earth) and for Phobos/Deimos (relative to Mars). Distinct
// from computeStateVector because these bodies' primary is a planet, not
// the Sun, and because in the Moon's case its node/perigee precess fast
// enough (node 18.6 yr, perigee 8.85 yr) to model explicitly. nodalPeriodDays and
// apsidalPeriodDays are optional; if omitted, Om and w are held fixed at
// their epoch values (used for Phobos/Deimos, where the real precession
// wobble is negligible at this orbital scale -- see comment above their
// element definitions).
// Orthonormal basis (ecliptic J2000 components) of a frame whose z axis is
// the given pole and whose x axis is the pole's equator's ascending node
// on the ecliptic -- the same construction tools/fit_moon_elements.py --pole
// uses. Cached on the elements object.
export function refPoleBasis(elements) {
  if (elements._refBasis) return elements._refBasis;
  const [raDeg, decDeg] = elements.refPoleRaDec;
  const ra = raDeg * D2R, dec = decDeg * D2R, eps = 23.4392911 * D2R;
  const xq = Math.cos(dec) * Math.cos(ra), yq = Math.cos(dec) * Math.sin(ra), zq = Math.sin(dec);
  const p = [xq, yq * Math.cos(eps) + zq * Math.sin(eps), -yq * Math.sin(eps) + zq * Math.cos(eps)];
  const xn = Math.hypot(p[0], p[1]);
  const X = [-p[1] / xn, p[0] / xn, 0];           // z_ecl x p, normalized
  const Y = [p[1] * X[2] - p[2] * X[1], p[2] * X[0] - p[0] * X[2], p[0] * X[1] - p[1] * X[0]];
  return (elements._refBasis = [X, Y, p]);
}

// v2 (engine 0.8.0, PL1c): a moon whose elements carry a `_fix` hook
// (moonfixes.js: Horizons-fitted corrections, loaded by system and
// decade) returns that instead; the model itself stays exported as
// computeSatelliteOffsetAnalytic.
export function computeSatelliteOffset(elements, daysSinceEpoch) {
  return elements._fix ? elements._fix(daysSinceEpoch) : computeSatelliteOffsetAnalytic(elements, daysSinceEpoch);
}
export function computeSatelliteOffsetAnalytic(elements, daysSinceEpoch) {
  const a = elements.aKm;
  const e = elements.e;
  const i = elements.iDeg * D2R;

  const Om = elements.nodalPeriodDays
    ? (elements.OmDeg0 - 360 * (daysSinceEpoch / elements.nodalPeriodDays)) * D2R
    : elements.OmDeg0 * D2R;
  const w = elements.apsidalPeriodDays
    ? (elements.wDeg0 + 360 * (daysSinceEpoch / elements.apsidalPeriodDays)) * D2R
    : elements.wDeg0 * D2R;

  const n = 2 * Math.PI / (elements.periodAnomalisticDays || elements.periodSiderealDays); // mean-anomaly rate, rad/day (fitted moons' periodSiderealDays is already their M rate)
  const M = (elements.M0Deg * D2R) + n * daysSinceEpoch;

  const E = solveKepler(M, e);
  const nu = 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2));
  const r = a * (1 - e * Math.cos(E)); // km

  const xOrb = r * Math.cos(nu);
  const yOrb = r * Math.sin(nu);

  const Edot = n / (1 - e * Math.cos(E));
  const xOrbDot = -a * Math.sin(E) * Edot;
  const yOrbDot = a * Math.sqrt(1 - e * e) * Math.cos(E) * Edot;

  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);

  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    const X = xi * cosOm - yi * sinOm;
    const Y = xi * sinOm + yi * cosOm;
    const Z = zi;
    return [X, Y, Z];
  }

  let posKm = rotate(xOrb, yOrb);
  let velKmDay = rotate(xOrbDot, yOrbDot);
  // Elements measured from a planet's equator (refPoleRaDec: the pole's
  // ICRF RA/Dec) instead of the ecliptic: a moon whose orbit precesses
  // about its planet's equator (Phobos, Deimos, Tethys) only has a linear
  // node rate in that frame. Rotate the result back to ecliptic J2000.
  let iOut = i;
  if (elements.refPoleRaDec) {
    const B = refPoleBasis(elements);
    const toEcl = (v) => [0, 1, 2].map((k) => B[0][k] * v[0] + B[1][k] * v[1] + B[2][k] * v[2]);
    posKm = toEcl(posKm);
    velKmDay = toEcl(velKmDay);
    // Callers read `i` as inclination to the ecliptic (locked panel).
    const [p0, p1, p2] = posKm, [v0, v1, v2] = velKmDay;
    const hx = p1 * v2 - p2 * v1, hy = p2 * v0 - p0 * v2, hz = p0 * v1 - p1 * v0;
    iOut = Math.acos(hz / Math.hypot(hx, hy, hz));
  }

  // Convert to AU / (AU/day) so it composes directly with the primary's
  // already-AU-scale heliocentric position and velocity.
  const posAU = posKm.map((v) => v / AU_KM);
  const velAU = velKmDay.map((v) => v / AU_KM);

  return { posAU, velAU, rKm: r, a, e, i: iOut, Om, w, M, nu };
}
