// moonfixes.js -- the moons we draw, on JPL's ephemerides (engine 0.8.0, PL1c system layer).
//
// The drawn moons' models (computeSatelliteOffsetAnalytic: precessing
// ellipses) are off from Horizons by up to thousands of km (Enceladus
// 3,300, Tethys 5,700, Iapetus 6,000 km over 2000-2010). A moon fix is a
// correction to that model, fitted per moon and per decade to Horizons
// by tools/fit_moon_fixes.py (data/bodies/moon_fixes.json; the v2 build
// splits it into planets/moons/<system>/<decade> chunks):
//
//   pos = model + R^T q(t),  R = the model's (radial, along-track, normal) frame,
//   q(t) = sum_k B_k(u) (c0_k + sum_f [a_fk cos 2 pi f (t - T0) + b_fk sin 2 pi f (t - T0)]),
//
// B_k uniform cubic B-splines in u = (t - T0) / dk. The splines carry the
// slow changes; the frequencies are the moon's own and the lines its
// neighbours put on it. Each chunk meets |pos - Horizons| <= 1e-5 of the
// moon's distance from the planet (with margin) over its decade; the
// velocity is the model's plus the correction's exact derivative.
//
// A moon is corrected only where a loaded chunk covers t; elsewhere it is
// the model. Moon fixes move the moons only: planet centres (planetfixes.js
// planetCentreOffset) and the Moon's heliocentric state for flight legs
// (computeMoonStateAtDays) keep the models, so paths and planets don't
// change when a system view loads its moons. Planet-centred legs pinned
// to a moon (planetocentricEndpointKm) do follow, which is the point:
// a flyby's craft-minus-moon offset then sits on the real moon.
//
// Second form (engine 0.14.0), pieces with form 'kepler' (Nereid): Horizons
// states about the system barycentre at times t (s: km, km/day), and
// between two of them the two-body arcs about mu from both, blended with
// w = s^2 (3 - 2 s), as the planets' 'kepler' fixes (exact at each fix,
// velocity continuous). The planet's centre is then taken off with
// planetCentreOffset (the moons' models, as the planet positions use), so
// the moon is planet-centred like the others. Why Nereid: about Neptune's
// centre it carries Neptune's 74 km, 5.88-d wobble (Triton), and its
// e = 0.75 pericentre needs harmonics to ~80 / period; the spline form
// can't meet its bound (docs/fit-reports/moons-nereid.md).

import { AU_KM } from './constants.js';
import { computeSatelliteOffsetAnalytic } from './kepler.js';
import { MOON_ELEMENTS, PHOBOS_ELEMENTS, DEIMOS_ELEMENTS, OUTER_MOONS, OBSERVED_MOONS, CHARON_ELEMENTS } from './bodies.js';
import { clearCaches } from './registry.js';
import { keplerDrift } from './nbody.js';
import { planetCentreOffset } from './planetfixes.js';

const SYSTEMS = ['Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto'];
function moonElements(name) {
  if (name === 'Moon') return MOON_ELEMENTS;
  if (name === 'Phobos') return PHOBOS_ELEMENTS;
  if (name === 'Deimos') return DEIMOS_ELEMENTS;
  if (name === 'Charon') return CHARON_ELEMENTS;
  for (const list of [...Object.values(OUTER_MOONS), ...Object.values(OBSERVED_MOONS)]) for (const m of list) if (m.name === name) return m.elements;
  return null;
}

const _fits = {};          // moon name -> [{from, to, fit}]
let _declared = {};        // system -> [{id, from, to}]
const _loaded = new Set(); // "<system>/<id>"
let _generation = 0;
export function moonFixesGeneration() { return _generation; }

