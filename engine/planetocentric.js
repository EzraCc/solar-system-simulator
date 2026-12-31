// planetocentric.js -- planet-centred legs, system primaries/moons, orbiters, tours.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 2199-2295, 8936, 9018-9098, 9107-9110, 9117-9200.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw, listFlights, registerCache } from './registry.js';
import { AU_KM, GM_SUN_AU3_DAY2, SEC_PER_DAY } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { computeSatelliteOffset, computeSmallBodyState, computeStateVector, stateVectorToElements } from './kepler.js';
import { solveLambertUniversal } from './lambert.js';
import { CHARON_ELEMENTS, CHARON_META, DEIMOS_ELEMENTS, DEIMOS_META, MOON_ELEMENTS, MOON_META, OBSERVED_MOONS, OUTER_MOONS, PHOBOS_ELEMENTS, PHOBOS_META, PLANET_ELEMENTS, PLANET_META, SMALL_BODIES } from './bodies.js';
import { getLagrangePositions } from './lagrange.js';
import { computeFlightPosition, flightPositionAt, getLegBoundaries, isMultiLeg, pathPending } from './flights.js';
import { planetFixesGeneration } from './planetfixes.js';
import { coastsReady } from './coastlegs.js';
import { computeFlightVelocity } from './gravityAssist.js';
import { flightColor } from './timeline.js';

/* =========================================================================
   PLANETOCENTRIC LEGS (orbits around a planet, e.g. a Jupiter tour)
   A "planetocentric" leg is a Lambert arc solved in the PRIMARY's frame
   with the primary's GM:
     { type: 'planetocentric', primaryBody: 'Jupiter',
       fromBody / toBody: a moon name of that primary ('Ganymede' -- a
         flyby, pinned to the moon's own modeled position at that date) or
         { relPos: [x, y, z] } (km, primary-centered ecliptic J2000 -- a
         real ephemeris waypoint, e.g. a perijove from JPL Horizons),
       departDate, arrivalDate, optional flybyAltKm on a moon endpoint }
   Data generators keep every piece's sweep well under 180 deg, so the
   short-way zero-revolution solve is unambiguous (same rule as the
   heliocentric fixedPos waypoint splits).

   Units trick (no changes to the core solver): Lambert's problem and
   Kepler propagation depend only on GM*t^2/r^3, so measuring length in
   units of L = cbrt(GM_primary / GM_SUN_AU3_DAY2) km makes the primary's
   GM numerically equal to GM_SUN_AU3_DAY2. Positions are divided by L
   going in, and the existing solveLambertUniversal /
   stateVectorToElements / computeFlightPosition / computeFlightVelocity
   run unchanged; results are multiplied by L coming out.
========================================================================= */
const _primaryUnitKmCache = {};
export function primaryUnitKm(primary) {
  if (_primaryUnitKmCache[primary]) return _primaryUnitKmCache[primary];
  const gmKm3Day2 = systemPrimary(primary).gmKm3S2 * SEC_PER_DAY * SEC_PER_DAY;
  return (_primaryUnitKmCache[primary] = Math.cbrt(gmKm3Day2 / GM_SUN_AU3_DAY2));
}

export function findOuterMoon(primary, name) {
  return systemMoons(primary).concat(OBSERVED_MOONS[primary] || []).find((m) => m.name === name) || null;
}

