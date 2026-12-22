// coastlegs.js -- coasts drawn by physics, not by dense fixes (engine 0.18.0;
// docs/TODO.md §0 "Engine: draw coasts with physics"; user, 2026-12-20:
// "we want good physics rather than constant data polling").
//
// A fix-to-fix flight is drawn as two-body Lambert arcs between JPL
// Horizons states. Two-body arcs drift off a real coast within days to
// weeks (planets, the Sun's 1PN term, sunlight), so the Horizons writer
// places a "drift" fix wherever the drift reaches the bound: BepiColombo
// carries 358 of them, and Parker's 3,660 km of radiation-pressure drift
// in 42 days near perihelion is hidden by them. A coast leg instead
// integrates the craft from the fix at its start with the engine's n-body
// physics (nbody.js, RKF 7(8)): the Sun with its 1PN term, the eight
// planets, radiation pressure from the craft's own area and mass, and
// optionally its thermal re-radiation. The fixes left are the events
// (launch, burns, gravity-sphere crossings, the end), which physics can't
// know; between them, physics draws.
//
// Leg (data/README.md "Coast legs"): a schema-1 lambert leg with
//   "model": "nbody",
//   "fromBody": {"fixedPos": [...], "fixedVel": [...], "fix": "f041"},
//   "toBody":   {"fixedPos": [...], "fixedVel": [...], "fix": "f060"},
//   "forces": {"planets": true, "relativity": true, "srp": true, "thermal": false, "thrust": true},
//   "join": "blend" | "forward"
// so everything that reads a leg's type, dates and end points (leg
// boundaries, timelines, flyby markers, v1) still works; only the drawn
// position and velocity inside the leg come from here. `forces` switches
// terms per leg (absent keys take the defaults above; srp defaults on when
// the flight has a `physical.srp` block); `srp` and `thermal` may also be
// objects that override the flight's values for this leg ({beta} from a
// fit, or an area form). `thrust` (engine 0.19.0) defaults on when the
// flight has `physical.thrust`; a leg turns it off with "thrust": false.
// A leg's own "thrust" list is refused: thrust is the flight's, by time.
//
// Craft properties, flight level (`physical`):
//   "physical": {
//     "mass": [{"t": "2018-10-20T01:45:00Z", "kg": 4074, "kind": "known", "source": "..."},
//              {"t": "2026-06-15T13:24:00Z", "kg": 3684, "kind": "calculated", "how": "..."}, ...],
//     "srp": {"cr": 1.3, "areaM2": 30.2},            // or areaM2: [{"t", "m2"}, ...]
//     "thermal": {"absorptance": 1, "emitFront": 1, "emitBack": 0, "k": [0, 0, 0]},
//     "thrust": {"frame": "rtn",
//                "arcs": [{"tRef": "...Z", "on": [["...Z", "...Z"], ...], "thrustMn": [c0, c1, ...],
//                          "alphaDeg": [...], "betaDeg": [...]}, ...],          // laws (the physics)
//                "kicks": [{"t": "...Z", "dvMs": [dR, dT, dN], "kind": "chemical"}, ...],
//                "rows": [[from, to, dvR, dvT, dvN], ...],                      // or per-row pushes (the detector's)
//                "source": "derived", "tool": "tools/thrust_model.py", "commit": "...", "isp": 4300}
//   }
// Mass and area are linear between points and held beyond the ends; two
// points at the same time are a step (a module jettisoned). `kind` is
// `known` (published) or `calculated` (ours: from burns and an Isp).
// srp is the cannonball area form, beta = cr A(t) / m(t) x L / (4 pi c
// GM_sun); thermal is nbody.js's plate and RTN form, off unless a leg
// turns it on. thrust (engine 0.19.0): arcs are laws, each an engine
// arc's thrust in mN (a polynomial in days from tRef: a level and its
// drift) and steering (alpha from T toward R, beta toward N, degrees,
// polynomials likewise), on over its `on` intervals (the gaps are pauses),
// with a = F / m from physical.mass. With physical.thrust.power {f1Mn,
// fmaxMn, n} (a power-limited engine on solar arrays: the most it gives at
// r AU is min(fmaxMn, f1Mn r^-n)) an arc gives `throttle` (a polynomial
// fraction of that) in place of thrustMn. kicks are instantaneous delta-v (a
// chemical burn as the trajectory files carry it), in the RTN frame just
// before. Or rows (tools/thrust_fit.py's per-day pushes): rows of a constant
// push, each the delta-v in m/s that it gives over its own time (from
// tools/thrust_fit.py: one row per day), along R (from the Sun), T (N x
// R) and N (r x v), or the ecliptic axes with "frame": "inertial"; rows
// in time order, not overlapping. The leg's integration stops at every
// row edge. The mass the thrust burns is in physical.mass (calculated
// points from the same tool), so radiation pressure sees it.
//
// Joining the fixes: integrated forward from the start fix, the arc
// misses the end fix by the model's error (a few hundred km over months
// for these craft). With join 'blend' (the default) the leg is also
// integrated backward from the end fix and the two are blended with
// w = s^2 (3 - 2 s), as the planet, moon and small-body fixes are: exact
// at both fixes, velocity continuous, and nowhere farther from either
// physical solution than their difference (reported as missKm). 'forward'
// draws the forward arc alone (for checks).
//
// Where and when: integrated in the app, lazily, the first time a date in
// the leg is drawn or asked for, then kept (one object per leg, cleared
// with the flight's other caches when its data changes): samples at every
// accepted RKF step, steps capped so the craft turns at most COAST_DTHETA
// about the Sun between samples, read by two-body arcs from the two
// neighbouring samples, blended (coastSample): the Sun's pull, which a
// cubic would miss by ~100 km near Parker's perihelion at this spacing, is
// exact, and what is left is the other terms over one step (< 0.1 km).
// No per-frame work; a window is a slice of the samples (pathcache.js).
// Not in the build: the samples are bigger than the fixes they replace,
// and the path file would grow instead of shrink.
//
// Planets: the analytic elements (computeStateVectorAnalytic), as the
// small-body spans use, so every device draws the same path whichever
// planet chunks it has loaded. They are tabulated once per leg every
// PLANET_TABLE_DAYS and read by 4-point Lagrange interpolation (Mercury
// within ~4 km of its elements; the pull on the craft changes by far less
// than the leg's error), which makes the integration ~10 times cheaper
// than solving Kepler's equation for eight planets at every stage. Coasts end at the gravity sphere of a
// flyby (1% of the Sun's pull), where a planet's ephemeris error would be
// amplified; inside it the flight keeps its fixes.
//
// Time: the integration runs in TT (UTC + ttMinusUtcSeconds), so a leg
// that spans a leap second keeps its timing; samples are stored in the
// engine's UTC days.

