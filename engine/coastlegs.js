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
//     "thermal": {"absorptance": 1, "emitFront": 1, "emitBack": 0, "k": [0, 0, 0],
//                 "own": [{"t": "2006-01-19T19:00:00Z", "accMs2": [-1.23e-9, 0, 0]}]},
//     "thrust": {"frame": "rtn",
//                "arcs": [{"tRef": "...Z", "on": [["...Z", "...Z"], ...], "thrustMn": [c0, c1, ...],
//                          "alphaDeg": [...], "betaDeg": [...]}, ...],          // laws (the physics)
//                "kicks": [{"t": "...Z", "dvMs": [dR, dT, dN], "kind": "chemical"}, ...],
//                "rows": [[from, to, dvR, dvT, dvN], ...],                      // or per-row pushes (the detector's)
//                "source": "derived", "tool": "tools/thrust_model.py", "commit": "...", "isp": 4300},
//     "smallBodies": ["vesta", "ceres"]           // asteroids whose gravity pulls on the craft (engine 0.32.0)
//   }
// Mass and area are linear between points and held beyond the ends; two
// points at the same time are a step (a module jettisoned). `kind` is
// `known` (published) or `calculated` (ours: from burns and an Isp).
// srp is the cannonball area form, beta = cr A(t) / m(t) x L / (4 pi c
// GM_sun); thermal is nbody.js's plate and RTN form (its `own`, the craft's own
// heat, turns it on for the whole flight), off unless a leg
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
// Planets: the barycentres the app draws (close up, engine 0.28.0, taken apart into centre, moons, and J2: closeBodies), from the planet fixes
// (planetfixes.js planetBarycentreAt; engine 0.26.0), within a few km of
// Horizons around every encounter (mission waypoints) and 1e-5 of their
// distance from the Sun elsewhere. Until 0.25.0 they were the analytic
// elements, 15,500 km off for Venus and 1.6 million for Jupiter: Parker
// coasting through its Venus flybys missed by 13,500-197,000 km, by 4-18 km
// with Horizons' Venus. A coast is solved only when the chunks for its
// dates are loaded (planetFixChunksFor; the v2 loader fetches them with the
// path), so every device draws the same path. Earth and the Moon apart
// (engine 0.23.0): Earth = EMB - mu m and the Moon = EMB + (1 - mu) m, with
// m the Moon's geocentric position from lunar.js (Meeus ch. 47, ~15 km) and
// mu = GM_Moon / (GM_Earth + GM_Moon). One point at the barycentre can't
// follow a craft in Earth's well, even at Horizons' own barycentre
// (docs/fit-reports/earth-moon-coasts.md). The planets are tabulated once
// per leg every PLANET_TABLE_DAYS and read by 6-point Lagrange
// interpolation, the Moon every MOON_TABLE_DAYS by 4, which makes the
// integration ~10 times cheaper than solving Kepler's equation for eight
// planets at every stage. Near a body (inside the sphere where its pull
// passes 1% of the Sun's, the Moon's included) steps are capped by the
// craft's turn about that body too, and the samples on either side are read
// by a cubic Hermite instead of arcs about the Sun (`near`, per sample).
//
// Time: the integration runs in TT (UTC + ttMinusUtcSeconds), so a leg
// that spans a leap second keeps its timing; samples are stored in the
// engine's UTC days.

import { getRaw, clearCaches, registerCache } from './registry.js';
import { AU_KM, GM_SUN_AU3_DAY2 } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { makeSystem, integrate, keplerDrift, accelerations, makeFigure, addFigurePull } from './nbody.js';
import { GRAVITY_FIELDS } from './gravityfields.js';
import { PLANET_PERTURBERS, missionSmallBodyState, smallBodyFixesEpoch, smallBodyPending } from './smallbodyfixes.js';
import { stateVectorToElements, computeSatelliteOffsetAnalytic } from './kepler.js';
import { BODY_ROTATION, eqToEcl } from './axes.js';
import { ttMinusUtcSeconds, planetBarycentreAt, planetFixesEpoch, MOON_GM } from './planetfixes.js';
import { moonGeocentricKm } from './lunar.js';
import { GM_MOON_KM3_S2, OUTER_MOONS, CHARON_ELEMENTS, SMALL_BODIES } from './bodies.js';
import { GM_EARTH_KM3_S2, GM_SUN_KM3_S2, GM_SYSTEM_KM3_S2, SEC_PER_DAY } from './constants.js';

export const COAST_TOL = 1e-12;       // rkf78 relative tolerance (1e-11: up to 67 km off near Venus passes; 1e-12: 32 km, +8% time)
export const COAST_DTHETA = 0.05;     // rad turned about the Sun per sample (read by coastSample)
export const PLANET_TABLE_DAYS = 0.5;  // days (1 until 0.27.0: Mercury near perihelion was off enough to turn a 160 km flyby by 1.8 m/s)
export const COAST_MAX_STEP = 4;      // days, whatever the angular rate
const SWITCH_DT = 1e-6;               // days (0.09 s) to either side of a switch, to read the push before and after it
export const MOON_TABLE_DAYS = 0.25;  // the Moon's table step (4-point Lagrange: ~0.1 km)
const KM3S2 = SEC_PER_DAY * SEC_PER_DAY / (AU_KM * AU_KM * AU_KM);
const MU_MOON = GM_MOON_KM3_S2 / (GM_EARTH_KM3_S2 + GM_MOON_KM3_S2);
// Pluto pulls on a craft too (engine 0.28.0: New Horizons, 12,500 km above it); the small bodies' list leaves it out
const COAST_PLANETS = [...PLANET_PERTURBERS, ['Pluto', GM_SYSTEM_KM3_S2.Pluto * KM3S2]];
const EARTH_K = COAST_PLANETS.findIndex((q) => q[0] === 'Earth');
// The coast's bodies: the planets with Earth and the Moon apart (name, GM in AU^3/day^2).
export const COAST_BODIES = [...COAST_PLANETS.map(([n, gm]) => (n === 'Earth' ? [n, GM_EARTH_KM3_S2 * KM3S2] : [n, gm])),
  ['Moon', GM_MOON_KM3_S2 * KM3S2]];
