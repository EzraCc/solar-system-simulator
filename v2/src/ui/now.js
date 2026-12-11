// Now tab (P2.3, docs/ux-plan.md 3.4 and 3.8): big date chip with an
// exact-entry form, date presets, and the list of spacecraft active on the
// sim date with a phase chip each. Everything comes from the index
// (derived.span / endpoints / primaries) and needs no path files.
import {
  flightActiveSpan, flightColor, resolveBodyKeyName, PLANET_ORDER, HELIO_CROSSINGS,
  daysSinceJ2000, dateFromDaysSinceJ2000, parseFlightDate,
} from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { formatDate, parseDate } from './router.js';
import { setBadge } from './tabs.js';
import { layout } from './layout.js';

const NOTABLE = [
  ['1977-09-05', 'Voyager 1 launch'],
  ['1979-03-05', 'Voyager 1 at Jupiter'],
  ['1989-08-25', 'Voyager 2 at Neptune'],
  ['2004-07-01', 'Cassini reaches Saturn'],
  ['2012-08-06', 'Curiosity lands'],
  ['2015-07-14', 'New Horizons at Pluto'],
];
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

export function mountNow(index) {
  const countEl = document.getElementById('now-count');
  const chip = document.getElementById('now-date');
  const form = document.getElementById('date-form');
  const native = document.getElementById('date-native');
  const text = document.getElementById('date-text');
  const err = document.getElementById('date-err');
  const presets = document.getElementById('presets');
  const list = document.getElementById('active-list');
  const body = document.getElementById('sheet-body');
  const pill = document.getElementById('peek-pill');
  pill.addEventListener('click', () => set({ tab: 'now', sheet: 'half' }));

  // ---- date entry ----
  function goTo(days) {
    if (days === null || !Number.isFinite(days)) return false;
    set({ days, playing: false });
    return true;
  }
  function showForm(open, focus) {
    form.hidden = !open;
    chip.setAttribute('aria-expanded', open);
    err.hidden = true;
    if (open) {
      const d = formatDate(get().days);
      text.value = d;
      native.value = /^\d{4}-/.test(d) ? d : '';
      if (focus) { text.focus(); text.select(); }
    }
  }
  chip.addEventListener('click', () => showForm(form.hidden, true));
  native.addEventListener('change', () => {
    if (!native.value) return;
    text.value = native.value;
    goTo(parseDate(native.value));
  });
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const d = parseDate(text.value);
    if (d === null) { err.hidden = false; text.focus(); return; }
    goTo(d);
    showForm(false);
    chip.focus();
  });
  form.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { e.preventDefault(); showForm(false); chip.focus(); }
  });

  // ---- presets ----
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
  presets.appendChild(el('span', 'sep'));
  for (const y of DECADES) addChip(`${y}s`, `Go to ${y}-01-01`, () => goTo(parseDate(`${y}-01-01`)));
  presets.appendChild(el('span', 'sep'));
  for (const [d, label] of NOTABLE) {
    const b = addChip(label, `${label}, ${d}`, () => goTo(parseDate(d)), 'note');
    b.dataset.date = d;
  }

  // ---- entry cards (first-run payoff) ----
  document.getElementById('entry-cards').addEventListener('click', (e) => {
    const c = e.target.closest('[data-entry]');
    if (!c) return;
    const where = c.dataset.entry;
    const open = layout() === 'desktop' ? {} : { sheet: get().sheet === 'peek' ? 'half' : get().sheet };
    if (where === 'now') {
      set(open);
      requestAnimationFrame(() => document.getElementById('active-title').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
    } else set({ ...open, tab: where });
  });

  // ---- active list ----
  let sig = '';
  function renderList(s) {
    const t = s.days;
    const act = activeFlights(index, t);
    const dateStr = formatDate(t);
    const today = dateStr === formatDate(daysSinceJ2000(new Date()));
    chip.textContent = dateStr;
    chip.setAttribute('aria-label', `Date ${dateStr}, change`);
    const nsig = act.map((a) => a.key + ':' + a.phase[0]).join('|') + '#' + dateStr;
    if (nsig === sig) return;
    sig = nsig;
    countEl.innerHTML = '';
    countEl.append(el('b', null, String(act.length)), ` spacecraft active ${today ? 'today' : 'on this date'}`);
    countEl.dataset.count = act.length;
    pill.replaceChildren(el('b', null, String(act.length)), ` active ${today ? 'today' : 'on ' + dateStr} ›`);
    setBadge('now', act.length, `${act.length} spacecraft active`);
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
      const ph = el('span', `phase ${phase[1]}`, phase[0]);
      b.append(dot, main, ph);
      b.setAttribute('aria-label', `${rec.name}, ${phase[0]}${agency ? ', ' + agency : ''}`);
      li.append(b);
      frag.append(li);
    }
    if (!act.length) frag.append(el('li', 'empty', 'No spacecraft were flying on this date. Try a decade chip above.'));
    list.replaceChildren(frag);
  }
  list.addEventListener('click', (e) => {
    const b = e.target.closest('[data-flight]');
    if (b) set({ selectedFlight: b.dataset.flight, lockedBody: null, mode: 'mission' });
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
      body.scrollTop = 0;
      showForm(true, true);
    },
  };
}

// Selected-flight strip at the top of the sheet, with a clear button.
export function mountSelection(index) {
  const bar = document.getElementById('sheet-sel');
  const dot = document.getElementById('sel-dot');
  const name = document.getElementById('sel-name');
  document.getElementById('sel-clear').addEventListener('click', () => set({ selectedFlight: null, mode: 'explore' }));
  function render(s) {
    const key = s.selectedFlight;
    const rec = key && index.flights[key];
    bar.hidden = !rec;
    if (!rec) return;
    dot.style.background = flightColor(key);
    name.textContent = rec.name;
    document.getElementById('sel-clear').setAttribute('aria-label', `Clear selection: ${rec.name}`);
  }
  render(get());
  subscribe((s, ch) => { if (ch.has('selectedFlight')) render(s); });
}
