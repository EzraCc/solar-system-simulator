// Has the stretches of a path worked out in a worker (pathworker.js), one at a
// time, the ones that matter first (user, 2026-12-30: "do them one at a time",
// "start with the most recent waypoint and the next one and only solve that
// first. Full paths can load afterwards"). The engine asks for a stretch when
// something wants to draw or read it (setCoastSolver) and answers "not yet"
// until it is in. The next one is chosen only when the worker is free, so a new
// selection or date goes to the front at once.
//
// Order: the selected craft (the stretch it is on, then the nearest in time);
// the stretch each other craft is on; then the rest of theirs. Among the
// others, LIKELY ones first, then in the index's order.
//
// If the worker can't start or fails, the engine goes back to working paths out
// on the spot, as before: slower, never wrong.
import { get } from '../state.js';
import { requestRedraw } from '../clock.js';
import { setCoastSolver, installNbodyLeg, listFlights } from '../../../engine/index.js';
import { dataSource } from './loader.js';

const LIKELY = ['psp', 'new_horizons', 'bepicolombo', 'lucy', 'psyche', 'osiris_rex', 'hayabusa2', 'stereo_a'];
const REDRAW_MS = 120;         // at most this often for stretches the craft isn't on
const GIVE_UP_MS = 30000;      // one stretch takes well under a second; this one includes a slow download
const wanted = new Map();      // leg -> {key, leg, from, to}
const doneFns = new Set();
let worker = null, busy = null, nextId = 0, giveUp = 0, pumpAt = 0, drawAt = 0, off = false;

// fn(key) after each stretch that is put in; fn() when the worker is given up.
export function onSolved(fn) { doneFns.add(fn); }
// The flights with stretches still to come.
export function solving() { return new Set([...wanted.values()].map((w) => w.key)); }

export function startSolver() {
  if (typeof Worker === 'undefined') { off = true; return; }
  setCoastSolver((key, leg, from, to) => {
    if (wanted.has(leg)) return;
    wanted.set(leg, { key, leg, from, to });
    if (!pumpAt) pumpAt = setTimeout(pump, 0); // after everything in this frame has asked
  });
}

// Start the worker ahead of its first job: it has code and an index to read.
export function warmSolver() {
  if (worker || off || !dataSource()) return;
  try {
    worker = new Worker(new URL('./pathworker.js', import.meta.url), { type: 'module' });
  } catch (err) { stop(err); return; }
  worker.onmessage = ({ data }) => receive(data);
  worker.onerror = (e) => { if (e.preventDefault) e.preventDefault(); stop(e.message || 'the worker did not start'); };
  worker.postMessage(dataSource());
}

function best() {
  const s = get(), order = listFlights();
  let pick = null, low = null;
  for (const w of wanted.values()) {
    const away = Math.max(w.from - s.days, s.days - w.to, 0), sel = w.key === s.selectedFlight;
    const likely = LIKELY.indexOf(w.key), turn = likely < 0 ? LIKELY.length + order.indexOf(w.key) : likely;
    const rank = sel ? [0, 0, away] : [away === 0 ? 1 : 2, turn, away];
    const d = low ? rank[0] - low[0] || rank[1] - low[1] || rank[2] - low[2] : -1;
    if (d < 0) { pick = w; low = rank; }
  }
  return pick;
}

function pump() {
  pumpAt = 0;
  if (off || busy || !wanted.size) return;
  warmSolver();
  if (!worker) return;
  busy = { ...best(), id: ++nextId };
  worker.postMessage({ id: busy.id, key: busy.key, depart: busy.leg.departDate, arrive: busy.leg.arrivalDate });
  giveUp = setTimeout(() => stop('no answer'), GIVE_UP_MS);
}

function receive({ id, solved, error }) {
  if (!busy || id !== busy.id) return;
  if (error) { stop(error); return; }
  clearTimeout(giveUp);
  const { key, leg, from, to } = busy, t = get().days;
  busy = null;
  wanted.delete(leg);
  installNbodyLeg(key, leg, solved);
  pump();
  for (const fn of doneFns) fn(key);
  if (!wanted.size || (t >= from && t <= to)) { requestRedraw(); return; }
  if (!drawAt) drawAt = setTimeout(() => { drawAt = 0; requestRedraw(); }, REDRAW_MS);
}

function stop(why) {
  if (off) return;
  off = true;
  console.warn('v2: paths are worked out on the page instead of in the background:', why);
  clearTimeout(giveUp);
  if (worker) worker.terminate();
  worker = null; busy = null; wanted.clear();
  setCoastSolver(null);
  for (const fn of doneFns) fn();
  requestRedraw();
}
