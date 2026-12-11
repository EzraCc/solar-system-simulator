// Chapter bar (P3.2, docs/ux-plan.md 3.3): a flight's journey cut into
// chapters (Launch, Cruise -> X, X flyby, At X, ..., end), a track with a
// playhead at state.days, chips, prev/next. Tapping a chip jumps: it sets
// days, chapter and scope ('system:<P>' for a flyby/orbit chapter at a
// primary with system data, else 'solar').
//
// Chapters are generated here from the index record plus the engine's
// getFlightTimeline (gravity assists, planet stays/tours, explicit timeline
// events from the info file, the final arrival). They are exact once the
// path (and info) are loaded; before that the bar says "loading" so the
// chapter indices in the URL stay stable.
import {
  getRaw, getFlightDates, getFlightTimeline, flightActiveSpan, lastContactDays,
  resolveLockedMoonElements, systemPrimaryForBodyName, hasPart, onFlightChange,
  daysSinceJ2000, parseFlightDate, HELIO_CROSSINGS, flightColor,
} from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { formatDate } from './router.js';
import { layout, onLayoutChange } from './layout.js';

const POINT = 2;   // days either side of a point event (flyby, landing) that count as "in" it
const MIN_CRUISE = 3; // shorter gaps between events get no cruise chapter

function shortName(n) { return String(n).replace(/\s*\([^)]*\)\s*$/, '').replace(/ and Charon$/, ''); }

// Has the flight what the chapters need (path and info, when it has them)?
export function chaptersReady(key) {
  return hasPart(key, 'path') && hasPart(key, 'info');
}

// System scope for a body at this flight, or null: the primary must be on the
// flight's derived.primaries or have a files.sys entry (system data exists).
function systemScopeFor(rec, body) {
  const p = systemPrimaryForBodyName(body) || (body === 'Pluto and Charon' ? 'Pluto' : null);
  if (!p) return null;
  const sys = (rec.files && rec.files.sys) || {};
  const prim = (rec.derived && rec.derived.primaries) || [];
  return sys[p] || prim.includes(p) ? 'system:' + p : null;
}

