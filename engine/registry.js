// Flight registry: replaces v1's FLIGHTS_RAW object and FLIGHTS_ORDER array
// (src/js/app.js ~183-184, filled by loadFlightsRaw). New in v2; no v1
// counterpart beyond those two globals.
//
// A record is either
//   - a full v1 flight JSON (data/flights/<key>.json): it has no `files`
//     field, and every part counts as loaded; or
//   - a v2 index record (v2/data/index.<h>.json, docs/v2-port-plan.md 1.2):
//     it has `files` and `derived`, and its tiers arrive later through
//     mergeFlightPart (the loader, v2/src/data/loader.js, decides when).
//
// mergeFlightPart(key, part, data) does Object.assign(record, data) and marks
// `part` loaded. Part names used by the loader:
//   'path'            {legs}  heliocentric legs, planet_stay placeholders in
//   'sys'             {legs}  v1's full legs (every planet_stay spliced back)
//   'orbit:<Primary>' {planetOrbit}  planetOrbit with the years loaded so far
//   'info'            the info file (timeline, milestones, text) -- core reads
//                     raw.timeline / raw.milestones, so merge it to use them
//   'helio'           {heliospherePath}
//
// Every change bumps the flight's version and clears the memo caches the core
// modules registered with registerCache (flight-keyed entries for that flight,
// plus every cache that spans several flights).

const FLIGHTS_RAW = {};
const FLIGHTS_ORDER = [];
const _parts = {};
const _versions = {};
const _caches = []; // { obj, scope: 'flight' | 'all' }
const _listeners = [];

// Register (or replace) a flight. Order of first registration is the
// manifest order listFlights() returns, unless setFlightOrder is called.
export function registerFlight(key, record) {
  FLIGHTS_RAW[key] = record;
  if (!FLIGHTS_ORDER.includes(key)) FLIGHTS_ORDER.push(key);
  _parts[key] = new Set();
  _changed(key);
}

// Replace the listing order (e.g. manifest order, if flights were
// registered out of order). Keys not registered are dropped.
export function setFlightOrder(keys) {
  const next = keys.filter((k) => k in FLIGHTS_RAW);
  FLIGHTS_ORDER.length = 0;
  FLIGHTS_ORDER.push(...next);
  clearCaches();
}

export function mergeFlightPart(key, partName, data) {
  const raw = FLIGHTS_RAW[key];
  if (!raw) throw new Error(`registry: mergeFlightPart on unknown flight "${key}"`);
  if (data) Object.assign(raw, data);
  _parts[key].add(partName);
  _changed(key);
}

export function getRaw(key) { return FLIGHTS_RAW[key]; }
export function hasFlight(key) { return key in FLIGHTS_RAW; }

// Manifest order. The returned array is the live list: don't mutate it.
export function listFlights() { return FLIGHTS_ORDER; }

// A full v1 record (no `files`): every part is present.
export function isFullRecord(key) {
  const raw = FLIGHTS_RAW[key];
  return !!raw && !raw.files;
}

// True when nothing of `part` is missing: it was merged, the record is a
// full v1 record, or the index says the flight has no such file.
// 'sys:<Primary>' is satisfied by the loader's single 'sys' merge too.
export function hasPart(key, part) {
  const raw = FLIGHTS_RAW[key];
  if (!raw) return false;
  if (!raw.files) return true;
  const got = _parts[key];
  if (got.has(part)) return true;
  const f = raw.files;
  if (part === 'path') return !f.path;
  if (part === 'info') return !f.info;
  if (part === 'helio') return !f.helio;
  if (part === 'prov') return !f.prov; // schema-2 provenance (data/README.md)
  if (part === 'sys') return !f.sys || !Object.values(f.sys).some((s) => s.legs);
  if (part.startsWith('sys:')) {
    const p = part.slice(4);
    return got.has('sys') || !(f.sys && f.sys[p] && f.sys[p].legs);
  }
  if (part.startsWith('orbit:')) {
    const p = part.slice(6).split(':')[0];
    return !(f.sys && f.sys[p] && f.sys[p].orbit);
  }
  return false;
}

// Increments on every registerFlight / mergeFlightPart of that flight.
export function getVersion(key) { return _versions[key] || 0; }

// fn(key) after any change to a flight (key undefined: everything changed).
export function onFlightChange(fn) { _listeners.push(fn); }

// A module-level memo object. scope 'flight': keyed by flight key, or by
// "<flightKey>:<suffix>" (getSolvedLeg's style); 'all': depends on several
// flights at once (per-primary tours, orbiter lists), cleared on any change.
export function registerCache(obj, scope = 'flight') {
  _caches.push({ obj, scope });
  return obj;
}

// Clear memo caches: for one flight (and every 'all' cache), or everything.
export function clearCaches(key) {
  for (const { obj, scope } of _caches) {
    if (key === undefined || scope === 'all') {
      for (const k of Object.keys(obj)) delete obj[k];
    } else {
      delete obj[key];
      const prefix = key + ':';
      for (const k of Object.keys(obj)) if (k.startsWith(prefix)) delete obj[k];
    }
  }
  _listeners.forEach((fn) => fn(key));
}

// Drop every flight (tests, dev pages).
export function resetRegistry() {
  for (const k of Object.keys(FLIGHTS_RAW)) { delete FLIGHTS_RAW[k]; delete _parts[k]; }
  FLIGHTS_ORDER.length = 0;
  clearCaches();
}

function _changed(key) {
  _versions[key] = (_versions[key] || 0) + 1;
  clearCaches(key);
}
