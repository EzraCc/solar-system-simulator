// hodograph.js -- hodograph element resolution, velocity circle, frame options.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 1844-2051, 2384-2447, 2692-2753.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw } from './registry.js';
import { AU_KM, D2R, DAYS_PER_CENTURY, EARTH_YEAR_DAYS, GM_SUN_AU3_DAY2 } from './constants.js';
import { dateFromDaysSinceJ2000 } from './time.js';
import { computeStateVector, solveKepler, solveKeplerHyperbolic, stateVectorToElements } from './kepler.js';
import { PLANET_ELEMENTS, SMALL_BODIES, resolveLockedMoonElements } from './bodies.js';
import { computeGeocentricOffsetKm, computeGeocentricOffsetVelocityKmDay, getCurrentOrbitElements, getFlightDates, isMultiLeg } from './flights.js';
import { getGaSoiWindows } from './gravityAssist.js';

// Resolves "what orbit is active right now" for whatever is currently
// locked/selected, uniformly for a flight or a plain body -- the single
// entry point the hodograph dashboard reads from. Only ever needs
// {a, e, M0, epochDays, n} (mean motion n, not i/Om/w) since the
// hodograph is drawn in the orbit's own perifocal frame, never rotated
// into 3D ecliptic. Returns:
//   null                                  -- nothing locked, or Sol
//   { empty: 'not-in-transit', ... }      -- flight outside its window
//   { empty: 'no-shape' }                 -- rejected GA fallback fit
//   { empty: 'loiter', legLabel }         -- parked at a Lagrange point
//   { title, legLabel, a, e, M0,
//     epochDays, n, gmAU3Day2, unitsAreKm } -- a real orbit to draw
//
// gmAU3Day2 is only meaningful/used for the hyperbolic branch of
// hodographCircle -- the elliptical branch derives everything from n
// directly, which matters because moons use an EMPIRICAL, not
// GM-derived, n (see computeSatelliteOffset's own comment ~app.js:245).
// Sol-relative option for a geocentric_orbit leg (the toggle's stretch
// deliverable): combine the leg's own local (planetocentric) position/
// velocity with the primary planet's own heliocentric state, then re-fit
// orbital elements around the SUN instead of the planet -- the same
// combine-then-refit pattern computeGADeparture already uses for a
// post-flyby heliocentric orbit. `info` is whatever getCurrentOrbitElements
// already returned for this instant (elements in AU, planet-centered);
// reconstructed into km here only because computeGeocentricOffsetKm/
// computeGeocentricOffsetVelocityKmDay both work in km, matching every
// other geocentric_orbit call site in this file.
// v2: selectedFlightKey is a parameter (v1 read the UI global).
export function computeGeocentricOrbitSolFrame(info, daysSinceEpoch, selectedFlightKey) {
  const elKm = {
    aKm: info.elements.a * AU_KM, e: info.elements.e, i: info.elements.i,
    Om: info.elements.Om, w: info.elements.w, M0: info.elements.M0, epochDays: info.elements.epochDays,
  };
  const gmKm3Day2 = info.gmAU3Day2 * AU_KM * AU_KM * AU_KM;
  const offsetPosKm = computeGeocentricOffsetKm(elKm, daysSinceEpoch, gmKm3Day2);
  const offsetVelKmDay = computeGeocentricOffsetVelocityKmDay(elKm, daysSinceEpoch, gmKm3Day2);
  const primaryState = computeStateVector(PLANET_ELEMENTS[info.influenceBody], daysSinceEpoch);
  const rAU = [0, 1, 2].map((k) => info.centerAU[k] + offsetPosKm[k] / AU_KM);
  const vAUday = [0, 1, 2].map((k) => primaryState.vel[k] + offsetVelKmDay[k] / AU_KM);
  const el = stateVectorToElements(rAU, vAUday);
  const n = el.e < 1
    ? Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a))
    : Math.sqrt(GM_SUN_AU3_DAY2 / (-el.a * -el.a * -el.a));
  return {
    title: getRaw(selectedFlightKey).name, legLabel: `${info.legLabel} (Sol-relative)`,
    a: el.a, e: el.e, M0: el.M, epochDays: daysSinceEpoch, n,
    gmAU3Day2: GM_SUN_AU3_DAY2, unitsAreKm: false, influenceBody: 'Sol',
  };
}

