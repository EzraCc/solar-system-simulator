// URL <-> state (P2.2). The URL holds what a shared link must reproduce:
//   date=YYYY-MM-DD   sim date (UTC midnight); a date in the URL boots paused (v1 rule)
//   flight=<key>      selected flight (mode 'mission')
//   body=<name>       locked body (mode 'body')
//   tab=<tab>         sheet tab (omitted for 'now')
//   viewer=mini|closed (omitted for 'full')
//   chapter=<n>       chapter index of the selected flight (P3; with flight=)
//   scope=<Primary>   system view scope (P3; omitted for 'solar')
//   yaw, pitch, zoom, hold, camx, camy, skm, spx, spy
//                     the camera (render/camera.js toURLParams), so a link
//                     reproduces the exact view; written 0.5 s after the
//                     camera stops moving (noteCameraMoved), replace only
// Navigational changes (tab, flight, body, viewer) push a history entry so
// Back (Android's included) steps out one level; date changes only replace
// the current entry. popstate restores the navigational keys but never the
// date: Back is "leave this view", not "rewind time". Exception (P3): a
// chapter is a place in time, so when Back changes the chapter it restores
// that entry's date too. A chapter jump (chapter and days in one set())
// pushes; the playhead moving into the next chapter only replaces.
import { daysSinceJ2000, dateFromDaysSinceJ2000 } from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';

export const TABS = ['now', 'missions', 'bodies', 'learn', 'more'];
const VIEWERS = ['full', 'mini', 'closed'];
const NAV_KEYS = ['tab', 'selectedFlight', 'lockedBody', 'viewer', 'scope'];
const SCOPE_RE = /^[A-Z][a-z]+$/;
const DATE_RE = /^(-?\d{4})-(\d{2})-(\d{2})$/;

let flightExists = () => true;
let applying = false;      // true while popstate writes state (don't push)
let dateTimer = 0, lastDateWrite = 0;
let cameraParams = null, camTimer = 0; // () => camera URL params (startRouter)
const CAM_KEYS = ['yaw', 'pitch', 'zoom', 'hold', 'camx', 'camy', 'skm', 'spx', 'spy'];

// YYYY-MM-DD -> sim days at 00:00 UTC, or null if not a real date.
export function parseDate(s) {
  const m = DATE_RE.exec(String(s || '').trim());
  if (!m) return null;
  const y = +m[1], mo = +m[2], d = +m[3];
  const dt = new Date(Date.UTC(2000, mo - 1, d));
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
  if (p.selectedFlight && /^\d+$/.test(chapter || '')) p.chapter = +chapter;
  p.mode = modeFor(p);
  return p;
}

function toURL(s) {
  const url = new URL(location.href);
  const q = url.searchParams;
  const put = (k, v) => (v === null || v === undefined ? q.delete(k) : q.set(k, v));
  put('date', formatDate(s.days));
  put('flight', s.selectedFlight);
  put('body', s.lockedBody);
  put('tab', s.tab === 'now' ? null : s.tab);
  put('viewer', s.viewer === 'full' ? null : s.viewer);
  put('chapter', s.selectedFlight && s.chapter !== null && s.chapter !== undefined ? String(s.chapter) : null);
  put('scope', s.scope === 'heliosphere' ? 'Heliosphere' : s.scope && s.scope.startsWith('system:') ? s.scope.slice(7) : null);
  const c = cameraParams && cameraParams(); // null until the view exists: keep the URL's
  if (c) for (const k of CAM_KEYS) put(k, c[k] === undefined ? null : String(c[k]));
  return url;
}

function writeDate() {
  clearTimeout(dateTimer); dateTimer = 0;
  const url = toURL(get());
  // history.state.days: the exact sim time of the entry (Back to a chapter).
  history.replaceState({ ...(history.state || {}), v2: 1, days: get().days }, '', url);
  lastDateWrite = performance.now();
}

// Reads the URL into state (call once at boot, after the index is loaded so
// a flight= key can be checked) and starts mirroring state into the URL.
// The camera moved (main.js checks once a frame): mirror it into the URL
// once it has been still for 0.5 s.
export function noteCameraMoved() {
  clearTimeout(camTimer);
  camTimer = setTimeout(() => { camTimer = 0; writeDate(); }, 500);
}

export function startRouter({ hasFlight, camera } = {}) {
  if (hasFlight) flightExists = hasFlight;
  if (camera) cameraParams = camera;
  const params = new URLSearchParams(location.search);
  const patch = navFromURL(params);
  const d = parseDate(params.get('date'));
  if (d !== null) { patch.days = d; patch.playing = false; }
  set(patch);
  history.replaceState({ v2: 1 }, '', toURL(get()));

  subscribe((s, changed) => {
    if (applying) return;
    if (NAV_KEYS.some((k) => changed.has(k)) || (changed.has('chapter') && changed.has('days'))) {
      clearTimeout(dateTimer); dateTimer = 0;
      const url = toURL(s);
      if (url.href !== location.href) history.pushState({ v2: 1, days: s.days }, '', url);
      return;
    }
    if (changed.has('chapter')) { writeDate(); return; }
    if (changed.has('days') || changed.has('playing')) {
      // While playing, days changes every frame: write at most once a second.
      if (!s.playing || performance.now() - lastDateWrite > 1000) writeDate();
      else if (!dateTimer) dateTimer = setTimeout(writeDate, 1000);
    }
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
    // Keep the entry's date in step with the (unchanged) sim date.
    writeDate();
  });
}
