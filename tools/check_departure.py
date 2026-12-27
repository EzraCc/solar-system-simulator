#!/usr/bin/env python3
"""A calculated flight comes from Earth (engine/departure.js, 0.38.0): a flight with no trajectory data starts at a
calculated launch waypoint, the injection onto its way out, minutes after liftoff. Its departure climbs from the pad
straight to that waypoint, with no parking orbit, no gap, and no jump, and is marked calculated; the timeline names Earth.
Hayabusa's first leg as tools/anchor_path.py made it from the pad (without the ion thrust), against two facts it was not
fitted to: it had injected and left when Goldstone heard it 23 minutes after liftoff (JAXA), so it must be above Goldstone's
horizon then. A waypoint that can't be one climb from the pad gets no departure. Flights from 'Earth' are not marked.
(Their departures: tools/check_v2_render.py.)

    tools/.venv/bin/python tools/check_departure.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_v2_data import launch_waypoint  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

UCHINOURA = {"lat": 31.2519, "lon": 131.0792, "name": "Uchinoura"}
GOLDSTONE = {"lat": 35.4, "lon": -116.9}
LIFTOFF, T0, T1 = "2003-05-09T04:29:25Z", "2003-05-09T04:36:55Z", "2004-05-19T06:22:00Z"
START = {"fixedPos": [-0.67377700755, -0.751617200394, 8.945526e-06], "fixedVel": [0.00620209692353, -0.0103065148081, -0.00134550105146], "wp": "w1"}
SWINGBY = {"fixedPos": [-0.527866597553, -0.863307197241, 1.8434087e-05], "fixedVel": [0.01531558969458, -0.01424071772735, -0.00200980201556], "wp": "w2"}
FLIGHT = {"key": "made_up", "name": "Made up", "agencies": ["JAXA"], "physical": {},
          "legs": [{"type": "lambert", "model": "nbody", "estimate": True, "fromBody": START, "toBody": SWINGBY, "departDate": T0, "arrivalDate": T1},
                   {"type": "gravity_assist", "body": "Earth", "date": T1, "periapsisKm": 3725.0, "wp": "w2"}],
          "calculated": {"waypoints": [{"id": "w1", "t": T0, "liftoff": LIFTOFF, "kind": "launch", "body": "Earth"}, {"id": "w2", "t": T1, "kind": "flyby", "body": "Earth"}]}}

JS = r"""async ({ fixes, flights, site, goldstone, real }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(fixes);
  const day = (iso) => E.daysSinceJ2000(E.parseFlightDate(iso)), r = (p) => Math.hypot(...p), d3 = (a, b) => r(a.map((q, j) => q - b[j]));
  const path = (k, t) => { const p = E.flightPositionAt(k, t), e = E.getBodyPositionAtDays('Earth', t); return p.map((q, j) => (q - e[j]) * E.AU_KM); };
  const up = (p, t) => {                                      // degrees above Goldstone's horizon
    const g = E.earthSurfaceDir(goldstone.lat, goldstone.lon, t), q = p.map((x, j) => x - 6371 * g[j]);
    return Math.asin(q.reduce((n, x, j) => n + x * g[j], 0) / r(q)) * 180 / Math.PI;
  };
  const look = (k) => {
    const m = E.getDepartureModel(k, { site }), raw = E.getRaw(k), ends = E.flightEndpoints(raw);
    const out = { from: E.describeLegBody(E.legOrigin(raw, raw.legs[0])).name, line: E.flightProfileItems(k)[0].html,
      launchBody: ends.launchBody, launchDate: ends.launchDate, targets: E.getFlightDestinations(k), model: !!m };
    if (!m) return out;
    const s = m.samples(), t0 = m.tL, at = (min) => t0 + min / 1440, all = [];
    for (let t = m.tL; t < m.tEnd; t += 1 / 86400) all.push(m.posKm(t));
    all.push(m.posKm(m.tEnd));
    let fast = 0;
    for (let i = 1; i < all.length - 1; i++) fast = Math.max(fast, d3(all[i], all[i - 1]));      // km/s: a jump shows as speed
    return { ...out, kind: m.kind, calculated: m.calculated, azimuth: m.launchAzimuthDeg, minutes: (m.tEnd - m.tL) * 1440,
      late: (m.tL - day(raw.launchWaypoint ? raw.launchWaypoint.liftoff : raw.calculated.waypoints[0].liftoff)) * 86400,
      start: { r: r(all[0]), ...E.earthLatLon(all[0], m.tL) }, low: Math.min(...all.map(r)), fast,
      join: d3(m.posKm(m.tEnd), path(k, m.tEnd)), drawn: [s.ascent.length, s.flight.length],
      next: d3(path(k, m.tEnd + 1 / 86400), m.posKm(m.tEnd)), horizon: [15, 23].map((q) => up(path(k, at(q)), at(q))), high: r(path(k, at(23))) - 6371 };
  };
  const out = {};
  for (const [k, f] of Object.entries(flights)) { E.registerFlight(k, f); out[k] = look(k); }
  for (const f of real) { E.registerFlight(f.key, f); const m = E.getDepartureModel(f.key, { site }); out[f.key] = { model: !!m, marked: m && 'calculated' in m }; }
  return out;
}"""


def main():
    bad = []

    def ok(what, good):
        print(("ok   " if good else "FAIL ") + what)
        if not good:
            bad.append(what)

    app = {**{k: v for k, v in FLIGHT.items() if k != "calculated"}, "launchWaypoint": launch_waypoint(FLIGHT)}      # as the app has it
    made = {k: copy.deepcopy(FLIGHT) for k in ("state", "no liftoff", "late", "wrong place")}
    made["state"]["calculated"]["waypoints"][0]["kind"] = "state"
    del made["no liftoff"]["calculated"]["waypoints"][0]["liftoff"]
    made["late"]["calculated"]["waypoints"][0]["liftoff"] = "2003-05-09T03:00:00Z"
    made["wrong place"]["calculated"]["waypoints"][0]["liftoff"] = "2003-05-09T04:29:25Z"
    ok("the built index says which waypoint is the launch, and only a launch", app["launchWaypoint"] == {"id": "w1", "body": "Earth", "liftoff": LIFTOFF}
       and launch_waypoint(made["state"]) is None and launch_waypoint({"legs": [{"type": "lambert", "fromBody": "Earth", "toBody": "Mars"}]}) is None)
    with open(os.path.join(HERE, "..", "data", "bodies", "planet_fixes.json")) as f:
        fixes = json.load(f)
    real = []
    for k in ("juno", "psp"):
        with open(os.path.join(HERE, "..", "data", "flights", k + ".json")) as f:
            real.append({"key": k, **json.load(f)})
    away = made.pop("wrong place")
    give = {"fixes": fixes, "flights": {"whole": FLIGHT, "app": app, **made}, "site": UCHINOURA, "goldstone": GOLDSTONE, "real": real}
    got = run_engine_js(JS, give)
    got["wrong place"] = run_engine_js(JS, {**give, "flights": {"away": away}, "site": {"lat": 28.5, "lon": -80.6, "name": "elsewhere"}, "real": []})["away"]
    for k in ("whole", "app"):
        r = got[k]
        ok(f"{k}: Earth, not a waypoint: {r['line'][:40]!r}, from {r['launchBody']}, {r['launchDate']}",
           r["from"] == r["launchBody"] == "Earth" and "from Earth to" in r["line"] and "Earth" in r["targets"] and r["launchDate"] == LIFTOFF)
        if not r["model"]:
            ok(f"{k}: a departure", False)
            continue
        s = r["start"]
        ok(f"{k}: on the pad at liftoff ({s['lat']:.3f} N {s['lon']:.3f} E, r {s['r']:.1f} km, {r['late']:.1f} s off)",
           abs(s["r"] - 6371) < 0.5 and abs(s["lat"] - UCHINOURA["lat"]) < 0.01 and abs(s["lon"] - UCHINOURA["lon"]) < 0.01 and abs(r["late"]) < 0.01)
        ok(f"{k}: straight up and out in {r['minutes']:.1f} min, no parking orbit, azimuth {r['azimuth']:.1f} (published 90.2), all marked calculated",
           r["kind"] == "injection" and r["calculated"] is True and abs(r["minutes"] - 7.5) < 0.01 and abs(r["azimuth"] - 90.2) < 2 and r["drawn"][0] > 20 and r["drawn"][1] == 0)
        ok(f"{k}: no gap where the path begins ({r['join']:.4f} km; {r['next']:.1f} km in the next second), at most {r['fast']:.1f} km/s, never underground",
           r["join"] < 0.01 and 10 < r["next"] < 12 and r["fast"] < 12 and r["low"] > 6370.5)
        ok(f"{k}: {r['horizon'][1]:.0f} degrees over Goldstone's horizon at 23 min, {r['high']:.0f} km up ({r['horizon'][0]:.0f} at 15 min)", r["horizon"][1] > 0 > r["horizon"][0])
    ok("a waypoint that isn't a launch: no departure, and no body named", not got["state"]["model"] and got["state"]["from"] == "a recorded waypoint")
    ok("no liftoff time, 97 minutes after it, or another continent's pad: no departure, no error", not any(got[k]["model"] for k in ("no liftoff", "late", "wrong place")))
    for f in real:
        ok(f"{f['key']}, from 'Earth': a departure without the mark", got[f["key"]] == {"model": True, "marked": False})
    print(f"{len(bad)} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
