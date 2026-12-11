// Missions tab (P3.2, docs/ux-plan.md 3.5): search over name, aka, agencies,
// destinations and rocket; single-choice filter chips for agency, target,
// decade and status; A–Z by default with a launch-date sort. A row tap
// selects the flight (Mission mode). Index only: no path files.
import { flightColor, dateFromDaysSinceJ2000, daysSinceJ2000 } from '../../../engine/index.js';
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
  for (const p of (rec.derived && rec.derived.primaries) || []) if (!t.includes(p) && !t.includes(p + ' and Charon')) t.push(p);
  return t.length ? t : d.slice(0, 1);
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
const shortName = (n) => String(n).replace(/ and Charon$/, '');

export function mountMissions(index) {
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
    return {
      key, rec, launch, year, agencies, targets, status: statusGroup(rec),
      decade: Math.floor(year / 10) * 10,
      hay: fold([rec.name, ...aka, ...agencies, ...targets, ...(rec.derived.destinations || []), rec.rocket].join(' ')),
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
  const active = { agency: null, target: null, decade: null, status: null };
  let sort = 'az';

  for (const g of GROUPS) {
    const row = el('div', 'ms-group');
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', `Filter by ${g.label.toLowerCase()}`);
    row.append(el('span', 'ms-glabel', g.label));
    for (const v of g.values) {
      const b = el('button', 'chip ms-chip', g.fmt ? g.fmt(v) : String(v));
      b.type = 'button';
      b.dataset.group = g.id;
      b.dataset.value = String(v);
      b.setAttribute('aria-pressed', 'false');
      row.append(b);
    }
    filters.append(row);
  }
  filters.addEventListener('click', (e) => {
    const b = e.target.closest('[data-group]');
    if (!b) return;
    const g = b.dataset.group;
    active[g] = active[g] === b.dataset.value ? null : b.dataset.value;
    for (const c of filters.querySelectorAll(`[data-group="${g}"]`)) c.setAttribute('aria-pressed', c.dataset.value === active[g]);
    render();
  });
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
      GROUPS.every((g) => active[g.id] === null || g.get(r).map(String).includes(active[g.id])));
    hit.sort(sort === 'az' ? (a, b) => a.rec.name.localeCompare(b.rec.name, 'en', { sensitivity: 'base' }) : (a, b) => a.launch - b.launch);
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
      main.append(el('span', 'row-sub', [r.agencies.join(' / '), r.year, r.targets.join(', ')].filter(Boolean).join(' · ')));
      const st = el('span', `phase ${r.status === 'Active' ? 'cruise' : r.status === 'Success' ? 'orbit' : 'deep'}`, r.status);
      b.append(dot, main, st);
      b.setAttribute('aria-label', `${r.rec.name}, ${r.agencies.join(' / ')}, launched ${r.year}, ${r.status}`);
      li.append(b);
      frag.append(li);
    }
    if (!hit.length) frag.append(el('li', 'empty', 'No missions match. Clear a filter or the search.'));
    list.replaceChildren(frag);
    list.dataset.count = hit.length;
    count.textContent = `${hit.length} of ${rows.length} missions`;
  }
  list.addEventListener('click', (e) => {
    const b = e.target.closest('[data-flight]');
    if (b) selectFlight(b.dataset.flight, { jumpIfInactive: true });
  });
  render();
  subscribe((s, ch) => {
    if (ch.has('selectedFlight')) for (const b of list.querySelectorAll('[data-flight]')) b.setAttribute('aria-pressed', b.dataset.flight === s.selectedFlight);
  });
}
