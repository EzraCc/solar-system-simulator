// bodies.js -- planet / moon / small-body tables, Moon state, GA flyby body lookups.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 73-146, 246-914, 1823-1843.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { GM_EARTH_KM3_S2, GM_JUPITER_KM3_S2, GM_MARS_KM3_S2, GM_MERCURY_KM3_S2, GM_NEPTUNE_KM3_S2, GM_SATURN_KM3_S2, GM_URANUS_KM3_S2, GM_VENUS_KM3_S2, SEC_PER_DAY, computeHillAU, computeSOIAU } from './constants.js';
import { computeSatelliteOffset, computeSatelliteOffsetAnalytic, computeStateVector } from './kepler.js';

// Mean orbital elements at J2000 epoch, plus centennial rates.
// a(AU), aDot(AU/Cy), e, eDot(/Cy), i(deg), iDot("/Cy),
// Om(deg), OmDot("/Cy), varpi(deg), varpiDot("/Cy), L(deg), LDot("/Cy)
export const PLANET_ELEMENTS = {
  Mercury: { a: 0.38709893, aDot: 0.00000066, e: 0.20563069, eDot: 0.00002527,
             i: 7.00487, iDot: -23.51, Om: 48.33167, OmDot: -446.30, varpi: 77.45645, varpiDot: 573.57,
             L: 252.25084, LDot: 538101628.29 },
  Venus:   { a: 0.72333199, aDot: 0.00000092, e: 0.00677323, eDot: -0.00004938,
             i: 3.39471, iDot: -2.86, Om: 76.68069, OmDot: -996.89, varpi: 131.53298, varpiDot: -108.80,
             L: 181.97973, LDot: 210664136.06 },
  Earth:   { a: 1.00000011, aDot: -0.00000005, e: 0.01671022, eDot: -0.00003804,
             i: 0.00005, iDot: -46.94, Om: -11.26064, OmDot: -18228.25, varpi: 102.94719, varpiDot: 1198.28,
             L: 100.46435, LDot: 129597740.63 },
  Mars:    { a: 1.52366231, aDot: -0.00007221, e: 0.09341233, eDot: 0.00011902,
             i: 1.85061, iDot: -25.47, Om: 49.57854, OmDot: -1020.19, varpi: 336.04084, varpiDot: 1560.78,
             L: 355.45332, LDot: 68905103.78 },
  Jupiter: { a: 5.20336301, aDot: 0.00060737, e: 0.04839266, eDot: -0.00012880,
             i: 1.30530, iDot: -4.15, Om: 100.55615, OmDot: 1217.17, varpi: 14.75385, varpiDot: 839.93,
             L: 34.40438, LDot: 10925078.35 },
  Saturn:  { a: 9.53707032, aDot: -0.00301530, e: 0.05415060, eDot: -0.00036762,
             i: 2.48446, iDot: 6.11, Om: 113.71504, OmDot: -1591.05, varpi: 92.43194, varpiDot: -1948.89,
             L: 49.94432, LDot: 4401052.95 },
  Uranus:  { a: 19.19126393, aDot: 0.00152025, e: 0.04716771, eDot: -0.00019150,
             i: 0.76986, iDot: -2.09, Om: 74.22988, OmDot: -1681.40, varpi: 170.96424, varpiDot: 1312.56,
             L: 313.23218, LDot: 1542547.79 },
  Neptune: { a: 30.06896348, aDot: -0.00125196, e: 0.00858587, eDot: 0.00002510,
             i: 1.76917, iDot: -3.64, Om: 131.72169, OmDot: -151.25, varpi: 44.97135, varpiDot: -844.43,
             L: 304.88003, LDot: 786449.21 }
};

// Visual / identity data, plus gravitational physics fields.
// soiRadiusAU:  Sphere of Influence radius — patched-conic domain boundary.
// hillRadiusAU: Hill sphere radius — also the L1/L2 offset from the planet.
// gmKm3S2:      Planet GM in km³/s², needed by the hyperbolic flyby solver.
// Semi-major axes used here are the J2000 epoch values from PLANET_ELEMENTS.
export const PLANET_META = {
  Mercury: { color: "#b3a39a", radiusKm:  2439.7, gmKm3S2: GM_MERCURY_KM3_S2, soiRadiusAU: computeSOIAU( 0.38709893, GM_MERCURY_KM3_S2), hillRadiusAU: computeHillAU( 0.38709893, GM_MERCURY_KM3_S2) },
  Venus:   { color: "#e8cfa0", radiusKm:  6051.8, gmKm3S2: GM_VENUS_KM3_S2,   soiRadiusAU: computeSOIAU( 0.72333199, GM_VENUS_KM3_S2),   hillRadiusAU: computeHillAU( 0.72333199, GM_VENUS_KM3_S2)   },
  Earth:   { color: "#5ab0ff", radiusKm:  6371.0, gmKm3S2: GM_EARTH_KM3_S2,   soiRadiusAU: computeSOIAU( 1.00000011, GM_EARTH_KM3_S2),   hillRadiusAU: computeHillAU( 1.00000011, GM_EARTH_KM3_S2)   },
  Mars:    { color: "#d9694f", radiusKm:  3389.5, gmKm3S2: GM_MARS_KM3_S2,    soiRadiusAU: computeSOIAU( 1.52366231, GM_MARS_KM3_S2),    hillRadiusAU: computeHillAU( 1.52366231, GM_MARS_KM3_S2)    },
  Jupiter: { color: "#d9b38c", radiusKm: 69911,   gmKm3S2: GM_JUPITER_KM3_S2, soiRadiusAU: computeSOIAU( 5.20336301, GM_JUPITER_KM3_S2), hillRadiusAU: computeHillAU( 5.20336301, GM_JUPITER_KM3_S2) },
  Saturn:  { color: "#e8d6a3", radiusKm: 58232,   gmKm3S2: GM_SATURN_KM3_S2,  soiRadiusAU: computeSOIAU( 9.53707032, GM_SATURN_KM3_S2),  hillRadiusAU: computeHillAU( 9.53707032, GM_SATURN_KM3_S2)  },
  Uranus:  { color: "#9fd6e0", radiusKm: 25362,   gmKm3S2: GM_URANUS_KM3_S2,  soiRadiusAU: computeSOIAU(19.19126393, GM_URANUS_KM3_S2),  hillRadiusAU: computeHillAU(19.19126393, GM_URANUS_KM3_S2)  },
  Neptune: { color: "#5d7fde", radiusKm: 24622,   gmKm3S2: GM_NEPTUNE_KM3_S2, soiRadiusAU: computeSOIAU(30.06896348, GM_NEPTUNE_KM3_S2), hillRadiusAU: computeHillAU(30.06896348, GM_NEPTUNE_KM3_S2) }
};
export const SUN_RADIUS_KM = 695700;
export const SUN_COLOR = "#ffd27a";

// Unit vector, in this app's own heliocentric ecliptic J2000 frame, for
// the real direction the solar system orbits the Milky Way's center at
// (~220 km/s) -- shown as a static reference arrow from Sol, see
// drawSolOverlay. This is NOT derived from the simulator's own physics:
// Sol sits fixed at the origin with zero velocity here (a heliocentric
// model has nothing else to define "the Sun's motion" against), so this
// is external astronomical data, not a computed quantity.
//
// Derivation: the direction of the Sun's galactic orbital motion is, by
// the definition of the IAU 1958 galactic coordinate system, galactic
// longitude l=90 deg, latitude b=0 deg (perpendicular to the direction
// of the galactic center at l=0, in the galactic plane, in the sense of
// rotation). Converted galactic -> equatorial J2000 using the standard
// IAU reference constants (north galactic pole RA 192.85948 deg / Dec
// 27.12825 deg, galactic longitude of the north celestial pole
// 122.93192 deg), giving RA ~21h12m, Dec ~+48.3 deg -- near the star
// Deneb in Cygnus, matching the commonly-cited description of this
// direction. Then rotated equatorial -> ecliptic J2000 by the mean
// obliquity (23.4392911 deg). Ecliptic latitude comes out to ~+59.6
// deg -- a useful sanity check on its own, since it confirms the well
// known fact that the galactic plane is inclined roughly 60 deg to the
// ecliptic (a direction lying IN the galactic plane should sit at high
// ecliptic latitude, and does).
export const GALACTIC_MOTION_DIR_ECLIPTIC = [0.4941094278755832, -0.11099073358466072, 0.8622858750685893];

export const PLANET_ORDER = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"];

/* =========================================================================
   EARTH'S MOON
   Unlike the planets, the Moon orbits Earth, not Sol — so it needs its
   own primary (Earth's GM, not the Sun's) and its own propagation
   function. Its position in the scene is EarthPosition + thisOffset,
   not a standalone heliocentric position.
   A second, important difference from the planets: the Moon's orbital
   plane precesses fast enough to matter on human timescales (the
   planets' precession is a slow centennial-rate correction; the Moon's
   ascending node completes a full backward revolution every 18.61
   years, and its perigee a full forward revolution every
   8.85 years (6.0 years for the argument of perigee, which is counted
   from the moving node) — both driven mainly by the Sun's perturbation). These are
   modeled directly as linear-in-time terms rather than ignored, since
   over the simulator's typical explored timescale (years to decades)
   this precession is visually significant, unlike the planets' case.
   Geocentric, ecliptic-of-J2000 elements (low-precision lunar theory,
   Meeus-derived reference values at the J2000 epoch).
========================================================================= */

// GM_EARTH_KM3_S2 declared above (consolidated planet GM block).
export const GM_MOON_KM3_S2 = 4902.800118; // Moon's own GM -- non-negligible relative to Earth's (~1.2% of Earth's mass), so Kepler's third law for the Earth-Moon pair uses their combined GM, not Earth's alone
export const GM_EARTH_MOON_KM3_DAY2 = (GM_EARTH_KM3_S2 + GM_MOON_KM3_S2) * SEC_PER_DAY * SEC_PER_DAY; // used for the orbital-period readout in the locked panel (Kepler's third law)
// Note: the Moon's own position propagation below uses its empirically
// known mean motions directly (the anomalistic month for the mean
// anomaly, with the node and perigee precessing; together they give the
// sidereal month in mean longitude) rather than deriving mean motion
// from GM -- real lunar motion is heavily perturbed by the Sun in ways a
// clean two-body GM value can't capture.

