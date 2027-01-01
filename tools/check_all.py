#!/usr/bin/env python3
"""Run the project's checks with one command, side by side.

    tools/.venv/bin/python tools/check_all.py            # quick: engine, data and build (about 15 s)
    tools/.venv/bin/python tools/check_all.py --full     # plus the v2 rendering and UI checks (about 2 min)
    tools/.venv/bin/python tools/check_all.py --only check_frames,check_v2_ui

Each check is its own script and process, headless, and needs no network
(Horizons responses come from the local archive). Logs go to
tools/.cache/checks/<name>.log. Exit code 1 if any check fails.

Not here: tools that report instead of passing or failing, or that fetch
(check_horizons, check_planets_horizons, check_nbody_horizons and
check_nbody_systems, check_moon_fixes, check_provisional_fixes, check_nssdca,
check_siddiqi), and the checks of v1, which is frozen.
"""
import argparse
import concurrent.futures
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, ".cache", "checks")
# name -> what it covers. The longest first, so they don't hold up the end.
QUICK = {
    "check_v2_planet_states": "planet states shipped with each flight",
    "check_engine_nbody": "n-body integrator",
    "check_engine_gmat": "the physics against NASA's GMAT; recorded for this engine version",
    "check_v2_parity": "built v2 data against data/",
    "check_earth_moon_coasts": "coasts near Earth against Horizons",
    "check_encounters": "planets at every encounter; flybys flown against Horizons",
    "check_coast_legs": "coast legs",
    "check_asteroid_gravity": "Vesta and Ceres pulling on Dawn, against its record",
    "check_horizons_data": "Horizons data check: made-up cases, committed flags, held Horizons rows",
    "check_planet_tables": "craft files on older planet tables moved to DE440; every file's record of its table",
    "check_handovers": "drawn positions where a path passes between Sun and planet, every flight",
    "check_pull_tool": "Horizons tool: encounters found, fix ids",
    "check_unknown_force": "Unknown forces: found where one acted, refused where none did",
    "check_body_data": "planets, moons, asteroids: held rows and waypoints against JPL's files",
    "check_anchor_path": "calculated paths: New Horizons from three anchors, against its fixes",
    "check_pipeline": "mission-audit runner, text tool, thrust pieces",
    "check_assemble_flight": "one flight file from calculated stretches, stays, and Horizons stretches",
    "check_departure": "calculated flights and launches straight out leave from the pad and join their path",
    "check_launch_jpl": "launches near Earth against JPL: New Horizons, Parker, STEREO; when each left against the published burn",
    "check_planet_refit": "refitting one planet's waypoints keeps the others'",
    "check_planned_spans": "which stretches the app draws as planned",
    "check_frames": "frame and sign conventions",
    "check_engine_gm": "the tools' masses are the engine's own",
    "check_bundle": "the published copy, its code joined into one file, against the source",
    "check_mars_moons": "Phobos and Deimos without their fixes, against held Horizons rows",
    "check_open_orbits": "comets that pass the Sun once; 3I/ATLAS against held Horizons rows",
    "check_v2_core": "engine smoke test",
    "check_subcraft": "sub-craft paths",
    "check_v2_loader": "v2 data loader",
    "check_schema2": "flight file schema",
    "check_v2_budget": "v2 data sizes",
}
FULL = {"check_v2_paths": "paths worked out in the background: exact, in the right order, and without a worker",
        "check_v2_render": "v2 drawing", "check_v2_ui": "v2 interface",
        "check_v2_views": "every mission's views opened while playing: one animation loop, no errors"}
LOCAL_ONLY = {"check_earth_moon_coasts", "check_body_data"}       # read sources/, which isn't in git
ARGS = {"check_earth_moon_coasts": ["--strict"]}
TIMEOUT_S = 600


def run(name):
    t0 = time.time()
    log = os.path.join(LOGS, name + ".log")
    with open(log, "w") as f:
        try:
            rc = subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), *ARGS.get(name, [])],
                                stdout=f, stderr=subprocess.STDOUT, timeout=TIMEOUT_S).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    return name, rc, time.time() - t0, log


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--full", action="store_true", help="also the slow rendering and UI checks")
    ap.add_argument("--only", help="comma-separated check names")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 4),
                    help="checks at the same time (default: a quarter of the cores; the browser ones use several each)")
    args = ap.parse_args()
    known = {**FULL, **QUICK}
    names = [n for n in args.only.split(",") if n] if args.only else list(known if args.full else QUICK)
    unknown = [n for n in names if n not in known]
    if unknown:
        ap.error("unknown checks: " + ", ".join(unknown))
    skipped = []
    if not os.path.isdir(os.path.join(os.path.dirname(HERE), "sources", "horizons", "fit_horizons_path")):
        skipped = [n for n in names if n in LOCAL_ONLY]
    names = [n for n in names if n not in skipped]
    os.makedirs(LOGS, exist_ok=True)
    t0, failed = time.time(), []
    with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as pool:
        for f in concurrent.futures.as_completed([pool.submit(run, n) for n in names]):
            name, rc, s, log = f.result()
            print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:26} {s:5.0f} s  {known[name]}", flush=True)
            if rc != 0:
                failed.append(name)
                with open(log, errors="replace") as fh:
                    lines = fh.read().splitlines()
                bad = [ln for ln in lines if "FAIL" in ln or "Error" in ln] or lines[-5:]
                print("\n".join("       " + ln.strip()[:240] for ln in bad[:8]) + f"\n       log: {os.path.relpath(log)} (exit {rc})")
    for n in skipped:
        print(f"skip {n:26}          needs the local Horizons archive (docs/local-files.md)")
    print(f"\n{len(names) - len(failed)}/{len(names)} checks passed in {time.time() - t0:.0f} s" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
