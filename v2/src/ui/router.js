// URL <-> state (P2.2). The URL holds what a shared link must reproduce:
//   date=YYYY-MM-DD   sim date (UTC midnight); a date in the URL boots paused (v1 rule)
//   flight=<key>      selected flight (mode 'mission')
//   body=<name>       locked body (mode 'body')
//   tab=<tab>         sheet tab (omitted for 'now')
//   viewer=mini|closed (omitted for 'full')
// Navigational changes (tab, flight, body, viewer) push a history entry so
// Back (Android's included) steps out one level; date changes only replace
// the current entry. popstate restores the navigational keys but never the
// date: Back is "leave this view", not "rewind time".
import { daysSinceJ2000, dateFromDaysSinceJ2000 } from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';

export const TABS = ['now', 'missions', 'bodies', 'learn', 'more'];
const VIEWERS = ['full', 'mini', 'closed'];
const NAV_KEYS = ['tab', 'selectedFlight', 'lockedBody', 'viewer'];
const DATE_RE = /^(-?\d{4})-(\d{2})-(\d{2})$/;

let flightExists = () => true;
let applying = false;      // true while popstate writes state (don't push)
let dateTimer = 0, lastDateWrite = 0;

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
  const p = {
    tab: TABS.includes(tab) ? tab : 'now',
    viewer: VIEWERS.includes(viewer) ? viewer : 'full',
    selectedFlight: flight && flightExists(flight) ? flight : null,
    lockedBody: body || null,
  };
  if (p.selectedFlight) p.lockedBody = null;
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
  return url;
}

function writeDate() {
  clearTimeout(dateTimer); dateTimer = 0;
  const url = toURL(get());
  if (url.href !== location.href) history.replaceState(history.state, '', url);
  lastDateWrite = performance.now();
}

// Reads the URL into state (call once at boot, after the index is loaded so
// a flight= key can be checked) and starts mirroring state into the URL.
export function startRouter({ hasFlight } = {}) {
  if (hasFlight) flightExists = hasFlight;
  const params = new URLSearchParams(location.search);
  const patch = navFromURL(params);
  const d = parseDate(params.get('date'));
  if (d !== null) { patch.days = d; patch.playing = false; }
  set(patch);
  history.replaceState({ v2: 1 }, '', toURL(get()));

  subscribe((s, changed) => {
    if (applying) return;
    if (NAV_KEYS.some((k) => changed.has(k))) {
      clearTimeout(dateTimer); dateTimer = 0;
      const url = toURL(s);
      if (url.href !== location.href) history.pushState({ v2: 1 }, '', url);
      return;
    }
    if (changed.has('days') || changed.has('playing')) {
      // While playing, days changes every frame: write at most once a second.
      if (!s.playing || performance.now() - lastDateWrite > 1000) writeDate();
      else if (!dateTimer) dateTimer = setTimeout(writeDate, 1000);
    }
  });

  addEventListener('popstate', () => {
    const nav = navFromURL(new URLSearchParams(location.search));
    applying = true;
    try { set(nav); } finally { applying = false; }
    // Keep the entry's date in step with the (unchanged) sim date.
    writeDate();
  });
}
