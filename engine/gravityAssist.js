// gravityAssist.js -- vector helpers, flight velocity, patched-conic flybys, GA chain.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 2297-2383, 2449-2691, 2754-2970.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw, registerCache } from './registry.js';
import { coastElementsAt, coastsReady, isNbodyLeg } from './coastlegs.js';
import { AU_KM, GM_SUN_AU3_DAY2, SEC_PER_DAY } from './constants.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { solveKepler, solveKeplerHyperbolic, stateVectorToElements } from './kepler.js';
import { getGAFlybyMeta, getGAFlybyState } from './bodies.js';
import { computeFlightPosition } from './flights.js';
import { getBodyPositionAtDays, getSolvedLeg } from './multileg.js';

/* =========================================================================
   PATCHED-CONIC GRAVITY ASSIST PHYSICS ENGINE
   Root diagnosis: our Lambert solver finds the minimum-energy
   single-revolution orbit between two endpoint positions.  For missions
   like PSP or BepiColombo whose real trajectories are multi-revolution,
   highly-eccentric orbits dipping deep toward the Sun, the single-rev arc
   is completely wrong — e.g. PSP on a Venus→Venus leg sits at ~0.73 AU
   (Venus orbital radius) instead of 0.085 AU at its actual perihelion.

   Fix: patched-conic chaining.
     1. Leg 0 (launch → first flyby): Lambert solve as before.
     2. At each gravity_assist: compute the hyperbolic V_inf rotation to
        get the correct post-flyby heliocentric departure velocity.
     3. All subsequent segments: Keplerian propagation from post-GA state.
   The correct orbit (with the right eccentricity and perihelion) is then
   used for both position queries and arc rendering.

   Turn-direction selection: two candidate outgoing V_inf vectors exist
   (±rotation around the ecliptic-plane-normal axis). We propagate both
   to the next flyby body position and pick whichever gets closer, making
   the selection self-consistent with the mission's date sequence.
========================================================================= */

// Module-level 3-vector helpers (v3_ prefix to avoid shadowing the local
// closures inside Lambert / stateVectorToElements).
export function v3add(a, b)   { return [a[0]+b[0], a[1]+b[1], a[2]+b[2]]; }
export function v3sub(a, b)   { return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]; }
export function v3scale(a, s) { return [a[0]*s, a[1]*s, a[2]*s]; }
export function v3dot(a, b)   { return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]; }
export function v3cross(a, b) {
  return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
}
export function v3norm(a)     { return Math.sqrt(v3dot(a, a)); }
export function v3unit(a) {
  const m = v3norm(a);
  return m < 1e-15 ? [1, 0, 0] : v3scale(a, 1 / m);
}

// Rotate vector v by angle (radians) around unit axis k — Rodrigues formula.
export function rotateAroundAxis(v, k, angle) {
  const cosA  = Math.cos(angle), sinA = Math.sin(angle);
  const dot   = v3dot(k, v);
  const cross = v3cross(k, v);
  return [
    v[0]*cosA + cross[0]*sinA + k[0]*dot*(1 - cosA),
    v[1]*cosA + cross[1]*sinA + k[1]*dot*(1 - cosA),
    v[2]*cosA + cross[2]*sinA + k[2]*dot*(1 - cosA),
  ];
}

// Velocity (AU/day) at time t from a flight-element set.
// Element format: { a, e, i, Om, w, M0, epochDays } — same as getSolvedLeg
// returns and computeFlightPosition expects.  This is the velocity twin of
// computeFlightPosition, deriving Ėdot from Kepler's equation and rotating
// perifocal velocity into ecliptic via the standard 3-1-3 rotation.
export function computeFlightVelocity(el, t) {
  let xd, yd;
  if (el.e < 1) {
    const n    = Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a));
    const M    = el.M0 + n * (t - el.epochDays);
    const E    = solveKepler(M, el.e);
    const Edot = n / (1 - el.e * Math.cos(E));
    xd = -el.a * Math.sin(E) * Edot;
    yd =  el.a * Math.sqrt(1 - el.e * el.e) * Math.cos(E) * Edot;
  } else {
    // Hyperbolic twin of the above -- see computeFlightPosition's
    // comment for the a<0/|a|^3 convention. With a<0, the perifocal
    // position matching computeFlightPosition's r/nu formula is
    // x=a(cosh(H)-e), y=-a*sqrt(e^2-1)*sinh(H) (y>0 after periapsis,
    // i.e. prograde); differentiating gives xd/yd below. (Before engine
    // 0.5.0 / v1 PR #51, yd lacked the minus sign, flipping one velocity
    // component on every hyperbolic orbit.)
    const n    = Math.sqrt(GM_SUN_AU3_DAY2 / (-el.a * -el.a * -el.a));
    const M    = el.M0 + n * (t - el.epochDays);
    const H    = solveKeplerHyperbolic(M, el.e);
    const Hdot = n / (el.e * Math.cosh(H) - 1);
    xd = el.a * Math.sinh(H) * Hdot;
    yd = -el.a * Math.sqrt(el.e * el.e - 1) * Math.cosh(H) * Hdot;
  }

  const cosOm = Math.cos(el.Om), sinOm = Math.sin(el.Om);
  const cosW  = Math.cos(el.w),  sinW  = Math.sin(el.w);
  const cosI  = Math.cos(el.i),  sinI  = Math.sin(el.i);
  const xw = xd*cosW - yd*sinW;
  const yw = xd*sinW + yd*cosW;
  return [xw*cosOm - yw*cosI*sinOm, xw*sinOm + yw*cosI*cosOm, yw*sinI];
}