// radius of the sphere where each body's pull is 1% of the Sun's, over the craft's distance from the Sun
const nearK = (gm) => 10 * Math.sqrt(gm / (GM_SUN_KM3_S2 * KM3S2));
const NEAR_K = COAST_BODIES.map(([, gm]) => nearK(gm));
// Close up, a planet is not a point at its system's barycentre (engine 0.28.0). Its moons, and its flattening J2,
// push a craft at distance d by up to (3 S + 1.5 J2 GM R^2) / d^4 more, S the sum of moon GM x orbit radius^2. Where
// that passes CLOSE_ACC (the size at which planet_encounters.py calls a pass an encounter) the planet is taken
// apart: its centre, its moons, its J2 about its pole. By mass and shape alone, no distance is typed in:
// Jupiter 19 million km, Saturn 15, Uranus 4.4, Neptune 5.2, Earth 0.4 (J2; the Moon is always apart), Pluto 0.5.
// Venus, Earth, and Mars pull with their gravity field to degree 8 there (engine 0.40.0, gravityfields.js), turning
// with the planet about a pole that drifts: the lumps past J2 moved Psyche 940 km in 180 days after Mars.
// The change is phased in over the next half radius, so the integrator meets no step.
// Why it matters though the miss during a pass is small: the push stays with the craft. New Horizons, 2.3 million km
// from Jupiter in 2007, left it 0.1-0.2 m/s wrong with one point: under 600 km then, 27,000 by Pluto.
// The moons are the engine's own models (as in planetCentreOffset), so a path never depends on what a view loaded.
export const CLOSE_ACC = 1e-9;   // m/s^2
// J2 and its radius (km): JPL satellite solutions MAR099, JUP365, SAT441, URA184, NEP098 (file headers, sources/naif);
// Earth DE440; Mercury and Venus NSSDCA planetary fact sheets.
const J2_KM = { Mercury: [5.03e-5, 2440.5], Venus: [4.458e-6, 6051.8], Earth: [1.08262539e-3, 6378.1366],
  Mars: [1.956608633534895e-3, 3396.0], Jupiter: [1.46965063e-2, 71492], Saturn: [1.629061510215236e-2, 60330],
  Uranus: [3.508966976546036e-3, 25559], Neptune: [3.536205996177839e-3, 24764] };
