// departure.js -- physical Earth departures for the Earth system view:
// launch site -> ascent -> parking orbit -> departure hyperbola (or an
// Earth-centred Lambert arc to the first near-Earth fix) -> hand-off to the
// flight's own path. A rocket that went straight out climbs to the end of its
// last burn instead (engine 0.39.0). New in v2 (engine 0.3.0, P3.1c); v1 has no counterpart:
// its flights leave from Earth's centre on the first heliocentric leg.
//
// Nothing here changes the flight data or any other engine result: the
// Solar System view and parity still use the legs as they are. Only the
// Earth view replaces the first hours-to-days of a departure with this.
//
// Units: km, days, ecliptic J2000, Earth-centred. Two-body propagation
// reuses the engine's solvers through planetocentric.js's units trick
// (lengths in primaryUnitKm('Earth') make Earth's GM equal GM_SUN_AU3_DAY2),
// exactly as planet-centred legs do.

import { getRaw, registerCache } from './registry.js';
import { AU_KM, D2R, SEC_PER_DAY } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { computeStateVector, stateVectorToElements } from './kepler.js';
import { solveLambertUniversal } from './lambert.js';
import { PLANET_ELEMENTS, PLANET_META } from './bodies.js';
import { computeFlightPosition, computeGeocentricOffsetKm, geocentricLegElements, getLegBoundaries, getSolvedFlight, isMultiLeg, flightPositionAt, launchWaypoint } from './flights.js';
import { primaryUnitKm, sunPlanetLagrangeKm } from './planetocentric.js';
import { BODY_ROTATION, iauBodyAxes } from './axes.js';
import { coastsReady } from './coastlegs.js';

// ---- model constants
export const PARKING_ALT_KM = 200;       // typical low parking orbit (Delta II, Atlas V ~185-200 km)
export const ASCENT_DAYS = 10 / 1440;    // ~10 min of powered flight to orbit
export const ASCENT_DOWNRANGE_DEG = 17;  // ~15-20 deg downrange at insertion
// The most one climb to an injection may take, and how far round Earth.
const MAX_CLIMB_DAYS = 30 / 1440, MAX_CLIMB_DEG = 40;
// A first known point closer than this to Earth (e.g. Horizons starting a
// few hours after launch) is hit exactly by an Earth-centred Lambert arc.
export const NEAR_FIX_KM = 2e6;
const EARTH_GM_KM3_DAY2 = () => PLANET_META.Earth.gmKm3S2 * SEC_PER_DAY * SEC_PER_DAY;
const RE = () => PLANET_META.Earth.radiusKm;

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => { const m = norm(a) || 1; return [a[0] / m, a[1] / m, a[2] / m]; };
const add = (a, b, s = 1) => [a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2]];
const scale = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
// Rotate v about unit axis n by angle th (Rodrigues).
const rot = (v, n, th) => {
  const c = Math.cos(th), s = Math.sin(th), k = cross(n, v), d = dot(n, v);
  return [0, 1, 2].map((j) => v[j] * c + k[j] * s + n[j] * d * (1 - c));
};

// ---- Earth orientation
// Earth's body-fixed axes at day t from the IAU rotation model
// (BODY_ROTATION.Earth: W = 190.147 + 360.9856235 d, the Earth rotation
// angle; pole fixed at J2000, so precession, ~0.014 deg/yr, is ignored).
// A copy of the table entry: iauBodyAxes keeps a spin-hold angle on it.
function earthAxes(t) { return iauBodyAxes({ ...BODY_ROTATION.Earth }, t); }

// Unit vector (ecliptic J2000) of a point on Earth at latitude/longitude
// (deg; geocentric latitude, the <0.2 deg geodetic difference ignored).
export function earthSurfaceDir(latDeg, lonDeg, t) {
  const [x, y, z] = earthAxes(t);
  const cl = Math.cos(latDeg * D2R), sl = Math.sin(latDeg * D2R);
  const co = Math.cos(lonDeg * D2R), so = Math.sin(lonDeg * D2R);
  return [0, 1, 2].map((j) => cl * co * x[j] + cl * so * y[j] + sl * z[j]);
}
// Inverse: latitude/longitude (deg) under an Earth-centred vector at t.
export function earthLatLon(v, t) {
  const [x, y, z] = earthAxes(t);
  const r = norm(v);
  return { lat: Math.asin(dot(v, z) / r) / D2R, lon: Math.atan2(dot(v, y), dot(v, x)) / D2R };
}

