#!/usr/bin/env python3
"""pull_horizons.py's own bookkeeping, offline: encounters found from a track, fix ids after a re-pull, and the spot check;
and fit_small_body_fixes.py's stays at a body, on made-up ones.

    tools/.venv/bin/python tools/check_pull_tool.py
"""
import datetime as dt
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clean_record as cr  # noqa: E402
import fit_small_body_fixes as fs  # noqa: E402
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


def burns():
    """Real numbers from STEREO-B's record (staging/stereo_b/scratch/steps.py, 2026-12-22)."""
    p2 = [[.026, -.007, -.027], [-.229, .009, .116], [.314, -.012, -.16], [1.761, -.071, -.907], [1.828, -.053, -.903], [1.156, -.002, -.512],
          [.213, .048, 0], [-.432, .066, .319], [.119, .492, -.426], [-.085, -.602, .477]]
    check(ph.burn_window(p2) == (2, 5), "a burn found among a perigee's noise: four 2-minute intervals of ten")
    check(ph.burn_window([[.3, 0, 0], [-.31, 0, 0], [.29, .1, 0]]) is None, "noise alone is no burn")
    k = lambda dv, gap: {"dvMs": [dv, 0, 0], "gapKm": gap}
    check(ph.is_join(k(.136, 671.1), 21600) and ph.is_join(k(53.19, 51993), 600), "a jump no burn can make is a join between files")
    check(not ph.is_join(k(11.65, .1), 21600) and not ph.is_join(k(.07, .4), 21600), "a burn and a momentum dump are not")
    js = ph.record_jumps("stereo_a")
    at = lambda a, b: ph.on_jump(js, hf.jd_utc(hf.utc(a)), hf.jd_utc(hf.utc(b)))
    check(at("2015-07-14T18:00:00Z", "2015-07-15T00:00:00Z") and at("2015-07-23T00:00:00Z", "2015-07-23T06:00:00Z"),
          "data check: a solution jump and a file join are no place for a burn")
    check(not at("2015-03-17T18:00:00Z", "2015-03-18T00:00:00Z") and not at("2026-09-01T12:00:00Z", "2026-09-01T14:00:00Z"),
          "data check: a momentum unload with no jump stays a burn")
    check(ph.record_jumps("no_such_craft") == [], "a craft not yet checked has no list")
    U, d = dt.timezone.utc, dt.datetime
    sp = [(d(2014, 9, 28, tzinfo=U), d(2016, 8, 30, tzinfo=U))]
    check([ph.fix_kind(d(y, 1, 1, tzinfo=U), None, sp) for y in (2014, 2015, 2017)] == ["tracked", "predicted", "tracked"]
          and ph.fix_kind(d(2017, 1, 1, tzinfo=U), d(2016, 1, 1, tzinfo=U), []) == "predicted", "predicted stretches and the fit-through date")
    two = [(d(2014, 6, 1, tzinfo=U), d(2016, 6, 1, tzinfo=U)), (d(2016, 9, 1, tzinfo=U), d(2018, 1, 1, tzinfo=U))]
    check([ph.fix_kind(d(y, m, 1, tzinfo=U), d(2014, 6, 1, tzinfo=U), two) for y, m in ((2014, 1), (2015, 1), (2016, 7), (2017, 1), (2019, 1))]
          == ["tracked", "predicted", "tracked", "predicted", "predicted"], "tracking between two predicted stretches, after the fit-through date")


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
    src = [{"id": i} for i in ("hz-96-sun-2026-12-22", "spk-96-sun-2026-12-20", "spk-96-sun-2026-12-23")]
    check(ph.source_kept("spk-96-sun-2026-12-31", src) == "spk-96-sun-2026-12-23" and ph.source_kept("spk-96-sun-2026-12-20", src) == "spk-96-sun-2026-12-20",
          "a burn fit cites a source the file has, also when a re-pull that changed no fix added none")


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


