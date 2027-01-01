// The planet-system scope (state.scope === 'system:<Primary>'), ported from
// v1 src/js/app.js:
//   PLANET SYSTEM VIEW header, SYSTEM_DEFAULT_EXTENT_KM, NARROW_RINGS 8925-8962
//   openSystemView's starting zoom                                    9236-9239
//   drawSmallBodyMarker 9715-9724, niceKm 9922-9926, systemFollowKm 9928-9937
//   drawSystemSunMarker 9955-10054 (obstacles: the view insets in v2)
//   drawSystemFrame     10056-10398
// Physics (systemPrimary, systemMoons, getPlanetTours, getPlanetOrbiters,
// tourOffsetKm, orbiterPhaseAt, ...) come only from the engine
// (engine/planetocentric.js). The v1 panel (buildSystemPanel, info card,
// DOM readouts) is the shell's job; drawing, framing and hit targets live here.
// Loaded with import() when a planet's view is first opened (solar.js wantView);
// what the switch itself needs (names, starting zoom, speeds) is in scopes.js.
// Changes are marked "v2:". v1 closure globals (ctx, systemView, viewW/H,
// dpr, sphereGL) become per-frame module bindings set by drawSystemFrame().

/* =========================================================================
   PLANET SYSTEM VIEW (Jupiter first)
   A separate, primary-centered mode: Jupiter at the center, its modeled
   moons, and every mission's planetocentric tour legs (see PLANETOCENTRIC
   LEGS above), all in km in Jupiter's frame -- so paths don't smear as
   Jupiter moves around the Sun. Own zoom (km per pixel), own panel
   (moons, missions with jump-to-event buttons, time presets), shared sim
   clock and shared camera rotation (yaw/pitch). Entered from a planet's
   info panel or a touring flight's panel; Escape or the back button exits
   and restores the Solar System camera.
   v2: entered by state.scope = 'system:<Primary>' (the shell); leaving
   (scope 'solar') restores the solar camera's rotation and follow.
  ========================================================================= */
import {
  getRaw, listFlights, hasPart, pathPending, getLegBoundaries,
  systemPrimary, systemMoons, observedMoonsAt, findOuterMoon, getPlanetTours, getPlanetOrbiters, getSystemMissions,
  missionOffsetKm, orbiterPhaseAt, orbiterOffsetKm, tourOffsetKm, flightPasses, tourCurrentOrbitWindow, tourApoTimes,
  systemMissionFor, daysSinceJ2000, parseFlightDate, // v2 (engine 0.22.0): the flight's mission flying at t (composite, then sub-craft)
  computeSatelliteOffset, refPoleBasis, iauBodyAxes, moonAxesAt, dateFromDaysSinceJ2000,
  BODY_ROTATION, AU_KM,
  // v2 (P3.1b): the Earth system
  isMultiLeg, getFlightDates, getVersion, coastsReady, planetFixesGeneration, planetFixesMissing, moonFixesMissing, flightPositionAt, lastContactDays, computeStateVector,
  sunPlanetLagrangeKm, earthMoonLagrangeKm, PLANET_ELEMENTS, EARTH_SYSTEM_AU, flightColor,
  getDepartureModel, // v2 (P3.1c): physical Earth departures (engine/departure.js)
  moonFixesGeneration, // v2: moon orbit lines kept between frames
  subcraftInSystem, subcraftStateKm, subcraftPathKm, // v2 (engine 0.13.0): sub-craft (engine/subcraft.js)
} from '../../../engine/index.js';
import { slidingGrids, orbitStarts, orbitWindows, ORBIT_ALPHA, ORBIT_WIDTH } from './pathcache.js'; // v2
import { isPlannedAt, splitSamples, setDotted, DOT_DASH, PLANNED_FADE } from './planned.js'; // v2
// v2: orbit lines kept between frames (pathcache.js): per moon its next
// period, per fitted orbiter its current revolution.
const _moonGrid = slidingGrids(), _orbiterGrid = slidingGrids();
const isoDays = (s) => daysSinceJ2000(parseFlightDate(s)); // v2 (engine 0.22.0)
// v2: the samples of a tour with a <= t <= b, kept per window (the selected
// craft's orbits: the same few from frame to frame, so planned.js's cut of
// each is kept too).
const _tourSlices = new WeakMap(); // tour -> Map('from:to' -> samples)
function tourSlice(tour, a, b) {
  let m = _tourSlices.get(tour);
  if (!m || m.size > 8) _tourSlices.set(tour, (m = new Map()));
  const id = a + ':' + b;
  let out = m.get(id);
  if (!out) {
    out = [];
    for (let k = tourIndexAt(tour.pts, a); k < tour.pts.length && tour.pts[k][0] <= b; k++) out.push(tour.pts[k]);
    m.set(id, out);
  }
  return out;
}
// v2: first index of a tour's samples (sorted by time) at or after t.
function tourIndexAt(pts, t) {
  let lo = 0, hi = pts.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (pts[mid][0] < t) lo = mid + 1; else hi = mid; }
  return lo;
}
import {
  hexWithAlpha, drawBody, drawAtmosphere, LIMB_DARKENING, bodyRingsForShader, SATURN_RINGS, SATURN_POLE, saturnRingQuads, ESTIMATE_DASH,
} from './draw.js';
import { SYS_MIN_KM_PER_PX, SYS_MAX_KM_PER_PX } from './camera.js';
import { EARTH_LPOINTS } from './scopes.js'; // v2: the light part, loaded at the start

// Narrow rings drawn as thin lines (km from the planet's centre), in the
// planet's equatorial plane. NASA NSSDCA Uranian and Neptunian Rings Fact
// Sheets (nssdc.gsfc.nasa.gov/planetary/factsheet/uranringfact.html,
// nepringfact.html). Uranus: rings 6, 5, 4, alpha, beta, eta, gamma,
// delta, lambda, epsilon (the widest, 20-96 km, and brightest). Neptune:
// Galle, Le Verrier, Lassell (a faint ~4,000 km sheet, drawn as its outer
// edge at Arago), Adams (with the Liberte/Egalite/Fraternite arcs, not
// drawn separately). alpha is a relative brightness for drawing only.
export const NARROW_RINGS = {
  Uranus: { pole: [257.311, -15.175], rings: [
    { r: 41837, alpha: 0.18 }, { r: 42234, alpha: 0.22 }, { r: 42571, alpha: 0.18 },
    { r: 44718, alpha: 0.24 }, { r: 45661, alpha: 0.2 }, { r: 47176, alpha: 0.14 },
    { r: 47627, alpha: 0.2 }, { r: 48300, alpha: 0.24 }, { r: 50024, alpha: 0.1 },
    { r: 51149, alpha: 0.4, w: 2 },
  ] },
  Neptune: { pole: [299.36, 43.46], rings: [
    { r: 41900, alpha: 0.08 }, { r: 53200, alpha: 0.16 }, { r: 57200, alpha: 0.07 },
    { r: 62933, alpha: 0.24 },
  ] },
};

// ---- v2: per-frame bindings (v1 closure globals)
let ctx = null, cam = null, viewW = 1, viewH = 1, dpr = 1, sphereGL = null;
const svProject = (km) => cam.svProject(km);

// Offscreen layers for drawSystemFrame's layered paths, reused every
// frame: the n-th layer is resized to the main canvas, cleared and given
// the same device-pixel transform before use.
const _svLayers = [];
function svPathLayer(n) {
  if (!_svLayers[n]) _svLayers[n] = document.createElement("canvas").getContext("2d");
  const g = _svLayers[n];
  const canvas = ctx.canvas; // v2: the bound canvas
  if (g.canvas.width !== canvas.width || g.canvas.height !== canvas.height) {
    g.canvas.width = canvas.width; g.canvas.height = canvas.height;
  }
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, g.canvas.width, g.canvas.height);
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return g;
}

// A body too small to see at this zoom: its true-size dot inside a thin
// ring at a fixed marker size, so it stays visible and clickable without
// being drawn bigger than it is.
function drawSmallBodyMarker(x, y, rTrue, ringR, color) {
  ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(x, y, Math.max(1.2, rTrue), 0, 2 * Math.PI); ctx.fill();
  ctx.strokeStyle = hexWithAlpha(color, 0.6); ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(x, y, ringR, 0, 2 * Math.PI); ctx.stroke();
}

export function niceKm(x) {
  const p = Math.pow(10, Math.floor(Math.log10(x)));
  const m = x / p;
  return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * p;
}

// v2: v1's systemFollowKm with the follow target passed in:
// {body: moonName} | {flight: key}.
export function systemFollowKm(primary, f, t) {
  if (!f) return null;
  if (f.body) {
    if (primary === 'Earth' && EARTH_LPOINTS[f.body]) return sunPlanetLagrangeKm('Earth', t)[EARTH_LPOINTS[f.body]]; // v2
    const m = findOuterMoon(primary, f.body);
    return m ? computeSatelliteOffset(m.elements, t).posAU.map((v) => v * AU_KM) : null;
  }
  if (primary === 'Earth') return earthCraftKm(f.flight, t); // v2 (P3.1b)
  const m = systemMissionFor(primary, f.flight, t); // engine 0.22.0: a sub-craft orbit after a separation
  return m ? missionOffsetKm(m, t) : null;
}

