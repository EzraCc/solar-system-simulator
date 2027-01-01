// planetfixes.js -- planets in the right places (engine 0.7.0, PL1; two layers since 0.8.0, PL1c).
//
// The planets' analytic model (JPL's "Approximate Positions of the
// Planets" mean elements with rates, computeStateVectorAnalytic) is off
// from JPL's ephemeris by up to ~2e-4 of the distance for the inner
// planets and ~3e-3 for Jupiter and Saturn over 1955-2040, i.e. up to
// 4.5 million km at Saturn (docs/fit-reports/planets.md). Craft fixes
// from Horizons are on JPL's planets, so flybys // The fix, like the craft's: Horizons states ("planet fixes",
// data/bodies/planet_fixes.json, source layer as received), and between
// them the analytic model plus a correction interpolated through the
// fixes. Since 0.8.0 (PL1c) the fixes are the system barycentres (the Sol
// layer, below), the bound is position only (|dr| <= 1,000 km since 2026-12-22, 1e-5 r before; the 60 s
// timing bound was dropped for planets, user decision 2026-12-13), and
// the planet centre is the barycentre plus its moons' offset (the system
// layer, planetCentreOffset). tools/fit_planet_fixes.py places the fixes
// (greedy at the worst error, then thinned): a cubic Hermite of the
// correction (Mars, outer planets, Pluto) or blended two-body arcs
// (Mercury, Venus, the Earth-Moon barycentre).
//
// The base model the correction is applied to, used only when fixes are
// loaded (without them every planet is exactly the analytic model, as v1):
// the analytic elements evaluated at TDB = UTC + (TT - UTC), since JPL's
// elements are in TDB and the catalog's dates are UTC.
// Before the first fix and after the last, the correction is held at its
// end value.
//
// Mission waypoints (engine 0.26.0): most fixes are general, placed where
// the model between its neighbours drifts out of the 1,000 km bound. Around
// every craft's meeting with a planet (tools/planet_encounters.py) they are
// placed to a few km instead and marked as that mission's (missionFixes in
// the data file), so a refit can't drop them. Coast legs read the same
// barycentres (planetBarycentreAt), so the planet that is drawn is the
// planet that pulls. Interpolation runs in TT: a leap second between two
// fixes moves nothing.

import { DAYS_PER_CENTURY, D2R, AU_KM, GM_EARTH_KM3_S2, GM_SYSTEM_KM3_S2 } from './constants.js';
import { computeStateVectorAnalytic, computeSmallBodyStateAnalytic, computeSatelliteOffsetAnalytic, stateVectorToElements } from './kepler.js';
import { computeFlightPosition } from './flights.js';
import { computeFlightVelocity } from './gravityAssist.js';
import { PLANET_ELEMENTS, SMALL_BODIES, OUTER_MOONS, CHARON_ELEMENTS, GM_MOON_KM3_S2 } from './bodies.js';
import { clearCaches } from './registry.js';
import { clearLagrangeCache } from './lagrange.js';
import { moonGeocentricKm } from './lunar.js';

