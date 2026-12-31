#!/usr/bin/env python3
"""Fly the cases of tools/gmat_cases.py in GMAT and keep its answers for tools/check_engine_gmat.py.

Needed when a case is added or changed, or when a number we hand to GMAT changes (a mass, a flattening, the Sun's light).
The answers are in tools/gmat_reference/ (in git), so the check can also run where GMAT isn't installed. GMAT is a local test tool: docs/local-files.md
says where to get it and where it goes (GMAT_HOME: another place, the folder that has bin/GmatConsole).

    tools/.venv/bin/python tools/gmat_run.py [case ...]

Each step is flown twice, with two of GMAT's integrators at tight settings: the difference is GMAT's own error, stored with
the answer. The masses, the Sun's light, and the flattening are our engine's own numbers, handed to GMAT, and the planets
come from the same JPL file (DE440), so only the mathematics differs. The planet positions a case needs are cut out of that
file and stored too.

GMAT takes the ephemeris axes (ICRF) as its J2000 axes without a rotation, so ours are used the same way. States are
kept from the Sun, equatorial J2000, km and km/s, against the seconds since the start (GMAT's clock, atomic).
"""
import argparse
import concurrent.futures
import datetime as dt
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import source_store  # noqa: E402
from gmat_cases import CASES, REPORTS  # noqa: E402

REF = os.path.join(HERE, "gmat_reference")
WORK = os.path.join(HERE, ".cache", "gmat-runs")
# both in the main checkout, also when run from a git worktree
GMAT = os.environ.get("GMAT_HOME") or os.path.join(os.path.dirname(source_store.SOURCES), "tools", ".cache", "gmat", "GMAT", "R2025a")
NAIF = os.path.join(source_store.SOURCES, "naif")
AU_KM = 149597870.7
G0 = 9.80665
PLANETS = {"Mercury": ("Mercury", 199), "Venus": ("Venus", 299), "Earth": ("Earth", 399), "Moon": ("Luna", 301), "Mars": ("Mars", 4),
           "Jupiter": ("Jupiter", 5), "Saturn": ("Saturn", 6), "Uranus": ("Uranus", 7), "Neptune": ("Neptune", 8), "Pluto": ("Pluto", 9)}
MOONS = {"Io": 501, "Europa": 502, "Ganymede": 503, "Callisto": 504}
# Error allowed per step, as a share of the distance from the Sun (1e-14: a millimetre or two at 1 AU). Not of the step's own
# length (GMAT's default): near a planet the steps are short, and rounding alone is more than 1e-13 of one, so GMAT crawls.
INTEGRATORS = [("RungeKutta89", 1e-14), ("PrinceDormand78", 1e-14)]


def constants():
    """Our engine's masses, flattening, and light, read from the engine itself."""
    from check_planets_horizons import run_engine_js
    return run_engine_js("""async () => {
      const E = await import('/engine/index.js'), C = await import('/engine/coastlegs.js'), N = await import('/engine/nbody.js'), P = await import('/engine/planetfixes.js'), X = await import('/engine/axes.js');
      const k = E.GM_SUN_AU3_DAY2 / E.GM_SUN_KM3_S2, gm = Object.fromEntries(C.COAST_BODIES.map(([n, g]) => [n, g / k]));
      const close = Object.fromEntries(C.closeBodies().map((b) => [b.name, { j2r2: b.j2 / 1.5 * E.AU_KM ** 2, moons: b.moons.length, field: b.field && { r: b.field.R * E.AU_KM, terms: b.field.terms } }]));
      return { gm: { Sun: E.GM_SUN_KM3_S2, ...gm }, close, moons: P.MOON_GM, luminosityW: N.SOLAR_LUMINOSITY_W,
               poles: Object.fromEntries(Object.entries(X.BODY_ROTATION).map(([n, r]) => [n, [r.ra, r.dec]])) }; }""", None)


# the radius each body's J2 goes with in engine/coastlegs.js (J2_KM), km
RADIUS = {"Mercury": 2440.5, "Jupiter": 71492.0}


def tdb_mjd(d, spice):
    """GMAT's TDB date (days since JD 2430000) and the spice time of a UTC-like calendar date read as TDB."""
    et = (d - dt.datetime(2000, 1, 1, 12)).total_seconds()
    return et / 86400 + 21545.0, et


