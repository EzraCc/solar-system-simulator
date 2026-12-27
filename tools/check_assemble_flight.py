#!/usr/bin/env python3
"""tools/assemble_flight.py on a made-up mission, without network: a stay at Vesta, a calculated way out under thrust, and
two Horizons stretches with a break between them. What it joins, what it keeps of each piece, and what it refuses.

    tools/.venv/bin/python tools/check_assemble_flight.py
"""
import copy
import datetime as dt
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assemble_flight as af  # noqa: E402
import check_schema2  # noqa: E402
import coast_kicks as ck  # noqa: E402
import horizons_fit as hf  # noqa: E402
import thrust_model as tm  # noqa: E402
import thrust_refit as tr  # noqa: E402

BAD = []
NOW = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
ARRIVE, LEAVE, MEET, JUMP, LAST = "2011-07-20T00:00:00Z", "2012-07-01T00:00:00Z", "2012-08-10T00:00:00Z", "2012-09-10T00:00:00Z", "2012-10-10T00:00:00Z"


def ok(what, good):
    print(("ok   " if good else "FAIL ") + what)
    if not good:
        BAD.append(what)


def day(t, n):
    return hf.iso(hf.utc(t) + dt.timedelta(days=n))


def fly(eng, phys, t0, pos, vel, t1):
    models = [m for _, _, m in tr.load_models(phys.get("thrust") or {})]
    P, V = tr.fly(eng, phys, hf.tdb_jd(hf.utc(t0)), pos, vel, [hf.tdb_jd(hf.utc(t1))], [tr.join(models)])
    return P[0][0].tolist(), V[0][0].tolist()


def coast(a, b, key, **more):
    end = lambda s: {"fixedPos": s[2], "fixedVel": s[3], key: s[0]}  # noqa: E731
    return {"type": "lambert", "model": "nbody", **more, "fromBody": end(a), "toBody": end(b), "departDate": a[1], "arrivalDate": b[1]}


def mission(eng, folder):
    """The pieces' files, and pieces.json's contents."""
    small = json.load(open(os.path.join(hf.ROOT, "data", "bodies", "small_body_fixes.json")))
    at = lambda t: eng.page.evaluate("""async ([small, t]) => { const E = await import('/engine/index.js'); E.setSmallBodyFixes(small);
        const s = E.missionSmallBodyState('vesta', t); return [s.pos, s.vel]; }""", [small, hf.engine_days(hf.utc(t))])  # noqa: E731
    point = lambda t, kg: {"t": t, "kg": kg, "kind": "calculated", "how": "made up"}  # noqa: E731
    arc = lambda t, n, mn: {"tRef": t, "on": [[t, day(t, n)]], "thrustMn": [mn], "alphaDeg": [10.0], "betaDeg": [0.0]}  # noqa: E731
    out = {"mass": [point(LEAVE, 800), point(day(LEAVE, 20), 795)], "srp": {"cr": 1.3, "areaM2": 40},
           "thrust": {"frame": "rtn", "arcs": [arc(day(LEAVE, 1), 19, 60.0)], "kicks": [], "isp": 3000, "source": "calculated", "tool": "tools/anchor_path.py"}}
    back = {"mass": [point(day(MEET, 5), 780)], "srp": {"cr": 1.5, "areaM2": 30},
            "thrust": {"frame": "rtn", "arcs": [arc(day(MEET, 8), 6, 45.0)], "kicks": [], "isp": 3100, "source": "derived", "tool": "tools/thrust_refit.py", "commit": "0" * 12}}
    p0, v0 = at(LEAVE)
    p1, v1 = fly(eng, out, LEAVE, p0, v0, MEET)
    p2, v2 = fly(eng, back, MEET, p1, v1, JUMP)
    j = [p2[0] + 5e5 / hf.AU_KM, p2[1], p2[2]]                          # another solution: 500,000 km away
    after = day(JUMP, 1 / 1440)
    p3, v3 = fly(eng, back, after, j, v2, LAST)
    way = [("w-leave", LEAVE, p0, v0), ("w-meet", MEET, p1, v1)]
    fixes = [("s001", MEET, p1, v1), ("s002", JUMP, p2, v2), ("s003", after, j, v2), ("s004", LAST, p3, v3)]
    calc = {"tool": "anchor_path.py@" + "0" * 12, "met": True, "legsMissKm": [0.0], "xenonKg": 5, "physical": out,
            "waypoints": [{"id": i, "t": t, "pos": p, "vel": v, "kind": "state", "generator": "check"} for i, t, p, v in way],
            "legs": [coast(*way, "wp", estimate=True)]}
    placed = {"key": "x", "sources": [{"id": "hz-1", "type": "horizons", "target": "-1"}], "frame": {"centre": "Sun", "axes": "ecliptic J2000"},
              "fixColumns": hf.FIX_COLUMNS, "fixes": [[i, t, hf.tdb_jd(hf.utc(t)), *p, *v, "hz-1", "tracked"] for i, t, p, v in fixes],
              "legs": [coast(fixes[0], fixes[1], "fix"), coast(fixes[2], fixes[3], "fix")], "physical": back,
              "calculated": {"engine": "x", "tool": "pull_horizons.py@" + "0" * 12, "forceModel": "f", "tolerances": {"a": 1}, "generated": "now",
                             "fixColumns": ["id", "why", "horizonDays"], "fixes": [[f[0], "seam", 1.0] for f in fixes], "legColumns": ["leg", "maxKm", "timingS", "ratio"],
                             "legs": [[0, 1.0, 0.0, 0.1], [1, 1.0, 0.0, 0.1]],
                             "breaks": [{"fixes": ["s002", "s003"], "from": JUMP, "to": after, "km": 5e5, "ms": 0, "why": "two solutions"}]}}
    files = {"calc": calc, "placed": placed, "base": {"key": "x", "name": "X", "legs": ["old"], "color": "#fff"}}
    spec = {"key": "x", "flight": os.path.join(folder, "base.json"), "modelNote": "n",
            "pieces": [{"kind": "stay", "body": "vesta", "from": ARRIVE, "to": LEAVE, "source": "s"}, {"kind": "calculated", "file": os.path.join(folder, "calc.json")},
                       {"kind": "horizons", "file": os.path.join(folder, "placed.json")}]}
    return files, spec


