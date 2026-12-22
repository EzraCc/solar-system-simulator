#!/usr/bin/env python3
"""How far the engine's planets (and moons) are from JPL Horizons (PL1).

Compares engine positions with Horizons over 1955-2040:
  - Mercury..Neptune and Pluto: body centres (x99, 999), Sun-centred,
    ecliptic J2000, every 5 days (Mercury's 88-day orbit still gets ~18
    samples per lap);
  - the Moon (geocentric) and the moons drawn in system views
    (planet-centred), every 10,511 min (~7.3 d, not commensurate with any
    orbit, so the samples sweep every orbital phase).
Horizons is queried with TIME_TYPE=UT: the catalog's dates are UTC and the
engine takes them as days since 2000-01-01T12:00Z.

The engine is run headless (Playwright, as the other check_v2_* tools) and
asked for exactly what the apps draw: computeStateVector(PLANET_ELEMENTS[p])
(or the small-body / satellite models). With --fixes it loads
data/bodies/planet_fixes.json into the engine first (setPlanetFixes), to
measure "after".

Errors (model minus Horizons, km) are split on the true state's frame:
radial, along-track, cross-track; along-track / speed is the timing
error. Bounds (docs/v2-port-plan.md §7.1): |dr| <= 1,000 km for planets,
1e-5 * r for moons (r from the planet), and for moons |along| / speed <= 60 s. Floor: Horizons' own accuracy (DE440/441 planets: well
below these bounds everywhere; see the report).

Writes docs/fit-reports/planets.md (or --out) and prints a table.
Horizons responses are cached in sources/horizons/fit_horizons_path (shared with
fit_horizons_path.py).

  tools/.venv/bin/python tools/check_planets_horizons.py [--fixes] [--no-moons] [--json out.json]
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import socket
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fit_horizons_path import hz_get, HorizonsUnavailable  # noqa: E402  (cached, rate-limited client)

AU_KM = 149597870.7
SEC_PER_DAY = 86400.0
J2000_JD = 2451545.0
REL_POS = 1e-5       # moons: of the distance from their planet
PLANET_KM = 1000.0   # planets (planet_encounters.POS_KM; until 2026-12-22 1e-5 of the Sun distance)
TIMING_S = 60.0
START, STOP = dt.datetime(1955, 1, 1), dt.datetime(2040, 12, 31)

PLANETS = [("Mercury", "199"), ("Venus", "299"), ("Earth", "399"), ("Mars", "499"), ("Jupiter", "599"),
           ("Saturn", "699"), ("Uranus", "799"), ("Neptune", "899"), ("Pluto", "999")]
# Moons: (engine name, Horizons id, primary, Horizons centre)
MOONS = [("Moon", "301", "Earth", "399"), ("Phobos", "401", "Mars", "499"), ("Deimos", "402", "Mars", "499"),
         ("Io", "501", "Jupiter", "599"), ("Europa", "502", "Jupiter", "599"), ("Ganymede", "503", "Jupiter", "599"),
         ("Callisto", "504", "Jupiter", "599"), ("Enceladus", "602", "Saturn", "699"), ("Tethys", "603", "Saturn", "699"),
         ("Dione", "604", "Saturn", "699"), ("Rhea", "605", "Saturn", "699"), ("Titan", "606", "Saturn", "699"),
         ("Iapetus", "608", "Saturn", "699"), ("Miranda", "705", "Uranus", "799"), ("Ariel", "701", "Uranus", "799"),
         ("Umbriel", "702", "Uranus", "799"), ("Titania", "703", "Uranus", "799"), ("Oberon", "704", "Uranus", "799"),
         ("Triton", "801", "Neptune", "899"), ("Nereid", "802", "Neptune", "899"), ("Charon", "901", "Pluto", "999")]


def hz_vectors(target, centre, step, start=START, stop=STOP, chunk_years=None, texts=None):
    """[(jd_ut, pos AU, vel AU/day)], Horizons, ecliptic J2000, UT. texts: a list
    to append the raw responses to (for their sha256)."""
    out, revised = [], None
    spans = [(start, stop)]
    if chunk_years:
        spans, a = [], start
        while a < stop:
            b = min(stop, dt.datetime(a.year + chunk_years, 1, 1))
            spans.append((a, b)); a = b
    for a, b in spans:
        params = {"COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'500@{centre}'",
                  "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D",
                  "CSV_FORMAT": "YES", "OBJ_DATA": "NO", "TIME_TYPE": "UT",
                  "START_TIME": f"'{a:%Y-%m-%d %H:%M}'", "STOP_TIME": f"'{b:%Y-%m-%d %H:%M}'",
                  "STEP_SIZE": f"'{step}'"}
        text = hz_get(params)
        if texts is not None:
            texts.append(text)
        if "$$SOE" not in text:
            raise HorizonsUnavailable(f"no vectors for {target}@{centre}: {text[-400:]}")
        m = re.search(r"Ephemeris / \S+ (\w{3}) (\d+) [\d:]+ (\d{4})", text)
        revised = revised or (m and f"{m.group(3)}-{m.group(1)}-{m.group(2)}")
        for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            st = [float(v) for v in p[2:8]]
            if not any(st):
                continue
            out.append((float(p[0]), st[:3], st[3:]))
    # chunk edges repeat a row
    seen, rows = set(), []
    for r in out:
        if r[0] not in seen:
            seen.add(r[0]); rows.append(r)
    return rows


ENGINE_JS = """async ({ jobs, fixes }) => {
  const E = await import('/engine/index.js');
  if (fixes) E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json());
  const out = {};
  for (const job of jobs) {
    const pos = [], vel = [];
    if (job.kind === 'planet') {
      for (const t of job.ts) {
        const s = job.name === 'Pluto' ? E.computeSmallBodyState(E.SMALL_BODIES.pluto.elements, t)
          : E.computeStateVector(E.PLANET_ELEMENTS[job.name], t);
        pos.push(s.pos);
        vel.push(job.name === 'Pluto' ? s.vel : E.planetVelocityAtDays(job.name, t));
      }
    } else {
      const m = job.name === 'Moon' ? { elements: E.MOON_ELEMENTS } : E.systemMoons(job.primary).find((x) => x.name === job.name);
      for (const t of job.ts) {
        const s = E.computeSatelliteOffset(m.elements, t);
        pos.push(s.posAU); vel.push(s.velAU);
      }
    }
    out[job.id] = { pos, vel };
  }
  return out;
}"""


def run_engine(jobs, fixes):
    return run_engine_js(ENGINE_JS, {"jobs": jobs, "fixes": fixes})


def run_engine_js(js, arg):
    """Evaluate js(arg) in a headless page served from the repo root."""
    from playwright.sync_api import sync_playwright
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/engine/README.md")
            res = page.evaluate(js, arg)
            b.close()
        if errs:
            raise RuntimeError("; ".join(errs))
        return res
    finally:
        srv.terminate(); srv.wait(timeout=5)


def rtn(tp, tv, mp):
    """km arrays: total, radial, along, cross; timing s (positive = model ahead)."""
    d = (mp - tp) * AU_KM
    vhat = tv / np.linalg.norm(tv, axis=1)[:, None]
    h = np.cross(tp, tv)
    hhat = h / np.linalg.norm(h, axis=1)[:, None]
    rhat = np.cross(vhat, hhat)
    along = np.einsum("ij,ij->i", d, vhat)
    speed = np.linalg.norm(tv, axis=1) * AU_KM / SEC_PER_DAY
    return (np.linalg.norm(d, axis=1), np.einsum("ij,ij->i", d, rhat), along,
            np.einsum("ij,ij->i", d, hhat), along / speed)


def summarise(name, truth, model, moon=False):
    jd = np.array([r[0] for r in truth])
    tp = np.array([r[1] for r in truth]); tv = np.array([r[2] for r in truth])
    mp = np.array(model["pos"]); mv = np.array(model["vel"])
    tot, rad, alo, cro, timing = rtn(tp, tv, mp)
    r_km = np.linalg.norm(tp, axis=1) * AU_KM
    rel = tot / r_km
    dv = np.linalg.norm(mv - tv, axis=1) / np.linalg.norm(tv, axis=1)
    within = (rel <= REL_POS) & (np.abs(timing) <= TIMING_S) if moon else tot <= PLANET_KM
    i = int(np.argmax(tot))
    years = (jd - J2000_JD) / 365.25 + 2000
    # error by decade (max km), to see where it grows
    dec = {}
    for y, e in zip(years, tot):
        k = int(y // 10 * 10); dec[k] = max(dec.get(k, 0), e)
    return {"name": name, "n": len(jd), "maxKm": float(tot.max()), "medKm": float(np.median(tot)),
            "maxRel": float(rel.max()), "medRel": float(np.median(rel)),
            "maxRadial": float(np.abs(rad).max()), "maxAlong": float(np.abs(alo).max()), "maxCross": float(np.abs(cro).max()),
            "maxTimingS": float(np.abs(timing).max()), "medTimingS": float(np.median(np.abs(timing))),
            "maxRelVel": float(dv.max()), "worstAt": f"{years[i]:.2f}",
            "fracWithin": float(within.mean()), "boundKm": float(np.median(r_km) * REL_POS) if moon else PLANET_KM,
            "byDecade": {str(k): float(v) for k, v in sorted(dec.items())}}


def fmt(x):
    return f"{x:,.0f}" if x >= 10 else f"{x:.2f}"


def table(rows, moons=False):
    head = ("| Body | Samples | Max km | Median km | Max / r | Radial | Along | Cross | Max timing | Median timing | "
            "Within bound | Worst (year) |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    lines = [head]
    for s in rows:
        lines.append(f"| {s['name']} | {s['n']} | {fmt(s['maxKm'])} | {fmt(s['medKm'])} | {s['maxRel']:.1e} | "
                     f"{fmt(s['maxRadial'])} | {fmt(s['maxAlong'])} | {fmt(s['maxCross'])} | "
                     f"{s['maxTimingS']:,.0f} s | {s['medTimingS']:,.0f} s | {100 * s['fracWithin']:.0f}% | {s['worstAt']} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixes", action="store_true", help="measure with data/bodies/planet_fixes.json loaded")
    ap.add_argument("--no-moons", action="store_true")
    ap.add_argument("--json", help="also write the summaries as JSON")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "fit-reports", "planets.md"))
    ap.add_argument("--no-md", action="store_true")
    a = ap.parse_args()

    truth, jobs = {}, []
    for name, hid in PLANETS:
        truth[name] = hz_vectors(hid, "10", "5 d")
        jobs.append({"id": name, "kind": "planet", "name": name, "ts": [r[0] - J2000_JD for r in truth[name]]})
        print(f"  {name}: {len(truth[name])} Horizons rows", file=sys.stderr)
    if not a.no_moons:
        for name, hid, prim, cen in MOONS:
            try:
                truth[name] = hz_vectors(hid, cen, "10511 m")
            except HorizonsUnavailable as e:
                print(f"  {name}: skipped ({str(e)[:120]})", file=sys.stderr); continue
            jobs.append({"id": name, "kind": "moon", "name": name, "primary": prim, "ts": [r[0] - J2000_JD for r in truth[name]]})
            print(f"  {name}: {len(truth[name])} Horizons rows", file=sys.stderr)
    model = run_engine(jobs, a.fixes)
    planets = [summarise(n, truth[n], model[n]) for n, _ in PLANETS]
    moons = [summarise(n, truth[n], model[n], moon=True) for n, *_ in MOONS if n in model]
    before = None
    if a.fixes:  # the analytic model too, for the before/after report
        pjobs = [j for j in jobs if j["kind"] == "planet"]
        m0 = run_engine(pjobs, False)
        before = [summarise(n, truth[n], m0[n]) for n, _ in PLANETS]
        print("analytic model (fixes off):"); print(table(before)); print(); print("with planet fixes:")
    print(table(planets)); print(); print(table(moons))
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"planets": planets, "moons": moons, "fixes": a.fixes, "before": before}, f, indent=1)
    if not a.no_md:
        write_md(a.out, planets, moons, a.fixes, before)


def fixes_table():
    """Fix counts and size per body from data/bodies/planet_fixes.json."""
    import gzip
    pth = os.path.join(ROOT, "data", "bodies", "planet_fixes.json")
    with open(pth) as f:
        d = json.load(f)
    lines = ["| Body | Method | Fixes | Mean spacing | Raw KB | Gzip KB |", "|---|---|---|---|---|---|"]
    tot = [0, 0, 0]
    for name, b in d["bodies"].items():
        raw = json.dumps(b["fixes"], separators=(",", ":")).encode()
        c = d["calculated"]["bodies"].get(name, {})
        n, kb, gz = len(b["fixes"]), len(raw) / 1024, len(gzip.compress(raw, 9, mtime=0)) / 1024
        tot = [tot[0] + n, tot[1] + kb, tot[2] + gz]
        lines.append(f"| {name} | {b['method']} | {n} | {c.get('meanSpacingDays', 0):.0f} d | {kb:.1f} | {gz:.1f} |")
    whole = open(pth, "rb").read()
    lines.append(f"| **All** | | **{tot[0]}** | | {tot[1]:.1f} | {tot[2]:.1f} |")
    return ("\n".join(lines) + f"\n\nWhole file (with sources and the calculated layer): {len(whole) / 1024:.0f} KB raw, "
            f"{len(gzip.compress(whole, 9, mtime=0)) / 1024:.0f} KB gzip. Engine {d['calculated']['engine']}, tool `{d['calculated']['tool']}`.")


def write_md(path, planets, moons, fixes, before=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    when = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    dec_years = sorted({k for s in planets for k in s["byDecade"]})
    dec = "| Body | " + " | ".join(dec_years) + " |\n|---|" + "---|" * len(dec_years) + "\n" + "\n".join(
        f"| {s['name']} | " + " | ".join(fmt(s["byDecade"].get(k, 0)) for k in dec_years) + " |" for s in planets)
    extra = ""
    if before:
        extra = f"""
