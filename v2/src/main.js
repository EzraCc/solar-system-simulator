// v2 entry point. Boot order (docs/v2-port-plan.md 5.1): manifest -> index
// -> first paint (HUD, sheet, planets) -> path files of active flights in
// the background. P2.0 skeleton: loads the index and logs it; the shell
// (P2.2) and render (P2.1) agents fill in the rest, main integrates (P2.4).
import * as engine from '../../engine/index.js';
import * as loader from './data/loader.js';
import { get } from './state.js';

const index = await loader.init();
console.info(`v2: ${index.order.length} flights in the index; sim day ${get().days.toFixed(1)}`, engine ? 'engine ok' : '');
