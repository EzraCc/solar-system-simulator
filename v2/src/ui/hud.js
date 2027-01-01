// HUD (P2.2, P3.2, F-round 1): play/pause; the date chip (the only date
// display; its precision follows the speed, F1/F2) opens the date picker;
// the speed select (native <select>, presets for the current scope, F3);
// the scope chip (a menu: Exit mission, Solar System and every planet
// system, the relevant ones first, F5), with a lock icon in Mission mode;
// the ⚙ Display button (display.js). Entering a system view sets v1's
// system speed and returning to the Solar System restores the user's solar
// speed (F4).
import { SYSTEM_VIEW_PRIMARIES, dateFromDaysSinceJ2000, resolveLockedMoonElements, systemPrimaryForBodyName } from '../../../engine/index.js';
import { SYSTEM_DEFAULT_SPEED } from '../render/scopes.js';
import { get, set, subscribe } from '../state.js';
import { formatDate } from './router.js';

// Days per real second, slowest first.
const MIN = 1 / 1440, HOUR = 1 / 24;
export const SOLAR_SPEEDS = [
  [1 / 86400, 'real time'],
  [HOUR, '1 h/s'],
  [1, '1 d/s'],
  [365.25 / 60, '1 yr/min'],
  [30.4375, '1 mo/s'],
  [365.25, '1 yr/s'],
];
export const SYSTEM_SPEEDS = [
  [1 / 86400, 'real time'],
  [MIN, '1 min/s'],
  [10 * MIN, '10 min/s'],
  [HOUR, '1 h/s'],
  [0.25, '6 h/s'],
  [1, '1 d/s'],
  [7, '1 wk/s'],
];
export const SPEEDS = SOLAR_SPEEDS; // P2/P3 name
const ALL = [...SYSTEM_SPEEDS, ...SOLAR_SPEEDS];

export function speedLabel(v) {
  const hit = ALL.find(([d]) => Math.abs(d - v) / d < 2e-3);
  if (hit) return hit[1];
  if (v < MIN) return `${+(v * 86400).toPrecision(2)}× real`;
  if (v < HOUR) return `${+(v * 1440).toPrecision(2)} min/s`;
  if (v < 1) return `${+(v * 24).toPrecision(2)} h/s`;
  if (v < 30) return `${+v.toPrecision(2)} d/s`;
  return `${+(v / 30.4375).toPrecision(2)} mo/s`;
}

// F2: the date at the precision the speed makes readable (UTC):
// >= 1 d/s date only; >= 1 h/s date + hour; faster than 1 min/s date +
// hh:mm; 1 min/s or slower date + hh:mm:ss.
export function precisionFor(speed) {
  if (speed >= 1 - 1e-9) return 'day';
  if (speed >= HOUR - 1e-12) return 'hour';
  if (speed > MIN * (1 + 1e-6)) return 'minute';
  return 'second';
}
export function formatDateTime(days, speed) {
  const p = precisionFor(speed);
  const d = formatDate(days);
  if (p === 'day') return d;
  const t = dateFromDaysSinceJ2000(days);
  if (isNaN(t)) return d;
  const hh = String(t.getUTCHours()).padStart(2, '0');
  if (p === 'hour') return `${d} ${hh}h`;
  const mm = String(t.getUTCMinutes()).padStart(2, '0');
  if (p === 'minute') return `${d} ${hh}:${mm}`;
  return `${d} ${hh}:${mm}:${String(t.getUTCSeconds()).padStart(2, '0')}`;
}

export function scopeName(scope) {
  if (scope === 'heliosphere') return 'Heliosphere'; // F21
  return scope && scope.startsWith('system:') ? scope.slice(7) + ' system' : 'Solar System';
}

// The planet whose view shows a body named in the index ('Mars', 'venus',
// 'Titan', 'Pluto and Charon'), or null (an asteroid, a comet).
function planetOf(name) {
  for (const n of [name, String(name).charAt(0).toUpperCase() + String(name).slice(1)]) {
    const p = systemPrimaryForBodyName(n);
    if (p) return p;
    const m = resolveLockedMoonElements(n);
    if (m) return systemPrimaryForBodyName(m.primaryName);
  }
  return null;
}
// Timeline entries that don't put the craft at the body: contact lost on the
// way there, or a picture taken from afar.
const NOT_THERE = new Set(['lost', 'observation']);