def clean():
    """What the placement takes from the data check (tools/clean_record.py), from the tracked flags alone."""
    e = lambda a, b, *flags, **kw: {"file": "f", "rows": [a, b], "flags": list(flags), **kw}  # noqa: E731
    ev = [e(5, 6, "possible-burn"), e(9, 10, "solution-jump"), e(12, 13, "possible-burn", dontInterpolate={})]
    st = [{"file": "f", "rows": r} for r in ([1, 5], [6, 9], [10, 12], [13, 20])]
    check([k["rows"] for k in cr.unbroken(ev, st)] == [[1, 9], [10, 12], [13, 20]],
          "the file is read straight through a plain burn, never across a jump or a stretch marked unsafe to interpolate")
    j = [(2459000.0, 2459000.1, 0.3, 0.35)]
    k = lambda jd, ms: {"t": hf.iso(hf.dt_of_jd_utc(jd)), "dvMs": [0, ms, 0]}  # noqa: E731
    ks = [k(2459000.05, 0.36), k(2459000.4, 3.6), k(2459002.0, 0.35)]
    check(ph.kicks_on_jumps(ks, j) == [ks[0]["t"]], "a modelled kick that is a position jump goes; a bigger burn beside it and one days away stay")
    jd = lambda s: hf.jd_utc(hf.utc(s))  # noqa: E731
    fit = [["2015-01-01T00:00:00Z", "2015-06-01T00:00:00Z"]]
    check([ph.in_refit(f, jd(a), jd(b)) for f, a, b in ((fit, "2015-03-01T00:00:00Z", "2015-03-01T06:00:00Z"),
           (fit, "2015-05-31T18:00:00Z", "2015-06-01T06:00:00Z"), (None, "2015-03-01T00:00:00Z", "2015-03-01T06:00:00Z"))] == [True, False, False],
          "no burn is added inside a stretch the thrust was fitted to end to end; one across its edge, or with no such stretch, is")
    check([ph.in_refit(fit, jd("2015-03-01T00:00:00Z"), jd("2015-03-01T06:00:00Z"), [t]) for t in ("2015-03-01T09:00:00Z", "2015-03-04T00:00:00Z")] == [False, True],
          "  but a real burn is fitted again within a day of a kick taken out of it for standing on a jump")
    off = ph.kicks_on_jumps([{"t": "2021-10-31T20:31:38Z", "dvMs": [0, .874, 0]}, {"t": "2023-02-16T23:58:52Z", "dvMs": [0, .023, 0]}], cr.jumps("bepicolombo"))
    check(off == ["2023-02-16T23:58:52Z"], "BepiColombo: the short ion firing of 2021-10-31 stays, the 2023-02-17 jump's step goes")
    near = [{"t": "2006-12-21T16:06:46Z", "dvMs": [2.9, -3.5, -10.1]}, {"t": "2006-11-14T16:13:11Z", "dvMs": [16.3, 11.6, 20.1]}]
    check(ph.kicks_on_jumps(near, cr.jumps("stereo_b"), days=0.05) == ["2006-12-21T16:06:46Z"],
          "STEREO-B: a fit that lands minutes beside a jump is the jump's step; A2+, with none near, is a burn")
    b = [hf.iso(hf.dt_of_jd_utc(q["jd0"]))[:10] for q in cr.burns("lucy")]
    check("2024-12-23" in b and "2025-01-24" in b, "Lucy's burn ten days after Earth is handed to the fit")
    ds1 = [{"t": "1999-05-27T19:59:28Z", "dvMs": [0.123, 0, 0]}, {"t": "1999-07-27T19:37:58Z", "dvMs": [3.418, 0, 0]}, {"t": "1999-11-04T23:58:56Z", "dvMs": [3.7985, 3.5263, 2.6024]}]
    check(ph.kicks_on_jumps(ds1, cr.jumps("deep_space_1")) == ["1999-11-04T23:58:56Z"],
          "Deep Space 1: a kick a day after a jump and of its size is the jump's step; a small one as near, and one farther off, stay")
    d = cr.jumps("dawn")
    check(len(d) > 100 and sum(q[3] == 0 for q in d) >= 8, "Dawn: the jumps low over Vesta and Ceres, where no velocity step is measured, are still jumps")
    # a craft with files made on older planets, and a gap left to our own flown path
    with tempfile.TemporaryDirectory() as folder:
        os.makedirs(os.path.join(folder, "old"))
        man = {"files": [], "cleaned": {"gaps": [{"from": "1981-09-21T23:59:08", "to": "1985-08-21T23:59:05", "path": "calculated"}, {"from": "1990-01-01T00:00:00", "to": "1990-02-01T00:00:00"}]}}
        t = ["1980-01-01T00:00:00", "1981-06-08T00:00:00", "1986-01-04T11:58:00"]
        flags = {"events": [{"file": "f", "flags": ["file-join"], "from": t[0], "to": t[0], "gapKm": 900.0, "dvMs": 5.0}], "stretches": [],
                 "onDE440": {"joins": [{"at": t[0], "gapKm": 1200.0, "dvMs": 6.0}, {"at": t[1], "gapKm": 0.001, "dvMs": 0.0}],
                             "files": [{"changes": [{"at": t[2], "leftMs": 0.03}, {"at": t[1], "leftMs": 0.0}]}]}}
        for name, x in (("files.json", man), ("flags.json", flags)):
            with open(os.path.join(folder, "old", name), "w") as f:
                json.dump(x, f)
        got = [(hf.iso(hf.dt_of_jd_utc(a))[:10], km, ms) for a, _, km, ms in cr.jumps("old", folder)]
        check(got == [("1980-01-01", 1200.0, 6.0), ("1986-01-04", 0.0, 0.03)],
              "files on older planets: a join counts as it is on DE440, and the speed step the conversion leaves is a break too, never a burn")
        gap = cr.calculated_gaps("old", folder)
        check([hf.iso(a)[:10] for a, _ in gap] == ["1981-09-21"], "only a gap marked calculated is left to our own path")
        was, cr.calculated_gaps = cr.calculated_gaps, lambda craft: gap

        def stopped(a, b):
            try:
                ph.across_gap("old", hf.utc(a), hf.utc(b))
            except SystemExit:
                return True
            return False
        try:
            check([stopped("1981-06-08T00:00:00Z", "1981-09-20T00:00:00Z"), stopped("1981-06-08T00:00:00Z", "1986-01-01T00:00:00Z"), stopped("1982-01-01T00:00:00Z", "1983-01-01T00:00:00Z")]
                  == [False, True, True], "a placement that runs over a calculated gap is stopped; one that ends before it isn't")
        finally:
            cr.calculated_gaps = was
    rough = type("P", (), {"is_approximate": lambda self, d: d < hf.utc("1979-06-04T00:00:00Z")})()
    legs = [{"type": "lambert", "arrivalDate": d, "toBody": {"fix": "f"}} for d in ("1979-01-01T00:00:00Z", "1979-07-01T00:00:00Z")]
    ph.mark_approximate(legs, rough)
    check([q.get("estimate") for q in legs] == [True, None], "legs from a file not fitted to tracking are drawn as an estimate, the others aren't")
    check(cr.jumps("no_such_craft") == [] and cr.burns("no_such_craft") == [], "a craft not yet checked has neither")


