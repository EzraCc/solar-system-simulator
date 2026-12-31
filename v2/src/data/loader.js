// v2 data loader: fetches v2/data/ (written by tools/build_v2_data.py, contract
// in docs/v2-port-plan.md §1.2) and registers it into the core registry.
// Semantics are documented in ./README.md. No DOM beyond fetch.
import { registerFlight, mergeFlightPart, hasPart, getRaw } from '../../../engine/registry.js';
import { declarePlanetFixChunks, addPlanetFixChunk, addPlanetStates } from '../../../engine/planetfixes.js';
import { declareMoonFixChunks, addMoonFixChunk } from '../../../engine/moonfixes.js';
import { setStartup, startupComing } from './startup.js';
import { declareSmallBodyFixes, addSmallBodyFixes, declareSmallBodyWindows, addDwarfFixes } from '../../../engine/smallbodyfixes.js';

let base = null;          // URL of v2/data/
let index = null;
let source = null;        // {base, indexFile}: where init() found the data
export const dataSource = () => source;
let startupFile = null;   // manifest.startup
let initPromise = null;
let usePlanetFixes = true; // init opts.planetFixes
const inflight = new Map(); // url -> Promise<json> (dedupe + memory cache)

// Per flight: the path legs (placeholders in) and orbit-year state.
const pathLegs = new Map();   // key -> legs with planet_stay placeholders
const orbits = new Map();     // `${key}|${P}` -> {meta, phases: Map(start -> phase)}

function fetchJson(rel, opts) {
  const url = new URL(rel, base).href;
  if (!inflight.has(url)) {
    const p = fetch(url, opts).then((r) => {
      if (!r.ok) throw new Error(`loader: ${url} -> HTTP ${r.status}`);
      return r.json();
    });
    p.catch(() => inflight.delete(url)); // let a failed fetch be retried
    inflight.set(url, p);
  }
  return inflight.get(url);
}

function files(key) {
  if (!index) throw new Error('loader: call init() first');
  const rec = index.flights[key];
  if (!rec) throw new Error(`loader: unknown flight ${key}`);
  return rec.files;
}

// opts.planetFixes (default true): tell the engine which planet-fix chunks
// exist (index.planets.chunks, engine 0.7.0, PL1); nothing is fetched here.
// The view asks for the chunks around its date (onNeedParts, part
// 'planets'); until one arrives the engine uses the analytic planets for
// its dates. false keeps v1's analytic planets (the parity check).
// PL1b: the exact planet states a flight's legs use come with the flight
// (path file, or the index record for flat-schema flights) and are given
// to the engine before the legs, so paths are right at any view date.
export function init(baseUrl = new URL('../../data/', import.meta.url), { planetFixes = true, indexFile = null } = {}) {
  if (initPromise) return initPromise;
  base = new URL(baseUrl, import.meta.url);
  initPromise = (async () => {
    // The worker (pathworker.js) is told the page's index, so both read the same data.
    const manifest = indexFile ? { index: indexFile } : await fetchJson('manifest.json', { cache: 'no-cache' });
    startupFile = manifest.startup || null;
    source = { base: base.href, indexFile: manifest.index };
    index = await fetchJson(manifest.index);
    usePlanetFixes = !!(planetFixes && index.planets && index.planets.chunks);
    if (usePlanetFixes) declarePlanetFixChunks(index.planets.chunks, { meta: index.planets.meta });
    // PL1c: moon-fix chunks per system (index.moons.chunks), loaded by the system views.
    if (usePlanetFixes && index.moons) declareMoonFixChunks(index.moons.chunks);
    for (const key of index.order) {
      const { planetStates, ...rec } = index.flights[key];
      if (planetStates && usePlanetFixes) addPlanetStates(planetStates);
      // Small-body fixes come with the flight's path file (loadPath); until
      // then the engine hides those bodies (engine 0.17.0).
      if (rec.smallBodyFixes && usePlanetFixes) declareSmallBodyFixes(rec.smallBodyFixes);
      if (rec.smallBodyWindows) declareSmallBodyWindows(rec.smallBodyWindows);
      registerFlight(key, rec);
    }
    return index;
  })();
  initPromise.catch(() => { initPromise = null; });
  return initPromise;
}