// v2: ui = { selectedFlightKey, lockedBodyName, paused, speedMultiplier },
// the UI state v1 read from globals.
export function getHodographElements(daysSinceEpoch, frameKey, ui) {
  const { selectedFlightKey = null, lockedBodyName = null, paused = true, speedMultiplier = 0 } = ui || {};
  if (frameKey === 'sol' && selectedFlightKey) {
    const info = getCurrentOrbitElements(selectedFlightKey, daysSinceEpoch);
    if (info && info.legType === 'geocentric_orbit') return computeGeocentricOrbitSolFrame(info, daysSinceEpoch, selectedFlightKey);
    return { empty: 'no-shape' };
  }
  if (frameKey && frameKey !== 'default' && frameKey.startsWith('flyby:') && selectedFlightKey) {
    const legIndex = Number(frameKey.slice(6));
    const w = getGaSoiWindows(selectedFlightKey).find((x) => x.legIndex === legIndex);
    const bounds = w && getGaSoiDisplayBounds(w, ui);
    if (w && daysSinceEpoch >= bounds.start && daysSinceEpoch <= bounds.end) {
      // While paused (or stepped to 0x), there's no padding at all (see
      // getGaSoiDisplayBounds) -- show the exact real, undilated physics
      // so a manually-scrubbed date always reflects the true velocity at
      // that instant. The dilation below only kicks in during active
      // playback, where it's solving a real visibility problem, not
      // redefining what "the hodograph at date X" means.
      if (paused || speedMultiplier === 0) {
        return {
          title: getRaw(selectedFlightKey).name, legLabel: `${w.body} flyby (local)`,
          a: w.aLocalAU, e: w.eHyp, M0: 0, epochDays: w.epochDays, n: w.n,
          gmAU3Day2: w.gmAU3Day2, unitsAreKm: false, influenceBody: w.body,
        };
      }
      // Display-time dilation: the real turn only takes a small fraction
      // of the padded display window (see getGaSoiDisplayBounds) -- far
      // from periapsis the local velocity direction is asymptotically
      // constant (that's what v_infinity means), so evaluating the REAL
      // Kepler timescale here would spend nearly all the widget's
      // visible lifetime sitting motionless at one of the two
      // asymptotes, with the entire turn compressed into a near-instant
      // jump around periapsis. Confirmed numerically: for BepiColombo's
      // real 2021-10-01 Mercury flyby at 1 yr/min, ~95% of a 4-second
      // display window showed a barely-moving point, with the whole
      // ~260deg turn happening in about 0.2 real seconds.
      //
      // A first attempt swept MEAN anomaly linearly across the display
      // window instead -- didn't work, and re-checking the numbers
      // showed why: for an encounter whose SOI radius is huge relative
      // to its periapsis passage (true here, and true of most real
      // flybys), mean anomaly is ALREADY enormous by the time the
      // spacecraft reaches the real SOI boundary -- the hyperbolic
      // anomaly has already saturated near its own asymptote at that
      // point, so stretching the SAME mean-anomaly range across more
      // calendar time just makes the widget sit still for longer, not
      // move more smoothly.
      //
      // TRUE anomaly doesn't have this problem: the hodograph's circle
      // angle is exactly affine in true anomaly (a classical property
      // of the hodograph itself -- verified numerically against this
      // file's own H-based hyperbolic convention: circle angle =
      // -90deg - nu, to within floating-point precision, no saturation
      // anywhere in nu's own bounded range). So sweep nu linearly from
      // -nuSoi to +nuSoi across the display window instead, then
      // convert back to a mean anomaly for THIS instant only (same
      // nu -> H -> M formula computeGaSoiWindow already uses) so the
      // existing M0/epochDays/n-based hodographVelocity still produces
      // the right point -- epochDays is pinned to daysSinceEpoch itself
      // (this element set is freshly rebuilt every frame at the same t
      // it will immediately be evaluated at, same as every other
      // getHodographElements branch), so only this single instant needs
      // to be correct, not a time range. NOT physically real within the
      // real SOI window itself (true nu(t) isn't linear in t -- that's
      // exactly the "sits, then rushes" behavior being smoothed away
      // here), which is why this whole branch is skipped above whenever
      // there's no visibility problem to solve.
      const span = bounds.end - bounds.start;
      const p = (daysSinceEpoch - bounds.start) / span;
      const nuDisplay = -w.nuSoi + p * (2 * w.nuSoi);
      const tanhArg = Math.max(-1 + 1e-9, Math.min(1 - 1e-9,
        Math.sqrt((w.eHyp - 1) / (w.eHyp + 1)) * Math.tan(nuDisplay / 2)));
      const Hdisplay = 2 * Math.atanh(tanhArg);
      const Mdisplay = w.eHyp * Math.sinh(Hdisplay) - Hdisplay;
      return {
        title: getRaw(selectedFlightKey).name, legLabel: `${w.body} flyby (local)`,
        a: w.aLocalAU, e: w.eHyp, M0: Mdisplay, epochDays: daysSinceEpoch, n: w.n,
        gmAU3Day2: w.gmAU3Day2, unitsAreKm: false, influenceBody: w.body,
      };
    }
    return { empty: 'no-shape' };
  }
  if (selectedFlightKey) {
    const info = getCurrentOrbitElements(selectedFlightKey, daysSinceEpoch);
    if (!info) {
      const { launchDays, arrivalDays } = getFlightDates(selectedFlightKey);
      if (daysSinceEpoch < launchDays || daysSinceEpoch > arrivalDays) {
        return {
          empty: 'not-in-transit',
          launchDate: dateFromDaysSinceJ2000(launchDays).toISOString().slice(0, 10),
          arrivalDate: dateFromDaysSinceJ2000(arrivalDays).toISOString().slice(0, 10),
        };
      }
      return { empty: 'no-shape' };
    }
    if (info.legType === 'loiter') return { empty: 'loiter', legLabel: info.legLabel };
    const el = info.elements;
    const n = el.e < 1
      ? Math.sqrt(info.gmAU3Day2 / (el.a * el.a * el.a))
      : Math.sqrt(info.gmAU3Day2 / (-el.a * -el.a * -el.a));
    return {
      title: getRaw(selectedFlightKey).name, legLabel: info.legLabel,
      a: el.a, e: el.e, M0: el.M0, epochDays: el.epochDays, n,
      gmAU3Day2: info.gmAU3Day2, unitsAreKm: false,
      // 'Sol' for every leg type except geocentric_orbit (a real
      // planetocentric parking orbit -- see that branch's own comment
      // in getCurrentOrbitElements). NOTE: this does NOT yet cover the
      // brief real window a gravity-assist leg spends inside the FLYBY
      // body's own sphere of influence -- that's a genuinely different,
      // planetocentric-hyperbolic hodograph this app doesn't compute
      // yet (the existing flyby geometry only derives turn angle/exit
      // velocity, not a full local orbital-element set to propagate a
      // hodograph from). Flagged as real follow-up work, not silently
      // approximated as heliocentric.
      influenceBody: info.influenceBody || 'Sol',
    };
  }

  if (!lockedBodyName || lockedBodyName === "Sol") return null;

  if (PLANET_ELEMENTS[lockedBodyName]) {
    const p = PLANET_ELEMENTS[lockedBodyName];
    const T = daysSinceEpoch / DAYS_PER_CENTURY;
    const a = p.a + p.aDot * T;
    const e = p.e + p.eDot * T;
    const varpi = (p.varpi + (p.varpiDot / 3600) * T) * D2R;
    const L = (p.L + (p.LDot / 3600) * T) * D2R;
    const n = Math.sqrt(GM_SUN_AU3_DAY2 / (a * a * a));
    return {
      title: lockedBodyName, legLabel: null,
      a, e, M0: L - varpi, epochDays: daysSinceEpoch, n,
      gmAU3Day2: GM_SUN_AU3_DAY2, unitsAreKm: false, influenceBody: 'Sol',
    };
  }

  const moon = resolveLockedMoonElements(lockedBodyName);
  if (moon) {
    const n = 2 * Math.PI / (moon.elements.periodAnomalisticDays || moon.elements.periodSiderealDays); // empirical mean-anomaly rate, not GM-derived
    return {
      title: lockedBodyName, legLabel: `Orbiting ${moon.primaryName}`,
      a: moon.elements.aKm, e: moon.elements.e, M0: moon.elements.M0Deg * D2R, epochDays: 0, n,
      gmAU3Day2: null, unitsAreKm: true, influenceBody: moon.primaryName,
    };
  }

  const sb = Object.values(SMALL_BODIES).find((b) => b.name === lockedBodyName);
  if (sb) {
    const el = sb.elements;
    const n = el.e < 1
      ? Math.sqrt(GM_SUN_AU3_DAY2 / (el.a * el.a * el.a))
      : Math.sqrt(GM_SUN_AU3_DAY2 / (-el.a * -el.a * -el.a));
    return {
      title: lockedBodyName, legLabel: null,
      a: el.a, e: el.e, M0: el.M0Deg * D2R, epochDays: el.epochDays, n,
      gmAU3Day2: GM_SUN_AU3_DAY2, unitsAreKm: false, influenceBody: 'Sol',
    };
  }
  return null;
}


