// First-run hints (F7): instead of tutorial buttons, a pulse ring on a
// control the user hasn't tried yet, with a one-line tip beside it. At most
// one hint at a time; it never blocks (the tip ignores pointer events except
// its dismiss button); using the control or dismissing the tip clears it for
// good (localStorage 'v2.hints'). prefers-reduced-motion gets a still ring.
// ?hints=reset clears the memory (testing).
import { get, subscribe } from '../state.js';

const STORE = 'v2.hints';
const HINTS = [
  { id: 'row', sel: '#active-list [data-flight]', text: 'Tap a spacecraft to follow its journey' },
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

  // Visible, on screen and not covered by something else.
  function visibleTarget(sel) {
    const e = document.querySelector(sel);
    if (!e) return null;
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height || r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) return null;
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return hit && (hit === e || e.contains(hit) || tip.contains(hit)) ? e : null;
  }

  function place() {
    const r = target.getBoundingClientRect();
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let top = r.bottom + 10;
    if (top + h > innerHeight - 8) top = r.top - h - 10;
    const left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2));
    tip.style.top = `${Math.max(8, top)}px`;
    tip.style.left = `${left}px`;
    tip.dataset.side = top > r.top ? 'below' : 'above';
  }

  function tick() {
    timer = 0;
    if (performance.now() < readyAt) { schedule(readyAt - performance.now()); return; }
    if (cur) {
      // Keep it attached; drop it (for now) if its control went away.
      if (!visibleTarget(cur.sel)) clear(); else place();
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
      e.classList.add('hint-target');
      place();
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
  addEventListener('resize', () => { if (cur && target) place(); });
  if (get()) schedule(FIRST_DELAY);
  return { use, current: () => (cur ? cur.id : null) };
}
