// helio.js -- heliosphere-layer data: paths, crossings, boundary shapes (no drawing).
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 9266-9311, 9315-9351, 9375-9422.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { getRaw, listFlights, registerCache } from './registry.js';
import { daysSinceJ2000, parseFlightDate } from './time.js';
import { SMALL_BODIES } from './bodies.js';
import { computeFlightPosition, getFlightDates, getSolvedFlight, isMultiLeg, lastContactDays } from './flights.js';
import { computeMultiLegPosition } from './multileg.js';
import { coastsReady } from './coastlegs.js';

/* =========================================================================
   HELIOSPHERE LAYER -- the view above the Solar System view, the way a
   planet-system view sits below it (docs/outer-missions-plan.md §1).

   The Sol view stops far craft at HELIO_CUTOFF_AU (1.1 x Pluto's
   aphelion; their legs end there, tools/build_voyager.py). Here they go
   on: any flight with a `heliospherePath` (tools/build_heliosphere_path.py)
   is drawn from launch out to 2050, solid up to its measuredUntil date
   and dashed after (dashed = projection, §3). Distances use a
   square-root scale so 1 AU and 150 AU both read: a point at r AU sits at
   sqrt(r / 200) of the layer's radius.

   The termination shock and heliopause are drawn through the four places
   the Voyagers crossed them (published dates and distances, positions
   from the craft's own Horizons path), with the nose toward the
   interstellar wind. Away from those crossings the shape is a schematic:
   r(theta, phi) = 2 R0(phi) / (1 + cos theta) about the nose axis, with
   R0 varying smoothly in azimuth so the surface passes through both
   crossings.
   ========================================================================= */
export const HELIO_CUTOFF_AU = (() => {
  const el = SMALL_BODIES.pluto.elements;
  return 1.1 * el.a * (1 + el.e); // 54.514 AU, as in tools/build_voyager.py
})();
export const HELIO_MAX_AU = 200; // the square-root scale reaches the layer's radius here
// Interstellar wind arrives from ecliptic (J2000) longitude 255.6 deg,
// latitude +5.12 deg: IBEX Data Release 9 gives the downwind flow
// direction 75.6 / -5.12 deg (primary interstellar He, 25.4 km/s); the
// heliosphere's nose points upwind, the reverse.
export const HELIO_NOSE = (() => {
  const lon = 255.6 * Math.PI / 180, lat = 5.12 * Math.PI / 180;
  return [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
})();
// Boundary crossings measured by the Voyagers. Distances and dates from
// the papers (docs/CREDITS.md); positions taken from each craft's
// heliospherePath at that date.
export const HELIO_CROSSINGS = [
  { kind: "ts", flight: "voyager_1", date: "2004-12-16", au: 94.0, label: "Termination shock" },
  { kind: "ts", flight: "voyager_2", date: "2007-08-30", au: 83.7, label: "Termination shock" },
  { kind: "hp", flight: "voyager_1", date: "2012-08-25", au: 121.6, label: "Heliopause" },
  { kind: "hp", flight: "voyager_2", date: "2018-11-05", au: 119.0, label: "Heliopause" },
];
export const HELIO_STYLE = {
  ts: { color: "#e0a050", name: "Termination shock", desc: "where the solar wind drops below the speed of sound" },
  hp: { color: "#5ab0ff", name: "Heliopause", desc: "edge of the solar wind; interstellar space beyond" },
};

export function helioFlights() {
  return listFlights().filter((k) => getRaw(k) && getRaw(k).heliospherePath && getRaw(k).heliospherePath.points.length);
}
export function helioPathPoints(key) {
  const hp = getRaw(key).heliospherePath;
  if (!hp._t) hp._t = hp.points.map((p) => daysSinceJ2000(parseFlightDate(p[0])));
  return hp;
}
// Heliocentric position (AU) of a far craft on its heliospherePath at t,
// or null outside the path's span.
export function helioPositionAt(key, t) {
  const hp = helioPathPoints(key), ts = hp._t, P = hp.points;
  const lc = lastContactDays(key);
  if (t < ts[0] || t > ts[ts.length - 1] || (lc !== null && t > lc + 1e-6)) return null;
  let lo = 0, hi = ts.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (ts[m] <= t) lo = m; else hi = m; }
  const f = ts[hi] === ts[lo] ? 0 : (t - ts[lo]) / (ts[hi] - ts[lo]);
  return [1, 2, 3].map((i) => P[lo][i] + (P[hi][i] - P[lo][i]) * f);
}
// Inner path (launch to the Sol-view cutoff), sampled once from the
// flight's own legs.
const _helioInner = registerCache({});
export function helioInnerPath(key) {
  if (_helioInner[key]) return _helioInner[key];
  const { launchDays } = getFlightDates(key);
  const t1 = helioPathPoints(key)._t[0];
  if (!coastsReady(key)) return []; // not kept: made when they are in (engine 0.41.0)
  const pts = [];
  for (let t = launchDays; t <= t1; t += 10) {
    const p = isMultiLeg(getRaw(key)) ? computeMultiLegPosition(key, t) : computeFlightPosition(getSolvedFlight(key), t);
    if (p && p.every(Number.isFinite)) pts.push([t, p]);
  }
  return (_helioInner[key] = pts);
}