import { getRaw, registerCache } from './registry.js';
import { AU_KM, GM_SUN_AU3_DAY2 } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { makeSystem, integrate, keplerDrift } from './nbody.js';
import { PLANET_PERTURBERS } from './smallbodyfixes.js';
import { PLANET_ELEMENTS } from './bodies.js';
import { computeStateVectorAnalytic } from './kepler.js';
import { ttMinusUtcSeconds } from './planetfixes.js';

export const COAST_TOL = 1e-12;       // rkf78 relative tolerance (1e-11: up to 67 km off near Venus passes; 1e-12: 32 km, +8% time)
export const COAST_DTHETA = 0.05;     // rad turned about the Sun per sample (read by coastSample)
export const PLANET_TABLE_DAYS = 1;
export const COAST_MAX_STEP = 4;      // days, whatever the angular rate
const MASS_KINDS = ['known', 'calculated'];
const TERM_DEFAULTS = { planets: true, relativity: true, thermal: false };

export function isNbodyLeg(leg) {
  return !!leg && leg.type === 'lambert' && leg.model === 'nbody';
}

const utcDays = (iso) => daysSinceJ2000(parseFlightDate(iso));
const toTT = (t) => t + ttMinusUtcSeconds(t) / 86400;
const toUTC = (tt) => tt - ttMinusUtcSeconds(tt - 69.184 / 86400) / 86400;

