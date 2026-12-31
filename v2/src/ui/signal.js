// "Acquiring signal from Parker Solar Probe…": says that a mission's data is on
// its way or its path is still being worked out, so a slow load doesn't look
// like a freeze (user, 2026-12-31). The words are the real ones: acquisition of
// signal is when a ground station first picks up a spacecraft.
//
// It covers nothing and takes no taps. Short waits don't show it (SHOW_MS), and
// once up it stays long enough to read (KEEP_MS).
import { get, subscribe } from '../state.js';
import { onSolved, solving } from '../data/pathsolver.js';

const SHOW_MS = 250, KEEP_MS = 700;

export function mountSignal(index) {
  const box = document.getElementById('signal'), text = box.querySelector('span');
  const loading = new Map(); // flight key -> files on their way
  let timer = 0, upAt = 0;

  function words() {
    const keys = new Set([...loading.keys(), ...solving()]), sel = get().selectedFlight;
    if (sel && keys.has(sel)) return `Acquiring signal from ${index.flights[sel].name}…`;
    if (keys.size === 1) return `Acquiring signal from ${index.flights[[...keys][0]].name}…`;
    return keys.size ? `Acquiring signal from ${keys.size} spacecraft…` : '';
  }
  function update() {
    const w = words(), now = performance.now();
    if (w && !box.hidden) { if (text.textContent !== w) text.textContent = w; return; }
    if (!w === box.hidden) { clearTimeout(timer); timer = 0; return; }
    if (timer) return;
    timer = setTimeout(() => {
      timer = 0;
      const still = words();
      if (!still !== box.hidden) { // still a change to make
        box.hidden = !still;
        text.textContent = still;
        if (still) upAt = performance.now();
      }
      update();
    }, w ? SHOW_MS : Math.max(0, upAt + KEEP_MS - now));
  }
  onSolved(update);
  subscribe((s, ch) => { if (ch.has('selectedFlight')) update(); });
  // The engine asks for stretches while a frame is drawn: main.js calls this after each.
  return {
    update,
    // A mission file on its way, until its promise settles.
    track(key, promise) {
      loading.set(key, (loading.get(key) || 0) + 1);
      const done = () => { const n = loading.get(key) - 1; if (n) loading.set(key, n); else loading.delete(key); update(); };
      promise.then(done, done);
      update();
      return promise;
    },
  };
}