def norm(n, m):
    """A field's coefficient as we keep it, over the fully normalised one GMAT reads."""
    return math.sqrt((1 if m == 0 else 2) * (2 * n + 1) * math.factorial(n - m) / math.factorial(n + m))


def potential(path, body, gm_km, close):
    """Our own numbers for a planet's shape, as a field file GMAT reads. Returns the degree."""
    if close["field"]:
        r, terms = close["field"]["r"], close["field"]["terms"]
    else:
        r = RADIUS[body]
        terms = [[2, 0, -close["j2r2"] / r ** 2, 0]]
    top = max(q[0] for q in terms)
    with open(path, "w") as f:
        f.write(f"POTFIELD{top:3d}{top if close['field'] else 0:3d}  1 {gm_km * 1e9:.14e} {r * 1000:.14e} 1.00000000000000e+00\n")
        for n, m, c, s in sorted(terms):
            q = norm(n, m)
            f.write(f"RECOEF{n:5d}{m:3d}   {c / q:21.14e}" + (f"{s / q:21.14e}" if m else "") + "\n")
        f.write("END\n")
    return top


def script(case, step, K, integ, out):
    c, (_, _, s) = CASES[case], step
    mjd, et = tdb_mjd(dt.datetime.fromisoformat(c["start"]), None)
    pos, vel = c["_state"]
    L = ["GMAT SolarSystem.EphemerisSource = 'SPICE'", f"GMAT SolarSystem.SPKFilename = '{NAIF}/generic/de440s.bsp'"]
    for ours, (name, naif) in PLANETS.items():
        L += [f"GMAT {name}.NAIFId = {naif}", f"GMAT {name}.Mu = {K['gm'][ours]:.17g}"]
    L += [f"GMAT Sun.Mu = {K['gm']['Sun']:.17g}", "Create CoordinateSystem SunEq", "SunEq.Origin = Sun", "SunEq.Axes = MJ2000Eq"]
    cr, area, mass = c["srp"]
    burn = c.get("thrust") if s.get("thrust") else None
    fuel = 0.0
    if burn:
        F = math.sqrt(sum(q * q for q in burn["force"]))
        fuel = 500.0
        L += ["Create ChemicalTank Tank", f"Tank.FuelMass = {fuel}", "Tank.AllowNegativeFuelMass = true", "Tank.Volume = 5", "Tank.FuelDensity = 1000",
              "Tank.PressureModel = PressureRegulated", "Create ChemicalThruster Thr", "Thr.CoordinateSystem = SunEq",
              *[f"Thr.ThrustDirection{i + 1} = {q / F:.17g}" for i, q in enumerate(burn["force"])], "Thr.DutyCycle = 1", "Thr.ThrustScaleFactor = 1",
              "Thr.DecrementMass = true", "Thr.Tank = {Tank}", "Thr.MixRatio = [ 1 ]", f"Thr.GravitationalAccel = {G0}", f"Thr.C1 = {F:.17g}", f"Thr.K1 = {burn['isp']}",
              "Create FiniteBurn Burn", "Burn.Thrusters = {Thr}"]
    L += ["Create Spacecraft Sat", "Sat.DateFormat = TDBModJulian", f"Sat.Epoch = '{mjd:.12f}'", "Sat.CoordinateSystem = SunEq", "Sat.DisplayStateType = Cartesian",
          *[f"Sat.{n} = {v:.17g}" for n, v in zip(("X", "Y", "Z", "VX", "VY", "VZ"), [*pos, *vel])],
          f"Sat.DryMass = {mass - fuel:.17g}", f"Sat.Cr = {cr}", f"Sat.SRPArea = {area}"]
    if burn:
        L += ["Sat.Tanks = {Tank}", "Sat.Thrusters = {Thr}"]
    points = ["Sun"] + ([v[0] for v in PLANETS.values()] if s.get("planets") else [])
    shaped = s.get("shape", [])
    fm = ["Create ForceModel FM", "FM.CentralBody = Sun"]
    if s.get("moons"):
        kernel = f"{NAIF}/generic/jup365.bsp"
        L += [f"GMAT Jupiter.OrbitSpiceKernelName = {{'{kernel}'}}", "GMAT Jupiter.NAIFId = 599"]
        for m, naif in MOONS.items():
            L += [f"Create Moon {m}", f"{m}.CentralBody = Jupiter", f"{m}.NAIFId = {naif}", f"{m}.OrbitSpiceKernelName = {{'{kernel}'}}", f"{m}.Mu = {K['moons'][m]}"]
            points.append(m)
    for b in shaped:
        points.remove(b)
        gm = K["gm"][b] - (sum(K["moons"][m] for m in MOONS) if s.get("moons") else 0)
        pot = os.path.join(WORK, f"{case}-{b}.cof")
        top = potential(pot, b, gm, K["close"][b])
        fm += [f"FM.GravityField.{b}.Degree = {top}", f"FM.GravityField.{b}.Order = {top if K['close'][b]['field'] else 0}", f"FM.GravityField.{b}.PotentialFile = '{pot}'", f"FM.GravityField.{b}.TideModel = 'None'"]
    L += [fm[0], fm[1], "FM.PrimaryBodies = {" + ", ".join(shaped) + "}", "FM.PointMasses = {" + ", ".join(points) + "}", *fm[2:],
          f"FM.RelativisticCorrection = {'On' if s.get('relativity') else 'Off'}", f"FM.SRP = {'On' if s.get('srp') else 'Off'}"]
    if s.get("srp"):
        L += [f"FM.SRP.Flux = {K['luminosityW'] / (4 * math.pi * (AU_KM * 1000) ** 2):.17g}", f"FM.SRP.Nominal_Sun = {AU_KM}", "FM.SRP.SRPModel = Spherical"]
    L += ["FM.ErrorControl = RSSState", "Create Propagator Prop", "Prop.FM = FM", f"Prop.Type = {integ[0]}", f"Prop.Accuracy = {integ[1]}", "Prop.InitialStepSize = 60",
          "Prop.MinStep = 0", f"Prop.MaxStep = {min(86400.0, c['days'] * 864.0)}", "Prop.MaxStepAttempts = 100", "Prop.StopIfAccuracyIsViolated = false",
          "Create ReportFile R", f"R.Filename = '{out}'", "R.Precision = 17", "R.WriteHeaders = false", "R.ColumnWidth = 26", "R.WriteReport = true"]
    kick = c.get("kick") if s.get("kick") else None
    if kick:
        L += ["Create ImpulsiveBurn Kick", "Kick.CoordinateSystem = Local", "Kick.Origin = Sun", "Kick.Axes = LVLH",
              *[f"Kick.Element{i + 1} = {v / 1000:.17g}" for i, v in enumerate(kick["rtn"])]]
    L.append("BeginMissionSequence")
    marks = {round(c["days"] * 86400 * k / REPORTS, 6): "report" for k in range(1, REPORTS + 1)}
    acts = {}
    if burn:
        acts[burn["on"] * 86400] = "BeginFiniteBurn Burn(Sat)"
        acts[burn["off"] * 86400] = "EndFiniteBurn Burn(Sat)"
    if kick:
        acts[kick["day"] * 86400] = "Maneuver Kick(Sat)"
    last = 0.0
    for t in sorted({*marks, *acts}):
        L.append(f"Propagate Prop(Sat) {{Sat.ElapsedSecs = {t - last:.17g}}}")   # counted from the last stop
        last = t
        if t in acts:
            L.append(acts[t])
        if t in marks:
            L.append("Report R Sat.TDBModJulian " + " ".join(f"Sat.SunEq.{n}" for n in ("X", "Y", "Z", "VX", "VY", "VZ")) + " Sat.TotalMass")
    return "\n".join(q if q.startswith(("Create", "GMAT", "Begin", "End", "Propagate", "Report", "Maneuver")) else "GMAT " + q for q in L) + "\n", sorted(marks)


