#!/usr/bin/env python3
"""The tools' masses are the engine's own, and none is a copy that has drifted.

tools/engine_gm.py reads them from the engine's source; here that reading, and each tool's table made from it, is held
against what the engine exports when it runs. Also Earth's centre in engine/planetfixes.js: the Moon's share of the
Earth-Moon mass there is the engine's own. (Whether the engine's masses are JPL's is check_engine_gmat.py.)

    tools/.venv/bin/python tools/check_engine_gm.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import anchor_path  # noqa: E402
import engine_gm  # noqa: E402
import extend_path  # noqa: E402
import fit_horizons_path  # noqa: E402
import fit_small_body_fixes  # noqa: E402
import horizons_fit  # noqa: E402
import planet_encounters  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

AU_KM, DAY = 149597870.7, 86400.0
ENGINE_JS = """async () => {
  const E = await import('/engine/index.js');
  const names = ['Sun', 'Mercury', 'Venus', 'Earth', 'Moon', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune'];
  const gm = Object.fromEntries(names.map((n) => [n, E['GM_' + n.toUpperCase() + '_KM3_S2']]));
  // Earth's centre from the Earth-Moon barycentre, against the Moon's share of the two masses
  const share = [0, 3000, 9000].map((t) => {
    const m = E.moonGeocentricKm(t + E.ttMinusUtcSeconds(t) / 86400), p = E.planetCentreOffset('Earth', t).pos;
    return -(p[0] * m[0] + p[1] * m[1] + p[2] * m[2]) * E.AU_KM / (m[0] * m[0] + m[1] * m[1] + m[2] * m[2]);
  });
  return { gm, system: E.GM_SYSTEM_KM3_S2, share };
}"""
ENCOUNTERS_JS = "async () => { const E = await import('/engine/index.js'); " + planet_encounters.GM_JS + " return GM; }"

FAILS = []


def ok(label, good, detail=""):
    print(f"{'ok  ' if good else 'FAIL'} {label}" + (f": {detail}" if detail else ""))
    if not good:
        FAILS.append(label)


def same(label, got, want, rel=1e-14):
    """Each of got's numbers against want's, to rounding."""
    off = {k: got[k] for k in got if abs(got[k] / want[k] - 1) > rel}
    ok(label, not off, ", ".join(f"{k} {v!r} for {want[k]!r}" for k, v in off.items()))


def main():
    e = run_engine_js(ENGINE_JS, None)
    gm, system = e["gm"], e["system"]
    same("engine_gm.py reads the Sun, the Moon, and the planets as the engine has them", engine_gm.GM, gm)
    ok("all of them", set(engine_gm.GM) == set(gm))
    same("and the systems", engine_gm.GM_SYSTEM, system)
    ok("all of them", set(engine_gm.GM_SYSTEM) == set(system))

    hf = horizons_fit.GM_KM3_S2
    same("horizons_fit.py (pull_horizons.py takes its from there)", {k: v for k, v in hf.items() if k != "Titan"},
         {**gm, "Pluto": system["Pluto"]})
    sun, per_day = gm["Sun"], DAY ** 2 / AU_KM ** 3
    same("fit_horizons_path.py: the Sun, and Venus's and Earth's spheres of influence",
         {"Sun": fit_horizons_path.GM_SUN_KM3_S2, "MU": fit_horizons_path.MU, **fit_horizons_path.SOI_AU},
         {"Sun": sun, "MU": sun * per_day, "Venus": 0.72333199 * (gm["Venus"] / sun) ** 0.4,
          "Earth": 1.00000011 * (gm["Earth"] / sun) ** 0.4})
    same("fit_small_body_fixes.py: the Sun", {"Sun": fit_small_body_fixes.GM_SUN}, {"Sun": sun * per_day})
    same("extend_path.py: the Sun and the planets it passes", {"MU": extend_path.GM, **extend_path.GM_KM},
         {"MU": sun * per_day, **gm})
    same("anchor_path.py: the Sun", {"Sun": anchor_path.GM_SUN}, gm)
    same("planet_encounters.py: the planets, Earth with the Moon, the systems with their moons",
         run_engine_js(ENCOUNTERS_JS, None),
         {"Mercury": gm["Mercury"], "Venus": gm["Venus"], "Earth": gm["Earth"] + gm["Moon"], "Mars": gm["Mars"], **system})

    # the old copy of Earth's mass here was 1.8e-10 off the share; the projection's own rounding is near 1e-15
    share = gm["Moon"] / (gm["Earth"] + gm["Moon"])
    worst = max(abs(s / share - 1) for s in e["share"])
    ok("planetfixes.js: Earth's centre stands off the barycentre by the Moon's share of the engine's masses", worst < 1e-12, f"{worst:.1g}")

    print(f"\n{'all passed' if not FAILS else str(len(FAILS)) + ' failed'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