// Position (km, primary-centered) of a planetocentric leg endpoint at t.
// Endpoint shapes: { relPos: [km] } (a waypoint), a moon name (pinned to
// the moon's center), or { moon, offsetKm: [km] } -- a flyby pinned to the
// moon's MODELED position plus the real spacecraft-minus-moon offset at
// closest approach, so the pass keeps its true geometry (a distant 20,000
// km pass doesn't collapse onto the moon) while staying attached to the
// moon as drawn, even where the moon model differs slightly from reality.
export function planetocentricEndpointKm(primary, endpoint, t) {
  if (endpoint && typeof endpoint === 'object' && endpoint.relPos) return endpoint.relPos;
  const moonName = (endpoint && typeof endpoint === 'object') ? endpoint.moon : endpoint;
  const moon = findOuterMoon(primary, moonName);
  if (!moon) throw new Error('planetocentric endpoint "' + moonName + '" is not a moon of ' + primary);
  const c = computeSatelliteOffset(moon.elements, t).posAU.map((v) => v * AU_KM);
  const off = (endpoint && endpoint.offsetKm) || [0, 0, 0];
  return [c[0] + off[0], c[1] + off[1], c[2] + off[2]];
}
export function planetocentricEndpointMoon(endpoint) {
  if (typeof endpoint === 'string') return endpoint;
  return (endpoint && endpoint.moon) || null;
}

const _solvedPlanetoCache = registerCache({});
export function getSolvedPlanetocentricLeg(flightKey, legIndex) {
  const cacheKey = flightKey + ':' + legIndex;
  if (_solvedPlanetoCache[cacheKey]) return _solvedPlanetoCache[cacheKey];
  const leg = getRaw(flightKey).legs[legIndex];
  const primary = leg.primaryBody;
  const L = primaryUnitKm(primary);
  const t0 = daysSinceJ2000(parseFlightDate(leg.departDate));
  const t1 = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
  const r1 = planetocentricEndpointKm(primary, leg.fromBody, t0).map((v) => v / L);
  const r2 = planetocentricEndpointKm(primary, leg.toBody, t1).map((v) => v / L);
  const lambert = solveLambertUniversal(r1, r2, t1 - t0, !leg.longWay);
  const el = stateVectorToElements(r1, lambert.v1);
  const solved = {
    primary, unitKm: L, t0, t1,
    elements: { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M, epochDays: t0 },
  };
  _solvedPlanetoCache[cacheKey] = solved;
  return solved;
}

// Primary-centered position (km) / velocity (km/day) on a solved leg.
export function planetocentricOffsetKm(solved, t) {
  return computeFlightPosition({ elements: solved.elements }, t).map((v) => v * solved.unitKm);
}
export function planetocentricVelocityKmDay(solved, t) {
  return computeFlightVelocity(solved.elements, t).map((v) => v * solved.unitKm);
}

// Which planetocentric leg (if any) of a flight is active at t, and the
// spacecraft's primary-centered offset there. null if none is active.
export function planetocentricStateAt(flightKey, t) {
  const raw = getRaw(flightKey);
  if (!raw || !isMultiLeg(raw)) return null;
  for (const b of getLegBoundaries(flightKey)) {
    if (b.type === 'planetocentric' && t >= b.dDays && t <= b.aDays) {
      const solved = getSolvedPlanetocentricLeg(flightKey, b.index);
      return { legIndex: b.index, primary: solved.primary, solved,
               offsetKm: planetocentricOffsetKm(solved, t) };
    }
  }
  return null;
}

// v2 (P3.1b, engine 0.2.0): Earth added -- the Earth system view (the Moon,
// Sun-Earth L1/L2, craft in Earth orbit or at L1/L2). v1 had no Earth view.
export const SYSTEM_VIEW_PRIMARIES = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"];

// The locked-panel body name -> system-view primary, or null.
export function systemPrimaryForBodyName(name) {
  if (SYSTEM_VIEW_PRIMARIES.includes(name)) return name;
  if (name === SMALL_BODIES.pluto.name) return "Pluto";
  return null;
}

