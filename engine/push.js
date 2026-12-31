// push.js -- a flexible push on a massless particle (engine 0.37.0): a
// vector, where it comes from, how long it lasts, and how its strength
// changes with distance and with rotation. Written for comets:
//  - a comet's own recoil. Ice turns to gas on the sunlit side and pushes
//    the comet the other way (a "non-gravitational force"). It moves
//    Borrelly 820 km in 60 days near the Sun, and nothing beyond about 3 AU;
//  - the gas and dust streaming off a comet, felt by a craft near it.
//
// A particle's `push` is one term or a list of them; terms add up. A term:
//   accel: [aR, aT, aN]   an acceleration in system units (AU/day^2), or
//   forceN: [3], massKg   newtons on a mass (a number or a schedule), or
//   flow: {kgS, speedMs, areaM2, massKg, cd = 2}
//                         a stream leaving the source at speedMs in all
//                         directions, felt as drag. Its density falls as
//                         1/d^2 by itself; the drag goes by the speed
//                         between stream and craft, so a fast flyby is
//                         mostly braked and a craft keeping station is
//                         blown outward.
//   from: 'star' (default), the name of a body of the system, or
//         {at: (t) => ({pos, vel})}, relative to the star: a source the
//         system doesn't integrate (a comet on its own fixes).
//   frame: 'rtn' (default): R away from the source, N along r x v about it,
//         T = N x R, roughly along the motion; or 'inertial'.
// and, all optional (left out, the factor is 1):
//   on: [[t0, t1], ...]   when it pushes (default: always). The integrator
//         stops at every edge.
//   sun: 'water-ice' | {alpha, r0, m, n, k} | {r0, power} | {table: [[r, f], ...]}
//         the strength by the emitter's distance r from the star. The
//         emitter is the particle itself for a push from the star (a
//         comet's own ice), else the source. 'water-ice' is the standard law
//         of comet orbits, 1 at 1 AU: alpha (r/r0)^-m (1 + (r/r0)^n)^-k
//         (Marsden, Sekanina, and Yeomans 1973, AJ 78, 211), which is what
//         JPL's A1, A2, A3 (AU/day^2) multiply. A power law is (r/r0)^-power.
//   delay: days   `sun` reads the distance this much earlier (JPL's DT:
//         the most gas comes some days after perihelion).
//   falloff: {r0, power = 2}   the strength by the particle's distance d
//         from the source: (d/r0)^-power. Not for flow, which has its own.
//   rhythm: {period, epoch = 0, terms: [[amp, phaseDeg], ...]}
//         by time alone: 1 + sum_k amp_k cos(2 pi k (t - epoch)/period - phase_k),
//         k = 1, 2, ... (day and night on a turning comet).
//   spin: {period, epoch = 0, pole = [0, 0, 1], terms: [[amp, lonDeg], ...]}
//         by where the particle is over the turning source:
//         1 + sum_k amp_k cos(k (lon - lon_k)), lon the particle's
//         longitude on it. A jet sweeps past a hovering craft, and an
//         orbiting craft passes over the jet, by the same line of code.
// A period also caps the step at a twelfth of itself, and a nearby source
// at a fifth of d / speed, so no step jumps over a turn or a flyby. Leave
// out a rhythm that is short beside the orbit when only the path over
// months matters: it averages to nothing and costs steps.
// Off per run with off: ['push']; rkf78 only.
// Shared with `thrust` (nbody.js; engine 0.37.1): the axes, a force over its
// mass, the on/off spans and their edges, and the power law of distance.

import { forceMass, keplerDrift, massAt, powerLimit, rtnAbout, scheduleAt, spanIndex } from './nbody.js';

export const WATER_ICE = { alpha: 0.1112620426, r0: 2.808, m: 2.15, n: 5.093, k: 4.6142 };
const GM_TO_SI = (149597870700 ** 3) / (86400 * 86400), ACC_TO_SI = 149597870700 / (86400 * 86400);
const D2R = Math.PI / 180, bad = (m) => { throw new Error('nbody push: ' + m); };
const vec3 = (a) => Array.isArray(a) && a.length === 3 && a.every(Number.isFinite);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const n = Math.hypot(...a); return n > 0 ? a.map((q) => q / n) : null; };

// (r/r0)^-power: an engine's power limit without its cap.
const powerLaw = (L) => ({ f1: 1, fmax: Infinity, n: L.power ?? 2, rRef: L.r0 });

