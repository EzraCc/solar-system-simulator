// Mission and body cards (P4b, docs/ux-plan.md 3.5): shown in the sheet
// over the tab panels, summary first, then accordions (<details>). Text,
// images, credits and sources come only from data we already have:
//   mission: the index record + the info file (loader.loadInfo): summary/goals/
//     modelNote (audited) or significance/statusNote (not yet audited), payload, timeline, milestones, assets (images, galleryLinks),
//     dataSources, lastContactSource / operatingSource;
//   body: the bodies catalog (loader.loadBodies) + engine facts + the index.
// Every image carries its credit and licence from the credits catalog
// (loader.loadCredits) and a link to its source; a source without a URL
// stays plain text.
import { flightColor, dateFromDaysSinceJ2000, daysSinceJ2000, parseFlightDate, TL_KINDS } from '../../../engine/index.js';
import * as loader from '../data/loader.js';
import { get, set, subscribe } from '../state.js';
import { layout } from './layout.js';
import { openPanel, panelOpen } from './panel.js';
import { selectFlight, bodyColor, bodyKind } from './taps.js';
import { chapterAt } from './chapters.js';
import { formatDate } from './router.js';
import { statusGroup, targetsOf } from './missions.js';
import { bodyFacts, missionsAt, systemFor, displayName } from './bodies.js';

const IMG_BASE = new URL('../../../data/', import.meta.url).href; // repo data/ (v1 images)

// Text from the data files may hold HTML entities (&deg;) and inline tags:
// show it as plain text.
const parser = new DOMParser();
export function plain(s) {
  if (!s) return '';
  return parser.parseFromString(String(s), 'text/html').body.textContent.trim();
}
function summary(text, n = 2) {
  const t = plain(text);
  const parts = t.match(/[^.!?]+[.!?]+(\s|$)/g);
  if (!parts || parts.length <= n) return t;
  return parts.slice(0, n).join('').trim();
}
const isUrl = (u) => typeof u === 'string' && /^https?:\/\//.test(u);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function link(text, url) {
  if (!isUrl(url)) return el('span', null, text);
  const a = el('a', null, text);
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}
function acc(title, open = false) {
  const d = el('details', 'acc');
  d.open = open;
  d.append(el('summary', null, title));
  const body = el('div', 'acc-body');
  d.append(body);
  return [d, body];
}

