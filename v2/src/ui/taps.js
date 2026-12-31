// Canvas taps (P3.2, docs/ux-plan.md 3.2). The render view reports a tap
// with its pick() hits (nearest first); this module decides what it means.
//   Mission mode: a tap never changes the selection. A body on the flight's
//     route opens a small popover "‹Body›: go to chapter / open card"; any
//     other tap shows a brief "🔒 Locked to ‹flight›" hint.
//   Explore / body mode: one hit selects it (a flight enters Mission mode, a
//     body is locked); several hits open a disambiguation picker (colour dot,
//     name, kind) and nothing is selected until one is chosen. A tap on empty
//     space releases a followed body. In a system view a body opens its card.
//   In a system view, both modes: a flyby diamond opens a popover with its date,
//     distance, and a link into the mission's story; the Sun marker shows or
//     hides its numbers.
import {
  flightColor, getFlightDestinations, getFlightDates, flightActiveSpan, PLANET_META, SUN_COLOR,
  SMALL_BODIES, isDwarfPlanet, hasFlight, getFlightTimeline, resolveLockedMoonElements, systemPrimaryForBodyName,
} from '../../../engine/index.js';
import { get, set, subscribe } from '../state.js';
import { formatDate } from './router.js';
import { drawerClosedAt } from './sheet.js';

const HINT_MS = 2200;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function bodyColor(name) {
  if (name === 'Sun' || name === 'Sol') return SUN_COLOR;
  if (PLANET_META[name]) return PLANET_META[name].color;
  const sb = Object.values(SMALL_BODIES).find((b) => b.name === name);
  if (sb && sb.color) return sb.color;
  return '#9aa4b8';
}
export function bodyKind(name) {
  if (name === 'Sun' || name === 'Sol') return 'star';
  if (PLANET_META[name]) return 'planet';
  if (resolveLockedMoonElements(name)) return 'moon';
  const sb = Object.values(SMALL_BODIES).find((b) => b.name === name);
  if (sb) return (sb.types && sb.types[0] || 'small body').replace(/_/g, ' ');
  return 'body';
}

// Bodies on a flight's route: its destinations (index or legs) plus its
// system primaries. Display names.
export function routeBodies(key, index) {
  const rec = index.flights[key];
  const out = new Set();
  try { for (const n of getFlightDestinations(key)) out.add(n); } catch (e) { /* no data */ }
  for (const p of (rec && rec.derived && rec.derived.primaries) || []) out.add(p === 'Pluto' ? SMALL_BODIES.pluto.name : p);
  for (const p of Object.keys((rec && rec.derived && rec.derived.passes) || {})) out.add(p === 'Pluto' ? SMALL_BODIES.pluto.name : p);
  return out;
}

// Selecting a flight enters Mission mode. If the sim date is outside the
// flight's active span, jump to its launch so the craft is on screen.
export function selectFlight(key, { jumpIfInactive = false } = {}) {
  const patch = { selectedFlight: key, lockedBody: null, mode: 'mission', chapter: null };
  if (key !== get().selectedFlight) patch.scope = 'solar';
  if (jumpIfInactive) {
    try {
      const [a, b] = flightActiveSpan(key);
      const t = get().days;
      if (t < a || t > b) { patch.days = getFlightDates(key).launchDays; patch.playing = false; }
    } catch (e) { /* keep the date */ }
  }
  set(patch);
}

// An asteroid or comet is there only around the missions that met it, so it
// is reached through one: the mission whose meeting is nearest the date.
// Null for anything else (planets, moons, dwarf planets).
export function missionForSmallBody(name, days) {
  const hit = Object.entries(SMALL_BODIES).find(([, b]) => b.name === name);
  if (!hit || isDwarfPlanet(hit[0])) return null;
  let best = null;
  for (const key of hit[1].targetOfFlights) {
    if (!hasFlight(key)) continue;
    const at = getFlightTimeline(key).entries.find((e) => e.body === name);
    const t = at ? at.t0 : hit[1].elements.epochDays;   // a comet's tail: the crossing
    if (!best || Math.abs(t - days) < Math.abs(best.days - days)) best = { key, days: t };
  }
  return best;
}

export function exitMission() {
  const s = get();
  if (!s.selectedFlight && s.mode !== 'mission') return;
  set({ selectedFlight: null, mode: s.lockedBody ? 'body' : 'explore', chapter: null, scope: 'solar' });
}

