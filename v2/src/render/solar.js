// The v2 solar-system view: v1's frame() (src/js/app.js 10400-10992) split
// into draw passes, on the camera (camera.js), the ported 2D drawing
// helpers (draw.js) and the visibility rules (visibility.js). Physics come
// only from the engine. Contract: docs/v2-port-plan.md section 5.1.
//
//   createSolarView(canvas, { engine, state, assets }) -> {
//     resize(w, h, dpr), render(), pick(x, y) -> [{kind, key, distPx, via}],
//     camera: { reset(), frameBody(name), frameFlight(key), step({zoom, yaw, pitch, panX, panY}), recentre(), home(), setFromURL(params) },
//     onNeedData(fn), onNeedParts(fn), onTap(fn), onHover(fn), setInsets(i), destroy() }
//
// P3.1: state.scope 'system:<Primary>' draws that planet's system
// (./system.js, v1's PLANET SYSTEM VIEW; it and ./helio.js load when first opened); mode 'mission' dims the other
// flights and hides small-body clutter; a mouse hover glows the nearest
// pick() hit.
//
// Render never fetches: a visible flight whose path isn't loaded is skipped
// and its key goes to the onNeedData callbacks; when the loader merges it
// into the registry, the view asks for a redraw (engine onFlightChange).
// v1 code kept with its comments; changes are marked "v2:".
import * as E from '../../../engine/index.js';
import { startupPos, startupCovers } from '../data/startup.js';
import { splitByPlanned, strokePlanned, isPlannedAt, PLANNED_GLOW_DASH } from './planned.js';
import { drawStays, STAY_DASH } from './stays.js';
import {
  getRaw, hasFlight, listFlights, hasPart, onFlightChange, isMultiLeg, pathPending, getFlightDates,
  getSolvedFlight, computeFlightPosition, computeMultiLegPosition, getBodyPositionAtDays,
  computeStateVector, computeSatelliteOffset, computeSmallBodyState, smallBodyOrbitElements, smallBodyTier, isDwarfPlanet, dwarfFixesMissing, getCurrentOrbitElements,
  boundBodyAt, coastsReady, coastAfterPath, isSilentAt, getLegBoundaries, getVersion, flightColor, flightPositionAt, lockedMoonAxes, iauBodyAxes,
  PLANET_ORDER, PLANET_ELEMENTS, PLANET_META, MOON_ELEMENTS, MOON_META, PHOBOS_ELEMENTS, PHOBOS_META,
  DEIMOS_ELEMENTS, DEIMOS_META, OUTER_MOONS, OUTER_PLANET_GM_DAY2, SMALL_BODIES, CHARON_ELEMENTS,
  CHARON_META, GM_EARTH_MOON_KM3_DAY2, GM_MARS_KM3_DAY2,
  GM_PLUTO_CHARON_KM3_DAY2, SUN_RADIUS_KM, SUN_COLOR, AU_KM,
  BODY_ROTATION,
} from '../../../engine/index.js';
import { requestRedraw } from '../clock.js';
import { HELIO_PAN_Y, createCamera } from './camera.js';
import { attachGestures } from './gestures.js';
import {
  visStateFrom, isFlightVisible, isSatelliteVisible, isSmallBodyVisible, isSmallBodyOrbitVisible,
  TRAJECTORY_WINDOW_DAYS, pendingMayBeVisible,
} from './visibility.js';
import {
  bindFrame, hexWithAlpha, drawStars, drawBody, bodyScreenRadius, drawOrbitEllipse, drawFlightArc,
  drawCurrentOrbitEllipse, drawOrbitEllipseAroundPoint, drawSmallBodyOrbitEllipse, drawSmallBodyArcByTime,
  drawMultiLegArcs, drawCoastLap, ESTIMATE_DASH, drawLagrangeMarkers, drawSOIOverlay, drawSolOverlay,
  LIMB_DARKENING, drawAtmosphere, drawSaturnRingsHalf, bodyRingsForShader,
  orbitStarts, orbitWindows, ORBIT_ALPHA, ORBIT_WIDTH,
} from './draw.js';
import { scopePrimary, defaultKmPerPx, systemBodyNames, systemBodyKey, EARTH_LPOINTS, defaultHelioScale } from './scopes.js';

// v2: bodies drawn at least this big (CSS px radius) use the WebGL sphere
// renderer, which is fetched with import() the first time one is needed.
// v1 used spheres from 4 px; in the Solar System view bodies are at most
// ~14 px (bodyScreenRadius doesn't depend on zoom), so the default keeps
// the boot path free of the WebGL module and uses v1's gradient disc.
// Pass `sphereMinPx: 4` for v1's look.
export const SPHERE_MIN_PX = 16;
const NEED_RETRY_MS = 10000; // ask again for a path that still hasn't arrived
// v2 (P3.1): opacity factor for the other flights in mission mode.
export const MISSION_DIM = 0.3;

// v2: a craft's colour as it would look at this opacity over the viewer's sky
// (style.css, #131a2e to #0b0f1a), but opaque.
const SKY = [15, 20, 35];
function onSky(hex, alpha) {
  const [r, g, b] = SKY.map((sky, i) => Math.round(sky + alpha * (parseInt(hex.slice(1 + 2 * i, 3 + 2 * i), 16) - sky)));
  return `rgb(${r},${g},${b})`;
}

// v2 (P3.1): in mission mode the small-body clutter is off: an asteroid or
// comet stays only when it's the locked body or the selected flight's target.
function missionKeepsSmallBody(key, body, vs) {
  if (!vs.mission) return true;
  return body.name === vs.lockedBodyName || (body.targetOfFlights || []).includes(vs.selectedFlightKey);
}

