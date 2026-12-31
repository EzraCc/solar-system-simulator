// Visibility rules of the solar view, ported from v1 src/js/app.js
// 5257-5276 (flight categories), 5849-5966 (isSatelliteVisible,
// isSmallBodyVisible, isSmallBodyOrbitVisible, isFlightVisible).
// v2: v1 read UI globals; here every rule takes a visibility state `vs`:
//   { selectedFlightKey, lockedBodyName, sceneVisibilityMode: 'broad'|'focused',
//     showFlightCategory: {lagrange, 'near-earth'} }
// built from the app store by visStateFrom(state). FLIGHTS_RAW[k] is the
// engine registry's getRaw(k). Changes are marked "v2:".
import {
  getRaw, hasFlight, getFlightDates, lastContactDays, isMultiLeg, coastAfterPath, boundBodyAt,
  pathPending, flightActiveSpan, flightCategory, SMALL_BODIES,
} from '../../../engine/index.js';

// v2: the store has no visibility-mode or category fields yet (P3: the
// Missions filter chips); defaults are v1's.
// v2 (P4a): the Display menu's layer toggles. Same rule as
// v2/src/ui/display.js displayOptions(state) (render doesn't import the
// UI): the preset's values, or displayOpts over Simple when 'custom'.
// Only the layer keys render uses; check_v2_render.py compares this with
// displayOptions for every preset so the two can't drift.
const LAYER_SIMPLE = { flightPaths: false, orbits: true, labels: true, moons: false, smallBodies: false, currentOrbitOnly: false };
export const LAYER_PRESETS = {
  simple: LAYER_SIMPLE,
  explorer: { ...LAYER_SIMPLE, moons: true, smallBodies: true },
  power: { flightPaths: true, orbits: true, labels: true, moons: true, smallBodies: true, currentOrbitOnly: false },
};
export function layerOptions(s) {
  const base = s.display === 'custom' && s.displayOpts ? { ...LAYER_SIMPLE, ...s.displayOpts } : (LAYER_PRESETS[s.display] || LAYER_SIMPLE);
  return { flightPaths: !!base.flightPaths, orbits: base.orbits !== false, labels: base.labels !== false, moons: !!base.moons, smallBodies: !!base.smallBodies, currentOrbitOnly: !!base.currentOrbitOnly };
}

export function visStateFrom(s, extra = {}) {
  return {
    layers: layerOptions(s), // v2 (P4a)
    selectedFlightKey: s.selectedFlight || null,
    lockedBodyName: s.lockedBody || null,
    sceneVisibilityMode: s.sceneVisibilityMode || 'broad',
    showFlightCategory: s.showFlightCategory || { 'lagrange': false, 'near-earth': false },
    ...extra,
  };
}

// How far on either side of "now" an unselected, merely-in-transit
// flight's trajectory arc is drawn (see the FLIGHTS_ORDER render loop).
// A selected flight ignores this entirely and draws its full path.
export const TRAJECTORY_WINDOW_DAYS = 365; // ~12 months

export const SMALL_BODY_VISIBILITY_PAD_DAYS = 365;

export function isFlightCategoryShown(key, vs) {
  const c = flightCategory(key);
  return c === "main" || vs.showFlightCategory[c];
}

// A moon is shown -- in the scene and in the legend's expanded accordion
// -- only while its parent planet is the focused/locked body, or while
// the moon itself is the locked body (so clicking a moon directly keeps
// it visible even though the "focus" is technically on the moon, not
// the planet). Nothing is shown when nothing is locked.
export function isSatelliteVisible(parentName, satelliteName, vs) {
  // v2 (P4a): 'moons' on shows every moon (and its orbit); off is v1's rule.
  if (vs.layers && vs.layers.moons) return true;
  return vs.lockedBodyName === parentName || vs.lockedBodyName === satelliteName;
}

// An asteroid/comet is too small to sit permanently on screen at
// planet-scale zoom (per design: they'd just be visual noise), so each
// one is hidden unless there's a specific reason to care about it right
// now:
//   1. it's directly selected (clicked in the Asteroids & Comets legend), or
//   2. a mission that actually targets it (SMALL_BODIES[key].targetOfFlights)
//      is selected in the Flights legend -- shown regardless of date, same
//      as a selected flight's own arc is, or
//   3. such a mission is within its transit window WIDENED by one year on
//      each side (launch-365d through arrival+365d) -- wider than a
//      flight's own normal in-transit window, specifically so scrubbing
//      time while the mission is selected lets you watch the target body's
//      real motion approaching/departing the encounter, not just see it
//      appear right at the moment of arrival.
export function isSmallBodyVisible(key, daysSinceEpoch, vs) {
  // v2 (P4a): 'smallBodies' on shows every asteroid, comet and dwarf
  // planet (and its orbit); off is v1's rule below.
  if (vs.layers && vs.layers.smallBodies) return true;
  // Focused mode strips the widened in-transit-window fallback below
  // entirely -- it's exactly isSmallBodyOrbitVisible's own (stricter)
  // rule, so delegate rather than duplicating it.
  if (vs.sceneVisibilityMode === "focused") return isSmallBodyOrbitVisible(key, vs);
  const body = SMALL_BODIES[key];
  if (vs.lockedBodyName === body.name) return true;
  // Long-period/one-time-encounter bodies (comet tail crossings, see
  // crossingWindowDays on hyakutake/mcnaught_hartley/mcnaught) only make
  // sense to show near their own crossing date -- unlike a bound,
  // short-period target like Borrelly/Braille (fine across their whole
  // targeting mission's span, since they keep orbiting normally the
  // whole time), a near-parabolic/hyperbolic comet sits at a wildly
  // wrong, often absurdly distant position for most of a multi-year
  // mission's own span. Gated here (after the explicit-lock check above,
  // so directly clicking the comet itself still always shows it) so it
  // applies uniformly to every path below, not just the widened
  // in-transit fallback.
  if (body.crossingWindowDays != null &&
      Math.abs(daysSinceEpoch - body.elements.epochDays) > body.crossingWindowDays) {
    return false;
  }
  for (const flightKey of body.targetOfFlights) {
    // A targetOfFlights entry can name a mission that isn't actually in
    // this build's manifest.json yet (or was pulled, e.g. a hyperbolic
    // trajectory this solver can't handle yet) -- don't let a stale
    // reference throw for every other small body's visibility check too.
    if (!hasFlight(flightKey)) continue; // v2: registry
    if (vs.selectedFlightKey === flightKey) return true;
    const { launchDays, arrivalDays } = getFlightDates(flightKey);
    if (daysSinceEpoch >= launchDays - SMALL_BODY_VISIBILITY_PAD_DAYS &&
        daysSinceEpoch <= arrivalDays + SMALL_BODY_VISIBILITY_PAD_DAYS) return true;
  }
  return false;
}