// Planet-fix chunks by id (engine.planetFixesMissing(t) names them); each
// is installed as it lands (the engine clears its caches).
export async function loadPlanetFixes(ids) {
  if (!index) throw new Error('loader: call init() first');
  const table = (index.planets && index.planets.chunks) || [];
  await Promise.all(ids.map(String).map((id) => {
    const c = table.find((x) => x.id === id);
    return c ? fetchJson(c.file).then((chunk) => { addPlanetFixChunk(chunk); }) : null;
  }));
}

// Moon-fix chunks of one system by id (engine.moonFixesMissing(system, t)).
export async function loadMoonFixes(system, ids) {
  if (!index) throw new Error('loader: call init() first');
  const table = (index.moons && index.moons.chunks && index.moons.chunks[system]) || [];
  await Promise.all(ids.map(String).map((id) => {
    const c = table.find((x) => x.id === id);
    return c ? fetchJson(c.file).then((chunk) => { addMoonFixChunk(chunk); }) : null;
  }));
}

// The startup file (startup.js): craft on screen before their paths are in.
export async function loadStartup() {
  startupComing(true);
  try {
    await init();
    if (startupFile) setStartup(await fetchJson(startupFile));
  } finally { startupComing(false); } // without it the view asks for the paths
}

// The dwarf planets' positions for all years (engine 0.35.0), once one is to
// be drawn outside its missions' dates.
let dwarfsIn = null;
export function loadDwarfs() {
  if (!usePlanetFixes || !index || !index.dwarfs) return Promise.resolve();
  if (!dwarfsIn) {
    dwarfsIn = fetchJson(index.dwarfs).then(addDwarfFixes);
    dwarfsIn.catch(() => { dwarfsIn = null; });
  }
  return dwarfsIn;
}

export async function loadPath(key) {
  const f = files(key);
  if (!f.path) return; // flat-schema flight
  // engine 0.26.0: a coast is flown on the planets' fixes, so its path is
  // installed only once the planet chunks for its dates are (fetched with it).
  const chunks = usePlanetFixes && index.flights[key].coastPlanets;
  const [data] = await Promise.all([fetchJson(f.path), chunks ? loadPlanetFixes(chunks) : null]);
  if (!pathLegs.has(key)) {
    if (data.planetStates && usePlanetFixes) addPlanetStates(data.planetStates);
    if (data.smallBodyFixes && usePlanetFixes) addSmallBodyFixes(data.smallBodyFixes);
    pathLegs.set(key, data.legs);
    // engine 0.18.0: coast legs read the craft's mass and area (physical) with the legs
    const part = { legs: data.legs };
    if (data.physical) part.physical = data.physical;
    mergeFlightPart(key, 'path', part);
  }
}

// Mirror of tools/build_v2_data.py rebuild_legs(): splice every run back in
// place of its placeholder. Legs are only ever path-only or exactly v1.
function spliceLegs(key, runs) {
  const out = [];
  for (const leg of pathLegs.get(key)) {
    if (leg.type !== 'planet_stay') { out.push(leg); continue; }
    const [i0, i1] = leg.legRange;
    const hit = runs.get(i0);
    if (!hit || hit.primary !== leg.primaryBody || hit.run.legRange[1] !== i1
        || hit.run.legs.length !== i1 - i0 + 1 || out.length !== i0) {
      throw new Error(`loader: ${key} run ${i0}-${i1} doesn't match its placeholder`);
    }
    runs.delete(i0);
    out.push(...hit.run.legs);
  }
  if (runs.size) throw new Error(`loader: ${key} has sys runs without placeholders`);
  return out;
}

const sysLoads = new Map(); // key -> Promise (one splice per flight)

