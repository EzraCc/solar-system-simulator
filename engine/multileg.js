// multileg.js -- body positions by key, per-leg Lambert solve, multi-leg position.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 2120-2197, 2971-3046.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw } from './registry.js';
import { AU_KM, SEC_PER_DAY } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { computeSmallBodyState, computeStateVector, stateVectorToElements } from './kepler.js';
import { solveLambertUniversal } from './lambert.js';
import { PLANET_ELEMENTS, PLANET_META, SMALL_BODIES, computeMoonStateAtDays } from './bodies.js';
import { _solvedLegCache, coastAfterPath, computeFlightPosition, computeGeocentricOffsetKm, geocentricLegElements, getLegBoundaries, lastContactDays, pathPending } from './flights.js';
import { getCachedLagrange } from './lagrange.js';
import { getSolvedPlanetocentricLeg, planetocentricOffsetKm, systemPrimary } from './planetocentric.js';
import { getGAChain } from './gravityAssist.js';
import { coastsReady, nbodyLegState, readyNbodyLeg } from './coastlegs.js';

/* =========================================================================
   MULTI-LEG FLIGHT SOLVER AND POSITION HELPERS
========================================================================= */

// Resolve any body key to its heliocentric position at a given epoch.
// Handles: planet names ("Earth"), Lagrange point refs ("Earth_L2"),
// and "Sun" (origin).  Used by getSolvedLeg and computeMultiLegPosition.
export function getBodyPositionAtDays(bodyKey, t) {
  // A lambert leg endpoint is usually a named body, but can instead be a
  // fixed heliocentric AU coordinate ({ fixedPos: [x,y,z] }) recorded
  // from real spacecraft ephemeris (JPL Horizons) at that leg boundary's
  // specific date -- used to split an otherwise-unconstrained two-point
  // Lambert solve through a real intermediate waypoint, for a leg where
  // the endpoints alone produce a wildly wrong orbit shape (see
  // BepiColombo's leg 0 comment in its flight JSON). Not tied to any
  // moving body, so it doesn't depend on t at all -- t is only accepted
  // here to keep this function's call signature uniform for every caller.
  if (bodyKey && typeof bodyKey === 'object' && bodyKey.fixedPos) return bodyKey.fixedPos;
  if (bodyKey === 'Sun' || bodyKey === 'Sol') return [0, 0, 0];
  if (bodyKey === 'Moon') return computeMoonStateAtDays(t).pos;
  const lpMatch = bodyKey.match(/^([A-Za-z]+)_(L[1245])$/);
  if (lpMatch) {
    const planetName = lpMatch[1];
    const lpName     = lpMatch[2];
    const planetPos  = computeStateVector(PLANET_ELEMENTS[planetName], t).pos;
    return getCachedLagrange(planetName, planetPos, t)[lpName];
  }
  if (SMALL_BODIES[bodyKey]) {
    return computeSmallBodyState(SMALL_BODIES[bodyKey].elements, t).pos;
  }
  return computeStateVector(PLANET_ELEMENTS[bodyKey], t).pos;
}

// Solve a single lambert leg within a multi-leg flight.  Same Lambert
// machinery as getSolvedFlight, applied per-leg.  Lazy + memoized via
// _solvedLegCache so only the currently-visible leg is solved on first
// encounter, not the whole chain at once.
export function getSolvedLeg(flightKey, legIndex) {
  const cacheKey = flightKey + ':' + legIndex;
  if (_solvedLegCache[cacheKey]) return _solvedLegCache[cacheKey];

  const raw = getRaw(flightKey);
  const leg = raw.legs[legIndex];
  if (leg.type !== 'lambert') {
    throw new Error('getSolvedLeg: leg ' + legIndex + ' of "' + flightKey +
                    '" is type "' + leg.type + '", not lambert');
  }

  const departDays  = daysSinceJ2000(parseFlightDate(leg.departDate));
  const arrivalDays = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
  const tofDays     = arrivalDays - departDays;

  const r1 = getBodyPositionAtDays(leg.fromBody, departDays);
  const r2 = getBodyPositionAtDays(leg.toBody,   arrivalDays);

  const r1mag    = Math.hypot(r1[0], r1[1], r1[2]);
  const r2mag    = Math.hypot(r2[0], r2[1], r2[2]);
  const cosTheta = (r1[0]*r2[0] + r1[1]*r2[1] + r1[2]*r2[2]) / (r1mag * r2mag);
  const rawDeg   = Math.acos(Math.max(-1, Math.min(1, cosTheta))) * 180 / Math.PI;
  const crossZ   = r1[0]*r2[1] - r1[1]*r2[0];
  const sweepDeg = crossZ < 0 ? 360 - rawDeg : rawDeg;
  const shortWay = sweepDeg < 180;

  const lambert  = solveLambertUniversal(r1, r2, tofDays, shortWay);
  const elements = stateVectorToElements(r1, lambert.v1);

  const solved = {
    name: raw.name, legIndex,
    launchDays: departDays, arrivalDays, tofDays, sweepDeg,
    elements: {
      a: elements.a, e: elements.e, i: elements.i,
      Om: elements.Om, w: elements.w,
      M0: elements.M, epochDays: departDays
    }
  };
  _solvedLegCache[cacheKey] = solved;
  return solved;
}


