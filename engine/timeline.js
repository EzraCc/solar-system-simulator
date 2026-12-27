// timeline.js -- flight categories, colours, active spans, timelines, leg entries, profile text.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 5257-5267, 5269-5272, 5316-5388, 6860-6877, 6879-7009, 7020-7027, 7253-7261, 7276-7328, 7343-7413, 7422-7668.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw, hasPart, listFlights, onFlightChange, registerCache } from './registry.js';
import { GM_SUN_AU3_DAY2 } from './constants.js';
import { dateFromDaysSinceJ2000, daysSinceJ2000, parseFlightDate } from './time.js';
import { MOON_META, PLANET_META, PLANET_ORDER, SMALL_BODIES, SUN_COLOR, resolveLockedMoonElements } from './bodies.js';
import { flightEndpoints, getFlightDates, isMultiLeg, lastContactDays, legOrigin, pathPending } from './flights.js';
import { planetocentricEndpointMoon } from './planetocentric.js';
import { getGAEvents } from './gravityAssist.js';

// Flight categories (maintainer, 2026-11-28): craft that stay near Earth
// are listed apart from the rest and hidden from the map unless asked for
// ("If it's basically moving along Earth's orbit within .1AU, let's not
// display them unless the user asks to see them. It adds too much noise").
//   "lagrange"   -- missions at a Sun-Earth Lagrange point
//   "near-earth" -- solar orbits within 0.1 AU of Earth's orbit, with no
//                   other destination (STEREO, Pioneer 8)
// Set per flight as raw.category (tools/flight_categories.py); anything
// else is an ordinary flight. A selected flight always shows.
export const FLIGHT_CATEGORIES = ["lagrange", "near-earth"];

export function flightCategory(key) {
  const c = getRaw(key) && getRaw(key).category;
  return FLIGHT_CATEGORIES.includes(c) ? c : "main";
}


// Deterministic per-flight color so several trajectories on screen at
// once are visually distinguishable, rather than every arc being the
// same solid green. Hues are spread with the golden angle (~137.5deg)
// rather than picked from a fixed-size palette, so adjacent flights in
// FLIGHTS_ORDER land on maximally distinct hues and the scheme never
// runs out or starts repeating as more flights are added. Muted
// saturation/lightness keeps arcs from competing visually with the
// brighter planet/body colors.
// Flight colours come from a fixed palette and are reused once a flight is
// over (maintainer, 2026-11-27): each flight holds its colour from launch to
// the end of everything it shows (path, orbits, timeline, heliosphere path),
// and no two flights active at the same time share one. Long missions (the
// Voyagers, ongoing orbiters) simply keep theirs. Assigned greedily in launch
// order -- interval colouring -- so the result is the same on every load.
// At most 22 flights overlap today (2025-11), so 24 colours suffice; if a
// future overlap exceeds the palette, the colour freed longest ago is reused.
// The palette is ordered so neighbouring entries contrast strongly: with few
// flights active, they get very different colours.
export const FLIGHT_PALETTE = [
  "#4dabf7", "#ff922b", "#51cf66", "#f06595", "#fcc419", "#9775fa",
  "#22b8cf", "#ff6b6b", "#a9e34b", "#e599f7", "#20c997", "#ffc9c9",
  "#748ffc", "#d9480f", "#8ce99a", "#c2255c", "#ffe8a3", "#4c6ef5",
  "#ffd8a8", "#66d9e8", "#adb5bd", "#5c940d", "#be4bdb", "#a5d8ff",
];
export const FLIGHT_COLOR_GAP_DAYS = 30; // a freed colour isn't handed straight to the next launch
let _flightColorMap = null;
onFlightChange(() => { _flightColorMap = null; }); // v2: rebuilt after any registry change
// A mission is active until its last contact, however long after the
// planned mission that was (maintainer, 2026-11-28: "NASA is known for
// turning 2 month missions into 10 year missions. As long as things keep
// running. If they go dead, we end mission, like in other loss of
// signal."). "operatingAsOf" (+ "operatingSource") marks a craft
// confirmed still working on that date: open-ended until a lastContact
// is recorded.
export function flightActiveSpan(key) {
  const raw = getRaw(key);
  const d = getFlightDates(key);
  const lcDays = lastContactDays(key);
  // A dead craft frees its colour at its last contact, even when history
  // (a silent flyby, an impact) is still on its timeline after that.
  if (lcDays !== null) return [d.launchDays, Math.max(lcDays, d.launchDays)];
  if (raw.operatingAsOf) return [d.launchDays, Infinity];
  // v2: the timeline (info), heliosphere path or legs aren't loaded -- use
  // the span the headless core computed from the full data at build time.
  if (raw.derived && raw.derived.span && !(hasPart(key, 'path') && hasPart(key, 'info') && hasPart(key, 'helio'))) {
    return [raw.derived.span[0], raw.derived.span[1] === null ? Infinity : raw.derived.span[1]];
  }
  let end = d.arrivalDays;
  try {
    for (const e of getFlightTimeline(key).entries) {
      if (e.ongoing) return [d.launchDays, Infinity];
      end = Math.max(end, e.t1 !== null && e.t1 !== undefined ? e.t1 : e.t0);
    }
  } catch (err) { /* timeline unavailable: path dates only */ }
  const hp = raw.heliospherePath;
  if (hp && hp.points && hp.points.length) {
    end = Math.max(end, daysSinceJ2000(parseFlightDate(hp.points[hp.points.length - 1][0])));
  }
  return [d.launchDays, end];
}
export function buildFlightColorMap() {
  const spans = listFlights().map((k) => [k, ...flightActiveSpan(k)])
    .sort((a, b) => a[1] - b[1]);
  const freeAt = FLIGHT_PALETTE.map(() => -Infinity); // day each colour becomes free
  const map = {};
  for (const [k, start, end] of spans) {
    let pick = freeAt.findIndex((t) => t + FLIGHT_COLOR_GAP_DAYS <= start);
    if (pick < 0) pick = freeAt.indexOf(Math.min(...freeAt)); // palette exhausted
    map[k] = FLIGHT_PALETTE[pick];
    freeAt[pick] = end;
  }
  return map;
}
export function flightColor(key) {
  // v2: an index record carries its colour from the build (derived.colorIndex).
  const dv = getRaw(key) && getRaw(key).derived;
  if (dv && dv.colorIndex !== null && dv.colorIndex !== undefined) return FLIGHT_PALETTE[dv.colorIndex];
  if (!_flightColorMap) _flightColorMap = buildFlightColorMap();
  return _flightColorMap[key] || FLIGHT_PALETTE[0];
}