// Given incoming hyperbolic excess velocity (AU/day, planet frame), return
// the turn-angle magnitude and an orthonormal basis for the plane
// perpendicular to V_inf.
//
// Turn angle derivation: e_hyp = 1 + r_peri × v_inf² / GM_planet (km, km/s)
//   δ = 2 × arcsin(1 / e_hyp)
// This magnitude is exact -- straight from the hyperbolic-flyby vis-viva
// relation, given only periapsis and v_inf. What it does NOT fix is the
// roll angle: physically, every valid outgoing V_inf for a fixed δ lies
// on a cone of half-angle δ around the incoming V_inf direction, and
// where on that cone the real flyby lands depends on the actual approach
// geometry (the impact-parameter/B-plane vector), which isn't part of
// this simulator's per-leg data. flybyGeometry() only sets up the cone;
// computeGADeparture() below solves for the roll angle.
export function flybyGeometry(vInfIn, periapsisKm, planetRadiusKm, gmPlanetKm3S2) {
  const v = v3norm(vInfIn);
  if (v < 1e-12) return null;

  const v_kms  = v * AU_KM / SEC_PER_DAY;           // convert AU/day → km/s
  const r_peri = periapsisKm + planetRadiusKm;       // km, total periapsis radius
  const e_hyp  = 1 + r_peri * v_kms * v_kms / gmPlanetKm3S2;
  const delta  = 2 * Math.asin(Math.min(1, 1 / e_hyp));  // turn angle, radians

  // e1/e2: orthonormal basis spanning the plane perpendicular to V_inf,
  // so any point on the turn cone is e1*cos(phi) + e2*sin(phi) rotated
  // by delta around vInfIn (see vInfOutAtPhi).
  const vUnit = v3unit(vInfIn);
  const ref   = Math.abs(vUnit[2]) > 0.99 ? [1, 0, 0] : [0, 0, 1];
  const e1    = v3unit(v3cross(vUnit, ref));
  const e2    = v3cross(vUnit, e1); // unit already: vUnit ⟂ e1, both unit

  // eHyp/rPeriKm: the local hyperbola's own real eccentricity/periapsis,
  // exposed (not just used internally for delta above) so a SOI-relative
  // hodograph can be drawn for this flyby -- see computeGaSoiWindow. This
  // is exact real hyperbolic-flyby geometry from periapsisKm + the real
  // v_inf alone, independent of whether the SURROUNDING heliocentric
  // roll-angle fit (computeGADeparture's own evalPhi search) later gets
  // accepted or rejected by getGAChain's missTooLarge check -- it stays
  // correct even on legs where that outer fit is known-unreliable
  // (BepiColombo, PSP; see getGAChain's own long comment on why).
  return { delta, e1, e2, turnAngleDeg: delta * 180 / Math.PI, eHyp: e_hyp, rPeriKm: r_peri };
}

// Outgoing V_inf at roll angle phi (radians) around the incoming asymptote.
export function vInfOutAtPhi(vInfIn, geom, phi) {
  const cosPhi = Math.cos(phi), sinPhi = Math.sin(phi);
  const axis = [
    geom.e1[0] * cosPhi + geom.e2[0] * sinPhi,
    geom.e1[1] * cosPhi + geom.e2[1] * sinPhi,
    geom.e1[2] * cosPhi + geom.e2[2] * sinPhi,
  ];
  return rotateAroundAxis(vInfIn, axis, geom.delta);
}

