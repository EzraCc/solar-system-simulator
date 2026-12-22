// subcraft.js -- craft released by a mission's primary (docs/ux-plan.md 3.9):
// Cassini > Huygens, Rosetta > Philae, ... New in v2 (engine 0.13.0); v1 has
// no counterpart and ignores the `craft` field.
//
// Data (data/README.md, "Planet-centred fixes, sub-craft and craft"): a
// flight's `craft[]` lists its primary and sub-craft. A sub-craft entry may
// carry
//   path:   legs of the same shape as planetocentric legs
//           ({ type: 'planetocentric', primaryBody, fromBody: { relPos, fix },
//              toBody: { relPos, fix }, departDate, arrivalDate, longWay? }),
//           each a Lambert arc about its primaryBody (a planet, or a moon:
//           a moon-centred leg is drawn around the engine's own moon);
//   landed: { body, t, latDeg, lonDegW, altKm? }: on the surface from t on,
//           a point fixed on the body (its drawn body-fixed axes), so it
//           moves with the body around its planet and turns with it.
//   planetOrbit (engine 0.22.0): fitted orbit phases about a planet, the
//           same block as a flight's planetOrbit (tools/build_orbit_phases.py;
//           planetocentric.js computeSatelliteOffset model), for a sub-craft
//           that orbits from its separation on (BepiColombo's MPO and Mio:
//           the flight-level block, the composite's, ends at the
//           separation). `calculated: true` marks a track computed from the
//           separation state, not fitted to tracking data (Mio). The system
//           view lists it with the flight's orbiters (getPlanetOrbiters).
// Between the path's last arrival and landed.t (an atmospheric descent: not
// two-body) the position is blended linearly, in the body-centred frame,
// from the entry point to the landing site, and flagged `estimate`.
//
// Mass (engine 0.22.0): a craft's mass history is `physical.mass`, the
// flight's for the primary and the sub-craft entry's own for a sub-craft
// (the same [{t, kg, kind, source|how}] series coastlegs.js reads; two
// points at one time are a step). At a separation the primary steps down
// by what leaves (a module jettisoned) or ends, and each sub-craft's series
// starts with its share; tools/check_subcraft.py checks that mass is kept.
//
// Positions come back centred on the system primary (Saturn for Huygens),
// in km, ecliptic J2000, like planetocentricStateAt's offsetKm, so the
// system view can draw them with the same projection.

import { getRaw, registerCache } from './registry.js';
import { GM_SUN_AU3_DAY2, SEC_PER_DAY, AU_KM } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { computeSatelliteOffset, stateVectorToElements } from './kepler.js';
import { solveLambertUniversal } from './lambert.js';
import { computeFlightPosition } from './flights.js';
import { findOuterMoon, primaryUnitKm, orbitPhasesOf, orbiterPhaseAt, orbiterOffsetKm } from './planetocentric.js';
import { moonAxesAt } from './axes.js';

// GM of moons that centre a sub-craft leg (km^3/s^2): Titan from JPL SSD
// satellite ephemeris SAT441 (8978.14). The planets' GMs are the engine's
// own (PLANET_META via primaryUnitKm).
export const SUBCRAFT_MOON_GM_KM3_S2 = { Titan: 8978.14 };
// Which planet a moon-centred leg's moon orbits.
const MOON_PRIMARY = { Titan: 'Saturn' };
// A landed sub-craft sits at a planetographic latitude / west longitude on a
// tidally locked moon, in the moon's body-fixed axes as the engine draws
// the moon (axes.js moonAxesAt: pole along the orbit normal, prime meridian
// toward the planet -- the IAU definition for synchronous moons, within
// their librations of a few degrees). So the point stays on the drawn
// texture and moves with the moon around its planet.
const D2R = Math.PI / 180;

function day(s) { return daysSinceJ2000(parseFlightDate(s)); }

// Length unit that makes a centre's GM equal GM_SUN_AU3_DAY2 (the trick
// planetocentric.js uses, so the heliocentric solvers run unchanged).
function unitKm(centre) {
  const gm = SUBCRAFT_MOON_GM_KM3_S2[centre];
  if (gm) return Math.cbrt(gm * SEC_PER_DAY * SEC_PER_DAY / GM_SUN_AU3_DAY2);
  return primaryUnitKm(centre);
}