// A mass or area series [{t, <field>}] -> nbody schedule [[tTT, value], ...].
function schedule(series, field, what) {
  if (!Array.isArray(series)) return series;
  if (!series.length) throw new Error('coast legs: ' + what + ' is empty');
  return series.map((p) => {
    if (!(field === 'deg' ? Number.isFinite(p[field]) : p[field] > 0) || typeof p.t !== 'string') throw new Error('coast legs: ' + what + ' points are {t, ' + field + (field === 'deg' ? '}' : ' > 0}'));
    if (p.kind != null && !MASS_KINDS.includes(p.kind)) throw new Error('coast legs: ' + what + ' kind is known or calculated, not ' + p.kind);
    return [toTT(utcDays(p.t)), p[field]];
  });
}

// The flight's mass history as an nbody schedule (or null). Engine 0.22.0:
// with craftKey, a sub-craft's own (craft[].physical.mass; subcraft.js
// craftMassSeries): the primary's series steps down where a module leaves
// and ends at the separation, each sub-craft's starts there.
export function massSchedule(raw, craftKey = null) {
  const c = craftKey ? (raw.craft || []).find((x) => x.key === craftKey && x.role === 'sub-craft') : null;
  if (craftKey && !c) throw new Error('coast legs: no sub-craft ' + craftKey);
  const m = c ? c.physical && c.physical.mass : raw.physical && raw.physical.mass;
  return m ? schedule(m, 'kg', c ? 'craft[' + craftKey + '].physical.mass' : 'physical.mass') : null;
}

// The force terms of one leg, resolved to nbody particle specs:
// {planets, relativity, srp: spec | null, thermal: spec | null}.
export function coastForces(raw, leg) {
  const f = { ...TERM_DEFAULTS, srp: !!(raw.physical && raw.physical.srp), ...(leg.forces || {}) };
  const phys = raw.physical || {};
  if (!('thrust' in f)) f.thrust = !!phys.thrust;
  for (const k of Object.keys(f)) if (!['planets', 'relativity', 'srp', 'thermal', 'thrust'].includes(k)) throw new Error('coast legs: unknown force ' + k);
  if (leg.thrust && leg.thrust.length)
    throw new Error('coast legs: a leg carries no thrust list; give it in physical.thrust (by time) and switch it per leg with forces.thrust');
  if (f.thrust && typeof f.thrust !== 'boolean') throw new Error('coast legs: forces.thrust is true or false');
  const mass = massSchedule(raw);
  let srp = null;
  if (f.srp && typeof f.srp === 'object') srp = { ...f.srp };
  else if (f.srp) {
    const s = phys.srp;
    if (!s) throw new Error('coast legs: srp is on but the flight has no physical.srp');
    // a value by time [{t, m2|deg}] -> nbody schedule; {byR} and numbers pass as they are
    const law = (q, field, what) => (Array.isArray(q) ? schedule(q, field, what) : q);
    srp = s.beta != null ? { beta: s.beta } : {
      ...(s.cr != null ? { cr: s.cr } : {}),
      ...(s.areaM2 != null ? { areaM2: law(s.areaM2, 'm2', 'physical.srp.areaM2') } : {}),
      massKg: s.massKg != null ? s.massKg : mass,
    };
    if (s.plates) srp.plates = s.plates.map((pl, i) => ({ ...pl, areaM2: law(pl.areaM2, 'm2', 'physical.srp.plates[' + i + '].areaM2'),
      ...(pl.tiltDeg != null ? { tiltDeg: law(pl.tiltDeg, 'deg', 'physical.srp.plates[' + i + '].tiltDeg') } : {}) }));
    if (s.shadow) srp.shadow = s.shadow;   // no occulters in a coast leg (planets are a table): kept for the engine's other uses
  }
  if (srp && srp.beta == null && (srp.massKg == null || (srp.areaM2 == null && !srp.plates) || (srp.areaM2 != null && !(srp.cr > 0))))
    throw new Error('coast legs: the srp area form needs cr, areaM2 (or plates) and a mass (physical.mass)');
  let thermal = null;
  if (f.thermal) {
    const t = typeof f.thermal === 'object' ? f.thermal : phys.thermal;
    if (!t) throw new Error('coast legs: thermal is on but the flight has no physical.thermal');
    thermal = { ...t };
    if (t.absorptance != null && t.areaM2 == null && (!srp || srp.beta != null)) {
      // the plate's area and mass: the srp area form's, or the flight's
      const s = phys.srp || {};
      thermal.areaM2 = Array.isArray(s.areaM2) ? schedule(s.areaM2, 'm2', 'physical.srp.areaM2') : s.areaM2;
      thermal.massKg = mass;
    }
  }
  let thrust = null;
  if (f.thrust) {
    if (!phys.thrust) throw new Error('coast legs: thrust is on but the flight has no physical.thrust');
    thrust = thrustSpec(phys.thrust, mass);
  }
  return { planets: !!f.planets, relativity: !!f.relativity, srp, thermal, thrust };
}