// Flight keys whose actual destination (see flightEndpoints -- the FINAL
// leg's target for multi-leg flights, not any intermediate gravity-assist
// stop) is this body. Small bodies already carry a curated, authoritative
// list (SMALL_BODIES[key].targetOfFlights, also used for visibility
// widening) so this reuses that directly rather than re-deriving it;
// planets have no such field, so their list is derived fresh from every
// flight's real endpoint. Cheap either way (at most 38 flights, no
// ephemeris or Lambert calls), so no memoization -- fine to recompute
// every frame like the rest of formatLockedPanelContent already does.
export function getMissionsToBody(bodyName) {
  for (const key in SMALL_BODIES) {
    if (SMALL_BODIES[key].name === bodyName) {
      return SMALL_BODIES[key].targetOfFlights.filter((k) => getRaw(k));
    }
  }
  return listFlights().filter((key) => flightEndpoints(getRaw(key)).destinationBody === bodyName);
}

/* =========================================================================
   MISSION TIMELINES
   Per body: every mission's phases there, from its legs (launch, gravity
   assists, fitted orbits, planet tours, moon flybys) merged with the
   flight's own `timeline` block (orbit end dates, landings, surface
   operations, losses -- see tools/timeline_data.py). Drawn as one row per
   mission: transit, orbit and surface as bars, instantaneous events as
   fixed-size glyphs so a flyby, or a lander that lasted an hour, never
   shrinks out of sight.
========================================================================= */

export const TL_KINDS = {
  transit: { label: "Transit",           color: "#7d8cab" },
  orbit:   { label: "Orbit",             color: "#4fa3ff" },
  ground:  { label: "Surface",           color: "#e3a03f" },
  landing: { label: "Landing",           color: "#ffd27a" },
  flyby:   { label: "Flyby",             color: "#c79bff" },
  arrival: { label: "Arrival",           color: "#4fa3ff" },
  entry:   { label: "Atmospheric entry", color: "#ff8f5e" },
  impact:  { label: "Impact",            color: "#ff5e5e" },
  lost:    { label: "Lost",              color: "#aab2c3" },
};
export const TL_BAR_KINDS = new Set(["orbit", "ground"]);

// A leg/timeline body key (planet, SMALL_BODIES key, moon name, "Pluto")
// to the display name panels and lockedBodyName use.
export function resolveTimelineBody(k) {
  if (!k || typeof k !== "string") return null;
  const n = resolveBodyKeyName(k);
  if (n) return n;
  if (SMALL_BODIES[k.toLowerCase()]) return SMALL_BODIES[k.toLowerCase()].name;
  return resolveLockedMoonElements(k) ? k : null;
}