/* =========================================================================
   VELOCITY HODOGRAPH
   For any 2-body Keplerian orbit (ellipse OR hyperbola), the velocity
   vector's tip traces a perfect circle as the body moves along its orbit
   -- radius R, centered at (0, e*R) in the orbit's own perifocal frame
   (x = periapsis direction, y = 90deg ahead in the direction of motion).
   Deliberately NOT reusing computeFlightVelocity above: that function
   hardcodes GM_SUN_AU3_DAY2 into its own mean-motion term, which is
   wrong for a geocentric_orbit parking leg (uses the primary planet's
   GM) and meaningless for a moon (moons use an EMPIRICAL, not
   GM-derived, mean motion -- see computeSatelliteOffset's own comment).
   getHodographElements() resolves the right `n` for whatever is locked/
   selected up front, so these two functions just consume it directly
   and never touch GM except in the hyperbolic branch of the circle math.
========================================================================= */

// Perifocal-frame velocity at time t -- the hodograph's live point.
// h: { a, e, M0, epochDays, n } as returned by getHodographElements.
export function hodographVelocity(h, t) {
  const { a, e, M0, epochDays, n } = h;
  const M = M0 + n * (t - epochDays);
  if (e < 1) {
    const E = solveKepler(M, e);
    const Edot = n / (1 - e * Math.cos(E));
    return { vx: -a * Math.sin(E) * Edot, vy: a * Math.sqrt(1 - e * e) * Math.cos(E) * Edot };
  }
  const H = solveKeplerHyperbolic(M, e);
  const Hdot = n / (e * Math.cosh(H) - 1);
  return { vx: a * Math.sinh(H) * Hdot, vy: a * Math.sqrt(e * e - 1) * Math.cosh(H) * Hdot };
}

