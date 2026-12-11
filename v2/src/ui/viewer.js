// Viewer panel (P2.2): full / mini (~30 vh) / closed, plus the reopen FAB.
// It owns the canvas size (device pixels) and tells listeners on resize;
// the renderer (P2.4) subscribes with onResize. A closed viewer is
// display:none and the clock stops (clock.js), so it costs nothing.
import { get, set, subscribe } from '../state.js';
import { layout, onLayoutChange } from './layout.js';

const resizeFns = new Set();
let size = { w: 0, h: 0, dpr: 1 };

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
  const sizeBtn = document.getElementById('viewer-size');
  const closeBtn = document.getElementById('viewer-close');
  const fab = document.getElementById('viewer-fab');

  sizeBtn.addEventListener('click', () => set({ viewer: get().viewer === 'mini' ? 'full' : 'mini' }));
  closeBtn.addEventListener('click', () => set({ viewer: 'closed' }));
  fab.addEventListener('click', () => { set({ viewer: 'full' }); closeBtn.focus(); });

  // Mini has no meaning beside a docked sheet or a side drawer: show full.
  function effective(v) { return v === 'mini' && layout() !== 'phone' ? 'full' : v; }

  function render(s) {
    const v = effective(s.viewer);
    app.dataset.viewer = v;
    fab.hidden = v !== 'closed';
    sizeBtn.setAttribute('aria-label', v === 'mini' ? 'Enlarge view' : 'Shrink view');
    if (v === 'closed' && viewer.contains(document.activeElement)) fab.focus();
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