// ---- time scales
// TAI - UTC (s) from IERS Bulletin C: leap seconds since 1972-01-01 (as
// days since J2000, UTC). TT - UTC = 32.184 + TAI - UTC. Before 1972
// (UTC with rubber seconds) TT - UT1 (Delta T) from the Astronomical
// Almanac's historical table, linear between: 1955 31.1 s, 1960 33.2,
// 1965 35.7, 1970 40.2, 1972 42.2. After the last leap second, held.
const LEAP = [
  ['1972-01-01', 10], ['1972-07-01', 11], ['1973-01-01', 12], ['1974-01-01', 13], ['1975-01-01', 14],
  ['1976-01-01', 15], ['1977-01-01', 16], ['1978-01-01', 17], ['1979-01-01', 18], ['1980-01-01', 19],
  ['1981-07-01', 20], ['1982-07-01', 21], ['1983-07-01', 22], ['1985-07-01', 23], ['1988-01-01', 24],
  ['1990-01-01', 25], ['1991-01-01', 26], ['1992-07-01', 27], ['1993-07-01', 28], ['1994-07-01', 29],
  ['1996-01-01', 30], ['1997-07-01', 31], ['1999-01-01', 32], ['2006-01-01', 33], ['2009-01-01', 34],
  ['2012-07-01', 35], ['2015-07-01', 36], ['2017-01-01', 37],
].map(([d, s]) => [(Date.parse(d + 'T00:00:00Z') - Date.parse('2000-01-01T12:00:00Z')) / 864e5, s]);
const EARLY = [[1955, 31.1], [1960, 33.2], [1965, 35.7], [1970, 40.2], [1972, 42.2]]
  .map(([y, s]) => [(Date.parse(y + '-01-01T00:00:00Z') - Date.parse('2000-01-01T12:00:00Z')) / 864e5, s]);
export function ttMinusUtcSeconds(t) {
  if (t >= LEAP[0][0]) {
    let s = LEAP[0][1];
    for (const [d, v] of LEAP) if (t >= d) s = v; else break;
    return 32.184 + s;
  }
  if (t <= EARLY[0][0]) return EARLY[0][1];
  for (let k = 1; k < EARLY.length; k++) {
    if (t <= EARLY[k][0]) {
      const [a, sa] = EARLY[k - 1], [b, sb] = EARLY[k];
      return sa + (sb - sa) * (t - a) / (b - a);
    }
  }
  return EARLY[EARLY.length - 1][1];
}

// ---- the Moon, low precision
// The Astronomical Almanac's low-precision formulae (section D; about
// 0.3 deg in longitude, 0.2 deg in latitude, 0.003 in horizontal
// parallax), ecliptic and mean equinox of date, then rotated to the J2000
// equinox by the accumulated general precession in longitude (5029.0966"
// per century; the ecliptic's own ~47"/century tilt is ignored). Was used for
// Earth's offset from the Earth-Moon barycentre until engine 0.24.0 (now
// lunar.js); kept for comparisons. t: days since J2000 (TT).
export function moonLowPrecisionGeocentricKm(tTT) {
  const T = tTT / DAYS_PER_CENTURY;
  const s = (a, b) => Math.sin((a + b * T) * D2R), c = (a, b) => Math.cos((a + b * T) * D2R);
  const lam = 218.32 + 481267.881 * T + 6.29 * s(135.0, 477198.87) - 1.27 * s(259.3, -413335.36)
    + 0.66 * s(235.7, 890534.22) + 0.21 * s(269.9, 954397.74) - 0.19 * s(357.5, 35999.05) - 0.11 * s(186.5, 966404.03);
  const bet = 5.13 * s(93.3, 483202.02) + 0.28 * s(228.2, 960400.89) - 0.28 * s(318.3, 6003.15) - 0.17 * s(217.6, -407332.21);
  const par = 0.9508 + 0.0518 * c(135.0, 477198.87) + 0.0095 * c(259.3, -413335.36)
    + 0.0078 * c(235.7, 890534.22) + 0.0028 * c(269.9, 954397.74);
  const r = 6378.14 / Math.sin(par * D2R); // the formulae's Earth radius
  const L = (lam - 5029.0966 / 3600 * T) * D2R, B = bet * D2R;
  return [r * Math.cos(B) * Math.cos(L), r * Math.cos(B) * Math.sin(L), r * Math.sin(B)];
}
// Moon / (Earth + Moon) by GM.
const MU_MOON = GM_MOON_KM3_S2 / (GM_EARTH_KM3_S2 + GM_MOON_KM3_S2);

