// nbody.js -- n-body integration for any star system (engine 0.18.0).
//
// A system is a central star plus bodies, each with a GM and a starting
// state (or orbital elements about the star) at an epoch; spacecraft are
// massless test particles. Nothing here is specific to the Sun's family:
// an exoplanet system with no ephemeris is defined the same way.
//
//   const sys = makeSystem({
//     star: { name: 'Sun', gm: 2.9591220828e-4 },            // AU^3/day^2
//     bodies: [ { name: 'Jupiter', gm: 2.82534e-7, pos: [...], vel: [...] },     // AU, AU/day, star-centred
//               { name: 'b', gm: 1e-9, elements: { a: 0.05, e: 0.01, i: 0, Om: 0, w: 0, M: 0 } } ],  // radians
//     particles: [ { name: 'probe', pos: [...], vel: [...] } ],
//     epoch: 0,                                               // days
//     frame: 'star',                                          // states are star-centred ('barycentric': as given)
//   });
//
// Frames: with frame 'star' (the default) the star is at the origin at
// rest and every state or element set is relative to it; the system is
// then moved to its centre of mass. With frame 'barycentric' states are
// used exactly as given (e.g. Horizons states about the solar-system
// barycentre), elements are about the star's given state, and the centre
// of mass may move: a subset of a real system (no asteroids, no Kuiper
// belt) is not at rest about the full system's barycentre. Both
// integrators carry that drift (centreOfMass() reports it).
//   const s1 = integrate(sys, t1, { method: 'rkf78', tol: 1e-12 });   // accuracy
//   const s2 = integrate(sys, t1, { method: 'wh', step: 1 });          // speed: long runs
//
// Units: any consistent set; the examples use AU and days (GM in AU^3/day^2).
// States are kept barycentric internally. Pure functions: a system state
// is a plain object {t, names, gm, x, v, nMassive}; integrate() returns a
// new one and never changes its argument.
//
// Integrators:
//  - 'rkf78': Runge-Kutta-Fehlberg 7(8) (Fehlberg 1968, NASA TR R-287),
//    adaptive step with local error control (relative tolerance `tol` on
//    positions and velocities); eighth-order solution propagated.
//    `fixed: h` turns the control off (tests of the order).
//  - 'wh': Wisdom-Holman (1991) symplectic map in democratic heliocentric
//    coordinates (Duncan, Levison & Lee 1998): drift on Kepler orbits about
//    the star, kicks from the bodies' mutual pulls, and the star's "jump";
//    second order, fixed step, energy error bounded (no secular drift).
//    Close encounters (no switch to direct integration here) and
//    hyperbolic orbits are handled by the universal-variable Kepler solver,
//    but the map is only accurate while each body's pull from the star
//    dominates. The map works about the centre of mass: it is taken out
//    on entry and put back (moved on at its constant velocity) on exit.
// Options: relativity: true adds the star's first post-Newtonian
// (Schwarzschild, 1PN) acceleration on every other body and particle
// (needs `c`, the speed of light in the system's units; default AU/day),
// with the equal and opposite reaction on the star from the massive
// bodies, so the total momentum is kept. (Not the full Einstein-Infeld-
// Hoffmann equations that JPL's DE ephemerides use: the bodies' own 1PN
// terms are left out.) In 'wh' the 1PN term is a velocity-dependent kick,
// so that map is no longer exactly symplectic or time-symmetric; the
// error this adds is of order (step x the 1PN acceleration), tiny for
// planets.
//
// Every physical term below is optional and costs nothing when absent;
// each has a simple form that is a special case of an advanced one, so a
// model can start from point masses and add one term at a time (teaching,
// or a theoretical system), or carry an ephemeris' full set. A run can
// leave any of them out without rebuilding the system: integrate(...,
// {off: ['zonal', 'rings', 'figure', 'tides']}). `reach` (zonal, figure)
// skips objects farther than that from the body: a planet's shape acts on
// its moons, and computing it on the star and the other planets costs
// time for nothing.
//
// Shape: any body (the star too) may carry `zonal: {R, J: [J2, J3, ...],
// pole}`, its zonal harmonics about a fixed spin axis (see
// zonalAccelerations): e.g. Earth's J2 on the Moon, or the star's J2.
// With `rotation` (an IAU model, as figure's; W not needed), `frame` and
// `jd0` instead of `pole`, the axis moves: precession and nutation (e.g.
// Neptune's pole, which Triton turns; Saturn's, Jacobson 2022's series).
// Rings: any body may carry `rings: [{a, gm, pole, soft}]`, circular
// rings of mass centred on it (see ringAccelerations): a belt of many
// small bodies too many to track, e.g. the rest of the main belt about the
// Sun, or a planet's untracked small moons.
//
// Figure: a massive body may carry `figure: {R, J2, C22, terms, rotation,
// frame, jd0, reach}`, a gravity field fixed in the body and turning with
// it. Simple form: J2 and C22, a triaxial body (the Moon's shape, which
// Earth pulls on). Advanced form: `terms: [[n, m, C, S], ...]`, any degree
// and order (unnormalised; `unnormalise(n, m)` converts normalised ones),
// e.g. Mars's field, which drives Phobos; J2 and C22 are the terms
// [2, 0, -J2, 0] and [2, 2, C22, 0], and both forms may be given (they
// add). rotation: an IAU model {ra, dec, W, ...}, or {locked: host} for a
// synchronous moon (long axis at the host, no librations).
// Tides: `tides: {R, k, tauO, tauR, spin, pole, raisers, on}`, the tides
// raised on a body by others, in three bands with time delays (see
// tideAccelerations): e.g. Earth's tides, which slowly move the Moon
// outward. Simple form: {R, k2, lag, spin, pole, on} (raisers default to
// on), one Love number and one time lag (Mignard's constant time lag; lag
// may also be {raiser: lag}, as the satellite ephemerides give per moon).
// Figure, tides and a moving pole need RKF 7(8) (time- and velocity-
// dependent; not in energy()).
// Light on a massless particle (a craft): `srp` (radiation pressure: a
// sphere, area and mass may change with time; from 0.21.0 an area by
// distance, flat plates that tilt, and shadow) and `thermal` (the craft's
// own re-radiation of absorbed light, radial and along the RTN axes); see
// srpBeta and thermalAccelerations. Both rkf78 only. Both with the light's
// drag on a moving craft (Poynting-Robertson, engine 0.42.0; movingLight).
// Engines on a massless particle: `thrust` (engine 0.19.0), piecewise-
// constant spans in RTN or inertial axes, as acceleration or as force with
// a mass that falls by the rocket equation; see thrustEntry. rkf78 only.
// A flexible push on a massless particle: `push` (engine 0.37.0), e.g. a
// comet's own gas, or that gas on a craft near it; see push.js. rkf78 only.
//
// Self-checks (tools/check_engine_nbody.py): energy and angular momentum
// conservation, a two-body system against Kepler, the integrators against
// each other, and the order of convergence.

import { pushEntries, pushAccelerations, pushMaxStep } from './push.js';

export const C_AU_PER_DAY = 299792.458 * 86400 / 149597870.7;

// ---- elements -> state (about a central GM; radians)
export function elementsToState(gm, el) {
  const { a, e, i = 0, Om = 0, w = 0 } = el;
  const M = el.M ?? 0;
  let E;
  if (e < 1) {
    E = e < 0.8 ? M : Math.PI;
    for (let k = 0; k < 60; k++) { const d = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E)); E -= d; if (Math.abs(d) < 1e-15) break; }
  } else throw new Error('elementsToState: e < 1 only (give a state for hyperbolic orbits)');
  const cosE = Math.cos(E), sinE = Math.sin(E), sq = Math.sqrt(1 - e * e), n = Math.sqrt(gm / (a * a * a));
  const xo = a * (cosE - e), yo = a * sq * sinE;
  const vxo = -a * n * sinE / (1 - e * cosE), vyo = a * n * sq * cosE / (1 - e * cosE);
  const cO = Math.cos(Om), sO = Math.sin(Om), cw = Math.cos(w), sw = Math.sin(w), ci = Math.cos(i), si = Math.sin(i);
  const P = [cO * cw - sO * sw * ci, sO * cw + cO * sw * ci, sw * si];
  const Q = [-cO * sw - sO * cw * ci, -sO * sw + cO * cw * ci, cw * si];
  return { pos: [0, 1, 2].map((j) => xo * P[j] + yo * Q[j]), vel: [0, 1, 2].map((j) => vxo * P[j] + vyo * Q[j]) };
}

// ---- system set-up
// def: {star: {name, gm}, bodies: [{name, gm, pos, vel} | {name, gm, elements}],
//       particles: [{name, pos, vel, srp?} | {name, elements, srp?}], epoch, frame: 'star' | 'barycentric', units?}
export function makeSystem(def) {
  const star = def.star;
  const bodies = def.bodies || [], parts = def.particles || [];
  const names = [star.name, ...bodies.map((b) => b.name), ...parts.map((p) => p.name)];
  const gm = [star.gm, ...bodies.map((b) => b.gm), ...parts.map(() => 0)];
  const n = names.length, nMassive = 1 + bodies.length;
  const x = new Float64Array(3 * n), v = new Float64Array(3 * n);
  const frame = def.frame || 'star';
  if (frame !== 'star' && frame !== 'barycentric') throw new Error('nbody: frame must be star or barycentric');
  if (frame === 'star' && [...(star.pos || []), ...(star.vel || [])].some((q) => q !== 0))
    throw new Error("nbody: with frame 'star' the star is the origin; give its state with frame 'barycentric'");
  const all = [{ pos: star.pos || [0, 0, 0], vel: star.vel || [0, 0, 0] }, ...bodies, ...parts];
  all.forEach((b, k) => {
    let s = b;
    if (b.elements) {
      const e = elementsToState(star.gm + (b.gm || 0), b.elements);
      s = { pos: e.pos, vel: e.vel };
      // elements are about the star: offset by the star's given state
      s.pos = s.pos.map((q, j) => q + all[0].pos[j]); s.vel = s.vel.map((q, j) => q + all[0].vel[j]);
    }
    for (let j = 0; j < 3; j++) { x[3 * k + j] = s.pos[j]; v[3 * k + j] = s.vel[j]; }
  });
  const zonal = [];
  [star, ...bodies].forEach((b, k) => {
    if (!b.zonal) return;
    const { R, J, pole, rotation, frame, jd0 = 2451545.0, reach = Infinity } = b.zonal;
    if (!(R > 0) || !J?.length) throw new Error('nbody: zonal needs R > 0 and J [J2, ...]');
    if (rotation) {   // a moving pole: the Z axis of an IAU rotation model (W not needed)
      if (!rotation.ra || !rotation.dec) throw new Error('nbody: zonal rotation needs {ra, dec}');
      zonal.push({ k, R, J: J.slice(), pole: null, rot: rotation, M: frame || null, jd0, reach });
    } else {
      const pn = Math.hypot(...(pole || []));
      if (!(pn > 0)) throw new Error('nbody: zonal needs a pole (or a rotation)');
      zonal.push({ k, R, J: J.slice(), pole: pole.map((q) => q / pn), reach });
    }
  });
  if (parts.some((p) => p.zonal)) throw new Error('nbody: a massless particle has no shape (zonal)');
  const rings = [];
  [star, ...bodies].forEach((b, k) => {
    for (const r of b.rings || []) {
      const pn = Math.hypot(...(r.pole || [0, 0, 1])), soft = r.soft || 0;
      if (!(r.a > 0) || !(r.gm > 0) || !(pn > 0) || !(soft >= 0)) throw new Error('nbody: a ring needs a > 0, gm > 0, a pole and soft >= 0');
      rings.push({ k, a: r.a, gm: r.gm, soft2: soft * soft, pole: (r.pole || [0, 0, 1]).map((q) => q / pn) });
    }
  });
  if (parts.some((p) => p.rings)) throw new Error('nbody: a massless particle carries no ring');
  const figures = [], tides = [];
  [star, ...bodies].forEach((b, k) => {
    if (b.figure) {
      figures.push({ k, ...makeFigure(b.figure) });
    }
    if (b.tides) {
      let td = b.tides;
      let by = null;   // per-raiser delays [tauO, tauR]
      if (td.k2 != null && !td.k) {   // simple form: one Love number and a time lag (Mignard's constant time lag)
        const raisers = td.raisers || td.on, lagOf = (n) => (typeof td.lag === 'object' ? td.lag?.[n] ?? 0 : td.lag || 0);
        by = raisers.map((n) => { const l = lagOf(n); return [[l, l, l], [0, l, l]]; });
        td = { ...td, k: [td.k2, td.k2, td.k2], tauO: by[0]?.[0] || [0, 0, 0], tauR: by[0]?.[1] || [0, 0, 0], raisers };
      }
      const pn = Math.hypot(...(td.pole || []));
      if (!(td.R > 0) || td.k?.length !== 3 || td.tauO?.length !== 3 || td.tauR?.length !== 3 || !(pn > 0) || !(td.spin > 0))
        throw new Error('nbody: tides need R, k [k20, k21, k22], tauO and tauR [3 each], spin and a pole');
      const ix = (n) => { const q = names.indexOf(n); if (q < 0 || q >= nMassive) throw new Error('nbody tides: no massive body ' + n); return q; };
      tides.push({ k, R: td.R, kk: td.k.slice(), spin: td.spin, pole: td.pole.map((q) => q / pn), raisers: td.raisers.map(ix), on: td.on.map(ix),
                   delays: by || td.raisers.map(() => [td.tauO.slice(), td.tauR.slice()]) });
    }
  });
  if (parts.some((p) => p.figure || p.tides)) throw new Error('nbody: a massless particle has no figure or tides');
  // Radiation pressure from the star on particles (engine 0.16.0): see srpBeta.
  const srp = [], thermal = [], thrust = [], push = [];
  parts.forEach((p, j) => {
    if (p.srp) {
      const e = srpEntry(p.srp, star, def.units);
      if (e.real) e.sh = occultersOf(e.shadow, bodies, star, def.units);
      if (e.beta || e.unit) srp.push({ k: nMassive + j, ...e });
    }
    if (p.thermal) thermal.push({ k: nMassive + j, ...thermalEntry(p.thermal, p.srp, star, def.units),
      sh: p.srp && p.srp.shadow ? occultersOf(p.srp.shadow, bodies, star, def.units) : null });
    if (p.thrust) { const e = thrustEntry(p.thrust, def.units, def.epoch || 0); if (e.t0.length || e.kt.length) thrust.push({ k: nMassive + j, ...e }); }
    if (p.push) push.push(...pushEntries(p.push, nMassive + j, (name) => { const i = names.indexOf(name); return i < nMassive ? i : -1; }, def.units));
  });
  if (bodies.some((b) => b.srp || b.thermal || b.thrust || b.push)) throw new Error('nbody: srp, thermal, thrust and push are for massless particles (craft), not massive bodies');
  for (const f of figures) if (f.locked) {
    const q = names.indexOf(f.locked);
    if (q < 0 || q >= nMassive || q === f.k) throw new Error('nbody figure: locked needs another massive body, not ' + f.locked);
    f.host = q;
  }
  const sys = { t: def.epoch || 0, names, gm, x, v, nMassive, c: def.c || C_AU_PER_DAY, zonal, rings, figures, tides, srp, thermal, thrust, push,
    thrustEdges: spanEdges(thrust), pushEdges: spanEdges(push) };
  if (frame === 'star') toBarycentric(sys);
  return sys;
}

