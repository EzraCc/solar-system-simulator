// Advances sim time while playing and asks for a frame. One rAF loop for
// the whole app: frame callbacks registered with onFrame() run after the
// time step. The loop stops when nothing needs drawing (paused and no
// pending redraw, or the viewer closed), so a closed viewer costs no
// battery. Contract: docs/v2-port-plan.md section 5.1.
import { get, set, subscribe } from './state.js';

const frameFns = new Set();
let rafId = 0, lastMs = 0, dirty = true;

export function onFrame(fn) { frameFns.add(fn); requestRedraw(); return () => frameFns.delete(fn); }

// Something changed that needs one more frame (camera move, data loaded).
export function requestRedraw() { dirty = true; ensureRunning(); }

function shouldRun() {
  const s = get();
  return s.viewer !== 'closed' && (s.playing || dirty);
}

function ensureRunning() {
  if (!rafId && shouldRun()) { lastMs = 0; rafId = requestAnimationFrame(tick); }
}

function tick(ms) {
  rafId = 0;
  const s = get();
  if (s.playing && lastMs) {
    const dt = Math.min((ms - lastMs) / 1000, 0.25); // clamp after tab sleeps
    set({ days: s.days + dt * s.speed });
  }
  lastMs = ms;
  dirty = false;
  for (const fn of frameFns) fn(get());
  if (shouldRun()) rafId = requestAnimationFrame(tick);
}

subscribe((s, changed) => {
  if (changed.has('playing') || changed.has('viewer')) { lastMs = 0; requestRedraw(); }
  else if (!s.playing && changed.size) requestRedraw();
});