// Body-centred offset of a moon from its planet (km), as the engine draws it.
function moonOffsetKm(moon, t) {
  const m = findOuterMoon(MOON_PRIMARY[moon], moon);
  if (!m) throw new Error('subcraft: no modelled moon ' + moon);
  return computeSatelliteOffset(m.elements, t).posAU.map((v) => v * AU_KM);
}

// The system primary a centre belongs to (a planet is its own).
export function systemOfCentre(centre) { return MOON_PRIMARY[centre] || centre; }

// A surface point (planetographic latitude, west longitude) of a locked
// moon at t, as a moon-centred vector in km, ecliptic J2000.
export function bodySurfaceOffsetKm(body, latDeg, lonDegW, t, altKm = 0) {
  const m = findOuterMoon(MOON_PRIMARY[body], body);
  if (!m) throw new Error('subcraft: no modelled moon ' + body);
  const [x, y, z] = moonAxesAt(m, t);
  const R = m.meta.radiusKm + altKm;
  const lat = latDeg * D2R, lonE = -lonDegW * D2R;     // prograde (synchronous) rotator: east = -west
  const c = [Math.cos(lat) * Math.cos(lonE), Math.cos(lat) * Math.sin(lonE), Math.sin(lat)];
  return [0, 1, 2].map((k) => R * (c[0] * x[k] + c[1] * y[k] + c[2] * z[k]));
}

export function listSubcraft(key) {
  const raw = getRaw(key);
  return ((raw && raw.craft) || []).filter((c) => c.role === 'sub-craft');
}

export function findSubcraft(key, craftKey) {
  return listSubcraft(key).find((c) => c.key === craftKey) || null;
}

// Solved path legs of a sub-craft (cached per flight).
const _solved = registerCache({});
function solvedPath(key, craft) {
  const ck = key + ':' + craft.key;
  if (_solved[ck]) return _solved[ck];
  const out = (craft.path || []).map((leg) => {
    const centre = leg.primaryBody;
    const L = unitKm(centre);
    const t0 = day(leg.departDate), t1 = day(leg.arrivalDate);
    const r1 = leg.fromBody.relPos.map((v) => v / L);
    const r2 = leg.toBody.relPos.map((v) => v / L);
    const lam = solveLambertUniversal(r1, r2, t1 - t0, !leg.longWay);
    const el = stateVectorToElements(r1, lam.v1);
    return { centre, L, t0, t1, from: leg.fromBody.relPos,
             elements: { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M, epochDays: t0 } };
  });
  _solved[ck] = out;
  return out;
}

// Position relative to the leg's own centre (km).
function legOffsetKm(s, t) {
  return computeFlightPosition({ elements: s.elements }, t).map((v) => v * s.L);
}

// Centre-relative -> system-primary-relative (adds the moon's offset).
function toSystem(centre, p, t) {
  if (!MOON_PRIMARY[centre]) return p;
  const m = moonOffsetKm(centre, t);
  return [p[0] + m[0], p[1] + m[1], p[2] + m[2]];
}

// A sub-craft's orbit phases (cached per flight), as getPlanetOrbiters
// lists them: { primary, phases, tStart, tEnd, calculated } or null.
const _orbits = registerCache({});
export function subcraftOrbit(key, craftKey) {
  const ck = key + ':' + craftKey;
  if (ck in _orbits) return _orbits[ck];
  const craft = findSubcraft(key, craftKey);
  const po = craft && craft.planetOrbit;
  let res = null;
  if (po && po.phases && po.phases.length) {
    const phases = orbitPhasesOf(po);
    res = { primary: po.primaryBody, phases, tStart: phases[0].t0, tEnd: phases[phases.length - 1].t1, calculated: !!po.calculated };
  }
  return (_orbits[ck] = res);
}

