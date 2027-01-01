#!/usr/bin/env python3
"""tools/unknown_force.py on made-up tracks: it finds a push that was there, with its time, size, and direction, and refuses
where there was none. Offline.

    tools/.venv/bin/python tools/check_unknown_force.py
"""
import datetime as dt
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coast_kicks as ck  # noqa: E402
import horizons_fit as hf  # noqa: E402
import planet_encounters as pe  # noqa: E402
import unknown_force as uf  # noqa: E402

T0 = dt.datetime(2010, 3, 1, tzinfo=dt.timezone.utc)
POS, VEL = [1.2, 0.9, 0.05], [-0.0085, 0.0112, 0.0004]        # 1.5 AU from the Sun, far from every planet, AU and AU/day
DAYS, STEP_H = 120, 6
SRP = {"mass": [{"t": "2010-01-01T00:00:00Z", "kg": 1000, "kind": "known"}], "srp": {"cr": 1.3, "areaM2": [{"t": "2010-01-01T00:00:00Z", "m2": 20}]}}
TRACK = r"""async ({ physical, ts, pos, vel }) => {
  const C = await import('/engine/coastlegs.js'), T = await import('/engine/time.js'), PF = await import('/engine/planetfixes.js');
  const t = ts.map((iso) => { const d = T.daysSinceJ2000(T.parseFlightDate(iso)); return d + PF.ttMinusUtcSeconds(d) / 86400; });
  const F = C.coastForces({ physical }, { type: 'lambert', model: 'nbody' });
  const table = C.planetTable(t[0] - 1, t[t.length - 1] + 1, C.PLANET_TABLE_DAYS, true, F.bodies), P = [pos], V = [vel];
  for (let i = 1; i < t.length; i++) { const r = C.integrateCoast({ ...F, t0: t[i - 1], pos: P[i - 1], vel: V[i - 1], t1: t[i], table }), k = r.ts.length - 1; P.push([...r.P[k]]); V.push([...r.V[k]]); }
  return { P, V };
}"""
failed = 0


def check(ok, text):
    global failed
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {text}")


def at(d):
    return T0 + dt.timedelta(days=d)