// Centre of mass of the massive bodies: {pos, vel} (x and v default to the system's).
export function centreOfMass(sys, x = sys.x, v = sys.v) {
  const { gm, nMassive } = sys;
  let M = 0;
  const pos = [0, 0, 0], vel = [0, 0, 0];
  for (let k = 0; k < nMassive; k++) { M += gm[k]; for (let j = 0; j < 3; j++) { pos[j] += gm[k] * x[3 * k + j]; vel[j] += gm[k] * v[3 * k + j]; } }
  for (let j = 0; j < 3; j++) { pos[j] /= M; vel[j] /= M; }
  return { pos, vel };
}

function toBarycentric(sys) {
  const { pos: R, vel: V } = centreOfMass(sys);
  const { x, v } = sys, n = sys.gm.length;
  for (let k = 0; k < n; k++) for (let j = 0; j < 3; j++) { x[3 * k + j] -= R[j]; v[3 * k + j] -= V[j]; }
}

export function cloneSystem(s) {
  return { ...s, x: Float64Array.from(s.x), v: Float64Array.from(s.v), gm: s.gm.slice(), names: s.names.slice() };
}

// State of one body: {pos, vel}, barycentric (or relative to `about`).
export function bodyState(sys, name, about = null) {
  const k = sys.names.indexOf(name);
  if (k < 0) throw new Error('nbody: no body ' + name);
  const pos = [0, 1, 2].map((j) => sys.x[3 * k + j]), vel = [0, 1, 2].map((j) => sys.v[3 * k + j]);
  if (about == null) return { pos, vel };
  const o = bodyState(sys, about);
  return { pos: pos.map((q, j) => q - o.pos[j]), vel: vel.map((q, j) => q - o.vel[j]) };
}

// ---- radiation pressure (engine 0.16.0)
// The star's light pushing a particle (a spacecraft) straight outward:
//   a = beta * GM_star * r / |r|^3,   r = particle - star,
// a "cannonball" model (the craft as a sphere, no attitude, no shadow;
// the 0.21.0 forms below add those).
// It falls off as 1/r^2 like gravity, so a particle feels the star as if
// its GM were (1 - beta) GM: the simple form is that one number. The
// photons' momentum comes from the star's light, not its mass, so the star
// takes no reaction. Forms of the particle's `srp`:
//  - {beta}: the ratio to the star's pull (Lucy fits ~6e-5). A negative
//    beta (an inward push) is not physical but is taken, so that a fit
//    solving for beta can pass through zero;
//  - {cr, areaM2, massKg}: reflectivity coefficient (1 absorbs, 2 mirrors),
//    area facing the star and mass; beta = cr * A/m * L / (4 pi c GM),
//    with the star's luminosity `star.luminosityW` (default the IAU
//    nominal solar 3.828e26 W) and its GM in SI from def.units.gmToSI
//    (default: AU^3/day^2 -> m^3/s^2). For the Sun this is
//    beta = 7.65e-4 kg/m^2 * cr * A/m.
//  - (engine 0.18.0) in the area form, areaM2 and massKg may each be a
//    schedule [[t, value], ...] (system time units, t increasing) instead
//    of a number: linear between points, held beyond the ends, and two
//    points at the same t are a step (a module jettisoned, arrays
//    stowed): a step that ends there reads the first, one that starts
//    there the second. Then beta(t) = cr A(t) / m(t) x the same constant: e.g.
//    a craft losing propellant, or a separation. Constant inputs cost
//    what they did (one number).
// Switched off per run with off: ['srp']; rkf78 only.
export const SOLAR_LUMINOSITY_W = 3.828e26;   // IAU 2015 Resolution B3 nominal
const C_SI = 299792458;
const AU3D2_TO_SI = (149597870700 ** 3) / (86400 * 86400);
// beta per unit cr A/m (m^2/kg): L / (4 pi c GM_star)
function srpUnit(star, units = {}) {
  const gmSI = star.gm * (units.gmToSI ?? AU3D2_TO_SI), L = star.luminosityW ?? SOLAR_LUMINOSITY_W;
  return L / (4 * Math.PI * C_SI * gmSI);
}
// A number, or a schedule [[t, v], ...] -> a function of t (null for a number).
function isSchedule(q) { return Array.isArray(q); }
function checkSchedule(q, what) {
  if (!q.length || q.some((p) => !Array.isArray(p) || p.length < 2 || !Number.isFinite(p[0]) || !(p[1] > 0)))
    throw new Error('nbody: ' + what + ' schedule must be [[t, value > 0], ...]');
  for (let i = 1; i < q.length; i++) if (q[i][0] < q[i - 1][0]) throw new Error('nbody: ' + what + ' schedule must be in time order');
  return q;
}
// The value at t. Where it jumps (two points at t) it is the one after, or the one before if `mid` is earlier than t:
// the middle of the step being taken, whose last stages stand exactly on the jump (engine 0.42.0).
export function scheduleAt(q, t, mid = t) {
  if (!isSchedule(q)) return q;
  const n = q.length;
  if (t < q[0][0]) return q[0][1];
  if (mid < t) {   // the first point not before t: at a jump, the value that led up to it
    let k = 0, m = n;
    while (k < m) { const j = (k + m) >> 1; if (q[j][0] < t) k = j + 1; else m = j; }
    if (k < n && q[k][0] === t) return q[k][1];
  }
  if (t >= q[n - 1][0]) return q[n - 1][1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (q[mid][0] <= t) lo = mid; else hi = mid; }
  const [t0, v0] = q[lo], [t1, v1] = q[hi];
  return t1 > t0 ? v0 + (v1 - v0) * (t - t0) / (t1 - t0) : v1;
}
// (engine 0.21.0) Light on real craft: solar arrays that tilt or retract
// with distance from the star, flat plates, and shadow. Each is optional
// and costs nothing when absent; the forms above are unchanged.
//  - areaM2: {byR: [[r, A], ...]}: the effective area as a function of the
//    craft's distance from the star (system length units, r strictly
//    increasing; a smooth monotone cubic through the points, held beyond
//    the ends), or {rPoly: [c0, c1, ...], rMin?, rMax?}: a power series
//    in r (clamped to [rMin, rMax]; an area never below 0). Arrays that open out away from the
//    star or fold behind a shield near it (Parker's flap angle, which its
//    navigation team fits as a power series in distance: Jones et al.
//    2017, AAS 17-576, p. 5) give a push that is radial but not 1/r^2.
//    {byR, scale: [[t, k], ...]} (engine 0.27.0) multiplies it by k at
//    time t: a step where a module with its arrays leaves (BepiColombo).
//  - plates: [{areaM2, specular, diffuse, tiltDeg, axis, mirror}]: flat
//    plates (arrays, a sunshade) on a craft that points at the star. Each
//    plate's lit face starts facing the star and is turned by tiltDeg
//    about the craft's axis `axis` ('N' (default): along r x v, so the
//    normal leans toward the motion, T; 'T': the normal leans toward N).
//    areaM2 and tiltDeg may each be a number, a time schedule, {byR} or {rPoly}.
//    The force of a flat plate (absorbed, specular and diffuse light,
//    Lambertian diffuse; Montenbruck and Gill 2000, eq. 3.73; Jones et
//    al. 2017 eq. 1):
//      a = P A/m cos(t) [(1 - s) u - 2 (s cos(t) + d/3) n],
//    u the light's direction (outward), n the lit face's normal (toward
//    the star), t the angle between them, P = L / (4 pi c r^2). A plate
//    turned past 90 degrees shows its back, taken with the same optics.
//    mirror: true splits the area into two halves at +tilt and -tilt (two
//    wings folding symmetrically): the sideways pushes cancel and the
//    radial ones add. A plate facing the star (tilt 0) is the area form
//    with cr = 1 + s + 2d/3. With plates, cr and areaM2 are optional (a
//    Sun-facing part such as a heat shield), massKg is required.
//  - shadow: true (every massive body with a `radius`) or a list of body
//    names: the fraction of the star's disc seen from the craft (conical
//    shadow, umbra and penumbra; Montenbruck and Gill 2000, sec. 3.4.2)
//    scales the light, srp and the particle's thermal term alike. Needs
//    the star's radius: star.radius, defaulting to the Sun's 695,700 km
//    (IAU 2015 B3, Prša et al. 2016) when the system is in AU. Several occulters multiply
//    (exact unless two overlap on the disc at once).
const SUN_RADIUS_AU = 695700 / 149597870.7;
function checkTable(q, what, allowNeg = false) {
  if (!Array.isArray(q) || !q.length || q.some((p) => !Array.isArray(p) || p.length < 2 || !Number.isFinite(p[0]) || !Number.isFinite(p[1]) || (!allowNeg && p[1] < 0)))
    throw new Error('nbody: ' + what + ' must be [[x, value' + (allowNeg ? '' : ' >= 0') + '], ...]');
  for (let i = 1; i < q.length; i++) if (q[i][0] < q[i - 1][0]) throw new Error('nbody: ' + what + ' must be in increasing order');
  return q;
}
// A smooth curve through a distance table: monotone cubic (Fritsch and
// Carlson 1980; slopes by Fritsch and Butland 1984), so no overshoot between points and no kink at them,
// with zero slope at the ends and held flat beyond them. A force that is
// linear between points has kinks where the slope jumps, which an
// adaptive integrator steps across badly (37 m in 180 d on an eccentric
// orbit at tol 1e-13 against 0.1 m for a smooth force): the cubic is
// smooth in value and slope.
function smoothTable(q) {
  const n = q.length, x = q.map((p) => p[0]), y = q.map((p) => p[1]), m = new Array(n).fill(0);
  if (n > 1) {
    const d = [];
    for (let i = 0; i < n - 1; i++) d.push(x[i + 1] > x[i] ? (y[i + 1] - y[i]) / (x[i + 1] - x[i]) : 0);
    for (let i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] <= 0) continue;
      const w1 = 2 * (x[i + 1] - x[i]) + (x[i] - x[i - 1]), w2 = (x[i + 1] - x[i]) + 2 * (x[i] - x[i - 1]);
      m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);   // weighted harmonic mean (Fritsch and Butland): monotone
    }
  }
  return { x, y, m };
}
function smoothAt(S, r) {
  const { x, y, m } = S, n = x.length;
  if (r <= x[0]) return y[0];
  if (r >= x[n - 1]) return y[n - 1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (x[mid] <= r) lo = mid; else hi = mid; }
  const h = x[hi] - x[lo];
  if (!(h > 0)) return y[hi];
  const u = (r - x[lo]) / h, u2 = u * u, u3 = u2 * u;
  return (2 * u3 - 3 * u2 + 1) * y[lo] + (u3 - 2 * u2 + u) * h * m[lo] + (-2 * u3 + 3 * u2) * y[hi] + (u3 - u2) * h * m[hi];
}
// A value given as a number, a time schedule, {byR} or {rPoly}: -> {c} | {t: table} | {r: smooth table} | {p: coefficients}.
function lightLaw(q, what, allowNeg = false) {
  if (typeof q === 'number') { if (!Number.isFinite(q) || (!allowNeg && q < 0)) throw new Error('nbody: ' + what + ' must be a number' + (allowNeg ? '' : ' >= 0')); return { c: q }; }
  if (Array.isArray(q)) return { t: allowNeg ? checkTable(q, what + ' schedule', true) : checkTable(q, what + ' schedule') };
  if (q && q.byR) {
    const tab = checkTable(q.byR, what + ' byR', allowNeg);
    for (let i = 1; i < tab.length; i++) if (!(tab[i][0] > tab[i - 1][0])) throw new Error('nbody: ' + what + ' byR distances must increase strictly');
    return { r: smoothTable(tab), ...(q.scale ? { k: checkTable(q.scale, what + ' scale') } : {}) };   // scale (0.27.0): times k(t)
  }
  if (q && q.rPoly) {
    if (!Array.isArray(q.rPoly) || !q.rPoly.length || q.rPoly.some((c) => !Number.isFinite(c))) throw new Error('nbody: ' + what + ' rPoly is [c0, c1, ...]');
    return { p: q.rPoly.slice(), lo: q.rMin ?? 0, hi: q.rMax ?? Infinity, floor: allowNeg ? -Infinity : 0 };
  }
  throw new Error('nbody: ' + what + ' is a number, a schedule [[t, v], ...], {byR: [[r, v], ...]} or {rPoly: [c0, c1, ...]}');
}
function polyAt(L, r) {
  const x = Math.min(L.hi, Math.max(L.lo, r));
  let y = 0;
  for (let k = L.p.length - 1; k >= 0; k--) y = y * x + L.p[k];
  return Math.max(L.floor, y);
}
const lightAt = (L, t, r, mid = t) => (L.c != null ? L.c : L.t ? scheduleAt(L.t, t, mid) : L.r ? smoothAt(L.r, r) * (L.k ? scheduleAt(L.k, t, mid) : 1) : polyAt(L, r));
function needsReal(srp) { return srp.plates != null || srp.shadow || (srp.areaM2 && typeof srp.areaM2 === 'object' && !Array.isArray(srp.areaM2)); }
// The 0.21.0 forms: {unit, real: true, ball: {cr, area law} | null, plates, mass, shadow}.
function realEntry(srp, star, units) {
  const unit = srpUnit(star, units);
  const { cr, areaM2, massKg } = srp;
  if (massKg == null) throw new Error('nbody srp: plates, {byR} areas and shadow need massKg');
  const mass = isSchedule(massKg) ? checkSchedule(massKg, 'srp massKg') : massKg;
  if (!isSchedule(mass) && !(mass > 0)) throw new Error('nbody srp: massKg must be > 0');
  let ball = null;
  if (areaM2 != null) {
    if (!(cr > 0)) throw new Error('nbody srp: an area needs cr > 0');
    ball = { cr, area: lightLaw(areaM2, 'srp areaM2') };
  } else if (srp.plates == null) throw new Error('nbody srp: give areaM2 (with cr) or plates');
  const plates = (srp.plates || []).map((pl, i) => {
    const what = 'srp plate ' + i;
    const sp = pl.specular ?? 0, df = pl.diffuse ?? 0;
    if (!(sp >= 0 && df >= 0 && sp + df <= 1)) throw new Error('nbody: ' + what + ' needs specular, diffuse >= 0 with sum <= 1');
    const axis = pl.axis ?? 'N';
    if (axis !== 'N' && axis !== 'T') throw new Error('nbody: ' + what + ' axis is N or T');
    if (pl.areaM2 == null) throw new Error('nbody: ' + what + ' needs areaM2');
    return { area: lightLaw(pl.areaM2, what + ' areaM2'), tilt: lightLaw(pl.tiltDeg ?? 0, what + ' tiltDeg', true), sp, df, axisN: axis === 'N', mirror: !!pl.mirror };
  });
  return { beta: 0, unit, real: true, ball, plates, mass, shadow: srp.shadow || null };
}
// Occulters for a shadow spec: [{k, R}] over the massive bodies with a radius.
function occultersOf(spec, bodies, star, units) {
  if (!spec) return null;
  const want = spec === true ? null : spec;
  if (want && !Array.isArray(want)) throw new Error('nbody srp: shadow is true or a list of body names');
  const occ = [];
  bodies.forEach((b, i) => {
    if (want ? want.includes(b.name) : b.radius != null) {
      if (!(b.radius > 0)) throw new Error('nbody srp: shadow by ' + b.name + ' needs its radius');
      occ.push({ k: 1 + i, R: b.radius });
    }
  });
  if (want) for (const n of want) if (!bodies.some((b) => b.name === n)) throw new Error('nbody srp: no body ' + n + ' for shadow');
  const Rs = star.radius ?? (units && units.gmToSI != null ? null : SUN_RADIUS_AU);
  if (!(Rs > 0)) throw new Error('nbody srp: shadow needs star.radius in system units');
  return { occ, Rs };
}
// Fraction of the star's disc seen from particle q (1 in full light).
function shadowFactor(sys, sh, q, x) {
  let f = 1;
  const sx = x[0] - x[q], sy = x[1] - x[q + 1], sz = x[2] - x[q + 2], ds = Math.hypot(sx, sy, sz);
  const a = Math.asin(Math.min(1, sh.Rs / ds));
  for (const o of sh.occ) {
    const k = 3 * o.k, ox = x[k] - x[q], oy = x[k + 1] - x[q + 1], oz = x[k + 2] - x[q + 2], dob = Math.hypot(ox, oy, oz);
    if (dob >= ds || dob <= o.R) { if (dob <= o.R) f = 0; continue; }   // behind the craft's view of the star, or inside the body
    const b = Math.asin(o.R / dob);
    const c = Math.acos(Math.max(-1, Math.min(1, (sx * ox + sy * oy + sz * oz) / (ds * dob))));
    if (c >= a + b) continue;
    if (c <= b - a) return 0;                                    // umbra
    if (c <= a - b) { f *= 1 - (b * b) / (a * a); continue; }    // annular
    const xx = (c * c + a * a - b * b) / (2 * c), yy = Math.sqrt(Math.max(0, a * a - xx * xx));
    const A = a * a * Math.acos(Math.max(-1, Math.min(1, xx / a))) + b * b * Math.acos(Math.max(-1, Math.min(1, (c - xx) / b))) - c * yy;
    f *= 1 - A / (Math.PI * a * a);
  }
  return f;
}
// The same fraction for given positions (star at starPos, radius starR;
// occulters [{pos, R}]; the craft at p): for checks and for tools.
export function shadowFraction(starPos, starR, occ, p) {
  const x = [...starPos, ...occ.flatMap((o) => o.pos), ...p];
  return shadowFactor(null, { Rs: starR, occ: occ.map((o, i) => ({ k: 1 + i, R: o.R })) }, 3 * (1 + occ.length), x);
}
// Acceleration of the 0.21.0 forms at one particle, added into out (also
// returns its radial part as a beta, for srpBetaAt).
function realAcc(e, g0, r, rhat, that, nhat, t, mass, out, mid = t) {
  const s = e.unit * g0 / (r * r) / mass;
  let ax = 0, ay = 0, az = 0;
  if (e.ball) { const k = s * e.ball.cr * lightAt(e.ball.area, t, r, mid); ax += k * rhat[0]; ay += k * rhat[1]; az += k * rhat[2]; }
  for (const p of e.plates) {
    const A = lightAt(p.area, t, r, mid);
    if (!(A > 0)) continue;
    const th = lightAt(p.tilt, t, r, mid) * Math.PI / 180, ct = Math.cos(th), st = Math.sin(th), side = p.axisN ? that : nhat;
    // lit-face normal toward the star: -rhat cos + side sin; flipped if the back is lit
    let ca = ct, sg = 1;
    if (ca < 0) { ca = -ca; sg = -1; }
    const kR = s * A * ca * (1 - p.sp), kN = -2 * s * A * ca * (p.sp * ca + p.df / 3);
    // n = sg (-cos rhat + sin side): radial part of kN n is -sg cos kN, sideways sg sin kN
    const rad = kR - sg * ct * kN, sw = p.mirror ? 0 : sg * st * kN;
    ax += rad * rhat[0] + sw * side[0]; ay += rad * rhat[1] + sw * side[1]; az += rad * rhat[2] + sw * side[2];
  }
  if (out) { out[0] += ax; out[1] += ay; out[2] += az; }
  return (ax * rhat[0] + ay * rhat[1] + az * rhat[2]) * r * r / g0;
}
// {beta} (constant) or {unit, cr, area, mass} (time-varying area form), or the 0.21.0 forms.
function srpEntry(srp, star, units) {
  if (srp.beta != null) return { beta: srpBeta(srp, star, units) };
  if (needsReal(srp)) return realEntry(srp, star, units);
  const { cr, areaM2, massKg } = srp;
  if (!isSchedule(areaM2) && !isSchedule(massKg)) return { beta: srpBeta(srp, star, units) };
  if (!(cr > 0)) throw new Error('nbody srp: the area form needs cr > 0');
  const area = isSchedule(areaM2) ? checkSchedule(areaM2, 'srp areaM2') : areaM2;
  const mass = isSchedule(massKg) ? checkSchedule(massKg, 'srp massKg') : massKg;
  if (!isSchedule(area) && !(area > 0)) throw new Error('nbody srp: areaM2 must be > 0');
  if (!isSchedule(mass) && !(mass > 0)) throw new Error('nbody srp: massKg must be > 0');
  return { beta: 0, unit: cr * srpUnit(star, units), area, mass };
}
export function srpBeta(srp, star, units = {}) {
  if (srp.beta != null) {
    if (!(srp.beta > -1 && srp.beta < 1)) throw new Error('nbody srp: beta must be in (-1, 1)');
    return srp.beta;
  }
  const { cr, areaM2, massKg } = srp;
  if (!(cr > 0 && areaM2 > 0 && massKg > 0)) throw new Error('nbody srp: give {beta} or {cr, areaM2, massKg}');
  return cr * areaM2 / massKg * srpUnit(star, units);
}
// beta of a particle's srp at time t (either form; schedules evaluated at
// t). For the 0.21.0 forms: the radial part in full light at distance r
// (system length units; default 1), with a plate's T and N axes taken as
// any pair perpendicular to the light (its radial part does not depend on them).
export function srpBetaAt(srp, star, t, units = {}, r = 1) {
  const e = srpEntry(srp, star, units);
  if (e.real) return realAcc(e, 1, r, [1, 0, 0], [0, 1, 0], [0, 0, 1], t, scheduleAt(e.mass, t), null);
  return e.unit ? e.unit * scheduleAt(e.area, t) / scheduleAt(e.mass, t) : e.beta;
}
// The particle's RTN axes about the star (R outward, N along r x v, T = N x R).
function rtnAxes(x, v, q) { return rtnAbout(x[q] - x[0], x[q + 1] - x[1], x[q + 2] - x[2], v[q] - v[0], v[q + 1] - v[1], v[q + 2] - v[2]); }
// The same from a position and velocity about any source (push.js); N and T are NaN with no motion across the line to it.
export function rtnAbout(rx, ry, rz, ux, uy, uz) {
  const r = Math.hypot(rx, ry, rz);
  let nx = ry * uz - rz * uy, ny = rz * ux - rx * uz, nz = rx * uy - ry * ux;
  const nn = Math.hypot(nx, ny, nz);
  nx /= nn; ny /= nn; nz /= nn;
  const R = [rx / r, ry / r, rz / r];
  return { r, R, N: [nx, ny, nz], T: [ny * R[2] - nz * R[1], nz * R[0] - nx * R[2], nx * R[1] - ny * R[0]] };
}
// ---- the light's drag on a moving craft (Poynting-Robertson; engine 0.42.0)
// The push `a` of the star's light on a craft at rest -> on one moving at u from the star, to first order in u/c, in
// place. R: the unit vector from the star. Seen from the craft the light comes from slightly ahead, so the push turns by
// -u_t/c (u_t the motion across the light), and it is weaker or stronger by 1 - 2 u_r/c for motion along it. For a
// sphere this is Burns, Lamy and Soter 1979 (Icarus 40, 1), eq. 5: a = a0 [(1 - u_r/c) R - u/c]. A plate, or a craft's
// lopsided heat, turns with it: a craft that points at the star points at where it sees it.
// Off per run with off: ['drag'].
function movingLight(a, R, u, c) {
  const ur = u[0] * R[0] + u[1] * R[1] + u[2] * R[2], aR = a[0] * R[0] + a[1] * R[1] + a[2] * R[2];
  const p = [u[0] - ur * R[0], u[1] - ur * R[1], u[2] - ur * R[2]], ap = a[0] * p[0] + a[1] * p[1] + a[2] * p[2];
  for (let j = 0; j < 3; j++) a[j] += (-2 * ur * a[j] - aR * p[j] + ap * R[j]) / c;
}
function srpAccelerations(sys, x, v, out, t) {
  const g0 = sys.gm[0], mid = sys.tStepMid ?? t, drag = !sys.off?.drag;
  for (const e of sys.srp) {
    const q = 3 * e.k;
    if (e.real) {
      const f = e.sh ? shadowFactor(sys, e.sh, q, x) : 1;
      if (!(f > 0)) continue;
      const ax = rtnAxes(x, v, q), acc = [0, 0, 0];
      realAcc(e, g0, ax.r, ax.R, ax.T, ax.N, t, scheduleAt(e.mass, t, mid), acc, mid);
      if (drag) movingLight(acc, ax.R, [v[q] - v[0], v[q + 1] - v[1], v[q + 2] - v[2]], sys.c);
      out[q] += f * acc[0]; out[q + 1] += f * acc[1]; out[q + 2] += f * acc[2];
      continue;
    }
    const beta = e.unit ? e.unit * scheduleAt(e.area, t, mid) / scheduleAt(e.mass, t, mid) : e.beta;
    const dx = x[q] - x[0], dy = x[q + 1] - x[1], dz = x[q + 2] - x[2];
    const r2 = dx * dx + dy * dy + dz * dz, r = Math.sqrt(r2), f = beta * g0 / (r2 * r), acc = [f * dx, f * dy, f * dz];
    if (drag) movingLight(acc, [dx / r, dy / r, dz / r], [v[q] - v[0], v[q + 1] - v[1], v[q + 2] - v[2]], sys.c);
    out[q] += acc[0]; out[q + 1] += acc[1]; out[q + 2] += acc[2];
  }
}

