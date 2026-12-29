// v2 app store: one plain object, shallow-merged updates, synchronous
// subscribers. Contract: docs/v2-port-plan.md section 5.1. Every module
// reads state through get() and changes it only through set(); nothing
// else holds UI state, so the router can mirror it in the URL.
import { daysSinceJ2000 } from '../../engine/index.js';

const state = {
  days: daysSinceJ2000(new Date()), // sim time, days since J2000 (UTC clock)
  playing: false,         // starts paused: loading has the phone to itself, and today's date stays put
  speed: 365.25 / 60,     // days per real second: 1 year per minute, v1's default
  selectedFlight: null,   // flight key
  lockedBody: null,       // body display name
  mode: 'explore',        // 'explore' | 'mission' | 'body' | 'lesson'
  viewer: 'full',         // 'full' | 'mini' | 'closed'
  sheet: 'peek',          // 'peek' | 'half' | 'full'
  tab: 'now',             // 'now' | 'missions' | 'bodies' | 'learn' | 'more'
  scope: 'solar',         // 'solar' | 'system:<Primary>' (P3) | 'helio' (later)
  chapter: null,          // index into the selected flight's chapters (P3), or null
  display: 'simple',      // HUD Display preset: 'simple' | 'explorer' | 'power' | 'custom'
  displayOpts: null,      // custom toggles when display === 'custom' ({key: bool}), else null
};

const subs = new Set();

export function get() { return state; }

// Applies a patch and notifies subscribers with the set of changed keys.
// No-op (no notification) when nothing actually changed.
export function set(patch) {
  const changed = new Set();
  for (const [k, v] of Object.entries(patch)) {
    if (!(k in state)) throw new Error(`state: unknown key ${k}`);
    if (state[k] !== v) { state[k] = v; changed.add(k); }
  }
  if (changed.size) for (const fn of subs) fn(state, changed);
  return changed;
}

export function subscribe(fn) { subs.add(fn); return () => subs.delete(fn); }
