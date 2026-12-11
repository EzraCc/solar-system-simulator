// The planet-system scope (state.scope === 'system:<Primary>'), ported from
// v1 src/js/app.js:
//   PLANET SYSTEM VIEW header, SYSTEM_DEFAULT_EXTENT_KM, NARROW_RINGS 8925-8962
//   openSystemView's starting zoom                                    9236-9239
//   drawSmallBodyMarker 9715-9724, niceKm 9922-9926, systemFollowKm 9928-9937
//   drawSystemSunMarker 9955-10054 (obstacles: the view insets in v2)
//   drawSystemFrame     10056-10398
// Physics (systemPrimary, systemMoons, getPlanetTours, getPlanetOrbiters,
// planetocentricStateAt, orbiterPhaseAt, ...) come only from the engine
// (engine/planetocentric.js). The v1 panel (buildSystemPanel, info card,
// DOM readouts) is the shell's job; drawing, framing and hit targets live here.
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
  systemPrimary, systemMoons, findOuterMoon, getPlanetTours, getPlanetOrbiters, getSystemMissions,
  missionOffsetKm, orbiterPhaseAt, orbiterOffsetKm, planetocentricStateAt, tourCurrentOrbitWindow,
  computeSatelliteOffset, refPoleBasis, iauBodyAxes, moonAxesAt, dateFromDaysSinceJ2000,
  BODY_ROTATION, SMALL_BODIES, AU_KM, SYSTEM_VIEW_PRIMARIES,
} from '../../../engine/index.js';
import {
  hexWithAlpha, drawBody, drawAtmosphere, LIMB_DARKENING, bodyRingsForShader, SATURN_RINGS, SATURN_POLE,
} from './draw.js';
import { SYS_MIN_KM_PER_PX, SYS_MAX_KM_PER_PX } from './camera.js';

export { SYSTEM_VIEW_PRIMARIES };

// Starting half-width of the view (km) where the outermost moon would make
// the planet a speck (Saturn's Iapetus, Neptune's Nereid at up to 9.6
// million km) or there are no moons at all.
export const SYSTEM_DEFAULT_EXTENT_KM = { Mercury: 16000, Venus: 90000, Mars: 26000, Saturn: 1.45e6, Uranus: 650000, Neptune: 420000, Pluto: 60000 };
// Default playback speed (days per second) on entering each system.
// v2: exported for the shell (the clock is not render's); render doesn't use it.
export const SYSTEM_DEFAULT_SPEED = { Mercury: 0.0417, Venus: 0.25, Mars: 0.0417, Jupiter: 0.25, Saturn: 0.25, Uranus: 0.25, Neptune: 0.25, Pluto: 0.0417 };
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

// v2: the primary's body name as the rest of v2 uses it (lockedBody, pick
// keys): Pluto is SMALL_BODIES.pluto.name in the solar view.
export function systemBodyKey(primary) {
  return primary === 'Pluto' ? SMALL_BODIES.pluto.name : primary;
}
// v2: 'system:Jupiter' -> 'Jupiter' (null for any other scope).
export function scopePrimary(scope) {
  const m = /^system:(.+)$/.exec(scope || '');
  return m && SYSTEM_VIEW_PRIMARIES.includes(m[1]) ? m[1] : null;
}

// v1 openSystemView: the starting zoom. v2: over the visible rectangle
// (insets), not the whole canvas.
export function defaultKmPerPx(primary, visW, visH) {
  const moons = systemMoons(primary);
  const outer = SYSTEM_DEFAULT_EXTENT_KM[primary] || moons.reduce((m, x) => Math.max(m, x.elements.aKm), 0) || 2e6;
  return (outer * 1.15) / (Math.min(visW, visH) / 2);
}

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
    const m = findOuterMoon(primary, f.body);
    return m ? computeSatelliteOffset(m.elements, t).posAU.map((v) => v * AU_KM) : null;
  }
  const m = getSystemMissions(primary).find((x) => x.key === f.flight);
  return m ? missionOffsetKm(m, t) : null;
}

