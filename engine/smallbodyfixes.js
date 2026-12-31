// smallbodyfixes.js -- asteroids and comets in the right place when a craft
// meets them, and only while they matter (engine 0.17.0;
// docs/flight-audit-checklist.md §3 "Small bodies"; user, 2026-12-19:
// body waypoints at every interaction are a standard audit step; bodies
// appear while a mission is heading to them, physics as much as possible).
//
// SMALL_BODIES (bodies.js) carry one set of osculating elements each, drawn
// by two-body Kepler from that one epoch. Years from the epoch that is far
// off: Lucy's seven targets were 54,000 km to 5.8 million km from Horizons
// at the flybys. A small-body fix is a JPL Horizons state (Sun-centred,
// ecliptic J2000, AU and AU/day, UTC) placed by tools/fit_small_body_fixes.py
// in a window around each interaction (about +-60 days).
//
// Three spans per window:
//  - inside the window (`pinned`): two-body arcs about the Sun from the two
//    neighbouring fixes, blended with w = s^2 (3 - 2 s) (as the planets'
//    and Nereid's 'kepler' fixes): exact at each fix, velocity continuous;
//  - the window's `show` interval outside it (`approximate`): from the
//    outer fixes the body is integrated with the Sun and the eight planets
//    (engine nbody.js, rkf78; planets on their analytic orbits,
//    computeStateVectorAnalytic, so every device and the tool's check get
//    the same numbers), once, the first time a date in that span is drawn;
//    kept as samples (sampleDays: every 16 days from 2 AU out, closer
//    together nearer the Sun) and read by cubic Hermite interpolation (no
//    per-frame work; 3-10 ms per year of span on a desktop). The tool
//    checks it against Horizons day by day over the whole interval. On
//    Lucy's targets, 3 years out it is within 0.12-0.81 of 1e-5 r: the analytic planets set that (with Horizons planet fixes
//    it is 0.02-0.13, but 7 times slower and dependent on which planet
//    chunks have loaded);
//  - beyond every `show` interval (`hidden`): the app doesn't draw the body.
//    `show` runs from the flight's previous event to its next one (launch,
//    flybys, end): while the mission is heading to the body and leaving it.
// A window without `show` falls back to `reach` (engine 0.16.0 data:
// two-body for that many days) or, without either, two-body everywhere.
// A body with no fixes keeps its elements (computeSmallBodyStateAnalytic).
//
// Data, per flight (the v2 build puts a flight's bodies in its path file,
// fetched when the flight is shown; the index record names the bodies so
// the app hides them until they land: declareSmallBodyFixes):
//   { <key>: { push?: {accel: [A1, A2, A3], sun: 'water-ice', ...}, a comet's own gas (engine 0.37.0; push.js),
//       fixes: [[jdUt, x, y, z, vx, vy, vz], ...],
//       windows: [{ from, to, flight, event, ca, show: [from, to] }] } }
//   (days since J2000, UT)
//
// Engine 0.35.0 (user, 2026-12-24): small bodies, dwarf planets aside, exist
// only around the missions that meet them.
//  - A body still without fixes gets the same kind of span from its missions'
//    events (missionWindows, computed when the data is built;
//    declareSmallBodyWindows) and is hidden outside it.
//  - A dwarf planet has fixes for all years as well (addDwarfFixes, tier
//    'general', within 1e-5 of its distance from the Sun), used only where no
//    mission's fixes apply. Coasts never read them (missionSmallBodyState):
//    a craft's path can't depend on whether they have loaded.

import { GM_SUN_AU3_DAY2, GM_MERCURY_KM3_S2, GM_VENUS_KM3_S2, GM_EARTH_KM3_S2, GM_MARS_KM3_S2,
  GM_SYSTEM_KM3_S2, GM_SUN_KM3_S2 } from './constants.js';
import { SMALL_BODIES, PLANET_ELEMENTS } from './bodies.js';
import { computeSmallBodyStateAnalytic, computeStateVectorAnalytic, stateVectorToElements } from './kepler.js';
import { keplerDrift, makeSystem, integrate } from './nbody.js';
import { clearCaches } from './registry.js';
import { ttMinusUtcSeconds } from './planetfixes.js';

