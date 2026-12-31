// pathcache.js -- sampled paths kept between frames (v2, new; no v1 code).
//
// The views used to resample every drawn path on every frame: an
// unselected flight's +-365-day window (91-300 Kepler evaluations a leg),
// a selected flight's whole path, each moon's orbit line (121 fitted
// positions), each fitted orbiter's ring (201). Measured 2026-12-14 at a
// 4x CPU slowdown (a phone): Voyager 1 selected 42 ms a frame, half of it
// in computeFlightPosition; Saturn's moons 7 ms. Two kinds of cache:
//
//  - legSamples(owner, build): a path that never changes (a solved leg).
//    Sampled once, kept in a WeakMap on the engine's memoized object, so
//    when the engine clears its caches (new data, planet or moon fixes)
//    the samples go with it. sliceSamples() then gives any window of it:
//    the samples inside plus exact end points (two evaluations a frame).
//
//  - slidingGrid(): a window that moves with the date (a moon's next
//    period, an orbiter's current revolution). Samples sit on a fixed
//    grid s_k = k * step of the path parameter (time, or an unwrapped
//    anomaly), so as the date moves the samples that fall out of the
//    window are dropped and the new ones appended; the ones in between
//    are reused. A jump past the window, or a new key (other data),
//    rebuilds it.
//
// Points are world coordinates (AU or km); the views project them each
// frame, since the camera can move without the date moving.

const _legs = new WeakMap();

// {t: number[], p: [x, y, z][]}: build() runs once per owner and kind.
export function legSamples(owner, kind, build) {
  let m = _legs.get(owner);
  if (!m) _legs.set(owner, (m = {}));
  return m[kind] || (m[kind] = build());
}

// The samples with a < t < b, between the exact points at(a) and at(b).
export function sliceSamples(s, a, b, at) {
  const { t, p } = s;
  let lo = 0, hi = t.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (t[mid] <= a) lo = mid + 1; else hi = mid; }
  const out = [at(a)];
  for (let k = lo; k < t.length && t[k] < b; k++) out.push(p[k]);
  out.push(at(b));
  return out;
}

// A window [sa, sb] of grid samples f(k * step); update() returns the
// samples inside it (shared array: copy it to keep it past the frame).
export function slidingGrid() {
  let key = null, i0 = 0, pts = [];
  return function update(k, step, sa, sb, f) {
    const ia = Math.ceil(sa / step), ib = Math.floor(sb / step);
    const i1 = i0 + pts.length - 1;
    if (k !== key || !pts.length || ib < i0 || ia > i1) {
      key = k; i0 = ia; pts = [];
      for (let i = ia; i <= ib; i++) pts.push(f(i * step));
      return pts;
    }
    if (ia > i0) pts.splice(0, ia - i0);                 // forward: drop the stale head
    else if (ia < i0) {                                  // backward: prepend
      const head = [];
      for (let i = ia; i < i0; i++) head.push(f(i * step));
      pts = head.concat(pts);
    }
    i0 = ia;
    let last = i0 + pts.length - 1;
    if (ib < last) { pts.length = ib - i0 + 1; last = ib; }  // backward: drop the tail
    for (let i = last + 1; i <= ib; i++) pts.push(f(i * step)); // forward: append
    return pts;
  };
}

// One sliding grid per name (a moon, an orbiter), created on first use.
export function slidingGrids() {
  const m = new Map();
  return (name) => { let g = m.get(name); if (!g) m.set(name, (g = slidingGrid())); return g; };
}

// ---------------------------------------------------------------- orbits
// The selected craft's path in three strengths (user, 2026-12-31): the orbit
// it is on, the one before, and everything else. Where a path's orbits begin
// is worked out once (orbitStarts); a frame only looks up the date in that
// list (orbitWindows).
export const ORBIT_ALPHA = [0.95, 0.6, 0.28]; // current, previous, older and later
export const ORBIT_WIDTH = [1.6, 1.2, 1];