const D2R = Math.PI / 180;
const poleOf = ([ra, dec]) => eqToEcl([Math.cos(dec * D2R) * Math.cos(ra * D2R), Math.cos(dec * D2R) * Math.sin(ra * D2R), Math.sin(dec * D2R)]);
const ECL_FROM_EQ = [0, 1, 2].map((r) => [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((e) => eqToEcl(e)[r]));
const closeReach = (q) => (q / (CLOSE_ACC / 1000)) ** 0.25 / AU_KM;   // q: 3 S + 1.5 J2 GM R^2, km^5/s^2
// Asteroids that pull (engine 0.32.0): the flight names them in physical.smallBodies (Dawn: vesta, ceres), and
// SMALL_BODIES gives each a `gravity` {gmKm3s2, j2, radiusKm, poleRaDecDeg}. They stand in the table after the
// planets and the Moon, at the drawn position (their fixes, smallbodyfixes.js), and pull like a planet: a point,
// and J2 inside the radius the rule above gives (Vesta 19,000 km, Ceres 27,000). The lumps past J2 are left out:
// up to 4% of Vesta's pull and 0.3% of Ceres's at the surface, falling with distance.
const _pulls = {};
export function smallBodyPull(key) {
  if (_pulls[key]) return _pulls[key];
  const g = SMALL_BODIES[key] && SMALL_BODIES[key].gravity;
  if (!g || !(g.gmKm3s2 > 0)) throw new Error('coast legs: ' + key + ' has no gravity in SMALL_BODIES');
  const flat = g.j2 > 0;
  return (_pulls[key] = { name: key, gm: g.gmKm3s2 * KM3S2, reach: flat ? closeReach(1.5 * g.j2 * g.gmKm3s2 * g.radiusKm ** 2) : 0, moons: [],
    j2: flat ? 1.5 * g.j2 * (g.radiusKm / AU_KM) ** 2 : 0, R: g.radiusKm / AU_KM, pole: flat ? poleOf(g.poleRaDecDeg) : [0, 0, 1] });
}
let _close = null;   // built at first use: the modules it reads import each other, so at load time they may not be ready
export const closeBodies = () => (_close ||= COAST_PLANETS.map(([name, gm], k) => {
  const list = name === 'Pluto' ? [[CHARON_ELEMENTS, 106.1]] : (OUTER_MOONS[name] || []).filter((m) => MOON_GM[m.name]).map((m) => [m.elements, MOON_GM[m.name]]);
  const [J2, R] = J2_KM[name] || [0, 0], rot = BODY_ROTATION[name];
  const gmKm = name === 'Earth' ? GM_EARTH_KM3_S2 : gm / KM3S2;
  const S = list.reduce((s, [el, g]) => s + g * el.aKm * el.aKm, 0), q = 3 * S + 1.5 * J2 * gmKm * R * R;
  const reach = closeReach(q), F = GRAVITY_FIELDS[name];
  const field = F ? makeFigure({ R: F.R / AU_KM, J2: J2 * (R / F.R) ** 2, terms: F.terms, frame: ECL_FROM_EQ,
    rotation: { ra: [rot.ra, rot.raT || 0], dec: [rot.dec, rot.decT || 0], W: [rot.W0, rot.Wdot] } }) : null;
  return { name, k, gm: gmKm * KM3S2, reach, moons: list.map(([el, g]) => ({ el, gm: g * KM3S2, mu: g / gmKm })),
    j2: field ? 0 : 1.5 * J2 * (R / AU_KM) ** 2, field, R: field ? field.R : R / AU_KM,
    pole: poleOf([rot.ra, rot.dec]) };
}).filter((b) => b.reach > 0));
const MASS_KINDS = ['known', 'calculated'];
const TERM_DEFAULTS = { planets: true, moon: true, relativity: true, thermal: false };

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
  const f = { ...TERM_DEFAULTS, srp: !!(raw.physical && raw.physical.srp), thermal: !!(raw.physical && raw.physical.thermal && raw.physical.thermal.own), ...(leg.forces || {}) };
  const phys = raw.physical || {};
  if (!('thrust' in f)) f.thrust = !!phys.thrust;
  for (const k of Object.keys(f)) if (!['planets', 'moon', 'relativity', 'srp', 'thermal', 'thrust'].includes(k)) throw new Error('coast legs: unknown force ' + k);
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
    // ({byR, scale: [{t, k}]}: the scale by time likewise, engine 0.27.0)
    const law = (q, field, what) => (Array.isArray(q) ? schedule(q, field, what) : q && q.scale ? { ...q, scale: schedule(q.scale, 'k', what + '.scale') } : q);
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
    // the craft's own heat: [{t, accMs2: [R, T, N]}], each held to the next -> AU/day^2 at TT (engine 0.29.0)
    if (t.own) {
      if (!Array.isArray(t.own) || !t.own.length || t.own.some((q) => typeof q.t !== 'string' || !Array.isArray(q.accMs2) || q.accMs2.length !== 3))
        throw new Error('coast legs: physical.thermal.own points are {t, accMs2: [R, T, N]}');
      thermal.own = t.own.map((q) => [toTT(utcDays(q.t)), q.accMs2.map((a) => a * SEC_PER_DAY * SEC_PER_DAY / (AU_KM * 1000))]);
    }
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
  const bodies = f.planets ? phys.smallBodies || [] : [];
  if (!Array.isArray(bodies)) throw new Error('coast legs: physical.smallBodies is a list of small-body keys');
  bodies.forEach(smallBodyPull);   // each needs its gravity
  return { planets: !!f.planets, moon: !!f.moon, relativity: !!f.relativity, bodies, srp, thermal, thrust };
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

// The bodies' positions (COAST_BODIES: the planets with Earth and the Moon
// apart) every PLANET_TABLE_DAYS over [ta, tb] (TT days), the Moon's
// geocentric offset every MOON_TABLE_DAYS, and their pull on a craft at
// x[q..q+2] from it (heliocentric: direct term minus the body's pull on the
// Sun). The planets are the drawn ones (planetBarycentreAt).
// moon false: Earth and the Moon as one point at the barycentre (before 0.23.0; for comparisons).
// bodies: small-body keys that pull too (engine 0.32.0), tabulated with the planets' step from where the app draws them.
export function planetTable(ta, tb, step = PLANET_TABLE_DAYS, moon = true, bodies = []) {
  const t0 = Math.floor(Math.min(ta, tb) / step) * step - 2 * step;
  const n = Math.ceil((Math.max(ta, tb) + 2 * step - t0) / step) + 1;
  const np = COAST_PLANETS.length, X = new Float64Array(n * np * 3);
  for (let i = 0; i < n; i++) for (let k = 0; k < np; k++) X.set(planetBarycentreAt(COAST_PLANETS[k][0], t0 + i * step), (i * np + k) * 3);
  const ms = MOON_TABLE_DAYS, m0 = Math.floor(Math.min(ta, tb) / ms) * ms - 2 * ms;
  const mn = Math.ceil((Math.max(ta, tb) + 2 * ms - m0) / ms) + 1, M = new Float64Array(mn * 3);
  for (let i = 0; i < mn; i++) { const g = moonGeocentricKm(m0 + i * ms); for (let j = 0; j < 3; j++) M[i * 3 + j] = g[j] / AU_KM; }
  const nc = COAST_BODIES.length, small = bodies.map((key, q) => {
    if (smallBodyPending(key)) throw new Error('coast legs: the positions of ' + key + ' are not loaded');
    const p = smallBodyPull(key), S = new Float64Array(n * 3);
    for (let i = 0; i < n; i++) S.set(missionSmallBodyState(key, toUTC(t0 + i * step)).pos, i * 3);
    return { ...p, k: nc + q, X: S };
  });
  return { t0, step, n, np, X, m0, ms, mn, M, moon, small, gms: [...COAST_BODIES.map((q) => q[1]), ...small.map((q) => q.gm)],
    nears: [...NEAR_K, ...small.map((q) => nearK(q.gm))] };
}
// 6-point Lagrange weights at s, nodes 0..5 (half-day nodes; one a day left Mercury up to a few km off near perihelion)
const lag6 = (s) => {
  const a = s, b = s - 1, c = s - 2, d = s - 3, e = s - 4, f = s - 5;
  return [-b * c * d * e * f / 120, a * c * d * e * f / 24, -a * b * d * e * f / 12, a * b * c * e * f / 12, -a * b * c * d * f / 24, a * b * c * d * e / 120];
};
const lagW = (s) => [-(s - 1) * (s - 2) * (s - 3) / 6, s * (s - 2) * (s - 3) / 2, -s * (s - 1) * (s - 3) / 2, s * (s - 1) * (s - 2) / 6];
// Every coast body's position at t (TT days), AU, into out (COAST_BODIES order, then the table's small bodies; 3 per body).
export function tableBodies(tab, t, out = new Float64Array(tab.gms.length * 3)) {
  const { t0, step, n, np, X, m0, ms, mn, M, moon } = tab;
  let i = Math.max(0, Math.min(n - 6, Math.floor((t - t0) / step) - 2));   // nodes i..i+5 around t
  const w = lag6((t - t0) / step - i), d = np * 3;
  for (let k = 0; k < np; k++) {
    const b = (i * np + k) * 3;
    for (let j = 0; j < 3; j++) out[k * 3 + j] = w[0] * X[b + j] + w[1] * X[b + j + d] + w[2] * X[b + j + 2 * d] + w[3] * X[b + j + 3 * d]
      + w[4] * X[b + j + 4 * d] + w[5] * X[b + j + 5 * d];
  }
  for (const q of tab.small) for (let j = 0; j < 3; j++) {
    let s = 0;
    for (let m = 0; m < 6; m++) s += w[m] * q.X[(i + m) * 3 + j];
    out[q.k * 3 + j] = s;
  }
  if (!moon) { for (let j = 0; j < 3; j++) out[np * 3 + j] = out[EARTH_K * 3 + j]; return out; }
  i = Math.max(0, Math.min(mn - 4, Math.floor((t - m0) / ms) - 1));
  const u = lagW((t - m0) / ms - i), e = EARTH_K * 3, mo = np * 3;
  for (let j = 0; j < 3; j++) {
    const g = u[0] * M[i * 3 + j] + u[1] * M[i * 3 + 3 + j] + u[2] * M[i * 3 + 6 + j] + u[3] * M[i * 3 + 9 + j];
    const emb = out[e + j];
    out[e + j] = emb - MU_MOON * g; out[mo + j] = emb + (1 - MU_MOON) * g;
  }
  return out;
}
function tablePull(tab, t, x, out, q, buf) {
  tableBodies(tab, t, buf);
  const nb = tab.gms.length;
  for (let k = 0; k < nb; k++) {
    if (!tab.moon && k === tab.np) continue;   // the Moon is in Earth's point
    const gm = !tab.moon && k === EARTH_K ? COAST_PLANETS[EARTH_K][1] : tab.gms[k], px = buf[k * 3], py = buf[k * 3 + 1], pz = buf[k * 3 + 2];
    const dx = px - x[q], dy = py - x[q + 1], dz = pz - x[q + 2];
    const d3 = (dx * dx + dy * dy + dz * dz) ** 1.5, p3 = (px * px + py * py + pz * pz) ** 1.5;
    out[q] += gm * (dx / d3 - px / p3); out[q + 1] += gm * (dy / d3 - py / p3); out[q + 2] += gm * (dz / d3 - pz / p3);
  }
  if (tab.close !== false) {
    for (const c of closeBodies()) closePull(c, t, x, out, q, buf);
    for (const c of tab.small) if (c.reach) closePull(c, t, x, out, q, buf);
  }
}
// What a planet taken apart adds to its point: centre and moons less the barycentre's pull, and J2.
function closePull(c, t, x, out, q, buf) {
  const b = c.k * 3, r = [x[q] - buf[b], x[q + 1] - buf[b + 1], x[q + 2] - buf[b + 2]];   // the craft from the barycentre
  const u = (Math.hypot(r[0], r[1], r[2]) / c.reach - 1) * 2;
  if (u >= 1) return;
  const w = u <= 0 ? 1 : 1 - u * u * u * (10 - 15 * u + 6 * u * u), a = [0, 0, 0];
  const add = (gm, d) => { const g = gm / (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) ** 1.5; for (let j = 0; j < 3; j++) a[j] -= g * d[j]; };
  let d = r, left = c.gm;
  if (c.moons.length) {
    const ut = t - ttMinusUtcSeconds(t) / 86400, at = c.moons.map((m) => computeSatelliteOffsetAnalytic(m.el, ut).posAU), o = [0, 0, 0];
    c.moons.forEach((m, i) => { for (let j = 0; j < 3; j++) o[j] -= m.mu * at[i][j]; });   // the centre from the barycentre
    d = [r[0] - o[0], r[1] - o[1], r[2] - o[2]];
    c.moons.forEach((m, i) => { add(m.gm, [d[0] - at[i][0], d[1] - at[i][1], d[2] - at[i][2]]); left -= m.gm; });
    add(left, d); add(-c.gm, r);
  }
  // The shape's terms hold outside the planet only: inside they grow without limit toward the centre, and the
  // integrator with them (JUICE's trial arc fell to Earth's centre in steps of 1e-56 s). Below the radius R they are
  // the pull straight above, at R, less in proportion to the depth, as in a solid ball; degree 2 is exactly so.
  const n = Math.hypot(d[0], d[1], d[2]), s = n < c.R ? Math.max(n / c.R, 1e-9) : 1;
  if (s < 1) { d = d.map((q) => q / s); left *= s; }
  if (c.field) addFigurePull(c.field, t, d, left, a);
  if (c.j2) {
    const n2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2], z = d[0] * c.pole[0] + d[1] * c.pole[1] + d[2] * c.pole[2], g = c.j2 * left / n2 ** 2.5;
    for (let j = 0; j < 3; j++) a[j] += g * ((5 * z * z / n2 - 1) * d[j] - 2 * z * c.pole[j]);
  }
  for (let j = 0; j < 3; j++) out[q + j] += w * a[j];
}
// Which body the craft at r (heliocentric, AU) is near (inside its 1% sphere), or -1; the nearest by r / radius.
function nearBody(bodies, r, nears) {
  const R = Math.hypot(r[0], r[1], r[2]);
  let best = -1, q = 1;
  for (let k = 0; k < nears.length; k++) {
    const d = Math.hypot(r[0] - bodies[k * 3], r[1] - bodies[k * 3 + 1], r[2] - bodies[k * 3 + 2]) / (nears[k] * R);
    if (d < q) { q = d; best = k; }
  }
  return best;
}

