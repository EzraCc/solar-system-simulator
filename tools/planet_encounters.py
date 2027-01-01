#!/usr/bin/env python3
"""Every meeting between a catalog craft and a planet: where the planet fixes
must be exact (mission waypoints; user 2026-12-22: "a rule that added planet
waypoints on craft interactions to make sure the planets were in the right
place during those approaches and events ... mark them as being mission
waypoints so we don't lose them later").

Two sources, merged per flight and planet:

1. **The catalog's own events:** launches and departures (the 10 days after),
   arrivals (the 10 days before), and flybys (10 days either side): from the
   legs, the launch and arrival fields, and timeline[]. The Moon and the
   Earth's Lagrange points count as Earth.
2. **The flown path:** every stretch where the craft is close enough for the
   planet fixes' general error to matter. The planet's position error d gives
   the craft a false acceleration 2 GM d / D^3 at distance D, so the radius is
   D = (2 GM d / a)^(1/3), with d the general bound (POS_KM) and a = A_TOL. By
   mass alone: 0.06 AU at Venus and Earth, 0.4 at Jupiter; the Sun's distance
   plays no part (user, 2026-12-22). This finds passes no one listed (Parker at
   Venus on 2026-02-02, STEREO-A at Earth in August 2023). Stretches in orbit
   about the planet (planet-centred legs) don't count: there the craft's path
   is relative to the planet.

    tools/.venv/bin/python tools/planet_encounters.py [flight ...]     # list them
"""
import datetime as dt
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

