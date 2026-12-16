// Viewer insets (P3.2): how much of the canvas the shell covers, in CSS px
// relative to #viewer, so the render view frames on the visible part
// (view.setInsets, P3.1). Covers: the bottom sheet (phone), the chapter bar,
// the landscape side drawer. Recomputed on resize and on any state change
// that moves them (after the CSS transition).
import { subscribe } from '../state.js';

export function watchInsets(fn) {
  const viewer = document.getElementById('viewer');
  const sheet = document.getElementById('sheet');
  const bar = document.getElementById('chapbar');
  let last = '';

  function compute() {
    const v = viewer.getBoundingClientRect();
    if (!v.width || !v.height) return;
    const ins = { top: 0, right: 0, bottom: 0, left: 0 };
    const cover = (r) => {
      if (!r.width || !r.height) return;
      const ox = Math.min(v.right, r.right) - Math.max(v.left, r.left);
      const oy = Math.min(v.bottom, r.bottom) - Math.max(v.top, r.top);
      if (ox <= 0 || oy <= 0) return;
      if (ox >= v.width * 0.9) ins.bottom = Math.max(ins.bottom, v.bottom - r.top); // spans the width: a bottom band
      else if (r.left <= v.left + 1) ins.left = Math.max(ins.left, r.right - v.left); // a drawer from the left
    };
    const sv = getComputedStyle(sheet);
    if (sv.visibility !== 'hidden' && sv.display !== 'none') cover(sheet.getBoundingClientRect());
    if (!bar.hidden) cover(bar.getBoundingClientRect());
    for (const k in ins) ins[k] = Math.max(0, Math.round(ins[k]));
    const sig = JSON.stringify(ins);
    if (sig !== last) { last = sig; fn(ins); }
  }
  let timer = 0;
  const later = () => { clearTimeout(timer); compute(); timer = setTimeout(compute, 260); };
  new ResizeObserver(later).observe(viewer);
  new ResizeObserver(later).observe(sheet);
  new ResizeObserver(later).observe(bar);
  subscribe((s, ch) => { if (ch.has('sheet') || ch.has('viewer') || ch.has('selectedFlight') || ch.has('tab')) later(); });
  compute();
}