// v2: the view insets as the Sun marker's obstacles (v1 measured its DOM
// panels, systemViewObstacles).
// v2 (P3.1b): plus on-screen markers the Sun marker should not cover
// (Sun-Earth L1 sits on the Sun's ray from Earth), set each frame.
let markerObstacles = [];
function systemViewObstacles() {
  const I = cam.insets, rects = markerObstacles.slice();
  if (I.top > 0) rects.push({ l: 0, t: 0, r: viewW, b: I.top });
  if (I.bottom > 0) rects.push({ l: 0, t: viewH - I.bottom, r: viewW, b: viewH });
  if (I.left > 0) rects.push({ l: 0, t: 0, r: I.left, b: viewH });
  if (I.right > 0) rects.push({ l: viewW - I.right, t: 0, r: viewW, b: viewH });
  return rects;
}

// Off-screen orientation marker for the system view: the planet is the
// local reference, so the Sun is drawn at the edge of the view along its
// true direction from the planet (projected through the current camera
// rotation), with the ecliptic J2000 X/Y/Z axes around it. Dimmed when
// the Sun lies behind the view plane. Its numbers show only while `stats` is
// on (a tap on it: they cover too much of a phone). Returns where it is.
function drawSystemSunMarker(primary, primaryHelio, px, py, stats) {
  const rotateWorld = cam.rotateWorld;
  const dist = Math.hypot(primaryHelio[0], primaryHelio[1], primaryHelio[2]);
  const [rx, ry, rz] = rotateWorld(-primaryHelio[0] / dist, -primaryHelio[1] / dist, -primaryHelio[2] / dist);
  let dx = rx, dy = -ry;
  const planar = Math.hypot(dx, dy);
  if (planar < 1e-3) { dx = 0; dy = -1; } else { dx /= planar; dy /= planar; }

  // Walk outward from the planet (clamped into the view) along the Sun's
  // direction to the inset edge, then back off until clear of the panels.
  const M = 44, PAD = 12;
  const L = M, R = viewW - M, T = M, B = viewH - M;
  const ox = Math.min(R, Math.max(L, px)), oy = Math.min(B, Math.max(T, py));
  let s = Infinity;
  if (dx > 0) s = Math.min(s, (R - ox) / dx); else if (dx < 0) s = Math.min(s, (L - ox) / dx);
  if (dy > 0) s = Math.min(s, (B - oy) / dy); else if (dy < 0) s = Math.min(s, (T - oy) / dy);
  if (!isFinite(s)) s = 0;
  // The label. The marker is placed for its name alone, so it stays under the
  // finger when a tap opens the numbers.
  const zAU = primaryHelio[2];
  const tilt = Math.asin(Math.max(-1, Math.min(1, rz))) * 180 / Math.PI;
  const lines = !stats ? ['Sun'] : [`Sun · ${dist.toFixed(2)} AU`,
    `${primary} ${Math.abs(zAU).toFixed(2)} AU ${zAU >= 0 ? "N" : "S"} of ecliptic`];
  if (stats && Math.abs(tilt) >= 10) lines.push(`${Math.abs(tilt).toFixed(0)}° ${rz > 0 ? "behind" : "toward you"}`);
  ctx.save();
  ctx.font = "11px system-ui, sans-serif";
  const w = Math.max(...lines.map((l) => ctx.measureText(l).width));
  const nameW = ctx.measureText('Sun').width;
  ctx.restore();
  const obstacles = systemViewObstacles();
  const hit = (l, t, r, b) => obstacles.some((o) =>
    r > o.l - PAD && l < o.r + PAD && b > o.t - PAD && t < o.b + PAD);
  const blocked = (x, y) => {
    const right = x > viewW / 2;
    const lbl = right ? [x - 44 - nameW, x - 36] : [x + 36, x + 44 + nameW];
    // 28 px half-size: the glyph plus its ecliptic axis arrows (AX = 24).
    return hit(x - 28, y - 28, x + 28, y + 28) ||
      hit(lbl[0], y - 14, lbl[1], y + 11);
  };
  let k = s;
  while (k > 0 && blocked(ox + dx * k, oy + dy * k)) k -= 6;
  // v2: when nowhere is clear, the text is dropped too (in the Earth system
  // L1 lies on this very ray, and its own label already names the Sun).
  const crowded = k <= 0 && markerObstacles.length > 0;
  if (k <= 0) k = s; // nowhere clear along the ray: sit at the edge anyway
  const sx = ox + dx * k, sy = oy + dy * k;

  const behind = rz > 0; // larger rz = farther from the viewer
  ctx.save();
  ctx.globalAlpha = behind ? 0.55 : 1;

  // Ecliptic axes (X -> vernal equinox, Y, Z -> ecliptic north).
  const AX = 24;
  [[1, 0, 0, "X", "#ff7b72"], [0, 1, 0, "Y", "#7ee787"], [0, 0, 1, "Z", "#79c0ff"]].forEach(([x, y, z, name, color]) => {
    const [ax, ay, az] = rotateWorld(x, y, z);
    const ex = sx + ax * AX, ey = sy - ay * AX;
    ctx.globalAlpha = (behind ? 0.55 : 1) * (az > 0 ? 0.45 : 1);
    ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(ex, ey); ctx.stroke();
    const len = Math.hypot(ex - sx, ey - sy);
    if (len > 4) {
      const ux = (ex - sx) / len, uy = (ey - sy) / len;
      ctx.beginPath(); ctx.moveTo(ex, ey);
      ctx.lineTo(ex - ux * 6 - uy * 3, ey - uy * 6 + ux * 3);
      ctx.lineTo(ex - ux * 6 + uy * 3, ey - uy * 6 - ux * 3);
      ctx.closePath(); ctx.fill();
    }
    ctx.font = "bold 10px system-ui, sans-serif";
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(name, sx + ax * (AX + 9), sy - ay * (AX + 9));
  });

  // Sun disc with rays.
  ctx.globalAlpha = behind ? 0.55 : 1;
  ctx.strokeStyle = "#ffd76a"; ctx.lineWidth = 1.5;
  for (let a = 0; a < 8; a++) {
    const c = Math.cos(a * Math.PI / 4), sn = Math.sin(a * Math.PI / 4);
    ctx.beginPath(); ctx.moveTo(sx + c * 10, sy + sn * 10); ctx.lineTo(sx + c * 14, sy + sn * 14); ctx.stroke();
  }
  const g = ctx.createRadialGradient(sx, sy, 0, sx, sy, 8);
  g.addColorStop(0, "#fff6c8"); g.addColorStop(1, "#ffc93c");
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.arc(sx, sy, 7.5, 0, 2 * Math.PI); ctx.fill();

  // Label, placed on the side facing the view's interior.
  if (crowded && !stats) { ctx.restore(); return { x: sx, y: sy }; } // v2
  ctx.font = "11px system-ui, sans-serif";
  ctx.textBaseline = "alphabetic";
  const right = sx > viewW / 2;
  ctx.textAlign = right ? "right" : "left";
  const lx = right ? sx - 40 : sx + 40;
  let ly = sy - 6 * (lines.length - 1);
  ly = Math.min(viewH - 8 - 13 * (lines.length - 1), Math.max(14, ly));
  const tx = right ? Math.min(viewW - 6, Math.max(w + 6, lx)) : Math.min(viewW - 6 - w, Math.max(6, lx));
  const bx = right ? tx - w : tx;
  ctx.fillStyle = "rgba(5,8,16,0.6)";
  ctx.fillRect(bx - 4, ly - 11, w + 8, 13 * lines.length + 3);
  ctx.fillStyle = "rgba(232,237,247,0.85)";
  lines.forEach((l, i) => ctx.fillText(l, tx, ly + 13 * i));
  ctx.restore();
  return { x: sx, y: sy };
}