// ---- launch site and time: which case applies
// table = data/catalog/launch_sites.json ({sites, flights, agencyDefaults}).
// Returns {site: {id, name, lat, lon}, siteCase: 'given'|'assumed'|'equator'}.
//   given:   the flight file names the site (table.flights[key]);
//   assumed: the launching agency's usual deep-space site for the era
//            (table.agencyDefaults, first rule matching in priority order);
//   equator: nothing known (no table or no agency): 0 N 0 E, flagged.
export function resolveLaunchSite(key, table, launchDays) {
  const raw = getRaw(key) || {};
  const sites = (table && table.sites) || {};
  const given = table && table.flights && table.flights[key];
  if (given && sites[given.site]) return { site: { id: given.site, ...sites[given.site] }, siteCase: 'given' };
  const ags = raw.agencies || [];
  const date = launchDays;
  for (const rule of (table && table.agencyDefaults) || []) {
    if (!ags.includes(rule.agency)) continue;
    const before = rule.before ? daysSinceJ2000(parseFlightDate(rule.before)) : Infinity;
    const after = rule.from ? daysSinceJ2000(parseFlightDate(rule.from)) : -Infinity;
    if (date < before && date >= after && sites[rule.site]) return { site: { id: rule.site, ...sites[rule.site] }, siteCase: 'assumed' };
  }
  return { site: { id: null, name: 'Equator (unknown site)', lat: 0, lon: 0 }, siteCase: 'equator' };
}

// The flight's launch: first position leg (lambert from Earth, or an
// Earth geocentric_orbit) or a flat flight from Earth. null otherwise
// (e.g. a path that starts at L2). timeGiven: the date string has a time
// of day other than 00:00:00 (00:00 placeholders count as date-only).
// kind 'injection': the first leg starts at a calculated launch waypoint
// (no trajectory data): the injection, minutes after its `liftoff`.
function launchInfo(key) {
  const raw = getRaw(key);
  if (!raw) return null;
  if (!isMultiLeg(raw)) {
    if (raw.launchBody !== 'Earth' || !raw.launchDate) return null;
    const f = getSolvedFlight(key);
    return { kind: 'helio', t0: f.launchDays, dateStr: raw.launchDate, legIndex: null, tArr: f.arrivalDays };
  }
  const b = getLegBoundaries(key).find((x) => x.type === 'lambert' || x.type === 'geocentric_orbit' || x.type === 'planetocentric' || x.type === 'planet_stay');
  if (!b) return null;
  const leg = raw.legs[b.index];
  if (b.type === 'geocentric_orbit' && (leg.primaryBody || 'Earth') === 'Earth') {
    return { kind: 'geo', t0: b.dDays, dateStr: leg.departDate, leg, legIndex: b.index, tArr: b.aDays };
  }
  const wp = launchWaypoint(raw);
  if (b.type === 'lambert' && wp && wp.body === 'Earth' && wp.liftoff) {
    return { kind: 'injection', t0: b.dDays, dateStr: wp.liftoff, tL: daysSinceJ2000(parseFlightDate(wp.liftoff)) };
  }
  if (b.type !== 'lambert' || leg.fromBody !== 'Earth') return null;
  const inj = raw.launch && raw.launch.directInjection;
  return { kind: 'helio', t0: b.dDays, dateStr: leg.departDate, legIndex: b.index, tArr: b.aDays, toBody: leg.toBody,
    tInj: inj && inj.t ? daysSinceJ2000(parseFlightDate(inj.t)) : null };
}
function hasTimeOfDay(s) { return /T\d\d:\d\d/.test(s) && !/T00:00(:00(\.0+)?)?Z?$/.test(s); }

// ---- two-body Earth-centred arcs through the engine's solvers
function elementsFromState(rKm, vKmDay, epochDays) {
  const L = primaryUnitKm('Earth');
  const el = stateVectorToElements(scale(rKm, 1 / L), scale(vKmDay, 1 / L));
  return { L, elements: { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M, epochDays } };
}
const arcPos = (arc, t) => (arc.iDir ? scale(rot(arc.iDir, arc.n, arc.nPark * (t - arc.tI)), arc.rp)
  : scale(computeFlightPosition({ elements: arc.elements }, t), arc.L));