// Systems relevant now: the locked body's, and every planet on the selected
// flight's route: where it left from and went (derived.destinations, in route
// order), its timeline, and the planets with a stay or a pass of their own.
export function relevantSystems(s, index) {
  const out = [];
  const add = (p) => { if (p && SYSTEM_VIEW_PRIMARIES.includes(p) && !out.includes(p)) out.push(p); };
  if (s.lockedBody) add(s.lockedBody === 'Pluto and Charon' ? 'Pluto' : s.lockedBody);
  const rec = s.selectedFlight && index && index.flights[s.selectedFlight];
  if (rec) {
    add('Earth');
    for (const n of (rec.derived && rec.derived.destinations) || []) add(planetOf(n));
    for (const e of rec.timeline || []) if (e.body && !NOT_THERE.has(e.kind)) add(planetOf(e.body));
    for (const p of (rec.derived && rec.derived.primaries) || []) add(p);
    for (const p of Object.keys((rec.derived && rec.derived.passes) || {})) add(p); // flybys on the Sun-centred path
    for (const p of Object.keys((rec.files && rec.files.sys) || {})) add(p);
  }
  if (s.scope.startsWith('system:')) add(s.scope.slice(7));
  return out;
}

export function systemSpeed(P) {
  return SYSTEM_DEFAULT_SPEED[P] || 0.25;
}

