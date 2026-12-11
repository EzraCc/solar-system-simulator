// time.js -- J2000 day counts and flight-date parsing.
// Ported from v1 src/js/app.js (commit cf2dd7b), lines 915-950.
// Port, don't rewrite: function bodies are v1's verbatim; every change is
// marked "v2:" (registry in place of FLIGHTS_RAW/FLIGHTS_ORDER, UI state as
// parameters, planet_stay placeholders). See ./README.md.

import { J2000_JD } from './constants.js';

/* =========================================================================
   ORBITAL MECHANICS: Kepler element propagation + Cartesian conversion
========================================================================= */

// Days since J2000 epoch for a given JS Date (UTC).
export function daysSinceJ2000(date) {
  const msPerDay = 86400000;
  const jsEpochJD = 2440587.5; // JD at 1970-01-01 00:00 UTC
  const jd = date.getTime() / msPerDay + jsEpochJD;
  return jd - J2000_JD;
}

// Inverse of daysSinceJ2000: given a days-since-J2000 value, return the
// corresponding JS Date (UTC). Used to convert a flight's launchDays
// (computed once at setup) back into a real calendar date for the date
// input field and for jumping simDate to "just before launch."
export function dateFromDaysSinceJ2000(days) {
  const msPerDay = 86400000;
  const jsEpochJD = 2440587.5;
  const jd = days + J2000_JD;
  return new Date((jd - jsEpochJD) * msPerDay);
}

// Parses a flight-data date field, which is a bare "YYYY-MM-DD" (assumed
// midnight UTC -- the convention every existing flight file uses) UNLESS
// it already includes a time component (e.g. "YYYY-MM-DDTHH:MM:SSZ"), in
// which case it's used as-is. Needed for geocentric_orbit legs: a real
// parking-orbit burn happens at a specific perigee passage, not
// necessarily at midnight, and getting that timing right (hours, not
// days) matters for chaining segments so each one's *own* period lines
// its end back up with the next burn -- day-only precision was leaving
// multi-hour phase gaps at segment boundaries. Every other leg type/date
// field keeps working exactly as before, since a bare date has no "T".
export function parseFlightDate(s) {
  return new Date(s.includes('T') ? s : s + 'T00:00:00Z');
}
