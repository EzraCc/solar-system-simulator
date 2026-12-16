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
