#!/usr/bin/env python3
"""Self-checks of engine/nbody.js (engine 0.9.1), headless via Playwright.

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

    tools/.venv/bin/python tools/check_engine_nbody.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

JS = r"""async () => {
  const N = await import('/engine/nbody.js');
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