// v2: which data a system needs at t that isn't merged yet: the path of a
// flight that may be there (to find its planet_stay windows), its 'sys'
// legs while it's in the system (or always, for the selected flight), and
// the orbit-year file covering t for fitted orbiters. Returns
// { paths: [key], parts: [{key, part:'sys', primary} | {key, part:'orbit', primary, years}] }.
export function systemNeeds(primary, t, selectedFlightKey) {
  const paths = [], parts = [];
  const year = String(dateFromDaysSinceJ2000(t).getUTCFullYear());
  // PL1c: the moons' fixes for this system and decade (and the next one
  // within 30 days, so playing across a decade edge doesn't stall).
  if (moonFixesMissing) {
    const miss = moonFixesMissing(primary, t, 30);
    if (miss.length) parts.push({ key: '', part: 'moons', primary, years: miss });
  }
  for (const key of listFlights()) {
    const raw = getRaw(key);
    if (!raw) continue;
    const selected = key === selectedFlightKey;
    // v2 (P3.1b): Earth-system craft fly on the path tier (geocentric and
    // L-point legs aren't split out by tools/build_v2_data.py): any flight
    // in flight at t (or selected) needs its path to tell where it is.
    if (primary === 'Earth' && pathPending(raw)) {
      const sp = raw.derived && raw.derived.span;
      if (selected || (sp && t >= sp[0] && (sp[1] === null || t <= sp[1]))) paths.push(key);
      continue;
    }
    // PL1b: the Earth view draws a craft's whole near-Earth path relative to
    // Earth's continuous motion, so it needs the planet chunks of that path's
    // years (its leg ends are exact already, from the path's planetStates).
    if (primary === 'Earth' && planetFixesMissing) {
      const sp = raw.derived && raw.derived.span;
      if (selected || (sp && t >= sp[0] && (sp[1] === null || t <= sp[1]))) {
        const { launchDays: a, arrivalDays: b } = getFlightDates(key);
        const hi = Number.isFinite(b) ? Math.max(a, Math.min(b, t)) : t;
        const miss = planetFixesMissing((a + hi) / 2, (hi - a) / 2 + 365);
        if (miss.length) parts.push({ key: '', part: 'planets', years: miss });
      }
    }
    // Engine 0.30.0: a flyby on a Sun-centred path needs that path, and the planet's own fixes for its years.
    const passes = (flightPasses(raw)[primary] || []).filter((tc) => selected || Math.abs(t - tc) <= 30);
    if (passes.length) {
      if (pathPending(raw)) paths.push(key);
      else if (planetFixesMissing) {
        const miss = new Set(passes.flatMap((tc) => planetFixesMissing(tc, 30)));
        if (miss.size) parts.push({ key: '', part: 'planets', years: [...miss] });
      }
    }
    const sysFiles = raw.files && raw.files.sys && raw.files.sys[primary];
    if (!sysFiles) continue; // full v1 records have everything already
    if (sysFiles.legs && !hasPart(key, 'sys')) {
      if (pathPending(raw)) {
        const sp = raw.derived && raw.derived.span;
        const inSpan = sp && t >= sp[0] && (sp[1] === null || t <= sp[1]);
        if (selected || inSpan) paths.push(key);
      } else {
        const here = getLegBoundaries(key).some((b) => b.type === 'planet_stay' && b.primary === primary &&
          (selected || (t >= b.dDays && t <= b.aDays)));
        if (here) parts.push({ key, part: 'sys', primary });
      }
    }
    // v2 (engine 0.13.0): sub-craft (craft[], e.g. Huygens) ride in the info
    // tier; ask for it once the flight's planet-centred legs are here.
    if (sysFiles.legs && hasPart(key, 'sys') && !hasPart(key, 'info') && raw.files.info) {
      const tour = getPlanetTours(primary).find((tr) => tr.key === key);
      const here = tour && (selected || (t >= tour.tStart && t <= tour.tEnd));
      if (here) parts.push({ key, part: 'info' });
    }
    // v2 (engine 0.22.0): sub-craft orbit phases (craft[].planetOrbit, e.g.
    // BepiColombo's MPO and Mio after the separation) are a file of this
    // system's; the index names each one's span (build_v2_data.py).
    if (sysFiles.subcraft && !hasPart(key, 'subcraft:' + primary) &&
        (selected || Object.values(sysFiles.subcraft).some(([a, b]) => t >= isoDays(a) && t <= isoDays(b)))) {
      parts.push({ key, part: 'subcraft', primary });
    }
    if (sysFiles.orbit && year >= sysFiles.orbit[0] && year <= sysFiles.orbit[1] && !orbitYearLoaded(raw, primary, year)) {
      parts.push({ key, part: 'orbit', primary, years: [Number(year)] });
    }
  }
  return { paths, parts };
}
// An orbit-year file holds the phases that overlap its year; all but the
// first start in that year (tools/build_v2_data.py), so a merged phase
// starting in `year` means the file is in.
function orbitYearLoaded(raw, primary, year) {
  const po = raw.planetOrbit;
  return !!(po && po.primaryBody === primary && po.phases && po.phases.some((ph) => ph.start.slice(0, 4) === year));
}