// Radius, color, GM, label unit and heliocentric position of a primary.
const _systemPrimaryCache = {};
export function systemPrimary(primary) {
  if (_systemPrimaryCache[primary]) return _systemPrimaryCache[primary];
  const units = { Mercury: "R☿", Venus: "R♀", Earth: "R⊕", Mars: "R♂", Jupiter: "RJ", Saturn: "RS", Uranus: "RU", Neptune: "RN", Pluto: "RP" };
  let info;
  if (primary === "Pluto") {
    const sb = SMALL_BODIES.pluto;
    // Pluto's own GM (not Pluto+Charon): the planetocentric frame is
    // centered on Pluto itself, as Horizons' 500@999 is.
    info = { radiusKm: sb.meta.radiusKm, color: sb.meta.color, gmKm3S2: 869.6,
             helio: (t) => computeSmallBodyState(sb.elements, t).pos };
  } else {
    const m = PLANET_META[primary];
    info = { radiusKm: m.radiusKm, color: m.color, gmKm3S2: m.gmKm3S2,
             helio: (t) => computeStateVector(PLANET_ELEMENTS[primary], t).pos };
  }
  info.unit = units[primary] || "R";
  return (_systemPrimaryCache[primary] = info);
}

// Moons modeled around a primary, as [{ name, elements, meta }].
const _systemMoonCache = {};
export function systemMoons(primary) {
  if (OUTER_MOONS[primary]) return OUTER_MOONS[primary];
  if (!_systemMoonCache[primary]) {
    _systemMoonCache[primary] =
      // v2: Earth's Moon (engine 0.2.0, the Earth system view).
      primary === "Earth" ? [{ name: "Moon", elements: MOON_ELEMENTS, meta: MOON_META }]
      : primary === "Mars" ? [{ name: "Phobos", elements: PHOBOS_ELEMENTS, meta: PHOBOS_META },
                            { name: "Deimos", elements: DEIMOS_ELEMENTS, meta: DEIMOS_META }]
      : primary === "Pluto" ? [{ name: "Charon", elements: CHARON_ELEMENTS, meta: CHARON_META }]
      : [];
  }
  return _systemMoonCache[primary];
}

// Engine 0.31.0: small moons a craft observed, drawn only around that time
// (OBSERVED_MOONS[primary][k].windows; user, 2026-12-22: "only bookend the
// smaller objects so that the periods around the interactions are mapped").
export function observedMoonsAt(primary, t) {
  return (OBSERVED_MOONS[primary] || []).filter((m) => m.windows.some(([a, b]) => t >= a && t <= b));
}

// Flights with a fitted `planetOrbit` around `primary` (orbiters too
// short-period to draw arc by arc; see tools/build_orbit_phases.py).
// Engine 0.22.0: sub-craft too. A `craft[]` sub-craft may carry its own
// planetOrbit block (BepiColombo's MPO and Mio after the 2026-12-09
// separation: the flight-level block, the composite's, ends there), and it
// is listed here as its own orbiter: { ..., key: the flight's key,
// craftKey, name: the sub-craft's }. `calculated: true` on a block marks a
// track we computed (Mio from the separation state), not fitted to data.
export function orbitPhasesOf(po) {
  return po.phases.map((ph) => ({
    t0: daysSinceJ2000(parseFlightDate(ph.start)), t1: daysSinceJ2000(parseFlightDate(ph.end)),
    epochDays: ph.epochDays, elements: ph.elements,
  }));
}
const _orbiterCache = registerCache({}, 'all');
export function getPlanetOrbiters(primary) {
  if (_orbiterCache[primary]) return _orbiterCache[primary];
  const list = [];
  const add = (key, po, extra) => {
    if (!po || po.primaryBody !== primary || !po.phases || !po.phases.length) return;
    const phases = orbitPhasesOf(po);
    list.push({ kind: "orbit", key, color: flightColor(key), phases, ...extra,
                calculated: !!po.calculated, tStart: phases[0].t0, tEnd: phases[phases.length - 1].t1 });
  };
  listFlights().forEach((key) => {
    const raw = getRaw(key);
    if (!raw) return;
    add(key, raw.planetOrbit, { name: raw.name });
    // engine 0.22.0: sub-craft orbit phases (craft[].planetOrbit)
    (raw.craft || []).forEach((c) => {
      if (c.role === 'sub-craft' && c.planetOrbit) add(key, c.planetOrbit, { craftKey: c.key, name: c.shortName || c.name });
    });
  });
  return (_orbiterCache[primary] = list);
}
export function orbiterPhaseAt(orb, t) {
  const ph = orb.phases;
  if (t < ph[0].t0 || t > ph[ph.length - 1].t1) return null;
  let lo = 0, hi = ph.length - 1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (ph[mid].t0 <= t) lo = mid; else hi = mid - 1; }
  return ph[lo];
}
export function orbiterOffsetKm(phase, t) {
  return computeSatelliteOffset(phase.elements, t - phase.epochDays).posAU.map((v) => v * AU_KM);
}

