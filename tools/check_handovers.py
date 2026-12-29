#!/usr/bin/env python3
"""Does a drawn path jump where it passes between Sun and planet? Every flight, at every change of centre, as the app draws it.

A flight's legs are Sun-centred or planet-centred, and a planet-centred one hangs on the planet we draw. If its data was made on
other planets, or two sources don't meet, the craft jumps there. The size: where the craft is 30 s after the change minus where
its motion on both sides would have taken it from 30 s before.

KNOWN lists the jumps there are, by name, with size and reason. A new one, or one that grew, fails. One that is gone or
shrank is named, so the list can follow. Nothing here is to be fixed by raising a number: the cause is found in the craft's audit.
"""
import glob
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

ROOT = os.path.dirname(HERE)
AU_KM = 149597870.7
LIMIT_KM = 10.0         # a jump under this is none: as near a planet as a path is asked to be there (pull_horizons.py)
DE118 = "not audited yet: file made on DE118 planets, planet-centred part hung on ours (tools/planet_tables.py converts it)"
UNKNOWN = "not audited yet, cause unknown"
KNOWN = {               # (flight, day, change): (km, why)
    ("juno", "2016-07-04", "Sun>Jupiter"): (3088874, UNKNOWN),
    ("galileo", "1995-12-07", "Sun>Jupiter"): (1354520, UNKNOWN),
    ("juice", "2031-07-20", "Sun>Jupiter"): (1069333, UNKNOWN),
    ("europa_clipper", "2030-04-11", "Sun>Jupiter"): (894420, UNKNOWN),
    ("voyager_2", "1989-08-22", "Sun>Neptune"): (13595, DE118),
    ("voyager_2", "1989-08-29", "Neptune>Sun"): (13595, DE118),
    ("voyager_2", "1986-01-21", "Sun>Uranus"): (5263, DE118),
    ("voyager_2", "1986-01-28", "Uranus>Sun"): (5261, DE118),
    ("voyager_2", "1981-08-22", "Sun>Saturn"): (1429, DE118),
    ("voyager_2", "1981-08-29", "Saturn>Sun"): (1435, DE118),
    ("voyager_2", "1979-07-06", "Sun>Jupiter"): (418, DE118),
    ("voyager_2", "1979-07-13", "Jupiter>Sun"): (424, DE118),
    ("voyager_1", "1980-11-10", "Sun>Saturn"): (1358, DE118),
    ("voyager_1", "1980-11-15", "Saturn>Sun"): (1352, DE118),
    ("voyager_1", "1979-03-02", "Sun>Jupiter"): (385, DE118),
    ("voyager_1", "1979-03-09", "Jupiter>Sun"): (382, DE118),
    ("pioneer_11", "1979-08-29", "Sun>Saturn"): (1209, DE118),
    ("pioneer_11", "1979-09-04", "Saturn>Sun"): (1200, DE118),
    ("pioneer_11", "1974-11-30", "Sun>Jupiter"): (354, DE118),
    ("pioneer_11", "1974-12-06", "Jupiter>Sun"): (337, DE118),
    ("pioneer_10", "1973-12-01", "Sun>Jupiter"): (340, DE118),
    ("pioneer_10", "1973-12-08", "Jupiter>Sun"): (340, DE118),
}
JS = """async ({ keys }) => {
  const E = await import('/engine/index.js'), g = async (p) => (await fetch(p)).json();
  E.setPlanetFixes(await g('/data/bodies/planet_fixes.json')); E.setMoonFixes(await g('/data/bodies/moon_fixes.json'));
  E.setSmallBodyFixes(await g('/data/bodies/small_body_fixes.json'));
  const out = [], s = 1 / 86400, xyz = (p) => { p = p && p.pos ? p.pos : p; return p ? (Array.isArray(p) ? p : [p.x, p.y, p.z]) : null; };
  for (const k of keys) {
    const f = await g('/data/flights/' + k + '.json');
    const legs = (f.legs || []).filter((l) => l.type !== 'gravity_assist' && l.departDate);     // markers have no path of their own
    if (!legs.length) continue;
    E.registerFlight(k, f);
    const centre = (l) => (l.type === 'planetocentric' ? l.primaryBody : 'Sun');
    for (let i = 1; i < legs.length; i++) {
      if (centre(legs[i - 1]) === centre(legs[i])) continue;
      const t = E.daysSinceJ2000(E.parseFlightDate(legs[i].departDate));
      out.push([k, legs[i].departDate.slice(0, 10), centre(legs[i - 1]) + '>' + centre(legs[i]), [-60, -30, 30, 60].map((q) => xyz(E.flightPositionAt(k, t + q * s)))]);
    }
  }
  return out;
}"""


def jump_km(p):
    """Four places 60 and 30 s before, 30 and 60 s after (AU): what is left of the middle step once the motion is taken off."""
    p = np.array(p) * AU_KM
    return float(np.linalg.norm(p[2] - p[1] - (p[1] - p[0] + p[3] - p[2])))


def judge(rows, known):
    """(what fails, what the list should drop or lower, how many measured) from [(flight, day, change, km or None)]."""
    bad, stale, seen = [], [], set()
    for flight, day, change, km in rows:
        k = flight, day, change
        size = known.get(k, (0, ""))[0]
        seen.add(k)
        if km is None:
            bad.append(f"{flight} {day} {change}: no position there")
        elif km > max(LIMIT_KM, size + max(1.0, 1e-5 * size)):          # the list has whole km
            bad.append(f"{flight} {day} {change}: jumps {km:,.0f} km, " + (f"{size:,} listed" if size else "not listed"))
        elif size and km < size - max(1.0, 1e-5 * size):
            stale.append(f"{flight} {day} {change}: {km:,.0f} km now, {size:,} listed")
    stale += [f"{' '.join(k)}: no such change any more" for k in known if k not in seen]
    return bad, stale


def main():
    # the measure and the rule themselves, on made-up numbers
    line = [[1 + q * 1e-7, 0, 0] for q in (-60, -30, 30, 60)]
    stepped = line[:2] + [[p[0], p[1] + 500 / AU_KM, 0] for p in line[2:]]
    k = ("x", "2000-01-01", "Sun>Jupiter")
    bad = []
    if not (jump_km(line) < 1e-3 and abs(jump_km(stepped) - 500) < 1e-3):
        bad.append("the measure doesn't see a made-up 500 km jump")
    if [len(judge([(*k, km)], known)[0]) for km, known in ((500, {}), (500, {k: (500, "")}), (520, {k: (500, "")}), (5, {}), (None, {}))] != [1, 0, 1, 0, 1]:
        bad.append("a new jump, a larger one, and a missing place must fail; a listed one must not")
    keys = [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(ROOT, "data", "flights", "*.json")))]
    rows = [(f, d, c, None if any(q is None for q in p) else jump_km(p)) for f, d, c, p in run_engine_js(JS, {"keys": keys})]
    new, stale = judge(rows, KNOWN)
    for f, d, c, km in sorted(rows, key=lambda r: -(r[3] or 0)):
        if km is not None:
            print(f"{km:12,.0f} km  {f} {d} {c}  {KNOWN.get((f, d, c), (0, ''))[1]}")
    print("\n".join(f"take it off the list, or lower it: {q}" for q in stale))
    print("\n".join(f"FAIL {q}" for q in bad + new))
    print(f"{len(keys)} flights, {len(rows)} changes between Sun and planet, {len(KNOWN)} jumps listed, {len(bad + new)} failed")
    return 1 if bad + new or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
