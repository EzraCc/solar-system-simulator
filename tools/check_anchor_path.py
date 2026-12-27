#!/usr/bin/env python3
"""Checks tools/anchor_path.py: the flyby geometry on made-up numbers, then New Horizons from three anchors (launch,
Jupiter, Pluto) against its Horizons fixes, which the solver never sees; the times it writes (New Horizons passes three
leap seconds) and each leg flown whole from them; and a made-up ion craft raising its orbit: the least thrust must be the
same from any start and whatever the engine's most; published facts it is fitted to must be reached from any start, and one
that can't be must be missed, not bend the path off its anchors. Results of the wider test, with real ion craft:
docs/fit-reports/anchor-paths.md.

    tools/.venv/bin/python tools/check_anchor_path.py
"""
import contextlib
import io
import json
import math
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import anchor_path as ap  # noqa: E402

NH = {"physical": {"mass": [{"t": "2006-01-19T19:00:00Z", "kg": 478.1, "kind": "known"}], "srp": {"cr": 1, "areaM2": 7}},
      "anchors": [{"id": "a1", "kind": "launch", "t": "2006-01-19T19:43:00Z", "body": "Earth", "distanceKm": 6590},
                  {"id": "a2", "kind": "flyby", "t": "2007-02-28T05:43:00Z", "body": "Jupiter", "distanceKm": 2304500, "marginKm": 500, "marginS": 60},
                  {"id": "a3", "kind": "flyby", "t": "2015-07-14T11:49:00Z", "body": "Pluto", "distanceKm": 13670, "marginKm": 100, "marginS": 60}],
      "burns": [{"t": "2006-01-30T19:00:00Z", "sizeMs": 18}]}
LIMIT = 0.001          # of the distance from the Sun; 0.0003 when this was written


def ring(r, f):
    """On a circle about the Sun, AU and AU/day."""
    v = 0.01720209895 / math.sqrt(r)
    return {"pos": [r * math.cos(f), r * math.sin(f), 0.0], "vel": [-v * math.sin(f), v * math.cos(f), 0.0]}


def ion(most):
    return {"physical": {"mass": [{"t": "2010-01-01T00:00:00Z", "kg": 500, "kind": "known"}]},
            "anchors": [{"id": "a1", "kind": "state", "t": "2010-01-01T00:00:00Z", **ring(1.2, 0)}, {"id": "a2", "kind": "state", "t": "2011-02-05T00:00:00Z", **ring(1.25, 5.0)}],
            "engine": {"isp": 3000, "on": [{"from": "2010-01-11T00:00:00Z", "to": "2011-01-26T00:00:00Z", "maxMn": most, "days": 30}]},
            "checks": [{"t": "2010-07-20T00:00:00Z", "ionSpeedMs": 300}, {"t": "2011-02-05T00:00:00Z", "xenonKg": 10}]}


def from_the_pad(ok):
    """A launch anchor with a pad, on a pad at the pole of made-up axes: the guess leaves from the published place and direction,
    and a path from elsewhere is told by how much, in margins."""
    q = {"azimuthDeg": 90.2, "azimuthMarginDeg": 2, "downrangeDeg": 12, "downrangeMarginDeg": 4}
    a = ap.Anchor({"id": "a", "kind": "launch", "distanceKm": 6578, "pad": q}, 0.0, {"p": [[1, 0, 0]] * 3, "gm": ap.GM_SUN / 332946.05 / ap.AU_KM ** 3 * ap.DAY ** 2})
    a.pad = tuple(np.array(v, float) for v in ([0.6, 0, 0.8], [0, 1, 0], [-0.8, 0, 0.6]))
    x = a.from_pad(3.8)
    down, az, turn = a.launch_angles(x)
    ok(f"from the pad: {down:.3f} degrees downrange, azimuth {az:.3f}, turned by {turn:.3f}, {np.linalg.norm(x[:3]):.3f} km/s",
       abs(down - 12) < 1e-6 and abs(az - 90.2) < 1e-6 and abs(turn) < 1e-6 and abs(np.linalg.norm(x[:3]) - 3.8) < 1e-9 and max(map(abs, a.pad_misses(x))) < 1e-6)
    a.a = {**a.a, "pad": {**q, "azimuthDeg": 86.2, "downrangeDeg": 20}}
    ok("a pad's miss is counted in its margins, with its sign", np.allclose(a.pad_misses(x), [-2, 2, 0], atol=1e-6))