// Sun-Earth L1/L2 (km from Earth) at t.
const sunLKm = (name, t) => sunPlanetLagrangeKm('Earth', t)[name.replace('Earth_', '')];

function earthHelioState(t) { return computeStateVector(PLANET_ELEMENTS.Earth, t); }
function existingKm(key, t) {
  const p = flightPositionAt(key, t);
  if (!p) return null;
  const e = earthHelioState(t).pos;
  return [(p[0] - e[0]) * AU_KM, (p[1] - e[1]) * AU_KM, (p[2] - e[2]) * AU_KM];
}

// The ascent: powered flight isn't modelled (no thrust, drag or steering
// data). An estimate stands in: the craft rises to the parking altitude
// while moving ASCENT_DOWNRANGE_DEG downrange along the parking plane,
// altitude rising fast and downrange growing as f^2 (vertical rise, then
// pitch-over), over ASCENT_DAYS. Drawn dashed for that reason.
// A direct ascent (m.rate, below) ends at a known height and speed, and meets
// both, so the climb runs into the path without a corner: the same rise to
// the parking altitude in ASCENT_DAYS, then up to the end by a power of the
// time; the angle by the cubic that starts at rest on the pad.
function ascentPos(m, t) {
  const f = Math.max(0, Math.min(1, (t - m.tL) / (m.tI - m.tL)));
  if (m.rate) {
    const T = m.tI - m.tL, w = m.rate.angle * T, ang = f * f * (3 * m.ascentAngle - w) + f * f * f * (w - 2 * m.ascentAngle);
    const more = m.rIns - RE() - PARKING_ALT_KM, rise = Math.sin(Math.min(1, f * T / ASCENT_DAYS) * Math.PI / 2);
    return scale(rot(m.siteDir, m.ascentAxis, ang), RE() + PARKING_ALT_KM * rise + more * f ** (m.rate.up * T / more));
  }
  const ang = m.ascentAngle * f * f;
  const r = RE() + (m.rIns - RE()) * Math.sin(f * Math.PI / 2);
  return scale(rot(m.siteDir, m.ascentAxis, ang), r);
}

// Launch azimuth (deg from north, clockwise) of motion dir d at site s.
function azimuthAt(s, d, t) {
  const z = earthAxes(t)[2];
  const east = unit(cross(z, s)), north = cross(s, east);
  return Math.atan2(dot(d, east), dot(d, north)) / D2R;
}

