#!/usr/bin/env python3
"""Self-checks of engine/nbody.js (engine 0.18.0), headless via Playwright.

  1. RKF 7(8) table: each row of a sums to c; the 8th-order weights sum to 1.
  2. Two-body: a star and one planet (e = 0.3), and a massless particle
     (e = 0.6) against Kepler, 20 orbits, both integrators.
  3. Conservation: the Sun and the four giant planets over 100,000 days:
     energy and angular momentum (rkf78: drift; wh: bounded, no trend).
  4. Order: fixed-step rkf78 error ratio for h vs h/2 (8th order: ~256);
     wh (2nd order: ~4).
  5. Time reversal: forward 10,000 days and back recovers the start.
  6. Relativity: a Mercury-like orbit about one solar mass with the 1PN
     term advances its perihelion 42.98"/century (Einstein's value).
  7. Any star system: a 0.4-solar-mass star with three planets from
     orbital elements (no Horizons) runs and conserves energy.
  8. A moving centre of mass (frame 'barycentric', every velocity shifted
     by ~3.5 km/s): wh and rkf78 agree as they do at rest, and the
     centre of mass moves on at its velocity.
  9. Momentum with the 1PN term (the star takes the reaction).
 10. frame 'star' refuses a non-zero star state.
 11. Zonal harmonics (a body's shape): an Earth-like planet with J2-J5,
     a Moon and a low satellite keeps energy (with the zonal potential),
     the angular momentum about its spin axis, and momentum; the node of
     a low orbit regresses at the J2 rate; wh and rkf78 agree with a
     star's J2 on a planet.
 12. Rings (a belt's mass): the analytic ring's potential and pull against
     a sum over 200,000 points on it, thin and softened, inside, outside,
     near the ring, on its axis and far off (there: a point mass); energy
     (with the ring's potential), the angular momentum about its axis and
     momentum kept with a ring on the star; wh and rkf78 agree.
 13. EIH ('eih'): a test particle about a star at rest gets exactly the
     star's Schwarzschild term; an equal-mass binary's periastron advances
     6 pi GM / (c^2 a (1 - e^2)) per orbit (the bodies' own 1PN terms).
 14. Figure (a triaxial body, IAU rotation): J2 alone equals zonal about the
     same pole; with C22 the pull is -grad Phi (numerical gradient);
     momentum kept with a turning figure; the IAU axes (X at node + W).
 15. Tides (DE430 three-band form): without delays the bands sum to one
     degree-2 tide (raised by the moon and by a far star); a delayed
     semidiurnal tide moves a moon out at da/dt = 3 k2 (m/M)(R/a)^5 a n sin 2delta.
 16. wh refuses relativity 'eih', a figure, extra forces and a moving
     zonal pole, and runs a figure switched off.
 17. Field (figure terms, any degree and order): the pull equals a
     numerical gradient of the harmonic potential to degree 6; the simple
     form (J2, C22) equals the same terms.
 18. Moving pole (zonal with a rotation): a still rotation equals the fixed
     pole; a turning one follows the IAU model (rates, periodic terms).
 19. Locked figure: equals an IAU-rotation figure pointed at the host;
     momentum kept.
 20. Tides {k2, lag}: the delay gives Mignard's constant-time-lag pull; the
     simple form equals the three-band form it maps to; lag per raiser.
 21. off: a run with terms switched off equals the system without them.
 22. Radiation pressure (srp, engine 0.16.0): a particle with beta moves
     exactly as Kepler about (1 - beta) GM; {cr, areaM2, massKg} gives
     beta = cr A/m L / (4 pi c GM) (Sun: 7.65e-4 kg/m^2 x cr A/m); off
     ['srp'] equals no srp; wh refuses it; a massive body can't carry it.
 23. Radiation pressure with a changing area and mass (engine 0.18.0):
     schedules [[t, v], ...]; a flat schedule equals the constant; linear
     mass loss and a mass step (two points at one t) equal an independent
     extra force with the same beta(t); scheduleAt holds the ends.
 24. Thermal re-radiation (engine 0.18.0): a plate (absorptance 1, front
     emitting only) on an absorbing craft (cr 1) equals cr 5/3 (Jones et
     al. 2017's diffuse shield); k = [kr, 0, 0] equals beta = kr; the RTN
     terms kt, kn equal an independent extra force; off ['thermal']
     equals none; wh refuses it.
 25. maxStep as a function of the state: every accepted step obeys it.
 26. Thrust, acceleration form (engine 0.19.0): with the star's pull made
     negligible, an inertial span gives x = a t^2 / 2 exactly, switched on
     and off mid-run; no accepted step straddles an edge, forward or back;
     the RTN form equals an independent force on an orbit; off ['thrust']
     equals none; wh refuses it; overlapping spans are refused.
 27. Thrust, force form with isp: the velocity gained is the rocket
     equation's ve ln(m0/m1) and the mass falls by |F| t / ve; massAt
     inside the spans anchors the mass both ways; the acceleration form's
     mass follows the rocket equation; a = F / m in system units.
 28. Thrust laws: a law with a constant magnitude and angles equals the
     constant span it describes; a law with a drifting magnitude and
     turning angles equals an independent force evaluating the same
     formula (RTN, on an orbit); the force law's mass is the exact
     integral |F| dt / ve.
 29. Kicks: an RTN kick equals adding the same delta-v by hand in that
     frame; forward then back returns the start state; a kick at the end
     of a run is in the state there and one at the start of a forward run
     is not (chained runs equal one run); with an isp the mass steps by
     the rocket equation.
 30. Power-limited thrust (engine 0.20.0; Hall and ion engines on solar
     arrays): a powerN law with n = 0 equals the constant force law; on an
     orbit crossing the knee, throttle x min(fmax, f1 r^-n) from the
     craft's own distance equals an independent force; the mass with an
     isp and a distance schedule equals the integral |F| dt / ve.
 31. Radiation pressure on real craft (engine 0.21.0): an area by distance
     ({byR}, a monotone cubic through the points: through them, no
     overshoot; {rPoly}, a power series) equals an independent force with
     that area; a flat {byR}
     equals the constant area form; a plate facing the star equals cr =
     1 + s + 2d/3; a tilted plate equals an independent flat-plate force
     (with its sideways push), a mirrored pair has none and equals its
     independent force; srpBetaAt gives the radial part.
 32. Shadow (engine 0.21.0): shadowFraction against a brute-force count of
     the star's disc (umbra, penumbra, annular, full light); a craft
     orbiting a planet through its shadow equals an independent force with
     that fraction, and differs from the run without shadow; shadow by
     no body (far away) equals none.
 33. Small bodies outside their fixes (smallbodyfixes.js, engine 0.39.1):
     between samples the curve follows the integration within 0.2 of
     1e-5 r, from 0.3 AU out; samples are 16 days apart past 2 AU.
 34. Sunlight's drag on a moving craft (Poynting-Robertson, engine
     0.42.0): an orbit shrinks and rounds at the published rates (Burns,
     Lamy and Soter 1979, eqs. 47 and 48); a tilted plate and lopsided
     heat equal a force worked out from the light as the craft sees it;
     the craft's own heat has no drag; off ['drag'] is the engine without.
 35. A step that ends at a jump in area, mass, or own heat reads the value
     before it, one that starts there the value after (engine 0.42.0),
     forward and backward: the same as two runs with constant values.

    tools/.venv/bin/python tools/check_engine_nbody.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

JS = r"""async () => {
  const N = { ...await import('/engine/nbody.js'), ...await import('/engine/push.js') };
  const out = [];
  const check = (name, ok, detail) => out.push({ name, ok: !!ok, detail });
  const K = 2.9591220828559115e-4; // GM_sun, AU^3/day^2
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

  // 1. table
  const T = N.RKF78_TABLE;
  let rowErr = 0;
  T.a.forEach((row, s) => { const sum = row.reduce((p, q) => p + q, 0); rowErr = Math.max(rowErr, Math.abs(sum - T.c[s])); });
  const bsum = T.b8.reduce((p, q) => p + q, 0);
  check('rkf78 table: rows sum to c, weights to 1', rowErr < 1e-14 && Math.abs(bsum - 1) < 1e-14, `row ${rowErr.toExponential(1)}, b ${Math.abs(bsum - 1).toExponential(1)}`);

  // 2. two-body against Kepler
  const gmP = 1e-3 * K;
  const def = { star: { name: 'S', gm: K }, bodies: [{ name: 'P', gm: gmP, elements: { a: 1.3, e: 0.3, i: 0.2, Om: 0.7, w: 1.1, M: 0.4 } }],
                particles: [{ name: 'x', elements: { a: 0.8, e: 0.6, i: 0.5, Om: 2.0, w: 0.3, M: 2.5 } }] };
  const sys = N.makeSystem(def);
  const P1 = 2 * Math.PI * Math.sqrt(1.3 ** 3 / (K + gmP));
  const t1 = 20 * P1;
  const p0 = N.bodyState(sys, 'P', 'S');
  for (const [m, o] of [['rkf78', { tol: 1e-13 }], ['wh', { step: P1 / 400 }]]) {
    const s = N.integrate(sys, t1, { method: m, ...o });
    const pk = N.keplerDrift(K + gmP, p0.pos, p0.vel, t1).pos, pe = N.bodyState(s, 'P', 'S').pos;
    // the particle feels the planet; compare it in a run without the planet
    const sx = N.integrate(N.makeSystem({ ...def, bodies: [] }), t1, { method: m, ...o });
    const x0 = N.bodyState(N.makeSystem({ ...def, bodies: [] }), 'x', 'S');
    const xk = N.keplerDrift(K, x0.pos, x0.vel, t1).pos, xe = N.bodyState(sx, 'x', 'S').pos;
    const eP = dist(pk, pe) / 1.3, eX = dist(xk, xe) / 0.8;
    const lim = m === 'rkf78' ? [1e-9, 1e-9] : [1e-4, 1e-10]; // wh: the star's jump term costs ~mu h^2 on a massive planet; a lone particle is Kepler to rounding
    check(`two-body vs Kepler (${m}, 20 orbits): planet, particle`, eP < lim[0] && eX < lim[1], `relative ${eP.toExponential(2)}, ${eX.toExponential(2)}`);
  }

  // 3. conservation, Sun + giants (barycentric states near J2000)
  const giants = {
    star: { name: 'Sun', gm: K },
    bodies: [
      { name: 'Jupiter', gm: K / 1047.3486, elements: { a: 5.2026, e: 0.0484, i: 0.0228, Om: 1.7536, w: 4.7799, M: 0.3473 } },
      { name: 'Saturn', gm: K / 3497.898, elements: { a: 9.5549, e: 0.0555, i: 0.0434, Om: 1.9838, w: 5.9235, M: 5.5323 } },
      { name: 'Uranus', gm: K / 22902.98, elements: { a: 19.2184, e: 0.0464, i: 0.0135, Om: 1.2918, w: 1.6849, M: 2.4834 } },
      { name: 'Neptune', gm: K / 19412.24, elements: { a: 30.1104, e: 0.0095, i: 0.0309, Om: 2.3001, w: 4.6359, M: 4.4718 } },
    ] };
  const g = N.makeSystem(giants);
  const E0 = N.energy(g), L0 = N.angularMomentum(g), Ln = Math.hypot(...L0);
  {
    let maxE = 0, maxL = 0;
    const s = N.integrate(g, 1e5, { method: 'rkf78', tol: 1e-12, onStep: (q) => {
      maxE = Math.max(maxE, Math.abs(N.energy(q) / E0 - 1));
      const L = N.angularMomentum(q); maxL = Math.max(maxL, Math.hypot(L[0] - L0[0], L[1] - L0[1], L[2] - L0[2]) / Ln);
    } });
    check('rkf78 conservation, Sun + giants, 100,000 d', maxE < 1e-10 && maxL < 1e-11, `|dE/E| ${maxE.toExponential(2)}, |dL/L| ${maxL.toExponential(2)}, ${s.stats.steps} steps`);
  }
  {
    // wh: sample the energy error every 1,000 days; bounded, no trend
    let s = g, errs = [];
    for (let k = 1; k <= 100; k++) { s = N.integrate(s, k * 1000, { method: 'wh', step: 20 }); errs.push(Math.abs(N.energy(s) / E0 - 1)); }
    const first = Math.max(...errs.slice(0, 50)), second = Math.max(...errs.slice(50));
    const L = N.angularMomentum(s), dL = Math.hypot(L[0] - L0[0], L[1] - L0[1], L[2] - L0[2]) / Ln;
    check('wh conservation, Sun + giants, 100,000 d (20 d step)', second < 1e-6 && second < 3 * first && dL < 1e-11,
          `|dE/E| max ${first.toExponential(2)} then ${second.toExponential(2)}, |dL/L| ${dL.toExponential(2)}`);
  }

  // 4. order of convergence (positions after 2,000 days, against a tight run)
  {
    const ref = N.integrate(g, 2000, { method: 'rkf78', tol: 1e-15 });
    const err = (s) => Math.max(...['Jupiter', 'Saturn'].map((n) => dist(N.bodyState(s, n).pos, N.bodyState(ref, n).pos)));
    const r1 = err(N.integrate(g, 2000, { method: 'rkf78', fixed: 200 })), r2 = err(N.integrate(g, 2000, { method: 'rkf78', fixed: 100 }));
    check('rkf78 order (fixed 200 d vs 100 d steps)', r1 / r2 > 100, `error ${r1.toExponential(2)} -> ${r2.toExponential(2)}, ratio ${(r1 / r2).toFixed(0)} (8th order: 256)`);
    const w1 = err(N.integrate(g, 2000, { method: 'wh', step: 50 })), w2 = err(N.integrate(g, 2000, { method: 'wh', step: 25 }));
    check('wh order (50 d vs 25 d steps)', w1 / w2 > 3 && w1 / w2 < 5, `error ${w1.toExponential(2)} -> ${w2.toExponential(2)}, ratio ${(w1 / w2).toFixed(2)} (2nd order: 4)`);
  }

  // 5. time reversal
  {
    const f = N.integrate(g, 1e4, { method: 'rkf78', tol: 1e-13 }), b = N.integrate(f, 0, { method: 'rkf78', tol: 1e-13 });
    const e = Math.max(...g.names.map((n) => dist(N.bodyState(b, n).pos, N.bodyState(g, n).pos)));
    const fw = N.integrate(g, 1e4, { method: 'wh', step: 10 }), bw = N.integrate(fw, 0, { method: 'wh', step: 10 });
    const ew = Math.max(...g.names.map((n) => dist(N.bodyState(bw, n).pos, N.bodyState(g, n).pos)));
    check('time reversal, 10,000 d out and back', e < 1e-10 && ew < 1e-10, `rkf78 ${e.toExponential(2)} AU, wh ${ew.toExponential(2)} AU`);
  }

  // 6. relativity: perihelion advance of a Mercury-like orbit
  {
    const a = 0.387098, e = 0.205630, years = 100;
    const sysM = N.makeSystem({ star: { name: 'Sun', gm: K }, particles: [{ name: 'M', elements: { a, e, i: 0, Om: 0, w: 0, M: 0 } }] });
    const peri = (s) => { const { pos: r, vel: v } = N.bodyState(s, 'M', 'Sun'); const rn = Math.hypot(...r), rv = r[0] * v[0] + r[1] * v[1] + r[2] * v[2], v2 = v[0] ** 2 + v[1] ** 2 + v[2] ** 2;
      const ev = [0, 1].map((j) => ((v2 - K / rn) * r[j] - rv * v[j]) / K); return Math.atan2(ev[1], ev[0]); };
    const T = years * 365.25;
    const s = N.integrate(sysM, T, { method: 'rkf78', tol: 1e-14, relativity: true });
    const adv = (peri(s) - peri(sysM)) * 206264.806;
    const expect = 6 * Math.PI * K / ((299792.458 * 86400 / 149597870.7) ** 2 * a * (1 - e * e)) * (T / (2 * Math.PI * Math.sqrt(a ** 3 / K))) * 206264.806;
    check('relativity: perihelion advance per century', Math.abs(adv / expect - 1) < 0.01, `${adv.toFixed(2)}" (expected ${expect.toFixed(2)}")`);
    const w = N.integrate(sysM, T, { method: 'wh', step: 0.5, relativity: true });
    const advW = (peri(w) - peri(sysM)) * 206264.806;
    check('relativity (wh, 0.5 d step)', Math.abs(advW / expect - 1) < 0.02, `${advW.toFixed(2)}"`);
  }

  // 7. a star system with no ephemeris
  {
    const Ks = 0.4 * K;
    const exo = N.makeSystem({ star: { name: 'Star', gm: Ks }, bodies: [
      { name: 'b', gm: 3e-6 * K, elements: { a: 0.03, e: 0.01, i: 0, Om: 0, w: 0, M: 0 } },
      { name: 'c', gm: 9e-6 * K, elements: { a: 0.07, e: 0.05, i: 0.02, Om: 1, w: 2, M: 1 } },
      { name: 'd', gm: 3e-4 * K, elements: { a: 0.6, e: 0.2, i: 0.05, Om: 3, w: 1, M: 4 } } ] });
    const e0 = N.energy(exo);
    const s = N.integrate(exo, 3650, { method: 'rkf78', tol: 1e-12 });
    const w = N.integrate(exo, 3650, { method: 'wh', step: 0.05 });
    const dE = Math.abs(N.energy(s) / e0 - 1), dW = Math.abs(N.energy(w) / e0 - 1);
    const sep = dist(N.bodyState(s, 'd').pos, N.bodyState(w, 'd').pos);
    check('exoplanet system (0.4 solar masses, 3 planets), 10 years', dE < 1e-10 && dW < 1e-6 && sep < 1e-4,
          `rkf78 |dE/E| ${dE.toExponential(2)} (${s.stats.steps} steps), wh ${dW.toExponential(2)}; planet d rkf78 vs wh ${sep.toExponential(2)} AU`);
  }
  // 8. a moving centre of mass
  {
    const base = { star: { name: 'S', gm: K }, bodies: [
        { name: 'E', gm: K / 332946, elements: { a: 1.0, e: 0.0167, i: 0, Om: 0, w: 1.8, M: 0.3 } },
        { name: 'J', gm: K / 1047.35, elements: { a: 5.2026, e: 0.0484, i: 0.0228, Om: 1.7536, w: 4.7799, M: 0.3473 } } ],
      particles: [ { name: 'p', elements: { a: 2.5, e: 0.5, i: 0.1, Om: 0.3, w: 0.2, M: 1.0 } } ] };
    const rest = N.makeSystem(base), moved = N.cloneSystem(rest);
    const dv = [0.002, -0.001, 0.0005], dx = [0.3, 0.1, -0.2];
    for (let k = 0; k < moved.names.length; k++) for (let j = 0; j < 3; j++) { moved.v[3 * k + j] += dv[j]; moved.x[3 * k + j] += dx[j]; }
    const T = 3650, AUkm = 149597870.7, sep = (sys) => {
      const r = N.integrate(sys, T, { method: 'rkf78', tol: 1e-13 }), w = N.integrate(sys, T, { method: 'wh', step: 0.5 });
      return { r, w, d: Math.max(...['E', 'J', 'p'].map((nm) => dist(N.bodyState(r, nm, 'S').pos, N.bodyState(w, nm, 'S').pos))) * AUkm };
    };
    const a = sep(rest), b = sep(moved);
    const c = N.centreOfMass(b.w), want = dx.map((q, j) => q + dv[j] * T);
    const comErr = Math.max(dist(c.pos, want), dist(N.centreOfMass(b.r).pos, want)) * AUkm;
    // and the absolute (not heliocentric) states agree with the rest run shifted
    const absErr = dist(N.bodyState(b.w, 'J').pos, N.bodyState(a.w, 'J').pos.map((q, j) => q + want[j])) * AUkm;
    check("wh with a moving centre of mass (frame 'barycentric', 3.5 km/s), 10 years", Math.abs(b.d - a.d) < 0.01 && comErr < 1e-3 && absErr < 1e-3,
          `wh vs rkf78 ${b.d.toFixed(3)} km (at rest ${a.d.toFixed(3)} km); centre of mass ${comErr.toExponential(1)} km, Jupiter vs shifted rest run ${absErr.toExponential(1)} km`);
  }

  // 9. momentum with the 1PN term
  {
    const mom = (s) => { const P = [0, 0, 0]; for (let k = 0; k < s.nMassive; k++) for (let j = 0; j < 3; j++) P[j] += s.gm[k] * s.v[3 * k + j]; return P; };
    const scale = g.gm.slice(1, g.nMassive).reduce((p, q) => p + q * 0.01, 0); // ~ sum GM |v|
    const P0 = mom(g), r = N.integrate(g, 36525, { method: 'rkf78', tol: 1e-13, relativity: true }), w = N.integrate(g, 36525, { method: 'wh', step: 10, relativity: true });
    const dr = dist(mom(r), P0) / scale, dw = dist(mom(w), P0) / scale;
    check('momentum with 1PN, Sun + giants, 100 years', dr < 1e-12 && dw < 1e-12, `relative change rkf78 ${dr.toExponential(1)}, wh ${dw.toExponential(1)}`);
  }

  // 10. frame 'star' refuses a star state
  {
    let threw = false;
    try { N.makeSystem({ star: { name: 'S', gm: K, pos: [1, 0, 0] }, bodies: [] }); } catch (e) { threw = true; }
    check("frame 'star' refuses a non-zero star state", threw, threw ? 'refused' : 'accepted');
  }

  // 11. zonal harmonics: an Earth-like planet (J2..J5) with a Moon and a low particle
  {
    const GE = 8.887692e-10, GMo = GE / 81.3006, RE = 6378.1366 / 149597870.7;   // AU^3/d^2, AU
    const eps = 23.4392911 * Math.PI / 180, pole = [0, Math.sin(eps), Math.cos(eps)];   // north pole at ecliptic longitude 90 (tools/check_frames.py)
    const J = [1.08262539e-3, -2.53241e-6, -1.619898e-6, -2.277345e-7];
    const planet = (zonal) => ({ star: { name: 'E', gm: GE, ...(zonal ? { zonal: { R: RE, J: zonal, pole } } : {}) },
      bodies: [{ name: 'Mo', gm: GMo, elements: { a: 384400 / 149597870.7, e: 0.055, i: 0.3, Om: 0.4, w: 1.0, M: 0.2 } }],
      particles: [{ name: 'sat', elements: { a: 3 * RE, e: 0.01, i: 0.9, Om: 0.5, w: 0.3, M: 0 } }] });
    // a. energy is conserved with the zonal potential (checks the force is its gradient, all four terms)
    const s0 = N.makeSystem(planet(J)), E0 = N.energy(s0);
    let maxE = 0;
    const s1 = N.integrate(s0, 3650, { method: 'rkf78', tol: 1e-13, onStep: (q) => { maxE = Math.max(maxE, Math.abs(N.energy(q) / E0 - 1)); } });
    const Lz = (s) => { const L = N.angularMomentum(s); return L[0] * pole[0] + L[1] * pole[1] + L[2] * pole[2]; };
    const dLz = Math.abs(Lz(s1) / Lz(s0) - 1);
    // and the momentum (the reaction on the planet)
    const mom = (s) => [0, 1, 2].map((j) => s.gm[0] * s.v[j] + s.gm[1] * s.v[3 + j]);
    const p0 = mom(s0), p1 = mom(s1), dp = dist(p0, p1) / (GMo * 0.0006);
    check('zonal J2-J5: energy, spin-axis angular momentum and momentum kept (Earth + Moon, 10 years)', maxE < 1e-11 && dLz < 1e-11 && dp < 1e-11,
          `|dE/E| ${maxE.toExponential(2)}, |dLz/Lz| ${dLz.toExponential(2)}, momentum ${dp.toExponential(1)}`);
    // b. the node of a low orbit regresses at the J2 rate -3/2 n J2 (R/p)^2 cos i
    const node = (s) => { const { pos: r, vel: v } = N.bodyState(s, 'sat', 'E');
      const h = [r[1] * v[2] - r[2] * v[1], r[2] * v[0] - r[0] * v[2], r[0] * v[1] - r[1] * v[0]];
      // node in the planet's equator: pole frame (e1 = x, e2 = pole x e1)
      const e1 = [1, 0, 0], e2 = [pole[1] * 0 - pole[2] * 0, pole[2] * 1 - pole[0] * 0, pole[0] * 0 - pole[1] * 1];
      const nv = [pole[1] * h[2] - pole[2] * h[1], pole[2] * h[0] - pole[0] * h[2], pole[0] * h[1] - pole[1] * h[0]];
      return Math.atan2(nv[0] * e2[0] + nv[1] * e2[1] + nv[2] * e2[2], nv[0] * e1[0] + nv[1] * e1[1] + nv[2] * e1[2]); };
    const one = N.makeSystem({ ...planet([J[0]]), bodies: [] });
    const days = 30, sJ = N.integrate(one, days, { method: 'rkf78', tol: 1e-13 });
    let dO = node(sJ) - node(one); dO = Math.atan2(Math.sin(dO), Math.cos(dO));
    const a = 3 * RE, e = 0.01, nm = Math.sqrt(GE / a ** 3);
    // inclination to the equator: the elements are in the system frame, so measure it
    const { pos: r0, vel: v0 } = N.bodyState(one, 'sat', 'E');
    const h0 = [r0[1] * v0[2] - r0[2] * v0[1], r0[2] * v0[0] - r0[0] * v0[2], r0[0] * v0[1] - r0[1] * v0[0]];
    const ci = (h0[0] * pole[0] + h0[1] * pole[1] + h0[2] * pole[2]) / Math.hypot(...h0);
    const want = -1.5 * nm * J[0] * (RE / (a * (1 - e * e))) ** 2 * ci * days;
    check('zonal J2: node regression of a low orbit (3 Earth radii, 30 days)', Math.abs(dO / want - 1) < 0.01,
          `${(dO * 180 / Math.PI).toFixed(4)} deg (J2 theory ${(want * 180 / Math.PI).toFixed(4)} deg)`);
    // c. wh and rkf78 agree with the zonal kick (a star's J2 on a planet: the star's share dropped in wh)
    const sunJ2 = N.makeSystem({ star: { name: 'S', gm: K, zonal: { R: 0.1, J: [1e-3], pole: [0, 0.1, Math.sqrt(0.99)] } },
      bodies: [{ name: 'P', gm: K / 3e5, elements: { a: 0.4, e: 0.2, i: 0.3, Om: 1, w: 2, M: 0 } },
               { name: 'Q', gm: K / 1e3, elements: { a: 3, e: 0.05, i: 0.05, Om: 0, w: 0, M: 1 } }] });
    const r = N.integrate(sunJ2, 3650, { method: 'rkf78', tol: 1e-13 }), w = N.integrate(sunJ2, 3650, { method: 'wh', step: 0.05 });
    const rn = N.integrate({ ...sunJ2, zonal: [] }, 3650, { method: 'rkf78', tol: 1e-13 });
    const AUkm = 149597870.7, dw = dist(N.bodyState(r, 'P', 'S').pos, N.bodyState(w, 'P', 'S').pos) * AUkm;
    const effect = dist(N.bodyState(r, 'P', 'S').pos, N.bodyState(rn, 'P', 'S').pos) * AUkm;
    check("zonal in wh: a star's J2 on a planet, wh (0.05 d) vs rkf78, 10 years", dw < 0.01 * effect,
          `wh vs rkf78 ${dw.toFixed(1)} km; the J2 moves the planet ${effect.toFixed(0)} km`);
  }

  // 12. rings: analytic against a sum over points, then conservation and wh
  {
    const a = 2.6, G = 1e-3 * K, pole = [0.1, -0.2, 0.97], pn = Math.hypot(...pole), nh = pole.map((q) => q / pn);
    // two unit vectors in the ring's plane
    const t = [1, 0, 0], d0 = t[0] * nh[0];
    let e1 = [t[0] - d0 * nh[0], -d0 * nh[1], -d0 * nh[2]]; const l1 = Math.hypot(...e1); e1 = e1.map((q) => q / l1);
    const e2 = [nh[1] * e1[2] - nh[2] * e1[1], nh[2] * e1[0] - nh[0] * e1[2], nh[0] * e1[1] - nh[1] * e1[0]];
    const NPT = 200000, eps = 1e-300;
    let worst = 0, worstV = 0, lines = [];
    for (const soft of [0, 0.15]) {
      for (const [rho, z, label] of [[0.5 * a, 0.1 * a, 'inside'], [2 * a, 0.3 * a, 'outside'], [1.05 * a, 0.02 * a, 'near'],
                                     [0, 0.5 * a, 'axis'], [50 * a, 3 * a, 'far']]) {
        const c = [0.3, -0.1, 0.05];   // the host is off the origin
        const p = [0, 1, 2].map((j) => c[j] + rho * e1[j] + z * nh[j]);
        const sysR = N.makeSystem({ star: { name: 'S', gm: eps, pos: c, vel: [0, 0, 0], rings: [{ a, gm: G, pole, soft }] },
                                    bodies: [], particles: [{ name: 'x', pos: p, vel: [0, 0, 0] }], frame: 'barycentric' });
        const acc = N.accelerations(sysR, sysR.x, sysR.v, new Float64Array(6));
        const an = [acc[3], acc[4], acc[5]], Van = N.ringPotential(sysR, p);
        const bf = [0, 0, 0]; let Vbf = 0;
        for (let q = 0; q < NPT; q++) {
          const ph = 2 * Math.PI * (q + 0.5) / NPT, cs = Math.cos(ph), sn = Math.sin(ph);
          const dd = [0, 1, 2].map((j) => c[j] + a * (cs * e1[j] + sn * e2[j]) - p[j]);
          const r2 = dd[0] ** 2 + dd[1] ** 2 + dd[2] ** 2 + soft * soft, r = Math.sqrt(r2);
          for (let j = 0; j < 3; j++) bf[j] += G / NPT * dd[j] / (r2 * r);
          Vbf -= G / NPT / r;
        }
        const ea = dist(an, bf) / Math.hypot(...bf), eV = Math.abs(Van / Vbf - 1);
        worst = Math.max(worst, ea); worstV = Math.max(worstV, eV);
        if (label === 'far') {   // far off, the ring pulls like a point mass at its centre
          const dd = [0, 1, 2].map((j) => c[j] - p[j]), r = Math.hypot(...dd);
          lines.push(`far vs point mass ${(dist(an, dd.map((q) => G * q / r ** 3)) / (G / r ** 2)).toExponential(1)}`);
        }
      }
    }
    check('ring: pull and potential against 200,000 points (thin and softened; inside, outside, near, axis, far)',
          worst < 1e-9 && worstV < 1e-9, `pull ${worst.toExponential(1)}, potential ${worstV.toExponential(1)}; ${lines.join(', ')}`);

    // conservation: a star with a heavy tilted ring, a planet inside it, one outside, a particle crossing its plane
    const def = { star: { name: 'S', gm: K, rings: [{ a, gm: 1e-2 * K, pole, soft: 0.1 }] },
      bodies: [{ name: 'P', gm: 1e-5 * K, elements: { a: 1.5, e: 0.1, i: 0.2, Om: 0.3, w: 0.4, M: 0 } },
               { name: 'Q', gm: 1e-3 * K, elements: { a: 5.2, e: 0.05, i: 0.1, Om: 1, w: 2, M: 1 } }],
      particles: [{ name: 'x', elements: { a: 2.6, e: 0.3, i: 0.4, Om: 0, w: 0, M: 2 } }] };
    const s0 = N.makeSystem(def), E0 = N.energy(s0);
    let maxE = 0;
    const s1 = N.integrate(s0, 20000, { method: 'rkf78', tol: 1e-13, onStep: (q) => { maxE = Math.max(maxE, Math.abs(N.energy(q) / E0 - 1)); } });
    const Lz = (s) => { const L = N.angularMomentum(s); return L[0] * nh[0] + L[1] * nh[1] + L[2] * nh[2]; };
    const mom = (s) => [0, 1, 2].map((j) => s.gm.reduce((acc, g, k) => acc + g * s.v[3 * k + j], 0));
    const dLz = Math.abs(Lz(s1) / Lz(s0) - 1), dp = dist(mom(s0), mom(s1)) / (1e-3 * K * 0.0076);
    check('ring: energy, axial angular momentum and momentum kept (heavy tilted ring on the star, 55 years)', maxE < 1e-11 && dLz < 1e-11 && dp < 1e-11,
          `|dE/E| ${maxE.toExponential(2)}, |dLz/Lz| ${dLz.toExponential(2)}, momentum ${dp.toExponential(1)}`);
    const rk = N.integrate(s0, 3650, { method: 'rkf78', tol: 1e-13 }), whs = N.integrate(s0, 3650, { method: 'wh', step: 0.5 });
    const none = N.integrate({ ...s0, rings: [] }, 3650, { method: 'rkf78', tol: 1e-13 });
    const AUkm = 149597870.7, dw = dist(N.bodyState(rk, 'P', 'S').pos, N.bodyState(whs, 'P', 'S').pos) * AUkm;
    const effect = dist(N.bodyState(rk, 'P', 'S').pos, N.bodyState(none, 'P', 'S').pos) * AUkm;
    check('ring in wh: wh (0.5 d) vs rkf78, 10 years', dw < 0.01 * effect, `wh vs rkf78 ${dw.toFixed(1)} km; the ring moves the inner planet ${effect.toFixed(0)} km`);
  }

  // 13. EIH: the test-particle limit, and a binary's periastron advance
  {
    const s = N.makeSystem({ star: { name: 'S', gm: K }, bodies: [],
      particles: [{ name: 'x', elements: { a: 0.39, e: 0.2, i: 0.1, Om: 0.3, w: 0.5, M: 1 } }] });
    const a1 = N.accelerations(s, s.x, s.v, new Float64Array(6), true), a2 = N.accelerations(s, s.x, s.v, new Float64Array(6), 'eih');
    const an = N.accelerations(s, s.x, s.v, new Float64Array(6), false);
    const d1 = [3, 4, 5].map((q) => a1[q] - an[q]), d2 = [3, 4, 5].map((q) => a2[q] - an[q]);
    const rel = dist(d1, d2) / Math.hypot(...d1);
    check("eih: a test particle about a star at rest gets the star's 1PN (Schwarzschild) term", rel < 1e-9,
          `|eih - schwarzschild| / 1PN term ${rel.toExponential(1)}`);
    // two equal masses: the relative orbit's periastron advances 6 pi G M / (c^2 a (1 - e^2)) per orbit (M the total);
    // c is lowered so the advance is large; measured from the Laplace-Runge-Lenz vector after whole orbits
    const c = 30, a = 0.3, e = 0.3, M = K;
    const bin = N.makeSystem({ star: { name: 'A', gm: M / 2 }, bodies: [{ name: 'B', gm: M / 2, elements: { a, e, i: 0, Om: 0, w: 0, M: 0 } }], c });
    const P = 2 * Math.PI * Math.sqrt(a ** 3 / M), orbits = 60;
    const peri = (q) => { const { pos: r, vel: v } = N.bodyState(q, 'B', 'A'), rn = Math.hypot(...r), rv = r[0] * v[0] + r[1] * v[1];
      const v2 = v[0] ** 2 + v[1] ** 2, ex = (v2 - M / rn) * r[0] - rv * v[0], ey = (v2 - M / rn) * r[1] - rv * v[1];
      return Math.atan2(ey, ex); };
    const b1 = N.integrate(bin, orbits * P, { method: 'rkf78', tol: 1e-14, relativity: 'eih' });
    const b0 = N.integrate(bin, orbits * P, { method: 'rkf78', tol: 1e-14 });
    let dw = peri(b1) - peri(b0); dw = Math.atan2(Math.sin(dw), Math.cos(dw));
    const want = orbits * 6 * Math.PI * M / (c * c * a * (1 - e * e));
    check('eih: an equal-mass binary advances its periastron 6 pi GM/(c^2 a (1-e^2)) per orbit', Math.abs(dw / want - 1) < 0.02,
          `${(dw * 180 / Math.PI).toFixed(5)} deg in ${orbits} orbits (theory ${(want * 180 / Math.PI).toFixed(5)})`);
  }

  // 14. figure: J2 alone equals zonal; the pull is -grad Phi; momentum kept; IAU axes
  {
    const R = 0.01, DEG = Math.PI / 180, ra = 40, de = 60;
    const pole = [Math.cos(de * DEG) * Math.cos(ra * DEG), Math.cos(de * DEG) * Math.sin(ra * DEG), Math.sin(de * DEG)];
    const rot = { ra: [ra, 0], dec: [de, 0], W: [10, 3] };
    const pts = [[0.03, 0.01, -0.02], [-0.05, 0.02, 0.04], [0.002, -0.04, 0.01]];
    const mk = (body) => N.makeSystem({ star: { name: 'S', gm: K, ...body }, bodies: [],
      particles: pts.map((p, q) => ({ name: 'p' + q, pos: p, vel: [0, 0, 0] })) });
    const sz = mk({ zonal: { R, J: [1e-3], pole } }), sf = mk({ figure: { R, J2: 1e-3, rotation: rot } });
    const az = N.accelerations(sz, sz.x, sz.v, new Float64Array(12)), af = N.accelerations(sf, sf.x, sf.v, new Float64Array(12), false, 7.3);
    let worst = 0;
    for (let q = 1; q <= 3; q++) worst = Math.max(worst, dist(az.slice(3 * q, 3 * q + 3), af.slice(3 * q, 3 * q + 3)) / Math.hypot(...az.slice(3 * q, 3 * q + 3)));
    // with C22: against a numerical gradient of Phi = -GM R^2 [-J2 (3z^2 - r^2)/(2r^5) + 3 C22 (x^2 - y^2)/r^5] in body axes
    const C22 = 4e-4, t = 7.3, fig = { R, J2: 1e-3, C22, rotation: rot };
    const sc = mk({ figure: fig }), s0 = mk({});
    const a0 = N.accelerations(s0, s0.x, s0.v, new Float64Array(12)), ac = N.accelerations(sc, sc.x, sc.v, new Float64Array(12), false, t).map((q, j) => q - a0[j]);   // the figure's share
    const ax = N.figureAxes({ rot, jd0: 2451545.0, M: null }, t);
    const Phi = (p) => { const b = ax.map((A) => A[0] * p[0] + A[1] * p[1] + A[2] * p[2]), r2 = b[0] ** 2 + b[1] ** 2 + b[2] ** 2, r5 = r2 * r2 * Math.sqrt(r2);
      return -K * R * R * (-1e-3 * (3 * b[2] ** 2 - r2) / (2 * r5) + 3 * C22 * (b[0] ** 2 - b[1] ** 2) / r5); };
    let wg = 0;
    pts.forEach((p, q) => {
      const g = [0, 1, 2].map((j) => { const h = 1e-6, u = p.slice(), w = p.slice(); u[j] += h; w[j] -= h; return -(Phi(u) - Phi(w)) / (2 * h); });
      wg = Math.max(wg, dist(g, ac.slice(3 * q + 3, 3 * q + 6)) / Math.hypot(...g));
    });
    // momentum: a planet with a turning triaxial figure and a heavy moon
    const pm = N.makeSystem({ star: { name: 'S', gm: K, figure: { R, J2: 1e-3, C22, rotation: { ra: [0, 0], dec: [80, 0], W: [0, 50] } } },
      bodies: [{ name: 'm', gm: 0.05 * K, elements: { a: 0.04, e: 0.1, i: 0.3, Om: 0, w: 0, M: 0 } }] });
    const mom = (s) => [0, 1, 2].map((j) => s.gm.reduce((acc, g, k) => acc + g * s.v[3 * k + j], 0));
    const pm1 = N.integrate(pm, 30, { method: 'rkf78', tol: 1e-13 }), dp = dist(mom(pm), mom(pm1)) / (0.05 * K * Math.hypot(...pm.v.slice(3, 6)));
    // IAU axes: pole at dec 90, ra 0: X at ra = 90 deg + W on the equator
    const A90 = N.figureAxes({ rot: { ra: [0, 0], dec: [90, 0], W: [30, 0] }, jd0: 2451545.0, M: null }, 0);
    const dX = dist(A90[0], [Math.cos(120 * DEG), Math.sin(120 * DEG), 0]);
    check('figure: J2 alone equals zonal; with C22 the pull is -grad Phi; momentum kept; IAU axes (X at node + W)',
          worst < 1e-12 && wg < 1e-7 && dp < 1e-11 && dX < 1e-12,
          `vs zonal ${worst.toExponential(1)}, vs grad ${wg.toExponential(1)}, momentum ${dp.toExponential(1)}, axes ${dX.toExponential(1)}`);
  }

  // 15. tides: the bands sum to one tide without delays; a delayed tide moves the moon out at the theory's rate
  {
    const GE = K, Gm = 0.01 * K, Gs = 50 * K, R = 0.002, pole = [0.1, 0.2, 0.97];
    const td = (lagO, lagR, k = [0.3, 0.3, 0.3]) => ({ R, k, tauO: lagO, tauR: lagR, spin: 5, pole, raisers: ['m', 's'], on: ['m'] });
    const def = (tides) => ({ star: { name: 'E', gm: GE, tides }, bodies: [{ name: 'm', gm: Gm, elements: { a: 0.01, e: 0.1, i: 0.4, Om: 0.2, w: 0.3, M: 1 } },
                                                                         { name: 's', gm: Gs, elements: { a: 1.5, e: 0, i: 0.1, Om: 1, w: 0, M: 2 } }] });
    const s0 = N.makeSystem(def(td([0, 0, 0], [0, 0, 0]))), sn = N.makeSystem(def(null));
    const at = N.accelerations(s0, s0.x, s0.v, new Float64Array(9)), an = N.accelerations(sn, sn.x, sn.v, new Float64Array(9));
    const relA = [0, 1, 2].map((j) => (at[3 + j] - an[3 + j]) - (at[j] - an[j]));   // m relative to E
    const r = [0, 1, 2].map((j) => s0.x[3 + j] - s0.x[j]), r2 = r[0] ** 2 + r[1] ** 2 + r[2] ** 2, rn = Math.sqrt(r2);
    const want = [0, 0, 0];
    for (const [T, G] of [[1, Gm], [2, Gs]]) {   // one tide: 3 k2 GM_T R^5 / (2 r*^5 r^5) [2 (r*.r) r* + (r*^2 - 5 (r*.r)^2 / r^2) r] x (m_E + m_m)/m_E
      const rs = [0, 1, 2].map((j) => s0.x[3 * T + j] - s0.x[j]), rs2 = rs[0] ** 2 + rs[1] ** 2 + rs[2] ** 2, rr = rs[0] * r[0] + rs[1] * r[1] + rs[2] * r[2];
      const f = 1.5 * 0.3 * G * R ** 5 / (rs2 ** 2.5 * r2 ** 2.5) * (GE + Gm) / GE;
      for (let j = 0; j < 3; j++) want[j] += f * (2 * rr * rs[j] + (rs2 - 5 * rr * rr / r2) * r[j]);
    }
    const e1 = dist(relA, want) / Math.hypot(...want);
    // a delayed semidiurnal tide on a circular equatorial orbit: da/dt = 3 k2 (m/M) (R/a)^5 a n sin(2 delta), delta = spin tauR
    const a = 0.01, n = Math.sqrt((GE + Gm) / a ** 3), spin = 10 * n, tau = 0.02 / spin, k2 = 0.3;
    const eq = N.makeSystem({ star: { name: 'E', gm: GE, tides: { R, k: [0, 0, k2], tauO: [0, 0, 0], tauR: [0, 0, tau], spin, pole: [0, 0, 1], raisers: ['m'], on: ['m'] } },
      bodies: [{ name: 'm', gm: Gm, elements: { a, e: 0, i: 0, Om: 0, w: 0, M: 0 } }] });
    const semi = (q) => { const { pos: p, vel: v } = N.bodyState(q, 'm', 'E'); return 1 / (2 / Math.hypot(...p) - (v[0] ** 2 + v[1] ** 2 + v[2] ** 2) / (GE + Gm)); };
    const days = 200 * 2 * Math.PI / n, eq1 = N.integrate(eq, days, { method: 'rkf78', tol: 1e-13 });
    const da = semi(eq1) - semi(eq), wantDa = 3 * k2 * (Gm / GE) * (R / a) ** 5 * a * n * Math.sin(2 * spin * tau) * days;
    check('tides: three bands without delays sum to one tide (Moon- and Sun-raised); a delayed tide gives da/dt = 3 k2 (m/M)(R/a)^5 a n sin 2delta',
          e1 < 1e-9 && Math.abs(da / wantDa - 1) < 0.02,
          `one tide ${e1.toExponential(1)}; da ${(da / a).toExponential(3)} a in 200 orbits (theory ${(wantDa / a).toExponential(3)})`);
  }

  // 16. wh refuses what it can't integrate
  {
    let n = 0;
    const base = { star: { name: 'S', gm: K }, bodies: [{ name: 'P', gm: 1e-6 * K, elements: { a: 1, e: 0.1 } }] };
    const tries = [[base, { relativity: 'eih' }], [{ ...base, star: { ...base.star, figure: { R: 0.01, J2: 1e-3, rotation: { ra: [0, 0], dec: [90, 0], W: [0, 1] } } } }, {}],
                   [base, { forces: [() => {}] }],
                   [{ ...base, star: { ...base.star, zonal: { R: 0.01, J: [1e-3], rotation: { ra: [0, 1], dec: [90, 0] } } } }, {}]];
    for (const [d, o] of tries) { try { N.integrate(N.makeSystem(d), 10, { method: 'wh', step: 1, ...o }); } catch (e) { n++; } }
    // ... but runs a figure the run switches off
    let okOff = false;
    try { N.integrate(N.makeSystem(tries[1][0]), 10, { method: 'wh', step: 1, off: ['figure'] }); okOff = true; } catch (e) { /* */ }
    check("wh refuses relativity 'eih', a figure, extra forces and a moving zonal pole (runs with the figure off)", n === 4 && okOff, `${n}/4 refused; off ${okOff}`);
  }

  // 17. field (figure terms, any degree and order): the pull is grad U, against a numerical gradient of
  // U = GM/r sum (R/r)^n P_nm(sin lat) (C cos m lon + S sin m lon) (unnormalised, no Condon-Shortley phase);
  // the simple form (J2, C22) equals the same terms
  {
    const R = 0.01, t = 3.1, rot = { ra: [40, 0], dec: [60, 0], W: [10, 3] };
    const terms = [[2, 0, -1.9e-3, 0], [2, 1, 3e-6, -2e-6], [2, 2, -5.5e-5, 3.1e-5], [3, 0, 3.1e-5, 0], [3, 1, 3.9e-6, 2.5e-5],
                   [3, 3, 3.5e-6, 2.5e-6], [4, 2, -1.6e-7, -8.6e-7], [5, 5, -1.2e-8, 4e-9], [6, 0, 7e-7, 0], [6, 4, 2e-9, -3e-9]];
    const pts = [[0.03, 0.01, -0.02], [-0.015, 0.02, 0.012], [0.002, -0.04, 0.035], [0.0, 0.0, 0.025]];
    const mk = (fig) => N.makeSystem({ star: { name: 'S', gm: K, ...(fig ? { figure: fig } : {}) }, bodies: [],
      particles: pts.map((p, q) => ({ name: 'p' + q, pos: p, vel: [0, 0, 0] })) });
    const s0 = mk(null), a0 = N.accelerations(s0, s0.x, s0.v, new Float64Array(15));
    const sf = mk({ R, terms, rotation: rot }), af = N.accelerations(sf, sf.x, sf.v, new Float64Array(15), false, t).map((q, j) => q - a0[j]);
    const ax = N.figureAxes({ rot, jd0: 2451545.0, M: null }, t);
    const leg = (nmax, u) => { const P = Array.from({ length: nmax + 1 }, () => new Array(nmax + 1).fill(0)), c = Math.sqrt(1 - u * u);
      P[0][0] = 1; for (let m = 1; m <= nmax; m++) P[m][m] = P[m - 1][m - 1] * (2 * m - 1) * c;
      for (let m = 0; m < nmax; m++) P[m + 1][m] = u * (2 * m + 1) * P[m][m];
      for (let m = 0; m <= nmax; m++) for (let n = m + 2; n <= nmax; n++) P[n][m] = ((2 * n - 1) * u * P[n - 1][m] - (n + m - 1) * P[n - 2][m]) / (n - m);
      return P; };
    const U = (p) => { const b = ax.map((A) => A[0] * p[0] + A[1] * p[1] + A[2] * p[2]), r = Math.hypot(...b), P = leg(6, b[2] / r), lon = Math.atan2(b[1], b[0]);
      let u = 0; for (const [n, m, C, S] of terms) u += (R / r) ** n * P[n][m] * (C * Math.cos(m * lon) + S * Math.sin(m * lon)); return K * u / r; };
    let wg = 0;
    pts.forEach((p, q) => {
      const g = [0, 1, 2].map((j) => { const h = 1e-7, u = p.slice(), w = p.slice(); u[j] += h; w[j] -= h; return (U(u) - U(w)) / (2 * h); });
      wg = Math.max(wg, dist(g, af.slice(3 * q + 3, 3 * q + 6)) / Math.hypot(...g));
    });
    const s1 = mk({ R, J2: 1e-3, C22: 4e-4, rotation: rot }), s2 = mk({ R, terms: [[2, 0, -1e-3, 0], [2, 2, 4e-4, 0]], rotation: rot });
    const b1 = N.accelerations(s1, s1.x, s1.v, new Float64Array(15), false, t), b2 = N.accelerations(s2, s2.x, s2.v, new Float64Array(15), false, t);
    const simple = Math.max(...b1.map((q, j) => Math.abs(q - b2[j]))) / Math.max(...b1.map(Math.abs));
    const un = Math.abs(N.unnormalise(2, 2) - Math.sqrt(5 / 12)) + Math.abs(N.unnormalise(2, 0) - Math.sqrt(5)) + Math.abs(N.unnormalise(3, 1) - Math.sqrt(7 * 2 / 12));
    check('field: unnormalise(n, m) is Kaula\'s factor', un < 1e-15, `error ${un.toExponential(1)}`);
    check('field: terms to degree 6 (zonal, tesseral, sectoral) pull as grad U; J2, C22 equal the same terms',
          wg < 1e-6 && simple < 1e-15, `vs numerical gradient ${wg.toExponential(1)}, simple vs terms ${simple.toExponential(1)}`);
  }

  // 18. moving pole (zonal with a rotation): a still pole equals the fixed one; a turning pole follows the IAU model
  {
    const R = 0.01, DEG = Math.PI / 180, ra = 40, de = 60;
    const pole = [Math.cos(de * DEG) * Math.cos(ra * DEG), Math.cos(de * DEG) * Math.sin(ra * DEG), Math.sin(de * DEG)];
    const pts = [[0.03, 0.01, -0.02], [-0.05, 0.02, 0.04]];
    const mk = (zonal) => N.makeSystem({ star: { name: 'S', gm: K, zonal }, bodies: [], particles: pts.map((p, q) => ({ name: 'p' + q, pos: p, vel: [0, 0, 0] })) });
    const J = [1e-3, -2e-6, 1e-6];
    const sa = mk({ R, J, pole }), sb = mk({ R, J, rotation: { ra: [ra, 0], dec: [de, 0] } });
    const aa = N.accelerations(sa, sa.x, sa.v, new Float64Array(9)), ab = N.accelerations(sb, sb.x, sb.v, new Float64Array(9), false, 500);
    const still = Math.max(...aa.map((q, j) => Math.abs(q - ab[j]))) / Math.max(...aa.map(Math.abs));
    // turning: ra 40 + 3600 deg/cy T + 0.5 sin(E), E = 10 + 2 deg/day: at t the same as a fixed pole there
    const rot = { ra: [ra, 3600], dec: [de, -100], E: [[10, 2]], raSin: [0.5], decCos: [0.2] }, tt = 1234.5;
    const sm = mk({ R, J, rotation: rot }), Z = N.figureAxes({ rot, jd0: 2451545.0, M: null }, tt)[2];
    const sz = mk({ R, J, pole: Z });
    const am = N.accelerations(sm, sm.x, sm.v, new Float64Array(9), false, tt), az = N.accelerations(sz, sz.x, sz.v, new Float64Array(9));
    const turning = Math.max(...am.map((q, j) => Math.abs(q - az[j]))) / Math.max(...am.map(Math.abs));
    const T = tt / 36525, raT = (ra + 3600 * T + 0.5 * Math.sin((10 + 2 * tt) * DEG)) * DEG, deT = (de - 100 * T + 0.2 * Math.cos((10 + 2 * tt) * DEG)) * DEG;
    const dZ = dist(Z, [Math.cos(deT) * Math.cos(raT), Math.cos(deT) * Math.sin(raT), Math.sin(deT)]);
    check('moving pole: zonal with a still rotation equals the fixed pole; a turning pole follows the IAU model',
          still < 1e-15 && turning < 1e-15 && dZ < 1e-14, `still ${still.toExponential(1)}, turning ${turning.toExponential(1)}, pole ${dZ.toExponential(1)}`);
  }

  // 19. locked figure: equals an IAU-rotation figure whose X points at the host at that instant; momentum kept
  {
    const Gp = K, Gm = 1e-3 * K, a = 0.003, fig = { R: 2e-5, J2: 0.03, C22: 0.009 };
    const def = (rotation) => ({ star: { name: 'P', gm: Gp }, bodies: [{ name: 'm', gm: Gm, figure: { ...fig, rotation }, elements: { a, e: 0.05, i: 0, Om: 0, w: 0, M: 0 } },
                                                                        { name: 'q', gm: 1e-4 * K, elements: { a: 0.002, e: 0, i: 0, Om: 0, w: 0, M: 2 } }] });
    const sl = N.makeSystem(def({ locked: 'P' }));
    // at M = 0 on a prograde orbit in the xy plane: the moon at +x from P, normal +z; X toward P = -x: dec 90, ra 0, W 90
    const si = N.makeSystem(def({ ra: [0, 0], dec: [90, 0], W: [90, 0] }));
    const al = N.accelerations(sl, sl.x, sl.v, new Float64Array(9)), ai = N.accelerations(si, si.x, si.v, new Float64Array(9));
    const same = Math.max(...al.map((q, j) => Math.abs(q - ai[j]))) / Math.max(...al.map(Math.abs));
    const mom = (s) => [0, 1, 2].map((j) => s.gm.reduce((acc, g, k) => acc + g * s.v[3 * k + j], 0));
    const s1 = N.integrate(sl, 20, { method: 'rkf78', tol: 1e-13 }), dp = dist(mom(sl), mom(s1)) / (Gm * Math.hypot(...sl.v.slice(3, 6)));
    check('locked figure: equals the IAU figure pointed at the host; momentum kept', same < 1e-13 && dp < 1e-11,
          `vs IAU ${same.toExponential(1)}, momentum ${dp.toExponential(1)}`);
  }

  // 20. tides, simple form {k2, lag}: the delayed part is Mignard's constant-time-lag pull
  //   a = -(3 k2 GM_m R^5 / r^10) dt [2 r (r.v) + r^2 (r x w + v)] x (m_E + m_m)/m_E (the moon relative to E)
  {
    const GE = K, Gm = 0.01 * K, R = 0.002, spin = 5, pole = [0.1, 0.2, 0.97], pn = Math.hypot(...pole), k2 = 0.3, lag = 1e-5;
    const def = (l) => ({ star: { name: 'E', gm: GE, tides: { R, k2, lag: l, spin, pole, on: ['m'] } },
                          bodies: [{ name: 'm', gm: Gm, elements: { a: 0.01, e: 0.1, i: 0.4, Om: 0.2, w: 0.3, M: 1 } }] });
    const sd = N.makeSystem(def(lag)), s0 = N.makeSystem(def(0));
    const ad = N.accelerations(sd, sd.x, sd.v, new Float64Array(6)), a0 = N.accelerations(s0, s0.x, s0.v, new Float64Array(6));
    const got = [0, 1, 2].map((j) => (ad[3 + j] - a0[3 + j]) - (ad[j] - a0[j]));
    const r = [0, 1, 2].map((j) => sd.x[3 + j] - sd.x[j]), v = [0, 1, 2].map((j) => sd.v[3 + j] - sd.v[j]), w = pole.map((q) => spin * q / pn);
    const r2 = r[0] ** 2 + r[1] ** 2 + r[2] ** 2, rv = r[0] * v[0] + r[1] * v[1] + r[2] * v[2];
    const rw = [r[1] * w[2] - r[2] * w[1], r[2] * w[0] - r[0] * w[2], r[0] * w[1] - r[1] * w[0]];
    const c = -3 * k2 * Gm * R ** 5 / r2 ** 5 * lag * (GE + Gm) / GE;
    const want = [0, 1, 2].map((j) => c * (2 * r[j] * rv + r2 * (rw[j] + v[j])));
    const e = dist(got, want) / Math.hypot(...want);
    // and the simple form equals the advanced one it maps to
    const sa = N.makeSystem({ ...def(0), star: { name: 'E', gm: GE, tides: { R, k: [k2, k2, k2], tauO: [lag, lag, lag], tauR: [0, lag, lag], spin, pole, raisers: ['m'], on: ['m'] } } });
    const aa = N.accelerations(sa, sa.x, sa.v, new Float64Array(6)), same = Math.max(...aa.map((q, j) => Math.abs(q - ad[j])));
    const sm = N.makeSystem({ ...def(0), star: { name: 'E', gm: GE, tides: { R, k2, lag: { m: lag }, spin, pole, on: ['m'] } } });
    const am = N.accelerations(sm, sm.x, sm.v, new Float64Array(6)), byRaiser = Math.max(...am.map((q, j) => Math.abs(q - ad[j])));
    check('tides {k2, lag}: the delay gives Mignard\'s constant-time-lag pull; the simple form equals the three-band form; lag per raiser',
          e < 1e-3 && same === 0 && byRaiser === 0, `vs Mignard ${e.toExponential(1)} (first order in the lag), vs three bands ${same}, per raiser ${byRaiser}`);
  }

  // 21. off: a run with terms switched off equals the system built without them
  {
    const rot = { ra: [0, 0], dec: [80, 0], W: [0, 50] };
    const moons = [{ name: 'm', gm: 0.05 * K, elements: { a: 0.04, e: 0.1, i: 0.3, Om: 0, w: 0, M: 0 } }];
    const full = N.makeSystem({ star: { name: 'S', gm: K, zonal: { R: 0.01, J: [1e-3], pole: [0, 0, 1] }, figure: { R: 0.01, C22: 4e-4, rotation: rot },
      tides: { R: 0.01, k2: 0.3, lag: 1e-3, spin: 5, pole: [0, 0, 1], on: ['m'] } }, bodies: moons });
    const bare = N.makeSystem({ star: { name: 'S', gm: K, zonal: { R: 0.01, J: [1e-3], pole: [0, 0, 1] } }, bodies: moons });
    const f1 = N.integrate(full, 30, { method: 'rkf78', tol: 1e-12, off: ['figure', 'tides'] }), b1 = N.integrate(bare, 30, { method: 'rkf78', tol: 1e-12 });
    const d = dist(N.bodyState(f1, 'm').pos, N.bodyState(b1, 'm').pos);
    const on = dist(N.bodyState(N.integrate(full, 30, { method: 'rkf78', tol: 1e-12 }), 'm').pos, N.bodyState(b1, 'm').pos);
    let bad = false;
    try { N.integrate(full, 1, { off: ['shape'] }); } catch (e) { bad = true; }
    check('off: a run with figure and tides off equals the system without them (and they do move the moon); unknown names refused',
          d === 0 && on > 1e-9 && bad, `off ${d}, on ${on.toExponential(1)} AU, unknown refused ${bad}`);
  }
  // 22. radiation pressure: beta acts as (1 - beta) GM; the advanced form maps to beta; off; wh refuses
  {
    const beta = 0.02, el = { a: 1.4, e: 0.35, i: 0.3, Om: 0.5, w: 0.9, M: 0.2 };
    const st = N.elementsToState(K, el);
    const sys = N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, srp: { beta } }] });
    const T = 900, s1 = N.integrate(sys, T, { method: 'rkf78', tol: 1e-13, off: ['drag'] });   // the drag: 34
    const want = N.keplerDrift(K * (1 - beta), st.pos, st.vel, T);
    const e = dist(N.bodyState(s1, 'c').pos, want.pos);
    const sun = { name: 'S', gm: K };
    const bAdv = N.srpBeta({ cr: 1.3, areaM2: 90, massKg: 1300 }, sun);
    const bWant = 1.3 * 90 / 1300 * 3.828e26 / (4 * Math.PI * 299792458 * K * 149597870700 ** 3 / 86400 ** 2);
    const kgm2 = N.srpBeta({ cr: 1, areaM2: 1, massKg: 1 }, sun);
    const plain = N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel }] });
    const offRun = dist(N.bodyState(N.integrate(sys, 100, { tol: 1e-13, off: ['srp'] }), 'c').pos,
                        N.bodyState(N.integrate(plain, 100, { tol: 1e-13 }), 'c').pos);
    let whRefuses = false, bodyRefused = false;
    try { N.integrate(sys, 10, { method: 'wh', step: 1 }); } catch (err) { whRefuses = /srp/.test(err.message); }
    try { N.makeSystem({ star: sun, bodies: [{ name: 'b', gm: 1e-9, pos: st.pos, vel: st.vel, srp: { beta } }] }); } catch (err) { bodyRefused = true; }
    check('srp: beta moves a particle as Kepler about (1 - beta) GM; {cr, A, m} maps to beta; off equals none; wh and massive bodies refuse',
          e < 1e-10 && Math.abs(bAdv / bWant - 1) < 1e-12 && Math.abs(kgm2 / 7.65e-4 - 1) < 2e-3 && offRun === 0 && whRefuses && bodyRefused,
          `vs Kepler ${e.toExponential(1)} AU after ${T} d, beta(cr 1.3, 90 m2, 1300 kg) ${bAdv.toExponential(4)}, per kg/m2 ${kgm2.toExponential(4)}, off ${offRun}`);
  }
  // 23. srp schedules: area and mass that change with time
  {
    const el = { a: 0.9, e: 0.4, i: 0.1, Om: 0.5, w: 0.9, M: 0.2 }, st = N.elementsToState(K, el);
    const sun = { name: 'S', gm: K }, unit = N.srpBeta({ cr: 1, areaM2: 1, massKg: 1 }, sun);
    const mk = (srp) => N.makeSystem({ star: sun, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...(srp ? { srp } : {}) }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 400, { tol: 1e-13, ...opts }), 'c').pos;
    const flat = dist(run(mk({ cr: 1.3, areaM2: [[0, 30], [500, 30]], massKg: [[0, 4000], [500, 4000]] })), run(mk({ cr: 1.3, areaM2: 30, massKg: 4000 })));
    // linear loss 4000 -> 3000 kg over 0..400 d with a step to 2000 kg at 250 d
    const mass = [[0, 4000], [250, 3375], [250, 2000], [400, 1800]];
    // each piece with the mass on its own side of the step (its last stages stand exactly at 250 d)
    const refOf = (mAt) => (t, x, v, out) => {
      const b = unit * 1.3 * 30 / mAt(t), dx = x[3] - x[0], dy = x[4] - x[1], dz = x[5] - x[2], r2 = dx * dx + dy * dy + dz * dz, f = b * K / (r2 * Math.sqrt(r2));
      out[3] += f * dx; out[4] += f * dy; out[5] += f * dz;
    };
    // integrate in two pieces so neither run steps across the step at 250 d
    const two = (sys, o1, o2 = o1) => N.integrate(N.integrate(sys, 250, { tol: 1e-13, ...o1 }), 400, { tol: 1e-13, ...o2 });
    const sched = N.bodyState(two(mk({ cr: 1.3, areaM2: 30, massKg: mass }), { off: ['drag'] }), 'c').pos;
    const indep = N.bodyState(two(mk(null), { forces: [refOf((t) => 4000 - 2.5 * t)] }, { forces: [refOf((t) => 2000 - (200 / 150) * (t - 250))] }), 'c').pos;
    const effect = dist(sched, run(mk({ cr: 1.3, areaM2: 30, massKg: 4000 })));
    const ends = N.scheduleAt(mass, -5) === 4000 && N.scheduleAt(mass, 999) === 1800 && N.scheduleAt(mass, 250) === 2000 && N.scheduleAt(mass, 125) === 3687.5;
    const at = N.srpBetaAt({ cr: 1.3, areaM2: 30, massKg: mass }, sun, 100), atWant = unit * 1.3 * 30 / 3750;
    check('srp schedules: flat equals constant; linear loss and a step equal an independent force; ends held; beta(t)',
          flat < 1e-15 && dist(sched, indep) < 1e-11 && effect > 1e-7 && ends && Math.abs(at / atWant - 1) < 1e-12,
          `flat ${flat.toExponential(1)}, vs independent ${dist(sched, indep).toExponential(1)} AU (mass history moves it ${(effect * 1.496e8).toFixed(0)} km in 400 d), ends ${ends}`);
  }
  // 24. thermal re-radiation: plate, k, RTN, off, wh
  {
    const el = { a: 0.5, e: 0.8, i: 0.05, Om: 0.3, w: 1.1, M: 0.4 }, st = N.elementsToState(K, el);
    const sun = { name: 'S', gm: K };
    const mk = (p) => N.makeSystem({ star: sun, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...p }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 300, { tol: 1e-13, ...opts }), 'c').pos;
    const area = 4.155, mass = 555;
    const plate = run(mk({ srp: { cr: 1, areaM2: area, massKg: mass }, thermal: { absorptance: 1, emitFront: 1, emitBack: 0 } }));
    const cr53 = run(mk({ srp: { cr: 5 / 3, areaM2: area, massKg: mass } }));
    const kr = 3e-6, kOnly = run(mk({ thermal: { k: [kr, 0, 0] } })), bOnly = run(mk({ srp: { beta: kr } }));
    const kt = 2e-7, kn = -1e-7;
    const ref = (t, x, v, out) => {
      const r = [x[3] - x[0], x[4] - x[1], x[5] - x[2]], u = [v[3] - v[0], v[4] - v[1], v[5] - v[2]];
      const rn = Math.hypot(...r), R = r.map((q) => q / rn);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
      const T = [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]];
      const s = K / (rn * rn);
      for (let j = 0; j < 3; j++) out[3 + j] += s * (kt * T[j] + kn * Nn[j]);
    };
    const rtn = run(mk({ thermal: { k: [0, kt, kn] } }), { off: ['drag'] }), indep = run(mk({}), { forces: [ref] }), none = run(mk({}));
    const offRun = dist(N.bodyState(N.integrate(mk({ thermal: { k: [0, kt, kn] } }), 100, { tol: 1e-13, off: ['thermal'] }), 'c').pos,
                        N.bodyState(N.integrate(mk({}), 100, { tol: 1e-13 }), 'c').pos);
    let whRefuses = false;
    try { N.integrate(mk({ thermal: { k: [kr, 0, 0] } }), 10, { method: 'wh', step: 1 }); } catch (err) { whRefuses = /thermal/.test(err.message); }
    // the craft's own heat: no light, no 1/r^2, stepped by time, equals an independent constant force
    const rtnForce = (f) => (t, x, v, o) => {
      const r = [0, 1, 2].map((j) => x[3 + j] - x[j]), u = [0, 1, 2].map((j) => v[3 + j] - v[j]), a = f(t), rn = Math.hypot(...r);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h);
      const R = r.map((q) => q / rn), W = h.map((q) => q / hn), T = [W[1] * R[2] - W[2] * R[1], W[2] * R[0] - W[0] * R[2], W[0] * R[1] - W[1] * R[0]];
      for (let j = 0; j < 3; j++) o[3 + j] += a[0] * R[j] + a[1] * T[j] + a[2] * W[j];
    };
    const o1 = [-3e-9, 1e-9, 2e-9], o2 = [-6e-9, 0, 0], tS = 40;
    const own = run(mk({ thermal: { own: [[-10, o1], [tS, o2]] } })), ownRef = run(mk({}), { forces: [rtnForce((t) => (t < tS ? o1 : o2))] });
    check('thermal: own heat (steps by time) equals an independent force', dist(own, ownRef) < 1e-6 * dist(own, none) && dist(own, none) > 0,
          `${(dist(own, ownRef) / dist(own, none)).toExponential(1)} of what it moves`);
    const krPlate = N.thermalPlateKr({ absorptance: 1, emitFront: 1, emitBack: 0 }, { cr: 1, areaM2: area, massKg: mass }, sun, 0);
    const want = (2 / 3) * N.srpBeta({ cr: 1, areaM2: area, massKg: mass }, sun);
    check('thermal: plate on cr 1 equals cr 5/3; k = [kr,0,0] equals beta kr; RTN equals an independent force; off equals none; wh refuses',
          dist(plate, cr53) < 1e-13 && dist(kOnly, bOnly) < 1e-14 && dist(rtn, indep) < 1e-12 && dist(rtn, none) > 1e-6 && offRun === 0 && whRefuses && Math.abs(krPlate / want - 1) < 1e-12,
          `plate vs cr 5/3 ${dist(plate, cr53).toExponential(1)}, k vs beta ${dist(kOnly, bOnly).toExponential(1)}, RTN vs independent ${dist(rtn, indep).toExponential(1)} AU (RTN moves it ${(dist(rtn, none) * 1.496e8).toFixed(0)} km in 300 d), off ${offRun}`);
  }
  // 25. maxStep(s): a function of the state caps every accepted step
  {
    const st = N.elementsToState(K, { a: 0.4, e: 0.85, i: 0, Om: 0, w: 0, M: 0 });
    const sys = N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel }] });
    const cap = (s) => { const r = Math.hypot(s.x[3] - s.x[0], s.x[4] - s.x[1], s.x[5] - s.x[2]); return 2 * r; };
    let worst = 0, prev = 0, n = 0, prevCap = cap(sys);
    N.integrate(sys, 200, { tol: 1e-12, maxStep: cap, onStep: (s) => { worst = Math.max(worst, (s.t - prev) / prevCap); prev = s.t; prevCap = cap(s); n++; } });
    check('maxStep(s): every accepted step within the state-dependent cap', worst <= 1 + 1e-12 && n > 50, `${n} steps, worst step / cap ${worst.toFixed(3)}`);
  }
  // 26. thrust, acceleration form
  {
    const far = { name: 'S', gm: 1e-30 };   // a star too light to matter: straight-line motion
    const a = [3e-6, -1e-6, 2e-6], A = Math.hypot(...a);
    const u0 = 1e-3;   // a drift along y (an all-zero velocity leaves the step control no scale)
    const mk = (thrust) => N.makeSystem({ star: far, particles: [{ name: 'c', pos: [1, 0, 0], vel: [0, u0, 0], ...(thrust ? { thrust } : {}) }] });
    const th = { frame: 'inertial', spans: [{ t0: 10, t1: 30, acc: a }] };
    // exact: still until 10, a t^2/2 to 30, then coasting at 20 a
    const want = (t) => { const u = Math.min(Math.max(t - 10, 0), 20), c = Math.max(t - 30, 0); return [0, 1, 2].map((j) => (j === 0 ? 1 : 0) + (j === 1 ? u0 * t : 0) + a[j] * (u * u / 2 + 20 * c)); };
    let straddle = 0;
    const edges = [10, 30];
    const watch = (prev) => (s) => { for (const e of edges) if ((prev - e) * (s.t - e) < 0) straddle++; prev = s.t; };
    const fwd = N.integrate(mk(th), 45, { tol: 1e-13, h0: 7, onStep: watch(0) });
    const errF = dist(N.bodyState(fwd, 'c').pos, want(45));
    const back = N.integrate(fwd, 0, { tol: 1e-13, h0: 7, onStep: watch(45) });   // back to the start: undoes the burn
    const errB = dist(N.bodyState(back, 'c').pos, [1, 0, 0]);
    const off = dist(N.bodyState(N.integrate(mk(th), 45, { tol: 1e-13, off: ['thrust'] }), 'c').pos, [1, 45 * u0, 0]);
    let whRefuses = false, overlapRefused = false;
    try { N.integrate(mk(th), 5, { method: 'wh', step: 1 }); } catch (err) { whRefuses = /thrust/.test(err.message); }
    try { mk({ spans: [{ t0: 0, t1: 5, acc: a }, { t0: 4, t1: 6, acc: a }] }); } catch (err) { overlapRefused = /overlap/.test(err.message); }
    // RTN on an orbit against the same push as an independent force
    const st = N.elementsToState(K, { a: 0.7, e: 0.3, i: 0.2, Om: 0.4, w: 1.0, M: 0.5 });
    const rtnA = [1e-7, 4e-7, -2e-7];
    const mkO = (thrust) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...(thrust ? { thrust } : {}) }] });
    const ref = (t, x, v, out) => {   // applied in the middle piece only
      const r = [x[3] - x[0], x[4] - x[1], x[5] - x[2]], u = [v[3] - v[0], v[4] - v[1], v[5] - v[2]];
      const rn = Math.hypot(...r), R = r.map((q) => q / rn);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
      const T = [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]];
      for (let j = 0; j < 3; j++) out[3 + j] += rtnA[0] * R[j] + rtnA[1] * T[j] + rtnA[2] * Nn[j];
    };
    const three = (sys, mid = {}) => N.integrate(N.integrate(N.integrate(sys, 20, { tol: 1e-13 }), 80, { tol: 1e-13, ...mid }), 150, { tol: 1e-13 });
    const rtn = N.bodyState(three(mkO({ spans: [{ t0: 20, t1: 80, acc: rtnA }] })), 'c').pos;
    const indep = N.bodyState(three(mkO(null), { forces: [ref] }), 'c').pos;
    const moved = dist(rtn, N.bodyState(three(mkO(null)), 'c').pos);
    const at = N.thrustAt({ spans: [{ t0: 20, t1: 80, acc: rtnA }] }, 50), at0 = N.thrustAt({ spans: [{ t0: 20, t1: 80, acc: rtnA }] }, 80);
    check('thrust (acc): exact straight-line burn on/off, forward and back; no step straddles an edge; RTN equals an independent force; off; wh and overlaps refused',
          errF < 1e-14 && errB < 1e-13 && straddle === 0 && dist(rtn, indep) < 1e-12 && moved > 1e-5 && off < 1e-16 && whRefuses && overlapRefused
            && at[1] === rtnA[1] && at0[1] === 0,
          `burn vs exact ${errF.toExponential(1)} AU (moved ${(20 * 20 / 2 * A * 1.496e8).toFixed(0)} km), back ${errB.toExponential(1)}, straddles ${straddle}, RTN vs independent ${dist(rtn, indep).toExponential(1)} AU (moves it ${(moved * 1.496e8).toFixed(0)} km), off ${off}`);
  }
  // 27. thrust, force form with isp: mass and the rocket equation
  {
    const far = { name: 'S', gm: 1e-30 };
    const F = 0.25, isp = 4300, m0 = 4000, ve = isp * N.G0_SI, toSI = 149597870700 / 86400 ** 2;
    const span = { t0: 0, t1: 200, forceN: [0, F, 0] };
    const sys = N.makeSystem({ star: far, particles: [{ name: 'c', pos: [1, 0, 0], vel: [1e-3, 0, 0], thrust: { frame: 'inertial', spans: [span], massKg: m0, isp } }] });
    const end = N.integrate(sys, 200, { tol: 1e-13 });
    const dv = N.bodyState(end, 'c').vel[1] * toSI * 86400;                  // m/s
    const m1 = m0 - F / ve * 200 * 86400, dvWant = ve * Math.log(m0 / m1);
    const sched = N.thrustMassSchedule({ spans: [span], massKg: m0, isp });
    // mass known in the middle of two spans: taken back and forward
    const two = [{ t0: 0, t1: 50, forceN: [F, 0, 0] }, { t0: 80, t1: 100, forceN: [0, 0, 2 * F] }];
    const mid = N.thrustMassSchedule({ spans: two, massKg: 3000, isp, massAt: 25 });
    const rate = F / ve * 86400;                                              // kg/day at F
    const midOk = Math.abs(N.scheduleAt(mid, 0) - (3000 + 25 * rate)) < 1e-9 && Math.abs(N.scheduleAt(mid, 65) - (3000 - 25 * rate)) < 1e-9
      && Math.abs(N.scheduleAt(mid, 100) - (3000 - 25 * rate - 40 * rate)) < 1e-9;
    // acceleration form: the rocket equation
    const acc = 7e-5 / toSI, accS = N.thrustMassSchedule({ spans: [{ t0: 0, t1: 100, acc: [acc, 0, 0] }], massKg: 4000, isp });
    const accOk = Math.abs(N.scheduleAt(accS, 100) / (4000 * Math.exp(-7e-5 * 100 * 86400 / ve)) - 1) < 1e-12;
    const aAt = N.thrustAt({ frame: 'inertial', spans: [span], massKg: 4000 }, 1)[1] * toSI;
    check('thrust (force, isp): dv = ve ln(m0/m1); mass falls |F| t / ve; massAt anchors both ways; acc form follows the rocket equation; a = F/m',
          Math.abs(dv / dvWant - 1) < 1e-10 && Math.abs(N.scheduleAt(sched, 200) - m1) < 1e-9 && midOk && accOk && Math.abs(aAt / (F / 4000) - 1) < 1e-12,
          `dv ${dv.toFixed(4)} m/s vs ${dvWant.toFixed(4)} (${(m0 - m1).toFixed(2)} kg of propellant at Isp ${isp} s), massAt ${midOk}, acc form ${accOk}`);
  }
  // 28. thrust laws
  {
    const st = N.elementsToState(K, { a: 0.6, e: 0.2, i: 0.1, Om: 0.3, w: 0.8, M: 0.2 });
    const mk = (thrust) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...(thrust ? { thrust } : {}) }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 120, { tol: 1e-13, ...opts }), 'c').pos;
    const m = 3e-7, al = 0.4, be = -0.2;
    const cst = run(mk({ spans: [{ t0: 10, t1: 90, acc: [m * Math.cos(be) * Math.sin(al), m * Math.cos(be) * Math.cos(al), m * Math.sin(be)] }] }));
    const law = run(mk({ spans: [{ t0: 10, t1: 90, law: { acc: [m], alpha: [al], beta: [be] } }] }));
    // drifting magnitude, turning angles, a pause (two spans, one law)
    const L = { tRef: 10, acc: [3e-7, -1e-9], alpha: [0.2, 0.01, -5e-5], beta: [0.1, -0.002] };
    const pv = (c, x) => c.reduce((y, q, k) => y + q * x ** k, 0);
    const ref = (t, x, v, out) => {
      const xx = t - 10, mg = pv(L.acc, xx), a = pv(L.alpha, xx), b = pv(L.beta, xx);
      const r = [x[3] - x[0], x[4] - x[1], x[5] - x[2]], u = [v[3] - v[0], v[4] - v[1], v[5] - v[2]];
      const rn = Math.hypot(...r), R = r.map((q) => q / rn);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
      const T = [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]];
      const c = [mg * Math.cos(b) * Math.sin(a), mg * Math.cos(b) * Math.cos(a), mg * Math.sin(b)];
      for (let j = 0; j < 3; j++) out[3 + j] += c[0] * R[j] + c[1] * T[j] + c[2] * Nn[j];
    };
    const lawRun = run(mk({ spans: [{ t0: 10, t1: 40, law: L }, { t0: 45, t1: 90, law: L }] }));
    const pieces = (sys) => [10, 40, 45, 90, 120].reduce((q, t, k) => N.integrate(q, t, { tol: 1e-13, ...(k === 1 || k === 3 ? { forces: [ref] } : {}) }), sys);
    const indep = N.bodyState(pieces(mk(null)), 'c').pos;
    const moved = dist(lawRun, run(mk(null)));
    // force law mass: exact integral
    const FL = { tRef: 0, forceN: [0.25, -0.0005], alpha: [0], beta: [0] };
    const ms = N.thrustMassSchedule({ spans: [{ t0: 0, t1: 100, law: FL }], massKg: 4000, isp: 4300 });
    const want = 4000 - (0.25 * 100 - 0.0005 * 100 * 100 / 2) * 86400 / (4300 * N.G0_SI);
    check('thrust laws: constant law equals the constant span; drifting, turning law with a pause equals an independent force; force law mass exact',
          dist(cst, law) < 1e-14 && dist(lawRun, indep) < 1e-12 && moved > 1e-5 && Math.abs(N.scheduleAt(ms, 100) - want) < 1e-9,
          `constant ${dist(cst, law).toExponential(1)}, vs independent ${dist(lawRun, indep).toExponential(1)} AU (moves it ${(moved * 1.496e8).toFixed(0)} km), mass ${N.scheduleAt(ms, 100).toFixed(3)} vs ${want.toFixed(3)} kg`);
  }
  // 31. radiation pressure on real craft: area by distance, flat plates
  {
    const el = { a: 0.6, e: 0.7, i: 0.05, Om: 0.3, w: 1.1, M: 0.4 }, st = N.elementsToState(K, el);
    const sun = { name: 'S', gm: K }, unit = N.srpBeta({ cr: 1, areaM2: 1, massKg: 1 }, sun);
    const mk = (srp) => N.makeSystem({ star: sun, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...(srp ? { srp } : {}) }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 300, { tol: 1e-13, ...opts }), 'c').pos;
    const geo = (x, v) => {
      const r = [x[3] - x[0], x[4] - x[1], x[5] - x[2]], u = [v[3] - v[0], v[4] - v[1], v[5] - v[2]];
      const rn = Math.hypot(...r), R = r.map((q) => q / rn);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
      return { rn, R, Nn, T: [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]] };
    };
    const noDrag = { off: ['drag'] };   // the forces written by hand here have none (34)
    const mass = 600, byR = [[0.1, 2], [0.5, 6], [1.2, 9]];
    // the monotone cubic written out for these three points: slopes 0 at the ends; inside,
    // Fritsch and Butland's weighted harmonic mean of the two secants (both positive here)
    const d1 = 4 / 0.4, d2 = 3 / 0.7, w1 = 2 * 0.7 + 0.4, w2 = 0.7 + 2 * 0.4, mMid = (w1 + w2) / (w1 / d1 + w2 / d2);
    const herm = (u, h, y0, m0, y1, m1) => (2 * u ** 3 - 3 * u ** 2 + 1) * y0 + (u ** 3 - 2 * u ** 2 + u) * h * m0 + (-2 * u ** 3 + 3 * u ** 2) * y1 + (u ** 3 - u ** 2) * h * m1;
    const areaAt = (r) => (r <= 0.1 ? 2 : r >= 1.2 ? 9 : r < 0.5 ? herm((r - 0.1) / 0.4, 0.4, 2, 0, 6, mMid) : herm((r - 0.5) / 0.7, 0.7, 6, mMid, 9, 0));
    const rPoly = [1.5, 6, -2.5], polyArea = (r) => Math.max(0, rPoly[0] + rPoly[1] * r + rPoly[2] * r * r);
    const refP = (t, x, v, out) => { const g = geo(x, v), b = unit * 1.4 * polyArea(g.rn) / mass, f = b * K / (g.rn * g.rn); for (let j = 0; j < 3; j++) out[3 + j] += f * g.R[j]; };
    const pLaw = run(mk({ cr: 1.4, areaM2: { rPoly }, massKg: mass }), noDrag), pInd = run(mk(null), { forces: [refP] });
    // through the points, and no overshoot between them
    let through = true, mono = true, prev = -1;
    for (let r = 0.05; r <= 1.3; r += 0.01) { const b = N.srpBetaAt({ cr: 1, areaM2: { byR }, massKg: 1 }, sun, 0, {}, r) / unit; if (b < prev - 1e-12 || b > 9 + 1e-12 || b < 2 - 1e-12) mono = false; prev = b; }
    for (const [r, A] of byR) through = through && Math.abs(N.srpBetaAt({ cr: 1, areaM2: { byR }, massKg: 1 }, sun, 0, {}, r) / unit - A) < 1e-12;
    const refR = (t, x, v, out) => { const g = geo(x, v), b = unit * 1.4 * areaAt(g.rn) / mass, f = b * K / (g.rn * g.rn); for (let j = 0; j < 3; j++) out[3 + j] += f * g.R[j]; };
    const rLaw = run(mk({ cr: 1.4, areaM2: { byR }, massKg: mass }), noDrag), rInd = run(mk(null), { forces: [refR] });
    const flatR = dist(run(mk({ cr: 1.4, areaM2: { byR: [[0.1, 5], [2, 5]] }, massKg: mass })), run(mk({ cr: 1.4, areaM2: 5, massKg: mass })));
    // a plate facing the star: cr = 1 + s + 2d/3
    const sp = 0.3, df = 0.2;
    const face = dist(run(mk({ plates: [{ areaM2: 5, specular: sp, diffuse: df }], massKg: mass })), run(mk({ cr: 1 + sp + 2 * df / 3, areaM2: 5, massKg: mass })));
    // a tilted plate (about N, toward T) and a mirrored pair, against the flat-plate formula by hand
    const tilt = 40, th = tilt * Math.PI / 180;
    const plateRef = (mirror) => (t, x, v, out) => {
      const g = geo(x, v), s = unit * K / (g.rn * g.rn) * 5 / mass, ca = Math.cos(th);
      const halves = mirror ? [[th, 0.5], [-th, 0.5]] : [[th, 1]];
      for (const [a, w] of halves) {
        const n = g.R.map((q, j) => -Math.cos(a) * q + Math.sin(a) * g.T[j]);
        for (let j = 0; j < 3; j++) out[3 + j] += w * s * ca * ((1 - sp) * g.R[j] - 2 * (sp * ca + df / 3) * n[j]);
      }
    };
    const tl = run(mk({ plates: [{ areaM2: 5, specular: sp, diffuse: df, tiltDeg: tilt }], massKg: mass }), noDrag), tlInd = run(mk(null), { forces: [plateRef(false)] });
    const mr = run(mk({ plates: [{ areaM2: 5, specular: sp, diffuse: df, tiltDeg: tilt, mirror: true }], massKg: mass }), noDrag), mrInd = run(mk(null), { forces: [plateRef(true)] });
    const sideways = dist(tl, mr);
    const bAt = N.srpBetaAt({ plates: [{ areaM2: 5, specular: sp, diffuse: df, tiltDeg: tilt }], massKg: mass }, sun, 0);
    const bWant = unit * 5 / mass * Math.cos(th) * ((1 - sp) + 2 * (sp * Math.cos(th) + df / 3) * Math.cos(th));
    const bR = N.srpBetaAt({ cr: 1.4, areaM2: { byR }, massKg: mass }, sun, 0, {}, 0.3), bRWant = unit * 1.4 * areaAt(0.3) / mass;
    let bad = false;
    try { mk({ plates: [{ areaM2: 5, specular: 0.8, diffuse: 0.5 }], massKg: mass }); } catch (err) { bad = true; }
    check('srp on real craft: {byR} area (smooth monotone cubic) and {rPoly} equal independent forces; flat {byR} equals constant; facing plate equals cr 1+s+2d/3; tilted and mirrored plates equal independent forces; srpBetaAt',
          dist(rLaw, rInd) < 1e-12 && dist(pLaw, pInd) < 1e-12 && through && mono && flatR < 1e-15 && face < 1e-14 && dist(tl, tlInd) < 1e-12 && dist(mr, mrInd) < 1e-12 && sideways > 1e-7
            && Math.abs(bAt / bWant - 1) < 1e-12 && Math.abs(bR / bRWant - 1) < 1e-12 && bad,
          `byR vs independent ${dist(rLaw, rInd).toExponential(1)} (through the points ${through}, monotone ${mono}), rPoly ${dist(pLaw, pInd).toExponential(1)}, flat ${flatR.toExponential(1)}, facing ${face.toExponential(1)}, tilted ${dist(tl, tlInd).toExponential(1)}, mirrored ${dist(mr, mrInd).toExponential(1)} AU (the sideways push moves it ${(sideways * 1.496e8).toFixed(0)} km in 300 d)`);
  }
  // 32. shadow
  {
    // brute force: the fraction of the star's disc (seen from p) not covered by the sphere
    const brute = (S, Rs, O, Ro, p, n = 400) => {
      const sub = (a, b) => a.map((q, j) => q - b[j]), nrm = (a) => Math.hypot(...a);
      const ds = sub(S, p), dsn = nrm(ds), u = ds.map((q) => q / dsn);
      const e1 = nrm([u[1], -u[0], 0]) > 1e-6 ? [u[1], -u[0], 0] : [0, u[2], -u[1]], e1n = nrm(e1), a1 = e1.map((q) => q / e1n);
      const a2 = [u[1] * a1[2] - u[2] * a1[1], u[2] * a1[0] - u[0] * a1[2], u[0] * a1[1] - u[1] * a1[0]];
      const ang = Math.asin(Rs / dsn), dO = sub(O, p), dOn = nrm(dO), bo = Math.asin(Ro / dOn), uo = dO.map((q) => q / dOn);
      let tot = 0, lit = 0;
      for (let i = 0; i < n; i++) for (let k = 0; k < n; k++) {
        const x = (2 * (i + 0.5) / n - 1), y = (2 * (k + 0.5) / n - 1);
        if (x * x + y * y > 1) continue;
        tot++;
        const dir = u.map((q, j) => q + Math.tan(ang) * (x * a1[j] + y * a2[j])), dn = nrm(dir);
        const c = Math.acos(Math.min(1, dir.reduce((s, q, j) => s + q * uo[j], 0) / dn));
        if (!(c < bo && dOn < dsn)) lit++;
      }
      return lit / tot;
    };
    const Rs = 0.00465, S = [0, 0, 0], Ro = 4.26e-5, O = [1, 0, 0];   // a Sun and an Earth
    const cases = [[1 + 1e-4, 0, 0], [1 + 6e-4, 4.4e-5, 0], [1 + 6e-4, 4.9e-5, 0], [1 + 3e-3, 0, 0], [1 + 2e-4, 3e-4, 0], [1 + 6e-4, 4.65e-5, 2e-6], [1.02, 0, 0], [1.02, 2.5e-5, 0], [1 + 6e-4, 4.7e-5, 0]];
    let worst = 0;
    const got = cases.map((p) => { const f = N.shadowFraction(S, Rs, [{ pos: O, R: Ro }], p), b = brute(S, Rs, O, Ro, p); worst = Math.max(worst, Math.abs(f - b)); return f.toFixed(3); });
    // a craft orbiting a planet in the ecliptic, through its shadow every orbit
    const pl = N.elementsToState(K, { a: 1, e: 0, i: 0, Om: 0, w: 0, M: 0 }), gp = 3e-6 * K;
    const orb = N.elementsToState(gp, { a: 1.5e-4, e: 0, i: 0.02, Om: 0, w: 0, M: 0 });
    const craft = { pos: pl.pos.map((q, j) => q + orb.pos[j]), vel: pl.vel.map((q, j) => q + orb.vel[j]) };
    const srp = { cr: 1.3, areaM2: 20, massKg: 500 };
    const mk = (sh, srpOn = true) => N.makeSystem({ star: { name: 'S', gm: K }, bodies: [{ name: 'P', gm: gp, pos: pl.pos, vel: pl.vel, radius: Ro }],
      particles: [{ name: 'c', pos: craft.pos, vel: craft.vel, ...(srpOn ? { srp: { ...srp, ...(sh ? { shadow: sh } : {}) } } : {}) }], frame: 'barycentric' });
    const beta = N.srpBeta(srp, { name: 'S', gm: K });
    const ref = (t, x, v, out) => {
      const f = N.shadowFraction([x[0], x[1], x[2]], 695700 / 149597870.7, [{ pos: [x[3], x[4], x[5]], R: Ro }], [x[6], x[7], x[8]]);
      const dx = x[6] - x[0], dy = x[7] - x[1], dz = x[8] - x[2], r2 = dx * dx + dy * dy + dz * dz, k = f * beta * K / (r2 * Math.sqrt(r2));
      out[6] += k * dx; out[7] += k * dy; out[8] += k * dz;
    };
    const T = 3;
    const pos = (sys, o = {}) => N.bodyState(N.integrate(sys, T, { tol: 1e-13, off: ['drag'], ...o }), 'c', 'P').pos;
    const shd = pos(mk(true)), ind = pos(mk(null, false), { forces: [ref] }), noSh = pos(mk(null));
    const named = dist(pos(mk(['P'])), shd);
    check('shadow: fraction against a brute-force disc count; an orbit through the shadow equals an independent force and differs from none; named body equals all',
          worst < 3e-3 && dist(shd, ind) < 1e-13 && dist(shd, noSh) > 1e-10 && named === 0,
          `fractions ${got.join(', ')} (worst vs brute ${worst.toExponential(1)}); vs independent ${dist(shd, ind).toExponential(1)} AU; shadow moves it ${(dist(shd, noSh) * 1.496e8 * 1000).toFixed(1)} m in ${T} d`);
  }
  // 30. power-limited thrust
  {
    const st = N.elementsToState(K, { a: 1.8, e: 0.3, i: 0.05, Om: 0.2, w: 0.6, M: 2.5 });
    const mk = (thrust) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...(thrust ? { thrust } : {}) }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 300, { tol: 1e-13, ...opts }), 'c').pos;
    const m = 1000, acc = 149597870700 / 86400 ** 2;
    const flat = run(mk({ massKg: m, spans: [{ t0: 0, t1: 250, law: { forceN: [0.2], alpha: [0.3], beta: [0.1] } }] }));
    const flatP = run(mk({ massKg: m, spans: [{ t0: 0, t1: 250, law: { powerN: { f1: 0.2, fmax: 0.2, n: 0 }, alpha: [0.3], beta: [0.1] } }] }));
    const P = { f1: 1.2, fmax: 0.25, n: 1.9, rRef: 1 }, thr = [0.9, 0.0004];
    const law = { tRef: 0, powerN: P, throttle: thr, alpha: [0.2, 0.002], beta: [-0.05] };
    const got = run(mk({ massKg: m, spans: [{ t0: 0, t1: 120, law }, { t0: 130, t1: 250, law }] }));
    const pv = (c, x) => c.reduce((y, q, k) => y + q * x ** k, 0);
    let rMin = 9, rMax = 0;
    const ref = (t, x, v, out) => {
      const r = [x[3] - x[0], x[4] - x[1], x[5] - x[2]], u = [v[3] - v[0], v[4] - v[1], v[5] - v[2]];
      const rn = Math.hypot(...r), R = r.map((q) => q / rn);
      rMin = Math.min(rMin, rn); rMax = Math.max(rMax, rn);
      const F = pv(thr, t) * Math.min(P.fmax, P.f1 * rn ** -P.n), mg = F / m / acc, a = pv(law.alpha, t), b = law.beta[0];
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
      const T = [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]];
      const c = [mg * Math.cos(b) * Math.sin(a), mg * Math.cos(b) * Math.cos(a), mg * Math.sin(b)];
      for (let j = 0; j < 3; j++) out[3 + j] += c[0] * R[j] + c[1] * T[j] + c[2] * Nn[j];
    };
    const indep = N.bodyState([0, 120, 130, 250, 300].reduce((q, t, k) => N.integrate(q, t, { tol: 1e-13, ...(k === 1 || k === 3 ? { forces: [ref] } : {}) }), mk(null)), 'c').pos;
    const moved = dist(got, run(mk(null)));
    // mass: isp with a distance schedule (the reference path's r every day)
    const plain = N.integrate(mk(null), 0, { tol: 1e-13 });
    const rs = []; let q = plain;
    for (let t = 0; t <= 250; t += 1) { q = N.integrate(q, t, { tol: 1e-13 }); const b = N.bodyState(q, 'c').pos; rs.push([t, Math.hypot(...b)]); }
    const ms = N.thrustMassSchedule({ spans: [{ t0: 0, t1: 120, law }, { t0: 130, t1: 250, law }], massKg: m, isp: 1600, r: rs });
    let want = 0;
    for (const [a, b] of [[0, 120], [130, 250]]) { const n2 = 24000, hh = (b - a) / n2; for (let j = 0; j < n2; j++) { const t = a + (j + 0.5) * hh; want += pv(thr, t) * Math.min(P.fmax, P.f1 * N.scheduleAt(rs, t) ** -P.n) * hh; } }
    want = m - want * 86400 / (1600 * N.G0_SI);
    const massErr = Math.abs(N.scheduleAt(ms, 250) - want);
    const needR = (() => { try { N.thrustMassSchedule({ spans: [{ t0: 0, t1: 10, law }], massKg: m, isp: 1600 }); return false; } catch (e) { return true; } })();
    check('power-limited thrust: n = 0 equals the constant law; throttle x min(fmax, f1 r^-n) from the craft\'s distance equals an independent force across the knee; mass with a distance schedule exact; needs the schedule',
          dist(flat, flatP) < 1e-15 && dist(got, indep) < 1e-12 && moved > 1e-4 && rMin < (P.f1 / P.fmax) ** (1 / P.n) && rMax > (P.f1 / P.fmax) ** (1 / P.n) && massErr < 1e-6 && needR,
          `n = 0 ${dist(flat, flatP).toExponential(1)}, vs independent ${dist(got, indep).toExponential(1)} AU (moves it ${(moved * 1.496e8).toFixed(0)} km; r ${rMin.toFixed(2)}-${rMax.toFixed(2)} AU, knee ${((P.f1 / P.fmax) ** (1 / P.n)).toFixed(2)}), mass ${N.scheduleAt(ms, 250).toFixed(4)} vs ${want.toFixed(4)} kg (off ${massErr.toExponential(1)}), needs r ${needR}`);
  }
  // 29. kicks
  {
    const st = N.elementsToState(K, { a: 0.8, e: 0.3, i: 0.2, Om: 0.5, w: 0.4, M: 1.0 });
    const dvK = [2e-5, 5e-5, -1e-5];
    const mk = (kicks, extra = {}) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, thrust: { kicks, ...extra } }] });
    const kicked = N.integrate(mk([{ t: 30, dv: dvK }]), 80, { tol: 1e-13 });
    // by hand: to 30, add dv in the RTN frame there, on to 80
    const plain = (p, v, t0) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: p, vel: v }], epoch: t0 });
    const s30 = N.bodyState(N.integrate(plain(st.pos, st.vel, 0), 30, { tol: 1e-13 }), 'c');
    const r = s30.pos, u = s30.vel, rn = Math.hypot(...r), R = r.map((q) => q / rn);
    const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h), Nn = h.map((q) => q / hn);
    const T = [Nn[1] * R[2] - Nn[2] * R[1], Nn[2] * R[0] - Nn[0] * R[2], Nn[0] * R[1] - Nn[1] * R[0]];
    const v2 = [0, 1, 2].map((j) => u[j] + dvK[0] * R[j] + dvK[1] * T[j] + dvK[2] * Nn[j]);
    const hand = N.bodyState(N.integrate(plain(r, v2, 30), 80, { tol: 1e-13 }), 'c').pos;
    const errHand = dist(N.bodyState(kicked, 'c').pos, hand);
    const back = N.bodyState(N.integrate(kicked, 0, { tol: 1e-13 }), 'c');
    const errBack = Math.max(dist(back.pos, st.pos), dist(back.vel, st.vel) * 100);
    // chained at the kick: 0 -> 30 (kick in), 30 -> 80 (not again) equals one run
    const chain = N.bodyState(N.integrate(N.integrate(mk([{ t: 30, dv: dvK }]), 30, { tol: 1e-13 }), 80, { tol: 1e-13 }), 'c').pos;
    const errChain = dist(chain, N.bodyState(kicked, 'c').pos);
    const offRun = dist(N.bodyState(N.integrate(mk([{ t: 30, dv: dvK }]), 80, { tol: 1e-13, off: ['thrust'] }), 'c').pos,
                        N.bodyState(N.integrate(plain(st.pos, st.vel, 0), 80, { tol: 1e-13 }), 'c').pos);
    const toSI = 149597870700 / 86400 ** 2 * 86400, dvMs = Math.hypot(...dvK) * toSI;
    const ms = N.thrustMassSchedule({ kicks: [{ t: 30, dv: dvK, isp: 300 }], massKg: 4000, massAt: 0 });
    const stepOk = N.scheduleAt(ms, 29.99) === 4000 && Math.abs(N.scheduleAt(ms, 30.01) / (4000 * Math.exp(-dvMs / (300 * N.G0_SI))) - 1) < 1e-12;
    check('kicks: RTN kick equals the same dv by hand; back returns the start; chained runs equal one; off; mass steps by the rocket equation',
          errHand < 1e-12 && errBack < 1e-11 && errChain < 1e-12 && offRun < 1e-16 && stepOk,
          `vs hand ${errHand.toExponential(1)} AU, back ${errBack.toExponential(1)}, chained ${errChain.toExponential(1)}, off ${offRun}, ${dvMs.toFixed(1)} m/s at Isp 300 s: ${(4000 - N.scheduleAt(ms, 31)).toFixed(1)} kg`);
  }
  // push.js: the sun law, on/off, rhythm, spin, and a stream
  {
    const st = N.elementsToState(K, { a: 3.6, e: 0.62, i: 0.5, Om: 0.3, w: 1.1, M: -0.35 }), A = [6.87e-9, -1.22e-9, 4e-10];
    const mk = (push, p = {}) => N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: st.pos, vel: st.vel, push, ...p }] });
    const run = (sys, opts = {}) => N.bodyState(N.integrate(sys, 900, { tol: 1e-13, ...opts }), 'c').pos;
    const g = (r) => 0.1112620426 * (r / 2.808) ** -2.15 * (1 + (r / 2.808) ** 5.093) ** -4.6142;
    const ref = (t, x, v, o) => {
      const r = [0, 1, 2].map((j) => x[3 + j] - x[j]), u = [0, 1, 2].map((j) => v[3 + j] - v[j]), rn = Math.hypot(...r), f = g(rn);
      const h = [r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0]], hn = Math.hypot(...h);
      const R = r.map((q) => q / rn), W = h.map((q) => q / hn), T = [W[1] * R[2] - W[2] * R[1], W[2] * R[0] - W[0] * R[2], W[0] * R[1] - W[1] * R[0]];
      for (let j = 0; j < 3; j++) o[3 + j] += f * (A[0] * R[j] + A[1] * T[j] + A[2] * W[j]);
    };
    const term = { accel: A, sun: 'water-ice' }, mine = run(mk(term)), none = run(mk(undefined)), indep = run(mk(undefined), { forces: [ref] });
    const there = N.integrate(mk(term), 900, { tol: 1e-13 }), back = N.bodyState(N.integrate(there, 0, { tol: 1e-13 }), 'c').pos;
    const off = run(mk(term), { off: ['push'] });
    const newtons = run(mk({ forceN: A.map((q) => q * 149597870700 / 86400 ** 2 * 500), massKg: 500, sun: 'water-ice' }));
    let refuses = 0;
    for (const f of [() => N.integrate(mk(term), 9, { method: 'wh', step: 1 }), () => mk({ accel: A, from: 'nobody' }), () => mk({ accel: A, forceN: A, massKg: 1 }),
      () => mk({ accel: A, on: [[5, 3]] }), () => mk({ flow: { kgS: 1, speedMs: 1, areaM2: 1, massKg: 1 }, rhythm: { period: 1, terms: [[2]] } })]) try { f(); } catch (err) { refuses++; }
    check("push: a comet's own gas (the standard law) equals an independent force; newtons on a mass the same; back again; off equals none; bad input refused",
          N.sunFactor('water-ice', 1).toFixed(6) === '1.000000' && dist(mine, indep) < 1e-11 && dist(newtons, mine) < 1e-11 && dist(mine, none) > 1e-6 && dist(back, st.pos) < 1e-10 && dist(off, none) === 0 && refuses === 5,
          `at 1 AU ${N.sunFactor('water-ice', 1).toFixed(6)}, vs independent ${dist(mine, indep).toExponential(1)} AU (it moves the comet ${(dist(mine, none) * 1.496e8).toFixed(0)} km in 900 d), back ${dist(back, st.pos).toExponential(1)}, refused ${refuses} of 5`);
    // delay: the law reads the distance that much earlier
    const e = (delay) => N.pushEntries({ accel: [1, 0, 0], sun: 'water-ice', delay }, 1, () => -1)[0];
    const now = mk(undefined), was = N.integrate(now, -30, { tol: 1e-13 }), rWas = Math.hypot(...N.bodyState(was, 'c', 'S').pos);
    const late = Math.hypot(...N.pushVector(e(30), now.x, now.v, 0, K));
    check('push: with a delay, the strength is that of the distance 30 days earlier', Math.abs(late / g(rWas) - 1) < 1e-10, (late / g(rWas) - 1).toExponential(1));
  }
  {
    const far = { name: 'S', gm: 1e-30 }, a = [3e-6, -1e-6, 2e-6], u0 = 1e-3;   // no pull to speak of: exact answers
    const mk = (p) => N.makeSystem({ star: far, particles: [{ name: 'c', pos: [1, 0, 0], vel: [0, u0, 0], ...p }] });
    const at = (sys, t, opts = {}) => N.bodyState(N.integrate(sys, t, { tol: 1e-13, h0: 7, ...opts }), 'c').pos;
    const on = { accel: a, frame: 'inertial', on: [[10, 30]] }, kick = { frame: 'inertial', kicks: [{ t: 20, dv: [1e-4, 0, 0] }] };
    const exact = (k) => [0, 1, 2].map((j) => (j === 0 ? 1 + 25 * 1e-4 * k : 0) + (j === 1 ? u0 * 45 : 0) + a[j] * (200 + 20 * 15));
    const errOn = dist(at(mk({ push: on }), 45), exact(0)), errBoth = dist(at(mk({ push: on, thrust: kick }), 45), exact(1)), errOff = dist(at(mk({ push: on, thrust: kick }), 45, { off: ['thrust'] }), exact(0));
    check('push: on for a while, exactly; beside an engine kick; the kick off, the push stays', errOn < 1e-14 && errBoth < 1e-14 && errOff < 1e-14, [errOn, errBoth, errOff].map((q) => q.toExponential(1)).join(', ') + ' AU');
    // an engine is a push: one burn (newtons on a falling mass, on and off twice) flown by both, about a star that pulls
    const F = [0.02, 0.09, -0.03], massKg = [[0, 500], [60, 470]], on2 = [[5, 20], [25, 50]];
    const fly2 = (p) => at(N.makeSystem({ star: { name: 'S', gm: K }, particles: [{ name: 'c', pos: [1, 0, 0], vel: [0, 0.017, 0.001], ...p }] }), 60);
    const eng = fly2({ thrust: { spans: on2.map(([t0, t1]) => ({ t0, t1, forceN: F })), massKg } }), gas = fly2({ push: { forceN: F, massKg, on: on2 } }), idle = fly2({});
    check('push and thrust: the same burn by either is the same path', dist(eng, gas) < 1e-14 && dist(eng, idle) > 1e-4, `${dist(eng, gas).toExponential(1)} AU apart (the burn moves it ${(dist(eng, idle) * 1.496e8).toFixed(0)} km)`);
    // day and night: 1 + 0.8 cos(w t - 90 deg) + 0.3 cos(2 w t), period 0.52 d, twice integrated by hand
    const P = 0.52, w = 2 * Math.PI / P, t = 40, day = at(mk({ push: { accel: a, frame: 'inertial', rhythm: { period: P, terms: [[0.8, 90], [0.3, 0]] } } }), t);
    const s = t * t / 2 + 0.8 * (t / w - Math.sin(w * t) / (w * w)) + 0.3 * (1 - Math.cos(2 * w * t)) / (4 * w * w);
    const want = [0, 1, 2].map((j) => (j === 0 ? 1 : 0) + (j === 1 ? u0 * t : 0) + a[j] * s);
    check('push: a rhythm (two harmonics of a 12.5 h day) equals the integral by hand', dist(day, want) < 1e-12, `${dist(day, want).toExponential(1)} AU of ${(dist(want, [1, u0 * t, 0])).toExponential(1)}`);
    // spin: hovering over a turning source, and moving over it, see the same jet
    const src = { at: () => ({ pos: [1, 0, 0], vel: [0, 0, 0] }) }, spin = { period: 0.52, epoch: 3, pole: [0.3, -0.2, 0.9], terms: [[0.7, 40], [0.2, 100]] };
    const e = N.pushEntries({ accel: [1, 0, 0], from: src, falloff: { r0: 1e-6 }, spin }, 1, () => -1)[0], { X, Y } = e.spin;
    const put = (lon, d) => { const c = Math.cos(lon * Math.PI / 180), q = Math.sin(lon * Math.PI / 180); return Float64Array.from([0, 0, 0, ...[0, 1, 2].map((j) => (j === 0 ? 1 : 0) + d * (c * X[j] + q * Y[j]))]); };
    const mag = (lon, tt, d = 1e-6) => Math.hypot(...N.pushVector(e, put(lon, d), new Float64Array(6), tt, 1));
    let same = 0; for (let l = 0; l < 360; l += 30) same = Math.max(same, Math.abs(mag(l, 3) - mag(0, 3 - 0.52 * l / 360)));
    const peak = 1 + 0.7 + 0.2 * Math.cos(2 * (40 - 100) * Math.PI / 180);
    check('push: spin: the jet passes a hovering craft as a moving craft passes the jet; four times weaker at twice the distance', same < 1e-9 && Math.abs(mag(40, 3) / peak - 1) < 1e-9 && Math.abs(mag(40, 3, 2e-6) * 4 / peak - 1) < 1e-9, `difference ${same.toExponential(1)}, over the jet ${mag(40, 3).toFixed(4)} (by hand ${peak.toFixed(4)})`);
    // a stream met at 16.6 km/s, 2,171 km off, starting days away with week-long steps: the pass isn't stepped over
    const AU = 149597870700, V = 16600 * 86400 / AU, b = 2171e3 / AU, kgS = 1000, U = 1, area = 17, m = 389;
    const flow = { flow: { kgS, speedMs: U, areaM2: area, massKg: m }, from: src };
    const fly = N.integrate(N.makeSystem({ star: far, particles: [{ name: 'c', pos: [1 + b, -5 * V, 0], vel: [0, V, 0], push: flow }] }), 10, { tol: 1e-12, h0: 7 });
    const lost = (V - N.bodyState(fly, 'c', 'S').vel[1]) * AU / 86400, hand = area / m * kgS / (4 * Math.PI * U) * 16600 * Math.PI / 2171e3;
    check('push: a stream brakes a fast flyby by the amount worked out by hand, from week-long steps', Math.abs(lost / hand - 1) < 2e-3, `${lost.toExponential(4)} m/s, by hand ${hand.toExponential(4)}, ${fly.stats.steps} steps`);
    // hovering in it: blown outward by 1/2 cd A rho u^2 / m
    const h = N.pushEntries({ flow: { kgS, speedMs: 700, areaM2: area, massKg: m }, from: src }, 1, () => -1)[0], q = N.pushVector(h, Float64Array.from([0, 0, 0, 1 + 1e5 / AU, 0, 0]), new Float64Array(6), 0, 1);
    const out1 = q[0] * AU / 86400 ** 2, hover = area / m * kgS / (4 * Math.PI * 1e10 * 700) * 700 * 700;
    check('push: a hovering craft is blown outward by the same stream', Math.abs(out1 / hover - 1) < 1e-6 && q[1] === 0, `${out1.toExponential(3)} m/s2, by hand ${hover.toExponential(3)}`);
  }
  {
    // asteroids and comets outside their fixes (smallbodyfixes.js): the curve between samples against the integration itself
    const S = await import('/engine/index.js'), say = [];
    let worst = 0, far = 0;
    for (const [q, e] of [[0.3, 0.8], [0.75, 0.2], [0.95, 0.28], [1.36, 0.62], [1.36, 6.14], [2.1, 0.1]]) for (const dir of [1, -1]) {
      const v = Math.sqrt(K * (1 + e) / q), seg = S.integrateSmallBody(9000, [q, 0, 0], [0, v * 0.99, v * Math.sqrt(1 - 0.99 ** 2)], 9000 + dir * 400);
      let w = 0;
      for (let k = 0; k + 1 < seg.ts.length; k++) {
        const t = (seg.ts[k] + seg.ts[k + 1]) / 2, s = S.integrateSmallBody(seg.ts[k], seg.P[k], seg.V[k], t), p = s.P[s.P.length - 1];
        w = Math.max(w, dist(p, S.hermiteSample(seg, t).pos) / Math.hypot(...p) / 1e-5);
        if (q > 2) far = Math.max(far, seg.ts[k + 1] - seg.ts[k]);
      }
      worst = Math.max(worst, w);
      if (dir > 0) say.push(`${q} AU ${w.toFixed(3)}`);
    }
    check('small bodies: between samples the curve is within 0.2 of 1e-5 r at any distance; 16 days apart past 2 AU', worst < 0.2 && far === S.SMALL_BODY_SAMPLE_DAYS, `closest to the Sun, and worst: ${say.join(', ')}; ${far} d`);
  }
  // 34. sunlight's drag on a moving craft (Poynting-Robertson)
  {
    const sun = { name: 'S', gm: K }, c = N.C_AU_PER_DAY, beta = 1e-3, mu = K * (1 - beta), a0 = 0.1, e0 = 0.4;
    // whole orbits, from perihelion: what is left is the slow change alone
    const v0 = Math.sqrt(mu / a0 * (1 + e0) / (1 - e0)), days = 10 * 2 * Math.PI * Math.sqrt(a0 ** 3 / mu);
    const orbit = (off) => {
      const s = N.bodyState(N.integrate(N.makeSystem({ star: sun, particles: [{ name: 'c', pos: [a0 * (1 - e0), 0, 0], vel: [0, v0, 0], srp: { beta } }] }), days, { tol: 1e-14, off }), 'c', 'S');
      const rn = Math.hypot(...s.pos), v2 = s.vel.reduce((q, x) => q + x * x, 0), h = s.pos[0] * s.vel[1] - s.pos[1] * s.vel[0], a = 1 / (2 / rn - v2 / mu);
      return { a, e: Math.sqrt(1 - h * h / (mu * a)) };
    };
    const w = orbit(), still = orbit(['drag']), eta = beta * K / c;
    const da = (w.a - a0) / days / (-(eta / a0) * (2 + 3 * e0 * e0) / (1 - e0 * e0) ** 1.5), de = (w.e - e0) / days / (-2.5 * eta / (a0 * a0) * e0 / Math.sqrt(1 - e0 * e0));
    const flat = Math.abs(still.a / a0 - 1);
    // a tilted plate, and lopsided heat, by hand: light that comes at c R - u (so turned, and stronger or weaker), on a craft that points at where it sees the star
    const st = N.elementsToState(K, { a: 0.6, e: 0.7, i: 0.05, Om: 0.3, w: 1.1, M: 0.4 }), unit = N.srpBeta({ cr: 1, areaM2: 1, massKg: 1 }, sun);
    const run = (p, o = {}) => N.bodyState(N.integrate(N.makeSystem({ star: sun, particles: [{ name: 'c', pos: st.pos, vel: st.vel, ...p }] }), 300, { tol: 1e-14, ...o }), 'c').pos;
    const X = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], one = (a) => { const n = Math.hypot(...a); return a.map((q) => q / n); };
    const seen = (f) => (t, x, v, o) => {
      const r = [0, 1, 2].map((j) => x[3 + j] - x[j]), u = [0, 1, 2].map((j) => v[3 + j] - v[j]), rn = Math.hypot(...r), ray = r.map((q, j) => c * q / rn - u[j]);
      const L = one(ray), Nn = one(X(r, u)), T = X(Nn, L), F = f(L, T, Nn), s = K / (rn * rn) * (Math.hypot(...ray) / c) ** 2;
      for (let j = 0; j < 3; j++) o[3 + j] += s * F[j];
    };
    const sp = 0.3, df = 0.2, th = 40 * Math.PI / 180, area = 50, m = 600, ca = Math.cos(th);
    const plate = { srp: { plates: [{ areaM2: area, specular: sp, diffuse: df, tiltDeg: 40 }], massKg: m } };
    const plateF = seen((L, T) => { const n = L.map((q, j) => -ca * q + Math.sin(th) * T[j]); return L.map((q, j) => unit * area / m * ca * ((1 - sp) * q - 2 * (sp * ca + df / 3) * n[j])); });
    const k = [3e-5, 2e-5, -1e-5], heatF = seen((L, T, Nn) => L.map((q, j) => k[0] * q + k[1] * T[j] + k[2] * Nn[j]));
    const share = (p, f) => { const a = run(p); return dist(a, run({}, { forces: [f] })) / dist(a, run(p, { off: ['drag'] })); };
    const sPlate = share(plate, plateF), sHeat = share({ thermal: { k } }, heatF);
    const own = { thermal: { own: [-3e-9, 1e-9, 2e-9] } }, ownSame = dist(run(own), run(own, { off: ['drag'] }));
    check("sunlight's drag (Poynting-Robertson): an orbit shrinks and rounds at the rates of Burns et al. 1979; a tilted plate and lopsided heat equal the light as the craft sees it; own heat has none",
          Math.abs(da - 1) < 5e-4 && Math.abs(de - 1) < 5e-4 && flat < 1e-10 && sPlate < 2e-3 && sHeat < 2e-3 && ownSame === 0,
          `over 10 orbits (${days.toFixed(0)} d, e 0.4): da/dt ${da.toFixed(5)}, de/dt ${de.toFixed(5)} of the published rates, without drag a changes by ${flat.toExponential(1)}; plate and heat off by ${sPlate.toExponential(1)} and ${sHeat.toExponential(1)} of the drag; own heat ${ownSame}`);
  }
  // 35. jumps in area, mass, and own heat: each step reads its own side
  {
    const sun = { name: 'S', gm: K }, st = N.elementsToState(K, { a: 1, e: 0.2, i: 0.1, Om: 0.3, w: 1, M: 0.5 }), tj = 30.1234567, end = 60;
    const go = (p, s, t0, t1) => N.bodyState(N.integrate(N.makeSystem({ star: sun, particles: [{ name: 'c', ...s, ...p }], epoch: t0 }), t1, { tol: 1e-13 }), 'c', 'S');
    const srp = (areaM2, massKg = 1500) => ({ srp: { cr: 1.3, areaM2, massKg } }), jump = (a, b) => [[0, a], [tj, a], [tj, b]], spans = [{ t0: -1, t1: 61, forceN: [0, 0.05, 0.01] }];
    const one = [1e-8, 0, 0], two = [-2e-8, 1e-8, 0];
    const cases = { area: [srp(jump(80, 40)), srp(80), srp(40)], mass: [srp(80, jump(1500, 900)), srp(80, 1500), srp(80, 900)],
      'area by distance': [srp({ byR: [[0.5, 60], [1.5, 90]], scale: jump(1, 0.5) }), srp({ byR: [[0.5, 60], [1.5, 90]] }), srp({ byR: [[0.5, 30], [1.5, 45]] })],
      'thrust over mass': [{ thrust: { spans, massKg: jump(1500, 900) } }, { thrust: { spans, massKg: 1500 } }, { thrust: { spans, massKg: 900 } }],
      'own heat': [{ thermal: { own: [[0, one], [tj, two]] } }, { thermal: { own: one } }, { thermal: { own: two } }] };
    let worst = 0; const say = [];
    for (const [name, [law, a, b]] of Object.entries(cases)) {
      const fwd = dist(go(law, go(law, st, 0, tj), tj, end).pos, go(b, go(a, st, 0, tj), tj, end).pos);
      const back = dist(go(law, go(law, st, end, tj), tj, 0).pos, go(a, go(b, st, end, tj), tj, 0).pos);
      worst = Math.max(worst, fwd, back); say.push(`${name} ${(Math.max(fwd, back) * 149597870.7).toExponential(1)} km`);
    }
    // a step's start plus its length can round past the jump it lands on: many jump times, one is enough to show it
    let odd = 0;
    for (let k = 0; k < 60; k++) {
      const t = 0.002 + k * 0.0049, p = srp([[-1, 80], [t, 80], [t, 40]]);
      odd = Math.max(odd, dist(go(p, st, -0.7, t).vel, go(srp(80), st, -0.7, t).vel));
    }
    const q = [[0, 1], [5, 1], [5, 2], [9, 2]], sides = [N.scheduleAt(q, 5), N.scheduleAt(q, 5, 4), N.scheduleAt(q, 5, 6), N.scheduleAt(q, 9, 7), N.scheduleAt([[0, 1], [5, 1], [5, 2]], 5, 4)].join();
    check('a jump in area, mass, or own heat: the step that ends there reads the value before it, the next one the value after (forward and backward)',
          worst < 1e-12 && odd === 0 && sides === '2,1,2,2,1', `30 days later, against two runs with constant values: ${say.join(', ')}; 60 other jump times ${odd}; at the jump ${sides}`);
  }
  return out;
}"""


def main():
    res = run_engine_js(JS, None)
    fails = 0
    for r in res:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']}: {r['detail']}")
        fails += not r["ok"]
    print(f"checks: {len(res)}, failed: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