// The strength at distance r from the star.
export function sunFactor(law, r) {
  if (law == null) return 1;
  const L = law === 'water-ice' ? WATER_ICE : law;
  if (L.table) return scheduleAt(L.table, r);
  if (L.alpha == null) return powerLimit(powerLaw(L), r);
  const q = r / L.r0;
  return L.alpha * Math.pow(q, -L.m) * Math.pow(1 + Math.pow(q, L.n), -L.k);
}

function checkSun(law) {
  if (law == null || law === 'water-ice') return;
  if (typeof law !== 'object') bad("sun is 'water-ice' or a law, not " + law);
  if (law.table) {
    if (law.table.length < 2 || law.table.some((p, i) => !Number.isFinite(p[0]) || !Number.isFinite(p[1]) || (i && !(p[0] > law.table[i - 1][0])))) bad('a sun table is [[r, factor], ...] with r rising');
  } else if (!(law.r0 > 0) || !(law.alpha != null ? [law.alpha, law.m, law.n, law.k] : [law.power]).every(Number.isFinite)) bad('a sun law is {alpha, r0, m, n, k}, {r0, power} or {table}');
}

function harmonics(q, what, flow) {
  if (!q) return null;
  const terms = q.terms || [];
  if (!(q.period > 0) || !Array.isArray(terms) || !terms.length || terms.some((c) => !Array.isArray(c) || !Number.isFinite(c[0]) || !Number.isFinite(c[1] ?? 0))) bad(what + ' needs a period > 0 and terms [[amp, deg], ...]');
  if (flow && terms.reduce((s, c) => s + Math.abs(c[0]), 0) > 1) bad(what + ": a stream can't be negative (amplitudes adding to more than 1)");
  return { w: 2 * Math.PI / q.period, period: q.period, epoch: q.epoch ?? 0, terms: terms.map(([a, p = 0]) => [a, p * D2R]) };
}

// The terms of particle k, checked. index: body name -> its place in the system.
export function pushEntries(spec, k, index, units = {}) {
  const accToSI = units.accToSI ?? ACC_TO_SI, L = Math.sqrt((units.gmToSI ?? GM_TO_SI) / accToSI), T = Math.sqrt(L / accToSI);
  return (Array.isArray(spec) ? spec : [spec]).map((p) => {
    if ([p.accel, p.forceN, p.flow].filter((q) => q != null).length !== 1) bad('a term has one of accel, forceN and flow');
    if (!p.flow && !vec3(p.accel || p.forceN)) bad('accel and forceN are three numbers');
    if (p.frame && p.frame !== 'rtn' && p.frame !== 'inertial') bad("frame is 'rtn' or 'inertial', not " + p.frame);
    const from = p.from ?? 'star', e = { k, at: null, src: 0, accToSI, L, T, rtn: p.frame !== 'inertial', sun: p.sun ?? null, delay: p.delay ?? 0 };
    if (typeof from === 'object') { if (typeof from.at !== 'function') bad('from is a name or {at: (t) => ({pos, vel})}'); e.at = from.at; }
    else if (from !== 'star' && (e.src = index(from)) < 0) bad('no body ' + from);
    if (e.src === k) bad("a particle's own recoil is a push from the star, not from itself");
    e.near = !!e.at || e.src !== 0;
    checkSun(e.sun);
    if (!Number.isFinite(e.delay) || (e.delay && e.near)) bad('delay is a number of days, for a push from the star');
    if (p.accel) e.a = p.accel.slice();
    else if (p.forceN) { e.a = p.forceN.map((q) => q / accToSI); e.mass = forceMass(p.massKg, 'push'); }
    else {
      const f = p.flow;
      if (!(f.kgS >= 0) || !(f.speedMs > 0) || !(f.areaM2 > 0) || !((f.cd ?? 2) > 0)) bad('flow needs kgS, speedMs, areaM2 and massKg');
      if (p.falloff || p.frame) bad('flow has its own falloff and direction');
      e.flow = { kgS: f.kgS, u: f.speedMs, half: 0.5 * (f.cd ?? 2) * f.areaM2 }; e.mass = forceMass(f.massKg, 'push');
    }
    if (p.falloff) {
      if (!(p.falloff.r0 > 0) || !Number.isFinite(p.falloff.power ?? 2)) bad('falloff is {r0, power}');
      e.fall = powerLaw(p.falloff);
    }
    const on = p.on || [];
    if (!Array.isArray(on) || on.some(([a, b], i) => !(b > a) || (i && a < on[i - 1][1]))) bad('on is [[t0, t1], ...] in time order, not overlapping');
    e.always = !p.on; e.t0 = on.map((q) => q[0]); e.t1 = on.map((q) => q[1]);
    e.rhythm = harmonics(p.rhythm, 'rhythm', p.flow);
    e.spin = harmonics(p.spin, 'spin', p.flow);
    if (e.spin) {
      const Z = unit(p.spin.pole || [0, 0, 1]);
      if (!Z) bad('spin needs a pole');
      const X = unit(cross([0, 0, 1], Z)) || [1, 0, 0];   // longitude 0 at the epoch: the equator's node on the x-y plane
      e.spin.Z = Z; e.spin.X = X; e.spin.Y = cross(Z, X);
    }
    return e;
  });
}