export function mountHud({ onDateChip, index, exitMission, closeOthers } = {}) {
  const play = document.getElementById('hud-play');
  const date = document.getElementById('hud-date');
  const dateText = document.getElementById('hud-date-text');
  const count = document.getElementById('hud-count');
  const speed = document.getElementById('hud-speed');
  const scope = document.getElementById('hud-scope');
  const menu = document.getElementById('scope-menu');

  play.addEventListener('click', () => set({ playing: !get().playing }));
  // Space plays and pauses, except in a field or on a control reached with
  // the keyboard: there it does what the control does. A control that only
  // has the focus from a click or tap doesn't keep Space.
  let clicked = null, ours = false;
  addEventListener('pointerdown', (e) => { clicked = e.target; }, true);
  addEventListener('focusin', (e) => { if (clicked && !e.target.contains(clicked)) clicked = null; }, true);
  addEventListener('keydown', (e) => {
    if (e.key !== ' ' || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const a = document.activeElement;
    if (a && a.matches('select, textarea, [contenteditable], input:not([type="checkbox"], [type="radio"], [type="range"], [type="button"])')) return;
    const control = a && a.matches('button, a, summary, input, [role], [tabindex]:not(#viewer)');
    if (control && a !== play && !(clicked && a.contains(clicked))) return;
    e.preventDefault(); // no page scroll, no second press of the clicked control
    ours = true;
    if (!e.repeat) set({ playing: !get().playing });
  });
  // A button is pressed when Space comes up: not after one that played or paused.
  addEventListener('keyup', (e) => { if (e.key === ' ' && ours) { ours = false; e.preventDefault(); } }, true);
  date.addEventListener('click', () => onDateChip && onDateChip());

  // ---- F3: speed select ----
  let optsFor = '';
  function fillSpeeds(s) {
    const list = s.scope.startsWith('system:') ? SYSTEM_SPEEDS : SOLAR_SPEEDS;
    const v = s.speed;
    const known = list.some(([d]) => Math.abs(d - v) / d < 2e-3);
    const sig = `${s.scope}|${known ? '' : v}`;
    if (sig !== optsFor) {
      optsFor = sig;
      const opts = list.map(([d, l]) => new Option(l, String(d)));
      if (!known) {
        const o = new Option(speedLabel(v), String(v));
        const i = list.findIndex(([d]) => d > v);
        opts.splice(i < 0 ? opts.length : i, 0, o);
      }
      speed.replaceChildren(...opts);
    }
    for (const o of speed.options) o.selected = Math.abs(+o.value - v) / v < 2e-3;
    speed.setAttribute('aria-label', `Speed: ${speedLabel(v)}`);
  }
  speed.addEventListener('change', () => set({ speed: +speed.value }));

  // ---- F4: speed follows the scope ----
  let solarSpeed = get().scope === 'solar' ? get().speed : SOLAR_SPEEDS[3][0];
  let lastScope = get().scope;
  function onScope(s) {
    const from = lastScope, to = s.scope;
    lastScope = to;
    if (from === to) return;
    if (from === 'solar') solarSpeed = s.speed;
    if (to.startsWith('system:')) set({ speed: systemSpeed(to.slice(7)) });
    else set({ speed: solarSpeed });
  }
  // A URL that boots into a system view gets its speed too.
  if (lastScope.startsWith('system:')) set({ speed: systemSpeed(lastScope.slice(7)) });

  // ---- F5: scope chip + menu (every system; with a mission selected, only those on its route) ----
  function item(label, value, checked, extra) {
    const b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', value === 'exit' ? 'menuitem' : 'menuitemradio');
    if (value !== 'exit') b.setAttribute('aria-checked', checked);
    b.className = 'menu-item' + (value === 'exit' ? ' exit' : '') + (extra ? ' ' + extra : '');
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
    // F21: v1's view above the Solar System. With a mission selected, only if
    // it went past Pluto, which is what having a heliosphere path means.
    const sel = s.selectedFlight && index && index.flights[s.selectedFlight];
    if (!sel || (sel.files && sel.files.helio)) items.push(item('Heliosphere', 'heliosphere', s.scope === 'heliosphere'));
    const rel = relevantSystems(s, index);
    const sep = (t) => { const p = document.createElement('p'); p.className = 'menu-sep'; p.textContent = t; p.setAttribute('role', 'presentation'); return p; };
    if (rel.length) {
      items.push(sep(s.selectedFlight ? 'On this route' : 'Here'));
      for (const p of rel) items.push(item(`${p} system`, 'system:' + p, s.scope === 'system:' + p, 'rel'));
    }
    // A mission lists the planets it went to and no others (user, 2026-12-30).
    const rest = s.selectedFlight ? [] : SYSTEM_VIEW_PRIMARIES.filter((p) => !rel.includes(p));
    if (rest.length) {
      items.push(sep(rel.length ? 'Other planet systems' : 'Planet systems'));
      for (const p of rest) items.push(item(`${p} system`, 'system:' + p, s.scope === 'system:' + p));
    }
    menu.replaceChildren(...items);
    const r = scope.getBoundingClientRect();
    menu.style.left = `${Math.max(8, Math.min(innerWidth - 248, r.left))}px`;
    menu.style.top = `${r.bottom + 6}px`;
    menu.style.maxHeight = `${innerHeight - r.bottom - 16}px`;
    (menu.querySelector('[aria-checked="true"]') || menu.querySelector('[data-value]')).focus();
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
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !scope.contains(e.target)) openMenu(false);
  }, true);

  let lastDate = '';
  const label = () => date.setAttribute('aria-label', `Date ${lastDate} UTC${count.hidden ? '' : `, ${count.textContent} spacecraft active`}. Change date`);
  function render(s, ch) {
    if (!ch || ch.has('playing')) {
      play.setAttribute('aria-pressed', s.playing);
      play.setAttribute('aria-label', s.playing ? 'Pause' : 'Play');
    }
    if (!ch || ch.has('days') || ch.has('speed')) {
      const t = formatDateTime(s.days, s.speed);
      if (t !== lastDate) {
        lastDate = t;
        dateText.textContent = t;
        date.dataset.precision = precisionFor(s.speed);
        label();
      }
    }
    if (!ch || ch.has('speed') || ch.has('scope')) fillSpeeds(s);
    if (!ch || ch.has('scope') || ch.has('mode') || ch.has('selectedFlight')) {
      const name = scopeName(s.scope);
      const locked = s.mode === 'mission' && !!s.selectedFlight;
      const [a, b] = s.scope === 'solar' ? ['Solar', ' System'] : s.scope === 'heliosphere' ? ['Heliosphere', ''] : [s.scope.slice(7), ' system']; // F21
      scope.querySelector('.sc-name').textContent = a;
      scope.querySelector('.sc-suffix').textContent = b;
      scope.classList.toggle('locked', locked);
      const rec = locked && index && index.flights[s.selectedFlight];
      scope.setAttribute('aria-label', `View: ${name}${rec ? `. Locked to ${rec.name}` : ''}. Choose a view`);
    }
  }
  render(get());
  const setCount = (n) => { count.hidden = n === null || n === undefined; count.textContent = n ?? ''; label(); };
  const nc = document.getElementById('now-count');
  if (nc && nc.dataset.count) setCount(+nc.dataset.count);
  document.addEventListener('v2:active', (e) => setCount(e.detail));
  subscribe((s, ch) => {
    if (ch.has('scope')) onScope(s); // may set speed (a nested set renders it)
    render(s, ch);
  });
  return {
    close() { if (!menu.hidden) openMenu(false); },
    // F1b: the active count sits on the date chip (set by the Now tab).
    setCount,
  };
}