// The outer planets' analytic elements (and Pluto's) are for the system
// barycentre; Horizons' planet (x99) is the planet's centre, which the
// big moons swing around it by up to ~290 km (Titan), ~230 km (Galilean
// moons) and ~2,100 km (Pluto, by Charon), with periods of days. Centre =
// barycentre - sum(GM_moon / GM_system * moon offset), with the engine's
// own moon models (their errors, scaled by GM ratios < 1e-4 except
// Charon's 0.11, are < 3 km here). GM in km^3/s^2: JPL SSD, "Planetary
// Satellite Physical Parameters" (https://ssd.jpl.nasa.gov/sats/phys_par/)
// and the system GMs of DE440.
const SYSTEM_GM = GM_SYSTEM_KM3_S2;
export const MOON_GM = { Io: 5959.9, Europa: 3202.7, Ganymede: 9887.8, Callisto: 7179.3,
  Enceladus: 7.2, Tethys: 41.2, Dione: 73.1, Rhea: 153.9, Titan: 8978.1, Iapetus: 120.5,
  Miranda: 4.3, Ariel: 83.4, Umbriel: 85.1, Titania: 228.4, Oberon: 205.3, Triton: 1428.5, Nereid: 2.0 };

// ---- the two layers (engine 0.8.0, PL1c)
// Sol layer: the fixes are Horizons states of the *system barycentres*
// (Horizons 1..9: Mercury and Venus have no moons, so barycentre = centre;
// 3 is the Earth-Moon barycentre), which is what the analytic elements
// describe. The base model under them is the analytic elements at TDB.
// System layer: the planet's centre is the barycentre plus an offset set
// by its moons (planetCentreOffset): Earth = EMB - mu_Moon * Moon
// (geocentric), outer planets and Pluto = barycentre - sum(GM_moon /
// GM_system * moon). The moons here are the engine's own models, never
// the moon fixes (moonfixes.js): a planet's position then depends only on
// the planet chunks, so paths don't change when a system view loads its
// moons. Closure against Horizons' planet centres (x99 relative to the
// barycentre, tools/fit_planet_fixes.py --closure, 1955-2040): Earth
// <= 0.39 km (lunar.js since 0.24.0; 28.5 km with the low-precision Moon), Jupiter 1.2, Saturn 0.5, Uranus
// 1.4, Neptune 2.9, Pluto 2.1 km; Mars 0 (Phobos and Deimos move it by
// < 1 m); Mercury and Venus have no moons.
function elementsOf(name) {
  return name === 'Pluto' ? SMALL_BODIES.pluto.elements : PLANET_ELEMENTS[name];
}
const toTT = (t) => t + ttMinusUtcSeconds(t) / 86400;
function basePosTT(name, tdb) {
  return name === 'Pluto' ? computeSmallBodyStateAnalytic(SMALL_BODIES.pluto.elements, tdb).pos
    : computeStateVectorAnalytic(PLANET_ELEMENTS[name], tdb).pos;
}
const BASE_DT = 0.01; // days; central difference, ~1e-9 relative even for Mercury
// The base model's state at t (the system barycentre): position (AU) and
// its time derivative (AU/day).
export function planetBaseState(name, t) { return baseStateTT(name, toTT(t)); }
function baseStateTT(name, tt) {
  const a = basePosTT(name, tt - BASE_DT), b = basePosTT(name, tt + BASE_DT);
  return { pos: basePosTT(name, tt), vel: [0, 1, 2].map((j) => (b[j] - a[j]) / (2 * BASE_DT)) };
}
// The planet centre minus its system barycentre at t: {pos (AU), vel (AU/day)}.
export function planetCentreOffset(name, t) {
  const pos = [0, 0, 0], vel = [0, 0, 0];
  const add = (el, k) => {
    const m = computeSatelliteOffsetAnalytic(el, t);
    for (let j = 0; j < 3; j++) { pos[j] -= k * m.posAU[j]; vel[j] -= k * m.velAU[j]; }
  };
  if (name === 'Earth') {
    // Engine 0.24.0: the Moon from lunar.js (Meeus ch. 47, ~15 km: ~0.2 km
    // on Earth's centre), as coast legs use; before, the Almanac's
    // low-precision Moon (~0.3 deg: up to 29 km on Earth's centre).
    const tdb = t + ttMinusUtcSeconds(t) / 86400, h = 0.01;
    const m = moonGeocentricKm(tdb), a = moonGeocentricKm(tdb - h), b = moonGeocentricKm(tdb + h);
    for (let j = 0; j < 3; j++) { pos[j] = -MU_MOON * m[j] / AU_KM; vel[j] = -MU_MOON * (b[j] - a[j]) / (2 * h) / AU_KM; }
  } else if (name === 'Pluto') add(CHARON_ELEMENTS, 106.1 / SYSTEM_GM.Pluto);
  else if (SYSTEM_GM[name]) for (const moon of OUTER_MOONS[name] || []) if (MOON_GM[moon.name]) add(moon.elements, MOON_GM[moon.name] / SYSTEM_GM[name]);
  return { pos, vel };
}