// v2: the frame of the system scope. opts:
//   { primary, t, dpr, sphereGL (null until loaded), wantSphere(),
//     selectedFlightKey, dimOthers (mission mode), showAll, currentOrbitOnly
//     (the selected craft), fullTours (every other craft's whole tour),
//     labels, sunStats (the Sun marker's numbers) }
// Returns { hits, paths, flybys, sun }: flybys [{x, y, key, body, t, altKm}] the
// diamonds drawn, sun {x, y} its marker, hits [{x, y, r, rz, kind:'primary'|'moon'|'flight', name|key, bodyR}]
// (v1's systemView.hits, plus the drawn radius) and paths in the solar
// view's renderedPaths shape ({name, flightKey, color, segments}).
export function drawSystemFrame(c, camera, opts) {
  ctx = c; cam = camera; viewW = cam.viewW; viewH = cam.viewH;
  markerObstacles = [];
  dpr = opts.dpr || 1; sphereGL = opts.sphereGL || null;
  launchTable = opts.launchSites || null; // v2 (P3.1c)
  const t = opts.t;
  const primary = opts.primary;
  // v2: the selected craft's orbits come in three strengths (pathcache.js),
  // or only the current one; the others keep v1's "Current orbit only" (on).
  const onlyCurrent = !!opts.currentOrbitOnly;
  const svCurrentOrbitOnly = !opts.fullTours;
  const showAll = !!opts.showAll;
  const selectedFlightKey = opts.selectedFlightKey || null;
  // v2: mission mode dims every other mission's path and craft.
  const dimOf = (key) => (opts.dimOthers && key !== selectedFlightKey ? 0.3 : 1);
  const meta = systemPrimary(primary);
  const primaryHelio = meta.helio(t);
  const rotateWorld = cam.rotateWorld;
  const viewBasisRows = cam.viewBasisRows;
  const sphereClip = { x0: 0, y0: 0, x1: viewW, y1: viewH };
  // v2: lit spheres from v1's thresholds, loading the renderer on first use.
  const sphereDraw = (args) => {
    if (!sphereGL) { if (opts.wantSphere) opts.wantSphere(); return false; }
    return sphereGL.draw(ctx, { ...args, scale: dpr, clip: sphereClip });
  };

  // Light direction (toward the Sun), same convention as the main view.
  const dist = Math.hypot(primaryHelio[0], primaryHelio[1], primaryHelio[2]);
  const [lx, ly, lz] = rotateWorld(-primaryHelio[0] / dist, -primaryHelio[1] / dist, -primaryHelio[2] / dist);
  const light2d = [lx, -ly, -lz]; // screen x, screen y, toward the viewer
  // For the sphere renderer: toward the Sun in world coords (the same for
  // every body in the system, to well under a degree), and the camera.
  const lightWorld = [-primaryHelio[0] / dist, -primaryHelio[1] / dist, -primaryHelio[2] / dist];
  const viewRows = viewBasisRows();

  const items = []; // depth-sorted discs: { rz, draw() }
  // Spacecraft labels step down past ones already drawn this frame, so a
  // crowd of orbiters (Mars) stays readable.
  const labelBoxes = [];
  const placeLabel = (text, x, y) => {
    const w = ctx.measureText(text).width;
    for (let k = 0; k < 8; k++, y += 14) {
      if (!labelBoxes.some((b) => x < b[2] && x + w > b[0] && y - 11 < b[3] && y + 3 > b[1])) break;
    }
    labelBoxes.push([x, y - 11, x + w, y + 3]);
    ctx.fillText(text, x, y);
  };

  // A flyby's name stays beside its diamond: the first free corner around it.
  const placeBeside = (text, x, y) => {
    const w = ctx.measureText(text).width;
    const spots = [[x + 8, y + 14], [x - 8 - w, y + 14], [x + 8, y - 7], [x - 8 - w, y - 7]];
    const free = spots.find(([a, b]) => !labelBoxes.some((o) => a < o[2] && a + w > o[0] && b - 11 < o[3] && b + 3 > o[1]));
    placeLabel(text, ...(free || spots[0]));
  };

  // Click targets for this frame (see handleSystemClick).
  // v2: returned to solar.js, which turns them into pick() candidates.
  const hits = [];
  const paths = []; // v2: drawn paths, for pick() and the hover glow
  const flybys = []; // v2: the diamonds, for pick()

  // Primary (projected first: paths need its disc to know what it hides).
  // Bodies smaller than a few pixels get a ring at a fixed marker size
  // around a true-size dot: big enough to see and click, without
  // pretending the body is that big.
  const [jx, jy, jz] = svProject([0, 0, 0]);
  const jrTrue = meta.radiusKm / cam.sys.kmPerPx;
  const jr = Math.max(5, jrTrue);
  items.push({ rz: jz, draw: () => {
    if (jrTrue >= 5) {
      const rot = BODY_ROTATION[primary];
      const ok = sphereDraw({ sx: jx, sy: jy, r: jr, color: meta.color, light: lightWorld, viewRows, cacheKey: 'sys:' + primary,
        axes: rot ? iauBodyAxes(rot, t) : null, textureName: primary, flattening: rot ? rot.flattening : 0,
        rings: bodyRingsForShader(primary), limb: LIMB_DARKENING[primary] || 0 });
      if (!ok) drawBody(jx, jy, jr, meta.color, false, ...light2d);
      drawAtmosphere(ctx, primary, jx, jy, jr);
      return;
    }
    drawSmallBodyMarker(jx, jy, jrTrue, 7, meta.color);
  } });
  hits.push({ x: jx, y: jy, r: Math.max(jr, 12), rz: jz, kind: "primary", name: primary, bodyR: jr });

  // Paths are stroked before the depth-sorted discs, so the planet's disc
  // would paint over the stretches that pass IN FRONT of it (a low orbit,
  // a perijove). Those few segments are remembered and re-stroked on top.
  const frontSegs = [];
  // Semi-transparent strokes add up where they overlap: seen edge-on, a
  // planet's moon orbits collapse onto one line and five 35% strokes
  // stack to near-solid white (and a full tour's faint orbits pile up
  // near periapsis). Paths drawn with layered=true go onto an offscreen
  // layer per opacity at FULL strength, and each layer is laid over the
  // scene once at that opacity, so overlaps cover instead of adding up
  // and a line looks the same from any angle.
  const layers = new Map(); // alpha -> 2D context of a cleared layer
  const layerFor = (alpha) => {
    if (layers.has(alpha)) return layers.get(alpha);
    const g = svPathLayer(layers.size);
    layers.set(alpha, g);
    return g;
  };
  const compositeLayers = () => {
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    layers.forEach((g, alpha) => { ctx.globalAlpha = alpha; ctx.drawImage(g.canvas, 0, 0); });
    ctx.restore();
    layers.clear();
  };
  const styleAlpha = (style) => { const m = style.match(/,\s*([\d.]+)\)$/); return m ? Number(m[1]) : 1; };
  // v2: `planned` draws the stretch fainter and dotted (planned.js). Which
  // passes it gets below still goes by the unfaded opacity (`base`).
  const strokePath = (pts, style, lw, layered, planned, calculated) => { // v2: calculated = dashed
    if (pts.length < 2) return;
    const base = styleAlpha(style);
    if (planned) style = style.replace(/,\s*[\d.]+\)$/, `,${+(base * PLANNED_FADE).toFixed(3)})`);
    const g = layered ? layerFor(styleAlpha(style)) : ctx;
    g.save();
    g.beginPath();
    g.moveTo(pts[0][0], pts[0][1]);
    for (let k = 1; k < pts.length; k++) g.lineTo(pts[k][0], pts[k][1]);
    g.strokeStyle = layered ? style.replace(/,\s*[\d.]+\)$/, ",1)") : style;
    g.lineWidth = lw;
    if (planned) setDotted(g);
    if (calculated) g.setLineDash(ESTIMATE_DASH);
    const dash = planned ? DOT_DASH : calculated ? ESTIMATE_DASH : null;
    const width = g.lineWidth;
    g.stroke();
    g.restore();
    const rr = (jr + 3) * (jr + 3);
    let along = 0; // px from the start, so a re-stroked segment keeps its dots' places
    for (let k = 1; k < pts.length; k++) {
      const p = pts[k - 1], q = pts[k];
      const from = along;
      if (dash) along += Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (p[2] >= jz || q[2] >= jz) continue;
      const dp = (p[0] - jx) ** 2 + (p[1] - jy) ** 2, dq = (q[0] - jx) ** 2 + (q[1] - jy) ** 2;
      if (dp < rr || dq < rr) frontSegs.push([p[0], p[1], q[0], q[1], style, width, base, dash && { dash, from }]);
    }
  };

  // Saturn's rings, in sectors so each sorts in depth against the planet
  // (the far half goes behind the disc, the near half in front).
  if (primary === "Saturn") {
    // v2: shared ring pieces (saturnRingQuads): 48-180 sectors by size on
    // screen, each edge point projected and shadow-tested once.
    const outerPx = SATURN_RINGS[SATURN_RINGS.length - 1].r1 / cam.sys.kmPerPx;
    saturnRingQuads(svProject, lightWorld, viewRows, outerPx, { minN: 48, maxN: 180 }).forEach(({ q, rz, fill }) => {
      items.push({ rz, draw: () => {
        ctx.beginPath(); ctx.moveTo(q[0][0], q[0][1]);
        for (let j = 1; j < 4; j++) ctx.lineTo(q[j][0], q[j][1]);
        ctx.closePath();
        ctx.fillStyle = fill; ctx.fill();
      } });
    });
  }

  // Uranus's and Neptune's narrow rings: thin, faint lines in the equatorial
  // plane, in short segments so each sorts in depth against the planet.
  if (NARROW_RINGS[primary]) {
    const def = NARROW_RINGS[primary];
    const B = refPoleBasis(def._poleEl || (def._poleEl = { refPoleRaDec: def.pole }));
    const N = 160;
    const ringW = (r, th) => [0, 1, 2].map((k) => r * (Math.cos(th) * B[0][k] + Math.sin(th) * B[1][k]));
    def.rings.forEach((ring) => {
      const q = [];
      for (let k = 0; k <= N; k++) q.push(svProject(ringW(ring.r, (k / N) * 2 * Math.PI)));
      const style = `rgba(200,205,215,${ring.alpha})`;
      for (let k = 0; k < N; k++) {
        const a = q[k], b = q[k + 1];
        items.push({ rz: (a[2] + b[2]) / 2, draw: () => {
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);
          ctx.strokeStyle = style; ctx.lineWidth = ring.w || 1; ctx.stroke();
        } });
      }
    });
  }

  // Moon orbits (one period sampled at the current epoch) + moons.
  systemMoons(primary).concat(observedMoonsAt(primary, t)).forEach((m) => {
    const P = m.elements.periodSiderealDays;
    // v2: v1's 120 steps a period, on a fixed grid kept between frames
    // (pathcache.js): as the date moves, only the samples that enter the
    // window [t, t + P] are computed; ends exact. Rebuilt when moon fixes
    // load (their generation) or the date jumps.
    const at = (tt) => computeSatelliteOffset(m.elements, tt).posAU.map((v) => v * AU_KM);
    const pos = at(t);
    // An observed moon's orbit line stays inside its mapped window where one period fits.
    const win = m.windows && m.windows.find(([a, b]) => t >= a && t <= b);
    const t0 = win ? Math.max(win[0], Math.min(t, win[1] - 0.01 - P)) : t; // the fixes stop just short of win[1]
    const grid = _moonGrid(primary + ':' + m.name)(moonFixesGeneration() + ':' + P, P / 120, t0, t0 + P, at);
    const orbitPts = [at(t0), ...grid, at(t0 + P)].map(svProject);
    strokePath(orbitPts, hexWithAlpha(m.meta.color, 0.35), 1, true);
    paths.push({ name: m.name, color: m.meta.color, segments: [orbitPts] }); // v2
    const [sx, sy, rz] = svProject(pos);
    const rTrue = m.meta.radiusKm / cam.sys.kmPerPx;
    const r = rTrue >= 3 ? rTrue : 5;
    hits.push({ x: sx, y: sy, r: Math.max(r, 10), rz, kind: "moon", name: m.name, bodyR: r });
    items.push({ rz, draw: () => {
      if (rTrue >= 3) {
        const ok = sphereDraw({ sx, sy, r, color: m.meta.color, light: lightWorld, viewRows, cacheKey: 'sys:' + m.name,
          axes: moonAxesAt(m, t), textureName: m.name });
        if (!ok) drawBody(sx, sy, r, m.meta.color, false, ...light2d);
        drawAtmosphere(ctx, m.name, sx, sy, r);
      }
      else drawSmallBodyMarker(sx, sy, rTrue, r, m.meta.color);
      if (opts.labels === false) return; // v2
      ctx.fillStyle = "rgba(232,237,247,0.85)";
      ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(m.name, sx + r + 4, sy - r - 2);
    } });
  });

  // Mission tours. Full path mode: the whole tour faint, brighter +/- 30
  // days. Current-orbit mode: only the revolution in progress
  // (apoapsis to apoapsis). Either way the past stretch is bright, the
  // stretch ahead dimmer, and the spacecraft is marked.
  // v2: that is for the craft not selected; in mission mode they are dimmed
  // (dimOf). The selected one has the orbit it is on strong and the one before
  // duller (revolutions apoapsis to apoapsis too); no older or later ones, which
  // for a tour of hundreds would cover the planet's system. Drawn even when it
  // isn't in the system at t: before arrival its first orbit is the current one,
  // after the end its last.
  const WINDOW = 30;
  getPlanetTours(primary).forEach((tour) => {
    const active = t >= tour.tStart && t <= tour.tEnd;
    const selected = tour.key === selectedFlightKey; // v2
    const dim = dimOf(tour.key); // v2
    if (!active && !showAll && !selected) return;
    // v2: [t, x, y, z] samples stroked, cut at the planned spans' edges.
    const strokeTimed = (list, alpha, lw, layered) => splitSamples(tour.key, list).map((run) => {
      const pts = run.pts.map((p) => svProject([p[1], p[2], p[3]]));
      strokePath(pts, hexWithAlpha(tour.color, alpha), lw, layered, run.planned);
      if (run.planned) pts.planned = true;
      return pts;
    });
    if (selected) {
      const segments = [];
      for (const [from, to, level] of orbitWindows(tourApoTimes(tour), t, onlyCurrent)) {
        if (level === 2) continue; // older and later orbits
        const a = Math.max(from, tour.tStart), b = Math.min(to, tour.tEnd);
        if (!(b > a)) continue;
        let pts = tourSlice(tour, a, b);
        const off = level === 0 && active && tourOffsetKm(tour, t);
        if (off) { // through the craft itself, not the chord past it
          const i = tourIndexAt(pts, t);
          pts = [...pts.slice(0, i), [t, ...off], ...pts.slice(i)];
        }
        strokeTimed(pts, ORBIT_ALPHA[level], ORBIT_WIDTH[level]).forEach((q) => { q.level = level; segments.push(q); });
      }
      paths.push({ name: tour.name, flightKey: tour.key, color: tour.color, segments });
    } else if (!active || !svCurrentOrbitOnly) {
      const segments = strokeTimed(tour.pts, (active ? 0.10 : 0.06) * dim, 1, true);
      paths.push({ name: tour.name, flightKey: tour.key, color: tour.color, segments }); // v2
    }
    if (!active) return;
    const [wa, wb] = svCurrentOrbitOnly ? tourCurrentOrbitWindow(tour, t) : [t - WINDOW, t + WINDOW];
    const segs = []; // v2
    (selected ? [] : [[wa, t, 0.95, 1.6], [t, wb, svCurrentOrbitOnly ? 0.45 : 0.35, 1.2]]).forEach(([a, b, alpha, lw]) => {
      const pts = [];
      const off = tourOffsetKm(tour, t);
      // The upcoming stretch starts at the spacecraft itself, not at the
      // next sample after it -- otherwise the gap ahead is never drawn.
      if (off && a === t) pts.push([t, ...off]);
      // v2: binary search for the window instead of scanning the whole tour
      for (let k = tourIndexAt(tour.pts, a); k < tour.pts.length && tour.pts[k][0] <= b; k++) {
        pts.push(tour.pts[k]);
      }
      if (off && b === t) pts.push([t, ...off]);
      segs.push(...strokeTimed(pts, alpha * dim, lw));
    });
    if (!selected) paths.push({ name: tour.name, flightKey: tour.key, color: tour.color, segments: segs }); // v2
    // Flyby markers near the current time.
    tour.events.forEach((ev) => {
      if (ev.kind !== 'flyby' || ev.t < wa - 0.01 || ev.t > wb + 0.01) return;
      const [sx, sy] = svProject(ev.pos);
      ctx.save();
      ctx.translate(sx, sy); ctx.rotate(Math.PI / 4);
      ctx.strokeStyle = hexWithAlpha(tour.color, 0.9 * dim);
      ctx.strokeRect(-4, -4, 8, 8);
      ctx.restore();
      if (dim < 1) return; // v2: no event labels for dimmed missions
      flybys.push({ x: sx, y: sy, key: tour.key, body: ev.moon, t: ev.t, altKm: ev.altKm });
      if (opts.labels === false) return;
      ctx.fillStyle = hexWithAlpha(tour.color, 0.9);
      ctx.font = "11px system-ui, sans-serif";
      placeBeside(ev.moon, sx, sy); // date and distance: a tap (ui/taps.js)
    });
    const off = tourOffsetKm(tour, t);
    if (off) {
      const [sx, sy, rz] = svProject(off);
      const rKm = Math.hypot(...off);
      hits.push({ x: sx, y: sy, r: 10, rz, kind: "flight", key: tour.key, bodyR: 3.5 });
      items.push({ rz, draw: () => {
        ctx.save(); ctx.globalAlpha = dim; // v2
        ctx.fillStyle = tour.color;
        ctx.beginPath(); ctx.arc(sx, sy, 3.5, 0, 2 * Math.PI); ctx.fill();
        ctx.fillStyle = "rgba(232,237,247,0.95)";
        ctx.font = "12px system-ui, sans-serif";
        if (opts.labels !== false) placeLabel(`${tour.name}  ${(rKm / meta.radiusKm).toFixed(1)} ${meta.unit}`, sx + 7, sy - 6);
        ctx.restore();
      } });
    }
  });

  // v2 (engine 0.13.0): sub-craft released in this system (Cassini > Huygens,
  // docs/ux-plan.md 3.9). From separation the sub-craft follows its own path
  // (drawn up to now while it flies, kept a day after it lands); once landed
  // it is a hollow marker on its moon's surface, moving with the moon.
  getPlanetTours(primary).forEach((tour) => {
    for (const sc of subcraftInSystem(tour.key, primary)) {
      const st = subcraftStateKm(tour.key, sc.key, t);
      if (!st || st.primary !== primary || st.phase === 'orbit') continue; // engine 0.22.0: orbit phases are drawn with the orbiters
      const dim = dimOf(tour.key);
      const name = sc.shortName || sc.name || sc.key; // v2: the craft's short label
      const landedMs = sc.landed ? Date.parse(sc.landed.t) : Infinity;
      if (st.phase !== 'landed' || dateFromDaysSinceJ2000(t).getTime() < landedMs + 86400000) {
        const list = subcraftPathKm(tour.key, sc.key).filter((p) => p[0] <= t).concat([[t, ...st.offsetKm]]);
        const segments = splitSamples(tour.key, list).map((run) => {
          const pts = run.pts.map((p) => svProject([p[1], p[2], p[3]]));
          strokePath(pts, hexWithAlpha(tour.color, 0.8 * dim), 1.2, false, run.planned);
          if (run.planned) pts.planned = true;
          return pts;
        });
        paths.push({ name, flightKey: tour.key, color: tour.color, segments });
      }
      const [sx, sy, rz] = svProject(st.offsetKm);
      hits.push({ x: sx, y: sy, r: 10, rz, kind: "flight", key: tour.key, bodyR: 3 });
      const ended = sc.end && sc.end.relayEnded && Date.parse(sc.end.relayEnded) <= dateFromDaysSinceJ2000(t).getTime();
      const label = st.phase === 'landed' ? `${name}  on ${st.body}${ended ? ' (signal ended)' : ''}`
        : st.phase === 'descent' ? `${name}  descending` : name;
      items.push({ rz, draw: () => {
        ctx.save(); ctx.globalAlpha = dim;
        ctx.strokeStyle = tour.color; ctx.fillStyle = tour.color; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(sx, sy - 4); ctx.lineTo(sx + 4, sy + 3); ctx.lineTo(sx - 4, sy + 3); ctx.closePath();
        if (st.phase === 'landed') ctx.stroke(); else ctx.fill();
        ctx.fillStyle = "rgba(232,237,247,0.9)";
        ctx.font = "11px system-ui, sans-serif";
        if (opts.labels !== false && dim >= 1) placeLabel(label, sx + 7, sy + 12);
        ctx.restore();
      } });
    }
  });

  // Fitted orbiters: the current orbit (one revolution centered on now)
  // and the spacecraft. Close in, the label gives altitude, not radii.
  getPlanetOrbiters(primary).forEach((orb) => {
    const ph = orbiterPhaseAt(orb, t);
    if (!ph) return;
    const dim = dimOf(orb.key); // v2
    // Sampled evenly in eccentric anomaly, not time: an eccentric
    // orbit (Akatsuki e≈0.9) whips through periapsis in a sliver of
    // its period, which even time steps draw as a few long chords.
    const el = ph.elements, P = el.periodSiderealDays, e = el.e || 0;
    const rad = Math.PI / 180;
    const Mnow = (el.M0Deg + 360 * (t - ph.epochDays) / P) * rad;
    let Enow = Mnow;
    for (let it = 0; it < 30; it++) Enow -= (Enow - e * Math.sin(Enow) - Mnow) / (1 - e * Math.cos(Enow));
    // v2: v1's 200 steps of E, on a fixed grid of the unwrapped E kept
    // between frames (pathcache.js); the window [Enow - pi, Enow + pi]
    // slides with the date, ends exact. Rebuilt for a new phase.
    const M0 = el.M0Deg * rad;
    const atE = (E) => orbiterOffsetKm(ph, ph.epochDays + ((E - e * Math.sin(E)) - M0) / (2 * Math.PI) * P);
    const grid = _orbiterGrid(orb.craftKey ? orb.key + ':' + orb.craftKey : orb.key)(ph, (2 * Math.PI) / 200, Enow - Math.PI, Enow + Math.PI, atE);
    const pts = [atE(Enow - Math.PI), ...grid, atE(Enow + Math.PI)].map(svProject);
    // v2 (engine 0.22.0): a calculated track (Mio from the separation
    // state, not fitted to tracking) is dashed, as calculated paths are.
    if (orb.calculated) { ctx.save(); ctx.setLineDash([5, 4]); }
    const planned = !orb.calculated && isPlannedAt(orb.key, t); // v2: the ring is this date's orbit
    // v2: the selected craft's ring is its current orbit: at full strength.
    const sel = orb.key === opts.selectedFlightKey;
    strokePath(pts, hexWithAlpha(orb.color, (sel ? ORBIT_ALPHA[0] : 0.6) * dim), sel ? ORBIT_WIDTH[0] : 1.2, false, planned);
    if (sel) pts.level = 0;
    if (planned) pts.planned = true;
    if (orb.calculated) { ctx.restore(); pts.estimate = true; }
    paths.push({ name: orb.name, flightKey: orb.key, color: orb.color, segments: [pts] }); // v2
    const pos = orbiterOffsetKm(ph, t);
    const [sx, sy, rz] = svProject(pos);
    const rKm = Math.hypot(...pos);
    hits.push({ x: sx, y: sy, r: 10, rz, kind: "flight", key: orb.key, bodyR: 3.5 });
    // v2: no height below the ground (a path that runs through the centre of the planet).
    const where = rKm < meta.radiusKm ? ''
      : rKm < 4 * meta.radiusKm
      ? `${Math.round(rKm - meta.radiusKm).toLocaleString()} km up`
      : `${(rKm / meta.radiusKm).toFixed(1)} ${meta.unit}`;
    items.push({ rz, draw: () => {
      ctx.save(); ctx.globalAlpha = dim; // v2
      ctx.fillStyle = orb.color;
      ctx.beginPath(); ctx.arc(sx, sy, 3.5, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = "rgba(232,237,247,0.95)";
      ctx.font = "12px system-ui, sans-serif";
      if (opts.labels !== false) placeLabel(`${orb.name}  ${where}${orb.calculated ? ' (calculated)' : ''}`.trim(), sx + 7, sy - 6);
      ctx.restore();
    } });
  });

  // v2 (P3.1b): the Earth system's L-points and Earth-bound craft.
  if (primary === 'Earth') drawEarthNeighbourhood({ t, opts, dimOf, strokePath, placeLabel, items, hits, paths, meta, jx, jy });

  compositeLayers(); // the layered paths go under the discs, like the rest
  items.sort((a, b) => b.rz - a.rz).forEach((it) => it.draw());
  // Over the disc: a dark halo, then the path at full strength, so it
  // reads against a bright planet.
  ctx.save();
  ctx.lineCap = "round";
  // Each segment is re-stroked exactly as it was first drawn: a path
  // in front of the planet should look the same as anywhere else, not
  // brighter. (Boosting these to full opacity turned pale moon orbits
  // white across a sunlit disc, and painted every faint perijove pass of
  // a full tour as a bright line.) Only the strong spacecraft paths
  // (alpha >= 0.6) get a thin dark halo so they read against the
  // planet's bright face.
  const segAlpha = styleAlpha;
  const dots = (g, d) => { g.setLineDash(d ? d.dash : []); g.lineDashOffset = d ? d.from : 0; }; // v2
  frontSegs.forEach(([x0, y0, x1, y1, style, lw, base, d]) => {
    if (base < 0.6) return;
    dots(ctx, d);
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
    ctx.strokeStyle = "rgba(5,8,16,0.45)"; ctx.lineWidth = lw + 2; ctx.stroke();
  });
  // Faint background paths (a full tour's other orbits, alpha < 0.3)
  // aren't re-stroked at all: a tour like Juno's passes in front of the
  // planet over a hundred times, and even faint copies stack into a
  // solid wedge across the disc.
  // Faint-but-visible ones (moon orbits) go through layers too, so an
  // edge-on stack of them doesn't become a bright bar across the planet.
  frontSegs.forEach(([x0, y0, x1, y1, style, lw, base, d]) => {
    const a = segAlpha(style);
    if (base < 0.3) return;
    const g = base < 0.6 ? layerFor(a) : ctx;
    g.lineCap = "round";
    dots(g, d);
    g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1);
    g.strokeStyle = base < 0.6 ? style.replace(/,\s*[\d.]+\)$/, ",1)") : style;
    g.lineWidth = lw; g.stroke();
    dots(g, null);
  });
  ctx.restore();
  compositeLayers();

  // Scale bar (its place first: the Sun marker keeps clear of it).
  // v2: inside the visible rectangle (insets).
  const barKm = niceKm(cam.sys.kmPerPx * 120);
  const barPx = barKm / cam.sys.kmPerPx;
  const x0 = viewW - cam.insets.right - barPx - 24, y0 = viewH - cam.insets.bottom - 28;
  markerObstacles.push({ l: x0, t: y0 - 20, r: viewW - cam.insets.right, b: y0 + 4 });
  const sun = drawSystemSunMarker(primary, primaryHelio, jx, jy, !!opts.sunStats);
  ctx.strokeStyle = "rgba(232,237,247,0.7)"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 + barPx, y0);
  ctx.moveTo(x0, y0 - 4); ctx.lineTo(x0, y0 + 4); ctx.moveTo(x0 + barPx, y0 - 4); ctx.lineTo(x0 + barPx, y0 + 4);
  ctx.stroke();
  ctx.fillStyle = "rgba(232,237,247,0.8)"; ctx.font = "11px system-ui, sans-serif";
  const barText = `${barKm.toLocaleString()} km (${(barKm / meta.radiusKm).toFixed(barKm < meta.radiusKm * 10 ? 1 : 0)} ${meta.unit})`;
  // v2: kept inside the view (v1 let it run off the right edge).
  ctx.fillText(barText, Math.min(x0, viewW - cam.insets.right - ctx.measureText(barText).width - 6), y0 - 8);
  // v2: v1's systemScaleReadout DOM line is the shell's (km per px is
  // camera.state.sys.kmPerPx).
  return { hits, paths, flybys, sun };
}

