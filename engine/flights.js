// flights.js -- flight schema, dates, leg boundaries, flat transfers, geocentric legs, bound-body rule.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 1343-1822, 5969-6034.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw, registerCache } from './registry.js';
import { coastElementsAt, coastsReady, isNbodyLeg, readyNbodyLeg } from './coastlegs.js';
import { AU_KM, D2R, GM_SUN_AU3_DAY2, SEC_PER_DAY } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { computeSmallBodyState, computeStateVector, solveKepler, solveKeplerHyperbolic, stateVectorToElements } from './kepler.js';
import { solveLambertUniversal } from './lambert.js';
import { PLANET_ELEMENTS, PLANET_META, SMALL_BODIES } from './bodies.js';
import { computeMultiLegPosition, getBodyPositionAtDays, getSolvedLeg } from './multileg.js';
import { getSolvedPlanetocentricLeg } from './planetocentric.js';
import { getGAChain } from './gravityAssist.js';
import { flightActiveSpan } from './timeline.js';
import { helioPositionAt } from './helio.js';

// Schema detection — multi-leg flights carry a `legs` array; simple
// direct-transfer flights use the flat launchDate/arrival/launchBody/
// destinationBody schema.  Both are supported; the loader branches on this.
export function isMultiLeg(raw) { return Array.isArray(raw.legs); }

// v2 (engine 0.38.0): a flight with no trajectory data starts at a calculated
// launch waypoint (calculated.waypoints[] of kind 'launch', data/README.md):
// { id, body, liftoff, ... }, or null. The waypoint is the injection; liftoff
// was minutes before. The app has it as raw.launchWaypoint, on the
// index record (tools/build_v2_data.py), because `calculated` isn't loaded
// with the path. Null too if the first leg doesn't start there.
export function launchWaypoint(raw) {
  const first = raw && isMultiLeg(raw) ? raw.legs.find((l) => l.type !== 'gravity_assist') : null;
  const id = first && first.type === 'lambert' && first.fromBody && first.fromBody.wp;
  if (!id) return null;
  const list = raw.launchWaypoint ? [raw.launchWaypoint] : (raw.calculated && raw.calculated.waypoints) || [];
  return list.find((w) => w.id === id && w.body && (w.kind === 'launch' || w === raw.launchWaypoint)) || null;
}
// What a leg starts from, by name where we know it: the launch body for a
// leg that starts at the launch waypoint, else its fromBody as it is.
export function legOrigin(raw, leg) {
  const w = launchWaypoint(raw);
  return w && leg.fromBody && leg.fromBody.wp === w.id ? w.body : leg.fromBody;
}

// launchBody/launchDate/destinationBody/arrival for display purposes
// (locked panel), working for either schema. Flat-schema flights carry
// these directly; multi-leg flights don't -- their true launch/arrival
// are the first lambert leg's fromBody/departDate and the last lambert
// leg's toBody/arrivalDate, the same endpoints getFlightDates() above
// already uses for the launch/arrival day-count window.
export function flightEndpoints(raw) {
  // v2: an index record whose legs aren't loaded: the endpoints the
  // headless core stored at build time (derived.endpoints).
  if (pathPending(raw) && raw.derived && raw.derived.endpoints) return raw.derived.endpoints;
  if (!isMultiLeg(raw)) {
    return {
      launchBody: raw.launchBody, launchDate: raw.launchDate,
      destinationBody: raw.destinationBody, arrival: raw.arrival
    };
  }
  const lambertLegs = raw.legs.filter(l => l.type === 'lambert');
  const first = lambertLegs[0], last = lambertLegs[lambertLegs.length - 1];
  // Launch date is the very first leg's departure, whatever its type: a
  // geocentric_orbit phase (Aditya-L1's orbit raising) comes before the
  // first transfer leg, same as getFlightDates' window.
  const firstLeg = raw.legs.find((l) => l.departDate) || first;
  return {
    launchBody: legOrigin(raw, first), launchDate: (launchWaypoint(raw) || {}).liftoff || firstLeg.departDate,
    destinationBody: last.toBody, arrival: last.arrivalDate
  };
}

// Cheap per-flight date arithmetic ONLY -- no ephemeris lookups, no
// Lambert solve. This is what visibility checks and the legend need,
// and it must stay cheap even at thousands of flights, since it runs
// for every flight on every frame (via isFlightVisible). Memoized
// per key so repeated calls don't even redo the Date parsing.
//
// Multi-leg schema: overall window is the FIRST leg's departDate --
// whatever type it is (a geocentric_orbit parking/raising phase, if
// present, always comes before any lambert leg, and uses the same
// departDate field name) -- through the last lambert leg's arrivalDate.
// Flat schema unchanged.
const _flightDatesCache = registerCache({});