// ---- the correction through the fixes (cubic Hermite, per component)
function makeCorrection(ts, dp, dv) {
  const n = ts.length;
  return (t) => {
    if (t <= ts[0]) return { p: dp[0], v: [0, 0, 0] };
    if (t >= ts[n - 1]) return { p: dp[n - 1], v: [0, 0, 0] };
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
    const h = ts[hi] - ts[lo], s = (t - ts[lo]) / h, s2 = s * s, s3 = s2 * s;
    const h00 = 2 * s3 - 3 * s2 + 1, h10 = s3 - 2 * s2 + s, h01 = -2 * s3 + 3 * s2, h11 = s3 - s2;
    const d00 = (6 * s2 - 6 * s) / h, d10 = 3 * s2 - 4 * s + 1, d01 = (-6 * s2 + 6 * s) / h, d11 = 3 * s2 - 2 * s;
    const p = [0, 1, 2].map((j) => h00 * dp[lo][j] + h10 * h * dv[lo][j] + h01 * dp[hi][j] + h11 * h * dv[hi][j]);
    const v = [0, 1, 2].map((j) => d00 * dp[lo][j] + d10 * dv[lo][j] + d01 * dp[hi][j] + d11 * dv[hi][j]);
    return { p, v };
  };
}

// method 'kepler' (Mercury, Venus: cheaper there, see the fit report):
// two-body arcs from the two neighbouring fixes' Horizons states,
// smoothstep-blended, so the path is exact at each fix and its velocity
// equals the fix's there (the blend weight's slope is zero at both ends).
// Null between two fixes at most hermiteDays apart: there the Hermite
// correction is closer (engine 0.26.0; tools/fit_planet_fixes.py HERMITE_DAYS).
function makeKeplerArcs(ts, fx, hermiteDays) {
  const els = fx.map((f, k) => {
    const e = stateVectorToElements(f.pos, f.vel);
    return { a: e.a, e: e.e, i: e.i, Om: e.Om, w: e.w, M0: e.M, epochDays: ts[k] };
  });
  const n = ts.length;
  return (t) => {
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
    const h = ts[hi] - ts[lo];
    if (h <= hermiteDays) return null;
    const s = (t - ts[lo]) / h, w = s * s * (3 - 2 * s), dw = 6 * s * (1 - s) / h;
    const pl = computeFlightPosition({ elements: els[lo] }, t), pr = computeFlightPosition({ elements: els[hi] }, t);
    const vl = computeFlightVelocity(els[lo], t), vr = computeFlightVelocity(els[hi], t);
    return { pos: [0, 1, 2].map((j) => (1 - w) * pl[j] + w * pr[j]),
             vel: [0, 1, 2].map((j) => (1 - w) * vl[j] + w * vr[j] + dw * (pr[j] - pl[j])) };
  };
}

