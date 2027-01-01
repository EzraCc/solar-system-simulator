#!/usr/bin/env python3
"""What the app shows from liftoff until a craft leaves Earth, to put beside the published launch: when it lifts off, how
long it waits in a parking orbit, when it leaves, and where it meets its own path. No network, changes nothing.

    tools/.venv/bin/python tools/launch_report.py psp stereo_a      one or more flights (keys in data/flights/)

A flight file with `launch.directInjection.t` (the rocket went straight out; when its last burn ended) climbs to that moment.
For the rest, the engine's departure (engine/departure.js) is a model: a 10-minute climb, then a 200 km parking orbit until the craft
leaves. With known points near Earth it leaves where its own path was lowest (engine 0.43.0), which falls inside the published burn, or
within a minute of it, on every flight compared. Without them the wait follows from geometry, not from a source, and one of nearly a whole turn (about 88
minutes) usually means the real craft went straight out: the point to leave from lay just behind the end of the climb.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_v2_data import AGENCY_FALLBACK, flight_agencies  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

DATA = os.path.join(HERE, "..", "data")
TURN_MIN = 88.5               # one turn at 200 km
NEAR_TURN = 0.75              # a wait longer than this share of a turn is called out
JS = r"""async ({ planets, small, table, flights }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(planets); E.setSmallBodyFixes(small);
  const iso = (t) => E.dateFromDaysSinceJ2000(t).toISOString().slice(0, 19) + 'Z', out = {};
  for (const f of flights) {
    E.registerFlight(f.key, f);
    const m = E.getDepartureModel(f.key, { table });
    out[f.key] = m && { kind: m.kind, liftoff: iso(m.tL), timeCase: m.timeCase, site: m.site.name, siteCase: m.siteCase, azimuthDeg: m.launchAzimuthDeg,
      climbMin: (m.tI - m.tL) * 1440, waitMin: Math.max(0, Math.min(m.tDep, m.tEnd) - m.tI) * 1440, leaves: iso(Math.min(m.tDep, m.tEnd)), leavesMin: (Math.min(m.tDep, m.tEnd) - m.tL) * 1440, leavesKm: Math.hypot(...m.posKm(Math.min(m.tDep, m.tEnd))) - E.PLANET_META.Earth.radiusKm,
      joins: iso(m.tJoin ?? m.tEnd), joinsHours: ((m.tJoin ?? m.tEnd) - m.tL) * 24, workedBack: 'c3KmS2' in m,
      onHours: m.stretches ? (m.tEnd - m.tL) * 24 : null, notes: m.notes };
  }
  return out;
}"""


def load(*path):
    with open(os.path.join(DATA, *path)) as f:
        return json.load(f)


def report(keys):
    # the agencies as the app has them, plain names from its index: they choose the launch site. An audited file's own
    # `agencies` are entries with roles, which the engine doesn't read: with those a flight would leave from the equator
    names = flight_agencies()
    flights = [{**load("flights", k + ".json"), "agencies": names.get(k) or [AGENCY_FALLBACK[k]] * (k in AGENCY_FALLBACK), "key": k} for k in keys]
    return run_engine_js(JS, {"planets": load("bodies", "planet_fixes.json"), "small": load("bodies", "small_body_fixes.json"),
                              "table": load("catalog", "launch_sites.json"), "flights": flights})


def near_turn(r):
    return bool(r) and r["waitMin"] > NEAR_TURN * TURN_MIN


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flights", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    got = report(a.flights)
    for k, r in got.items():
        if not r:
            print(f"{k}: no departure from Earth is shown")
            continue
        print(f"{k}: liftoff {r['liftoff']} ({r['timeCase']}), {r['site']} ({r['siteCase']})" + (f", azimuth {r['azimuthDeg']:.0f}" if r.get("azimuthDeg") is not None else ""))
        print(f"  climb {r['climbMin']:.1f} min, wait in parking orbit {r['waitMin']:.1f} min, leaves at {r['leaves']} ({r['leavesMin']:.1f} min after liftoff, {r['leavesKm']:,.0f} km up)")
        print(f"  meets its own path at {r['joins']} ({r['joinsHours']:.2f} h, {r['kind']})" + "".join(f"\n  note: {n}" for n in r["notes"]))
        if r["onHours"]:
            print(f"  then through its known points under Earth's pull until {r['onHours']:.1f} h")
        if near_turn(r) and not r["workedBack"]:
            print("  LONG WAIT: nearly a whole turn. Did it really coast that long, or go straight out? Find a source.")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(got, f, indent=1)


if __name__ == "__main__":
    main()