// ---- thermal re-radiation (engine 0.18.0)
// A craft re-emits the sunlight it absorbs as heat; where the emission is
// lopsided it pushes. Like the light itself it scales as 1/r^2 from the
// star, so it is given as fractions of the star's pull, like beta, along
// the particle's RTN axes about the star (R outward, N along r x v, T =
// N x R, roughly along the motion):
//   a = GM_star / r^2 * (kr R + kt T + kn N).
// Forms of the particle's `thermal`:
//  - {k: [kr, kt, kn]}: the coefficients (e.g. a fitted or bounded
//    non-radial term: navigation's "S/C-bus element", Jones et al. 2017,
//    AAS 17-576, eq. 2, is this with the bus axes taken as T and N);
//  - {absorptance, emitFront, emitBack} (+ optional k for extra RTN
//    terms): a flat plate facing the star (a heat shield, a sunshade).
//    It absorbs that fraction of the light and, in equilibrium, emits it
//    all again from both faces in proportion to their emissivities;
//    Lambertian emission carries 2/3 of the emitted momentum along the
//    normal, so kr = unit * A/m * (2/3) absorptance (eF - eB)/(eF + eB),
//    with unit = L / (4 pi c GM_star) as in srp and A, m from the
//    particle's srp area form (schedules too) or the plate's own
//    areaM2/massKg. A plate whose back is dark (eB = 0) and absorbs
//    everything adds 2/3 to cr = 1: navigation's cr = 1.667 for Parker's
//    shield (a "perfectly diffuse reflector" in Jones et al. 2017, p. 5,
//    chosen for its emission out of the front).
//  - {own: [aR, aT, aN]} or {own: [[t, [aR, aT, aN]], ...]} (engine 0.29.0):
//    the craft's own heat (a nuclear generator's, radiated unevenly), an
//    acceleration in system units that has nothing to do with the star's
//    light: no 1/r^2, no shadow. Each value holds from its t to the next (the
//    first one before it too). Adds to the other forms.
// Off unless a particle carries it; switched off per run with
// off: ['thermal']; rkf78 only.
function ownHeat(own) {
  const rows = Array.isArray(own) && Array.isArray(own[0]) ? own : [[-Infinity, own]];
  rows.forEach(([t, a], i) => {
    if (!Array.isArray(a) || a.length !== 3 || a.some((q) => !Number.isFinite(q)) || !(typeof t === 'number') || (i && !(t > rows[i - 1][0])))
      throw new Error('nbody thermal: own is [aR, aT, aN] or [[t, [aR, aT, aN]], ...] in time order');
  });
  return rows;
}
function thermalEntry(th, srp, star, units) {
  const k = th.k || [0, 0, 0];
  if (k.length !== 3 || k.some((q) => !Number.isFinite(q))) throw new Error('nbody thermal: k is [kr, kt, kn]');
  const e = { kr: k[0], kt: k[1], kn: k[2], plate: 0, area: null, mass: null, own: th.own ? ownHeat(th.own) : null };
  if (th.absorptance != null) {
    const { absorptance: a, emitFront: f, emitBack: b = 0 } = th;
    if (!(a >= 0 && a <= 1) || !(f >= 0) || !(b >= 0) || !(f + b > 0)) throw new Error('nbody thermal: plate needs 0 <= absorptance <= 1 and emissivities >= 0');
    const area = th.areaM2 ?? srp?.areaM2, mass = th.massKg ?? srp?.massKg;
    if (area == null || mass == null) throw new Error('nbody thermal: a plate needs areaM2 and massKg (its own or the particle srp area form)');
    e.area = isSchedule(area) ? { t: checkSchedule(area, 'thermal areaM2') } : lightLaw(area, 'thermal areaM2');
    e.mass = isSchedule(mass) ? checkSchedule(mass, 'thermal massKg') : mass;
    e.plate = srpUnit(star, units) * (2 / 3) * a * (f - b) / (f + b);
  }
  return e;
}
// The plate's radial coefficient at t (0 without a plate).
export function thermalPlateKr(th, srp, star, t, units = {}) {
  const e = thermalEntry(th, srp, star, units);
  return e.plate ? e.plate * lightAt(e.area, t, 1) / scheduleAt(e.mass, t) : 0;
}
function thermalAccelerations(sys, x, v, out, t) {
  const g0 = sys.gm[0], mid = sys.tStepMid ?? t, drag = !sys.off?.drag;
  for (const e of sys.thermal) {
    const q = 3 * e.k;
    const rx = x[q] - x[0], ry = x[q + 1] - x[1], rz = x[q + 2] - x[2];
    const sf = e.sh ? shadowFactor(sys, e.sh, q, x) : 1;
    if (!(sf > 0) && !e.own) continue;
    const r2 = rx * rx + ry * ry + rz * rz, r = Math.sqrt(r2), s = sf * g0 / r2;
    const kr = e.kr + (e.plate ? e.plate * lightAt(e.area, t, r, mid) / scheduleAt(e.mass, t, mid) : 0);
    let oR = 0, oT = 0, oN = 0;
    if (e.own) { let i = e.own.length - 1; while (i > 0 && (t < e.own[i][0] || (t === e.own[i][0] && mid < t))) i--; [oR, oT, oN] = e.own[i][1]; }
    const ux = v[q] - v[0], uy = v[q + 1] - v[1], uz = v[q + 2] - v[2], R = [rx / r, ry / r, rz / r];
    const light = [s * kr * R[0], s * kr * R[1], s * kr * R[2]], own = [oR * R[0], oR * R[1], oR * R[2]];
    if (e.kt || e.kn || oT || oN) {
      let nx = ry * uz - rz * uy, ny = rz * ux - rx * uz, nz = rx * uy - ry * ux;
      const nn = Math.hypot(nx, ny, nz);
      nx /= nn; ny /= nn; nz /= nn;
      const tx = (ny * rz - nz * ry) / r, ty = (nz * rx - nx * rz) / r, tz = (nx * ry - ny * rx) / r;   // T = N x R
      [[tx, nx], [ty, ny], [tz, nz]].forEach(([tj, nj], j) => { light[j] += s * (e.kt * tj + e.kn * nj); own[j] += oT * tj + oN * nj; });
    }
    if (drag) movingLight(light, R, [ux, uy, uz], sys.c);
    for (let j = 0; j < 3; j++) out[q + j] += light[j] + own[j];
  }
}

