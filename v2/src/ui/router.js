// URL <-> state (P2.2). The URL holds what a shared link must reproduce:
//   date=YYYY-MM-DD[THH:MM]  sim date (UTC; midnight without a time); a date
//                     in the URL boots paused (v1 rule)
//   flight=<key>      selected flight (mode 'mission')
//   body=<name>       locked body (mode 'body')
//   tab=<tab>         sheet tab (omitted for 'now')
//   viewer=mini|closed (omitted for 'full')
//   chapter=<n>       chapter index of the selected flight (P3; with flight=)
//   scope=<Primary>   system view scope (P3; omitted for 'solar')
//   yaw, pitch, zoom, hold, camx, camy, skm, spx, spy
//                     the camera (render/camera.js toURLParams): only in a
//                     permalink (Share), read at boot
// The URL changes only when the user picks something in the panes: the
// navigational keys push an entry; the date picker, a chapter jump and the
// chapter track write the date (noteDateChosen). Playing, the playhead and
// the camera never touch it (user, 2026-12-17), so Back and the address bar
// stay as the user left them; Share (permalink) gives the exact view.
// Navigational changes (tab, flight, body, viewer) push a history entry so
// Back (Android's included) steps out one level. popstate restores the
// navigational keys but never the date: Back is "leave this view", not
// "rewind time". Exception (P3): a chapter is a place in time, so when Back
// changes the chapter it restores that entry's date too. A chapter jump
// (chapter and days in one set()) pushes.
import { daysSinceJ2000, dateFromDaysSinceJ2000, getRaw } from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';

export const TABS = ['now', 'missions', 'bodies', 'learn', 'more'];
const VIEWERS = ['full', 'mini', 'closed'];
const NAV_KEYS = ['tab', 'selectedFlight', 'lockedBody', 'viewer', 'scope'];
const SCOPE_RE = /^[A-Z][a-z]+$/;
const DATE_RE = /^(-?\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2})Z?)?$/;

let flightExists = () => true;
let bodyMission = () => null; // name, days -> {key, days} for a body reached through its mission
let applying = false;      // true while popstate writes state (don't push)
let urlDate = null;         // the date= the URL carries: from the boot URL or a date the user chose
const CAM_KEYS = ['yaw', 'pitch', 'zoom', 'hold', 'camx', 'camy', 'skm', 'spx', 'spy'];

