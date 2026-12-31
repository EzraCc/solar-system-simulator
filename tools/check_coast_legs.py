#!/usr/bin/env python3
"""Self-checks of engine/coastlegs.js (engine 0.18.0; thrust 0.19.0): coasts drawn by
n-body physics between event fixes (leg `model: "nbody"`), headless via
Playwright. Synthetic flights only: no data/ file has a coast leg yet.

  1. Two-body: with planets, 1PN and srp off, a coast leg between two
     states on one Kepler orbit is that orbit (forward and blend), at the
     samples and between them (coastSample), and misses its end fix by
     nothing.
  2. Blend: exact at both fixes (position and velocity), continuous in
     between; the forward arc's miss at the end fix is what blending
     spreads; blend lies between the forward and backward arcs.
  3. Craft properties: physical.mass (known/calculated points, a step)
     and a time-varying physical.srp.areaM2 give the same path as
     nbody.js with the equivalent schedules; a leg's forces.srp object
     overrides the flight's; srp defaults on with physical.srp; thermal
     stays off unless a leg turns it on; a mass kind other than known or
     calculated, a thrust span and an unknown force are refused.
  4. Dispatch: flightPositionAt and getCraftVelocity read the leg inside
     it (velocity = the derivative of the position); flights without a
     coast leg are untouched (the Lambert path); the coast after the path
     starts from the last fix's own velocity.
  5. Planets: the per-leg planet table (4-point Lagrange, 1 day) pulls
     within 1e-6 of the analytic planets solved at every stage (Earth
     flyby-free coast near 1 AU).
  6. Cache: a leg is integrated once (same object back); re-registering
     the flight with new legs clears it.
  7. v2 drawing: drawMultiLegArcs strokes a coast leg from its kept
     samples (the whole path, and a window as a slice with exact ends),
     without solving it again.
  8. Thrust (engine 0.19.0): physical.thrust rows (delta-v per row, RTN)
     give the same path as nbody.js with the equivalent particle thrust;
     each row's delta-v is what it adds (straight-line check); thrust is
     on by default with physical.thrust and off with forces.thrust false;
     a leg's own thrust list and malformed rows are refused.
  9. Thrust arcs and kicks: physical.thrust arcs (thrust mN and steering
     degrees as polynomials, on-intervals with a pause) and a kick give
     the same path as nbody.js with the law spans and kick; arcs without
     a mass, arcs with rows, and a malformed kick are refused.
 10. Power-limited arcs (engine 0.20.0): physical.thrust.power {f1Mn, fmaxMn, n} with
     arcs giving a throttle equal nbody.js's powerN law (the craft's own
     distance from the Sun); a throttle without power, and an arc with both
     thrustMn and throttle, are refused.
 12. The planets in coasts (engine 0.26.0): the force table's planets are the
     drawn barycentres (planet fixes); Earth and the Moon are EMB - mu m and
     EMB + (1 - mu) m (lunar.js; engine 0.23.0); moon off is one point at the
     barycentre; a coast whose planet chunk isn't loaded is refused.
 13. Reading between samples (engine 0.23.0): a coast in Earth's well (cubic
     Hermite near a body), under a strong push (each sample's held
     acceleration, linear between samples; without it the read misses by far more), and across a kick
     (two samples at its time, forward and backward) match direct integrations
     within 1 km (the push: within 10 km, its displacement under the Sun's
     gravity gradient over 4-day steps near a 0.28 AU perihelion).
 11. Radiation pressure on real craft (engine 0.21.0): physical.srp with an
     area by distance ({byR}) and flat plates (one tilted by a time series
     in degrees, one mirrored pair) gives the same path as nbody.js with the
     equivalent particle srp; plates without a mass are refused.
 14-15. (engine 0.25.0) On the audited flights in data/: the orbit readout at both
     ends of every coast over an hour long is the orbit of the Horizons fix there; a solved
     coast is kept when other data loads and dropped when its craft changes.
 16. A coast across a leap second reads the integrated path on both sides.
 17. Asteroids that pull (engine 0.32.0, physical.smallBodies): an orbit 3,000 km from Vesta keeps its two-body
     period, and its plane turns at the rate J2 theory gives; without the name in physical.smallBodies nothing
     pulls; a body without gravity, a table made for other bodies, and fixes still on their way are refused; new
     fixes for the body solve the coast again.
 18. A trial arc through a planet (engine 0.42.1): past the centre of each of the eight planets, closest point 0.9 down
     to 0.01 radii, the coast ends within 1,500 steps (Venus, Earth, and Mars ran out of ten million before); below
     the reference radius the shape's pull is the one at the surface, less in proportion to the depth, with no jump.

    tools/.venv/bin/python tools/check_coast_legs.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

JS = r"""async ({ FLIGHTS, FIXES }) => {
  const E = await import('/engine/index.js');
  const out = [];
  const check = (name, ok, detail) => out.push({ name, ok: !!ok, detail });
  const K = E.GM_SUN_AU3_DAY2, AU = E.AU_KM;
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const iso = (d) => E.dateFromDaysSinceJ2000(d).toISOString().replace('.000Z', 'Z');
  // one Kepler orbit (e = 0.6 about the Sun), states at two dates
  const d0 = 9000, d1 = 9180, el = { a: 0.7, e: 0.6, i: 0.1, Om: 0.4, w: 1.2, M: 0.3 };
  const s0 = E.elementsToState(K, el), s1 = E.keplerDrift(K, s0.pos, s0.vel, d1 - d0);
  const fix = (s) => ({ fixedPos: s.pos, fixedVel: s.vel });
  const coast = (extra = {}) => ({ type: 'lambert', model: 'nbody', fromBody: fix(s0), toBody: fix(s1),
    departDate: iso(d0), arrivalDate: iso(d1), forces: { planets: false, relativity: false, srp: false }, ...extra });
  const flight = (legs, extra = {}) => ({ key: 'x', name: 'x', legs, ...extra });

  // 1. two-body
  {
    let worst = 0, miss = 0;
    for (const join of ['forward', 'blend']) {
      const s = E.solveCoast(coast({ join }), E.coastForces(flight([]), coast()));
      for (let k = 0; k <= 500; k++) {
        const t = d0 + (d1 - d0) * k / 500, w = E.keplerDrift(K, s0.pos, s0.vel, t - d0).pos;
        worst = Math.max(worst, dist(E.nbodyLegState(s, t).pos, w));
      }
      miss = Math.max(miss, s.missKm[0]);
    }
    check('two-body: a coast with every term off is the Kepler orbit (forward and blend, between samples too)', worst * AU < 0.01 && miss < 0.01,
          `worst ${(worst * AU).toFixed(4)} km, miss ${miss.toFixed(4)} km`);
  }
  // 2. blend: srp on (beta 2e-5) so forward misses the end fix
  {
    const leg = coast({ forces: { planets: false, relativity: false, srp: { beta: 2e-5 } } });
    const f = E.coastForces(flight([]), leg);
    const sb = E.solveCoast(leg, f), sf = E.solveCoast({ ...leg, join: 'forward' }, f);
    const a = E.nbodyLegState(sb, d0), b = E.nbodyLegState(sb, d1);
    const ends = Math.max(dist(a.pos, s0.pos), dist(b.pos, s1.pos)) * AU, endV = Math.max(dist(a.vel, s0.vel), dist(b.vel, s1.vel)) * AU / 86.4;
    let jump = 0, outside = 0;
    for (let k = 1; k < 2000; k++) {
      const t = d0 + (d1 - d0) * k / 2000, h = 1e-4;
      const p = E.nbodyLegState(sb, t), q = E.nbodyLegState(sb, t + h);
      const dv = dist(q.pos.map((x, j) => (x - p.pos[j]) / h), p.vel) / Math.hypot(...p.vel);
      jump = Math.max(jump, dv);
      const F = E.nbodyLegState(sf, t).pos;
      outside = Math.max(outside, dist(p.pos, F) - sb.missKm[0] / AU * 1.01);
    }
    check('blend: exact at both fixes, velocity the derivative of position, within the forward miss of the forward arc',
          ends < 1e-6 && endV < 1e-6 && jump < 2e-4 && outside <= 0 && sb.missKm[0] > 100,
          `ends ${ends.toExponential(1)} km, ${endV.toExponential(1)} m/s; |dx/dt - v|/v ${jump.toExponential(1)}; forward miss ${sb.missKm[0].toFixed(0)} km`);
  }
  // 3. craft properties
  {
    const mass = [{ t: iso(d0 - 10), kg: 4000, kind: 'known' }, { t: iso(d0 + 60), kg: 3800, kind: 'calculated' },
                  { t: iso(d0 + 90), kg: 3800, kind: 'calculated' }, { t: iso(d0 + 90), kg: 2200, kind: 'known' }];
    const area = [{ t: iso(d0), m2: 40 }, { t: iso(d0 + 90), m2: 40 }, { t: iso(d0 + 90), m2: 16 }];
    const fl = flight([], { physical: { mass, srp: { cr: 1.3, areaM2: area } } });
    const leg = coast({ forces: { planets: false, relativity: false }, join: 'forward' });
    const f = E.coastForces(fl, leg);
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const sched = { cr: 1.3, areaM2: area.map((p) => [tt(E.daysSinceJ2000(new Date(p.t))), p.m2]), massKg: mass.map((p) => [tt(E.daysSinceJ2000(new Date(p.t))), p.kg]) };
    // nbody.js directly, stopping at each schedule point (as the leg's integrator does)
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: s0.pos, vel: s0.vel, srp: sched }], epoch: tt(d0) });
    let direct = sys;
    let fine = sys;
    for (const tq of [tt(d0 + 60), tt(d0 + 90), tt(d1)]) { direct = E.integrate(direct, tq, { tol: 1e-13 }); fine = E.integrate(fine, tq, { tol: 1e-15 }); }
    const noise = dist([direct.x[3], direct.x[4], direct.x[5]], [fine.x[3], fine.x[4], fine.x[5]]) * AU;
    const s = E.solveCoast(leg, f, { tol: 1e-13 }), got = E.nbodyLegState(s, d1).pos;
    const dd = dist(got, [direct.x[3] - direct.x[0], direct.x[4] - direct.x[1], direct.x[5] - direct.x[2]]) * AU;
    const noSrp = E.solveCoast(leg, E.coastForces(flight([]), leg));
    const effect = dist(got, E.nbodyLegState(noSrp, d1).pos) * AU;
    const over = E.coastForces(fl, coast({ forces: { srp: { beta: 3e-6 } } })).srp;
    const dflt = E.coastForces(fl, { ...coast(), forces: undefined });
    const thermalOff = dflt.thermal === null && dflt.srp && dflt.planets && dflt.relativity;
    const refuse = (fn) => { try { fn(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.coastForces(flight([], { physical: { mass: [{ t: iso(d0), kg: 1, kind: 'guessed' }], srp: { cr: 1, areaM2: 1 } } }), coast({ forces: { srp: true } })));
    const r2 = refuse(() => E.coastForces(fl, coast({ thrust: [{ from: iso(d0), to: iso(d1) }] })));
    const r3 = refuse(() => E.coastForces(fl, coast({ forces: { drag: true } })));
    check('craft properties: mass history (known, calculated, a step) and a changing area equal nbody.js schedules; leg override; defaults; refusals',
          dd < 2 * noise + 0.01 && effect > 100 && over.beta === 3e-6 && thermalOff && r1 && r2 && r3,
          `vs nbody.js ${dd.toFixed(3)} km (nbody.js tol 1e-13 vs 1e-15: ${noise.toFixed(3)} km; srp moves it ${effect.toFixed(0)} km); override ${over.beta}; thermal off by default ${thermalOff}; refused kind/thrust/unknown ${r1}/${r2}/${r3}`);
  }
  // 4. dispatch through the registry
  {
    const legs = [
      { type: 'lambert', fromBody: 'Earth', toBody: fix(s0), departDate: iso(d0 - 30), arrivalDate: iso(d0) },
      coast(),
    ];
    legs[1].fromBody.fix = 'f1'; legs[1].toBody.fix = 'f2';
    E.registerFlight('coast_check', flight(legs, { key: 'coast_check', operatingAsOf: '2026-12-01' }));
    const s = E.getNbodyLeg('coast_check', 1);
    let worst = 0, vErr = 0;
    for (let k = 1; k < 50; k++) {
      const t = d0 + (d1 - d0) * k / 50;
      worst = Math.max(worst, dist(E.flightPositionAt('coast_check', t), E.nbodyLegState(s, t).pos));
      const v = E.getCraftVelocity('coast_check', t).au, h = 1e-3;
      const p1 = E.flightPositionAt('coast_check', t + h), p0 = E.flightPositionAt('coast_check', t - h);
      vErr = Math.max(vErr, dist(v, p1.map((x, j) => (x - p0[j]) / (2 * h))) / Math.hypot(...v));
    }
    const lam = E.computeFlightPosition(E.getSolvedLeg('coast_check', 1), d0 + 90);
    const differs = dist(lam, E.flightPositionAt('coast_check', d0 + 90)) * AU;
    const before = dist(E.flightPositionAt('coast_check', d0 - 15), E.computeFlightPosition(E.getSolvedLeg('coast_check', 0), d0 - 15));
    const ca = E.coastAfterPath('coast_check');
    const caOk = ca && Math.abs(ca.elements.a - el.a) < 1e-9 && Math.abs(ca.elements.e - el.e) < 1e-9;
    check('dispatch: position and velocity inside the coast leg come from it; other legs untouched; the coast after the path starts from the end fix velocity',
          worst === 0 && vErr < 1e-6 && differs < 1 && before === 0 && caOk,
          `position ${worst}, velocity vs derivative ${vErr.toExponential(1)}; Lambert vs coast mid-leg ${differs.toFixed(3)} km (two-body orbit); lambert leg ${before}; coast after path a ${ca && ca.elements.a.toFixed(6)}`);
    const again = E.getNbodyLeg('coast_check', 1) === s;
    E.registerFlight('coast_check', flight(legs.map((l) => ({ ...l })), { key: 'coast_check' }));
    const fresh = E.getNbodyLeg('coast_check', 1) !== s;
    check('cache: integrated once per leg; re-registering the flight with new legs clears it', again && fresh, `same object ${again}, cleared ${fresh}`);
    // 7. v2 drawing: drawMultiLegArcs strokes the coast from its samples (whole path and a window)
    const D = await import('/v2/src/render/draw.js');
    const cv = document.createElement('canvas'); cv.width = cv.height = 1000;
    const pts = [];
    const cam = { worldToScreen: (x, y, z) => { pts.push([x, y, z]); return [500 + 300 * x, 500 + 300 * y]; }, rotateWorld: (p) => p, pxPerAU: 300, viewW: 1000, viewH: 1000 };
    D.bindFrame(cv.getContext('2d'), cam, { days: d0 + 50, selectedFlightKey: 'coast_check' });
    const solved = E.getNbodyLeg('coast_check', 1);
    pts.length = 0; D.drawMultiLegArcs('coast_check', {});
    const whole = pts.length;
    pts.length = 0; D.drawMultiLegArcs('coast_check', { windowStart: d0 + 40, windowEnd: d0 + 60 });
    const nWin = pts.length, inside = solved.ts.filter((t) => t > d0 + 40 && t < d0 + 60).length;
    const same = E.getNbodyLeg('coast_check', 1) === solved;
    check('v2 draw: drawMultiLegArcs strokes the coast leg from its samples (whole path, and a window as a slice plus exact ends)',
          whole >= solved.ts.length && nWin >= inside + 2 && same,
          `${whole} points for the whole path (${solved.ts.length} coast samples), window ${nWin} points (${inside} samples inside + ends), leg not re-solved ${same}`);
  }
  // 5. planet table vs analytic planets at every stage
  {
    const e2 = { a: 1.15, e: 0.12, i: 0.02, Om: 0.1, w: 0.3, M: 2.2 };
    const p0 = E.elementsToState(K, e2), tA = 8000, tB = 8120;
    const tab = E.planetTable(tA, tB);
    const mu = 4902.800118 / (3.986004418e5 + 4902.800118);
    const exact = (t, x, v, o) => {   // engine 0.23.0: Earth and the Moon apart (lunar.js at every stage)
      const m = E.moonGeocentricKm(t).map((q) => q / AU);
      for (const [n, gm] of E.COAST_BODIES) {
        const b = n === 'Pluto' ? E.computeSmallBodyStateAnalytic(E.SMALL_BODIES.pluto.elements, t).pos
          : E.computeStateVectorAnalytic(E.PLANET_ELEMENTS[n === 'Moon' || n === 'Earth' ? 'Earth' : n], t).pos;
        const p = n === 'Earth' ? b.map((q, j) => q - mu * m[j]) : n === 'Moon' ? b.map((q, j) => q + (1 - mu) * m[j]) : b;
        const dx = p[0] - x[3], dy = p[1] - x[4], dz = p[2] - x[5], d3 = (dx * dx + dy * dy + dz * dz) ** 1.5, q3 = (p[0] ** 2 + p[1] ** 2 + p[2] ** 2) ** 1.5;
        o[3] += gm * (dx / d3 - p[0] / q3); o[4] += gm * (dy / d3 - p[1] / q3); o[5] += gm * (dz / d3 - p[2] / q3);
      }
    };
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: p0.pos, vel: p0.vel }], epoch: tA });
    const ex = E.integrate(sys, tB, { tol: 1e-13, forces: [exact] });
    const seg = E.integrateCoast({ t0: tA, pos: p0.pos, vel: p0.vel, t1: tB, relativity: false, tol: 1e-13, table: tab });
    const n = seg.ts.length - 1, d = dist(seg.P[n], [ex.x[3], ex.x[4], ex.x[5]]) * AU;
    const kep = dist(seg.P[n], E.keplerDrift(K, p0.pos, p0.vel, tB - tA).pos) * AU;
    check('planets: the per-leg table pulls as the analytic planets and lunar.js do (120 d near 1 AU)', d < 1e-6 * kep && kep > 1000,
          `table vs every-stage analytic ${d.toFixed(4)} km; planets move it ${kep.toFixed(0)} km`);
  }
  // 8. thrust
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const rows = [[iso(d0 + 20), iso(d0 + 50), 3.0, 6.0, -1.5], [iso(d0 + 50), iso(d0 + 51), 0.0, 0.0, 2.0], [iso(d0 + 100), iso(d0 + 140), -1.0, -8.0, 0.5]];
    const fl = flight([], { physical: { thrust: { frame: 'rtn', rows } } });
    const leg = coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' });
    const f = E.coastForces(fl, leg);
    const k = 86400 / (AU * 1000);
    const spans = rows.map((r) => { const a = tt(E.daysSinceJ2000(new Date(r[0]))), b = tt(E.daysSinceJ2000(new Date(r[1]))); return { t0: a, t1: b, acc: r.slice(2).map((q) => q * k / (b - a)) }; });
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: s0.pos, vel: s0.vel, thrust: { frame: 'rtn', spans } }], epoch: tt(d0) });
    const direct = E.integrate(sys, tt(d1), { tol: 1e-13 });
    const s = E.solveCoast(leg, f, { tol: 1e-13 }), got = E.nbodyLegState(s, d1).pos;
    const dd = dist(got, [direct.x[3] - direct.x[0], direct.x[4] - direct.x[1], direct.x[5] - direct.x[2]]) * AU;
    const none = E.solveCoast(leg, E.coastForces(fl, coast({ forces: { planets: false, relativity: false, srp: false, thrust: false }, join: 'forward' })));
    const effect = dist(got, E.nbodyLegState(none, d1).pos) * AU, noneVsKepler = dist(E.nbodyLegState(none, d1).pos, s1.pos) * AU;
    // a row's delta-v, inertial, with the Sun's pull made negligible: the velocity gained is the row's
    const st = E.thrustSpec({ frame: 'inertial', rows: [[iso(d0), iso(d0 + 3), 1.0, -2.0, 2.0]] });
    const far = E.makeSystem({ star: { name: 'S', gm: 1e-30 }, particles: [{ name: 'c', pos: [1, 0, 0], vel: [1e-3, 0, 0], thrust: st }], epoch: st.spans[0].t0 });
    const fv = E.integrate(far, st.spans[0].t1, { tol: 1e-13 });
    const gained = [fv.v[3] - 1e-3, fv.v[4], fv.v[5]].map((q) => q / k), dvErr = dist(gained, [1.0, -2.0, 2.0]);
    const refuse = (fn) => { try { fn(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.coastForces(fl, coast({ thrust: [{ from: iso(d0), to: iso(d1) }] })));
    const r2 = refuse(() => E.coastForces(flight([], { physical: { thrust: { rows: [[iso(d0), iso(d0 - 1), 1, 0, 0]] } } }), coast()));
    const r3 = refuse(() => E.solveCoast(leg, E.coastForces(flight([], { physical: { thrust: { rows: [[iso(d0 + 5), iso(d0 + 9), 1, 0, 0], [iso(d0 + 8), iso(d0 + 12), 1, 0, 0]] } } }), leg)));
    const r4 = refuse(() => E.coastForces(flight([]), coast({ forces: { thrust: true } })));
    const dflt = E.coastForces(fl, { ...coast(), forces: undefined }).thrust !== null;
    check('thrust: physical.thrust rows equal nbody.js particle thrust; a row gives its delta-v; on by default, off per leg; refusals',
          dd < 0.01 && effect > 1e4 && noneVsKepler < 0.01 && dvErr < 1e-9 && dflt && r1 && r2 && r3 && r4,
          `vs nbody.js ${dd.toFixed(4)} km (thrust moves it ${effect.toFixed(0)} km); row delta-v off by ${dvErr.toExponential(1)} m/s; default on ${dflt}; refused leg list/backwards/overlap/missing ${r1}/${r2}/${r3}/${r4}`);
  }
  // 9. thrust arcs (laws) and kicks
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const T = (d) => tt(E.daysSinceJ2000(new Date(iso(d))));
    const arcs = [{ tRef: iso(d0 + 20), on: [[iso(d0 + 20), iso(d0 + 45)], [iso(d0 + 47), iso(d0 + 80)]], thrustMn: [200, -0.3], alphaDeg: [10, 0.2], betaDeg: [-2] }];
    const kicks = [{ t: iso(d0 + 100), dvMs: [1.5, -4.0, 0.7], kind: 'chemical' }];
    const mass = [{ t: iso(d0), kg: 4000, kind: 'known' }, { t: iso(d1), kg: 4000, kind: 'known' }];
    const fl = flight([], { physical: { mass, thrust: { frame: 'rtn', arcs, kicks } } });
    const leg = coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' });
    const s = E.solveCoast(leg, E.coastForces(fl, leg), { tol: 1e-13 }), got = E.nbodyLegState(s, d1).pos;
    const D = Math.PI / 180, k = 86400 / (AU * 1000);
    const law = { tRef: T(d0 + 20), forceN: [0.2, -0.0003], alpha: [10 * D, 0.2 * D], beta: [-2 * D] };
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: s0.pos, vel: s0.vel, thrust: { frame: 'rtn', massKg: 4000,
      spans: [{ t0: T(d0 + 20), t1: T(d0 + 45), law }, { t0: T(d0 + 47), t1: T(d0 + 80), law }], kicks: [{ t: T(d0 + 100), dv: [1.5 * k, -4.0 * k, 0.7 * k] }] } }], epoch: tt(d0) });
    const direct = E.integrate(sys, tt(d1), { tol: 1e-13 });
    const dd = dist(got, [direct.x[3] - direct.x[0], direct.x[4] - direct.x[1], direct.x[5] - direct.x[2]]) * AU;
    const none = E.nbodyLegState(E.solveCoast(leg, E.coastForces(flight([]), coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' }))), d1).pos;
    const effect = dist(got, none) * AU;
    const refuse = (fn) => { try { fn(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.coastForces(flight([], { physical: { thrust: { arcs } } }), leg));                 // arcs need a mass
    const r2 = refuse(() => E.coastForces(flight([], { physical: { mass, thrust: { arcs, rows: [] } } }), leg)); // not both
    const r3 = refuse(() => E.coastForces(flight([], { physical: { thrust: { kicks: [{ t: iso(d0), dvMs: [1, 2] }] } } }), leg));
    check('thrust arcs and kicks: physical.thrust laws (mN, degrees, pauses) and a kick equal nbody.js; refusals',
          dd < 0.01 && effect > 1e4 && r1 && r2 && r3,
          `vs nbody.js ${dd.toFixed(4)} km (thrust moves it ${effect.toFixed(0)} km); refused no mass/both/bad kick ${r1}/${r2}/${r3}`);
  }
  // 10. power-limited arcs
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const T = (d) => tt(E.daysSinceJ2000(new Date(iso(d))));
    const power = { f1Mn: 330, fmaxMn: 250, n: 1.9 };
    const arcs = [{ tRef: iso(d0 + 10), on: [[iso(d0 + 10), iso(d0 + 70)], [iso(d0 + 72), iso(d0 + 150)]], throttle: [0.95, -0.001], alphaDeg: [5, 0.1], betaDeg: [1] }];
    const mass = [{ t: iso(d0), kg: 2500, kind: 'known' }, { t: iso(d1), kg: 2500, kind: 'known' }];
    const fl = flight([], { physical: { mass, thrust: { frame: 'rtn', power, arcs } } });
    const leg = coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' });
    const got = E.nbodyLegState(E.solveCoast(leg, E.coastForces(fl, leg), { tol: 1e-13 }), d1).pos;
    const D = Math.PI / 180;
    const law = { tRef: T(d0 + 10), powerN: { f1: 0.33, fmax: 0.25, n: 1.9, rRef: 1 }, throttle: [0.95, -0.001], alpha: [5 * D, 0.1 * D], beta: [1 * D] };
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: s0.pos, vel: s0.vel, thrust: { frame: 'rtn', massKg: 2500,
      spans: [{ t0: T(d0 + 10), t1: T(d0 + 70), law }, { t0: T(d0 + 72), t1: T(d0 + 150), law }] } }], epoch: tt(d0) });
    const direct = E.integrate(sys, tt(d1), { tol: 1e-13 });
    const dd = dist(got, [direct.x[3] - direct.x[0], direct.x[4] - direct.x[1], direct.x[5] - direct.x[2]]) * AU;
    const none = E.nbodyLegState(E.solveCoast(leg, E.coastForces(flight([]), coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' }))), d1).pos;
    const effect = dist(got, none) * AU;
    const refuse = (fn) => { try { fn(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.coastForces(flight([], { physical: { mass, thrust: { arcs } } }), leg));
    const r2 = refuse(() => E.coastForces(flight([], { physical: { mass, thrust: { power, arcs: [{ ...arcs[0], thrustMn: [200] }] } } }), leg));
    check('power-limited arcs: physical.thrust.power with throttle arcs equal nbody.js powerN; refusals',
          dd < 0.01 && effect > 1e4 && r1 && r2,
          `vs nbody.js ${dd.toFixed(4)} km (thrust moves it ${effect.toFixed(0)} km); refused throttle without power/both ${r1}/${r2}`);
  }
  // 11. radiation pressure on real craft: {byR} area and plates
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const T = (d) => tt(E.daysSinceJ2000(new Date(iso(d))));
    const byR = [[0.2, 3], [0.7, 6], [1.3, 7]];
    const mass = [{ t: iso(d0), kg: 600, kind: 'known' }, { t: iso(d1), kg: 590, kind: 'calculated', how: 'test' }];
    const tilt = [{ t: iso(d0), deg: 10 }, { t: iso(d0 + 90), deg: 55 }, { t: iso(d1), deg: -20 }];
    const plates = [{ areaM2: 4, specular: 0.2, diffuse: 0.3, tiltDeg: tilt }, { areaM2: { byR: [[0.3, 1], [1, 3]] }, diffuse: 0.1, tiltDeg: 30, axis: 'T', mirror: true }];
    const fl = flight([], { physical: { mass, srp: { cr: 1.5, areaM2: { byR }, plates } } });
    const leg = coast({ forces: { planets: false, relativity: false }, join: 'forward' });
    const got = E.nbodyLegState(E.solveCoast(leg, E.coastForces(fl, leg), { tol: 1e-13 }), d1).pos;
    const srp = { cr: 1.5, areaM2: { byR }, massKg: [[T(d0), 600], [T(d1), 590]],
      plates: [{ ...plates[0], tiltDeg: [[T(d0), 10], [T(d0 + 90), 55], [T(d1), -20]] }, plates[1]] };
    const sys = E.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'c', pos: s0.pos, vel: s0.vel, srp }], epoch: tt(d0) });
    // nbody.js alone: stop at the schedule points as the coast leg does
    let st = sys;
    for (const te of [T(d0 + 90), tt(d1)]) st = E.integrate(st, te, { tol: 1e-13 });
    let fine = sys;
    for (const te of [T(d0 + 90), tt(d1)]) fine = E.integrate(fine, te, { tol: 1e-15 });
    const dd = dist(got, [st.x[3] - st.x[0], st.x[4] - st.x[1], st.x[5] - st.x[2]]) * AU;
    const noise = dist([st.x[3] - st.x[0], st.x[4] - st.x[1], st.x[5] - st.x[2]], [fine.x[3] - fine.x[0], fine.x[4] - fine.x[1], fine.x[5] - fine.x[2]]) * AU;
    const ddFine = dist(got, [fine.x[3] - fine.x[0], fine.x[4] - fine.x[1], fine.x[5] - fine.x[2]]) * AU;
    const none = E.nbodyLegState(E.solveCoast(leg, E.coastForces(flight([]), leg)), d1).pos;
    const effect = dist(got, none) * AU;
    const refuse = (fn) => { try { fn(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.solveCoast(leg, E.coastForces(flight([], { physical: { srp: { plates } } }), leg)));
    check('srp on real craft: physical.srp {byR} area and plates (time-series tilt, a mirrored pair) equal nbody.js; refusals',
          dd < 0.01 && effect > 1e3 && r1,
          `vs nbody.js ${dd.toFixed(4)} km, vs nbody.js at tol 1e-15 ${ddFine.toFixed(4)} km (nbody.js tol 1e-13 vs 1e-15: ${noise.toFixed(4)} km; light moves it ${effect.toFixed(0)} km); refused plates without mass ${r1}`);
  }

  // 11b. an area by distance that a leaving module scales (engine 0.27.0): a flat law with a step = the same step by time
  {
    const mass = [{ t: iso(d0), kg: 600, kind: 'known' }, { t: iso(d1), kg: 590, kind: 'calculated', how: 'test' }];
    const step = (key, a, b) => [{ t: iso(d0), [key]: a }, { t: iso(d0 + 90), [key]: a }, { t: iso(d0 + 90), [key]: b }];
    const end = (areaM2) => {
      const f = flight([], { physical: { mass, srp: { cr: 1.5, areaM2 } } }), leg = coast({ forces: { planets: false, relativity: false }, join: 'forward' });
      return E.nbodyLegState(E.solveCoast(leg, E.coastForces(f, leg), { tol: 1e-13 }), d1).pos;
    };
    const flat = [[0.2, 6], [1.3, 6]], scaled = end({ byR: flat, scale: step('k', 1, 0.5) }), timed = end(step('m2', 6, 3)), whole = end({ byR: flat });
    const dd = dist(scaled, timed) * AU, effect = dist(scaled, whole) * AU;
    check('srp: {byR, scale} steps an area when a module leaves', dd < 0.01 && effect > 100, `vs the same step by time ${dd.toFixed(4)} km (the step moves it ${effect.toFixed(0)} km)`);
  }

  // 12. Earth and the Moon apart (engine 0.23.0): the table's Earth and Moon, the barycentre correction, refusals
  {
    const mu = 4902.800118 / (3.986004418e5 + 4902.800118), ta = 2500, tb = 2540;
    E.setPlanetFixes(FIXES);
    const tab = E.planetTable(ta, tb), tab1 = E.planetTable(ta, tb, E.PLANET_TABLE_DAYS, false);
    const iE = E.COAST_BODIES.findIndex((q) => q[0] === 'Earth'), iM = E.COAST_BODIES.length - 1;
    let worst = 0, all = 0, one = 0;
    for (let k = 0; k <= 40; k++) {
      const t = ta + k * 0.973, b = E.tableBodies(tab, t), b1 = E.tableBodies(tab1, t);
      const m = E.moonGeocentricKm(t).map((q) => q / AU);
      const B = E.planetBarycentreAt('Earth', t);
      worst = Math.max(worst, dist([b[iE * 3], b[iE * 3 + 1], b[iE * 3 + 2]], B.map((q, j) => q - mu * m[j])) * AU,
                       dist([b[iM * 3], b[iM * 3 + 1], b[iM * 3 + 2]], B.map((q, j) => q + (1 - mu) * m[j])) * AU);
      one = Math.max(one, dist([b1[iE * 3], b1[iE * 3 + 1], b1[iE * 3 + 2]], B) * AU);
      E.COAST_BODIES.forEach(([n], q) => { if (n !== 'Earth' && n !== 'Moon') all = Math.max(all, dist([b[q * 3], b[q * 3 + 1], b[q * 3 + 2]], E.planetBarycentreAt(n, t)) * AU); });
    }
    // the planets are the drawn ones; a coast whose chunk isn't loaded is refused, not flown on rough planets
    const utc = 2520.3, drawn = E.computeStateVector(E.PLANET_ELEMENTS.Venus, utc).pos;
    const same = dist(drawn, E.planetBarycentreAt('Venus', utc + E.ttMinusUtcSeconds(utc) / 86400)) * AU;
    E.declarePlanetFixChunks([{ id: 'a', from: null, to: null }]);
    const refused = (() => { try { E.planetTable(ta, tb); return false; } catch (e) { return true; } })();
    const need = E.planetFixChunksFor(ta, tb).join();
    E.setPlanetFixes(null);
    const refMoon = (() => { try { E.coastForces(flight([]), coast({ forces: { moonz: true } })); return false; } catch (e) { return true; } })();
    check('planets in coasts: the drawn barycentres (planet fixes), Earth at EMB - mu m and the Moon at EMB + (1 - mu) m; moon off is one point; refused when the chunk is not loaded',
          worst < 1 && one < 0.02 && all < 3 && same < 1e-3 && refused && need === 'a' && refMoon,
          `table vs lunar.js at every stage ${worst.toFixed(3)} km, one point vs barycentre ${one.toExponential(1)} km, other planets ${all.toFixed(3)} km; drawn Venus vs the coast's ${same.toExponential(1)} km; refused ${refused}, ${refMoon}`);
  }
  // 13. reading between samples (engine 0.23.0): near Earth (Hermite), under thrust (acceleration linear between samples), across a kick
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400;
    const cmp = (seg, run) => {   // coastSample at the midpoint of every sample interval vs a direct integration there
      let worst = 0;
      for (let k = 0; k + 1 < seg.ts.length; k += Math.max(1, Math.floor(seg.ts.length / 60))) {
        if (seg.ts[k + 1] === seg.ts[k]) continue;
        const tm = 0.5 * (seg.ts[k] + seg.ts[k + 1]), q = E.integrateCoast({ ...run, t1: tm }), n = q.ts.length - 1;
        worst = Math.max(worst, dist(E.coastSample(seg, tm).pos, q.P[n]) * AU);
      }
      return worst;
    };
    // a. 30 days in Earth's well: an orbit of 60,000 x 400,000 km about Earth
    const ta = 2500, E0 = E.computeStateVectorAnalytic(E.PLANET_ELEMENTS.Earth, ta);
    const rp = 60000, ra = 400000, a = (rp + ra) / 2, vp = Math.sqrt(398600.4 * (2 / rp - 1 / a)) * 86400 / AU;
    const pos = [E0.pos[0] + rp / AU, E0.pos[1], E0.pos[2]], vel = [E0.vel[0], E0.vel[1] + vp, E0.vel[2] + 0.1 * vp];
    const runA = { t0: ta, pos, vel, relativity: false, tol: 1e-13 };
    const segA = E.integrateCoast({ ...runA, t1: ta + 30 });
    const nearA = segA.near.filter((x) => x >= 0).length, mA = cmp(segA, runA);
    // b. a strong push (BepiColombo's: 6e-5 m/s^2) over 120 days on an orbit to 0.28 AU, steps to 4 days: what is
    //    left (~6 km) is the push's displacement under the Sun's gravity gradient (fourth order), not the term
    const k = 86400 / (AU * 1000), rows = [{ t0: tt(d0), t1: tt(d0 + 120), acc: [0, 6e-5 * 86400 * k, 0] }];
    const runB = { t0: tt(d0), pos: s0.pos, vel: s0.vel, relativity: false, planets: false, tol: 1e-13, thrust: { frame: 'rtn', spans: rows, kicks: [] } };
    const segB = E.integrateCoast({ ...runB, t1: tt(d0 + 120) }), mB = cmp(segB, runB);
    const segB0 = { ...segB, A: null }, mB0 = cmp(segB0, runB);
    // c. a 10 m/s kick at day 40: two samples at its time; the read just before it is the coast before it
    const tk = tt(d0 + 40), dv = [0, 10 * k, 0];
    const runC = { t0: tt(d0), pos: s0.pos, vel: s0.vel, relativity: false, planets: false, tol: 1e-13, thrust: { frame: 'rtn', spans: [], kicks: [{ t: tk, dv }] } };
    const segC = E.integrateCoast({ ...runC, t1: tt(d0 + 80) });
    const iK = segC.ts.findIndex((t) => t === tk), two = iK >= 0 && segC.ts[iK + 1] === tk;
    const before = tk - 1e-3, q = E.integrateCoast({ ...runC, t1: before, thrust: null });
    const mC = dist(E.coastSample(segC, before).pos, q.P[q.ts.length - 1]) * AU, mC2 = cmp(segC, runC);
    const segCb = E.integrateCoast({ ...runC, t0: tt(d0 + 80), pos: segC.P[segC.ts.length - 1], vel: segC.V[segC.ts.length - 1], t1: tt(d0) });
    const backTwo = segCb.ts.filter((t) => t === tk).length === 2;
    check('reading between samples: near Earth (Hermite), under thrust (acceleration linear between samples), across a kick (two samples)',
          nearA > 50 && mA < 1 && mB < 10 && mB0 > 50 * mB && two && backTwo && mC < 0.01 && mC2 < 1,
          `Earth's well ${mA.toFixed(3)} km (${nearA} of ${segA.ts.length} samples near); thrust ${mB.toFixed(3)} km (${mB0.toFixed(0)} km without the acceleration term); kick: two samples ${two}/${backTwo} backward, just before it ${mC.toExponential(1)} km, between samples ${mC2.toFixed(3)} km`);
  }
  // 13b. a thrust switch between two samples up to 4 days apart (engine 0.39.2): each side reads its own push, forward, backward,
  //      and blended; so does a step in the craft's area
  {
    const tt = (d) => d + E.ttMinusUtcSeconds(d) / 86400, k = 86400 / (AU * 1000), a = tt(d0), b = tt(d0 + 60);
    const spans = [[11, 24], [31, 52]].map(([p, q]) => ({ t0: tt(d0 + p), t1: tt(d0 + q), acc: [0, 6e-5 * 86400 * k, 0] }));
    const run = { relativity: false, planets: false, tol: 1e-13, thrust: { frame: 'rtn', spans, kicks: [] } };
    const fine = { ...run, maxStepDays: 0.2, dTheta: 0.004 }, S = { t0: a, pos: s0.pos, vel: s0.vel, t1: b };
    const mids = (seg, want) => { let w = 0; for (let i = 0; i + 1 < seg.ts.length; i++) for (const u of [0.25, 0.5, 0.75]) { const t = seg.ts[i] + u * (seg.ts[i + 1] - seg.ts[i]); w = Math.max(w, dist(E.coastSample(seg, t).pos, want(t)) * AU); } return w; };
    const F = E.integrateCoast({ ...run, ...S }), ref = E.integrateCoast({ ...fine, ...S }), z = ref.ts.length - 1;
    const back = { t0: b, pos: ref.P[z], vel: ref.V[z], t1: a }, at = (t) => E.coastSample(ref, t).pos;
    const mF = mids(F, at), mB = mids(E.integrateCoast({ ...run, ...back }), at), mOne = mids({ ...F, B: null }, at);
    const state = (p, v) => ({ fixedPos: p, fixedVel: v });
    const leg = { type: 'lambert', model: 'nbody', departDate: iso(d0), arrivalDate: iso(d0 + 60), fromBody: state(s0.pos, s0.vel), toBody: state(ref.P[z], ref.V[z]) };
    const L = E.solveCoast(leg, { ...run, srp: null, thermal: null, moon: true, bodies: [] }), mL = mids({ ...L, ts: L.tt }, at);
    const areaM2 = [[a, 6000], [tt(d0 + 30), 6000], [tt(d0 + 30), 1]], light = { ...run, thrust: null, srp: { cr: 1.5, areaM2, massKg: 600 } };
    const segA = E.integrateCoast({ ...light, ...S }), iA = segA.ts.indexOf(tt(d0 + 30)), len = (q) => Math.hypot(...q), ratio = len(segA.B[iA]) / len(segA.A[iA]);
    check('reading beside a thrust switch or a step in area: each side has its own push (forward, backward, blend)',
          mF < 5 && mB < 5 && mL < 5 && mOne > 100 && Math.abs(ratio / 6000 - 1) < 1e-6,
          `forward ${mF.toFixed(2)} km, backward ${mB.toFixed(2)} km, blend ${mL.toFixed(2)} km (one push for both sides: ${mOne.toFixed(0)} km); area 6,000 to 1: light before / after ${ratio.toFixed(1)}`);
  }
  // 14-16. the audited flights' own coasts (engine 0.25.0)
  E.setPlanetFixes(FIXES);
  for (const [key, rec] of Object.entries(FLIGHTS)) {
    E.registerFlight(key, rec);
    const raw = E.getRaw(key), idx = raw.legs.map((l, i) => i).filter((i) => E.isNbodyLeg(raw.legs[i]));
    let worstE = 0, worstA = 0, at = '';
    for (const i of idx.filter((k) => Date.parse(raw.legs[k].arrivalDate) - Date.parse(raw.legs[k].departDate) > 36e5))   // not the 10-minute bridges over jumps in Horizons' own record (3,000 km: data issue H4)
      for (const [b, date, off] of [['fromBody', 'departDate', 1e-6], ['toBody', 'arrivalDate', -1e-6]]) {
      const l = raw.legs[i], t = E.daysSinceJ2000(E.parseFlightDate(l[date])), o = E.stateVectorToElements(l[b].fixedPos, l[b].fixedVel);
      const got = E.getCurrentOrbitElements(key, t + off);
      if (!got) continue;               // bound to a body, or a stay
      const de = Math.abs(got.elements.e - o.e), da = Math.abs(got.elements.a - o.a);
      if (de > worstE) { worstE = de; at = `leg ${i} ${l[date]}`; }
      worstA = Math.max(worstA, da);
    }
    check(`${key}: the orbit readout on a coast is the orbit of its Horizons fixes`, idx.length > 0 && worstE < 1e-4 && worstA < 1e-4,
          `${idx.length} coasts, both ends: worst e ${worstE.toExponential(1)}, a ${worstA.toExponential(1)} AU ${at}`);
    const i0 = idx[idx.length - 1], s1 = E.getNbodyLeg(key, i0);
    E.setMoonFixes && E.clearCaches(); E.mergeFlightPart(key, 'info', { note: 'x' });
    const same = E.getNbodyLeg(key, i0) === s1;
    E.registerFlight(key, { ...raw, physical: { ...raw.physical } });
    check(`${key}: a solved coast outlives other data loading, not a change to its craft`, same && E.getNbodyLeg(key, i0) !== s1, `kept ${same}`);
  }
  {
    // a coast across the leap second at the end of 2016-12-31, read between its samples, against a direct integration
    const d = E.daysSinceJ2000(new Date('2017-01-01T00:00:00Z')), leg = coast({ forces: { planets: false, relativity: false, srp: false }, join: 'forward' });
    const la = d - 40, lb = d + 40, X = E.keplerDrift(E.GM_SUN_AU3_DAY2, s0.pos, s0.vel, lb - la + 1 / 86400);
    const l2 = { ...leg, departDate: iso(la), arrivalDate: iso(lb), fromBody: { fixedPos: s0.pos, fixedVel: s0.vel }, toBody: { fixedPos: X.pos, fixedVel: X.vel } };
    const s = E.solveCoast(l2, E.coastForces(flight([]), l2));
    let w = 0;
    for (let t = d - 6; t <= d + 6; t += 0.05) {
      const dt = t - la + (t >= d ? 1 / 86400 : 0);
      w = Math.max(w, dist(E.nbodyLegState(s, t).pos, E.keplerDrift(E.GM_SUN_AU3_DAY2, s0.pos, s0.vel, dt).pos) * AU);
    }
    check('a coast across a leap second reads the integrated path on both sides', w < 0.5, `worst ${w.toFixed(3)} km`);
  }
  // 17. asteroids that pull (engine 0.32.0)
  {
    E.setPlanetFixes(FIXES); E.setSmallBodyFixes(null);
    const g = E.SMALL_BODIES.vesta.gravity, t0 = 4300, r = 3000, KM = 1 / AU, VS = 86400 / AU;
    // Vesta on its own orbit, a fix a day
    const el = E.SMALL_BODIES.vesta.elements, fixes = [];
    for (let t = t0 - 5; t <= t0 + 25; t++) { const s = E.computeSmallBodyStateAnalytic(el, t); fixes.push([t + 2451545, ...s.pos, ...s.vel]); }
    const data = { bodies: { vesta: { fixes, windows: [{ from: t0 - 5, to: t0 + 25, flight: 'x', ca: t0 }] } } };
    E.setSmallBodyFixes(data);
    const pole = E.smallBodyPull('vesta').pole, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const unit = (a) => a.map((x) => x / Math.hypot(...a));
    // a circular orbit 40 degrees from Vesta's equator
    const e1 = unit(cross(pole, [1, 0, 0])), e2 = cross(pole, e1), inc = 40 * Math.PI / 180;
    const w = [0, 1, 2].map((j) => Math.cos(inc) * e2[j] + Math.sin(inc) * pole[j]);
    const v = Math.sqrt(g.gmKm3s2 / r), n = v / r * 86400, tt = (t) => t + E.ttMinusUtcSeconds(t) / 86400;
    const V0 = E.computeSmallBodyState(el, t0), days = 20;
    const fly = (bodies, j2) => {
      const table = E.planetTable(tt(t0), tt(t0 + days), E.PLANET_TABLE_DAYS, true, bodies);
      if (!j2) for (const q of table.small) q.reach = 0;
      return E.integrateCoast({ t0: tt(t0), pos: V0.pos.map((x, j) => x + r * KM * e1[j]), vel: V0.vel.map((x, j) => x + v * VS * w[j]), t1: tt(t0 + days), table, bodies });
    };
    const about = (seg, k) => {
      const c = E.computeSmallBodyState(el, seg.ts[k] - E.ttMinusUtcSeconds(t0) / 86400);
      return { x: seg.P[k].map((q, j) => (q - c.pos[j]) * AU), u: seg.V[k].map((q, j) => (q - c.vel[j]) / VS) };
    };
    // the node's turn about the pole over the run, degrees a day
    const turn = (seg) => {
      const node = (k) => { const s = about(seg, k), h = unit(cross(s.x, s.u)), q = cross(pole, h); return Math.atan2(dot(q, e2), dot(q, e1)); };
      let a = node(seg.ts.length - 1) - node(0);
      a -= 2 * Math.PI * Math.round(a / (2 * Math.PI));
      return a * 180 / Math.PI / days;
    };
    const point = fly(['vesta'], false), full = fly(['vesta'], true), none = fly([], true);
    let far = 0;
    for (let k = 0; k < point.ts.length; k++) far = Math.max(far, Math.abs(Math.hypot(...about(point, k).x) - r));
    const gone = Math.hypot(...about(none, none.ts.length - 1).x);
    const theory = -1.5 * n * g.j2 * (g.radiusKm / r) ** 2 * Math.cos(inc) * 180 / Math.PI, got = turn(full) - turn(point);
    const refuse = (f) => { try { f(); return false; } catch (e) { return true; } };
    const r1 = refuse(() => E.coastForces(flight([], { physical: { smallBodies: ['bennu'] } }), coast({ forces: {} })));
    const r2 = refuse(() => E.integrateCoast({ t0: tt(t0), pos: V0.pos, vel: V0.vel, t1: tt(t0 + 1), bodies: ['vesta'], table: E.planetTable(tt(t0), tt(t0 + 1)) }));
    // through a flight's own leg: kept until its body's fixes change
    const a = { fixedPos: full.P[0], fixedVel: full.V[0] }, last = full.ts.length - 1, b = { fixedPos: full.P[last], fixedVel: full.V[last] };
    E.registerFlight('rock_check', flight([{ type: 'lambert', model: 'nbody', fromBody: a, toBody: b, departDate: iso(t0), arrivalDate: iso(t0 + days), join: 'forward' }],
      { key: 'rock_check', physical: { smallBodies: ['vesta'] } }));
    const s1 = E.getNbodyLeg('rock_check', 0), miss = s1.missKm[0], kept = E.getNbodyLeg('rock_check', 0) === s1;
    E.addSmallBodyFixes(data.bodies);
    const again = E.getNbodyLeg('rock_check', 0) !== s1;
    E.setSmallBodyFixes(null); E.declareSmallBodyFixes(['vesta']);
    const r3 = refuse(() => E.planetTable(tt(t0), tt(t0 + 1), E.PLANET_TABLE_DAYS, true, ['vesta']));
    E.setSmallBodyFixes(null); E.setPlanetFixes(null);
    check('asteroids that pull (physical.smallBodies): a circular orbit about Vesta holds, its plane turns as J2 theory says; refusals; solved again when its fixes change',
          far < 30 && gone > 1e5 && Math.abs(got / theory - 1) < 0.02 && r1 && r2 && r3 && miss < 0.1 && kept && again,
          `radius off by ${far.toFixed(2)} km of ${r} in ${days} d by mass alone (without Vesta ${gone.toFixed(0)} km away); node ${got.toFixed(4)} deg/d, theory ${theory.toFixed(4)}; ` +
          `leg miss ${miss.toExponential(1)} km; refused ${r1}, ${r2}, ${r3}; kept ${kept}, solved again ${again}`);
  }
  // 18. a trial arc that goes through a planet (engine 0.42.1)
  {
    E.setPlanetFixes(FIXES);
    const T = 10600, z = (t, tab) => E.tableBodies(tab, t), kv = 86400 / AU;
    const RKM = { Mercury: 2440.5, Venus: 6051, Earth: 6378.1363, Mars: 3394.2, Jupiter: 71492, Saturn: 60330, Uranus: 25559, Neptune: 24764 };
    const at = (n, tab, t) => {   // the planet's place and velocity
      const k = E.COAST_BODIES.findIndex((q) => q[0] === n) * 3, p = z(t, tab), a = z(t - 1e-3, tab), b = z(t + 1e-3, tab);
      return { p: [0, 1, 2].map((j) => p[k + j]), v: [0, 1, 2].map((j) => (b[k + j] - a[k + j]) / 2e-3) };
    };
    let most = 0, over = [];
    for (const c of E.closeBodies().filter((q) => q.name !== 'Pluto')) for (const q of [0.9, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01]) {
      // a budget by counting the pulls (13 a step): without it a failure takes minutes
      const tab = E.planetTable(T - 4, T + 4), R = RKM[c.name], gm = c.gm * AU ** 3 / 86400 ** 2, rp = q * R, r0 = 30 * R, t0 = T - 1.5;
      let pulls = 0;
      Object.defineProperty(tab, 'close', { get() { if (++pulls > 13 * 1500) throw new Error('over'); return true; } });
      const b = at(c.name, tab, t0), vt = rp * Math.sqrt(100 + 2 * gm / rp) / r0, vr = -Math.sqrt(100 + 2 * gm / r0 - vt * vt);   // 10 km/s from afar
      try {
        const g = E.integrateCoast({ t0, t1: t0 + 3, table: tab, pos: [b.p[0] + r0 / AU, b.p[1], b.p[2]],
          vel: [b.v[0] + vr * kv, b.v[1] + vt * Math.cos(0.4) * kv, b.v[2] + vt * Math.sin(0.4) * kv] });
        most = Math.max(most, g.steps + g.rejected);
      } catch (e) { if (e.message !== 'over') throw e; over.push(c.name + ' ' + q); }
    }
    check('a trial arc through a planet ends in a bounded number of steps, however close to the centre', !over.length && most < 1500,
          `8 planets, 0.9 to 0.01 radii from the centre: at most ${most} steps` + (over.length ? '; over 1500: ' + over.join(', ') : ''));
    // the shape's own pull (all less the point's) straight down
    let jump = 0, half = 0;
    const u = [0.48, 0.6, 0.64];
    for (const n of ['Mercury', 'Venus', 'Earth', 'Mars']) {
      const tab = E.planetTable(T - 1, T + 1), b = at(n, tab, T);
      const shape = (f) => {
        const read = (close) => E.integrateCoast({ t0: T, t1: T + 1e-6, table: { ...tab, close }, pos: b.p.map((x, j) => x + f * RKM[n] / AU * u[j]), vel: b.v }).A[0];
        const p = read(true), w = read(false);
        return p.map((x, j) => x - w[j]);
      };
      const top = shape(1 + 1e-6), low = shape(1 - 1e-6), mid = shape(0.5), size = Math.hypot(...top);
      jump = Math.max(jump, dist(top, low) / size); half = Math.max(half, dist(top.map((x) => x / 2), mid) / size);
    }
    check("below a planet's reference radius the shape's pull falls in proportion to the depth, with no jump at the radius", jump < 1e-4 && half < 1e-4,
          `just above and below: ${jump.toExponential(1)} of it apart; halfway down, off half of it by ${half.toExponential(1)}`);
    E.setPlanetFixes(null);
  }
  return out;
}"""


def main():
    # Flights whose coasts are in data/ (their fixes are Horizons states).
    flights = {}
    for key in ("stereo_a",):
        with open(os.path.join(ROOT, "data", "flights", key + ".json")) as f:
            flights[key] = json.load(f)
    with open(os.path.join(ROOT, "data", "bodies", "planet_fixes.json")) as f:
        fixes = json.load(f)
    res = run_engine_js(JS, {"FLIGHTS": flights, "FIXES": fixes})
    fails = 0
    for r in res:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']}: {r['detail']}")
        fails += not r["ok"]
    print(f"checks: {len(res)}, failed: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