PLANETS = ("Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
ALIAS = {"Moon": "Earth", "Earth_L1": "Earth", "Earth_L2": "Earth", "pluto": "Pluto", "Charon": "Pluto"}
WINDOW_DAYS = 10.0
A_TOL = 1e-9            # m/s^2: what a planet's position error may push a craft by before the fixes are tightened
POS_KM = 1000.0         # the planet fixes' general bound (fit_planet_fixes.py): the craft paths' own off-path bound, and under a seventh of a
                        # pixel at the solar view's closest zoom. Until 2026-12-22 it was 1e-5 of the Sun distance (69 km to 45,000 km), which no physics asks for
EPOCH = dt.datetime(2000, 1, 1, 12)

# the masses, from the engine; Earth with the Moon, the outer systems with theirs
GM_JS = ("const GM = { Mercury: E.GM_MERCURY_KM3_S2, Venus: E.GM_VENUS_KM3_S2, Earth: E.GM_EARTH_KM3_S2 + E.GM_MOON_KM3_S2, "
         "Mars: E.GM_MARS_KM3_S2, ...E.GM_SYSTEM_KM3_S2 };")

PATH_JS = r"""async ({ flights, aTol, posKm }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  const AU = E.AU_KM, out = {};
  """ + GM_JS + r"""
  const where = (n, t) => (n === 'Pluto' ? E.computeSmallBodyState(E.SMALL_BODIES.pluto.elements, t) : E.computeStateVector(E.PLANET_ELEMENTS[n], t)).pos;
  const radius = (n) => Math.cbrt(2 * GM[n] * posKm / (aTol / 1000)) / AU;   // AU
  for (const [key, raw] of Object.entries(flights)) {
    if (!raw.legs) continue;
    E.registerFlight(key, raw);
    const rows = [];
    for (const b of E.getLegBoundaries(key)) {
      const leg = raw.legs[b.index];
      if (leg.type !== 'lambert' || !(b.aDays > b.dDays)) continue;
      const n = Math.max(2, Math.ceil(b.aDays - b.dDays) + 1);
      for (let i = 0; i < n; i++) {
        const t = b.dDays + (b.aDays - b.dDays) * Math.min(1 - 1e-9, Math.max(1e-9, i / (n - 1)));
        const p = E.flightPositionAt(key, t);
        if (p) rows.push([t, p]);
      }
    }
    const found = [];
    for (const name of Object.keys(GM)) {
      let cur = null;
      for (const [t, p] of rows) {
        const q = where(name, t), d = Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
        if (d > radius(name) || (cur && t - cur.to > 3)) { if (cur) found.push(cur); cur = null; }
        if (d > radius(name)) continue;
        if (!cur) cur = { planet: name, from: t, to: t, at: t, au: d };
        cur.to = t;
        if (d < cur.au) { cur.au = d; cur.at = t; }
      }
      if (cur) found.push(cur);
    }
    out[key] = found;
  }
  return out;
}"""


NEAR_JS = r"""async ({ t, pos, aTol, posKm }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  const { moonGeocentricKm } = await import('/engine/lunar.js');
  """ + GM_JS + r"""
  const state = (n, d) => (n === 'Pluto' ? E.computeSmallBodyState(E.SMALL_BODIES.pluto.elements, d) : E.computeStateVector(E.PLANET_ELEMENTS[n], d)).pos;
  const moonSoi = 384400 * Math.pow(E.GM_MOON_KM3_S2 / E.GM_EARTH_KM3_S2, 0.4);
  const out = [];
  const scan = (body, radius, where) => {
    let d0 = Infinity, d1 = Infinity;           // the two samples before
    for (let i = 0; i < t.length; i++) {
      const q = where(t[i]), d = Math.hypot(pos[i][0] - q[0], pos[i][1] - q[1], pos[i][2] - q[2]) * E.AU_KM;
      if (i >= 2 && d1 < radius && d1 <= d0 && d1 < d) out.push({ body, i: i - 1, km: d1, radiusKm: radius });
      d0 = d1; d1 = d;
    }
  };
  for (const n of Object.keys(GM)) scan(n, Math.cbrt(2 * GM[n] * posKm / (aTol / 1000)), (d) => state(n, d));
  scan('Moon', moonSoi, (d) => { const e = state('Earth', d), m = moonGeocentricKm(d + E.ttMinusUtcSeconds(d) / 86400); return e.map((x, k) => x + m[k] / E.AU_KM); });
  return out;
}"""


def closest_passes(t, pos, apart_days=3.0):
    """Every closest approach on a craft's own track (days since J2000 UTC, Sun-centred AU): [{body, i, km, radiusKm}], by time.
    A planet counts inside D (above); the Moon, always that near to a craft at Earth, inside its sphere of influence
    about Earth. The track's first and last samples are no approaches (a launch, an arrival cut off). Of two
    approaches to a body within apart_days, the closer one stands."""
    near = run_engine_js(NEAR_JS, {"t": [float(x) for x in t], "pos": [[float(x) for x in p] for p in pos], "aTol": A_TOL, "posKm": POS_KM})
    out = []
    for e in sorted(near, key=lambda e: e["km"]):
        if not any(o["body"] == e["body"] and abs(t[o["i"]] - t[e["i"]]) < apart_days for o in out):
            out.append(e)
    return sorted(out, key=lambda e: e["i"])


ARRIVE_JS = r"""async ({ t, pos }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  """ + GM_JS + r"""
  let first = t.length;
  for (const n of Object.keys(GM)) {
    if (n === 'Pluto') continue;
    let i = t.length;
    while (i > 0) {
      const p = pos[i - 1], q = E.computeStateVector(E.PLANET_ELEMENTS[n], t[i - 1]).pos;
      if (Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) > 10 * Math.sqrt(GM[n] / E.GM_SUN_KM3_S2) * Math.hypot(...p)) break;
      i--;
    }
    first = Math.min(first, i);
  }
  return first;
}"""


def arrival(t, pos):
    """The first sample of the track's last stretch inside a planet's 1% sphere (its pull over 1% of the Sun's), if the
    track ends in one: a craft coming down, whose closest approach is past the record's end. len(t) if it doesn't."""
    return run_engine_js(ARRIVE_JS, {"t": [float(x) for x in t], "pos": [[float(x) for x in p] for p in pos]})


def days(iso):
    """An ISO date or time (UTC) as days since J2000, or None."""
    if not isinstance(iso, str):
        return None
    try:
        return (dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).replace(tzinfo=None) - EPOCH).total_seconds() / 86400
    except ValueError:
        return None


def planet_of(body):
    body = ALIAS.get(body, body) if isinstance(body, str) else None
    return body if body in PLANETS else None