// Where a sub-craft is at t: { primary, offsetKm, phase: 'path' | 'descent' |
// 'landed' | 'orbit', body?, estimate?, calculated? }, or null before its
// path or orbit starts (it rides with the primary craft until separation)
// or when it has no data.
export function subcraftStateKm(key, craftKey, t) {
  const craft = findSubcraft(key, craftKey);
  if (!craft) return null;
  const orb = subcraftOrbit(key, craftKey);
  if (orb) {
    const ph = orbiterPhaseAt(orb, t);
    if (ph) return { primary: orb.primary, offsetKm: orbiterOffsetKm(ph, t), phase: 'orbit', calculated: orb.calculated };
    if (!craft.path && !craft.landed) return null;
  }
  const legs = solvedPath(key, craft);
  if (!legs.length && !craft.landed) return null;
  if (legs.length && t < legs[0].t0) return null;
  for (const s of legs) {
    if (t >= s.t0 && t <= s.t1) {
      return { primary: systemOfCentre(s.centre), offsetKm: toSystem(s.centre, legOffsetKm(s, t), t), phase: 'path' };
    }
  }
  const ld = craft.landed;
  if (ld) {
    const tl = day(ld.t);
    const last = legs[legs.length - 1];
    if (t >= tl) {
      const sfc = bodySurfaceOffsetKm(ld.body, ld.latDeg, ld.lonDegW, t, ld.altKm || 0);
      return { primary: systemOfCentre(ld.body), offsetKm: toSystem(ld.body, sfc, t), phase: 'landed', body: ld.body };
    }
    if (last && t > last.t1 && last.centre === ld.body) {
      const f = (t - last.t1) / (tl - last.t1);
      const a = legOffsetKm(last, last.t1);
      const b = bodySurfaceOffsetKm(ld.body, ld.latDeg, ld.lonDegW, t, ld.altKm || 0);
      const p = [0, 1, 2].map((k) => a[k] + f * (b[k] - a[k]));
      return { primary: systemOfCentre(ld.body), offsetKm: toSystem(ld.body, p, t), phase: 'descent', body: ld.body, estimate: true };
    }
  }
  return null;
}

// The drawable path from separation to landing: [[t, x, y, z]] (km, system
// primary centred), n samples per leg plus the descent.
export function subcraftPathKm(key, craftKey, n = 24) {
  const craft = findSubcraft(key, craftKey);
  if (!craft) return [];
  const legs = solvedPath(key, craft);
  const pts = [];
  for (const s of legs) {
    for (let k = 0; k <= n; k++) {
      const t = s.t0 + (k / n) * (s.t1 - s.t0);
      const st = subcraftStateKm(key, craftKey, t);
      if (st) pts.push([t, ...st.offsetKm]);
    }
  }
  const ld = craft.landed;
  if (ld && legs.length) {
    const a = legs[legs.length - 1].t1, b = day(ld.t);
    for (let k = 1; k <= 8; k++) {
      const t = a + (k / 8) * (b - a);
      const st = subcraftStateKm(key, craftKey, t);
      if (st) pts.push([t, ...st.offsetKm]);
    }
  }
  return pts;
}

// Sub-craft of every registered flight drawn in a system view: [{ key,
// craftKey, name, color? }] for flights whose sub-craft centre on `primary`.
// engine 0.22.0: and those with orbit phases there (drawn with the
// orbiters, getPlanetOrbiters; subcraftStateKm gives phase 'orbit').
export function subcraftInSystem(key, primary) {
  return listSubcraft(key).filter((c) =>
    (c.path || []).some((l) => systemOfCentre(l.primaryBody) === primary) ||
    (c.landed && systemOfCentre(c.landed.body) === primary) ||
    (c.planetOrbit && c.planetOrbit.primaryBody === primary));
}

// engine 0.22.0: a craft's mass history: the flight's physical.mass for the
// primary (craftKey omitted, or the primary's key), the sub-craft entry's
// own physical.mass otherwise; null when none is recorded.
export function craftMassSeries(key, craftKey) {
  const raw = getRaw(key);
  if (!raw) return null;
  const c = craftKey ? ((raw.craft || []).find((x) => x.key === craftKey) || null) : null;
  if (craftKey && !c) return null;
  const m = (!c || c.role === 'primary') ? (raw.physical && raw.physical.mass) : (c.physical && c.physical.mass);
  return m && m.length ? m : null;
}
// Mass (kg) at t from a series: linear between points, held beyond the
// ends; at a step (two points at one time) the later point holds from t
// on. null when no series.
export function craftMassAt(key, craftKey, t) {
  const m = craftMassSeries(key, craftKey);
  if (!m) return null;
  const ts = m.map((p) => day(p.t));
  if (t < ts[0]) return m[0].kg;
  let i = 0;
  while (i + 1 < ts.length && ts[i + 1] <= t) i++;
  if (i + 1 >= ts.length || ts[i + 1] === ts[i]) return m[i].kg;
  const f = (t - ts[i]) / (ts[i + 1] - ts[i]);
  return m[i].kg + f * (m[i + 1].kg - m[i].kg);
}