// ---- installed fixes, whole file or lazily by chunk
// Fixes arrive either as the whole file (setPlanetFixes) or in chunks
// (addPlanetFixChunk: the v2 build's planets/<decade> files, each with one
// overlapping fix beyond either edge). Per body the fixes of every loaded
// chunk are merged; a date is corrected only when a loaded chunk covers it
// [from, to), otherwise the analytic model is used. Interpolation at t
// uses only the two fixes bracketing t (Hermite and two-body arcs alike),
// and a chunk carries both for every t it covers, so a chunk's positions
// equal the whole file's there.
const _installed = {}; // name -> { count, first, last, method }
const _fixRows = {};   // name -> Map(jdUt -> row)
const _method = {};    // name -> 'hermite' | 'kepler'
const _hermiteDays = {}; // name -> gaps up to this many days use the Hermite correction (method 'kepler')
const _bary = {};      // name -> barycentre state from the loaded fixes, by TT days
let _covered = [];     // loaded [from, to) in days since J2000 (UT)
let _declared = [];    // chunk table: {id, from, to} (from/to null = open)
const _loadedIds = new Set();
let _source = null;
// Exact planet states at the dates a flight's legs use (PL1b): name ->
// Map(t -> {pos, vel}), from the v2 path files' planetStates, computed by
// the build from the same fixes. Used where no loaded chunk covers t, so
// Lambert endpoints and gravity-assist states are exact without the chunk.
const _exact = {};
let _rec = null;    // recordPlanetQueries: Set of "<name>@<t>" while on
let _recVel = null; // ... and those whose velocity was read

function covers(t) {
  for (const [a, b] of _covered) if (t >= a && t < b) return true;
  return false;
}

function rebuild(name) {
  const el = elementsOf(name);
  const fx = [...(_fixRows[name] || new Map()).values()].sort((a, b) => a[0] - b[0])
    .map((r) => ({ jdUt: r[0], pos: [r[1], r[2], r[3]], vel: [r[4], r[5], r[6]] }));
  const ts = fx.map((f) => toTT(f.jdUt - 2451545.0));
  const dp = [], dv = [];
  fx.forEach((f, k) => {
    const b = baseStateTT(name, ts[k]);
    dp.push([0, 1, 2].map((j) => f.pos[j] - b.pos[j]));
    dv.push([0, 1, 2].map((j) => f.vel[j] - b.vel[j]));
  });
  const corr = fx.length ? makeCorrection(ts, dp, dv) : null; // hermite; outside the fixes (both methods): held correction
  const arcs = fx.length && _method[name] === 'kepler' ? makeKeplerArcs(ts, fx, _hermiteDays[name] || 0) : null;
  const t0 = ts[0], t1 = ts[ts.length - 1];
  const analytic = name === 'Pluto' ? computeSmallBodyStateAnalytic : computeStateVectorAnalytic;
  const exact = _exact[name];
  // the system barycentre at tt (TT days)
  const bary = corr && ((tt) => {
    const s = arcs && tt > t0 && tt < t1 ? arcs(tt) : null;   // null: a short gap
    if (s) return s;
    const b = baseStateTT(name, tt), c = corr(tt);
    return { pos: [0, 1, 2].map((j) => b.pos[j] + c.p[j]), vel: [0, 1, 2].map((j) => b.vel[j] + c.v[j]) };
  });
  if (bary) _bary[name] = bary; else delete _bary[name];
  el._fix = (t) => {
    if (_rec) return recorded(name, t, stateAt(t));
    return stateAt(t);
  };
  function stateAt(t) {
    // a, e, i, ... stay the analytic elements' (panels read them).
    if (!corr || !covers(t)) {
      const x = exact && exact.get(t), s = analytic(el, t);
      if (!x) return s;
      return { ...s, pos: [0, 1, 2].map((j) => s.pos[j] + x[j]), vel: x.length > 3 ? [0, 1, 2].map((j) => s.vel[j] + x[3 + j]) : s.vel };
    }
    const o = planetCentreOffset(name, t), s = bary(toTT(t));
    return { ...analytic(el, t), pos: [0, 1, 2].map((j) => s.pos[j] + o.pos[j]), vel: [0, 1, 2].map((j) => s.vel[j] + o.vel[j]) };
  }
  if (fx.length) _installed[name] = { count: fx.length, first: fx[0].jdUt - 2451545.0, last: fx[fx.length - 1].jdUt - 2451545.0, method: _method[name] || 'hermite' };
}