// ---- thrust (engine 0.19.0)
// Engines on a massless particle (a craft). Two kinds, each with its mass
// loss:
//  - spans: a push over time (ion and other low-thrust engines, or any
//    burn long enough that it isn't a kick);
//  - kicks: an instantaneous change of velocity (a chemical burn of
//    minutes, as the agencies' own trajectory files carry them).
// Particle `thrust`:
//   {frame: 'rtn' | 'inertial',
//    spans: [{t0, t1, acc: [a1, a2, a3]}             constant (acceleration form)
//            {t0, t1, forceN: [f1, f2, f3]}          constant (force form)
//            {t0, t1, law: {tRef, acc | forceN: [c0, c1, ...], alpha: [...], beta: [...]}}],
//    kicks: [{t, dv: [d1, d2, d3], isp}],
//    massKg, isp, massAt}
//  - frame 'rtn' (default): the axes R (outward from the star), T (N x R,
//    roughly along the motion) and N (along r x v), as thermal's; engines
//    are steered in this frame. 'inertial': the system's axes.
//  - law: the physics of an arc instead of its numbers. The magnitude is
//    a polynomial in (t - tRef) (system time; tRef defaults to t0): a
//    thrust level and its drift as the arrays' power changes. The
//    direction is two angles, also polynomials in (t - tRef), radians:
//    rtn: alpha from T toward R in the orbit plane, beta out of it toward
//    N, so the push is |a| (cos b sin a, cos b cos a, sin b) along (R, T,
//    N); inertial: alpha the longitude in the x-y plane and beta the
//    latitude. An arc's pauses are gaps between spans sharing one law
//    (same tRef and coefficients).
//  - force form: newtons, with the craft's massKg (a number or a
//    schedule, as srp's): a = F / m(t), in system units through
//    def.units.accToSI (default AU/day^2 -> m/s^2). With isp (s) and a
//    number massKg, the mass falls as the engine fires, dm/dt =
//    -|F| / (isp g0), from massKg at massAt (default the system's epoch),
//    taken both ways (thrustMassSchedule). One form per particle.
//  - kicks: dv in system velocity units, in the frame at the moment
//    before the kick. Integrating forward through t applies it; backward
//    through t takes it off again, so the state at t is always the one
//    after the kick, both ways. With isp (s) on the kick (or the
//    thrust's ispKick) the mass steps down by the rocket equation.
// Spans are in time order and don't overlap (they may touch). The
// integrator stops at every span edge and kick, so no step straddles a
// switch, and each step takes the span its middle lies in. Off unless a
// particle carries it; off per run with off: ['thrust'] (kicks too); rkf78
// only.
export const G0_SI = 9.80665;   // standard gravity, m/s^2 (Isp in seconds)
const ACC_AU_DAY2_TO_SI = 149597870700 / (86400 * 86400);
const poly = (c, x) => { let y = 0; for (let k = c.length - 1; k >= 0; k--) y = y * x + c[k]; return y; };
const polyInt = (c, a, b) => { let s = 0; for (let k = 0; k < c.length; k++) s += c[k] * (b ** (k + 1) - a ** (k + 1)) / (k + 1); return s; };
function lawOf(s) { return s.law || null; }
function spanForm(s) {
  const L = lawOf(s);
  if (L) return L.forceN || L.powerN ? 'force' : L.acc ? 'acc' : null;
  return s.forceN ? 'force' : s.acc ? 'acc' : null;
}
// The mass a force pushes on (thrust, push): kg, or a schedule of them; and what to divide by at t (1: an acceleration already).
export function forceMass(m, what) {
  if (isSchedule(m)) return checkSchedule(m, what + ' massKg');
  if (!(m > 0)) throw new Error('nbody ' + what + ': the force form needs massKg');
  return m;
}
export function massAt(e, t, mid = t) { return e.mass == null ? 1 : scheduleAt(e.mass, t, mid); }
function thrustEntry(th, units = {}, epoch = 0) {
  const frame = th.frame || 'rtn';
  if (frame !== 'rtn' && frame !== 'inertial') throw new Error("nbody thrust: frame is 'rtn' or 'inertial', not " + frame);
  const spans = th.spans || [], kicks = th.kicks || [];
  if (!Array.isArray(spans) || !Array.isArray(kicks)) throw new Error('nbody thrust: spans and kicks must be lists');
  const forms = new Set(spans.map(spanForm));
  if (forms.has(null)) throw new Error('nbody thrust: every span needs acc, forceN or a law with acc or forceN');
  if (forms.size > 1) throw new Error('nbody thrust: one form per particle (acc or forceN)');
  const force = forms.has('force');
  const accToSI = units.accToSI ?? ACC_AU_DAY2_TO_SI;
  const k = force ? 1 / accToSI : 1;
  const n = spans.length;
  const e = { rtn: frame === 'rtn', t0: new Float64Array(n), t1: new Float64Array(n), a: new Float64Array(3 * n), law: new Array(n).fill(null),
              mass: null, kt: Float64Array.from(kicks.map((q) => q.t)), kdv: kicks.map((q) => q.dv) };
  spans.forEach((s, i) => {
    if (!(Number.isFinite(s.t0) && Number.isFinite(s.t1) && s.t1 > s.t0)) throw new Error('nbody thrust: a span needs t0 < t1');
    if (i && s.t0 < spans[i - 1].t1) throw new Error('nbody thrust: spans must be in time order and not overlap');
    e.t0[i] = s.t0; e.t1[i] = s.t1;
    const L = lawOf(s);
    if (L) {
      const P = L.powerN;
      if (P && L.forceN) throw new Error('nbody thrust: a law has forceN or powerN (with a throttle), not both');
      const mag = P ? (L.throttle || [1]) : (L.forceN || L.acc), al = L.alpha || [0], be = L.beta || [0];
      for (const c of [mag, al, be]) if (!Array.isArray(c) || !c.length || c.some((q) => !Number.isFinite(q))) throw new Error('nbody thrust: a law needs number lists (magnitude, alpha, beta)');
      let pw = null;
      if (P) {
        if (!(P.f1 > 0 && P.fmax > 0 && Number.isFinite(P.n) && (P.rRef == null || P.rRef > 0))) throw new Error('nbody thrust: powerN is {f1 > 0, fmax > 0, n, rRef > 0} (newtons, distance in system units)');
        pw = { f1: P.f1 * k, fmax: P.fmax * k, n: P.n, rRef: P.rRef ?? 1 };
      }
      e.law[i] = { tRef: L.tRef ?? s.t0, mag: P ? mag.slice() : mag.map((q) => q * k), alpha: al, beta: be, pw };
    } else {
      const vec = force ? s.forceN : s.acc;
      if (!Array.isArray(vec) || vec.length !== 3 || vec.some((q) => !Number.isFinite(q))) throw new Error('nbody thrust: a constant span needs ' + (force ? 'forceN' : 'acc') + ' [3 numbers]');
      for (let j = 0; j < 3; j++) e.a[3 * i + j] = vec[j] * k;
    }
  });
  kicks.forEach((q, i) => {
    if (!Number.isFinite(q.t) || !Array.isArray(q.dv) || q.dv.length !== 3 || q.dv.some((x) => !Number.isFinite(x))) throw new Error('nbody thrust: a kick is {t, dv: [3 numbers]}');
    if (i && q.t < kicks[i - 1].t) throw new Error('nbody thrust: kicks must be in time order');
  });
  if (force) {
    if (th.isp != null) {
      if (isSchedule(th.massKg)) throw new Error('nbody thrust: with isp, massKg is the mass at massAt (a number); the engine works out the rest');
      e.mass = thrustMassSchedule(th, { units, epoch });
    } else e.mass = forceMass(th.massKg, 'thrust');
  }
  return e;
}
// The push of span i at t, in the frame's components (system units, /mass in the force form).
// A power-limited law (Hall and ion engines on solar arrays): the most the
// engine can give at distance r from the star, min(fmax, f1 (r/rRef)^-n).
export function powerLimit(pw, r) { return Math.min(pw.fmax, pw.f1 * Math.pow(r / pw.rRef, -pw.n)); }
function spanVector(e, i, t, r) {
  const L = e.law[i];
  if (!L) return [e.a[3 * i], e.a[3 * i + 1], e.a[3 * i + 2]];
  const x = t - L.tRef, al = poly(L.alpha, x), be = poly(L.beta, x), cb = Math.cos(be);
  const m = poly(L.mag, x) * (L.pw ? powerLimit(L.pw, r) : 1);
  return e.rtn ? [m * cb * Math.sin(al), m * cb * Math.cos(al), m * Math.sin(be)]
               : [m * cb * Math.cos(al), m * cb * Math.sin(al), m * Math.sin(be)];
}
// The mass of a thrusting craft as a schedule [[t, kg], ...]: from
// {spans, kicks, massKg, isp, massAt, ispKick} (force form: |F| / (isp g0)
// kg/s; acceleration form: the rocket equation; a law span gets points
// inside it so the schedule's straight lines follow its curve; a kick with
// an isp is a step: two points at its time). Feed it to srp's massKg so
// radiation pressure sees the same mass. opts: {units, epoch}.
export function thrustMassSchedule(th, opts = {}) {
  const units = opts.units || {}, spans = th.spans || [], kicks = th.kicks || [];
  const accToSI = units.accToSI ?? ACC_AU_DAY2_TO_SI, timeS = units.timeS ?? 86400;
  const m0 = th.massKg, tm = th.massAt ?? opts.epoch ?? 0, isp = th.isp;
  if (!(m0 > 0) || isSchedule(m0)) throw new Error('nbody thrust: thrustMassSchedule needs massKg > 0 (a number, the mass at massAt)');
  if (spans.length && !(isp > 0)) throw new Error('nbody thrust: thrustMassSchedule needs isp > 0 (s)');
  const ve = isp * G0_SI;
  // |push| integrated over [ta, tb] inside span s (system units x time)
  const rOf = th.r ? checkSchedule(th.r, 'thrust r') : null;
  const pushInt = (s, ta, tb) => {
    const L = lawOf(s);
    if (!L) return Math.hypot(...(s.forceN || s.acc)) * (tb - ta);
    const r = L.tRef ?? s.t0;
    if (!L.powerN) return polyInt(L.forceN || L.acc, ta - r, tb - r);
    // power-limited: throttle x min(fmax, f1 (d/rRef)^-n) along the craft's distance schedule (Simpson, panels of at most 0.05 time units)
    if (!rOf) throw new Error('nbody thrust: a powerN law with isp needs th.r, the craft\'s distance from the star as a schedule [[t, r], ...]');
    const P = { f1: L.powerN.f1, fmax: L.powerN.fmax, n: L.powerN.n, rRef: L.powerN.rRef ?? 1 }, thr = L.throttle || [1];
    const f = (t) => Math.abs(poly(thr, t - r)) * powerLimit(P, scheduleAt(rOf, t));
    const N = Math.max(32, 2 * Math.ceil((tb - ta) / 0.1)), h = (tb - ta) / N;
    let sum = f(ta) + f(tb);
    for (let j = 1; j < N; j++) sum += (j % 2 ? 4 : 2) * f(ta + j * h);
    return sum * h / 3;
  };
  const isForce = (s) => !!(s.forceN || (s.law && (s.law.forceN || s.law.powerN)));
  const burn = (s, m, ta, tb) => (isForce(s) ? m - pushInt(s, ta, tb) / ve * timeS : m * Math.exp(-pushInt(s, ta, tb) * accToSI * timeS / ve));
  const unburn = (s, m, ta, tb) => (isForce(s) ? m + pushInt(s, ta, tb) / ve * timeS : m * Math.exp(pushInt(s, ta, tb) * accToSI * timeS / ve));
  const pts = new Set([tm]);
  for (const s of spans) { pts.add(s.t0); pts.add(s.t1); if (s.law) for (let q = 1; q < 8; q++) pts.add(s.t0 + (s.t1 - s.t0) * q / 8); }
  for (const q of kicks) pts.add(q.t);
  const edges = [...pts].sort((p, q) => p - q);
  const spanAt = (ta, tb) => spans.find((s) => s.t0 <= ta && tb <= s.t1) || null;
  // a kick's mass factor (after / before); 1 without an isp
  const kickFactor = (t) => {
    let f = 1;
    for (const q of kicks) if (q.t === t) {
      const ik = q.isp ?? th.ispKick;
      if (ik > 0) f *= Math.exp(-Math.hypot(...q.dv) * accToSI * timeS / (ik * G0_SI));
    }
    return f;
  };
  // mass just after each edge (the kick at an edge applied), walking out from tm
  const k0 = edges.indexOf(tm), after = new Array(edges.length);
  after[k0] = m0;   // the mass at massAt is the mass after anything at that instant
  for (let k = k0 + 1; k < edges.length; k++) {
    const s = spanAt(edges[k - 1], edges[k]);
    const before = s ? burn(s, after[k - 1], edges[k - 1], edges[k]) : after[k - 1];
    after[k] = before * kickFactor(edges[k]);
  }
  for (let k = k0 - 1; k >= 0; k--) {
    const s = spanAt(edges[k], edges[k + 1]);
    const beforeNext = after[k + 1] / (k + 1 === k0 ? 1 : kickFactor(edges[k + 1]));
    after[k] = s ? unburn(s, beforeNext, edges[k], edges[k + 1]) : beforeNext;
  }
  if (after.some((q) => !(q > 0))) throw new Error('nbody thrust: the craft runs out of mass (check massKg, isp and the thrust)');
  const out = [];
  edges.forEach((t, k) => {
    const f = kickFactor(t);
    if (f !== 1 && t !== tm) out.push([t, after[k] / f]);   // a step: before, then after
    out.push([t, after[k]]);
  });
  return out;
}
// The index of the span of e ({t0, t1}: thrust, push) holding t (-1 between spans).
export function spanIndex(e, t) {
  let lo = 0, hi = e.t0.length - 1;
  if (hi < 0 || t < e.t0[0] || t >= e.t1[hi]) return -1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (e.t0[mid] <= t) lo = mid; else hi = mid - 1; }
  return t < e.t1[lo] ? lo : -1;
}
// Every span edge and kick of a list of thrusts or pushes, sorted (the integrator stops at each).
function spanEdges(entries) {
  const s = new Set();
  for (const e of entries) { for (let i = 0; i < e.t0.length; i++) { s.add(e.t0[i]); s.add(e.t1[i]); } for (const t of e.kt || []) s.add(t); }
  return Float64Array.from([...s].sort((p, q) => p - q));
}
// The thrust acceleration of a particle's `thrust` at t, in its frame
// (rtn or inertial; system units): for reports and checks. r: the craft's
// distance from the star (needed by a powerN law).
export function thrustAt(th, t, units = {}, epoch = 0, r = null) {
  const e = thrustEntry(th, units, epoch), i = spanIndex(e, t);
  if (i < 0) return [0, 0, 0];
  if (e.law[i] && e.law[i].pw && !(r > 0)) throw new Error('nbody thrust: thrustAt on a powerN law needs r');
  const m = massAt(e, t);
  return spanVector(e, i, t, r).map((q) => q / m);
}
function thrustAccelerations(sys, x, v, out, t) {
  const tSpan = sys.tStepMid ?? t;   // a step never straddles an edge: its middle names the span
  for (const e of sys.thrust) {
    const i = spanIndex(e, tSpan);
    if (i < 0) continue;
    const m = massAt(e, t, tSpan), q = 3 * e.k;
    const r = e.law[i] && e.law[i].pw ? Math.hypot(x[q] - x[0], x[q + 1] - x[1], x[q + 2] - x[2]) : 0;
    const [a1, a2, a3] = spanVector(e, i, t, r).map((c) => c / m);
    if (!e.rtn) { out[q] += a1; out[q + 1] += a2; out[q + 2] += a3; continue; }
    const { R, T, N } = rtnAxes(x, v, q);
    for (let j = 0; j < 3; j++) out[q + j] += a1 * R[j] + a2 * T[j] + a3 * N[j];
  }
}
// Kicks at exactly time t: sign +1 applies (forward), -1 takes off (backward).
const kickAt = (s, t) => s.thrust.some((e) => e.kt.includes(t));
function applyKicks(s, t, sign) {
  for (const e of s.thrust) for (let i = 0; i < e.kt.length; i++) {
    if (e.kt[i] !== t) continue;
    const q = 3 * e.k, dv = e.kdv[i];
    if (!e.rtn) { for (let j = 0; j < 3; j++) s.v[q + j] += sign * dv[j]; continue; }
    if (sign > 0) {
      const { R, T, N } = rtnAxes(s.x, s.v, q);
      for (let j = 0; j < 3; j++) s.v[q + j] += dv[0] * R[j] + dv[1] * T[j] + dv[2] * N[j];
    } else {   // the frame is the one before the kick: solve v_before = v_after - dv(frame of v_before)
      const after = [s.v[q], s.v[q + 1], s.v[q + 2]];
      for (let it = 0; it < 6; it++) {
        const { R, T, N } = rtnAxes(s.x, s.v, q);
        for (let j = 0; j < 3; j++) s.v[q + j] = after[j] - (dv[0] * R[j] + dv[1] * T[j] + dv[2] * N[j]);
      }
    }
  }
}