// v2: frameFlight in a system: fit the primary and the flight's current
// revolution (a tour's apoapsis-to-apoapsis window, else the whole tour; an
// orbiter's current orbit) into the visible rectangle. Returns false when
// the flight has no planet-centred data here yet.
export function fitSystemFlight(camera, primary, key, t) {
  const pts = [[0, 0, 0]];
  const m = primary === 'Earth' ? null : systemMissionFor(primary, key, t); // engine 0.22.0
  if (primary === 'Earth') {
    // v2 (P3.1b): the craft's near-Earth path within +/-30 days, else all of it.
    const raw = getRaw(key);
    if (!raw || pathPending(raw) || !coastsReady(key)) return false;
    const ep = earthPath(key).pts.filter(Boolean);
    let win = ep.filter((p) => Math.abs(p[0] - t) <= EARTH_WINDOW_DAYS);
    if (!win.length) win = ep;
    win.forEach((p) => pts.push([p[1], p[2], p[3]]));
    const c = earthCraftKm(key, t);
    if (c) pts.push(c);
  } else if (!m) return false;
  else if (m.kind === 'tour') {
    const active = t >= m.tStart && t <= m.tEnd;
    const [a, b] = active ? tourCurrentOrbitWindow(m, t) : [m.tStart, m.tEnd];
    for (const p of m.pts) if (p[0] >= a && p[0] <= b) pts.push([p[1], p[2], p[3]]);
  } else {
    const ph = orbiterPhaseAt(m, t) || m.phases[m.phases.length - 1];
    const P = ph.elements.periodSiderealDays;
    for (let k = 0; k <= 72; k++) pts.push(orbiterOffsetKm(ph, t + (k / 72) * P));
  }
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const p of pts) {
    const [rx, ry] = camera.rotateWorld(p[0], p[1], p[2]);
    x0 = Math.min(x0, rx); x1 = Math.max(x1, rx); y0 = Math.min(y0, ry); y1 = Math.max(y1, ry);
  }
  const R = systemPrimary(primary).radiusKm * 3;
  const bw = Math.max(x1 - x0, R), bh = Math.max(y1 - y0, R);
  const kmPerPx = Math.max(bw / camera.visibleW(), bh / camera.visibleH()) / 0.9;
  camera.sys.kmPerPx = Math.max(SYS_MIN_KM_PER_PX, Math.min(SYS_MAX_KM_PER_PX, kmPerPx));
  camera.sys.panX = -((x0 + x1) / 2) / camera.sys.kmPerPx;
  camera.sys.panY = ((y0 + y1) / 2) / camera.sys.kmPerPx;
  return true;
}

