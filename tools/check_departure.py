#!/usr/bin/env python3
"""A calculated flight comes from Earth (engine/departure.js, 0.38.0): a flight with no trajectory data starts at a
calculated launch waypoint, 200 km up and already on its way out at the liftoff minute. Its departure model starts at
the launch site at that minute and joins the calculated path with no gap or jump, and is marked calculated; the
timeline names Earth. Hayabusa's first leg as tools/anchor_path.py made it (without the ion thrust), and the same path
cut into short legs. Flights from 'Earth' are not marked. (Their departures: tools/check_v2_render.py.)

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
T0, T1 = "2003-05-09T04:29:00Z", "2004-05-19T06:22:00Z"
START = {"fixedPos": [-0.673822769665, -0.751577790568, -2.22161e-05], "fixedVel": [0.01089010482158, -0.01568505616683, -0.00502583962898], "wp": "w1"}
SWINGBY = {"fixedPos": [-0.527866824725, -0.863304044994, 2.0926715e-05], "fixedVel": [0.0152623187753, -0.01450028487528, -0.00083681603821], "wp": "w2"}
FLIGHT = {"key": "made_up", "name": "Made up", "agencies": ["JAXA"], "physical": {},
          "legs": [{"type": "lambert", "model": "nbody", "estimate": True, "fromBody": START, "toBody": SWINGBY, "departDate": T0, "arrivalDate": T1},
                   {"type": "gravity_assist", "body": "Earth", "date": T1, "periapsisKm": 3725.0, "wp": "w2"}],
          "calculated": {"waypoints": [{"id": "w1", "t": T0, "kind": "launch", "body": "Earth"}, {"id": "w2", "t": T1, "kind": "flyby", "body": "Earth"}]}}

JS = r"""async ({ fixes, flights, cuts, site, real }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(fixes);
  const day = (iso) => E.daysSinceJ2000(E.parseFlightDate(iso)), d3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const path = (k, t) => { const p = E.flightPositionAt(k, t), e = E.getBodyPositionAtDays('Earth', t); return p.map((q, j) => (q - e[j]) * E.AU_KM); };
  const look = (k) => {
    const m = E.getDepartureModel(k, { site }), raw = E.getRaw(k);
    const out = { from: E.describeLegBody(E.legOrigin(raw, raw.legs[0])).name, line: E.flightProfileItems(k)[0].html,
      launchBody: E.flightEndpoints(raw).launchBody, targets: E.getFlightDestinations(k), model: !!m };
    if (!m) return out;
    const s = m.samples(), all = s.ascent.concat(s.flight), r = (p) => Math.hypot(p[0], p[1], p[2]);
    let fast = 0, low = Infinity, gap = 0;                    // km/s, over 5 s steps the whole way: a jump shows as speed
    for (let t = m.tL, p = m.posKm(t); t < m.tEnd;) {
      const u = Math.min(t + 5 / 86400, m.tEnd), q = m.posKm(u);
      if (u - t > 1e-9) fast = Math.max(fast, d3(p, q) / ((u - t) * 86400));
      low = Math.min(low, r(q)); t = u; p = q;
    }
    for (let i = 1; i < all.length; i++) gap = Math.max(gap, all[i - 1][0] - all[i][0]);
    const x = path(k, m.tEnd), v = E.getCraftVelocity(k, m.tEnd).au, e = E.planetVelocityAtDays('Earth', m.tEnd);
    const speed = Math.hypot(...v.map((q, j) => (q - e[j]) * E.AU_KM / 86400)), h = m.tEnd - 1e-4;
    return { ...out, kind: m.kind, calculated: m.calculated, vInf: m.vInfKmS, vInfPath: Math.sqrt(speed ** 2 - 2 * E.PLANET_META.Earth.gmKm3S2 / r(x)),
      late: (m.tL - day(raw.legs[0].departDate)) * 86400, start: { r: r(m.posKm(m.tL)), ...E.earthLatLon(m.posKm(m.tL), m.tL) },
      ends: [d3(all[0].slice(1), m.posKm(m.tL)), d3(all[all.length - 1].slice(1), x)], fast, low, gap, join: d3(m.posKm(m.tEnd), x),
      slower: d3(m.posKm(m.tEnd), m.posKm(h)) / 8.64 - speed, hours: (m.tEnd - m.tL) * 24, depart: (m.tDep - m.tL) * 1440, order: m.tL < m.tI && m.tI <= m.tDep && m.tDep < m.tEnd };
  };
  const out = {};
  for (const [k, f] of Object.entries(flights)) { E.registerFlight(k, f); out[k] = look(k); }
  // the same path with a waypoint some hours after launch
  for (const [k, hours] of Object.entries(cuts)) {
    const f = JSON.parse(JSON.stringify(flights.whole)), leg = f.legs[0], t = day(leg.departDate) + hours / 24, iso = E.dateFromDaysSinceJ2000(t).toISOString();
    const at = day(iso), mid = { fixedPos: E.flightPositionAt('whole', at), fixedVel: E.getCraftVelocity('whole', at).au, wp: 'w1b' };
    f.legs.splice(0, 1, { ...leg, toBody: mid, arrivalDate: iso }, { ...leg, fromBody: mid, departDate: iso });
    E.registerFlight(k, f); out[k] = look(k);
  }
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
    state, slow = copy.deepcopy(FLIGHT), copy.deepcopy(FLIGHT)
    state["calculated"]["waypoints"][0]["kind"] = "state"
    earth = [0.00922, -0.01174, 0.0]                                       # nearly Earth's own speed then: an orbit that falls back
    slow["legs"][0]["fromBody"]["fixedVel"] = [e + 0.9 * (v - e) for v, e in zip(START["fixedVel"], earth)]
    ok("the built index says which waypoint is the launch, and only a launch", app["launchWaypoint"] == {"id": "w1", "body": "Earth"}
       and launch_waypoint(state) is None and launch_waypoint({"legs": [{"type": "lambert", "fromBody": "Earth", "toBody": "Mars"}]}) is None)
    with open(os.path.join(HERE, "..", "data", "bodies", "planet_fixes.json")) as f:
        fixes = json.load(f)
    real = []
    for k in ("juno", "psp"):
        with open(os.path.join(HERE, "..", "data", "flights", k + ".json")) as f:
            real.append({"key": k, **json.load(f)})
    got = run_engine_js(JS, {"fixes": fixes, "flights": {"whole": FLIGHT, "app": app, "state": state, "slow": slow},
                             "cuts": {"cut at 1 h": 1, "cut at 6 h": 6}, "site": UCHINOURA, "real": real})
    for k in ("whole", "app", "cut at 1 h", "cut at 6 h"):
        r = got[k]
        ok(f"{k}: Earth, not a waypoint: {r['line'][:40]!r}, from {r['launchBody']}", r["from"] == r["launchBody"] == "Earth" and "from Earth to" in r["line"] and "Earth" in r["targets"])
        if not r["model"]:
            ok(f"{k}: a departure", False)
            continue
        ok(f"{k}: all of it marked calculated ({r['kind']})", r["calculated"] is True and (r["kind"] == "soi") == (k != "cut at 6 h"))
        s = r["start"]
        ok(f"{k}: on the pad at the liftoff minute ({s['lat']:.3f} N {s['lon']:.3f} E, r {s['r']:.1f} km, {r['late']:.1f} s off)",
           abs(s["r"] - 6371) < 0.5 and abs(s["lat"] - UCHINOURA["lat"]) < 0.01 and abs(s["lon"] - UCHINOURA["lon"]) < 0.01 and abs(r["late"]) < 0.01)
        ok(f"{k}: no jump and never underground (at most {r['fast']:.2f} km/s, lowest {r['low']:.1f} km; leaves orbit after {r['depart']:.0f} min)",
           r["fast"] < 13 and r["low"] > 6370.5 and r["order"] and r["gap"] <= 0)
        ok(f"{k}: joins on the way out ({r['hours']:.1f} h)", 5.99 < r["hours"] < (6.01 if k == "cut at 6 h" else 100))
        ok(f"{k}: meets the calculated path after {r['hours']:.1f} h ({r['join']:.4f} km; speed {1000 * r['slower']:+.0f} m/s)", r["join"] < 1 and max(r["ends"]) < 1 and abs(r["slower"]) < 1.5)
        ok(f"{k}: v-infinity {r['vInf']:.3f} km/s, the path's own there {r['vInfPath']:.3f}", k == "cut at 6 h" or abs(r["vInf"] / r["vInfPath"] - 1) < 0.02)
    ok("a waypoint that isn't a launch: no departure, and no body named", not got["state"]["model"] and got["state"]["from"] == "a recorded waypoint")
    ok("a start too slow to leave Earth: no departure, no error", not got["slow"]["model"])
    for f in real:
        ok(f"{f['key']}, from 'Earth': a departure without the mark", got[f["key"]] == {"model": True, "marked": False})
    print(f"{len(bad)} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