// ---- forces
// Accelerations of every body and particle (barycentric x, v -> a).
// Massive bodies pull everything; particles pull nothing. With
// relativity, the star's 1PN (Schwarzschild) term on every other object:
//   a += GM / (c^2 r^3) [ (4 GM / r - v^2) r + 4 (r . v) v ],
// r, v relative to the star (the dominant relativistic effect in a
// planetary system: Mercury's 43"/century), and on the star the reaction
// -sum(GM_k a_k) / GM_star from the massive bodies (momentum kept).
export function accelerations(sys, x, v, out, relativity = false, t = sys.t) {
  const { gm, nMassive } = sys, n = gm.length;
  out.fill(0);
  for (let i = 0; i < nMassive; i++) {
    const gi = gm[i], xi = 3 * i;
    for (let k = i + 1; k < n; k++) {
      const xk = 3 * k;
      const dx = x[xk] - x[xi], dy = x[xk + 1] - x[xi + 1], dz = x[xk + 2] - x[xi + 2];
      const r2 = dx * dx + dy * dy + dz * dz, ir3 = 1 / (r2 * Math.sqrt(r2));
      out[xk] -= gi * dx * ir3; out[xk + 1] -= gi * dy * ir3; out[xk + 2] -= gi * dz * ir3;
      if (k < nMassive) { const gk = gm[k]; out[xi] += gk * dx * ir3; out[xi + 1] += gk * dy * ir3; out[xi + 2] += gk * dz * ir3; }
    }
  }
  const off = sys.off;
  if (sys.zonal?.length && !off?.zonal) zonalAccelerations(sys, x, out, false, t);
  if (sys.rings?.length && !off?.rings) ringAccelerations(sys, x, out);
  if (sys.figures?.length && !off?.figure) figureAccelerations(sys, x, v, out, t);
  if (sys.tides?.length && !off?.tides) tideAccelerations(sys, x, v, out);
  if (sys.srp?.length && !off?.srp) srpAccelerations(sys, x, v, out, t);
  if (sys.thermal?.length && !off?.thermal) thermalAccelerations(sys, x, v, out, t);
  if (sys.thrust?.length && !off?.thrust) thrustAccelerations(sys, x, v, out, t);
  if (sys.push?.length && !off?.push) pushAccelerations(sys, x, v, out, t);
  if (relativity === 'eih') eihAccelerations(sys, x, v, out);
  else if (relativity) {
    const g0 = gm[0], c2 = sys.c * sys.c;
    for (let k = 1; k < n; k++) {
      const xk = 3 * k;
      const rx = x[xk] - x[0], ry = x[xk + 1] - x[1], rz = x[xk + 2] - x[2];
      const ux = v[xk] - v[0], uy = v[xk + 1] - v[1], uz = v[xk + 2] - v[2];
      const r2 = rx * rx + ry * ry + rz * rz, r = Math.sqrt(r2), u2 = ux * ux + uy * uy + uz * uz, ru = rx * ux + ry * uy + rz * uz;
      const f = g0 / (c2 * r2 * r), A = 4 * g0 / r - u2, B = 4 * ru;
      const ax = f * (A * rx + B * ux), ay = f * (A * ry + B * uy), az = f * (A * rz + B * uz);
      out[xk] += ax; out[xk + 1] += ay; out[xk + 2] += az;
      if (k < nMassive) { const w = gm[k] / g0; out[0] -= w * ax; out[1] -= w * ay; out[2] -= w * az; }
    }
  }
  return out;
}

// relativity: 'eih' -- the Einstein-Infeld-Hoffmann point-mass equations
// (1PN, beta = gamma = 1; Moyer 2003, JPL Monograph 2, eq. 4-61; as the
// DE ephemerides): every massive body's 1PN field on every other object,
// not only the star's. On object i, from each massive j (r_ij = |r_j - r_i|,
// U_i = sum_{k != i} GM_k / r_ik over massive k, a_j Newtonian):
//   a_i += GM_j (r_j - r_i) / r_ij^3 * (1/c^2) [ -4 U_i - U_j + v_i^2 + 2 v_j^2
//            - 4 v_i.v_j - 3/2 ((r_i - r_j).v_j / r_ij)^2 + 1/2 (r_j - r_i).a_j ]
//        + GM_j / (c^2 r_ij^3) [ (r_i - r_j).(4 v_i - 3 v_j) ] (v_i - v_j)
//        + 7/2 GM_j a_j / (c^2 r_ij).
// For a test body about a star at rest this is the Schwarzschild term above.
// Beyond it: the Earth-Moon pair's own 1PN terms and their coupling to the
// Sun's potential and to their barycentric speeds (most of the Moon's
// mean-motion error in Newtonian+Schwarzschild runs). Cost O(n x nMassive).
// a_j is taken from `out` as it stands (Newtonian point masses plus any
// zonal and ring terms): their 1PN share is far below anything measured.
// Sources: the massive bodies with GM >= opts.eihMinGM (default all;
// sys.eihSrc); lighter bodies still pull in Newton's form and receive the
// 1PN terms, but their own 1PN fields (and their share of U) are dropped:
// e.g. 36 Kuiper-ring points cost 5x the run time and change nothing.
let EIH_U = new Float64Array(0), EIH_A = new Float64Array(0);
function eihAccelerations(sys, x, v, out) {
  const { gm, nMassive } = sys, n = gm.length, ic2 = 1 / (sys.c * sys.c);
  if (EIH_U.length < n) { EIH_U = new Float64Array(n); EIH_A = new Float64Array(3 * n); }
  const U = EIH_U, aN = EIH_A;
  U.fill(0, 0, n);
  aN.set(out.subarray(0, 3 * n));
  const src = sys.eihSrc || [...Array(nMassive).keys()];
  for (const k of src) for (let i = 0; i < n; i++) {
    if (i === k) continue;
    U[i] += gm[k] / Math.hypot(x[3 * i] - x[3 * k], x[3 * i + 1] - x[3 * k + 1], x[3 * i + 2] - x[3 * k + 2]);
  }
  for (let i = 0; i < n; i++) {
    const xi = 3 * i, vix = v[xi], viy = v[xi + 1], viz = v[xi + 2], vi2 = vix * vix + viy * viy + viz * viz;
    let ax = 0, ay = 0, az = 0;
    for (const j of src) {
      if (j === i) continue;
      const xj = 3 * j, g = gm[j];
      const dx = x[xj] - x[xi], dy = x[xj + 1] - x[xi + 1], dz = x[xj + 2] - x[xi + 2];   // r_j - r_i
      const r2 = dx * dx + dy * dy + dz * dz, r = Math.sqrt(r2), ir3 = 1 / (r2 * r);
      const vjx = v[xj], vjy = v[xj + 1], vjz = v[xj + 2];
      const vj2 = vjx * vjx + vjy * vjy + vjz * vjz, vij = vix * vjx + viy * vjy + viz * vjz;
      const rvj = -(dx * vjx + dy * vjy + dz * vjz) / r;
      const raj = dx * aN[xj] + dy * aN[xj + 1] + dz * aN[xj + 2];
      const br = ic2 * (-4 * U[i] - U[j] + vi2 + 2 * vj2 - 4 * vij - 1.5 * rvj * rvj + 0.5 * raj);
      const q = -ic2 * (dx * (4 * vix - 3 * vjx) + dy * (4 * viy - 3 * vjy) + dz * (4 * viz - 3 * vjz));
      const f = g * ir3, w = 3.5 * ic2 * g / r;
      ax += f * (br * dx + q * (vix - vjx)) + w * aN[xj];
      ay += f * (br * dy + q * (viy - vjy)) + w * aN[xj + 1];
      az += f * (br * dz + q * (viz - vjz)) + w * aN[xj + 2];
    }
    out[xi] += ax; out[xi + 1] += ay; out[xi + 2] += az;
  }
  return out;
}

// ---- a body's gravity field: figure, turning with a rotation model
// `figure: {R, J2, C22, terms, rotation, frame, jd0}`: unnormalised J2 = -C20 and
// C22 about the body's own axes (C21 = S21 = S22 = 0: the principal axes,
// or near them), plus any `terms` [n, m, C, S] (fieldPull below), whose
// orientation follows an IAU WGCCRE rotation model
// (Archinal et al. 2018), all angles in degrees:
//   rotation: {ra: [a0, a1], dec: [d0, d1], W: [W0, W1, W2],   // a1, d1 per Julian century; W1 per day, W2 per day^2
//              E: [[e0, e1], ...],                              // argument angles, e1 per day
//              raSin: [...], decCos: [...], WSin: [...]}        // coefficients per argument
//   alpha = a0 + a1 T + sum raSin_i sin E_i,  delta = d0 + d1 T + sum decCos_i cos E_i,
//   W = W0 + W1 d + W2 d^2 + sum WSin_i sin E_i,
// d days and T centuries from J2000.0 (TDB), d = t + jd0 - 2451545.0 (jd0:
// the system's t = 0 as a Julian date). The model gives the pole (alpha,
// delta) and the prime meridian W in its own frame (ICRF);
// `frame` (3x3, rows) takes ICRF vectors into the system's frame (e.g. to
// ecliptic J2000; default: the same frame). The figure's potential, in
// body axes (x toward the prime meridian, z the pole):
//   Phi = -GM R^2 [ -J2 (3 z^2 - r^2) / (2 r^5) + 3 C22 (x^2 - y^2) / r^5 ],
// and every other object is pulled by -grad Phi; the body takes the
// reaction, scaled by the masses (momentum kept; the torque on the body's
// spin is left out: the rotation model is given, not integrated).
// For the Moon, degree 2 about the IAU mean-Earth axes stands in for
// DE440's degree 2 and 3 about its principal axes: the principal axes sit
// where C22's torque balances degree 3's (tools/check_nbody_moon_options.py).
function iauAxes(rot, d) {
  const DEG = Math.PI / 180, T = d / 36525;
  let a = rot.ra[0] + (rot.ra[1] || 0) * T, de = rot.dec[0] + (rot.dec[1] || 0) * T;
  let W = rot.W ? rot.W[0] + (rot.W[1] || 0) * d + (rot.W[2] || 0) * d * d : 0;
  (rot.E || []).forEach(([e0, e1], i) => {
    const E = (e0 + e1 * d) * DEG;
    a += (rot.raSin?.[i] || 0) * Math.sin(E); de += (rot.decCos?.[i] || 0) * Math.cos(E); W += (rot.WSin?.[i] || 0) * Math.sin(E);
  });
  a *= DEG; de *= DEG; W *= DEG;
  // pole Z; node N (alpha + 90 deg) on the frame's equator; X = N turned by W about Z
  const Z = [Math.cos(de) * Math.cos(a), Math.cos(de) * Math.sin(a), Math.sin(de)], N = [-Math.sin(a), Math.cos(a), 0];
  const ZN = [Z[1] * N[2] - Z[2] * N[1], Z[2] * N[0] - Z[0] * N[2], Z[0] * N[1] - Z[1] * N[0]];
  const X = [0, 1, 2].map((j) => N[j] * Math.cos(W) + ZN[j] * Math.sin(W));
  const Y = [Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0]];
  return [X, Y, Z];
}
export function figureAxes(fig, t) {   // the body's axes (rows X, Y, Z) in the system's frame at t
  const A = iauAxes(fig.rot, t + fig.jd0 - 2451545.0), M = fig.M;
  return M ? A.map((q) => [0, 1, 2].map((r) => M[r][0] * q[0] + M[r][1] * q[1] + M[r][2] * q[2])) : A;
}

