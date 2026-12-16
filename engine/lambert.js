// lambert.js -- Stumpff functions and the universal-variable Lambert solver.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 987-1141.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { GM_SUN_AU3_DAY2 } from './constants.js';

/* =========================================================================
   LAMBERT SOLVER (for flight trajectories: Curiosity, Perseverance, etc.)
   Real interplanetary transfers are not a freehand curve between two
   points -- the heliocentric cruise segment of a real transfer (the
   part between Earth departure and Mars arrival/capture, deliberately
   the only part this simulator models, per scope) is a genuine
   Keplerian ellipse around the Sun, exactly like a planet's orbit. The
   Lambert problem is: given two position vectors and a time of flight,
   find the orbit connecting them. This uses the universal-variable
   formulation (Bate/Mueller/White; Vallado's standard reference
   approach), which handles elliptic/parabolic/hyperbolic cases with one
   continuous set of equations via the Stumpff functions C(z)/S(z) --
   preferred over older method-specific solvers (e.g. p-iteration) which
   have branch-selection pitfalls. Validated standalone (independent
   RK4 numerical re-propagation matched the Lambert-derived velocity to
   within ~13,000 km over a 254-day, 1.5 AU transfer, well under 0.01%)
   before integration here.
========================================================================= */

export function stumpffC(z) {
  if (z > 1e-6) {
    const sz = Math.sqrt(z);
    return (1 - Math.cos(sz)) / z;
  } else if (z < -1e-6) {
    const sz = Math.sqrt(-z);
    return (Math.cosh(sz) - 1) / (-z);
  } else {
    return 1 / 2 - z / 24 + z * z / 720; // series near z=0, avoids 0/0
  }
}
export function stumpffS(z) {
  if (z > 1e-6) {
    const sz = Math.sqrt(z);
    return (sz - Math.sin(sz)) / (sz * sz * sz);
  } else if (z < -1e-6) {
    const sz = Math.sqrt(-z);
    return (Math.sinh(sz) - sz) / (sz * sz * sz);
  } else {
    return 1 / 6 - z / 120 + z * z / 5040;
  }
}