// [{title, kind, body, start, end, at, scope}] in time order. `at` is where a
// jump lands (a flyby: one day before closest approach).
export function buildChapters(key, rec, today = daysSinceJ2000(new Date())) {
  rec = rec || getRaw(key);
  const { launchDays } = getFlightDates(key);
  let [, spanEnd] = flightActiveSpan(key);
  const lc = lastContactDays(key);
  let entries = [];
  try { entries = getFlightTimeline(key).entries; } catch (e) { entries = []; }

  // Events: drop moon flybys inside a tour (Cassini's Titan passes) but keep
  // Earth's Moon; drop events at launch (the Earth "arrival" of a loop).
  const ev = [];
  for (const e of entries) {
    if (resolveLockedMoonElements(e.body) && e.body !== 'Moon') continue;
    if (e.t0 < launchDays + 1 && e.body === 'Earth' && e.kind !== 'flyby') continue;
    const end = e.t1 !== null && e.t1 !== undefined ? e.t1 : e.ongoing ? Infinity : e.t0;
    const last = ev[ev.length - 1];
    // Merge an arrival with the orbit/ground span that follows at the same body.
    if (last && last.body === e.body && (e.kind === 'orbit' || e.kind === 'arrival') &&
        (last.kind === 'orbit' || last.kind === 'arrival') && e.t0 <= last.end + POINT) {
      last.end = Math.max(last.end, end); last.kind = 'orbit'; continue;
    }
    if (last && last.body === e.body && last.kind === e.kind && Math.abs(e.t0 - last.t0) < 5) continue; // a GA leg and its planet stay
    ev.push({ body: e.body, kind: e.kind, t0: e.t0, end, label: e.label });
  }
  for (const c of HELIO_CROSSINGS) {
    if (c.flight !== key) continue;
    const t = daysSinceJ2000(parseFlightDate(c.date));
    ev.push({ body: null, kind: c.kind, t0: t, end: t, label: c.label });
  }
  ev.sort((a, b) => a.t0 - b.t0);

  const ongoing = lc === null && (spanEnd === Infinity || spanEnd > today);
  const endAt = ongoing ? Math.max(launchDays, today) : (lc !== null ? lc : spanEnd);

  const ch = [];
  const add = (c) => ch.push(c);
  add({ title: 'Launch', kind: 'launch', body: 'Earth', start: launchDays, end: launchDays + POINT, at: launchDays, scope: 'solar' });
  let cursor = launchDays + POINT;
  for (const e of ev) {
    if (e.t0 > endAt + POINT && !ongoing) break;
    const name = e.body ? shortName(e.body) : null;
    if (e.t0 - POINT - cursor > MIN_CRUISE) {
      add({ title: name ? `Cruise → ${name}` : 'Cruise', kind: 'cruise', body: e.body, start: cursor, end: e.t0 - POINT, at: cursor, scope: 'solar' });
    }
    const scope = e.body ? systemScopeFor(rec, e.body) || 'solar' : 'solar';
    let c;
    switch (e.kind) {
      case 'flyby': c = { title: `${name} flyby`, start: e.t0 - POINT, end: e.t0 + POINT, at: e.t0 - 1 }; break;
      case 'orbit': case 'arrival': c = { title: `At ${name}`, start: e.t0, end: e.end, at: e.t0 }; break;
      case 'ground': c = { title: `On ${name}`, start: e.t0, end: e.end, at: e.t0 }; break;
      case 'landing': c = { title: `Landing: ${name}`, start: e.t0 - POINT, end: Math.max(e.end, e.t0 + POINT), at: e.t0 - 0.5 }; break;
      case 'entry': c = { title: `${name} entry`, start: e.t0 - POINT, end: e.t0 + POINT, at: e.t0 - 0.5 }; break;
      case 'impact': c = { title: `${name} impact`, start: e.t0 - POINT, end: e.t0, at: e.t0 - 0.5 }; break;
      case 'lost': c = { title: 'Contact lost', start: e.t0, end: e.t0 + POINT, at: e.t0 }; break;
      case 'ts': case 'hp': c = { title: e.kind === 'hp' ? 'Interstellar space' : 'Termination shock', start: e.t0, end: e.kind === 'hp' ? Infinity : e.t0 + POINT, at: e.t0 }; break;
      default: c = { title: `${name}`, start: e.t0, end: e.end, at: e.t0 };
    }
    add({ kind: e.kind, body: e.body, scope: e.kind === 'flyby' || e.kind === 'orbit' || e.kind === 'arrival' ? scope : 'solar', ...c });
    if (Number.isFinite(c.end)) cursor = Math.max(cursor, c.end);
    else cursor = Infinity;
  }
  if (Number.isFinite(cursor) && endAt - POINT - cursor > MIN_CRUISE) {
    add({ title: 'Cruise', kind: 'cruise', body: null, start: cursor, end: endAt - POINT, at: cursor, scope: 'solar' });
  }
  const endTitle = ongoing ? 'Ongoing' : lc !== null ? 'Last contact' : 'End of mission';
  add({ title: endTitle, kind: 'end', body: null, start: endAt - (ongoing ? POINT : 0), end: endAt + POINT, at: endAt, scope: 'solar', ongoing });
  return ch;
}

// Index of the chapter at sim day t (the latest-starting one that contains
// t; between chapters, the last one started), or null before launch.
export function chapterAt(chs, t) {
  let best = null;
  for (let i = 0; i < chs.length; i++) {
    const c = chs[i];
    if (t >= c.start - 0.5 && t <= c.end + 0.5 && (best === null || c.start >= chs[best].start)) best = i;
  }
  if (best !== null) return best;
  for (let i = chs.length - 1; i >= 0; i--) if (chs[i].start <= t) return i;
  return null;
}