// YYYY-MM-DD[THH:MM] (UTC) -> sim days, or null if not a real date.
export function parseDate(s) {
  const m = DATE_RE.exec(String(s || '').trim());
  if (!m) return null;
  const y = +m[1], mo = +m[2], d = +m[3];
  const hh = m[4] === undefined ? 0 : +m[4], mm = m[5] === undefined ? 0 : +m[5];
  if (hh > 23 || mm > 59) return null;
  const dt = new Date(Date.UTC(2000, mo - 1, d, hh, mm));
  dt.setUTCFullYear(y);
  if (dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return daysSinceJ2000(dt);
}

export function formatDate(days) {
  const d = dateFromDaysSinceJ2000(days);
  if (isNaN(d)) return '----------';
  const y = d.getUTCFullYear();
  const ys = y < 0 ? '-' + String(-y).padStart(4, '0') : String(y).padStart(4, '0');
  return `${ys}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
}

// Sim days -> YYYY-MM-DDTHH:MM (UTC), for permalinks.
export function formatDateMinute(days) {
  const d = dateFromDaysSinceJ2000(days + 0.5 / 1440); // round to the minute
  if (isNaN(d)) return formatDate(days);
  return `${formatDate(days + 0.5 / 1440)}T${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
}

function modeFor(p) {
  return p.selectedFlight ? 'mission' : p.lockedBody ? 'body' : 'explore';
}

// The navigational part of the state a URL describes (defaults filled in).
function navFromURL(params) {
  const tab = params.get('tab');
  const viewer = params.get('viewer');
  const flight = params.get('flight');
  const body = params.get('body');
  const scope = params.get('scope');
  const chapter = params.get('chapter');
  const p = {
    tab: TABS.includes(tab) ? tab : 'now',
    viewer: VIEWERS.includes(viewer) ? viewer : 'full',
    selectedFlight: flight && flightExists(flight) ? flight : null,
    lockedBody: body || null,
    scope: scope === 'Heliosphere' ? 'heliosphere' : scope && SCOPE_RE.test(scope) ? 'system:' + scope : 'solar', // F21: v1's ?system=Heliosphere
    chapter: null,
  };
  if (p.selectedFlight) p.lockedBody = null;
  // An asteroid or comet link opens the mission that met it, at the meeting
  // unless the link has a date.
  const date = parseDate(params.get('date'));
  const via = p.lockedBody && bodyMission(p.lockedBody, date === null ? get().days : date);
  if (via) {
    p.lockedBody = null; p.selectedFlight = via.key;
    if (date === null) { p.days = via.days; p.playing = false; }
  }
  // A heliosphere link with a mission that never went past Pluto (no
  // heliosphere path) opens the Solar System with that mission.
  if (p.scope === 'heliosphere' && p.selectedFlight && !getRaw(p.selectedFlight)?.files?.helio) p.scope = 'solar';
  if (p.selectedFlight && /^\d+$/.test(chapter || '')) p.chapter = +chapter;
  p.mode = modeFor(p);
  return p;
}

// The navigational keys of s (and the date the URL carries) on url.
function putNav(url, s, date) {
  const q = url.searchParams;
  const put = (k, v) => (v === null || v === undefined ? q.delete(k) : q.set(k, v));
  put('date', date);
  put('flight', s.selectedFlight);
  put('body', s.lockedBody);
  put('tab', s.tab === 'now' ? null : s.tab);
  put('viewer', s.viewer === 'full' ? null : s.viewer);
  put('chapter', s.selectedFlight && s.chapter !== null && s.chapter !== undefined ? String(s.chapter) : null);
  put('scope', s.scope === 'heliosphere' ? 'Heliosphere' : s.scope && s.scope.startsWith('system:') ? s.scope.slice(7) : null);
  return url;
}
// The address bar's URL: other params (nosw, hints...) are kept; a boot
// link's camera keys only until the user navigates (dropCamera).
function toURL(s, dropCamera = false) {
  const url = putNav(new URL(location.href), s, urlDate);
  if (dropCamera) for (const k of CAM_KEYS) url.searchParams.delete(k);
  return url;
}

// Share: a link to exactly this view (selection, date to the minute,
// camera), with nothing else of the address bar's.
export function permalink(camera = null) {
  const url = putNav(new URL(location.origin + location.pathname), get(), formatDateMinute(get().days));
  if (camera) for (const k of CAM_KEYS) if (camera[k] !== undefined) url.searchParams.set(k, String(camera[k]));
  return url.href;
}

// The user chose a date in a pane (date picker, chapter track): the URL
// carries it from now on (replacing the entry, no new history step).
export function noteDateChosen() {
  urlDate = formatDate(get().days);
  history.replaceState({ ...(history.state || {}), v2: 1, days: get().days }, '', toURL(get()));
}

// Reads the URL into state (call once at boot, after the index is loaded so
// a flight= key can be checked) and starts mirroring pane choices into it.
export function startRouter({ hasFlight, missionForBody } = {}) {
  if (missionForBody) bodyMission = missionForBody;
  if (hasFlight) flightExists = hasFlight;
  const params = new URLSearchParams(location.search);
  const patch = navFromURL(params);
  const d = parseDate(params.get('date'));
  if (d !== null) { patch.days = d; patch.playing = false; urlDate = params.get('date').trim(); }
  set(patch);
  history.replaceState({ v2: 1 }, '', toURL(get()));

  subscribe((s, changed) => {
    if (applying) return;
    const jump = changed.has('chapter') && changed.has('days'); // a chapter jump: a date the user chose
    if (NAV_KEYS.some((k) => changed.has(k)) || jump) {
      if (jump) urlDate = formatDate(s.days);
      const url = toURL(s, true);
      if (url.href !== location.href) history.pushState({ v2: 1, days: s.days }, '', url);
    }
    // Anything else (playing, the playhead, its chapter) leaves the URL alone.
  });

  addEventListener('popstate', (e) => {
    const params = new URLSearchParams(location.search);
    const nav = navFromURL(params);
    if (nav.chapter !== get().chapter && nav.chapter !== null) {
      const d = e.state && Number.isFinite(e.state.days) ? e.state.days : parseDate(params.get('date'));
      if (d !== null) { nav.days = d; nav.playing = false; }
    }
    applying = true;
    try { set(nav); } finally { applying = false; }
    urlDate = parseDate(params.get('date')) === null ? null : params.get('date').trim(); // this entry's date
  });
}