// q and dq/dt (km, km/day) of one fit at t.
function evalFit(f, t) {
  const u = (t - f.T0) / f.dk, i = Math.floor(u), s = u - i, s2 = s * s, s3 = s2 * s;
  const w = [((1 - s) ** 3) / 6, (3 * s3 - 6 * s2 + 4) / 6, (-3 * s3 + 3 * s2 + 3 * s + 1) / 6, s3 / 6];
  const wd = [-((1 - s) ** 2) / 2, (9 * s2 - 12 * s) / 6, (-9 * s2 + 6 * s + 3) / 6, s2 / 2].map((x) => x / f.dk);
  const nf = f.f.length, nblk = 1 + 2 * nf, nb = f.nb;
  const phi = [1], phid = [0];
  for (const fr of f.f) {
    const om = 2 * Math.PI * fr, ph = om * (t - f.T0), c = Math.cos(ph), sn = Math.sin(ph);
    phi.push(c, sn); phid.push(-om * sn, om * c);
  }
  const q = [0, 0, 0], qd = [0, 0, 0];
  if (i < 0 || i + 3 >= nb) return { q, qd }; // outside the fit (not reached: chunks cover only their span)
  for (let c = 0; c < 3; c++) {
    for (let b = 0; b < nblk; b++) {
      const off = (c * nblk + b) * nb + i;
      let v = 0, vd = 0;
      for (let j = 0; j < 4; j++) { const k = f.c[off + j]; v += w[j] * k; vd += wd[j] * k; }
      q[c] += phi[b] * v;
      qd[c] += phid[b] * v + phi[b] * vd;
    }
  }
  return { q, qd };
}

function fixedState(el, f, t) {
  const s = computeSatelliteOffsetAnalytic(el, t);
  const p = s.posAU.map((x) => x * AU_KM), v = s.velAU.map((x) => x * AU_KM);
  // the model's RTN frame and its two-body rate
  const rn = Math.hypot(p[0], p[1], p[2]);
  const rh = p.map((x) => x / rn);
  const h = [p[1] * v[2] - p[2] * v[1], p[2] * v[0] - p[0] * v[2], p[0] * v[1] - p[1] * v[0]];
  const hn = Math.hypot(h[0], h[1], h[2]);
  const nh = h.map((x) => x / hn);
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const th = cross(nh, rh);
  const rv = rh[0] * v[0] + rh[1] * v[1] + rh[2] * v[2];
  const rhd = [0, 1, 2].map((j) => (v[j] - rv * rh[j]) / rn);
  const thd = cross(nh, rhd);
  const { q, qd } = evalFit(f, t);
  const pos = [0, 1, 2].map((j) => p[j] + rh[j] * q[0] + th[j] * q[1] + nh[j] * q[2]);
  const vel = [0, 1, 2].map((j) => v[j] + rhd[j] * q[0] + thd[j] * q[1] + rh[j] * qd[0] + th[j] * qd[1] + nh[j] * qd[2]);
  return { ...s, posAU: pos.map((x) => x / AU_KM), velAU: vel.map((x) => x / AU_KM), rKm: Math.hypot(pos[0], pos[1], pos[2]) };
}

// A 'kepler' piece at t: barycentric arcs, then minus the planet's centre offset.
function systemOf(name) {
  if (name === 'Moon') return 'Earth';
  if (name === 'Phobos' || name === 'Deimos') return 'Mars';
  if (name === 'Charon') return 'Pluto';
  for (const [sys, list] of [...Object.entries(OUTER_MOONS), ...Object.entries(OBSERVED_MOONS)]) if (list.some((m) => m.name === name)) return sys;
  return null;
}
function arcState(el, f, t, system) {
  const ts = f.t, n = ts.length;
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  const h = ts[hi] - ts[lo], s = Math.min(1, Math.max(0, (t - ts[lo]) / h)), w = s * s * (3 - 2 * s), dw = 6 * s * (1 - s) / h;
  const a = f.s[lo], b = f.s[hi];
  const L = keplerDrift(f.mu, a.slice(0, 3), a.slice(3, 6), t - ts[lo]);
  const R = keplerDrift(f.mu, b.slice(0, 3), b.slice(3, 6), t - ts[hi]);
  const o = planetCentreOffset(system, t);
  const pos = [0, 1, 2].map((j) => ((1 - w) * L.pos[j] + w * R.pos[j]) / AU_KM - o.pos[j]);
  const vel = [0, 1, 2].map((j) => ((1 - w) * L.vel[j] + w * R.vel[j] + dw * (R.pos[j] - L.pos[j])) / AU_KM - o.vel[j]);
  const s0 = computeSatelliteOffsetAnalytic(el, t);
  return { ...s0, posAU: pos, velAU: vel, rKm: Math.hypot(pos[0], pos[1], pos[2]) * AU_KM };
}