## Planets, analytic model (fixes off; what v1 draws)

{table(before)}

## Planet fixes (`data/bodies/planet_fixes.json`)

{fixes_table()}
"""
    body = f"""# Planet positions against JPL Horizons ({'with planet fixes' if fixes else 'engine analytic model'})

Generated {when} by `tools/check_planets_horizons.py{' --fixes' if fixes else ''}` (PL1).

- **Truth:** JPL Horizons vectors, body centres (199 … 899, 999), Sun-centred, ecliptic J2000, `TIME_TYPE=UT`, every 5 days, 1955-01-01 to 2040-12-31. Moons: planet-centred, every 10,511 min (~7.3 d).
- **Model:** the engine as the apps draw it: `computeStateVector(PLANET_ELEMENTS[p], t)` (JPL's "Approximate Positions of the Planets" elements with rates), Pluto's osculating elements (`SMALL_BODIES.pluto`), `computeSatelliteOffset` for moons. Velocity: `planetVelocityAtDays` (the derivative of the drawn position).
- **Error split** on Horizons' own state: radial, along-track, cross-track; timing = along-track / speed (positive: model ahead).
- **Bounds (plan §7.1):** planets |Δr| ≤ 1,000 km; moons |Δr| ≤ 1e-5 · r (r from the planet) and |timing| ≤ 60 s. "Within bound" = share of samples inside.
- **Floor:** Horizons' planetary ephemeris (DE440/441; R. S. Park et al., *Astron. J.* 161, 105, 2021) is far below these bounds for every planet over this span, so the bounds bind, not the floor.

## Planets (Sun-centred){' with planet fixes' if fixes else ''}

{table(planets)}
{extra}
### Largest error per decade (km)

{dec}

## Moons (planet-centred)

Not fixed (PL1 leaves moons analytic; they ride on their planet, so the planet fixes move them by the planet's correction only). No moon meets 1e-5 · r: for the Moon that would be ~4 km. The Moon's large error is a rate bug in `computeSatelliteOffset`: it advances the mean anomaly with the sidereal period (27.3217 d; the anomalistic is 27.5546 d) and the argument of perigee with the 8.85-year apsidal period (the period of the longitude of perigee; ω's own is ~6.0 years), so its mean longitude drifts by ~0.06°/day away from the elements' epoch (2000). Fixing it changes what v1 draws; left for a decision.

{table(moons)}
"""
    with open(path, "w") as f:
        f.write(body)
    print(f"wrote {os.path.relpath(path, ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
