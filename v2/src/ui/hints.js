// First-run hints (F7, F18, F19): a pulse ring on a control the user hasn't
// tried yet, with a one-line tip beside it (arrow at the control). At most
// one at a time; it never blocks (the tip ignores pointer events except its
// dismiss button); using the control or dismissing the tip clears it for
// good (localStorage 'v2.hints'). prefers-reduced-motion gets a still ring.
//
// F19, context-aware: each hint belongs to a context (the Now list, explore,
// mission mode, a system view, the 3D view) and shows only while the user is
// in it, after they have been idle there for its `idle` seconds, and never
// within QUIET ms of any user input (pointer, key, wheel). Leaving the
// context hides it (not done; it can come back later).
// The 'closer' hint answers a chosen event that another view shows better
// (offerView): it doesn't wait for an idle time, it is shown once, and not at
// all to someone who has used the view control.
// F18: Tips on/off ('v2.tips' = 'off' hides all), toggled from More and the
// Display menu. ?hints=reset clears the memory and turns tips on (testing).
import { get, subscribe } from '../state.js';
import { layout } from './layout.js';

const STORE = 'v2.hints', TIPS = 'v2.tips';
const QUIET = 8000;
const viewerOn = (s) => s.viewer !== 'closed';
let offer = null; // {scope, key, start, end}: the view that shows the chosen event better
let offerChanged = () => {};
export function offerView(next) { offer = next; offerChanged(); }
const offered = (s) => !!offer && s.selectedFlight === offer.key && s.scope !== offer.scope
  && s.days >= offer.start - 0.5 && s.days <= offer.end + 0.5;
const closerText = () => (offer.scope === 'heliosphere' ? 'See where it is: switch to Heliosphere'
  : `See it up close: switch to ${offer.scope.slice(7)}`);
const panelOpen = (s) => layout() === 'desktop' ? document.getElementById('app').dataset.panel !== 'closed' : s.sheet !== 'peek';
const explore = (s) => !s.selectedFlight && s.mode !== 'lesson';
const mission = (s) => !!s.selectedFlight && !document.getElementById('chapbar').hidden;
const CTX = {
  'now-list': (s) => explore(s) && s.tab === 'now' && panelOpen(s),
  explore: (s) => explore(s) && viewerOn(s),
  mission: (s) => mission(s) && viewerOn(s),
  system: (s) => s.scope.startsWith('system:') && viewerOn(s),
  viewer: (s) => viewerOn(s),
  closer: (s) => offered(s) && viewerOn(s),
};
// The details open with the mission: only once they are put away is it worth saying how to get them back.
const cardAway = (s) => document.getElementById('app').dataset.card !== 'on' || !panelOpen(s);
export const HINTS = [
  { id: 'closer', ctx: 'closer', idle: 0, now: true, sel: '#hud-scope', text: closerText },
  { id: 'row', ctx: 'now-list', idle: 3, sel: '#active-list [data-flight]', text: 'Tap a spacecraft to follow it' },
  { id: 'date', ctx: 'explore', idle: 5, sel: '#hud-date', text: 'Tap the date to travel in time' },
  { id: 'missions', ctx: 'explore', idle: 12, sel: '#tab-missions', text: 'Search every mission here' },
  { id: 'scope', ctx: 'explore', idle: 16, sel: '#hud-scope', text: 'Switch to a planet’s system view' },
  { id: 'phase-next', ctx: 'mission', idle: 4, sel: '#chap-next', text: 'Step through the mission’s phases' },
  { id: 'mission-card', ctx: 'mission', when: cardAway, idle: 8, sel: '#chap-name', text: 'Tap the name for the mission’s story' },
  { id: 'mission-exit', ctx: 'mission', idle: 14, sel: '#chap-exit', text: 'This × leaves the mission' },
  { id: 'system-back', ctx: 'system', idle: 6, sel: '#hud-scope', text: 'Back to the Solar System from here' },
  { id: 'camera', ctx: 'viewer', idle: 25, sel: '#cam-toggle', text: 'Camera buttons: zoom, rotate, and slide' },
];

function load() {
  try { return JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { return {}; }
}
function store(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* ignore */ } }