// Recording (build time): note the query, and whether its velocity is read.
function recorded(name, t, s) {
  const q = name + '@' + t;
  _rec.add(q);
  const vel = s.vel;
  const out = { ...s };
  Object.defineProperty(out, 'vel', { enumerable: true, configurable: true, get() { if (_recVel) _recVel.add(q); return vel; } });
  return out;
}

function addBodies(bodies) {
  const touched = [];
  for (const [name, body] of Object.entries(bodies || {})) {
    if (!elementsOf(name) || !body.fixes || !body.fixes.length) continue;
    if (!_fixRows[name]) _fixRows[name] = new Map();
    // rows [jdUt, x, y, z, vx, vy, vz] ("fixColumns")
    for (const r of body.fixes) _fixRows[name].set(r[0], r);
    _method[name] = body.method || 'hermite';
    _hermiteDays[name] = body.hermiteDays || 0;
    touched.push(name);
  }
  for (const name of touched) rebuild(name);
}

function resetFixes() {
  for (const name of PLANET_FIX_BODIES) { const el = elementsOf(name); if (el) delete el._fix; delete _installed[name]; }
  for (const name of Object.keys(_fixRows)) { delete _fixRows[name]; delete _method[name]; delete _hermiteDays[name]; }
  for (const name of Object.keys(_exact)) delete _exact[name];
  for (const name of Object.keys(_bary)) delete _bary[name];
  _epoch++;
  _covered = []; _declared = []; _loadedIds.clear(); _source = null;
}

// ---- the planets for coast legs (engine 0.26.0)
// A system's barycentre at tt (TT days since J2000), heliocentric ecliptic
// J2000, AU: from the fixes. The analytic elements only when no fixes were
// ever given (an engine without this data set). When they were declared but
// the chunk isn't loaded this throws: a path flown on the rough planets
// would be thousands of km out near one, so the caller loads
// planetFixChunksFor(from, to) first.
export function planetBarycentreAt(name, tt) {
  const t = tt - ttMinusUtcSeconds(tt - 69.184 / 86400) / 86400;
  if (_bary[name] && covers(t)) return _bary[name](tt).pos;
  if (_declared.length) throw new Error('planet fixes: ' + name + ' at day ' + t.toFixed(1) + ' is in a chunk that is not loaded');
  return basePosTT(name, tt);
}
export const COAST_PLANET_MARGIN_DAYS = 4;   // the planets are tabulated a little past both ends of a coast
export function planetFixChunksFor(from, to) {
  return _declared.filter((c) => c.to > from - COAST_PLANET_MARGIN_DAYS && c.from <= to + COAST_PLANET_MARGIN_DAYS).map((c) => c.id);
}
// Changes when the fixes are replaced, not when another chunk joins them (a
// chunk never changes a date that was already covered).
let _epoch = 0;
export function planetFixesEpoch() { return _epoch; }

let _generation = 0;
// Bumped whenever the planets change (fixes set, chunk added): for caches
// outside the engine that hold planet-dependent results.
export function planetFixesGeneration() { return _generation; }

function cachesChanged() {
  _generation++;
  clearLagrangeCache();
  clearCaches();
}