/* =========================================================================
   v2 (P3.1b): EARTH SYSTEM (new; v1 had no Earth view, docs/TODO.md
   "Earth system view"). Since 2026-11-28 the Solar System view hides craft
   while they're bound to a body, so Earth parking orbits and L1/L2 stays
   showed nowhere. Here, in Earth's frame (km, ecliptic J2000, like every
   system view): the Moon (drawn by drawSystemFrame as Earth's moon),
   Sun-Earth L1/L2 (and L4/L5 direction is off-scale, not drawn),
   Earth-Moon L1/L2/L4/L5 when zoomed in enough, and every craft within
   EARTH_NEAR_KM of Earth: geocentric_orbit legs, stays at Earth_L1/L2, and
   the near-Earth stretch of any leg (departures, flybys, returns).
   Positions are the engine's (flightPositionAt minus Earth's position), so
   what's drawn is the same trajectory the Solar System view uses.
========================================================================= */
// A craft counts as in Earth's neighbourhood within twice the engine's
// Earth-system radius (EARTH_SYSTEM_AU, just past L1/L2): ~3.3 million km.
export const EARTH_NEAR_KM = 2 * EARTH_SYSTEM_AU * AU_KM;
const EARTH_WINDOW_DAYS = 30; // v1's full-path tour window, either side of now
const EARTH_GEO_STEPS_PER_DAY = 48; // parking orbits: >= ~13 samples per 7 h revolution, then refined

function earthHelio(t) { return computeStateVector(PLANET_ELEMENTS.Earth, t).pos; }
function helioToEarthKm(p, t) {
  const e = earthHelio(t);
  return [(p[0] - e[0]) * AU_KM, (p[1] - e[1]) * AU_KM, (p[2] - e[2]) * AU_KM];
}

// What the craft is doing at t, from its leg boundaries: 'leg' on a
// lambert / geocentric_orbit leg (or a flat flight in transit), 'L1'/'L2'
// parked at a Sun-Earth point (a loiter there, or held at one between or
// after legs), else null (before launch, after the end, or parked at some
// other body). Mirrors computeMultiLegPosition's dispatch; the L-point
// position itself then comes from sunPlanetLagrangeKm, not the per-day
// cached getBodyPositionAtDays (see engine/planetocentric.js).
function earthStateAt(key, t) {
  const raw = getRaw(key);
  if (!raw || pathPending(raw)) return null;
  const lc = lastContactDays(key);
  if (lc !== null && t > lc + 1e-6) return null;
  const { launchDays, arrivalDays } = getFlightDates(key);
  if (t < launchDays) return null;
  if (!isMultiLeg(raw)) return t <= arrivalDays ? 'leg' : null;
  const bs = getLegBoundaries(key);
  for (const b of bs) {
    if ((b.type === 'lambert' || b.type === 'geocentric_orbit') && t >= b.dDays && t <= b.aDays) return 'leg';
    if ((b.type === 'planetocentric' || b.type === 'planet_stay') && t >= b.dDays && t <= b.aDays) return null;
    if (b.type === 'loiter' && b.dDays !== null && t >= b.dDays && t <= b.aDays) return EARTH_LPOINTS[b.location] || null;
  }
  // Between or after legs: held at the last body reached.
  const lam = bs.filter((b) => b.type === 'lambert');
  let last = null;
  for (const b of lam) if (b.aDays <= t) last = b;
  const held = last ? raw.legs[last.index].toBody : null;
  return (typeof held === 'string' && EARTH_LPOINTS[held]) || null;
}