const J2000 = 2451545.0;
// Days between samples at distance r (AU) from the Sun: 16 from 2 AU out, and in step with the orbital rate, r^1.5,
// nearer (engine 0.39.1). The curve between samples is off by (rate x step)^4 / 384 of r, so this keeps it a small,
// steady share of the 1e-5 r limit: under 0.08 for our bodies, 0.12 for a made-up comet at 0.3 AU, and 0.15 where
// Itokawa passes Earth, whose pull the rule doesn't count. 16 days everywhere left it at 3 times the limit near 1 AU.
// On an open orbit the body goes faster than escape speed, so the days are cut by as much: 3I/ATLAS, at 1.9 times that
// speed at 1.36 AU, would have been at 0.48. No closed orbit reaches it, so nothing changes for those.
export const SMALL_BODY_SAMPLE_DAYS = 16;
export const SMALL_BODY_SAMPLE_AU = 2;
const sampleDays = (r, v) => SMALL_BODY_SAMPLE_DAYS * Math.min(1, r / SMALL_BODY_SAMPLE_AU) ** 1.5
  * Math.min(1, Math.sqrt(2 * GM_SUN_AU3_DAY2 / r) / v);
const GM_MOON_KM3_S2 = 4902.800118;     // DE440; PLANET_ELEMENTS' Earth is the Earth-Moon barycentre
const KM3S2_TO_AU3D2 = GM_SUN_AU3_DAY2 / GM_SUN_KM3_S2;
// Exported (engine 0.18.0) for coastlegs.js, which uses the same planets.
export const PLANET_PERTURBERS = [['Mercury', GM_MERCURY_KM3_S2], ['Venus', GM_VENUS_KM3_S2], ['Earth', GM_EARTH_KM3_S2 + GM_MOON_KM3_S2],
  ['Mars', GM_MARS_KM3_S2], ...['Jupiter', 'Saturn', 'Uranus', 'Neptune'].map((n) => [n, GM_SYSTEM_KM3_S2[n]])].map(([n, gm]) => [n, gm * KM3S2_TO_AU3D2]);

const _rows = {};      // key -> Map(jdUt -> row)
const _windows = {};   // key -> [{from, to, show?, reach?, ...}]
const _orbits = {};    // key -> [elements of each fix] (orbit lines)
const _ext = {};       // key -> [{t0, t1, ts, P, V}] integrated spans outside windows
const _push = {};      // key -> a comet's push from its own gas (push.js), flown in the spans outside windows
const _declared = new Set();
const _general = {};   // key -> {ts, P, V, orbits} a dwarf planet's fixes for all years
const _missionWindows = {};   // key -> [[from, to], ...] bodies without fixes
let _generation = 0;
export function smallBodyFixesGeneration() { return _generation; }
// For coasts a body pulls on (coastlegs.js, engine 0.32.0): a count that changes when this body's own fixes do, and
// whether its declared fixes are still on their way (a coast isn't flown on its rough orbit then).
const _epochs = {};
const _mission = {};   // key -> state at t from the missions' fixes
export function smallBodyFixesEpoch(key) { return _epochs[key] || 0; }
export function smallBodyPending(key) { return !_rows[key] && _declared.has(key); }
// Time between two UT dates as the body lives it: a leap second between them counts (17 km for Vesta). Used between
// fixes; past the outer ones the body is only roughly placed, or hidden.
const elapsed = (from, to) => to - from + (ttMinusUtcSeconds(to) - ttMinusUtcSeconds(from)) / 86400;

// The planets' pull on the particle at x[q..q+2], heliocentric (a
// star-centred frame: the direct term minus the planet's pull on the Sun).
function planetPull(t, x, out, q) {
  for (const [n, gm] of PLANET_PERTURBERS) {
    const p = computeStateVectorAnalytic(PLANET_ELEMENTS[n], t).pos;
    const dx = p[0] - x[q], dy = p[1] - x[q + 1], dz = p[2] - x[q + 2];
    const d3 = (dx * dx + dy * dy + dz * dz) ** 1.5, p3 = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]) ** 1.5;
    out[q] += gm * (dx / d3 - p[0] / p3); out[q + 1] += gm * (dy / d3 - p[1] / p3); out[q + 2] += gm * (dz / d3 - p[2] / p3);
  }
}

