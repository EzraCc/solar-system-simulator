// Missions tab (P3.2, docs/ux-plan.md 3.5): search over name, aka, agencies,
// destinations, rocket, and every asteroid, comet or dwarf planet it met or
// observed (a search for one lists its missions); filters for agency, target,
// decade and status, folded away (any of the picks in a group, all groups together); A–Z by default with a launch-date sort. A row tap
// selects the flight (Mission mode). Index only: no path files.
import { flightColor, SMALL_BODIES, dateFromDaysSinceJ2000, daysSinceJ2000 } from '../../../engine/index.js';
import { get, subscribe } from '../state.js';
import { selectFlight } from './taps.js';

const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

// Status groups from the free-text index status and the derived span.
export function statusGroup(rec, today = daysSinceJ2000(new Date())) {
  const st = fold(rec.status);
  const end = rec.derived && rec.derived.span ? rec.derived.span[1] : null;
  if (/en route/.test(st) || ((end === null || end > today) && !rec.lastContact)) return 'Active';
  if (/partial/.test(st)) return 'Partial';
  if (/^success/.test(st)) return 'Success';
  return 'Failed';
}

// Targets: destinations other than Earth (Earth when that's all there is).
export function targetsOf(rec) {
  const d = (rec.derived && rec.derived.destinations) || [];
  const t = d.filter((x) => x !== 'Earth');
  const prim = ((rec.derived && rec.derived.primaries) || []).concat(Object.keys((rec.derived && rec.derived.passes) || {}));
  for (const p of prim) if (!t.includes(p) && !t.includes(p + ' and Charon')) t.push(p);
  return t.length ? t : d.slice(0, 1);
}

// What the agencies' short names stand for, shown under the picked ones. The
// country in brackets only where the name doesn't say it (user, 2026-12-30).
const AGENCY_NAMES = {
  NASA: 'National Aeronautics and Space Administration (United States)',
  USSR: 'Soviet space program (a country, not one agency)',
  ESA: 'European Space Agency',
  ISAS: 'Institute of Space and Astronautical Science (Japan), now part of JAXA',
  JAXA: 'Japan Aerospace Exploration Agency',
  CNSA: 'China National Space Administration',
  'DFVLR (West Germany)': 'German Test and Research Institute for Aviation and Space Flight, now DLR',
  ISRO: 'Indian Space Research Organisation',
  DOD: 'Department of Defense (United States)',
  ASI: 'Italian Space Agency',
  Roscosmos: 'State space corporation (Russia)',
  MBRSC: 'Mohammed Bin Rashid Space Centre (United Arab Emirates)',
};

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
const INFO_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 2a8 8 0 1 1 0 16 8 8 0 0 1 0-16zm-1 7v6h2v-6zm0-4v2h2V7z"/></svg>';
const shortName = (n) => String(n).replace(/ and Charon$/, '');