def catalog_events(raw):
    """[(planet, event, days, length of the stated time in days)] the flight file names."""
    ev, prev = [], None

    def add(body, what, when):
        if planet_of(body) and days(when) is not None:
            ev.append((planet_of(body), what, days(when), 0.0 if "T" in when else 1.0))     # a bare date: some time that day
    add(raw.get("launchBody"), "launch", raw.get("launchDate"))
    if isinstance(raw.get("launch"), dict):
        add("Earth", "launch", raw["launch"].get("t"))
    arr = raw.get("arrival")
    add(raw.get("destinationBody"), "arrival", arr.get("date") if isinstance(arr, dict) else arr)
    for leg in raw.get("legs") or []:
        kind = leg["type"]
        centred = leg.get("primaryBody") if kind in ("planetocentric", "geocentric_orbit") else None
        if centred != prev:            # into or out of a stretch flown about a planet
            if centred:
                add(centred, "arrival", leg["departDate"])
            if prev:
                add(prev, "departure", last)
            prev = centred
        last = leg.get("arrivalDate") or leg.get("date") or leg.get("departure")
        if kind == "gravity_assist":
            add(leg["body"], "flyby", leg["date"])
        elif kind == "lambert":
            add(leg["fromBody"], "departure", leg["departDate"])
            add(leg["toBody"], "arrival", leg["arrivalDate"])
    for t in raw.get("timeline") or []:
        add(t.get("body"), "flyby" if "flyby" in str(t.get("kind")) else "arrival", t.get("start"))
    return ev


def encounters(keys=None):
    """{planet: [{flight, event, at, day, from, to}]} in days since J2000 (UTC), one per meeting, by time.
    Closest approach is between at and at + day (0 when the time is known)."""
    flights = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "flights", "*.json"))):
        key = os.path.basename(f)[:-5]
        if keys and key not in keys:
            continue
        with open(f, encoding="utf-8") as fh:
            flights[key] = json.load(fh)
    flown = run_engine_js(PATH_JS, {"flights": flights, "aTol": A_TOL, "posKm": POS_KM})
    out = {p: [] for p in PLANETS}
    rank = {"launch": 0, "flyby": 1, "arrival": 2, "departure": 3, "pass": 4}
    for key, raw in flights.items():
        found = {p: [] for p in PLANETS}
        for planet, what, t, day in catalog_events(raw):
            before = 0 if what in ("launch", "departure") else WINDOW_DAYS
            after = 0 if what == "arrival" else WINDOW_DAYS
            found[planet].append({"flight": key, "event": what, "at": t, "day": day, "from": t - before, "to": t + after})
        for q in flown.get(key) or []:
            found[q["planet"]].append({"flight": key, "event": "pass", "at": q["at"] - 0.5, "day": 1.0, "from": q["from"], "to": q["to"]})
        for planet, rows in found.items():
            merged = []
            for e in sorted(rows, key=lambda e: (e["from"], rank[e["event"]])):
                m = merged[-1] if merged else None
                if m and e["from"] <= m["to"]:       # one meeting: the named event gives its name and time
                    if rank[e["event"]] < rank[m["event"]]:
                        m["event"], m["at"], m["day"] = e["event"], e["at"], e["day"]
                    m["to"] = max(m["to"], e["to"])
                else:
                    merged.append(dict(e))
            out[planet] += merged
    for rows in out.values():
        rows.sort(key=lambda e: (e["at"], e["flight"]))
    return out


def iso(t, day=True):
    d = EPOCH + dt.timedelta(days=t)
    return f"{d:%Y-%m-%d}" if day else f"{d:%Y-%m-%dT%H:%MZ}"


def main():
    enc = encounters(set(sys.argv[1:]) or None)
    for p, rows in enc.items():
        print(f"{p}: {len(rows)} encounters, {sum(e['to'] - e['from'] for e in rows):,.0f} days")
        if sys.argv[1:]:
            for e in rows:
                print(f"  {e['flight']:<16} {e['event']:<10} {iso(e['at'])}   {iso(e['from'])} .. {iso(e['to'])}")


if __name__ == "__main__":
    main()