// The written story of an audited mission (docs/flight-audit-checklist.md §5): '# title', then '## part' and
// paragraphs. Each part carries the slug of its heading, which chapters[] refer to.
const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
function storyParts(text) {
  const out = [];
  let box = null, para = null;
  for (const line of String(text).split('\n')) {
    const h = line.match(/^(#+)\s+(.+)$/);
    if (h) {
      para = null;
      if (h[1].length === 1) { out.push(el('p', 'story-title', plain(h[2]))); continue; }
      box = el('section', 'story-part');
      box.dataset.part = slug(h[2]);
      box.append(el('h3', null, plain(h[2])));
      out.push(box);
    } else if (!line.trim()) para = null;
    else {
      if (!box) { box = el('section', 'story-part'); out.push(box); }
      if (!para) { para = el('p'); box.append(para); }
      para.append((para.textContent ? ' ' : '') + plain(line));
    }
  }
  return out;
}
// 'Vesta (4)', 'vesta', and 'Pluto and Charon' / 'pluto' name the same body.
const bodyId = (n) => slug(String(n || '').replace(/\s*\([^)]*\)/g, '').replace(/ and Charon$/, ''));

// <figure> with the image, its caption, and credit + licence + source.
function figure(asset, credits, alt) {
  const fig = el('figure', 'card-fig');
  const img = el('img');
  img.src = IMG_BASE + asset.localImage;
  img.alt = alt || asset.title || '';
  img.loading = 'lazy';
  img.decoding = 'async';
  fig.append(img);
  const cap = el('figcaption');
  cap.append(link(asset.title || 'Image', asset.infoUrl));
  const c = credits && credits[asset.localImage];
  const cr = el('span', 'credit');
  if (c) {
    cr.append('Credit: ', c.credit || 'unknown');
    if (c.license) { cr.append(' · '); cr.append(link(c.license, c.licenseUrl)); }
    if (c.sourcePage) { cr.append(' · '); cr.append(link('source', c.sourcePage)); }
  } else cr.append('Credit: see the source page');
  cap.append(cr);
  fig.append(cap);
  return fig;
}

export function mountCards(index, { chapters } = {}) {
  const card = document.getElementById('card');
  const app = document.getElementById('app');
  const body = document.getElementById('sheet-body');
  let credits = null;
  const creditsP = () => credits ? Promise.resolve(credits) : loader.loadCredits().then((c) => (credits = c)).catch(() => ({}));
  let current = null; // {kind, id, followed}: followed = the card of the selected mission
  let token = 0;

  function show(kind, id) {
    current = { kind, id, followed: kind === 'mission' && get().selectedFlight === id };
    card.hidden = false;
    card.dataset.kind = kind;
    card.dataset.id = id;
    app.dataset.card = 'on';
    openPanel();
    body.scrollTop = 0;
  }
  function close() {
    if (!current) return;
    current = null;
    card.hidden = true;
    app.dataset.card = 'off';
    card.replaceChildren();
  }

  function header(dotColor, title, sub, aka) {
    const top = el('div', 'card-top');
    const back = el('button', 'icon-btn small card-back');
    back.type = 'button';
    back.setAttribute('aria-label', 'Close card');
    back.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.4 6.4 14 5l-7 7 7 7 1.4-1.4L9.8 12z"/></svg>';
    back.addEventListener('click', () => { const was = current; close(); focusAfterClose(was); });
    const h = el('h2', 'card-title');
    h.id = 'card-title';
    const dot = el('span', 'dot');
    dot.style.background = dotColor;
    h.append(dot, ' ', title);
    top.append(back, h);
    card.append(top);
    if (aka) card.append(el('p', 'card-aka', aka));
    if (sub) card.append(el('p', 'card-sub', sub));
  }
  function focusAfterClose(was) {
    if (!was) return;
    const sel = was.kind === 'mission' ? `[data-flight="${CSS.escape(was.id)}"]` : `[data-body="${CSS.escape(was.id)}"]`;
    const t = document.querySelector(`.panel:not([hidden]) ${sel}`);
    if (t) t.focus({ preventScroll: false });
  }

  // ---- mission card ----
  // The open card's Timeline: {key, sec, ol, events, sig}. One list: for the
  // selected mission its phases, each a jump, with that mission's dated events
  // and milestones under the phase they belong to; else the events alone.
  let timeline = null;
  function markPhase() {
    if (!timeline) return;
    const cur = get().chapter;
    [...timeline.ol.querySelectorAll('button')].forEach((b, i) => b.setAttribute('aria-current', i === cur ? 'step' : 'false'));
  }
  // The phase an event is listed under: the event phase at the same body and
  // time (the same kind first), else the phase its date falls in.
  function phaseOf(chs, e) {
    // A milestone at the very time of a phase's event goes under that phase (a day can hold several).
    const at = e.milestone ? chs.findIndex((c) => c.kind !== 'cruise' && Math.abs(c.t - e.t) < 1 / 1440) : -1;
    if (at >= 0) return at;
    const near = !e.body ? [] : chs.map((c, i) => [c, i]).filter(([c]) => c.kind !== 'cruise' && bodyId(c.body) === bodyId(e.body) && Math.abs((c.t ?? c.start) - e.t) < 1);
    const hit = near.find(([c]) => c.kind === e.kind) || near[0];
    return hit ? hit[1] : chapterAt(chs, e.t) ?? 0;
  }
  // said: the phase's own title and line, which an event's row doesn't repeat.
  function eventRow(e, said) {
    if (said && e.body && e.label && [e.d, e.end, e.label].every((x) => said.line.includes(x))) return null;
    const li = el('li');
    if (e.body) { li.dataset.body = e.body; li.dataset.t = e.t; }
    li.append(el('span', 'tl-date', e.end ? `${e.d} – ${e.end}` : e.d));
    const own = said && e.kind === said.kind && bodyId(e.body) === bodyId(said.body); // the heading says it
    if (!own && (!said || e.what !== said.title)) li.append(el('b', null, e.what));
    if (e.label) li.append(el('span', 'tl-label', e.label));
    return li;
  }
  function phaseRow(c, i, events) {
    // The caption also names the milestones inside the phase's span; each has its own row in the list.
    let line = c.caption || '';
    for (const e of timeline.events) if (e.milestone) line = line.replace(` · ${e.what} (${formatDate(e.t)})`, '');
    const li = el('li', 'tl-phase');
    li.dataset.body = c.body || '';
    const b = el('button', 'row chap-row-btn');
    b.type = 'button';
    b.append(el('span', 'row-main'));
    b.firstChild.append(el('span', 'row-name', c.title), el('span', 'row-sub', line));
    b.addEventListener('click', () => chapters.jump(i));
    li.append(b);
    const rows = events.map((e) => eventRow(e, { title: c.title, kind: c.kind, body: c.body, line })).filter(Boolean);
    if (rows.length) {
      const ul = el('ul', 'tl-sub');
      ul.append(...rows);
      li.append(ul);
    }
    return li;
  }
  function fillTimeline() {
    if (!timeline) return;
    const chs = chapters && get().selectedFlight === timeline.key ? chapters.chapters() : []; // empty while the path loads
    // New data for the same phases keeps the list (and a row the story opened).
    const sig = JSON.stringify(chs.map((c) => [c.title, c.caption]));
    if (sig !== timeline.sig) {
      timeline.sig = sig;
      // The phases came after the story opened a row of the plain list: open it again in the new one.
      if (timeline.ol.querySelector('.story-at')) story = shown;
      const under = chs.map(() => []);
      if (chs.length) for (const e of timeline.events) under[phaseOf(chs, e)].push(e);
      timeline.ol.replaceChildren(...(chs.length ? chs.map((c, i) => phaseRow(c, i, under[i])) : timeline.events.map((e) => eventRow(e))));
      timeline.sec.hidden = !timeline.ol.children.length;
    }
    markPhase();
    showStory();
  }
  // An event's own line in the Timeline: the phase about that body when it is
  // one, else the event's row under a phase (a moon passed during a flyby).
  function ownLine(id, t) {
    const about = (li) => li && bodyId(li.dataset.body) === id;
    const row = [...card.querySelectorAll('.tl-list li[data-t]')].find((li) => about(li) && Math.abs(+li.dataset.t - t) < 2);
    const phase = row && row.closest('.tl-phase');
    return about(phase) ? phase : row;
  }
  // The part of the open mission card about an event, scrolled into view: the
  // part of the written story about that body, else its own line in the
  // Timeline, else the story part or the phase it falls in (most moon flybys
  // of a tour have no line of their own). The date and the view stay.
  let written = null; // the open card's authored chapters: {title, body, story, start, end} in days
  let story = null; // {key, body, t} until shown: the phases may still be loading
  let shown = null; // the one shown last
  function showStory() {
    if (!story || !current || current.id !== story.key || !card.dataset.ready) return;
    const id = bodyId(story.body);
    const during = (written || []).filter((c) => story.t > c.start - 2 && story.t < c.end + 2)
      .sort((a, b) => (a.end - a.start) - (b.end - b.start)); // the closest fit first: a touchdown before the whole stay
    const partOf = (c) => c && [c.story, slug(c.title)].map((p) => card.querySelector(`.story-part[data-part="${p}"]`)).find(Boolean);
    const named = id ? [...card.querySelectorAll('.story-part')].filter((p) => `-${p.dataset.part}-`.includes(`-${id}-`)) : [];
    let row = (id && partOf(during.find((c) => bodyId(c.body) === id)))
      || (named.length === 1 && named[0]) // a part without a chapter (Psyche's arrival)
      || (id && ownLine(id, story.t))
      || partOf(during[0]);
    if (!row && timeline && timeline.key === story.key && timeline.ol.querySelector('button')) {
      const i = chapterAt(chapters.chapters(), story.t);
      row = i === null ? null : timeline.ol.children[i];
    }
    if (!row) return;
    shown = story;
    story = null;
    row.closest('details').open = true;
    row.classList.add('story-at');
    row.scrollIntoView({ block: row.offsetHeight > body.clientHeight / 2 ? 'start' : 'center' });
    row.tabIndex = -1;
    row.focus({ preventScroll: true });
  }
  function openStory(key, body, t) {
    // The phases are listed for the selected mission only. The planet view stays open.
    if (get().selectedFlight !== key) set({ selectedFlight: key, lockedBody: null, mode: 'mission', chapter: null });
    const opened = openMission(key);
    story = { key, body, t };
    return opened;
  }
  // A mission picked in a list or in the view: select it and open its card
  // (user, 2026-12-30). A phone's full-height panel drops to half, so the
  // view and the playhead stay on screen.
  function follow(key, opts) {
    const from = document.activeElement;
    selectFlight(key, opts);
    if (layout() === 'phone' && get().sheet === 'full') set({ sheet: 'half' });
    openMission(key);
    // The list is hidden now: keep the keyboard's place in the panel.
    if (from && body.contains(from)) card.querySelector('.card-back').focus({ preventScroll: true });
  }
  if (chapters) chapters.onRebuild(fillTimeline);
  async function openMission(key) {
    const rec = index.flights[key];
    if (!rec) return;
    const my = ++token;
    timeline = null;
    story = null;
    written = null;
    delete card.dataset.ready;
    card.replaceChildren();
    show('mission', key);
    const year = dateFromDaysSinceJ2000(rec.derived.launchDays).getUTCFullYear();
    const agencies = (rec.agencies || []).join(' / ');
    const aka = rec.aka && rec.aka.length ? `Also known as ${rec.aka.join(', ')}` : '';
    header(flightColor(key), rec.name, [agencies, `launched ${year}`, rec.status, rec.rocket].filter(Boolean).join(' · '), aka);
    const sumP = el('p', 'card-summary', 'Loading…');
    card.append(sumP);
    const actions = el('div', 'card-actions');
    if (get().selectedFlight !== key) {
      const follow = el('button', 'btn', 'Follow this mission');
      follow.type = 'button';
      follow.addEventListener('click', () => { selectFlight(key, { jumpIfInactive: true }); follow.remove(); });
      actions.append(follow);
    }
    if (rec.files && rec.files.helio) { // F21: v1's card button
      const hb = el('button', 'btn', 'Open heliosphere view');
      hb.type = 'button';
      hb.dataset.helio = '1';
      hb.addEventListener('click', () => {
        const patch = { scope: 'heliosphere' };
        if (get().viewer === 'closed') patch.viewer = 'full';
        if (layout() === 'phone' && get().sheet === 'full') patch.sheet = 'half';
        set(patch);
      });
      actions.append(hb);
    }
    const targets = targetsOf(rec);
    if (targets.length) actions.append(el('span', 'card-meta', `Target: ${targets.map(displayName).join(', ')} · ${statusGroup(rec)}`));
    card.append(actions);

    let info;
    try { info = await loader.loadInfo(key); } catch (e) { if (my === token) sumP.textContent = 'Could not load this mission’s details.'; return; }
    const cr = await creditsP();
    if (my !== token) return;
    // Audited flights (docs/flight-audit-checklist.md §5) carry summary/goals/
    // modelNote in place of the retired significance/statusNote; others still
    // have the old two fields until their audit.
    const whyText = info.summary ? [info.summary, info.goals].filter(Boolean).join('\n') : info.significance;
    const noteText = info.summary ? info.modelNote : info.statusNote;
    sumP.textContent = summary(info.summary || info.significance);

    if (info.story) {
      const [st, stB] = acc('Story', true);
      st.classList.add('story');
      stB.append(...storyParts(info.story));
      card.append(st);
      const d = (s) => daysSinceJ2000(parseFlightDate(s));
      written = (info.chapters || []).map((c) => ({ title: c.title, body: c.body, story: c.story, start: d(c.start), end: c.end ? d(c.end) : d(c.start) }));
    }

    const [why, whyB] = acc('Why it matters');
    for (const para of plain(whyText).split(/\n+/)) whyB.append(el('p', null, para));
    card.append(why);

    if (noteText || info.payload) {
      const [notes, nB] = acc('Mission notes');
      if (info.payload) nB.append(el('p', 'card-meta', `Payload: ${plain(info.payload)}`));
      if (noteText) nB.append(el('p', null, plain(noteText)));
      card.append(notes);
    }

    const events = [];
    for (const e of info.timeline || []) {
      events.push({ body: e.body, kind: e.kind, t: daysSinceJ2000(parseFlightDate(e.start)), d: String(e.start).slice(0, 10), end: e.end ? String(e.end).slice(0, 10) : (e.ongoing ? 'now' : ''), what: [TL_KINDS[e.kind] ? TL_KINDS[e.kind].label : e.kind, e.body && e.body[0].toUpperCase() + e.body.slice(1)].filter(Boolean).join(': '), label: plain(e.label) });
    }
    for (const m of info.milestones || []) events.push({ milestone: true, t: daysSinceJ2000(parseFlightDate(m.date)), d: String(m.date).slice(0, 10), end: '', what: plain(m.label), label: plain(m.text) });
    events.sort((a, b) => a.d.localeCompare(b.d));
    // The selected flight's phase bar shows only the events, so its list is open.
    const selected = !!chapters && get().selectedFlight === key;
    if (events.length || selected) {
      const [sec, tB] = acc('Timeline', selected);
      const ol = el('ol', 'card-list tl-list chap-list');
      tB.append(ol);
      card.append(sec);
      timeline = { key, sec, ol, events, sig: null };
      fillTimeline();
    }

    const assets = info.assets || {};
    const imgs = Object.entries(assets).filter(([, a]) => a && a.localImage);
    const gallery = assets.galleryLinks || info.galleryLinks || [];
    if (imgs.length || gallery.length) {
      const [id, iB] = acc('Images');
      for (const [k, a] of imgs) iB.append(figure(a, cr, `${rec.name}: ${k}`));
      if (gallery.length) {
        iB.append(el('p', 'card-meta', 'More images:'));
        const ul = el('ul', 'card-list links');
        for (const g of gallery) { const li = el('li'); li.append(link(g.title || g.url, g.url)); ul.append(li); }
        iB.append(ul);
      }
      card.append(id);
    }

    const srcs = info.dataSources || [];
    const extra = [info.lastContactSource && ['Last contact', info.lastContactSource], info.operatingSource && ['Still operating', info.operatingSource]].filter(Boolean);
    if (srcs.length || extra.length) {
      const [sd, sB] = acc('Sources');
      const ul = el('ul', 'card-list links');
      for (const s of srcs) {
        const li = el('li');
        li.append(link(s.title || s.url || 'Source', s.url));
        if (s.note) li.append(el('span', 'tl-label', plain(s.note)));
        ul.append(li);
      }
      for (const [what, s] of extra) {
        const li = el('li');
        li.append(el('b', null, `${what}: `));
        li.append(isUrl(s) ? link(s, s) : plain(typeof s === 'string' ? s : s.title || ''));
        ul.append(li);
      }
      sB.append(ul);
      card.append(sd);
    }
    card.dataset.ready = '1';
    showStory();
  }

  // ---- body card ----
  async function openBody(name) {
    const my = ++token;
    card.replaceChildren();
    show('body', name);
    const kind = name === 'Sol' ? 'star' : name === 'Pluto and Charon' ? 'dwarf planet' : bodyKind(name);
    header(bodyColor(name), displayName(name), kind);
    const sumP = el('p', 'card-summary', 'Loading…');
    card.append(sumP);
    const facts = bodyFacts(name);
    if (facts.length) {
      const dl = el('dl', 'facts');
      for (const [k, v] of facts) dl.append(el('dt', null, k), el('dd', null, v));
      card.append(dl);
    }
    const actions = el('div', 'card-actions');
    const P = name === 'Sol' ? null : systemFor(name);
    if (P) {
      const b = el('button', 'btn', `Open ${P} system view`);
      b.type = 'button';
      b.dataset.system = P;
      b.addEventListener('click', () => {
        const patch = { scope: 'system:' + P };
        if (get().viewer === 'closed') patch.viewer = 'full';
        if (layout() === 'phone' && get().sheet === 'full') patch.sheet = 'half';
        set(patch);
      });
      actions.append(b);
    }
    card.append(actions);

    const ms = missionsAt(name, index);
    const [md, mB] = acc(`Missions here (${ms.length})`, true);
    md.classList.add('missions-here');
    if (!ms.length) mB.append(el('p', 'muted', name === 'Earth' ? 'No missions that stay near Earth are in the catalog yet.' : 'No mission in the catalog went here directly. Flybys inside a planet’s tour show on the planet’s card.'));
    else {
      const ul = el('ul', 'active-list');
      for (const k of ms) {
        const r = index.flights[k];
        const li = el('li');
        const b = el('button', 'row');
        b.type = 'button';
        b.dataset.flight = k;
        const dot = el('span', 'dot');
        dot.style.background = flightColor(k);
        const main = el('span', 'row-main');
        main.append(el('span', 'row-name', r.name), el('span', 'row-sub', [(r.agencies || []).join(' / '), dateFromDaysSinceJ2000(r.derived.launchDays).getUTCFullYear()].join(' · ')));
        b.append(dot, main, el('span', 'row-go', '›'));
        b.setAttribute('aria-label', `${r.name}. Open mission card`);
        b.addEventListener('click', () => openMission(k));
        li.append(b);
        ul.append(li);
      }
      mB.append(ul);
    }

    let info = null;
    try { info = (await loader.loadBodies())[name]; } catch (e) { info = null; }
    const cr = await creditsP();
    if (my !== token) return;
    sumP.textContent = info ? summary(info.significance) : '';
    card.insertBefore(md, null);
    if (info && info.significance) {
      const [ov, oB] = acc('Overview');
      oB.append(el('p', null, plain(info.significance)));
      card.insertBefore(ov, md);
    }
    const img = info && info.assets && info.assets.image;
    if (img && img.localImage) {
      const [id, iB] = acc('Images');
      iB.append(figure(img, cr, displayName(name)));
      card.append(id);
    }
    card.dataset.ready = '1';
  }

  // Escape anywhere in the sheet closes the card first (capture: before the sheet's own Escape).
  document.getElementById('sheet').addEventListener('keydown', (e) => { if (e.key === 'Escape' && current) { e.preventDefault(); e.stopPropagation(); const was = current; close(); focusAfterClose(was); } }, true);
  // A tab tap (even the open tab) shows the list again.
  document.getElementById('tabs').addEventListener('click', (e) => { if (e.target.closest('[role="tab"]')) close(); });
  subscribe((s, ch) => {
    if (ch.has('chapter')) markPhase();
    // The mission card's Follow button / chapters depend on the selection.
    if (!ch.has('selectedFlight') || !current || current.kind !== 'mission') return;
    if (current.id === s.selectedFlight) openMission(s.selectedFlight);
    // The followed mission's card goes with it (Back, Exit mission).
    else if (current.followed) { if (s.selectedFlight && panelOpen(s)) openMission(s.selectedFlight); else close(); }
  });
  return { openMission, follow, openStory, openBody, close, current: () => current };
}