// Integrate a craft from (t0, pos, vel) to t1 (TT days since J2000;
// heliocentric ecliptic J2000, AU and AU/day). Returns {ts, P, V, A, B, near} in
// time order (A and B: the push after and before each sample, coastSample; samples at every accepted step, the turn between samples
// capped at dTheta about the Sun, and about a body the craft is near; near[k]
// is that body's index in COAST_BODIES, past its end a small body in the order of `bodies`, or -1) and stats.
// off: terms left out, as nbody.js integrate's (['drag'] to compare with a program that has no drag of sunlight).
// Exported for the tools' checks against Horizons.
export function integrateCoast({ t0, pos, vel, t1, planets = true, relativity = true, srp = null, thermal = null, thrust = null,
  tol = COAST_TOL, dTheta = COAST_DTHETA, maxStepDays = COAST_MAX_STEP, table = null, moon = true, bodies = [], off = null }) {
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
  if (off) sys0.off = Object.fromEntries(off.map((q) => [q, true]));   // integrate() checks the names
  const tab = planets ? table || planetTable(t0, t1, PLANET_TABLE_DAYS, moon, bodies) : null;
  if (tab && bodies.join() !== tab.small.map((q) => q.name).join()) throw new Error('coast legs: the table was made for other small bodies than ' + bodies.join());
  const buf = new Float64Array((tab ? tab.gms.length : 0) * 3), bA = new Float64Array(buf.length), bB = new Float64Array(buf.length);
  const forces = planets ? [(t, x, v, out) => tablePull(tab, t, x, out, 3, buf)] : [];
  const rel = (s) => [s.x[3] - s.x[0], s.x[4] - s.x[1], s.x[5] - s.x[2]];
  const relV = (s) => [s.v[3] - s.v[0], s.v[4] - s.v[1], s.v[5] - s.v[2]];
  const rate = (r, u) => {   // angular rate, rad/day
    const hx = r[1] * u[2] - r[2] * u[1], hy = r[2] * u[0] - r[0] * u[2], hz = r[0] * u[1] - r[1] * u[0];
    return Math.hypot(hx, hy, hz) / (r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);
  };
  // the body the craft is near at state s (-1 if none), and its angular rate about it
  const DT = 1e-3;
  const nearOf = (s) => {
    if (!tab) return { k: -1, w: 0 };
    const r = rel(s);
    tableBodies(tab, s.t, buf);
    const k = nearBody(buf, r, tab.nears);
    if (k < 0) return { k, w: 0 };
    tableBodies(tab, s.t - DT, bA); tableBodies(tab, s.t + DT, bB);
    // speed over distance about the body (not the turn alone: an escape is near radial)
    const u = relV(s), j = k * 3;
    const d = Math.hypot(r[0] - buf[j], r[1] - buf[j + 1], r[2] - buf[j + 2]);
    return { k, w: Math.hypot(...[0, 1, 2].map((c) => u[c] - (bB[j + c] - bA[j + c]) / (2 * DT))) / d };
  };
  // the craft's acceleration less the Sun's point-mass pull (planets, 1PN, light and its drag, thrust) at a sample:
  // coastSample adds it to the arcs about the Sun. Where the push changes at once (a thrust switch, a step in mass or
  // area), side -1 reads it just before and 1 just after
  const acc = new Float64Array(6), gmS = GM_SUN_AU3_DAY2;
  const pert = (q, side = 0) => {
    accelerations(q, q.x, q.v, acc, relativity, q.t + side * SWITCH_DT);
    for (const f of forces) f(q.t, q.x, q.v, acc, q);
    const r = rel(q), r3 = Math.hypot(r[0], r[1], r[2]) ** 3;
    return [0, 1, 2].map((j) => acc[3 + j] - acc[j] + gmS * r[j] / r3);
  };
  const n0 = nearOf({ t: t0, x: [0, 0, 0, ...pos], v: [0, 0, 0, ...vel] });
  const ts = [t0], P = [pos.slice()], V = [vel.slice()], near = [n0.k], A = [], B = [];
  let lastNear = n0;
  const maxStep = (s) => {
    const w = Math.max(rate(rel(s), relV(s)), lastNear.w);
    return Math.min(maxStepDays, dTheta / Math.max(w, 1e-12));
  };
  // stop at every point of a mass or area schedule inside the leg (a step,
  // a jettison, or a change of slope), so no step straddles one
  const stops = new Set();
  const plateLaws = (srp && srp.plates || []).flatMap((pl) => [pl.areaM2, pl.tiltDeg]);
  for (const q of [srp && srp.areaM2, srp && srp.areaM2 && srp.areaM2.scale, srp && srp.massKg, thermal && thermal.areaM2, thermal && thermal.massKg, ...plateLaws])
    if (Array.isArray(q)) for (const p of q) if ((p[0] - t0) * (t1 - p[0]) > 0) stops.add(p[0]);
  // ... and where the craft's own heat steps
  if (thermal && Array.isArray(thermal.own) && Array.isArray(thermal.own[0])) for (const p of thermal.own) if ((p[0] - t0) * (t1 - p[0]) > 0) stops.add(p[0]);
  const switches = new Set([...(sys0.thrustEdges || []), ...stops]);
  const addPush = (q) => { const sw = switches.has(q.t), a = pert(q, sw ? 1 : 0); A.push(a); B.push(sw ? pert(q, -1) : a); };
  addPush(sys0);
  const ends = [...stops].sort((a, b) => (t1 > t0 ? a - b : b - a));
  ends.push(t1);
  let s = sys0, steps = 0, rejected = 0;
  for (const te of ends) {
    s = integrate(s, te, { method: 'rkf78', tol, relativity, forces, maxStep, off,
      onStep: (q) => { ts.push(q.t); P.push(rel(q)); V.push(relV(q)); addPush(q); lastNear = nearOf(q); near.push(lastNear.k); } });
    steps += s.stats.steps; rejected += s.stats.rejected;
  }
  if (t1 < t0) { ts.reverse(); P.reverse(); V.reverse(); near.reverse(); A.reverse(); B.reverse(); }
  return { ts, P, V, A, B, near, steps, rejected };
}

