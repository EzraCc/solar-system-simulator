// Test-only stand-in for v2/src/core/registry.js (same signatures), used by
// loader-test.html through an import map until the core port lands.
const flights = new Map();
export function registerFlight(key, record) { flights.set(key, { record: { ...record }, parts: new Set() }); }
export function mergeFlightPart(key, part, data) {
  const f = flights.get(key);
  Object.assign(f.record, data);
  f.parts.add(part);
}
export const hasPart = (key, part) => !!flights.get(key)?.parts.has(part);
export const getRaw = (key) => flights.get(key)?.record;
