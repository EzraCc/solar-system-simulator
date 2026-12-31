// velocity.js -- a craft's heliocentric velocity at any date, from the same
// elements computeMultiLegPosition / flightPositionAt use for its
// position. New in v2 (engine 0.4.0, P4a): v1 differentiated per leg type
// in its readouts and hodograph; this is the one entry point.
//
// The dispatch below mirrors computeMultiLegPosition (multileg.js) branch
// for branch -- keep the two in step.

import { getRaw } from './registry.js';
import { AU_KM, GM_SUN_AU3_DAY2, SEC_PER_DAY } from './constants.js';
import { computeStateVector, computeSmallBodyState, computeSatelliteOffset, computeSatelliteOffsetAnalytic } from './kepler.js';
import { PLANET_ELEMENTS, PLANET_META, SMALL_BODIES, MOON_ELEMENTS } from './bodies.js';
import {
  computeGeocentricOffsetVelocityKmDay, geocentricLegElements, getLegBoundaries, getSolvedFlight,
  isMultiLeg, lastContactDays, coastAfterPath, pathPending, flightPositionAt, pastSolView,
} from './flights.js';
import { getSolvedLeg } from './multileg.js';
import { coastsReady, nbodyLegState, readyNbodyLeg } from './coastlegs.js';
import { computeFlightVelocity, getGAChain } from './gravityAssist.js';
import { getSolvedPlanetocentricLeg } from './planetocentric.js';

const KMS_PER_AU_DAY = AU_KM / SEC_PER_DAY;

// A planet's velocity as the rate of change of computeStateVector's
// position. computeStateVector's own vel is the two-body velocity of the
// instantaneous elements (Kepler mean motion sqrt(GM/a^3)), but the
// position moves with JPL's fitted rates of all six elements (mean
// longitude at LDot, perihelion, node, e, i, a drifting): the two differ
// by up to ~6e-4 (Jupiter, Saturn). A central difference over +-0.01 day
// of the position (truncation error ~(n h)^2 / 6 < 1e-9 relative even for
// Mercury) gives the derivative of what's drawn.
const PLANET_DT = 0.01;
export function planetVelocityAtDays(name, t) {
  const el = PLANET_ELEMENTS[name];
  const a = computeStateVector(el, t - PLANET_DT).pos, b = computeStateVector(el, t + PLANET_DT).pos;
  return [0, 1, 2].map((j) => (b[j] - a[j]) / (2 * PLANET_DT));
}

// Kepler velocity of engine elements (AU/day). computeFlightVelocity's
// hyperbolic branch has the perifocal y-rate's sign flipped: its position
// twin gives y = -a sqrt(e^2-1) sinh H (a < 0), so ydot = -a sqrt(e^2-1)
// cosh H Hdot, not +. It's left as it is there because the
// gravity-assist chain uses it and v1 parity depends on that; here the
// hyperbolic case is computed correctly. Elliptic orbits use it as is.
export function keplerVelocity(el, t) {
  // computeFlightVelocity handles both branches since engine 0.5.0 (its
  // hyperbolic sign fix); kept as the named export.
  return computeFlightVelocity(el, t);
}

// Heliocentric velocity (AU/day) of a body key as getBodyPositionAtDays
// reads it. A Lagrange point's velocity is the exact point's (planet
// velocity carried through getLagrangePositions' geometry); the position
// itself comes from getCachedLagrange, which holds once per day, so its
// day-to-day steps aren't motion. A fixedPos waypoint doesn't move.
export function bodyVelocityAtDays(bodyKey, t) {
  if (bodyKey && typeof bodyKey === 'object' && bodyKey.fixedPos) return [0, 0, 0];
  if (bodyKey === 'Sun' || bodyKey === 'Sol') return [0, 0, 0];
  if (bodyKey === 'Moon') { const e = planetVelocityAtDays('Earth', t), m = computeSatelliteOffsetAnalytic(MOON_ELEMENTS, t).velAU; /* the model, as computeMoonStateAtDays */ return [0, 1, 2].map((j) => e[j] + m[j]); }
  const lp = typeof bodyKey === 'string' && bodyKey.match(/^([A-Za-z]+)_(L[1245])$/);
  if (lp) {
    const p = computeStateVector(PLANET_ELEMENTS[lp[1]], t).pos, v = planetVelocityAtDays(lp[1], t);
    if (lp[2] === 'L4' || lp[2] === 'L5') { // p rotated +-60 deg about ecliptic z
      const th = (lp[2] === 'L4' ? 60 : -60) * Math.PI / 180, c = Math.cos(th), s = Math.sin(th);
      return [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]];
    }
    // L1/L2 = p -+ h p/|p|, h constant: d(p/|p|)/dt = (v - u (u.v)) / |p|.
    const h = PLANET_META[lp[1]].hillRadiusAU, sign = lp[2] === 'L1' ? -1 : 1;
    const r = Math.hypot(p[0], p[1], p[2]), u = p.map((x) => x / r);
    const uv = u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
    return [0, 1, 2].map((j) => v[j] + sign * h * (v[j] - u[j] * uv) / r);
  }
  if (SMALL_BODIES[bodyKey]) return computeSmallBodyState(SMALL_BODIES[bodyKey].elements, t).vel;
  return planetVelocityAtDays(bodyKey, t);
}