export function createSolarView(canvas, { engine = E, state, assets = {}, sphereMinPx = SPHERE_MIN_PX, labels = true } = {}) {
  if (engine.getRaw !== E.getRaw) {
    // The registry is module state: a second engine instance (another URL)
    // would see no flights. Every render module imports the same one.
    console.warn('solar view: `engine` is not ../../../engine/index.js; using that one');
  }
  const ctx = canvas.getContext('2d');
  const cam = createCamera();
  let dpr = 1;
  let renderedBodies = []; // populated each frame: {name, sx, sy, screenR, pos, vel, ...}
  let systemMarks = null; // the system view's flyby diamonds and Sun marker ({flybys, sun}), for pick()
  let sunStats = false; // the Sun marker's numbers, toggled by a tap on it
  // Populated each frame alongside renderedBodies, from the exact screen
  // points each orbit/arc-drawing function already computes (see e.g.
  // drawOrbitEllipse's `return points`) -- reused for click/hover
  // hit-testing (hitTestPaths) so a path's clickable geometry always
  // matches its drawn geometry exactly, at no extra sampling cost.
  // Entry shape: { name, flightKey, color, segments: [[[x,y],...], ...] }
  let renderedPaths = [];
  let lastDays = null;
  let pendingFit = null; // v2: frameFlight() of a flight whose path is loading

  // ---- data requests (render never fetches)
  const needFns = new Set();
  const asked = new Map(); // key -> ms of the last request
  let needNow = new Set();
  function need(key) { needNow.add(key); }
  function flushNeed() {
    const now = performance.now(), out = [];
    for (const key of needNow) {
      if (hasPart(key, 'path')) { asked.delete(key); continue; }
      const t = asked.get(key);
      if (t !== undefined && now - t < NEED_RETRY_MS) continue;
      asked.set(key, now); out.push(key);
    }
    needNow = new Set();
    if (out.length) for (const fn of needFns) fn(out);
  }
  onFlightChange((key) => {
    if (key === undefined) worked.clear(); else worked.delete(key); // the engine dropped what it had worked out
    requestRedraw();
  });

  // Working out a craft's path can take seconds on a slow phone. One
  // craft a frame, so that taps are answered in between; the selected craft
  // doesn't wait. A craft whose turn hasn't come is drawn from the startup file.
  const worked = new Set(); // keys whose paths are worked out
  let turnTaken = false, waiting = false;
  function mayWork(key, vs) {
    if (worked.has(key)) return true;
    if (key !== vs.selectedFlightKey) {
      if (turnTaken) { waiting = true; return false; }
      turnTaken = true;
    }
    worked.add(key);
    return true;
  }
  // Is a craft that isn't selected drawn from the startup file alone? Not when
  // every path was asked for, or zoomed in so far that the file's rounding shows.
  const STARTUP_TOL_AU = 0.002, STARTUP_MAX_PX = 2;
  function fromStartup(key, t, vs) {
    return key !== vs.selectedFlightKey && !vs.layers.flightPaths && !worked.has(key)
      && (getRaw(key).files || {}).path && startupCovers(t) && cam.pxPerAU * STARTUP_TOL_AU <= STARTUP_MAX_PX;
  }

  // v2 (P3.1): planet-system data requests, same dedupe and retry as paths:
  // {key, part:'sys', primary} | {key, part:'orbit', primary, years}. The
  // caller decides they're still missing (system.js systemNeeds), so a
  // request is only held back while it's younger than NEED_RETRY_MS.
  const partFns = new Set();
  const askedParts = new Map(); // request id -> ms of the last request
  let partsNow = new Map();
  // v2 (engine 0.35.0): asteroids and comets only around their missions
  // (the engine's 'hidden'); dwarf planets at any date once asked for (the
  // small-bodies layer, or followed), else around their missions too.
  function smallBodyDrawn(key, body, t, vs) {
    const tier = smallBodyTier(key, t);
    // Its positions come with its missions' path files: ask for those when the
    // body itself is asked for (the small-bodies layer, or followed).
    if (tier === 'hidden' && (vs.lockedBodyName === body.name || (vs.layers && vs.layers.smallBodies))) {
      for (const f of body.targetOfFlights || []) if (hasFlight(f) && pathPending(getRaw(f)) && pendingMayBeVisible(f, t)) need(f);
    }
    if (tier !== 'hidden' && tier !== 'general') return true;
    if (!isDwarfPlanet(key) || !(vs.lockedBodyName === body.name || (vs.layers && vs.layers.smallBodies))) return false;
    if (tier === 'hidden' && dwarfFixesMissing()) needPart({ key: '', part: 'dwarfs' });
    return tier === 'general';
  }
  function needPart(req) {
    const id = [req.key, req.part, req.primary, (req.years || []).join(',')].join('|');
    partsNow.set(id, req);
  }
  function flushParts() {
    const now = performance.now(), out = [];
    for (const [id, req] of partsNow) {
      const t = askedParts.get(id);
      if (t !== undefined && now - t < NEED_RETRY_MS) continue;
      askedParts.set(id, now); out.push(req);
    }
    partsNow = new Map();
    if (out.length) for (const fn of partFns) fn(out);
  }

  // v2 (P3.1): desktop hover (v1 handleHover + the path glow in frame()):
  // the nearest pick() hit under a mouse, drawn with a glow; no state change.
  let hoverXY = null;   // last mouse position, CSS px (null: off the canvas)
  let hovered = null;   // {kind, key, via} of the last frame's nearest hit
  const hoverFns = new Set();

  // ---- sphere renderer, lazy (v1 8597-8925 in ./sphere.js)
  let sphereGL = null, sphereLoading = false;
  function wantSphere() {
    if (sphereGL || sphereLoading) return;
    sphereLoading = true;
    import('./sphere.js').then((m) => {
      sphereGL = m.createSphereGL({
        textureSrc: assets.textureSrc || (() => null),
        onTextureReady: () => requestRedraw(),
      });
      requestRedraw();
    }).catch((err) => console.warn('sphere renderer failed to load:', err));
  }

  // ---- the planet and heliosphere views, lazy: their code loads when one is
  // first opened. Until it is here the frame says so; a failed load (offline)
  // is asked for again after NEED_RETRY_MS, while the view stays open.
  // Some browsers remember a failed import() by its address, so a retry adds ?n.
  const VIEWS = { system: (q) => import('./system.js' + q), helio: (q) => import('./helio.js' + q) };
  const views = {}, viewAsked = {}, viewTries = {};
  function wantView(name) {
    if (views[name]) return views[name];
    if (!viewAsked[name]) {
      viewAsked[name] = true;
      const n = viewTries[name] = (viewTries[name] || 0) + 1;
      VIEWS[name](n > 1 ? '?' + n : '').then((m) => { views[name] = m; requestRedraw(); }).catch((err) => {
        console.warn(`${name} view failed to load:`, err);
        setTimeout(() => { viewAsked[name] = false; requestRedraw(); }, NEED_RETRY_MS);
      });
    }
    return null;
  }
  function drawViewLoading() {
    ctx.save();
    ctx.fillStyle = 'rgba(200, 210, 230, 0.75)';
    ctx.font = '13px system-ui, sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('Loading view\u2026', cam.centerX(), cam.centerY());
    ctx.restore();
  }

  // ---- camera follow target: cam.target (frameBody/frameFlight), else the
  // store's lockedBody, else the selected flight's craft (v1: selecting a
  // flight locked the camera onto the spacecraft, raw.name).
  function followTarget(vs) {
    if (cam.target) return cam.target;
    if (vs.lockedBodyName) return { body: vs.lockedBodyName };
    if (vs.selectedFlightKey) return { flight: vs.selectedFlightKey };
    return null;
  }

  // ---- Pass 1: compute world positions for every body, BEFORE any
  // screen projection. This has to happen first so that, if a body is
  // locked, we know its world position in time to correct the camera
  // pan (camX/camY) before worldToScreen is called for anything --
  // otherwise the locked body would lag one frame behind the camera
  // correction, producing a visible jitter.
  function computeWorld(daysSinceEpoch, vs) {
    const worldStates = { Sol: { pos: [0, 0, 0], vel: [0, 0, 0], r: 0, e: 0, i: 0, a: 0 } };
    let earthState = null;
    let marsState = null;
    PLANET_ORDER.forEach((name) => {
      const state = computeStateVector(PLANET_ELEMENTS[name], daysSinceEpoch);
      worldStates[name] = state;
      if (name === "Earth") earthState = state;
      if (name === "Mars") marsState = state;
    });

    // Generic helper: given a satellite's elements/meta and its primary's
    // current state, compute the satellite's absolute position/velocity
    // (primary's state + satellite's own offset) and package everything
    // the body-record and the locked panel need, including which GM to
    // use for that satellite's own orbital-period readout (its primary's,
    // or -- for the Moon specifically -- the combined Earth+Moon value,
    // since the Moon's mass is non-negligible relative to Earth's).
    function buildSatelliteAbs(elements, primaryState, primaryGmKm3Day2) {
      const sat = computeSatelliteOffset(elements, daysSinceEpoch);
      const pos = [
        primaryState.pos[0] + sat.posAU[0],
        primaryState.pos[1] + sat.posAU[1],
        primaryState.pos[2] + sat.posAU[2]
      ];
      const vel = [
        primaryState.vel[0] + sat.velAU[0],
        primaryState.vel[1] + sat.velAU[1],
        primaryState.vel[2] + sat.velAU[2]
      ];
      return { pos, vel, sat, primaryGmKm3Day2 };
    }

    let moonAbs = null;
    if (earthState) {
      moonAbs = buildSatelliteAbs(MOON_ELEMENTS, earthState, GM_EARTH_MOON_KM3_DAY2);
      worldStates.Moon = { pos: moonAbs.pos, vel: moonAbs.vel };
    }
    let phobosAbs = null, deimosAbs = null;
    if (marsState) {
      phobosAbs = buildSatelliteAbs(PHOBOS_ELEMENTS, marsState, GM_MARS_KM3_DAY2);
      deimosAbs = buildSatelliteAbs(DEIMOS_ELEMENTS, marsState, GM_MARS_KM3_DAY2);
      worldStates.Phobos = { pos: phobosAbs.pos, vel: phobosAbs.vel };
      worldStates.Deimos = { pos: deimosAbs.pos, vel: deimosAbs.vel };
    }

    // Charon: only worth computing while Pluto itself is in play (small
    // bodies are hidden by default -- see isSmallBodyVisible), same gating
    // the outer moons get implicitly via their planet always being present.
    // Also computed when CHARON ITSELF is directly locked (the "|| isSatel-
    // liteVisible" clause) -- isSmallBodyVisible("pluto", ...) only ever
    // checks whether PLUTO's own name is locked, so clicking Charon's own
    // nested legend row (a completely normal action, lockBody("Charon",
    // ...)) used to leave charonAbs uncomputed, silently dropping Charon
    // out of renderedBodies entirely and leaving the locked panel showing
    // Pluto's stale content from before the click (formatLockedPanelContent
    // never got called again for a body drawLockedPanelConnector's `b`
    // lookup couldn't find) -- a real, pre-existing bug found while
    // verifying v1's Dimorphos hit the identical failure mode. (v2 doesn't
    // draw Dimorphos: 1.2 km from Didymos, always under a pixel.)
    let charonAbs = null, plutoState = null;
    if (isSmallBodyVisible("pluto", daysSinceEpoch, vs) || isSatelliteVisible("Pluto and Charon", "Charon", vs)) {
      plutoState = computeSmallBodyState(SMALL_BODIES.pluto.elements, daysSinceEpoch);
      charonAbs = buildSatelliteAbs(CHARON_ELEMENTS, plutoState, GM_PLUTO_CHARON_KM3_DAY2);
      worldStates.Charon = { pos: charonAbs.pos, vel: charonAbs.vel };
    }

    // Outer moons: compute absolute states for all 16 bodies, keyed by name.
    const outerMoonAbs = {};
    PLANET_ORDER.forEach((planetName) => {
      if (!OUTER_MOONS[planetName]) return;
      const planetState  = worldStates[planetName];
      const gmKm3Day2    = OUTER_PLANET_GM_DAY2[planetName];
      OUTER_MOONS[planetName].forEach((moon) => {
        const abs = buildSatelliteAbs(moon.elements, planetState, gmKm3Day2);
        outerMoonAbs[moon.name] = { abs, primaryName: planetName, meta: moon.meta };
        worldStates[moon.name]  = { pos: abs.pos, vel: abs.vel };
      });
    });

    return { worldStates, earthState, marsState, moonAbs, phobosAbs, deimosAbs, charonAbs, plutoState,
             outerMoonAbs };
  }

  // ---- Spacecraft position: v1 registered the selected craft in
  // worldStates so the camera-follow code could track it like any planet.
  // Pre-launch → spacecraft is still at the launch planet.
  // In-transit → propagated from Lambert-derived Keplerian elements.
  // Post-arrival → spacecraft is at the destination planet.
  // v2: a function of the key (any followed flight), null while the path
  // isn't loaded (the key is requested instead).
  function craftPos(key, daysSinceEpoch, worldStates) {
    const sfRaw = getRaw(key);
    if (!sfRaw) return null;
    if (pathPending(sfRaw)) { need(key); return null; }
    const { launchDays, arrivalDays } = getFlightDates(key);
    let scPos;
    if (isMultiLeg(sfRaw)) {
      if (daysSinceEpoch < launchDays) {
        const firstLambert = sfRaw.legs.find(l => l.type === 'lambert');
        scPos = getBodyPositionAtDays(firstLambert.fromBody, daysSinceEpoch);
      } else if (daysSinceEpoch > arrivalDays) {
        const lambertLegs = sfRaw.legs.filter(l => l.type === 'lambert');
        scPos = getBodyPositionAtDays(lambertLegs[lambertLegs.length - 1].toBody, daysSinceEpoch);
      } else {
        scPos = computeMultiLegPosition(key, daysSinceEpoch);
      }
    } else {
      if (daysSinceEpoch < launchDays) {
        scPos = worldStates[sfRaw.launchBody].pos;
      } else if (daysSinceEpoch > arrivalDays) {
        scPos = worldStates[sfRaw.destinationBody].pos;
      } else {
        scPos = computeFlightPosition(getSolvedFlight(key), daysSinceEpoch);
      }
    }
    return scPos || null;
  }

  // v2: world position of a follow target. v1 looked the name up in
  // worldStates (planets, moons, the selected craft); small bodies are
  // added here so frameBody('Ceres') works too.
  function targetPos(target, daysSinceEpoch, worldStates) {
    if (target.flight) return craftPos(target.flight, daysSinceEpoch, worldStates);
    const ws = worldStates[target.body];
    if (ws) return ws.pos;
    const sb = Object.values(SMALL_BODIES).find((b) => b.name === target.body);
    if (sb) return computeSmallBodyState(sb.elements, daysSinceEpoch).pos;
    return null;
  }

  // ---- Camera follow: if a body is locked, force camX/camY so that
  // body's projected position lands at the viewport center every frame,
  // while still respecting the user's current yaw/pitch/zoom -- i.e.
  // rotate and zoom keep working around the followed body, only manual
  // panning is superseded. Skipped entirely in free-camera ("hold frame")
  // mode -- see freeCameraMode's own comment (camera.js `hold`).
  function applyFollow(W, daysSinceEpoch, vs) {
    if (cam.hold) return;
    const target = followTarget(vs);
    if (!target) return;
    const lockedPos = targetPos(target, daysSinceEpoch, W.worldStates);
    if (!lockedPos) return;
    const [rx, ry] = cam.rotateWorld(lockedPos[0], lockedPos[1], lockedPos[2] || 0);
    // We want: viewW/2 + camX + rx*pxPerAU == viewW/2  =>  camX = -rx*pxPerAU
    // (worldToScreen computes cx + rx*pxPerAU where cx = viewW/2 + camX)
    cam.camX = -rx * cam.pxPerAU;
    cam.camY = ry * cam.pxPerAU;
  }

  // ---- Orbit paths (drawn first, beneath bodies)
  function drawOrbitsPass(W, daysSinceEpoch, vs) {
    const { worldStates, earthState, marsState, plutoState, didymosState } = W;
    ctx.lineWidth = 1;
    // v2 (P4a): the 'orbits' layer toggle hides the planets' ellipses.
    if (vs.layers.orbits) PLANET_ORDER.forEach((name) => {
      ctx.strokeStyle = hexWithAlpha(PLANET_META[name].color, 0.28);
      const pts = drawOrbitEllipse(PLANET_ELEMENTS[name], daysSinceEpoch);
      renderedPaths.push({ name, color: PLANET_META[name].color, segments: [pts] });
    });
    if (earthState && isSatelliteVisible("Earth", "Moon", vs)) {
      ctx.strokeStyle = hexWithAlpha(MOON_META.color, 0.35);
      const pts = drawOrbitEllipseAroundPoint(MOON_ELEMENTS, daysSinceEpoch, earthState.pos);
      renderedPaths.push({ name: "Moon", color: MOON_META.color, segments: [pts] });
    }
    if (marsState) {
      if (isSatelliteVisible("Mars", "Phobos", vs)) {
        ctx.strokeStyle = hexWithAlpha(PHOBOS_META.color, 0.35);
        const pts = drawOrbitEllipseAroundPoint(PHOBOS_ELEMENTS, daysSinceEpoch, marsState.pos);
        renderedPaths.push({ name: "Phobos", color: PHOBOS_META.color, segments: [pts] });
      }
      if (isSatelliteVisible("Mars", "Deimos", vs)) {
        ctx.strokeStyle = hexWithAlpha(DEIMOS_META.color, 0.35);
        const pts = drawOrbitEllipseAroundPoint(DEIMOS_ELEMENTS, daysSinceEpoch, marsState.pos);
        renderedPaths.push({ name: "Deimos", color: DEIMOS_META.color, segments: [pts] });
      }
    }
    PLANET_ORDER.forEach((planetName) => {
      if (!OUTER_MOONS[planetName]) return;
      const pPos = worldStates[planetName].pos;
      OUTER_MOONS[planetName].forEach((moon) => {
        if (!isSatelliteVisible(planetName, moon.name, vs)) return;
        ctx.strokeStyle = hexWithAlpha(moon.meta.color, 0.35);
        const pts = drawOrbitEllipseAroundPoint(moon.elements, daysSinceEpoch, pPos);
        renderedPaths.push({ name: moon.name, color: moon.meta.color, segments: [pts] });
      });
    });
    if (plutoState && isSatelliteVisible("Pluto and Charon", "Charon", vs)) {
      ctx.strokeStyle = hexWithAlpha(CHARON_META.color, 0.35);
      const pts = drawOrbitEllipseAroundPoint(CHARON_ELEMENTS, daysSinceEpoch, plutoState.pos);
      renderedPaths.push({ name: "Charon", color: CHARON_META.color, segments: [pts] });
    }

    // Small body orbit ellipses: narrower than the body's own dot
    // visibility (see isSmallBodyOrbitVisible) -- only clicking the body
    // directly, or clicking/selecting a mission that targets it, reveals
    // its path; merely being in the widened in-transit window (which
    // shows the dot) is not enough on its own.
    Object.entries(SMALL_BODIES).forEach(([key, body]) => {
      if (!isSmallBodyOrbitVisible(key, vs)) return;
      if (!missionKeepsSmallBody(key, body, vs)) return; // v2: mission mode
      if (!smallBodyDrawn(key, body, daysSinceEpoch, vs)) return;
      ctx.strokeStyle = hexWithAlpha(body.meta.color, 0.35);
      // Long-period/near-parabolic comets (crossingWindowDays set) have no
      // meaningful "whole orbit" to draw -- just the arc through their
      // real crossing, sampled by time rather than swept by true anomaly.
      const pts = body.crossingWindowDays != null
        ? drawSmallBodyArcByTime(body.elements, body.elements.epochDays - body.crossingWindowDays, body.elements.epochDays + body.crossingWindowDays)
        : drawSmallBodyOrbitEllipse(smallBodyOrbitElements(key, daysSinceEpoch)); // v2: through its fixes (engine 0.16.0)
      renderedPaths.push({ name: body.name, color: body.meta.color, segments: [pts] });
    });
  }

  // v2: where the orbits of a craft's Sun-centred path begin (pathcache.js),
  // from its path sampled once; kept until its data changes. Time bound to a
  // body isn't drawn here (boundBodyAt), so it breaks the path. Until the
  // coasts are worked out: one orbit.
  const sunOrbits = new Map(); // key -> {v, starts}
  const SUN_STEP_DAYS = 2; // under 9 deg of Parker's fastest orbit at perihelion
  function sunOrbitStarts(key) {
    const v = getVersion(key);
    const hit = sunOrbits.get(key);
    if (hit && hit.v === v) return hit.starts;
    if (!coastsReady(key)) return [];
    const { launchDays, arrivalDays } = getFlightDates(key);
    const samples = [];
    for (let t = launchDays; t <= arrivalDays; t += SUN_STEP_DAYS) {
      const p = boundBodyAt(key, t) ? null : flightPositionAt(key, t);
      samples.push(p ? [t, p[0], p[1], p[2]] : null);
    }
    const starts = orbitStarts(samples);
    sunOrbits.set(key, { v, starts });
    return starts;
  }

  // v2: is the path at t a calculated one (drawn dashed)?
  function estimatedAt(key, t) {
    const raw = getRaw(key);
    if (!isMultiLeg(raw)) return !!raw.estimate;
    return isSilentAt(key, t) || getLegBoundaries(key).some((b) => raw.legs[b.index].estimate && t >= b.dDays && t <= b.aDays);
  }

  // v2: the selected craft's path in the given windows (pathcache.js
  // orbitWindows), each in its strength: the colour mixed with the sky's rather
  // than see-through (onSky), so loops that lie on each other don't add up.
  function drawSelectedWindows(key, windows) {
    const raw = getRaw(key), color = flightColor(key), segments = [];
    for (const [from, to, level] of windows) {
      ctx.strokeStyle = onSky(color, ORBIT_ALPHA[level]);
      ctx.lineWidth = ORBIT_WIDTH[level];
      if (isMultiLeg(raw)) {
        const drawn = drawMultiLegArcs(key, { windowStart: from, windowEnd: to, fade: false, coast: false });
        drawn.push(...drawStays(ctx, cam.worldToScreen, key, from, to, (c) => { ctx.strokeStyle = onSky(c, ORBIT_ALPHA[level]); ctx.lineWidth = ORBIT_WIDTH[level] + 0.6; }));
        drawn.forEach((pts) => { pts.level = level; segments.push(pts); });
        continue;
      }
      const flight = getSolvedFlight(key);
      const ws = Math.max(flight.launchDays, from), we = Math.min(flight.arrivalDays, to);
      if (!(we > ws)) continue;
      const estimate = !!raw.estimate; // whole arc is a projection (see ESTIMATE_DASH)
      if (estimate) ctx.setLineDash(ESTIMATE_DASH);
      // v2: cut at the planned spans' edges (planned.js); a calculated arc keeps its dash.
      (estimate ? [[ws, we, false]] : splitByPlanned(key, ws, we)).forEach(([a, b, planned]) => {
        const pts = strokePlanned(ctx, planned, () => drawFlightArc(flight, a, b));
        if (!pts) return;
        if (planned) pts.planned = true;
        if (estimate) pts.estimate = true;
        pts.level = level;
        segments.push(pts);
      });
      if (estimate) ctx.setLineDash([]);
    }
    return segments;
  }

  function drawSelectedPath(key, t, only) {
    let starts = sunOrbitStarts(key);
    // The calculated lap after the data (drawCoastLap) is part of the orbit the
    // data ends on, until it has gone once round: then it is an orbit itself.
    const coast = coastAfterPath(key);
    const lapped = !!coast && t - coast.tStart >= coast.period;
    if (lapped) starts = starts.filter((s) => s < coast.tStart).concat(coast.tStart);
    const lap = () => {
      if (!coast) return [];
      ctx.strokeStyle = onSky(flightColor(key), ORBIT_ALPHA[0]);
      ctx.lineWidth = ORBIT_WIDTH[0];
      const pts = drawCoastLap(key, { alpha: 1 });
      if (pts) pts.level = 0;
      return pts ? [pts] : [];
    };
    if (only) {
      // v1's "Current orbit only": one loop of the orbit the craft is on now,
      // from its elements. Where there is none (before launch, after the end,
      // at a planet, past the data), the current orbit of the path itself.
      const info = coastsReady(key) && !boundBodyAt(key, t) && getCurrentOrbitElements(key, t);
      if (info) {
        ctx.strokeStyle = flightColor(key);
        ctx.lineWidth = ORBIT_WIDTH[0];
        const estimate = estimatedAt(key, t);
        if (estimate) ctx.setLineDash(ESTIMATE_DASH);
        const pts = strokePlanned(ctx, !estimate && isPlannedAt(key, t),
          () => drawCurrentOrbitEllipse(info.elements, info.centerAU, info.gmAU3Day2, t));
        ctx.setLineDash([]);
        if (pts) {
          if (estimate) pts.estimate = true;
          pts.level = 0;
          return [pts];
        }
      }
    }
    return drawSelectedWindows(key, orbitWindows(starts, t, only)).concat(lap());
  }

  // Flight trajectory arcs: shown only while the flight is selected or
  // genuinely in transit (see isFlightVisible) -- not as a permanent
  // historical record, since at any meaningful scale (dozens, hundreds,
  // eventually thousands of flights as logistics/terraforming expands
  // this) drawing every arc unconditionally would make the view
  // unreadable. A completed flight's path disappears once you move on,
  // the same way a moon's orbit disappears once you stop focusing on
  // its planet.
  //
  // An unselected flight (visible only because it's genuinely in transit
  // right now) draws just a rolling +/-TRAJECTORY_WINDOW_DAYS window
  // around the current date, thinner and dimmer than a selected one --
  // full multi-year paths for every simultaneously-in-transit mission
  // (BepiColombo, Lucy, PSP...) turned the view into unreadable clutter.
  // Clicking a flight is the deliberate "show me the whole thing"
  // action: it draws every leg in full, at full weight/opacity, so the
  // one you actually care about reads clearly against the muted rest.
  function drawFlightsPass(daysSinceEpoch, vs) {
    const selectedFlightKey = vs.selectedFlightKey;
    listFlights().forEach((key) => {
      const selected = selectedFlightKey === key;
      // v2 (user, 2026-12-29): only the selected craft's path, unless the
      // Display menu asks for all of them.
      if (!selected && !vs.layers.flightPaths) return;
      if (!isFlightVisible(key, daysSinceEpoch, vs)) return;
      // v2: path not loaded yet: nothing to draw; ask for it.
      if (pathPending(getRaw(key))) { need(key); return; }
      if (!mayWork(key, vs)) return;
      // v2: mission mode draws every other flight dimmed (ux-plan 3.2).
      const dim = vs.mission && !selected ? MISSION_DIM : 1;
      ctx.strokeStyle = flightColor(key);
      ctx.lineWidth = selected ? 1.6 : 0.9;
      let segments;
      if (selected) {
        segments = drawSelectedPath(key, daysSinceEpoch, vs.layers.currentOrbitOnly);
      } else if (isMultiLeg(getRaw(key))) {
        segments = drawMultiLegArcs(key, {
          windowStart: daysSinceEpoch - TRAJECTORY_WINDOW_DAYS,
          windowEnd: daysSinceEpoch + TRAJECTORY_WINDOW_DAYS,
          alphaScale: 0.55 * dim,
        });
        segments.push(...drawStays(ctx, cam.worldToScreen, key, daysSinceEpoch - TRAJECTORY_WINDOW_DAYS, daysSinceEpoch + TRAJECTORY_WINDOW_DAYS,
          (c) => { ctx.strokeStyle = c; ctx.globalAlpha = 0.55 * dim; }));
      } else {
        const flight = getSolvedFlight(key);
        const estimate = !!getRaw(key).estimate; // whole arc is a projection (see ESTIMATE_DASH)
        if (estimate) ctx.setLineDash(ESTIMATE_DASH);
        const ws = Math.max(flight.launchDays, daysSinceEpoch - TRAJECTORY_WINDOW_DAYS);
        const we = Math.min(flight.arrivalDays, daysSinceEpoch + TRAJECTORY_WINDOW_DAYS);
        ctx.globalAlpha = 0.55 * dim;
        // v2: cut at the planned spans' edges (planned.js); a calculated
        // arc keeps its dash.
        segments = (estimate ? [[ws, we, false]] : splitByPlanned(key, ws, we)).map(([a, b, planned]) => {
          const pts = strokePlanned(ctx, planned, () => drawFlightArc(flight, a, b));
          if (pts && planned) pts.planned = true;
          return pts;
        });
        ctx.globalAlpha = 1;
        if (estimate) {
          ctx.setLineDash([]);
          segments.forEach((pts) => { if (pts) pts.estimate = true; });
        }
      }
      renderedPaths.push({ name: getRaw(key).name, flightKey: key, color: flightColor(key), segments: segments || [] });
    });
  }

  // ---- Pass 2: project everything to screen space now that the camera
  // (including any follow-correction above) is finalized for this frame.
  function collectBodies(W, daysSinceEpoch, vs) {
    const { worldStates, moonAbs, phobosAbs, deimosAbs, charonAbs, outerMoonAbs } = W;
    const worldToScreen = cam.worldToScreen;
    const selectedFlightKey = vs.selectedFlightKey;
    const bodies = [];

    const [sunSx, sunSy, sunRz] = worldToScreen(0, 0, 0);
    bodies.push({
      name: "Sol", sx: sunSx, sy: sunSy, rz: sunRz,
      screenR: bodyScreenRadius(SUN_RADIUS_KM, true),
      color: SUN_COLOR, isSun: true, primary: null,
      pos: [0, 0, 0], vel: [0, 0, 0], r: 0, e: 0, i: 0, a: 0
    });

    PLANET_ORDER.forEach((name) => {
      const state = worldStates[name];
      const [sx, sy, rz] = worldToScreen(state.pos[0], state.pos[1], state.pos[2]);
      const meta = PLANET_META[name];
      bodies.push({
        name, sx, sy, rz,
        screenR: bodyScreenRadius(meta.radiusKm, false),
        color: meta.color, isSun: false, primary: "Sol",
        pos: state.pos, vel: state.vel, r: state.r, e: state.e, i: state.i, a: state.a,
        radiusKm: meta.radiusKm // every planet is spherical enough that dimensionsKm never applies here
      });
    });

    // Shared body-record construction for any satellite, given its
    // pre-computed absolute state (from buildSatelliteAbs above) and meta.
    function pushSatelliteBody(name, abs, primaryName, meta) {
      const [sx, sy, rz] = worldToScreen(abs.pos[0], abs.pos[1], abs.pos[2]);
      bodies.push({
        name, sx, sy, rz,
        screenR: bodyScreenRadius(meta.radiusKm, false),
        color: meta.color, isSun: false, primary: primaryName,
        pos: abs.pos, vel: abs.vel,
        r: abs.sat.rKm / AU_KM, e: abs.sat.e, i: abs.sat.i, a: abs.sat.a / AU_KM,
        rKmFromPrimary: abs.sat.rKm,
        primaryGmKm3Day2: abs.primaryGmKm3Day2,
        radiusKm: meta.radiusKm, dimensionsKm: meta.dimensionsKm, shapeNote: meta.shapeNote,
        // Tidally locked: lets the sphere renderer orient its surface map.
        axes: lockedMoonAxes(abs.sat.posAU, abs.sat.velAU)
      });
    }

    if (moonAbs && isSatelliteVisible("Earth", "Moon", vs)) pushSatelliteBody("Moon", moonAbs, "Earth", MOON_META);
    if (phobosAbs && isSatelliteVisible("Mars", "Phobos", vs)) pushSatelliteBody("Phobos", phobosAbs, "Mars", PHOBOS_META);
    if (deimosAbs && isSatelliteVisible("Mars", "Deimos", vs)) pushSatelliteBody("Deimos", deimosAbs, "Mars", DEIMOS_META);
    Object.entries(outerMoonAbs).forEach(([moonName, { abs, primaryName, meta }]) => {
      if (isSatelliteVisible(primaryName, moonName, vs)) pushSatelliteBody(moonName, abs, primaryName, meta);
    });
    if (charonAbs && isSatelliteVisible("Pluto and Charon", "Charon", vs)) {
      pushSatelliteBody("Charon", charonAbs, "Pluto and Charon", CHARON_META);
    }

    // Asteroids/comets: hidden by default (see isSmallBodyVisible) --
    // heliocentric like a planet, so the body record shape matches a
    // planet's exactly (primary: "Sol"), which is what lets the locked
    // panel's existing generic-heliocentric-body branch render one with
    // no new panel code.
    Object.entries(SMALL_BODIES).forEach(([key, body]) => {
      if (!isSmallBodyVisible(key, daysSinceEpoch, vs)) return;
      if (!missionKeepsSmallBody(key, body, vs)) return; // v2: mission mode
      if (!smallBodyDrawn(key, body, daysSinceEpoch, vs)) return;
      const state = computeSmallBodyState(body.elements, daysSinceEpoch);
      const [sx, sy, rz] = worldToScreen(state.pos[0], state.pos[1], state.pos[2]);
      bodies.push({
        name: body.name, sx, sy, rz,
        screenR: bodyScreenRadius(body.meta.radiusKm, false),
        color: body.meta.color, isSun: false, primary: "Sol", smallBodyKey: key, // v2: smallBodyKey for labels
        pos: state.pos, vel: state.vel, r: state.r, e: state.e, i: state.i, a: state.a,
        radiusKm: body.meta.radiusKm, dimensionsKm: body.meta.dimensionsKm, shapeNote: body.meta.shapeNote
      });
    });

    // Spacecraft markers: only exist (are drawn, clickable, hoverable)
    // while the simulated date falls within the flight's actual transit
    // window -- this is a stricter check than isFlightVisible, which also
    // allows showing a SELECTED flight's planned path before launch (for
    // logistics/planning purposes). A marker, unlike the path itself,
    // represents a physical spacecraft; showing one sitting on a future
    // path before launch, or frozen after arrival, would misrepresent
    // what's actually happening rather than just omitting something.
    function pushStartupMarker(key, raw) {
      const p = startupPos(key, daysSinceEpoch);
      if (!p) return;
      const [sx, sy, rz] = worldToScreen(p[0], p[1], p[2]), r = Math.hypot(...p);
      bodies.push({
        name: raw.name, flightKey: key, sx, sy, rz, provisional: true,
        screenR: 3, color: flightColor(key), isSun: false, isFlight: true, primary: null,
        pos: p, vel: [0, 0, 0], r, e: 0, i: 0, a: r
      });
    }
    listFlights().forEach((key) => {
      const { launchDays, arrivalDays } = getFlightDates(key);
      if (daysSinceEpoch < launchDays || daysSinceEpoch > arrivalDays) return;
      const raw = getRaw(key);
      // v2: no legs yet: request the path, and draw the marker from the
      // startup file when it covers the date (data/startup.js).
      const startup = fromStartup(key, daysSinceEpoch, vs), pending = pathPending(raw);
      if (startup || pending || !mayWork(key, vs)) {
        if (pending && !startup && isFlightVisible(key, daysSinceEpoch, vs)) need(key);
        if (isFlightVisible(key, daysSinceEpoch, vs)) pushStartupMarker(key, raw);
        return;
      }
      // Bound to a body: no marker in this view (boundBodyAt). A selected
      // flight gets an undrawn "ghost" at the body so its info panel's
      // connector still has somewhere to point.
      const boundTo = boundBodyAt(key, daysSinceEpoch);
      if (boundTo) {
        if (key !== selectedFlightKey) return;
        const anchorPos = getBodyPositionAtDays(boundTo, daysSinceEpoch);
        const [sx, sy, rz] = worldToScreen(anchorPos[0], anchorPos[1], anchorPos[2]);
        bodies.push({
          name: raw.name, flightKey: key, sx, sy, rz, ghost: true,
          screenR: 3, color: flightColor(key), isSun: false, isFlight: true, primary: null,
          pos: anchorPos, vel: [0, 0, 0], r: Math.hypot(...anchorPos), e: 0, i: 0, a: Math.hypot(...anchorPos)
        });
        return;
      }
      let pos, e, i, a;
      if (isMultiLeg(raw)) {
        pos = computeMultiLegPosition(key, daysSinceEpoch);
        // v2: no position: after last contact, or this stretch is still being
        // worked out (data/pathsolver.js): the startup file's marker until then.
        if (!pos) { if (!coastsReady(key, daysSinceEpoch, daysSinceEpoch)) pushStartupMarker(key, raw); return; }
        e = 0; i = 0; a = Math.hypot(...pos); // display fields only; orbital elements not meaningful across legs
      } else {
        const flight = getSolvedFlight(key);
        pos = computeFlightPosition(flight, daysSinceEpoch);
        e = flight.elements.e; i = flight.elements.i; a = flight.elements.a;
      }
      const [sx, sy, rz] = worldToScreen(pos[0], pos[1], pos[2]);
      bodies.push({
        name: raw.name, flightKey: key, sx, sy, rz,
        screenR: 3, color: flightColor(key), isSun: false, isFlight: true, primary: null,
        pos, vel: [0, 0, 0], r: Math.hypot(...pos), e, i, a
      });
    });

    // When the selected flight is outside its transit window (before launch
    // or after arrival), push a virtual marker at the anchor planet so the
    // locked panel connector has a body to attach to and can display mission
    // data via formatLockedPanelContent. The in-transit case is already
    // handled by the FLIGHTS_ORDER forEach above.
    if (selectedFlightKey && !pathPending(getRaw(selectedFlightKey))) {
      const { launchDays, arrivalDays } = getFlightDates(selectedFlightKey);
      if (daysSinceEpoch < launchDays || daysSinceEpoch > arrivalDays) {
        const sfRaw = getRaw(selectedFlightKey);
        let anchorPos, e, i, a;
        if (isMultiLeg(sfRaw)) {
          const lambertLegs = sfRaw.legs.filter(l => l.type === 'lambert');
          const anchorBodyKey = daysSinceEpoch < launchDays
            ? lambertLegs[0].fromBody
            : lambertLegs[lambertLegs.length - 1].toBody;
          anchorPos = getBodyPositionAtDays(anchorBodyKey, daysSinceEpoch);
          e = 0; i = 0; a = Math.hypot(...anchorPos);
        } else {
          const sf = getSolvedFlight(selectedFlightKey);
          const anchorName = daysSinceEpoch < launchDays ? sfRaw.launchBody : sfRaw.destinationBody;
          anchorPos = worldStates[anchorName].pos;
          e = sf.elements.e; i = sf.elements.i; a = sf.elements.a;
        }
        const [sx, sy, rz] = worldToScreen(anchorPos[0], anchorPos[1], anchorPos[2]);
        // Undrawn (ghost): before launch and after arrival the craft is at
        // a body, so this view doesn't show it (see boundBodyAt).
        bodies.push({
          name: sfRaw.name, flightKey: selectedFlightKey, sx, sy, rz, ghost: true,
          screenR: 3, color: flightColor(selectedFlightKey), isSun: false, isFlight: true, primary: null,
          pos: anchorPos, vel: [0, 0, 0], r: Math.hypot(...anchorPos), e, i, a
        });
      }
    }

    // Depth ordering: farthest (largest rz) first, nearest last, on top.
    // See rotateWorld for which way rz points.
    bodies.sort((a, b) => b.rz - a.rz);
    return bodies;
  }

  function drawBodiesPass(bodies, daysSinceEpoch, sphereDaysPerFrame, vsNow) {
    const viewRows = cam.viewBasisRows();
    const tNow = daysSinceEpoch;
    bodies.forEach((b) => {
      // Direction from this body toward Sol (Sol sits at the world
      // origin, so this is simply -pos, normalized), rotated through the
      // same yaw/pitch transform as everything else so the lit side
      // tracks both the body's real position relative to the Sun and the
      // current camera angle. Bodies essentially at the origin (Sol
      // itself) skip this -- drawBody special-cases isSun anyway.
      let light = [0, 0, 1]; // [screen x, screen y, toward the viewer]; the default is only for the Sun
      const distFromSol = Math.hypot(b.pos[0], b.pos[1], b.pos[2]);
      if (distFromSol > 1e-9) {
        const [rx, ry, rz] = cam.rotateWorld(-b.pos[0] / distFromSol, -b.pos[1] / distFromSol, -b.pos[2] / distFromSol);
        light = [rx, -ry, -rz]; // screen y is flipped (worldToScreen); depth grows away from the viewer
      }
      // Lit sphere for planets, moons and small bodies big enough to show
      // it; a planet with a known orientation also gets its map. Sol,
      // spacecraft markers and tiny dots keep the flat 2D drawing.
      if (b.ghost) { renderedBodies.push(b); return; }
      let drawn = false;
      const toSol = distFromSol > 1e-9 ? [-b.pos[0] / distFromSol, -b.pos[1] / distFromSol, -b.pos[2] / distFromSol] : null;
      // Saturn's rings: far half under the planet, near half over it.
      const ringed = b.name === "Saturn" && b.primary === "Sol" && toSol && b.screenR >= 2;
      const ringScale = ringed ? b.screenR / PLANET_META.Saturn.radiusKm : 0;
      if (ringed) drawSaturnRingsHalf(ctx, "back", b.sx, b.sy, ringScale, toSol, viewRows);
      // v2: the WebGL renderer only above sphereMinPx, loaded on first use.
      if (!b.isSun && !b.isFlight && b.screenR >= Math.max(4, sphereMinPx) && toSol) {
        if (!sphereGL) wantSphere();
        else {
          const rot = b.primary === "Sol" ? BODY_ROTATION[b.name] : null;
          const axes = rot ? iauBodyAxes(rot, tNow, sphereDaysPerFrame) : (b.axes || null);
          drawn = sphereGL.draw(ctx, { sx: b.sx, sy: b.sy, r: b.screenR, color: b.color, viewRows, cacheKey: 'helio:' + b.name,
            light: toSol, axes, textureName: axes ? b.name : null,
            flattening: rot ? rot.flattening : 0, ambient: 0.12, limb: LIMB_DARKENING[b.name] || 0,
            // The rings' shadow on the planet only once it's big enough to
            // show cleanly; at a few px it aliases into a jagged line.
            rings: ringed && b.screenR >= 30 ? bodyRingsForShader("Saturn") : null,
            scale: dpr, clip: { x0: 0, y0: 0, x1: cam.viewW, y1: cam.viewH } });
        }
      }
      // v2: mission mode dims the other craft markers.
      const dimMarker = b.isFlight && vsNow.mission && b.flightKey !== vsNow.selectedFlightKey;
      if (dimMarker) { ctx.save(); ctx.globalAlpha = MISSION_DIM; }
      if (!drawn) drawBody(b.sx, b.sy, b.screenR, b.color, b.isSun, ...light);
      else drawAtmosphere(ctx, b.name, b.sx, b.sy, b.screenR);
      if (dimMarker) ctx.restore();
      if (ringed) drawSaturnRingsHalf(ctx, "front", b.sx, b.sy, ringScale, toSol, viewRows);
      renderedBodies.push(b);
    });
  }

  // v2: canvas labels. v1 named things only in its hover tooltip, which a
  // phone doesn't have. Names go next to the Sun, planets and visible
  // moons, the selected craft and the followed body; an asteroid or comet
  // only when its orbit is shown (it's locked, or a mission to it is
  // selected), since their dots show up for a year around every targeting
  // mission and would crowd the inner system. A label that would overlap
  // one already placed, or another body's disc, is dropped (placement
  // order = priority); near the right edge it flips to the left side.
  const LABEL_FONT = '11px system-ui, sans-serif';
  function drawLabelsPass(vs) {
    if (!labels || !vs.layers.labels) return; // v2 (P4a): 'labels' layer toggle
    const prio = (b) => (b.flightKey && b.flightKey === vs.selectedFlightKey) ? 0
      : (b.name === vs.lockedBodyName) ? 1 : b.isSun ? 2 : b.primary === 'Sol' && !b.smallBodyKey ? 3
      : b.smallBodyKey ? 5 : 4;
    const items = renderedBodies.filter((b) => !b.ghost && (!b.isFlight || b.flightKey === vs.selectedFlightKey))
      .filter((b) => !b.smallBodyKey || isSmallBodyOrbitVisible(b.smallBodyKey, vs))
      .filter((b) => b.sx > -50 && b.sx < cam.viewW + 50 && b.sy > -20 && b.sy < cam.viewH + 20)
      .sort((a, b) => prio(a) - prio(b) || b.screenR - a.screenR);
    const placed = [];
    ctx.save();
    ctx.font = LABEL_FONT;
    ctx.textBaseline = 'middle';
    for (const b of items) {
      const text = b.name === 'Sol' ? 'Sun' : b.name;
      const w = ctx.measureText(text).width;
      let x = b.sx + b.screenR + 4;
      if (x + w > cam.viewW - 4) x = b.sx - b.screenR - 4 - w; // flip left at the edge
      const y = b.sy - b.screenR * 0.6 - 2;
      const box = [x - 2, y - 7, x + w + 2, y + 7];
      if (placed.some((p) => box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1])) continue;
      // Keep labels off other bodies' discs, too (a moon label over its
      // planet); the selected craft and the followed body are exempt.
      if (prio(b) >= 2 && renderedBodies.some((o) => o !== b && !o.ghost && o.screenR >= 3 &&
          o.sx + o.screenR > box[0] && o.sx - o.screenR < box[2] && o.sy + o.screenR > box[1] && o.sy - o.screenR < box[3])) continue;
      placed.push(box);
      ctx.fillStyle = b.isFlight ? b.color : 'rgba(232,237,247,0.72)';
      ctx.textAlign = 'left';
      ctx.fillText(text, x, y);
    }
    ctx.restore();
  }

  // ---- scopes (v2, P3.1). Entering a system keeps the solar camera's
  // zoom and pan untouched and saves its rotation, follow and hold; leaving
  // restores them (v1 openSystemView / closeSystemView). The rotation is
  // shared while inside, as in v1.
  let curScope = 'solar', solarSaved = null;
  let scaleOnResize = false; // default scale still owed (scope set before first resize)
  function syncScope(s) {
    const P = scopePrimary(s.scope);
    const helio = s.scope === 'heliosphere'; // v2 (F21)
    const next = P ? 'system:' + P : helio ? 'heliosphere' : 'solar';
    if (next === curScope) return P;
    if (helio) {
      if (curScope === 'solar') solarSaved = { yaw: cam.yaw, pitch: cam.pitch, hold: cam.hold, target: cam.target };
      cam.scope = 'helio';
      cam.sys.primary = null;
      // v1 openHelioView: scale 0.40 x the short side, pan (0, -20).
      cam.helio.scale = defaultHelioScale(cam.visibleW(), cam.visibleH());
      cam.helio.panX = 0; cam.helio.panY = -20; cam.helio.follow = null;
      cam.hold = false; cam.target = null;
      // Entered before the first resize (a ?scope=Heliosphere boot URL): the
      // view still has its placeholder size, so take the scale again then.
      scaleOnResize = cam.visibleW() < 100 || cam.visibleH() < 100;
    } else if (P) {
      if (curScope === 'solar') solarSaved = { yaw: cam.yaw, pitch: cam.pitch, hold: cam.hold, target: cam.target };
      cam.scope = 'system';
      cam.sys.primary = P;
      cam.sys.kmPerPx = defaultKmPerPx(P, cam.visibleW(), cam.visibleH());
      cam.sys.panX = 0; cam.sys.panY = 0;
      cam.hold = false; cam.target = null;
      scaleOnResize = cam.visibleW() < 100 || cam.visibleH() < 100;
      if (cam.pendingSys) { // v2: a boot URL's skm/spx/spy (camera.setFromURL)
        Object.assign(cam.sys, cam.pendingSys);
        cam.pendingSys = null; scaleOnResize = false;
      }
    } else {
      cam.scope = 'solar';
      cam.sys.primary = null;
      if (solarSaved) Object.assign(cam, solarSaved);
      solarSaved = null;
    }
    pendingFit = null;
    hovered = null;
    curScope = next;
    return P;
  }

  // v2 (F21): the heliosphere scope: data requests (helio tier, paths of
  // the far craft), follow of a framed craft, then v1's drawHelioFrame.
  // Its craft markers become renderedBodies, so pick() works as elsewhere.
  function renderHelio(s, vs) {
    const t = s.days;
    const view = wantView('helio');
    if (!view) { drawViewLoading(); return; }
    const needs = view.helioNeeds();
    needs.paths.forEach(need);
    needs.parts.forEach(needPart);
    const f = cam.helio.follow;
    if (f && !cam.hold) {
      let p = null;
      try { p = flightPositionAt(f, t); } catch { p = null; }
      if (p) { // keep it at the centre of the visible area
        const [x, y] = view.helioProject(cam, p);
        cam.helio.panX -= x - cam.centerX(); cam.helio.panY -= y - cam.centerY();
      }
    }
    const hits = view.drawHelioFrame(ctx, cam, t, { selectedFlightKey: vs.selectedFlightKey });
    for (const h of hits) {
      renderedBodies.push({ name: getRaw(h.key).name, flightKey: h.key, sx: h.x, sy: h.y, rz: 0, screenR: 5,
        color: flightColor(h.key), isSun: false, isFlight: true, primary: null, pos: h.pos, vel: [0, 0, 0], r: h.r });
    }
  }

  // v2: the system scope's frame: data requests, follow, then v1's
  // drawSystemFrame (./system.js). Its click targets become this frame's
  // renderedBodies, so pick() and the hover glow work the same in both.
  function renderSystem(P, s, vs) {
    const t = s.days;
    const view = wantView('system');
    if (!view) { drawViewLoading(); return; }
    const needs = view.systemNeeds(P, t, vs.selectedFlightKey);
    needs.paths.forEach(need);
    needs.parts.forEach(needPart);
    if (pendingFit && view.fitSystemFlight(cam, P, pendingFit, t)) { pendingFit = null; cam.hold = true; cam.target = null; }
    // Follow (v1 systemFollowKm): a moon or craft from frameBody/frameFlight.
    if (!cam.hold && cam.target) {
      const followKm = view.systemFollowKm(P, cam.target, t);
      if (followKm) {
        const [rx, ry] = cam.rotateWorld(followKm[0], followKm[1], followKm[2]);
        cam.sys.panX = -rx / cam.sys.kmPerPx;
        cam.sys.panY = ry / cam.sys.kmPerPx;
      }
    }
    bindFrame(ctx, cam, { days: t, selectedFlightKey: vs.selectedFlightKey });
    const out = view.drawSystemFrame(ctx, cam, {
      primary: P, t, dpr, sphereGL, wantSphere,
      launchSites: assets.launchSites || null, // v2 (P3.1c): data/catalog/launch_sites.json
      selectedFlightKey: vs.selectedFlightKey, dimOthers: vs.mission,
      // v1's panel checkboxes "Show other missions' paths" / "Current orbit
      // only", as display toggles (the shell's Display menu may set them).
      showAll: !!(s.displayOpts && s.displayOpts.svShowAll),
      // v2: the Display menu's "Current orbit only" is about the selected craft;
      // the others show their current orbit unless svFullOrbit (dev page).
      currentOrbitOnly: vs.layers.currentOrbitOnly, fullTours: !!(s.displayOpts && s.displayOpts.svFullOrbit),
      labels: labels && vs.layers.labels, // v2 (P4a)
      sunStats,
    });
    systemMarks = { flybys: out.flybys, sun: out.sun };
    renderedPaths = out.paths;
    renderedBodies = out.hits.map((h) => h.kind === 'flight'
      ? { name: getRaw(h.key) ? getRaw(h.key).name : h.key, flightKey: h.key, isFlight: true,
          sx: h.x, sy: h.y, rz: h.rz, screenR: h.bodyR, color: flightColor(h.key) }
      : h.kind === 'lpoint' // v2 (P3.1b): Sun-Earth L1/L2, picked as bodies by engine key
      ? { name: h.key, sx: h.x, sy: h.y, rz: h.rz, screenR: h.bodyR, primary: P, lpoint: true }
      : { name: h.kind === 'primary' ? systemBodyKey(h.name) : h.name, sx: h.x, sy: h.y, rz: h.rz,
          screenR: h.bodyR, primary: h.kind === 'primary' ? 'Sol' : P });
  }

  // v2 (P3.1): the hover glow. A path: v1's translucent 6 px stroke over
  // this frame's live segments (v1 frame() "hoveredPathEntry" block); a
  // body or craft: a ring just outside its disc.
  function drawHover() {
    if (!hoverXY || gestures.pointerType !== 'mouse') { setHovered(null); return; }
    const h = pick(hoverXY.x, hoverXY.y, { touch: false })[0] || null;
    setHovered(h);
    if (!h) return;
    ctx.save();
    if (h.via === 'path') {
      const liveEntry = renderedPaths.find((p) => (h.kind === 'flight' ? p.flightKey === h.key : !p.flightKey && p.name === h.key));
      if (liveEntry) {
        ctx.strokeStyle = hexWithAlpha(liveEntry.color, 0.35);
        ctx.lineWidth = 6;
        for (const seg of liveEntry.segments) {
          if (!seg) continue;
          // A calculated (dashed) path glows dashed too, so hovering doesn't
          // make an estimate look like a measured path.
          ctx.strokeStyle = hexWithAlpha(seg.color || liveEntry.color, 0.35);
          ctx.setLineDash(seg.stay ? STAY_DASH : seg.estimate ? [12, 9] : seg.planned ? PLANNED_GLOW_DASH : []);
          ctx.lineCap = seg.planned ? 'round' : 'butt'; // planned: dots, not dashes
          ctx.beginPath();
          seg.forEach(([x, y], k) => { if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); });
          ctx.stroke();
        }
      }
    } else {
      const b = renderedBodies.find((o) => !o.ghost && (h.kind === 'flight' ? o.flightKey === h.key : !o.isFlight && o.name === h.key));
      if (b) {
        ctx.strokeStyle = 'rgba(232,237,247,0.55)';
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(b.sx, b.sy, Math.max(b.screenR, 3) + 5, 0, 2 * Math.PI); ctx.stroke();
      }
      // The system view's flyby diamonds and Sun marker react to a click too.
      const m = h.kind === 'sun' ? systemMarks.sun : h.kind === 'flyby' ? systemMarks.flybys.find((f) => f.key === h.key && f.t === h.t) : null;
      if (m) {
        ctx.strokeStyle = 'rgba(232,237,247,0.55)';
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(m.x, m.y, h.kind === 'sun' ? 17 : 11, 0, 2 * Math.PI); ctx.stroke();
      }
    }
    ctx.restore();
  }
  function setHovered(h) {
    const id = (x) => (x ? x.kind + ':' + x.key + ':' + x.via : '');
    if (id(h) === id(hovered)) return;
    hovered = h ? { kind: h.kind, key: h.key, via: h.via } : null;
    for (const fn of hoverFns) fn(hovered && { ...hovered, x: hoverXY && hoverXY.x, y: hoverXY && hoverXY.y });
  }

  // ---- the frame
  function render() {
    const s = state.get();
    const daysSinceEpoch = s.days;
    // v2 (P3.1): mission mode flag for the dimming (MISSION_DIM).
    const vs = visStateFrom(s, { mission: s.mode === 'mission' });
    // Simulated days per rendered frame (v1 sphereDaysPerFrame): holds a
    // fast-spinning planet's face still (iauBodyAxes, SPIN_HOLD_DEG).
    const sphereDaysPerFrame = lastDays === null || !s.playing ? 0 : Math.abs(daysSinceEpoch - lastDays);
    lastDays = daysSinceEpoch;
    const P = syncScope(s);
    systemMarks = null;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cam.viewW, cam.viewH);
    renderedBodies = [];
    renderedPaths = [];
    turnTaken = false; waiting = false;
    bindFrame(ctx, cam, { days: daysSinceEpoch, selectedFlightKey: vs.selectedFlightKey });

    // subtle starfield (static, cheap)
    drawStars();

    // PL1: planet-fix chunks around the date (current ±365 d); the shell
    // loads them (onNeedParts, part 'planets'); analytic planets meanwhile.
    const pfMissing = E.planetFixesMissing ? E.planetFixesMissing(daysSinceEpoch) : [];
    if (pfMissing.length) needPart({ key: '', part: 'planets', years: pfMissing });

    if (P) {
      renderSystem(P, s, vs);
      drawHover();
      flushNeed();
      flushParts();
      return;
    }
    if (curScope === 'heliosphere') {
      renderHelio(s, vs);
      drawHover();
      flushNeed();
      flushParts();
      return;
    }

    const W = computeWorld(daysSinceEpoch, vs);
    if (pendingFit && !pathPending(getRaw(pendingFit)) && coastsReady(pendingFit)) { const k = pendingFit; pendingFit = null; fitFlight(k); }
    applyFollow(W, daysSinceEpoch, vs);
    bindFrame(ctx, cam, { days: daysSinceEpoch, selectedFlightKey: vs.selectedFlightKey });

    drawOrbitsPass(W, daysSinceEpoch, vs);
    drawFlightsPass(daysSinceEpoch, vs);
    // Lagrange point diamond markers for the active multi-leg flight
    drawLagrangeMarkers(daysSinceEpoch);
    // SOI boundary circles for flyby planets in the active flight
    drawSOIOverlay(daysSinceEpoch);
    // Coordinate reference planes + galactic-motion arrow, only while Sol
    // itself is locked
    drawSolOverlay(vs.lockedBodyName);

    drawBodiesPass(collectBodies(W, daysSinceEpoch, vs), daysSinceEpoch, sphereDaysPerFrame, vs);
    drawLabelsPass(vs);
    drawHover();
    flushNeed();
    flushParts();
    if (waiting) requestRedraw(); // the next craft's turn
  }

  // ---- hit testing (v1 click handler 5554-5620 and hitTestPaths 5529)
  function pointToSegmentDistSq(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1, dy = y2 - y1;
    const len2 = dx * dx + dy * dy;
    let t = len2 > 0 ? ((px - x1) * dx + (py - y1) * dy) / len2 : 0;
    t = Math.max(0, Math.min(1, t));
    const cx = x1 + t * dx - px, cy = y1 + t * dy - py;
    return cx * cx + cy * cy;
  }

  // v2: every candidate under the pointer, nearest first, instead of v1's
  // single winner, so the shell can show a disambiguation picker (ux-plan
  // 3.2). Same radii as v1: a fingertip gets 24 px around markers and 28 px
  // around lines, a mouse 8 and 10. distPx is the distance to a body's disc
  // edge (0 inside it) or to the nearest point of a line. On equal
  // distance a flight wins over a body (v1's "a spacecraft is always the
  // more specific target"), and a marker over a line.
  function pick(x, y, opts = {}) {
    const touch = opts.touch !== undefined ? opts.touch : (gestures.pointerType !== 'mouse');
    const minHitR = touch ? 24 : 8;
    const pathTol = touch ? 28 : 10;
    const best = new Map();
    const add = (kind, key, distPx, via) => {
      const id = kind + ':' + key;
      const cur = best.get(id);
      if (!cur || distPx < cur.distPx || (distPx === cur.distPx && via === 'marker')) best.set(id, { kind, key, distPx, via });
    };
    for (const b of renderedBodies) {
      if (b.ghost) continue;
      const d = Math.hypot(x - b.sx, y - b.sy);
      const hitR = Math.max(b.screenR, minHitR);
      if (d <= hitR) add(b.isFlight ? 'flight' : 'body', b.isFlight ? b.flightKey : b.name, Math.max(0, d - b.screenR), 'marker');
    }
    for (const path of renderedPaths) {
      let bestSq = pathTol * pathTol, hit = false;
      for (const seg of path.segments) {
        if (!seg) continue;
        for (let k = 0; k < seg.length - 1; k++) {
          const dSq = pointToSegmentDistSq(x, y, seg[k][0], seg[k][1], seg[k + 1][0], seg[k + 1][1]);
          if (dSq <= bestSq) { bestSq = dSq; hit = true; }
        }
      }
      if (hit) add(path.flightKey ? 'flight' : 'body', path.flightKey || path.name, Math.sqrt(bestSq), 'path');
    }
    // The system view's own markers. Always 'near', never a disc: the shell
    // weighs a flyby against the body or craft beside it (ui/taps.js).
    if (systemMarks) {
      for (const f of systemMarks.flybys) {
        const d = Math.hypot(x - f.x, y - f.y);
        if (d <= minHitR) best.set(`flyby:${f.key}:${f.t}`, { kind: 'flyby', key: f.key, body: f.body, t: f.t, altKm: f.altKm, distPx: d, via: 'marker' });
      }
      const { sun } = systemMarks, d = Math.hypot(x - sun.x, y - sun.y);
      if (d <= Math.max(16, minHitR)) best.set('sun', { kind: 'sun', key: 'Sun', distPx: d, via: 'marker' });
    }
    const rank = (h) => (h.kind === 'flight' ? 0 : 2) + (h.via === 'marker' ? 0 : 1);
    return [...best.values()].sort((a, b) => a.distPx - b.distPx || rank(a) - rank(b));
  }

  // ---- camera API
  // v2: one-shot framing helpers for the shell. frameBody follows the body
  // (camera target, not the store's selection) and zooms so its distance
  // from the Sun (a moon: from its planet) fills about 40% of the short
  // side. frameFlight fits the whole path in view and holds the frame.
  // v2 (P3.1): framing works on the visible rectangle (setInsets).
  function shortSide() { return Math.max(1, Math.min(cam.visibleW(), cam.visibleH())); }
  // v2 (P3.1): in a system scope, frameBody on the primary centres it at
  // the starting zoom; on one of its moons it follows the moon (v1
  // setSystemFollow) zoomed so the disc reads (~5% of the short side).
  // Other names fall through to the solar camera (used after leaving).
  function frameSystemBody(P, name) {
    if (!systemBodyNames(P).includes(name)) return false;
    cam.hold = false;
    if (name === P || name === systemBodyKey(P)) {
      cam.target = null;
      cam.sys.panX = 0; cam.sys.panY = 0;
      cam.sys.kmPerPx = defaultKmPerPx(P, cam.visibleW(), cam.visibleH());
    } else if (EARTH_LPOINTS[name]) {
      // v2 (P3.1b): follow Sun-Earth L1/L2, ~400,000 km across the short side.
      cam.target = { body: name };
      cam.zoom = shortSide() / 400000;
    } else {
      const m = OUTER_MOONS[P] && OUTER_MOONS[P].find((x) => x.name === name);
      const rKm = m ? m.meta.radiusKm : ({ Moon: MOON_META, Phobos: PHOBOS_META, Deimos: DEIMOS_META, Charon: CHARON_META }[name] || {}).radiusKm || 1000;
      cam.target = { body: name };
      cam.zoom = 1 / (rKm / (0.05 * shortSide()));
    }
    requestRedraw();
    return true;
  }
  function frameBody(name) {
    const t = state.get().days;
    const P = syncScope(state.get());
    if (curScope === 'heliosphere') { // v2 (F21): the Sun-centred starting view
      cam.helio.follow = null; cam.helio.panX = 0; cam.helio.panY = -20; cam.hold = false; requestRedraw(); return;
    }
    if (P && frameSystemBody(P, name)) return;
    cam.hold = false;
    cam.target = { body: name };
    if (name === 'Sol') { cam.pxPerAU = 70; requestRedraw(); return; }
    let distAU = null;
    if (PLANET_ELEMENTS[name]) distAU = Math.hypot(...computeStateVector(PLANET_ELEMENTS[name], t).pos);
    const sb = Object.values(SMALL_BODIES).find((b) => b.name === name);
    if (sb) distAU = Math.hypot(...computeSmallBodyState(sb.elements, t).pos);
    if (distAU === null) {
      const moonPrimary = { Moon: 'Earth', Phobos: 'Mars', Deimos: 'Mars' }[name]
        || Object.keys(OUTER_MOONS).find((p) => OUTER_MOONS[p].some((m) => m.name === name));
      const ws = moonPrimary && computeWorld(t, visStateFrom(state.get())).worldStates;
      if (ws && ws[name] && ws[moonPrimary]) {
        const pp = ws[moonPrimary].pos, mp = ws[name].pos;
        distAU = 1.5 * Math.hypot(mp[0] - pp[0], mp[1] - pp[1], mp[2] - pp[2]);
      }
    }
    if (distAU) { cam.pxPerAU = 0.4 * shortSide() / Math.max(distAU, 1e-6); cam.clampZoom(); }
    requestRedraw();
  }

  function fitFlight(key) {
    const raw = getRaw(key);
    const { launchDays, arrivalDays } = getFlightDates(key);
    const now = state.get().days;
    const t1 = Number.isFinite(arrivalDays) ? Math.max(arrivalDays, Math.min(now, arrivalDays + 3650)) : now;
    const N = 240;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let k = 0; k <= N; k++) {
      const t = launchDays + (k / N) * (t1 - launchDays);
      let p = null;
      try { p = flightPositionAt(key, t); } catch { p = null; }
      if (!p) continue;
      const [rx, ry] = cam.rotateWorld(p[0], p[1], p[2] || 0);
      x0 = Math.min(x0, rx); x1 = Math.max(x1, rx); y0 = Math.min(y0, ry); y1 = Math.max(y1, ry);
    }
    if (!Number.isFinite(x0) || !raw) return;
    const bw = Math.max(x1 - x0, 0.2), bh = Math.max(y1 - y0, 0.2);
    cam.pxPerAU = 0.9 * Math.min(cam.visibleW() / bw, cam.visibleH() / bh); // v2: visible rectangle
    cam.clampZoom();
    cam.camX = -((x0 + x1) / 2) * cam.pxPerAU;
    cam.camY = ((y0 + y1) / 2) * cam.pxPerAU;
    cam.hold = true;
    cam.target = null;
  }
  function frameFlight(key) {
    if (!getRaw(key)) return;
    syncScope(state.get());
    if (curScope === 'heliosphere') { cam.helio.follow = key; cam.hold = false; requestRedraw(); return; } // v2 (F21)
    // v2 (P3.1): in a system scope, fit the flight's current revolution
    // there (system.js fitSystemFlight); pending until its data arrives.
    const P = syncScope(state.get());
    if (P) {
      if (views.system && views.system.fitSystemFlight(cam, P, key, state.get().days)) { cam.hold = true; cam.target = null; pendingFit = null; }
      else pendingFit = key;
      requestRedraw();
      return;
    }
    if (pathPending(getRaw(key))) { pendingFit = key; need(key); flushNeed(); }
    else if (!coastsReady(key)) pendingFit = key;
    else fitFlight(key);
    requestRedraw();
  }

  // ---- gestures, taps, state
  const tapFns = new Set();
  const gestures = attachGestures(canvas, cam, {
    onChange: () => requestRedraw(),
    onHover: (p) => { hoverXY = p; requestRedraw(); }, // v2 (P3.1)
    onTap: ({ x, y, pointerType }) => {
      const hits = pick(x, y, { touch: pointerType !== 'mouse' });
      for (const fn of tapFns) fn({ x, y, hits });
    },
  });
  // A new selection is a new subject: drop hold-frame and any one-shot
  // framing target so the camera follows it (v1 lockBody kept hold; v2's
  // mission mode re-frames per selection, ux-plan 3.2).
  const unsub = state.subscribe((s, changed) => {
    if (changed.has('selectedFlight') || changed.has('lockedBody')) {
      cam.hold = false; cam.target = null; pendingFit = null;
      requestRedraw();
    }
    // v2 (P3.1): scope, mode and display toggles change what's drawn.
    if (changed.has('scope') || changed.has('mode') || changed.has('display') || changed.has('displayOpts')) requestRedraw();
  });

  return {
    resize(w, h, devicePixelRatio = 1) {
      dpr = devicePixelRatio;
      cam.viewW = w; cam.viewH = h; cam.dpr = dpr;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = w + 'px';
      canvas.style.height = h + 'px';
      if (scaleOnResize && cam.visibleW() >= 100 && cam.visibleH() >= 100) {
        scaleOnResize = false;
        if (cam.scope === 'helio') cam.helio.scale = defaultHelioScale(cam.visibleW(), cam.visibleH());
        else if (cam.scope === 'system') cam.sys.kmPerPx = defaultKmPerPx(cam.sys.primary, cam.visibleW(), cam.visibleH());
      }
      requestRedraw();
    },
    render,
    pick,
    // v2: sphere sprite-cache counters ({hits, renders}), for profiling.
    sphereStats: () => (sphereGL ? { ...sphereGL.stats } : null),
    camera: {
      reset() {
        // v2 (P3.1): in a system scope, back to v1's starting system view.
        if (cam.scope === 'helio') {
          cam.helio.scale = defaultHelioScale(cam.visibleW(), cam.visibleH());
          cam.helio.panX = 0; cam.helio.panY = -20; cam.helio.follow = null; cam.hold = false; cam.target = null;
        } else if (cam.scope === 'system') {
          const P = cam.sys.primary;
          cam.sys.kmPerPx = defaultKmPerPx(P, cam.visibleW(), cam.visibleH());
          cam.sys.panX = 0; cam.sys.panY = 0; cam.hold = false; cam.target = null;
        } else cam.reset();
        pendingFit = null; requestRedraw();
      },
      frameBody,
      frameFlight,
      // v2 (F17, on-screen camera buttons): one relative step. zoom is a
      // factor, yaw/pitch radians, panX/panY CSS px. Like the gestures, a
      // pan holds the frame (a followed craft stops being centred); zoom and
      // rotate keep the follow, so they act around the followed craft.
      step({ zoom = 1, yaw = 0, pitch = 0, panX = 0, panY = 0 } = {}) {
        if (zoom !== 1) cam.zoom = cam.zoom * zoom;
        cam.yaw += yaw; cam.pitch += pitch; cam.clampPitch();
        if (panX || panY) { cam.hold = true; cam.panX += panX; cam.panY += panY; }
        requestRedraw();
      },
      // v2 (F17): recentre on what is followed (drops hold-frame), or, with
      // nothing followed, re-centre the pan; zoom and rotation are kept.
      recentre() {
        cam.hold = false; cam.target = null; pendingFit = null;
        cam.panX = 0; cam.panY = 0;
        requestRedraw();
      },
      // v2: center on the scope's own center (the Sun, or the planet of a
      // planet's view) and stay there. What was followed stays selected; if it
      // would leave the screen, zoom out just enough to keep it in view.
      home() {
        const base = cam.scope === 'helio' ? HELIO_PAN_Y : 0;
        const dx = Math.abs(cam.panX), dy = Math.abs(cam.panY - base), M = 40;
        if (!cam.hold) { // following: the pan is its offset from that center
          const f = Math.min(1, (cam.visibleW() / 2 - M) / dx, (cam.visibleH() / 2 - M) / dy);
          if (f > 0 && f < 1) cam.zoom *= f;
        }
        cam.panX = 0; cam.panY = base;
        cam.hold = true; cam.target = null; cam.helio.follow = null; pendingFit = null;
        requestRedraw();
      },
      setFromURL(params) { cam.setFromURL(params); requestRedraw(); },
      toURLParams: () => cam.toURLParams(),
      get state() { return cam; }, // read-only use (dev page, checks)
    },
    onNeedData(fn) { needFns.add(fn); return () => needFns.delete(fn); },
    // v2 (P3.1): arrays of {key, part:'sys', primary} | {key, part:'orbit',
    // primary, years} the system scope needs; deduped, re-asked after 10 s.
    // PL1: also {key:'', part:'planets', years:[chunk ids]} (planet fixes).
    onNeedParts(fn) { partFns.add(fn); return () => partFns.delete(fn); },
    // v2 (P3.1): fn({kind, key, via, x, y} | null) when the mouse-hovered
    // pick() hit changes (for a tooltip); the glow is drawn by the view.
    onHover(fn) { hoverFns.add(fn); return () => hoverFns.delete(fn); },
    get hovered() { return hovered; },
    // v2 (P3.1): CSS px of the canvas covered by the shell (sheet, HUD).
    // The projection centre moves to the middle of the rest, so follow,
    // frameBody and frameFlight centre on the visible area.
    setInsets({ top = 0, right = 0, bottom = 0, left = 0 } = {}) {
      cam.insets = { top, right, bottom, left };
      requestRedraw();
    },
    toggleSunStats() { sunStats = !sunStats; requestRedraw(); return sunStats; },
    onTap(fn) { tapFns.add(fn); return () => tapFns.delete(fn); },
    // Debug/test hooks: what the last frame drew.
    get renderedBodies() { return renderedBodies; },
    get viewLoading() { const v = curScope === 'heliosphere' ? 'helio' : curScope === 'solar' ? null : 'system'; return !!v && !views[v]; }, // its code isn't here yet (checks)
    get craftWaiting() { return waiting; }, // some craft's paths are still to be worked out, one a frame (checks)
    get renderedPaths() { return renderedPaths; },
    get systemMarks() { return systemMarks && { ...systemMarks, sunStats }; },
    destroy() { gestures.detach(); unsub(); needFns.clear(); tapFns.clear(); partFns.clear(); hoverFns.clear(); },
  };
}
