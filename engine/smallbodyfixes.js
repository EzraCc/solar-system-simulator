// smallbodyfixes.js -- asteroids and comets in the right place when a craft
// meets them (engine 0.16.0; docs/flight-audit-checklist.md §3 "Small
// bodies"; user, 2026-12-19: body waypoints at every interaction are a
// standard audit step).
//
// SMALL_BODIES (bodies.js) carry one set of osculating elements each, drawn
// by two-body Kepler from that one epoch. Years from the epoch that is far
// off: Lucy's seven targets were 54,000 km to 5.8 million km from Horizons
// at the flybys. A small-body fix is a JPL Horizons state (Sun-centred,
// ecliptic J2000, AU and AU/day, UTC) placed by tools/fit_small_body_fixes.py
// in a window around each interaction, and between fixes the body moves by
// physics: the two-body arcs about the Sun from the two neighbouring fixes,
// blended with w = s^2 (3 - 2 s) (as the planets' and Nereid's 'kepler'
// fixes): exact at each fix, velocity continuous.
//
// Outside the windows the body is still continuous: before the first fix
// and after the last it coasts on the end fix's two-body orbit, and between
// two windows the arcs from the windows' facing fixes are blended. Inside a
// window it is `pinned`; within a window's `reach` ([days before, days
// after], from the rule in tools/fit_small_body_fixes.py: two-body within
// 1e-5 r) it is `approximate`; beyond every reach it is `hidden`, and the
// app doesn't draw it (smallBodyShown). A window without `reach` (older
// data) leaves the body `approximate` everywhere outside it.
// A body with no fixes keeps its elements (computeSmallBodyStateAnalytic).
//
// Data (data/bodies/small_body_fixes.json; the v2 build copies it):
//   { bodies: { <key>: { fixColumns: ['jdUt','x','y','z','vx','vy','vz'],
//       fixes: [[jdUt, x, y, z, vx, vy, vz], ...],
//       windows: [{ from, to, flight, event, ca, reach: [before, after] }] (days since J2000, UT),
//       kind: [...] optional per fix 'tracked' | 'predicted' } } }

import { GM_SUN_AU3_DAY2 } from './constants.js';
import { SMALL_BODIES } from './bodies.js';
import { computeSmallBodyStateAnalytic, stateVectorToElements } from './kepler.js';
import { keplerDrift } from './nbody.js';
import { clearCaches } from './registry.js';

const J2000 = 2451545.0;
const _rows = {};      // key -> Map(jdUt -> row)
const _windows = {};   // key -> [{from, to, ...}]
const _orbits = {};    // key -> [elements of each fix] (orbit lines)
let _generation = 0;
export function smallBodyFixesGeneration() { return _generation; }

function build(key) {
  const el = SMALL_BODIES[key] && SMALL_BODIES[key].elements;
  if (!el) return;
  const fx = [...(_rows[key] || new Map()).values()].sort((a, b) => a[0] - b[0]);
  if (!fx.length) { delete el._fix; delete _orbits[key]; return; }
  const ts = fx.map((r) => r[0] - J2000);
  const P = fx.map((r) => [r[1], r[2], r[3]]), V = fx.map((r) => [r[4], r[5], r[6]]);
  const n = ts.length;
  _orbits[key] = fx.map((r, k) => {
    const o = stateVectorToElements(P[k], V[k]), R2D = 180 / Math.PI;
    return { ...el, _fix: undefined, a: o.a, e: o.e, iDeg: o.i * R2D, OmDeg: o.Om * R2D, wDeg: o.w * R2D, M0Deg: o.M * R2D, epochDays: ts[k], _t: ts[k] };
  });
  const drift = (k, t) => keplerDrift(GM_SUN_AU3_DAY2, P[k], V[k], t - ts[k]);
  el._fix = (t) => {
    let s;
    if (t <= ts[0]) s = drift(0, t);
    else if (t >= ts[n - 1]) s = drift(n - 1, t);
    else {
      let lo = 0, hi = n - 1;
      while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
      const h = ts[hi] - ts[lo], u = (t - ts[lo]) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h;
      const a = drift(lo, t), b = drift(hi, t);
      s = { pos: [0, 1, 2].map((j) => (1 - w) * a.pos[j] + w * b.pos[j]),
            vel: [0, 1, 2].map((j) => (1 - w) * a.vel[j] + w * b.vel[j] + dw * (b.pos[j] - a.pos[j])) };
    }
    // a, e, i, ... stay the elements' (panels read them); position and velocity are the fixes'.
    return { ...computeSmallBodyStateAnalytic(el, t), pos: s.pos, vel: s.vel };
  };
}

// Merge fixes for some bodies (the parsed file's `bodies`, or a part of it).
export function addSmallBodyFixes(bodies) {
  for (const [key, b] of Object.entries(bodies || {})) {
    if (!SMALL_BODIES[key] || !b.fixes || !b.fixes.length) continue;
    if (!_rows[key]) _rows[key] = new Map();
    for (const r of b.fixes) _rows[key].set(r[0], r);
    _windows[key] = [...(_windows[key] || []), ...(b.windows || [])];
    build(key);
  }
  _generation++;
  clearCaches();
}

// The whole file, or null to go back to the elements everywhere.
export function setSmallBodyFixes(data) {
  for (const key of Object.keys(_rows)) { delete _rows[key]; delete _windows[key]; delete _orbits[key]; if (SMALL_BODIES[key]) delete SMALL_BODIES[key].elements._fix; }
  if (data) addSmallBodyFixes(data.bodies);
  else { _generation++; clearCaches(); }
}

// 'pinned' inside a fixed window, 'approximate' within a window's reach
// (or anywhere, if a window has no reach), 'hidden' beyond; null for a body
// without fixes.
export function smallBodyTier(key, t) {
  if (!_rows[key]) return null;
  const ws = _windows[key] || [];
  if (ws.some((w) => t >= w.from && t <= w.to)) return 'pinned';
  if (ws.some((w) => !w.reach || (t >= w.from - w.reach[0] && t <= w.to + w.reach[1]))) return 'approximate';
  return 'hidden';
}
// Draw the body at t? False only beyond the reach of every fixed window.
export function smallBodyShown(key, t) {
  return smallBodyTier(key, t) !== 'hidden';
}

export function smallBodyFixesInfo() {
  return Object.fromEntries(Object.keys(_rows).map((k) => [k, { fixes: _rows[k].size, windows: _windows[k] || [] }]));
}

// Elements for drawing a body's orbit line at date t: with fixes, the
// two-body orbit of the fix nearest t (one object per fix, built once, so a
// caller may cache on identity); without, the body's own elements. Drawn
// from the single elements, Lucy's targets were 10,000 km (Dinkinesh) to
// 1.4 million km (Patroclus) off their own fixed positions at the flybys.
export function smallBodyOrbitElements(key, t) {
  const el = SMALL_BODIES[key] && SMALL_BODIES[key].elements, o = _orbits[key];
  if (!o || !o.length) return el;
  let best = o[0];
  for (const q of o) if (Math.abs(q._t - t) < Math.abs(best._t - t)) best = q;
  return best;
}