// Compute the post-flyby heliocentric state at a gravity assist.
//
// The turn-angle magnitude is exact (see flybyGeometry). The one
// remaining unknown -- the B-plane roll angle -- is solved for, not
// guessed: since we know where the spacecraft is recorded as going next
// (the following gravity assist or Lambert-arrival body, at its real
// date), the roll angle that reproduces that known point IS the correct
// one, up to the accuracy of the Lambert/two-body approximation itself.
// This replaces an earlier version that only tried two roll angles
// (±90° about one arbitrary axis) and picked whichever was closer --
// close enough for gentle flybys to look right but off by a percent or
// two, and for steep ones (e.g. BepiColombo's ~200km-altitude Mercury
// passes) sometimes missing badly enough to come out hyperbolic
// (unbound) relative to the Sun, which broke rendering entirely.
//
// Miss distance vs. roll angle can have more than one local minimum
// (the cone can cross near the target region twice), so this scans the
// full circle coarsely first, then refines the best sample with a
// golden-section search -- safer than gradient descent from one guess.
//
// KNOWN RESIDUAL ACCURACY LIMITS (verified 2026-07-22 by comparing this
// solver's best-achievable miss distance, i.e. even at the optimal roll
// angle, against each flight's recorded next encounter -- see the "OLD
// best vs NEW best" instrumentation this comment describes; not left in
// the code, just documented here for whoever picks this up next):
//   - PSP (chemical propulsion, real ballistic coast-and-flyby profile):
//     this solver gets most flybys within ~0.1% of the recorded next
//     encounter (down from 10-140x worse under the old ±90° guess). A
//     few flybys -- consistently the ones preceded by PSP's longest
//     coast segments (400+ days) -- stay off by tens of millions of km
//     EVEN AT the optimal roll angle, meaning no roll-angle choice
//     explains it; the incoming velocity itself is slightly wrong. Most
//     likely cause: real trajectory-correction burns and solar
//     radiation pressure over a long coast, neither of which exists in
//     this simulator's leg data. Treat as a real, probably irreducible
//     limit of a pure patched-conic model without added per-leg state
//     vectors or an SRP term -- not a bug to keep re-tuning per pass.
//   - BepiColombo: stays inaccurate on most legs even at the optimal
//     roll angle, MUCH more so than PSP. Root cause is different in
//     kind, not degree: BepiColombo flies on continuous solar-electric
//     (ion) thrust between flybys, so the "coast on a fixed ellipse"
//     assumption this whole GA-chain model relies on is the wrong
//     physical model for its inter-flyby legs, independent of how well
//     any single flyby's turn is solved. (Consistent evidence: its one
//     leg that fits almost exactly is also its shortest coast -- ~90
//     days -- i.e. the segment with the least accumulated thrust to be
//     wrong about.) Closing this gap for real needs either real
//     state-vector checkpoints per leg or a low-thrust arc model; it is
//     not fixable by better flyby-geometry solving, so don't spend more
//     time on roll-angle/turn-angle tuning for BepiColombo specifically.
//     getGAChain() below DOES guard against the worst symptom (a bad
//     enough fit was rendering BepiColombo's current position out past
//     Mars, once nearly at Jupiter, for a mission that's actually
//     Mercury-bound) by falling back to the plain Lambert endpoint-to-
//     endpoint solve when a patched fit's miss is too large to trust --
//     see missAU/chordAU below. That fallback is a bound on how wrong
//     the picture can look, not a fix for WHY it drifts; the underlying
//     ion-thrust mismodeling is still there.
export function computeGADeparture(posGA, velPlanet, velArrival,
                             periapsisKm, planetRadiusKm, gmPlanetKm3S2,
                             nextBodyPos, nextT, epochT) {
  const vInfIn = v3sub(velArrival, velPlanet);
  const geom = flybyGeometry(vInfIn, periapsisKm, planetRadiusKm, gmPlanetKm3S2);
  if (!geom) return { pos: posGA, vel: velArrival, epochDays: epochT, missAU: 0 }; // no relative velocity to turn

  function evalPhi(phi) {
    const vDep = v3add(velPlanet, vInfOutAtPhi(vInfIn, geom, phi));
    try {
      const el = stateVectorToElements(posGA, vDep);
      // Reject only genuinely degenerate results (non-finite, or a=0 --
      // energy computation blew up). Hyperbolic (a<0, e>=1) is a real,
      // correctly-propagatable outcome now (see computeFlightPosition/
      // computeFlightVelocity's hyperbolic branches) -- New Horizons'
      // post-Jupiter state IS hyperbolic (e~1.03, genuinely escaping the
      // solar system), so excluding e>=1 here would systematically bias
      // the roll-angle search away from the physically correct answer
      // for exactly the flybys energetic enough to need this branch.
      if (!isFinite(el.a) || !isFinite(el.e) || el.a === 0) return { d: 1e30, vDep };
      const elFmt = { a: el.a, e: el.e, i: el.i, Om: el.Om, w: el.w, M0: el.M, epochDays: epochT };
      const pos   = computeFlightPosition({ elements: elFmt }, nextT);
      return { d: v3norm(v3sub(pos, nextBodyPos)), vDep };
    } catch (err) { return { d: 1e30, vDep }; }
  }

  const COARSE_N = 72; // 5° steps around the full roll-angle circle
  let bestPhi = 0, bestD = Infinity;
  for (let k = 0; k < COARSE_N; k++) {
    const phi = (k / COARSE_N) * 2 * Math.PI;
    const { d } = evalPhi(phi);
    if (d < bestD) { bestD = d; bestPhi = phi; }
  }

  // Golden-section refine within ±1 coarse step of the best sample.
  const step = (2 * Math.PI) / COARSE_N;
  let lo = bestPhi - step, hi = bestPhi + step;
  const gr = (Math.sqrt(5) - 1) / 2;
  for (let iter = 0; iter < 40; iter++) {
    const c = hi - gr * (hi - lo);
    const f = lo + gr * (hi - lo);
    if (evalPhi(c).d < evalPhi(f).d) hi = f; else lo = c;
  }

  const { vDep, d: finalD } = evalPhi((lo + hi) / 2);
  return {
    pos: posGA, vel: vDep, epochDays: epochT,
    // How far off, at the BEST achievable roll angle, this fit still is
    // from the real recorded next encounter -- and the direct distance
    // between the two points, as a reference scale for judging that.
    // getGAChain uses these to decide whether to trust this fit at all.
    missAU: finalD,
    chordAU: v3norm(v3sub(nextBodyPos, posGA)),
    // Forwarded from flybyGeometry -- the LOCAL hyperbola's own real
    // eccentricity/periapsis, for a SOI-relative hodograph. Real
    // regardless of missAU/whether this outer heliocentric fit gets
    // accepted (see flybyGeometry's own comment on eHyp/rPeriKm).
    eHyp: geom.eHyp, rPeriKm: geom.rPeriKm,
  };
}

