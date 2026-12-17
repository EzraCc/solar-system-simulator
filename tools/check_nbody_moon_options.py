#!/usr/bin/env python3
"""The Moon's error in the n-body core, term by term, against JPL Horizons: a record.

Engine 0.11.0's Sol model (check_nbody_horizons.py run +mb) had the Moon
186 km off DE441 over 1955-2041: 179 km along its path (~3 min) and 69 km
out of its plane. The terms tried (2026-12-14), each first ADDED ALONE to
that model and judged by what it changes (option minus base), split along
the Moon's path (timing), across it in the plane, and out of the plane:

  0.11.0            the model as it was: Earth's pole tilted the wrong way
                    (a sign error in the check scripts, not the engine).
  base              the same with the pole fixed: the reference.
  +EIH              every body's 1PN terms (Einstein-Infeld-Hoffmann, as
                    DE440); 1PN sources GM >= 1e-12 (engine 'eih', eihMinGM).
  +EIH all sources  the same with the asteroids and KBOs as 1PN sources too
                    (cost only).
  +Moon figure      J2M, C22M about the IAU mean-Earth axes (engine `figure`).
  +Earth tides      DE430/DE440 three-band tides (engine `tides`).
  +Sun J2           the Sun's J2 (engine `zonal`).
  +precession       Earth's J2-J5 about its precessing pole (IAU 2006) instead
                    of the J2000 pole (tools/nbody_moon_terms.js).
  +figure, locked   J2M, C22M with the long axis always at Earth (no librations).
  +figure, deg 3 PA the Moon's field to degree 3 (DE440) about its principal
                    axes (the IAU axes turned by Williams et al. 2008's angles).
  adopted           base + EIH + Moon figure + Earth tides + Sun J2 (engine 0.12.0).
  adopted + ...     the two refinements again, on the adopted model.

RKF 7(8), tol 1e-13; 1955-2041 from Horizons states at 2000-01-01 TDB.

    tools/.venv/bin/python tools/check_nbody_moon_options.py [--md PATH]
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

# DE440 header (GROUP 1041): the Moon's field to degree 3, unnormalised, principal axes (C20 = -J2M)
MOON_C3 = {"20": -C.MOON_J2, "21": 2.27795691944798592e-10, "22": C.MOON_C22, "30": -8.45964582042064e-6,
           "31": 2.84807846060e-5, "32": 4.84048813009546e-6, "33": 1.711651525e-6}
MOON_S3 = {"21": 1.33434503583926196e-9, "31": 5.89157280330167e-6, "32": 1.66615421423967e-6, "33": -2.47418044469069e-7}
PA_DE421 = [0.30, 78.56, 67.92]   # arcsec, Williams et al. 2008 (DE421 lunar orientation): ME = Rx(-a) Ry(-b) Rz(-c) PA

JS = C.JS.replace("const N = await import('/engine/nbody.js');",
                  "const N = await import('/engine/nbody.js'); const M = await import('/tools/nbody_moon_terms.js');").replace(
    "s = N.integrate(s, ts[i], run.opts);",
    "s = N.integrate(s, ts[i], { ...run.opts, forces: (run.terms || []).map((q) => q.type === 'zonal' ? M.precessingZonal(q) "
    ": M.moonFigure(q)) });")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", default=os.path.join(ROOT, "docs", "fit-reports", "nbody-moon.md"))
    args = ap.parse_args()
    truth, eph = {}, {}
    for name, hid in {**C.HZ, **C.HZ_AST}.items():
        truth[name], eph[name] = C.hz_states(hid)
    jd = np.array([r[0] for r in truth["Sun"]])
    k0 = int(np.argmin(np.abs(jd - C.EPOCH_JD)))
    gm = {n: g / C.KM3S2 for n, g in C.GM.items()}
    gm.update(C.GM_AST)

    def st(n):
        return {"name": n, "gm": gm[n], "pos": truth[n][k0][1], "vel": truth[n][k0][2]}

    g4, r4 = F.rings_for({"MA0001", "MA0002", "MA0004", "MA0010"})
    raw = [st(n) for n in C.HZ] + [st(n) for n in C.HZ_AST]
    kbos = C.kbo_states()

    def model(pole=None, earth_zonal=True, **terms):
        bs = [C.earth_shape(b, pole=pole) if b["name"] == "Earth" and earth_zonal else b for b in raw]
        bs = [{**b, "rings": [{"a": a, "gm": g4 * f, "pole": [0, 0, 1]} for a, f in r4]} if b["name"] == "Sun" else b for b in bs]
        return C.kuiper(C.moon_terms(bs, **{"figure": False, "tides": False, "sun_j2": False, **terms}), kbos)

    old = {"method": "rkf78", "tol": 1e-13, "relativity": True}
    eih = C.ADOPTED_OPTS
    prec = {"type": "zonal", "R": C.EARTH_RE_KM / C.AU_KM, "J": C.EARTH_J, "jd0": C.EPOCH_JD}
    fig = lambda orient, Cc, Ss: {"type": "figure", "R": C.MOON_R_KM / C.AU_KM, "C": Cc, "S": Ss, "orient": orient,
                                  "rot": C.MOON_ROT, "frame": C.ICRF_TO_ECL, "jd0": C.EPOCH_JD, "pa": PA_DE421}
    c2, s2 = {"20": -C.MOON_J2, "22": C.MOON_C22}, {}
    pole_old = [0.0, -C.EARTH_POLE[1], C.EARTH_POLE[2]]
    adopted = dict(figure=True, tides=True, sun_j2=True)
    runs = [  # id, bodies, opts, forces, compared with
        ("0.11.0", model(pole=pole_old), old, [], "base"),
        ("base", model(), old, [], None),
        ("+EIH", model(), eih, [], "base"),
        ("+EIH all sources", model(), {**eih, "eihMinGM": 0}, [], "base"),
        ("+Moon figure", model(figure=True), old, [], "base"),
        ("+Earth tides", model(tides=True), old, [], "base"),
        ("+Sun J2", model(sun_j2=True), old, [], "base"),
        ("+precession", model(earth_zonal=False), old, [prec], "base"),
        ("+figure, locked", model(), old, [fig("locked", c2, s2)], "base"),
        ("+figure, deg 3 PA", model(), old, [fig("pa", MOON_C3, MOON_S3)], "base"),
        ("adopted", model(**adopted), eih, [], "base"),
        ("adopted, deg 3 PA figure", model(**{**adopted, "figure": False}), eih, [fig("pa", MOON_C3, MOON_S3)], "adopted"),
        ("adopted + precession", model(earth_zonal=False, **adopted), eih, [prec], "adopted"),
    ]
    res = C.run_engine_js(JS, {"ts": list(jd - C.EPOCH_JD), "runs": [
        {"id": i, "bodies": b, "record": list(C.HZ), "opts": o, "terms": f} for i, b, o, f, _ in runs]})

    T = {n: np.array([r[1] for r in truth[n]]) for n in truth}
    V = {n: np.array([r[2] for r in truth[n]]) for n in truth}
    P = {i: {k: np.array(v) for k, v in res[i]["pos"].items()} for i, *_ in runs}
    planets = [n for n in C.HZ if n != "Sun"]
    tc = (jd - C.EPOCH_JD) / 36525.0

    def rel(Q, n):
        return Q[n] - Q["Earth" if n == "Moon" else "Sun"]

    def split(n, mp, base):
        tot, across, along, normal, secs = rtn(base, rel(V, n), mp)
        quad, lin, _ = np.polyfit(tc, along, 2)
        return {"tot": tot.max(), "along": np.abs(along).max(), "s": np.abs(secs).max(), "across": np.abs(across).max(),
                "normal": np.abs(normal).max(), "lin": lin, "quad": quad}

    vs_hz = {(i, n): split(n, rel(P[i], n), rel(T, n)) for i, *_ in runs for n in planets}
    delta = {(i, n): split(n, rel(P[i], n), rel(P[ref], n)) for i, _, _, _, ref in runs if ref for n in planets}
    ms = {i: res[i]["ms"] / 1000 for i, *_ in runs}
    fmt, f2 = C.fmt, (lambda v: f"{v:.2f}")
    # ndot of the Moon's mean longitude from a quadratic along-track term q (km/cy^2): ndot = 2 q / a (rad/cy^2)
    ndot = lambda q: 2 * q / 384400.0 * 206264.806

    lines = [f"# The Moon's error, term by term, in the n-body core (engine {C.ENGINE})", "",
             f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} by `tools/check_nbody_moon_options.py`. A record of the "
             "terms tried for the Moon: which were adopted (engine 0.12.0; also the last columns of "
             "`docs/fit-reports/nbody.md`), which were not, and why.", "",
             "All runs: Horizons states at 2000-01-01 TDB, the Sun, planets, Moon and Pluto, Ceres, Vesta, Pallas, Hygiea, the "
             "other 339 of DE440's asteroids as two rings about the Sun, DE440's Kuiper belt ring (analytic, about the Sun) and its 30 KBOs tracked (since 2026-12-16), Earth's J2-J5 (DE440) about "
             "the J2000 mean pole; RKF 7(8) (tol 1e-13) 1955-2041, compared with Horizons (DE441) every 10 days. Constants: "
             "the DE440 header (https://ssd.jpl.nasa.gov/ftp/eph/planets/ascii/de440/header.440); force models: Folkner et al. "
             "2014 (IPN Progress Report 42-196, eq. 27 and 31-32); the Moon's rotation: IAU WGCCRE 2015 (Archinal et al. 2018); "
             "principal axes: Williams et al. 2008 (DE421). Details and sources in `engine/README.md` and `docs/CREDITS.md`.", "",
             "Each option is first added alone to the base (engine 0.11.0's model with Earth's pole fixed) and judged by what it "
             "changes: its positions minus the base's, maximum over 1955-2041, split along the body's path (along-track: the "
             "same path reached earlier or later, also as seconds), across it in the orbit plane, and out of the plane. Only "
             "the along-track part is timing. The along-track change is also fitted as a + b T + c T^2 (T centuries from "
             "2000): b is a mean-motion change (km/century), c a secular acceleration (km/century^2; for the Moon "
             "c = 1 km/cy^2 is ndot = 1.07\"/cy^2).", "",
             "## The Moon against Horizons", "",
             "| Run | total, km | along-track, km | as time, s | across, km | out of plane, km | run time, s |",
             "|---|---|---|---|---|---|---|"]
    for i, *_ in runs:
        q = vs_hz[i, "Moon"]
        lines.append(f"| {i} | {fmt(q['tot'])} | {fmt(q['along'])} | {q['s']:.1f} | {fmt(q['across'])} | {fmt(q['normal'])} "
                     f"| {ms[i]:.0f} |")
    lines += ["", "Run times: in a headless browser, the whole 1955-2041 span (all bodies).", "",
              "## What each term changes (option minus base), the Moon", "",
              "| Option | along-track, km | as time, s | across, km | out of plane, km | b, km/cy | c, km/cy^2 |",
              "|---|---|---|---|---|---|---|"]
    for i, _, _, _, ref in runs:
        if not ref:
            continue
        q = delta[i, "Moon"]
        lines.append(f"| {i}{'' if ref == 'base' else ' (vs adopted)'} | {fmt(q['along'])} | {q['s']:.2f} | {fmt(q['across'])} "
                     f"| {fmt(q['normal'])} | {q['lin']:,.1f} | {q['quad']:,.2f} |")
    lines += ["", "## What each term changes, the planets", "",
              "Largest change of any planet (option minus base), km along-track / off the path (across or out of plane, the "
              "larger), and the planet.", "",
              "| Option | Mercury | Venus | Earth | Mars | Jupiter | Saturn | Uranus-Pluto, largest |", "|---|---|---|---|---|---|---|---|"]
    for i, _, _, _, ref in runs:
        if not ref:
            continue
        cell = lambda n: f"{f2(delta[i, n]['along'])} / {f2(max(delta[i, n]['across'], delta[i, n]['normal']))}"
        outer = max(("Uranus", "Neptune", "Pluto"), key=lambda n: delta[i, n]["along"])
        lines.append(f"| {i} | " + " | ".join(cell(n) for n in ("Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn"))
                     + f" | {cell(outer)} ({outer}) |")
    lines += ["", "## The adopted model against Horizons, by direction", "",
              "| Body | total | along-track | as time, s | across, in plane | out of plane |", "|---|---|---|---|---|---|"]
    for n in planets:
        q = vs_hz["adopted", n]
        lines.append(f"| {n} | {fmt(q['tot'])} | {fmt(q['along'])} | {q['s']:.2f} | {fmt(q['across'])} | {fmt(q['normal'])} |")

    d, h = (lambda i, n="Moon": delta[i, n]), (lambda i, n="Moon": vs_hz[i, n])
    lines += ["", "## Findings", "",
              f"- Earth's pole: the check scripts had it tilted the wrong way (ecliptic longitude 270 deg, not 90). Fixing it "
              f"moves the Moon {fmt(d('0.11.0')['normal'])} km out of its plane and {fmt(d('0.11.0')['across'])} km across its "
              f"path: out-of-plane error {fmt(h('0.11.0')['normal'])} -> {fmt(h('base')['normal'])} km. What was left, "
              f"{fmt(h('base')['along'])} km, was nearly all along-track: a drift of {h('base')['lin']:,.0f} km/century (the "
              f"pull between Earth and Moon effectively too weak) and {h('base')['quad']:.1f} km/century^2 (ndot "
              f"{ndot(h('base')['quad']):.1f}\"/cy^2: the missing tidal deceleration, -25.82\"/cy^2 in DE430).",
              f"- EIH: {d('+EIH')['lin']:,.0f} km/century, {fmt(d('+EIH')['along'])} km ({d('+EIH')['s']:.0f} s) along the "
              "path by 1955 and 2041: the Earth-Moon pair's own 1PN terms and their coupling to the Sun's potential and to "
              "their barycentric speed (~30 km/s) make their mutual pull effectively ~5e-8 stronger than Newton's in these "
              f"coordinates. Cost: {ms['+EIH']:.0f} s against {ms['base']:.0f} s (with every asteroid and KBO as a "
              f"1PN source {ms['+EIH all sources']:.0f} s, changing the Moon {fmt(abs(d('+EIH all sources')['along'] - d('+EIH')['along']))} "
              "km). Adopted.",
              f"- The Moon's figure: {d('+Moon figure')['lin']:,.0f} km/century, {fmt(d('+Moon figure')['along'])} km "
              f"({d('+Moon figure')['s']:.0f} s) along and {fmt(d('+Moon figure')['normal'])} km out of plane. Its axes matter: "
              f"locked on Earth (no librations) {fmt(d('+figure, locked')['along'])} km and the Moon ends "
              f"{fmt(abs(h('+figure, locked')['along'] - h('+Moon figure')['along']))} km from where the IAU axes put it; the "
              "time origin too (half a day off turns the long axis 6.6 deg off Earth and C22's torque moves the Moon thousands "
              "of km). Degree 2 and 3 about the principal axes (DE440's form) changes the adopted model by "
              f"{fmt(d('adopted, deg 3 PA figure')['along'])} km: the principal axes sit 68\" and 79\" from the mean-Earth ones, "
              "where C22's torque cancels degree 3's, so degree 2 about the IAU axes stands in for both. Adopted (degree 2).",
              f"- Earth's tides: c = {d('+Earth tides')['quad']:.1f} km/century^2 (ndot {ndot(d('+Earth tides')['quad']):.1f}\"/cy^2; "
              f"DE430 -25.82), {fmt(d('+Earth tides')['along'])} km ({d('+Earth tides')['s']:.1f} s) along by the ends of the "
              f"span; {ms['+Earth tides'] - ms['base']:.0f} s more run time. Adopted.",
              f"- The Sun's J2 is not a Moon term but showed up here: with EIH, Mercury's error rose "
              f"{fmt(h('base', 'Mercury')['tot'])} -> {fmt(h('+EIH', 'Mercury')['tot'])} km; the J2 moves Mercury "
              f"{fmt(d('+Sun J2', 'Mercury')['along'])} km and the adopted model has it at {fmt(h('adopted', 'Mercury')['tot'])} km "
              "(the two missing terms had partly cancelled). No new code (`zonal` on the Sun). Adopted.",
              f"- Not adopted: Earth's precessing pole ({fmt(d('+precession')['along'])} km along, "
              f"{fmt(d('+precession')['normal'])} km out of plane alone; on the adopted model it takes the Moon "
              f"{fmt(h('adopted')['tot'])} -> {fmt(h('adopted + precession')['tot'])} km, most of what is left, but that is under a "
              "second along and a fifth of a km off the path over 86 years): the pole moves 0.6 deg over the span, and J2's pull "
              "on the Moon barely notices. The locked figure (worse "
              "than the IAU axes, no cheaper in run time). Degree 3 about the principal axes (no gain over degree 2; seven more "
              "constants and a frame rotation).",
              f"- Left in the adopted model: the Moon {fmt(h('adopted')['tot'])} km over 1955-2041 "
              f"({fmt(h('adopted')['along'])} km along, {h('adopted')['s']:.2f} s; {fmt(h('adopted')['normal'])} km out of plane), "
              f"from 186 km. Earth {fmt(h('adopted', 'Earth')['tot'])} km, Mercury {fmt(h('adopted', 'Mercury')['tot'])} km. A "
              "stated limit of the engine's Sol model: mostly Earth's pole precession (above), then the Moon's degree 3+ field, "
              "its integrated librations and tides, nutation, the Sun's Lense-Thirring term.", ""]
    os.makedirs(os.path.dirname(args.md), exist_ok=True)
    with open(args.md, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