// A dead craft is off the map after its last communication (maintainer,
// 2026-11-27): "If it's dead, it's off the map." Flights carry
// "lastContact" (+ "lastContactSource") once contact has ended for good;
// their path data already stops there, and this keeps the marker, the
// visibility window, the heliosphere view and the colour span from going
// past it even if some later data or timeline entry does. A craft that
// comes back (the Voyagers' glitches) simply has no lastContact.
const _lastContactCache = registerCache({});
export function lastContactDays(key) {
  if (key in _lastContactCache) return _lastContactCache[key];
  const lc = getRaw(key) && getRaw(key).lastContact;
  return (_lastContactCache[key] = lc ? daysSinceJ2000(parseFlightDate(lc)) : null);
}

// Silences: stretches when a craft was out of contact
// (raw.silentPeriods: [{ from, to, planned, note, source }]). Maintainer,
// 2026-11-28: a planned silence (hibernation, a mission ended on purpose)
// stays solid; an unplanned one (a fault, a lost signal) is drawn dashed
// for its length, because nobody was tracking the craft then.
const _silenceCache = registerCache({});
export function unplannedSilences(key) {
  if (_silenceCache[key]) return _silenceCache[key];
  const list = (getRaw(key).silentPeriods || []).filter((x) => !x.planned)
    .map((x) => [daysSinceJ2000(parseFlightDate(x.from)), daysSinceJ2000(parseFlightDate(x.to))]);
  return (_silenceCache[key] = list);
}
export function isSilentAt(key, t) { return unplannedSilences(key).some(([a, b]) => t > a && t < b); }
// [t0, t1] cut at silence boundaries: [[a, b, silent], ...].
export function splitBySilence(key, t0, t1) {
  const cuts = [t0, t1];
  unplannedSilences(key).forEach(([a, b]) => [a, b].forEach((x) => { if (x > t0 && x < t1) cuts.push(x); }));
  cuts.sort((x, y) => x - y);
  const out = [];
  for (let i = 0; i + 1 < cuts.length; i++) {
    if (cuts[i + 1] > cuts[i]) out.push([cuts[i], cuts[i + 1], isSilentAt(key, (cuts[i] + cuts[i + 1]) / 2)]);
  }
  return out;
}

// A craft still at work whose drawn data runs out (its published
// trajectory ends, as Horizons' predicts do) keeps going on the orbit of
// its last leg, drawn dashed as calculated, until a lastContact is
// recorded. Maintainer, 2026-11-28: "all active craft are updated until
// they are marked as complete/finished." Only for a path that ends in
// open space (a fixedPos waypoint), not at a body or in the heliosphere
// layer (which has its own path).
const _coastCache = registerCache({});
export function coastAfterPath(key) {
  if (key in _coastCache) return _coastCache[key];
  let res = null;
  const raw = getRaw(key);
  if (isMultiLeg(raw) && !raw.lastContact && !raw.heliospherePath && !(raw.files && raw.files.helio) && flightActiveSpan(key)[1] === Infinity) { // v2 (F21): files.helio = a heliosphere path not yet loaded
    const bounds = getLegBoundaries(key);
    const last = bounds[bounds.length - 1];
    const leg = last && raw.legs[last.index];
    if (last && last.type === 'lambert' && leg.toBody && typeof leg.toBody === 'object' && leg.toBody.fixedPos) {
      let elements = null;
      // engine 0.18.0: a coast leg ends on a fix with its velocity: coast on from that state
      if (leg.model === 'nbody' && leg.toBody.fixedVel) {
        const o = stateVectorToElements(leg.toBody.fixedPos, leg.toBody.fixedVel);
        elements = { a: o.a, e: o.e, i: o.i, Om: o.Om, w: o.w, M0: o.M, epochDays: last.aDays };
      }
      if (!elements && raw.legs.some((l) => l.type === 'gravity_assist')) {
        if (!coastsReady(key)) return null; // not kept: not known yet (engine 0.41.0)
        const seg = getGAChain(key).find((x) => x.legIndex === last.index);
        if (seg) elements = seg.elements;
      }
      if (!elements) elements = getSolvedLeg(key, last.index).elements;
      if (elements && elements.e < 1) {
        res = { tStart: last.aDays, elements, period: 2 * Math.PI * Math.sqrt(Math.pow(elements.a, 3) / GM_SUN_AU3_DAY2) };
      }
    }
  }
  return (_coastCache[key] = res);
}
export function getFlightDates(key) {
  if (_flightDatesCache[key]) return _flightDatesCache[key];
  const raw = getRaw(key);
  if (pathPending(raw)) {
    // v2: legs not loaded -- the dates the headless core computed from
    // the full data at build time (not cached: the path may arrive later).
    const dv = raw.derived;
    if (!dv) throw new Error(`getFlightDates: "${key}" has no legs loaded and no derived dates`);
    return { launchDays: dv.launchDays, arrivalDays: dv.arrivalDays, tofDays: dv.arrivalDays - dv.launchDays };
  }
  let launchDays, arrivalDays;
  if (isMultiLeg(raw)) {
    // Window ends at the last lambert arrival -- or, for a flight that
    // goes on to tour a planet's system (planetocentric legs after orbit
    // insertion), at the end of that tour, so the spacecraft stays
    // visible/active while it orbits.
    // v2: a planet_stay placeholder spans exactly its planetocentric run
    // (first departDate .. last arrivalDate), so the window is the same
    // whether or not tier 2 is loaded.
    const endLegs = raw.legs.filter(l => l.type === 'lambert' || l.type === 'planetocentric' || l.type === 'planet_stay');
    launchDays  = daysSinceJ2000(parseFlightDate(raw.legs[0].departDate));
    arrivalDays = daysSinceJ2000(parseFlightDate(endLegs[endLegs.length - 1].arrivalDate));
  } else {
    launchDays  = daysSinceJ2000(parseFlightDate(raw.launchDate));
    arrivalDays = daysSinceJ2000(parseFlightDate(raw.arrival));
  }
  const result = { launchDays, arrivalDays, tofDays: arrivalDays - launchDays };
  _flightDatesCache[key] = result;
  return result;
}