// The axes of a figure locked on its host (a synchronous moon): X toward
// the host, Z along the orbit normal (r x v about the host), Y = Z x X.
// No librations: the long axis points exactly at the host.
function lockedAxes(f, x, v) {
  const k = 3 * f.k, h = 3 * f.host;
  const r = [x[h] - x[k], x[h + 1] - x[k + 1], x[h + 2] - x[k + 2]], u = [v[h] - v[k], v[h + 1] - v[k + 1], v[h + 2] - v[k + 2]];
  const n = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]];
  const rn = Math.hypot(r[0], r[1], r[2]), nn = Math.hypot(n[0], n[1], n[2]);
  const X = r.map((q) => q / rn), Z = n.map((q) => q / nn);
  return [X, [Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0]], Z];
}

// Pull of a field {R, terms: [[n, m, C, S]], nmax} on a point at body-
// frame position (x, y, z), per unit GM, into acc (body frame). Cunningham's
// recurrences (Montenbruck & Gill 2000, Satellite Orbits, sec. 3.2.4-3.2.5):
//   V_nm + i W_nm = (R/r)^(n+1) P_nm(sin lat) e^(i m lon),
// built from V_00 = R/r by
//   V_mm = (2m-1) [x0 V_(m-1)(m-1) - y0 W_(m-1)(m-1)],  W_mm = (2m-1) [x0 W + y0 V],
//   V_nm = [(2n-1) z0 V_(n-1)m - (n+m-1) rho V_(n-2)m] / (n-m)   (W the same),
// x0 = R x / r^2 (y0, z0 alike), rho = R^2 / r^2, and the pull
//   a_x = 1/R^2 sum { m = 0: -C V_(n+1)1;  m > 0: 1/2 [-C V_(n+1)(m+1) - S W_(n+1)(m+1)
//          + (n-m+2)(n-m+1) (C V_(n+1)(m-1) + S W_(n+1)(m-1))] },
//   a_y = 1/R^2 sum { m = 0: -C W_(n+1)1;  m > 0: 1/2 [-C W_(n+1)(m+1) + S V_(n+1)(m+1)
//          + (n-m+2)(n-m+1) (-C W_(n+1)(m-1) + S V_(n+1)(m-1))] },
//   a_z = 1/R^2 sum (n-m+1) [-C V_(n+1)m - S W_(n+1)m].
// Exact gradient, no pole singularity, cost ~ (nmax + 2)^2.
function fieldPull(f, x, y, z, acc) {
  const R = f.R, N = f.nmax + 1, S = N + 1, V = f.V, W = f.W;
  const r2 = x * x + y * y + z * z, x0 = R * x / r2, y0 = R * y / r2, z0 = R * z / r2, rho = R * R / r2;
  V[0] = R / Math.sqrt(r2); W[0] = 0;
  for (let n = 1; n <= N; n++) {
    V[n * S] = ((2 * n - 1) * z0 * V[(n - 1) * S] - (n > 1 ? (n - 1) * rho * V[(n - 2) * S] : 0)) / n;
    W[n * S] = 0;
  }
  for (let m = 1; m <= N; m++) {
    const d = (m - 1) * S + m - 1, q = m * S + m;
    V[q] = (2 * m - 1) * (x0 * V[d] - y0 * W[d]); W[q] = (2 * m - 1) * (x0 * W[d] + y0 * V[d]);
    if (m < N) { V[q + S] = (2 * m + 1) * z0 * V[q]; W[q + S] = (2 * m + 1) * z0 * W[q]; }
    for (let n = m + 2; n <= N; n++) {
      const i = n * S + m, i1 = i - S, i2 = i - 2 * S;
      V[i] = ((2 * n - 1) * z0 * V[i1] - (n + m - 1) * rho * V[i2]) / (n - m);
      W[i] = ((2 * n - 1) * z0 * W[i1] - (n + m - 1) * rho * W[i2]) / (n - m);
    }
  }
  let ax = 0, ay = 0, az = 0;
  for (const [n, m, C, Sn] of f.terms) {
    const b = (n + 1) * S;
    if (m === 0) { ax -= C * V[b + 1]; ay -= C * W[b + 1]; }
    else {
      const fac = (n - m + 2) * (n - m + 1);
      ax += 0.5 * (-C * V[b + m + 1] - Sn * W[b + m + 1] + fac * (C * V[b + m - 1] + Sn * W[b + m - 1]));
      ay += 0.5 * (-C * W[b + m + 1] + Sn * V[b + m + 1] + fac * (-C * W[b + m - 1] + Sn * V[b + m - 1]));
    }
    az += (n - m + 1) * (-C * V[b + m] - Sn * W[b + m]);
  }
  const iR2 = 1 / (R * R);
  acc[0] = ax * iR2; acc[1] = ay * iR2; acc[2] = az * iR2;
  return acc;
}
const FIELD_ACC = new Float64Array(3);

// A figure (above) made ready for its pull; for forces that take a planet apart themselves (coastlegs.js) too.
export function makeFigure({ R, J2 = 0, C22 = 0, terms = [], rotation, frame, jd0 = 2451545.0, reach = Infinity }) {
  const locked = rotation?.locked;
  if (!(R > 0) || !(locked || (rotation?.ra && rotation?.dec && rotation?.W)))
    throw new Error('nbody: figure needs R and a rotation: IAU {ra, dec, W} or {locked: host}');
  // the simple form is the degree-2 case of the field: J2 = -C20, C22
  const T = [...(J2 ? [[2, 0, -J2, 0]] : []), ...(C22 ? [[2, 2, C22, 0]] : []), ...terms];
  for (const [n, m] of T) if (!(n >= 2 && m >= 0 && m <= n && Number.isInteger(n) && Number.isInteger(m)))
    throw new Error('nbody: figure terms are [n, m, C, S] with n >= 2, 0 <= m <= n');
  if (!T.length) throw new Error('nbody: figure needs J2, C22 or terms');
  const nmax = Math.max(...T.map((q) => q[0])), S = nmax + 2;
  return { R, J2, C22, terms: T, nmax, rot: locked ? null : rotation, locked: locked || null,
           M: frame || null, jd0, reach, V: new Float64Array(S * S), W: new Float64Array(S * S) };
}
// The pull per unit GM of a figure on a point at d from its body, at t (the system's frame): added to acc, times g.
export function addFigurePull(f, t, d, g, acc) {
  const [X, Y, Z] = figureAxes(f, t), on = (q) => q[0] * d[0] + q[1] * d[1] + q[2] * d[2];
  const b = fieldPull(f, on(X), on(Y), on(Z), FIELD_ACC);
  for (let j = 0; j < 3; j++) acc[j] += g * (b[0] * X[j] + b[1] * Y[j] + b[2] * Z[j]);
  return acc;
}

function figureAccelerations(sys, x, v, out, t) {
  const { gm } = sys, n = gm.length;
  for (const f of sys.figures) {
    const k = f.k, gk = gm[k], xk = 3 * k, [X, Y, Z] = f.locked ? lockedAxes(f, x, v) : figureAxes(f, t), reach2 = f.reach * f.reach;
    for (let i = 0; i < n; i++) {
      if (i === k) continue;
      const xi = 3 * i;
      const d0 = x[xi] - x[xk], d1 = x[xi + 1] - x[xk + 1], d2 = x[xi + 2] - x[xk + 2];
      if (d0 * d0 + d1 * d1 + d2 * d2 > reach2) continue;
      const bx = X[0] * d0 + X[1] * d1 + X[2] * d2, by = Y[0] * d0 + Y[1] * d1 + Y[2] * d2, bz = Z[0] * d0 + Z[1] * d1 + Z[2] * d2;
      const ab = fieldPull(f, bx, by, bz, FIELD_ACC);
      // a = GM grad U (U the field's potential per unit GM), body axes -> system frame
      const a0 = gk * (ab[0] * X[0] + ab[1] * Y[0] + ab[2] * Z[0]);
      const a1 = gk * (ab[0] * X[1] + ab[1] * Y[1] + ab[2] * Z[1]);
      const a2 = gk * (ab[0] * X[2] + ab[1] * Y[2] + ab[2] * Z[2]);
      out[xi] += a0; out[xi + 1] += a1; out[xi + 2] += a2;
      if (i < sys.nMassive) { const w = gm[i] / gk; out[xk] -= w * a0; out[xk + 1] -= w * a1; out[xk + 2] -= w * a2; }
    }
  }
  return out;
}

// ---- tides raised on a body, with time delays (DE430/DE440 form)
// `tides: {R, k: [k20, k21, k22], tauO: [3], tauR: [3], spin, pole, raisers, on}`
// on body E (Folkner et al. 2014, IPN Progress Report 42-196, eq. 31-32):
// each raiser T (by name, massive; may include the target) raises a
// degree-2 tide on E in three bands, j = 0 long-period, 1 diurnal,
// 2 semidiurnal, with Love numbers k2j, orbital time delays tauO_j and
// rotational ones tauR_j (days; tauR_0 = 0), E spinning at `spin` (rad/day)
// about `pole`. T's delayed position is
//   r*_j = Rot(pole, spin tauR_j) r_T(t - tauO_j),
// r_T(t - tau) to second order (two-body pull about E). With r (the target
// M from E) and r*_j split along the pole (z) and in E's equator (rho),
// M's acceleration relative to E is
//   a = 3/2 (m_E + m_M)/m_E GM_T R^5 / r^5 {
//     k20 / r0*^5 ( [2 z0*^2 z + rho0*^2 rho] - 5 [(z z0*)^2 + (rho rho0*)^2 / 2] r / r^2 + r0*^2 r )
//   + k21 / r1*^5 ( 2 [(rho.rho1*) z1* + z z1* rho1*] - 10 z z1* (rho.rho1*) r / r^2 )
//   + k22 / r2*^5 ( [2 (rho.rho2*) rho2* - rho2*^2 rho] - 5 [(rho.rho2*)^2 - (rho rho2*)^2 / 2] r / r^2 ) },
// shared between M and E by their masses (their barycentre is not moved;
// as DE440, the tides' pull on the raisers' barycentric motion is left
// out). The delays carry the dissipation: Earth's tides on the Moon give
// its secular deceleration (-25.82"/cy^2 in DE430). With all k2j equal and
// no delays the three bands sum to one tide:
//   a = -3 k2 GM_T R^5 / r^8 r (m_E + m_M)/m_E  when T is the target.
function tideAccelerations(sys, x, v, out) {
  const { gm } = sys;
  for (const td of sys.tides) {
    const e = td.k, P = td.pole, R5 = td.R ** 5;
    const sub = (arr, i) => [arr[3 * i] - arr[3 * e], arr[3 * i + 1] - arr[3 * e + 1], arr[3 * i + 2] - arr[3 * e + 2]];
    const dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
    const split = (q) => { const zz = dot(q, P); return [zz, [q[0] - zz * P[0], q[1] - zz * P[1], q[2] - zz * P[2]]]; };
    for (const m of td.on) {
      const r = sub(x, m), r2 = dot(r, r), [z, rho] = split(r), rhon = Math.sqrt(dot(rho, rho));
      const acc = [0, 0, 0];
      td.raisers.forEach((T, ri) => {
        const rT = sub(x, T), vT = sub(v, T), g2 = (gm[e] + gm[T]) / dot(rT, rT) ** 1.5, [tauO, tauR] = td.delays[ri];
        for (let j = 0; j < 3; j++) {
          if (!td.kk[j]) continue;
          const tp = tauO[j];
          let rs = [0, 1, 2].map((q) => rT[q] - tp * vT[q] - 0.5 * tp * tp * g2 * rT[q]);
          if (tauR[j]) {   // Rodrigues: turned about the pole by spin x tauR_j
            const th = td.spin * tauR[j], c = Math.cos(th), s = Math.sin(th), d = dot(P, rs);
            const cr = [P[1] * rs[2] - P[2] * rs[1], P[2] * rs[0] - P[0] * rs[2], P[0] * rs[1] - P[1] * rs[0]];
            rs = [0, 1, 2].map((q) => rs[q] * c + cr[q] * s + P[q] * d * (1 - c));
          }
          const [zs, rhos] = split(rs), rs2 = dot(rs, rs), rs5 = rs2 * rs2 * Math.sqrt(rs2), rhos2 = dot(rhos, rhos);
          const kf = td.kk[j] * gm[T] / rs5;
          if (j === 0) {
            const c1 = 5 * ((z * zs) ** 2 + 0.5 * rhon * rhon * rhos2) / r2;
            for (let q = 0; q < 3; q++) acc[q] += kf * (2 * zs * zs * z * P[q] + rhos2 * rho[q] - c1 * r[q] + rs2 * r[q]);
          } else if (j === 1) {
            const rr = dot(rho, rhos), c1 = 10 * z * zs * rr / r2;
            for (let q = 0; q < 3; q++) acc[q] += kf * (2 * (rr * zs * P[q] + z * zs * rhos[q]) - c1 * r[q]);
          } else {
            const rr = dot(rho, rhos), c2 = 5 * (rr * rr - 0.5 * rhon * rhon * rhos2) / r2;
            for (let q = 0; q < 3; q++) acc[q] += kf * (2 * rr * rhos[q] - rhos2 * rho[q] - c2 * r[q]);
          }
        }
      });
      // M gets 3/2 R^5 / r^5 acc, E the reaction scaled by the masses
      const f = 1.5 * R5 / (r2 * r2 * Math.sqrt(r2)), w = gm[m] / gm[e];
      for (let q = 0; q < 3; q++) { out[3 * m + q] += f * acc[q]; out[3 * e + q] -= w * f * acc[q]; }
    }
  }
  return out;
}

// ---- conserved quantities (Newtonian)
export function energy(sys) {
  const { gm, x, v, nMassive } = sys;
  let T = 0, U = 0;
  for (let i = 0; i < nMassive; i++) {
    const vi = 3 * i;
    T += 0.5 * gm[i] * (v[vi] ** 2 + v[vi + 1] ** 2 + v[vi + 2] ** 2);
    for (let k = i + 1; k < nMassive; k++) {
      const d = Math.hypot(x[3 * k] - x[vi], x[3 * k + 1] - x[vi + 1], x[3 * k + 2] - x[vi + 2]);
      U -= gm[i] * gm[k] / d;
    }
  }
  if (sys.zonal?.length && !sys.off?.zonal) U += zonalEnergy(sys);
  if (sys.rings?.length && !sys.off?.rings) U += ringEnergy(sys);
  return T + U; // in units of G x energy (with any zonal or ring potential)
}