// physical.thrust -> an nbody particle `thrust` (acceleration form, TT days,
// AU/day^2): each row's delta-v spread evenly over its own time.
const MS_TO_AU_DAY = 86400 / (AU_KM * 1000);
export function thrustSpec(th, mass = null) {
  const frame = th.frame || 'rtn';
  const kicks = (th.kicks || []).map((q) => {
    if (typeof q.t !== 'string' || !Array.isArray(q.dvMs) || q.dvMs.length !== 3 || q.dvMs.some((x) => !Number.isFinite(x)))
      throw new Error('coast legs: a physical.thrust kick is {t, dvMs: [3 numbers]}');
    return { t: toTT(utcDays(q.t)), dv: q.dvMs.map((x) => x * MS_TO_AU_DAY) };
  });
  if (th.arcs && th.rows) throw new Error('coast legs: physical.thrust takes arcs (laws) or rows, not both');
  if (th.arcs) {
    // laws: thrust in mN as a polynomial in days from tRef, steering angles in degrees likewise; a = F / m(t)
    if (!mass) throw new Error('coast legs: thrust arcs need the craft mass (physical.mass)');
    const D = Math.PI / 180, spans = [], P = th.power;
    if (P && !(P.f1Mn > 0 && P.fmaxMn > 0 && Number.isFinite(P.n))) throw new Error('coast legs: physical.thrust.power is {f1Mn, fmaxMn, n} (mN at 1 AU, cap, exponent)');
    for (const arc of th.arcs) {
      const tRef = toTT(utcDays(arc.tRef));
      if (!!arc.throttle === !!arc.thrustMn) throw new Error('coast legs: a thrust arc has thrustMn, or throttle with physical.thrust.power: ' + arc.tRef);
      if (arc.throttle && !P) throw new Error('coast legs: a throttle arc needs physical.thrust.power: ' + arc.tRef);
      const steer = { alpha: (arc.alphaDeg || [0]).map((c) => c * D), beta: (arc.betaDeg || [0]).map((c) => c * D) };
      const law = arc.throttle ? { tRef, powerN: { f1: P.f1Mn / 1000, fmax: P.fmaxMn / 1000, n: P.n, rRef: 1 }, throttle: arc.throttle, ...steer }
                               : { tRef, forceN: arc.thrustMn.map((c) => c / 1000), ...steer };
      for (const [from, to] of arc.on) {
        const t0 = toTT(utcDays(from)), t1 = toTT(utcDays(to));
        if (!(t1 > t0)) throw new Error('coast legs: a thrust arc is on for no time: ' + from);
        spans.push({ t0, t1, law });
      }
    }
    spans.sort((p, q) => p.t0 - q.t0);
    return { frame, spans, kicks, massKg: mass };
  }
  const spans = (th.rows || []).map((r) => {
    if (!Array.isArray(r) || r.length !== 5 || typeof r[0] !== 'string' || typeof r[1] !== 'string' || r.slice(2).some((q) => !Number.isFinite(q)))
      throw new Error('coast legs: a physical.thrust row is [from, to, dv1, dv2, dv3] (UTC times, m/s)');
    const t0 = toTT(utcDays(r[0])), t1 = toTT(utcDays(r[1]));
    if (!(t1 > t0)) throw new Error('coast legs: a physical.thrust row ends after it starts: ' + r[0]);
    const k = MS_TO_AU_DAY / (t1 - t0);
    return { t0, t1, acc: [r[2] * k, r[3] * k, r[4] * k] };
  });
  if (!th.rows && !kicks.length) throw new Error('coast legs: physical.thrust needs arcs, rows or kicks');
  return { frame, spans, kicks };   // nbody.js checks the order and overlaps
}