const stateOf = (b, what) => {
  if (!b || typeof b !== 'object' || !b.fixedPos || !b.fixedVel)
    throw new Error('coast legs: ' + what + ' needs fixedPos and fixedVel (a fix with velocity)');
  return { pos: b.fixedPos, vel: b.fixedVel };
};

// The solved leg: {tStart, tEnd, ts, P, V (UTC days, AU, AU/day), missKm:
// [forward miss at the end fix, backward miss at the start fix], dvMs,
// steps, ms, forces}. Integrated once per leg and kept while the leg, the
// flight's craft (physical) and the set of planet fixes are the same: not a
// registry cache, since those are cleared whenever any planet, moon or
// info file loads, which changes no coast (engine 0.25.0).
// Kept by the leg itself (engine 0.41.0; by its number before): a planet's
// legs put in place of a placeholder shift the numbers and change no coast.
const _coastLegCache = new WeakMap();
const planetsFor = (raw) => planetFixesEpoch() + ((raw.physical && raw.physical.smallBodies) || []).map((k) => ':' + smallBodyFixesEpoch(k)).join('');
function keptCoast(raw, leg) {
  const hit = _coastLegCache.get(leg);
  return hit && hit.physical === raw.physical && hit.planets === planetsFor(raw) ? hit.solved : null;
}
export function getNbodyLeg(flightKey, legIndex) {
  const raw = getRaw(flightKey), leg = raw.legs[legIndex], kept = keptCoast(raw, leg);
  if (kept) return kept;
  if (!isNbodyLeg(leg)) throw new Error('getNbodyLeg: leg ' + legIndex + ' of "' + flightKey + '" is not an nbody leg');
  const solved = solveCoast(leg, coastForces(raw, leg));
  _coastLegCache.set(leg, { physical: raw.physical, planets: planetsFor(raw), solved });
  return solved;
}

