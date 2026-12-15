#!/usr/bin/env python3
"""Options for the main belt in the n-body core, against JPL Horizons: a record.

The adopted model (tools/check_nbody_horizons.py, run +mb): Ceres, Vesta,
Pallas and Hygiea tracked; DE440's other 339 asteroids as two rigid rings
about the Sun (engine `rings`, tools/fit_belt_rings.py). Alternatives tried
on 2026-12-14 and not adopted (user: the few km they save are under a
second of along-track timing over 45 years, not worth the extra Horizons
data, bodies and run time). Kept so the choice can be re-made:

  rings          the adopted model.
  point rings    the same two rings as 36 point masses each, orbiting the
                 barycentre: the belt responds to Jupiter and pulls back
                 (a rigid ring can't).
  point, Sun     the point rings started about the Sun instead.
  10 + rings     also track the next six by DE440 GM, each over 1% of the
                 343's mass: (511) Davida, (704) Interamnia, (52) Europa,
                 (87) Sylvia, (15) Eunomia, (3) Juno; rings for the other 333.
  10, no rings   the ten alone.

All runs: the Sun's 1PN term, Earth's J2-J5, DE440's Kuiper belt ring;
RKF 7(8), tol 1e-13; 1955-2041 from Horizons states at 2000-01-01 TDB.

    tools/.venv/bin/python tools/check_nbody_belt_options.py [--md PATH]
"""
import argparse
import datetime as dt
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_nbody_horizons as C  # noqa: E402
import fit_belt_rings as F  # noqa: E402

