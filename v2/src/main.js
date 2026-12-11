// v2 entry point. Boot order (docs/v2-port-plan.md 5.1): manifest -> index
// -> first paint (HUD, sheet, planets) -> path files of active flights in
// the background. The shell (P2.2/P2.3) is mounted here; the render view
// (P2.1) is wired in by P2.4 at the marked spot.
import * as engine from '../../engine/index.js';
import * as loader from './data/loader.js';
import * as state from './state.js';
import { get, set } from './state.js';
import { requestRedraw, onFrame } from './clock.js';
import { createSolarView } from './render/solar.js';
import { startRouter } from './ui/router.js';
import { mountHud } from './ui/hud.js';
import { mountTabs } from './ui/tabs.js';
import { mountSheet } from './ui/sheet.js';
import { mountViewer, onResize } from './ui/viewer.js';
import { mountNow, mountSelection } from './ui/now.js';

const index = await loader.init();

startRouter({ hasFlight: (k) => k in index.flights });
mountViewer();
mountTabs();
mountSheet();
const now = mountNow(index);
mountSelection(index);
mountHud({ onDateChip: () => now.openDateEntry() });

// P2.4: the solar view. Surface maps for the lazy sphere renderer come from
// v1's texture manifest, fetched after first paint (the view never fetches).
let textures = {};
const view = createSolarView(document.getElementById('scene'), {
  engine, state,
  assets: { textureSrc: (name) => (textures[name] ? '../' + textures[name].file : null) },
});
view.camera.setFromURL(new URLSearchParams(location.search));
onResize((w, h, dpr) => { view.resize(w, h, dpr); requestRedraw(); });
onFrame(() => view.render());
// Paths of flights that become visible load in the background.
view.onNeedData((keys) => {
  for (const key of keys) loader.loadPath(key).catch((e) => console.warn('v2: path', key, e)).finally(requestRedraw);
});
// Canvas taps. Mission mode keeps its flight (ux-plan 3.2: taps never drop
// the tracked flight; the lock UI and disambiguation picker are P3).
// Otherwise the nearest hit selects: a flight opens Mission mode, a body
// is locked.
view.onTap(({ hits }) => {
  if (get().mode === 'mission' || !hits.length) return;
  const h = hits[0];
  if (h.kind === 'flight') set({ selectedFlight: h.key, lockedBody: null, mode: 'mission' });
  else set({ lockedBody: h.key, mode: 'body' });
});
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

// Read-only debug/test hook (tools/check_v2_ui.py reads state through it).
window.__v2 = { state: get, index, view };
console.info(`v2: ${index.order.length} flights in the index; sim day ${get().days.toFixed(1)}`);
