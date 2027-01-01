#!/usr/bin/env python3
"""The flights on which the physics engine is compared with GMAT, and how close they must be.

GMAT (General Mission Analysis Tool, NASA Goddard, R2025a) flies each case once per step; a step adds one force to the one
before, so a difference points at that force. Both programs get the same start, the same masses, and the same planet
positions (JPL DE440). tools/gmat_run.py flies GMAT and stores its answers; tools/check_engine_gmat.py flies our engine
and compares. The limits and the reasons for them were written before the first run (docs/physics-tests/README.md).
"""

# (seconds along the path, km off it), and why. "Off" is the part of the difference across the direction of motion.
LIMITS = {
    "math": (0.001, 0.02, "Same equations and same inputs. All that is left is rounding and the step size: under 0.02 m a step, "
                          "a few hundred steps. 0.001 s is 0.03 km at 30 km/s."),
    "math-flyby": (0.01, 0.2, "As above, but a close pass bends the path, and whatever small difference came before grows with the days "
                              "after it: about 200 times for Lucy, 360 km above Earth."),
    "relativity": (0.01, 0.5, "The same formula for the Sun's main term. GMAT may add the drag of the Sun's own spin on space "
                              "(Lense-Thirring), which we leave out: at Parker's closest, about 1e-9 m/s2 for a day and a half."),
    "sunlight": (0.002, 0.05, "The same formula, with the Sun's output, the speed of light, and the area and mass made equal. Twice the "
                              "first limit, for the constants' last digits."),
    "thrust": (0.01, 0.2, "The same push and fuel use. Our mass falls in straight lines between points, GMAT's step by step."),
    "field": (0.1, 3.0, "The same field, degree 8, but each program turns the planet its own way: ours by the IAU's straight-line formulas, GMAT Earth "
                        "by its full rotation, with a nod of up to 0.005 degrees that we leave out. That is 0.8 mm/s on Lucy's push of some 10 m/s: "
                        "under 1 km after 5 days, a few with what the pass adds."),
    "moons": (0.5, 10.0, "Not the same positions. Ours come from simple orbits, a few hundred km off; GMAT's from JPL's file JUP365. About "
                         "0.1% of a push of 0.2 m/s."),
    "app": (6.0, 100.0, "What the app really flies: its own planet positions (up to 1,000 km off away from encounters), its own Moon, coarser "
                        "tables and steps, and the path read between samples. A tenth of what a real path may miss by (60 s, 1,000 km)."),
}