// ---- a body's shape: zonal harmonics (J2, J3, ...)
// A body with `zonal: {R, J: [J2, J3, ...], pole: [x, y, z]}` (equatorial
// radius in the system's length unit, unnormalised zonal coefficients from
// n = 2, and its spin axis as a unit vector in the system's frame, held
// fixed) adds to the potential energy per unit mass of every other object
//   V = +GM/r sum_n J_n (R/r)^n P_n(u),   u = (r . pole) / r
// (the gravitational potential is GM/r [1 - sum_n J_n (R/r)^n P_n(u)]),
// so the acceleration -grad V is
//   a_n = GM J_n R^n / r^(n+2) [ ((n+1) P_n(u) + u P_n'(u)) r_hat - P_n'(u) pole ]
// (P_n by Bonnet's recurrence, P_n' = P_(n-2)' + (2n-1) P_(n-1): no pole
// singularity). Each massive object feels the equal and opposite
// reaction scaled by the masses (momentum kept; the torque on the body's
// spin is left out, as the pole is fixed). n = 2: the familiar
//   a = -3/2 J2 GM R^2 / r^4 [ (1 - 5u^2) r_hat + 2u pole ].
// `dropStar` (the Wisdom-Holman kick, democratic heliocentric): nothing is
// applied to the star (index 0); its share goes to the other object of
// the pair through the star-relative coordinates.
const zonalPole = (z, t) => z.pole || figureAxes(z, t)[2];
function zonalAccelerations(sys, x, out, dropStar = false, t = sys.t) {
  const { gm, zonal } = sys, n = gm.length;
  for (const z of zonal) {
    const k = z.k, gk = gm[k], xk = 3 * k, [px, py, pz] = zonalPole(z, t), J = z.J, R = z.R, reach2 = z.reach * z.reach;
    for (let i = 0; i < n; i++) {
      if (i === k) continue;
      const xi = 3 * i;
      const rx = x[xi] - x[xk], ry = x[xi + 1] - x[xk + 1], rz = x[xi + 2] - x[xk + 2];
      const r2 = rx * rx + ry * ry + rz * rz;
      if (r2 > reach2) continue;
      const r = Math.sqrt(r2);
      const u = (rx * px + ry * py + rz * pz) / r;
      // Legendre P_n(u) and P_n'(u), n = 0 .. J.length + 1
      let P0 = 1, P1 = u, D0 = 0, D1 = 1, Rr = R / r, fac = gk * Rr / r2, A = 0, B = 0;
      for (let m = 2; m < J.length + 2; m++) {
        const P2 = ((2 * m - 1) * u * P1 - (m - 1) * P0) / m, D2 = D0 + (2 * m - 1) * P1;
        fac *= Rr;
        const c = fac * J[m - 2];
        A += c * ((m + 1) * P2 + u * D2); B += c * D2;
        P0 = P1; P1 = P2; D0 = D1; D1 = D2;
      }
      const ax = A * rx / r - B * px, ay = A * ry / r - B * py, az = A * rz / r - B * pz;
      if (!(dropStar && i === 0)) { out[xi] += ax; out[xi + 1] += ay; out[xi + 2] += az; }
      if (i < sys.nMassive && !(dropStar && k === 0)) {
        const w = gm[i] / gk;
        out[xk] -= w * ax; out[xk + 1] -= w * ay; out[xk + 2] -= w * az;
      }
    }
  }
  return out;
}

// The zonal potential energy (units of G x energy, as energy()).
function zonalEnergy(sys) {
  const { gm, x, zonal, nMassive } = sys;
  let U = 0;
  for (const z of zonal) {
    const k = z.k, [px, py, pz] = zonalPole(z, sys.t);
    for (let i = 0; i < nMassive; i++) {
      if (i === k) continue;
      const rx = x[3 * i] - x[3 * k], ry = x[3 * i + 1] - x[3 * k + 1], rz = x[3 * i + 2] - x[3 * k + 2];
      const r = Math.hypot(rx, ry, rz), u = (rx * px + ry * py + rz * pz) / r;
      if (r > z.reach) continue;
      let P0 = 1, P1 = u, s = 0, Rr = z.R / r; // (R/r)^n from n = 2
      for (let m = 2; m < z.J.length + 2; m++) {
        const P2 = ((2 * m - 1) * u * P1 - (m - 1) * P0) / m;
        Rr *= z.R / r; s += z.J[m - 2] * Rr * P2;
        P0 = P1; P1 = P2;
      }
      U += gm[i] * gm[k] / r * s;
    }
  }
  return U;
}


// ---- rings: a belt's mass as circular rings about a host body
// A body with `rings: [{a, gm, pole, soft}]` carries rings of mass gm,
// radius a, in the plane normal to pole (unit vector in the system's
// frame, held fixed; default [0, 0, 1]), centred on the body and moving
// with it. A uniform ring's potential at a point (rho from the axis, z
// along it, from the ring's centre) is
//   Phi = -(2 gm / pi) K(m) / D,  D^2 = (a + rho)^2 + z^2 + s^2,
//   m = 4 a rho / D^2,  1 - m = Dm^2 / D^2,  Dm^2 = (a - rho)^2 + z^2 + s^2,
// with K and E the complete elliptic integrals (parameter m), and its
// acceleration -grad Phi is
//   a_z   = -(2 gm / pi) z E / (D Dm^2),
//   a_rho =  (gm / (pi rho D)) [E (a^2 - rho^2 + z^2 + s^2) / Dm^2 - K].
// s (soft, default 0) widens the ring as a ring of Plummer-softened points,
// so the force stays finite for an object that passes through it (a real
// belt is wide); with s = 0 it is a thin ring, exact for any object off it.
// The host feels the reaction scaled by the masses (momentum kept), as
// with zonal: the ring is part of the host. The ring's mass is not in the
// host's GM and is not integrated: an axisymmetric belt, not its clumps.
// `dropStar`: as zonalAccelerations (the Wisdom-Holman kick).
const ELL = new Float64Array(2);
function ellipticKE(m, m1) {
  // K(m), E(m) by the arithmetic-geometric mean; m1 = 1 - m given
  // separately so it keeps its precision near the ring (m -> 1)
  let a = 1, b = Math.sqrt(m1), sum = 0.5 * m, pw = 1;
  for (let it = 0; it < 40; it++) {
    const c = 0.5 * (a - b);
    sum += pw * c * c;
    if (Math.abs(c) < 1e-16 * a) break;
    const an = 0.5 * (a + b); b = Math.sqrt(a * b); a = an; pw *= 2;
  }
  ELL[0] = Math.PI / (2 * a); ELL[1] = ELL[0] * (1 - sum);
  return ELL;
}

function ringAccelerations(sys, x, out, dropStar = false) {
  const { gm, rings } = sys, n = gm.length;
  for (const g of rings) {
    const k = g.k, gk = gm[k], xk = 3 * k, [px, py, pz] = g.pole, a = g.a, s2 = g.soft2, G = g.gm;
    for (let i = 0; i < n; i++) {
      if (i === k) continue;
      const xi = 3 * i;
      const dx = x[xi] - x[xk], dy = x[xi + 1] - x[xk + 1], dz = x[xi + 2] - x[xk + 2];
      const z = dx * px + dy * py + dz * pz;
      const qx = dx - z * px, qy = dy - z * py, qz = dz - z * pz, rho = Math.sqrt(qx * qx + qy * qy + qz * qz);
      const D2 = (a + rho) ** 2 + z * z + s2, Dm2 = (a - rho) ** 2 + z * z + s2, D = Math.sqrt(D2);
      const [K, E] = ellipticKE(4 * a * rho / D2, Dm2 / D2);
      const az = -(2 * G / Math.PI) * z * E / (D * Dm2);
      // a_rho / rho: on the axis (rho -> 0) the radial pull vanishes with rho
      const ar = rho > 1e-9 * a ? (G / (Math.PI * rho * D)) * (E * (a * a - rho * rho + z * z + s2) / Dm2 - K) / rho : 0;
      const ax = ar * qx + az * px, ay = ar * qy + az * py, azz = ar * qz + az * pz;
      if (!(dropStar && i === 0)) { out[xi] += ax; out[xi + 1] += ay; out[xi + 2] += azz; }
      if (i < sys.nMassive && !(dropStar && k === 0)) {
        const w = gm[i] / gk;
        out[xk] -= w * ax; out[xk + 1] -= w * ay; out[xk + 2] -= w * azz;
      }
    }
  }
  return out;
}

// The rings' potential energy (units of G x energy, as energy()).
function ringEnergy(sys) {
  const { gm, x, rings, nMassive } = sys;
  let U = 0;
  for (const g of rings) {
    const k = g.k, [px, py, pz] = g.pole;
    for (let i = 0; i < nMassive; i++) {
      if (i === k) continue;
      const dx = x[3 * i] - x[3 * k], dy = x[3 * i + 1] - x[3 * k + 1], dz = x[3 * i + 2] - x[3 * k + 2];
      const z = dx * px + dy * py + dz * pz, rho = Math.sqrt(Math.max(0, dx * dx + dy * dy + dz * dz - z * z));
      const D2 = (g.a + rho) ** 2 + z * z + g.soft2, Dm2 = (g.a - rho) ** 2 + z * z + g.soft2;
      const [K] = ellipticKE(4 * g.a * rho / D2, Dm2 / D2);
      U -= gm[i] * (2 * g.gm / Math.PI) * K / Math.sqrt(D2);
    }
  }
  return U;
}

// Potential of the rings at a point (per unit mass), for checks: the ring
// sum about each host, at position p.
export function ringPotential(sys, p) {
  let V = 0;
  for (const g of sys.rings || []) {
    const k = g.k, d = [0, 1, 2].map((j) => p[j] - sys.x[3 * k + j]);
    const z = d[0] * g.pole[0] + d[1] * g.pole[1] + d[2] * g.pole[2];
    const rho = Math.sqrt(Math.max(0, d[0] ** 2 + d[1] ** 2 + d[2] ** 2 - z * z));
    const D2 = (g.a + rho) ** 2 + z * z + g.soft2, Dm2 = (g.a - rho) ** 2 + z * z + g.soft2;
    V -= (2 * g.gm / Math.PI) * ellipticKE(4 * g.a * rho / D2, Dm2 / D2)[0] / Math.sqrt(D2);
  }
  return V;
}

export function angularMomentum(sys) {
  const { gm, x, v, nMassive } = sys;
  const L = [0, 0, 0];
  for (let i = 0; i < nMassive; i++) {
    const k = 3 * i;
    L[0] += gm[i] * (x[k + 1] * v[k + 2] - x[k + 2] * v[k + 1]);
    L[1] += gm[i] * (x[k + 2] * v[k] - x[k] * v[k + 2]);
    L[2] += gm[i] * (x[k] * v[k + 1] - x[k + 1] * v[k]);
  }
  return L;
}

// ---- RKF 7(8)
const RK_C = [0, 2 / 27, 1 / 9, 1 / 6, 5 / 12, 1 / 2, 5 / 6, 1 / 6, 2 / 3, 1 / 3, 1, 0, 1];
const RK_A = [
  [],
  [2 / 27],
  [1 / 36, 1 / 12],
  [1 / 24, 0, 1 / 8],
  [5 / 12, 0, -25 / 16, 25 / 16],
  [1 / 20, 0, 0, 1 / 4, 1 / 5],
  [-25 / 108, 0, 0, 125 / 108, -65 / 27, 125 / 54],
  [31 / 300, 0, 0, 0, 61 / 225, -2 / 9, 13 / 900],
  [2, 0, 0, -53 / 6, 704 / 45, -107 / 9, 67 / 90, 3],
  [-91 / 108, 0, 0, 23 / 108, -976 / 135, 311 / 54, -19 / 60, 17 / 6, -1 / 12],
  [2383 / 4100, 0, 0, -341 / 164, 4496 / 1025, -301 / 82, 2133 / 4100, 45 / 82, 45 / 164, 18 / 41],
  [3 / 205, 0, 0, 0, 0, -6 / 41, -3 / 205, -3 / 41, 3 / 41, 6 / 41, 0],
  [-1777 / 4100, 0, 0, -341 / 164, 4496 / 1025, -289 / 82, 2193 / 4100, 51 / 82, 33 / 164, 12 / 41, 0, 1],
];
const RK_B8 = [0, 0, 0, 0, 0, 34 / 105, 9 / 35, 9 / 35, 9 / 280, 9 / 280, 0, 41 / 840, 41 / 840];
const RK_ERR = 41 / 840; // error estimate: RK_ERR * (k1 + k11 - k12 - k13) * h
export const RKF78_TABLE = { c: RK_C, a: RK_A, b8: RK_B8 };

// One RKF7(8) step of the first-order system y = [x, v], y' = [v, a(x, v)].
// Returns {x, v, err} (err: the scaled error norm; <= 1 accepts the step).
function rkf78Step(sys, x, v, h, tol, rel, scratch, t = sys.t, forces = null, end = t + h) {
  const N = x.length;
  const kx = scratch.kx, kv = scratch.kv, xs = scratch.xs, vs = scratch.vs;
  sys.tStepMid = t + h / 2;   // the span of a thrust or push this step lies in, and its side of a jump in mass or area
  for (let s = 0; s < 13; s++) {
    const row = RK_A[s];
    for (let q = 0; q < N; q++) {
      let ax = 0, av = 0;
      for (let m = 0; m < row.length; m++) { const am = row[m]; if (am) { ax += am * kx[m][q]; av += am * kv[m][q]; } }
      xs[q] = x[q] + h * ax; vs[q] = v[q] + h * av;
    }
    kx[s].set(vs);
    const ts = RK_C[s] === 1 ? end : t + RK_C[s] * h;   // the exact end: t + h may round past a jump there
    accelerations(sys, xs, vs, kv[s], rel, ts);
    if (forces) for (const f of forces) f(ts, xs, vs, kv[s], sys);
  }
  sys.tStepMid = undefined;
  const xn = new Float64Array(N), vn = new Float64Array(N);
  let err = 0;
  for (let q = 0; q < N; q++) {
    let bx = 0, bv = 0;
    for (let s = 0; s < 13; s++) { const b = RK_B8[s]; if (b) { bx += b * kx[s][q]; bv += b * kv[s][q]; } }
    xn[q] = x[q] + h * bx; vn[q] = v[q] + h * bv;
    const ex = Math.abs(h * RK_ERR * (kx[0][q] + kx[10][q] - kx[11][q] - kx[12][q]));
    const ev = Math.abs(h * RK_ERR * (kv[0][q] + kv[10][q] - kv[11][q] - kv[12][q]));
    err = Math.max(err, ex / (tol * (Math.abs(x[q]) + scratch.xScale)), ev / (tol * (Math.abs(v[q]) + scratch.vScale)));
  }
  return { x: xn, v: vn, err };
}