// Integrate a body from (t0, pos, vel) to t1 with the Sun and planets;
// samples sampleDays apart and at t1, in time order. Exported
// for tools/fit_small_body_fixes.py's check against Horizons. push: the
// body's own (a comet's gas), or null.
export function integrateSmallBody(t0, pos, vel, t1, push = null) {
  const sys0 = makeSystem({ star: { name: 'Sun', gm: GM_SUN_AU3_DAY2 }, particles: [{ name: 'b', pos, vel, push }], epoch: t0 });
  const forces = [(t, x, v, out) => planetPull(t, x, out, 3)];
  const dir = Math.sign(t1 - t0);
  const ts = [t0], P = [pos.slice()], V = [vel.slice()];
  let s = sys0;
  for (let t = t0, last = false; !last;) {
    const h = sampleDays(Math.hypot(...P[P.length - 1]), Math.hypot(...V[V.length - 1]));
    last = !(Math.abs(t1 - t) > h);       // so a state that isn't a number ends the loop too
    t = last ? t1 : t + dir * h;
    s = integrate(s, t, { method: 'rkf78', tol: 1e-10, forces });
    ts.push(t); P.push([s.x[3] - s.x[0], s.x[4] - s.x[1], s.x[5] - s.x[2]]); V.push([s.v[3] - s.v[0], s.v[4] - s.v[1], s.v[5] - s.v[2]]);
  }
  if (dir < 0) { ts.reverse(); P.reverse(); V.reverse(); }
  return { t0: ts[0], t1: ts[ts.length - 1], ts, P, V };
}

export function hermiteSample(seg, t) {
  const { ts, P, V } = seg;
  let lo = 0, hi = ts.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  const h = ts[hi] - ts[lo], u = (t - ts[lo]) / h, u2 = u * u, u3 = u2 * u;
  const h00 = 2 * u3 - 3 * u2 + 1, h10 = u3 - 2 * u2 + u, h01 = -2 * u3 + 3 * u2, h11 = u3 - u2;
  const d00 = (6 * u2 - 6 * u) / h, d10 = 3 * u2 - 4 * u + 1, d01 = (-6 * u2 + 6 * u) / h, d11 = 3 * u2 - 2 * u;
  const a = P[lo], b = P[hi], va = V[lo], vb = V[hi];
  return { pos: [0, 1, 2].map((j) => h00 * a[j] + h10 * h * va[j] + h01 * b[j] + h11 * h * vb[j]),
           vel: [0, 1, 2].map((j) => d00 * a[j] + d10 * va[j] + d01 * b[j] + d11 * vb[j]) };
}

function inWindow(key, t) {
  return (_windows[key] || []).some((w) => t >= w.from && t <= w.to);
}

function build(key) {
  const el = SMALL_BODIES[key] && SMALL_BODIES[key].elements;
  if (!el) return;
  const g = _general[key];
  const general = g && ((t) => ({ ...computeSmallBodyStateAnalytic(el, t), ...blend(g, t) }));
  const fx = [...(_rows[key] || new Map()).values()].sort((a, b) => a[0] - b[0]);
  if (!fx.length) {
    delete _orbits[key]; delete _ext[key]; delete _mission[key];
    if (general) el._fix = general; else delete el._fix;
    return;
  }
  const own = arcs(el, fx), { ts, P, V } = own;
  _orbits[key] = own.orbits;
  // n-body spans: from each window's outer fixes out to its show interval,
  // integrated the first time a date in them is asked for
  const ext = [];
  for (const w of _windows[key] || []) {
    if (!w.show) continue;
    const inside = ts.map((t, k) => k).filter((k) => ts[k] >= w.from - 1e-6 && ts[k] <= w.to + 1e-6);
    if (!inside.length) continue;
    const a = inside[0], b = inside[inside.length - 1];
    if (w.show[0] < ts[a]) ext.push({ t0: w.show[0], t1: ts[a], from: a, to: w.show[0], seg: null });
    if (w.show[1] > ts[b]) ext.push({ t0: ts[b], t1: w.show[1], from: b, to: w.show[1], seg: null });
  }
  _ext[key] = ext;
  const span = (g) => g.seg || (g.seg = integrateSmallBody(ts[g.from], P[g.from], V[g.from], g.to, _push[key]));
  const mission = _mission[key] = (t) => {
    let s;
    const seg = inWindow(key, t) ? null : ext.find((g) => t >= g.t0 && t <= g.t1);
    if (seg) s = hermiteSample(span(seg), t);
    else s = blend(own, t);
    // a, e, i, ... stay the elements' (panels read them); position and velocity are the fixes'.
    return { ...computeSmallBodyStateAnalytic(el, t), pos: s.pos, vel: s.vel };
  };
  el._fix = general ? (t) => (missionTier(key, t) === 'hidden' ? general(t) : mission(t)) : mission;
}