def launch(name, text, out):
    """Run a script in GMAT; the rows of its report file."""
    path = os.path.join(WORK, name + ".script")
    with open(path, "w") as f:
        f.write(text)
    if os.path.exists(out):
        os.remove(out)
    r = subprocess.run(["./GmatConsole", "--logfile", os.path.join(WORK, name + ".log"), "--run", path], cwd=os.path.join(GMAT, "bin"),
                       capture_output=True, text=True, timeout=100)
    if not os.path.exists(out) or "**** ERROR" in r.stdout or "Mission run completed" not in r.stdout:
        raise SystemExit(f"GMAT failed on {name}:\n" + r.stdout[-3000:])
    with open(out) as f:
        return [[float(x) for x in ln.split()] for ln in f if ln.strip()]


def fly(case, step, K, integ):
    integ = (integ[0], CASES[case].get("tol", integ[1]))
    name = f"{case}-{step[0]}-{integ[0]}"
    out = os.path.join(WORK, name + ".txt")
    text, marks = script(case, step, K, integ, out)
    rows = launch(name, text, out)
    if len(rows) != len(marks):
        raise SystemExit(f"{name}: {len(rows)} rows, not {len(marks)}")
    return [[t, *row[1:]] for t, row in zip(marks, rows)]


def missing():
    """What a live run needs and doesn't find (empty: GMAT can fly)."""
    need = [os.path.join(GMAT, "bin", "GmatConsole"), *(os.path.join(NAIF, "generic", f) for f in ("de440s.bsp", "jup365.bsp"))]
    return [p for p in need if not os.path.exists(p)]


