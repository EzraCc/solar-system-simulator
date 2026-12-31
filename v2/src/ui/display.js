// HUD Display menu, first cut (P3.2; docs/ux-plan.md 3.1 "HUD"): presets
// Simple / Explorer / Power plus grouped toggles (Readouts, Layers, Data),
// stored in state.display / state.displayOpts and in localStorage; and the
// readout cards on the viewer for the selected craft (speed, distance from
// the Sun, one-way light time to Earth). F1: no date card; the HUD date chip
// is the only date display and shows the time of day when the speed is slow.
//
// Render reads the layer toggles through displayOptions(state) (they're only
// stored for now; see v2/src/ui/README.md for the list render must support).
import { coastsReady, flightPositionAt, getRaw, pathPending, getBodyPositionAtDays, getCraftVelocity, AU_KM } from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { layout } from './layout.js';

export const DISPLAY_GROUPS = [
  { id: 'readouts', title: 'Readouts', items: [
    ['speed', 'Speed', 'How fast the selected craft moves relative to the Sun'],
    ['sunDist', 'Distance from the Sun', 'In astronomical units (AU) and kilometres'],
    ['lightTime', 'Light time to Earth', 'How long a radio signal takes to reach Earth, one way'],
  ] },
  { id: 'layers', title: 'Layers', items: [
    ['orbits', 'Planet orbits', 'The path of each planet around the Sun'],
    ['flightPaths', 'All active paths', 'The path of every spacecraft now flying, not only the one you select. Takes a while to load'],
    ['labels', 'Labels', 'Names next to planets and spacecraft'],
    ['moons', 'Moons', 'Moons around their planets'],
    ['smallBodies', 'Small bodies', 'Dwarf planets at any date; asteroids and comets around their missions'],
    ['currentOrbitOnly', 'Current orbit only', 'Of the selected spacecraft\u2019s path, only the orbit it is on'],
  ] },
  { id: 'data', title: 'Data', items: [
    ['waypoints', 'Fitted waypoints', 'Coming later: the JPL Horizons points each path is fitted to'],
  ] },
];
export const DISPLAY_KEYS = DISPLAY_GROUPS.flatMap((g) => g.items.map((i) => i[0]));
const PENDING = new Set(['waypoints']); // shown, not switchable yet

const SIMPLE = { date: true, speed: true, sunDist: true, lightTime: false, flightPaths: false, orbits: true, labels: true, moons: false, smallBodies: false, waypoints: false };
export const PRESETS = {
  simple: SIMPLE,
  explorer: { ...SIMPLE, lightTime: true, moons: true, smallBodies: true },
  power: Object.fromEntries(DISPLAY_KEYS.map((k) => [k, k !== 'currentOrbitOnly'])), // hides, so no preset has it
};
const PRESET_LABEL = { simple: 'Simple', explorer: 'Explorer', power: 'Power' };
const STORE = 'v2.display';

// The toggles in effect: the preset's, or displayOpts when 'custom'.
export function displayOptions(s = get()) {
  if (s.display === 'custom' && s.displayOpts) return { ...PRESETS.simple, ...s.displayOpts };
  return PRESETS[s.display] || PRESETS.simple;
}

function load() {
  try {
    const v = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (!v) return null;
    if (PRESETS[v.display]) return { display: v.display, displayOpts: null };
    if (v.display === 'custom' && v.opts && typeof v.opts === 'object') {
      const o = {};
      for (const k of DISPLAY_KEYS) o[k] = !!v.opts[k];
      return { display: 'custom', displayOpts: o };
    }
  } catch (e) { /* private mode or bad JSON: defaults */ }
  return null;
}
function save(s) {
  try { localStorage.setItem(STORE, JSON.stringify({ display: s.display, opts: s.display === 'custom' ? s.displayOpts : undefined })); } catch (e) { /* ignore */ }
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function mountDisplay({ closeOthers } = {}) {
  const btn = document.getElementById('hud-display');
  const menu = document.getElementById('display-menu');
  const presets = document.getElementById('dm-presets');
  const groups = document.getElementById('dm-groups');
  const closeBtn = document.getElementById('display-close');

  const stored = load();
  if (stored) set(stored);

  for (const id of Object.keys(PRESETS)) {
    const b = el('button', 'chip dm-preset', PRESET_LABEL[id]);
    b.type = 'button';
    b.setAttribute('role', 'radio');
    b.dataset.preset = id;
    presets.append(b);
  }
  const custom = el('span', 'chip dm-preset dm-custom', 'Custom');
  custom.setAttribute('role', 'radio');
  custom.setAttribute('aria-disabled', 'true');
  custom.dataset.preset = 'custom';
  presets.append(custom);
  presets.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-preset]');
    if (b) set({ display: b.dataset.preset, displayOpts: null });
  });

  for (const g of DISPLAY_GROUPS) {
    const sec = el('fieldset', 'dm-group');
    sec.append(el('legend', 'sec-title', g.title));
    for (const [k, label, info] of g.items) {
      const row = el('label', 'dm-row');
      const cb = el('input');
      cb.type = 'checkbox';
      cb.dataset.key = k;
      cb.className = 'switch';
      if (PENDING.has(k)) cb.disabled = true;
      const txt = el('span', 'dm-text');
      txt.append(el('span', 'dm-label', label), el('span', 'dm-info', info));
      row.append(txt, cb);
      sec.append(row);
    }
    groups.append(sec);
  }
  groups.addEventListener('change', (e) => {
    const k = e.target.dataset && e.target.dataset.key;
    if (!k) return;
    const opts = { ...displayOptions(), [k]: e.target.checked };
    // A toggle that lands exactly on a preset reads as that preset.
    const match = Object.keys(PRESETS).find((p) => DISPLAY_KEYS.every((x) => !!PRESETS[p][x] === !!opts[x]));
    set(match ? { display: match, displayOpts: null } : { display: 'custom', displayOpts: opts });
  });

  function renderMenu(s) {
    const o = displayOptions(s);
    for (const b of presets.children) b.setAttribute('aria-checked', b.dataset.preset === s.display);
    custom.hidden = s.display !== 'custom';
    for (const cb of groups.querySelectorAll('input[data-key]')) cb.checked = !!o[cb.dataset.key];
  }

  function open(on) {
    if (on && closeOthers) closeOthers('display');
    menu.hidden = !on;
    btn.setAttribute('aria-expanded', on);
    menu.dataset.layout = layout();
    if (on) (presets.querySelector('[aria-checked="true"]') || presets.firstChild).focus();
  }
  btn.addEventListener('click', () => open(menu.hidden));
  closeBtn.addEventListener('click', () => { open(false); btn.focus(); });
  menu.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); open(false); btn.focus(); } });
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !btn.contains(e.target)) open(false);
  }, true);

  renderMenu(get());
  subscribe((s, ch) => {
    if (ch.has('display') || ch.has('displayOpts')) { renderMenu(s); save(s); }
  });
  return { close: () => { if (!menu.hidden) open(false); } };
}