export const MOON_ELEMENTS = {
  // Mean elements and rates from Meeus, Astronomical Algorithms (2nd ed.,
  // 1998) ch. 47, eqs. 47.1-47.5 and 47.7 (after Chapront-Touze &
  // Chapront's ELP-2000/82 mean arguments, as also given by Simon et
  // al. 1994, A&A 282, 663): L' (mean longitude), M' (mean anomaly),
  // Omega (node) and L'-M' (longitude of perigee) at J2000 with their
  // linear rates. Meeus' longitudes are from the mean equinox of date,
  // so the general precession (5028.796"/cy, IAU 2006) is taken off the
  // node and perigee rates to get the fixed ecliptic-J2000 frame. Epoch
  // angles are moved from TT to the engine's UTC clock (TT-UTC = 64.184 s
  // at J2000). Before 2026-12-12 the mean anomaly advanced at the
  // sidereal rate, omega at the 8.85-yr longitude-of-perigee rate and the
  // epoch values were Schlyter's (epoch 1999-12-31 0h TT, 1.5 d before
  // J2000), so the Moon drifted ~0.06 deg/day away from 2000 (up to
  // ~810,000 km wrong). What is left is the solar perturbations a
  // Keplerian ellipse can't hold (evection, variation, annual
  // equation; tens of thousands of km): see docs/CREDITS.md.
  aKm: 384399,
  e: 0.0549,
  iDeg: 5.145,                          // inclination to the ecliptic (not Earth's equator)
  periodSiderealDays: 27.321662,        // mean longitude L' (fixed frame): 481266.484 deg/cy; for readouts and orbit drawing
  periodAnomalisticDays: 27.55454989,   // mean anomaly M': 477198.8675 deg/cy (perigee to perigee); drives the position
  nodalPeriodDays: 6793.4769,           // node regresses 1935.533 deg/cy in ecliptic J2000 (18.60 yr; 18.61 yr from the equinox of date)
  apsidalPeriodDays: 2190.3501,         // argument of perigee (from the moving node) advances 6003.150 deg/cy (5.997 yr); the longitude of perigee, node + omega, takes 8.85 yr
  OmDeg0: 125.0445086,                  // longitude of ascending node at J2000 (UTC)
  wDeg0: 318.3086255,                   // argument of perigee at J2000 (UTC)
  M0Deg: 134.9731020                    // mean anomaly at J2000 (UTC)
};
export const MOON_META = { color: "#c9c9c9", radiusKm: 1737.4, gmKm3S2: GM_MOON_KM3_S2 };

// Standalone (not frame-loop-scoped) Moon state, for use anywhere a leg
// needs the Moon's position/velocity at an arbitrary date -- Lambert-leg
// endpoints and gravity-assist flybys, the same way computeStateVector
// serves the Sun-orbiting planets. Mirrors the frame loop's own
// buildSatelliteAbs(MOON_ELEMENTS, earthState, ...) composition (Earth's
// heliocentric state + the Moon's Earth-relative offset) but callable at
// any t, not just "now". computeSatelliteOffset and computeStateVector
// are both plain functions of (elements, t) with no closure state, so
// this is safe to call from getBodyPositionAtDays/getGAChain even though
// it's declared far above them in the file (function declarations hoist).
export function computeMoonStateAtDays(t) {
  const earthState = computeStateVector(PLANET_ELEMENTS.Earth, t);
  // The Moon's model, never its fixes (moonfixes.js): flight legs must not
  // change when the Earth view loads the Moon's chunks.
  const sat = computeSatelliteOffsetAnalytic(MOON_ELEMENTS, t);
  return {
    pos: [earthState.pos[0] + sat.posAU[0], earthState.pos[1] + sat.posAU[1], earthState.pos[2] + sat.posAU[2]],
    vel: [earthState.vel[0] + sat.velAU[0], earthState.vel[1] + sat.velAU[1], earthState.vel[2] + sat.velAU[2]],
  };
}

// Resolve a gravity-assist leg's flyby body to { pos, vel } / { radiusKm,
// gmKm3S2 } -- almost always a Sun-orbiting planet (PLANET_ELEMENTS/
// PLANET_META), but the Moon is a real, physically legitimate flyby body
// too (Nozomi's actual 1998 departure used two lunar swingbys before its
// Earth departure burn) even though it orbits Earth, not the Sun, so it
// needs its own state/meta path rather than PLANET_ELEMENTS/PLANET_META
// lookups that would silently return undefined for it.
export function getGAFlybyState(bodyKey, t) {
  if (bodyKey === 'Moon') return computeMoonStateAtDays(t);
  return computeStateVector(PLANET_ELEMENTS[bodyKey], t);
}
export function getGAFlybyMeta(bodyKey) {
  if (bodyKey === 'Moon') return { radiusKm: MOON_META.radiusKm, gmKm3S2: MOON_META.gmKm3S2 };
  return PLANET_META[bodyKey];
}

/* =========================================================================
   MARS'S MOONS: PHOBOS AND DEIMOS
   Mercury and Venus have no natural satellites (confirmed: MESSENGER's
   dedicated search around Mercury found none; Venus has only a
   quasi-satellite, which orbits the Sun on a resonant path rather than
   actually orbiting Venus, so it isn't a moon and isn't modeled here).
   Both Martian moons orbit almost exactly in Mars's equatorial plane
   (inclination to that plane is ~1 degree or less for each), not the
   ecliptic -- unlike the Moon, whose orbit happens to sit close to the
   ecliptic already. Their elements are therefore measured from the plane
   each precesses about, at or near Mars's equator (refPoleRaDec), fitted
   to JPL Horizons; see the note above PHOBOS_ELEMENTS.
   Both moons have negligible mass relative to Mars, so (unlike the
   Earth-Moon pair) no combined-GM correction is needed for their period.
========================================================================= */

// GM_MARS_KM3_S2 declared above (consolidated planet GM block).
export const GM_MARS_KM3_DAY2 = GM_MARS_KM3_S2 * SEC_PER_DAY * SEC_PER_DAY;

// Phobos and Deimos: fitted 2026-12-31 (engine 0.42.2) to JPL Horizons over 2001-2027 (tools/fit_moon_elements.py
// --pole --held; the commands are in it), each from the plane its orbit precesses about, where the precession is linear
// (refPoleRaDec is that plane's pole): Phobos from Mars's equator (the pole of BODY_ROTATION.Mars, axes.js), its node
// going round in ~826 d and its perigee in ~413 d; Deimos, farther out and pulled more by the Sun, from a plane 0.9 deg
// off the equator, in ~55 yr. That pole was fitted with the orbit; JPL's own is 316.6, 53.5
// (https://ssd.jpl.nasa.gov/sats/elem/). Max error 2001-2027: Phobos 26 km, Deimos 86 km. They were 277 and 286 about
// a Mars pole 1.6 deg wrong. The moon fixes (data/bodies/moon_fixes.json) are corrections to exactly these elements.
export const PHOBOS_ELEMENTS = {
  aKm: 9374.9, e: 0.015114, iDeg: 1.07456, OmDeg0: 128.31574, wDeg0: 216.34986, M0Deg: 190.314,
  periodSiderealDays: 0.3190330722, refPoleRaDec: [317.68143, 52.88650],
  nodalPeriodDays: 826.09, apsidalPeriodDays: 413.32,
};
export const PHOBOS_META = { color: "#9c8b7a", radiusKm: 11.08 };

export const DEIMOS_ELEMENTS = {
  aKm: 23457.5, e: 0.000239, iDeg: 1.80351, OmDeg0: 12.83327, wDeg0: 191.44332, M0Deg: 13.87354,
  periodSiderealDays: 1.2625269485, refPoleRaDec: [316.6442, 53.5324],
  nodalPeriodDays: 19974.65, apsidalPeriodDays: 9601.76,
};
export const DEIMOS_META = { color: "#8a7d70", radiusKm: 6.27 };
// GM constants for outer planets in km³/day² — needed for the orbital-period
// readout in the locked panel (Kepler's third law, same role as GM_MARS_KM3_DAY2).
export const GM_JUPITER_KM3_DAY2 = GM_JUPITER_KM3_S2 * SEC_PER_DAY * SEC_PER_DAY;
export const GM_SATURN_KM3_DAY2  = GM_SATURN_KM3_S2  * SEC_PER_DAY * SEC_PER_DAY;
export const GM_URANUS_KM3_DAY2  = GM_URANUS_KM3_S2  * SEC_PER_DAY * SEC_PER_DAY;
export const GM_NEPTUNE_KM3_DAY2 = GM_NEPTUNE_KM3_S2 * SEC_PER_DAY * SEC_PER_DAY;
export const OUTER_PLANET_GM_DAY2 = {
  Jupiter: GM_JUPITER_KM3_DAY2,
  Saturn:  GM_SATURN_KM3_DAY2,
  Uranus:  GM_URANUS_KM3_DAY2,
  Neptune: GM_NEPTUNE_KM3_DAY2,
};