// v2: the view insets as the Sun marker's obstacles (v1 measured its DOM
// panels, systemViewObstacles).
function systemViewObstacles() {
  const I = cam.insets, rects = [];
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
// the Sun lies behind the view plane.
function drawSystemSunMarker(primary, primaryHelio, px, py) {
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
  // The label (built here so its size is known while placing).
  const zAU = primaryHelio[2];
  const tilt = Math.asin(Math.max(-1, Math.min(1, rz))) * 180 / Math.PI;
  const lines = [`Sun · ${dist.toFixed(2)} AU`,
    `${primary} ${Math.abs(zAU).toFixed(2)} AU ${zAU >= 0 ? "N" : "S"} of ecliptic`];
  if (Math.abs(tilt) >= 10) lines.push(`${Math.abs(tilt).toFixed(0)}° ${rz > 0 ? "behind" : "toward you"}`);
  ctx.save();
  ctx.font = "11px system-ui, sans-serif";
  const w = Math.max(...lines.map((l) => ctx.measureText(l).width));
  ctx.restore();
  const obstacles = systemViewObstacles();
  const hit = (l, t, r, b) => obstacles.some((o) =>
    r > o.l - PAD && l < o.r + PAD && b > o.t - PAD && t < o.b + PAD);
  const blocked = (x, y) => {
    const right = x > viewW / 2;
    const lbl = right ? [x - 44 - w, x - 36] : [x + 36, x + 44 + w];
    // 28 px half-size: the glyph plus its ecliptic axis arrows (AX = 24).
    return hit(x - 28, y - 28, x + 28, y + 28) ||
      hit(lbl[0], y - 6 * lines.length - 8, lbl[1], y + 7 * lines.length + 4);
  };
  let k = s;
  while (k > 0 && blocked(ox + dx * k, oy + dy * k)) k -= 6;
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
}

// v2: which data a system needs at t that isn't merged yet: the path of a
// flight that may be there (to find its planet_stay windows), its 'sys'
// legs while it's in the system (or always, for the selected flight), and
// the orbit-year file covering t for fitted orbiters. Returns
// { paths: [key], parts: [{key, part:'sys', primary} | {key, part:'orbit', primary, years}] }.
export function systemNeeds(primary, t, selectedFlightKey) {
  const paths = [], parts = [];
  const year = String(dateFromDaysSinceJ2000(t).getUTCFullYear());
  for (const key of listFlights()) {
    const raw = getRaw(key);
    if (!raw) continue;
    const selected = key === selectedFlightKey;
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
    if (sysFiles.orbit && sysFiles.orbit[year] && !orbitYearLoaded(raw, primary, year)) {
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
//     selectedFlightKey, dimOthers (mission mode), showAll, currentOrbitOnly,
//     labels }
// Returns { hits, paths }: hits [{x, y, r, rz, kind:'primary'|'moon'|'flight', name|key, bodyR}]
// (v1's systemView.hits, plus the drawn radius) and paths in the solar
// view's renderedPaths shape ({name, flightKey, color, segments}).
export function drawSystemFrame(c, camera, opts) {
  ctx = c; cam = camera; viewW = cam.viewW; viewH = cam.viewH;
  dpr = opts.dpr || 1; sphereGL = opts.sphereGL || null;
  const t = opts.t;
  const primary = opts.primary;
  const svCurrentOrbitOnly = opts.currentOrbitOnly !== false; // v1 default: on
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
  const [lx, ly] = rotateWorld(-primaryHelio[0] / dist, -primaryHelio[1] / dist, -primaryHelio[2] / dist);
  const lm = Math.hypot(lx, ly) || 1;
  const lightX = lx / lm, lightY = -ly / lm;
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

  // Click targets for this frame (see handleSystemClick).
  // v2: returned to solar.js, which turns them into pick() candidates.
  const hits = [];
  const paths = []; // v2: drawn paths, for pick() and the hover glow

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
      const ok = sphereDraw({ sx: jx, sy: jy, r: jr, color: meta.color, light: lightWorld, viewRows,
        axes: rot ? iauBodyAxes(rot, t) : null, textureName: primary, flattening: rot ? rot.flattening : 0,
        rings: bodyRingsForShader(primary), limb: LIMB_DARKENING[primary] || 0 });
      if (!ok) drawBody(jx, jy, jr, meta.color, false, lightX, lightY);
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
  const strokePath = (pts, style, lw, layered) => {
    if (pts.length < 2) return;
    const g = layered ? layerFor(styleAlpha(style)) : ctx;
    g.beginPath();
    g.moveTo(pts[0][0], pts[0][1]);
    for (let k = 1; k < pts.length; k++) g.lineTo(pts[k][0], pts[k][1]);
    g.strokeStyle = layered ? style.replace(/,\s*[\d.]+\)$/, ",1)") : style;
    g.lineWidth = lw; g.stroke();
    const rr = (jr + 3) * (jr + 3);
    for (let k = 1; k < pts.length; k++) {
      const p = pts[k - 1], q = pts[k];
      if (p[2] >= jz || q[2] >= jz) continue;
      const dp = (p[0] - jx) ** 2 + (p[1] - jy) ** 2, dq = (q[0] - jx) ** 2 + (q[1] - jy) ** 2;
      if (dp < rr || dq < rr) frontSegs.push([p[0], p[1], q[0], q[1], style, lw]);
    }
  };

  // Saturn's rings, in sectors so each sorts in depth against the planet
  // (the far half goes behind the disc, the near half in front).
  if (primary === "Saturn") {
    const B = refPoleBasis(SATURN_POLE);
    const pole = B[2];
    const N = 180;
    const dot3 = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
    const ringW = (r, th) => [0, 1, 2].map((k) => r * (Math.cos(th) * B[0][k] + Math.sin(th) * B[1][k]));
    // Saturn's shadow on the rings: a point is shadowed when it lies on
    // the night side and within the planet's (oblate) cross-section seen
    // from the Sun.
    const Req = meta.radiusKm, Rpol = Req * (1 - BODY_ROTATION.Saturn.flattening);
    const inShadow = (w) => {
      const sL = dot3(w, lightWorld);
      if (sL >= 0) return 0;
      const perp = [w[0] - sL * lightWorld[0], w[1] - sL * lightWorld[1], w[2] - sL * lightWorld[2]];
      const pp = dot3(perp, pole);
      const pe2 = Math.max(0, dot3(perp, perp) - pp * pp);
      return pe2 / (Req * Req) + (pp * pp) / (Rpol * Rpol) < 1 ? 1 : 0;
    };
    // Seen from the side the Sun isn't on, the rings glow only by light
    // scattered through them: much dimmer. Brightness also falls as the
    // Sun's elevation above the ring plane drops (zero at equinox).
    const sunUp = dot3(pole, lightWorld), viewUp = dot3(pole, viewRows[2]);
    const litSide = Math.sign(sunUp) === Math.sign(viewUp);
    const bright = (litSide ? 1 : 0.4) * (0.45 + 0.55 * Math.min(1, Math.abs(sunUp) / 0.4));
    SATURN_RINGS.forEach((ring) => {
      for (let k = 0; k < N; k++) {
        const th0 = (k / N) * 2 * Math.PI, th1 = ((k + 1.04) / N) * 2 * Math.PI;
        const w = [ringW(ring.r0, th0), ringW(ring.r1, th0), ringW(ring.r1, th1), ringW(ring.r0, th1)];
        const q = w.map(svProject);
        const rz = (q[0][2] + q[1][2] + q[2][2] + q[3][2]) / 4;
        const shade = (inShadow(w[0]) + inShadow(w[1]) + inShadow(w[2]) + inShadow(w[3])) / 4;
        const f = bright * (1 - 0.92 * shade);
        const fill = `rgba(${Math.round(216 * f)},${Math.round(200 * f)},${Math.round(160 * f)},${ring.alpha * (0.6 + 0.4 * (1 - shade))})`;
        items.push({ rz, draw: () => {
          ctx.beginPath(); ctx.moveTo(q[0][0], q[0][1]);
          for (let j = 1; j < 4; j++) ctx.lineTo(q[j][0], q[j][1]);
          ctx.closePath();
          ctx.fillStyle = fill; ctx.fill();
        } });
      }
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
  systemMoons(primary).forEach((m) => {
    const P = m.elements.periodSiderealDays;
    const orbitPts = [];
    for (let k = 0; k <= 120; k++) {
      orbitPts.push(svProject(computeSatelliteOffset(m.elements, t + (k / 120) * P).posAU.map((v) => v * AU_KM)));
    }
    strokePath(orbitPts, hexWithAlpha(m.meta.color, 0.35), 1, true);
    paths.push({ name: m.name, color: m.meta.color, segments: [orbitPts] }); // v2
    const pos = computeSatelliteOffset(m.elements, t).posAU.map((v) => v * AU_KM);
    const [sx, sy, rz] = svProject(pos);
    const rTrue = m.meta.radiusKm / cam.sys.kmPerPx;
    const r = rTrue >= 3 ? rTrue : 5;
    hits.push({ x: sx, y: sy, r: Math.max(r, 10), rz, kind: "moon", name: m.name, bodyR: r });
    items.push({ rz, draw: () => {
      if (rTrue >= 3) {
        const ok = sphereDraw({ sx, sy, r, color: m.meta.color, light: lightWorld, viewRows,
          axes: moonAxesAt(m, t), textureName: m.name });
        if (!ok) drawBody(sx, sy, r, m.meta.color, false, lightX, lightY);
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
  // v2: the selected flight is drawn even when it isn't in the system at t
  // (its whole tour, faint, like v1's "Show other missions' paths"), and
  // in mission mode every other mission is dimmed (dimOf).
  const WINDOW = 30;
  getPlanetTours(primary).forEach((tour) => {
    const active = t >= tour.tStart && t <= tour.tEnd;
    const selected = tour.key === selectedFlightKey; // v2
    const dim = dimOf(tour.key); // v2
    if (!active && !showAll && !selected) return;
    if (!active || !svCurrentOrbitOnly) {
      const pts = tour.pts.map((p) => svProject([p[1], p[2], p[3]]));
      strokePath(pts, hexWithAlpha(tour.color, (active ? 0.10 : selected ? 0.22 : 0.06) * dim), 1, true);
      paths.push({ name: tour.name, flightKey: tour.key, color: tour.color, segments: [pts] }); // v2
    }
    if (!active) return;
    const [wa, wb] = svCurrentOrbitOnly ? tourCurrentOrbitWindow(tour, t) : [t - WINDOW, t + WINDOW];
    const segs = []; // v2
    [[wa, t, 0.95, 1.6], [t, wb, svCurrentOrbitOnly ? 0.45 : 0.35, 1.2]].forEach(([a, b, alpha, lw]) => {
      const pts = [];
      const st = planetocentricStateAt(tour.key, t);
      // The upcoming stretch starts at the spacecraft itself, not at the
      // next sample after it -- otherwise the gap ahead is never drawn.
      if (st && a === t) pts.push(svProject(st.offsetKm));
      for (const p of tour.pts) {
        if (p[0] < a || p[0] > b) continue;
        pts.push(svProject([p[1], p[2], p[3]]));
      }
      if (st && b === t) pts.push(svProject(st.offsetKm));
      strokePath(pts, hexWithAlpha(tour.color, alpha * dim), lw);
      segs.push(pts);
    });
    paths.push({ name: tour.name, flightKey: tour.key, color: tour.color, segments: segs }); // v2
    // Flyby markers near the current time.
    tour.events.forEach((ev) => {
      if (ev.kind !== 'flyby' || ev.t < wa - 0.01 || ev.t > wb + 0.01) return;
      const [sx, sy] = svProject(ev.pos);
      ctx.save();
      ctx.translate(sx, sy); ctx.rotate(Math.PI / 4);
      ctx.strokeStyle = hexWithAlpha(tour.color, 0.9 * dim);
      ctx.strokeRect(-4, -4, 8, 8);
      ctx.restore();
      if (opts.labels === false || dim < 1) return; // v2: no event labels for dimmed missions
      ctx.fillStyle = hexWithAlpha(tour.color, 0.9);
      ctx.font = "11px system-ui, sans-serif";
      placeLabel(`${ev.moon} flyby ${ev.date.slice(0, 10)}` +
        (ev.altKm !== undefined ? ` (${ev.altKm.toLocaleString()} km)` : ""), sx + 8, sy + 14);
    });
    const st = planetocentricStateAt(tour.key, t);
    if (st) {
      const [sx, sy, rz] = svProject(st.offsetKm);
      const rKm = Math.hypot(...st.offsetKm);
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
    const pts = [];
    for (let k = 0; k <= 200; k++) {
      const E = Enow - Math.PI + (k / 200) * 2 * Math.PI;
      const dM = (E - e * Math.sin(E)) - Mnow;
      pts.push(svProject(orbiterOffsetKm(ph, t + (dM / (2 * Math.PI)) * P)));
    }
    strokePath(pts, hexWithAlpha(orb.color, 0.6 * dim), 1.2);
    paths.push({ name: orb.name, flightKey: orb.key, color: orb.color, segments: [pts] }); // v2
    const pos = orbiterOffsetKm(ph, t);
    const [sx, sy, rz] = svProject(pos);
    const rKm = Math.hypot(...pos);
    hits.push({ x: sx, y: sy, r: 10, rz, kind: "flight", key: orb.key, bodyR: 3.5 });
    const where = rKm < 4 * meta.radiusKm
      ? `${Math.round(rKm - meta.radiusKm).toLocaleString()} km up`
      : `${(rKm / meta.radiusKm).toFixed(1)} ${meta.unit}`;
    items.push({ rz, draw: () => {
      ctx.save(); ctx.globalAlpha = dim; // v2
      ctx.fillStyle = orb.color;
      ctx.beginPath(); ctx.arc(sx, sy, 3.5, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = "rgba(232,237,247,0.95)";
      ctx.font = "12px system-ui, sans-serif";
      if (opts.labels !== false) placeLabel(`${orb.name}  ${where}`, sx + 7, sy - 6);
      ctx.restore();
    } });
  });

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
  frontSegs.forEach(([x0, y0, x1, y1, style, lw]) => {
    if (segAlpha(style) < 0.6) return;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
    ctx.strokeStyle = "rgba(5,8,16,0.45)"; ctx.lineWidth = lw + 2; ctx.stroke();
  });
  // Faint background paths (a full tour's other orbits, alpha < 0.3)
  // aren't re-stroked at all: a tour like Juno's passes in front of the
  // planet over a hundred times, and even faint copies stack into a
  // solid wedge across the disc.
  // Faint-but-visible ones (moon orbits) go through layers too, so an
  // edge-on stack of them doesn't become a bright bar across the planet.
  frontSegs.forEach(([x0, y0, x1, y1, style, lw]) => {
    const a = segAlpha(style);
    if (a < 0.3) return;
    const g = a < 0.6 ? layerFor(a) : ctx;
    g.lineCap = "round";
    g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1);
    g.strokeStyle = a < 0.6 ? style.replace(/,\s*[\d.]+\)$/, ",1)") : style;
    g.lineWidth = lw; g.stroke();
  });
  ctx.restore();
  compositeLayers();

  drawSystemSunMarker(primary, primaryHelio, jx, jy);

  // Scale bar.
  // v2: inside the visible rectangle (insets).
  const barKm = niceKm(cam.sys.kmPerPx * 120);
  const barPx = barKm / cam.sys.kmPerPx;
  const x0 = viewW - cam.insets.right - barPx - 24, y0 = viewH - cam.insets.bottom - 28;
  ctx.strokeStyle = "rgba(232,237,247,0.7)"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 + barPx, y0);
  ctx.moveTo(x0, y0 - 4); ctx.lineTo(x0, y0 + 4); ctx.moveTo(x0 + barPx, y0 - 4); ctx.lineTo(x0 + barPx, y0 + 4);
  ctx.stroke();
  ctx.fillStyle = "rgba(232,237,247,0.8)"; ctx.font = "11px system-ui, sans-serif";
  ctx.fillText(`${barKm.toLocaleString()} km (${(barKm / meta.radiusKm).toFixed(barKm < meta.radiusKm * 10 ? 1 : 0)} ${meta.unit})`, x0, y0 - 8);
  // v2: v1's systemScaleReadout DOM line is the shell's (km per px is
  // camera.state.sys.kmPerPx).
  return { hits, paths };
}

// v2: frameFlight in a system: fit the primary and the flight's current
// revolution (a tour's apoapsis-to-apoapsis window, else the whole tour; an
// orbiter's current orbit) into the visible rectangle. Returns false when
// the flight has no planet-centred data here yet.
export function fitSystemFlight(camera, primary, key, t) {
  const m = getSystemMissions(primary).find((x) => x.key === key);
  if (!m) return false;
  const pts = [[0, 0, 0]];
  if (m.kind === 'tour') {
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

// v2: names of the bodies drawn in a system (frameBody decides by this).
export function systemBodyNames(primary) {
  return [primary, systemBodyKey(primary)].concat(systemMoons(primary).map((m) => m.name));
}