def stays():
    """A flight that stops at an asteroid: to the body, a gap, away again, and a last leg to where it ends."""
    d = [dt.datetime(2020, 1, n, tzinfo=dt.timezone.utc) for n in (1, 5, 20, 25)]
    iso = [hf.iso(q) for q in d]
    c = {"launchBody": "Earth", "launch": "2019-12-31T00:00:00Z", "arrive": {"body": "ceres", "t": "2020-01-28T00:00:00Z"},
         "stays": [{"body": "vesta", "last": iso[1], "arrive": "2020-01-08T00:00:00Z", "leave": "2020-01-17T00:00:00Z", "first": iso[2]}]}
    check(ph.stay_gaps(c) == [(d[1], d[2])] and ph.stay_gaps({}) == [], "a stay is a gap from the last sample before it to the first after")
    was = ph.PULL_ROWS.get("cruise")
    ph.PULL_ROWS["cruise"] = type("P", (), {"rows": {round((q - hf.EPOCH).total_seconds() * 1000): (q, 0, [1.0, 0.0, 0.0], [0.0, 0.01, 0.0]) for q in d}})
    try:
        track = type("T", (), {"p": [[hf.AU_KM, 0, 0]] * 4})
        legs = ph.build_cruise_flight({"legs": []}, {"cruise": c}, track, [0, 1, 2, 3], d, [], {}, coast={(0, 1), (2, 3)})["legs"]
    finally:
        ph.PULL_ROWS["cruise"] = was
    end = lambda b: b if isinstance(b, str) else "fix"  # noqa: E731
    got = [(end(q["fromBody"]), end(q["toBody"]), q["departDate"], q["arrivalDate"], q.get("model")) for q in legs]
    check(got == [("Earth", "fix", c["launch"], iso[0], None), ("fix", "fix", iso[0], iso[1], "nbody"),
                  ("fix", "vesta", iso[1], "2020-01-08T00:00:00Z", None), ("vesta", "fix", "2020-01-17T00:00:00Z", iso[2], None),
                  ("fix", "fix", iso[2], iso[3], "nbody"), ("fix", "ceres", iso[3], "2020-01-28T00:00:00Z", None)],
          "the legs around it name the body, and no leg spans the stay")