// ---- Coasts solved somewhere else (engine 0.41.0): a craft's coasts take
// seconds on a slow phone, so the app solves them in a worker. With a solver
// set, a coast that isn't solved yet is asked for, and until it is installed
// the craft has no position on it (null, as while its path isn't loaded).
// Without one (tools, checks, a browser that can't) it is solved on the spot.
//
// ask(flightKey, leg, from, to): called again and again until the coast is in
// (from, to: the leg's dates, UTC days); it must not solve anything itself.
let _ask = null;
export function setCoastSolver(ask) { _ask = ask; _awaited.clear(); }

// The solved coast, or null: not yet, and asked for.
export function readyNbodyLeg(flightKey, legIndex) {
  if (!_ask) return getNbodyLeg(flightKey, legIndex);
  const raw = getRaw(flightKey), leg = raw.legs[legIndex], kept = keptCoast(raw, leg);
  if (!kept) _ask(flightKey, leg, utcDays(leg.departDate), utcDays(leg.arrivalDate));
  return kept;
}

// Are all coasts of a flight between two dates solved? Those that aren't are
// asked for. Whatever keeps a result made from more than one position checks
// this first and makes nothing until it is true; when the last coast it waits
// for is in, the flight's caches are cleared, so it is made then.
const _awaited = new Map();   // flight key -> Map(span -> Set of legs)
const _allReady = registerCache({});
export function coastsReady(flightKey, from = -Infinity, to = Infinity) {
  if (!_ask || _allReady[flightKey]) return true;
  const raw = getRaw(flightKey), whole = from === -Infinity && to === Infinity;
  const missing = new Set();
  (raw.legs || []).forEach((leg, i) => {
    if (!isNbodyLeg(leg) || keptCoast(raw, leg)) return;
    if (!whole && (utcDays(leg.arrivalDate) < from || utcDays(leg.departDate) > to)) return;
    missing.add(leg);
    readyNbodyLeg(flightKey, i);
  });
  if (!missing.size) { if (whole) _allReady[flightKey] = true; return true; }
  if (!_awaited.has(flightKey)) _awaited.set(flightKey, new Map());
  _awaited.get(flightKey).set(from + ':' + to, missing);
  return false;
}