NAMES = {511: "Davida", 704: "Interamnia", 52: "Europa", 87: "Sylvia", 15: "Eunomia", 3: "Juno"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", default=os.path.join(ROOT, "docs", "fit-reports", "nbody-belt.md"))
    args = ap.parse_args()
    ma, _ = F.de440_asteroids()
    extra = {f"A{n}": f"{n};" for n in F.NEXT_SIX}
    truth, eph = {}, {}
    for name, hid in {**C.HZ, **C.HZ_AST, **extra}.items():
        truth[name], eph[name] = C.hz_states(hid)
    jd = np.array([r[0] for r in truth["Sun"]])
    k0 = int(np.argmin(np.abs(jd - C.EPOCH_JD)))
    gm = {n: g / C.KM3S2 for n, g in C.GM.items()}
    gm.update(C.GM_AST)
    gm.update({f"A{n}": ma[f"MA{n:04d}"] for n in F.NEXT_SIX})

    def st(n):
        return {"name": n, "gm": gm[n], "pos": truth[n][k0][1], "vel": truth[n][k0][2]}

    def shaped(bs):
        return [{**b, "zonal": {"R": C.EARTH_RE_KM / C.AU_KM, "J": C.EARTH_J, "pole": C.EARTH_POLE}} if b["name"] == "Earth"
                else b for b in bs]

    def belt(bs, g, rings):
        return [{**b, "rings": [{"a": a, "gm": g * f, "pole": [0, 0, 1]} for a, f in rings]} if b["name"] == "Sun" else b
                for b in bs]

    def points(g, rings, about_sun=False):
        inner = sum(gm[n] for n in ("Sun", "Mercury", "Venus", "Earth", "Moon", "Mars"))
        out = sum((C.ring(g * f, inner, a, C.RING_N, f"mb{a:.3f}-") for a, f in rings), [])
        if about_sun:
            s = st("Sun")
            out = [{**b, "pos": [b["pos"][j] + s["pos"][j] for j in range(3)],
                    "vel": [b["vel"][j] + s["vel"][j] for j in range(3)]} for b in out]
        return out

    four = {"MA0001", "MA0002", "MA0004", "MA0010"}
    ten = four | {f"MA{n:04d}" for n in F.NEXT_SIX}
    g4, r4 = F.rings_for(four)
    g10, r10 = F.rings_for(ten)
    a4 = shaped([st(n) for n in C.HZ] + [st(n) for n in C.HZ_AST])
    a10 = a4 + [st(n) for n in extra]
    kb = C.ring(C.RING_N * C.DE440_RING_POINT, sum(b["gm"] for b in a4))
    one = {"method": "rkf78", "tol": 1e-13, "relativity": True}
    runs = [("rings", belt(a4, g4, r4) + kb), ("point rings", a4 + kb + points(g4, r4)),
            ("point, Sun", a4 + kb + points(g4, r4, True)), ("10 + rings", belt(a10, g10, r10) + kb),
            ("10, no rings", a10 + kb)]
    res = C.run_engine_js(C.JS, {"ts": list(jd - C.EPOCH_JD),
                                 "runs": [{"id": i, "bodies": b, "record": list(C.HZ), "opts": one} for i, b in runs]})

    T = {n: np.array([r[1] for r in truth[n]]) for n in truth}
    V = {n: np.array([r[2] for r in truth[n]]) for n in truth}
    planets = [n for n in C.HZ if n != "Sun"]
    err, secs = {}, {}
    for i, _ in runs:
        P = {k: np.array(v) for k, v in res[i]["pos"].items()}
        for n in planets:
            ref = "Earth" if n == "Moon" else "Sun"
            e = np.linalg.norm((P[n] - P[ref]) - (T[n] - T[ref]), axis=1) * C.AU_KM
            speed = np.linalg.norm(V[n] - V[ref], axis=1) * C.AU_KM / C.SEC
            err[i, n] = (e.max(), e[0], e[-1])
            secs[i, n] = (e / speed).max()

    fmt = C.fmt
    lines = [f"# Main belt options in the n-body core (engine {C.ENGINE})", "",
             f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} by `tools/check_nbody_belt_options.py`. A record of models "
             "tried and not adopted; the adopted one is `rings` (also run +mb in `docs/fit-reports/nbody.md`).", "",
             "All runs: the Sun's 1PN term, Earth's J2-J5, DE440's Kuiper belt ring; Ceres, Vesta, Pallas and Hygiea tracked; "
             "RKF 7(8) from Horizons states at 2000-01-01 TDB, 1955-2041. Asteroid states: Horizons ("
             + ", ".join(f"({n}) {NAMES[n]} {eph[f'A{n}']}" for n in F.NEXT_SIX) + "); GMs: DE440 header.", "",
             "- **rings** (adopted): DE440's other 339 asteroids as two rigid rings about the Sun "
             f"({r4[0][0]:.3f} AU with {r4[0][1]:.1%}, {r4[1][0]:.3f} AU), `tools/fit_belt_rings.py`.",
             "- **point rings**: the same rings as 36 orbiting point masses each, about the barycentre; **point, Sun**: started "
             "about the Sun.",
             "- **10 + rings**: also tracking the next six by GM, each over 1% of the 343's mass: "
             + ", ".join(f"({n}) {NAMES[n]} {ma[f'MA{n:04d}'] * C.KM3S2:.2f}" for n in F.NEXT_SIX)
             + f" km^3/s^2; the other 333 ({g10 * C.KM3S2:.1f} km^3/s^2) as rings at {r10[0][0]:.3f} AU "
             f"({r10[0][1]:.1%}) and {r10[1][0]:.3f} AU. **10, no rings**: the ten alone.", "",
             "## Maximum error 1955-2041, km (at 1955 / at 2041)", "",
             "| Body | " + " | ".join(i for i, _ in runs) + " |", "|---|" + "---|" * len(runs)]
    for n in planets:
        lines.append(f"| {n} | " + " | ".join(f"{fmt(err[i, n][0])} ({fmt(err[i, n][1])} / {fmt(err[i, n][2])})"
                                             for i, _ in runs) + " |")
    lines += ["", "Run times in the browser: " + ", ".join(f"{i} {res[i]['ms'] / 1000:.1f} s" for i, _ in runs) + ".", "",
              "## The adopted model's error as time along the orbit", "",
              "The largest error divided by the body's speed (heliocentric; the Moon's about Earth) at that moment: how early or "
              "late the body would be if all the error were along its path.", "",
              "| Body | max error, km | as time, s |", "|---|---|---|"]
    for n in planets:
        lines.append(f"| {n} | {fmt(err['rings', n][0])} | {secs['rings', n]:.2f} |")
    lines += ["", "## Findings", "",
              f"- Orbiting point rings respond to Jupiter: Jupiter {fmt(err['rings', 'Jupiter'][0])} -> "
              f"{fmt(err['point rings', 'Jupiter'][0])} km; everything else within a few tenths of a km. Where they start "
              f"(barycentre or Sun) hardly matters ({fmt(err['point, Sun', 'Jupiter'][0])} km); 144 points per ring gave the "
              "same as 36 (12-14 test). About 3x the run time.",
              f"- Tracking ten: Saturn {fmt(err['rings', 'Saturn'][0])} -> {fmt(err['10 + rings', 'Saturn'][0])} km, Jupiter "
              f"{fmt(err['rings', 'Jupiter'][0])} -> {fmt(err['10 + rings', 'Jupiter'][0])}; Mars, the planet it was meant to "
              f"help, {fmt(err['rings', 'Mars'][0])} -> {fmt(err['10 + rings', 'Mars'][0])} (its 2041 end better, its 1955 end "
              "worse). Moving mass from the rings to six bodies keeps the total, so Saturn's gain has no clear cause (possibly "
              "the tracked bodies' response to Jupiter, as with the point rings, possibly a cancellation).",
              f"- Without rings the ten leave Jupiter at {fmt(err['10, no rings', 'Jupiter'][0])} km: the rings carry the "
              "belt's mass; tracked bodies only add its clumps.",
              "- Not adopted (user, 2026-12-14): what the alternatives change is a few km over 45 years, under a second along "
              "the orbit (table above); not worth the extra Horizons states, bodies and run time. The adopted model's residuals "
              "are a stated limit of the engine's Sol model: under a second for Mercury to Saturn, 1-3 s for Uranus to Pluto "
              "(mostly the Kuiper belt model: DE440's 30 individual KBOs aren't tracked), and about 3 minutes for the Moon "
              "(its own figure, tides and Earth's precessing pole aren't modelled).", ""]
    os.makedirs(os.path.dirname(args.md), exist_ok=True)
    with open(args.md, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