def choice(ok):
    """A total misses about as much on either loop (the least thrust falls short); a distance is what tells them apart."""
    end = lambda name, au, cost, *misses: {"name": name, "ok": True, "cost": cost, "path": np.full((3, 3), au),
                                              "checks": [{"missShare": misses[0], "xenonKg": 10}, {"missShare": misses[1], "km": 1e8}]}  # noqa: E731
    wrong, half, right = end("wrong loop", 0.5, 1.0, -0.48, 0.31), end("right, not all the way down", 0.9, 1.3, -0.49, 0.01), end("right", 0.9001, 1.2, -0.50, 0.01)
    got = ap.choose([wrong, half, right])["name"]
    ok(f"the checks together choose the loop, then the least of the same path: {got}", got == "right")
    got = ap.choose([end("wrong loop", 0.5, 1.0, -0.15, 0.016), end("right", 0.9, 1.2, -0.18, 0.001)])["name"]
    ok(f"a total that every path misses doesn't hide a distance: {got}", got == "right")


def least_thrust(ok):
    first = None
    for most in (45, 60):                                          # neither binds: the least needs 37.5 mN at most
        P = ap.Path(ion(most), 5)
        if first is None:                                          # full thrust along the path: the rocket equation, whole and half way
            x = np.tile([0, 1.0, 0], P.size // 3)
            ve = 3000 * ap.G0
            half, whole = [most / 1000 * d * ap.DAY / ve for d in (190, 380)]
            got = P.check_misses(x)
            ok("published totals: speed change up to a date, xenon used", abs(got[0]["ours"] - ve * math.log(500 / (500 - half))) < 0.5
               and abs(got[1]["ours"] - whole) < 0.01 and abs(got[1]["missShare"] - (whole / 10 - 1)) < 1e-3)
        for name, push in (("from rest", [0, 0, 0]), ("from full thrust ahead", [0, 1, 0]), ("from full thrust sideways", [0, 0, -0.9])):
            P.phys = json.loads(json.dumps(P.doc["physical"]))
            x, r = P.solve(np.tile(np.array(push, float), P.size // 3), 40, lambda *_: None)
            path, ms = P.track(x, np.linspace(P.anchors[0].t, P.anchors[-1].t, 60))[:, :3], P.used(x)[0]
            first = first or (path, ms)
            far = np.linalg.norm(path - first[0], axis=1).max() * ap.AU_KM
            ok(f"least thrust, at most {most} mN, {name}: {ms:.1f} m/s, {far:,.0f} km from the first answer",
               P.settled and P.meets(r) and far < 1000 and abs(ms - first[1]) < 0.5)
        P.pool.shutdown()
    P = ap.Path(ion(25), 5)                                        # where it does bind: a limit, not a wall it sticks to
    x, r = P.solve(np.zeros(P.size), 40, lambda *_: None)
    ok(f"least thrust, at most 25 mN: meets, at {P.most_thrust(x):.2%} of it, and takes more than with no limit", P.meets(r) and P.most_thrust(x) < 1.001 and P.used(x)[0] > first[1])
    P.pool.shutdown()


def facts(ok):
    """Facts far from the least thrust (897 m/s, 188.1 million km from the Sun that day): many margins off. The path
    stopped short of them when a closing step took part in the pull, and when a total was followed by its slope."""
    def case(*checks):
        return {**ion(100), "checks": [{"t": "2010-07-20T00:00:00Z", "from": "Sun", "km": 5e8, "margin": 5e5}, *checks]}
    total, far = {"t": "2011-02-05T00:00:00Z", "ionSpeedMs": 1300, "margin": 0.5, "fit": True}, {"t": "2010-09-20T00:00:00Z", "from": "Sun", "km": 1.9e8, "margin": 5e4, "fit": True}
    try:
        ap.Path(case({k: v for k, v in total.items() if k != "margin"}), 1)
        ok("a fact to be fitted needs its margin", False)
    except SystemExit as e:
        ok(f"a fact to be fitted needs its margin: {e}", "margin" in str(e))
    P, first = ap.Path(case(total, far), 5), None
    for name, push in (("from rest", [0, 0, 0]), ("from full thrust sideways", [0, 0, -0.9])):
        P.phys = json.loads(json.dumps(P.doc["physical"]))
        x, r = P.solve(np.tile(np.array(push, float), P.size // 3), 40, lambda *_: None)
        path, got = P.track(x, np.linspace(P.anchors[0].t, P.anchors[-1].t, 60))[:, :3], P.check_misses(x)
        first = path if first is None else first
        off = np.linalg.norm(path - first, axis=1).max() * ap.AU_KM
        fit = [c["missMargins"] for c in got if c["use"] == "fitted"]
        ok(f"facts to fit, {name}: missed by {', '.join(f'{q:+.2f}' for q in fit)} margins, halves by {P.meet(r)[0]:.1f} km, {off:,.0f} km from the first answer",
           P.settled and P.meets(r) and len(fit) == 2 and max(map(abs, fit)) < 0.5 and off < 100000)
        ok("a fact not marked is held back, and doesn't pull", [c["use"] for c in got].count("held back") == 1 and abs([c for c in got if c["use"] == "held back"][0]["missMargins"]) > 100)
    P.pool.shutdown()
    P = ap.Path(case({**total, "ionSpeedMs": 700}), 5)             # less than the 897 that gets there
    x, r = P.solve(np.zeros(P.size), 40, lambda *_: None)
    ms = P.used(x)[0]
    ok(f"a total the craft can't get there with: the halves still meet ({P.meet(r)[0]:.1f} km), and it is missed: {ms:.0f} m/s for 200", P.meets(r) and ms > 400)
    P.pool.shutdown()


def main():
    bad = []

    def ok(what, good):
        print(("ok   " if good else "FAIL ") + what)
        if not good:
            bad.append(what)
    for mu in (398600.4, 0.0):
        body = {"p": [[1, 0, 0]] * 3, "gm": mu * ap.DAY ** 2 / ap.AU_KM ** 3}
        a = ap.Anchor({"kind": "flyby", "t": "", "distanceKm": 9000.0, "marginKm": 10}, 0.0, body)
        vin, vout = np.array([4.0, 1.0, 0.5]), np.array([3.0, 2.8, 0.3])
        x = a.start(vin, vout)
        _, p, v = a.state(x)
        r, u = (p - a.p) * ap.AU_KM, v * ap.KMS
        speed = np.sqrt(max(u @ u - 2 * mu / np.linalg.norm(r), 0))
        ok(f"flyby (GM {mu:g}): the distance, closest approach, and speed far away", abs(np.linalg.norm(r) - 9000) < 1e-3 and abs(r @ u) < 1e-3 * 9000 and abs(speed - np.linalg.norm(vout)) < 1e-6)
        if mu:
            ok("flyby: passes on the side that bends it from the way in to the way out", r @ (vout - vin) < 0)
    P = ap.Path(NH, 5)
    _, x0, ks = P.best_start(3, lambda *_: None)[0]
    P.use(ks)
    x, r = P.solve(x0, 40, lambda *_: None)
    ok(f"New Horizons: the halves meet ({P.meet(r)[0]:.0f} km)", P.meet(r)[0] < 1000)
    ok("the times it writes are the ones it was given, past three leap seconds", [P.iso(a.t) for a in P.anchors] == [a.a["t"] for a in P.anchors])
    a, i = P.anchors[1], P.at[1]                                   # as main() settles a flyby's time
    a.shift = round(x[i + 5] * 60) / ap.DAY
    x, r = P.solve(x, 12, lambda *_: None)
    whole = ap.report(P, x, r, types.SimpleNamespace(against=None), "check")
    ok(f"each leg flown whole from the written file reaches its far end ({', '.join(str(q) for q in whole['legsMissKm'])} km)", whole["met"])
    with open(os.path.join(ap.ck.ROOT, "data", "flights", "new_horizons.json")) as f:
        F = json.load(f)
    c = F["fixColumns"]
    rows = np.array([[q[c.index(k)] for k in ("tdbJd", "x", "y", "z")] for q in F["fixes"]], float)
    t = rows[:, 0] - 2451545.0
    keep = (t > P.anchors[0].t + 1) & (t < P.anchors[-1].t - 1)
    miss = np.linalg.norm(P.track(x, t[keep])[:, :3] - rows[keep, 1:], axis=1)
    share = miss / np.linalg.norm(rows[keep, 1:], axis=1)
    ok(f"New Horizons: {keep.sum()} Horizons fixes it never saw, at worst {miss.max() * ap.AU_KM:,.0f} km off, {share.max():.3%} of the distance from the Sun", keep.sum() > 8 and share.max() < LIMIT)
    with contextlib.redirect_stdout(io.StringIO()):
        P.pool.shutdown()
    from_the_pad(ok)
    choice(ok)
    least_thrust(ok)
    facts(ok)
    print(f"{len(bad)} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