// Put in a coast solved elsewhere by solveCoast, from the same leg and craft.
// False if the flight has changed since and the leg isn't its own any more.
export function installNbodyLeg(flightKey, leg, solved) {
  const raw = getRaw(flightKey);
  if (!raw || !raw.legs || !raw.legs.includes(leg)) return false;
  _coastLegCache.set(leg, { physical: raw.physical, planets: planetsFor(raw), solved });
  let done = false;
  const spans = _awaited.get(flightKey) || new Map();
  for (const [span, legs] of spans) if (legs.delete(leg) && !legs.size) { spans.delete(span); done = true; }
  if (done) clearCaches(flightKey);
  return true;
}

// Solve a leg from its own fields and resolved forces (no registry): for
// tools and checks.
export function solveCoast(leg, forces, opts = {}) {
  const t0 = performance.now();
  const a = stateOf(leg.fromBody, 'fromBody'), b = stateOf(leg.toBody, 'toBody');
  const d0 = utcDays(leg.departDate), d1 = utcDays(leg.arrivalDate);
  const T0 = toTT(d0), T1 = toTT(d1);
  const run = { ...forces, ...opts };
  if (run.planets && !run.table) run.table = planetTable(T0, T1, PLANET_TABLE_DAYS, run.moon !== false, run.bodies || []);
  const fwd = integrateCoast({ ...run, t0: T0, pos: a.pos, vel: a.vel, t1: T1 });
  const nF = fwd.ts.length - 1;
  const missF = Math.hypot(...[0, 1, 2].map((j) => fwd.P[nF][j] - b.pos[j])) * AU_KM;
  const dvF = Math.hypot(...[0, 1, 2].map((j) => fwd.V[nF][j] - b.vel[j])) * AU_KM / 86.4;
  const join = leg.join || 'blend';
  let ts = fwd.ts, P = fwd.P, V = fwd.V, A = fwd.A, B = fwd.B, missB = null, steps = fwd.steps;
  const near = fwd.near;
  if (join === 'blend') {
    const bwd = integrateCoast({ ...run, t0: T1, pos: b.pos, vel: b.vel, t1: T0 });
    steps += bwd.steps;
    missB = Math.hypot(...[0, 1, 2].map((j) => bwd.P[0][j] - a.pos[j])) * AU_KM;
    const h = T1 - T0;
    P = []; V = []; A = []; B = [];
    for (let k = 0; k < ts.length; k++) {
      const t = ts[k], u = (t - T0) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h, ddw = 6 * (1 - 2 * u) / (h * h);
      // a kick's two samples share a time: read the backward arc on the same side
      const side = k + 1 < ts.length && ts[k + 1] === t ? -1 : k > 0 && ts[k - 1] === t ? 1 : 0;
      const F = { pos: fwd.P[k], vel: fwd.V[k] }, G = coastSample(bwd, t, side);
      P.push([0, 1, 2].map((j) => (1 - w) * F.pos[j] + w * G.pos[j]));
      V.push([0, 1, 2].map((j) => (1 - w) * F.vel[j] + w * G.vel[j] + dw * (G.pos[j] - F.pos[j])));
      const push = (f, g) => [0, 1, 2].map((j) => (1 - w) * f[j] + w * g[j] + 2 * dw * (G.vel[j] - F.vel[j]) + ddw * (G.pos[j] - F.pos[j]));
      A.push(push(fwd.A[k], G.acc));
      B.push(fwd.B[k] === fwd.A[k] ? A[k] : push(fwd.B[k], coastSample(bwd, t, -1).acc));
    }
    // exact at both fixes
    P[0] = a.pos.slice(); V[0] = a.vel.slice(); P[ts.length - 1] = b.pos.slice(); V[ts.length - 1] = b.vel.slice();
  } else if (join !== 'forward') throw new Error('coast legs: join is blend or forward, not ' + join);
  const tsU = ts.map((t, k) => (k === 0 ? d0 : k === ts.length - 1 ? d1 : toUTC(t)));
  return { tStart: d0, tEnd: d1, ts: tsU, tt: ts, P, V, A, B, near, join, missKm: [missF, missB], dvMs: dvF,
    steps, ms: performance.now() - t0, forces };
}

