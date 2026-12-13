// helio.js -- the heliosphere scope (F21): v1's heliosphere view, drawn.
// Ported from v1 src/js/app.js: helioProject/helioStroke/helioLabel
// (9358-9381), drawHelioBoundary (9430-9449), openHelioView's starting
// scale (9454) and drawHelioFrame (9522-9628). Port, don't rewrite: bodies
// are v1's; every change is marked "v2:". The data (paths, crossings,
// boundary shapes) is engine/helio.js. The view never fetches: it names
// what it lacks (helioNeeds) and the shell loads it.
import {
  getRaw, listFlights, getFlightDates, isMultiLeg, computeMultiLegPosition, pathPending,
  computeStateVector, computeSmallBodyState, PLANET_ELEMENTS, PLANET_META, SMALL_BODIES,
  flightColor, daysSinceJ2000, parseFlightDate, unplannedSilences, isSilentAt,
  HELIO_CUTOFF_AU, HELIO_STYLE, helioFlights, helioPathPoints, helioPositionAt, helioInnerPath,
  helioRadiusFrac, helioCircle, helioShape, helioSurfacePoint,
} from '../../../engine/index.js';
import { hexWithAlpha, ESTIMATE_DASH } from './draw.js';

// v1 openHelioView: scale = 0.40 x the short side, panY -20.
export function defaultHelioScale(w, h) { return Math.min(w, h) * 0.40; }
export const HELIO_MIN_SCALE = 80, HELIO_MAX_SCALE = 20000; // v1 wheel/pinch clamps

// v2: what the scope needs: the helio tier (part 'helio') and the path of
// every flight that has one (its inner path comes from its legs).
export function helioNeeds() {
  const paths = [], parts = [];
  let helioMissing = false;
  for (const key of listFlights()) {
    const raw = getRaw(key);
    if (!raw || !(raw.files && raw.files.helio)) continue;
    if (!raw.heliospherePath) helioMissing = true;
    if (pathPending(raw)) paths.push(key);
  }
  if (helioMissing) parts.push({ key: '', part: 'helio' });
  return { paths, parts };
}

// v2: projection on the camera (cam.helio: v1's helioView scale/pan).
function helioProject(cam, p) {
  const r = Math.hypot(p[0], p[1], p[2]);
  const k = r > 0 ? helioRadiusFrac(r) / r : 0;
  const [x, y, z] = cam.rotateWorld(p[0] * k, p[1] * k, p[2] * k);
  return [cam.centerX() + cam.helio.panX + x * cam.helio.scale, cam.centerY() + cam.helio.panY - y * cam.helio.scale, z];
}
export { helioProject };

