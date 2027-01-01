"""The engine's masses (GM, km^3/s^2), read from its source, so a tool's copy can't drift from them.

engine/constants.js has the Sun, the planets alone, and the systems with their moons; engine/bodies.js has the Moon.
They are read as text: a browser is too much to start for a number at import. tools/check_engine_gm.py holds what is read
here against what the engine itself exports.
"""
import os
import re

_ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")


def _source(name):
    with open(os.path.join(_ENGINE, name), encoding="utf-8") as f:
        return f.read()


def _const(source, name):
    m = re.search(rf"^export const {name}\s*=\s*([0-9][0-9.eE+-]*)\s*;", source, re.M)
    if not m:
        raise RuntimeError(f"engine_gm: no plain number for {name} in the engine")
    return float(m.group(1))


def _read():
    constants, bodies = _source("constants.js"), _source("bodies.js")
    gm = {n: _const(constants, f"GM_{n.upper()}_KM3_S2")
          for n in ("Sun", "Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune")}
    gm["Moon"] = _const(bodies, "GM_MOON_KM3_S2")
    block = re.search(r"^export const GM_SYSTEM_KM3_S2\s*=\s*\{([^}]*)\}", constants, re.M)
    if not block:
        raise RuntimeError("engine_gm: no GM_SYSTEM_KM3_S2 in engine/constants.js")
    system = {n: float(v) for n, v in re.findall(r"(\w+):\s*([0-9][0-9.eE+-]*)", block.group(1))}
    return gm, system


# GM: the Sun, the Moon, and each planet without its moons. GM_SYSTEM: Jupiter to Pluto with their moons.
GM, GM_SYSTEM = _read()