// Real SOI entry/exit time bounds (days since J2000) for one flyby's own
// LOCAL planetocentric hyperbola -- the actual real window during which
// that body's gravity (not the Sun's) dominates local dynamics, used to
// decide when a SOI-relative hodograph is physically meaningful to show
// at all (see getGaSoiWindows/getHodographFrameOptions). Periapsis
// passage is fixed at tGA (this catalog's own established convention:
// the real burn/closest-approach happens exactly at a gravity_assist
// leg's own recorded date), so M0=0 there by definition; entry/exit are
// symmetric about it since an unpowered hyperbolic flyby is symmetric
// about its own periapsis.
//
// eHyp/rPeriKm: from flybyGeometry (via computeGADeparture's forwarded
// fields), real hyperbolic-flyby geometry from periapsisKm + real
// v_inf alone. soiRadiusAU: PLANET_META[body].soiRadiusAU -- callers
// MUST guard for bodies with none (the Moon; MOON_META has no SOI
// field, since Earth's own SOI dominates near it, not a separate lunar
// one in this simplified patched-conic model).
export function computeGaSoiWindow(eHyp, rPeriKm, soiRadiusAU, gmPlanetAU3Day2, tGA) {
  if (!(eHyp > 1) || !soiRadiusAU) return null; // no real v_inf, or a body with no SOI modeled
  const soiRadiusKm = soiRadiusAU * AU_KM;
  if (rPeriKm >= soiRadiusKm) return null; // degenerate (periapsis outside its own SOI) -- not expected with real data
  const aLocalAU = -(rPeriKm / (eHyp - 1)) / AU_KM; // a<0, this file's hyperbolic convention (see stateVectorToElements)
  const n = Math.sqrt(gmPlanetAU3Day2 / (-aLocalAU * -aLocalAU * -aLocalAU)); // rad/day
  const p = rPeriKm * (1 + eHyp); // semi-latus rectum, km (p = a(1-e^2), rearranged to avoid the near-cancellation in a*(1-e^2) directly)
  const cosNu = (p / soiRadiusKm - 1) / eHyp;
  const nu = Math.acos(Math.max(-1, Math.min(1, cosNu))); // domain-clamped, matches stateVectorToElements' own style
  // True anomaly -> hyperbolic anomaly, same formula stateVectorToElements
  // already uses (reused verbatim, not re-derived): tanh(H/2) =
  // sqrt((e-1)/(e+1)) * tan(nu/2). Clamped away from +-1 for float safety
  // only -- exact math never reaches the asymptote for a finite SOI radius.
  const tanhArg = Math.max(-1 + 1e-9, Math.min(1 - 1e-9,
    Math.sqrt((eHyp - 1) / (eHyp + 1)) * Math.tan(nu / 2)));
  const H = 2 * Math.atanh(tanhArg);
  const M = eHyp * Math.sinh(H) - H; // outbound branch (nu>0), so M>0
  const dt = M / n; // days from periapsis to the SOI boundary
  // nu (true anomaly magnitude at the real SOI boundary) is kept
  // alongside M/n/dt -- not used for the window bounds themselves, but
  // needed by getHodographElements' display-time dilation (see its own
  // comment): for a wide-SOI/close-periapsis encounter like this one,
  // M is already huge at the real boundary (H saturates fast), so
  // sweeping M linearly to stretch the display doesn't actually spread
  // the VISUAL motion out -- true anomaly is the parametrization that's
  // exactly linear in hodograph circle angle, with no such saturation.
  return { aLocalAU, eHyp, n, gmAU3Day2: gmPlanetAU3Day2, epochDays: tGA, tStart: tGA - dt, tEnd: tGA + dt, nuSoi: nu };
}

