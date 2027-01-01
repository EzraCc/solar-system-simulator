// Chapter bar (P3.2, docs/ux-plan.md 3.3). "Chapter" is the code name; the UI
// calls them mission phases (F12). A flight's journey cut into
// chapters (Launch, Cruise -> X, X flyby, At X, ..., end), a track with a
// playhead at state.days, icons for its significant events over it and small
// dots on it for milestones (no coasts; the full list is in the mission card), prev/next. A jump sets
// days and chapter and keeps the view the user is in (keptView). A chapter's
// own `scope` ('system:<P>' for a flyby/orbit chapter at a primary with system
// data, 'heliosphere' past the cutoff) is only offered, by a hint.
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
import { isPlannedAt } from '../render/planned.js';
import { get, set, subscribe } from '../state.js';
import { formatDate, noteDateChosen } from './router.js';
import { onLayoutChange } from './layout.js';
import { offerView } from './hints.js';
import { bodyColor } from './taps.js';

const POINT = 2;   // days either side of a point event (flyby, landing) that count as "in" it
const MIN_CRUISE = 3; // shorter gaps between events get no cruise chapter

// The phases that get an icon on the track: everything that happens to the
// craft, not the coasts between or the two ends of the track.
const isEvent = (c) => c.kind !== 'cruise' && c.kind !== 'launch' && c.kind !== 'end';
const NEAR = 1.5; // days: a milestone this close to an event is that event (many carry a day only)
const STAYS = new Set(['orbit', 'arrival', 'ground']);

function shortName(n) { return String(n).replace(/\s*\([^)]*\)\s*$/, '').replace(/ and Charon$/, ''); }

// Has the flight what the chapters need (path and info, when it has them)?
export function chaptersReady(key) {
  return hasPart(key, 'path') && hasPart(key, 'info');
}

// System scope for a body at this flight, or null: the primary must be on the
// flight's derived.primaries or have a files.sys entry (system data exists).
const primaryOf = (body) => systemPrimaryForBodyName(body) || (body === 'Pluto and Charon' ? 'Pluto' : null);
function systemScopeFor(rec, body) {
  const p = primaryOf(body);
  if (!p) return null;
  const sys = (rec.files && rec.files.sys) || {};
  const prim = (rec.derived && rec.derived.primaries) || [];
  const passes = (rec.derived && rec.derived.passes) || {}; // flybys on the Sun-centred path
  return sys[p] || prim.includes(p) || passes[p] ? 'system:' + p : null;
}

