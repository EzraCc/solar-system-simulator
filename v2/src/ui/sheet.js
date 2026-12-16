// Bottom sheet (P2.2): snap points peek / half / full on a phone, a side
// drawer in landscape (peek = closed), docked and always open on desktop.
// The handle is a real button: tap/Enter/Space cycles up (full -> peek),
// ArrowUp/ArrowDown step, Home/End jump, Escape goes to peek. Dragging the
// handle uses pointer events and snaps to the nearest point on release
// (a fast flick goes one step in its direction).
import { get, set, subscribe } from '../state.js';
import { layout, onLayoutChange } from './layout.js';

export const SNAPS = ['peek', 'half', 'full'];
let closedByOutsideTap = -1e9;
// performance.now() of the last outside tap that closed the landscape
// drawer: that tap only closes it (taps.js ignores it on the canvas).
export function drawerClosedAt() { return closedByOutsideTap; }
const LABEL = { peek: 'small', half: 'half', full: 'full' };

export function mountSheet(root = document.getElementById('sheet')) {
  const app = document.getElementById('app');
  const handle = root.querySelector('#sheet-handle');
  const body = root.querySelector('#sheet-body');

  // Pixel heights of the snap points, read from the CSS custom properties.
  function snapHeights() {
    const cs = getComputedStyle(app);
    const vh = app.clientHeight;
    const px = (v) => {
      const probe = document.createElement('div');
      probe.style.cssText = `position:absolute;visibility:hidden;height:${v}`;
      app.appendChild(probe);
      const h = probe.offsetHeight;
      probe.remove();
      return h;
    };
    const avail = vh - px(cs.getPropertyValue('--hud-h')) - px(cs.getPropertyValue('--tab-h'));
    return { peek: px(cs.getPropertyValue('--peek-h')), half: px(cs.getPropertyValue('--half-h')), full: avail };
  }

  function step(dir) {
    const i = SNAPS.indexOf(get().sheet);
    const j = Math.max(0, Math.min(SNAPS.length - 1, i + dir));
    set({ sheet: SNAPS[j] });
  }

  // F5b: the panel's own controls, in its header: ^ expands one step,
  // × minimizes to peek (closes the landscape drawer).
  const up = root.querySelector('#sheet-up');
  const min = root.querySelector('#sheet-min');
  up.addEventListener('click', () => step(1));
  // (× itself: panel.js closePanel, F16; focus returns to the handle on a phone.)
  min.addEventListener('click', () => { if (layout() === 'phone' && get().viewer !== 'closed') handle.focus(); });

  // Tap cycles: peek -> half -> full -> peek.
  let suppressClick = false;
  handle.addEventListener('click', () => {
    if (suppressClick) { suppressClick = false; return; }
    const i = SNAPS.indexOf(get().sheet);
    set({ sheet: SNAPS[(i + 1) % SNAPS.length] });
  });
  handle.addEventListener('keydown', (e) => {
    const k = e.key;
    if (k === 'ArrowUp') step(1);
    else if (k === 'ArrowDown') step(-1);
    else if (k === 'Home') set({ sheet: 'peek' });
    else if (k === 'End') set({ sheet: 'full' });
    else return;
    e.preventDefault();
  });
  root.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && layout() !== 'desktop' && get().sheet !== 'peek' && !e.defaultPrevented) {
      set({ sheet: 'peek' });
      if (layout() === 'phone') handle.focus();
    }
  });

  // Landscape: the side drawer closes on a tap outside it (and the rail).
  document.addEventListener('pointerdown', (e) => {
    if (layout() !== 'landscape' || get().sheet === 'peek' || get().viewer === 'closed') return;
    if (root.contains(e.target) || e.target.closest('#tabs, .pop, #hud, #chapbar, .hint')) return;
    closedByOutsideTap = performance.now();
    set({ sheet: 'peek' });
  }, true);

  // Drag.
  let drag = null;
  handle.addEventListener('pointerdown', (e) => {
    if (layout() !== 'phone' || get().viewer !== 'full' || (e.button !== undefined && e.button !== 0)) return;
    drag = { id: e.pointerId, y0: e.clientY, h0: root.offsetHeight, moved: false, samples: [[e.timeStamp, e.clientY]] };
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dy = e.clientY - drag.y0;
    if (!drag.moved && Math.abs(dy) < 6) return;
    if (!drag.moved) { drag.moved = true; root.classList.add('dragging'); drag.snaps = snapHeights(); }
    const h = Math.max(drag.snaps.peek * 0.6, Math.min(drag.snaps.full, drag.h0 - dy));
    root.style.height = `${h}px`;
    drag.samples.push([e.timeStamp, e.clientY]);
    if (drag.samples.length > 5) drag.samples.shift();
  });
  function endDrag(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag; drag = null;
    if (!d.moved) return; // a plain tap: the click handler cycles
    suppressClick = true;
    setTimeout(() => { suppressClick = false; }, 0);
    root.classList.remove('dragging');
    const h = root.offsetHeight;
    root.style.height = '';
    const [t0, y0] = d.samples[0], [t1, y1] = d.samples[d.samples.length - 1];
    const v = t1 > t0 ? (y1 - y0) / (t1 - t0) : 0; // px per ms, + is down
    let target;
    if (Math.abs(v) > 0.6) {
      const i = SNAPS.indexOf(get().sheet);
      // Step from the snap nearest the start in the flick's direction.
      const near = nearest(d.snaps, d.h0);
      const j = SNAPS.indexOf(near) + (v < 0 ? 1 : -1);
      target = SNAPS[Math.max(0, Math.min(2, j))] || SNAPS[i];
    } else target = nearest(d.snaps, h);
    if (target === get().sheet) render(get()); else set({ sheet: target });
  }
  handle.addEventListener('pointerup', endDrag);
  handle.addEventListener('pointercancel', endDrag);

  function nearest(snaps, h) {
    let best = 'peek', bd = Infinity;
    for (const k of SNAPS) { const dd = Math.abs(snaps[k] - h); if (dd < bd) { bd = dd; best = k; } }
    return best;
  }

  function render(s) {
    app.dataset.sheet = s.sheet;
    handle.setAttribute('aria-expanded', s.sheet !== 'peek');
    const next = SNAPS[(SNAPS.indexOf(s.sheet) + 1) % SNAPS.length];
    handle.setAttribute('aria-label', `Panel size: ${LABEL[s.sheet]}. ${next === 'peek' ? 'Collapse' : 'Expand'}`);
    if (s.sheet === 'peek') body.scrollTop = 0;
    const lay = layout();
    up.hidden = lay !== 'phone' || s.sheet === 'full' || s.viewer === 'closed';
    min.hidden = lay !== 'desktop' && s.sheet === 'peek' && s.viewer !== 'closed';
    up.setAttribute('aria-label', s.sheet === 'peek' ? 'Expand the panel to half' : 'Expand the panel to full');
  }
  // --sheet-px: the sheet's live height, for things that ride on top of it
  // (the chapter bar on a phone), drags included.
  new ResizeObserver(() => app.style.setProperty('--sheet-px', `${root.offsetHeight}px`)).observe(root);

  render(get());
  subscribe((s, ch) => { if (ch.has('sheet') || ch.has('viewer')) render(s); });
  onLayoutChange(() => render(get()));
}