// Return the spacecraft's heliocentric position for a multi-leg flight at
// time t.  Uses pre-computed leg boundaries (getLegBoundaries) so no date
// parsing or daysSinceJ2000 calls happen per-frame — only numeric comparisons.
export function computeMultiLegPosition(flightKey, t) {
  if (pathPending(getRaw(flightKey))) return null; // v2: legs not loaded yet
  const lc = lastContactDays(flightKey);
  if (lc !== null && t > lc + 1e-6) return null; // dead: off the map
  const coast = coastAfterPath(flightKey);
  if (coast && t > coast.tStart) return computeFlightPosition({ elements: coast.elements }, t);
  const boundaries = getLegBoundaries(flightKey);
  const rawLegs    = getRaw(flightKey).legs;
  const hasGA      = rawLegs.some(l => l.type === 'gravity_assist');

  for (const b of boundaries) {
    if (b.type === 'lambert') {
      if (t >= b.dDays && t <= b.aDays) {
        // engine 0.18.0: a coast leg (model 'nbody') is drawn by integration (coastlegs.js)
        if (rawLegs[b.index].model === 'nbody') {
          const solved = readyNbodyLeg(flightKey, b.index); // null: being solved elsewhere (engine 0.41.0)
          return solved && nbodyLegState(solved, t).pos;
        }
        if (hasGA) {
          if (!coastsReady(flightKey)) return null; // the chain needs the coasts beside its flybys
          // Use patched-conic elements: correct high-eccentricity post-GA orbit
          const segs = getGAChain(flightKey);
          const seg  = segs.find(s => s.legIndex === b.index);
          if (seg) return computeFlightPosition({ elements: seg.elements }, t);
        }
        return computeFlightPosition(getSolvedLeg(flightKey, b.index), t);
      }
    } else if (b.type === 'geocentric_orbit') {
      if (t >= b.dDays && t <= b.aDays) {
        const leg         = rawLegs[b.index];
        const primaryName = leg.primaryBody || 'Earth';
        const primaryMeta = PLANET_META[primaryName];
        const primaryPos  = computeStateVector(PLANET_ELEMENTS[primaryName], t).pos;
        const gmKm3Day2   = primaryMeta.gmKm3S2 * SEC_PER_DAY * SEC_PER_DAY;
        const offsetKm    = computeGeocentricOffsetKm(geocentricLegElements(leg, primaryMeta.radiusKm), t, gmKm3Day2);
        return [
          primaryPos[0] + offsetKm[0] / AU_KM,
          primaryPos[1] + offsetKm[1] / AU_KM,
          primaryPos[2] + offsetKm[2] / AU_KM,
        ];
      }
    } else if (b.type === 'planetocentric') {
      if (t >= b.dDays && t <= b.aDays) {
        const solved = getSolvedPlanetocentricLeg(flightKey, b.index);
        const primaryPos = systemPrimary(solved.primary).helio(t);
        const off = planetocentricOffsetKm(solved, t);
        return [primaryPos[0] + off[0] / AU_KM, primaryPos[1] + off[1] / AU_KM, primaryPos[2] + off[2] / AU_KM];
      }
    } else if (b.type === 'planet_stay') {
      if (t >= b.dDays && t <= b.aDays) {
        // v2: planet-centred legs (tier 2) not loaded -- at the primary's centre.
        return systemPrimary(b.primary).helio(t);
      }
    } else if (b.type === 'loiter') {
      if (b.dDays !== null && t >= b.dDays && t <= b.aDays) {
        // A Lagrange point ("Earth_L2") or a small body the craft stays
        // at ("ryugu", "bennu", "itokawa"): getBodyPositionAtDays knows both.
        return getBodyPositionAtDays(b.location, t);
      }
    }
    // gravity_assist / deepspace_maneuver: boundary tracking only, no position
  }

  // Outside all leg windows: this happens genuinely before the mission
  // starts, genuinely after it ends, OR in an unrepresented GAP between
  // two lambert legs -- e.g. an extended stay at an intermediate target,
  // like Dawn's ~14 months orbiting Vesta before departing for Ceres,
  // which isn't its own leg (no 'loiter' leg type generalizes to
  // "parked at a moving body" the way it does for a fixed Lagrange
  // point). In every one of those cases the right answer is "wherever
  // the most recently-reached body still is" -- its own real ongoing
  // position, not a frozen point -- or the very first leg's origin if
  // we're before anything has happened yet.
  const lambertBounds = boundaries.filter(b => b.type === 'lambert');
  const firstB = lambertBounds[0];
  if (t < firstB.dDays) {
    return getBodyPositionAtDays(rawLegs[firstB.index].fromBody, t);
  }
  let mostRecentArrival = lambertBounds[0];
  for (const b of lambertBounds) {
    if (b.aDays <= t) mostRecentArrival = b;
  }
  return getBodyPositionAtDays(rawLegs[mostRecentArrival.index].toBody, t);
}