export function mountTaps(view, index, { chapters, openCard, openStory, follow } = {}) {
  const viewer = document.getElementById('viewer');
  const pop = document.getElementById('tap-pop');
  const pick = document.getElementById('pick');
  const hint = document.getElementById('lock-hint');
  let hintTimer = 0;

  function place(node, x, y) {
    hint.hidden = true;
    node.hidden = false;
    // The visible part of the viewer: above the sheet and the chapter bar,
    // right of a landscape drawer.
    const v = viewer.getBoundingClientRect();
    let h = viewer.clientHeight, x0 = 0;
    for (const id of ['sheet', 'chapbar']) {
      const n = document.getElementById(id);
      const r = n.getBoundingClientRect();
      if (!r.width || !r.height || getComputedStyle(n).visibility === 'hidden') continue;
      if ((r.width >= v.width * 0.9 || (id === 'chapbar' && r.bottom >= v.bottom - 1)) && r.top > v.top && r.top < v.bottom) h = Math.min(h, r.top - v.top);
      else if (r.left <= v.left + 1 && r.right > v.left && r.top < v.bottom) x0 = Math.max(x0, r.right - v.left);
    }
    const w = viewer.clientWidth;
    x = Math.max(x, x0);
    const nw = node.offsetWidth, nh = node.offsetHeight;
    // Prefer below-right of the finger; flip to stay inside the viewer.
    let left = x + 12, top = y + 12;
    if (left + nw > w - 8) left = Math.max(x0 + 8, x - nw - 12);
    if (top + nh > h - 8) top = y - nh - 12;
    top = Math.max(8, Math.min(top, h - nh - 8));
    node.style.left = `${left}px`;
    node.style.top = `${top}px`;
  }
  function closeAll() { pop.hidden = true; pick.hidden = true; }

  const LOCK_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a5 5 0 0 0-5 5v3H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2h-1V7a5 5 0 0 0-5-5zm-3 8V7a3 3 0 1 1 6 0v3z"/></svg>';
  function showHint(text, icon = LOCK_SVG) {
    hint.innerHTML = icon;
    hint.append(text);
    hint.hidden = false;
    hint.classList.remove('fade');
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => { hint.classList.add('fade'); hintTimer = setTimeout(() => { hint.hidden = true; }, 300); }, HINT_MS);
  }

  function nameOf(h) {
    if (h.kind === 'flyby') return `${h.body} flyby`;
    if (h.kind === 'flight') return (index.flights[h.key] || {}).name || h.key;
    return h.key === 'Pluto and Charon' ? 'Pluto' : h.key;
  }

  function choose(h, x, y) {
    closeAll();
    if (h.kind === 'flyby') { showFlyby(h, x, y); return; }
    if (get().mode === 'mission' && get().selectedFlight) { showRoutePopover(h.key, x, y); return; } // beside a flyby
    const via = h.kind === 'flight' ? h : missionForSmallBody(h.key, get().days);
    if (via) (follow || selectFlight)(via.key);
    // In a system view the camera stays on the primary: a tap opens the card.
    else if (get().scope !== 'solar' && openCard) openCard(h.key);
    else set({ lockedBody: h.key, mode: 'body' });
  }

  function showPicker(hits, x, y) {
    pop.hidden = true;
    const items = hits.map((h, i) => {
      const b = el('button', 'menu-item pick-item');
      b.type = 'button';
      b.setAttribute('role', 'menuitem');
      b.dataset.i = i;
      const dot = el('span', 'dot');
      dot.style.background = h.kind === 'body' ? bodyColor(h.key) : flightColor(h.key);
      const kind = h.kind === 'flyby' ? formatDate(h.t) : h.kind === 'flight' ? 'spacecraft' : bodyKind(h.key);
      b.append(dot, el('span', 'pick-name', nameOf(h)), el('span', 'pick-kind', kind));
      b.setAttribute('aria-label', `${nameOf(h)}, ${kind}`);
      return b;
    });
    pick.replaceChildren(el('p', 'pop-title', 'Which one?'), ...items);
    pick._hits = hits;
    pick._at = [x, y];
    place(pick, x, y);
    items[0].focus({ preventScroll: true });
  }
  pick.addEventListener('click', (e) => {
    const b = e.target.closest('[data-i]');
    if (b) choose(pick._hits[+b.dataset.i], ...pick._at);
  });
  pick.addEventListener('keydown', (e) => {
    const its = [...pick.querySelectorAll('[data-i]')];
    const i = its.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); closeAll(); return; }
    const d = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (d && i >= 0) { e.preventDefault(); its[(i + d + its.length) % its.length].focus(); }
  });

  function showFlyby(h, x, y) {
    const mission = nameOf({ kind: 'flight', key: h.key });
    const title = el('p', 'pop-title');
    const dot = el('span', 'dot');
    dot.style.background = flightColor(h.key);
    title.append(dot, ` ${nameOf(h)}`);
    const dl = el('dl', 'facts pop-facts');
    const fact = (k, v) => dl.append(el('dt', null, k), el('dd', null, v));
    fact('Mission', mission);
    fact('Date', formatDate(h.t));
    if (h.altKm !== undefined) fact('Distance', `${h.altKm.toLocaleString()} km above the surface`);
    const go = el('button', 'menu-item', 'Show in the story');
    go.type = 'button';
    go.addEventListener('click', () => { closeAll(); openStory && openStory(h.key, h.body, h.t); });
    pop.replaceChildren(title, dl, go);
    pop.setAttribute('aria-label', `${nameOf(h)}, ${mission}`);
    place(pop, x, y);
    go.focus({ preventScroll: true });
  }

  function showRoutePopover(body, x, y) {
    pick.hidden = true;
    const s = get();
    const name = body === 'Pluto and Charon' ? 'Pluto' : body;
    const ci = chapters ? chapters.chapterForBody(body) : -1;
    const chs = chapters ? chapters.chapters() : [];
    const title = el('p', 'pop-title');
    const dot = el('span', 'dot');
    dot.style.background = bodyColor(body);
    title.append(dot, ` ${ci >= 0 ? chs[ci].title : name}`);
    const go = el('button', 'menu-item', ci >= 0 ? 'Go to this phase' : 'No phase here yet');
    go.type = 'button';
    go.disabled = ci < 0;
    go.addEventListener('click', () => { closeAll(); chapters.jump(ci); });
    const ch = chs[ci];
    const tell = el('button', 'menu-item', 'Story');
    tell.setAttribute('aria-label', `${ci >= 0 ? chs[ci].title : name}: show in the story`);
    tell.type = 'button';
    tell.hidden = ci < 0;
    tell.addEventListener('click', () => { closeAll(); openStory && openStory(s.selectedFlight, ch.body, ch.t !== undefined ? ch.t : ch.at); });
    const card = el('button', 'menu-item', ci >= 0 ? `${name} card` : `Open ${name} card`);
    const row = el('div', 'pop-row'); // side by side: a small phone has no room for one more line
    row.append(tell, card);
    card.type = 'button';
    card.addEventListener('click', () => { closeAll(); openCard && openCard(body); });
    pop.replaceChildren(title, go, row);
    pop.setAttribute('aria-label', `${name}, on the route of ${(index.flights[s.selectedFlight] || {}).name}`);
    place(pop, x, y);
    (go.disabled ? card : go).focus({ preventScroll: true });
  }
  pop.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); closeAll(); } });

  // Stop following the locked body: a tap on empty space, or Escape on the
  // view. The camera stays where it is.
  function release() {
    const s = get();
    if (!s.lockedBody || s.mode === 'mission' || s.scope !== 'solar') return false;
    const name = nameOf({ kind: 'body', key: s.lockedBody });
    set({ lockedBody: null, mode: 'explore' });
    showHint(`Stopped following ${name}`, '');
    return true;
  }
  viewer.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && e.target === viewer && release()) e.preventDefault();
  });

  // The tap handler; exported (as handle) so the checks can feed synthetic hits.
  function handle({ x, y, hits = [] }) {
    if (performance.now() - drawerClosedAt() < 600) return 'drawer';
    const wasOpen = !pop.hidden || !pick.hidden;
    closeAll();
    const s = get();
    if (hits.some((h) => h.kind === 'sun')) { view.toggleSunStats(); return 'sun'; }
    const locked = s.mode === 'mission' && s.selectedFlight;
    const route = locked ? routeBodies(s.selectedFlight, index) : null;
    if (hits.some((h) => h.kind === 'flyby')) {
      // A diamond lies on its craft's path and near its moon's, so lines don't
      // count. A body or craft drawn beside it does, where a tap on it means something.
      const near = hits.filter((h) => h.kind === 'flyby' || (h.via !== 'path' && (!locked || (h.kind === 'body' && route.has(h.key))))).slice(0, 6);
      if (near.length === 1) { choose(near[0], x, y); return 'flyby'; }
      showPicker(near, x, y);
      return 'picker';
    }
    if (locked) {
      const b = hits.find((h) => h.kind === 'body' && route.has(h.key));
      if (b) { showRoutePopover(b.key, x, y); return 'route'; }
      if (wasOpen) return 'dismiss';
      const rec = index.flights[s.selectedFlight];
      showHint(`Locked to ${rec ? rec.name : 'this flight'}. Exit to explore`);
      return 'locked';
    }
    if (!hits.length) return wasOpen ? 'dismiss' : release() ? 'release' : 'none';
    if (hits.length === 1) { choose(hits[0], x, y); return 'select'; }
    showPicker(hits, x, y);
    return 'picker';
  }

  view.onTap(handle);
  subscribe((s, ch) => {
    if (ch.has('mode') && s.mode !== 'mission') { hint.hidden = true; clearTimeout(hintTimer); }
    if (ch.has('selectedFlight') || ch.has('scope')) closeAll();
  });
  // Popovers anchored to a canvas point make no sense after the view moves.
  document.addEventListener('pointerdown', (e) => {
    if ((!pop.hidden && !pop.contains(e.target)) || (!pick.hidden && !pick.contains(e.target))) {
      if (!viewer.contains(e.target) || e.target.id !== 'scene') closeAll();
    }
  }, true);
  return { handle, close: closeAll, systemFor: systemPrimaryForBodyName };
}
