#!/usr/bin/env python3
"""Checks tools/anchor_path.py: the flyby geometry on made-up numbers, then New Horizons from three anchors (launch,
Jupiter, Pluto) against its Horizons fixes, which the solver never sees. Results of the wider test, with an ion craft:
docs/fit-reports/anchor-paths.md.

    tools/.venv/bin/python tools/check_anchor_path.py
"""
import contextlib
import io
import json
import os
import sys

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
    print(f"{len(bad)} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