// The circle hodographVelocity's point traces over a full orbit.
// Elliptical branch (R = n*a/sqrt(1-e^2)) is algebraically identical to
// the textbook R=GM/h when n is GM-derived, but ALSO correct when n is
// an empirically-measured moon period -- this is why the elliptical
// branch never touches gmAU3Day2 at all. Only the hyperbolic branch
// (always GM-driven in this app -- flights/comets, never moons) needs it.
//
// Sign note: the hyperbolic branch's center is cy = -e*R, NOT +e*R like
// the elliptical branch -- verified empirically (live point plotted
// against both signs across 6 sample true/hyperbolic anomalies for a
// real hyperbolic comet; only -e*R landed the point on the circle to
// floating-point precision every time). This isn't a typo: this file's
// hyperbolic position/velocity parametrization (x=a(cosh H - e),
// y=a*sqrt(e^2-1)*sinh H, see hodographVelocity/computeFlightVelocity)
// traces the perifocal frame in the opposite rotational sense from the
// elliptical E-based parametrization (x=a(cos E - e), y=a*sqrt(1-e^2)*
// sin E) -- both are internally self-consistent (position and velocity
// always agree with each other, and the final 3D trajectory after the
// Om/w/i rotation comes out correct either way, which is why this never
// surfaced as a visible bug elsewhere), but it means the two branches'
// "positive y direction" don't match, so the hodograph's offset sign
// must flip to match whichever convention hodographVelocity used.
export function hodographCircle(h) {
  const { a, e, n, gmAU3Day2 } = h;
  if (e < 1) {
    const R = n * a / Math.sqrt(1 - e * e);
    return { R, cx: 0, cy: e * R };
  }
  const hAng = Math.sqrt(gmAU3Day2 * a * (1 - e * e)); // a<0, 1-e^2<0 -> product positive
  const R = gmAU3Day2 / hAng;
  return { R, cx: 0, cy: -e * R };
}