// Craft position in km from Earth's centre at t, or null.
// v2 (P3.1c): data/catalog/launch_sites.json as the view's assets passed it
// (render never fetches), for the departure models; null: sites unknown.
let launchTable = null;
export function setLaunchSites(table) { launchTable = table || null; }
// The flight's physical departure (engine getDepartureModel), or null.
export function departureOf(key) {
  const raw = getRaw(key);
  if (!raw || pathPending(raw)) return null;
  try { return getDepartureModel(key, { table: launchTable }); } catch (err) { return null; }
}

export function earthCraftKm(key, t) {
  // v2 (P3.1c): launch to hand-off comes from the departure model.
  const dep = departureOf(key);
  if (dep && t >= dep.tCover0 && t <= dep.tEnd) return dep.posKm(t);
  const st = earthStateAt(key, t);
  if (!st) return null;
  if (st !== 'leg') return sunPlanetLagrangeKm('Earth', t)[st];
  const p = flightPositionAt(key, t);
  return p ? helioToEarthKm(p, t) : null;
}

// Calculated stretches in days, [[a, b], ...]: what the Solar System view
// dashes (a leg or a whole flight flagged `estimate`), and the departure of a
// flight with no trajectory data (engine getDepartureModel `calculated`).
function calculatedSpans(key, dep) {
  const raw = getRaw(key);
  const spans = dep && dep.calculated ? [[dep.tL, dep.tEnd]] : [];
  if (!isMultiLeg(raw)) return raw.estimate ? [[-Infinity, Infinity]] : spans;
  getLegBoundaries(key).forEach((b, i) => {
    // A departure from a calculated first leg can start before the leg does.
    if (raw.legs[b.index].estimate) spans.push([i === 0 && dep ? Math.min(dep.tL, b.dDays) : b.dDays, b.aDays]);
  });
  return spans;
}
const isCalculatedAt = (spans, t) => spans.some(([a, b]) => t >= a && t <= b);

// A run of path points cut where calculated stretches begin and end:
// [{calculated, pts}]. p.calc marks the chord that ends at p (earthPath).
function splitCalculated(list) {
  const out = [];
  for (let i = 1; i < list.length; i++) {
    const calculated = !!list[i].calc;
    let cur = out[out.length - 1];
    if (!cur || cur.calculated !== calculated) out.push((cur = { calculated, pts: [list[i - 1]] }));
    cur.pts.push(list[i]);
  }
  return out;
}

// A flight's near-Earth path, sampled once per registry version: [t, x, y,
// z] in km, null between runs. Each lambert / geocentric_orbit leg is
// stepped (parking orbits every 30 min) and bisected near Earth until the
// midpoint sits within ~0.2 deg of the chord, seen from Earth (v1's
// getPlanetTours refinement); far from Earth nothing is refined or kept.
const _earthPathCache = {}, NO_PATH = { pts: [], calc: [], ascent: null };
export function earthPath(key) {
  const v = getVersion(key) + ':' + planetFixesGeneration(); // planet-fix chunks move Earth (PL1)
  const c = _earthPathCache[key];
  if (c && c.v === v && c.table === launchTable) return c;
  if (!coastsReady(key)) return NO_PATH; // not kept: made when its last coast is in
  const raw = getRaw(key);
  const spans = [];
  if (isMultiLeg(raw)) {
    getLegBoundaries(key).forEach((b) => {
      if ((b.type === 'lambert' || b.type === 'geocentric_orbit') && b.aDays > b.dDays) spans.push([b.dDays, b.aDays, b.type === 'geocentric_orbit']);
    });
  } else {
    const { launchDays, arrivalDays } = getFlightDates(key);
    if (Number.isFinite(arrivalDays) && arrivalDays > launchDays) spans.push([launchDays, arrivalDays, false]);
  }
  const KEEP = 1.5 * EARTH_NEAR_KM;
  const at = (t) => { const p = flightPositionAt(key, t); return p ? [t, ...helioToEarthKm(p, t)] : null; };
  const r = (p) => Math.hypot(p[1], p[2], p[3]);
  const raw_pts = [];
  const refine = (a, b, depth) => {
    const m = at((a[0] + b[0]) / 2);
    if (!m) { raw_pts.push(b); return; }
    if (r(a) > KEEP && r(b) > KEEP && r(m) > KEEP) { raw_pts.push(b); return; }
    const dx = m[1] - (a[1] + b[1]) / 2, dy = m[2] - (a[2] + b[2]) / 2, dz = m[3] - (a[3] + b[3]) / 2;
    if (depth < 12 && Math.hypot(dx, dy, dz) > 0.004 * Math.max(r(m), 2000)) {
      refine(a, m, depth + 1); refine(m, b, depth + 1);
    } else raw_pts.push(b);
  };
  spans.forEach(([t0, t1, geo]) => {
    const N = geo ? Math.max(16, Math.ceil((t1 - t0) * EARTH_GEO_STEPS_PER_DAY)) : 64;
    let prev = at(t0);
    if (!prev) return;
    raw_pts.push(null, prev);
    for (let k = 1; k <= N; k++) {
      const cur = at(t0 + (k / N) * (t1 - t0));
      if (!cur) { prev = null; break; }
      refine(prev, cur, 0);
      prev = cur;
    }
  });
  // Keep the near points (one point past the edge either side, so a line
  // leaves the view instead of stopping short), breaks elsewhere.
  const pts = [];
  for (let i = 0; i < raw_pts.length; i++) {
    const p = raw_pts[i];
    const near = (q) => q && r(q) <= KEEP;
    if (p && (near(p) || near(raw_pts[i - 1]) || near(raw_pts[i + 1]))) pts.push(p);
    else if (pts.length && pts[pts.length - 1] !== null) pts.push(null);
  }
  // v2 (P3.1c): from launch to hand-off, the departure model replaces the
  // leg (which starts at Earth's centre); the ascent is kept apart (dashed).
  // The line runs on from the departure into the flight's own path (the two
  // meet at tEnd), unless the path itself breaks there.
  const dep = departureOf(key);
  let out = pts, ascent = null;
  if (dep) {
    const sm = dep.samples();
    ascent = sm.ascent.filter(Boolean);
    // A departure with no arc of its own (geo, injection) ends with the
    // ascent: the path starts from that point.
    const fl = sm.flight.filter(Boolean).map((p) => p.slice()); // copies: marked below
    const head = fl.length ? fl : [[dep.tEnd, ...dep.posKm(dep.tEnd)]];
    const i = pts.findIndex((p) => p && p[0] > dep.tEnd);
    out = i < 0 ? head : head.concat(i > 0 && pts[i - 1] ? [] : [null], pts.slice(i));
  }
  const calc = calculatedSpans(key, dep);
  for (let i = 1; i < out.length; i++) {
    const p = out[i - 1], q = out[i];
    if (p && q) q.calc = isCalculatedAt(calc, (p[0] + q[0]) / 2);
  }
  return (_earthPathCache[key] = { v, pts: out, ascent, calc, table: launchTable });
}