// Straight out, no parking orbit: one climb from the pad to the end of the
// last burn (info.tInj, published), then the craft's own path. Where that burn
// ended isn't published, so it is worked back: the Earth-centred arc through
// the path's first two points near Earth, followed back to that time. null
// if the path has no such points, or the arc doesn't fit a climb.
function directAscent(key, info, site) {
  const tL = info.t0, tI = info.tInj, legs = getRaw(key).legs, pts = [];
  if (!(tI > tL && tI - tL < MAX_CLIMB_DAYS) || info.legIndex === null) return null;
  for (let i = info.legIndex; i < legs.length && pts.length < 2; i++) {
    const l = legs[i];
    if (l.type !== 'lambert' || !l.toBody || !l.toBody.fixedPos) break;
    const t = daysSinceJ2000(parseFlightDate(l.arrivalDate)), km = existingKm(key, t);
    if (!km || norm(km) >= NEAR_FIX_KM) break;
    if (t >= tI) pts.push({ t, km, kind: 'fix' });
  }
  if (pts.length < 2) return null;
  const [a, b] = pts, L = primaryUnitKm('Earth'), r1 = scale(a.km, 1 / L), z = earthAxes(tL)[2], s = earthSurfaceDir(site.lat, site.lon, tL);
  for (const shortWay of [true, false]) {
    let sol;
    try { sol = solveLambertUniversal(r1, scale(b.km, 1 / L), b.t - a.t, shortWay); } catch { sol = null; }
    if (!sol || !sol.v1 || !sol.v1.every(Number.isFinite) || dot(cross(r1, sol.v1), z) < 0) continue;   // eastward, like the launch
    const arc = elementsFromState(a.km, scale(sol.v1, L), a.t);
    const at = arcPos(arc, tI), rI = norm(at), h = 1 / 86400, up = (norm(arcPos(arc, tI + h)) - norm(arcPos(arc, tI - h))) / (2 * h);
    let low = Infinity;
    for (let j = 0; j <= 200; j++) low = Math.min(low, norm(arcPos(arc, tI + (j / 200) * (b.t - tI))));
    if (low < RE() + PARKING_ALT_KM || up <= 0) continue;
    const u = unit(at), axis = unit(cross(s, u)), v = scale(add(arcPos(arc, tI + h), arcPos(arc, tI - h), -1), 1 / (2 * h));
    if (dot(axis, z) < 0) continue;
    const m = { kind: 'direct', tL, tI, tDep: tI, tEnd: b.t, tArc: b.t, tCover0: tL, siteDir: s, rIns: rI, ascentAxis: axis,
      ascentAngle: Math.acos(Math.max(-1, Math.min(1, dot(s, u)))), rate: { up, angle: dot(v, cross(axis, u)) / rI },
      arc, fix: b, handoff: b, insertion: at, injectionKmS: norm(v) / SEC_PER_DAY };
    m.launchAzimuthDeg = azimuthAt(s, cross(axis, s), tL);
    if (tI - tL > ASCENT_DAYS && m.rate.angle > 0 && m.rate.angle * (tI - tL) <= 3 * m.ascentAngle) return m;   // the angle only grows
  }
  return null;
}

const _depCache = registerCache({});