function primaryVel(primary, t) {
  return primary === 'Pluto' ? computeSmallBodyState(SMALL_BODIES.pluto.elements, t).vel
    : planetVelocityAtDays(primary, t);
}
const plusKmDay = (vAU, kmDay) => [0, 1, 2].map((j) => vAU[j] + kmDay[j] / AU_KM);

// Multi-leg dispatch, as computeMultiLegPosition.
function multiLegVelocity(key, t) {
  const lc = lastContactDays(key);
  if (lc !== null && t > lc + 1e-6) return null;
  const coast = coastAfterPath(key);
  if (coast && t > coast.tStart) return keplerVelocity(coast.elements, t);
  const boundaries = getLegBoundaries(key);
  const rawLegs = getRaw(key).legs;
  const hasGA = rawLegs.some((l) => l.type === 'gravity_assist');
  for (const b of boundaries) {
    if (t < b.dDays || t > b.aDays) continue;
    if (b.type === 'lambert') {
      if (rawLegs[b.index].model === 'nbody') { // engine 0.18.0
        const solved = readyNbodyLeg(key, b.index);
        return solved && nbodyLegState(solved, t).vel;
      }
      if (hasGA) {
        if (!coastsReady(key)) return null;
        const seg = getGAChain(key).find((s) => s.legIndex === b.index);
        if (seg) return keplerVelocity(seg.elements, t);
      }
      return keplerVelocity(getSolvedLeg(key, b.index).elements, t);
    }
    if (b.type === 'geocentric_orbit') {
      const leg = rawLegs[b.index], P = leg.primaryBody || 'Earth', m = PLANET_META[P];
      const gm = m.gmKm3S2 * SEC_PER_DAY * SEC_PER_DAY;
      return plusKmDay(primaryVel(P, t), computeGeocentricOffsetVelocityKmDay(geocentricLegElements(leg, m.radiusKm), t, gm));
    }
    if (b.type === 'planetocentric') {
      const solved = getSolvedPlanetocentricLeg(key, b.index);
      return plusKmDay(primaryVel(solved.primary, t), keplerVelocity(solved.elements, t).map((v) => v * solved.unitKm));
    }
    if (b.type === 'planet_stay') return primaryVel(b.primary, t); // at the primary's centre until tier 2 loads
    if (b.type === 'loiter' && b.dDays !== null) return bodyVelocityAtDays(b.location, t);
  }
  const lam = boundaries.filter((b) => b.type === 'lambert');
  if (t < lam[0].dDays) return bodyVelocityAtDays(rawLegs[lam[0].index].fromBody, t);
  let last = lam[0];
  for (const b of lam) if (b.aDays <= t) last = b;
  return bodyVelocityAtDays(rawLegs[last.index].toBody, t);
}

// Heliocentric velocity of a craft at day t: { au: [AU/day], kms: [km/s],
// speedKms }, or null where flightPositionAt is null (not loaded, after
// last contact).
export function getCraftVelocity(key, t) {
  const raw = getRaw(key);
  if (!raw || pathPending(raw)) return null;
  // v2 (F21): past the Sol-view cutoff, the heliosphere path's own motion:
  // a central difference over +-1 day (the path is linear between its
  // 60-day points, so this is that segment's velocity).
  if (pastSolView(raw, key, t)) {
    const p0 = flightPositionAt(key, t);
    if (!p0) return null;
    const a = flightPositionAt(key, t - 1), b = flightPositionAt(key, t + 1);
    const dt = (a ? 1 : 0) + (b ? 1 : 0);
    if (!dt) return null;
    const lo = a || p0, hi = b || p0;
    const au = [0, 1, 2].map((j) => (hi[j] - lo[j]) / dt), kms = au.map((x) => x * KMS_PER_AU_DAY);
    return { au, kms, speedKms: Math.hypot(kms[0], kms[1], kms[2]) };
  }
  const v = isMultiLeg(raw) ? multiLegVelocity(key, t) : keplerVelocity(getSolvedFlight(key).elements, t);
  if (!v) return null;
  const kms = v.map((x) => x * KMS_PER_AU_DAY);
  return { au: v, kms, speedKms: Math.hypot(kms[0], kms[1], kms[2]) };
}

// { pos: [AU], vel: getCraftVelocity(...) } at day t, or null.
export function getCraftState(key, t) {
  const pos = flightPositionAt(key, t);
  if (!pos) return null;
  const vel = getCraftVelocity(key, t);
  return vel ? { pos, vel } : null;
}