# Craft: only audited ones. `kernels` are the mission files the start is read from (sources/naif/).
# days: length of the flight. srp: (cr, area m2, mass kg). A step's keys: planets, relativity, srp, shape (bodies taken by their shape: J2, or the engine's fuller field where it has one),
# moons (Jupiter apart from its four big moons), thrust (N, inertial equatorial J2000; on, off days), kick (day, R T N m/s).
ALL = {"planets": True, "relativity": True}
CASES = {
    "lucy-cruise": {
        "what": "A quiet year between planets (Lucy, 2026-2027)", "craft": -49, "kernels": ["lucy/lcy_211016_330313_260731_v3.bsp"],
        "start": "2026-05-01T00:00:00", "days": 360, "srp": (1.3, 112.0, 1550.0),
        "steps": [("sun", "math", {}), ("planets", "math", {"planets": True}), ("relativity", "relativity", ALL),
                  ("sunlight", "sunlight", {**ALL, "srp": True})]},
    "psp-perihelion": {
        "what": "Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface)", "craft": -96,
        "kernels": ["psp/spp_recon_20241109_20250203_v001.bsp"],
        "start": "2024-12-04T00:00:00", "days": 40, "srp": (1.6667, 4.2, 555.0),
        "steps": [("sun", "math", {}), ("planets", "math", {"planets": True}), ("relativity", "relativity", ALL),
                  ("sunlight", "sunlight", {**ALL, "srp": True})]},
    "lucy-earth": {
        "what": "Lucy 360 km above Earth (2022-10-16)", "craft": -49, "kernels": ["lucy/lcy_211016_330313_260731_v3.bsp"],
        "start": "2022-10-13T00:00:00", "days": 8, "tol": 1e-13, "srp": (1.3, 80.0, 1550.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("relativity", "math-flyby", ALL),
                  ("field", "field", {**ALL, "shape": ["Earth"]})]},
    "osiris-rex-earth": {
        "what": "OSIRIS-REx 17,200 km above Earth (2017-09-22)", "craft": -64,
        "kernels": ["osiris_rex/orx_170501_180710_171005_od027_v1.bsp"],
        "start": "2017-09-19T00:00:00", "days": 8, "srp": (1.3, 16.0, 2110.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("field", "field", {**ALL, "shape": ["Earth"]})]},
    "psyche-mars": {
        "what": "Psyche 4,600 km above Mars (2026-05-15)", "craft": -255, "kernels": ["psyche/psyche_rec_260501-260713_260804_v1.bsp"],
        "start": "2026-05-12T00:00:00", "days": 8, "tol": 1e-13, "srp": (1.3, 80.0, 2500.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("field", "field", {**ALL, "shape": ["Mars"]})]},
    "bepicolombo-venus": {
        "what": "BepiColombo 550 km above Venus (2021-08-10)", "craft": -121,
        "kernels": ["bepicolombo/bc_mpo_fcp_00253_20181020_20270411_v02.bsp"],
        "start": "2021-08-08T00:00:00", "days": 8, "tol": 1e-13, "srp": (1.3, 60.0, 3900.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("field", "field", {**ALL, "shape": ["Venus"]})]},
    # tol: here and for Lucy at Earth, GMAT crawls at its usual 1e-14
    "bepicolombo-mercury": {
        "what": "BepiColombo 235 km above Mercury (2023-06-19)", "craft": -121,
        "kernels": ["bepicolombo/bc_mpo_fcp_00253_20181020_20270411_v02.bsp"],
        "start": "2023-06-17T00:00:00", "days": 6, "tol": 1e-13, "srp": (1.3, 60.0, 3800.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("shape", "math-flyby", {**ALL, "shape": ["Mercury"]})]},
    "new-horizons-jupiter": {
        "what": "New Horizons 2.3 million km from Jupiter (2007-02-28)", "craft": -98,
        "kernels": ["new_horizons/nh_recon_e2j_v1.bsp"],
        "start": "2007-02-08T00:00:00", "days": 90, "srp": (1.3, 5.0, 465.0),
        "steps": [("planets", "math-flyby", {"planets": True}), ("moons", "moons", {**ALL, "shape": ["Jupiter"], "moons": True})]},
    "psyche-thrust": {
        "what": "An ion engine on for 50 of 60 days (Psyche, 2025)", "craft": -255, "kernels": ["psyche/psyche_rec_250616-250812_250909_v1.bsp"],
        "start": "2025-06-18T00:00:00", "days": 60, "srp": (1.3, 80.0, 2600.0),
        # 0.24 N, near the engine's real thrust, in a fixed direction; the exhaust speed as a specific impulse, s
        "thrust": {"force": [0.14, 0.18, 0.0692820323], "isp": 1630.0, "on": 5.0, "off": 55.0},
        "steps": [("thrust", "thrust", {"planets": True, "thrust": True})]},
    "psyche-kick": {
        "what": "One burn of 50 m/s, set by the direction of flight (Psyche, 2025)", "craft": -255,
        "kernels": ["psyche/psyche_rec_250616-250812_250909_v1.bsp"], "start": "2025-06-18T00:00:00", "days": 60, "srp": (1.3, 80.0, 2600.0),
        "kick": {"day": 20.0, "rtn": [10.0, 45.0, -19.3649167]},
        "steps": [("kick", "math", {"planets": True, "kick": True})]},
}
REPORTS = 40    # rows a flight is compared at, evenly spaced

# Misses we know about, each with its cause and its own task: (seconds, km) it may not pass, and why. The check says KNOWN
# and doesn't fail, fails if one grows past this, and asks for the entry's removal once the flight is within its limit.
KNOWN = {}
# DE440 (Park et al. 2021, Table 2; the file header), km^3/s^2: Earth and Moon apart
GM440 = {"Sun": 132712440041.279419, "Mercury": 22031.868551, "Venus": 324858.592, "Earth": 398600.435507, "Mars": 42828.375816, "Jupiter": 126712764.1,
         "Saturn": 37940584.8418, "Uranus": 5794556.4, "Neptune": 6836527.10058, "Pluto": 975.5, "Moon": 4902.800118}
# GMAT is handed our masses, so it can't tell whether they are right: they are held against JPL's instead. The share they may be
# off by: ours are DE440's digits, so only rounding is left (2e-16). For scale, 6e-6 on Mercury's, which we had until 0.42.0,
# moves BepiColombo 75 km in 60 days after a pass.
MASS_LIMIT = 1e-9