def body_stays():
    """What belongs to a stay, and a stay at a body only Horizons has, by a craft with no checked record."""
    at = lambda kind, start, end=None, body="rock": {"body": body, "kind": kind, "start": start, **({"end": end} if end else {})}  # noqa: E731
    whole = at("orbit", "2005-09-12", "2007-04-25")
    inside = [at("landing", "2005-11-19"), at("release", "2005-11-12"), at("observation", "2005-10-01", "2005-10-09"), at("landing", "2007-04-25")]

    def refused(*more):
        try:
            fs.split_stays([whole, *more])
        except SystemExit as e:
            return more[-1]["start"] in str(e)
        return False
    check(fs.split_stays([*inside, whole, at("flyby", "2004-01-01", body="other")]) == {"rock": whole},
          "landings, releases, and sightings between a stay's start and end belong to it")
    check(refused(at("flyby", "2005-09-11")) and refused(inside[0], at("ground", "2007-04-20", "2007-05-01")) and refused(at("orbit", "2008-01-01", "2008-02-01")),
          "a meeting, or part of one, outside the stay is refused by name")

    class Made(dict):
        """Horizons rows at any time asked for: a two-body path about the Sun from (p, v) at t0, swung by `swing` AU."""
        def __init__(self, p, v, t0, swing):
            super().__init__()
            self.of = lambda t: [q[0] for q in hf.propagate(np.array(p), np.array(v), np.array([t - t0]), fs.GM_SUN)]
            self.t0, self.swing = t0, swing

        def __contains__(self, t):
            return True

        def __getitem__(self, t):
            (p, v), u = self.of(t), (t - self.t0) / 40
            return p + self.swing * np.sin(u), v + self.swing / 40 * np.cos(u)

    start, end = hf.utc("2005-09-12"), hf.utc("2007-04-25")
    t0, said, was = hf.tdb_jd(start), [], (fs.local_states, fs.fetch, fs.log)
    fs.log = lambda *a: said.append(" ".join(map(str, a)))
    try:
        made = Made([1.2, 0.3, 0.02], [-0.003, 0.0145, 0.0003], t0, 3e-5)
        fs.local_states = lambda hid: (made, [])
        fs.fetch = None                             # nothing may be asked for
        w, rows, r, _ = fs.stay("no_such_craft", "Rock", start, end, 60, False, "1;", [])
        jd = np.array([q[0] for q in rows])
        off = max(np.linalg.norm(np.array(q[1:4]) - made[hf.tdb_jd(hf.EPOCH + dt.timedelta(days=q[0] - fs.J2000))][0]) for q in rows) * hf.AU_KM
        check(4 < len(rows) < 60 and 0.1 < r["maxRatio"] <= 1 and off < 0.01,
              f"a body from Horizons: {len(rows)} fixes hold the stay within 1e-5 r ({r['maxRatio']:.2f} of it), each at its own time (UT)")
        day = fs.J2000 + np.array([w["from"], *w["stay"], w["to"]]) - hf.jd_utc(start)
        check(-60.3 < day[0] <= -60 and day[1] == 0 and 60 <= day[3] - day[2] < 60.3 and abs(jd[0] - fs.J2000 - w["from"]) < 1e-6
              and abs(jd[-1] - fs.J2000 - w["to"]) < 1e-6, "its window runs from 60 days before arrival to 60 after departure, a fix at each end")
        check(all(any("no distance from a checked record" in q and f"on the way {s}:" in q and "1e-05 r" in q for q in said) for s in ("in", "out")),
              "a craft with no checked record: the bound is 1e-5 r on the way in and out, and the log says so")
        earth = run_engine_js("""async (t) => { const E = await import('/engine/index.js'); const s = E.computeStateVector(E.PLANET_ELEMENTS.Earth, t);
          return [s.pos, s.vel]; }""", t0 - fs.J2000)
        near = Made(np.array(earth[0]) + [0, 0, 1e5 / hf.AU_KM], np.array(earth[1]) + [0, 0, 5 * 86400 / hf.AU_KM], t0, 0)
        fs.local_states = lambda hid: (near, [])
        ts = fs.horizons_stay("1;", start - dt.timedelta(days=20), start + dt.timedelta(days=20), [])[0]
        gap = lambda d: np.diff(ts)[np.searchsorted(ts, t0 + d)] * 1440  # noqa: E731
        check([round(gap(d)) for d in (-15, 3, 0.2, 15)] == [360, 60, 5, 360], "a body that passes Earth is sampled hourly near it and every 5 minutes close in")
    finally:
        fs.local_states, fs.fetch, fs.log = was
    # a comet named by its designation, and its own law of gas (3I/ATLAS, from the header of its Horizons table)
    head = ("Target body name: ATLAS (C/2025 N1)               {source: JPL#55}\nCenter body name: Sun (10)\nReference frame : Ecliptic of J2000.0\n"
            "Output units    : AU-D\n   AMRAT=  0.   DT=  28.46531\n   A1= 4.618075847626E-8   A2= -9.559184908867E-9  A3= -8.294590115547E-9\n"
            "   ALN=  1.            NK=  0.       NM=  2.       NN=  0.       R0=  1.\nJDTDB, Calendar Date (TDB), X, Y, Z, VX, VY, VZ,\n****\n")
    row = "$$SOE\n2460983.500000000, A.D. 2025-Nov-04 00:00:00.0000, -1.36, -0.11, 0.079, -0.0088, 0.038, -0.0021,\n$$EOE\n"
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "a.txt"), "w") as f:
            f.write(head + row)
        with open(os.path.join(d, "b.txt"), "w") as f:
            f.write((head + row).replace("2025 N1", "2025 N10").replace("2460983.5", "2460984.5"))
        was, fs.HORIZONS = fs.HORIZONS, d
        try:
            check(list(fs.local_states("DES=C/2025 N1;CAP")[0]) == [2460983.5], "a comet's held rows are found by its designation, and no other comet's")
        finally:
            fs.HORIZONS = was
    p = fs.horizons_push(head)
    check(p["sun"] == {"alpha": 1, "r0": 1, "m": 2, "n": 0, "k": 0} and p["delay"] == 28.46531 and p["accel"][0] == 4.618075847626e-8
          and fs.horizons_push("A1= 1E-9 A2= 0. A3= 0. ALN= .1112620426 NK= 4.6142 NM= 2.15 NN= 5.093 R0= 2.808")["sun"] == "water-ice",
          "a comet's gas follows the law its Horizons header gives, the standard one by its name")
    check(fs.number_of("152830;") == "152830" and fs.number_of("DES=50602050;") == "DES=50602050", "numbered bodies are named as before")
    check(not cr.has_files("no_such_craft") and not cr.has_files("hayabusa") and cr.has_files("dawn"),
          "a craft with no check, or with no public file, has no record to measure from")


