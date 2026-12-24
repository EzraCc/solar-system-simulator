#!/usr/bin/env python3
"""Ceres, Eris, Makemake, and Haumea at any date (engine 0.35.0).

Picks as few Horizons states as keep the engine's position (a two-body arc from
each neighbour, blended; engine/smallbodyfixes.js) within BOUND of the body's
distance from the Sun, 1955 to 2039, and writes data/bodies/dwarf_planet_fixes.json.
Missions that visit a dwarf planet keep their own, much finer fixes in
small_body_fixes.json. Pluto is in planet_fixes.json.

    tools/.venv/bin/python tools/fit_dwarf_fixes.py            # held rows; asks Horizons only for what is missing
    tools/.venv/bin/python tools/fit_dwarf_fixes.py --check    # the engine against every Horizons row
"""
import datetime as dt
import json
import os
import sys

import numpy as np

import fit_small_body_fixes as fs
from check_planets_horizons import run_engine_js
from check_body_data import drift, tt_minus_ut, GM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "bodies", "dwarf_planet_fixes.json")
BODIES = {"ceres": "1;", "eris": "136199;", "makemake": "136472;", "haumea": "136108;"}
JD0, JD1, STEP = 2435077.5, 2466480.5, "20 d"
BOUND = 1e-5                  # of the distance from the Sun: 0.01 px on a 1,000 px wide view of the orbit
AU = 149597870.7
J2000 = 2451545.0


def rows(hid):
    """(TDB dates, states km and km/s) of Horizons' rows, held or fetched once."""
    got, _, _ = fs.fetch(hid, JD0, JD1, STEP)
    t = np.array(sorted(got))
    return t, np.array([[*np.array(got[x][0]) * AU, *np.array(got[x][1]) * AU / 86400] for x in t])


def within(t, S, i, j):
    k = np.arange(i + 1, j)
    if not len(k):
        return True
    arc = lambda m: drift(GM[10], np.repeat(S[m:m + 1, :3], len(k), 0), np.repeat(S[m:m + 1, 3:], len(k), 0), (t[k] - t[m]) * 86400)
    u = ((t[k] - t[i]) / (t[j] - t[i]))[:, None]
    w = u * u * (3 - 2 * u)
    off = np.linalg.norm((1 - w) * arc(i) + w * arc(j) - S[k, :3], axis=1)
    return bool((off <= BOUND * np.linalg.norm(S[k, :3], axis=1)).all())


def fit():
    out = {}
    for key, hid in BODIES.items():
        t, S = rows(hid)
        keep = [0]
        while keep[-1] < len(t) - 1:
            j = keep[-1] + 1
            while j + 1 < len(t) and within(t, S, keep[-1], j + 1):
                j += 1
            keep.append(j)
        fixes = []
        for i in keep:
            ut = t[i] - float(tt_minus_ut(t[i])) / 86400
            # 9 s, 15 km, and under 0.2 mm/s: far inside the bound, and half the bytes of full precision
            fixes.append([round(ut, 4), *(round(float(x) / AU, 7) for x in S[i, :3]), *(round(float(x) * 86400 / AU, 10) for x in S[i, 3:])])
        out[key] = {"horizonsId": hid, "fixes": fixes}
        print(f"{key}: {len(fixes)} of {len(t)} rows")
    with open(OUT, "w") as f:
        json.dump({"source": "JPL Horizons vectors (Sun-centred, ecliptic J2000), " + STEP + " steps, 1955 to 2039",
                   "fitted": dt.date.today().isoformat(), "tool": "tools/fit_dwarf_fixes.py", "boundOfDistance": BOUND,
                   "fixColumns": ["jdUt", "x", "y", "z", "vx", "vy", "vz"], "units": "AU, AU/day", "bodies": out}, f, separators=(",", ":"))
        f.write("\n")


def check():
    """The engine's own positions against every row, and what a mission's fixes keep."""
    want = {k: rows(h) for k, h in BODIES.items()}
    times = {k: [float(x) - J2000 - float(tt_minus_ut(x)) / 86400 for x in t] for k, (t, _) in want.items()}
    got = run_engine_js("""async (a) => {
      const E = await import('/engine/index.js');
      const all = await (await fetch('/data/bodies/dwarf_planet_fixes.json')).json(), sb = await (await fetch('/data/bodies/small_body_fixes.json')).json();
      const at = (ts) => Object.fromEntries(Object.entries(ts).map(([k, v]) => [k, v.map((t) => E.computeSmallBodyState(E.SMALL_BODIES[k].elements, t).pos)]));
      E.addDwarfFixes(all.bodies);
      const general = at(a), tiers = Object.fromEntries(E.DWARF_PLANETS.map((k) => [k, E.smallBodyTier(k, 0)]));
      E.setSmallBodyFixes(sb);   // starts over
      E.addDwarfFixes(all.bodies);
      const w = sb.bodies.ceres.windows[0], inside = Array.from({ length: 50 }, (_, i) => w.from + (i + 0.5) * (w.to - w.from) / 50);
      const both = inside.map((t) => E.computeSmallBodyState(E.SMALL_BODIES.ceres.elements, t).pos), own = inside.map((t) => E.missionSmallBodyState('ceres', t).pos);
      const same = both.every((p, i) => p.every((x, j) => x === own[i][j]));
      return { general, tiers, same, inside: E.smallBodyTier('ceres', inside[9]), outside: E.smallBodyTier('ceres', -9000) };
    }""", times)
    bad = 0
    for k, (t, S) in want.items():
        off = np.linalg.norm(np.array(got["general"][k]) * AU - S[:, :3], axis=1)
        rel = off / np.linalg.norm(S[:, :3], axis=1)
        ok = rel.max() <= BOUND * 1.05 and got["tiers"][k] == "general"
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {k}: {len(t)} rows, worst {off.max():,.0f} km, {rel.max():.1e} of its distance")
    ok = got["same"] and got["inside"] == "pinned" and got["outside"] == "general"
    print(f"  {'ok  ' if ok else 'FAIL'} Ceres keeps Dawn's fixes inside Dawn's dates ({got['inside']}, elsewhere {got['outside']})")
    return 1 if bad or not ok else 0


if __name__ == "__main__":
    if "--check" not in sys.argv:
        fit()
    sys.exit(check())