function drawEarthNeighbourhood({ t, opts, dimOf, strokePath, placeLabel, items, hits, paths, meta, jx, jy }) {
  const selectedFlightKey = opts.selectedFlightKey || null;
  const labelsOn = opts.labels !== false;
  const RE = meta.radiusKm;
  const I = cam.insets;
  const vis = { l: I.left, t: I.top, r: viewW - I.right, b: viewH - I.bottom };
  const onScreen = (x, y) => x >= vis.l && x <= vis.r && y >= vis.t && y <= vis.b;
  // A label that would run off the right of the visible area goes left of its marker.
  const fitX = (text, x, gap) => { const w = ctx.measureText(text).width; return x + w > vis.r - 4 ? x - gap - w : x; };
  const diamond = (x, y, size, stroke) => {
    ctx.save(); ctx.translate(x, y); ctx.rotate(Math.PI / 4);
    ctx.strokeStyle = stroke; ctx.lineWidth = 1.2; ctx.strokeRect(-size / 2, -size / 2, size, size);
    ctx.restore();
  };

  // Earth-Moon L-points: only once the Moon's orbit spans enough pixels to
  // keep them apart (a faint guide; nothing parks at them here).
  if (MOON_ORBIT_PX() > 90) {
    const em = earthMoonLagrangeKm(t);
    ['L1', 'L2', 'L4', 'L5'].forEach((k) => {
      const [x, y] = svProject(em[k]);
      if (!onScreen(x, y)) return;
      diamond(x, y, 6, 'rgba(201,201,201,0.45)');
      if (labelsOn) { ctx.fillStyle = 'rgba(201,201,201,0.55)'; ctx.font = '10px system-ui, sans-serif'; ctx.fillText('EM-' + k, x + 6, y - 5); }
    });
  }

  // Sun-Earth L1/L2: a diamond on screen, an edge marker pointing at it
  // off screen ("L1 · 1.50M km").
  const se = sunPlanetLagrangeKm('Earth', t);
  Object.entries(EARTH_LPOINTS).forEach(([bodyKey, k]) => {
    const [x, y, rz] = svProject(se[k]);
    const dKm = Math.hypot(...se[k]);
    const text = `Sun–Earth ${k} · ${(dKm / 1e6).toFixed(2)}M km`;
    if (onScreen(x, y)) {
      diamond(x, y, 9, 'rgba(159,180,216,0.9)');
      if (labelsOn) { ctx.fillStyle = 'rgba(159,180,216,0.9)'; ctx.font = '11px system-ui, sans-serif'; placeLabel(text, fitX(text, x + 8, 16), y + 14); }
      hits.push({ x, y, r: 10, rz, kind: 'lpoint', key: bodyKey, bodyR: 4.5 });
      // The diamond, its label, and room for a parked craft's label above it.
      ctx.font = '12px system-ui, sans-serif';
      const w = Math.max(ctx.measureText(text).width, 200), lx = fitX('x'.repeat(Math.ceil(w / 6)), x + 8, 16);
      markerObstacles.push({ l: Math.min(x - 10, lx - 4), t: y - 24, r: Math.max(x + 10, lx + w + 4), b: y + 20 });
      return;
    }
    // Clamp onto the visible rectangle along the ray from Earth, 90 px in:
    // L1 is always sunward, so this keeps it inside the Sun marker (44 px in).
    const M = 90;
    const ox = Math.min(vis.r - M, Math.max(vis.l + M, jx)), oy = Math.min(vis.b - M, Math.max(vis.t + M, jy));
    let dx = x - ox, dy = y - oy;
    const len = Math.hypot(dx, dy) || 1; dx /= len; dy /= len;
    let s = Infinity;
    if (dx > 0) s = Math.min(s, (vis.r - M - ox) / dx); else if (dx < 0) s = Math.min(s, (vis.l + M - ox) / dx);
    if (dy > 0) s = Math.min(s, (vis.b - M - oy) / dy); else if (dy < 0) s = Math.min(s, (vis.t + M - oy) / dy);
    if (!isFinite(s)) return;
    const ex = ox + dx * s, ey = oy + dy * s;
    ctx.save();
    ctx.fillStyle = 'rgba(159,180,216,0.85)';
    ctx.beginPath();
    ctx.moveTo(ex + dx * 7, ey + dy * 7);
    ctx.lineTo(ex - dy * 5 - dx * 3, ey + dx * 5 - dy * 3);
    ctx.lineTo(ex + dy * 5 - dx * 3, ey - dx * 5 - dy * 3);
    ctx.closePath(); ctx.fill();
    if (labelsOn) {
      ctx.font = '11px system-ui, sans-serif';
      const w = ctx.measureText(`${k} · ${(dKm / 1e6).toFixed(2)}M km`).width;
      const lx = Math.min(vis.r - w - 4, Math.max(vis.l + 4, ex - w / 2 - dx * (w / 2 + 10)));
      const ly = Math.min(vis.b - 4, Math.max(vis.t + 12, ey - dy * 16 + 4));
      ctx.fillText(`${k} · ${(dKm / 1e6).toFixed(2)}M km`, lx, ly);
    }
    ctx.restore();
  });

  // Craft: every flight in Earth's neighbourhood now, plus the selected
  // one wherever it is (its whole near-Earth history, faint).
  const shown = [];
  for (const key of listFlights()) {
    const raw = getRaw(key);
    if (!raw || pathPending(raw)) continue;
    const pos = earthCraftKm(key, t);
    const near = pos && Math.hypot(...pos) <= EARTH_NEAR_KM;
    if (near || key === selectedFlightKey) shown.push({ key, raw, pos: near ? pos : null });
  }
  // v2: where the orbits of a path around Earth begin, kept with its samples.
  const earthOrbits = (path) => path.orbits || (path.orbits = orbitStarts(path.pts, { breakDays: EARTH_WINDOW_DAYS }));
  shown.forEach(({ key, raw, pos }) => {
    const color = flightColor(key);
    const dim = dimOf(key);
    const { pts: ep, calc } = earthPath(key);
    const dep = departureOf(key);
    const project = (list) => list.map((p) => svProject([p[1], p[2], p[3]]));
    const runs = (a, b) => { // [[t,x,y,z]...] runs inside [a, b]
      const out = []; let cur = [];
      for (const p of ep) {
        if (!p || p[0] < a || p[0] > b) { if (cur.length) out.push(cur); cur = []; continue; }
        cur.push(p);
      }
      if (cur.length) out.push(cur);
      return out; // a run of one point draws nothing unless the craft joins it
    };
    const segs = [];
    // v2 (P3.1c): the estimated ascent, dashed (powered flight isn't
    // modelled; see engine/departure.js), when it's in the window drawn.
    const asc = earthPath(key).ascent;
    // v2: the selected craft's current orbit of Earth and the one before it.
    const selected = key === selectedFlightKey;
    const windows = selected ? orbitWindows(earthOrbits(earthPath(key)), t, !!opts.currentOrbitOnly).filter((w) => w[2] < 2) : null;
    // The ascent belongs to the first orbit.
    const first = windows && windows.find((w) => w[0] === -Infinity);
    if (asc && asc.length > 1 && (selected ? !!first : pos && asc[0][0] >= t - EARTH_WINDOW_DAYS && asc[0][0] <= t + EARTH_WINDOW_DAYS)) {
      const q = project(asc);
      const alpha = selected ? ORBIT_ALPHA[first[2]] : t >= asc[0][0] ? 0.9 : 0.45;
      ctx.save(); ctx.setLineDash([4, 3]);
      ctx.strokeStyle = hexWithAlpha(color, alpha * dim); ctx.lineWidth = 1.4;
      ctx.beginPath(); q.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
      ctx.restore();
      q.estimate = true;
      if (selected) q.level = first[2];
      segs.push(q);
    }
    // v2: a calculated stretch is dashed, as in the Solar System view; the rest
    // is cut at the planned spans' edges (planned.js).
    const stroke = (list, alpha, lw, layered, level) => splitCalculated(list).forEach(({ calculated, pts }) => {
      (calculated ? [{ pts }] : splitSamples(key, pts)).forEach((part) => {
        const q = project(part.pts);
        strokePath(q, hexWithAlpha(color, alpha * dim), lw, layered, part.planned, calculated);
        if (calculated) q.estimate = true; // the hover glow dashes it too
        if (part.planned) q.planned = true;
        if (level !== undefined) q.level = level;
        segs.push(q);
      });
    });
    // The stretch touching now goes through the craft itself, however far
    // apart the samples are there (not across a break in the path, and not on
    // the climb, which is drawn apart). Only a run that goes on past its end
    // does: one that stops at a break, however near in time, isn't the craft's.
    const onLeg = !!pos && earthStateAt(key, t) === 'leg' && !(dep && t < dep.tI);
    const goesOn = (p, dir) => !!ep[ep.indexOf(p) + dir];
    const nowPoint = (before) => { const now = [t, ...pos]; now.calc = isCalculatedAt(calc, (before + t) / 2); return now; };
    if (selected) {
      for (const [from, to, level] of windows) {
        runs(from, to).forEach((run) => {
          if (onLeg && level === 0) {
            const i = run.findIndex((p) => p[0] > t), last = run[run.length - 1];
            if (i > 0) run.splice(i, 0, nowPoint(run[i - 1][0]));
            else if (i < 0 && goesOn(last, 1)) run.push(nowPoint(last[0]));
            else if (i === 0 && goesOn(run[0], -1)) run.unshift([t, ...pos]);
          }
          stroke(run, ORBIT_ALPHA[level], ORBIT_WIDTH[level], false, level);
        });
      }
    } else if (pos) {
      // Past stretch bright, the stretch ahead dimmer (v1's tour styling).
      [[t - EARTH_WINDOW_DAYS, t, 0.95, 1.6], [t, t + EARTH_WINDOW_DAYS, 0.45, 1.2]].forEach(([a, b, alpha, lw]) => {
        runs(a, b).forEach((run) => {
          if (onLeg) {
            const last = run[run.length - 1];
            if (b === t && goesOn(last, 1)) run.push(nowPoint(last[0]));
            if (a === t && goesOn(run[0], -1)) run.unshift([t, ...pos]);
          }
          stroke(run, alpha, lw);
        });
      });
    }
    if (segs.length) paths.push({ name: raw.name, flightKey: key, color, segments: segs });
    if (!pos) return;
    const [sx, sy, rz] = svProject(pos);
    const rKm = Math.hypot(...pos);
    const st = earthStateAt(key, t);
    const where = st && st !== 'leg' ? `at ${st}`
      : rKm < RE ? '' // v2: below the ground, so no height
      : rKm < 4 * RE ? `${Math.round(rKm - RE).toLocaleString()} km up`
      : rKm < 100 * RE ? `${(rKm / RE).toFixed(1)} ${meta.unit}`
      : `${Math.round(rKm / 1000).toLocaleString()} thousand km`;
    hits.push({ x: sx, y: sy, r: 10, rz, kind: 'flight', key, bodyR: 3.5 });
    items.push({ rz, draw: () => {
      ctx.save(); ctx.globalAlpha = dim;
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(sx, sy, 3.5, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = 'rgba(232,237,247,0.95)';
      ctx.font = '12px system-ui, sans-serif';
      const label = `${raw.name}  ${where}`.trim();
      if (labelsOn && (dim === 1)) placeLabel(label, fitX(label, sx + 7, 14), sy - 6);
      ctx.restore();
    } });
  });
}
// Radius of the Moon's orbit on screen, px.
function MOON_ORBIT_PX() { return 384400 / cam.sys.kmPerPx; }
