// HUD (P2.2, P3.2): play/pause, date chip (opens the date entry), speed chip
// (tap cycles; long-press or ArrowUp/Down opens a slider), scope chip (shows
// the scope, with a 🔒 in Mission mode; opens a menu: exit mission, Solar
// System, the systems relevant now) and the ⚙ Display button (display.js).
import { SYSTEM_VIEW_PRIMARIES } from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { formatDate } from './router.js';

// Days per real second, slowest first. 365.25/60 (1 yr/min) is v1's default.
export const SPEEDS = [
  [1 / 86400, 'real time'],
  [1 / 24, '1 h/s'],
  [1, '1 d/s'],
  [365.25 / 60, '1 yr/min'],
  [30.4375, '1 mo/s'],
  [365.25, '1 yr/s'],
];
const LOG_MIN = Math.log(SPEEDS[0][0]), LOG_MAX = Math.log(SPEEDS[SPEEDS.length - 1][0]);

export function speedLabel(v) {
  const hit = SPEEDS.find(([d]) => Math.abs(d - v) / d < 1e-6);
  if (hit) return hit[1];
  if (v < 1 / 24) return `${+(v * 86400).toPrecision(2)}× real`;
  if (v < 1) return `${+(v * 24).toPrecision(2)} h/s`;
  if (v < 30) return `${+v.toPrecision(2)} d/s`;
  return `${+(v / 30.4375).toPrecision(2)} mo/s`;
}

export function scopeName(scope) {
  return scope && scope.startsWith('system:') ? scope.slice(7) + ' system' : 'Solar System';
}

// Systems worth offering: the locked body's, and the selected flight's
// primaries (derived.primaries plus any files.sys entry).
export function relevantSystems(s, index) {
  const out = [];
  const add = (p) => { if (p && SYSTEM_VIEW_PRIMARIES.includes(p) && !out.includes(p)) out.push(p); };
  if (s.lockedBody) add(s.lockedBody === 'Pluto and Charon' ? 'Pluto' : s.lockedBody);
  const rec = s.selectedFlight && index && index.flights[s.selectedFlight];
  if (rec) {
    for (const p of (rec.derived && rec.derived.primaries) || []) add(p);
    for (const p of Object.keys((rec.files && rec.files.sys) || {})) add(p);
  }
  if (s.scope.startsWith('system:')) add(s.scope.slice(7));
  return out;
}