export function mountHints() {
  if (new URLSearchParams(location.search).get('hints') === 'reset') { store(STORE, null); store(TIPS, null); }
  const done = load();
  let enabled = (() => { try { return localStorage.getItem(TIPS) !== 'off'; } catch (e) { return true; } })();
  const tip = document.getElementById('hint');
  const text = document.getElementById('hint-text');
  const close = document.getElementById('hint-close');
  let cur = null, target = null;
  let lastAction = -Infinity; // boot is not an action
  const since = {};           // context -> performance.now() it became current
  const log = [];             // shown hints, for checks: {id, ctx, t, sinceAction}
  const toggles = new Set();

  function save() { store(STORE, JSON.stringify(done)); }
  function clear() {
    if (target) target.classList.remove('hint-target');
    target = null; cur = null;
    tip.hidden = true;
  }
  function use(id) {
    if (cur && cur.id === id) clear();
    if (done[id]) return;
    done[id] = true;
    save();
  }
  // Done for good? Someone who has used the view control knows where it is.
  const known = (id) => !!done[id] || (id === 'closer' && !!(done.scope || done['system-back']));
  offerChanged = () => { if (cur && cur.id === 'closer' && (!offer || closerText() !== text.textContent)) clear(); };
  close.addEventListener('click', () => { if (cur) use(cur.id); });

  // The first match wholly on screen and not covered (centre and edge midpoints hit it).
  function visibleTarget(sel) {
    for (const e of document.querySelectorAll(sel)) {
      const r = e.getBoundingClientRect();
      if (!r.width || !r.height || r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2; // edge midpoints: inside pills too
      // 8 px in: neighbours' extended hit areas (::before) may overhang the edges.
      const iy = Math.min(8, r.height / 4);
      const pts = [[cx, cy], [r.left + 4, cy], [r.right - 4, cy], [cx, r.top + iy], [cx, r.bottom - iy]];
      const ok = pts.every(([x, y]) => { const h = document.elementFromPoint(x, y); return h && (h === e || e.contains(h) || tip.contains(h)); });
      if (ok) return e;
    }
    return null;
  }

  // Place the tip next to its target (below, above, right or left, with an
  // arrow pointing at it), on the side that covers no other control; list
  // rows may sit under it when nothing else fits. False: no clear side.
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
    const others = [...document.querySelectorAll('button, a[href], input, select, [role=tab]')]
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
    const s = get(), now = performance.now();
    for (const [c, fn] of Object.entries(CTX)) {
      if (fn(s)) { if (!(c in since)) since[c] = now; } else delete since[c];
    }
    if (!enabled) { if (cur) clear(); return; }
    // Not while the welcome card or Help is open (F20).
    if (!document.getElementById('intro').hidden || !document.getElementById('help').hidden) { if (cur) clear(); return; }
    // The answer to what was just tapped takes another hint's place.
    if (cur && !cur.now && !known('closer') && CTX.closer(s) && visibleTarget('#hud-scope')) clear();
    if (cur) {
      // Keep it attached; drop it (for now) if its context or control went away.
      const e = cur.ctx in since && (!cur.when || cur.when(s)) ? visibleTarget(cur.sel) : null;
      if (!e) clear();
      else {
        if (e !== target) { target.classList.remove('hint-target'); target = e; e.classList.add('hint-target'); }
        if (!place()) clear();
      }
      return;
    }
    for (const h of HINTS) {
      if (known(h.id) || !(h.ctx in since) || (h.when && !h.when(s))) continue;
      if (!h.now && (now - lastAction < QUIET || now - Math.max(since[h.ctx], lastAction) < h.idle * 1000)) continue;
      const e = visibleTarget(h.sel);
      if (!e) continue;
      cur = h; target = e;
      text.textContent = typeof h.text === 'function' ? h.text() : h.text;
      tip.dataset.hint = h.id;
      tip.dataset.target = h.sel;
      tip.dataset.ctx = h.ctx;
      if (!place()) { cur = null; target = null; tip.hidden = true; continue; } // try the next hint
      e.classList.add('hint-target');
      if (h.id === 'closer') { done.closer = true; save(); } // once, used or not
      log.push({ id: h.id, ctx: h.ctx, t: now, sinceAction: now - lastAction, inCtx: now - since[h.ctx] });
      break;
    }
  }
  setInterval(tick, 500);

  // Any input is an action: hints wait QUIET ms after it.
  const act = (e) => { if (!tip.contains(e.target)) lastAction = performance.now(); };
  for (const ev of ['pointerdown', 'keydown', 'wheel']) addEventListener(ev, act, { capture: true, passive: true });

  // Using a control clears its hint.
  subscribe((s, ch) => {
    if (ch.has('selectedFlight') && s.selectedFlight) use('row');
    if (ch.has('tab') && s.tab === 'missions') use('missions');
    if (ch.has('scope')) { use(s.scope === 'solar' ? 'system-back' : 'scope'); }
    // A jump only ever falls back to 'solar': any other view was chosen.
    if (ch.has('scope') && s.scope !== 'solar') use('closer');
    if (ch.has('selectedFlight') && !s.selectedFlight) use('mission-exit');
    if (cur && !CTX[cur.ctx](s)) clear();
  });
  document.getElementById('hud-date').addEventListener('click', () => use('date'));
  document.getElementById('hud-scope').addEventListener('click', () => {
    use(get().scope === 'solar' ? 'scope' : 'system-back');
    use('closer');
  });
  document.getElementById('chap-name').addEventListener('click', () => use('mission-card'));
  document.getElementById('chap-next').addEventListener('click', () => use('phase-next'));
  document.getElementById('chap-prev').addEventListener('click', () => use('phase-next'));
  addEventListener('resize', () => { if (cur && target && !place()) clear(); });

  function setEnabled(on) {
    enabled = !!on;
    store(TIPS, enabled ? null : 'off');
    if (!enabled) clear();
    for (const cb of toggles) cb.checked = enabled;
  }
  // F18: a checkbox (More, Display menu) bound to the Tips setting.
  function bindToggle(cb) {
    toggles.add(cb);
    cb.checked = enabled;
    cb.addEventListener('change', () => setEnabled(cb.checked));
  }
  // Why each pending hint isn't showing (checks, debugging).
  function why() {
    const now = performance.now(), out = {};
    for (const h of HINTS) {
      if (known(h.id)) { out[h.id] = 'done'; continue; }
      if (!(h.ctx in since)) { out[h.id] = 'not in ' + h.ctx; continue; }
      const idle = now - Math.max(since[h.ctx], lastAction);
      if (idle < h.idle * 1000) { out[h.id] = `idle ${Math.round(idle)} ms`; continue; }
      out[h.id] = visibleTarget(h.sel) ? 'ready' : 'control not visible';
    }
    return out;
  }
  return { why, use, setEnabled, bindToggle, get enabled() { return enabled; }, current: () => (cur ? cur.id : null), log };
}