// The planets' positions every PLANET_TABLE_DAYS over [ta, tb] (TT days)
// and their pull on a craft at x[q..q+2] from it (heliocentric: direct term
// minus the planet's pull on the Sun).
export function planetTable(ta, tb, step = PLANET_TABLE_DAYS) {
  const t0 = Math.floor(Math.min(ta, tb) / step) * step - 2 * step;
  const n = Math.ceil((Math.max(ta, tb) + 2 * step - t0) / step) + 1;
  const np = PLANET_PERTURBERS.length, X = new Float64Array(n * np * 3);
  for (let i = 0; i < n; i++) for (let k = 0; k < np; k++) {
    const p = computeStateVectorAnalytic(PLANET_ELEMENTS[PLANET_PERTURBERS[k][0]], t0 + i * step).pos;
    X.set(p, (i * np + k) * 3);
  }
  return { t0, step, n, np, X };
}
function tablePull(tab, t, x, out, q) {
  const { t0, step, n, np, X } = tab;
  let i = Math.floor((t - t0) / step) - 1;           // nodes i..i+3 around t
  i = Math.max(0, Math.min(n - 4, i));
  const s = (t - t0) / step - i;                      // in [1, 2] inside the table
  const w0 = -(s - 1) * (s - 2) * (s - 3) / 6, w1 = s * (s - 2) * (s - 3) / 2, w2 = -s * (s - 1) * (s - 3) / 2, w3 = s * (s - 1) * (s - 2) / 6;
  for (let k = 0; k < np; k++) {
    const gm = PLANET_PERTURBERS[k][1], b = (i * np + k) * 3, d = np * 3;
    const px = w0 * X[b] + w1 * X[b + d] + w2 * X[b + 2 * d] + w3 * X[b + 3 * d];
    const py = w0 * X[b + 1] + w1 * X[b + 1 + d] + w2 * X[b + 1 + 2 * d] + w3 * X[b + 1 + 3 * d];
    const pz = w0 * X[b + 2] + w1 * X[b + 2 + d] + w2 * X[b + 2 + 2 * d] + w3 * X[b + 2 + 3 * d];
    const dx = px - x[q], dy = py - x[q + 1], dz = pz - x[q + 2];
    const d3 = (dx * dx + dy * dy + dz * dz) ** 1.5, p3 = (px * px + py * py + pz * pz) ** 1.5;
    out[q] += gm * (dx / d3 - px / p3); out[q + 1] += gm * (dy / d3 - py / p3); out[q + 2] += gm * (dz / d3 - pz / p3);
  }
}