// Per-leg solve cache for multi-leg flights (Step 4).
// Key format: "${flightKey}:${legIndex}" — analogous to _solvedFlightCache.
export const _solvedLegCache = registerCache({});

// Pre-computed leg boundary days for multi-leg flights.
// Key: flightKey. Value: array of { type, index, dDays, aDays, location? }.
// Built once on first call to getLegBoundaries(); subsequent calls are an
// O(1) cache hit. Eliminates the per-frame new Date() + daysSinceJ2000()
// calls in computeMultiLegPosition, which previously re-parsed every date
// string on every animation frame even though the dates never change.
const _legBoundaryCache = registerCache({});

export function getLegBoundaries(flightKey) {
  if (_legBoundaryCache[flightKey]) return _legBoundaryCache[flightKey];
  const legs = getRaw(flightKey).legs;
  const boundaries = [];
  let prevArrival = null;
  for (let i = 0; i < legs.length; i++) {
    const leg = legs[i];
    if (leg.type === 'lambert') {
      const d = daysSinceJ2000(parseFlightDate(leg.departDate));
      const a = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
      boundaries.push({ type: 'lambert', index: i, dDays: d, aDays: a });
      prevArrival = a;
    } else if (leg.type === 'geocentric_orbit' || leg.type === 'planetocentric') {
      const d = daysSinceJ2000(parseFlightDate(leg.departDate));
      const a = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
      boundaries.push({ type: leg.type, index: i, dDays: d, aDays: a });
      prevArrival = a;
    } else if (leg.type === 'loiter') {
      const dep = daysSinceJ2000(parseFlightDate(leg.departure));
      boundaries.push({ type: 'loiter', index: i, dDays: prevArrival, aDays: dep, location: leg.location });
      prevArrival = dep;
    } else if (leg.type === 'gravity_assist' || leg.type === 'deepspace_maneuver') {
      const d = daysSinceJ2000(parseFlightDate(leg.date));
      boundaries.push({ type: leg.type, index: i, dDays: d, aDays: d });
      prevArrival = d;
    } else if (leg.type === 'planet_stay') {
      // v2: placeholder for a run of planetocentric legs whose planet-centred
      // part (tier 2) isn't loaded: one span, held at the primary's centre
      // (computeMultiLegPosition). index is this placeholder's own index.
      const d = daysSinceJ2000(parseFlightDate(leg.departDate));
      const a = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
      boundaries.push({ type: 'planet_stay', index: i, dDays: d, aDays: a, primary: leg.primaryBody });
      prevArrival = a;
    }
  }
  _legBoundaryCache[flightKey] = boundaries;
  return boundaries;
}

