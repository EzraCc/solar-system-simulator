#!/usr/bin/env python3
"""Comets on open orbits (e >= 1: they pass the Sun once), and 3I/ATLAS (engine/bodies.js) against JPL Horizons.

 1. Every small body with e >= 1 has a < 0 and a `crossingWindowDays`: the app draws an ellipse without it, and an open
    orbit has none. It is hidden beyond that many days from its epoch.
 2. The two ways the engine moves such a body, by its elements and by two-body arcs from a state, agree, and its
    velocity is the change of its position.
 3. 3I/ATLAS is where Horizons has it through Juice's sightings (2025-11-02 to 25): from its elements, on the app's
    clock, and from two fixes at the ends of the dates below.
 4. Its Horizons name is in tools/horizons_ids.json.

The rows are from sources/horizons/fit_small_body_fixes/3I_ATLAS_vectors_2026-12-27.txt (solution JPL#55, from the Sun,
ecliptic J2000), every other day.

    tools/.venv/bin/python tools/check_open_orbits.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_planets_horizons import run_engine_js  # noqa: E402

TDB_MINUS_UTC_S = 69.184                # since 2017
NEAR_KM, FAR_KM = 100, 800              # from the elements: to 2025-11-11, and to the last row (56 and 698 km)
FIXES_KM = 1000                         # between two fixes 26 days apart: the limit for a body here is 2,000 (1e-5 of its distance)
# JD (TDB), x, y, z (AU), vx, vy, vz (AU/day)
ROWS = [
    (2460980.5, -1.336847324768, -0.232207603418, 0.085804781846, -0.00930596391389, 0.03828135069220, -0.00209653599010),
    (2460982.5, -1.355144382838, -0.155596438602, 0.081591926765, -0.00899117957545, 0.03832671390152, -0.00211610522945),
    (2460984.5, -1.372813330685, -0.078913051628, 0.077341259441, -0.00867832115351, 0.03835363680950, -0.00213432802945),
    (2460986.5, -1.389860758964, -0.002193790621, 0.073055580473, -0.00837009103461, 0.03836272423190, -0.00215110346591),
    (2460988.5, -1.406298412518, 0.074526617395, 0.068737851380, -0.00806892595195, 0.03835498047238, -0.00216637152305),
    (2460990.5, -1.422142578320, 0.151215787591, 0.064391113807, -0.00777692118040, 0.03833172879082, -0.00218011163646),
    (2460992.5, -1.437413352167, 0.227844224969, 0.060018414067, -0.00749578529092, 0.03829452022147, -0.00219233891271),
    (2460994.5, -1.452133845115, 0.304385687351, 0.055622736995, -0.00722682470923, 0.03824504161595, -0.00220309873103),
    (2460996.5, -1.466329385688, 0.380817370563, 0.051206951578, -0.00697095404513, 0.03818503094870, -0.00221246048219),
    (2460998.5, -1.480026763609, 0.457119936295, 0.046773769390, -0.00672872621041, 0.03811620536717, -0.00222051112914),
    (2461000.5, -1.493253548036, 0.533277411363, 0.042325715627, -0.00650037568731, 0.03804020480563, -0.00222734912854),
    (2461002.5, -1.506037500180, 0.609276990347, 0.037865111612, -0.00628586869262, 0.03795855167129, -0.00223307907587),
    (2461004.5, -1.518406088721, 0.685108772788, 0.033394067119, -0.00608495503184, 0.03787262541544, -0.00223780726745),
    (2461006.5, -1.530386107269, 0.760765462628, 0.028914480595, -0.00589721777912, 0.03778364977861, -0.00224163823295),
]

JS = """async ({ rows, sec }) => {
  const E = await import('/engine/index.js'), AU = E.AU_KM, open = [];
  const off = (a, b) => Math.hypot(...a.map((q, j) => q - b[j])) * AU;
  for (const [key, b] of Object.entries(E.SMALL_BODIES)) {
    const el = b.elements;
    if (el.e < 1) continue;
    const at = (t) => E.computeSmallBodyStateAnalytic(el, t), t0 = el.epochDays, W = b.crossingWindowDays, s0 = at(t0);
    let drift = 0, slope = 0;
    for (const d of [-400, -60, -5, 0.5, 30, 60, 400]) {
      const s = at(t0 + d), h = 1e-3, p = at(t0 + d + h).pos, q = at(t0 + d - h).pos;
      drift = Math.max(drift, off(E.keplerDrift(E.GM_SUN_AU3_DAY2, s0.pos, s0.vel, d).pos, s.pos));
      slope = Math.max(slope, Math.hypot(...s.vel.map((v, j) => v - (p[j] - q[j]) / (2 * h))) / Math.hypot(...s.vel));
    }
    open.push({ key, a: el.a, W: W ?? null, drift, slope,
      shown: W == null ? [] : [-W - 1, -W + 1, 0, W - 1, W + 1].map((d) => E.smallBodyShown(key, t0 + d)) });
  }
  const b = E.SMALL_BODIES.atlas3i;
  if (!b) return { open };
  const ts = rows.map((r) => r[0] - 2451545 - sec / 86400), miss = (f) => ts.map((t, k) => off(f(t), rows[k].slice(1, 4)));
  const elements = miss((t) => E.computeSmallBodyState(b.elements, t).pos), n = rows.length - 1;
  const fix = (k) => [ts[k] + 2451545, ...rows[k].slice(1)];
  E.setSmallBodyFixes({ bodies: { atlas3i: { fixes: [fix(0), fix(n)], windows: [{ from: ts[0], to: ts[n], flight: 'juice', ca: ts[2], show: [ts[0], ts[n]] }] } } });
  const fixed = miss((t) => E.computeSmallBodyState(b.elements, t).pos), shown = [ts[0] - 1, ts[4], ts[n] + 1].map((t) => E.smallBodyShown('atlas3i', t));
  E.setSmallBodyFixes(null);
  return { open, elements, fixed, shown, flights: b.targetOfFlights };
}"""


def main():
    got = run_engine_js(JS, {"rows": ROWS, "sec": TDB_MINUS_UTC_S})
    n = bad = 0

    def check(ok, what):
        nonlocal n, bad
        n, bad = n + 1, bad + (not ok)
        print(("ok   " if ok else "FAIL ") + what)
    for b in got["open"]:
        check(b["a"] < 0 and b["W"] and b["shown"] == [False, True, True, True, False], f"{b['key']}: drawn as an arc, {b['W']} days either side of its epoch, and hidden beyond")
        check(b["drift"] < 0.01 and b["slope"] < 1e-6, f"{b['key']}: elements and two-body arcs agree within {b['drift']:.1e} km over 400 days; velocity {b['slope']:.0e} off the change of position")
    check("elements" in got, "3I/ATLAS is in SMALL_BODIES")
    if "elements" in got:
        near = [d for d, r in zip(got["elements"], ROWS) if r[0] <= 2460990.5]
        check(max(near) < NEAR_KM and max(got["elements"]) < FAR_KM,
              f"3I/ATLAS from its elements: {max(near):.0f} km from Horizons at worst from 2025-11-01 to 11, {max(got['elements']):.0f} to 2025-11-27")
        check(max(got["fixed"]) < FIXES_KM and got["fixed"][0] < 0.01 and got["fixed"][-1] < 0.01,
              f"3I/ATLAS between two fixes 26 days apart: {max(got['fixed']):.0f} km off at worst, on them exactly")
        check(got["shown"] == [False, True, False], "3I/ATLAS with fixes: shown in their window only")
        check(got["flights"] == ["juice"], "3I/ATLAS belongs to Juice")
    with open(os.path.join(HERE, "horizons_ids.json")) as f:
        check(json.load(f)["smallBodies"].get("atlas3i") == "DES=C/2025 N1;CAP", "3I/ATLAS's Horizons name")
    print(f"{'FAILED' if bad else 'passed'}: {n - bad}/{n}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