// Integrate a craft from (t0, pos, vel) to t1 (TT days since J2000;
// heliocentric ecliptic J2000, AU and AU/day). Returns {ts, P, V} in time
// order (samples at every accepted step, the turn between samples capped
// at dTheta) and stats. Exported for the tools' checks against Horizons.
export function integrateCoast({ t0, pos, vel, t1, planets = true, relativity = true, srp = null, thermal = null, thrust = null,
  tol = COAST_TOL, dTheta = COAST_DTHETA, maxStepDays = COAST_MAX_STEP, table = null }) {
  const part = { name: 'craft', pos, vel };
  if (srp) part.srp = srp;
  if (thermal) part.thermal = thermal;
  if (thrust) {   // only the rows that touch this integration (the engine stops at every edge it carries)
    const lo = Math.min(t0, t1), hi = Math.max(t0, t1);
    const spans = thrust.spans.filter((q) => q.t1 > lo && q.t0 < hi);
    const kicks = (thrust.kicks || []).filter((q) => q.t >= lo && q.t <= hi);
    if (spans.length || kicks.length) part.thrust = { ...thrust, spans, kicks };
  }
  const sys0 = makeSystem({ star: { name: 'Sun', gm: GM_SUN_AU3_DAY2 }, particles: [part], epoch: t0 });
  const tab = planets ? table || planetTable(t0, t1) : null;
  const forces = planets ? [(t, x, v, out) => tablePull(tab, t, x, out, 3)] : [];
  const rel = (s) => [s.x[3] - s.x[0], s.x[4] - s.x[1], s.x[5] - s.x[2]];
  const relV = (s) => [s.v[3] - s.v[0], s.v[4] - s.v[1], s.v[5] - s.v[2]];
  const ts = [t0], P = [pos.slice()], V = [vel.slice()];
  const maxStep = (s) => {
    const r = rel(s), u = relV(s);
    const hx = r[1] * u[2] - r[2] * u[1], hy = r[2] * u[0] - r[0] * u[2], hz = r[0] * u[1] - r[1] * u[0];
    const w = Math.hypot(hx, hy, hz) / (r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);   // angular rate, rad/day
    return Math.min(maxStepDays, dTheta / Math.max(w, 1e-12));
  };
  // stop at every point of a mass or area schedule inside the leg (a step,
  // a jettison, or a change of slope), so no step straddles one
  const stops = new Set();
  const plateLaws = (srp && srp.plates || []).flatMap((pl) => [pl.areaM2, pl.tiltDeg]);
  for (const q of [srp && srp.areaM2, srp && srp.massKg, thermal && thermal.areaM2, thermal && thermal.massKg, ...plateLaws])
    if (Array.isArray(q)) for (const p of q) if ((p[0] - t0) * (t1 - p[0]) > 0) stops.add(p[0]);
  const ends = [...stops].sort((a, b) => (t1 > t0 ? a - b : b - a));
  ends.push(t1);
  let s = sys0, steps = 0, rejected = 0;
  for (const te of ends) {
    s = integrate(s, te, { method: 'rkf78', tol, relativity, forces, maxStep,
      onStep: (q) => { ts.push(q.t); P.push(rel(q)); V.push(relV(q)); } });
    steps += s.stats.steps; rejected += s.stats.rejected;
  }
  if (t1 < t0) { ts.reverse(); P.reverse(); V.reverse(); }
  return { ts, P, V, steps, rejected };
}

const stateOf = (b, what) => {
  if (!b || typeof b !== 'object' || !b.fixedPos || !b.fixedVel)
    throw new Error('coast legs: ' + what + ' needs fixedPos and fixedVel (a fix with velocity)');
  return { pos: b.fixedPos, vel: b.fixedVel };
};

// The solved leg: {tStart, tEnd, ts, P, V (UTC days, AU, AU/day), missKm:
// [forward miss at the end fix, backward miss at the start fix], dvMs,
// steps, ms, forces}. Integrated once per leg and kept.
const _coastLegCache = registerCache({});
export function getNbodyLeg(flightKey, legIndex) {
  const ck = flightKey + ':' + legIndex;
  if (_coastLegCache[ck]) return _coastLegCache[ck];
  const raw = getRaw(flightKey), leg = raw.legs[legIndex];
  if (!isNbodyLeg(leg)) throw new Error('getNbodyLeg: leg ' + legIndex + ' of "' + flightKey + '" is not an nbody leg');
  const solved = solveCoast(leg, coastForces(raw, leg));
  _coastLegCache[ck] = solved;
  return solved;
}