const _flightTimelineCache = registerCache({});
export function getFlightTimeline(key) {
  if (_flightTimelineCache[key]) return _flightTimelineCache[key];
  const raw = getRaw(key);
  const day = (s) => daysSinceJ2000(parseFlightDate(s));
  const explicit = (raw.timeline || []).map((e) => ({
    body: resolveTimelineBody(e.body), kind: e.kind, t0: day(e.start),
    t1: e.end ? day(e.end) : null, ongoing: !!e.ongoing, label: e.label || "",
  })).filter((e) => e.body && TL_KINDS[e.kind]);
  const derived = [];
  const hasOrbit = (body) => explicit.some((e) => e.body === body && e.kind === "orbit");
  const nearExplicit = (body, t) => explicit.some((e) => e.body === body && !TL_BAR_KINDS.has(e.kind) && Math.abs(e.t0 - t) < 2);

  // An arrival that begins an orbit or a landed stay (or falls inside one) is not a flyby (Dawn at Vesta).
  const inStay = (body, t) => explicit.some((e) => e.body === body && TL_BAR_KINDS.has(e.kind) && t > e.t0 - 2 && t < (e.t1 === null ? Infinity : e.t1) + 2);

  if (isMultiLeg(raw)) {
    const legs = raw.legs;
    const lastLambert = legs.map((l) => l.type).lastIndexOf("lambert");
    legs.forEach((leg, i) => {
      if (leg.type === "gravity_assist") {
        const body = resolveTimelineBody(leg.body);
        const t = day(leg.date);
        if (body && !nearExplicit(body, t)) {
          derived.push({ body, kind: "flyby", t0: t, label: "Gravity assist" +
            (leg.periapsisKm ? ` · ${Math.round(leg.periapsisKm).toLocaleString()} km` : "") });
        }
      } else if (leg.type === "lambert" && typeof leg.toBody === "string") {
        const body = resolveTimelineBody(leg.toBody);
        const next = legs[i + 1];
        if (!body || (next && next.type === "gravity_assist")) return;
        const t = day(leg.arrivalDate);
        if (i !== lastLambert && SMALL_BODIES[leg.toBody.toLowerCase()] && !nearExplicit(body, t) && !inStay(body, t)) {
          derived.push({ body, kind: "flyby", t0: t, label: "Flyby" });
        }
      }
    });
    // Planet tours: an orbit span (or, for a brief visit, a flyby), plus
    // each moon flyby.
    const byPrimary = {};
    // v2: a planet_stay placeholder stands for its run until tier 2 loads
    // (span only: no periapsis label, no moon flybys).
    legs.forEach((l) => { if (l.type === "planetocentric" || l.type === "planet_stay") (byPrimary[l.primaryBody] = byPrimary[l.primaryBody] || []).push(l); });
    Object.entries(byPrimary).forEach(([primary, pl]) => {
      const body = resolveTimelineBody(primary);
      const t0 = day(pl[0].departDate), t1 = day(pl[pl.length - 1].arrivalDate);
      if (t1 - t0 < 30) {
        const peri = pl.find((l) => l.periapsisAltKm !== undefined);
        if (body && !nearExplicit(body, peri ? day(peri.arrivalDate) : t0)) {
          derived.push({ body, kind: "flyby", t0: peri ? day(peri.arrivalDate) : t0,
            label: "Flyby" + (peri ? ` · ${peri.periapsisAltKm.toLocaleString()} km up` : "") });
        }
      } else if (body && !hasOrbit(body)) {
        derived.push({ body, kind: "orbit", t0, t1, label: "Orbit tour" });
      }
      pl.forEach((l) => {
        const moon = planetocentricEndpointMoon(l.toBody);
        if (!moon || !resolveLockedMoonElements(moon)) return;
        const t = day(l.arrivalDate);
        if (nearExplicit(moon, t)) return;
        derived.push({ body: moon, kind: "flyby", t0: t,
          label: "Flyby" + (l.flybyAltKm !== undefined ? ` · ${l.flybyAltKm.toLocaleString()} km` : "") });
      });
    });
  }
  if (raw.planetOrbit && raw.planetOrbit.phases && raw.planetOrbit.phases.length) {
    const body = resolveTimelineBody(raw.planetOrbit.primaryBody);
    const ph = raw.planetOrbit.phases;
    if (body && !hasOrbit(body)) derived.push({ body, kind: "orbit", t0: day(ph[0].start), t1: day(ph[ph.length - 1].end), label: "Orbit" });
  }
  // Final destination with nothing else said about it: a plain arrival.
  const ep = flightEndpoints(raw);
  const dest = resolveTimelineBody(ep.destinationBody);
  const all = derived.concat(explicit);
  if (dest && !all.some((e) => e.body === dest)) {
    all.push({ body: dest, kind: "arrival", t0: day(ep.arrival), label: "Arrival" });
  }
  all.forEach((e) => { if (e.t1 === undefined) e.t1 = null; });
  all.sort((a, b) => a.t0 - b.t0);
  return (_flightTimelineCache[key] = { launch: getFlightDates(key).launchDays, entries: all });
}

// One row per mission with anything at `bodyName`, oldest first. The
// transit bar runs from launch (or from leaving the last body it orbited
// or landed on, e.g. Dawn from Vesta to Ceres) to its first event here.
export function bodyTimelineRows(bodyName) {
  const rows = [];
  listFlights().forEach((key) => {
    const tl = getFlightTimeline(key);
    const here = tl.entries.filter((e) => e.body === bodyName);
    if (!here.length) return;
    const first = here[0].t0;
    let from = tl.launch;
    tl.entries.forEach((e) => {
      if (e.body !== bodyName && TL_BAR_KINDS.has(e.kind) && e.t1 !== null && e.t1 <= first) from = Math.max(from, e.t1);
    });
    const last = Math.max(...here.map((e) => (e.ongoing ? Infinity : (e.t1 !== null ? e.t1 : e.t0))));
    rows.push({ key, name: getRaw(key).name, color: flightColor(key), entries: here,
                transit: first > from ? { t0: from, t1: first } : null, first, last });
  });
  return rows.sort((a, b) => (a.transit ? a.transit.t0 : a.first) - (b.transit ? b.transit.t0 : b.first));
}