// Solves a flight's real Lambert transfer -- looks up the launch body's
// position at the launch date and the destination body's position at
// the arrival date (using the SAME ephemeris function planets use, so
// this is consistent with wherever Earth/Mars actually are in this
// simulator, not a separately-sourced position), solves for the
// connecting orbit, then converts that into the classical-element
// representation so the flight can be propagated forward in time with
// the same solveKepler-based machinery as everything else.
//
// DELIBERATELY LAZY: this is the expensive part (an iterative Lambert
// solve plus two ephemeris evaluations), and at thousands of flights,
// running it unconditionally for every flight at load time -- as this
// simulator used to do -- would make load time scale with total
// flight count even if the user only ever looks at one flight. Instead
// this only runs the first time a flight is actually selected (click)
// or found in-transit on a frame where its arc/marker needs to be
// drawn (see isFlightVisible and the rendering loop) -- i.e. exactly
// when the user has either clicked it or "encountered" it through
// time manipulation, never before. Memoized via _solvedFlightCache so
// a flight that stays visible across many consecutive frames is only
// ever solved once, not re-solved every frame.
const _solvedFlightCache = registerCache({});
export function getSolvedFlight(key) {
  if (_solvedFlightCache[key]) return _solvedFlightCache[key];

  const raw = getRaw(key);
  // Multi-leg flights delegate to getSolvedLeg() (Step 4).
  // Guard here so a multi-leg file added before Step 4 is complete
  // fails loudly rather than silently misusing the flat-schema path.
  if (isMultiLeg(raw)) {
    throw new Error(`getSolvedFlight: "${key}" is a multi-leg flight — use getSolvedLeg(key, legIndex) instead`);
  }
  const { launchDays, arrivalDays, tofDays } = getFlightDates(key);

  const launchState = computeStateVector(PLANET_ELEMENTS[raw.launchBody], launchDays);
  const arrivalState = computeStateVector(PLANET_ELEMENTS[raw.destinationBody], arrivalDays);

  const r1 = launchState.pos;
  const r2 = arrivalState.pos;

  // Determine short-way (<180deg) vs long-way prograde sweep from the
  // actual geometry, rather than assuming -- confirmed Type-I (<180deg)
  // for both Curiosity and Perseverance during validation, but this
  // computes it directly rather than hardcoding that conclusion.
  const r1mag = Math.hypot(r1[0], r1[1], r1[2]);
  const r2mag = Math.hypot(r2[0], r2[1], r2[2]);
  const cosTheta = (r1[0]*r2[0] + r1[1]*r2[1] + r1[2]*r2[2]) / (r1mag * r2mag);
  const rawAngleDeg = Math.acos(Math.max(-1, Math.min(1, cosTheta))) * 180 / Math.PI;
  const crossZ = r1[0]*r2[1] - r1[1]*r2[0];
  const sweepDeg = crossZ < 0 ? 360 - rawAngleDeg : rawAngleDeg;
  const shortWay = sweepDeg < 180;

  const lambert = solveLambertUniversal(r1, r2, tofDays, shortWay);
  const elements = stateVectorToElements(r1, lambert.v1);

  const solved = {
    ...raw,
    launchDays, arrivalDays, tofDays, sweepDeg,
    // Orbital elements at the LAUNCH epoch (M is the mean anomaly at
    // launchDays specifically) -- propagating to any other time needs
    // M0 adjusted by mean motion from this reference point, same
    // pattern as every other Kepler-propagated body in this file.
    elements: { a: elements.a, e: elements.e, i: elements.i, Om: elements.Om, w: elements.w, M0: elements.M, epochDays: launchDays }
  };
  _solvedFlightCache[key] = solved;
  return solved;
}

// Propagates a flight's position forward from its Lambert-derived launch
// state to any daysSinceEpoch within (or even slightly beyond) its
// actual flight window, using the same Kepler-equation approach as
// every planet/moon -- a flight is just a heliocentric Keplerian body
// like any other, once its elements are known.
export function computeFlightPosition(flight, daysSinceEpoch) {
  const el = flight.elements;
  let nu, r;
  if (el.e < 1) {
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a)); // rad/day
    const M = el.M0 + n * (daysSinceEpoch - el.epochDays);
    const E = solveKepler(M, el.e);
    nu = 2 * Math.atan2(Math.sqrt(1 + el.e) * Math.sin(E / 2), Math.sqrt(1 - el.e) * Math.cos(E / 2));
    r = el.a * (1 - el.e * Math.cos(E));
  } else {
    // Hyperbolic (e>=1, a<0 by convention -- see stateVectorToElements):
    // same shape of computation, sinh/cosh and solveKeplerHyperbolic
    // instead of sin/cos and solveKepler. |a|^3 since a itself is
    // negative here (a*a*a would otherwise flip the sign under sqrt).
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / (-el.a * -el.a * -el.a)); // rad/day
    const M = el.M0 + n * (daysSinceEpoch - el.epochDays);
    const H = solveKeplerHyperbolic(M, el.e);
    nu = 2 * Math.atan2(Math.sqrt(el.e + 1) * Math.sinh(H / 2), Math.sqrt(el.e - 1) * Math.cosh(H / 2));
    r = el.a * (1 - el.e * Math.cosh(H));
  }
  const xOrb = r * Math.cos(nu);
  const yOrb = r * Math.sin(nu);

  const cosOm = Math.cos(el.Om), sinOm = Math.sin(el.Om);
  const cosW = Math.cos(el.w), sinW = Math.sin(el.w);
  const cosI = Math.cos(el.i), sinI = Math.sin(el.i);
  const xw = xOrb * cosW - yOrb * sinW;
  const yw = xOrb * sinW + yOrb * cosW;
  const xi = xw;
  const yi = yw * cosI;
  const zi = yw * sinI;
  const X = xi * cosOm - yi * sinOm;
  const Y = xi * sinOm + yi * cosOm;
  const Z = zi;
  return [X, Y, Z];
}

