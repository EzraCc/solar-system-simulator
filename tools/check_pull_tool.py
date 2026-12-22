#!/usr/bin/env python3
"""pull_horizons.py's own bookkeeping, offline: encounters found from a track, fix ids after a re-pull, and the spot check.

    tools/.venv/bin/python tools/check_pull_tool.py
"""
import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_fit as hf  # noqa: E402
import planet_encounters as pe  # noqa: E402
import pull_horizons as ph  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

failed = 0


def check(ok, text):
    global failed
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {text}")


def encounters():
    """Straight lines past Venus and Mercury at known distances, 20 km/s, sampled every 6 h."""
    js = """async (jobs) => { const E = await import('/engine/index.js');
      E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
      return jobs.map(([n, ts]) => ts.map((t) => E.computeStateVector(E.PLANET_ELEMENTS[n], t).pos)); }"""
    cases = [("Venus", 9000, 1.5e6, True), ("Venus", 9100, 3.0e6, True), ("Venus", 9200, 1.2e7, False), ("Mercury", 9300, 1.0e5, True)]
    grids = [[t0 + k / 4 for k in range(-40, 41)] for _, t0, _, _ in cases]
    where = run_engine_js(js, [[c[0], g] for c, g in zip(cases, grids)])
    for (body, t0, km, want), ts, q in zip(cases, grids, where):
        pos = [[p[0] + 20 * 86400 * (t - t0) / hf.AU_KM, p[1], p[2] + km / hf.AU_KM] for t, p in zip(ts, q)]
        got = [e for e in pe.closest_passes(ts, pos) if e["body"] == body]
        ok = (len(got) == 1 and got[0]["i"] == 40 and abs(got[0]["km"] - km) < 1) if want else not got
        check(ok, f"{body} passed at {km:,.0f} km: {'found at closest approach' if want else 'too far to count'}")
        # the same pass cut off at closest approach is no approach (a launch, or the end of the record)
        if want:
            check(not [e for e in pe.closest_passes(ts[40:], pos[40:]) if e["body"] == body], f"  a track starting there: no {body} encounter")


def fix(fid, day, x=1.0, **kw):
    return {"id": fid, "t": hf.iso(dt.datetime(2020, 1, day, tzinfo=dt.timezone.utc)), "pos": [x, 0.0, 0.0], "vel": [0.0, 0.01, 0.0],
            "source": "s", "kind": "tracked", "_target": "-1", **kw}


def ids():
    old = [fix("f001", 1), fix("f002", 5), fix("f003", 9)]
    new = [fix(ph.fix_id("f", 1), 1), fix(ph.fix_id("f", 2), 3), fix(ph.fix_id("f", 3), 9, 1.001)]     # day 5 gone, day 3 new
    m = ph.final_ids(old, new)
    check(m == {"f001~": "f001", "f002~": "f004", "f003~": "f003"}, f"a re-pull keeps the ids of known fixes and gives a new one a free id: {m}")
    legs = ph.with_ids([{"fromBody": {"fix": "f001~"}, "toBody": {"fix": "f002~"}}, {"toBody": {"fix": "f003"}}], m)
    check(legs == [{"fromBody": {"fix": "f001"}, "toBody": {"fix": "f004"}}, {"toBody": {"fix": "f003"}}], "the legs follow, and legs kept from before are untouched")
    check(ph.with_ids({"f002~": "coast from f001~ to f003~"}, m) == {"f004": "coast from f001 to f003"}, "so do keys and running text")
    merged, rep = ph.merge_fixes(old, ph.with_ids(new, m), "2026-01-01")
    by = {f["id"]: f for f in merged}
    check(len(by) == len(merged) == 4 and by["f004"]["t"] == new[1]["t"] and by["f003"]["history"][0]["pos"] == [1.0, 0.0, 0.0],
          "merged: no id twice, and a moved fix keeps its old values in history")


def spots():
    class Pull:
        rows = {}
    old = [fix(f"f{d:03d}", d) for d in range(1, 11)]
    for f in old:
        d = hf.utc(f["t"])
        Pull.rows[round((d - hf.EPOCH).total_seconds() * 1000)] = (d, 0, [1.0 + (1e-6 if f["id"] == "f010" else 0), 0.0, 0.0], [0, 0, 0])
    r = ph.spot_check(old, [fix("f001~", 1)], "-1", Pull, 4, 1.0)
    check(r["checked"] == 4 and r["of"] == 9 and [m["id"] for m in r["moved"]] == ["f010"] and abs(r["moved"][0]["movedKm"] - 149.6) < 0.1,
          f"the spot check finds the kept fix that moved: {r['moved']}")


encounters()
ids()
spots()
for body in pe.PLANETS + ("Moon",):
    if not all(body in d for d in (hf.HZ_BODY, hf.HZ_CENTRE, hf.GM_KM3_S2, hf.RADIUS_KM)):
        check(False, f"{body} has its Horizons id, mass, and radius")
print(f"failed: {failed}")
sys.exit(1 if failed else 0)
