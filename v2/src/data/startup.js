// The startup file: a few points of each craft's path around now, so craft are
// on screen while their paths load and are solved (seconds, on a slow phone).
// Written by tools/build_v2_startup.py, installed by loader.loadStartup().
// A marker drawn from it is within `tolAU` of the real one, which replaces it
// when the path is in. No fetching here.
let craft = {}, span = null, coming = false;
export function setStartup(data) { craft = data.craft; span = [data.from, data.to]; }
export function startupComing(on) { coming = on; }

// Does the file speak for this date? Then a craft it has no point for isn't on
// screen, and no path is needed to know it. True while the file is on its way,
// so nothing else is asked for in the meantime.
export const startupCovers = (t) => coming || (!!span && t >= span[0] && t <= span[1]);

// Position (AU, heliocentric) of a craft at t, or null outside its points.
export function startupPos(key, t) {
  for (const w of craft[key] || []) {   // runs of [t, x, y, z, vx, vy, vz]
    if (t < w[0][0] || t > w[w.length - 1][0]) continue;
    let k = 0;
    while (k < w.length - 2 && w[k + 1][0] < t) k++;
    return hermite(w[k], w[k + 1], t);
  }
  return null;
}
export function hermite(a, b, t) {
  const h = b[0] - a[0], u = (t - a[0]) / h, u2 = u * u, u3 = u2 * u;
  return [1, 2, 3].map((m) => (2 * u3 - 3 * u2 + 1) * a[m] + (u3 - 2 * u2 + u) * h * a[m + 3] + (3 * u2 - 2 * u3) * b[m] + (u3 - u2) * h * b[m + 3]);
}
