// v2 entry point. Boot order (docs/v2-port-plan.md 5.1): manifest -> index
// -> startup file (a marker per craft) -> first paint (HUD, sheet, planets).
// Mission paths load when asked for. Kept thin: the shell lives in ui/, the view in render/.
import * as engine from '../../engine/index.js';
import * as loader from './data/loader.js';
import { startSolver, warmSolver, onSolved } from './data/pathsolver.js';
import * as state from './state.js';
import { get, set, subscribe } from './state.js';
import { requestRedraw, onFrame } from './clock.js';
import { createSolarView } from './render/solar.js';
import { startRouter, permalink } from './ui/router.js';
import { mountShare } from './ui/share.js';
import { mountHud } from './ui/hud.js';
import { mountTabs } from './ui/tabs.js';
import { mountSheet } from './ui/sheet.js';
import { mountPanel } from './ui/panel.js';
import { mountCamera } from './ui/camctl.js';
import { mountHelp } from './ui/help.js';
import { mountViewer, onResize } from './ui/viewer.js';
import { mountNow, mountSelection } from './ui/now.js';
import { mountTaps, exitMission, missionForSmallBody } from './ui/taps.js';
import { mountChapters } from './ui/chapters.js';
import { mountMissions } from './ui/missions.js';
import { mountCards } from './ui/cards.js';
import { mountBodies } from './ui/bodies.js';
import { mountDisplay, mountReadouts } from './ui/display.js';
import { watchInsets } from './ui/insets.js';
import { layout } from './ui/layout.js';
import { mountHints } from './ui/hints.js';
import { mountSignal } from './ui/signal.js';

// The launch check on screen while this runs (index.html, inline): each part
// reports GO here when it is really in. The files count themselves there.
const boot = window.__boot;
boot.go('physics', 'ui'); // this line runs only once every module has loaded
boot.load('missions');
// The index can't be fetched (offline, or a deploy in progress): say so and
// offer to try again, instead of a page whose controls do nothing.
function bootFailed(err) {
  console.warn('v2: the index did not load', err);
  boot.fail('data', 'The mission data didn’t load. Check your connection and try again.');
  return new Promise(() => {}); // nothing below can run without the index
}
const index = await loader.init().catch(bootFailed);
boot.go('data', 'missions');
boot.load('craft');
let craftIn = false; // or given up on: the view then asks for the paths instead
loader.loadStartup().then(() => boot.go('craft'), (e) => console.warn('v2: startup file', e))
  .finally(() => { craftIn = true; requestRedraw(); });
// Let the lines above reach the screen: what follows keeps a slow phone busy.
// (A tab in the background gets no frames, hence the timer.)
await new Promise((r) => { requestAnimationFrame(() => setTimeout(r)); setTimeout(r, 100); });

startSolver(); // paths are worked out in the background
startRouter({ hasFlight: (k) => k in index.flights, missionForBody: missionForSmallBody });
mountViewer();
mountTabs();
mountSheet();
const panel = mountPanel();
const now = mountNow(index, { onSelect: (k) => cards.follow(k) });
mountSelection(index);
// Only one HUD popover open at a time.
const closers = {};
const closeOthers = (who) => { for (const [k, c] of Object.entries(closers)) if (k !== who) c(); };
const hud = mountHud({ onDateChip: () => now.openDateEntry(), index, exitMission, closeOthers });
const display = mountDisplay({ closeOthers });
closers.hud = (w) => hud.close(w);
closers.display = display.close;
const readouts = mountReadouts(index);
const hints = mountHints();
for (const id of ['more-tips', 'dm-tips']) hints.bindToggle(document.getElementById(id));
const help = mountHelp({ hints, closeOthers: (w) => closeOthers(w) });
closers.help = () => help.close();
boot.go('tutorial');

const signal = mountSignal(index); // "Acquiring signal from ..." while a mission loads
// A flight's path file; one with coasts also gets the worker going meanwhile.
function loadPath(key) {
  if (engine.hasPart(key, 'path')) return Promise.resolve();
  if (index.flights[key].coastPlanets) warmSolver();
  return signal.track(key, loader.loadPath(key));
}
// A selected flight's chapters need its path and info (tier 1, by intent).
function ensure(key) {
  for (const load of [loadPath, (k) => signal.track(k, loader.loadInfo(k))]) {
    load(key).catch((e) => console.warn('v2: load', key, e)).finally(requestRedraw);
  }
}
const chapters = mountChapters(index, { ensure, onTitle: (k) => cards.openMission(k), onExit: exitMission, onStory: (key, body, t) => cards.openStory(key, body, t) });
// Cards in the sheet (P4b): mission (info file) and body (bodies catalog).
const cards = mountCards(index, { chapters });
mountMissions(index, { cards });
mountBodies(index, { cards });
document.getElementById('sel-info').addEventListener('click', () => { const k = get().selectedFlight; if (k) cards.openMission(k); });
document.getElementById('more-display').addEventListener('click', () => document.getElementById('hud-display').click());