// Outer moons with diameter >= 450 km, plus every body a mission in the
// catalog interacted with (flyby, orbit, landing, impact, gravity assist,
// or observed as a target), whatever its size: e.g. Nereid, which Voyager 2
// imaged (rule: docs/satellite-addition-spec.md section 0).  Orbital elements in ecliptic J2000
// frame.  For moons orbiting close to their planet's equatorial plane, the
// ecliptic inclination is approximately the planet's axial tilt:
//   Jupiter  3.1°,  Saturn 26.7°,  Uranus 97.8°,  Neptune 28.3°.
// Triton: i=130.8° in ecliptic frame (not 157° equatorial -- spec §7).
// Galilean moons (Io/Europa/Ganymede/Callisto): least-squares fits to JPL
// Horizons over 1990-2040 by tools/fit_moon_elements.py (2026-11-17), in
// exactly this model (incl. nodal/apsidal precession; the fitted apsidal
// rate also absorbs the Laplace-resonance libration of the mean longitude).
// Previously hand-entered phases had the moons 50-160 deg out of place.
// M0 shifted 2026-11-19 from Horizons' TDB to the app's UTC clock (~67 s).
// Saturn's moons are fitted too (see their note). KNOWN LIMITATION for the
// Uranian and Neptunian moons below: OmDeg0, wDeg0, M0Deg are approximate,
// not from JPL Horizons, and will drift from reality (spec §2.4).
// Uranian moons share Om ≈ 167° (Uranus ascending node on the ecliptic).
export const OUTER_MOONS = {
  Jupiter: [
    { name: 'Io',       elements: { aKm: 421763.3,  e: 0.000124, iDeg: 2.21417, OmDeg0: 337.81014, wDeg0: 316.52992, M0Deg:  83.99073, periodSiderealDays:  1.76922367, nodalPeriodDays: 760643209.27, apsidalPeriodDays:  36429.05 }, meta: { color: '#d4a84b', radiusKm: 1821.6 } },
    { name: 'Europa',   elements: { aKm: 670987.9,  e: 0.000367, iDeg: 2.15628, OmDeg0: 335.34587, wDeg0: 281.88809, M0Deg: 315.58638, periodSiderealDays:  3.55126861, nodalPeriodDays: -827018.75,   apsidalPeriodDays: 174443.05 }, meta: { color: '#c8b89a', radiusKm: 1560.8 } },
    { name: 'Ganymede', elements: { aKm: 1070430.0, e: 0.001785, iDeg: 2.27434, OmDeg0: 343.02716, wDeg0: 300.04769, M0Deg: 296.98292, periodSiderealDays:  7.15538466, nodalPeriodDays: 813207.89,    apsidalPeriodDays:  57241.35 }, meta: { color: '#9b8e7e', radiusKm: 2634.1 } },
    { name: 'Callisto', elements: { aKm: 1882744.4, e: 0.007309, iDeg: 1.98088, OmDeg0: 337.89941, wDeg0:  15.01498, M0Deg:  86.30413, periodSiderealDays: 16.69041380, nodalPeriodDays: 3256855.11,   apsidalPeriodDays: 187952.68 }, meta: { color: '#6b5f52', radiusKm: 2410.3 } },
  ],
  Saturn: [
    // Fitted 2026-11-19 to JPL Horizons over 2000-2020 (tools/fit_moon_elements.py),
    // M0 shifted from Horizons' TDB to the app's UTC clock (TT-UTC ~67 s).
    // Enceladus-Rhea in Saturn's equatorial frame (refPoleRaDec), where their
    // precession is linear; Titan and Iapetus in the ecliptic frame. Max error:
    // Enceladus 3,900 km and Tethys 6,000 km (resonance librations with Dione
    // and Mimas a smooth model can't follow), Dione 2,200, Rhea 420, Titan 730,
    // Iapetus 8,200 km.
    { name: 'Enceladus', elements: { aKm: 238028.6, e: 0.000245, iDeg: 0.00171, OmDeg0: 145.77506, wDeg0: 72.43854, M0Deg: 284.40819, periodSiderealDays: 1.37031878, refPoleRaDec: [40.589, 83.537], nodalPeriodDays: -33776.4, apsidalPeriodDays: 41822.78 }, meta: { color: '#eaeaea', radiusKm:  252.1 } },
    { name: 'Tethys',    elements: { aKm: 294645.8, e: 0.000024, iDeg: 0.08291, OmDeg0: 126.93386, wDeg0: 16.84476, M0Deg: 3.46544, periodSiderealDays: 1.88790254, refPoleRaDec: [40.589, 83.537], nodalPeriodDays: -16643.27, apsidalPeriodDays: -32547.77 }, meta: { color: '#d4d0c8', radiusKm:  536.3 } },
    { name: 'Dione',     elements: { aKm: 377418.1, e: 0.000415, iDeg: 0.01117, OmDeg0: 212.83931, wDeg0: 23.61906, M0Deg: 260.58262, periodSiderealDays: 2.73722404, refPoleRaDec: [40.589, 83.537], nodalPeriodDays: 32061.41, apsidalPeriodDays: 13817.32 }, meta: { color: '#c8c4b8', radiusKm:  561.7 } },
    { name: 'Rhea',      elements: { aKm: 527067.6, e: 0.000915, iDeg: 0.35049, OmDeg0: 303.77603, wDeg0: 230.36129, M0Deg: 198.13923, periodSiderealDays: 4.51748491, refPoleRaDec: [40.589, 83.537], nodalPeriodDays: 14065.18, apsidalPeriodDays: 14240.69 }, meta: { color: '#c0bcb0', radiusKm:  764.3 } },
    { name: 'Titan',     elements: { aKm: 1221864.1, e: 0.028691, iDeg: 27.71182, OmDeg0: 169.20237, wDeg0: 164.30243, M0Deg: 163.59768, periodSiderealDays: 15.94645249, nodalPeriodDays: 22978678.17, apsidalPeriodDays: 250842.8 }, meta: { color: '#c8a055', radiusKm: 2574.7 } },
    { name: 'Iapetus',   elements: { aKm: 3560829.4, e: 0.028325, iDeg: 17.16748, OmDeg0: 139.59149, wDeg0: 229.0266, M0Deg: 208.74963, periodSiderealDays: 79.336264, nodalPeriodDays: 3687283.27, apsidalPeriodDays: 916650.96 }, meta: { color: '#a09080', radiusKm:  735.6 } },
  ],
  Uranus: [
    // Fitted 2026-11-27 to JPL Horizons (tools/fit_moon_elements.py) in the
    // frame of Uranus's spin pole (RA 77.311, Dec +15.175: the IAU north pole
    // RA 257.311, Dec -15.175 reversed, since Uranus spins retrograde; with
    // the IAU pole the orbits sit at i~180 deg, where node and periapsis are
    // undefined). Ariel-Oberon over 1980-2030: max error 572 km (Umbriel) to
    // 1,960 km (Oberon); at the Voyager 2 encounter (1986-01-20..28) 377-1,398 km.
    // Miranda wobbles by a few thousand km (resonance terms a mean-element fit
    // can't follow), so it is fitted over 1985-1987 for the encounter: 174 km
    // on 1986-01-20..28 (Voyager 2 passed 29,000 km from it), drifting to
    // ~13,000 km by 2030. A 1980-2030 fit would be 3,200 km off at the encounter.
    { name: 'Miranda', elements: { aKm: 129848.0, e: 0.001483, iDeg: 4.42855, OmDeg0: 95.90765, wDeg0: 133.67234, M0Deg: 91.90527, periodSiderealDays: 1.41376261, refPoleRaDec: [77.311, 15.175], nodalPeriodDays: 6499.52, apsidalPeriodDays: 3388.72 }, meta: { color: '#b0a898', radiusKm: 235.8 } },
    { name: 'Ariel', elements: { aKm: 190927.7, e: 0.001204, iDeg: 0.00544, OmDeg0: 315.70943, wDeg0: 95.40063, M0Deg: 147.05382, periodSiderealDays: 2.52066919, refPoleRaDec: [77.311, 15.175], nodalPeriodDays: -21459.39, apsidalPeriodDays: -1050993.4 }, meta: { color: '#c0bcb0', radiusKm: 578.9 } },
    { name: 'Umbriel', elements: { aKm: 265981.0, e: 0.003813, iDeg: -0.06524, OmDeg0: 7.35501, wDeg0: 334.5663, M0Deg: 264.33421, periodSiderealDays: 4.14456849, refPoleRaDec: [77.311, 15.175], nodalPeriodDays: 36716.78, apsidalPeriodDays: 19991.6 }, meta: { color: '#706860', radiusKm: 584.7 } },
    { name: 'Titania', elements: { aKm: 436281.0, e: 0.001879, iDeg: 0.08724, OmDeg0: 346.45074, wDeg0: 234.28999, M0Deg: 55.79789, periodSiderealDays: 8.70663399, refPoleRaDec: [77.311, 15.175], nodalPeriodDays: 1461059.44, apsidalPeriodDays: 92813.38 }, meta: { color: '#a89888', radiusKm: 788.9 } },
    { name: 'Oberon', elements: { aKm: 583442.8, e: 0.0011, iDeg: 0.1851, OmDeg0: 35.44337, wDeg0: 142.76515, M0Deg: 169.31644, periodSiderealDays: 13.46357911, refPoleRaDec: [77.311, 15.175], nodalPeriodDays: 195945.52, apsidalPeriodDays: 143184.29 }, meta: { color: '#887870', radiusKm: 761.4 } },
  ],
  Neptune: [
    // Fitted 2026-11-27 to JPL Horizons over 1980-2030 (tools/fit_moon_elements.py).
    // Triton (retrograde) in the frame of Neptune's mean pole (IAU 2015,
    // RA 299.36, Dec 43.46): max error 62 km, 35 km at the Voyager 2
    // encounter (1989-08-22..28). Nereid (e = 0.75, solar-perturbed) in the
    // ecliptic frame: max 230,000 km on a 5.5-million-km orbit, 69,000 km at
    // the encounter (Voyager 2 imaged it from 4.7 million km).
    { name: 'Triton', elements: { aKm: 354759.1, e: 0.000127, iDeg: 156.82797, OmDeg0: 153.34319, wDeg0: 77.12008, M0Deg: 341.52042, periodSiderealDays: 5.87696122, refPoleRaDec: [299.36, 43.46], nodalPeriodDays: -250954.04, apsidalPeriodDays: 141273.97 }, meta: { color: '#b8c8c0', radiusKm: 1353.4 } },
    { name: 'Nereid', elements: { aKm: 5513771.4, e: 0.749314, iDeg: 5.05465, OmDeg0: 319.69089, wDeg0: 296.6721, M0Deg: 216.18219, periodSiderealDays: 360.11511201, nodalPeriodDays: 7756426.37, apsidalPeriodDays: 9760580.74 }, meta: { color: '#9a948c', radiusKm: 170 } },
  ],
};