// Where a mission's coast finds a body that pulls on it: that mission's own
// fixes, never the all-years ones.
export function missionSmallBodyState(key, t) {
  return _mission[key] ? _mission[key](t) : computeSmallBodyStateAnalytic(SMALL_BODIES[key].elements, t);
}

// Rows [jdUt, x..vz] in time order -> {ts, P, V, orbits (elements of each)}
function arcs(el, fx) {
  const ts = fx.map((r) => r[0] - J2000), R2D = 180 / Math.PI;
  const P = fx.map((r) => [r[1], r[2], r[3]]), V = fx.map((r) => [r[4], r[5], r[6]]);
  const orbits = ts.map((t, k) => {
    const o = stateVectorToElements(P[k], V[k]);
    return { ...el, _fix: undefined, a: o.a, e: o.e, iDeg: o.i * R2D, OmDeg: o.Om * R2D, wDeg: o.w * R2D, M0Deg: o.M * R2D, epochDays: t, _t: t };
  });
  return { ts, P, V, orbits };
}

// Two-body arcs from the neighbouring fixes, blended; past the ends, one arc.
function blend({ ts, P, V }, t) {
  const n = ts.length, drift = (k, dt) => keplerDrift(GM_SUN_AU3_DAY2, P[k], V[k], dt);
  if (t <= ts[0]) return drift(0, t - ts[0]);
  if (t >= ts[n - 1]) return drift(n - 1, t - ts[n - 1]);
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  const h = elapsed(ts[lo], ts[hi]), u = elapsed(ts[lo], t) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h;
  const a = drift(lo, elapsed(ts[lo], t)), b = drift(hi, elapsed(ts[hi], t));
  return { pos: [0, 1, 2].map((j) => (1 - w) * a.pos[j] + w * b.pos[j]),
           vel: [0, 1, 2].map((j) => (1 - w) * a.vel[j] + w * b.vel[j] + dw * (b.pos[j] - a.pos[j])) };
}

// The dwarf planets whose all-years fixes are a file of their own (Pluto's
// are with the planets').
export const DWARF_PLANETS = Object.keys(SMALL_BODIES).filter((k) => k !== 'pluto' && SMALL_BODIES[k].types.includes('dwarf_planet'));
export const isDwarfPlanet = (key) => !!SMALL_BODIES[key] && SMALL_BODIES[key].types.includes('dwarf_planet');
export const dwarfFixesMissing = () => DWARF_PLANETS.some((k) => !_general[k]);
export function addDwarfFixes(bodies) {
  for (const key of DWARF_PLANETS) {
    if (!bodies[key] || !bodies[key].fixes.length) continue;
    _general[key] = arcs(SMALL_BODIES[key].elements, bodies[key].fixes);
    build(key);
  }
  _generation++;   // no clearCaches: no flight's path reads these
}

// Bodies without fixes: {key: [from, to]} of one flight (missionWindows).
export function declareSmallBodyWindows(windows) {
  for (const [key, w] of Object.entries(windows || {})) (_missionWindows[key] = _missionWindows[key] || []).push(w);
}

// Bodies whose fixes come with a flight's path: hidden until they land.
export function declareSmallBodyFixes(keys) {
  for (const k of keys || []) _declared.add(k);
}

