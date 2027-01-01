// 2D drawing helpers of the solar view, ported from v1 src/js/app.js:
//   drawFlightArcByTime, ESTIMATE_DASH, drawMultiLegArcs   3048-3227
//   drawDiamondMarker, drawLagrangeMarkers, drawSOIOverlay 3229-3346
//   drawReferencePlane, drawWorldArrow, drawSolOverlay     3348-3456
//   drawOrbitEllipse, drawFlightArc, drawCurrentOrbitEllipse,
//   drawOrbitEllipseAroundPoint, drawSmallBodyOrbitEllipse,
//   drawSmallBodyArcByTime                                 8207-8596
//   LIMB_DARKENING, ATMOSPHERES, drawAtmosphere            8663-8681
//   SATURN_RINGS, SATURN_POLE, drawSaturnRingsHalf         8964-9010
//   hexWithAlpha, hexDarken, drawStars, bodyScreenRadius,
//   drawBody                                               10995-11102
// Port, don't rewrite: bodies are v1's; v1's closure globals (ctx,
// worldToScreen, rotateWorld, pxPerAU, viewW/H, selectedFlightKey,
// simDate, FLIGHTS_RAW) become module bindings set once per frame by
// bindFrame(). Rendering is synchronous, so one binding at a time is safe.
// Changes are marked "v2:". Physics comes only from the engine.
import {
  getRaw, isMultiLeg, getGAChain, getSolvedLeg, getLegBoundaries, getBodyPositionAtDays,
  isEarthSystemLeg, splitBySilence, coastAfterPath, computeFlightPosition, computeSmallBodyState,
  computeStateVector, solveKepler, solveKeplerHyperbolic, refPoleBasis, getLagrangePositions,
  PLANET_ELEMENTS, PLANET_META, BODY_ROTATION, GALACTIC_MOTION_DIR_ECLIPTIC,
  GM_SUN_AU3_DAY2, HELIO_CUTOFF_AU, DAYS_PER_CENTURY, D2R, AU_KM, readyNbodyLeg, coastsReady, nbodyLegState,
} from '../../../engine/index.js';
import { legSamples, sliceSamples, slidingGrids, orbitStarts, orbitWindows, ORBIT_ALPHA, ORBIT_WIDTH } from './pathcache.js'; // v2
export { orbitStarts, orbitWindows, ORBIT_ALPHA, ORBIT_WIDTH }; // v2: for solar.js (the start-up module list stays as it is)
import { splitByPlanned, strokePlanned } from './planned.js'; // v2

// v2: per-frame bindings (v1 closure globals).
let ctx = null, cam = null, worldToScreen = null, rotateWorld = null;
let pxPerAU = 70, viewW = 1, viewH = 1, selectedFlightKey = null, nowDays = 0;
export function bindFrame(c, camera, { days, selectedFlightKey: sel }) {
  ctx = c; cam = camera;
  worldToScreen = camera.worldToScreen; rotateWorld = camera.rotateWorld;
  pxPerAU = camera.pxPerAU; viewW = camera.viewW; viewH = camera.viewH;
  selectedFlightKey = sel || null; nowDays = days;
}
const FLIGHTS_RAW_get = (k) => getRaw(k); // v2: registry in place of FLIGHTS_RAW[k]

export function hexWithAlpha(hex, alpha) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

// Darkens a hex color toward black by the given fraction (0 = unchanged,
// 1 = pure black), used for the shadowed side of a planet. Mixing
// toward black (rather than just lowering alpha, which would let the
// dark space background show through and look translucent) keeps the
// sphere reading as a solid, lit object instead of a fading circle.
export function hexDarken(hex, fraction) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const k = 1 - fraction;
  return `rgb(${Math.round(r * k)},${Math.round(g * k)},${Math.round(b * k)})`;
}

/* ---------------------------------------------------------------- orbits */

export function drawOrbitEllipse(elements, daysSinceEpoch) {
  // Draw the full ellipse path for current osculating elements (approx,
  // using current a/e/i/Om/w — precise enough visually; orbit precesses
  // slowly so this is stable frame to frame).
  const T = daysSinceEpoch / DAYS_PER_CENTURY;
  const a = elements.a + elements.aDot * T;
  const e = elements.e + elements.eDot * T;
  const i = (elements.i + (elements.iDot / 3600) * T) * D2R;
  const Om = (elements.Om + (elements.OmDot / 3600) * T) * D2R;
  const varpi = (elements.varpi + (elements.varpiDot / 3600) * T) * D2R;
  const w = varpi - Om;

  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);

  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    const X = xi * cosOm - yi * sinOm;
    const Y = xi * sinOm + yi * cosOm;
    const Z = zi;
    return [X, Y, Z];
  }

  // v2: the half beyond the Sun is fainter, the more the steeper the view:
  // without perspective nothing else says which half is the near one.
  const N = 180;
  const points = [];
  const halves = [new Path2D(), new Path2D()]; // near, far
  let side = -1;
  for (let k = 0; k <= N; k++) {
    const E = (k / N) * 2 * Math.PI;
    const xOrb = a * (Math.cos(E) - e);
    const yOrb = a * Math.sqrt(1 - e * e) * Math.sin(E);
    const [X, Y, Z] = rotate(xOrb, yOrb);
    const [sx, sy, depth] = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    if (k > 0) {
      const s = depth > 0 ? 1 : 0;
      if (s !== side) halves[s].moveTo(points[k - 1][0], points[k - 1][1]);
      halves[s].lineTo(sx, sy);
      side = s;
    }
  }
  const alpha = ctx.globalAlpha;
  ctx.stroke(halves[0]);
  ctx.globalAlpha = alpha * (1 - 0.6 * Math.abs(Math.sin(cam.pitch)));
  ctx.stroke(halves[1]);
  ctx.globalAlpha = alpha;
  return points; // reused for click/hover hit-testing (hitTestPaths) -- no extra sampling cost
}

// Draws only the TRAVELED PORTION of a flight's transfer ellipse --
// from launch to arrival -- not the full closed loop drawOrbitEllipse
// draws for planets. A real flight has a start and end; showing the
// rest of the ellipse (the part the spacecraft never flew) would be
// misleading, not just visually noisy.
// tStart/tEnd optionally clip the drawn portion to a sub-interval of the
// flight's full [launchDays, arrivalDays] span (days since J2000) --
// used to render only a rolling window around "now" for an unselected,
// merely-in-transit flight (see the FLIGHTS_ORDER render loop) instead
// of its entire path. Defaults to the full span when omitted. Computed
// from mean motion directly (M0 is anchored at el.epochDays, not
// necessarily flight.launchDays -- true for a multi-leg leg's own solved
// elements) rather than assuming the clip bounds coincide with the
// flight's own endpoints.
export function drawFlightArc(flight, tStart, tEnd) {
  const el = flight.elements;
  const t0 = tStart !== undefined ? tStart : flight.launchDays;
  const t1 = tEnd !== undefined ? tEnd : flight.arrivalDays;
  // v2: the whole leg is sampled once and kept (pathcache.js); a window
  // is a slice of those samples between exact end points, instead of a
  // fresh 91-point sweep every frame. The whole leg uses v1's count
  // (fewer points to project); windows a denser set (denseN).
  const whole = t0 <= flight.launchDays && t1 >= flight.arrivalDays;
  const s = legSamples(flight, whole ? 'arc' : 'arc-dense', () => flightArcSamples(flight, whole));
  return strokeWorld(sliceSamples(s, t0, t1, (t) => flightArcPoint(el, t)));
}

// v2: samples per leg: v1's density for a 730-day (the +-365-day
// window's) stretch, at least v1's count for the whole leg, at most 10x.
function denseN(base, spanDays) {
  return Math.min(10 * base, Math.max(base, Math.ceil(base * spanDays / 730)));
}

