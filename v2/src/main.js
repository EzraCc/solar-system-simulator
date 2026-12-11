// v2 entry point. Boot order (docs/v2-port-plan.md 5.1): manifest -> index
// -> first paint (HUD, sheet, planets) -> path files of active flights in
// the background. The shell (P2.2/P2.3) is mounted here; the render view
// (P2.1) is wired in by P2.4 at the marked spot.
import * as engine from '../../engine/index.js';
import * as loader from './data/loader.js';
import { get } from './state.js';
import { requestRedraw } from './clock.js';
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

// P2.4: render view mounts here
// e.g. const view = createSolarView(document.getElementById('scene'), { engine, state, assets });
//      onResize((w, h, dpr) => view.resize(w, h, dpr)); onFrame(() => view.render());
//      view.onNeedData((key) => loader.loadPath(key).then(requestRedraw));
void onResize; void engine;

requestRedraw(); // start the clock (it stops itself when paused or closed)

// Read-only debug/test hook (tools/check_v2_ui.py reads state through it).
window.__v2 = { state: get, index };
console.info(`v2: ${index.order.length} flights in the index; sim day ${get().days.toFixed(1)}`);