def track(eng, physical):
    ds = [at(k * STEP_H / 24) for k in range(DAYS * 24 // STEP_H + 1)]
    r = eng.page.evaluate(TRACK, {"physical": physical, "ts": [hf.iso(d) for d in ds], "pos": POS, "vel": VEL})
    return ds, np.array(r["P"]), np.array(r["V"])


def coast(eng, physical, tr, jumps=()):
    return uf.Coast(eng.page, physical, *tr, hf.Bounds(mode="event"), jumps)


def search(eng):
    here = lambda t: hf.engine_days(at(t))  # noqa: E731
    plain = track(eng, SRP)
    path = coast(eng, SRP, plain).path
    r = coast(eng, SRP, plain).explain(5)
    check(r["missKmBefore"] < 1 and not r["explained"], "a record our forces explain already: no push")

    dv = np.array([0.1, -0.25, 0.12])
    stepped = track(eng, uf.add(SRP, [{"form": "step", "frame": "rtn", "t0": here(40.2), "t1": here(40.2), "a": dv}], path))
    r = coast(eng, SRP, stepped).explain(5)
    p = r["pushes"][0] if r["pushes"] else {"form": "none", "t0": 0, "a": dv * 0}
    check(r["explained"] and p["form"] == "step" and abs(p["t0"] - here(40.2)) < 1.5 and np.linalg.norm(p["a"] - dv) < 0.03 and r["ofBoundLeftOut"] < 0.2,
          f"a step of 0.294 m/s on day 40.2: found on day {p['t0'] - here(0):.1f}, {np.linalg.norm(p['a']):.3f} m/s, from the rows of half the time")
    j = hf.jd_utc(at(40.4))
    r = coast(eng, SRP, stepped, [(j, j + 0.25, 100.0, 0.3)]).explain(5)
    check(not r["explained"] and "jump" in r["why"], f"  the same step 5 hours before a position jump: refused ({r['why'][:60]})")

    a = np.array([6e-8, -7e-8, 4e-8])
    true = {"form": "steady", "frame": "inertial", "t0": here(25), "t1": here(90), "a": a}
    held = track(eng, uf.add(SRP, [true], path))
    r = coast(eng, SRP, held).explain(5)
    p = r["pushes"][0] if r["pushes"] else {**true, "form": "none"}
    check(r["explained"] and p["form"] == "steady" and p["frame"] == "inertial" and np.linalg.norm(p["a"] - a) < 0.1 * np.linalg.norm(a)
          and abs(p["t0"] - here(25)) < 4 and abs(p["t1"] - here(90)) < 4,
          f"a steady push fixed in space, days 25 to 90: found from day {p['t0'] - here(0):.0f} to {p['t1'] - here(0):.0f}, {np.linalg.norm(p['a']):.2e} m/s2 of {np.linalg.norm(a):.2e}")
    check(r["explained"] and r["numbers"] == 5 < uf.FIX_NUMBERS and r["records"][0]["cause"] == "not known" and r["records"][0]["kind"] == uf.KIND,
          "  with 5 numbers, fewer than the midway fix's 6, and no cause named")
    burning = {**SRP, "thrust": {"frame": "rtn", "kicks": [], "arcs": [{"tRef": hf.iso(at(50)), "on": [[hf.iso(at(30)), hf.iso(at(80))]], "thrustMn": [0.0], "alphaDeg": [0.0], "betaDeg": [0.0]}]}}
    r = coast(eng, burning, held).explain(5)
    check(not r["explained"] and "own engine is on" in r["why"], f"  not while the craft's own engine is on: it may be an error in the thrust ({r['why'][:60]})")
    check(not coast(eng, SRP, held).explain(3)["explained"], "  not with fewer numbers allowed than a push has")

    ds, P, V = plain
    moved = P.copy()
    moved[len(ds) // 2 + 1:] += np.array([3000.0, 3000.0, 0]) / hf.AU_KM
    r = coast(eng, SRP, (ds, moved, V)).explain(5)
    check(r["missKmBefore"] > 1000 and not r["explained"], f"a record that jumps, with nothing in its speed: not explained ({r['why'][:70]})")

    wrong = uf.add(SRP, [{"form": "step", "frame": "rtn", "t0": here(40.2), "t1": here(40.2), "a": dv}], path)
    for q in wrong["thrust"]["kicks"]:
        q["kind"] = "step"
    r = coast(eng, wrong, plain).explain(5)
    check(not r["explained"] and "undoes our own burn" in r["why"], "a burn of ours that never was: said so, not cancelled by a second push")

    # beside a planet
    js = """async (ts) => { const E = await import('/engine/index.js'), P = E.PLANET_ELEMENTS.Earth;
      return ts.map((t) => E.computeStateVector(P, t).pos); }"""
    e = np.array(eng.page.evaluate(js, [hf.engine_days(d) for d in ds]))
    out = np.array([[0, 0, (1e5 + 5 * 86400 * k * STEP_H / 24) / hf.AU_KM] for k in range(len(ds))])
    pos = e + out
    c = coast(eng, SRP, (ds, pos, np.gradient(pos, STEP_H / 24, axis=0)))
    km = 5 * 86400 * (c.windows[0][0] - here(0)) if c.windows else 0
    far = (2 * hf.GM_KM3_S2["Earth"] * pe.POS_KM / (pe.A_TOL / 1000)) ** (1 / 3)
    check(len(c.windows) == 1 and far * 0.98 < km < far * 1.06, f"leaving Earth: no push before {km / 1e6:.1f} million km (its encounter distance is {far / 1e6:.1f})")
    return path


def stored(path):
    phys = {**SRP, "thrust": {"frame": "rtn", "kicks": [{"t": "2010-03-20T00:00:00Z", "dvMs": [1, 0, 0], "kind": "step", "timeFrom": "residuals"}], "kickFit": {"count": 1}},
            "thermal": {"own": [{"t": "2010-03-05T00:00:00Z", "accMs2": [1e-9, 0, 0]}, {"t": hf.iso(at(50)), "accMs2": [2e-9, 0, 0]}]}}
    d = lambda x: hf.engine_days(at(x))  # noqa: E731
    pushes = [{"form": "step", "frame": "rtn", "t0": d(70), "t1": d(70), "a": np.array([.1, 0, 0])},
              {"form": "steady", "frame": "earth", "t0": d(40), "t1": d(60), "a": np.array([0, 3e-8, 0])}]
    one = uf.add(phys, pushes, path)
    check(uf.without(one) == phys and uf.without(uf.add(one, [{**pushes[1], "t0": d(45), "t1": d(80)}], path)) == phys,
          "pushes put in and taken out again: the craft's own forces as they were, burns and heat")
    check(uf.without(uf.add(SRP, pushes, path)) == SRP and uf.without(SRP) == SRP, "  also where it had none")
    own = one["thermal"]["own"]
    val = lambda x: np.array([q["accMs2"] for q in own if q["t"] <= hf.iso(at(x))][-1])  # noqa: E731
    check(np.allclose(val(39.9), [1e-9, 0, 0]) and np.allclose(val(60.1), [2e-9, 0, 0]) and 2.5e-8 < np.linalg.norm(val(50.5)) < 3.5e-8,
          "a steady push acts between its start and end only, on top of the craft's own heat")
    first = uf.add(SRP, pushes[1:], path)["thermal"]["own"][0]
    check(first["accMs2"] == [0, 0, 0], "  and not before its start (the engine holds the first value back in time)")


def fixes():
    asked = []
    def attempt(i, j, lo, hi):
        asked.append((i, j, lo, hi))
        return {"explained": (i, j) in ((1, 1),) or (i, j, lo, hi) == (0, 0, -1, 2), "at": (lo, hi)}
    good, left = uf.replace_run(3, attempt)
    check(asked[0] == (0, 2, -1, 3) and [q[:2] for q in good] == [(0, 0), (1, 1)] and [q["at"] for q in left] == [(-1, 3)],
          "a run of midway fixes: all at once first, then fewer; what is left is tried again over its longer coast")
    g = lambda a, b: {"model": "nbody", "fromBody": {"fix": a}, "toBody": {"fix": b}}  # noqa: E731
    f = {"legs": [g("a", "m1"), g("m1", "m2"), g("m2", "b"), g("b", "c"), g("c", "m3"), g("m3", "d")],
         "calculated": {"provisional": [{"fix": x} for x in ("m1", "m2", "m3")]}}
    check(uf.runs(f) == [["a", "m1", "m2", "b"], ["c", "m3", "d"]], "the runs of midway fixes in a flight file")


with ck.Engine() as engine:
    stored(search(engine))
    if engine.errors:
        check(False, "engine page errors: " + "; ".join(engine.errors))
fixes()
print(f"failed: {failed}")
sys.exit(1 if failed else 0)