// Solve a leg from its own fields and resolved forces (no registry): for
// tools and checks.
export function solveCoast(leg, forces, opts = {}) {
  const t0 = performance.now();
  const a = stateOf(leg.fromBody, 'fromBody'), b = stateOf(leg.toBody, 'toBody');
  const d0 = utcDays(leg.departDate), d1 = utcDays(leg.arrivalDate);
  const T0 = toTT(d0), T1 = toTT(d1);
  const run = { ...forces, ...opts };
  if (run.planets && !run.table) run.table = planetTable(T0, T1);
  const fwd = integrateCoast({ ...run, t0: T0, pos: a.pos, vel: a.vel, t1: T1 });
  const nF = fwd.ts.length - 1;
  const missF = Math.hypot(...[0, 1, 2].map((j) => fwd.P[nF][j] - b.pos[j])) * AU_KM;
  const dvF = Math.hypot(...[0, 1, 2].map((j) => fwd.V[nF][j] - b.vel[j])) * AU_KM / 86.4;
  const join = leg.join || 'blend';
  let ts = fwd.ts, P = fwd.P, V = fwd.V, missB = null, steps = fwd.steps;
  if (join === 'blend') {
    const bwd = integrateCoast({ ...run, t0: T1, pos: b.pos, vel: b.vel, t1: T0 });
    steps += bwd.steps;
    missB = Math.hypot(...[0, 1, 2].map((j) => bwd.P[0][j] - a.pos[j])) * AU_KM;
    const h = T1 - T0;
    P = []; V = [];
    for (let k = 0; k < ts.length; k++) {
      const t = ts[k], u = (t - T0) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h;
      const F = { pos: fwd.P[k], vel: fwd.V[k] }, B = coastSample(bwd, t);
      P.push([0, 1, 2].map((j) => (1 - w) * F.pos[j] + w * B.pos[j]));
      V.push([0, 1, 2].map((j) => (1 - w) * F.vel[j] + w * B.vel[j] + dw * (B.pos[j] - F.pos[j])));
    }
    // exact at both fixes
    P[0] = a.pos.slice(); V[0] = a.vel.slice(); P[ts.length - 1] = b.pos.slice(); V[ts.length - 1] = b.vel.slice();
  } else if (join !== 'forward') throw new Error('coast legs: join is blend or forward, not ' + join);
  const tsU = ts.map((t, k) => (k === 0 ? d0 : k === ts.length - 1 ? d1 : toUTC(t)));
  return { tStart: d0, tEnd: d1, ts: tsU, P, V, join, missKm: [missF, missB], dvMs: dvF,
    steps, ms: performance.now() - t0, forces };
}

// {pos, vel} at t from samples {ts, P, V}: two-body arcs about the Sun
// from the neighbouring samples, blended with w = s^2 (3 - 2 s) (exact at
// each sample, velocity continuous).
export function coastSample(seg, t) {
  const { ts, P, V } = seg;
  let lo = 0, hi = ts.length - 1;
  if (t <= ts[0]) return { pos: P[0].slice(), vel: V[0].slice() };
  if (t >= ts[hi]) return { pos: P[hi].slice(), vel: V[hi].slice() };
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  const h = ts[hi] - ts[lo], u = (t - ts[lo]) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h;
  const a = keplerDrift(GM_SUN_AU3_DAY2, P[lo], V[lo], t - ts[lo]), b = keplerDrift(GM_SUN_AU3_DAY2, P[hi], V[hi], t - ts[hi]);
  return { pos: [0, 1, 2].map((j) => (1 - w) * a.pos[j] + w * b.pos[j]),
           vel: [0, 1, 2].map((j) => (1 - w) * a.vel[j] + w * b.vel[j] + dw * (b.pos[j] - a.pos[j])) };
}

// Position and velocity on a solved leg at t (UTC days; clamped to the leg).
export function nbodyLegState(solved, t) {
  const tc = Math.min(solved.tEnd, Math.max(solved.tStart, t));
  return coastSample(solved, tc);
}

// Every nbody leg of a loaded flight solved (a tool's or check's helper;
// the app solves them lazily).
export function nbodyLegsInfo(flightKey) {
  const raw = getRaw(flightKey);
  return (raw.legs || []).map((l, i) => (isNbodyLeg(l) ? { index: i, ...pick(getNbodyLeg(flightKey, i)) } : null)).filter(Boolean);
}
const pick = (s) => ({ tStart: s.tStart, tEnd: s.tEnd, samples: s.ts.length, missKm: s.missKm, dvMs: s.dvMs, steps: s.steps, ms: s.ms });