def fly_now():
    """Every step flown in GMAT now, from the kept starts, with our engine's numbers of today: {(case, step): rows}."""
    os.makedirs(WORK, exist_ok=True)
    K, jobs = constants(), {}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for case, c in CASES.items():
            with open(os.path.join(REF, case + ".json")) as f:
                s = json.load(f)["stateKmKmS"]
            c["_state"] = (s[:3], s[3:])
            for step in c["steps"]:
                jobs[(case, step[0])] = pool.submit(fly, case, step, K, INTEGRATORS[0])
    return {k: q.result() for k, q in jobs.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cases", nargs="*")
    a = ap.parse_args()
    import spiceypy as sp
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(REF, exist_ok=True)
    K = constants()
    for case in a.cases or CASES:
        c = CASES[case]
        sp.kclear()
        for k in ["generic/de440s.bsp", *c["kernels"]]:
            sp.furnsh(os.path.join(NAIF, k))
        mjd, et = tdb_mjd(dt.datetime.fromisoformat(c["start"]), sp)
        s, _ = sp.spkgeo(c["craft"], et, "J2000", 10)
        c["_state"] = (list(s[:3]), list(s[3:]))
        ref = {"case": case, "gmat": "R2025a", "startTdb": c["start"], "stateKmKmS": [float(x) for x in s], "constants": {"gmKm3S2": K["gm"], "luminosityW": K["luminosityW"]},
               "columns": "seconds since the start, x y z (km), vx vy vz (km/s), mass (kg); from the Sun, equatorial J2000", "steps": {}}
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            runs = [[pool.submit(fly, case, step, K, i) for i in INTEGRATORS] for step in c["steps"]]
        for step, pair in zip(c["steps"], runs):
            A, B = (q.result() for q in pair)
            own = max(math.dist(p[1:4], q[1:4]) for p, q in zip(A, B))
            ref["steps"][step[0]] = {"ownErrorKm": own, "rows": A}
            print(f"{case:22} {step[0]:12} GMAT's own error {own:.3g} km", flush=True)
        with open(os.path.join(REF, case + ".json"), "w") as f:
            json.dump(ref, f, separators=(",", ":"))
            f.write("\n")
        lo, hi = (dt.datetime(2000, 1, 1) + dt.timedelta(seconds=et + q * 86400 + 43200) for q in (-5, c["days"] + 5))
        bsp = os.path.join(REF, case + ".bsp")
        if os.path.exists(bsp):
            os.remove(bsp)
        subprocess.run([sys.executable, "-m", "jplephem", "excerpt", "--targets", "1,2,3,4,5,6,7,8,9,10,301,399", lo.strftime("%Y/%m/%d"), hi.strftime("%Y/%m/%d"),
                        os.path.join(NAIF, "generic", "de440s.bsp"), bsp], check=True, stdout=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