// Position offset (km, planet-centered) for a spacecraft in a parking/
// phasing orbit segment -- the multi-day elliptical orbits real missions
// like Mangalyaan and Aditya-L1 sit in, raising apogee with a sequence of
// engine burns at perigee, before their actual heliocentric departure
// burn (TMI/TL1I). Structurally identical Keplerian propagation to
// computeFlightPosition, just around a planet (gmKm3Day2, the primary's
// own GM -- NOT hardcoded to Earth's, since nothing about a parking-orbit
// leg is Earth-specific: the same "raise apogee with perigee burns"
// pattern applies to any planet's escape sequence) instead of the Sun,
// and in km instead of AU -- these orbits (hundreds to a few
// hundred-thousand km) are far too small for AU-scale units to be
// numerically meaningful. elements: { aKm, e, i, Om, w, M0, epochDays },
// same shape/convention as computeFlightPosition's flight.elements (M0 is
// the mean anomaly AT epochDays, not at J2000 -- unlike the Moon/Phobos/
// outer-moon elements elsewhere in this file, so each new burn's segment
// is defined the same convenient way a flight leg is: "0 at the moment
// this segment starts", since every burn happens at that segment's own
// periapsis passage).
export function computeGeocentricOffsetKm(elements, t, gmKm3Day2) {
  const n = Math.sqrt(gmKm3Day2 / (elements.aKm * elements.aKm * elements.aKm)); // rad/day
  const M = elements.M0 + n * (t - elements.epochDays);
  const E = solveKepler(M, elements.e);
  const nu = 2 * Math.atan2(Math.sqrt(1 + elements.e) * Math.sin(E / 2), Math.sqrt(1 - elements.e) * Math.cos(E / 2));
  const r = elements.aKm * (1 - elements.e * Math.cos(E));
  const xOrb = r * Math.cos(nu);
  const yOrb = r * Math.sin(nu);

  const cosOm = Math.cos(elements.Om), sinOm = Math.sin(elements.Om);
  const cosW  = Math.cos(elements.w),  sinW  = Math.sin(elements.w);
  const cosI  = Math.cos(elements.i),  sinI  = Math.sin(elements.i);
  const xw = xOrb * cosW - yOrb * sinW;
  const yw = xOrb * sinW + yOrb * cosW;
  const X = xw * cosOm - yw * cosI * sinOm;
  const Y = xw * sinOm + yw * cosI * cosOm;
  const Z = yw * sinI;
  return [X, Y, Z]; // km
}

// Velocity twin of computeGeocentricOffsetKm, same elements/units -- the
// standard perifocal-frame Kepler velocity (mirrors computeFlightVelocity's
// own elliptical branch verbatim, just in km/day instead of AU/day and
// around a planet's GM instead of the Sun's), rotated to the same
// inertial frame computeGeocentricOffsetKm's position uses. Needed for
// the hodograph dashboard's Sol-relative option on a geocentric_orbit
// leg (see computeGeocentricOrbitSolFrame) -- until now nothing needed
// this leg TYPE's own local velocity, only its position (for drawing).
export function computeGeocentricOffsetVelocityKmDay(elements, t, gmKm3Day2) {
  const n = Math.sqrt(gmKm3Day2 / (elements.aKm * elements.aKm * elements.aKm));
  const M = elements.M0 + n * (t - elements.epochDays);
  const E = solveKepler(M, elements.e);
  const Edot = n / (1 - elements.e * Math.cos(E));
  const xd = -elements.aKm * Math.sin(E) * Edot;
  const yd = elements.aKm * Math.sqrt(1 - elements.e * elements.e) * Math.cos(E) * Edot;
  const cosOm = Math.cos(elements.Om), sinOm = Math.sin(elements.Om);
  const cosW  = Math.cos(elements.w),  sinW  = Math.sin(elements.w);
  const cosI  = Math.cos(elements.i),  sinI  = Math.sin(elements.i);
  const xw = xd * cosW - yd * sinW, yw = xd * sinW + yd * cosW;
  return [xw * cosOm - yw * cosI * sinOm, xw * sinOm + yw * cosI * cosOm, yw * sinI]; // km/day
}

// Build the { aKm, e, i, Om, w, M0, epochDays } element set for one
// geocentric_orbit leg from its JSON fields (periapsisKm/apoapsisKm as
// ALTITUDES above the primary's surface -- same convention as a
// gravity_assist leg's periapsisKm -- plus angles in degrees and a
// departDate that IS this segment's periapsis-passage epoch, since every
// burn happens there). primaryRadiusKm comes from PLANET_META[leg.
// primaryBody] at the call site -- despite the leg schema having always
// carried a primaryBody field, this function used to ignore it and
// hardcode Earth's radius, silently giving the wrong orbit shape for any
// non-Earth primary (would only have been caught once a Mars/Jupiter-
// system parking-orbit leg was actually added -- fixed proactively here).
export function geocentricLegElements(leg, primaryRadiusKm) {
  const rp = leg.periapsisKm + primaryRadiusKm; // true radius from the primary's center
  const ra = leg.apoapsisKm  + primaryRadiusKm;
  return {
    aKm: (rp + ra) / 2,
    e: (ra - rp) / (ra + rp),
    i: (leg.inclinationDeg || 0) * D2R,
    Om: (leg.raanDeg || 0) * D2R,
    w: (leg.argPeriapsisDeg || 0) * D2R,
    M0: 0, // every segment starts at its own periapsis passage
    epochDays: daysSinceJ2000(parseFlightDate(leg.departDate)),
  };
}