export function helioRadiusFrac(r) {
  return Math.sqrt(r / HELIO_MAX_AU);
}

export function helioCircle(rAU, steps = 180) {
  const pts = [];
  for (let i = 0; i <= steps; i++) { const a = 2 * Math.PI * i / steps; pts.push([rAU * Math.cos(a), rAU * Math.sin(a), 0]); }
  return pts;
}

// Nose-axis frame for the boundary surfaces: n (upwind), e1 (toward
// ecliptic north, perpendicular to n), e2 = n x e1.
export const HELIO_FRAME = (() => {
  const n = HELIO_NOSE, zN = [0, 0, 1];
  const d = n[0] * zN[0] + n[1] * zN[1] + n[2] * zN[2];
  let e1 = [zN[0] - d * n[0], zN[1] - d * n[1], zN[2] - d * n[2]];
  const l = Math.hypot(...e1); e1 = e1.map((v) => v / l);
  const e2 = [n[1] * e1[2] - n[2] * e1[1], n[2] * e1[0] - n[0] * e1[2], n[0] * e1[1] - n[1] * e1[0]];
  return { n, e1, e2 };
})();
export function helioAngles(p) {
  const { n, e1, e2 } = HELIO_FRAME;
  const r = Math.hypot(...p);
  const c = (p[0] * n[0] + p[1] * n[1] + p[2] * n[2]) / r;
  const phi = Math.atan2(p[0] * e2[0] + p[1] * e2[1] + p[2] * e2[2], p[0] * e1[0] + p[1] * e1[1] + p[2] * e1[2]);
  return { r, theta: Math.acos(Math.max(-1, Math.min(1, c))), phi };
}
// R0(phi) = A + B cos(phi - phi1), through the two crossings of a kind.
const _helioShape = registerCache({}, 'all');
export function helioShape(kind) {
  if (_helioShape[kind] !== undefined) return _helioShape[kind];
  const cs = HELIO_CROSSINGS.filter((c) => c.kind === kind).map((c) => {
    const p = getRaw(c.flight) && getRaw(c.flight).heliospherePath
      ? helioPositionAt(c.flight, daysSinceJ2000(parseFlightDate(c.date))) : null;
    if (!p) return null;
    const a = helioAngles(p);
    return { ...c, p, phi: a.phi, R0: a.r * (1 + Math.cos(a.theta)) / 2 };
  });
  if (cs.length !== 2 || cs.some((c) => !c)) return (_helioShape[kind] = null);
  const [c1, c2] = cs;
  const oneMinusCos = 1 - Math.cos(c2.phi - c1.phi);
  const B = oneMinusCos > 0.05 ? (c1.R0 - c2.R0) / oneMinusCos : 0;
  const A = oneMinusCos > 0.05 ? c1.R0 - B : (c1.R0 + c2.R0) / 2;
  return (_helioShape[kind] = { A, B, phi1: c1.phi, crossings: cs });
}
export function helioSurfacePoint(shape, theta, phi) {
  const { n, e1, e2 } = HELIO_FRAME;
  const R0 = shape.A + shape.B * Math.cos(phi - shape.phi1);
  const r = 2 * R0 / (1 + Math.cos(theta));
  const s = Math.sin(theta), c = Math.cos(theta), cp = Math.cos(phi), sp = Math.sin(phi);
  return [0, 1, 2].map((i) => r * (c * n[i] + s * (cp * e1[i] + sp * e2[i])));
}
