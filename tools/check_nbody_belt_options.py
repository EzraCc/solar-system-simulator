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

All runs: the rest of the adopted model (EIH, Earth's J2-J5, the Moon's
figure, Earth's tides, the Sun's J2; DE440's Kuiper belt as an analytic
ring and its 30 KBOs tracked, since 2026-12-16; check_nbody_horizons.py); RKF 7(8), tol 1e-13; 1955-2041 from Horizons
states at 2000-01-01 TDB. (First run 2026-12-14 on engine 0.11.0, with the
Sun's 1PN term alone and Earth's pole sign wrong; the belt options' deltas
were the same to 0.02 km.)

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
from check_planets_horizons import rtn  # noqa: E402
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
    kbos = C.kbo_states()
    K = lambda bs: C.kuiper(bs, kbos)   # DE440's Kuiper ring (analytic, about the Sun) and its 30 KBOs
    one = C.ADOPTED_OPTS
    T_ = C.moon_terms
    runs = [("rings", K(T_(belt(a4, g4, r4)))), ("point rings", K(T_(a4)) + points(g4, r4)),
            ("point, Sun", K(T_(a4)) + points(g4, r4, True)), ("10 + rings", K(T_(belt(a10, g10, r10)))),
            ("10, no rings", K(T_(a10)))]
    res = C.run_engine_js(C.JS, {"ts": list(jd - C.EPOCH_JD),
                                 "runs": [{"id": i, "bodies": b, "record": list(C.HZ), "opts": one} for i, b in runs]})

    T = {n: np.array([r[1] for r in truth[n]]) for n in truth}
    V = {n: np.array([r[2] for r in truth[n]]) for n in truth}
    planets = [n for n in C.HZ if n != "Sun"]
    # Split an offset into the body's own directions (rtn: along its velocity; across its path in the orbit
    # plane; normal to the plane), on Horizons' heliocentric orbit (the Moon's about Earth). Only the
    # along-track part is a timing difference (same path, reached earlier or later); the other two put the
    # body off the path, and no time shift removes them.
    PP = {i: {k: np.array(v) for k, v in res[i]["pos"].items()} for i, _ in runs}
    def rel(Q, n):
        ref = "Earth" if n == "Moon" else "Sun"
        return Q[n] - Q[ref]
    def split(n, mp, base):
        _, across, along, normal, secs = rtn(base, rel(V, n), mp)
        return {"along": np.abs(along).max(), "s": np.abs(secs).max(), "across": np.abs(across).max(),
                "normal": np.abs(normal).max()}
    err, vs_hz, delta = {}, {}, {}
    for i, _ in runs:
        for n in planets:
            e = np.linalg.norm(rel(PP[i], n) - rel(T, n), axis=1) * C.AU_KM
            err[i, n] = (e.max(), e[0], e[-1])
            vs_hz[i, n] = split(n, rel(PP[i], n), rel(T, n))
            if i != "rings":   # what the option changes, against the adopted model
                delta[i, n] = split(n, rel(PP[i], n), rel(PP["rings"], n))

    fmt = C.fmt
    lines = [f"# Main belt options in the n-body core (engine {C.ENGINE})", "",
             f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} by `tools/check_nbody_belt_options.py`. A record of models "
             "tried and not adopted; the adopted one is `rings` (also run +mb in `docs/fit-reports/nbody.md`).", "",
             "All runs: the rest of the adopted model (EIH, Earth's J2-J5, the Moon's figure, Earth's tides, the Sun's J2, "
             "DE440's Kuiper belt ring as an analytic ring and its 30 KBOs tracked); Ceres, Vesta, Pallas and Hygiea tracked; "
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
              "## The adopted model against Horizons, by direction", "",
              "Maximum over 1955-2041, km, split along the body's path (along-track: the same path reached earlier or later; "
              "shown also as seconds), across it in the orbit plane, and out of the plane. Only the along-track part is a "
              "timing difference; the other two put the body off Horizons' path.", "",
              "| Body | total | along-track | as time, s | across, in plane | out of plane |", "|---|---|---|---|---|---|"]
    for n in planets:
        q = vs_hz["rings", n]
        lines.append(f"| {n} | {fmt(err['rings', n][0])} | {fmt(q['along'])} | {q['s']:.2f} | {fmt(q['across'])} "
                     f"| {fmt(q['normal'])} |")
    lines += ["", "## What each option changes, against the adopted model", "",
              "The option's positions minus the adopted model's (not against Horizons): the difference the choice makes, "
              "maximum over 1955-2041, km, split the same way.", ""]
    for i, _ in runs[1:]:
        lines += [f"**{i}**", "", "| Body | along-track | as time, s | across, in plane | out of plane |",
                  "|---|---|---|---|---|"]
        for n in planets:
            q = delta[i, n]
            lines.append(f"| {n} | {fmt(q['along'])} | {q['s']:.3f} | {fmt(q['across'])} | {fmt(q['normal'])} |")
        lines.append("")
    opt = lambda i: {n: delta[i, n] for n in planets}
    d10, dp, dnr = opt("10 + rings"), opt("point rings"), opt("10, no rings")
    big = lambda d, n: max(d[n]["across"], d[n]["normal"])
    lines += ["## Findings", "",
              "- What an option changes is almost all along-track: the bodies stay on the same paths and reach points earlier "
              f"or later. Tracking ten moves Jupiter {fmt(d10['Jupiter']['along'])} km along its path "
              f"({d10['Jupiter']['s']:.2f} s), Saturn {fmt(d10['Saturn']['along'])} km ({d10['Saturn']['s']:.2f} s), Mars "
              f"{fmt(d10['Mars']['along'])} km ({d10['Mars']['s']:.2f} s); off the path at most "
              f"{fmt(max(big(d10, n) for n in planets))} km for any planet. Point rings: Jupiter "
              f"{fmt(dp['Jupiter']['along'])} km ({dp['Jupiter']['s']:.2f} s), off the path at most "
              f"{fmt(max(big(dp, n) for n in planets))} km.",
              f"- The change is not the change in the error: tracking ten moves Jupiter by up to {fmt(d10['Jupiter']['along'])} "
              f"km, but its largest error against Horizons only goes {fmt(err['rings', 'Jupiter'][0])} -> "
              f"{fmt(err['10 + rings', 'Jupiter'][0])} km (Saturn {fmt(err['rings', 'Saturn'][0])} -> "
              f"{fmt(err['10 + rings', 'Saturn'][0])}, Mars {fmt(err['rings', 'Mars'][0])} -> {fmt(err['10 + rings', 'Mars'][0])}): "
              "the shift helps at one end of the span and hurts or does nothing at the other. Saturn's gain has no clear cause "
              "(the tracked bodies' response to Jupiter, or a cancellation).",
              f"- Without rings the ten leave Jupiter {fmt(dnr['Jupiter']['along'])} km along its path from the "
              "adopted model: the rings carry the belt's mass; tracked bodies only add its clumps.",
              "- The adopted model against Horizons: Mercury to Saturn are off almost only along-track, with the "
              f"path itself within {fmt(max(max(vs_hz['rings', n]['across'], vs_hz['rings', n]['normal']) for n in ('Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn')))} km, except Earth "
              f"({fmt(vs_hz['rings', 'Earth']['across'])} km across, {fmt(vs_hz['rings', 'Earth']['normal'])} out of plane). "
              f"Uranus, Neptune and Pluto are off their paths by {fmt(vs_hz['rings', 'Uranus']['across'])}, "
              f"{fmt(vs_hz['rings', 'Neptune']['across'])} and {fmt(vs_hz['rings', 'Pluto']['across'])} km across (5-14 km "
              "before DE440's 30 KBOs were tracked, 2026-12-16). The Moon is "
              f"{fmt(vs_hz['rings', 'Moon']['along'])} km along ({vs_hz['rings', 'Moon']['s']:.0f} s) and "
              f"{fmt(vs_hz['rings', 'Moon']['normal'])} km out of its plane (the Moon's terms: docs/fit-reports/nbody-moon.md).",
              "- Not adopted (user, 2026-12-14): the options shift timing by under a second over 45 years and move no path "
              "by more than about 1.5 km; not worth the extra Horizons states, bodies and run time. The adopted model's "
              "residuals above are a stated limit of the engine's Sol model.", ""]
    os.makedirs(os.path.dirname(args.md), exist_ok=True)
    with open(args.md, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