// Loads every planet-centred legs file of the flight (all primaries) and
// restores v1's legs in one merge (part 'sys'). `primary` must be one of the
// flight's sys primaries with legs.
export function loadSystem(key, primary) {
  const sys = files(key).sys || {};
  const prims = Object.keys(sys).filter((p) => sys[p].legs);
  if (!prims.includes(primary)) {
    return Promise.reject(new Error(`loader: ${key} has no planetocentric legs at ${primary}`));
  }
  if (!sysLoads.has(key)) {
    const p = (async () => {
      const [chunks] = await Promise.all([
        Promise.all(prims.map((P) => fetchJson(sys[P].legs))), loadPath(key)]);
      if (hasPart(key, 'sys')) return;
      const runs = new Map();
      chunks.forEach((c, n) => c.runs.forEach((run) => runs.set(run.legRange[0], { primary: prims[n], run })));
      mergeFlightPart(key, 'sys', { legs: spliceLegs(key, runs) });
    })();
    p.catch(() => sysLoads.delete(key));
    sysLoads.set(key, p);
  }
  return sysLoads.get(key);
}

export async function loadOrbitYears(key, primary, years) {
  if (!((files(key).sys || {})[primary] || {}).orbit) return;
  // The index says which years there are; the system's own list names the files.
  const orbit = (await fetchJson(index.orbitFiles[primary]))[key];
  const rels = years.map(String).filter((y) => orbit[y]).map((y) => orbit[y]);
  const chunks = await Promise.all(rels.map((r) => fetchJson(r)));
  const id = `${key}|${primary}`;
  if (!orbits.has(id)) orbits.set(id, { meta: null, phases: new Map() });
  const st = orbits.get(id);
  for (const c of chunks) {
    st.meta = st.meta || c.meta;
    for (const ph of c.phases) st.phases.set(ph.start, ph);
  }
  if (!st.meta) return;
  const phases = [...st.phases.values()].sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  mergeFlightPart(key, 'orbit:' + primary, { planetOrbit: { ...st.meta, phases } });
}

// Info (v1 text, timeline, milestones, sources) and heliosphere paths are
// merged into the registry as well as returned: the core reads timeline,
// milestones and heliospherePath from the flight record.
// Schema-2 provenance (sources, fixes with velocities, derived fit values;
// data/README.md), for power users and the engine's fix-based helpers.
// Flights without it have no files.prov; this resolves to null.
export async function loadProv(key) {
  await init();
  const f = files(key).prov;
  if (!f) return null;
  const prov = await fetchJson(f);
  if (!hasPart(key, 'prov')) {
    const { key: _k, ...fields } = prov;
    mergeFlightPart(key, 'prov', fields);
  }
  return prov;
}

export async function loadInfo(key) {
  const info = await fetchJson(files(key).info);
  if (!hasPart(key, 'info')) {
    const { key: _k, ...fields } = info;
    mergeFlightPart(key, 'info', fields);
  }
  return info;
}
// A sub-craft's own orbit about a planet (craft[].planetOrbit, engine 0.22.0;
// BepiColombo's MPO and Mio): fetched by that planet's system view, and put
// back into craft[], which comes with the info file.
export async function loadSubcraft(key, primary) {
  const rel = ((files(key).sys || {})[primary] || {}).subcraftFile;
  const [data] = await Promise.all([rel ? fetchJson(rel) : null, loadInfo(key)]);
  if (!data || hasPart(key, 'subcraft:' + primary)) return;
  mergeFlightPart(key, 'subcraft:' + primary, {
    craft: getRaw(key).craft.map((c) => (data.craft[c.key] ? { ...c, planetOrbit: data.craft[c.key] } : c)) });
}
export async function loadHelio() {
  await init();
  const helio = await fetchJson(index.helio);
  for (const [key, heliospherePath] of Object.entries(helio)) {
    if (!hasPart(key, 'helio')) mergeFlightPart(key, 'helio', { heliospherePath });
  }
  return helio;
}
export const loadBodies = () => init().then(() => fetchJson(index.bodies));
export const loadCredits = () => init().then(() => fetchJson(index.credits));