class Kept:
    """An open engine that assemble() doesn't close."""
    def __init__(self, eng):
        self.eng = eng

    def __enter__(self):
        return self.eng

    def __exit__(self, *a):
        return False


def main():
    with ck.Engine() as eng, tempfile.TemporaryDirectory() as folder:
        files, spec = mission(eng, folder)

        def run(change=None):
            """The file, or why it stopped. change(files, spec) alters a copy."""
            fs, sp = copy.deepcopy(files), copy.deepcopy(spec)
            if change:
                change(fs, sp)
            for k, v in fs.items():
                with open(os.path.join(folder, k + ".json"), "w") as f:
                    json.dump(v, f)
            try:
                return af.assemble(sp, "0" * 12, Kept(eng), NOW)[0]
            except SystemExit as e:
                return str(e)

        def refused(what, words, change):
            got = run(change)
            ok(f"{what}: refused", isinstance(got, str) and words in got)
            if not (isinstance(got, str) and words in got):
                print("     ", got if isinstance(got, str) else "it wrote a file")

        d = run()
        if isinstance(d, str):
            ok("the pieces go together: " + d, False)
            return
        ok("a stay, a calculated leg, and two coasts in time order", [(g["type"], g.get("estimate", False)) for g in d["legs"]]
           == [("loiter", False), ("lambert", True), ("lambert", False), ("lambert", False)] and d["legs"][0] == {"type": "loiter", "location": "vesta", "departure": LEAVE})
        ok("it passes the schema check", not check_schema2.check("x", d))
        ok("the rest of the flight file is kept, and its old path isn't", d["name"] == "X" and d["color"] == "#fff" and "old" not in d["legs"])
        ok("the record's break stays a break", [b["from"] for b in d["calculated"]["breaks"]] == [JUMP] and d["legs"][2]["arrivalDate"] != d["legs"][3]["departDate"])
        ok("the pull's measured legs point at the legs they became", [r[0] for r in d["calculated"]["legs"]] == [2, 3])
        m = d["physical"]["mass"]
        ok("each stretch keeps its own mass, with a step between", [q["kg"] for q in m if q["t"] == MEET] == [795, 780] and m == sorted(m, key=lambda q: q["t"]))
        a = d["physical"]["srp"]
        ok("and its own light pressure", a["cr"] == 1.3 and [q["m2"] for q in a["areaM2"] if q["t"] == MEET] == [40, round(30 * 1.5 / 1.3, 6)])
        t = d["physical"]["thrust"]
        ok("and its own thrust, with the tool that made it", len(t["arcs"]) == 2 and [p["tool"] for p in t["parts"]] == ["tools/anchor_path.py", "tools/thrust_refit.py"]
           and [q["isp"] for q in t["ispBy"]] == [3000, 3100])

        got = eng.page.evaluate("""async (raw) => { const E = await import('/engine/index.js');
          E.registerFlight('x', { ...raw, legs: raw.legs.slice(0, 1) }); return E.getFlightDestinations('x'); }""", d)
        ok("the app counts a stay at an asteroid as a place the flight goes", got == ["Vesta (4)"])

        def early(f, s):
            t = day(MEET, -0.3 / 86400)
            f["placed"]["fixes"][0][1], f["placed"]["legs"][0]["departDate"] = t, t
        d = run(early)
        m = [] if isinstance(d, str) else [hf.utc(q["t"]) for q in d["physical"]["mass"]]
        ok("two files a part of a second apart meet, and the mass stays in time order", m and m == sorted(m))

        def move(piece, key, t):
            return lambda f, s: s["pieces"][piece].update({key: t})
        refused("a stay that ends after the craft left", "overlap", move(0, "to", day(LEAVE, 2)))
        refused("a gap nobody declared", "declare it in gaps", move(0, "to", day(LEAVE, -2)))
        gap = {"from": day(LEAVE, -2), "to": LEAVE, "why": "unknown"}
        d = run(lambda f, s: (move(0, "to", day(LEAVE, -2))(f, s), s.update(gaps=[gap])))
        ok("a declared gap is written down, not filled", not isinstance(d, str) and d["calculated"]["breaks"][0]["kind"] == "gap" and len(d["legs"]) == 4)
        refused("a declared gap that isn't there", "isn't there", lambda f, s: s.update(gaps=[gap]))

        def aside(f, s):
            for w in (f["calc"]["waypoints"][1], f["calc"]["legs"][0]["toBody"]):
                k = "pos" if "pos" in w else "fixedPos"
                w[k] = [w[k][0] + 900 / hf.AU_KM, *w[k][1:]]
        refused("two pieces 900 km apart where they meet", "km apart", aside)
        d = run(lambda f, s: (aside(f, s), s.update(breaks=[{"t": MEET, "why": "w"}])))
        ok("declared, the jump is written down and neither end moves", not isinstance(d, str) and abs(d["calculated"]["breaks"][0]["km"] - 900) < 5
           and d["legs"][1]["toBody"]["fixedPos"] != d["legs"][2]["fromBody"]["fixedPos"])

        def hidden(f, s):
            f["placed"]["calculated"]["breaks"] = []
        refused("a hole inside a pull that its plan didn't declare", "hole", hidden)

        def across(f, s):
            x = f["placed"]
            x["legs"].insert(1, {"type": "lambert", "fromBody": {k: v for k, v in x["legs"][0]["toBody"].items() if k != "fixedVel"},
                                 "toBody": {k: v for k, v in x["legs"][1]["fromBody"].items() if k != "fixedVel"}, "departDate": JUMP, "arrivalDate": day(JUMP, 1 / 1440)})
        refused("a leg drawn across a jump", "across a jump", across)

        def off(f, s):
            f["calc"]["physical"]["thrust"]["arcs"] = []
        refused("a calculated leg that doesn't reach its end", "misses its far end", off)
        refused("a path whose halves don't meet", "not a path", lambda f, s: f["calc"].update(met=False))

        def late(f, s):
            f["calc"]["physical"]["thrust"]["arcs"][0]["on"].append([day(MEET, 1), day(MEET, 2)])
        refused("thrust outside its own stretch", "outside its own stretch", late)
        refused("two axes for one thrust", "axes", lambda f, s: f["placed"]["physical"]["thrust"].update(frame="inertial"))
        refused("light pressure with no place in one file", "light pressure differs", lambda f, s: f["placed"]["physical"].update(srp={"beta": 0.01}))
        refused("a waypoint id used twice", "two pieces", lambda f, s: f["placed"]["calculated"].update(waypoints=[f["calc"]["waypoints"][1]]))
        wrong = copy.deepcopy(run())
        wrong["legs"][1]["toBody"]["fixedPos"][0] += 1e-6
        ok("schema: a leg that ends off its waypoint is caught", any("waypoints[w-meet].pos" in e for e in check_schema2.check("x", wrong)))
        wrong["legs"][1]["toBody"]["wp"] = "w-none"
        ok("schema: a waypoint that isn't there is caught", any("'w-none' not found" in e for e in check_schema2.check("x", wrong)))

    p = [{"sources": [{"id": "hz-1", "a": 1}], "fixes": [["s001"], ["s002"]], "legs": [{"fix": "s002"}]},
         {"sources": [{"id": "hz-1", "a": 2}], "fixes": [["s001", "hz-1"], ["s003", "hz-1"]], "legs": [{"fix": "s001", "note": "from s001 on"}]}]
    src = af.unique(p)
    ok("ids two pieces share: the later one's change, everywhere", [s["id"] for s in src] == ["hz-1", "hz-1-2"] and p[0]["legs"][0]["fix"] == "s002"
       and p[1]["fixes"] == [["s004", "hz-1-2"], ["s003", "hz-1-2"]] and p[1]["legs"][0] == {"fix": "s004", "note": "from s004 on"})
    m = tm.in_order(tm.Model([{"tRef": 5.0, "on": [[9, 10], [2, 3]], "mag": [1.0], "alpha": [], "beta": []}, {"tRef": 1.0, "on": [[0, 1]], "mag": [1.0], "alpha": [], "beta": []}], []))
    ok("thrust intervals a fit moved past each other come out in time order", [a["on"] for a in m.arcs] == [[[0, 1]], [[2, 3], [9, 10]]])


if __name__ == "__main__":
    main()
    print(f"{len(BAD)} failed" if BAD else "all passed")
    sys.exit(1 if BAD else 0)
