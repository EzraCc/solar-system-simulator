#!/usr/bin/env python3
"""Refitting one planet's waypoints keeps the others' (tools/fit_planet_fixes.py --only X --write).

Runs the tool itself on a copy of data/bodies/planet_fixes.json, twice: Pluto, then Neptune on the result. Horizons and the
engine are stood in for by made-up orbits, so this needs no archive and no network; it tests what is written, not the fit.
Until 2026-12-31 the file came out with the refitted planet alone.

    tools/.venv/bin/python tools/check_planet_refit.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fit_planet_fixes as F  # noqa: E402

STEP = {b[1]: float(b[2].split()[0]) for b in F.BODIES}


def made_up_rows(target, centre, step, start, stop, chunk_years=None, texts=None):
    """A 30 AU circle, on the sample times the tool asks for."""
    t = np.arange(0, (stop - start).days + 0.5, STEP[target])
    w = 1e-4
    jd = F.J2000_JD - 0.5 + (start - F.dt.datetime(2000, 1, 1)).days + t
    texts.append(f"made up {target}")
    return [(float(j), [30 * np.cos(w * x), 30 * np.sin(w * x), 0.0], [-30 * w * np.sin(w * x), 30 * w * np.cos(w * x), 0.0])
            for j, x in zip(jd, t)]


def made_up_engine(js, arg):
    """The base model: the same circle, 1,500 km off. TT = UT."""
    if js == F.TT_JS:
        return [0.0] * len(arg)
    out = {"version": "made-up"}
    for job in arg["jobs"]:
        rows = made_up_rows(next(b[1] for b in F.BODIES if b[0] == job["name"]), "10", None, F.FIT_START, F.FIT_STOP, texts=[])
        out[job["id"]] = {"pos": [[r[1][0] + 1e-5, *r[1][1:]] for r in rows], "vel": [r[2] for r in rows]}
    return out


def refit(name, tmp):
    """The held file before, and what the tool writes for `--only name --write`."""
    new = os.path.join(tmp, "new.json")
    sys.argv = ["fit_planet_fixes.py", "--only", name, "--write", "--out", new]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        F.main()
    with open(F.OUT) as f, open(new) as g:
        before, after = json.load(f), json.load(g)
    shutil.copy(new, F.OUT)
    return before, after


def main():
    fails = 0

    def check(ok, what):
        nonlocal fails
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {what}")

    order = [b[0] for b in F.BODIES]
    F.hz_vectors, F.run_engine_js = made_up_rows, made_up_engine
    with tempfile.TemporaryDirectory() as tmp:
        held = os.path.join(tmp, "planet_fixes.json")
        shutil.copy(F.OUT, held)
        F.OUT = held
        for name in ("Pluto", "Neptune"):
            before, after = refit(name, tmp)
            others = [n for n in order if n != name]
            src = lambda d: {s["id"]: s for s in d["sources"]}
            own = "hz-" + next(b[1] for b in F.BODIES if b[0] == name)
            check(list(after["bodies"]) == order and all(after["bodies"].get(n) == before["bodies"].get(n) for n in others),
                  f"{name} refitted: the other {len(others)} planets' waypoints unchanged (the file has {len(after['bodies'])} planets)")
            check(after["bodies"][name] != before["bodies"].get(name), f"{name} refitted: its own waypoints are the new ones")
            check([s["target"] for s in after["sources"]] == [b[1] for b in F.BODIES]
                  and all(s == src(before).get(i) for i, s in src(after).items() if i != own) and src(after)[own] != src(before).get(own),
                  f"{name} refitted: one source each, only its own replaced")
            b0, b1 = before["calculated"], after["calculated"]
            stamp = {k: b0[k] for k in ("engine", "tool", "generated", "tolerances")}
            check(all(b1["bodies"].get(n) == {"fittedWith": stamp, **b0["bodies"].get(n, {})} for n in others)
                  and "fittedWith" not in b1["bodies"][name] and b1["engine"] == "made-up",
                  f"{name} refitted: the others' summaries keep the stamp they were fitted under")
    print(f"failed: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