export function tlYear(t) { return dateFromDaysSinceJ2000(t).getUTCFullYear(); }
export function tlDate(t) { return dateFromDaysSinceJ2000(t).toISOString().slice(0, 10); }
export function tlSpan(row) {
  const a = tlYear(row.first);
  if (row.last === Infinity) return `${a}–now`;
  const b = tlYear(row.last);
  return a === b ? `${a}` : `${a}–${b}`;
}

// "Missions here", with when each was there, then the flybys, then the
// timeline button. Moons list every mission with anything at them.
// v2: data half of v1's bodyMissionsHtml; the HTML is left for the UI.
export function bodyMissions(bodyName) {
  const rows = bodyTimelineRows(bodyName);
  const dest = new Set(getMissionsToBody(bodyName));
  const isMoon = !!resolveLockedMoonElements(bodyName);
  const visits = rows.filter((r) => dest.has(r.key) || isMoon || r.entries.some((e) => e.kind !== "flyby"));
  const flybys = rows.filter((r) => !visits.includes(r));
  dest.forEach((k) => { if (!rows.some((r) => r.key === k)) visits.push({ key: k, name: getRaw(k).name, first: getFlightDates(k).arrivalDays, last: getFlightDates(k).arrivalDays, entries: [] }); });
  return { rows, visits, flybys, isMoon };
}

// The reverse of getMissionsToBody: every planet/small body a given
// flight's legs actually touch (launch/arrival/gravity-assist stops),
// in chronological order (a Set preserves insertion order, and legs are
// walked in their real sequence) -- Lagrange-point loiters and
// geocentric_orbit legs are deliberately skipped, since neither has a
// lockable panel to link to (a loiter's primaryBody/a geocentric leg's
// surrounding lambert legs already cover the real body either way).
// Named "destinations", not "visited" -- deliberately tense-neutral,
// since this list is the same for a mission that's already arrived and
// one still en route (e.g. MMX, JUICE): both cases are "where this
// flight's trajectory goes", not "where it has already been".
// Resolves a raw body-reference KEY, as it appears in flight leg JSON
// (a planet name, 'Moon', a SMALL_BODIES key, or a "Planet_L1"-style
// Lagrange-point reference -- same pattern describeLegBody matches), to
// the real display name lockedBodyName/SMALL_BODIES[key].name use.
// Anything else (a {fixedPos:[...]} waypoint object, an unrecognized
// key) resolves to null. Shared so a Lagrange-point loiter (e.g.
// ESCAPADE/Chang'e 2's "Earth_L2") resolves to its actual planet the
// same way everywhere this matters.
export function resolveBodyKeyName(k) {
  if (!k || typeof k !== 'string') return null;
  if (PLANET_ORDER.includes(k)) return k;
  if (k === 'Moon') return 'Moon';
  if (SMALL_BODIES[k]) return SMALL_BODIES[k].name;
  const lpMatch = k.match(/^([A-Za-z]+)_(L[1245])$/);
  if (lpMatch && PLANET_ORDER.includes(lpMatch[1])) return lpMatch[1];
  return null;
}

export function getFlightDestinations(key) {
  const raw = getRaw(key);
  if (pathPending(raw) && raw.derived && raw.derived.destinations) return raw.derived.destinations; // v2
  const rawKeys = new Set();
  if (isMultiLeg(raw)) {
    raw.legs.forEach((leg) => {
      if (leg.type === 'lambert') { rawKeys.add(legOrigin(raw, leg)); rawKeys.add(leg.toBody); }
      else if (leg.type === 'gravity_assist') { rawKeys.add(leg.body); }
      // A planet the craft orbits or passes on planet-centred legs counts
      // too (Pioneer 10/11 and Voyager 1/2 fly their planets on such legs,
      // so they listed only Earth; schema-2 Cassini reaches Saturn this way).
      else if (leg.type === 'planetocentric') { rawKeys.add(leg.primaryBody); }
      // and a stay at an asteroid or comet (Hayabusa at Itokawa).
      else if (leg.type === 'loiter' && SMALL_BODIES[leg.location]) { rawKeys.add(leg.location); }
    });
  } else {
    rawKeys.add(raw.launchBody);
    rawKeys.add(raw.destinationBody);
  }
  // Dedupe by resolved NAME, not just raw key -- e.g. a genuine Earth
  // gravity-assist leg (raw key "Earth") and an Earth_L1/L2 loiter (raw
  // key "Earth_L2") are different raw keys that both resolve to the
  // same display name "Earth", which a plain Set on rawKeys alone
  // wouldn't catch.
  const names = new Set();
  rawKeys.forEach((k) => {
    const name = resolveBodyKeyName(k);
    if (name) names.add(name);
  });
  return [...names];
}