// What a jump to chapter i sets.
export function jumpPatch(chs, i) {
  const c = chs[i];
  return { days: c.at, chapter: i, scope: c.scope, playing: false };
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// Chapter bar. Returns {chapters(), jump(i), chapterForBody(name)}.
// ensure(key) is called when a selected flight needs its path/info loaded.
export function mountChapters(index, { ensure } = {}) {
  const bar = document.getElementById('chapbar');
  const track = document.getElementById('chap-track');
  const fill = document.getElementById('chap-fill');
  const head = document.getElementById('chap-head');
  const chips = document.getElementById('chap-chips');
  const prev = document.getElementById('chap-prev');
  const next = document.getElementById('chap-next');
  const status = document.getElementById('chap-status');
  const app = document.getElementById('app');

  let key = null, chs = [], cur = null, range = [0, 1];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');

  function jump(i) {
    if (!chs[i]) return;
    set(jumpPatch(chs, i));
  }
  prev.addEventListener('click', () => {
    if (!chs.length) return;
    const t = get().days;
    // Before the start of the current chapter (by > 1 day): go to its start.
    const i = cur === null ? 0 : (t > chs[cur].at + 1 ? cur : cur - 1);
    jump(Math.max(0, i));
  });
  next.addEventListener('click', () => {
    if (!chs.length) return;
    jump(cur === null ? 0 : Math.min(chs.length - 1, cur + 1));
  });
  chips.addEventListener('click', (e) => {
    const b = e.target.closest('[data-ch]');
    if (b) jump(+b.dataset.ch);
  });
  chips.addEventListener('keydown', (e) => {
    const b = e.target.closest('[data-ch]');
    if (!b) return;
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    const n = chips.querySelector(`[data-ch="${+b.dataset.ch + d}"]`);
    if (n) n.focus();
  });
  // Tap on the track scrubs to that time.
  track.addEventListener('click', (e) => {
    if (!chs.length) return;
    const r = track.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    const t = range[0] + f * (range[1] - range[0]);
    set({ days: t, playing: false });
  });

  function rebuild() {
    const s = get();
    key = s.selectedFlight;
    const rec = key && index.flights[key];
    bar.hidden = !rec;
    app.dataset.chapbar = rec ? 'on' : 'off';
    chs = [];
    cur = null;
    chips.replaceChildren();
    if (!rec) return;
    bar.style.setProperty('--flight', flightColor(key));
    if (!chaptersReady(key)) {
      status.hidden = false;
      status.textContent = 'Loading chapters…';
      track.hidden = true;
      if (ensure) ensure(key);
      return;
    }
    status.hidden = true;
    track.hidden = false;
    try { chs = buildChapters(key, getRaw(key)); } catch (e) { console.warn('v2: chapters', key, e); chs = []; }
    const last = chs[chs.length - 1];
    range = [chs[0].start, Math.max(chs[0].start + 1, last.end === Infinity ? last.at : last.end)];
    bar.dataset.count = chs.length;
    const frag = document.createDocumentFragment();
    chs.forEach((c, i) => {
      const b = el('button', 'chip chap-chip ' + c.kind, c.title);
      b.type = 'button';
      b.dataset.ch = i;
      b.setAttribute('aria-label', `Chapter ${i + 1} of ${chs.length}: ${c.title}, ${formatDate(c.at)}`);
      frag.append(b);
      // Tick on the track.
    });
    chips.append(frag);
    track.querySelectorAll('.chap-tick').forEach((t) => t.remove());
    for (const c of chs) {
      const t = el('span', 'chap-tick ' + c.kind);
      t.style.left = `${(100 * (c.start - range[0])) / (range[1] - range[0])}%`;
      track.append(t);
    }
    tick(get(), true);
  }

  let lastPct = -1;
  function tick(s, force) {
    if (!chs.length) return;
    const t = s.days;
    const pct = Math.max(0, Math.min(100, (100 * (t - range[0])) / (range[1] - range[0])));
    if (force || Math.abs(pct - lastPct) > 0.05) {
      lastPct = pct;
      head.style.left = pct + '%';
      fill.style.width = pct + '%';
    }
    const i = chapterAt(chs, t);
    if (i !== cur || force) {
      cur = i;
      for (const b of chips.children) {
        const on = +b.dataset.ch === i;
        b.setAttribute('aria-current', on ? 'step' : 'false');
        if (on) {
          const behavior = reduce.matches || force ? 'auto' : 'smooth';
          // Scroll the chip strip only (never the page).
          const left = b.offsetLeft - (chips.clientWidth - b.offsetWidth) / 2;
          chips.scrollTo({ left, behavior });
        }
      }
      prev.disabled = i === null || (i === 0 && t <= chs[0].at + 1);
      next.disabled = i !== null && i >= chs.length - 1;
      // The playhead follows into the next chapter: keep state.chapter in
      // step (the router replaces, not pushes, for this).
      if (s.chapter !== i) set({ chapter: i });
    }
  }

  rebuild();
  subscribe((s, ch) => {
    if (ch.has('selectedFlight')) rebuild();
    else if (ch.has('days') || ch.has('chapter')) tick(s, ch.has('chapter') && s.chapter !== cur);
  });
  onFlightChange((k) => { if (k === undefined || k === key) rebuild(); });
  onLayoutChange(() => tick(get(), true));

  return {
    chapters: () => chs,
    jump,
    // First chapter about a body (flyby / arrival / orbit), or -1.
    chapterForBody(name) {
      const n = shortName(name);
      return chs.findIndex((c) => c.body && shortName(c.body) === n && c.kind !== 'cruise');
    },
  };
}