// Every mission shown in a system: arc-by-arc tours and fitted orbiters.
export function getSystemMissions(primary) {
  return getPlanetTours(primary).concat(getPlanetOrbiters(primary));
}
// engine 0.22.0: a flight can have several system missions (the composite's
// orbit to a separation, then its sub-craft's): the one flying at t (the
// first listed, the primary's, when two are), else the first of the flight.
export function systemMissionFor(primary, key, t) {
  const ms = getSystemMissions(primary).filter((m) => m.key === key);
  return ms.find((m) => (m.kind === 'orbit' ? !!orbiterPhaseAt(m, t) : t >= m.tStart && t <= m.tEnd)) || ms[0] || null;
}
export function missionOffsetKm(m, t) {
  if (m.kind === "orbit") { const ph = orbiterPhaseAt(m, t); return ph ? orbiterOffsetKm(ph, t) : null; }
  return tourOffsetKm(m, t);
}

// Engine 0.30.0: a flyby on a Sun-centred path (New Horizons at Jupiter and
// Pluto, Parker at Venus) is a "pass": the flight's own path minus the
// planet's, sampled while the craft is within PASS_REACH of it, in a tour's
// shape so the system views draw both alike. Which flights have one, and
// when: { Jupiter: [closest approach, sim days], ... } from the timeline's
// flybys that carry a clock time (audited flights), or the index's
// derived.passes. Planets with planet-centred legs have a tour instead;
// Earth's view draws craft its own way.
export function flightPasses(raw) {
  if (raw.derived && raw.derived.passes) return raw.derived.passes;
  const out = {};
  if (raw.schemaVersion !== 2) return out;
  for (const e of raw.timeline || []) {
    if (e.kind !== 'flyby' || !e.body || !/T\d\d:\d\d/.test(e.start || '')) continue;
    const P = SYSTEM_VIEW_PRIMARIES.find((n) => n.toLowerCase() === e.body.toLowerCase());
    if (!P || P === 'Earth' || (raw.legs || []).some((l) => l.type === 'planetocentric' && l.primaryBody === P)) continue;
    (out[P] = out[P] || []).push(daysSinceJ2000(parseFlightDate(e.start)));
  }
  return out;
}
// How far out a pass is drawn (km): eight times the outermost drawn moon's
// orbit, or 300 planet radii if that is more.
export function passReachKm(primary) {
  return Math.max(300 * systemPrimary(primary).radiusKm, ...systemMoons(primary).map((m) => 8 * m.elements.aKm));
}
function passOffsetKm(key, primary, t) {
  const p = flightPositionAt(key, t);
  if (!p) return null;
  const c = systemPrimary(primary).helio(t);
  return [0, 1, 2].map((j) => (p[j] - c[j]) * AU_KM);
}
const _passCache = registerCache({}, 'all');
const PASS_MAX_DAYS = 30;
function planetPasses(primary) {
  const gen = planetFixesGeneration(); // a planet-fix chunk moves the planet
  if (_passCache[primary] && _passCache[primary].gen === gen) return _passCache[primary].list;
  const reach = passReachKm(primary), list = [];
  listFlights().forEach((key) => {
    const raw = getRaw(key);
    const times = raw && flightPasses(raw)[primary];
    if (!times || pathPending(raw)) return;
    if (!times.map((tc) => coastsReady(key, tc - PASS_MAX_DAYS, tc + PASS_MAX_DAYS)).every(Boolean)) return; // made when they are in
    times.forEach((tc) => {
      const at = (t) => { const o = passOffsetKm(key, primary, t); return o && [t, o[0], o[1], o[2]]; };
      const r = (p) => Math.hypot(p[1], p[2], p[3]);
      const mid = at(tc);
      if (!mid || r(mid) > reach) return;
      // Where the craft crosses the reach, either side, by bisection.
      const edge = (dir) => {
        let a = 0, b = 1 / 24;
        for (; b < PASS_MAX_DAYS; b *= 1.5) { const p = at(tc + dir * b); if (!p || r(p) > reach) break; a = b; }
        b = Math.min(b, PASS_MAX_DAYS);
        for (let k = 0; k < 20; k++) { const m = (a + b) / 2, p = at(tc + dir * m); if (p && r(p) <= reach) a = m; else b = m; }
        return tc + dir * a;
      };
      const t0 = edge(-1), t1 = edge(1);
      const pts = [at(t0)];
      const refine = (a, b, depth) => {
        const m = at((a[0] + b[0]) / 2);
        const d = Math.hypot(...[1, 2, 3].map((j) => m[j] - (a[j] + b[j]) / 2));
        if (depth < 10 && d > 0.004 * r(m)) { refine(a, m, depth + 1); refine(m, b, depth + 1); } else pts.push(b);
      };
      let prev = pts[0];
      for (let k = 1; k <= 16; k++) { const cur = at(t0 + (k / 16) * (t1 - t0)); refine(prev, cur, 0); prev = cur; }
      list.push({ kind: 'tour', pass: primary, key, name: raw.name, color: flightColor(key), pts, tStart: t0, tEnd: t1,
                  events: [{ kind: 'peri', t: tc }] });
    });
  });
  _passCache[primary] = { gen, list };
  return list;
}