const APO_MIN_DEG = 270;   // apoapses closer together than this aren't two orbits
const FIRST_MIN_DEG = 180; // nor is one this soon after the start, or before the end
const APO_RISE = 0.002;    // a peak this far above the low before it and the fall after it, not noise
const NO_APO_DEG = 630;    // no apoapsis in this long: cut after each full turn

// samples: [[t, x, y, z] | null, ...] about the central body, in time order;
// null is a break. Returns the times a new orbit starts: at apoapsis, as the
// planet views' tours have it (engine tourCurrentOrbitWindow). A path that
// never comes back round (a transfer, a craft leaving) is one orbit.
// breakDays: what follows a break longer than this is a new orbit (a return to
// Earth; a shorter one is a seam in the path, as at a flyby's closest point),
// and the current one from that long before it: the craft is on its way in.
export function orbitStarts(samples, { breakDays = Infinity } = {}) {
  const starts = []; // {t, sweep (deg from the path's start), fixed}
  let sweep = 0, last = 0, turn = null, prev = null, broken = null, low = Infinity, high = null;
  const add = (t, at, fixed) => { starts.push({ t, sweep: at, fixed }); last = at; turn = null; };
  const dropStub = () => {
    while (starts.length && !starts[starts.length - 1].fixed && sweep - starts[starts.length - 1].sweep < FIRST_MIN_DEG) starts.pop();
  };
  for (const p of samples) {
    if (!p) { if (prev) broken = prev.t; prev = null; continue; }
    const c = { t: p[0], x: p[1], y: p[2], z: p[3], r: Math.hypot(p[1], p[2], p[3]), sweep };
    if (broken !== null) {
      if (c.t - broken > breakDays) { dropStub(); add(c.t - breakDays, sweep, true); low = Infinity; high = null; }
      broken = null;
    }
    if (prev) {
      const cos = (prev.x * c.x + prev.y * c.y + prev.z * c.z) / (prev.r * c.r);
      c.sweep = sweep += Math.acos(Math.max(-1, Math.min(1, cos))) * 180 / Math.PI;
      if (!turn && sweep - last >= 360) turn = { t: c.t, sweep };
    }
    prev = c;
    // the highest point since the last low: an apoapsis once the path has fallen from it
    if (c.r < low) { low = c.r; high = c; } else if (!high || c.r > high.r) high = c;
    if (high.r > low * (1 + APO_RISE) && c.r < high.r * (1 - APO_RISE)) {
      if (high.sweep - last >= (starts.length ? APO_MIN_DEG : FIRST_MIN_DEG)) add(high.t, high.sweep, false);
      low = c.r; high = c;
    }
    if (turn && sweep - last >= NO_APO_DEG) add(turn.t, turn.sweep, false);
  }
  dropStub();
  return starts.map((s) => s.t);
}

// Which orbit t is on: 0 before the first start (and before launch), the last
// one after the end.
export function orbitIndex(starts, t) {
  let lo = 0, hi = starts.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (starts[mid] <= t) lo = mid + 1; else hi = mid; }
  return lo;
}

// The time windows to draw at t, faintest first (so the current orbit lies on
// top): [[from, to, level]], level an index into ORBIT_ALPHA. The first and
// last reach to -/+Infinity. only: just the current orbit.
export function orbitWindows(starts, t, only = false) {
  const k = orbitIndex(starts, t);
  const at = (i) => (i <= 0 ? -Infinity : i > starts.length ? Infinity : starts[i - 1]);
  const out = [];
  if (!only) {
    if (k > 1) out.push([-Infinity, at(k - 1), 2]);
    if (k < starts.length) out.push([at(k + 1), Infinity, 2]);
    if (k > 0) out.push([at(k - 1), at(k), 1]);
  }
  out.push([at(k), at(k + 1), 0]);
  return out;
}