// P2.4: the solar view. Surface maps for the lazy sphere renderer come from
// v1's texture manifest, fetched after first paint (the view never fetches).
let textures = {};
// Assets the view reads each frame; filled after first paint. launchSites:
// the launch-site table for Earth-view departures (P3.1c); until it loads,
// departures use the engine's fallback.
const assets = { textureSrc: (name) => (textures[name] ? '../' + textures[name].file : null), launchSites: null };
const view = createSolarView(document.getElementById('scene'), {
  engine, state,
  assets,
});
view.camera.setFromURL(new URLSearchParams(location.search));
const camctl = mountCamera(view, index);
onResize((w, h, dpr) => { view.resize(w, h, dpr); requestRedraw(); });
// The launch check ends with the first frame that has the bodies and craft in it. A view that
// is closed, or still fetching its own code, must not keep the app covered.
let covered = true;
function uncover() {
  if (!covered) return;
  covered = false;
  boot.done();
}
boot.load('planets');
onFrame(() => {
  view.render();
  signal.update();
  if (covered && craftIn && view.renderedBodies.length) { boot.go('planets'); uncover(); }
});
if (get().viewer === 'closed') uncover();
setTimeout(uncover, 3000);
// Share: a permalink to this exact view (selection, date, camera).
const sharePermalink = () => permalink(view.camera.toURLParams());
mountShare(sharePermalink);
// Paths of flights that become visible load in the background.
view.onNeedData((keys) => {
  for (const key of keys) loadPath(key).catch((e) => console.warn('v2: path', key, e)).finally(requestRedraw);
});
// Visible area for framing: the sheet, chapter bar and drawer cover the view.
// Planet-system data (system scope): planet-centred legs and fitted
// orbit years, requested by the view, loaded here (render never fetches).
view.onNeedParts((reqs) => {
  for (const r of reqs) {
    const p = r.part === 'planets' ? loader.loadPlanetFixes(r.years)
      : r.part === 'moons' ? loader.loadMoonFixes(r.primary, r.years)
      : r.part === 'dwarfs' ? loader.loadDwarfs()
      : r.part === 'helio' ? loader.loadHelio() // F21: heliosphere scope
      : r.part === 'sys' ? loader.loadSystem(r.key, r.primary)
      : r.part === 'subcraft' ? loader.loadSubcraft(r.key, r.primary)
      : r.part === 'info' ? loader.loadInfo(r.key) // v2 (engine 0.13.0, was 0.6.1 on v2/data-cassini): sub-craft, see systemNeeds
      : loader.loadOrbitYears(r.key, r.primary, r.years);
    p.catch((e) => console.warn('v2: parts', r, e)).finally(requestRedraw);
  }
});
if (view.setInsets) watchInsets((i) => { view.setInsets(i); requestRedraw(); });

// Canvas taps: mission lock, route popover, disambiguation picker (ui/taps.js).
// "Open card" from the route popover opens the body card.
const taps = mountTaps(view, index, { chapters, openCard: (body) => cards.openBody(body), follow: (k) => cards.follow(k), openStory: (key, body, t) => cards.openStory(key, body, t) });

// A chapter jump frames the view: the system primary, else the whole path.
let lastChapterJump = null;
subscribe((s, ch) => {
  // A phase jump changes the date and the phase, or (jumping to the start of
  // the phase already showing) the date and the scope, e.g. Interstellar
  // space -> the heliosphere scope.
  if (!((ch.has('chapter') || ch.has('scope')) && ch.has('days')) || !s.selectedFlight) return;
  const c = chapters.chapters()[s.chapter];
  const jump = `${s.selectedFlight}:${s.chapter}:${s.days}:${s.scope}`;
  if (!c || lastChapterJump === jump) return;
  lastChapterJump = jump;
  try {
    if (s.scope.startsWith('system:')) view.camera.frameBody(s.scope.slice(7));
    else if (s.scope === 'heliosphere') view.camera.frameFlight(s.selectedFlight); // F21: follow the craft out there
    else view.camera.frameFlight(s.selectedFlight);
  } catch (e) { console.warn('v2: frame', e); }
});
for (const on of [engine.onFlightChange, onSolved]) on((k) => { if (!k || k === get().selectedFlight) readouts.refresh(); });
// F21: a selected flight with a heliosphere path needs the helio tier for
// its position past the Sol-view cutoff (readouts, the heliosphere scope).
function helioForSelection(s) {
  const rec = s.selectedFlight && index.flights[s.selectedFlight];
  if (rec && rec.files && rec.files.helio) loader.loadHelio().catch((e) => console.warn('v2: helio', e)).finally(requestRedraw);
}
subscribe((s, ch) => { if (ch.has('selectedFlight')) helioForSelection(s); });
helioForSelection(get());

setTimeout(() => fetch('../data/catalog/launch_sites.json')
  .then((r) => r.json()).then((t) => { assets.launchSites = t; requestRedraw(); }).catch(() => {}), 0);
setTimeout(() => fetch('../data/images/textures/manifest.json')
  .then((r) => r.json()).then((t) => { textures = t; requestRedraw(); }).catch(() => {}), 0);

// P2.5: service worker for offline revisits, registered after first paint.
// ?nosw=1 skips it (debugging); the checks run with a fresh profile.
if ('serviceWorker' in navigator && !new URLSearchParams(location.search).has('nosw')) {
  // main.js awaits the index first, so 'load' may already have fired.
  const registerSW = () => navigator.serviceWorker.register('sw.js').catch((e) => console.warn('v2: sw', e));
  if (document.readyState === 'complete') registerSW(); else addEventListener('load', registerSW);
}

requestRedraw(); // start the clock (it stops itself when paused or closed)

// Read-only debug/test hook (tools/check_v2_ui.py reads state through it;
// tap feeds synthetic pick hits to the shell's tap handler).
window.__v2 = { state: get, setState: set, index, view, permalink: sharePermalink, tap: taps.handle, chapters: () => chapters.chapters(), jumpPhase: chapters.jump, cards, hints, panel, camctl, help };
console.info(`v2: ${index.order.length} flights in the index; sim day ${get().days.toFixed(1)}`);
