#!/usr/bin/env python3
"""Write engine/gravityfields.js: the gravity fields of Venus, Earth, and Mars that craft paths use close to them.

Reads the field files that come with GMAT (docs/local-files.md), keeps them to degree and order 8, and takes the
normalisation off. Degree 8 is enough: against degree 20 a pass is off by 0.65 s and 17 km at most after 45 to 180 days,
against 21 s and up to 940 km with the flattening alone (docs/physics-tests/). C20 isn't written: the engine has it
(J2_KM in engine/coastlegs.js).

    tools/.venv/bin/python tools/build_gravity_fields.py [--check]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gmat_run  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "engine", "gravityfields.js")
DEGREE = 8
FILES = {"Venus": ("venus/MGNP180U.cof", "MGNP180U, Magellan (Konopliv, Banerdt & Sjogren 1999, Icarus 139, 3)"),
         "Earth": ("earth/JGM2.cof", "JGM-2 (Nerem et al. 1994, J. Geophys. Res. 99, 24421)"),
         "Mars": ("mars/Mars50c.cof", "Mars50c, Mariner 9 and Viking (Konopliv & Sjogren 1995, JPL Publication 95-5)")}


def read(name):
    R, terms = None, []
    with open(os.path.join(gmat_run.GMAT, "data", "gravity", name)) as f:
        for ln in f:
            if ln.startswith("POTFIELD"):
                R = float(ln[17:].split()[1]) / 1000      # after the two degrees and a flag: GM, radius, a scale
            elif ln.startswith("RECOEF"):
                n, m = int(ln[6:11]), int(ln[11:14])
                if n <= DEGREE and (n, m) != (2, 0):
                    q = gmat_run.norm(n, m)
                    terms.append((n, m, float(ln[17:38]) * q, float(ln[38:59].strip() or 0) * q))
    assert 1000 < R < 10000, (name, R)
    assert len(terms) == sum(n + 1 for n in range(2, DEGREE + 1)) - 1, name
    return R, sorted(terms)


def text():
    L = ["// gravityfields.js -- written by tools/build_gravity_fields.py; don't edit by hand.",
         f"// Gravity fields to degree and order {DEGREE}, past the flattening (C20 is J2_KM in coastlegs.js): R the reference",
         "// radius in km, terms [n, m, C, S] unnormalised, in the planet's own turning axes. Sources, all NASA/JPL models",
         "// as distributed with NASA's GMAT R2025a:"]
    L += [f"//   {b}: {src}" for b, (_, src) in FILES.items()]
    L.append("export const GRAVITY_FIELDS = {")
    for b, (name, _) in FILES.items():
        R, terms = read(name)
        row = [f"[{n},{m},{c:.7g},{s:.7g}]" for n, m, c, s in terms]
        L.append(f"  {b}: {{ R: {R:.8g}, terms: [")
        L += ["    " + ", ".join(row[i:i + 4]) + "," for i in range(0, len(row), 4)]
        L.append("  ] },")
    return "\n".join(L + ["};"]) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        with open(OUT) as f:
            sys.exit(0 if f.read() == text() else "engine/gravityfields.js differs from its sources")
    new = text()
    with open(OUT, "w") as f:
        f.write(new)
    print("written:", os.path.relpath(OUT))