// Missions that fly continuous low-thrust (ion) propulsion instead of
// coasting between chemical burns between flybys -- already called out
// in each of these four missions' own statusNote text. The Lambert arcs
// this simulator draws for their cruise legs are a simplified stand-in
// for that smooth, continuous-thrust path, not a literal coast; the
// Flight profile section below says so explicitly for these.
export const ION_THRUST_MISSIONS = new Set(['dawn', 'hayabusa', 'hayabusa2', 'bepicolombo', 'deep_space_1']);

// Resolve any of the several shapes a leg's body/fromBody/toBody/location
// field can take (a PLANET_META key, a lowercase SMALL_BODIES key, an
// "Earth_L1"/"Earth_L2" Lagrange-point string, a real recorded {fixedPos}
// waypoint -- see getBodyPositionAtDays, which handles the same shapes
// for rendering) into a human-readable name plus that body's legend
// color, so the Flight profile timeline below can show a colored dot
// that ties each line back to the same body in the legend/3D scene.
export function describeLegBody(bodyRef) {
  if (bodyRef && typeof bodyRef === 'object' && bodyRef.fixedPos) {
    return { name: 'a recorded waypoint', color: null };
  }
  const lpMatch = typeof bodyRef === 'string' && bodyRef.match(/^([A-Za-z]+)_(L[1245])$/);
  if (lpMatch) {
    const planet = lpMatch[1], lp = lpMatch[2];
    return { name: `${planet}–${lp}`, color: PLANET_META[planet] ? PLANET_META[planet].color : null };
  }
  if (PLANET_META[bodyRef]) return { name: bodyRef, color: PLANET_META[bodyRef].color };
  if (bodyRef === 'Moon') return { name: 'Moon', color: MOON_META.color };
  if (SMALL_BODIES[bodyRef]) return { name: SMALL_BODIES[bodyRef].name, color: SMALL_BODIES[bodyRef].meta.color };
  if (bodyRef === 'Sol' || bodyRef === 'Sun') return { name: 'Sol', color: SUN_COLOR };
  return { name: String(bodyRef), color: null };
}

// A gravity assist changes speed at essentially one point in the orbit
// (near the flyby planet) -- that point's own distance from the Sun
// barely moves, but the orbit's total energy changes, which reshapes the
// OTHER side: braking near the far point (aphelion) pulls the near point
// (perihelion) in closer to the Sun; boosting near the near point pushes
// the far point out. This is what actually makes a "small" few-km/s
// change matter -- it shows up as a large shift on whichever side of the
// orbit the flyby ISN'T at, which is why PSP's few-km/s Venus brakes
// compound into a perihelion that ends up deep inside Mercury's orbit.
export function apsisAU(a, e) {
  return { q: a * (1 - e), Q: e < 1 ? a * (1 + e) : null };
}
export function periodDaysFor(a, e) {
  return (e < 1 && a > 0) ? 2 * Math.PI * Math.sqrt(a * a * a / GM_SUN_AU3_DAY2) : null;
}
export function orbitShapeChangeHtml(aBeforeAU, eBefore, aAfterAU, eAfter) {
  const before = apsisAU(aBeforeAU, eBefore);
  const after  = apsisAU(aAfterAU, eAfter);
  const dQ = (before.Q !== null && after.Q !== null) ? Math.abs(after.Q - before.Q) : -1;
  const dq = Math.abs(after.q - before.q);

  let apsisText;
  if (dQ > dq) {
    apsisText = after.Q === null
      ? `aphelion ${before.Q.toFixed(3)} AU &rarr; unbound (this orbit now escapes the Sun's pull entirely)`
      : `aphelion ${before.Q.toFixed(3)} &rarr; ${after.Q.toFixed(3)} AU`;
  } else {
    apsisText = `perihelion ${before.q.toFixed(3)} &rarr; ${after.q.toFixed(3)} AU`;
  }

  const periodBefore = periodDaysFor(aBeforeAU, eBefore);
  const periodAfter  = periodDaysFor(aAfterAU, eAfter);
  let periodText = "";
  if (periodBefore !== null && periodAfter !== null) {
    periodText = `, orbital period ${periodBefore.toFixed(0)} &rarr; ${periodAfter.toFixed(0)} days`;
  } else if (periodBefore !== null && periodAfter === null) {
    periodText = `, and it's no longer a closed loop around the Sun at all`;
  }
  return ` (${apsisText}${periodText})`;
}

