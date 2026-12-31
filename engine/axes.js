// axes.js -- IAU body rotation and body-fixed axes.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 8635-8651, 8679-8717, 9725-9730.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { D2R } from './constants.js';
import { computeSatelliteOffset } from './kepler.js';

// IAU WGCCRE 2015 (Archinal et al. 2018) pole and prime meridian, without
// the small periodic terms: pole RA/Dec (deg, ICRF) at J2000, and
// W = W0 + Wdot * d (deg; d in days from J2000). flattening = 1 - polar
// radius / equatorial radius. raT, decT: the pole's drift, deg per century,
// used by gravity fields only. Mars is the 2009 report's (Archinal et al.
// 2011) straight-line form: 2015 moves 1.6 deg of its pole into a term with
// a period of 71,000 years, which can't be left out (until 0.40.0 it was). Jupiter's W is System III; its cloud
// features drift against it, so the Great Red Spot's position on the
// map is illustrative, not a prediction.
export const BODY_ROTATION = {
  Mercury: { ra: 281.0103, dec: 61.4155, W0: 329.5988, Wdot: 6.1385108, flattening: 0 },
  Venus:   { ra: 272.76,   dec: 67.16,   W0: 160.20,   Wdot: -1.4813688, flattening: 0 },
  Earth:   { ra: 0.0,      dec: 90.0,    raT: -0.641, decT: -0.557,    W0: 190.147,  Wdot: 360.9856235, flattening: 0.00335 },
  Mars:    { ra: 317.68143, dec: 52.88650, raT: -0.1061, decT: -0.0609, W0: 176.630, Wdot: 350.89198226, flattening: 0.00589 },
  Jupiter: { ra: 268.056595, dec: 64.495303, W0: 284.95, Wdot: 870.5360000, flattening: 0.06487 },
  Saturn:  { ra: 40.589,   dec: 83.537,  W0: 38.90,    Wdot: 810.7939024, flattening: 0.09796 },
  Uranus:  { ra: 257.311,  dec: -15.175, W0: 203.81,   Wdot: -501.1600928, flattening: 0.02293 },
  Neptune: { ra: 299.36,   dec: 43.46,   W0: 249.978,  Wdot: 541.1397757, flattening: 0.01708 },
  Pluto:   { ra: 132.993,  dec: -6.163,  W0: 302.695,  Wdot: 56.3625225, flattening: 0 },
};

export const OBLIQUITY_J2000 = 23.4392911 * D2R;
export const eqToEcl = (v) => [v[0],
  v[1] * Math.cos(OBLIQUITY_J2000) + v[2] * Math.sin(OBLIQUITY_J2000),
  -v[1] * Math.sin(OBLIQUITY_J2000) + v[2] * Math.cos(OBLIQUITY_J2000)];
export const vCross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const vNorm = (a) => { const m = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / m, a[1] / m, a[2] / m]; };

// Body-fixed axes [x (prime meridian), y (90 E), z (north pole)] in the
// ecliptic world frame, from the IAU model at day d.
// Simulated days per rendered frame, set by frame(). When a body would
// turn more than SPIN_HOLD_DEG between frames (Earth at 1 yr/min turns
// ~36 deg a frame), its surface strobes like a wagon wheel and the
// shading seems to spin. Its face is then held at the last angle shown,
// and it spins normally again once playback is slow enough to follow.
// v2: sphereDaysPerFrame is iauBodyAxes' third parameter (v1: a global set by frame()).
export const SPIN_HOLD_DEG = 10;
export function iauBodyAxes(rot, d, sphereDaysPerFrame = 0) {
  let Wdeg = (rot.W0 + rot.Wdot * d) % 360;
  if (Math.abs(rot.Wdot * sphereDaysPerFrame) > SPIN_HOLD_DEG && rot._heldW !== undefined) Wdeg = rot._heldW;
  else rot._heldW = Wdeg;
  const a = rot.ra * D2R, dl = rot.dec * D2R, W = Wdeg * D2R;
  const p = [Math.cos(dl) * Math.cos(a), Math.cos(dl) * Math.sin(a), Math.sin(dl)];
  const Q = [-Math.sin(a), Math.cos(a), 0]; // ascending node of the body's equator on Earth's
  const PQ = vCross(p, Q);
  const x = [0, 1, 2].map((k) => Q[k] * Math.cos(W) + PQ[k] * Math.sin(W));
  const y = vCross(p, x);
  return [eqToEcl(x), eqToEcl(y), eqToEcl(p)];
}

// A tidally locked moon: pole along its orbit normal, prime meridian
// facing its planet (the IAU definition for these moons, to within their
// small librations). relPos/relVel: moon minus planet, any units.
export function lockedMoonAxes(relPos, relVel) {
  const z = vNorm(vCross(relPos, relVel));
  const toPlanet = vNorm([-relPos[0], -relPos[1], -relPos[2]]);
  const dz = toPlanet[0] * z[0] + toPlanet[1] * z[1] + toPlanet[2] * z[2];
  const x = vNorm([toPlanet[0] - dz * z[0], toPlanet[1] - dz * z[1], toPlanet[2] - dz * z[2]]);
  return [x, vCross(z, x), z];
}

// A moon's body-fixed axes at day t (tidally locked; see lockedMoonAxes).
export function moonAxesAt(m, t) {
  const p0 = computeSatelliteOffset(m.elements, t).posAU;
  const p1 = computeSatelliteOffset(m.elements, t + 0.01).posAU;
  return lockedMoonAxes(p0, [p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]]);
}