def plans():
    """A mission's own plan (--plan), its breaks and predicted stretches, held rows, and a record that ends coming down."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "plan.json")

        def read(plan):
            with open(path, "w") as f:
                json.dump(plan, f)
            try:
                return ph.plan_for("no_such_craft", path)
            except SystemExit as e:
                return str(e)
        plain = lambda x: json.loads(json.dumps(x))  # noqa: E731
        check(all(read(p) == {**plain(p), "cruise": {"zones": {}, **plain(p["cruise"])}} for p in ph.PLANS.values() if p.get("cruise")),
              "every entry of PLANS is also a valid plan file")
        c = {"start": "2020-01-01T00:00:00Z", "stop": "2020-03-01T00:00:00Z"}
        bad = [{"target": "-1", "cruise": {**c, "brakes": []}}, {"target": "-1", "cruise": {"start": c["start"]}}, {"cruise": c},
               {"target": "-1", "cruise": {**c, "launch": c["start"]}}]
        check(all(isinstance(read(p), str) for p in bad), "a plan with an unknown key, no stop, no target, or half a launch is refused")
        check(isinstance(read({"target": "-1", "cruise": c}), dict), "a plan needs no launch")
    # a made-up record, hourly, that jumps 50,000 km after its hour 100
    U, mu = dt.timezone.utc, hf.GM_KM3_S2["Sun"] * hf.SEC_PER_DAY ** 2 / hf.AU_KM ** 3
    ds = [dt.datetime(2020, 1, 1, tzinfo=U) + dt.timedelta(hours=k) for k in range(200)]
    jd = np.array([hf.jd_utc(d) for d in ds])
    pos, vel = (np.array(q) for q in hf.propagate(np.array([1.1, 0, 0]), np.array([0, 0.0165, 0.001]), jd - jd[0], mu))
    pos[101:, 1] += 5e4 / hf.AU_KM
    c = {"breaks": [{"t": hf.iso(ds[100] + dt.timedelta(minutes=50)), "why": "w"}], "predicted": [[hf.iso(ds[0]), hf.iso(ds[100] + dt.timedelta(minutes=50))]]}
    b = ph.find_breaks(c, ds, jd, pos, vel)
    check([(q["i0"], q["i1"]) for q in b] == [(100, 101)] and abs(b[0]["km"] - 5e4) < 100, f"a plan's break is found in the record itself ({b[0]['km']:,.0f} km)")
    spans = ph.predicted_spans(c, b)
    check([ph.fix_kind(ds[k], None, spans) for k in (0, 100, 101)] == ["predicted", "predicted", "tracked"], "the plan's predicted stretch ends at the break")
    try:
        ph.find_breaks({"breaks": [{"t": hf.iso(ds[50])}]}, ds, jd, pos, vel)
        check(False, "a break where the record has no jump is refused")
    except SystemExit:
        check(True, "a break where the record has no jump is refused")
    ph.BREAKS[:] = b
    check(ph.on_jump([q[:2] for q in ph.all_jumps("no_such_craft")], jd[100], jd[101]) and not ph.on_jump([q[:2] for q in ph.all_jumps("no_such_craft")], jd[50], jd[51]),
          "no burn may stand at a plan's break")
    ph.BREAKS.clear()

    # held rows: as received, on TDB; steps no finer than they are
    t0 = dt.datetime(2009, 1, 26, 4, 25, tzinfo=U)
    table = [(t0 + dt.timedelta(hours=k), False, [1.0 + k, 0.0, 0.0, 0.0, 0.01, 0.0]) for k in range(48)]
    was, asked = (cr.C.held_tables, cr.checked, cr.manifest_path, hf.Pull.fetch), []
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "t.txt")
        for name, x in (("t.txt", "head $$SOE"), ("files.json", json.dumps({"horizonsId": -130, "horizonsRevised": "x", "trackedThrough": "2010-01-01"}))):
            with open(os.path.join(folder, name), "w") as f:
                f.write(x)
        cr.C.held_tables, cr.checked, cr.manifest_path = lambda *a: [(path, "head $$SOE", table)], lambda *a: {}, lambda *a: os.path.join(folder, "files.json")
        hf.Pull.fetch = lambda self, a, b, step: asked.append(step)
        try:
            p = cr.HeldPull("no_such_craft", "-130")
            a, z = t0, t0 + dt.timedelta(hours=47)
            p.fetch(a, z, "6 h")
            ts, _, x, _ = p.arrays()
            check(len(ts) == 48 and not asked and abs((a - ts[0]).total_seconds() - 66.18) < 0.02 and list(x[:3, 0]) == [1, 2, 3],
                  "held Horizons rows answer a 6-hour request, each at its own UTC (TDB less 66.18 s) and as received")
            p.fetch(a, z, "10 m")
            check(asked == ["10 m"], "a finer step than we hold is asked for as usual")
        finally:
            cr.C.held_tables, cr.checked, cr.manifest_path, hf.Pull.fetch = was

    # coming down on Earth: the record ends 20,000 km from it
    ts = [9000 + k / 4 for k in range(40)]
    e = run_engine_js("""async (ts) => { const E = await import('/engine/index.js');
      E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
      return ts.map((t) => E.computeStateVector(E.PLANET_ELEMENTS.Earth, t).pos); }""", ts)
    down = [[q[0], q[1], q[2] + (2e4 + 5 * 86400 * (ts[-1] - t)) / hf.AU_KM] for t, q in zip(ts, e)]
    i = pe.arrival(ts, down)
    near = (down[i][2] - e[i][2]) * hf.AU_KM
    check(0 < i < 39 and near < 2.7e6 and (down[i - 1][2] - e[i - 1][2]) * hf.AU_KM > 2.5e6, f"a record that ends coming down: inside Earth's 1% sphere from {near:,.0f} km on")
    ds = [hf.dt_of_jd_utc(hf.J2000_JD + t) for t in ts]
    jd = [hf.jd_utc(d) for d in ds]
    k = ph.arrival_from(ds, jd, np.array(down), kicks=True)
    check(abs(ph.arrival_from(ds, jd, np.array(down)) - i) <= 1 and i + 10 < k and abs(jd[-1] - jd[k] - 1.5) <= 0.25,
          "  its burns are fitted until 1.5 days before the end, not only until that sphere (JUICE's of 2030-06-24, 13 months before Jupiter)")
    check(pe.arrival(ts[:i], down[:i]) == i, "a record that ends outside every planet's: nothing left out")


plans()
encounters()
stays()
body_stays()
burns()
clean()
ids()
spots()
for body in pe.PLANETS + ("Moon",):
    if not all(body in d for d in (hf.HZ_BODY, hf.HZ_CENTRE, hf.GM_KM3_S2, hf.RADIUS_KM)):
        check(False, f"{body} has its Horizons id, mass, and radius")
print(f"failed: {failed}")
sys.exit(1 if failed else 0)
