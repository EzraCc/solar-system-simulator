// Viewer panel (P2.2): full / mini (~30 vh) / closed. The view has no close
// button (user, 2026-12-31): 'closed' is only the full-screen panel (its ⇄,
// ui/panel.js), and mini is reachable by URL.
// It owns the canvas size (device pixels) and tells listeners on resize;
// the renderer (P2.4) subscribes with onResize. A closed viewer is
// display:none and the clock stops (clock.js), so it costs nothing.
import { get, subscribe } from '../state.js';
import { layout, onLayoutChange } from './layout.js';

const resizeFns = new Set();
let size = { w: 0, h: 0, dpr: 1 };

// A link from when the view could be closed (or a reload of a full-screen
// panel) opens with the view. Runs on import, before the router reads the URL.
const boot = new URL(location.href);
if (boot.searchParams.get('viewer') === 'closed') {
  boot.searchParams.delete('viewer');
  history.replaceState(history.state, '', boot);
}

// fn(w, h, dpr) in CSS pixels; called now if the canvas has a size.
export function onResize(fn) {
  resizeFns.add(fn);
  if (size.w) fn(size.w, size.h, size.dpr);
  return () => resizeFns.delete(fn);
}

export function mountViewer() {
  const app = document.getElementById('app');
  const viewer = document.getElementById('viewer');
  const canvas = document.getElementById('scene');

  // Mini has no meaning beside a docked sheet or a side drawer: show full.
  function effective(v) { return v === 'mini' && layout() !== 'phone' ? 'full' : v; }

  function render(s) {
    app.dataset.viewer = effective(s.viewer);
  }

  const ro = new ResizeObserver(() => {
    const w = viewer.clientWidth, h = viewer.clientHeight;
    if (!w || !h) return; // closed
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (w === size.w && h === size.h && dpr === size.dpr) return;
    size = { w, h, dpr };
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    for (const fn of resizeFns) fn(w, h, dpr);
  });
  ro.observe(viewer);

  render(get());
  subscribe((s, ch) => { if (ch.has('viewer')) render(s); });
  onLayoutChange(() => render(get()));
}
