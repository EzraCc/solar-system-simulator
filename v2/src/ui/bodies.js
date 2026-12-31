// Bodies tab (P4b, docs/ux-plan.md 3.5): the Sun, the planets, their moons
// (grouped under each planet), then the dwarf planets. Asteroids and comets
// are found through the missions that met them (user, 2026-12-24).
// Names and text come from the bodies catalog (loader.loadBodies,
// fetched when the tab first opens); facts from the engine's body tables;
// "Missions here" from the index only.
import {
  PLANET_ORDER, PLANET_META, PLANET_ELEMENTS, SMALL_BODIES, isDwarfPlanet, OUTER_MOONS, OBSERVED_MOONS, MOON_META, PHOBOS_META,
  DEIMOS_META, CHARON_META, resolveLockedMoonElements, systemPrimaryForBodyName, SYSTEM_VIEW_PRIMARIES,
} from '../../../engine/index.js';
import * as loader from '../data/loader.js';
import { get, set, subscribe } from '../state.js';
import { bodyColor, bodyKind } from './taps.js';

const SUN = 'Sol';
export const displayName = (n) => (n === SUN ? 'Sun' : n === 'Pluto and Charon' ? 'Pluto' : n);

// System view primary for a body (a moon: its planet), or null.
export function systemFor(name) {
  if (name === 'Pluto and Charon' || name === 'Charon') return 'Pluto';
  const p = systemPrimaryForBodyName(name);
  if (p) return p;
  const m = resolveLockedMoonElements(name);
  if (m && SYSTEM_VIEW_PRIMARIES.includes(m.primaryName)) return m.primaryName;
  return null;
}

// Moon -> its planet ("Pluto and Charon" for Charon), else null.
function moonPrimary(name) {
  const m = resolveLockedMoonElements(name);
  return m ? m.primaryName : null;
}

const smallBody = (name) => Object.values(SMALL_BODIES).find((b) => b.name === name);

// A few figures from the engine's tables (no new data).
export function bodyFacts(name) {
  const f = [];
  const km = (r) => `${r >= 100 ? Math.round(r).toLocaleString('en-US') : +r.toPrecision(3)} km`;
  if (name === SUN) { f.push(['Radius', '695,700 km']); return f; }
  if (PLANET_META[name]) {
    const a = PLANET_ELEMENTS[name].a;
    f.push(['Radius', km(PLANET_META[name].radiusKm)], ['Distance from the Sun', `${a.toFixed(2)} AU`],
      ['Year', `${(a ** 1.5).toFixed(a < 2 ? 2 : 1)} Earth years`]);
    return f;
  }
  const outer = [...Object.values(OUTER_MOONS), ...Object.values(OBSERVED_MOONS)].flat().find((m) => m.name === name);
  const meta = outer ? outer.meta : { Moon: MOON_META, Phobos: PHOBOS_META, Deimos: DEIMOS_META, Charon: CHARON_META }[name];
  if (meta && meta.radiusKm) f.push(['Radius', km(meta.radiusKm)]);
  if (outer) f.push(['Orbit radius', km(outer.meta.orbitKm || outer.elements.aKm)], ['Orbit period', `${outer.elements.periodSiderealDays.toFixed(2)} days`]);
  const sb = smallBody(name);
  if (sb) {
    if (sb.meta && sb.meta.dimensionsKm) f.push(['Size', sb.meta.dimensionsKm.map((x) => +x.toPrecision(3)).join(' × ') + ' km']);
    else if (sb.meta && sb.meta.radiusKm) f.push(['Radius', km(sb.meta.radiusKm)]);
    const e = sb.elements;
    // An open orbit passes the Sun once: no average distance, no year.
    if (e && e.a > 0) f.push(['Average distance from the Sun', `${e.a.toFixed(2)} AU`], ['Year', `${(e.a ** 1.5).toFixed(1)} Earth years`]);
  }
  return f;
}