// r1, r2 in AU; tofDays in days; shortWay true for a <180deg prograde
// sweep (what this file calls a Type-I-like transfer), false for
// >=180deg. Returns {v1, v2} in AU/day -- the velocity the spacecraft
// must have at r1 (and will have at r2) to make the transfer in exactly
// tofDays.
export function solveLambertUniversal(r1, r2, tofDays, shortWay) {
  function vSub(a, b) { return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]; }
  function vScale(a, s) { return [a[0]*s, a[1]*s, a[2]*s]; }
  function vDot(a, b) { return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]; }
  function vNorm(a) { return Math.sqrt(vDot(a, a)); }

  const r1mag = vNorm(r1);
  const r2mag = vNorm(r2);
  const cosDnu = vDot(r1, r2) / (r1mag * r2mag);
  const A = (shortWay ? 1 : -1) * Math.sqrt(r1mag * r2mag * (1 + cosDnu));
  if (A === 0) throw new Error("Lambert solver: degenerate geometry (A=0)");

  function yOfZ(z, C, S) {
    return r1mag + r2mag + A * (z * S - 1) / Math.sqrt(C);
  }
  // y(z) < 0 is not a numerical edge case -- it means z lies outside the
  // geometry this A (shortWay/longWay choice) can actually reach, and
  // Math.sqrt(y) below would go complex. tofOfZ returns NaN there so the
  // caller can treat it as "no information" rather than a valid TOF.
  function tofOfZ(z) {
    const C = stumpffC(z), S = stumpffS(z);
    const y = yOfZ(z, C, S);
    if (y < 0) return NaN;
    const chi = Math.sqrt(y / C);
    return (chi * chi * chi * S + A * Math.sqrt(y)) / Math.sqrt(GM_SUN_AU3_DAY2);
  }
  function f(zTry) { return tofOfZ(zTry) - tofDays; }

  // Find a genuine, verified sign-changing bracket by scanning rather than
  // assuming a fixed [-50, 50] window brackets the root. Two things break
  // that fixed-window assumption in practice: (1) the low end can fall in
  // the y(z)<0 invalid region (NaN), which a naive "loVal*hiVal > 0" check
  // silently misreads as "already bracketed" since NaN comparisons are
  // always false -- the search then walks the wrong direction and
  // converges on garbage with no error ever raised; (2) TOF(z) has a pole
  // at z=(2*pi)^2 (where stumpffC(z) -> 0) separating the 0-revolution
  // solution branch (z below the pole) from multi-revolution branches
  // (z above it) -- a wide fixed window can let bisection cross into the
  // wrong branch. Both failure modes were caught for real (New Horizons'
  // Earth->Jupiter leg: fixed-window bisection converged to z~50, on the
  // wrong side of the pole, giving a launch C3 of ~135 km^2/s^2 against
  // the real recorded 157.75 -- silently, with no thrown error). Fix:
  // scan the physically valid domain in front of the pole for the actual
  // (unique, since TOF(z) is monotonic within one branch) sign change,
  // then bisect only within that verified bracket.
  const zPole = 4 * Math.PI * Math.PI; // first 0-rev TOF(z) singularity
  const zScanMin = -8 * zPole; // generously covers realistic solar-system TOFs
  const zScanMax = zPole - 1e-6;
  const SCAN_N = 4000;
  let zLo = null, zHi = null, fLoVal = null, fHiVal = null;
  let prevZ = zScanMin, prevF = f(zScanMin);
  for (let k = 1; k <= SCAN_N; k++) {
    let z = zScanMin + (zScanMax - zScanMin) * (k / SCAN_N);
    let fz = f(z);
    // A NaN->finite transition means the y(z)=0 domain boundary lies
    // somewhere between prevZ (invalid) and z (valid) -- and the valid-
    // but-still-short-of-target window just past that boundary can be
    // much narrower than the scan's own grid spacing. Caught for real on
    // Lucy's Eurybates->Polymele leg (two slow-moving, closely-spaced
    // Trojans, ~34-day hop): the valid window was ~0.04 wide against
    // this grid's ~0.09 spacing, so the first finite sample landed
    // already past the root, with no finite negative sample ever
    // recorded to bracket against -- "could not bracket a root" even
    // though a root genuinely exists right at the domain's edge. Fix:
    // pin the boundary down by bisecting on sign(y(z)) (via finiteness
    // of f), then re-evaluate f just past it. As y->0+, tofOfZ(z)->0,
    // so f(z) there reliably approaches -tofDays (negative, since every
    // real transfer has tofDays>0) -- a trustworthy comparison point
    // even when the coarse grid alone would step right over it.
    if (!Number.isFinite(prevF) && Number.isFinite(fz)) {
      let zInvalid = prevZ, zValid = z;
      for (let b = 0; b < 60; b++) {
        const zMidB = (zInvalid + zValid) / 2;
        if (Number.isFinite(f(zMidB))) zValid = zMidB; else zInvalid = zMidB;
      }
      z = zValid;
      fz = f(z);
    }
    if (Number.isFinite(fz) && Number.isFinite(prevF) && prevF * fz < 0) {
      zLo = prevZ; zHi = z; fLoVal = prevF; fHiVal = fz;
      break;
    }
    if (Number.isFinite(fz)) { prevZ = z; prevF = fz; }
    else { prevF = fz; } // stay at same prevZ; next finite sample restarts comparison cleanly
  }
  if (zLo === null) {
    throw new Error("Lambert solver: could not bracket a root for z in the valid 0-rev domain");
  }

  let zMid = (zLo + zHi) / 2;
  for (let iter = 0; iter < 100; iter++) {
    zMid = (zLo + zHi) / 2;
    const fMid = f(zMid);
    if (Math.abs(fMid) < 1e-9 || (zHi - zLo) < 1e-13) break;
    if (fLoVal * fMid < 0) { zHi = zMid; fHiVal = fMid; } else { zLo = zMid; fLoVal = fMid; }
  }
  const z = zMid;
  const C = stumpffC(z), S = stumpffS(z);
  const y = yOfZ(z, C, S);

  const f_ = 1 - y / r1mag;
  const g_ = A * Math.sqrt(y / GM_SUN_AU3_DAY2);
  const gdot = 1 - y / r2mag;

  const v1 = vScale(vSub(r2, vScale(r1, f_)), 1 / g_);
  const v2 = vScale(vSub(vScale(r2, gdot), r1), 1 / g_);
  return { v1, v2 };
}