// The particle's state about a term's source, and the source's distance from the star.
function about(e, x, v, t) {
  const q = 3 * e.k, rel = (a, s) => [a[q] - a[s], a[q + 1] - a[s + 1], a[q + 2] - a[s + 2]];
  if (e.at) {
    const s = e.at(t), p = rel(x, 0), u = rel(v, 0);
    return { d: p.map((c, j) => c - s.pos[j]), w: u.map((c, j) => c - s.vel[j]), rSun: Math.hypot(...s.pos) };
  }
  const s = 3 * e.src, d = rel(x, s), w = rel(v, s);
  return { d, w, rSun: e.src ? Math.hypot(x[s] - x[0], x[s + 1] - x[1], x[s + 2] - x[2]) : Math.hypot(...d) };
}

// One term's acceleration on its particle, system units. tSpan: a time inside the step, which names the `on` span.
export function pushVector(e, x, v, t, gm0, tSpan = t) {
  if (!e.always && spanIndex(e, tSpan) < 0) return null;
  const { d, w, rSun } = about(e, x, v, t), dist = Math.hypot(...d);
  let f = 1;
  if (e.sun) f *= sunFactor(e.sun, e.delay ? Math.hypot(...keplerDrift(gm0, d, w, -e.delay).pos) : rSun);
  if (e.fall) f *= powerLimit(e.fall, dist);
  if (e.rhythm) { const a = e.rhythm.w * (t - e.rhythm.epoch); f *= e.rhythm.terms.reduce((s, [amp, ph], i) => s + amp * Math.cos((i + 1) * a - ph), 1); }
  if (e.spin) {
    const lon = Math.atan2(dot(d, e.spin.Y), dot(d, e.spin.X)) - e.spin.w * (t - e.spin.epoch);
    f *= e.spin.terms.reduce((s, [amp, l], i) => s + amp * Math.cos((i + 1) * (lon - l)), 1);
  }
  f /= massAt(e, t, tSpan);
  if (e.flow) {   // drag: 1/2 cd A rho |w| w, w the stream's velocity past the craft (m/s), rho = kgS / (4 pi d^2 u)
    const dm = dist * e.L, s = d.map((c, j) => e.flow.u * c / dist - w[j] * e.L / e.T);
    const c = f * e.flow.half * e.flow.kgS / (4 * Math.PI * dm * dm * e.flow.u) * Math.hypot(...s) / e.accToSI;
    return s.map((q) => c * q);
  }
  if (!e.rtn) return e.a.map((q) => f * q);
  const { R, T, N } = rtnAbout(...d, ...w);
  if (!Number.isFinite(N[0])) return R.map((c) => f * e.a[0] * c);   // no motion across the line to the source: only R is defined
  return [0, 1, 2].map((j) => f * (e.a[0] * R[j] + e.a[1] * T[j] + e.a[2] * N[j]));
}

export function pushAccelerations(sys, x, v, out, t) {
  for (const e of sys.push) {
    const a = pushVector(e, x, v, t, sys.gm[0], sys.tStepMid ?? t);
    if (a) for (let j = 0; j < 3; j++) out[3 * e.k + j] += a[j];
  }
}

// The longest step from here that can't miss a turn or a pass close to a source.
export function pushMaxStep(sys) {
  let h = Infinity;
  for (const e of sys.push) {
    for (const q of [e.rhythm, e.spin]) if (q) h = Math.min(h, q.period / (12 * q.terms.length));
    if (e.near) { const { d, w } = about(e, sys.x, sys.v, sys.t), s = Math.hypot(...w); if (s > 0) h = Math.min(h, 0.2 * Math.hypot(...d) / s); }
  }
  return h;
}
