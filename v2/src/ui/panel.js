// Panel open/close, gestures and size (F15, F16).
//
// "The panel" is the sheet: on a phone its peek height counts as closed; in
// landscape peek is the hidden side drawer; on desktop the docked panel has
// its own closed flag (#app[data-panel="closed"], not in the state store or
// the URL: the dock is open on every load).
//   - The × in the panel header closes it (F16); the active tab toggles it (F15).
//   - Swipe left on the side drawer / docked panel closes it.
//   - A drag handle on its right edge (role=separator, arrow keys) sets the
//     width, per layout, remembered in localStorage 'v2.panelW'.
//   - ⇄ makes the panel full screen (viewer 'closed') and back.
import { get, set, subscribe } from '../state.js';
import { layout, onLayoutChange } from './layout.js';

const app = () => document.getElementById('app');
const W_KEY = 'v2.panelW';
let desktopClosed = false;
const fns = new Set();

export function panelOpen(s = get()) {
  if (s.viewer === 'closed') return true;
  return layout() === 'desktop' ? !desktopClosed : s.sheet !== 'peek';
}
export function openPanel() {
  if (layout() === 'desktop') setDesktop(false);
  else if (get().sheet === 'peek') set({ sheet: 'half' });
}
export function closePanel() {
  const s = get();
  // A full-screen panel closes back to the 3D view.
  if (s.viewer === 'closed') { set({ viewer: 'full', sheet: 'peek' }); if (layout() === 'desktop') setDesktop(true); return; }
  if (layout() === 'desktop') setDesktop(true);
  else set({ sheet: 'peek' });
}
export function onPanelChange(fn) { fns.add(fn); }
function setDesktop(closed) {
  if (desktopClosed === closed) return;
  desktopClosed = closed;
  render();
  for (const fn of fns) fn();
}
function render() {
  const a = app();
  if (layout() === 'desktop' && desktopClosed) a.dataset.panel = 'closed'; else delete a.dataset.panel;
}

function loadW() { try { return JSON.parse(localStorage.getItem(W_KEY) || '{}') || {}; } catch (e) { return {}; } }

export function mountPanel() {
  const sheet = document.getElementById('sheet');
  const grip = document.getElementById('sheet-resize');
  const full = document.getElementById('sheet-full');
  const widths = loadW();

  // ---- width (landscape drawer, desktop dock)
  function limits() {
    const lay = layout();
    const rail = document.getElementById('tabs').getBoundingClientRect().width;
    if (lay === 'desktop') return [280, Math.max(300, Math.min(720, innerWidth - rail - 360))];
    return [260, Math.max(280, Math.min(600, innerWidth - rail - 160))];
  }
  function applyW() {
    const lay = layout(), a = app();
    a.style.removeProperty('--dock-w');
    a.style.removeProperty('--drawer-w');
    if (lay === 'phone') { grip.hidden = true; return; }
    grip.hidden = get().viewer === 'closed';
    const [lo, hi] = limits();
    const w = widths[lay];
    if (w) a.style.setProperty(lay === 'desktop' ? '--dock-w' : '--drawer-w', `${Math.max(lo, Math.min(hi, w))}px`);
    const now = Math.round(sheet.getBoundingClientRect().width) || lo;
    grip.setAttribute('aria-valuemin', lo);
    grip.setAttribute('aria-valuemax', hi);
    grip.setAttribute('aria-valuenow', Math.max(lo, Math.min(hi, now)));
    grip.setAttribute('aria-valuetext', `${Math.max(lo, Math.min(hi, now))} pixels wide`);
  }
  function setW(w) {
    const lay = layout();
    if (lay === 'phone') return;
    const [lo, hi] = limits();
    widths[lay] = Math.round(Math.max(lo, Math.min(hi, w)));
    try { localStorage.setItem(W_KEY, JSON.stringify(widths)); } catch (e) { /* ignore */ }
    applyW();
  }
  grip.addEventListener('keydown', (e) => {
    const cur = sheet.getBoundingClientRect().width;
    const [lo, hi] = limits();
    const stepPx = e.shiftKey ? 64 : 16;
    const k = e.key;
    if (k === 'ArrowRight' || k === 'ArrowUp') setW(cur + stepPx);
    else if (k === 'ArrowLeft' || k === 'ArrowDown') setW(cur - stepPx);
    else if (k === 'Home') setW(lo);
    else if (k === 'End') setW(hi);
    else return;
    e.preventDefault();
  });
  let rs = null;
  grip.addEventListener('pointerdown', (e) => {
    if (e.button !== undefined && e.button !== 0) return;
    rs = { id: e.pointerId, x0: e.clientX, w0: sheet.getBoundingClientRect().width };
    grip.setPointerCapture(e.pointerId);
    sheet.classList.add('resizing');
    e.preventDefault();
  });
  grip.addEventListener('pointermove', (e) => { if (rs && e.pointerId === rs.id) setW(rs.w0 + e.clientX - rs.x0); });
  const endRs = (e) => { if (rs && e.pointerId === rs.id) { rs = null; sheet.classList.remove('resizing'); } };
  grip.addEventListener('pointerup', endRs);
  grip.addEventListener('pointercancel', endRs);

  // ---- swipe left closes the side drawer / dock
  let sw = null, swipedAt = -1e9;
  addEventListener('click', (c) => { if (performance.now() - swipedAt < 600) { c.stopPropagation(); c.preventDefault(); swipedAt = -1e9; } }, true);
  sheet.addEventListener('pointerdown', (e) => {
    if (layout() === 'phone' || get().viewer === 'closed' || (e.button !== undefined && e.button !== 0)) return;
    if (e.target.closest('#sheet-resize, input, select, textarea, .switch')) return;
    sw = { id: e.pointerId, x0: e.clientX, y0: e.clientY };
  });
  addEventListener('pointermove', (e) => {
    if (!sw || e.pointerId !== sw.id) return;
    const dx = e.clientX - sw.x0, dy = e.clientY - sw.y0;
    if (Math.abs(dy) > 40 && Math.abs(dy) > Math.abs(dx)) { sw = null; return; } // a scroll
    if (dx < -70 && Math.abs(dx) > 2 * Math.abs(dy)) {
      sw = null;
      swipedAt = performance.now(); // the click ending this drag is not a tap
      closePanel();
    }
  });
  addEventListener('pointerup', () => { sw = null; });
  addEventListener('pointercancel', () => { sw = null; });

  // ---- × and full screen
  document.getElementById('sheet-min').addEventListener('click', closePanel);
  full.addEventListener('click', () => {
    const s = get();
    if (s.viewer === 'closed') set({ viewer: 'full' });
    else { if (layout() === 'desktop') setDesktop(false); set({ viewer: 'closed' }); }
  });
  function renderFull(s) {
    const on = s.viewer === 'closed';
    full.setAttribute('aria-pressed', on);
    full.setAttribute('aria-label', on ? 'Show the 3D view beside the panel' : 'Panel full screen');
    full.hidden = s.viewer === 'mini';
  }

  render(); applyW(); renderFull(get());
  subscribe((s, ch) => {
    if (ch.has('viewer')) { renderFull(s); applyW(); }
    if (ch.has('sheet') && layout() !== 'desktop') for (const fn of fns) fn();
  });
  onLayoutChange(() => { render(); applyW(); });
  addEventListener('resize', applyW);
  new ResizeObserver(() => { if (!rs) applyW(); }).observe(sheet);
  return { open: openPanel, close: closePanel, isOpen: () => panelOpen(), setWidth: setW };
}