// Stricter than isSmallBodyVisible: the body's own DOT is deliberately
// shown for the whole widened in-transit window (so scrubbing time lets
// you watch a target approach/depart even without clicking anything --
// see isSmallBodyVisible's comment), but its ORBIT LINE should only
// appear as the direct result of an explicit action -- clicking the body
// itself, or clicking/selecting a mission that targets it -- not just
// because a targeting mission happens to be in transit somewhere nearby
// in time. Otherwise the orbit ellipse would flicker on/off across a
// full year on either side of every targeting mission's launch/arrival
// regardless of whether anyone asked to see it.
export function isSmallBodyOrbitVisible(key, vs) {
  if (vs.layers && vs.layers.smallBodies) return true; // v2 (P4a)
  const body = SMALL_BODIES[key];
  if (vs.lockedBodyName === body.name) return true;
  for (const flightKey of body.targetOfFlights) {
    if (!hasFlight(flightKey)) continue; // v2: registry
    if (vs.selectedFlightKey === flightKey) return true;
  }
  return false;
}

// A flight's trajectory arc and spacecraft marker are shown only if
// EITHER it is currently selected (clicked in the Flights legend) OR
// the simulated date falls within its actual transit window (it is
// genuinely traversing space right now, not sitting docked/orbiting at
// either end). Outside both conditions, it is hidden entirely. This is
// the single rule every flight-visibility check should go through --
// at 100 or 1000 flights, drawing every arc unconditionally (the
// earlier behavior) would make the view unreadable, so the rule is
// centralized here rather than re-implemented at each call site.
//
// Uses getFlightDates(), NOT getSolvedFlight() -- this runs for every
// flight on every frame, so it must never trigger the expensive Lambert
// solve. Only date arithmetic happens here; the solve happens later,
// only for flights this function actually returns true for.
// Deliberately does NOT key off lockedBodyName at all -- clicking a
// plain body/small body (as opposed to clicking a FLIGHT, or a
// "Missions here"/"Destinations" link, either of which calls
// selectFlight) is not itself a request to see anything's path.  Those
// links already surface exactly which missions relate to a body without
// needing the canvas to also auto-show their paths, and separates "what
// touches this body" (informational, in the panel) from "what's drawn
// right now" (deliberately either explicitly selected, or just
// genuinely happening) -- this used to also treat a locked body as an
// implicit filter/reveal (narrower in Broad mode, the ONLY way anything
// showed at all in Focused mode), which made clicking a body feel like
// it was doing two different, not-obviously-related things at once.
export function isFlightVisible(key, daysSinceEpoch, vs) {
  if (vs.selectedFlightKey === key) return true;
  // Near-Earth and Lagrange craft only when their "Show" switch is on.
  if (!isFlightCategoryShown(key, vs)) return false;
  // Focused mode: nothing else gets a "merely in transit" pass -- an
  // explicit selection is the only way in.
  if (vs.sceneVisibilityMode === "focused") return false;
  // v2: path not loaded yet (an index record). The exact rule needs the
  // legs (coastAfterPath, boundBodyAt), so use the build-time window
  // instead: launch through the later of arrival and the active span's
  // end (null = still going). It errs towards "visible", which only means
  // the path gets requested; once it's loaded the v1 rule below decides.
  if (pathPending(getRaw(key))) return pendingMayBeVisible(key, daysSinceEpoch);
  const { launchDays, arrivalDays } = getFlightDates(key);
  const lc = lastContactDays(key);
  const endDays = isMultiLeg(getRaw(key)) && coastAfterPath(key) ? Infinity : arrivalDays;
  if (daysSinceEpoch < launchDays || daysSinceEpoch > (lc !== null ? Math.min(endDays, lc) : endDays)) return false;
  return !boundBodyAt(key, daysSinceEpoch);
}

// v2: the pre-load window for isFlightVisible (see there).
export function pendingMayBeVisible(key, t) {
  const { launchDays, arrivalDays } = getFlightDates(key);
  const span = flightActiveSpan(key);
  const lc = lastContactDays(key);
  let end = Math.max(arrivalDays, span[1]);
  if (lc !== null) end = Math.min(end, lc);
  return t >= launchDays && t <= end;
}