/* =========================================================================
   ASTEROIDS & COMETS
   Real heliocentric osculating elements from JPL's Small-Body Database
   (ssd-api.jpl.nasa.gov/sbdb.api), one well-determined epoch per body --
   NOT the planets' centennial-mean-element-plus-rates convention, since
   these don't have (or need) a multi-century secular fit; a single
   recent epoch propagated forward/backward a few years with plain
   two-body Kepler is accurate enough for this simulator's purposes,
   the same reasoning applied to flight-leg elements. Angles in degrees
   here (as JPL publishes them); computeSmallBodyState converts.

   Deliberately small starter set: real, well-known mission targets
   (comet 67P/Rosetta, Bennu/OSIRIS-REx, Ryugu/Hayabusa2, Didymos/
   DART+Hera, Itokawa/Hayabusa, Vesta+Ceres/Dawn, Tempel 1/Deep Impact,
   16 Psyche/Psyche) rather than an arbitrary population, so every entry
   has a real reason to exist. targetOfFlights lists FLIGHTS_RAW keys
   whose real destination is this body -- isSmallBodyVisible() uses it to
   widen a body's visibility window around its mission(s); Lucy's 7
   Trojan/main-belt targets are the obvious next addition but aren't in
   this starter set yet, so it isn't linked to anything here.
========================================================================= */
export const SMALL_BODIES = {
  '67P': {
    name: 'Churyumov–Gerasimenko (67P)', types: ['comet'],
    elements: { a: 3.462249489765068, e: 0.6409081306555051, iDeg: 7.040294906760007,
                OmDeg: 50.13557380441372, wDeg: 12.79824973415729, M0Deg: 8.859927418758764,
                epochDays: 5760.5 },
    // dimensionsKm: overall nucleus envelope (both lobes together) --
    // matches the figure already cited in this body's own "Why it
    // matters" text (data/bodies/info.json) rather than a different
    // real-but-narrower figure (e.g. just the large lobe's own
    // 4.1x3.3x1.8 km), so the two don't read as contradicting each
    // other within the same panel.
    meta: { color: '#9c8f7a', radiusKm: 1.7, dimensionsKm: [4.3, 4.1, 1.6], shapeNote: 'bilobed "rubber duck" nucleus' },
    targetOfFlights: ['rosetta'],
  },
  bennu: {
    name: 'Bennu (101955)', types: ['asteroid'],
    elements: { a: 1.126391025894812, e: 0.2037450762416414, iDeg: 6.03494377024794,
                OmDeg: 2.06086619569642, wDeg: 66.22306084084298, M0Deg: 101.703952002457,
                epochDays: 4017.5 },
    // dimensionsKm: OSIRIS-REx-measured equatorial long/intermediate
    // axes (565/535 m) and polar diameter (508 m) -- Lauretta et al. 2019.
    meta: { color: '#4a4640', radiusKm: 0.24222, dimensionsKm: [0.565, 0.535, 0.508], shapeNote: 'spinning-top shape' },
    targetOfFlights: ['osiris_rex'],
  },
  // OSIRIS-APEX's target. JPL SBDB solution of 2024-06-25, epoch 2026-06-09: the orbit before the pass of Earth on
  // 2029-04-13 (38,011 km from the centre), which changes it. The fixes carry it through the pass (small_body_fixes.json).
  // radiusKm: diameter 0.34 km (Brozovic et al. 2018).
  apophis: {
    name: 'Apophis (99942)', types: ['asteroid'],
    elements: { a: 0.9223592206975018, e: 0.1911492279663492, iDeg: 3.340996879880978,
                OmDeg: 203.8936514240762, wDeg: 126.6795706895841, M0Deg: 175.3304026592739,
                epochDays: 9655.5 },
    meta: { color: '#9a8468', radiusKm: 0.17 },
    targetOfFlights: ['osiris_rex'],
  },
  ryugu: {
    name: 'Ryugu (162173)', types: ['asteroid'],
    elements: { a: 1.190918932477906, e: 0.1910730049967184, iDeg: 5.866442495106322,
                OmDeg: 251.2897124408818, wDeg: 211.6089939475371, M0Deg: 62.34067433781601,
                epochDays: 9655.5 },
    // dimensionsKm: Hayabusa2-measured equatorial diameter (1004 m,
    // roughly axisymmetric) and polar diameter (875 m) -- Watanabe et
    // al. 2019. Equatorial listed twice since it's a near-circular
    // cross-section, not a distinct long/intermediate pair like Bennu's.
    meta: { color: '#5c5650', radiusKm: 0.448, dimensionsKm: [1.004, 1.004, 0.875], shapeNote: 'spinning-top shape' },
    targetOfFlights: ['hayabusa2'],
  },
  // Flown past by Hayabusa2 on 2026-07-05, 744 m from the centre (JAXA, 2026-07-30). JPL SBDB solution 322, epoch 2026-06-09.
  // dimensionsKm: 840 m long and 340 m wide (JST Science Japan, 2026-09-11); radiusKm: a sphere of that volume.
  torifune: {
    name: 'Torifune (98943)', types: ['asteroid'],
    elements: { a: 1.03218079466168, e: 0.2191666914570141, iDeg: 4.808321173612089,
                OmDeg: 75.35576942440626, wDeg: 179.4132967801467, M0Deg: 328.7043276576105,
                epochDays: 9655.5 },
    meta: { color: '#a08c74', radiusKm: 0.23, dimensionsKm: [0.84, 0.34, 0.34], shapeNote: 'snowman shape, two lobes with a narrow waist' },
    targetOfFlights: ['hayabusa2'],
  },
  didymos: {
    name: 'Didymos (65803)', types: ['asteroid'],
    elements: { a: 1.642709608529702, e: 0.3831233242624545, iDeg: 3.413876519313629,
                OmDeg: 72.9858236207145, wDeg: 319.5807001349104, M0Deg: 260.8612886320632,
                epochDays: 9655.5 },
    // No dimensionsKm -- Didymos itself (unlike its moonlet Dimorphos,
    // modeled as a real satellite below near CHARON_ELEMENTS) is close
    // enough to round that radiusKm's implied ~780 m diameter already
    // matches the real measured value.
    meta: { color: '#a89a82', radiusKm: 0.39 },
    targetOfFlights: ['dart', 'hera'],
  },
  itokawa: {
    name: 'Itokawa (25143)', types: ['asteroid'],
    elements: { a: 1.324052284342771, e: 0.2801776414987972, iDeg: 1.620940810523569,
                OmDeg: 69.07449749929083, wDeg: 162.8409022415483, M0Deg: 170.653905937934,
                epochDays: 9655.5 },
    // dimensionsKm: Hayabusa-measured principal axes -- one of the most
    // dramatically non-spherical bodies in this list ("sea otter"
    // shape), definitely not well described by a single radius.
    meta: { color: '#8c7d68', radiusKm: 0.165, dimensionsKm: [0.535, 0.294, 0.209], shapeNote: 'elongated, irregular shape' },
    targetOfFlights: ['hayabusa'],
  },
  vesta: {
    name: 'Vesta (4)', types: ['asteroid'],
    elements: { a: 2.361365965127599, e: 0.09020374382834395, iDeg: 7.143925545058711,
                OmDeg: 103.701293265032, wDeg: 151.4686478221564, M0Deg: 81.19015607686903,
                epochDays: 9655.5 },
    meta: { color: '#b0a898', radiusKm: 261.4 },
    // gravity: pulls on a craft that names it in physical.smallBodies (coastlegs.js). Dawn's gravity solutions, JPL:
    // GM and pole dawn_vesta_grv221108_v1.tpc (NAIF), J2 from JGDWN_VES26J (PDS); docs/CREDITS.md.
    gravity: { gmKm3s2: 17.2882844, j2: 0.071061, radiusKm: 265, poleRaDecDeg: [309.06109533, 42.23238611] },
    targetOfFlights: ['dawn'],
  },
  ceres: {
    // IAU-recognized dwarf planet since 2006, in addition to being the
    // largest main-belt asteroid -- both classifications are real, hence
    // two tags rather than picking one (see SMALL_BODY_TYPE_BADGES).
    name: 'Ceres (1)', types: ['asteroid', 'dwarf_planet'],
    elements: { a: 2.765552595034094, e: 0.07969229514816586, iDeg: 10.58802780183462,
                OmDeg: 80.24862682043221, wDeg: 73.29421453021587, M0Deg: 274.4193463761342,
                epochDays: 9655.5 },
    meta: { color: '#8a8580', radiusKm: 469.7 },
    // as Vesta's: dawn_ceres_grv171219_v1.tpc, J2 from JGDWN_CER18D
    gravity: { gmKm3s2: 62.6290536056, j2: 0.02649974, radiusKm: 470, poleRaDecDeg: [291.42762555, 66.76033398] },
    targetOfFlights: ['dawn'],
  },
  tempel1: {
    name: 'Tempel 1 (9P)', types: ['comet'],
    // Elements for the 2005 apparition (JPL Horizons, DES=9P;CAP<2006,
    // osculating at 2005-07-04 TDB), not today's: Jupiter has shifted the
    // orbit since, and 2016 elements put the comet 0.5 AU from where Deep
    // Impact actually met it.
    elements: { a: 3.1215438305567256, e: 0.5174933097834304, iDeg: 10.53014632799368,
                OmDeg: 68.93812685849794, wDeg: 178.8379967334463, M0Deg: 359.7650911257398,
                epochDays: 2010.5 },
    // dimensionsKm: Deep Impact-era estimate of the elongated nucleus
    // (length x width) -- comet nuclei are routinely this irregular;
    // Tempel 1 has no well-published 3rd (short) axis, hence only 2
    // values here (formatBodySize handles either 2 or 3 entries).
    meta: { color: '#a8a098', radiusKm: 3.0, dimensionsKm: [7.6, 4.9], shapeNote: 'elongated nucleus' },
    targetOfFlights: ['deep_impact'],
  },
  // Halley's Comet: retrograde (i ~162 deg), 76-year orbit reaching past
  // Neptune. Elements are a JPL Horizons heliocentric state vector at
  // 1986-03-10 (the "Halley Armada" encounters, 6-14 March 1986) run
  // through the same state-vector-to-elements conversion as the Ulysses
  // comets below, so the 1985-86 apparition is reproduced closely;
  // planetary perturbations and outgassing make this two-body orbit drift
  // over decades, which doesn't matter for the missions it serves.
  halley: {
    name: 'Halley (1P)', types: ['comet'],
    elements: { a: 17.94105255688898, e: 0.9672759717738842, iDeg: 162.24219736667658,
                OmDeg: 58.86005633585703, wDeg: 111.86559580076681, M0Deg: 0.37017928207989387,
                epochDays: -5045.5 },
    // dimensionsKm: Giotto/Vega imaging -- a dark, peanut-shaped nucleus
    // about 15 x 8 x 8 km (Keller et al. 1986; Sagdeev et al. 1986).
    meta: { color: '#b8b4a8', radiusKm: 5.5, dimensionsKm: [15, 8, 8], shapeNote: 'peanut-shaped nucleus' },
    targetOfFlights: ['vega_1', 'vega_2', 'sakigake', 'giotto', 'suisei'],
  },
  // Giotto's second comet (1992). Horizons state vector at the encounter
  // date, 1992-07-10, converted the same way as Halley's.
  grigg_skjellerup: {
    name: 'Grigg–Skjellerup (26P)', types: ['comet'],
    elements: { a: 2.9633563747918275, e: 0.6643367486557651, iDeg: 21.098816181422134,
                OmDeg: 213.3403034652402, wDeg: 359.2648773160157, M0Deg: 357.65503144176296,
                epochDays: -2731.5 },
    // Nucleus never imaged (Giotto's camera was disabled at Halley);
    // ~2.6 km diameter is a ground-based estimate (Boehnhardt et al. 1999).
    meta: { color: '#a8a49a', radiusKm: 1.3 },
    targetOfFlights: ['giotto'],
  },
  // 21P/Giacobini–Zinner: ISEE-3/ICE made the first-ever comet flyby
  // through its tail on 1985-09-11. Elements are JPL Horizons osculating
  // elements for the 1985 apparition (epoch 1985-09-12 TDB, SAO/1985
  // solution with non-gravitational terms), not today's: a Jupiter-family
  // comet's orbit shifts from one return to the next.
  giacobini_zinner: {
    name: 'Giacobini–Zinner (21P)', types: ['comet'],
    elements: { a: 3.51562644238166, e: 0.707515, iDeg: 31.8726,
                OmDeg: 195.4089, wDeg: 172.4802, M0Deg: 1.015825570132613,
                epochDays: -5224.5 },
    // radiusKm: ~2 km nucleus diameter (Horizons RAD 1 km).
    meta: { color: '#a59a8c', radiusKm: 1.0, shapeNote: 'nucleus never imaged' },
    targetOfFlights: ['isee3'],
  },
  psyche: {
    name: 'Psyche (16)', types: ['asteroid'],
    elements: { a: 2.925720466462538, e: 0.1349324738201893, iDeg: 3.098749116151128,
                OmDeg: 149.9753859305033, wDeg: 230.0326782748359, M0Deg: 79.76939505329617,
                epochDays: 9655.5 },
    // dimensionsKm: telescopic/occultation-derived triaxial shape model
    // (Shepard et al. 2021) -- large enough to be interesting as a
    // target for its own Psyche mission (2029 arrival), but still
    // distinctly potato-shaped, not spherical.
    meta: { color: '#8f8f92', radiusKm: 111, dimensionsKm: [278, 238, 171], shapeNote: 'irregular, potato-shaped' },
    targetOfFlights: ['psyche'],
  },
  pluto: {
    name: 'Pluto and Charon', types: ['dwarf_planet'],
    elements: { a: 39.58862938517124, e: 0.2518378778576892, iDeg: 17.14771140999114,
                OmDeg: 110.2923840543057, wDeg: 113.7090015158565, M0Deg: 38.68366347318184,
                epochDays: 6043.5 },
    meta: { color: '#c8b8a0', radiusKm: 1188.3 },
    targetOfFlights: ['new_horizons'],
  },
  toutatis: {
    name: 'Toutatis (4179)', types: ['asteroid'],
    elements: { a: 2.543047155641573, e: 0.6246302247178447, iDeg: 0.4480836624628189,
                OmDeg: 125.3654799655549, wDeg: 277.8615384113277, M0Deg: 125.5161576467994,
                epochDays: 9655.5 },
    // dimensionsKm: Chang'e 2 flyby-confirmed contact-binary shape
    // (two fused lobes, max length x width) -- one of the most
    // dramatically elongated bodies in this list.
    meta: { color: '#8f7f6a', radiusKm: 2.7, dimensionsKm: [4.75, 2.4, 1.95], shapeNote: 'elongated contact binary' },
    targetOfFlights: ['chunge2_toutatis'],
  },
  kamooalewa: {
    name: 'Kamoʻoalewa (469219)', types: ['asteroid'],
    elements: { a: 1.000810460069075, e: 0.1022387734111659, iDeg: 7.802609738007058,
                OmDeg: 65.59324444474426, wDeg: 304.3632084517341, M0Deg: 243.3871507436424,
                epochDays: 9655.5 },
    meta: { color: '#9a8f80', radiusKm: 0.0286 },
    targetOfFlights: ['tianwen2'],
  },
  dinkinesh: {
    name: 'Dinkinesh (152830)', types: ['asteroid'],
    elements: { a: 2.191768748791583, e: 0.1126817135846694, iDeg: 2.093117265661373,
                OmDeg: 21.35270512523402, wDeg: 66.91637126596935, M0Deg: 29.60751779009531,
                epochDays: 9655.5 },
    meta: { color: '#9a8f80', radiusKm: 0.36 },
    targetOfFlights: ['lucy'],
  },
  donaldjohanson: {
    name: 'Donaldjohanson (52246)', types: ['asteroid'],
    elements: { a: 2.383835831129859, e: 0.1868593763038477, iDeg: 4.425205239728406,
                OmDeg: 262.7765342454273, wDeg: 212.8821499078564, M0Deg: 147.8525890028124,
                epochDays: 9655.5 },
    // dimensionsKm: Lucy flyby (2025-04-20) shape model -- two heavily
    // cratered lobes joined by a narrower neck, described by the
    // mission team as a "bowling pin" shape.
    meta: { color: '#8f8478', radiusKm: 1.95, dimensionsKm: [8.8, 4.4, 3.1], shapeNote: 'elongated contact binary' },
    targetOfFlights: ['lucy'],
  },
  // New Horizons' two small worlds. Elements: Horizons osculating, Sun-centred ecliptic J2000. 132524 APL (seen on
  // purpose in June 2006 to test tracking and the Ralph camera; about 2.5 km across, NSSDCA): solution JPL#71 at 2019-01-01. Arrokoth: the flight
  // project's own solution (target 2486958, NavSBE_2014MU69_od159) at the flyby date, the one the craft's track goes with.
  apl: {
    name: 'APL (132524)', types: ['asteroid'],
    elements: { a: 2.602784124074002, e: 0.2738957257231366, iDeg: 4.159181878125308,
                OmDeg: 51.69804900102501, wDeg: 261.9290489896048, M0Deg: 292.8707804762259,
                epochDays: 6939.5 },
    meta: { color: '#9c9184', radiusKm: 1.25 },
    targetOfFlights: ['new_horizons'],
  },
  // Size: Spencer et al. 2020 (Science 367, eaay3999): 36 x 20 x 10 km overall, volume 3,210 km^3 (a sphere of radius 9.15 km).
  arrokoth: {
    name: 'Arrokoth (486958)', types: ['kuiper_belt_object'],
    elements: { a: 44.55118545809349, e: 0.04096382439149875, iDeg: 2.451831723507933,
                OmDeg: 158.9767469009504, wDeg: 174.6572097769877, M0Deg: 315.8990121849569,
                epochDays: 6939.5 },
    meta: { color: '#a5583f', radiusKm: 9.15, dimensionsKm: [36, 20, 10], shapeNote: 'flattened contact binary' },
    targetOfFlights: ['new_horizons'],
  },
  // Worlds New Horizons watched from afar (tools and dates: docs/audits/new_horizons.md): shown only around the
  // sightings (data/bodies/small_body_fixes.json). Elements: Horizons osculating, Sun-centred ecliptic J2000. Sizes:
  // Verbiscer et al. 2022 (PSJ 3, 95); 2014 OE394 is the middle of its 304-486 km range. No radius: size not measured.
  eris: {
    name: 'Eris (136199)', types: ['dwarf_planet'],
    elements: { a: 67.86168129293968, e: 0.4360946541869022, iDeg: 44.04066006854323,
                OmDeg: 35.95024867576277, wDeg: 151.6453123350293, M0Deg: 205.970479109781,
                epochDays: 7451.5000 },
    meta: { color: '#d9d6cf', radiusKm: 1163 },
    targetOfFlights: ['new_horizons'],
  },
  makemake: {
    name: 'Makemake (136472)', types: ['dwarf_planet'],
    elements: { a: 45.74969409168979, e: 0.1540981170893108, iDeg: 28.99096657927305,
                OmDeg: 79.54260402483915, wDeg: 296.3441352986114, M0Deg: 159.8996970759216,
                epochDays: 6236.5000 },
    meta: { color: '#c49a7c', radiusKm: 713.5, dimensionsKm: [1434, 1420, 1420] },
    targetOfFlights: ['new_horizons'],
  },
  haumea: {
    name: 'Haumea (136108)', types: ['dwarf_planet'],
    elements: { a: 43.35114846704922, e: 0.1890362640354911, iDeg: 28.20032554756919,
                OmDeg: 121.9159031664368, wDeg: 239.1207683881939, M0Deg: 213.0103778908156,
                epochDays: 6237.5000 },
    meta: { color: '#cfd3d6', radiusKm: 780, dimensionsKm: [2100, 1680, 1074] },
    targetOfFlights: ['new_horizons'],
  },
  quaoar: {
    name: 'Quaoar (50000)', types: ['kuiper_belt_object'],
    elements: { a: 43.67224123801893, e: 0.03897171401831284, iDeg: 7.987769793904057,
                OmDeg: 188.8159555493249, wDeg: 146.6509310896537, M0Deg: 300.0562593861527,
                epochDays: 6944.5000 },
    meta: { color: '#a8755c', radiusKm: 543, dimensionsKm: [1138, 1036, 1036] },
    targetOfFlights: ['new_horizons'],
  },
  ixion: {
    name: 'Ixion (28978)', types: ['kuiper_belt_object'],
    elements: { a: 39.55180918553651, e: 0.2415655860628405, iDeg: 19.60748204793184,
                OmDeg: 71.01144764690046, wDeg: 299.4540736609526, M0Deg: 281.5482725620998,
                epochDays: 6038.5000 },
    meta: { color: '#8f6a58', radiusKm: 360, dimensionsKm: [757, 685, 685] },
    targetOfFlights: ['new_horizons'],
  },
  mani: {
    name: 'Mani (307261)', types: ['kuiper_belt_object'],
    elements: { a: 41.88844104473256, e: 0.1406205159233958, iDeg: 17.66744723751769,
                OmDeg: 215.9008443332223, wDeg: 214.5406732066974, M0Deg: 219.6598369447994,
                epochDays: 6512.5000 },
    meta: { color: '#94837a', radiusKm: 389, dimensionsKm: [808, 748, 748] },
    targetOfFlights: ['new_horizons'],
  },
  oe394: {
    name: '2014 OE394', types: ['kuiper_belt_object'],
    elements: { a: 46.65281460637704, e: 0.1206787192504921, iDeg: 3.918582517413627,
                OmDeg: 308.9345725288488, wDeg: 261.9903449935716, M0Deg: 69.99457180702021,
                epochDays: 6805.5000 },
    meta: { color: '#a3694f', radiusKm: 198 },
    targetOfFlights: ['new_horizons'],
  },
  arawn: {
    name: 'Arawn (15810)', types: ['kuiper_belt_object'],
    elements: { a: 39.38705013525792, e: 0.1188058606811298, iDeg: 3.808232067193235,
                OmDeg: 144.6826521225829, wDeg: 101.3431571230225, M0Deg: 29.95098339173825,
                epochDays: 5940.5000 },
    meta: { color: '#99735f' },
    targetOfFlights: ['new_horizons'],
  },
  lw31: {
    name: '2004 LW31', types: ['kuiper_belt_object'],
    elements: { a: 46.89435779445717, e: 0.08414974686919882, iDeg: 2.99854166418138,
                OmDeg: 125.4778615665013, wDeg: 226.3504172634493, M0Deg: 303.8827325052828,
                epochDays: 7184.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  hf103: {
    name: '2011 HF103', types: ['kuiper_belt_object'],
    elements: { a: 43.30215317306661, e: 0.05143234511621694, iDeg: 3.057997070551802,
                OmDeg: 152.3221994418996, wDeg: 44.09190180651805, M0Deg: 83.27802712211404,
                epochDays: 6872.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  hj103: {
    name: '2011 HJ103', types: ['kuiper_belt_object'],
    elements: { a: 46.77662361210578, e: 0.1576079224423842, iDeg: 5.34047607932099,
                OmDeg: 126.3411318125931, wDeg: 188.4799449265854, M0Deg: 338.9547785467346,
                epochDays: 6471.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  hk103: {
    name: '2011 HK103', types: ['kuiper_belt_object'],
    elements: { a: 53.62695439733019, e: 0.3130768699382209, iDeg: 6.412259635441209,
                OmDeg: 121.1122296289245, wDeg: 227.930512849069, M0Deg: 325.4615665900347,
                epochDays: 6802.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  hz102: {
    name: '2011 HZ102', types: ['kuiper_belt_object'],
    elements: { a: 43.49416555201227, e: 0.01262009800437628, iDeg: 2.397451220082426,
                OmDeg: 154.5823896636809, wDeg: 79.95576320135406, M0Deg: 50.44110463623826,
                epochDays: 6884.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  ja32: {
    name: '2011 JA32', types: ['kuiper_belt_object'],
    elements: { a: 46.91924184962529, e: 0.1355383595193368, iDeg: 3.210413360970087,
                OmDeg: 235.7429604285481, wDeg: 103.4252297447242, M0Deg: 318.7231363819679,
                epochDays: 6806.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  jw31: {
    name: '2011 JW31', types: ['kuiper_belt_object'],
    elements: { a: 45.89971770241861, e: 0.09883245824775039, iDeg: 1.869196404697681,
                OmDeg: 208.7898863135519, wDeg: 123.1746260594442, M0Deg: 321.8148970773665,
                epochDays: 6804.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  jx31: {
    name: '2011 JX31', types: ['kuiper_belt_object'],
    elements: { a: 45.3017553217171, e: 0.1068061466942715, iDeg: 3.306428635324935,
                OmDeg: 139.1326331351594, wDeg: 23.72940425060442, M0Deg: 112.5616122709919,
                epochDays: 7419.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  jy31: {
    name: '2011 JY31', types: ['kuiper_belt_object'],
    elements: { a: 44.28594518386886, e: 0.05999099169834551, iDeg: 2.59703453698178,
                OmDeg: 231.2020272018866, wDeg: 103.404041091418, M0Deg: 316.4103485677435,
                epochDays: 6805.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  he85: {
    name: '2012 HE85', types: ['kuiper_belt_object'],
    elements: { a: 44.72259492509465, e: 0.1025257876710724, iDeg: 3.017356067945315,
                OmDeg: 235.0186798826986, wDeg: 36.48065311925274, M0Deg: 11.40988941698364,
                epochDays: 6474.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  hz84: {
    name: '2012 HZ84', types: ['kuiper_belt_object'],
    elements: { a: 46.11920992563433, e: 0.1933305431555686, iDeg: 5.43839141944314,
                OmDeg: 257.0573893121658, wDeg: 86.63573003613593, M0Deg: 319.2364518054646,
                epochDays: 6469.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  os393: {
    name: '2014 OS393', types: ['kuiper_belt_object'],
    elements: { a: 44.39739159836535, e: 0.02666346028120714, iDeg: 3.80418419601489,
                OmDeg: 138.3247429704068, wDeg: 121.8082025011415, M0Deg: 24.76681277763381,
                epochDays: 6944.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  pn70: {
    name: '2014 PN70', types: ['kuiper_belt_object'],
    elements: { a: 44.5276137712226, e: 0.05918422680523384, iDeg: 4.111754093079327,
                OmDeg: 136.3438613776712, wDeg: 228.9622136285343, M0Deg: 287.1719854577454,
                epochDays: 6943.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  mf13: {
    name: '2018 MF13', types: ['kuiper_belt_object'],
    elements: { a: 41.41736279739381, e: 0.2442352964553212, iDeg: 3.14033628998386,
                OmDeg: 100.9327092761122, wDeg: 313.1207142124118, M0Deg: 258.943119794286,
                epochDays: 7183.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  mg13: {
    name: '2018 MG13', types: ['kuiper_belt_object'],
    elements: { a: 48.25433325699238, e: 0.06889204919204582, iDeg: 10.0249952672312,
                OmDeg: 119.6323466204251, wDeg: 229.3049458884571, M0Deg: 305.5189996154786,
                epochDays: 7278.5000 },
    meta: { color: '#a0705a' },
    targetOfFlights: ['new_horizons'],
  },
  eurybates: {
    name: 'Eurybates (3548)', types: ['asteroid'],
    elements: { a: 5.217371617810976, e: 0.09059867172297777, iDeg: 8.05147293527498,
                OmDeg: 43.5587275998936, wDeg: 28.69968222483612, M0Deg: 125.7480299363769,
                epochDays: 9655.5 },
    meta: { color: '#7a6152', radiusKm: 31.94 },
    targetOfFlights: ['lucy'],
  },
  polymele: {
    name: 'Polymele (15094)', types: ['asteroid'],
    elements: { a: 5.191514133435046, e: 0.09592245810512318, iDeg: 12.97735158439746,
                OmDeg: 50.33105662992578, wDeg: 5.86529887136951, M0Deg: 143.4220008064438,
                epochDays: 9655.5 },
    meta: { color: '#7d6455', radiusKm: 10.54 },
    targetOfFlights: ['lucy'],
  },
  leucus: {
    name: 'Leucus (11351)', types: ['asteroid'],
    elements: { a: 5.312382832170665, e: 0.06495789797701287, iDeg: 11.54341670108032,
                OmDeg: 251.0799335752079, wDeg: 162.4048390063255, M0Deg: 139.1721755085774,
                epochDays: 9655.5 },
    meta: { color: '#6f5847', radiusKm: 17.08 },
    targetOfFlights: ['lucy'],
  },
  orus: {
    name: 'Orus (21900)', types: ['asteroid'],
    elements: { a: 5.123374239403683, e: 0.03672540559818106, iDeg: 8.468580378470353,
                OmDeg: 258.5504431073313, wDeg: 182.7884930129634, M0Deg: 96.92267457127365,
                epochDays: 9655.5 },
    meta: { color: '#75604f', radiusKm: 25.40 },
    targetOfFlights: ['lucy'],
  },
  patroclus: {
    name: 'Patroclus (617)', types: ['asteroid'],
    elements: { a: 5.205975165165407, e: 0.1391467941344403, iDeg: 22.06359067056119,
                OmDeg: 44.34968895523391, wDeg: 308.8377264097742, M0Deg: 58.67543319923984,
                epochDays: 9655.5 },
    meta: { color: '#6a5646', radiusKm: 70.18 },
    targetOfFlights: ['lucy'],
  },
  annefrank: {
    name: 'Annefrank (5535)', types: ['asteroid'],
    elements: { a: 2.212362295338773, e: 0.06320477836052894, iDeg: 4.247441129204184,
                OmDeg: 120.5509750356931, wDeg: 9.553711836846162, M0Deg: 260.8814202465155,
                epochDays: 9655.5 },
    // dimensionsKm: Stardust flyby (2002-11-02) tri-axial best-fit
    // (Duxbury et al. 2003) -- imaged as a "triangular prism" possibly
    // a contact binary.
    meta: { color: '#8c7d68', radiusKm: 2.4, dimensionsKm: [6.6, 5.0, 3.4], shapeNote: 'triangular-prism shape, possible contact binary' },
    targetOfFlights: ['stardust'],
  },
  wild2: {
    name: 'Wild 2 (81P)', types: ['comet'],
    elements: { a: 3.449745576963111, e: 0.5373989073846863, iDeg: 3.237004173608168,
                OmDeg: 136.1102208500619, wDeg: 41.72523085114398, M0Deg: 187.5966814232084,
                epochDays: 7263.5 },
    // dimensionsKm: Stardust flyby-imaged nucleus -- irregular, riddled
    // with flat-bottomed depressions and active jets during the encounter.
    meta: { color: '#a8a098', radiusKm: 2.0, dimensionsKm: [5.5, 4.0, 3.3], shapeNote: 'irregular nucleus with flat-bottomed depressions and active jets' },
    targetOfFlights: ['stardust'],
  },
  braille: {
    name: 'Braille (9969)', types: ['asteroid'],
    // Re-epoched to the 1999-07-29 DS1 flyby date itself (JPL Horizons
    // real position at that exact epoch) rather than a current best-fit
    // epoch ~26 years away -- this simulator's pure two-body Keplerian
    // propagation (no planetary-perturbation model) drifted enough over
    // that gap to put the old epoch's position ~0.4 AU from where the
    // real DS1 spacecraft was during the actual encounter. Only used by
    // deep_space_1's own flyby leg (targetOfFlights below), so accuracy
    // far from 1999 doesn't matter here.
    elements: { a: 2.3417504323926273, e: 0.43354352275681435, iDeg: 28.94884114575071,
                OmDeg: 242.1583668801643, wDeg: 355.3586939698189, M0Deg: 1.676358559015,
                epochDays: -156.5 },
    // dimensionsKm: Deep Space 1 flyby / JPL SBDB tri-axial extent.
    meta: { color: '#8f8072', radiusKm: 0.64, dimensionsKm: [2.1, 1.0, 1.0], shapeNote: 'elongated, irregular shape' },
    targetOfFlights: ['deep_space_1'],
  },
  borrelly: {
    name: 'Borrelly (19P)', types: ['comet'],
    // Re-epoched to the 2001-09-22 DS1 flyby date itself (JPL Horizons
    // target 90000304, the 2004-apparition orbital fit, which includes
    // Borrelly's real non-gravitational (outgassing) acceleration model)
    // rather than a current best-fit epoch ~20 years away. This
    // simulator's own propagation is pure two-body Keplerian with no
    // non-gravitational term, so for a comet like this one that error
    // compounds badly the further the epoch is from the date actually
    // needed -- the old epoch (2021) put Borrelly 1.14 AU away from
    // where the real DS1 spacecraft was during the actual encounter.
    // Only used by deep_space_1's own flyby leg (targetOfFlights below),
    // so accuracy far from 2001 doesn't matter here.
    elements: { a: 3.6113328780370355, e: 0.6239037119022925, iDeg: 30.32457234826719,
                OmDeg: 75.42471180451162, wDeg: 353.37492370239636, M0Deg: 1.0439936661823026,
                epochDays: 629.5 },
    // dimensionsKm: Deep Space 1 flyby-imaged nucleus -- one of the most
    // dramatically non-spherical cometary nuclei imaged, a "bowling pin"
    // shape.
    meta: { color: '#8f8478', radiusKm: 2.4, dimensionsKm: [8.0, 4.0, 4.0], shapeNote: 'elongated "bowling-pin" nucleus' },
    targetOfFlights: ['deep_space_1'],
  },
  eros: {
    name: 'Eros (433)', types: ['asteroid'],
    elements: { a: 1.458243716760167, e: 0.2228779627700761, iDeg: 10.82854410314273,
                OmDeg: 304.2679713350896, wDeg: 178.9181319135911, M0Deg: 62.51145501986792,
                epochDays: 9655.5 },
    // dimensionsKm: NEAR Shoemaker-measured tri-axial extent -- one of the
    // most elongated large near-Earth asteroids, "peanut"-shaped.
    meta: { color: '#9c8f7a', radiusKm: 8.42, dimensionsKm: [34.4, 11.2, 11.2], shapeNote: 'elongated, peanut-shaped' },
    targetOfFlights: ['near_shoemaker'],
  },
  gaspra: {
    name: 'Gaspra (951)', types: ['asteroid'],
    elements: { a: 2.209978353670737, e: 0.1737374595425464, iDeg: 4.10465496946464,
                OmDeg: 252.9672913251979, wDeg: 130.0037637381037, M0Deg: 112.9508716440696,
                epochDays: 9655.5 },
    // dimensionsKm: Galileo flyby (1991-10-29) tri-axial best-fit (Thomas
    // et al. 1994) -- the first asteroid ever visited by a spacecraft.
    meta: { color: '#9a8c78', radiusKm: 6.1, dimensionsKm: [18.2, 10.5, 8.9], shapeNote: 'irregular, angular shape' },
    targetOfFlights: ['galileo'],
  },
  ida: {
    name: 'Ida (243)', types: ['asteroid'],
    elements: { a: 2.863348031699649, e: 0.04610962795708528, iDeg: 1.130363094271507,
                OmDeg: 323.5366609419851, wDeg: 113.2571826848795, M0Deg: 49.64769088009876,
                epochDays: 9655.5 },
    // dimensionsKm: Galileo flyby (1993-08-28) tri-axial best-fit (Thomas
    // et al. 1996) -- imaged with its small moon Dactyl (not modeled here).
    meta: { color: '#8f8272', radiusKm: 16.0, dimensionsKm: [59.8, 25.4, 18.6], shapeNote: 'elongated, irregular shape' },
    targetOfFlights: ['galileo'],
  },
  // The three comets Ulysses unexpectedly crossed the ion tail of --
  // documented on Ulysses' own Wikipedia page/trajectory GIF, none ever
  // imaged up close (all known only from their tails, not their nuclei),
  // and all genuinely long-period/near-parabolic -- unlike every other
  // comet above (67P, Wild 2, Borrelly, Tempel 1: bound, short-period,
  // imaged nuclei), these needed the hyperbolic branch added to
  // computeSmallBodyState (e>=1, a<0) and are drawn via the time-windowed
  // drawSmallBodyArcByTime instead of drawSmallBodyOrbitEllipse -- there
  // is no meaningful "whole orbit" to draw for a one-time visitor. Real
  // elements all derived the same way as Borrelly/Braille's re-epoch
  // fix: a JPL Horizons heliocentric state vector at the real crossing
  // date, run through stateVectorToElements -- epochDays is the crossing
  // date itself, and each reconstructs the source position AND velocity
  // to ~1e-13 AU / ~1e-15 AU/day. crossingWindowDays gates both the dot's
  // widened in-transit visibility and the arc's drawn time span (see
  // isSmallBodyVisible) -- outside that window a near-parabolic comet's
  // position is either physically meaningless at this scale or so far
  // away it isn't worth rendering.
  hyakutake: {
    name: 'Hyakutake (C/1996 B2)', types: ['comet'],
    // JPL Horizons heliocentric state vector, 1996-05-01 (the real
    // crossing date -- Ulysses unexpectedly passed through this comet's
    // ion tail, "revealing the tail to be at least 3.8 AU in length";
    // this simulator's own Ulysses/comet separation at this date comes
    // out to ~3.65 AU, matching). Near-parabolic (e~1.015).
    elements: { a: -15.516281680420562, e: 1.0149162602402368, iDeg: 126.13899358609308,
                OmDeg: -170.78942186183025, wDeg: 132.13657721687588, M0Deg: -0.009771406798088477,
                epochDays: -1340 },
    meta: { color: '#a8e8ff', radiusKm: 2.4 }, // nucleus never imaged; radius a literature estimate
    targetOfFlights: ['ulysses'],
    crossingWindowDays: 365,
  },
  mcnaught_hartley: {
    name: 'McNaught-Hartley (C/1999 T1)', types: ['comet'],
    // JPL Horizons heliocentric state vector, 2000-10-19 (cometary pickup
    // ions detected at Ulysses on 2000-10-19/20, carried there by a
    // coronal mass ejection). Effectively parabolic (e~1.0005).
    elements: { a: -2280.6703921813205, e: 1.000515923783296, iDeg: 80.09283922195306,
                OmDeg: -177.35974282063773, wDeg: 344.5374853389215, M0Deg: -0.0004999568977696915,
                epochDays: 292 },
    meta: { color: '#6fc8d8', radiusKm: 1.5 }, // nucleus never imaged; radius a literature estimate
    targetOfFlights: ['ulysses'],
    crossingWindowDays: 365,
  },
  mcnaught: {
    name: 'McNaught (C/2006 P1)', types: ['comet'],
    // JPL Horizons heliocentric state vector, 2007-02-03 (Ulysses' third
    // and final tail crossing -- "the Great Comet of 2007", the brightest
    // comet in over 40 years). Recovered as a very high-eccentricity
    // ellipse (e~0.9994, a~287 AU) from this exact state vector rather
    // than SBDB's rounded hyperbolic quick-look fit -- rendered the same
    // time-windowed way as the other two regardless, since a 287 AU-wide
    // closed ellipse isn't a meaningful "whole orbit" to draw either.
    elements: { a: 287.1542384480255, e: 0.9993942612404899, iDeg: 78.0307515636233,
                OmDeg: -92.86977517043863, wDeg: 156.30241974327967, M0Deg: 0.004303083393894966,
                epochDays: 2590 },
    meta: { color: '#e0f5fa', radiusKm: 3 }, // nucleus never imaged; radius a literature estimate
    targetOfFlights: ['ulysses'],
    crossingWindowDays: 365,
  },
  // The third known visitor from another star, on an orbit so open (e 6.1) that it only bends past the Sun. Juice
  // watched it from 2025-11-02 to 25 (https://www.esa.int/Enabling_Support/Operations/A_rare_encounter_How_Juice_came_to_observe_3I_ATLAS),
  // closest on 2025-11-04 at 63.8 million km.
  atlas3i: {
    name: '3I/ATLAS (C/2025 N1)', types: ['comet'],
    // JPL Horizons osculating elements, solution JPL#55, at 2025-11-04 00:00 TDB, 5.5 days after it passed the Sun at
    // 1.356 AU. epochDays is that instant in UTC, the app's clock (69.184 s earlier): the comet moves 68 km a
    // second, so a day number taken as UTC would put it 4,700 km off. Within 10 km of Horizons for the first days of
    // November and 700 km by the 27th; its fixes (small_body_fixes.json, `push`) do better.
    elements: { a: -0.2639347915177125, e: 6.139334197936826, iDeg: 175.1130451498751,
                OmDeg: 322.1554162215772, wDeg: 128.0071837808727, M0Deg: 40.10692292511435,
                epochDays: 9438.4991992593 },
    // Radius: Hui et al. 2026 (arXiv:2601.21569, Hubble), 1.3 +- 0.2 km if it reflects 4% of the light, as comets do.
    meta: { color: '#9fe0c0', radiusKm: 1.3 },
    targetOfFlights: ['juice'],
    crossingWindowDays: 60,       // drawn this long either side, as an arc: an open orbit has no ellipse to draw
  },
};

// Pluto-Charon: the solar system's only known "double dwarf planet" --
// their barycenter sits roughly 2,130 km from Pluto's center, outside
// Pluto's own 1,188 km radius (unlike Earth-Moon, where the barycenter is
// comfortably inside Earth), so Charon isn't a "moon" of Pluto in quite
// the usual sense. Modeled the same way as Earth's Moon or Mars's
// Phobos/Deimos regardless: Charon's orbit is computed relative to
// Pluto's own already-computed heliocentric position, which quietly
// assumes Pluto sits still at that position rather than also wobbling
// around the barycenter. That wobble (~2,130 km) against Pluto's
// ~5.9-billion-km solar orbit is a relative error of ~4x10^-7 -- utterly
// undetectable at this simulator's scale, the same simplification
// already accepted for Earth-Moon.
// Elements: least-squares fit to JPL Horizons (COMMAND=901, CENTER=999)
// over 2005-2025 by tools/fit_moon_elements.py, 2026-11-19 -- max error
// 7 km. Ecliptic J2000 frame, M0 at J2000 like every OUTER_MOONS entry
// (computeSatelliteOffset's convention). The previous elements were
// osculating values at JD 2461200.5 read as if at J2000, which put
// Charon tens of degrees away from its real place. The large ~113°
// inclination here is not a real tilt of Charon's orbit relative to
// Pluto's equator (it's ~0°, i.e. exactly equatorial and mutually
// tidally locked) -- it's Pluto's own extreme ~120° axial obliquity
// showing up once Charon's orbit is expressed in the ecliptic frame,
// the same effect already seen with the Uranian moons' iDeg~97.8°.
export const GM_PLUTO_CHARON_KM3_S2 = 975.4; // combined system GM: GM_Pluto 869.3 + GM_Charon 106.1 (Brozovic & Jacobson 2024, AJ 167, 256, doi:10.3847/1538-3881/ad39f0) -- Charon is ~12% of Pluto's mass, non-negligible, so Kepler's-third-law period readouts use the combined value, same reasoning as GM_EARTH_MOON_KM3_DAY2
export const GM_PLUTO_CHARON_KM3_DAY2 = GM_PLUTO_CHARON_KM3_S2 * SEC_PER_DAY * SEC_PER_DAY;
export const CHARON_ELEMENTS = {
  aKm: 19595.8, e: 0.0, iDeg: 112.88879,
  OmDeg0: 227.39122, wDeg0: 0.00683, M0Deg: 321.28643,
  periodSiderealDays: 6.38722221,
};
export const CHARON_META = { color: '#9c958c', radiusKm: 606 };

// Didymos-Dimorphos: DART's target binary, and the same "actually two
// objects" situation as Pluto+Charon above -- Dimorphos, the moonlet
// DART actually hit, is modeled as a real satellite of Didymos (a
// SMALL_BODIES entry) using the identical buildSatelliteAbs pattern
// Charon uses relative to Pluto, rather than folding it into a single
// "Didymos" blob.
//
// Uses the POST-impact orbit (2022-09-26 impact already in the past
// relative to this simulator's "now") -- DART's whole point was
// changing this orbit, so the pre-impact values it was launched to
// change are the wrong ones to model as the current, ongoing state.
// Real measured post-impact a=1.144 km, e=0.028 (Naidu et al. 2024,
// Nature) -- a 37 m / -33.24 min change from pre-impact. GM here is
// derived from those via Kepler's third law (4*pi^2*a^3/T^2) rather
// than an independent mass measurement, same reasoning as
// GM_PLUTO_CHARON above. Inclination approximated as Didymos's own
// heliocentric orbital inclination (assumes Dimorphos orbits roughly
// in Didymos's orbital plane) -- no published ecliptic-frame pole
// solution for Didymos was available to derive a more precise figure
// the way Charon's real Horizons-sourced value above does. Om/w/M0 are
// placeholder phase angles: at an 11.37-HOUR period, "correct"
// real-time phase only matters for less than half a day at a stretch,
// and no precise phase solution was readily available either.
export const GM_DIDYMOS_DIMORPHOS_KM3_S2 = 3.529e-8;
export const GM_DIDYMOS_DIMORPHOS_KM3_DAY2 = GM_DIDYMOS_DIMORPHOS_KM3_S2 * SEC_PER_DAY * SEC_PER_DAY;
export const DIMORPHOS_ELEMENTS = {
  aKm: 1.144, e: 0.028, iDeg: SMALL_BODIES.didymos.elements.iDeg,
  OmDeg0: 0, wDeg0: 0, M0Deg: 0,
  periodSiderealDays: 11.37 / 24, // ~11.37 h post-DART (was ~11.92 h pre-impact)
};
export const DIMORPHOS_META = {
  color: '#7a7268', radiusKm: 0.0755, dimensionsKm: [0.177, 0.174, 0.116],
  shapeNote: 'ellipsoidal moonlet',
};


// Small moons a craft observed on purpose (New Horizons, 2007 and 2015), below the outer-moon size cutoff: drawn in the
// planet views only within their windows (days since J2000: 60 d either side of the encounter; user, 2026-12-22), where
// data/bodies/moon_fixes.json holds them to Horizons. Elements: Horizons osculating at the encounter, about the system
// barycentre, ecliptic J2000 (jup347, plu060); periodSiderealDays and meta.orbitKm are JPL's averages, for the cards and
// the drawn orbit (https://ssd.jpl.nasa.gov/sats/elem/, 2026-12-22): one instant's orbit is a few % off beside Charon. Sizes: Weaver et al. 2016 (Science 351, aae0030) for Pluto's; the
// Planetary Society's encounter timeline (184, 78, and 7 km across) for Jupiter's.
export const OBSERVED_MOONS = {
  Jupiter: [
    { name: 'Himalia', windows: [[2554.5, 2674.5]], elements: { aKm: 11508098.5, e: 0.136561, iDeg: 30.42459, OmDeg0: 57.81339, wDeg0: 347.39149, M0Deg: 82.38676, periodSiderealDays: 249.909, periodAnomalisticDays: 252.20942116, barycentric: true }, meta: { orbitKm: 11439000, color: '#8f887e', radiusKm: 92 } },
    { name: 'Elara', windows: [[2554.5, 2674.5]], elements: { aKm: 11729727.6, e: 0.211708, iDeg: 30.12485, OmDeg0: 103.95116, wDeg0: 154.35975, M0Deg: 330.17609, periodSiderealDays: 258.8861, periodAnomalisticDays: 259.53016257, barycentric: true }, meta: { orbitKm: 11710700, color: '#878078', radiusKm: 39 } },
    { name: 'Callirrhoe', windows: [[2505.5, 2625.5]], elements: { aKm: 23790926.3, e: 0.199500, iDeg: 143.62544, OmDeg0: 302.03228, wDeg0: 59.13087, M0Deg: 75.46007, periodSiderealDays: 749.791, periodAnomalisticDays: 749.67490619, barycentric: true }, meta: { orbitKm: 23789400, color: '#8a7f78', radiusKm: 3.5 } },
  ],
  Pluto: [
    { name: 'Styx', windows: [[5612.5, 5732.5]], elements: { aKm: 42620.5, e: 0.019873, iDeg: 112.88614, OmDeg0: 227.33969, wDeg0: 62.93808, M0Deg: 318.25675, periodSiderealDays: 20.16, periodAnomalisticDays: 20.48784014, barycentric: true }, meta: { orbitKm: 43200, color: '#c9c7c2', radiusKm: 5.2, dimensionsKm: [16, 9, 8] } },
    { name: 'Nix', windows: [[5612.5, 5732.5]], elements: { aKm: 49081.7, e: 0.010355, iDeg: 112.90971, OmDeg0: 227.38549, wDeg0: 173.38629, M0Deg: 2.52518, periodSiderealDays: 24.85, periodAnomalisticDays: 25.31909251, barycentric: true }, meta: { orbitKm: 49300, color: '#d3d1cb', radiusKm: 19.3, dimensionsKm: [50, 35, 33] } },
    { name: 'Kerberos', windows: [[5612.5, 5732.5]], elements: { aKm: 58367.7, e: 0.014835, iDeg: 113.00636, OmDeg0: 227.83448, wDeg0: 16.79952, M0Deg: 115.92634, periodSiderealDays: 32.17, periodAnomalisticDays: 32.83420592, barycentric: true }, meta: { orbitKm: 58300, color: '#c2c0bb', radiusKm: 6, dimensionsKm: [19, 10, 9] } },
    { name: 'Hydra', windows: [[5612.5, 5732.5]], elements: { aKm: 65333.3, e: 0.010377, iDeg: 112.88192, OmDeg0: 227.69705, wDeg0: 22.04780, M0Deg: 85.44621, periodSiderealDays: 38.2, periodAnomalisticDays: 38.88397324, barycentric: true }, meta: { orbitKm: 65200, color: '#d6d6d3', radiusKm: 20.9, dimensionsKm: [65, 45, 25] } },
  ],
};

// Given a locked body's display name, resolve its raw satellite elements
// ({aKm, e, iDeg, OmDeg0, wDeg0, M0Deg, periodSiderealDays} -- confirmed
// identical shape across the Moon/Phobos/Deimos/Charon/Dimorphos legacy
// constants AND every OUTER_MOONS entry) plus its primary's display name.
// Returns null for anything that isn't a moon (planets/small bodies/Sol/
// flights are resolved elsewhere). Not the same as the per-frame
// `renderedBodies` records (which carry derived {pos,vel,a,e,i,...} for
// the CURRENT frame, not the raw {aKm, periodSiderealDays, ...} a
// hodograph needs to get mean motion right).
export function resolveLockedMoonElements(name) {
  if (name === "Moon") return { elements: MOON_ELEMENTS, primaryName: "Earth" };
  if (name === "Phobos") return { elements: PHOBOS_ELEMENTS, primaryName: "Mars" };
  if (name === "Deimos") return { elements: DEIMOS_ELEMENTS, primaryName: "Mars" };
  if (name === "Charon") return { elements: CHARON_ELEMENTS, primaryName: "Pluto and Charon" };
  if (name === "Dimorphos") return { elements: DIMORPHOS_ELEMENTS, primaryName: "Didymos (65803)" };
  for (const planetName of Object.keys(OUTER_MOONS)) {
    const m = OUTER_MOONS[planetName].find((x) => x.name === name);
    if (m) return { elements: m.elements, primaryName: planetName };
  }
  for (const planetName of Object.keys(OBSERVED_MOONS)) {
    const m = OBSERVED_MOONS[planetName].find((x) => x.name === name);
    if (m) return { elements: m.elements, primaryName: planetName === "Pluto" ? "Pluto and Charon" : planetName };
  }
  return null;
}