// Draws the frame at t; returns click targets [{key, x, y}].
export function drawHelioFrame(ctx, cam, t, { selectedFlightKey = null } = {}) {
  const hits = [];
  const project = (p) => helioProject(cam, p);
  function helioStroke(points, color, alpha, width, dash) {
    if (points.length < 2) return;
    ctx.save();
    ctx.strokeStyle = hexWithAlpha(color, alpha);
    ctx.lineWidth = width;
    ctx.setLineDash(dash || []);
    ctx.beginPath();
    points.forEach((p, i) => { const [x, y] = project(p); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); });
    ctx.stroke();
    ctx.restore();
  }
  function helioLabel(text, p, color, dx = 6, dy = -6) {
    const [x, y] = project(p);
    ctx.fillStyle = color;
    ctx.font = "11px system-ui, sans-serif";
    ctx.fillText(text, x + dx, y + dy);
  }
  function drawHelioBoundary(kind) {
    const shape = helioShape(kind);
    if (!shape) return;
    const color = HELIO_STYLE[kind].color;
    const RMAX = 260; // stop the open tail here
    for (let k = 0; k < 6; k++) {           // meridians from the nose back
      const phi = k * Math.PI / 3, pts = [];
      for (let th = 0; th <= 1.9; th += 0.04) {
        const p = helioSurfacePoint(shape, th, phi);
        if (Math.hypot(...p) > RMAX) break;
        pts.push(p);
      }
      helioStroke(pts, color, 0.14, 1);
    }
    [0.5, 1.0, 1.5].forEach((th) => {         // rings around the nose axis
      const pts = [];
      for (let i = 0; i <= 96; i++) pts.push(helioSurfacePoint(shape, th, 2 * Math.PI * i / 96));
      helioStroke(pts, color, 0.22, 1);
    });
  }

  // Distance rings (log scale) in the ecliptic plane.
  [1, 10, 100].forEach((r) => {
    helioStroke(helioCircle(r), "#9aa4b8", 0.18, 1);
    helioLabel(`${r} AU`, [r * Math.cos(-0.5), r * Math.sin(-0.5), 0], "rgba(154,164,184,0.55)", 4, 12);
  });
  // Outer planets' orbits; the inner planets sit inside the 1-10 AU
  // band and are left out.
  ["Jupiter", "Saturn", "Uranus", "Neptune"].forEach((name) => {
    const P = 365.25 * Math.pow(PLANET_ELEMENTS[name].a, 1.5), pts = [];
    for (let i = 0; i <= 180; i++) pts.push(computeStateVector(PLANET_ELEMENTS[name], t + P * i / 180).pos);
    helioStroke(pts, PLANET_META[name].color, 0.35, 1);
    const cur = computeStateVector(PLANET_ELEMENTS[name], t).pos;
    const [x, y] = project(cur);
    ctx.fillStyle = PLANET_META[name].color;
    ctx.beginPath(); ctx.arc(x, y, 2.5, 0, 2 * Math.PI); ctx.fill();
    helioLabel(name, cur, "rgba(200,206,220,0.7)");
  });
  // Pluto's orbit: the edge of the familiar Solar System.
  {
    const el = SMALL_BODIES.pluto.elements, P = 365.25 * Math.pow(el.a, 1.5), pts = [];
    for (let i = 0; i <= 240; i++) pts.push(computeSmallBodyState(el, t + P * i / 240).pos);
    helioStroke(pts, SMALL_BODIES.pluto.meta.color, 0.45, 1);
    const cur = computeSmallBodyState(el, t).pos;
    helioLabel("Pluto's orbit", cur, "rgba(200,190,170,0.75)");
  }
  // The Sol view's edge for far craft.
  helioStroke(helioCircle(HELIO_CUTOFF_AU), "#9aa4b8", 0.45, 1, [2, 4]);
  helioLabel(`Solar System view edge, ${HELIO_CUTOFF_AU.toFixed(1)} AU`, [0, -HELIO_CUTOFF_AU, 0], "rgba(154,164,184,0.7)", 4, 14);
  drawHelioBoundary("ts");
  drawHelioBoundary("hp");
  // Sun.
  {
    const [x, y] = project([0, 0, 0]);
    ctx.fillStyle = "#ffd27a";
    ctx.beginPath(); ctx.arc(x, y, 4, 0, 2 * Math.PI); ctx.fill();
  }
  // Far craft: inner path faint, outer path solid to measuredUntil,
  // dashed after; marker at the current date.
  helioFlights().forEach((key) => {
    const raw = getRaw(key);
    if (pathPending(raw)) return; // v2: the inner path needs the legs (requested)
    const color = flightColor(key), hp = helioPathPoints(key);
    const inner = helioInnerPath(key).map((x) => x[1]);
    helioStroke(inner, color, 0.35, 1);
    const tm = daysSinceJ2000(parseFlightDate(hp.measuredUntil));
    // Solid where tracked; dashed after measuredUntil and during
    // unplanned silences (cut exactly at their edges).
    const t0 = hp._t[0], t1 = hp._t[hp._t.length - 1];
    const samples = hp.points.map((p, i) => [hp._t[i], [p[1], p[2], p[3]]]);
    unplannedSilences(key).concat([[tm, tm]]).forEach(([a, b]) => [a, b].forEach((x) => {
      if (x > t0 && x < t1) { const q = helioPositionAt(key, x); if (q) samples.push([x, q]); }
    }));
    samples.sort((u, v) => u[0] - v[0]);
    const runs = [];
    for (let i = 1; i < samples.length; i++) {
      const mid = (samples[i - 1][0] + samples[i][0]) / 2;
      const dash = mid > tm || isSilentAt(key, mid);
      const cur = runs[runs.length - 1];
      if (!cur || cur.dash !== dash) runs.push({ dash, pts: [samples[i - 1][1], samples[i][1]] });
      else cur.pts.push(samples[i][1]);
    }
    if (inner.length && runs.length) runs[0].pts.unshift(inner[inner.length - 1]);
    runs.forEach((r) => (r.dash ? helioStroke(r.pts, color, 0.75, 1.4, ESTIMATE_DASH) : helioStroke(r.pts, color, 0.95, 1.6)));
    let p = helioPositionAt(key, t);
    if (!p && t <= hp._t[0]) {
      const { launchDays } = getFlightDates(key);
      if (t >= launchDays) p = isMultiLeg(raw) ? computeMultiLegPosition(key, t) : null;
    }
    if (p && p.every(Number.isFinite)) {
      const [x, y] = project(p);
      // v2: the selected (followed) craft gets a slightly larger marker.
      const sel = key === selectedFlightKey;
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(x, y, sel ? 5.5 : 4, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255,0.8)"; ctx.lineWidth = sel ? 1.5 : 1; ctx.stroke();
      helioLabel(`${raw.name}  ${Math.hypot(...p).toFixed(1)} AU`, p, "#e8ecf4", 8, -8);
      hits.push({ key, x, y, r: Math.hypot(...p), pos: p });
    }
  });
  // Measured crossings.
  ["ts", "hp"].forEach((kind) => {
    const shape = helioShape(kind);
    if (!shape) return;
    shape.crossings.forEach((c) => {
      const [x, y] = project(c.p);
      ctx.save();
      ctx.fillStyle = HELIO_STYLE[kind].color;
      ctx.translate(x, y); ctx.rotate(Math.PI / 4);
      ctx.fillRect(-3.5, -3.5, 7, 7);
      ctx.restore();
      const who = c.flight === "voyager_1" ? "V1" : "V2";
      // Left of the marker, right-aligned, so it doesn't sit on the
      // craft's own label (drawn to the right).
      ctx.save();
      ctx.textAlign = "right";
      helioLabel(`${c.label} · ${who} ${c.date} · ${c.au} AU`, c.p, hexWithAlpha(HELIO_STYLE[kind].color, 0.9), -8, 4);
      ctx.restore();
    });
  });
  return hits;
}