// A tour's craft at t, km from the planet's centre, or null when not there.
export function tourOffsetKm(tour, t) {
  if (tour.pass) return t >= tour.tStart && t <= tour.tEnd ? passOffsetKm(tour.key, tour.pass, t) : null;
  const st = planetocentricStateAt(tour.key, t);
  return st ? st.offsetKm : null;
}

const _tourCache = registerCache({}, 'all');

// Flights with planetocentric legs around `primary`, with a cached,
// pre-sampled path (km, primary frame) and their flyby/periapsis events.

// Apoapsis times of a tour: the farthest sample between each pair of
// consecutive periapses. Bounds for "current orbit" windows. Cached on
// the tour object.
export function tourApoTimes(tour) {
  if (tour.apoTimes) return tour.apoTimes;
  const peri = tour.events.filter((e) => e.kind === 'peri').map((e) => e.t).sort((a, b) => a - b);
  const apo = [];
  let j = 0;
  for (let i = 0; i + 1 < peri.length; i++) {
    let best = null, bestR = -1;
    while (j < tour.pts.length && tour.pts[j][0] < peri[i]) j++;
    for (let k = j; k < tour.pts.length && tour.pts[k][0] <= peri[i + 1]; k++) {
      const p = tour.pts[k];
      const r = p[1] * p[1] + p[2] * p[2] + p[3] * p[3];
      if (r > bestR) { bestR = r; best = p[0]; }
    }
    if (best !== null) apo.push(best);
  }
  return (tour.apoTimes = apo);
}

// [start, end] of the revolution containing t: the apoapses either side
// (the tour's own start/end where there's none).
export function tourCurrentOrbitWindow(tour, t) {
  const apo = tourApoTimes(tour);
  let a = tour.tStart, b = tour.tEnd;
  for (const x of apo) {
    if (x <= t) a = x;
    else { b = x; break; }
  }
  return [a, b];
}