// Shared leg-walker: turns raw.legs into one entry per real EVENT,
// collapsing a run of consecutive geocentric_orbit legs around the same
// primary into one entry (Aditya-L1's 5 successive perigee-raising burns
// would otherwise read as 5 nearly-identical lines/markers). Both
// flightProfileHtml's prose timeline AND the flight-scrubber's event
// markers (buildScrubberEvents, below) consume this SAME walk rather
// than each re-parsing raw.legs separately -- letting the two views of
// "what happened on this flight" drift out of sync would be a real bug
// risk. dDays/aDays are both days-since-J2000; for an instantaneous leg
// (gravity_assist) they're equal. A plain lambert leg is included too
// (flightProfileHtml needs its coast text) -- callers that only want
// marker-worthy events filter it out themselves.
export function buildLegEntries(flightKey) {
  const raw = getRaw(flightKey);
  if (!raw.legs || raw.legs.length === 0) return [];
  const legs = raw.legs;
  const gaByLegIndex = {};
  getGAEvents(flightKey).forEach((ev) => { gaByLegIndex[ev.legIndex] = ev; });

  const entries = [];
  let prevArrivalDays = daysSinceJ2000(parseFlightDate(legs[0].departDate || legs[0].date));
  let i = 0;
  while (i < legs.length) {
    const leg = legs[i];

    if (leg.type === 'lambert') {
      // A run of lambert legs chained through {fixedPos} waypoints is one
      // real coast that was only split so the zero-revolution Lambert
      // solver gets the shape right (tools/split_leg_horizons.py) -- some
      // runs have dozens of pieces (PSP's perihelion passes). Present the
      // whole run as a single timeline entry from its first real body to
      // its last, instead of a wall of "to a recorded waypoint" rows.
      let j = i;
      while (j + 1 < legs.length && legs[j + 1].type === 'lambert' &&
             legs[j].toBody && typeof legs[j].toBody === 'object' && legs[j].toBody.fixedPos) j++;
      const lastLeg = legs[j];
      const shown = j === i ? leg : Object.assign({}, leg, {
        toBody: lastLeg.toBody, arrivalDate: lastLeg.arrivalDate,
      });
      const dDays = daysSinceJ2000(parseFlightDate(leg.departDate));
      const aDays = daysSinceJ2000(parseFlightDate(lastLeg.arrivalDate));
      entries.push({ kind: 'lambert', legIndex: i, legIndexEnd: j, leg: shown, dDays, aDays });
      prevArrivalDays = aDays;
      i = j + 1;

    } else if (leg.type === 'gravity_assist') {
      const d = daysSinceJ2000(parseFlightDate(leg.date));
      entries.push({ kind: 'gravity_assist', legIndex: i, leg, ev: gaByLegIndex[i], dDays: d, aDays: d });
      prevArrivalDays = d;
      i++;

    } else if (leg.type === 'geocentric_orbit') {
      let j = i;
      while (j < legs.length && legs[j].type === 'geocentric_orbit' && legs[j].primaryBody === leg.primaryBody) j++;
      const last = legs[j - 1];
      const dDays = daysSinceJ2000(parseFlightDate(leg.departDate));
      const aDays = daysSinceJ2000(parseFlightDate(last.arrivalDate));
      entries.push({ kind: 'geocentric_orbit', legIndexStart: i, legIndexEnd: j - 1,
        firstLeg: leg, lastLeg: last, burnCount: j - i, dDays, aDays });
      prevArrivalDays = aDays;
      i = j;

    } else if (leg.type === 'planetocentric') {
      let j = i;
      while (j + 1 < legs.length && legs[j + 1].type === 'planetocentric' && legs[j + 1].primaryBody === leg.primaryBody) j++;
      const run = legs.slice(i, j + 1);
      const flybys = run.filter((l) => planetocentricEndpointMoon(l.toBody))
        .map((l) => ({ moon: planetocentricEndpointMoon(l.toBody), date: l.arrivalDate, altKm: l.flybyAltKm }));
      const dDays = daysSinceJ2000(parseFlightDate(leg.departDate));
      const aDays = daysSinceJ2000(parseFlightDate(legs[j].arrivalDate));
      entries.push({ kind: 'planetocentric_tour', legIndexStart: i, legIndexEnd: j, primary: leg.primaryBody,
        periapses: run.filter((l) => l.periapsisAltKm !== undefined).length, flybys,
        departDate: leg.departDate, arrivalDate: legs[j].arrivalDate, dDays, aDays });
      prevArrivalDays = aDays;
      i = j + 1;

    } else if (leg.type === 'planet_stay') {
      // v2: placeholder for a planetocentric run (tier 2 not loaded): the
      // tour's span only; periapses and moon flybys arrive with tier 2.
      const dDays = daysSinceJ2000(parseFlightDate(leg.departDate));
      const aDays = daysSinceJ2000(parseFlightDate(leg.arrivalDate));
      entries.push({ kind: 'planet_stay', legIndex: i, legRange: leg.legRange, primary: leg.primaryBody,
        departDate: leg.departDate, arrivalDate: leg.arrivalDate, dDays, aDays });
      prevArrivalDays = aDays;
      i++;

    } else if (leg.type === 'loiter') {
      const aDays = daysSinceJ2000(parseFlightDate(leg.departure));
      entries.push({ kind: 'loiter', legIndex: i, leg, dDays: prevArrivalDays, aDays });
      prevArrivalDays = aDays;
      i++;

    } else {
      i++;
    }
  }
  return entries;
}