// Load planet fixes (the parsed data/bodies/planet_fixes.json, all dates),
// or null to go back to the analytic model. Clears every engine cache:
// Lambert legs, the gravity-assist chain and Lagrange points depend on
// planet positions.
export function setPlanetFixes(data) {
  resetFixes();
  if (data && data.bodies) {
    _source = { generated: data.calculated && data.calculated.generated, engine: data.calculated && data.calculated.engine };
    _covered = [[-Infinity, Infinity]];
    addBodies(data.bodies);
  }
  cachesChanged();
}

// Lazy loading. declarePlanetFixChunks(table, source?) resets to the
// analytic model and records the chunks that exist ({id, from, to}, days
// since J2000 UT; null = open-ended); planetFixesMissing(t) names the
// declared chunks not yet loaded within marginDays of t; addPlanetFixChunk
// installs one ({id, from, to, bodies}) and clears the caches.
export function declarePlanetFixChunks(table, source = null) {
  resetFixes();
  _declared = (table || []).map((c) => ({ id: c.id, from: c.from == null ? -Infinity : c.from, to: c.to == null ? Infinity : c.to }));
  _source = source;
  cachesChanged();
}

export function planetFixesMissing(t, marginDays = 365) {
  const out = [];
  for (const c of _declared) {
    if (_loadedIds.has(c.id)) continue;
    if (c.to > t - marginDays && c.from <= t + marginDays) out.push(c.id);
  }
  return out;
}

export function addPlanetFixChunk(chunk) {
  if (!chunk || _loadedIds.has(chunk.id)) return false;
  _loadedIds.add(chunk.id);
  _covered.push([chunk.from == null ? -Infinity : chunk.from, chunk.to == null ? Infinity : chunk.to]);
  addBodies(chunk.bodies);
  cachesChanged();
  return true;
}

// Exact states from a v2 path file's planetStates: {"<name>@<t>": row},
// t as JavaScript prints the days since J2000 the engine computes from the
// leg's date; row = the fix-corrected state minus the analytic model's at
// t: [dx, dy, dz] (AU), plus [dvx, dvy, dvz] (AU/day) where the legs read
// the velocity (gravity assists); without them the velocity is the
// analytic one. Caches are cleared only if a state is new and no loaded
// chunk covers its date (otherwise the engine already gives that value).
export function addPlanetStates(states) {
  const touched = new Set();
  let changed = false;
  for (const [k, r] of Object.entries(states || {})) {
    const at = k.lastIndexOf('@'), name = k.slice(0, at), t = Number(k.slice(at + 1));
    if (!elementsOf(name) || !Number.isFinite(t)) continue;
    if (!_exact[name]) _exact[name] = new Map();
    if (_exact[name].has(t)) continue;
    _exact[name].set(t, r.slice());
    touched.add(name);
    if (!covers(t)) changed = true;
  }
  for (const name of touched) rebuild(name);
  if (changed) cachesChanged();
  return changed;
}

// Build-time helper: record every (planet, t) the engine evaluates while on.
// recordPlanetQueries(true) starts; recordPlanetQueries(false) stops and
// returns {all, vel}: the "<name>@<t>" strings, and those whose velocity
// was read.
export function recordPlanetQueries(on) {
  if (on) { _rec = new Set(); _recVel = new Set(); return null; }
  const out = { all: _rec ? [..._rec] : [], vel: _recVel ? [..._recVel] : [] };
  _rec = null; _recVel = null;
  return out;
}

// Which planets are corrected, with how many fixes and over which span;
// chunks: the declared and loaded chunk ids (lazy loading).
export function planetFixesInfo() {
  return { enabled: Object.keys(_installed).length > 0, source: _source, bodies: { ..._installed },
           chunks: { declared: _declared.map((c) => c.id), loaded: [..._loadedIds] },
           exactStates: Object.values(_exact).reduce((n, m) => n + m.size, 0) };
}

export const PLANET_FIX_BODIES = ['Mercury', 'Venus', 'Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto'];