// Cache: flightKey → segment array built by getGAChain().
const _gaChainCache = registerCache({});

// Cache: flightKey → array of real per-flyby speed-change facts, one per
// gravity_assist leg, populated as a side effect of getGAChain()'s own
// loop below (which already computes the incoming/outgoing heliocentric
// velocity for every flyby to solve the turn geometry -- this just keeps
// a small record of it instead of throwing it away). Used by the
// educational "Flight profile" panel section (flightProfileHtml) to show
// a real, mission-specific boost/brake fact instead of an assumption.
const _gaEventsCache = registerCache({});

export function getGAEvents(flightKey) {
  if (!_gaEventsCache[flightKey]) getGAChain(flightKey);
  return _gaEventsCache[flightKey] || [];
}

// Real SOI-transit windows, one per gravity_assist leg that has one
// (Moon flybys and degenerate-v_inf cases have none) -- side effect of
// getGAChain, same caching precedent as getGAEvents above.
export function getGaSoiWindows(flightKey) {
  return getGAEvents(flightKey).map((ev) => ev.soiWindow).filter(Boolean);
}



// Build (or return cached) the patched-conic segment chain for a multi-leg
// flight.  Each entry covers one Lambert-leg time window:
//   { legIndex, elements, tStart, tEnd, isPatched }
// isPatched=false → standard Lambert elements (leg 0 or any leg before the
//   first gravity_assist), rendered as a single-revolution arc.
// isPatched=true  → Keplerian elements derived from the post-GA departure
//   state; may span multiple revolutions; rendered via time-step sampling.
//
// For flights with no gravity_assist legs, every segment has isPatched=false
// and the result is identical to what getSolvedLeg already produces.
// Flyby markers between fix legs (engine 0.13.0 / v1 in step): the
// heliocentric state where the drawn path crosses the flyby body's sphere
// of influence, before (dir -1) or after (dir +1) closest approach tGA,
// from the fix legs' own Lambert solves. The speeds there are the patched-
// conic "in" and "out" speeds a gravity assist changes (at closest
// approach the planet's own pull is still in the heliocentric speed).
// null if no lambert leg covers the crossing or none is found in 400 days.
function fixLegSoiState(flightKey, legs, body, tGA, soiAU, dir) {
  const lamAt = (t) => {
    for (let k = 0; k < legs.length; k++) {
      const lg = legs[k];
      if (lg.type !== 'lambert') continue;
      const d = daysSinceJ2000(parseFlightDate(lg.departDate)), a = daysSinceJ2000(parseFlightDate(lg.arrivalDate));
      if (t >= d && t <= a) return isNbodyLeg(lg) ? coastElementsAt(flightKey, k, t) : getSolvedLeg(flightKey, k).elements;
    }
    return null;
  };
  const dist = (t) => {
    const el = lamAt(t);
    if (!el) return null;
    const p = computeFlightPosition({ elements: el }, t), b = getGAFlybyState(body, t).pos;
    return Math.hypot(p[0] - b[0], p[1] - b[1], p[2] - b[2]);
  };
  let lo = tGA, hi = null;
  for (let step = 0.05; Math.abs(lo - tGA) < 400; step *= 1.5) {
    const t = lo + dir * step, r = dist(t);
    if (r === null) return null;
    if (r >= soiAU) { hi = t; break; }
    lo = t;
  }
  if (hi === null) return null;
  for (let it = 0; it < 50; it++) {
    const mid = 0.5 * (lo + hi), r = dist(mid);
    if (r === null) return null;
    if (r >= soiAU) hi = mid; else lo = mid;
  }
  const el = lamAt(hi);
  return { t: hi, pos: computeFlightPosition({ elements: el }, hi), vel: computeFlightVelocity(el, hi) };
}

