// scopes.js -- the light part of the planet and heliosphere views: what the
// app needs to know about them before one is opened (names, starting zoom,
// default speeds). It loads at the start; the views' drawing code
// (system.js, helio.js) only when one is opened (solar.js wantView).
// Moved out of those files unchanged. Keep drawing code out of here.
import { systemMoons, OBSERVED_MOONS, SMALL_BODIES, SYSTEM_VIEW_PRIMARIES } from '../../../engine/index.js';

// Starting half-width of the view (km) where the outermost moon would make
// the planet a speck (Saturn's Iapetus, Neptune's Nereid at up to 9.6
// million km) or there are no moons at all.
// v2 (P3.1b): Earth 450,000 km: the Moon's orbit (apogee ~405,000 km) fills
// the view; Sun-Earth L1/L2 (~1.5 million km) are 3.3x further out, inside
// the view after two 2x zoom-outs (off-screen they get edge markers).
export const SYSTEM_DEFAULT_EXTENT_KM = { Mercury: 16000, Venus: 90000, Earth: 450000, Mars: 26000, Saturn: 1.45e6, Uranus: 650000, Neptune: 420000, Pluto: 60000 };
// Default playback speed (days per second) on entering each system.
// v2: exported for the shell (the clock is not render's); render doesn't use it.
export const SYSTEM_DEFAULT_SPEED = { Mercury: 0.0417, Venus: 0.25, Earth: 0.25, Mars: 0.0417, Jupiter: 0.25, Saturn: 0.25, Uranus: 0.25, Neptune: 0.25, Pluto: 0.0417 };

// v2: the primary's body name as the rest of v2 uses it (lockedBody, pick
// keys): Pluto is SMALL_BODIES.pluto.name in the solar view.
export function systemBodyKey(primary) {
  return primary === 'Pluto' ? SMALL_BODIES.pluto.name : primary;
}
// v2: 'system:Jupiter' -> 'Jupiter' (null for any other scope).
export function scopePrimary(scope) {
  const m = /^system:(.+)$/.exec(scope || '');
  return m && SYSTEM_VIEW_PRIMARIES.includes(m[1]) ? m[1] : null;
}

// v1 openSystemView: the starting zoom. v2: over the visible rectangle
// (insets), not the whole canvas.
export function defaultKmPerPx(primary, visW, visH) {
  const moons = systemMoons(primary);
  const outer = SYSTEM_DEFAULT_EXTENT_KM[primary] || moons.reduce((m, x) => Math.max(m, x.elements.aKm), 0) || 2e6;
  return (outer * 1.15) / (Math.min(visW, visH) / 2);
}

// The Sun-Earth points pick() and frameBody know, by engine body key.
export const EARTH_LPOINTS = { Earth_L1: 'L1', Earth_L2: 'L2' };

// v2: names of the bodies drawn in a system (frameBody decides by this).
export function systemBodyNames(primary) {
  return [primary, systemBodyKey(primary)].concat(systemMoons(primary).concat(OBSERVED_MOONS[primary] || []).map((m) => m.name))
    .concat(primary === 'Earth' ? Object.keys(EARTH_LPOINTS) : []); // v2 (P3.1b)
}

// v1 openHelioView: scale = 0.40 x the short side, panY -20.
export function defaultHelioScale(w, h) { return Math.min(w, h) * 0.40; }
