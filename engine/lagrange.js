// lagrange.js -- Lagrange point positions.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 2053-2118.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { PLANET_META } from './bodies.js';

/* =========================================================================
   LAGRANGE POINT POSITIONS
   For any planet, the five Lagrange points co-rotate with the planet in
   the Sun-planet system.  L1 and L2 lie on the Sun-planet line at the
   Hill sphere radius from the planet; L4 and L5 lie at ±60° in the
   ecliptic plane at the same heliocentric distance as the planet.
   L3 (behind the Sun) is included for completeness but is not
   mission-relevant and is not currently rendered.

   Input:  planetPos — heliocentric ecliptic position vector [x,y,z] in AU
           hillRadiusAU — from PLANET_META[name].hillRadiusAU
   Output: { L1, L2, L4, L5 } — each a [x,y,z] AU position vector
========================================================================= */

export function getLagrangePositions(planetPos, hillRadiusAU) {
  const r = Math.sqrt(planetPos[0] * planetPos[0] +
                      planetPos[1] * planetPos[1] +
                      planetPos[2] * planetPos[2]);
  // Unit vector from Sun toward planet
  const ux = planetPos[0] / r;
  const uy = planetPos[1] / r;
  const uz = planetPos[2] / r;

  // L1: between Sun and planet, offset toward Sun from planet
  const L1 = [
    planetPos[0] - ux * hillRadiusAU,
    planetPos[1] - uy * hillRadiusAU,
    planetPos[2] - uz * hillRadiusAU
  ];

  // L2: beyond planet away from Sun
  const L2 = [
    planetPos[0] + ux * hillRadiusAU,
    planetPos[1] + uy * hillRadiusAU,
    planetPos[2] + uz * hillRadiusAU
  ];

  // L4: +60° rotation around ecliptic Z axis (leads planet in orbit)
  // L5: -60° rotation (trails planet)
  function rotateZ(pos, angleDeg) {
    const theta = angleDeg * Math.PI / 180;
    const c = Math.cos(theta), s = Math.sin(theta);
    return [
      pos[0] * c - pos[1] * s,
      pos[0] * s + pos[1] * c,
      pos[2]
    ];
  }
  const L4 = rotateZ(planetPos, +60);
  const L5 = rotateZ(planetPos, -60);

  return { L1, L2, L4, L5 };
}

// Lagrange position cache — keyed by "planetName:dayFloor" (1-day resolution
// is plenty; L-point positions change by < 1 AU/day even for fast planets).
const _lagrangeCache = {};
// v2 (PL1): emptied when planet positions change (setPlanetFixes).
export function clearLagrangeCache() { for (const k of Object.keys(_lagrangeCache)) delete _lagrangeCache[k]; }

export function getCachedLagrange(planetName, planetPos, daysSinceEpoch) {
  const key = planetName + ':' + Math.floor(daysSinceEpoch);
  if (!_lagrangeCache[key]) {
    const meta = PLANET_META[planetName];
    _lagrangeCache[key] = getLagrangePositions(planetPos, meta.hillRadiusAU);
  }
  return _lagrangeCache[key];
}
