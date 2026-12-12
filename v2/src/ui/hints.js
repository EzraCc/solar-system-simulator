// First-run hints (F7): instead of tutorial buttons, a pulse ring on a
// control the user hasn't tried yet, with a one-line tip beside it. At most
// one hint at a time; it never blocks (the tip ignores pointer events except
// its dismiss button); using the control or dismissing the tip clears it for
// good (localStorage 'v2.hints'). prefers-reduced-motion gets a still ring.
// ?hints=reset clears the memory (testing).
import { get, subscribe } from '../state.js';

const STORE = 'v2.hints';
const HINTS = [
  { id: 'row', sel: '#active-list [data-flight]', text: 'Tap a spacecraft to follow it' },
  { id: 'date', sel: '#hud-date', text: 'Tap the date to travel in time' },
  { id: 'missions', sel: '#tab-missions', text: 'Search every mission here' },
  { id: 'scope', sel: '#hud-scope', text: 'Switch to a planet’s system view' },
];
const FIRST_DELAY = 1200, NEXT_DELAY = 4000;

function load() {
  try { return JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { return {}; }
}

export function mountHints() {
  if (new URLSearchParams(location.search).get('hints') === 'reset') {
    try { localStorage.removeItem(STORE); } catch (e) { /* ignore */ }
  }
  const done = load();
  const tip = document.getElementById('hint');
  const text = document.getElementById('hint-text');
  const close = document.getElementById('hint-close');
  let cur = null, target = null, timer = 0, readyAt = performance.now() + FIRST_DELAY;

  function save() { try { localStorage.setItem(STORE, JSON.stringify(done)); } catch (e) { /* ignore */ } }
  function clear() {
    if (target) target.classList.remove('hint-target');
    target = null; cur = null;
    tip.hidden = true;
  }
  function use(id) {
    if (done[id]) return;
    done[id] = true;
    save();
    if (cur && cur.id === id) { clear(); readyAt = performance.now() + NEXT_DELAY; schedule(); }
  }
  close.addEventListener('click', () => { if (cur) use(cur.id); });

  // The first match that is wholly on screen and not covered (its centre and
  // corners all hit it): a half-hidden list row under the tab bar doesn't count.
  function visibleTarget(sel) {
    for (const e of document.querySelectorAll(sel)) {
      const r = e.getBoundingClientRect();
      if (!r.width || !r.height || r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2; // edge midpoints: inside pills too
      const pts = [[cx, cy], [r.left + 4, cy], [r.right - 4, cy], [cx, r.top + 4], [cx, r.bottom - 4]];
      const ok = pts.every(([x, y]) => { const h = document.elementFromPoint(x, y); return h && (h === e || e.contains(h) || tip.contains(h)); });
      if (ok) return e;
    }
    return null;
  }

  // Place the tip next to its target (below, above, right or left, with an
  // arrow pointing at it), on the side that covers the fewest other controls
  // and never over the target itself.
  const GAP = 12;
  function overlap(a, b) {
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 0 && h > 0 ? w * h : 0;
  }
  function place() {
    const r = target.getBoundingClientRect();
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const clampX = (x) => Math.max(8, Math.min(innerWidth - w - 8, x));
    const clampY = (y) => Math.max(8, Math.min(innerHeight - h - 8, y));
    // Below/above: centred, or aligned with the target's left or right edge
    // (the arrow stays over the target either way).
    const xs = [clampX(cx - w / 2), clampX(r.left), clampX(r.right - w)];
    const cands = [
      ...xs.map((left) => ({ side: 'below', left, top: r.bottom + GAP })),
      ...xs.map((left) => ({ side: 'above', left, top: r.top - GAP - h })),
      { side: 'right', left: r.right + GAP, top: clampY(cy - h / 2) },
      { side: 'left', left: r.left - GAP - w, top: clampY(cy - h / 2) },
    ];
    // Controls the tip must not cover (hard), and list rows it may cover
    // when nothing else fits (soft: a tip over a row beside the bottom tabs).
    const others = [...document.querySelectorAll('button, a[href], input, select, [role=tab], .chap-chip')]
      .filter((e) => e !== target && !target.contains(e) && !e.contains(target) && !tip.contains(e) && e.getClientRects().length)
      .map((e) => ({ r: e.getBoundingClientRect(), soft: e.classList.contains('row') }));
    let best = null;
    for (const [n, c] of cands.entries()) {
      const box = { left: c.left, top: c.top, right: c.left + w, bottom: c.top + h };
      if (box.left < 4 || box.top < 4 || box.right > innerWidth - 4 || box.bottom > innerHeight - 4) continue;
      if (overlap(box, r)) continue;
      let hard = 0, soft = 0;
      for (const o of others) { const a = overlap(box, o.r); if (o.soft) soft += a; else hard += a; }
      if (hard > 4) continue;
      const cost = soft + n * 0.01; // ties: the order above
      if (!best || cost < best.cost) best = { ...c, cost };
    }
    // No place that leaves the other controls clear: not now.
    if (!best) { tip.hidden = true; return false; }
    tip.style.left = `${best.left}px`;
    tip.style.top = `${best.top}px`;
    tip.dataset.side = best.side;
    // Arrow position along the tip's edge, at the target's centre.
    if (best.side === 'below' || best.side === 'above') tip.style.setProperty('--arrow', `${Math.max(14, Math.min(w - 14, cx - best.left))}px`);
    else tip.style.setProperty('--arrow', `${Math.max(14, Math.min(h - 14, cy - best.top))}px`);
    return true;
  }

  function tick() {
    timer = 0;
    if (performance.now() < readyAt) { schedule(readyAt - performance.now()); return; }
    if (cur) {
      // Keep it attached; drop it (for now) if its control went away.
      const e = visibleTarget(cur.sel);
      if (!e) clear();
      else {
        if (e !== target) { target.classList.remove('hint-target'); target = e; e.classList.add('hint-target'); }
        if (!place()) clear();
      }
      schedule(1000);
      return;
    }
    for (const h of HINTS) {
      if (done[h.id]) continue;
      const e = visibleTarget(h.sel);
      if (!e) continue;
      cur = h; target = e;
      text.textContent = h.text;
      tip.dataset.hint = h.id;
      tip.dataset.target = h.sel;
      if (!place()) { cur = null; target = null; tip.hidden = true; continue; } // try the next hint
      e.classList.add('hint-target');
      break;
    }
    if (HINTS.some((h) => !done[h.id])) schedule(1000);
  }
  function schedule(ms = 0) { if (!timer) timer = setTimeout(tick, Math.max(0, ms)); }

  // Using a control clears its hint.
  subscribe((s, ch) => {
    if (ch.has('selectedFlight') && s.selectedFlight) use('row');
    if (ch.has('tab') && s.tab === 'missions') use('missions');
    if (ch.has('scope')) use('scope');
    // The layout moved: re-check the hint's control soon (after transitions).
    if ((ch.has('sheet') || ch.has('tab') || ch.has('viewer')) && cur) setTimeout(() => { if (cur && !visibleTarget(cur.sel)) clear(); }, 300);
  });
  document.getElementById('hud-date').addEventListener('click', () => use('date'));
  document.getElementById('hud-scope').addEventListener('click', () => use('scope'));
  addEventListener('resize', () => { if (cur && target && !place()) clear(); });
  if (get()) schedule(FIRST_DELAY);
  return { use, current: () => (cur ? cur.id : null) };
}