// The departure model of a flight, or null (not launched from Earth).
// opts: {table} (launch_sites.json), {site: {lat, lon, name}}, {launchTime: day}.
// kind 'direct': launch.directInjection.t in the flight's data says the
// rocket went straight out and when its last burn ended (no parking orbit).
// Returns { key, siteCase, timeCase, site, kind, tL, tI, tDep, tEnd, tCover0,
//           posKm(t), samples(), handoff, fix, notes, calculated }.
// calculated: true (else absent) on a flight with no trajectory data: it
// climbs from the pad straight to the start of its calculated path (kind
// 'injection', no parking orbit), and all of it is to be marked calculated.
export function getDepartureModel(key, opts = {}) {
  const ck = key + ':' + (opts.site ? opts.site.lat + ',' + opts.site.lon : '') + ':' + (opts.launchTime || '') + ':' + (opts.table ? 't' : '');
  if (ck in _depCache) return _depCache[ck];
  const info = launchInfo(key);
  if (!info) return (_depCache[ck] = null);
  // Made from the path's first two stretches: not before they are solved (engine 0.41.0).
  const first = isMultiLeg(getRaw(key)) ? getLegBoundaries(key).filter((b) => b.type === 'lambert').slice(0, 2) : [];
  if (first.length && !coastsReady(key, info.t0, first[first.length - 1].aDays)) return null;
  const res = opts.site ? { site: opts.site, siteCase: 'given' } : resolveLaunchSite(key, opts.table, info.t0);
  const site = res.site;
  const mu = EARTH_GM_KM3_DAY2();
  const rp = RE() + PARKING_ALT_KM;
  const nPark = Math.sqrt(mu / (rp * rp * rp)); // rad/day
  const timeGiven = opts.launchTime !== undefined || hasTimeOfDay(info.dateStr);
  const m = { key, site, siteCase: res.siteCase, timeCase: timeGiven ? 'given' : 'inferred', kind: null, notes: [] };
  const dayStart = Math.floor(info.t0 - 0.5) + 0.5; // 00:00 UTC of the launch date

  if (info.kind === 'injection') {
    // Direct ascent: from the pad at liftoff to where the calculated path
    // starts, in the time between them. The path was solved to leave from
    // this pad (tools/anchor_path.py, "pad"), so nothing has to be caught
    // up and no coast invented. A waypoint further off than one climb can
    // reach isn't an injection from here: no departure, rather than a wrong one.
    const tL = info.tL, tI = info.t0, s = earthSurfaceDir(site.lat, site.lon, tL), at = existingKm(key, tI);
    const ang = at ? Math.acos(Math.max(-1, Math.min(1, dot(s, unit(at))))) : Infinity;
    if (!(tI > tL && tI - tL < MAX_CLIMB_DAYS && ang < MAX_CLIMB_DEG * D2R)) return (_depCache[ck] = null);
    Object.assign(m, { kind: 'injection', calculated: true, tL, tI, tDep: tI, tEnd: tI, tCover0: tL, siteDir: s, rIns: norm(at),
      ascentAngle: ang, ascentAxis: unit(cross(s, unit(at))), insertion: at });
    m.launchAzimuthDeg = azimuthAt(s, cross(m.ascentAxis, s), tL);
    m.posKm = (t) => (t < m.tL || t > m.tEnd ? null : ascentPos(m, t));
    m.samples = () => sampleModel(m, key);
    return (_depCache[ck] = m);
  }

  if (info.kind === 'geo') {
    // Orbit raising already modelled (Mangalyaan, Aditya-L1): the launch
    // inserts into the first geocentric_orbit leg at one of its perigee
    // passes and ends there. Which pass: the one the site, ASCENT_DAYS
    // earlier, sits closest to ASCENT_DOWNRANGE_DEG behind (a 00:00
    // placeholder epoch counts as date-only, so the time is inferred).
    const el = geocentricLegElements(info.leg, RE());
    const P = 2 * Math.PI * Math.sqrt(el.aKm ** 3 / mu);
    const peri = (t) => computeGeocentricOffsetKm(el, t, mu);
    let best = null;
    for (let k = 0; info.t0 + k * P <= info.tArr; k++) {
      const tI = info.t0 + k * P, tL = timeGiven ? info.t0 - ASCENT_DAYS : tI - ASCENT_DAYS;
      if (timeGiven && k > 0) break;
      const s = earthSurfaceDir(site.lat, site.lon, tL), p = unit(peri(tI));
      const ang = Math.acos(Math.max(-1, Math.min(1, dot(s, p))));
      const score = Math.abs(ang - ASCENT_DOWNRANGE_DEG * D2R);
      if (!best || score < best.score) best = { score, tI, tL, s, p, ang };
    }
    Object.assign(m, { kind: 'geo', tL: best.tL, tI: best.tI, tDep: best.tI, tEnd: best.tI, tCover0: Math.min(info.t0, best.tL),
      siteDir: best.s, rIns: norm(peri(best.tI)), ascentAngle: best.ang,
      ascentAxis: unit(cross(best.s, best.p)), insertion: peri(best.tI) });
    if (best.ang > 40 * D2R) m.notes.push(`ascent spans ${(best.ang / D2R).toFixed(0)} deg (no perigee pass lines up with the site)`);
    m.posKm = (t) => (t < m.tL || t > m.tEnd ? null : ascentPos(m, t));
    m.samples = () => sampleModel(m, key);
    return (_depCache[ck] = m);
  }

  if (info.tInj) {
    const d = directAscent(key, info, site);
    if (d) {
      Object.assign(m, d);
      m.posKm = (t) => (t < m.tL || t > m.tEnd ? null : t < m.tI ? ascentPos(m, t) : arcPos(m.arc, t));
      m.samples = () => sampleModel(m, key);
      return (_depCache[ck] = m);
    }
    m.notes.push('went straight out, but its path has no two points near Earth to follow back to the injection: a parking orbit is shown instead');
  }

  // Heliocentric first leg: v-infinity from the engine's solved leg.
  // v-infinity = the leg's heliocentric departure velocity minus Earth's,
  // taken from the path the engine actually draws (heliocentric minus
  // Earth, leaving Earth's centre at t0) over its first ~2.4 h, so it
  // follows whichever solution the engine uses (plain Lambert or the
  // gravity-assist chain's).
  const DV = 0.1;
  const x0 = existingKm(key, info.t0), x1 = existingKm(key, info.t0 + DV);
  const vInf = x0 && x1 ? scale(add(x1, x0, -1), 1 / DV) : [0, 0, 0]; // km/day
  const vInfMag = norm(vInf);
  if (vInfMag < 0.005 * SEC_PER_DAY) { // < 5 m/s: the leg doesn't leave Earth (degenerate solution)
    m.notes.push(`leg 0 barely leaves Earth (v-infinity ${(vInfMag / SEC_PER_DAY * 1000).toFixed(1)} m/s): no departure modelled`);
    return (_depCache[ck] = null);
  }
  const uInf = unit(vInf);
  const zE = earthAxes(info.t0)[2];

  // Parking plane through the site and v-infinity, prograde (eastward)
  // where possible: the motion at the site has an eastward component.
  const planeAt = (tL) => {
    const s = earthSurfaceDir(site.lat, site.lon, tL);
    let n = unit(cross(s, uInf));
    if (dot(cross(n, s), cross(zE, s)) < 0) n = scale(n, -1);
    return { s, n, az: azimuthAt(s, cross(n, s), tL) };
  };
  // Launch time: given, or inferred on the launch date as the moment the
  // site rotates into a departure plane flown due east (azimuth nearest
  // 90 deg): the reason launch windows exist (least plane change, most
  // help from Earth's spin).
  let tL;
  if (timeGiven) tL = opts.launchTime !== undefined ? opts.launchTime : info.t0;
  else {
    let bestT = dayStart, bestS = Infinity;
    for (let k = 0; k < 288; k++) {
      const tt = dayStart + k / 288;
      const sc = Math.abs(planeAt(tt).az - 90);
      if (sc < bestS) { bestS = sc; bestT = tt; }
    }
    tL = bestT;
  }
  const { s, n, az } = planeAt(tL);
  m.launchAzimuthDeg = az;
  const tI = tL + ASCENT_DAYS;
  const iDir = rot(s, n, ASCENT_DOWNRANGE_DEG * D2R);
  // The circular parking orbit is propagated as a rotation about its
  // normal at the mean motion (exact for two-body circular motion):
  // stateVectorToElements sets w = nu = 0 when e < 1e-12, which would put
  // a circular orbit's every epoch on its node.
  const park = { tI, iDir, n, rp, nPark };

  // Departure hyperbola: perigee on the parking orbit, outgoing asymptote
  // along v-infinity: e = 1 + rp vinf^2 / mu, asymptote true anomaly
  // acos(-1/e), so perigee = v-infinity's direction turned back by it.
  const e = 1 + rp * vInfMag * vInfMag / mu;
  const nuInf = Math.acos(-1 / e);
  const pDir = rot(uInf, n, -nuInf);
  let theta = Math.atan2(dot(cross(iDir, pDir), n), dot(iDir, pDir));
  if (theta < 0) theta += 2 * Math.PI;
  let tDep = tI + theta / nPark;
  const Ppark = 2 * Math.PI / nPark;
  Object.assign(m, { tL, tI, siteDir: s, rIns: rp, ascentAngle: ASCENT_DOWNRANGE_DEG * D2R, ascentAxis: n, park,
    vInfKmS: vInfMag / SEC_PER_DAY, planeNormal: n });

  // The departure hyperbola (perigee speed from v-infinity) and when it
  // reaches a given radius (monotonic after perigee).
  const vp = Math.sqrt(vInfMag * vInfMag + 2 * mu / rp);
  const hypFrom = (td) => elementsFromState(scale(pDir, rp), scale(cross(n, pDir), vp), td);
  const soi = PLANET_META.Earth.soiRadiusAU * AU_KM;
  const hypTime = (R) => {
    const h = hypFrom(0);
    let lo = 0, hi = 1;
    while (norm(arcPos(h, hi)) < R && hi < 400) hi *= 2;
    for (let it = 0; it < 50; it++) { const mid = (lo + hi) / 2; if (norm(arcPos(h, mid)) < R) lo = mid; else hi = mid; }
    return hi;
  };
  const tSoi = hypTime(soi);

  // The hand-off: the flight's own path (heliocentric minus Earth) at
  //  - the first leg's end, when that point is near Earth (within
  //    NEAR_FIX_KM: a Horizons fix a few hours after launch, Sun-Earth
  //    L1/L2, the Moon of a lunar swing-by), so the arc passes through it;
  //  - otherwise the moment the hyperbola reaches the sphere of influence
  //    (or the leg's end, if sooner).
  // An Earth-centred Lambert arc from the hyperbola's perigee to that
  // point, with the matching time of flight, replaces both the hyperbola
  // and any blending: the position is continuous at the hand-off by
  // construction. (Blending the hyperbola into the leg in time instead
  // folds back wherever the leg, which starts at Earth's centre at 00:00
  // of the launch date, runs ahead of or behind the hyperbola.)
  let fix = null;
  const endKm = Number.isFinite(info.tArr) ? existingKm(key, info.tArr) : null;
  // Sun-Earth L1/L2 targets are left out: reached ~100 days after launch,
  // where the Sun's pull matters, an Earth-only arc through them loops out
  // to ~2 million km and back; the SOI hand-off below suits them better.
  const isL = info.toBody === 'Earth_L1' || info.toBody === 'Earth_L2';
  const nearFix = (t, km) => (km && t > tDep && norm(km) < NEAR_FIX_KM && norm(km) > 2 * RE() ? { t, km, kind: 'fix' } : null);
  if (!isL) fix = nearFix(info.tArr, endKm);
  // Fixes during the ascent or the parking orbit (STEREO-A's Horizons record
  // runs back past its launch: a fix 8 minutes in) can't be the hand-off:
  // take the first later fix of the chain that the departure can reach.
  if (!isL && !fix && info.legIndex !== null) {
    const legs = getRaw(key).legs;
    for (let i = info.legIndex + 1; i < legs.length && !fix; i++) {
      const l = legs[i];
      if (l.type !== 'lambert' || !l.toBody || !l.toBody.fixedPos) break;
      const t = daysSinceJ2000(parseFlightDate(l.arrivalDate)), km = existingKm(key, t);
      if (!km || norm(km) >= NEAR_FIX_KM) break;
      fix = nearFix(t, km);
    }
  }
  const handoffAt = (td) => {
    if (fix) return fix;
    const tH = Number.isFinite(info.tArr) ? Math.min(td + tSoi, info.tArr) : td + tSoi;
    const km = existingKm(key, tH);
    return km ? { t: tH, km, kind: 'soi' } : null;
  };
  const L = primaryUnitKm('Earth');
  // An Earth-centred Lambert arc from perigee at td to km at tH, prograde
  // with the parking orbit and never below the surface; maxR (optional)
  // also rejects arcs that loop out past it. null if none.
  const lambertArc = (td, tH, km, maxR) => {
    const r1 = scale(pDir, rp / L), r2 = scale(km, 1 / L);
    for (const shortWay of [true, false]) {
      let sol;
      try { sol = solveLambertUniversal(r1, r2, tH - td, shortWay); } catch { sol = null; }
      if (!sol || !sol.v1 || !sol.v1.every(Number.isFinite)) continue;
      if (dot(cross(r1, sol.v1), n) < 0) continue;
      const el = stateVectorToElements(r1, sol.v1);
      const cand = { L, elements: { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M, epochDays: td } };
      let ok = true;
      for (let j = 1; j < 400 && ok; j++) {
        const r = norm(arcPos(cand, td + (j / 400) * (tH - td)));
        if (r < RE() || (maxR && r > maxR)) ok = false;
      }
      if (ok) return cand;
    }
    return null;
  };
  let arc = null, hand = null;
  if (isL && endKm) {
    // Sun-Earth L1/L2: the longest Earth-centred arc (≤ the leg's time of
    // flight) that reaches the point without looping past it; from that
    // arrival to the leg's own arrival the craft is held at the point,
    // which moves with Earth around the Sun.
    const lpt = (tt) => sunLKm(info.toBody, tt);
    for (let k = 0; k < 3 && !arc; k++) {
      const td = tDep + k * Ppark;
      for (let tof = Math.floor(info.tArr - td); tof >= 5 && !arc; tof -= 1) {
        const a = lambertArc(td, td + tof, lpt(td + tof), 1.02 * norm(endKm));
        if (a) { arc = a; tDep = td; hand = { t: td + tof, km: lpt(td + tof), kind: 'lpoint', holdUntil: info.tArr, point: info.toBody }; }
      }
    }
  }
  for (let k = 0; k < 6 && !arc; k++) {
    const td = tDep + k * Ppark;
    const h = handoffAt(td);
    if (!h || td >= h.t) break;
    const a = lambertArc(td, h.t, h.km);
    if (a) { arc = a; hand = h; tDep = td; if (k) m.notes.push(`parking coast extended by ${k} revolution(s) to stay above the surface`); }
  }
  if (arc) {
    Object.assign(m, { kind: hand.kind, tDep, arc, tArc: hand.t, tEnd: hand.holdUntil || hand.t, fix: hand.kind === 'fix' ? hand : null, handoff: hand,
      tCover0: Math.min(info.t0, tL) });
    m.posKm = (t) => {
      if (t < m.tL || t > m.tEnd) return null;
      if (t < m.tI) return ascentPos(m, t);
      if (t < m.tDep) return arcPos(m.park, t);
      if (t > m.tArc) return sunLKm(hand.point, t);
      return arcPos(m.arc, t);
    };
    m.samples = () => sampleModel(m, key);
    return (_depCache[ck] = m);
  }
  m.notes.push('no Lambert arc to the hand-off point stays above the surface; hyperbola blended into the path instead');

  // Fallback: the hyperbola from perigee, blended into the flight's own
  // path between half the SOI and the SOI (or the first leg's end, if
  // sooner), weighted by smoothstep, so there's no jump.
  const hyp = hypFrom(tDep);
  let tB1 = tDep + tSoi, tB0 = tDep + hypTime(0.5 * soi);
  if (Number.isFinite(info.tArr) && tB1 > info.tArr) { tB1 = info.tArr; tB0 = Math.min(tB0, tDep + 0.5 * (tB1 - tDep)); }
  Object.assign(m, { kind: 'hyperbola', tDep, hyp, tB0, tB1, tEnd: tB1, tCover0: Math.min(info.t0, tL) });
  m.posKm = (t) => {
    if (t < m.tL || t > m.tEnd) return null;
    if (t < m.tI) return ascentPos(m, t);
    if (t < m.tDep) return arcPos(m.park, t);
    const h = arcPos(m.hyp, t);
    if (t <= m.tB0) return h;
    const x = existingKm(key, t);
    if (!x) return h;
    const u = (t - m.tB0) / (m.tB1 - m.tB0), w = u * u * (3 - 2 * u);
    return [0, 1, 2].map((j) => (1 - w) * h[j] + w * x[j]);
  };
  m.samples = () => sampleModel(m, key);
  return (_depCache[ck] = m);
}