export function getGAChain(flightKey) {
  if (_gaChainCache[flightKey]) return _gaChainCache[flightKey];
  if (!coastsReady(flightKey)) return []; // not kept: it needs the coasts beside the flybys (engine 0.41.0)

  const raw  = getRaw(flightKey);
  const legs = raw.legs;
  const segs = [];
  const gaEvents = _gaEventsCache[flightKey] = [];
  let postGA = null;   // { pos, vel, epochDays } after the most recent GA
  // The GA event's "speed after" can't be read off postGA.vel directly --
  // getGAChain sometimes REJECTS that patched state a few lines below
  // (missTooLarge) and falls back to a fresh Lambert refit instead, which
  // this record has to reflect too or it describes a discarded solution
  // instead of what's actually rendered (verified against real numbers:
  // New Horizons' recorded post-Jupiter fit is one of the rejected ones,
  // and postGA.vel alone gave a bogus ~5 km/s BRAKE where the real,
  // well-documented figure is a ~4 km/s BOOST). So this is only finalized
  // once the following lambert branch settles on its real elements.
  let pendingGaEvent = null;

  for (let i = 0; i < legs.length; i++) {
    const leg = legs[i];

    if (leg.type === 'lambert') {
      const tDepart = daysSinceJ2000(parseFlightDate(leg.departDate));
      const tArrive = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
      let elements, isPatched;

      if (isNbodyLeg(leg)) {
        // A coast is drawn by integration (coastlegs.js) and starts at a
        // measured fix: no Lambert solve. Anything that asks for its orbit
        // gets the osculating one, computed only then.
        segs.push({ legIndex: i, tStart: tDepart, tEnd: tArrive, isPatched: postGA !== null, coast: true,
          get elements() { return coastElementsAt(flightKey, i, tDepart); } });
        postGA = null;
        pendingGaEvent = null; // speeds come from the SOI crossings (below) or stay unset
        continue;
      }
      if (postGA === null) {
        // No prior GA: standard Lambert solve.
        elements  = getSolvedLeg(flightKey, i).elements;
        isPatched = false;
      } else if (leg.fromBody && typeof leg.fromBody === 'object' && leg.fromBody.fixedPos) {
        // The flyby is a marker only (engine 0.13.0 / v1 in step): the leg
        // after it starts at a measured fix (schema 2, e.g. Cassini), so
        // the fix-to-fix Lambert solve is the real path and the patched
        // roll-angle state is not used. The GA event still records the
        // flyby (body, date, periapsis, speeds from the two Lambert legs).
        elements  = getSolvedLeg(flightKey, i).elements;
        isPatched = true;
        postGA = null;
      } else {
        // After a GA: derive elements from post-flyby state vector. Two
        // ways this can be untrustworthy:
        //   1. Outright degenerate (non-finite, or a=0) -- the same
        //      condition evalPhi() inside computeGADeparture already
        //      screens for when scoring candidate roll angles. Can still
        //      happen here if EVERY roll angle came out degenerate.
        //      Hyperbolic (a<0, e>=1) is NOT included in this rejection
        //      -- it's a real, correctly-propagatable outcome (see
        //      computeFlightPosition's hyperbolic branch), needed for
        //      cases like New Horizons' post-Jupiter state (e~1.03,
        //      genuinely escaping the solar system).
        //   2. Technically bound (or hyperbolic), but the incoming velocity it was built
        //      from was already bad enough (see the SEP/ion-thrust note
        //      above) that even the best achievable roll angle still
        //      misses the real recorded next encounter by a wide margin.
        //      At that point the fit carries little more information
        //      than not fitting at all, and rendering it anyway produces
        //      nonsense -- two observed cases:
        //        - A BepiColombo leg whose best-case miss was ~650M km
        //          (many times the chord distance), which came out as a
        //          Jupiter-grazing a=2.1 AU / e=0.96 orbit for a
        //          spacecraft actually en route to a Mercury arrival
        //          months away.
        //        - An ESCAPADE leg (its one Earth flyby has almost no
        //          v_inf to work with -- see the mission's own loiter-
        //          then-flyby design) whose best-case miss was "only"
        //          ~73% of the chord distance -- which sounds passable,
        //          but the resulting a=1.02 AU / e=0.04 orbit never
        //          leaves the immediate neighborhood of Earth's own
        //          orbit (0.98-1.06 AU) despite this leg's real endpoint
        //          being Mars at 1.5+ AU. A miss that's merely "smaller
        //          than the chord" is not the same as "close to the
        //          target" -- a threshold near 100% of the chord passes
        //          fits that clearly never converge on it, so this is
        //          deliberately much stricter.
        // Either way, fall back to the plain Lambert solve for this leg
        // -- always well-posed (it's anchored to the two real endpoint
        // positions and the real time-of-flight, independent of GA
        // history) -- rather than trusting a wild extrapolation.
        //
        // missTooLarge is checked in ABSOLUTE AU, not as a percentage of
        // chordAU -- a catalog-wide survey (every isPatched=true leg's own
        // propagated position vs. its own real declared endpoint) found
        // the relative-to-chord version let genuinely bad fits through
        // whenever the chord itself was long: JUICE's Aug2024->Jan2025
        // leg missed its real target by 0.2554 AU (real, ~38M km) but
        // that was still under the old 20%-of-chord bound because the
        // chord itself was long enough, and the resulting arc rendered
        // as a plausible-looking curve that simply didn't connect to the
        // next leg -- a misleading "gap and jump" at the seam, worse than
        // the honest empty-gap fallback below, since it looks connected
        // until you check where it actually ends. The same survey found
        // a clean split around 0.02-0.03 AU between fits that were
        // genuinely close (imperceptible at any normal zoom) and fits
        // that were not, regardless of chord length -- what matters for
        // "does this look continuous" is the absolute miss, not its
        // fraction of one particular leg's own chord.
        const el = stateVectorToElements(postGA.pos, postGA.vel);
        const missTooLarge = postGA.missAU !== undefined && postGA.missAU > 0.03;
        if (isFinite(el.a) && isFinite(el.e) && el.a !== 0 && !missTooLarge) {
          elements  = {
            a: el.a, e: el.e, i: el.i,
            Om: el.Om, w: el.w,
            M0: el.M, epochDays: postGA.epochDays
          };
          isPatched = true;
        } else {
          // The patched (roll-angle) fit doesn't reach this leg's own
          // real endpoint closely enough to trust. Before giving up and
          // drawing nothing, try the plain Lambert solve instead -- it's
          // ALWAYS anchored exactly on the real endpoint (that's what
          // Lambert's problem guarantees). Its one failure mode is the
          // zero-revolution limit: a long gap the real craft covered in
          // more than one revolution gets a single bulging arc instead.
          // So accept it when that can't be the case (engine 0.6.0;
          // before, only e < 0.85 was accepted):
          //  - e < 0.85: well-behaved ellipse (the earlier rule);
          //  - e >= 1: a hyperbola never comes back, so there are no
          //    revolutions to miss (New Horizons after Jupiter is really
          //    hyperbolic, e ~ 1.4; Horizons matches it within 0.025 AU);
          //  - the leg spans under 0.6 of the fit's own period (the
          //    tools/check_lambert_sweep.py threshold), e.g. Parker's
          //    37-day Venus-to-waypoint leg 45 (within 0.007 AU).
          // Anything else keeps the honest gap.
          const plain = getSolvedLeg(flightKey, i).elements;
          const tofDays = tArrive - tDepart;
          const periodDays = plain.e < 1 && plain.a > 0 ? 2 * Math.PI * Math.sqrt(plain.a ** 3 / GM_SUN_AU3_DAY2) : Infinity;
          const singlePass = plain.e < 0.85 || plain.e >= 1 || tofDays < 0.6 * periodDays;
          if (isFinite(plain.a) && isFinite(plain.e) && singlePass) {
            elements  = plain;
            isPatched = true;
          } else {
            elements  = plain;
            isPatched = false;
          }
        }
        postGA = null;
      }
      if (pendingGaEvent && pendingGaEvent.speedsAt === 'soi') {
        pendingGaEvent = null; // speeds already taken at the SOI crossings
      } else if (pendingGaEvent) {
        // Only trust a computed speed number when isPatched is true, i.e.
        // the SAME condition getGAChain already uses to trust the patched
        // state for rendering. When it's false (a long, weakly-constrained
        // coast -- verified against New Horizons' 8-year post-Jupiter leg
        // to Pluto: even the BEST achievable roll angle misses the real
        // recorded arrival by ~29 AU against a ~29 AU chord, i.e. no real
        // signal at all), the fallback Lambert refit's implied velocity at
        // this point reflects an unrelated curve fit, not this flyby's
        // actual local physics (verified against PSP: legs whose fallback
        // triggered showed a ~14 km/s "boost" for a flyby whose periapsis
        // was too gentle to physically produce anywhere near that). Leave
        // speedOutKmS unset in that case; flightProfileHtml falls back to
        // a qualitative description instead of fabricating a number.
        if (isPatched) {
          pendingGaEvent.speedOutKmS = v3norm(computeFlightVelocity(elements, tDepart)) * AU_KM / SEC_PER_DAY;
          pendingGaEvent.aAfterAU = elements.a;
          pendingGaEvent.eAfter = elements.e;
        }
        pendingGaEvent = null;
      }
      segs.push({ legIndex: i, elements, tStart: tDepart, tEnd: tArrive, isPatched });

    } else if (leg.type === 'gravity_assist') {
      const tGA = daysSinceJ2000(parseFlightDate(leg.date));
      if (segs.length === 0) continue;  // GA before any Lambert — skip

      // Spacecraft arrival velocity from the preceding segment.
      const prev    = segs[segs.length - 1];
      const prevEl  = prev.coast ? coastElementsAt(flightKey, prev.legIndex, tGA) : prev.elements;
      const velArr  = computeFlightVelocity(prevEl, tGA);

      // Flyby body's state at flyby time (a planet, or -- e.g. Nozomi's
      // real 1998 lunar swingbys -- the Moon).
      const pState = getGAFlybyState(leg.body, tGA);

      // Look ahead to the next GA or Lambert arrival (for turn direction).
      let nextBodyPos = pState.pos, nextT = tGA + 180;
      for (let j = i + 1; j < legs.length; j++) {
        if (legs[j].type === 'lambert') {
          nextT       = daysSinceJ2000(parseFlightDate(legs[j].arrivalDate));
          nextBodyPos = getBodyPositionAtDays(legs[j].toBody, nextT);
          break;
        }
        if (legs[j].type === 'gravity_assist') {
          nextT       = daysSinceJ2000(parseFlightDate(legs[j].date));
          nextBodyPos = getGAFlybyState(legs[j].body, nextT).pos;
          break;
        }
      }

      const meta = getGAFlybyMeta(leg.body);
      postGA = computeGADeparture(
        pState.pos, pState.vel, velArr,
        leg.periapsisKm || 500, meta.radiusKm, meta.gmKm3S2,
        nextBodyPos, nextT, tGA
      );
      // Real SOI-relative hodograph window for this flyby, if this body
      // has one modeled (PLANET_META has soiRadiusAU; the Moon does
      // not -- see computeGaSoiWindow's own comment). Set unconditionally
      // here, not deferred like speedOutKmS below: eHyp/rPeriKm are real
      // hyperbolic-flyby geometry from periapsisKm + real v_inf alone,
      // independent of whether the outer heliocentric roll-angle fit
      // later gets accepted or rejected by the isPatched/missTooLarge
      // check further up this function.
      const gmPlanetAU3Day2 = meta.gmKm3S2 * (SEC_PER_DAY * SEC_PER_DAY) / (AU_KM * AU_KM * AU_KM);
      const soiWindow = computeGaSoiWindow(postGA.eHyp, postGA.rPeriKm, meta.soiRadiusAU, gmPlanetAU3Day2, tGA);
      if (soiWindow) { soiWindow.body = leg.body; soiWindow.legIndex = i; }
      pendingGaEvent = {
        legIndex: i, body: leg.body, date: leg.date, periapsisKm: leg.periapsisKm,
        speedInKmS: v3norm(velArr) * AU_KM / SEC_PER_DAY,
        speedOutKmS: undefined, // filled in once the next lambert leg settles on real elements
        aBeforeAU: prevEl.a, eBefore: prevEl.e,
        eHyp: postGA.eHyp, rPeriKm: postGA.rPeriKm, soiWindow,
      };
      // A marker between fix legs (engine 0.13.0 / v1 in step): speeds, a and e
      // in and out are taken where the path crosses the sphere of influence.
      const nextLeg = legs[i + 1];
      if (nextLeg && nextLeg.type === 'lambert' && nextLeg.fromBody && nextLeg.fromBody.fixedPos && meta.soiRadiusAU) {
        const sIn = fixLegSoiState(flightKey, legs, leg.body, tGA, meta.soiRadiusAU, -1);
        const sOut = fixLegSoiState(flightKey, legs, leg.body, tGA, meta.soiRadiusAU, +1);
        if (sIn && sOut) {
          // The Sun-only orbits through the SOI entry and exit states, both
          // evaluated at closest approach: the speed change between them is
          // the flyby's own, without the Sun's pull over the SOI passage
          // (months at Jupiter).
          const eIn = stateVectorToElements(sIn.pos, sIn.vel), eOut = stateVectorToElements(sOut.pos, sOut.vel);
          const elOf = (e, t0) => ({ a: e.a, e: e.e, i: e.i, Om: e.Om, w: e.w, M0: e.M, epochDays: t0 });
          const elIn = elOf(eIn, sIn.t), elOut = elOf(eOut, sOut.t);
          Object.assign(pendingGaEvent, {
            speedInKmS: v3norm(computeFlightVelocity(elIn, tGA)) * AU_KM / SEC_PER_DAY,
            speedOutKmS: v3norm(computeFlightVelocity(elOut, tGA)) * AU_KM / SEC_PER_DAY,
            aBeforeAU: eIn.a, eBefore: eIn.e, aAfterAU: eOut.a, eAfter: eOut.e,
            soiInDays: sIn.t, soiOutDays: sOut.t, speedsAt: 'soi',
          });
        }
      }
      gaEvents.push(pendingGaEvent);
    }
    // loiter / deepspace_maneuver: no effect on GA chain state
  }

  _gaChainCache[flightKey] = segs;
  return segs;
}