// For the "current orbit" toggle (orbitViewMode "current" vs "full" --
// see its own UI wiring near focusToggleLabel): find whichever leg is
// active at the given time and return the orbital elements + reference
// center (in AU, default the origin/Sol) it should be drawn around.
// Per the user's own call on how to resolve "what is it orbiting":
// Sol for a heliocentric (lambert, or a gravity-assist-patched segment)
// leg or a Lagrange-point loiter (a halo/Lissajous orbit isn't a simple
// two-body ellipse, so falling back to the underlying heliocentric
// orbit is the well-defined choice); the geocentric_orbit leg's own
// primaryBody otherwise (Earth for every current mission, but this
// reads leg.primaryBody generically so a future non-Earth parking-orbit
// leg -- Mars, say -- would resolve the same way without new code).
// Returns null if no leg is active at this time (before launch/after
// final arrival) or its shape is one of the rejected gravity-assist
// fallback fits (see drawMultiLegArcs' own comment on why those don't
// get a specific shape asserted, even here) -- callers fall back to
// full-path rendering in that case.
export function getCurrentOrbitElements(flightKey, daysSinceEpoch) {
  const raw = getRaw(flightKey);
  if (pathPending(raw)) return null; // v2: legs not loaded yet
  // Flat-schema flights (isMultiLeg false) have no raw.legs at all -- a
  // single implicit heliocentric transfer, same as this function's own
  // lambert/Sol fallback below.
  if (!isMultiLeg(raw)) {
    const flight = getSolvedFlight(flightKey);
    if (daysSinceEpoch < flight.launchDays || daysSinceEpoch > flight.arrivalDays) return null;
    return { elements: flight.elements, centerAU: [0, 0, 0], gmAU3Day2: GM_SUN_AU3_DAY2, legType: 'flat', legLabel: null };
  }
  const legs = raw.legs;

  for (const leg of legs) {
    if (leg.type !== 'geocentric_orbit') continue;
    const d = daysSinceJ2000(parseFlightDate(leg.departDate));
    const a = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
    if (daysSinceEpoch < d || daysSinceEpoch > a) continue;
    const meta = PLANET_META[leg.primaryBody];
    if (!meta || !PLANET_ELEMENTS[leg.primaryBody]) return null;
    const el = geocentricLegElements(leg, meta.radiusKm);
    return {
      elements: { a: el.aKm / AU_KM, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M0, epochDays: el.epochDays },
      // Computed directly rather than read from the frame()-local
      // `worldStates` cache (a real bug this function used to have --
      // worldStates is a const local to frame()'s own body, and this
      // function is a separate top-level sibling with no lexical access
      // to it; reading it here silently threw a ReferenceError any time
      // this branch was reached from outside an active frame() call,
      // e.g. the "Current orbit only" toggle during Mangalyaan/
      // Aditya-L1's real parking-orbit phase -- caught while building
      // the hodograph dashboard, which also calls this function).
      centerAU: computeStateVector(PLANET_ELEMENTS[leg.primaryBody], daysSinceEpoch).pos,
      // Same km/s^2 -> AU^3/day^2 conversion GM_SUN_AU3_DAY2 itself uses
      // (line ~45) -- mean motion around this leg's actual primary, not
      // the Sun, matters once "current orbit" needs to anchor its sweep
      // to elapsed time (see drawCurrentOrbitEllipse).
      gmAU3Day2: meta.gmKm3S2 * (SEC_PER_DAY * SEC_PER_DAY) / (AU_KM * AU_KM * AU_KM),
      legType: 'geocentric_orbit', legLabel: `${leg.primaryBody} parking orbit`,
      influenceBody: leg.primaryBody, // this leg's orbit is planetocentric, not heliocentric -- see getHodographElements
    };
  }

  for (const leg of legs) {
    if (leg.type !== 'loiter') continue;
    const boundaries = getLegBoundaries(flightKey);
    const b = boundaries.find((x) => x.type === 'loiter' && x.location === leg.location);
    if (!b || daysSinceEpoch < b.dDays || daysSinceEpoch > b.aDays) continue;
    const p0 = getBodyPositionAtDays(leg.location, daysSinceEpoch);
    const p1 = getBodyPositionAtDays(leg.location, daysSinceEpoch + 0.5);
    const vel = [(p1[0] - p0[0]) / 0.5, (p1[1] - p0[1]) / 0.5, (p1[2] - p0[2]) / 0.5];
    return {
      elements: stateVectorToElements(p0, vel), centerAU: [0, 0, 0], gmAU3Day2: GM_SUN_AU3_DAY2,
      legType: 'loiter', legLabel: `Parked at ${leg.location}`,
    };
  }

  const hasGA = legs.some((l) => l.type === 'gravity_assist');
  const lambertEntries = legs.map((leg, i) => ({ leg, i })).filter(({ leg }) => leg.type === 'lambert');
  if (hasGA) {
    const segs = getGAChain(flightKey);
    for (const seg of segs) {
      if (daysSinceEpoch < seg.tStart || daysSinceEpoch > seg.tEnd) continue;
      const prevLeg = legs[seg.legIndex - 1];
      const nextLeg = legs[seg.legIndex + 1];
      const followsGA = !!(prevLeg && prevLeg.type === 'gravity_assist');
      if (followsGA && !seg.isPatched) return null; // rejected fallback fit -- no reliable shape to show
      // Label the leg by its neighboring flybys so a dashboard/readout
      // can explain WHY the shape just changed, not just that it did.
      let prevGA = followsGA ? prevLeg.body : null;
      let nextGA = (nextLeg && nextLeg.type === 'gravity_assist') ? nextLeg.body : null;
      // Schema-2 fix legs (engine 0.13.0 / v1 in step): a flyby is a marker
      // between two fix legs, so look past the other fix legs to the
      // nearest flyby marker on each side (Cassini: "En route to Venus flyby").
      const fixLeg = (l) => l && l.type === 'lambert' && l.fromBody && l.fromBody.fix && l.toBody && l.toBody.fix;
      const cur = legs[seg.legIndex];
      if (!prevGA && cur.fromBody && cur.fromBody.fix) {
        let j = seg.legIndex - 1;
        while (j >= 0 && fixLeg(legs[j])) j--;
        if (j >= 0 && legs[j].type === 'gravity_assist' && legs[j].fix) prevGA = legs[j].body;
      }
      if (!nextGA && cur.toBody && cur.toBody.fix) {
        let j = seg.legIndex + 1;
        while (j < legs.length && fixLeg(legs[j])) j++;
        if (j < legs.length && legs[j].type === 'gravity_assist' && legs[j].fix) nextGA = legs[j].body;
      }
      let legLabel;
      if (prevGA && nextGA) legLabel = `Between ${prevGA} and ${nextGA} flybys`;
      else if (nextGA) legLabel = `En route to ${nextGA} flyby`;
      else if (prevGA) legLabel = `Cruising after ${prevGA} flyby`;
      else legLabel = 'Interplanetary cruise';
      const elements = isNbodyLeg(cur) ? coastElementsAt(flightKey, seg.legIndex, daysSinceEpoch) : seg.elements;
      return { elements, centerAU: [0, 0, 0], gmAU3Day2: GM_SUN_AU3_DAY2, legType: 'lambert_ga', legLabel };
    }
  } else {
    for (const { leg, i } of lambertEntries) {
      const b = getLegBoundaries(flightKey).find((x) => x.index === i);
      if (b && daysSinceEpoch >= b.dDays && daysSinceEpoch <= b.aDays) {
        if (isNbodyLeg(leg) && !readyNbodyLeg(flightKey, i)) return null;
        const bodyLabel = (b) => (typeof b === 'string' ? b : 'deep space');
        return {
          elements: isNbodyLeg(leg) ? coastElementsAt(flightKey, i, daysSinceEpoch) : getSolvedLeg(flightKey, i).elements,
          centerAU: [0, 0, 0], gmAU3Day2: GM_SUN_AU3_DAY2,
          legType: 'lambert', legLabel: `${bodyLabel(legOrigin(raw, leg))} → ${bodyLabel(leg.toBody)}`,
        };
      }
    }
  }
  return null;
}