// Time-tagged samples of the model, [t, x, y, z] (km), with
// .ascent = the estimated (dashed) part. The coast and the departure arc
// are bisected until each midpoint is within ~0.2 deg of its chord, seen
// from Earth (as getPlanetTours refines tour legs).
function sampleModel(m) {
  if (m._samples) return m._samples;
  const at = (t) => { const p = m.posKm(t); return p ? [t, p[0], p[1], p[2]] : null; };
  const ascent = [];
  for (let k = 0; k <= 32; k++) ascent.push(at(m.tL + (k / 32) * (m.tI - m.tL)));
  const flight = [];
  const r = (p) => Math.hypot(p[1], p[2], p[3]);
  const refine = (a, b, depth) => {
    const mid = at((a[0] + b[0]) / 2);
    const dx = mid[1] - (a[1] + b[1]) / 2, dy = mid[2] - (a[2] + b[2]) / 2, dz = mid[3] - (a[3] + b[3]) / 2;
    if (depth < 12 && Math.hypot(dx, dy, dz) > 0.004 * r(mid)) { refine(a, mid, depth + 1); refine(mid, b, depth + 1); }
    else flight.push(b);
  };
  if (m.tEnd > m.tI) {
    const knots = [m.tI, m.tDep, m.tB0, m.tArc, m.tEnd].filter((x) => x !== undefined && x >= m.tI && x <= m.tEnd)
      .filter((x, i, arr) => i === 0 || x > arr[i - 1]);
    let prev = at(m.tI);
    flight.push(prev);
    for (let i = 0; i + 1 < knots.length; i++) {
      const N = 24;
      for (let k = 1; k <= N; k++) {
        const cur = at(knots[i] + (k / N) * (knots[i + 1] - knots[i]));
        refine(prev, cur, 0);
        prev = cur;
      }
    }
  }
  return (m._samples = { ascent, flight });
}