// Flights at a body, from the index: destinations and system primaries.
// Earth is every launch site, so for Earth only flights that end there
// (near-Earth / Lagrange missions) count.
export function missionsAt(name, index) {
  const out = [];
  for (const key of index.order) {
    const rec = index.flights[key];
    const dv = rec.derived || {};
    let hit = false;
    if (name === 'Earth') {
      const d = dv.endpoints && dv.endpoints.destinationBody;
      hit = rec.category === 'near-earth' || rec.category === 'lagrange' || d === 'Earth' || (typeof d === 'string' && /^Earth_L/.test(d));
    } else if (name === SUN) {
      hit = /solar orbit/i.test(rec.destinationLabel || '');
    } else {
      const prim = name === 'Pluto and Charon' ? 'Pluto' : name;
      hit = (dv.destinations || []).includes(name) || (dv.primaries || []).includes(prim) || !!(dv.passes && dv.passes[prim]);
    }
    if (hit) out.push(key);
  }
  return out.sort((a, b) => index.flights[a].derived.launchDays - index.flights[b].derived.launchDays);
}

// Catalog order: Sun, planets (each followed by its moons), dwarf planets.
export function bodyGroups(info) {
  const names = Object.keys(info);
  const groups = [{ title: 'Sun', items: names.includes(SUN) ? [SUN] : [] }];
  const planets = { title: 'Planets and moons', items: [] };
  for (const p of PLANET_ORDER) {
    planets.items.push(p);
    for (const n of names) if (moonPrimary(n) === p) planets.items.push(n);
  }
  groups.push(planets);
  const small = { title: 'Dwarf planets', items: [] };
  for (const n of names) {
    if (n === SUN || PLANET_ORDER.includes(n) || moonPrimary(n)) continue; // moons follow their primary
    const key = Object.keys(SMALL_BODIES).find((k) => SMALL_BODIES[k].name === n);
    if (key && !isDwarfPlanet(key)) continue;
    small.items.push(n);
    for (const m of names) if (moonPrimary(m) === n) small.items.push(m);
  }
  groups.push(small);
  return groups;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function mountBodies(index, { cards } = {}) {
  const list = document.getElementById('bodies-list');
  const status = document.getElementById('bodies-status');
  let loaded = null;

  async function load() {
    if (loaded) return loaded;
    status.hidden = false;
    status.textContent = 'Loading bodies…';
    loaded = loader.loadBodies().then((info) => { render(info); status.hidden = true; return info; })
      .catch((e) => { loaded = null; status.textContent = 'Could not load the bodies list. Check the connection and open the tab again.'; console.warn('v2: bodies', e); });
    return loaded;
  }

  function render(info) {
    const frag = document.createDocumentFragment();
    for (const g of bodyGroups(info)) {
      if (!g.items.length) continue;
      frag.append(el('h2', 'sec-title', g.title));
      const ul = el('ul', 'active-list body-list');
      for (const n of g.items) {
        const li = el('li');
        const moon = !!moonPrimary(n);
        const b = el('button', 'row' + (moon ? ' moon' : ''));
        b.type = 'button';
        b.dataset.body = n;
        const dot = el('span', 'dot');
        dot.style.background = bodyColor(n);
        const main = el('span', 'row-main');
        main.append(el('span', 'row-name', displayName(n)));
        const nm = missionsAt(n, index).length;
        const kind = n === SUN ? 'star' : n === 'Pluto and Charon' ? 'dwarf planet' : bodyKind(n);
        main.append(el('span', 'row-sub', [kind, nm ? `${nm} mission${nm > 1 ? 's' : ''}` : ''].filter(Boolean).join(' · ')));
        b.append(dot, main, el('span', 'row-go', '›'));
        b.setAttribute('aria-label', `${displayName(n)}, ${kind}${nm ? `, ${nm} missions` : ''}. Open card`);
        li.append(b);
        ul.append(li);
      }
      frag.append(ul);
    }
    list.replaceChildren(frag);
    list.dataset.count = list.querySelectorAll('[data-body]').length;
  }

  list.addEventListener('click', (e) => {
    const b = e.target.closest('[data-body]');
    if (!b) return;
    const name = b.dataset.body;
    // Outside Mission mode a body row also locks the body (the view follows it).
    if (get().mode !== 'mission') set({ lockedBody: name, mode: 'body' });
    cards.openBody(name);
  });

  if (get().tab === 'bodies') load();
  subscribe((s, ch) => { if (ch.has('tab') && s.tab === 'bodies') load(); });
  return { load };
}