// ---- readouts ----
const C_KM_S = 299792.458;

// km/s from a central difference of engine positions over +-1 h (until an
// engine velocity helper exists).
export function craftReadouts(key, t) {
  const p = flightPositionAt(key, t);
  if (!p) return null;
  const h = 1 / 24;
  const a = flightPositionAt(key, t - h), b = flightPositionAt(key, t + h);
  let speed = null;
  // F21: the engine's velocity (past the Sol-view cutoff, the heliosphere path's)
  let v = null;
  try { v = getCraftVelocity(key, t); } catch { v = null; }
  if (v) speed = v.speedKms;
  else if (a && b) speed = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) * AU_KM / (2 * h * 86400);
  const sunAU = Math.hypot(p[0], p[1], p[2]);
  const e = getBodyPositionAtDays('Earth', t);
  const earthKm = Math.hypot(p[0] - e[0], p[1] - e[1], p[2] - e[2]) * AU_KM;
  return { speed, sunAU, earthKm, lightS: earthKm / C_KM_S };
}

export function fmtLight(sec) {
  if (sec < 1) return '< 1 s';
  if (sec < 60) return `${sec.toFixed(1)} s`;
  if (sec < 3600) return `${Math.floor(sec / 60)} min ${Math.round(sec % 60)} s`;
  const h = Math.floor(sec / 3600);
  return `${h} h ${Math.round((sec % 3600) / 60)} min`;
}
function fmtKm(km) {
  if (km >= 1e9) return `${(km / 1e9).toFixed(2)} billion km`;
  if (km >= 1e6) return `${(km / 1e6).toFixed(1)} million km`;
  return `${Math.round(km).toLocaleString('en-US')} km`;
}

export function mountReadouts(index) {
  const box = document.getElementById('readouts');
  const cards = {};
  const make = (k, label) => {
    const c = el('div', 'ro-card');
    c.dataset.ro = k;
    const v = el('span', 'ro-val', '–');
    c.append(el('span', 'ro-label', label), v);
    box.append(c);
    cards[k] = { c, v };
  };
  make('speed', 'Speed');
  make('sunDist', 'From the Sun');
  make('lightTime', 'Light time to Earth');

  let last = 0, lastKey = '';
  function render(s, force) {
    const now = performance.now();
    if (!force && now - last < 100) return; // ~10 updates a second
    last = now;
    const o = displayOptions(s);
    const key = s.selectedFlight;
    const r = key ? craftReadouts(key, s.days) : null;
    for (const k of ['speed', 'sunDist', 'lightTime']) cards[k].c.hidden = !o[k] || !key;
    if (key) {
      const na = !r;
      // No position: still loading or being worked out, or no longer (not yet) flying.
      const none = pathPending(getRaw(key)) || !coastsReady(key, s.days - 1 / 24, s.days + 1 / 24) ? '…' : 'not flying';
      cards.speed.v.textContent = r && r.speed !== null ? `${r.speed.toFixed(2)} km/s` : none;
      cards.sunDist.v.textContent = r ? `${r.sunAU.toFixed(3)} AU` : none;
      cards.sunDist.c.title = r ? fmtKm(r.sunAU * AU_KM) : '';
      cards.lightTime.v.textContent = r ? fmtLight(r.lightS) : none;
      for (const k of ['speed', 'sunDist', 'lightTime']) cards[k].c.classList.toggle('na', na);
    }
    if (key !== lastKey) {
      lastKey = key;
      const rec = key && index.flights[key];
      box.setAttribute('aria-label', rec ? `Readouts for ${rec.name}` : 'Readouts');
    }
    box.hidden = Object.values(cards).every((x) => x.c.hidden);
  }
  render(get(), true);
  subscribe((s, ch) => {
    const force = ch.has('selectedFlight') || ch.has('display') || ch.has('displayOpts') || !s.playing;
    if (ch.has('days') || force) render(s, force);
  });
  return { refresh: () => render(get(), true) };
}