export function getPlanetTours(primary) {
  return legTours(primary).concat(planetPasses(primary));
}
function legTours(primary) {
  if (_tourCache[primary]) return _tourCache[primary];
  const tours = [];
  listFlights().forEach((key) => {
    const raw = getRaw(key);
    if (!raw || !isMultiLeg(raw)) return;
    const idx = [];
    raw.legs.forEach((l, i) => { if (l.type === 'planetocentric' && l.primaryBody === primary) idx.push(i); });
    if (!idx.length) return;
    const pts = []; // [t, x, y, z]
    const events = [];
    idx.forEach((i) => {
      const leg = raw.legs[i];
      const solved = getSolvedPlanetocentricLeg(key, i);
      // Even time steps alone leave long straight chords where a leg
      // spans very different speeds (e.g. 8 days from 4 RJ out to 68 RJ
      // just after a perijove), so each step is bisected until its
      // midpoint sits within ~0.2 deg of the chord, seen from the primary.
      const at = (t) => { const p = planetocentricOffsetKm(solved, t); return [t, p[0], p[1], p[2]]; };
      const refine = (a, b, depth) => {
        const m = at((a[0] + b[0]) / 2);
        const dx = m[1] - (a[1] + b[1]) / 2, dy = m[2] - (a[2] + b[2]) / 2, dz = m[3] - (a[3] + b[3]) / 2;
        if (depth < 10 && Math.hypot(dx, dy, dz) > 0.004 * Math.hypot(m[1], m[2], m[3])) {
          refine(a, m, depth + 1); refine(m, b, depth + 1);
        } else pts.push(b);
      };
      const N = 16;
      let prev = at(solved.t0);
      if (!pts.length) pts.push(prev);
      for (let k = 1; k <= N; k++) {
        const cur = at(solved.t0 + (k / N) * (solved.t1 - solved.t0));
        refine(prev, cur, 0);
        prev = cur;
      }
      const moon = planetocentricEndpointMoon(leg.toBody);
      if (moon) {
        events.push({ kind: 'flyby', t: solved.t1, moon, altKm: leg.flybyAltKm,
                      pos: planetocentricOffsetKm(solved, solved.t1), date: leg.arrivalDate });
      } else if (leg.periapsisAltKm !== undefined) {
        events.push({ kind: 'peri', t: solved.t1, altKm: leg.periapsisAltKm, date: leg.arrivalDate });
      }
    });
    const first = raw.legs[idx[0]], last = raw.legs[idx[idx.length - 1]];
    tours.push({
      kind: "tour", key, name: raw.name, color: flightColor(key), pts, events,
      tStart: daysSinceJ2000(parseFlightDate(first.departDate)),
      tEnd: daysSinceJ2000(parseFlightDate(last.arrivalDate)),
    });
  });
  return (_tourCache[primary] = tours);
}

// v2 (P3.1b, engine 0.2.0): Lagrange points around a system's primary, in
// km from its centre (the system views' frame), for drawing and following.
// Sun-planet L1/L2/L4/L5 from getLagrangePositions at the exact time t --
// NOT getCachedLagrange, whose once-per-day planet position is off by up to
// a day of orbital motion (~2.6 million km for Earth), harmless at Solar
// System scale but larger than L1's own distance in a planet's frame.
export function sunPlanetLagrangeKm(primary, t) {
  const pp = computeStateVector(PLANET_ELEMENTS[primary], t).pos;
  const L = getLagrangePositions(pp, PLANET_META[primary].hillRadiusAU);
  const out = {};
  for (const k of ['L1', 'L2', 'L4', 'L5']) out[k] = [0, 1, 2].map((j) => (L[k][j] - pp[j]) * AU_KM);
  return out;
}
// Earth-Moon L1/L2/L4/L5 (km from Earth's centre), the same Hill-radius
// construction getLagrangePositions uses for the Sun and a planet, with
// Earth as the central body and the Moon's distance at t.
export function earthMoonLagrangeKm(t) {
  const m = computeSatelliteOffset(MOON_ELEMENTS, t).posAU.map((v) => v * AU_KM);
  const r = Math.hypot(m[0], m[1], m[2]);
  const hill = r * Math.cbrt(MOON_META.gmKm3S2 / (3 * PLANET_META.Earth.gmKm3S2));
  return getLagrangePositions(m, hill);
}