// v2: v1's drawFlightArc sampling for the whole leg [launchDays,
// arrivalDays] (v1 body below, from the sweep), with each sample's time
// kept so a window can be cut from it: {t, p} (AU, heliocentric).
function flightArcSamples(flight, whole) {
  const el = flight.elements;
  const t0 = flight.launchDays, t1 = flight.arrivalDays;
  const N = whole ? 90 : denseN(90, t1 - t0);
  const t = [], p = [];
  if (el.e >= 1) {
    // Hyperbolic leg (escaping the Sun, e.g. the Voyagers after Jupiter):
    // the eccentric-anomaly sweep below is elliptic-only (sqrt(1 - e^2)
    // is NaN), so sample positions over time instead --
    // computeFlightPosition handles hyperbolic orbits.
    for (let k = 0; k <= N; k++) {
      const tk = t0 + (k / N) * (t1 - t0);
      t.push(tk); p.push(computeFlightPosition({ elements: el }, tk));
    }
    return { t, p };
  }
  const Eat = (mAnomaly) => {
    // Eccentric anomaly at a given (unnormalized) mean anomaly, walking
    // forward from M0 rather than solveKepler's normalized [0,2pi)
    // result directly, so the arc sweeps the correct direction/amount
    // even across a 0/2pi wrap.
    return solveKepler(mAnomaly, el.e);
  };
  const n = Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a));
  const M_launch = el.M0 + n * (t0 - el.epochDays);
  const M_arrival = el.M0 + n * (t1 - el.epochDays);

  const E_launch = Eat(M_launch);
  let E_arrival = Eat(M_arrival);
  // solveKepler normalizes into [0, 2pi); since M_arrival > M_launch by
  // construction (time only moves forward) and the transfer is well
  // under one full orbit, force E_arrival to be the value reached by
  // sweeping FORWARD from E_launch, not wrapped back below it.
  if (E_arrival < E_launch) E_arrival += 2 * Math.PI;
  const M_E_launch = E_launch - el.e * Math.sin(E_launch); // v2: = M_launch mod 2 pi
  for (let k = 0; k <= N; k++) {
    const E = E_launch + (k / N) * (E_arrival - E_launch);
    t.push(t0 + (E - el.e * Math.sin(E) - M_E_launch) / n); // v2: the sample's time (Kepler's equation)
    p.push(ellipsePoint(el, E));
  }
  return { t, p };
}

// v2: v1's rotate() of drawFlightArc: the point at eccentric anomaly E.
function ellipsePoint(el, E) {
  const x = el.a * (Math.cos(E) - el.e);
  const y = el.a * Math.sqrt(1 - el.e * el.e) * Math.sin(E);
  const cosOm = Math.cos(el.Om), sinOm = Math.sin(el.Om);
  const cosW = Math.cos(el.w), sinW = Math.sin(el.w);
  const cosI = Math.cos(el.i), sinI = Math.sin(el.i);
  const xw = x * cosW - y * sinW;
  const yw = x * sinW + y * cosW;
  const xi = xw;
  const yi = yw * cosI;
  const zi = yw * sinI;
  const X = xi * cosOm - yi * sinOm;
  const Y = xi * sinOm + yi * cosOm;
  const Z = zi;
  return [X, Y, Z];
}

// v2: the exact point of a flightArcSamples path at time t (a window's ends).
function flightArcPoint(el, t) {
  if (el.e >= 1) return computeFlightPosition({ elements: el }, t);
  const n = Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a));
  return ellipsePoint(el, solveKepler(el.M0 + n * (t - el.epochDays), el.e));
}

// v2: project and stroke world points (AU); returns the screen points
// (for hit-testing, as v1's arc functions did).
const MIN_STEP_PX = 1; // CSS px
function strokeWorld(world) {
  const points = [];
  let dx = 0, dy = 0; // the last point drawn
  ctx.beginPath();
  for (let k = 0; k < world.length; k++) {
    const [X, Y, Z] = world[k];
    const [sx, sy] = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    // Points under a pixel from the last one drawn add nothing to see, and
    // hundreds of them a frame can stall a phone's graphics. The end stays.
    if (k === 0) ctx.moveTo(sx, sy);
    else if (k < world.length - 1 && Math.abs(sx - dx) < MIN_STEP_PX && Math.abs(sy - dy) < MIN_STEP_PX) continue;
    else ctx.lineTo(sx, sy);
    dx = sx; dy = sy;
  }
  ctx.stroke();
  return points;
}

// v2: time samples of a patched-conic segment ({elements, tStart, tEnd},
// getGAChain), kept per segment; a window is a slice (drawFlightArcByTime's
// sampling, densified as denseN).
function drawSegmentByTime(seg, a, b) {
  const at = (t) => computeFlightPosition({ elements: seg.elements }, t);
  const whole = a <= seg.tStart && b >= seg.tEnd; // v1's count for the whole segment, denser for windows
  const s = legSamples(seg, whole ? 'time' : 'time-dense', () => {
    const N = whole ? 300 : denseN(300, seg.tEnd - seg.tStart), t = [], p = [];
    for (let k = 0; k <= N; k++) { const tk = seg.tStart + (k / N) * (seg.tEnd - seg.tStart); t.push(tk); p.push(at(tk)); }
    return { t, p };
  });
  return strokeWorld(sliceSamples(s, a, b, at));
}
// engine 0.18.0: a coast leg (model 'nbody') is integrated once by the
// engine, which keeps samples at every step; a window is a slice of them.
function drawNbodyLeg(solved, a, b) {
  const at = (t) => nbodyLegState(solved, t).pos;
  const s = legSamples(solved, 'nbody', () => ({ t: solved.ts, p: solved.P }));
  return strokeWorld(sliceSamples(s, a, b, at));
}
const _coastGrid = slidingGrids(); // v2: per flight, the coast's last lap