// {pos, vel, acc} at t from samples {ts, P, V, A, B, near}: two-body arcs about
// the Sun from the neighbouring samples, each plus the other acceleration A
// (planets, 1PN, light, thrust), linear between the two samples, blended
// with w = s^2 (3 - 2 s) (exact at each sample, velocity continuous; the
// A term takes the planets' bending out of the arcs, ~300 km over a 4-day
// step 0.03 AU from Earth without it, and a push's: 896 km under 60 mm/s^2
// over 4-day steps, 0.2 km with it). Where either sample is near a body
// (seg.near), a cubic Hermite through both (steps there are capped by the
// craft's speed over its distance from that body, so the cubic misses by
// well under a km). A kick is two samples at one time (before, after): t
// exactly there reads the one after, or the one before with side -1. A push
// that switches on or off is one sample with two accelerations: A just after
// it, for the step that follows, and B just before it, for the step that ends
// there (one push for both, before 0.39.2, put the path up to 550 km off).
export function coastSample(seg, t, side = 0) {
  const { ts, P, V, A, near } = seg, B = A && (seg.B || A);
  let lo = 0, hi = ts.length - 1;
  const at = (k, before = side < 0) => ({ pos: P[k].slice(), vel: V[k].slice(), acc: A ? (before ? B : A)[k].slice() : [0, 0, 0] });
  if (t <= ts[0]) return at(t === ts[0] && side >= 0 && ts[1] === t ? 1 : 0, false);   // the ends: the push inside the leg
  if (t >= ts[hi]) return at(t === ts[hi] && side < 0 && ts[hi - 1] === t ? hi - 1 : hi, true);
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  if (t === ts[lo]) return at(side < 0 && lo > 0 && ts[lo - 1] === t ? lo - 1 : lo);
  const h = ts[hi] - ts[lo], u = (t - ts[lo]) / h, w = u * u * (3 - 2 * u), dw = 6 * u * (1 - u) / h;
  if (near && (near[lo] >= 0 || near[hi] >= 0)) {
    const u2 = u * u, u3 = u2 * u;
    const h00 = 2 * u3 - 3 * u2 + 1, h10 = u3 - 2 * u2 + u, h01 = -2 * u3 + 3 * u2, h11 = u3 - u2;
    const d00 = (6 * u2 - 6 * u) / h, d10 = 3 * u2 - 4 * u + 1, d01 = (-6 * u2 + 6 * u) / h, d11 = 3 * u2 - 2 * u;
    return { pos: [0, 1, 2].map((j) => h00 * P[lo][j] + h10 * h * V[lo][j] + h01 * P[hi][j] + h11 * h * V[hi][j]),
             vel: [0, 1, 2].map((j) => d00 * P[lo][j] + d10 * V[lo][j] + d01 * P[hi][j] + d11 * V[hi][j]),
             acc: A ? [0, 1, 2].map((j) => (1 - u) * A[lo][j] + u * B[hi][j]) : [0, 0, 0] };
  }
  const ta = t - ts[lo], tb = t - ts[hi];
  const a = keplerDrift(GM_SUN_AU3_DAY2, P[lo], V[lo], ta), b = keplerDrift(GM_SUN_AU3_DAY2, P[hi], V[hi], tb);
  const Aa = A ? A[lo] : [0, 0, 0], Ab = A ? B[hi] : [0, 0, 0];
  for (let j = 0; j < 3; j++) {   // the acceleration linear between the two samples (jerk J)
    const J = (Ab[j] - Aa[j]) / h;
    a.pos[j] += 0.5 * Aa[j] * ta * ta + J * ta * ta * ta / 6; a.vel[j] += Aa[j] * ta + 0.5 * J * ta * ta;
    b.pos[j] += 0.5 * Ab[j] * tb * tb + J * tb * tb * tb / 6; b.vel[j] += Ab[j] * tb + 0.5 * J * tb * tb;
  }
  return { pos: [0, 1, 2].map((j) => (1 - w) * a.pos[j] + w * b.pos[j]),
           vel: [0, 1, 2].map((j) => (1 - w) * a.vel[j] + w * b.vel[j] + dw * (b.pos[j] - a.pos[j])),
           acc: [0, 1, 2].map((j) => (1 - w) * Aa[j] + w * Ab[j]) };
}

// Position and velocity on a solved leg at t (UTC days; clamped to the leg).
export function nbodyLegState(solved, t) {
  const tc = Math.min(solved.tEnd, Math.max(solved.tStart, t));
  // Read in TT, the integration's own time: in UTC, a step across a leap
  // second would be a second too short (up to ~30 km).
  return coastSample({ ...solved, ts: solved.tt }, toTT(tc));
}

// The Sun-centred two-body orbit a coast is on at t (UTC days): its
// osculating elements, from the coast's own state. The Lambert solve
// between a coast's two fixes is another orbit altogether once the coast is
// longer than about one revolution (STEREO-A: e 0.986 for a true 0.007).
export function coastElementsAt(flightKey, legIndex, t) {
  const s = nbodyLegState(getNbodyLeg(flightKey, legIndex), t), o = stateVectorToElements(s.pos, s.vel);
  return { a: o.a, e: o.e, i: o.i, Om: o.Om, w: o.w, M0: o.M, epochDays: t };
}

// Every nbody leg of a loaded flight solved (a tool's or check's helper;
// the app solves them lazily).
export function nbodyLegsInfo(flightKey) {
  const raw = getRaw(flightKey);
  return (raw.legs || []).map((l, i) => (isNbodyLeg(l) ? { index: i, ...pick(getNbodyLeg(flightKey, i)) } : null)).filter(Boolean);
}
const pick = (s) => ({ tStart: s.tStart, tEnd: s.tEnd, samples: s.ts.length, missKm: s.missKm, dvMs: s.dvMs, steps: s.steps, ms: s.ms });