// The first edge strictly ahead of t in direction dir (null if none).
function nextEdge(edges, t, dir) {
  let lo = 0, hi = edges.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (edges[mid] <= t) lo = mid + 1; else hi = mid; }
  if (dir > 0) return lo < edges.length ? edges[lo] : null;
  let k = lo - 1;
  while (k >= 0 && edges[k] >= t) k--;
  return k >= 0 ? edges[k] : null;
}
function rkf78(sys, t1, opts) {
  const s = cloneSystem(sys);
  s.off = offSet(opts.off);
  const tol = opts.tol ?? 1e-12, rel = opts.relativity === 'eih' ? 'eih' : !!opts.relativity;
  const forces = opts.forces?.length ? opts.forces : null;
  if (rel === 'eih') s.eihSrc = s.gm.map((g, k) => (k < s.nMassive && g > 0 && g >= (opts.eihMinGM ?? 0) ? k : -1)).filter((k) => k >= 0);
  const N = s.x.length;
  const scratch = { kx: Array.from({ length: 13 }, () => new Float64Array(N)), kv: Array.from({ length: 13 }, () => new Float64Array(N)),
                    xs: new Float64Array(N), vs: new Float64Array(N) };
  // absolute floors so a body near the origin doesn't force tiny steps
  let xs = 0, vs = 0;
  for (let q = 0; q < N; q++) { xs = Math.max(xs, Math.abs(s.x[q])); vs = Math.max(vs, Math.abs(s.v[q])); }
  scratch.xScale = 1e-3 * xs; scratch.vScale = 1e-3 * vs;
  const dir = Math.sign(t1 - s.t) || 1;
  let h = dir * Math.abs(opts.fixed ?? opts.h0 ?? Math.min(Math.abs(t1 - s.t) || 1, 1));
  if (opts.maxStep && !opts.fixed) h = dir * Math.min(Math.abs(h), typeof opts.maxStep === 'function' ? opts.maxStep(s) : opts.maxStep);
  let steps = 0, rejected = 0;
  const onStep = opts.onStep;
  const kicks = s.thrust?.length && !s.off?.thrust ? s.thrustEdges : null, pushes = s.push?.length && !s.off?.push;
  const edges = pushes && s.pushEdges.length ? Float64Array.from([...(kicks || []), ...s.pushEdges].sort((p, q) => p - q)) : kicks;
  let kickedAt = dir < 0 ? null : s.t;   // a kick at the start is already in the state going forward
  while (dir * (t1 - s.t) > 0) {
    if (pushes && !opts.fixed) h = dir * Math.min(Math.abs(h), pushMaxStep(s));
    let land = null;   // the exact time a clamped step lands on (t1 or an edge)
    if (dir * (s.t + h - t1) >= 0) { h = t1 - s.t; land = t1; }
    if (edges) {   // stop at the next thrust edge ahead, so no step straddles a switch
      const e = nextEdge(edges, s.t, dir);
      if (e != null && dir * (s.t + h - e) >= 0) { h = e - s.t; land = e; }
    }
    if (kicks && dir < 0 && kickedAt !== s.t) {   // leaving a kick backward: take it off (onStep sees both sides, engine 0.23.0)
      const k = onStep && kickAt(s, s.t);
      applyKicks(s, s.t, -1); kickedAt = s.t;
      if (k) onStep(s);
    }
    const r = rkf78Step(s, s.x, s.v, h, tol, rel, scratch, s.t, forces, land ?? s.t + h);
    if (r.err <= 1 || opts.fixed) {
      s.x = r.x; s.v = r.v; s.t = land ?? s.t + h; steps++;
      if (kicks && dir > 0) {   // arriving at a kick forward: apply it (onStep sees both sides, engine 0.23.0)
        if (onStep && kickAt(s, s.t)) onStep(s);
        applyKicks(s, s.t, 1);
      }
      if (onStep) onStep(s);
    } else rejected++;
    if (opts.fixed) { h = dir * Math.abs(opts.fixed); continue; }
    const fac = r.err === 0 ? 4 : Math.min(4, Math.max(0.2, 0.9 * Math.pow(r.err, -1 / 8)));
    h *= fac;
    if (opts.maxStep) h = dir * Math.min(Math.abs(h), typeof opts.maxStep === 'function' ? opts.maxStep(s) : opts.maxStep);
    if (steps + rejected > (opts.maxSteps ?? 1e7)) throw new Error('nbody rkf78: too many steps');
  }
  s.stats = { steps, rejected };
  return s;
}

// ---- Wisdom-Holman, democratic heliocentric coordinates
// Universal-variable Kepler drift of (r, v) about GM by dt (any conic).
function stumpff(z) {
  if (z > 1e-6) { const s = Math.sqrt(z); return [(1 - Math.cos(s)) / z, (s - Math.sin(s)) / (s * z)]; }
  if (z < -1e-6) { const s = Math.sqrt(-z); return [(Math.cosh(s) - 1) / -z, (Math.sinh(s) - s) / (s * -z)]; }
  return [1 / 2 - z / 24 + z * z / 720, 1 / 6 - z / 120 + z * z / 5040];
}
export function keplerDrift(gm, r0v, v0v, dt) {
  const r0 = Math.hypot(r0v[0], r0v[1], r0v[2]);
  const vr0 = (r0v[0] * v0v[0] + r0v[1] * v0v[1] + r0v[2] * v0v[2]) / r0;
  const v2 = v0v[0] ** 2 + v0v[1] ** 2 + v0v[2] ** 2;
  const alpha = 2 / r0 - v2 / gm; // 1/a
  const sg = Math.sqrt(gm);
  let chi = alpha > 0 ? sg * dt * alpha : Math.sign(dt) * Math.cbrt(Math.abs(dt)) * Math.sqrt(gm) / Math.cbrt(r0) * 0.5;
  if (!Number.isFinite(chi)) chi = 0;
  let C = 0, S = 0, z = 0;
  for (let it = 0; it < 60; it++) {
    z = alpha * chi * chi;
    [C, S] = stumpff(z);
    const F = r0 * vr0 / sg * chi * chi * C + (1 - alpha * r0) * chi ** 3 * S + r0 * chi - sg * dt;
    const dF = r0 * vr0 / sg * chi * (1 - z * S) + (1 - alpha * r0) * chi * chi * C + r0;
    const d = F / dF;
    chi -= d;
    if (Math.abs(d) < 1e-15 * Math.max(1, Math.abs(chi))) break;
  }
  z = alpha * chi * chi; [C, S] = stumpff(z);
  const f = 1 - chi * chi / r0 * C, g = dt - chi ** 3 / sg * S;
  const r = [0, 1, 2].map((j) => f * r0v[j] + g * v0v[j]);
  const rn = Math.hypot(r[0], r[1], r[2]);
  const fd = sg / (rn * r0) * (alpha * chi ** 3 * S - chi), gd = 1 - chi * chi / rn * C;
  return { pos: r, vel: [0, 1, 2].map((j) => fd * r0v[j] + gd * v0v[j]) };
}

function wh(sys, t1, opts) {
  const off = offSet(opts.off);
  if (opts.relativity === 'eih' || opts.forces?.length || (sys.figures?.length && !off?.figure) || (sys.tides?.length && !off?.tides)
      || (!off?.zonal && sys.zonal?.some((z) => !z.pole)) || (sys.srp?.length && !off?.srp) || (sys.thermal?.length && !off?.thermal) || (sys.thrust?.length && !off?.thrust) || (sys.push?.length && !off?.push))
    throw new Error("nbody wh: relativity 'eih', forces, figure, tides, srp, thermal, thrust, push and a moving zonal pole need rkf78");
  const s = cloneSystem(sys);
  s.off = off;
  const n = s.gm.length, nM = s.nMassive, g0 = s.gm[0];
  const span = t1 - s.t;
  if (!span) return s;
  const nSteps = Math.max(1, Math.ceil(Math.abs(span) / Math.abs(opts.step ?? 1)));
  const h = span / nSteps;
  // the map works about the centre of mass: take it out here, put it back at the end
  const com = centreOfMass(s);
  let Mtot = 0;
  for (let k = 0; k < nM; k++) Mtot += s.gm[k];
  // democratic heliocentric: positions relative to the star, velocities about the centre of mass
  const Q = new Float64Array(3 * n), P = new Float64Array(3 * n);
  for (let k = 1; k < n; k++) for (let j = 0; j < 3; j++) { Q[3 * k + j] = s.x[3 * k + j] - s.x[j]; P[3 * k + j] = s.v[3 * k + j] - com.vel[j]; }
  const acc = new Float64Array(3 * n);
  const interaction = (dt) => {
    // kicks from the bodies' mutual pulls (not the star's)
    acc.fill(0);
    for (let i = 1; i < nM; i++) for (let k = i + 1; k < n; k++) {
      const dx = Q[3 * k] - Q[3 * i], dy = Q[3 * k + 1] - Q[3 * i + 1], dz = Q[3 * k + 2] - Q[3 * i + 2];
      const r2 = dx * dx + dy * dy + dz * dz, ir3 = 1 / (r2 * Math.sqrt(r2));
      acc[3 * k] -= s.gm[i] * dx * ir3; acc[3 * k + 1] -= s.gm[i] * dy * ir3; acc[3 * k + 2] -= s.gm[i] * dz * ir3;
      if (k < nM) { acc[3 * i] += s.gm[k] * dx * ir3; acc[3 * i + 1] += s.gm[k] * dy * ir3; acc[3 * i + 2] += s.gm[k] * dz * ir3; }
    }
    if (opts.relativity) {
      // the star's 1PN term as a kick, with velocities relative to the star
      // (its velocity about the centre of mass is -sum(GM_k P_k) / GM_star;
      // the reaction on the star is implicit: its velocity follows from P)
      const c2 = s.c * s.c, vs = [0, 0, 0];
      for (let k = 1; k < nM; k++) for (let j = 0; j < 3; j++) vs[j] -= s.gm[k] * P[3 * k + j] / g0;
      for (let k = 1; k < n; k++) {
        const rx = Q[3 * k], ry = Q[3 * k + 1], rz = Q[3 * k + 2], ux = P[3 * k] - vs[0], uy = P[3 * k + 1] - vs[1], uz = P[3 * k + 2] - vs[2];
        const r2 = rx * rx + ry * ry + rz * rz, r = Math.sqrt(r2), u2 = ux * ux + uy * uy + uz * uz, ru = rx * ux + ry * uy + rz * uz;
        const f = g0 / (c2 * r2 * r), A = 4 * g0 / r - u2, B = 4 * ru;
        acc[3 * k] += f * (A * rx + B * ux); acc[3 * k + 1] += f * (A * ry + B * uy); acc[3 * k + 2] += f * (A * rz + B * uz);
      }
    }
    if (s.zonal?.length && !off?.zonal) zonalAccelerations(s, Q, acc, true); // Q[0..2] = 0: the star at the origin
    if (s.rings?.length && !off?.rings) ringAccelerations(s, Q, acc, true);
    for (let q = 3; q < 3 * n; q++) P[q] += dt * acc[q];
  };
  const jump = (dt) => {
    // the star's motion: every position drifts by the bodies' total momentum / star mass
    const ps = [0, 0, 0];
    for (let k = 1; k < nM; k++) for (let j = 0; j < 3; j++) ps[j] += s.gm[k] * P[3 * k + j];
    for (let k = 1; k < n; k++) for (let j = 0; j < 3; j++) Q[3 * k + j] += dt * ps[j] / g0;
  };
  const kepler = (dt) => {
    for (let k = 1; k < n; k++) {
      const r = [Q[3 * k], Q[3 * k + 1], Q[3 * k + 2]], v = [P[3 * k], P[3 * k + 1], P[3 * k + 2]];
      const d = keplerDrift(g0, r, v, dt);
      for (let j = 0; j < 3; j++) { Q[3 * k + j] = d.pos[j]; P[3 * k + j] = d.vel[j]; }
    }
  };
  for (let st = 0; st < nSteps; st++) {
    jump(h / 2); interaction(h / 2); kepler(h); interaction(h / 2); jump(h / 2);
  }
  // back: the star from the centre-of-mass condition (sum GM x = 0 and
  // sum GM v = 0 about it), then the centre of mass moved on by span
  const sx = [0, 0, 0], sv = [0, 0, 0];
  for (let k = 1; k < nM; k++) for (let j = 0; j < 3; j++) { sx[j] -= s.gm[k] * Q[3 * k + j]; sv[j] -= s.gm[k] * P[3 * k + j]; }
  const R = com.pos.map((q, j) => q + com.vel[j] * span);
  for (let j = 0; j < 3; j++) { s.x[j] = sx[j] / Mtot + R[j]; s.v[j] = sv[j] / g0 + com.vel[j]; }
  for (let k = 1; k < n; k++) for (let j = 0; j < 3; j++) { s.x[3 * k + j] = Q[3 * k + j] + s.x[j]; s.v[3 * k + j] = P[3 * k + j] + com.vel[j]; }
  s.t = t1;
  s.stats = { steps: nSteps };
  return s;
}

// Terms a run leaves out: opts.off, e.g. ['figure', 'tides'] or {tides: true}.
const TERMS = ['zonal', 'rings', 'figure', 'tides', 'srp', 'thermal', 'drag', 'thrust', 'push'];
function offSet(off) {
  if (!off) return null;
  const o = Array.isArray(off) ? Object.fromEntries(off.map((q) => [q, true])) : { ...off };
  for (const q of Object.keys(o)) if (!TERMS.includes(q)) throw new Error('nbody: off takes ' + TERMS.join(', ') + ', not ' + q);
  return o;
}

// Normalised to unnormalised coefficients: C_nm = unnormalise(n, m) Cbar_nm
// (Kaula's normalisation; gravity models such as Mars's are often given
// normalised): sqrt((2 - delta_m0)(2n + 1)(n - m)! / (n + m)!).
export function unnormalise(n, m) {
  let f = (m === 0 ? 1 : 2) * (2 * n + 1);
  for (let k = n - m + 1; k <= n + m; k++) f /= k;
  return Math.sqrt(f);
}

// Integrate a system to t1 (forward or backward). opts:
//   method: 'rkf78' (default; tol, h0, maxStep, onStep) or 'wh' (step);
//   maxStep may be a function of the current state, maxStep(s) (e.g. a
//   step tied to a particle's angular rate, so onStep's states are close
//   enough to interpolate);
//   relativity: true for the star's 1PN term, 'eih' for every body's (rkf78;
//   eihMinGM: the least GM that is a 1PN source);
//   forces: [f(t, x, v, out, sys)] extra accelerations added to out (rkf78);
//   off: terms the system carries but this run leaves out ('zonal', 'rings',
//   'figure', 'tides', 'srp', 'thermal', 'drag' (of sunlight), 'thrust', 'push'), e.g. to see what each one does.
export function integrate(sys, t1, opts = {}) {
  const m = opts.method || 'rkf78';
  if (m === 'rkf78') return rkf78(sys, t1, opts);
  if (m === 'wh') return wh(sys, t1, opts);
  throw new Error('nbody: unknown method ' + m);
}
