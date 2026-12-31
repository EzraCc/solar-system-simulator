// Now tab (P2.3; F-round 1): what's active on the sim date. A native date
// picker opened from the HUD date chip (F6), Today / +-1 yr, and the list of
// spacecraft active on the sim date with a phase chip each. Everything comes from the index
// (derived.span / endpoints / primaries) and needs no path files.
import {
  flightActiveSpan, flightColor, resolveBodyKeyName, PLANET_ORDER, HELIO_CROSSINGS,
  daysSinceJ2000, dateFromDaysSinceJ2000, parseFlightDate,
} from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { formatDate, parseDate, noteDateChosen } from './router.js';
import { layout } from './layout.js';
import { selectFlight, exitMission } from './taps.js';
import { phasesFor, chapterAt } from './chapters.js';
import { onFlightChange } from '../../../engine/index.js';
import { isPlannedAt } from '../render/planned.js';

// F8: decade chips are hidden until the decade summary exists (later feature).
const SHOW_DECADES = false;
const DECADES = [1960, 1970, 1980, 1990, 2000, 2010, 2020, 2030];

// [start, end] in sim days; end Infinity while still operating.
function span(key, rec) {
  const s = rec.derived && rec.derived.span;
  if (s) return [s[0], s[1] === null ? Infinity : s[1]];
  return flightActiveSpan(key);
}

function shortName(name) { return String(name).replace(/\s*\([^)]*\)\s*$/, ''); }

function placeName(ref) {
  const m = typeof ref === 'string' && ref.match(/^([A-Za-z]+)_(L[1-5])$/);
  if (m) return `Sun–${m[1]} ${m[2]}`;
  const n = resolveBodyKeyName(ref);
  return n ? shortName(n) : typeof ref === 'string' ? ref : null;
}

const crossings = {};
for (const c of HELIO_CROSSINGS) (crossings[c.flight] ||= {})[c.kind] = daysSinceJ2000(parseFlightDate(c.date));