// [{title, kind, body, start, end, at, scope}] in time order. `at` is where a
// jump lands (a flyby: one day before closest approach), `scope` the view that
// shows it best.
export function buildChapters(key, rec, today = daysSinceJ2000(new Date())) {
  rec = rec || getRaw(key);
  const { launchDays } = getFlightDates(key);
  let [, spanEnd] = flightActiveSpan(key);
  const lc = lastContactDays(key);
  let entries = [];
  try { entries = getFlightTimeline(key).entries; } catch (e) { entries = []; }

  // Events: drop moon flybys inside a tour (Cassini's Titan passes) but keep
  // Earth's Moon, and keep landings/entries at moons (Huygens on Titan);
  // drop events at launch (the Earth "arrival" of a loop).
  // Sub-craft (craft[], docs/ux-plan.md 3.9): a separation phase, and the
  // sub-craft's name on its events at the body it lands on. Titles use the
  // craft's short label (craft[].shortName); captions spell the name out.
  const subs = ((rec && rec.craft) || (getRaw(key) || {}).craft || []).filter((c) => c.role === 'sub-craft');
  const subAt = (body) => subs.find((c) => c.landed && c.landed.body === body);
  const ev = [];
  for (const c of subs) {
    if (!c.separation || !c.separation.t) continue;
    const t = daysSinceJ2000(parseFlightDate(c.separation.t));
    // A release that was planned or that failed is not shown as a separation.
    const what = { failed: 'release failed', planned: 'release planned' }[c.separation.status] || 'separates';
    ev.push({ body: c.separation.body || null, kind: 'separation', t0: t, end: t, label: `${c.name || c.key} ${what}`,
      craft: c.shortName || c.name || c.key, sub: c, what });
  }
  for (const e of entries) {
    if (resolveLockedMoonElements(e.body) && e.body !== 'Moon' && e.kind === 'flyby') continue;
    if (e.t0 < launchDays + 1 && e.body === 'Earth' && e.kind !== 'flyby') continue;
    const end = e.t1 !== null && e.t1 !== undefined ? e.t1 : e.ongoing ? Infinity : e.t0;
    const last = ev[ev.length - 1];
    // Merge an arrival with the orbit/ground span that follows at the same body.
    if (last && last.body === e.body && (e.kind === 'orbit' || e.kind === 'arrival') &&
        (last.kind === 'orbit' || last.kind === 'arrival') && e.t0 <= last.end + POINT) {
      last.end = Math.max(last.end, end); last.kind = 'orbit'; continue;
    }
    if (last && last.body === e.body && last.kind === e.kind && Math.abs(e.t0 - last.t0) < 5) { // a GA leg and its planet stay
      if (/\d/.test(e.label || "") && !/\d/.test(last.label || "")) { last.label = e.label; last.t0 = e.t0; last.end = Math.max(end, e.t0); } // keep the one with a distance (and its date)
      continue;
    }
    const sub = (e.kind === 'landing' || e.kind === 'entry' || e.kind === 'ground') ? subAt(e.body) : null;
    ev.push({ body: e.body, kind: e.kind, t0: e.t0, end, label: e.label, craft: sub ? (sub.shortName || sub.name || sub.key) : null, sub });
  }
  for (const c of HELIO_CROSSINGS) {
    if (c.flight !== key) continue;
    const t = daysSinceJ2000(parseFlightDate(c.date));
    ev.push({ body: null, kind: c.kind, t0: t, end: t, label: `${c.label} at ${c.au} AU` });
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
    const subSys = e.sub ? e.sub.separation : null;
    const scope = (e.body ? systemScopeFor(rec, e.body) : null)
      || (subSys && subSys.body ? systemScopeFor(rec, subSys.body) : null) || 'solar';
    let c;
    switch (e.kind) {
      case 'separation': c = { title: `${e.craft} ${e.what}`, start: e.t0 - POINT, end: e.t0 + POINT, at: e.t0 - 0.5 }; break;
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
    if (e.craft && e.kind !== 'separation') {
      c.title = e.kind === 'landing' ? `${e.craft} lands on ${name}` : e.kind === 'entry' ? `${e.craft}: ${name} entry` : `${e.craft} on ${name}`;
    }
    const sysScope = e.kind === 'flyby' || e.kind === 'orbit' || e.kind === 'arrival' || e.kind === 'separation' || !!e.craft;
    add({ kind: e.kind, body: e.body, label: e.label, t: e.t0, scope: sysScope ? scope : 'solar', ...c });
    if (Number.isFinite(c.end)) cursor = Math.max(cursor, c.end);
    else cursor = Infinity;
  }
  if (Number.isFinite(cursor) && endAt - POINT - cursor > MIN_CRUISE) {
    add({ title: 'Cruise', kind: 'cruise', body: null, start: cursor, end: endAt - POINT, at: cursor, scope: 'solar' });
  }
  // Planned events still ahead: the journey ends with them, and today is
  // inside one of the phases above, so there is no "Ongoing" to list.
  const ahead = ongoing && ev.some((e) => e.t0 > today || (Number.isFinite(e.end) && e.end > today));
  const endTitle = ongoing ? 'Ongoing' : lc !== null ? 'Last contact' : 'End of mission';
  if (!ahead) add({ title: endTitle, kind: 'end', body: null, start: endAt - (ongoing ? POINT : 0), end: endAt + POINT, at: endAt, scope: 'solar', ongoing });
  // F21: out past the Sol-view cutoff (a flight with a heliosphere path),
  // phases open the heliosphere scope, as flyby phases open system views.
  const cut = rec.solViewEnd ? daysSinceJ2000(parseFlightDate(rec.solViewEnd)) : null;
  if (cut !== null && rec.files && rec.files.helio) {
    for (const c of ch) if (c.kind === 'ts' || c.kind === 'hp' || (c.kind !== 'launch' && c.at > cut)) c.scope = 'heliosphere';
  }
  addCaptions(ch, rec, getRaw(key));
  return ch;
}

// One-line captions from data already loaded (P4b): the launch date and
// rocket, cruise dates and length, the timeline label of an event (gravity
// assist periapsis, "Orbit tour", landing text), crossing distances, the end
// date or operatingAsOf, and any milestone inside the chapter.
const day = (t) => formatDate(t);
function span(d) {
  return d >= 730 ? `${(d / 365.25).toFixed(1)} years` : `${Math.round(d)} days`;
}
function addCaptions(ch, rec, raw) {
  const ms = ((raw && raw.milestones) || []).map((m) => ({ t: daysSinceJ2000(parseFlightDate(m.date)), label: m.label }));
  for (const c of ch) {
    const parts = [];
    if (c.kind === 'launch') parts.push(day(c.at), rec.rocket);
    else if (c.kind === 'cruise') parts.push(`${day(c.start)} → ${day(c.end)}`, span(c.end - c.start));
    else if (c.kind === 'end') {
      if (c.ongoing) parts.push(raw && raw.operatingAsOf ? `operating as of ${String(raw.operatingAsOf).slice(0, 10)}` : `still flying, ${day(c.at)}`);
      else parts.push(day(c.at));
    } else if (c.kind === 'orbit' || c.kind === 'ground') {
      if (c.label) parts.push(c.label);
      parts.push(`${day(c.start)} – ${Number.isFinite(c.end) ? day(c.end) : 'now'}`);
    } else {
      if (c.label) parts.push(c.label);
      parts.push(day(c.t !== undefined ? c.t : c.at));
    }
    for (const m of ms) if (m.t >= c.start && m.t <= c.end && c.kind !== 'end') parts.push(`${m.label} (${day(m.t)})`);
    c.caption = parts.filter(Boolean).join(' · ');
  }
}

// The milestones that get a dot on the track: [{t, label}], without those an
// icon or an end of the track already stands for (launch, a flyby).
export function milestoneDots(chs, raw) {
  const at = chs.flatMap((c) => (c.kind === 'cruise' ? [] : STAYS.has(c.kind) ? [c.start, c.end] : [c.t !== undefined ? c.t : c.at]));
  return ((raw && raw.milestones) || []).map((m) => ({ t: daysSinceJ2000(parseFlightDate(m.date)), label: m.label }))
    .filter((m) => Number.isFinite(m.t) && m.t > chs[0].start && !at.some((t) => Math.abs(t - m.t) <= NEAR));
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

// The current phase of a flight at day t, from the same chapters the bar
// shows (the Now list uses it). null until the flight's path and info are
// loaded. Built chapters are cached per flight until its data changes.
const cache = new Map();
onFlightChange((k) => { if (k === undefined) cache.clear(); else cache.delete(k); });
// opts.rows: the Now list's row labels. The index carries each flight's
// timeline spans without labels (build_v2_data.py), which is all the
// phase boundaries and titles need, so rows don't wait for info files.
// The cache entry is rebuilt when the info file merges (onFlightChange).
export function phasesFor(key, opts = {}) {
  const raw = getRaw(key);
  const ready = chaptersReady(key) || (opts.rows && hasPart(key, 'path') && raw && (raw.timeline || !(raw.files && raw.files.info)));
  if (!ready) return null;
  let chs = cache.get(key);
  if (!chs) {
    try { chs = buildChapters(key, raw); } catch (e) { chs = []; }
    cache.set(key, chs);
  }
  return chs;
}
export function phaseAt(key, t) {
  const chs = phasesFor(key);
  const i = chs ? chapterAt(chs, t) : null;
  return i === null ? null : { index: i, ...chs[i] };
}

// The view after choosing an event at day t in chapter c: the one the user is
// in. Only their own choice of a view, or a link that names one, changes it
// (user, 2026-12-31). From a planet's view, an event at another planet opens
// that planet's view (same level; user, 2027-01-01); a cruise, or an event with
// no planet's view, and the heliosphere view of a craft that has no path there,
// give way to the Solar System.
export function keptView(chs, c, t, view, hasHelio) {
  if (view === 'heliosphere') return hasHelio ? view : 'solar';
  if (!view.startsWith('system:')) return view;
  const here = (p) => !!p.body && primaryOf(p.body) === view.slice(7);
  const there = c.scope === view || (c.kind !== 'cruise' && here(c))
    || chs.some((p) => STAYS.has(p.kind) && here(p) && t >= p.start && t <= p.end); // still in orbit
  return there ? view : c.scope.startsWith('system:') ? c.scope : 'solar';
}

// What a jump to chapter i (or to day t in it) sets.
export function jumpPatch(chs, i, t = chs[i].at) {
  const s = get();
  const raw = getRaw(s.selectedFlight);
  const scope = keptView(chs, chs[i], t, s.scope, !!(raw && raw.files && raw.files.helio));
  return { days: t, chapter: i, scope, playing: false };
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// Chapter bar. Returns {chapters(), jump(i), chapterForBody(name)}.
// ensure(key) is called when a selected flight needs its path/info loaded.
export function mountChapters(index, { ensure, onTitle, onExit, onStory } = {}) {
  const bar = document.getElementById('chapbar');
  const track = document.getElementById('chap-track');
  const fill = document.getElementById('chap-fill');
  const head = document.getElementById('chap-head');
  const marks = document.getElementById('chap-marks');
  const tip = document.getElementById('chap-tip');
  const prev = document.getElementById('chap-prev');
  const next = document.getElementById('chap-next');
  const status = document.getElementById('chap-status');
  const cap = document.getElementById('chap-cap');
  // F11: the followed mission's name heads the bar (tap: Mission card).
  const nameBtn = document.getElementById('chap-name');
  const nameEl = document.getElementById('chap-flight');
  const dotEl = document.getElementById('chap-dot');
  nameBtn.addEventListener('click', () => { if (key && onTitle) onTitle(key); });
  document.getElementById('chap-exit').addEventListener('click', () => onExit && onExit());
  const app = document.getElementById('app');

  let dots = []; // milestoneDots of the flight
  let key = null, chs = [], cur = null, range = [0, 1];
  let planned = false; // the date is inside a planned span (render/planned.js)

  function jump(i, t) {
    const c = chs[i];
    if (!c) return;
    set(jumpPatch(chs, i, t));
    // A view that shows it better is offered, not opened (ui/hints.js).
    offerView(c.scope !== 'solar' && c.scope !== get().scope
      ? { scope: c.scope, key, start: c.start, end: c.end } : null);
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
  // ---- the track: tap or drag to scrub, tap an event's icon to jump to it ----
  const evIndex = (b) => +b.dataset.ch;
  const pctOf = (t) => Math.max(0, Math.min(100, (100 * (t - range[0])) / (range[1] - range[0])));
  // The nearest mark within `reach` px of clientX, or null. Marks can crowd
  // (a tour's landings), so the track picks the nearest itself instead of
  // letting overlapping hit areas decide. An event under the finger wins over
  // a milestone's dot; farther off, the nearer of the two.
  function markNear(clientX, reach) {
    const r = track.getBoundingClientRect();
    let best = null, bd = reach;
    for (const m of marks.querySelectorAll('.chap-dot, .chap-mark')) { // events last: they win a tie
      let d = Math.abs(r.left + (parseFloat(m.style.left) / 100) * r.width - clientX);
      if (m.matches('.chap-mark') && d <= ICON / 2) d /= ICON; // under the finger
      if (d <= bd) { bd = d; best = m; }
    }
    return best;
  }
  const ICON = 18; // px: an event's icon (style.css)
  // What a mark stands for: its phase and day, or a milestone's own day.
  function markInfo(m) {
    if (m.dataset.ms === undefined) { const c = chs[evIndex(m)]; return { title: c.title, body: c.body, t: c.t !== undefined ? c.t : c.at }; }
    const d = dots[+m.dataset.ms];
    return { title: d.label, body: null, t: d.t };
  }
  function goTo(m) {
    if (m.dataset.ms === undefined) { jump(evIndex(m)); return; }
    const { t } = dots[+m.dataset.ms];
    const i = chapterAt(chs, t);
    if (i === null) set({ days: t, chapter: i, playing: false });
    else jump(i, t);
    noteDateChosen(); // the phase alone would bring back its own first day
  }
  const reachOf = (e) => (e.pointerType === 'mouse' ? 9 : 22);
  let tipTimer = 0;
  let pinned = null; // the icon whose tip a tap opened: it stays for `ms`, with a button into the story
  function showTip(m, ms = 0) {
    clearTimeout(tipTimer);
    pinned = m && ms ? m : null;
    if (!m) { tip.hidden = true; return; }
    const text = el('span', null, m.dataset.tip);
    text.setAttribute('aria-hidden', 'true'); // the icon's own label says it
    tip.replaceChildren(text);
    if (pinned && onStory) {
      const c = markInfo(m), k = key;
      const b = el('button', null, 'Story ›');
      b.type = 'button';
      b.setAttribute('aria-label', `${c.title}: show in the story`);
      b.addEventListener('click', () => { showTip(null); onStory(k, c.body, c.t); });
      tip.append(b);
    }
    tip.hidden = false;
    const b = bar.getBoundingClientRect(), r = track.getBoundingClientRect();
    const x = r.left - b.left + (parseFloat(m.style.left) / 100) * r.width;
    tip.style.left = `${Math.max(6, Math.min(b.width - tip.offsetWidth - 6, x - tip.offsetWidth / 2))}px`;
    if (ms) tipTimer = setTimeout(() => showTip(null), ms);
  }
  function scrub(clientX) {
    const r = track.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    set({ days: range[0] + f * (range[1] - range[0]), playing: false });
  }
  let press = null; // {id, x, drag}
  track.addEventListener('pointerdown', (e) => {
    if (!chs.length || press || e.button > 0) return;
    press = { id: e.pointerId, x: e.clientX, drag: false };
    try { track.setPointerCapture(e.pointerId); } catch (err) { /* the pointer is already gone */ }
  });
  track.addEventListener('pointermove', (e) => {
    if (!press) {
      if (e.pointerType !== 'mouse') return;
      const m = markNear(e.clientX, reachOf(e));
      if (pinned && (!m || m === pinned)) return;
      showTip(m);
      return;
    }
    if (e.pointerId !== press.id) return;
    if (!press.drag && Math.abs(e.clientX - press.x) < 5) return;
    if (!press.drag) { press.drag = true; track.classList.add('dragging'); showTip(null); }
    scrub(e.clientX);
  });
  function release(e, tapped) {
    if (!press || e.pointerId !== press.id) return;
    const { drag } = press;
    press = null;
    track.classList.remove('dragging');
    if (!chs.length) return;
    if (!drag) {
      if (!tapped) return;
      const m = markNear(e.clientX, reachOf(e));
      if (m) {
        const [k, v] = m.dataset.ms === undefined ? ['ch', m.dataset.ch] : ['ms', m.dataset.ms];
        goTo(m);
        showTip(marks.querySelector(`[data-${k}="${v}"]`), 6000);
        return;
      }
      scrub(e.clientX);
    }
    noteDateChosen();
  }
  track.addEventListener('pointerup', (e) => release(e, true));
  track.addEventListener('pointercancel', (e) => release(e, false));
  track.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse' && !press && !pinned) showTip(null); });
  // Keyboard and screen readers: the icons are buttons (pointers go to the track).
  marks.addEventListener('click', (e) => {
    const m = e.target.closest('button');
    if (m) goTo(m);
  });
  marks.addEventListener('focusin', (e) => { if (e.target.matches(':focus-visible')) showTip(e.target); });
  marks.addEventListener('focusout', () => showTip(null));
  marks.addEventListener('keydown', (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    const all = [...marks.querySelectorAll('button')].sort((a, b) => parseFloat(a.style.left) - parseFloat(b.style.left));
    const n = all[all.indexOf(e.target) + d];
    if (n) n.focus();
  });

  const listeners = [];
  function rebuild() { build(); for (const fn of listeners) fn(); }
  function build() {
    const s = get();
    if (key !== s.selectedFlight) showTip(null); // more data for the same flight keeps it
    key = s.selectedFlight;
    const rec = key && index.flights[key];
    bar.hidden = !rec;
    app.dataset.chapbar = rec ? 'on' : 'off';
    chs = [];
    dots = [];
    cur = null;
    marks.replaceChildren();
    if (!rec) return;
    bar.style.setProperty('--flight', flightColor(key));
    nameEl.textContent = rec.name;
    dotEl.style.background = flightColor(key);
    nameBtn.setAttribute('aria-label', `${rec.name}: open the mission card`);
    document.getElementById('chap-exit').setAttribute('aria-label', `Exit mission: ${rec.name}`);
    cap.hidden = true;
    if (!chaptersReady(key)) {
      status.hidden = true;
      status.textContent = 'Loading phases…';
      cap.hidden = false;
      cap.textContent = 'Loading phases…';
      track.hidden = true;
      if (ensure) ensure(key);
      return;
    }
    status.hidden = true;
    track.hidden = false;
    try { chs = buildChapters(key, getRaw(key)); } catch (e) { console.warn('v2: chapters', key, e); chs = []; }
    if (!chs.length) return;
    range = [chs[0].start, Math.max(chs[0].start + 1, ...chs.map((c) => (Number.isFinite(c.end) ? c.end : c.at)))];
    bar.dataset.count = chs.length;
    const frag = document.createDocumentFragment();
    dots = milestoneDots(chs, getRaw(key)).filter((m) => m.t <= range[1]);
    dots.forEach((d, i) => {
      const m = el('button', 'chap-dot');
      m.type = 'button';
      m.dataset.ms = i;
      m.style.left = pctOf(d.t) + '%';
      m.dataset.tip = `${isPlannedAt(key, d.t) && !/planned/i.test(d.label) ? 'Planned · ' : ''}${d.label} · ${day(d.t)}`;
      m.setAttribute('aria-label', m.dataset.tip);
      frag.append(m);
    });
    chs.forEach((c, i) => {
      if (!isEvent(c)) return;
      const color = c.body ? bodyColor(shortName(c.body)) : '#ffe08a';
      const at = c.t !== undefined ? c.t : c.at;
      if (STAYS.has(c.kind)) { // how long it stayed, shaded
        const r = el('span', 'chap-range');
        r.style.left = pctOf(c.start) + '%';
        r.style.width = pctOf(c.end) - pctOf(c.start) + '%';
        r.style.background = color;
        frag.append(r);
      }
      const m = el('button', 'chap-mark ' + c.kind);
      m.type = 'button';
      m.dataset.ch = i;
      m.style.left = pctOf(at) + '%';
      m.style.setProperty('--body', color);
      m.dataset.tip = `${isPlannedAt(key, at) ? 'Planned · ' : ''}${c.title} · ${day(at)}`;
      m.setAttribute('aria-label', `${c.title}. ${c.caption}`);
      frag.append(m);
    });
    marks.append(frag);
    tick(get(), true);
  }

  let lastPct = -1;
  function tick(s, force) {
    if (!chs.length) return;
    const t = s.days;
    const pct = pctOf(t);
    if (force || Math.abs(pct - lastPct) > 0.05) {
      lastPct = pct;
      head.style.left = pct + '%';
      fill.style.width = pct + '%';
    }
    const i = chapterAt(chs, t);
    if (i !== cur || force) {
      cur = i;
      for (const m of marks.querySelectorAll('.chap-mark')) m.setAttribute('aria-current', evIndex(m) === i ? 'step' : 'false');
      cap.hidden = i === null;
      if (i !== null) { cap.dataset.ch = i; cap.dataset.title = chs[i].title; }
      prev.disabled = i === null || (i === 0 && t <= chs[0].at + 1);
      next.disabled = i !== null && i >= chs.length - 1;
      // The playhead follows into the next chapter: keep state.chapter in
      // step (the router replaces, not pushes, for this).
      if (s.chapter !== i) set({ chapter: i });
      force = true;
    }
    // The caption says "Planned" first while the date is inside a span.
    const inSpan = isPlannedAt(key, t);
    if (i !== null && (force || inSpan !== planned)) cap.textContent = `${inSpan ? 'Planned · ' : ''}${chs[i].title} · ${chs[i].caption}`;
    planned = inSpan;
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
    jump: (i) => jump(i),
    onRebuild: (fn) => listeners.push(fn), // the mission card's list follows
    // First chapter about a body (flyby / arrival / orbit), or -1.
    chapterForBody(name) {
      const n = shortName(name);
      return chs.findIndex((c) => c.body && shortName(c.body) === n && c.kind !== 'cruise');
    },
  };
}