// Point-in-time, non-trajectory-affecting notable events on a flight --
// e.g. Ulysses' three unplanned comet-tail crossings, which happened
// mid-leg and have no bearing on the Lambert solve or the path actually
// flown. Kept as a separate top-level `milestones` array on the
// flight's own JSON (NOT inserted into `legs`) specifically so they
// can't interact with the trajectory/Lambert-solving/gravity-assist
// machinery in any way -- pure annotations layered onto an otherwise
// unaffected leg sequence. Each raw entry: { date, label, text } --
// label is the short marker/tooltip string, text is the fuller
// plain-English paragraph for the Flight profile section (same
// shape/style as every other entry there). Returns the same
// { kind, dDays, aDays } shape buildLegEntries' own entries use so
// buildTimelineEntries below can merge and sort the two chronologically
// without either consumer needing to know milestones exist as a
// separate source.
export function getFlightMilestones(flightKey) {
  const raw = getRaw(flightKey);
  return (raw.milestones || []).map((m) => {
    const d = daysSinceJ2000(parseFlightDate(m.date));
    return { kind: 'milestone', dDays: d, aDays: d, milestone: m };
  });
}

// buildLegEntries + getFlightMilestones, merged into one chronological
// walk -- the single source both flightProfileHtml's prose timeline and
// buildScrubberEvents' scrubber markers consume, so a milestone shows up
// in the right place in both without two separate merge implementations
// drifting apart.
export function buildTimelineEntries(flightKey) {
  return buildLegEntries(flightKey)
    .concat(getFlightMilestones(flightKey))
    .sort((a, b) => a.dDays - b.dDays);
}

// Chronological, per-leg breakdown of how a mission actually got where
// it went -- which planet was involved in each flyby and what kind of
// maneuver happened where. Built entirely from buildLegEntries (already
// the ground truth this simulator renders from) plus getGAEvents' real
// computed speed-before/after for each gravity_assist leg -- nothing
// here is hand-authored per mission.
//
// v2: data half of v1's flightProfileHtml -- returns [{ color, html }], one
// per timeline line (html is v1's text verbatim, with its inline markup and
// entities); the collapsible section wrapper is left for the UI.
export function flightProfileItems(flightKey) {
  const entries = buildTimelineEntries(flightKey);
  if (entries.length === 0) return [];
  const isIon = ION_THRUST_MISSIONS.has(flightKey);

  const items = [];
  entries.forEach((entry) => {
    if (entry.kind === 'lambert') {
      const leg = entry.leg;
      const from = describeLegBody(legOrigin(getRaw(flightKey), leg));
      const to = describeLegBody(leg.toBody);
      const verb = isIon ? "Continuous ion-thrust cruise" : "Coast";
      let text = `${verb} from ${from.name} to ${to.name} (${leg.departDate.slice(0, 10)} &rarr; ${leg.arrivalDate.slice(0, 10)})`;
      if (isIon) {
        text += " &mdash; engines fire gently the whole way, not just at the ends; the smooth arc shown here approximates that continuous push, not a literal coast.";
      }
      items.push({ color: to.color || from.color, html: text });

    } else if (entry.kind === 'planetocentric_tour') {
      const primary = describeLegBody(entry.primary);
      let text = `<strong>${entry.primary} orbital tour</strong> (${entry.departDate.slice(0, 10)} &rarr; ${entry.arrivalDate.slice(0, 10)}): ` +
        `${entry.periapses} close passes of ${entry.primary}`;
      if (entry.flybys.length) {
        text += `, plus ${entry.flybys.length} moon flyby${entry.flybys.length > 1 ? "s" : ""}: ` +
          entry.flybys.map((f) => `${f.moon} ${f.date.slice(0, 10)}` + (f.altKm !== undefined ? ` (${f.altKm.toLocaleString()} km)` : "")).join(", ");
      }
      text += ". Open the system view to watch it.";
      items.push({ color: primary.color, html: text });

    } else if (entry.kind === 'planet_stay') {
      // v2: tier 2 not loaded -- the tour line without its counts.
      const primary = describeLegBody(entry.primary);
      const text = `<strong>${entry.primary} orbital tour</strong> (${entry.departDate.slice(0, 10)} &rarr; ${entry.arrivalDate.slice(0, 10)}). Open the system view to watch it.`;
      items.push({ color: primary.color, html: text, pending: true });

    } else if (entry.kind === 'gravity_assist') {
      const leg = entry.leg, ev = entry.ev;
      const body = describeLegBody(leg.body);
      let text = `Gravity assist at <strong>${body.name}</strong> (${leg.date.slice(0, 10)}, periapsis ${Math.round(leg.periapsisKm).toLocaleString()} km)`;
      if (ev && ev.speedOutKmS !== undefined) {
        const delta = ev.speedOutKmS - ev.speedInKmS;
        text += `: ${ev.speedInKmS.toFixed(1)} &rarr; ${ev.speedOutKmS.toFixed(1)} km/s heliocentric`;
        if (Math.abs(delta) < 0.05) {
          text += " &mdash; this pass barely changed its solar-orbital speed, mostly just bending its path instead";
        } else {
          const dir = delta > 0 ? "boost" : "brake";
          text += ` &mdash; a <strong>${dir}</strong>, ${delta > 0 ? "gaining" : "shedding"} ${Math.abs(delta).toFixed(1)} km/s of speed relative to the Sun`;
          if (ev.aAfterAU !== undefined) {
            text += orbitShapeChangeHtml(ev.aBeforeAU, ev.eBefore, ev.aAfterAU, ev.eAfter);
          }
        }
      } else {
        text += " &mdash; a real flyby, though the long coast that follows is beyond what this simulator's simplified model can precisely track, so an exact speed change isn't shown for this one";
      }
      items.push({ color: body.color, html: text });

    } else if (entry.kind === 'geocentric_orbit') {
      const leg = entry.firstLeg, last = entry.lastLeg;
      const primary = describeLegBody(leg.primaryBody);
      const text = entry.burnCount > 1
        ? `${entry.burnCount}-burn orbit-raising sequence around ${primary.name}: ${Math.round(leg.periapsisKm).toLocaleString()}×${Math.round(leg.apoapsisKm).toLocaleString()} km &rarr; ${Math.round(last.periapsisKm).toLocaleString()}×${Math.round(last.apoapsisKm).toLocaleString()} km apogee (${leg.departDate.slice(0, 10)} &ndash; ${last.arrivalDate.slice(0, 10)}) &mdash; each pass through perigee, the engine fires again to raise the far side of the orbit a little further, cheaper than one large burn.`
        : `Parking orbit around ${primary.name}: ${Math.round(leg.periapsisKm).toLocaleString()}×${Math.round(leg.apoapsisKm).toLocaleString()} km.`;
      items.push({ color: primary.color, html: text });

    } else if (entry.kind === 'loiter') {
      const leg = entry.leg;
      const loc = describeLegBody(leg.location);
      const text = `Extended stay at ${loc.name}${leg.departure ? ` (until ${leg.departure.slice(0, 10)})` : ""}.`;
      items.push({ color: loc.color, html: text });

    } else if (entry.kind === 'milestone') {
      const m = entry.milestone;
      items.push({ color: m.color || null, html: m.text });
    }
  });

  return items;
}