// A real SOI transit can be very short -- some of BepiColombo's real
// Mercury flybys last under an hour of sim time. At typical/fast
// playback speeds (1 yr/min is ~6 sim-days per real second) the second
// hodograph widget showing that encounter would flash on and off in a
// fraction of a real second, easy to miss entirely. This pads the
// real physics window (unchanged, still what's ACTUALLY used to derive
// the local orbit -- see computeGaSoiWindow) with a symmetric lead-in/
// hold-after margin, sized so the widget stays visible for at least
// HODOGRAPH_SOI_MIN_VISIBLE_SECONDS of real wall-clock time regardless
// of how fast sim time is currently moving. Mathematically fine to
// evaluate the local hyperbola's own hodograph slightly outside the
// "real" SOI boundary -- the circle is exact for the entire hyperbola,
// not just the portion physically inside the SOI (verified: sampled
// points well outside a real window still land on the predicted
// circle to floating-point precision) -- so no clamping is needed,
// just a wider gate on when to show it. No padding while paused: sim
// time isn't advancing, so there's no flash risk, and the user can
// already dwell on the real window for as long as they want by not
// un-pausing.
export const HODOGRAPH_SOI_MIN_VISIBLE_SECONDS = 4;
// Typed playback speed (unlike the slider, capped at |mult|<=9) is
// genuinely unbounded -- capping the pad itself keeps an extreme typed
// speed (thousands of yr/min) from ballooning the display window into
// an adjacent leg or flyby, which would make two flyby-local frames
// valid at once (only one can actually be shown -- see the per-frame
// draw call site). 20 days each side is already far more lead-in/hold
// than any real encounter here needs at sane speeds.
export const HODOGRAPH_SOI_MAX_PAD_DAYS = 20;
// v2: ui = { paused, speedMultiplier } (v1 globals); without it, no padding.
export function getGaSoiDisplayBounds(w, ui) {
  const { paused = true, speedMultiplier = 0 } = ui || {};
  if (paused || speedMultiplier === 0) return { start: w.tStart, end: w.tEnd };
  const daysPerRealSecond = Math.abs(speedMultiplier) * EARTH_YEAR_DAYS / 60;
  const windowDays = w.tEnd - w.tStart;
  const minDays = HODOGRAPH_SOI_MIN_VISIBLE_SECONDS * daysPerRealSecond;
  const padDays = Math.min(HODOGRAPH_SOI_MAX_PAD_DAYS, Math.max(0, (minDays - windowDays) / 2));
  return { start: w.tStart - padDays, end: w.tEnd + padDays };
}

// What reference frame(s) the hodograph can currently show: the always-
// present primary (Sol, or whatever influenceBody the default frame
// resolves to) plus zero or more flyby-local frames that are only valid
// while daysSinceEpoch sits inside that flyby's (speed-padded, see
// getGaSoiDisplayBounds) SOI transit window.
// v2: ui as for getHodographElements.
export function getHodographFrameOptions(daysSinceEpoch, ui) {
  const { selectedFlightKey = null } = ui || {};
  const base = getHodographElements(daysSinceEpoch, 'default', ui);
  const primary = { key: 'default', label: (base && base.influenceBody) || 'Sol' };
  const extras = [];
  if (selectedFlightKey && isMultiLeg(getRaw(selectedFlightKey))) {
    for (const w of getGaSoiWindows(selectedFlightKey)) {
      const bounds = getGaSoiDisplayBounds(w, ui);
      if (daysSinceEpoch >= bounds.start && daysSinceEpoch <= bounds.end) {
        extras.push({ key: `flyby:${w.legIndex}`, label: w.body });
      }
    }
    // Body-orbit case (geocentric_orbit): the spacecraft never leaves its
    // primary's SOI during this leg type by definition, so no window-
    // gating needed here, unlike the flyby case above -- valid for the
    // entire leg duration.
    const info = getCurrentOrbitElements(selectedFlightKey, daysSinceEpoch);
    if (info && info.legType === 'geocentric_orbit') extras.push({ key: 'sol', label: 'Sol' });
  }
  return { primary, extras };
}
