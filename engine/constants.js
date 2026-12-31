// constants.js -- physical constants, GM values, SOI/Hill helpers.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 18-71, 3983.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

/* =========================================================================
   PHYSICAL / ORBITAL CONSTANTS
   Source: J2000.0 mean orbital elements (a, e, i, Omega, varpi, L), from
   standard planetary ephemeris fits (Standish/JPL DE-derived). Angles in
   degrees in source data, converted to radians below.
   a = semi-major axis (AU)
   e = eccentricity
   i = inclination to ecliptic (deg)
   Om = longitude of ascending node (deg)
   varpi = longitude of perihelion (deg)   [ = Om + argument of perihelion ]
   L = mean longitude at epoch (deg)        [ = varpi + mean anomaly ]
   Also includes per-century rates so the simulator can move the epoch
   elements forward/backward accurately rather than just propagating a
   fixed Keplerian ellipse (mean orbits do precess slowly).
========================================================================= */

export const AU_KM = 149597870.7;
export const DAYS_PER_CENTURY = 36525;
export const J2000_JD = 2451545.0; // 2000-01-01 12:00 TT

// deg -> rad
export const D2R = Math.PI / 180;

// mu_sun in AU^3 / day^2 (so that periods come out in days directly)
// Masses (GM, km^3/s^2) are JPL's DE440 (engine 0.42.0): R. S. Park et al. 2021, "The JPL Planetary and Lunar
// Ephemerides DE440 and DE441", Astron. J. 161, 105, doi:10.3847/1538-3881/abd414, Table 2, in the digits of its file
// header (https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440). Until then they were older rounded values
// (Mercury 6e-6 too heavy: 75 km for BepiColombo 60 days after a pass).
export const GM_SUN_KM3_S2 = 132712440041.279419;
export const SEC_PER_DAY = 86400;
export const GM_SUN_AU3_DAY2 = GM_SUN_KM3_S2 * (SEC_PER_DAY * SEC_PER_DAY) / (AU_KM * AU_KM * AU_KM);

// Planet GM constants (km³/s²), consolidated here so SOI/Hill computations
// in PLANET_META (below) can reference them at declaration time.
// Earth and Mars GMs were previously declared in their satellite-mechanics
// sections; those duplicate declarations have been removed and the derived
// constants (GM_EARTH_MOON_KM3_DAY2, GM_MARS_KM3_DAY2) still work because
// these consts are now in scope before those derived values are computed.
export const GM_MERCURY_KM3_S2 = 22031.868551;
export const GM_VENUS_KM3_S2   = 324858.592;
export const GM_EARTH_KM3_S2   = 398600.435507;
export const GM_MARS_KM3_S2    = 42828.375816;   // with Phobos and Deimos (1.4e-8 of it)
// The giants alone, without their moons: DE440 has only the whole systems (below), so these stay as they were.
export const GM_JUPITER_KM3_S2 = 1.26686534e8;
export const GM_SATURN_KM3_S2  = 3.7931187e7;
export const GM_URANUS_KM3_S2  = 5.793951e6;
export const GM_NEPTUNE_KM3_S2 = 6.836529e6;
// Planet plus its moons (DE440), for a pull taken at the system barycentre:
// a coast or a small body feels the moons' mass too (2.1e-4 of Jupiter's,
// 2.5e-4 of Saturn's). Engine 0.25.0; planet-only values stay for orbits
// and flybys about the planet itself.
export const GM_SYSTEM_KM3_S2 = { Jupiter: 126712764.1, Saturn: 37940584.8418, Uranus: 5794556.4, Neptune: 6836527.10058, Pluto: 975.5 };

// SOI (Sphere of Influence) and Hill sphere radii in AU.
// SOI:  r = a × (GM_planet / GM_sun)^(2/5)   — patched-conic domain boundary
// Hill: r = a × (GM_planet / (3 × GM_sun))^(1/3) — L1/L2 offset from planet
// Both use GM ratio as the mass ratio proxy (mass ∝ GM in Newtonian mechanics).
export function computeSOIAU(a_AU, GM_planet) {
  return a_AU * Math.pow(GM_planet / GM_SUN_KM3_S2, 2 / 5);
}
export function computeHillAU(a_AU, GM_planet) {
  return a_AU * Math.pow(GM_planet / (3 * GM_SUN_KM3_S2), 1 / 3);
}

// v2: from v1's TIME SIMULATION section (~3983); getGaSoiDisplayBounds needs it.
export const EARTH_YEAR_DAYS = 365.25;