// The moon's own model where no fix covers t. OBSERVED_MOONS' elements are
// about the system barycentre: the planet's centre is taken off.
function modelState(el, t, system) {
  const s = computeSatelliteOffsetAnalytic(el, t);
  if (!el.barycentric) return s;
  const o = planetCentreOffset(system, t);
  const pos = [0, 1, 2].map((j) => s.posAU[j] - o.pos[j]), vel = [0, 1, 2].map((j) => s.velAU[j] - o.vel[j]);
  return { ...s, posAU: pos, velAU: vel, rKm: Math.hypot(pos[0], pos[1], pos[2]) * AU_KM };
}

function install(name) {
  const el = moonElements(name);
  if (!el) return;
  const list = (_fits[name] || []).slice().sort((a, b) => a.from - b.from);
  if (!list.length) { delete el._fix; return; }
  const system = systemOf(name);
  el._fix = (t) => {
    for (const x of list) if (t >= x.from && t < x.to) return x.fit.form === 'kepler' ? arcState(el, x.fit, t, system) : fixedState(el, x.fit, t);
    return modelState(el, t, system);
  };
}

function changed() {
  _generation++;
  clearCaches();
}

// moons: {name: [piece, ...]} -- a decade is one piece or several, each
// with its own [from, to).
function addFits(moons) {
  for (const [name, pieces] of Object.entries(moons || {})) {
    if (!moonElements(name)) continue;
    for (const fit of pieces) (_fits[name] = _fits[name] || []).push({ from: fit.from, to: fit.to, fit });
    install(name);
  }
}

function reset() {
  for (const name of Object.keys(_fits)) { delete _fits[name]; const el = moonElements(name); if (el) delete el._fix; }
  _declared = {}; _loaded.clear();
}

// The whole data/bodies/moon_fixes.json (tools, checks), or null for the models.
export function setMoonFixes(data) {
  reset();
  for (const [name, m] of Object.entries((data && data.moons) || {}))
    for (const ch of Object.values(m.chunks || {})) addFits({ [name]: ch.pieces });
  changed();
}

// Lazy loading (v2): table = {system: [{id, from, to}]}; moonFixesMissing
// names a system's unloaded chunks within marginDays of t; addMoonFixChunk
// installs one ({system, id, from, to, moons: {name: [piece]}}).
export function declareMoonFixChunks(table) {
  reset();
  for (const [sys, list] of Object.entries(table || {}))
    _declared[sys] = list.map((c) => ({ id: c.id, from: c.from == null ? -Infinity : c.from, to: c.to == null ? Infinity : c.to }));
  changed();
}

export function moonFixesMissing(system, t, marginDays = 0) {
  const out = [];
  for (const c of _declared[system] || []) {
    if (_loaded.has(system + '/' + c.id)) continue;
    if (c.to > t - marginDays && c.from <= t + marginDays) out.push(c.id);
  }
  return out;
}

export function addMoonFixChunk(chunk) {
  const key = chunk && chunk.system + '/' + chunk.id;
  if (!chunk || _loaded.has(key)) return false;
  _loaded.add(key);
  addFits(chunk.moons);
  changed();
  return true;
}

export function moonFixesInfo() {
  const moons = {};
  for (const [name, list] of Object.entries(_fits)) moons[name] = list.length;
  return { moons, declared: Object.fromEntries(Object.entries(_declared).map(([s, l]) => [s, l.map((c) => c.id)])), loaded: [..._loaded] };
}

export const MOON_FIX_SYSTEMS = SYSTEMS;