// The Solar System view shows craft only while they're in solar orbit
// (maintainer, 2026-11-28): "All missions around a planet/body should
// disappear in the solar view. Even Mars orbiters should shift to planet
// only view once they arrive. That is the same for Earth and Lagrange
// missions." So while a craft is bound to a body -- orbiting a planet
// (a captured planetocentric tour, a parking or orbit-raising phase),
// staying at an asteroid or comet between legs (Dawn at Vesta), at a
// Lagrange point, or on a leg that never leaves Earth's neighbourhood
// (to L1/L2, lunar phasing loops) -- an unselected flight isn't drawn at
// all, and a selected one keeps its solar-orbit legs but loses its
// marker. Flybys stay: a hyperbolic pass (Voyager at Jupiter) isn't bound.
//
// boundBodyAt returns the body the craft is bound to at t, or null.
export const EARTH_SYSTEM_AU = 0.011;         // just past L1/L2 (0.0100 AU); Earth's Hill radius is ~0.010 AU
// The longest real Earth-system leg here is ~100 days (Roman to L2,
// ISEE-3 to L1). Longer Earth-to-Earth legs are solar loops; Hayabusa's
// and Nozomi's resonant years currently solve onto Earth's own orbit
// (docs/TODO.md), so geometry alone would wrongly call them Earth-bound.
export const EARTH_SYSTEM_MAX_DAYS = 120;
const _earthSystemLegCache = registerCache({});
export function isEarthSystemLeg(flightKey, legIndex) {
  const ck = flightKey + ":" + legIndex;
  if (ck in _earthSystemLegCache) return _earthSystemLegCache[ck];
  const leg = getRaw(flightKey).legs[legIndex];
  const t0 = daysSinceJ2000(parseFlightDate(leg.departDate));
  const t1 = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
  const near = (body, t) => {
    const p = getBodyPositionAtDays(body, t);
    const e = computeStateVector(PLANET_ELEMENTS.Earth, t).pos;
    return Math.hypot(p[0] - e[0], p[1] - e[1], p[2] - e[2]) < EARTH_SYSTEM_AU;
  };
  // Endpoints and three points along the solved leg: a resonant loop
  // (Hayabusa's Earth-to-Earth year) starts and ends near Earth but isn't.
  let inside = t1 - t0 < EARTH_SYSTEM_MAX_DAYS && near(leg.fromBody, t0) && near(leg.toBody, t1);
  if (inside) {
    const solved = getSolvedLeg(flightKey, legIndex);
    for (const f of [0.25, 0.5, 0.75]) {
      const t = t0 + f * (t1 - t0);
      if (!near({ fixedPos: computeFlightPosition(solved, t) }, t)) { inside = false; break; }
    }
  }
  return (_earthSystemLegCache[ck] = inside);
}
export function boundBodyAt(key, t) {
  const raw = getRaw(key);
  if (!raw || !isMultiLeg(raw)) return null;  // flat flights: launch to arrival is all solar orbit
  const boundaries = getLegBoundaries(key);
  for (const b of boundaries) {
    if (b.dDays === null || t < b.dDays || t > b.aDays) continue;
    const leg = raw.legs[b.index];
    if (b.type === "geocentric_orbit") return leg.primaryBody || "Earth";
    if (b.type === "loiter") return b.location;
    if (b.type === "planetocentric") {
      if (getSolvedPlanetocentricLeg(key, b.index).elements.e < 1) return leg.primaryBody;
      return null;  // a flyby
    }
    if (b.type === "planet_stay") {
      // v2: tier 2 not loaded, so the run's orbits are unknown. A run under
      // 30 days is taken as a flyby (getFlightTimeline's own cut-off for a
      // brief visit), anything longer as a capture.
      return b.aDays - b.dDays < 30 ? null : leg.primaryBody;
    }
    if (b.type === "lambert") return isEarthSystemLeg(key, b.index) ? "Earth" : null;
  }
  // In no leg: before launch, after the end, or staying at the body the
  // last leg reached (computeMultiLegPosition's "held" case).
  const lam = boundaries.filter((b) => b.type === "lambert");
  if (!lam.length || t < lam[0].dDays || t > lam[lam.length - 1].aDays) return null;
  let held = null;
  for (const b of lam) if (b.aDays <= t) held = raw.legs[b.index].toBody;
  return typeof held === "string" ? held : null;
}