// Phase chip text + class for an active flight at sim day t, index only.
export function phaseOf(key, rec, t) {
  const dv = rec.derived || {};
  const ep = dv.endpoints || {};
  const dest = ep.destinationBody;
  // endpoints.arrival is the arrival at the destination; derived.arrivalDays
  // is where the drawn path ends (Juno: 2016 vs. its end of mission).
  const arr = ep.arrival ? daysSinceJ2000(parseFlightDate(ep.arrival)) : dv.arrivalDays;
  const arrived = arr !== undefined && t >= arr;
  if (rec.category === 'near-earth') return ['solar orbit near Earth', 'orbit'];
  if (typeof dest === 'string') {
    const name = placeName(dest);
    if (!arrived) return [`cruise → ${name}`, 'cruise'];
    if (rec.category === 'lagrange') return [`at ${name}`, 'orbit'];
    if (PLANET_ORDER.includes(dest) && (dv.primaries || []).includes(dest)) return [`in orbit at ${name}`, 'orbit'];
    return [`at ${name}`, 'orbit'];
  }
  // A fixed end point: a path that runs out in open space. The index has
  // no per-flyby dates, so these chips describe the mission, not the
  // exact leg (chapters in P3 will).
  const c = crossings[key];
  if (c && c.hp !== undefined && t >= c.hp) return ['interstellar space', 'deep'];
  if (c && c.ts !== undefined && t >= c.ts) return ['heliosheath', 'deep'];
  const label = rec.destinationLabel || '';
  const solar = label.match(/^(close )?solar orbit/i);
  if (arrived) {
    if (rec.files && rec.files.helio) return ['outer heliosphere', 'deep'];
    if (solar || /then solar orbit/i.test(label)) return ['solar orbit', 'orbit'];
    return ['extended mission', 'deep'];
  }
  const prim = dv.primaries || [];
  if (prim.length > 1) return [`tour: ${prim[0]} → ${prim[prim.length - 1]}`, 'cruise'];
  if (prim.length === 1) return [`${prim[0]} flyby`, 'cruise'];
  if (solar) return [solar[0].toLowerCase(), 'orbit'];
  const lost = label.match(/^(\S+) \(contact lost on the way\)/);
  if (lost) return [`cruise → ${lost[1]}`, 'cruise'];
  const fly = label.match(/^([^(,]+?) \(flyby\)/);
  if (fly) return [`${fly[1]} flyby`, 'cruise'];
  return ['in flight', 'cruise'];
}

// Active flights at sim day t, in launch order.
export function activeFlights(index, t) {
  const out = [];
  for (const key of index.order) {
    const rec = index.flights[key];
    const [a, b] = span(key, rec);
    if (t >= a && t <= b) out.push({ key, rec, start: a, phase: phaseOf(key, rec, t) });
  }
  return out.sort((x, y) => x.start - y.start);
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// Chip class per phase kind.
const KIND_CLASS = { launch: 'cruise', cruise: 'cruise', flyby: 'cruise', orbit: 'orbit', arrival: 'orbit', ground: 'orbit', ts: 'deep', hp: 'deep', end: 'deep', lost: 'deep' };

// A row's phase: the current mission phase (the phase bar's chapter) once
// the flight's path is loaded (the index carries the timeline spans), else
// the index-only guess.
// Two refinements keep the list informative: the closing "Ongoing" /
// "Last contact" span gives way to the phase it ends (every row on today's
// date would say "Ongoing"), and a bare "Cruise" (no target) shows the
// index's where-it-is wording when that says more ("heliosheath", "solar
// orbit near Earth"). Targeted phases ("Cruise → Pluto", flybys, orbits)
// always match the bar exactly.
function rowPhase(key, rec, t, guess) {
  const chs = phasesFor(key, { rows: true });
  if (!chs || !chs.length) return guess;
  let i = chapterAt(chs, t);
  if (i === null) return guess;
  if (chs[i].kind === 'end') {
    let j = null;
    for (let k = i - 1; k >= 0; k--) if (chs[k].kind !== 'end' && t >= chs[k].start - 0.5 && t <= chs[k].end + 0.5) { j = k; break; }
    if (j === null) return guess;
    i = j;
  }
  const c = chs[i];
  if (c.kind === 'cruise' && c.title === 'Cruise' && guess[1] !== 'cruise') return guess;
  return [c.title, KIND_CLASS[c.kind] || 'cruise'];
}

export function mountNow(index, { onSelect } = {}) {
  const countEl = document.getElementById('now-count');
  const form = document.getElementById('date-form');
  const native = document.getElementById('date-native');
  const closeBtn = document.getElementById('date-close');
  const presets = document.getElementById('presets');
  const list = document.getElementById('active-list');
  const body = document.getElementById('sheet-body');
  const pill = document.getElementById('peek-pill');
  pill.addEventListener('click', () => set({ tab: 'now', sheet: 'half' }));

  // ---- F6: the date sheet is one native date input (the device's locale
  // decides how dates are typed); it applies on change. ----
  function goTo(days) {
    if (days === null || !Number.isFinite(days)) return false;
    set({ days, playing: false });
    noteDateChosen(); // a date chosen in a pane goes into the URL
    return true;
  }
  function showForm(open, focus) {
    form.hidden = !open;
    if (open) {
      const d = formatDate(get().days);
      native.value = /^\d{4}-/.test(d) ? d : '';
      if (focus) {
        native.focus();
        try { native.showPicker && native.showPicker(); } catch (e) { /* needs a user gesture; the field is focused anyway */ }
      }
    }
  }
  native.addEventListener('change', () => { if (native.value) goTo(parseDate(native.value)); });
  closeBtn.addEventListener('click', () => { showForm(false); document.getElementById('hud-date').focus(); });
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { e.preventDefault(); showForm(false); document.getElementById('hud-date').focus(); }
  });

  // ---- presets: Today and +-1 year (decades behind SHOW_DECADES) ----
  const addChip = (label, aria, fn, cls) => {
    const b = el('button', 'chip' + (cls ? ' ' + cls : ''), label);
    b.type = 'button';
    if (aria) b.setAttribute('aria-label', aria);
    b.addEventListener('click', fn);
    presets.appendChild(b);
    return b;
  };
  const shiftYears = (n) => {
    const d = dateFromDaysSinceJ2000(get().days);
    d.setUTCFullYear(d.getUTCFullYear() + n);
    goTo(daysSinceJ2000(d));
  };
  addChip('Today', 'Go to today', () => goTo(daysSinceJ2000(new Date())));
  addChip('−1 yr', 'Back one year', () => shiftYears(-1));
  addChip('+1 yr', 'Forward one year', () => shiftYears(1));
  if (SHOW_DECADES) {
    presets.appendChild(el('span', 'sep'));
    for (const y of DECADES) addChip(`${y}s`, `Go to ${y}-01-01`, () => goTo(parseDate(`${y}-01-01`)), 'decade');
  }

  // ---- active list ----
  let sig = '';
  // A flight's data arrived: its phase may now be exact.
  let again = 0;
  onFlightChange(() => { if (!again) again = setTimeout(() => { again = 0; renderList(get()); }, 50); });
  function renderList(s) {
    const t = s.days;
    const act = activeFlights(index, t);
    for (const a of act) {
      a.phase = rowPhase(a.key, a.rec, t, a.phase);
      if (isPlannedAt(a.key, t)) a.phase = [`${a.phase[0]} · planned`, `${a.phase[1]} planned`]; // render/planned.js
    }
    const dateStr = formatDate(t);
    const nsig = act.map((a) => a.key + ':' + a.phase[0]).join('|') + '#' + dateStr;
    if (nsig === sig) return;
    sig = nsig;
    countEl.innerHTML = '';
    // F1b: no date here (the HUD chip is the only date); the count also
    // shows on the HUD date chip (event 'v2:active').
    countEl.append(el('b', null, String(act.length)), ' spacecraft active');
    countEl.dataset.count = act.length;
    pill.replaceChildren(el('b', null, String(act.length)), ' active ›');
    document.dispatchEvent(new CustomEvent('v2:active', { detail: act.length }));
    list.dataset.count = act.length;

    const frag = document.createDocumentFragment();
    for (const { key, rec, start, phase } of act) {
      const li = el('li');
      const b = el('button', 'row');
      b.type = 'button';
      b.dataset.flight = key;
      b.setAttribute('aria-pressed', s.selectedFlight === key);
      const dot = el('span', 'dot');
      dot.style.background = flightColor(key);
      const main = el('span', 'row-main');
      main.append(el('span', 'row-name', rec.name));
      const agency = Array.isArray(rec.agencies) ? rec.agencies.join(' / ') : rec.agency;
      const sub = [agency, `launched ${dateFromDaysSinceJ2000(start).getUTCFullYear()}`].filter(Boolean).join(' · ');
      main.append(el('span', 'row-sub', sub));
      const label = phase[0].charAt(0).toUpperCase() + phase[0].slice(1);
      const ph = el('span', `phase ${phase[1]}`, label);
      b.append(dot, main, ph);
      b.setAttribute('aria-label', `${rec.name}, ${label}${agency ? ', ' + agency : ''}`);
      li.append(b);
      frag.append(li);
    }
    if (!act.length) frag.append(el('li', 'empty', 'No spacecraft were flying on this date. Pick a later date or Today.'));
    list.replaceChildren(frag);
  }
  list.addEventListener('click', (e) => {
    const b = e.target.closest('[data-flight]');
    if (b) (onSelect || selectFlight)(b.dataset.flight);
  });

  function renderSelected(s) {
    for (const b of list.querySelectorAll('[data-flight]')) b.setAttribute('aria-pressed', b.dataset.flight === s.selectedFlight);
  }

  renderList(get());
  subscribe((s, ch) => {
    if (ch.has('days')) renderList(s);
    if (ch.has('selectedFlight')) renderSelected(s);
  });

  // Opens the date form from elsewhere (the HUD date chip).
  return {
    openDateEntry() {
      const s = get();
      const patch = { tab: 'now' };
      if (layout() !== 'desktop' && s.sheet === 'peek') patch.sheet = 'half';
      set(patch);
      if (form.hidden) { body.scrollTop = 0; showForm(true, true); } else showForm(false);
    },
  };
}

// Selected-flight strip at the top of the sheet, with a clear button.
export function mountSelection(index) {
  const bar = document.getElementById('sheet-sel');
  const dot = document.getElementById('sel-dot');
  const name = document.getElementById('sel-name');
  document.getElementById('sel-clear').addEventListener('click', exitMission);
  function render(s) {
    const key = s.selectedFlight;
    const rec = key && index.flights[key];
    bar.hidden = !rec;
    if (!rec) return;
    dot.style.background = flightColor(key);
    name.textContent = rec.name;
    document.getElementById('sel-clear').setAttribute('aria-label', `Exit mission: ${rec.name}`);
  }
  render(get());
  subscribe((s, ch) => { if (ch.has('selectedFlight')) render(s); });
}