export function mountHud({ onDateChip, index, exitMission, closeOthers } = {}) {
  const play = document.getElementById('hud-play');
  const date = document.getElementById('hud-date');
  const speed = document.getElementById('hud-speed');
  const scope = document.getElementById('hud-scope');
  const menu = document.getElementById('scope-menu');
  const pop = document.getElementById('speed-pop');
  const range = document.getElementById('speed-range');
  const out = document.getElementById('speed-out');
  const marks = document.getElementById('speed-marks');

  play.addEventListener('click', () => set({ playing: !get().playing }));
  date.addEventListener('click', () => onDateChip && onDateChip());

  // ---- speed: tap cycles, long-press opens the slider ----
  let pressTimer = 0, longPressed = false;
  speed.addEventListener('click', () => {
    if (longPressed) { longPressed = false; return; }
    const v = get().speed;
    const i = SPEEDS.findIndex(([d]) => d > v * (1 + 1e-6));
    set({ speed: SPEEDS[i < 0 ? 0 : i][0] });
  });
  speed.addEventListener('pointerdown', (e) => {
    if (e.button) return;
    longPressed = false;
    clearTimeout(pressTimer);
    pressTimer = setTimeout(() => { longPressed = true; openSlider(true); }, 500);
  });
  for (const ev of ['pointerup', 'pointerleave', 'pointercancel']) speed.addEventListener(ev, () => clearTimeout(pressTimer));
  speed.addEventListener('contextmenu', (e) => e.preventDefault());
  speed.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); openSlider(true, true); }
  });
  const toSlider = (v) => Math.round(1000 * (Math.log(v) - LOG_MIN) / (LOG_MAX - LOG_MIN));
  const fromSlider = (x) => {
    const v = Math.exp(LOG_MIN + (x / 1000) * (LOG_MAX - LOG_MIN));
    // Snap to a named speed when close (2% of the track).
    for (const [d] of SPEEDS) if (Math.abs(toSlider(d) - x) <= 20) return d;
    return v;
  };
  for (const [d, l] of SPEEDS) {
    const m = document.createElement('button');
    m.type = 'button';
    m.className = 'chip speed-mark';
    m.textContent = l;
    m.dataset.v = d;
    marks.append(m);
  }
  marks.addEventListener('click', (e) => {
    const m = e.target.closest('[data-v]');
    if (m) set({ speed: +m.dataset.v });
  });
  range.addEventListener('input', () => set({ speed: fromSlider(+range.value) }));
  function openSlider(on, focus) {
    if (on && closeOthers) closeOthers('speed');
    pop.hidden = !on;
    if (on) {
      const r = speed.getBoundingClientRect();
      pop.style.left = `${Math.max(8, Math.min(innerWidth - 288, r.left))}px`;
      pop.style.top = `${r.bottom + 6}px`;
      range.value = toSlider(get().speed);
      if (focus) range.focus();
    }
  }
  pop.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); openSlider(false); speed.focus(); } });

  // ---- scope chip + menu ----
  function item(label, value, checked) {
    const b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', value === 'exit' ? 'menuitem' : 'menuitemradio');
    if (value !== 'exit') b.setAttribute('aria-checked', checked);
    b.className = 'menu-item' + (value === 'exit' ? ' exit' : '');
    b.dataset.value = value;
    b.textContent = label;
    return b;
  }
  function openMenu(on) {
    if (on && closeOthers) closeOthers('scope');
    menu.hidden = !on;
    scope.setAttribute('aria-expanded', on);
    if (!on) return;
    const s = get();
    const items = [];
    if (s.mode === 'mission' && s.selectedFlight) {
      const rec = index && index.flights[s.selectedFlight];
      items.push(item(`Exit mission${rec ? ': ' + rec.name : ''}`, 'exit'));
    }
    items.push(item('Solar System', 'solar', s.scope === 'solar'));
    for (const p of relevantSystems(s, index)) items.push(item(`${p} system`, 'system:' + p, s.scope === 'system:' + p));
    menu.replaceChildren(...items);
    const r = scope.getBoundingClientRect();
    menu.style.left = `${Math.max(8, Math.min(innerWidth - 248, r.left))}px`;
    menu.style.top = `${r.bottom + 6}px`;
    (menu.querySelector('[aria-checked="true"]') || menu.firstChild).focus();
  }
  scope.addEventListener('click', () => openMenu(menu.hidden));
  menu.addEventListener('click', (e) => {
    const b = e.target.closest('[data-value]');
    if (!b) return;
    openMenu(false);
    scope.focus();
    if (b.dataset.value === 'exit') exitMission && exitMission();
    else set({ scope: b.dataset.value });
  });
  menu.addEventListener('keydown', (e) => {
    const its = [...menu.querySelectorAll('[data-value]')];
    const i = its.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); openMenu(false); scope.focus(); return; }
    const d = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (d && i >= 0) { e.preventDefault(); its[(i + d + its.length) % its.length].focus(); }
  });

  // Outside taps close the popovers.
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !scope.contains(e.target)) openMenu(false);
    if (!pop.hidden && !pop.contains(e.target) && !speed.contains(e.target)) openSlider(false);
  }, true);

  let lastDate = '';
  function render(s, ch) {
    if (!ch || ch.has('playing')) {
      play.setAttribute('aria-pressed', s.playing);
      play.setAttribute('aria-label', s.playing ? 'Pause' : 'Play');
    }
    if (!ch || ch.has('days')) {
      const t = formatDate(s.days);
      if (t !== lastDate) { lastDate = t; date.textContent = t; date.setAttribute('aria-label', `Date ${t}, change`); }
    }
    if (!ch || ch.has('speed')) {
      const l = speedLabel(s.speed);
      speed.textContent = l;
      speed.setAttribute('aria-label', `Speed ${l}. Tap to change, long-press for a slider`);
      out.textContent = l;
      if (!pop.hidden && document.activeElement !== range) range.value = toSlider(s.speed);
      for (const m of marks.children) m.setAttribute('aria-pressed', Math.abs(+m.dataset.v - s.speed) / s.speed < 1e-6);
    }
    if (!ch || ch.has('scope') || ch.has('mode') || ch.has('selectedFlight')) {
      const name = scopeName(s.scope);
      const locked = s.mode === 'mission' && !!s.selectedFlight;
      const [a, b] = s.scope === 'solar' ? ['Solar', ' System'] : [s.scope.slice(7), ' system'];
      scope.querySelector('.sc-name').textContent = a;
      scope.querySelector('.sc-suffix').textContent = b;
      scope.classList.toggle('locked', locked);
      const rec = locked && index && index.flights[s.selectedFlight];
      scope.setAttribute('aria-label', `View scope: ${name}${rec ? `. Locked to ${rec.name}` : ''}. Open menu`);
    }
  }
  render(get());
  subscribe(render);
  return {
    close() { if (!menu.hidden) openMenu(false); if (!pop.hidden) openSlider(false); },
  };
}