// ---------------------------------------------------------------- v2 additions

// v2: true for an index record (v2/data/index) whose heliocentric legs
// (tier 0b, the 'path' part) aren't loaded yet. Full v1 records and
// flat-schema flights (no path file) are never pending.
export function pathPending(raw) {
  return !!(raw && raw.files && raw.files.path && !Array.isArray(raw.legs));
}

// v2 (F21): past its Sol-view cutoff (the end of its legs, where v1's
// solar view lets it go: "Leaves the Solar System view") a craft with a
// heliosphere path is on that path (helio tier), not parked at its last
// leg's end; null until the helio tier is loaded. v1 has no such function,
// so v1 parity (launch..arrival) is unaffected.
export function pastSolView(raw, key, t) {
  if (!raw.heliospherePath && !(raw.files && raw.files.helio)) return false;
  return t > getFlightDates(key).arrivalDays;
}

// v2: v1's per-flight position dispatch (helioInnerPath, the frame loop):
// multi-leg -> computeMultiLegPosition, flat -> the solved transfer. null
// while the flight's path isn't loaded (or after its last contact).
export function flightPositionAt(key, t) {
  const raw = getRaw(key);
  if (!raw || pathPending(raw)) return null;
  if (pastSolView(raw, key, t)) return raw.heliospherePath ? helioPositionAt(key, t) : null;
  return isMultiLeg(raw) ? computeMultiLegPosition(key, t) : computeFlightPosition(getSolvedFlight(key), t);
}

// v2: the planet_stay placeholder active at t, if any, with the primary's
// heliocentric state -- the craft's stand-in position and velocity until
// the planet-centred legs (tier 2) are loaded. null otherwise.
export function planetStayAt(flightKey, t) {
  const raw = getRaw(flightKey);
  if (!raw || !isMultiLeg(raw)) return null;
  for (const b of getLegBoundaries(flightKey)) {
    if (b.type !== 'planet_stay' || t < b.dDays || t > b.aDays) continue;
    const state = b.primary === 'Pluto'
      ? computeSmallBodyState(SMALL_BODIES.pluto.elements, t)
      : computeStateVector(PLANET_ELEMENTS[b.primary], t);
    return { legIndex: b.index, legRange: raw.legs[b.index].legRange, primary: b.primary, pos: state.pos, vel: state.vel };
  }
  return null;
}