// One 360-degree loop of static, radians-based orbital elements (a in
// AU, e, i/Om/w already in radians, plus M0/epochDays -- the same shape
// flight-leg elements already use, e.g. getSolvedLeg's/getGAChain's
// output, or getCurrentOrbitElements' AU-converted geocentric/loiter
// output), optionally centered on a moving point (centerAU, default the
// origin/Sol). Used by the "current orbit" toggle to show one full
// revolution of whatever the spacecraft is CURRENTLY on.
//
// Anchored to the CURRENT position, not an arbitrary start point: swept
// 90 degrees of mean anomaly BEHIND where the spacecraft is right now
// through 300 degrees AHEAD (390 degrees total -- more than a full
// circle). Going past 360 is deliberate: the trailing 90 and leading 300
// together mean the last 30 degrees of the forward sweep retraces the
// same arc the trailing fade starts from, so as the spacecraft crosses a
// maneuver or gravity assist and the active leg's elements change, the
// new ellipse's forward sweep still reaches back far enough to visibly
// overlap where the old one's trail was -- letting a shift in aphelion/
// perihelion read as a change in an already-visible piece of the curve,
// not just an abrupt jump with no shared reference. The trailing 90 is
// drawn fading toward its far end (see TRAIL_FADE_STEPS below) rather
// than at full weight, both so it doesn't read as just another lap of a
// closed ring and so it stays visually secondary to the forward
// (solid, undiminished) projection, which is the part that actually
// anticipates what's coming. Weighted toward what's coming rather than
// centered/symmetric or starting from periapsis, so the recent-past and
// upcoming path both stay visually intact around wherever it actually
// is, per the user's own call. Mean anomaly (not eccentric or true
// anomaly) because it's the one that maps linearly to elapsed TIME,
// which is what "90 degrees ago" / "300 degrees from now" actually means
// here; gmAU3Day2 is the mean motion's own primary's GM (Sol for a
// heliocentric leg, the geocentric_orbit leg's own primaryBody otherwise
// -- see getCurrentOrbitElements), NOT always GM_SUN_AU3_DAY2.
// Returns null (draws nothing) for e>=1 -- a hyperbolic/parabolic path
// never closes into a bounded loop, so there's no ellipse to show.
export function drawCurrentOrbitEllipse(el, centerAU, gmAU3Day2, daysSinceEpoch) {
  // An open (hyperbolic) orbit: the craft is escaping the Sun (Voyager 1
  // after Jupiter, and again after Saturn), so there's no closed loop.
  // Draw where this orbit would take it if nothing else intervened -- the
  // same "as if no further flyby" view the ellipse gives a bound craft
  // (maintainer, 2026-12-02) -- forward only, from the craft out to the
  // edge of the Solar System view (HELIO_CUTOFF_AU), sampled by true
  // anomaly so the bend near perihelion stays smooth.
  if (el.e >= 1) {
    const heliocentric = gmAU3Day2 === GM_SUN_AU3_DAY2 && (!centerAU || centerAU.every((c) => c === 0));
    if (!heliocentric) return null;
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / Math.pow(-el.a, 3));
    const H = solveKeplerHyperbolic(el.M0 + n * (daysSinceEpoch - el.epochDays), el.e);
    const nuNow = 2 * Math.atan(Math.sqrt((el.e + 1) / (el.e - 1)) * Math.tanh(H / 2));
    const p = el.a * (1 - el.e * el.e); // semi-latus rectum (a < 0, e > 1, so p > 0)
    const cosEdge = (p / HELIO_CUTOFF_AU - 1) / el.e;
    // Outbound true anomaly where the path reaches the view's edge; the
    // asymptote (minus a hair) if it never gets that far out.
    const nuMax = Math.acos(-1 / el.e) - 1e-3;
    const nuEdge = cosEdge >= -1 && cosEdge <= 1 ? Math.min(Math.acos(cosEdge), nuMax) : nuMax;
    if (nuEdge <= nuNow) return null;
    const cosOm = Math.cos(el.Om), sinOm = Math.sin(el.Om);
    const cosW = Math.cos(el.w), sinW = Math.sin(el.w);
    const cosI = Math.cos(el.i), sinI = Math.sin(el.i);
    const STEPS = 240;
    const pts = [];
    ctx.beginPath();
    for (let k = 0; k <= STEPS; k++) {
      const nu = nuNow + (nuEdge - nuNow) * (k / STEPS);
      const r = p / (1 + el.e * Math.cos(nu));
      const xo = r * Math.cos(nu), yo = r * Math.sin(nu);
      const xw = xo * cosW - yo * sinW, yw = xo * sinW + yo * cosW;
      const xi = xw, yi = yw * cosI, zi = yw * sinI;
      const [sx, sy] = worldToScreen(xi * cosOm - yi * sinOm, xi * sinOm + yi * cosOm, zi);
      pts.push([sx, sy]);
      if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
    }
    ctx.stroke();
    return pts;
  }
  centerAU = centerAU || [0, 0, 0];
  const cosOm = Math.cos(el.Om), sinOm = Math.sin(el.Om);
  const cosW = Math.cos(el.w), sinW = Math.sin(el.w);
  const cosI = Math.cos(el.i), sinI = Math.sin(el.i);
  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw, yi = yw * cosI, zi = yw * sinI;
    return [xi * cosOm - yi * sinOm, xi * sinOm + yi * cosOm, zi];
  }
  const TRAILING_DEG = 90, FORWARD_DEG = 300;
  const n = Math.sqrt(gmAU3Day2 / (el.a * el.a * el.a)); // rad/day
  const M_now = el.M0 + n * (daysSinceEpoch - el.epochDays);

  function sampleAt(M) {
    // solveKepler normalizes M into [0, 2pi) internally, so it's already
    // correct for any M here regardless of sign/range -- each M maps to
    // its own definite (x,y), no "unwrap E to stay increasing" trick
    // needed (that's only for parametrizing directly by E across a
    // linear sweep, e.g. drawFlightArc; here E is re-derived fresh at
    // every sample).
    const E = solveKepler(M, el.e);
    const xOrb = el.a * (Math.cos(E) - el.e);
    const yOrb = el.a * Math.sqrt(1 - el.e * el.e) * Math.sin(E);
    const [x, y, z] = rotate(xOrb, yOrb);
    return worldToScreen(centerAU[0] + x, centerAU[1] + y, centerAU[2] + z);
  }

  // Trailing portion: drawn as short segments with per-segment alpha
  // (canvas has no per-vertex alpha on a single stroked path) ramping
  // from faint at the oldest point up toward full weight approaching
  // "now" -- a standard fading-tail technique, not a native stroke
  // gradient (which would follow the path's bounding box, not its curve).
  const TRAIL_FADE_STEPS = 48;
  const trailPoints = [];
  for (let k = 0; k <= TRAIL_FADE_STEPS; k++) {
    const M = M_now - TRAILING_DEG * D2R * (1 - k / TRAIL_FADE_STEPS);
    trailPoints.push(sampleAt(M));
  }
  const baseAlpha = ctx.globalAlpha;
  for (let k = 0; k < TRAIL_FADE_STEPS; k++) {
    const t = (k + 1) / TRAIL_FADE_STEPS; // 0 at the oldest end, 1 at "now"
    ctx.globalAlpha = baseAlpha * (0.06 + 0.94 * t * t);
    ctx.beginPath();
    ctx.moveTo(trailPoints[k][0], trailPoints[k][1]);
    ctx.lineTo(trailPoints[k + 1][0], trailPoints[k + 1][1]);
    ctx.stroke();
  }
  ctx.globalAlpha = baseAlpha;

  // Forward portion: solid, full weight -- the part that actually
  // anticipates an upcoming shift in aphelion/perihelion.
  const FORWARD_STEPS = 160;
  const fwdPoints = [];
  ctx.beginPath();
  for (let k = 0; k <= FORWARD_STEPS; k++) {
    const [sx, sy] = sampleAt(M_now + FORWARD_DEG * D2R * (k / FORWARD_STEPS));
    fwdPoints.push([sx, sy]);
    if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.stroke();

  // v2: v1 returned the raw sampleAt results, [sx, sy, rz]; hit-testing
  // only reads x/y, so they're returned as is.
  return trailPoints.concat(fwdPoints);
}

// Draws a satellite's orbit ellipse centered on a moving point (its
// primary's current position) rather than the origin -- needed for any
// moon, since it orbits its primary's current position, not Sol's fixed
// origin. Takes a satellite's element shape (aKm in km) rather than the
// planets' a-in-AU/centennial-rate shape, since these are genuinely
// different kinds of orbital elements, not the same structure reused.
// nodalPeriodDays/apsidalPeriodDays are optional, matching
// computeSatelliteOffset's convention (fixed Om/w if omitted).
export function drawOrbitEllipseAroundPoint(satElements, daysSinceEpoch, centerAU) {
  const a = satElements.aKm;
  const e = satElements.e;
  const i = satElements.iDeg * D2R;
  const Om = satElements.nodalPeriodDays
    ? (satElements.OmDeg0 - 360 * (daysSinceEpoch / satElements.nodalPeriodDays)) * D2R
    : satElements.OmDeg0 * D2R;
  const w = satElements.apsidalPeriodDays
    ? (satElements.wDeg0 + 360 * (daysSinceEpoch / satElements.apsidalPeriodDays)) * D2R
    : satElements.wDeg0 * D2R;

  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);

  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    const X = xi * cosOm - yi * sinOm;
    const Y = xi * sinOm + yi * cosOm;
    const Z = zi;
    return [X, Y, Z];
  }

  const N = 90;
  const points = [];
  ctx.beginPath();
  for (let k = 0; k <= N; k++) {
    const E = (k / N) * 2 * Math.PI;
    const xOrb = a * (Math.cos(E) - e);
    const yOrb = a * Math.sqrt(1 - e * e) * Math.sin(E);
    let [Xkm, Ykm, Zkm] = rotate(xOrb, yOrb);
    if (satElements.refPoleRaDec) { // equator-frame elements (see computeSatelliteOffset)
      const B = refPoleBasis(satElements);
      [Xkm, Ykm, Zkm] = [0, 1, 2].map((k) => B[0][k] * Xkm + B[1][k] * Ykm + B[2][k] * Zkm);
    }
    const X = centerAU[0] + Xkm / AU_KM;
    const Y = centerAU[1] + Ykm / AU_KM;
    const Z = centerAU[2] + Zkm / AU_KM;
    const [sx, sy] = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.stroke();
  return points;
}