export function mountMissions(index, { cards } = {}) {
  const q = document.getElementById('ms-q');
  const sortBtn = document.getElementById('ms-sort');
  const filters = document.getElementById('ms-filters');
  const count = document.getElementById('ms-count');
  const list = document.getElementById('ms-list');

  const rows = index.order.map((key) => {
    const rec = index.flights[key];
    const launch = rec.derived.launchDays;
    const year = dateFromDaysSinceJ2000(launch).getUTCFullYear();
    const agencies = rec.agencies || (rec.agency ? [rec.agency] : []);
    const targets = targetsOf(rec).map(shortName);
    const aka = [].concat(rec.aka || []);
    const met = Object.values(SMALL_BODIES).filter((b) => b.targetOfFlights.includes(key)).map((b) => b.name);
    return {
      key, rec, launch, year, agencies, targets, met, status: statusGroup(rec),
      names: [rec.name, ...aka].map(fold),
      decade: Math.floor(year / 10) * 10,
      hay: fold([rec.name, ...aka, ...agencies, ...targets, ...(rec.derived.destinations || []), ...met, rec.rocket].join(' ')),
    };
  });

  const count_ = (f) => { const m = new Map(); for (const r of rows) for (const v of f(r)) m.set(v, (m.get(v) || 0) + 1); return m; };
  const byCount = (m) => [...m.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0]))).map((e) => e[0]);
  const GROUPS = [
    { id: 'agency', label: 'Agency', values: byCount(count_((r) => r.agencies)), get: (r) => r.agencies },
    { id: 'target', label: 'Target', values: byCount(count_((r) => r.targets)), get: (r) => r.targets },
    { id: 'decade', label: 'Decade', values: [...new Set(rows.map((r) => r.decade))].sort(), get: (r) => [r.decade], fmt: (v) => `${v}s` },
    { id: 'status', label: 'Status', values: ['Active', 'Success', 'Partial', 'Failed'], get: (r) => [r.status] },
  ];
  const active = Object.fromEntries(GROUPS.map((g) => [g.id, new Set()])); // values as strings
  let sort = 'az';

  // Folded: one Filters button, then a heading per group, then its chips.
  const fbtn = document.getElementById('ms-fbtn');
  const clear = document.getElementById('ms-clear');
  const picked = {}; // group id -> the heading's list of what is picked
  for (const g of GROUPS) {
    const box = el('details', 'acc ms-group');
    const head = el('summary');
    picked[g.id] = el('span', 'ms-picked');
    head.append(el('span', null, g.label), picked[g.id]);
    const chips = el('div', 'ms-chips');
    chips.setAttribute('role', 'group');
    chips.setAttribute('aria-label', `Filter by ${g.label.toLowerCase()}`);
    for (const v of g.values) {
      const b = el('button', 'chip ms-chip', g.fmt ? g.fmt(v) : String(v));
      b.type = 'button';
      b.dataset.group = g.id;
      b.dataset.value = String(v);
      chips.append(b);
    }
    box.append(head, chips);
    if (g.id === 'agency') box.append(el('ul', 'ms-names'));
    filters.append(box);
  }
  const names = filters.querySelector('.ms-names');
  names.setAttribute('aria-live', 'polite');
  function showPicks() {
    let n = 0;
    for (const g of GROUPS) {
      const on = active[g.id];
      n += on.size;
      picked[g.id].textContent = g.values.filter((v) => on.has(String(v))).map((v) => (g.fmt ? g.fmt(v) : v)).join(', ');
    }
    for (const b of filters.querySelectorAll('[data-group]')) b.setAttribute('aria-pressed', active[b.dataset.group].has(b.dataset.value));
    names.replaceChildren(...GROUPS[0].values.filter((v) => active.agency.has(v)).map((v) => {
      const li = el('li');
      li.append(el('b', null, v), AGENCY_NAMES[v] ? `: ${AGENCY_NAMES[v]}` : '');
      return li;
    }));
    fbtn.textContent = n ? `Filters (${n})` : 'Filters';
    fbtn.classList.toggle('on', n > 0);
    clear.hidden = !n;
  }
  fbtn.addEventListener('click', () => {
    filters.hidden = !filters.hidden;
    fbtn.setAttribute('aria-expanded', !filters.hidden);
  });
  clear.addEventListener('click', () => {
    for (const on of Object.values(active)) on.clear();
    showPicks();
    render();
    fbtn.focus({ preventScroll: true });
  });
  filters.addEventListener('click', (e) => {
    const b = e.target.closest('[data-group]');
    if (!b) return;
    const on = active[b.dataset.group];
    if (!on.delete(b.dataset.value)) on.add(b.dataset.value);
    showPicks();
    render();
  });
  showPicks();
  q.addEventListener('input', render);
  q.addEventListener('keydown', (e) => { if (e.key === 'Escape' && q.value) { e.preventDefault(); e.stopPropagation(); q.value = ''; render(); } });
  sortBtn.addEventListener('click', () => {
    sort = sort === 'az' ? 'launch' : 'az';
    sortBtn.textContent = sort === 'az' ? 'A–Z' : 'Launch';
    sortBtn.setAttribute('aria-label', sort === 'az' ? 'Sort: A to Z. Change to launch date' : 'Sort: launch date. Change to A to Z');
    render();
  });

  function render() {
    const terms = fold(q.value).split(/\s+/).filter(Boolean);
    const hit = rows.filter((r) => terms.every((t) => r.hay.includes(t)) &&
      GROUPS.every((g) => !active[g.id].size || g.get(r).some((v) => active[g.id].has(String(v)))));
    hit.sort(sort === 'az' ? (a, b) => a.rec.name.localeCompare(b.rec.name, 'en', { sensitivity: 'base' }) : (a, b) => a.launch - b.launch);
    // With a query, name / aka matches come first (whole phrase, then a
    // name that starts with it), then the rest in the chosen order.
    const phrase = terms.join(' ');
    if (phrase) {
      const rank = (r) => (r.names.some((n) => n === phrase) ? 0 : r.names.some((n) => n.startsWith(phrase)) ? 1 : r.names.some((n) => n.includes(phrase)) ? 2 : 3);
      const ranked = hit.map((r, i) => [rank(r), i, r]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      hit.length = 0;
      for (const x of ranked) hit.push(x[2]);
    }
    const sel = get().selectedFlight;
    const frag = document.createDocumentFragment();
    for (const r of hit) {
      const li = el('li');
      const b = el('button', 'row');
      b.type = 'button';
      b.dataset.flight = r.key;
      b.setAttribute('aria-pressed', sel === r.key);
      const dot = el('span', 'dot');
      dot.style.background = flightColor(r.key);
      const main = el('span', 'row-main');
      main.append(el('span', 'row-name', r.rec.name));
      // Show the alternate name that matched the search, if any.
      const akaHit = phrase && !fold(r.rec.name).includes(phrase) && (r.rec.aka || []).find((a) => fold(a).includes(phrase));
      if (akaHit) main.append(el('span', 'row-aka', `also ${akaHit}`));
      // ... or the small body that did, unless the row already names it.
      const bodyHit = phrase && !akaHit && !fold([r.rec.name, ...r.targets].join(' ')).includes(phrase) && r.met.find((n) => fold(n).includes(phrase));
      if (bodyHit) main.append(el('span', 'row-aka', `includes ${bodyHit}`));
      main.append(el('span', 'row-sub', [r.agencies.join(' / '), r.year, r.targets.join(', ')].filter(Boolean).join(' · ')));
      const st = el('span', `phase ${r.status === 'Active' ? 'cruise' : r.status === 'Success' ? 'orbit' : 'deep'}`, r.status);
      b.append(dot, main, st);
      b.setAttribute('aria-label', `${r.rec.name}, ${r.agencies.join(' / ')}, launched ${r.year}, ${r.status}. Follow`);
      const info = el('button', 'icon-btn small row-info');
      info.type = 'button';
      info.dataset.info = r.key;
      info.setAttribute('aria-label', `${r.rec.name}: mission card`);
      info.innerHTML = INFO_SVG;
      li.className = 'has-info';
      li.append(b, info);
      frag.append(li);
    }
    if (!hit.length) frag.append(el('li', 'empty', 'No missions match. Clear a filter or the search.'));
    list.replaceChildren(frag);
    list.dataset.count = hit.length;
    count.textContent = `${hit.length} of ${rows.length} missions`;
  }
  list.addEventListener('click', (e) => {
    const i = e.target.closest('[data-info]');
    if (i) { cards && cards.openMission(i.dataset.info); return; }
    const b = e.target.closest('[data-flight]');
    if (b) (cards ? cards.follow : selectFlight)(b.dataset.flight, { jumpIfInactive: true });
  });
  render();
  subscribe((s, ch) => {
    if (ch.has('selectedFlight')) for (const b of list.querySelectorAll('[data-flight]')) b.setAttribute('aria-pressed', b.dataset.flight === s.selectedFlight);
  });
}