// Marker-worthy events for the flight scrubber -- same walk as
// flightProfileHtml, minus plain 'lambert' coasts (a coast IS the
// ordinary in-between state the scrubber's track already represents,
// not a marker-worthy event). Point events (gravity assists) get a
// single date; span events (orbit-raising sequences, loiters) get a
// [dDays, aDays] range for a shaded bar plus a marker at the midpoint.
export function buildScrubberEvents(flightKey) {
  return buildTimelineEntries(flightKey)
    .filter((e) => e.kind !== 'lambert')
    .map((e) => {
      if (e.kind === 'milestone') {
        return { type: 'milestone', dDays: e.dDays, aDays: e.aDays,
          color: e.milestone.color || '#a8e8ff', label: e.milestone.label };
      }
      if (e.kind === 'gravity_assist') {
        const body = describeLegBody(e.leg.body);
        // Short "<Body> gravity assist" for the hover tip / tap-toast --
        // the exact date is already implicit in where the marker sits on
        // the track, and the full blow-by-blow (periapsis, speed change)
        // is one click away in the Flight profile section.
        return { type: 'ga', dDays: e.dDays, aDays: e.aDays, color: body.color,
          label: `${body.name} gravity assist` };
      }
      if (e.kind === 'geocentric_orbit') {
        const primary = describeLegBody(e.firstLeg.primaryBody);
        const label = e.burnCount > 1
          ? `${primary.name} orbit-raising sequence`
          : `${primary.name} orbit insertion`;
        return { type: 'orbit', dDays: e.dDays, aDays: e.aDays, color: primary.color, label };
      }
      if (e.kind === 'planetocentric_tour') {
        const primary = describeLegBody(e.primary);
        return { type: 'orbit', dDays: e.dDays, aDays: e.aDays, color: primary.color,
          label: `${primary.name} orbital tour (${e.periapses} orbits, ${e.flybys.length} moon flybys)` };
      }
      if (e.kind === 'planet_stay') {
        // v2: tier 2 not loaded -- no orbit/flyby counts yet.
        const primary = describeLegBody(e.primary);
        return { type: 'orbit', dDays: e.dDays, aDays: e.aDays, color: primary.color,
          label: `${primary.name} orbital tour`, pending: true };
      }
      // loiter
      const loc = describeLegBody(e.leg.location);
      return { type: 'loiter', dDays: e.dDays, aDays: e.aDays, color: loc.color, label: `${loc.name} loiter` };
    });
}
