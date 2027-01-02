// stays.js -- time spent at a body on the way (v2, new; no v1 code). Between
// two stretches around the Sun a craft may orbit a body for months: Dawn at
// Vesta. The Solar System view doesn't draw the craft there (boundBodyAt), and
// its path had a gap, as if it were broken. The stretch is drawn along the
// body's own orbit, in the body's colour and with long dashes (user,
// 2027-01-01). A calculated path's dashes are shorter, in the craft's colour.
// Time at the start or the end of a mission leaves no gap, so it isn't drawn.
import { getRaw, getVersion, isMultiLeg, coastsReady, boundBodyAt, getLegBoundaries, getBodyPositionAtDays, PLANET_META, SMALL_BODIES } from '../../../engine/index.js';

export const STAY_DASH = [10, 4];
const MIN_DAYS = 30; // shorter is a pass, not a stay (as in the engine's boundBodyAt)
const STEP_DAYS = 4;
const BRIGHT = 150; // a dark body (Bennu) is lifted to this, or its line can't be seen on the sky
const NONE = [];
const cache = new Map(); // key -> {v, out}

// A body's name as boundBodyAt gives it, a Lagrange point's by its planet.
const bodyOf = (name) => name.replace(/_L[1-5]$/, '');
function colorOf(name) {
  const b = PLANET_META[bodyOf(name)] || (SMALL_BODIES[name] && SMALL_BODIES[name].meta);
  const rgb = [1, 3, 5].map((i) => parseInt((b ? b.color : '#a7b1c8').slice(i, i + 2), 16));
  const f = Math.max(1, BRIGHT / Math.max(...rgb));
  return '#' + rgb.map((c) => Math.round(c * f).toString(16).padStart(2, '0')).join('');
}

// [{from, to, body, color}] in days; worked out once per version of the flight's data.
export function staysOf(key) {
  const raw = getRaw(key), v = getVersion(key);
  const hit = cache.get(key);
  if (hit && hit.v === v) return hit.out;
  if (!isMultiLeg(raw) || !coastsReady(key)) return NONE;
  const cuts = [...new Set(getLegBoundaries(key).flatMap((b) => [b.dDays, b.aDays]).filter((t) => t !== null))].sort((a, b) => a - b);
  const spans = [];
  for (let i = 1; i < cuts.length; i++) {
    const body = boundBodyAt(key, (cuts[i - 1] + cuts[i]) / 2), last = spans[spans.length - 1];
    if (last && last.body === body) last.to = cuts[i];
    else spans.push({ from: cuts[i - 1], to: cuts[i], body });
  }
  const first = spans.findIndex((s) => !s.body), end = spans.findLastIndex((s) => !s.body);
  const out = spans.filter((s, i) => s.body && i > first && i < end && s.to - s.from >= MIN_DAYS);
  for (const s of out) s.color = colorOf(s.body);
  cache.set(key, { v, out });
  return out;
}

// The body's way through the stay, sampled once. Sampled again if the body has
// moved since: its corrections can arrive after the flight.
function samplesOf(s) {
  const mid = (s.from + s.to) / 2, now = getBodyPositionAtDays(s.body, mid);
  if (s.pts && now.every((x, k) => x === s.at[k])) return s.pts;
  const n = Math.max(8, Math.ceil((s.to - s.from) / STEP_DAYS));
  s.at = [...now];
  s.pts = Array.from({ length: n + 1 }, (_, i) => { const t = s.from + (i / n) * (s.to - s.from); return [t, ...getBodyPositionAtDays(s.body, t)]; });
  return s.pts;
}

// Draw the stays inside [from, to]; style(color) sets the line. Gives the
// screen points back, for hover and taps.
export function drawStays(ctx, worldToScreen, key, from, to, style) {
  const segments = [];
  for (const s of staysOf(key)) {
    const a = Math.max(s.from, from), b = Math.min(s.to, to);
    if (!(b > a)) continue;
    const at = (t) => [t, ...getBodyPositionAtDays(s.body, t)];
    const kept = samplesOf(s);
    const pts = (a === s.from && b === s.to ? kept : [at(a), ...kept.filter((p) => p[0] > a && p[0] < b), at(b)])
      .map((p) => worldToScreen(p[1], p[2], p[3]));
    ctx.save();
    style(s.color);
    ctx.setLineDash(STAY_DASH);
    ctx.beginPath();
    pts.forEach(([x, y], i) => { if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    ctx.stroke();
    ctx.restore();
    pts.stay = s.body; pts.color = s.color;
    segments.push(pts);
  }
  return segments;
}