// Merge fixes for some bodies ({key: {fixes, windows}}: a flight's part, or
// the whole file's `bodies`). Fixes and windows already held are kept once.
export function addSmallBodyFixes(bodies) {
  for (const [key, b] of Object.entries(bodies || {})) {
    if (!SMALL_BODIES[key] || !b.fixes || !b.fixes.length) continue;
    if (!_rows[key]) _rows[key] = new Map();
    for (const r of b.fixes) _rows[key].set(r[0], r);
    if (b.push) _push[key] = b.push;
    _epochs[key] = (_epochs[key] || 0) + 1;
    const have = new Set((_windows[key] || []).map((w) => w.flight + '@' + w.ca));
    _windows[key] = [...(_windows[key] || []), ...(b.windows || []).filter((w) => !have.has(w.flight + '@' + w.ca))];
    build(key);
  }
  _generation++;
  clearCaches();
}

// The whole file, or null to go back to the elements everywhere.
export function setSmallBodyFixes(data) {
  for (const key of Object.keys(_rows)) {
    delete _rows[key]; delete _windows[key]; delete _push[key]; delete _orbits[key]; delete _ext[key]; delete _mission[key];
    _epochs[key] = (_epochs[key] || 0) + 1;
    if (SMALL_BODIES[key]) delete SMALL_BODIES[key].elements._fix;
  }
  for (const key of Object.keys(_general)) { delete _general[key]; delete SMALL_BODIES[key].elements._fix; }
  for (const key of Object.keys(_missionWindows)) delete _missionWindows[key];
  _declared.clear();
  if (data) addSmallBodyFixes(data.bodies);
  else { _generation++; clearCaches(); }
}

// 'pinned' inside a fixed window, 'approximate' within a window's show
// interval (or reach, or anywhere for a window with neither), 'hidden'
// beyond, and while declared fixes haven't landed; 'general' for a dwarf
// planet on its all-years fixes; null for a body with neither fixes nor
// windows.
export function smallBodyTier(key, t) {
  const tier = missionTier(key, t);
  return tier === 'hidden' && _general[key] ? 'general' : tier;
}
function missionTier(key, t) {
  const rough = (_missionWindows[key] || []).some(([a, b]) => t >= a && t <= b);
  if (!_rows[key]) {
    if (rough) return 'approximate';
    if (_declared.has(key) || _general[key] || _missionWindows[key]) return 'hidden';
    const b = SMALL_BODIES[key];   // a comet a craft crossed the tail of
    return b && b.crossingWindowDays != null && Math.abs(t - b.elements.epochDays) > b.crossingWindowDays ? 'hidden' : null;
  }
  const ws = _windows[key] || [];
  if (inWindow(key, t)) return 'pinned';   // the window always counts as shown
  const shown = rough || ws.some((w) => (w.show ? t >= w.show[0] && t <= w.show[1]
    : w.reach ? t >= w.from - w.reach[0] && t <= w.to + w.reach[1] : true));
  return shown ? 'approximate' : 'hidden';
}
// Draw the body at t? False beyond every show interval and while declared
// fixes are on their way.
export function smallBodyShown(key, t) {
  return smallBodyTier(key, t) !== 'hidden';
}

export function smallBodyFixesInfo() {
  return Object.fromEntries(Object.keys(_rows).map((k) => [k, { fixes: _rows[k].size, windows: _windows[k] || [],
    spans: (_ext[k] || []).length, integrated: (_ext[k] || []).filter((g) => g.seg).length }]));
}

// Elements for drawing a body's orbit line at date t: with fixes, the
// two-body orbit of the fix nearest t (one object per fix, built once, so a
// caller may cache on identity); without, the body's own elements. Drawn
// from the single elements, Lucy's targets were 10,000 km (Dinkinesh) to
// 1.4 million km (Patroclus) off their own fixed positions at the flybys.
export function smallBodyOrbitElements(key, t) {
  const el = SMALL_BODIES[key] && SMALL_BODIES[key].elements;
  const o = _general[key] && missionTier(key, t) === 'hidden' ? _general[key].orbits : _orbits[key];
  if (!o || !o.length) return el;
  let best = o[0];
  for (const q of o) if (Math.abs(q._t - t) < Math.abs(best._t - t)) best = q;
  return best;
}
