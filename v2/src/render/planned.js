// planned.js -- planned stretches (v2, new; no v1 code). A flight's record
// may list `planned: [[from, to], ...]` (ISO, UTC; tools/build_v2_data.py,
// from fix kind 'predicted') and `plannedStated`, the same shape, written in
// the flight file for stretches with no fixes to tell from (a moon tour built
// from a flyby schedule; the build copies it as it is). Inside either, the
// path there follows a plan, not tracking. It is drawn in the craft's own colour, fainter and dotted (user,
// 2026-12-26), and the pane says "planned" while the date is inside a span.
// A calculated (estimate) stretch or an unplanned silence keeps its dash.
// Paths are cut at the spans' edges, as splitBySilence cuts at silences;
// nothing here samples a path.
import { getRaw, parseFlightDate, daysSinceJ2000 } from '../../../engine/index.js';

// Round dots: a zero-length dash with round caps. A dot is as wide as the
// line, so the line is a little wider than the solid one it replaces.
export const DOT_DASH = [0.1, 4.5];
export const DOT_WIDER = 0.8;
export const PLANNED_FADE = 0.75;
// The hover glow is 6 px wide: its dots sit farther apart.
export const PLANNED_GLOW_DASH = [0.1, 11];

const NONE = [];
const cache = new WeakMap(); // record -> {built, stated, out}, out = [[a, b]] in days

export function plannedSpans(key) {
  const raw = getRaw(key);
  if (!raw || !(raw.planned || raw.plannedStated)) return NONE;
  const { planned: built, plannedStated: stated } = raw;
  let hit = cache.get(raw);
  if (!hit || hit.built !== built || hit.stated !== stated) {
    const out = [...(built || []), ...(stated || [])].map((span) => span.map((x) => daysSinceJ2000(parseFlightDate(x))));
    cache.set(raw, (hit = { built, stated, out }));
  }
  return hit.out;
}

export function isPlannedAt(key, t) {
  return plannedSpans(key).some(([a, b]) => t >= a && t <= b);
}

// [t0, t1] cut at the spans' edges: [[a, b, planned], ...].
export function splitByPlanned(key, t0, t1) {
  const spans = plannedSpans(key);
  if (!spans.length) return [[t0, t1, false]];
  const cuts = [t0, t1];
  for (const span of spans) for (const x of span) if (x > t0 && x < t1) cuts.push(x);
  cuts.sort((x, y) => x - y);
  const out = [];
  for (let i = 0; i + 1 < cuts.length; i++) {
    if (cuts[i + 1] > cuts[i]) out.push([cuts[i], cuts[i + 1], isPlannedAt(key, (cuts[i] + cuts[i + 1]) / 2)]);
  }
  return out;
}

// An already sampled path [[t, x, y, z], ...] cut the same way:
// [{planned, pts}]. A span edge between two samples gets an interpolated
// point, shared by the pieces either side. Cut once per list, so a path that
// is kept (a planet tour) isn't walked again each frame.
const cut = new WeakMap(); // list -> {spans, out}
export function splitSamples(key, list) {
  const spans = plannedSpans(key);
  if (!spans.length || list.length < 2) return [{ planned: false, pts: list }];
  const hit = cut.get(list);
  if (hit && hit.spans === spans) return hit.out;
  const out = [];
  cut.set(list, { spans, out });
  let cur = null;
  const add = (p, q, planned) => {
    if (!cur || cur.planned !== planned) out.push((cur = { planned, pts: [p] }));
    cur.pts.push(q);
  };
  for (let i = 1; i < list.length; i++) {
    const p = list[i - 1], q = list[i];
    let prev = p;
    for (const [a, b, planned] of splitByPlanned(key, p[0], q[0])) {
      const f = (b - p[0]) / (q[0] - p[0]);
      const next = b === q[0] ? q : [b, ...[1, 2, 3].map((m) => p[m] + f * (q[m] - p[m]))];
      add(prev, next, planned);
      prev = next;
    }
  }
  return out;
}

// The dotted line style on a context; the caller saves and restores.
export function setDotted(g) {
  g.setLineDash(DOT_DASH);
  g.lineCap = 'round';
  g.lineWidth += DOT_WIDER;
}

// draw() in the planned style, on the context's current colour, width and
// alpha; plain draw() when `planned` is false.
export function strokePlanned(g, planned, draw) {
  if (!planned) return draw();
  g.save();
  setDotted(g);
  g.globalAlpha *= PLANNED_FADE;
  const out = draw();
  g.restore();
  return out;
}