// A small body's a/e/i/Om/w are fixed (SMALL_BODIES elements carry no
// secular rates the way PLANET_ELEMENTS do -- see drawOrbitEllipse), so
// its orbit shape doesn't depend on the current date at all: drawn
// directly from the polar conic equation swept over true anomaly,
// rather than needing daysSinceEpoch or an eccentric-anomaly solve.
export function drawSmallBodyOrbitEllipse(elements) {
  const a = elements.a, e = elements.e;
  const i = elements.iDeg * D2R;
  const Om = elements.OmDeg * D2R;
  const w = elements.wDeg * D2R;

  const cosOm = Math.cos(Om), sinOm = Math.sin(Om);
  const cosW = Math.cos(w), sinW = Math.sin(w);
  const cosI = Math.cos(i), sinI = Math.sin(i);
  function rotate(x, y) {
    const xw = x * cosW - y * sinW;
    const yw = x * sinW + y * cosW;
    const xi = xw;
    const yi = yw * cosI;
    const zi = yw * sinI;
    const X = xi * cosOm - yi * sinOm;
    const Y = xi * sinOm + yi * cosOm;
    const Z = zi;
    return [X, Y, Z];
  }

  const N = 180;
  const points = [];
  ctx.beginPath();
  for (let k = 0; k <= N; k++) {
    const nu = (k / N) * 2 * Math.PI;
    const r = (a * (1 - e * e)) / (1 + e * Math.cos(nu));
    const xOrb = r * Math.cos(nu);
    const yOrb = r * Math.sin(nu);
    const [X, Y, Z] = rotate(xOrb, yOrb);
    const [sx, sy] = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.stroke();
  return points;
}

// Same time-windowed-sampling pattern as drawFlightArcByTime, for a
// SMALL_BODIES entry instead of a flight leg -- used for long-period/
// near-parabolic comets (crossingWindowDays set, see hyakutake/
// mcnaught_hartley/mcnaught) in place of drawSmallBodyOrbitEllipse's
// closed-form full-ellipse sweep, which assumes a periodic, boundable
// orbit worth drawing in full. A one-time visitor doesn't have a
// meaningful "whole orbit" -- just the arc through its real crossing.
export function drawSmallBodyArcByTime(elements, tStart, tEnd) {
  const N = 300;
  const points = [];
  ctx.beginPath();
  for (let k = 0; k <= N; k++) {
    const t = tStart + (k / N) * (tEnd - tStart);
    const [X, Y, Z] = computeSmallBodyState(elements, t).pos;
    const [sx, sy]  = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.stroke();
  return points;
}

/* ---------------------------------------------------------- flight arcs */

// Draw a flight arc by sampling position at evenly-spaced time steps.
// Used for patched-conic segments that may span multiple revolutions —
// drawFlightArc's eccentric-anomaly sweep assumes a single revolution and
// would produce a single-loop arc even for 3-orbit segments like PSP's
// Venus→Venus legs.  300 steps gives smooth curves even at high eccentricity.
export function drawFlightArcByTime(elements, tStart, tEnd) {
  const N = 300;
  const points = [];
  ctx.beginPath();
  for (let k = 0; k <= N; k++) {
    const t = tStart + (k / N) * (tEnd - tStart);
    const [X, Y, Z] = computeFlightPosition({ elements }, t);
    const [sx, sy]  = worldToScreen(X, Y, Z);
    points.push([sx, sy]);
    if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.stroke();
  return points;
}

// Draw a multi-leg flight's lambert legs, with slightly decreasing
// opacity for later legs. For flights with gravity assists, patched-conic
// segments are drawn via time-step sampling (drawFlightArcByTime) so
// multi-revolution arcs render correctly; plain legs use drawFlightArc's
// closed-form sweep.
//
// v2: opts.fade false: no per-leg fade (the selected craft's strength is its
// orbit's, pathcache.js); opts.coast false: leave out the calculated lap
// (drawCoastLap, drawn once however many windows the legs are cut into).
//
// opts.windowStart/windowEnd (days since J2000), if given, restrict
// drawing to whatever portion of each leg falls within that range --
// legs with no overlap at all are skipped outright. Omit both to draw
// every leg in full (used for the selected flight: an explicit click is
// "show me the whole thing"). opts.alphaScale multiplies the whole
// leg-fade opacity, used to keep an unselected, merely-in-transit
// flight's path visually quieter than the one the user actually clicked.
//
// v2: planet_stay placeholders (the flight's planet-centred legs, tier 2,
// not loaded; docs/v2-port-plan.md 1.2) are never drawn here, and never
// as a Lambert arc. They aren't lambert legs, so lambertEntries skips them,
// exactly as v1 skips the planetocentric legs they stand for: time spent
// at a body isn't drawn in the Solar System view (boundBodyAt), and a
// flyby's planet-centred hyperbola is sub-pixel at AU scale. The craft's
// marker sits at the primary's centre meanwhile (computeMultiLegPosition).
// A lambert leg after a placeholder has a smaller index than in v1, but
// getGAChain/getSolvedLeg take the same current-array index, so the
// lookups below stay consistent (parity check: 0 km path-only).
export const ESTIMATE_DASH = [6, 5];
export function drawMultiLegArcs(flightKey, opts) {
  opts = opts || {};
  const { windowStart, windowEnd, alphaScale = 1, fade = true, coast: withCoast = true } = opts;
  const raw   = FLIGHTS_RAW_get(flightKey);
  const hasGA = raw.legs.some(l => l.type === 'gravity_assist');
  const lambertEntries = raw.legs
    .map((leg, i) => ({ leg, i }))
    .filter(({ leg }) => leg.type === 'lambert');

  // Screen-point arrays actually drawn, one per leg -- returned so the
  // caller can register them for click/hover hit-testing (hitTestPaths).
  // A separate array per leg (rather than one flattened list) so a
  // skipped/rejected-fit leg's gap never creates a false connecting
  // segment between two otherwise-unrelated legs.
  const segments = [];

  lambertEntries.forEach(({ leg, i }, seqIndex) => {
    // Legs that stay near Earth belong to the Earth system, not this view
    // (see boundBodyAt).
    if (isEarthSystemLeg(flightKey, i)) return;
    let legStart, legEnd, drawFn;
    const prevLeg = raw.legs[i - 1];
    const followsGA = !!(prevLeg && prevLeg.type === 'gravity_assist');
    if (leg.model === 'nbody') {
      // engine 0.18.0: a coast drawn by physics. Integrated the first time
      // it is drawn, in the worker (data/pathsolver.js): not drawn until it is
      // in. Only legs in the window get here.
      const bd = getLegBoundaries(flightKey).find((q) => q.index === i);
      if (windowStart !== undefined && bd && (bd.aDays < windowStart || bd.dDays > windowEnd)) return;
      const solved = readyNbodyLeg(flightKey, i);
      if (!solved) return;
      legStart = solved.tStart; legEnd = solved.tEnd;
      drawFn = (t0, t1) => drawNbodyLeg(solved, t0, t1);
    }
    if (!drawFn && hasGA) {
      if (!coastsReady(flightKey)) return; // the chain needs the coasts beside its flybys
      const segs = getGAChain(flightKey);
      const seg  = segs.find(s => s.legIndex === i);
      if (seg && seg.isPatched) {
        // Post-GA orbit: may be multi-revolution; use time-step rendering.
        legStart = seg.tStart; legEnd = seg.tEnd;
        drawFn = (t0, t1) => drawSegmentByTime(seg, t0, t1); // v2: kept samples
      }
    }
    if (followsGA && !drawFn) {
      // Rejected by getGAChain: neither the patched fit nor the plain
      // Lambert refit is trusted (a long gap the zero-revolution solve
      // could bulge across; see the acceptance rule in gravityAssist.js).
      // Draw nothing rather than a confidently wrong shape; the marker
      // (computeMultiLegPosition) still moves. Since engine 0.6.0 no leg
      // in the catalog falls here (New Horizons' post-Jupiter leg and
      // Parker's leg 45 are accepted single-pass fits).
      return;
    }
    if (!drawFn) {
      // First leg (pre-GA Lambert), or no GA at all: standard
      // eccentric-anomaly arc, which drawFlightArc can clip directly.
      const solved = getSolvedLeg(flightKey, i);
      legStart = solved.launchDays; legEnd = solved.arrivalDays;
      drawFn = (t0, t1) => drawFlightArc(solved, t0, t1);
    }

    let drawStart = legStart, drawEnd = legEnd;
    if (windowStart !== undefined) {
      drawStart = Math.max(legStart, windowStart);
      drawEnd   = Math.min(legEnd, windowEnd);
      if (drawStart >= drawEnd) return; // this leg doesn't overlap the window at all
    }

    ctx.globalAlpha = (fade ? Math.max(0.4, 1.0 - seqIndex * 0.15) : 1) * alphaScale;
    // A leg flagged "estimate" is a projection with no data behind it
    // (see docs/outer-missions-plan.md §3): drawn dashed so it reads as
    // a guess. Legs pinned by known endpoints and physics stay solid.
    // Unplanned silences are dashed too (unplannedSilences).
    splitBySilence(flightKey, drawStart, drawEnd).forEach(([a, b, silent]) => {
      const dashed = leg.estimate || silent;
      // v2: the rest is cut again at the planned spans' edges (planned.js),
      // dotted inside; a calculated stretch keeps its dash.
      (dashed ? [[a, b, false]] : splitByPlanned(flightKey, a, b)).forEach(([c, d, planned]) => {
        if (dashed) ctx.setLineDash(ESTIMATE_DASH);
        const pts = strokePlanned(ctx, planned, () => drawFn(c, d));
        if (dashed) ctx.setLineDash([]);
        if (pts && pts.length) {
          if (dashed) pts.estimate = true; // the hover glow dashes it too
          if (planned) pts.planned = true; // and dots this one
          segments.push(pts);
        }
      });
    });
    ctx.globalAlpha = 1.0;
  });

  // Loiter legs (a stay at a moving Lagrange point) aren't in
  // lambertEntries above, but a real path exists for them too -- the
  // point co-orbits the Sun with its parent planet, so a loiter of more
  // than a few weeks sweeps a real, substantial arc (Chang'e 2's ~8-month
  // Earth_L2 loiter sweeps ~240 degrees of Earth's own orbit; ESCAPADE's
  // ~11-month loiter sweeps even more). Leaving it undrawn produced a
  // visually wrong gap-and-jump between the leg before and the leg after
  // -- unlike the Lambert-fit "honest gap" cases above, there's no
  // uncertainty here: the Lagrange point's position is exactly
  // computable at every moment (same getBodyPositionAtDays lookup the
  // marker/position code already uses), so there's no reason to hide it.
  // Since 2026-11-28 the Solar System view doesn't draw time spent at a
  // body (boundBodyAt), so loiters and held stays below are skipped; the
  // code stays for the Earth-system view to reuse.
  if (opts.includeBoundStays) getLegBoundaries(flightKey).forEach((b) => {
    if (b.type !== 'loiter' || b.dDays === null) return;
    let drawStart = b.dDays, drawEnd = b.aDays;
    if (windowStart !== undefined) {
      drawStart = Math.max(b.dDays, windowStart);
      drawEnd   = Math.min(b.aDays, windowEnd);
      if (drawStart >= drawEnd) return;
    }
    const N = 120;
    const pts = [];
    ctx.globalAlpha = 0.4 * alphaScale;
    ctx.beginPath();
    for (let k = 0; k <= N; k++) {
      const t = drawStart + (k / N) * (drawEnd - drawStart);
      const [X, Y, Z] = getBodyPositionAtDays(b.location, t);
      const [sx, sy]  = worldToScreen(X, Y, Z);
      pts.push([sx, sy]);
      if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
    }
    ctx.stroke();
    ctx.globalAlpha = 1.0;
    if (pts.length) segments.push(pts);
  });

  // Same idea, for a gap this catalog's schema has no dedicated leg type
  // for at all: an extended stay at an intermediate small-body target
  // between two lambert legs, e.g. Dawn's real ~14 months orbiting Vesta
  // before departing for Ceres. computeMultiLegPosition already has a
  // correct fallback for the MOVING MARKER during a gap like this --
  // "wherever the most recently-reached body still is," tracking its
  // real ongoing motion (see that function's own comment) -- but until
  // now the drawn PREVIEW arc had no equivalent, leaving a real,
  // visible gap with no line at all (for Dawn, ~3.9 AU -- exactly how
  // far Vesta itself travels along its own orbit in 14 months, not a
  // rendering glitch). Detects ANY such gap between consecutive
  // lambert/geocentric_orbit boundaries (not just Dawn's), so this
  // fixes the same category of issue wherever else it exists in the
  // catalog too.
  const posBoundaries = getLegBoundaries(flightKey)
    .filter((b) => b.type === 'lambert' || b.type === 'geocentric_orbit');
  for (let k = 0; opts.includeBoundStays && k < posBoundaries.length - 1; k++) {
    const prevB = posBoundaries[k], nextB = posBoundaries[k + 1];
    if (nextB.dDays <= prevB.aDays) continue; // legs are back-to-back, no gap to fill
    const heldBodyKey = raw.legs[prevB.index].toBody;
    // A fixedPos endpoint (a one-off recorded ephemeris waypoint, not a
    // real ongoing body) has no ongoing position to track -- leave that
    // case as an honest gap rather than inventing one.
    if (typeof heldBodyKey !== 'string') continue;
    let drawStart = prevB.aDays, drawEnd = nextB.dDays;
    if (windowStart !== undefined) {
      drawStart = Math.max(drawStart, windowStart);
      drawEnd   = Math.min(drawEnd, windowEnd);
      if (drawStart >= drawEnd) continue;
    }
    const N = 120;
    const pts = [];
    ctx.globalAlpha = 0.4 * alphaScale;
    ctx.beginPath();
    for (let i = 0; i <= N; i++) {
      const t = drawStart + (i / N) * (drawEnd - drawStart);
      const [X, Y, Z] = getBodyPositionAtDays(heldBodyKey, t);
      const [sx, sy]  = worldToScreen(X, Y, Z);
      pts.push([sx, sy]);
      if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
    }
    ctx.stroke();
    ctx.globalAlpha = 1.0;
    if (pts.length) segments.push(pts);
  }

  if (withCoast) {
    const pts = drawCoastLap(flightKey, { windowStart, windowEnd, alpha: 0.6 * alphaScale });
    if (pts) segments.push(pts);
  }
  return segments;
}

// After the data: the calculated orbit of a craft still at work
// (coastAfterPath), dashed, up to the current date (one lap at most).
export function drawCoastLap(flightKey, { windowStart, windowEnd, alpha }) {
  const coast = coastAfterPath(flightKey);
  if (!coast) return null;
  let a = coast.tStart, b = Math.max(nowDays, coast.tStart); // v2: nowDays for daysSinceJ2000(simDate)
  if (windowStart !== undefined) { a = Math.max(a, windowStart); b = Math.min(b, windowEnd); }
  a = Math.max(a, b - coast.period);
  if (!(b > a)) return null;
  ctx.globalAlpha = alpha;
  ctx.setLineDash(ESTIMATE_DASH);
  // v2: the lap up to now slides with the date: grid samples kept
  // between frames (pathcache.js), v1's 300 per lap, exact ends.
  const at = (tt) => computeFlightPosition({ elements: coast.elements }, tt);
  const grid = _coastGrid(flightKey)(coast, coast.period / 300, a, b, at);
  const pts = strokeWorld([at(a), ...grid, at(b)]);
  ctx.setLineDash([]);
  ctx.globalAlpha = 1.0;
  if (!pts || !pts.length) return null;
  pts.estimate = true;
  return pts;
}

/* -------------------------------------------------------------- markers */

// Draw a small diamond (rotated square) at a world-space AU position.
// Used for Lagrange point markers — distinct from the circular body
// markers so L-points are visually identifiable at a glance.
// size: half-diagonal in pixels; color: CSS color string; alpha: 0-1.
export function drawDiamondMarker(worldPos, size, color, alpha, label) {
  const [sx, sy] = worldToScreen(worldPos[0], worldPos[1], worldPos[2] || 0);
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(sx,        sy - size); // top
  ctx.lineTo(sx + size, sy        ); // right
  ctx.lineTo(sx,        sy + size); // bottom
  ctx.lineTo(sx - size, sy        ); // left
  ctx.closePath();
  ctx.stroke();
  if (label) {
    ctx.fillStyle = color;
    ctx.font = '9px sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(label, sx + size + 3, sy + 3);
  }
  ctx.restore();
}

// Draw Lagrange point markers for the selected multi-leg flight, or for
// any planet whose markers are pinned via the legend toggle (future).
// Currently: if the selected flight has loiter legs referencing a Lagrange
// point (e.g. "Earth_L2"), draw that point's marker at its live position
// for the current frame epoch.  L1/L2/L4/L5 all move with the planet.
export function drawLagrangeMarkers(daysSinceEpoch) {
  if (!selectedFlightKey) return;
  const raw = FLIGHTS_RAW_get(selectedFlightKey);
  if (!raw || !isMultiLeg(raw)) return; // v2: also false while the path isn't loaded

  // Collect unique (planetName, lpName) pairs from loiter legs
  const seen = new Set();
  raw.legs.forEach((leg) => {
    if (leg.type !== 'loiter' || !leg.location) return;
    const parts = leg.location.split('_'); // "Earth_L2" → ["Earth","L2"]
    if (parts.length !== 2) return;
    seen.add(leg.location);
  });
  if (seen.size === 0) return;

  seen.forEach((locationStr) => {
    const [planetName, lpName] = locationStr.split('_');
    const meta = PLANET_META[planetName];
    if (!meta) return;

    // L1/L2 sit at the Hill sphere radius (~1.5M km for Earth = 0.01 AU).
    // Below ~200 px/AU they'd render within a pixel of the planet dot and
    // be invisible noise.  L4/L5 are 1 AU away from the planet so they
    // always have enough separation; no zoom gate needed for them.
    if ((lpName === 'L1' || lpName === 'L2') && pxPerAU < 200) return;

    const pState = computeStateVector(PLANET_ELEMENTS[planetName], daysSinceEpoch);
    const lpts   = getLagrangePositions(pState.pos, meta.hillRadiusAU);
    const pos    = lpts[lpName];
    if (!pos) return;
    drawDiamondMarker(pos, 5, meta.color, 0.75, lpName);
  });
}

// Draw dashed SOI boundary circles around flyby bodies when a
// gravity-assist flight is selected.  Only drawn for planets that appear
// as the flyby body in at least one gravity_assist leg; not drawn
// continuously for all planets (visual clutter).  The circle is drawn in
// world-space AU radius converted to px at the current zoom level, centred
// on the planet's live screen position so it tracks orbital motion.
export function drawSOIOverlay(daysSinceEpoch) {
  if (!selectedFlightKey) return;
  const raw = FLIGHTS_RAW_get(selectedFlightKey);
  if (!raw || !isMultiLeg(raw)) return; // v2: also false while the path isn't loaded

  // Collect unique flyby planet names from gravity_assist legs
  const flybyBodies = new Set();
  raw.legs.forEach((leg) => {
    if (leg.type === 'gravity_assist' && leg.body) flybyBodies.add(leg.body);
  });
  if (flybyBodies.size === 0) return;

  flybyBodies.forEach((bodyName) => {
    const meta = PLANET_META[bodyName];
    if (!meta || !meta.soiRadiusAU) return;
    const state = computeStateVector(PLANET_ELEMENTS[bodyName], daysSinceEpoch);
    const [sx, sy] = worldToScreen(state.pos[0], state.pos[1], state.pos[2]);
    const soiPx = meta.soiRadiusAU * pxPerAU;

    ctx.save();
    ctx.strokeStyle = meta.color;
    ctx.globalAlpha = 0.35;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.arc(sx, sy, soiPx, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();
  });
}

// Translucent filled quadrilateral for one of the three coordinate
// reference planes (see drawSolOverlay) -- toWorld(u, v) maps 2D
// in-plane coordinates to a 3D world position, so the same helper draws
// any of the three planes just by swapping which axis is held at 0.
// Orthographic projection (worldToScreen never uses depth for scale)
// means a flat square in 3D always projects to a flat quadrilateral in
// 2D, so a single fill() traces it correctly from any camera angle.
export function drawReferencePlane(toWorld, halfExtentAU, color) {
  const corners = [
    toWorld(-halfExtentAU, -halfExtentAU), toWorld(halfExtentAU, -halfExtentAU),
    toWorld(halfExtentAU, halfExtentAU), toWorld(-halfExtentAU, halfExtentAU),
  ].map(([x, y, z]) => worldToScreen(x, y, z));
  ctx.save();
  ctx.fillStyle = color;
  ctx.globalAlpha = 0.12;
  ctx.beginPath();
  corners.forEach(([sx, sy], k) => { if (k === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy); });
  ctx.closePath();
  ctx.fill();
  ctx.globalAlpha = 0.35;
  ctx.strokeStyle = color;
  ctx.lineWidth = 1;
  ctx.stroke();
  ctx.restore();
}

// Draws a straight world-space arrow (line + a small 2D arrowhead at the
// tip) from `fromAU` toward `fromAU + dir*lengthAU`, with a text label
// past the tip. The arrowhead is built in SCREEN space from the
// projected shaft direction, not world space -- a 3D cone/wedge would
// foreshorten unpredictably under this app's rotation and isn't worth
// the complexity for a purely schematic indicator.
export function drawWorldArrow(fromAU, dir, lengthAU, color, label) {
  const tip = [fromAU[0] + dir[0]*lengthAU, fromAU[1] + dir[1]*lengthAU, fromAU[2] + dir[2]*lengthAU];
  const [sx1, sy1] = worldToScreen(fromAU[0], fromAU[1], fromAU[2]);
  const [sx2, sy2] = worldToScreen(tip[0], tip[1], tip[2]);
  const ang = Math.atan2(sy2 - sy1, sx2 - sx1);
  const headLen = 9;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(sx1, sy1);
  ctx.lineTo(sx2, sy2);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(sx2, sy2);
  ctx.lineTo(sx2 - headLen*Math.cos(ang - Math.PI/7), sy2 - headLen*Math.sin(ang - Math.PI/7));
  ctx.lineTo(sx2 - headLen*Math.cos(ang + Math.PI/7), sy2 - headLen*Math.sin(ang + Math.PI/7));
  ctx.closePath();
  ctx.fill();
  if (label) {
    ctx.font = '11px sans-serif';
    ctx.textAlign = ang > -Math.PI/2 && ang < Math.PI/2 ? 'left' : 'right';
    ctx.fillText(label, sx2 + (ang > -Math.PI/2 && ang < Math.PI/2 ? 6 : -6), sy2 + 4);
  }
  ctx.restore();
}

// Shown only while Sol itself is locked: the three coordinate reference
// planes of this app's own heliocentric ecliptic J2000 frame (XY, the
// ecliptic itself; XZ; YZ), colored by the conventional X=red/Y=green/
// Z=blue axis scheme, plus a static arrow along
// GALACTIC_MOTION_DIR_ECLIPTIC showing the real direction the solar
// system orbits the galactic center -- a fixed astronomical fact, not
// something derived from Sol's own (deliberately zero, in this
// heliocentric model) velocity. Answers "what is 0 along each axis"
// visually: the three lines ARE the axes, meeting at the origin, which
// is exactly where Sol itself sits.
export function drawSolOverlay(lockedBodyName) { // v2: lockedBodyName passed in
  if (lockedBodyName !== "Sol") return;
  const halfExtentAU = 3;
  const axisLenAU = 3.6;
  const AXIS_X_COLOR = "#ff6b6b", AXIS_Y_COLOR = "#5ce07a", AXIS_Z_COLOR = "#6ba3ff";

  drawReferencePlane((u, v) => [u, v, 0], halfExtentAU, AXIS_Z_COLOR); // XY (ecliptic), normal = Z
  drawReferencePlane((u, v) => [u, 0, v], halfExtentAU, AXIS_Y_COLOR); // XZ, normal = Y
  drawReferencePlane((u, v) => [0, u, v], halfExtentAU, AXIS_X_COLOR); // YZ, normal = X

  drawWorldArrow([0, 0, 0], [1, 0, 0], axisLenAU, AXIS_X_COLOR, "X (vernal equinox, J2000)");
  drawWorldArrow([0, 0, 0], [0, 1, 0], axisLenAU, AXIS_Y_COLOR, "Y");
  drawWorldArrow([0, 0, 0], [0, 0, 1], axisLenAU, AXIS_Z_COLOR, "Z (ecliptic north)");

  drawWorldArrow([0, 0, 0], GALACTIC_MOTION_DIR_ECLIPTIC, axisLenAU, "#e8c15a", "Solar system's motion around the galactic center (~220 km/s)");
}

/* --------------------------------------------------------------- bodies */

// Stars: generate once, draw as fixed screen-space dots (decorative only).
// v2: painted once into an offscreen sprite at device resolution (redone
// only when the canvas size changes) and copied each frame: one drawImage
// instead of 220 arc fills.
let stars = null, starSprite = null;
export function drawStars() {
  if (!stars) {
    stars = [];
    const count = 220;
    for (let k = 0; k < count; k++) {
      stars.push({
        x: Math.random(),
        y: Math.random(),
        r: Math.random() * 1.1 + 0.2,
        a: Math.random() * 0.5 + 0.2
      });
    }
  }
  const W = ctx.canvas.width, H = ctx.canvas.height;
  if (!starSprite || starSprite.width !== W || starSprite.height !== H) {
    starSprite = starSprite || document.createElement("canvas");
    starSprite.width = W; starSprite.height = H;
    const g = starSprite.getContext("2d");
    const k = W / viewW; // device px per CSS px
    g.setTransform(k, 0, 0, k, 0, 0);
    stars.forEach((s) => {
      g.fillStyle = `rgba(255,255,255,${s.a})`;
      g.beginPath();
      g.arc(s.x * viewW, s.y * viewH, s.r, 0, Math.PI * 2);
      g.fill();
    });
  }
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.drawImage(starSprite, 0, 0);
  ctx.restore();
}

// Minimum visible radius in px so planets remain visible/clickable even at
// true relative scale (per user request: AU distances true to scale, but
// bodies should stay visible -- true-size comparison is shown in the side
// panel toggle instead of warping the main scene).
export const MIN_BODY_PX = 4;
export const SUN_DISPLAY_PX = 14; // fixed visual size for the sun in the main scene
export const PLANET_DISPLAY_BASE_PX = 5; // base visual size for planets in the main scene

export function bodyScreenRadius(radiusKm, isSun) {
  if (isSun) return SUN_DISPLAY_PX;
  // Gentle log-ish scaling so gas giants read larger than terrestrials
  // without being literally true-to-scale (which would make them
  // invisible relative to AU-scale distances, per user's explicit request).
  if (!radiusKm) return MIN_BODY_PX; // a body whose size nobody has measured (most Kuiper Belt objects)
  const ratio = radiusKm / PLANET_META.Earth.radiusKm;
  const scaled = PLANET_DISPLAY_BASE_PX * Math.pow(ratio, 0.42);
  return Math.max(MIN_BODY_PX, scaled);
}

// lightDirX/lightDirY: unit vector, in SCREEN space, pointing from the
// body TOWARD Sol -- i.e. where the lit hemisphere should face. Caller
// computes this once per body per frame (see frame()'s body-drawing
// loop) by rotating the body-to-Sol world-space direction through the
// same yaw/pitch transform already used for position, so the lit side
// visually tracks both the body's real orbital position relative to
// the Sun AND the current camera angle.
// v2: lightDirZ is the same unit vector's part toward the viewer (> 0: the
// Sun is on our side, a gibbous or full disc; < 0: behind the body, a
// crescent or its night side), and X/Y keep their true length. Before, only
// the on-screen direction was used, so a planet lit from behind (Jupiter or
// Saturn between us and the Sun) looked as bright as a full one.
export function drawBody(sx, sy, screenR, color, isSun, lightDirX, lightDirY, lightDirZ = 0) {
  if (isSun) {
    const glowR = screenR * 3.2;
    const grad = ctx.createRadialGradient(sx, sy, 0, sx, sy, glowR);
    grad.addColorStop(0, hexWithAlpha(color, 0.55));
    grad.addColorStop(1, hexWithAlpha(color, 0));
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(sx, sy, glowR, 0, Math.PI * 2);
    ctx.fill();

    // The Sun IS the light source, so it is drawn as an even, glowing
    // disc rather than shaded -- a "lit side" wouldn't make physical
    // sense for the thing doing the lighting.
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(sx, sy, screenR, 0, Math.PI * 2);
    ctx.fill();
    return;
  }

  // Offset the gradient's bright center toward the light direction, by
  // a fraction of the body's own radius -- this is the standard
  // Canvas2D "fake sphere" trick: a flat radial gradient with a
  // off-center hotspot reads as a curved, lit surface far more
  // convincingly than a gradient centered on the circle itself (which
  // just looks like a glow, not a sphere).
  const offsetFrac = 0.42;
  const hx = sx + lightDirX * screenR * offsetFrac;
  const hy = sy + lightDirY * screenR * offsetFrac;

  const grad = ctx.createRadialGradient(hx, hy, 0, sx, sy, screenR * 1.35);
  grad.addColorStop(0, hexWithAlpha(color, 1));       // lit hotspot, full color
  grad.addColorStop(0.45, color);                      // mid-tone, true color
  grad.addColorStop(0.78, hexDarken(color, 0.55));      // terminator region
  grad.addColorStop(1, hexDarken(color, 0.88));         // deep shadow side

  ctx.save();
  ctx.beginPath();
  ctx.arc(sx, sy, screenR, 0, Math.PI * 2);
  ctx.closePath();
  ctx.clip(); // keep the gradient strictly within the body's own disc
  ctx.fillStyle = hexDarken(color, 0.88);               // night side
  ctx.fillRect(sx - screenR, sy - screenR, screenR * 2, screenR * 2);
  // The day side: the half disc facing the Sun, plus or minus the half
  // ellipse the terminator projects to.
  const lz = Math.max(-1, Math.min(1, lightDirZ));
  ctx.beginPath();
  ctx.translate(sx, sy);
  ctx.rotate(Math.atan2(lightDirY, lightDirX));
  ctx.arc(0, 0, screenR, -Math.PI / 2, Math.PI / 2);
  ctx.ellipse(0, 0, Math.abs(lz) * screenR, screenR, 0, Math.PI / 2, -Math.PI / 2, lz < 0);
  ctx.closePath();
  ctx.rotate(-Math.atan2(lightDirY, lightDirX));
  ctx.translate(-sx, -sy);
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.restore();
}

// Gas giants darken toward the limb (light leaves their deep
// atmospheres at a grazing angle); solid bodies follow plain Lambert.
export const LIMB_DARKENING = { Jupiter: 0.35, Saturn: 0.35, Uranus: 0.3, Neptune: 0.3 };

// A thin halo for bodies with a substantial atmosphere: colour and peak
// opacity. Drawn in 2D just outside the limb, after the sphere.
export const ATMOSPHERES = {
  Venus: ["#fff1c8", 0.35], Earth: ["#8fc0ff", 0.35], Titan: ["#f0a860", 0.45], Mars: ["#f2b48a", 0.12],
};
export function drawAtmosphere(target, name, x, y, r) {
  const atm = ATMOSPHERES[name];
  if (!atm || r < 8) return;
  const outer = r + Math.min(r * 0.07, 10); // a real atmosphere is a thin shell: cap the halo on big discs
  const g = target.createRadialGradient(x, y, r * 0.98, x, y, outer);
  g.addColorStop(0, hexWithAlpha(atm[0], atm[1]));
  g.addColorStop(1, hexWithAlpha(atm[0], 0));
  target.fillStyle = g;
  target.beginPath(); target.arc(x, y, outer, 0, 2 * Math.PI); target.fill();
}

// Saturn's main rings (km from center): C, B, Cassini Division, A.
export const SATURN_RINGS = [
  { r0: 74658, r1: 91975, alpha: 0.16 }, { r0: 91975, r1: 117507, alpha: 0.42 },
  { r0: 117507, r1: 122340, alpha: 0.05 }, { r0: 122340, r1: 136780, alpha: 0.3 },
];
export const SATURN_POLE = { refPoleRaDec: [40.589, 83.537] };

// Ring shadows on the planet: ring radii in equatorial radii.
export function bodyRingsForShader(name) {
  if (name !== "Saturn") return null;
  const R = PLANET_META.Saturn.radiusKm;
  return SATURN_RINGS.map((g) => ({ r0: g.r0 / R, r1: g.r1 / R, alpha: g.alpha }));
}

// v2: Saturn's ring pieces for one frame, shared by the Solar System view
// (drawSaturnRingsHalf) and the system view (its depth sort). Level of
// detail: N sectors keeps the chord's sag under ~1/4 px at the outer edge
// (N ~ pi * sqrt(2 R) for R px), between minN and maxN. Each ring edge's
// N points are projected and shadow-tested once and shared by the
// sectors on both sides; a sector's far corners reach 4% into the next
// one (v1's 1.04) so separately filled pieces leave no hairline seams.
// Shade takes 5 values (0-4 shadowed corners), so the fill strings are
// one per ring and shade, built once.
//   proj(w) -> [x, y, rz]: w is km from Saturn's centre (ecliptic axes);
//   light: unit vector toward the Sun; viewRows: camera basis;
//   outerPx: the A ring's outer radius on screen; boost: opacity factor.
// -> [{ q: [4 x [x, y, rz]], rz (mean), fill }]
export function saturnRingQuads(proj, light, viewRows, outerPx, { minN = 12, maxN = 96, boost = 1 } = {}) {
  const N = Math.max(minN, Math.min(maxN, 4 * Math.ceil((Math.PI * Math.sqrt(2 * Math.max(outerPx, 1))) / 4)));
  const B = refPoleBasis(SATURN_POLE);
  const pole = B[2];
  const dot3 = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  // Saturn's shadow on the rings: a point is shadowed when it lies on the
  // night side and within the planet's (oblate) cross-section seen from
  // the Sun.
  const Req = PLANET_META.Saturn.radiusKm, Rpol = Req * (1 - BODY_ROTATION.Saturn.flattening);
  const inShadow = (w) => {
    const sL = dot3(w, light);
    if (sL >= 0) return 0;
    const perp = [w[0] - sL * light[0], w[1] - sL * light[1], w[2] - sL * light[2]];
    const pp = dot3(perp, pole);
    const pe2 = Math.max(0, dot3(perp, perp) - pp * pp);
    return pe2 / (Req * Req) + (pp * pp) / (Rpol * Rpol) < 1 ? 1 : 0;
  };
  // Seen from the side the Sun isn't on, the rings glow only by light
  // scattered through them: much dimmer. Brightness also falls as the
  // Sun's elevation above the ring plane drops (zero at equinox).
  const sunUp = dot3(pole, light), viewUp = dot3(pole, viewRows[2]);
  const bright = (Math.sign(sunUp) === Math.sign(viewUp) ? 1 : 0.4) * (0.45 + 0.55 * Math.min(1, Math.abs(sunUp) / 0.4));
  const cs = [], sn = [];
  for (let k = 0; k < N; k++) { const th = (k / N) * 2 * Math.PI; cs.push(Math.cos(th)); sn.push(Math.sin(th)); }
  const edges = new Map(); // radius -> { p: projected points, sh: shadow flags }
  const edge = (r) => {
    if (edges.has(r)) return edges.get(r);
    const p = new Array(N), sh = new Array(N);
    for (let k = 0; k < N; k++) {
      const w = [r * (cs[k] * B[0][0] + sn[k] * B[1][0]), r * (cs[k] * B[0][1] + sn[k] * B[1][1]), r * (cs[k] * B[0][2] + sn[k] * B[1][2])];
      p[k] = proj(w); sh[k] = inShadow(w);
    }
    const e = { p, sh };
    edges.set(r, e);
    return e;
  };
  const ext = (u, v) => [v[0] + 0.04 * (v[0] - u[0]), v[1] + 0.04 * (v[1] - u[1]), v[2]];
  const quads = [];
  SATURN_RINGS.forEach((ring) => {
    const fills = [0, 1, 2, 3, 4].map((n) => {
      const shade = n / 4, f = bright * (1 - 0.92 * shade);
      return `rgba(${Math.round(216 * f)},${Math.round(200 * f)},${Math.round(160 * f)},${Math.min(0.85, boost * ring.alpha * (0.6 + 0.4 * (1 - shade)))})`;
    });
    const a = edge(ring.r0), b = edge(ring.r1);
    for (let k = 0; k < N; k++) {
      const k1 = (k + 1) % N;
      const q = [a.p[k], b.p[k], ext(b.p[k], b.p[k1]), ext(a.p[k], a.p[k1])];
      quads.push({ q, rz: (q[0][2] + q[1][2] + q[2][2] + q[3][2]) / 4, fill: fills[a.sh[k] + b.sh[k] + b.sh[k1] + a.sh[k1]] });
    }
  });
  return quads;
}

// Saturn's rings around the planet in the Solar System view: one half
// at a time, so the far half ("back") goes under the planet and the near
// half ("front") over it. (The system view draws its rings sector by
// sector into its own depth sort instead.) Same lighting as there: the
// planet's shadow, and dimmer when seen from the unlit side or with the
// Sun low over the ring plane. sx/sy: planet centre in px; kmToPx: px
// per km at the planet; light: unit vector toward the Sun (ecliptic).
// v2: the pieces are computed once for both halves (saturnRingQuads,
// cached on the arguments) and filled in one path per colour.
let _ringCache = null;
export function drawSaturnRingsHalf(c, half, sx, sy, kmToPx, light, viewRows) {
  const key = [sx, sy, kmToPx, ...light, ...viewRows[0], ...viewRows[1], ...viewRows[2]].join(",");
  if (!_ringCache || _ringCache.key !== key) {
    // Small on screen, the thin rings need more opacity to read at all.
    const boost = Math.min(2, Math.max(1, 60 / (PLANET_META.Saturn.radiusKm * kmToPx)));
    const proj = (w) => {
      const [rx, ry, rz] = rotateWorld(w[0], w[1], w[2]);
      return [sx + rx * kmToPx, sy - ry * kmToPx, rz];
    };
    _ringCache = { key, quads: saturnRingQuads(proj, light, viewRows, SATURN_RINGS[SATURN_RINGS.length - 1].r1 * kmToPx, { boost }) };
  }
  const byFill = new Map();
  for (const d of _ringCache.quads) {
    if ((half === "back") !== (d.rz > 0)) continue; // larger rz = farther from the viewer
    if (!byFill.has(d.fill)) byFill.set(d.fill, []);
    byFill.get(d.fill).push(d.q);
  }
  byFill.forEach((qs, fill) => {
    c.beginPath();
    for (const q of qs) {
      c.moveTo(q[0][0], q[0][1]);
      for (let j = 1; j < 4; j++) c.lineTo(q[j][0], q[j][1]);
      c.closePath();
    }
    c.fillStyle = fill;
    c.fill();
  });
}
