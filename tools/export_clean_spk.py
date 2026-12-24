#!/usr/bin/env python3
"""Export a craft's checked trajectory as a SPICE file Horizons (or anyone with SPICE) can load as it is.

    tools/.venv/bin/python tools/export_clean_spk.py stereo_a            # write sources/clean/stereo_a/
    tools/.venv/bin/python tools/export_clean_spk.py stereo_a --verify   # read the held file back and check it

Needs the raw files (tools/fetch_trajectory_files.py) and the committed flags
(tools/horizons_data_check.py --write). Every state in the file is a raw row
of the mission's own file, bit for bit: nothing is moved, smoothed or
computed. What changes is where interpolation may run. Each continuous
stretch becomes its own segment (type 13, the degree the source files use),
so no reader ever interpolates across a jump, and rows shown to be wrong are
left out. The minutes between the last row before a jump and the first after
it have no data, so the file has none either.

Where the record serves a plan and the mission has published reconstructions
(files.json: "cleaned"), the file is spliced instead: the source segments are
copied as they are, the reconstructions in place of the plan.

Written to sources/clean/<craft>/ (not in git):
  <craft>_clean.bsp   the trajectory, with these notes in its comment area
  CHANGES.csv         one line per change, with its evidence and raw rows
  README.txt          a one-page summary for the record's keepers
  SHA256SUMS
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import spiceypy as sp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_data_check as C  # noqa: E402
import source_store  # noqa: E402
from fetch_trajectory_files import local_path, manifest_path, sha256  # noqa: E402

CLEAN = os.path.join(source_store.SOURCES, "clean")
WINDOW = 6                  # rows; degree 11, as in the source files
REPO = "https://github.com/EzraCc/solar_simulator"
DID = {
    "file-join": "Segments end and start at this moment, as before. The jump between the two files is real in the data and stays.",
    "solution-jump": "No data between the two rows. Interpolation stops at each.",
    "listed-burn": "No data between the two rows. Interpolation stops at each.",
    "possible-burn": "No data between the two rows. Interpolation stops at each.",
    "before-launch": "These rows are left out: the record starts at the first row after liftoff.",
    "rough-rows": "Nothing changed: the rows are the mission's own.",
    "misplaced-row": "The wrong row is left out; the good rows on both sides are interpolated as one stretch.",
}
WHY = {
    "file-join": "two source files meet; both evaluated at the same moment differ by this much",
    "solution-jump": "flown from one row to the next under gravity, the position misses by more than a velocity change of this size "
                     "could make in the time between them",
    "listed-burn": "velocity step that a burn explains, at a published burn or momentum unload",
    "possible-burn": "velocity step that a burn explains; none published",
    "rough-rows": "many rows in a row with noise on them, back and forth; the sizes are the worst single step",
    "before-launch": "rows dated before liftoff",
    "misplaced-row": "the row is off its neighbours by this much and the next row is right again",
}


def load(craft):
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    with open(os.path.join(C.CHECKS, craft, "flags.json")) as f:
        flags = json.load(f)
    p = os.path.join(C.CHECKS, craft, "header.json")
    head = []
    if os.path.exists(p):
        with open(p) as f:
            head = json.load(f)["corrections"]
    return man, flags, head


def pieces(man, flags, spans):
    """[(file name, kind, centre, first time, last time, epochs, states)]: the stretches, joined over misplaced rows."""
    by = {s["name"]: s for s in spans}
    bridged = {(e["file"], e["rows"][0], e["rows"][1]) for e in flags["events"] if "misplaced-row" in e["flags"]}
    groups = []
    for k in flags["stretches"]:
        a, b = k["rows"]
        if groups and groups[-1][0] == k["file"] and (k["file"], groups[-1][1][-1][1], a) in bridged:
            groups[-1][1].append((a, b))
        else:
            groups.append((k["file"], [(a, b)]))
    out = []
    for name, runs in groups:
        s = by[name]
        i = np.concatenate([np.arange(a, b + 1) for a, b in runs])
        t = s["track"].t[i]
        out.append({"file": name, "kind": s["kind"], "centre": s["track"].centre, "rows": [runs[0][0], runs[-1][1]],
                    "t0": max(t[0], s["start"]), "t1": min(t[-1], s["end"]), "t": t, "x": s["track"].x[i]})
    return [p for p in out if len(p["t"]) >= 2 and p["t1"] > p["t0"]]


def tdb(et):
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(seconds=round(float(et)))).strftime("%Y-%b-%d %H:%M:%S")


def changes(flags):
    rows = []
    for e in flags["events"]:
        if e["flags"][0] == "file-join" and e["gapKm"] < 0.001:
            continue                    # the two files agree: nothing to report
        kind = e["flags"][0]
        ob = e.get("listed", {})
        spike = e.get("dontInterpolate", {})
        rows.append({"id": e["id"], "what": " + ".join(e["flags"]), "from_utc": e["from"], "to_utc": e["to"],
                     "source_file": e.get("file") or " -> ".join(e["files"]), "rows": "-".join(map(str, e["rows"])) if "rows" in e else "",
                     "position_jump_km": e["gapKm"], "velocity_step_m_s": e.get("dvMs", ""),
                     "worst_velocity_error_when_interpolated_m_s": spike.get("worstMs", ""),
                     "published_burn": f"{ob.get('name')} {ob.get('utc')}" + (f" {ob['dvMs']} m/s" if ob.get("dvMs") else "") if ob else "",
                     "evidence": WHY[kind], "change": DID[kind]})
    return rows


def table(man, spans, first):
    real = {e["name"]: os.path.basename(e["url"]).removesuffix(".bsp") for e in man["files"] if e.get("url")}
    out = [f"  {'Trajectory name':34} {'Start (TDB)':26} Stop (TDB)", f"  {'-' * 34} {'-' * 26} {'-' * 26}"]
    return out + [f"  {real[s['name']]:34} {tdb(max(s['start'], first)):26} {tdb(s['end'])}" for s in spans]


def readme(man, flags, head, ps, rows, spans, holes):
    ev = flags["events"]
    n = lambda f: sum(f == e["flags"][0] for e in ev)
    spikes = [e["dontInterpolate"]["worstMs"] for e in ev if "dontInterpolate" in e]
    span = sum(p["t1"] - p["t0"] for p in ps) + holes
    L = [f"{man['record']} ({man['horizonsId']}): checked trajectory", "",
         "What this is",
         f"  {man['craft']}_clean.bsp holds the same trajectory as the Horizons record revised {man['horizonsRevised']}, from the",
         f"  same {len(spans)} public files. Every state is copied bit for bit; no value was moved, smoothed or computed.",
         f"  Producer of the trajectory: {man['producer']}. They should confirm any change to it.",
         "  This check was made by the solar_simulator project and is not endorsed by NASA or JPL.", "",
         "How to use it",
         "  Load it in place of the merged file. It is a standard SPICE SPK (type 13, frame J2000, same object and centres).", "",
         *[f"  Not in this file: {z['from'][:10]} to {z['to'][:10]}, predictions with no public file." for z in man.get("servedOnly", [])],
         *([""] if man.get("servedOnly") else []),
         "What changed",
         f"  1. Interpolation no longer runs across {n('solution-jump')} places where the position jumps inside a source file.",
         f"     Each is now a segment boundary. Before, velocities within about half an hour were wrong, by up to {max(spikes):,.0f} m/s.",
         f"  2. {n('misplaced-row')} rows shown to be wrong are left out"
         + (f", and {sum(e['rows'][1] for e in ev if e['flags'][0] == 'before-launch')} rows dated before liftoff." if n("before-launch") else "."),
         f"  3. {n('listed-burn') + n('possible-burn')} velocity steps at burns without a jump are segment boundaries too.",
         f"  4. The time between the two rows at each boundary has no data, so requests there return an error: {holes / 3600:,.0f} hours",
         f"     in all, {100 * holes / span:.2f}% of the record. We don't know the motion in those minutes, so we don't state one.",
         "     If continuous coverage matters more, extending each segment to the middle of its gap would close them.",
         "  CHANGES.csv lists every change with its size, evidence, source file and row numbers.", "",
         "What did not change",
         "  The jumps themselves. They are where one orbit solution gives way to the next, and only the producer can refit them.", "",
         "Suggested corrections to the object page"]
    for h in head:
        L += [f"  - {h['field']}: now \"{h['now']}\"; should be \"{h['correct']}\".", f"    Evidence: {h['evidence']}"]
    L += ["", "Trajectory table with exact times (paste-ready)"] + table(man, spans, ps[0]["t0"])
    L += ["", "Reproduce", f"  {REPO}, data/horizons-check/README.md",
          f"  Tool: tools/export_clean_spk.py at commit {commit()}; check: {flags['tool']}; written with NAIF {sp.tkvrsn('TOOLKIT')}.", ""]
    return L


def commit():
    q = lambda *a: subprocess.run(["git", "-C", C.HERE, *a], capture_output=True, text=True).stdout.strip()
    return q("rev-parse", "--short=12", "HEAD") + (" with uncommitted changes" if q("status", "--porcelain", "--", ".") else "")


def splice_plan(craft, man, spans):
    """[(file name, path, from, to)]: Horizons' own file up to where it stops being tracked, then the reconstructions."""
    ours = C.cleaned_files(man, craft)
    base = [(s["name"], local_path(craft, s), s["start"], min(s["end"], ours[0]["start"])) for s in spans if s["start"] < ours[0]["start"]]
    return base + [(s["name"], local_path(craft, s), s["start"], s["end"]) for s in ours]


def segments(path, body):
    """[(descriptor, name, first, last, centre)] of one craft in one file, and the open handle."""
    h, out = sp.dafopr(path), []
    sp.dafbfs(h)
    while sp.daffna():
        d = sp.dafgs(5)
        dc, ic = sp.dafus(d, 2, 6)
        if ic[0] == body:
            out.append((d.copy(), sp.dafgn(41), float(dc[0]), float(dc[1]), int(ic[1])))
    return h, sorted(out, key=lambda q: q[2])


def splice_readme(man, flags, head, plan):
    z, p = flags["cleaned"], flags["plannedButServed"][0]
    L = [f"{man['record']} ({man['horizonsId']}): checked trajectory", "",
         "What this is",
         f"  {man['craft']}_clean.bsp: the file behind the Horizons record revised {man['horizonsRevised']} up to {z['from']}, then the",
         "  mission's own reconstructions. Every segment is copied bit for bit; no value was moved, smoothed or computed.",
         f"  Producer of the trajectory: {man['producer']}. They should confirm any change to it.",
         "  This check was made by the solar_simulator project and is not endorsed by NASA or JPL.", "",
         "How to use it",
         "  Load it in place of the merged file. It is a standard SPICE SPK (types 1 and 9, frame J2000, same object and centres).",
         "  Segments near Venus and Earth are relative to the planet; the navigation team used JPL DE430.", "",
         "What changed",
         f"  From {p['from']} to {p['to']} the record serves a plan made before that part was flown.",
         f"  It is off the reconstructions by {p['medianKm']:,.0f} km (median) and {p['maxKm']:,.0f} km at most ({p['maxAt'][:10]}).",
         f"  From {z['from']} to {z['to']} this file holds {len(z['files'])} reconstructions instead, each used to its own end.",
         "  After that it holds nothing. CHANGES.csv lists every join and flagged step in the new part.", "",
         "What did not change",
         "  The jumps where two files or two orbit solutions meet. Each is already a segment or record boundary.", "",
         "Suggested corrections to the object page"]
    for h in head:
        L += [f"  - {h['field']}: now \"{h['now']}\"; should be \"{h['correct']}\".", f"    Evidence: {h['evidence']}"]
    L += ["", "Trajectory table with exact times (paste-ready)", f"  {'Trajectory name':36} {'Start (TDB)':22} Stop (TDB)"]
    L += [f"  {n:36} {tdb(a):22} {tdb(b)}" for n, _, a, b in plan]
    return L + ["", "Reproduce", f"  {REPO}, data/horizons-check/README.md",
                f"  Tool: tools/export_clean_spk.py at commit {commit()}; check: {flags['tool']}; written with NAIF {sp.tkvrsn('TOOLKIT')}.", ""]


def write_splice(craft, man, flags, head):
    out, body = os.path.join(CLEAN, craft), int(man["horizonsId"])
    os.makedirs(out, exist_ok=True)
    plan = splice_plan(craft, man, C.used_files(man, craft))
    p = flags["plannedButServed"][0]
    rows = changes(flags["cleaned"])
    first = {k: "" for k in rows[0]}
    first.update(id="r001", what="plan replaced", from_utc=p["from"], to_utc=p["to"], source_file=p["file"], position_jump_km=p["maxKm"],
                 evidence=p["why"] + f"; the size is the largest distance from the reconstructions, on {p['maxAt'][:10]}",
                 change="The mission's reconstructions are used instead: " + ", ".join(f["name"] for f in flags["cleaned"]["files"]))
    for r in rows:
        r["change"] = "Kept as the mission's file has it."
    with open(os.path.join(out, "CHANGES.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, first.keys())
        w.writeheader()
        w.writerows([first] + rows)
    text = splice_readme(man, flags, head, plan)
    with open(os.path.join(out, "README.txt"), "w") as f:
        f.write("\n".join(text))
    bsp = os.path.join(out, f"{craft}_clean.bsp")
    if os.path.exists(bsp):
        os.remove(bsp)                 # our own earlier export
    used = {n for n, *_ in plan}
    note = [t.encode("ascii", "replace").decode() or " " for t in text] + [" ", "Source files (SHA-256)"] + \
           [f"  {e['sha256']}  {e['url']}" for e in man["files"] if e["name"] in used]
    h, n = sp.spkopn(bsp, f"{man['record']} checked"[:60], 200000), 0
    sp.dafac(h, note)
    for _, path, a, b in plan:
        src, segs = segments(path, body)
        for d, name, s0, s1, _c in segs:
            lo, hi = max(a, s0), min(b, s1)
            if hi > lo:
                sp.spksub(src, d, name, lo, hi, h)
                n += 1
        sp.dafcls(src)
    sp.spkcls(h)
    sums(craft, out)
    print(f"{craft}: {n} segments from {len(plan)} files, {len(rows) + 1} lines of changes; {os.path.getsize(bsp) / 1e6:.0f} MB in {os.path.relpath(out)}")


def verify_splice(craft, man, flags):
    """The spliced file against the files it was cut from, both read by NAIF's toolkit."""
    out, body, bad = os.path.join(CLEAN, craft), int(man["horizonsId"]), []

    def ok(cond, what):
        print(("ok   " if cond else "FAIL ") + what, flush=True)
        if not cond:
            bad.append(what)

    with open(os.path.join(out, "SHA256SUMS")) as f:
        ok(all(sha256(os.path.join(out, n)) == h for h, n in (q.split() for q in f)), "checksums")
    bsp, plan = os.path.join(out, f"{craft}_clean.bsp"), splice_plan(craft, man, C.used_files(man, craft))
    cov = sp.spkcov(bsp, body)
    win = [tuple(sp.wnfetd(cov, i)) for i in range(sp.wncard(cov))]
    ok(win == [(plan[0][2], plan[-1][3])], f"coverage: one run without a gap, {C.iso(win[0][0])} to {C.iso(win[-1][1])}")
    read = lambda path, et: [sp.spkgeo(body, t, "J2000", c)[0] for t, c in et]
    rng, worst, count = np.random.default_rng(2), 0.0, 0
    for _, path, a, b in plan:
        src, segs = segments(path, body)
        sp.dafcls(src)
        at = np.sort(rng.uniform(a + 2, b - 2, 1500))
        et = [(t, next(c for *_, s0, s1, c in segs if s0 < t < s1)) for t in at]
        sp.kclear()
        sp.furnsh(path)
        want = read(path, et)
        sp.kclear()
        sp.furnsh(bsp)
        worst, count = max(worst, float(np.abs(np.array(read(bsp, et)) - want).max())), count + len(et)
    sp.kclear()
    ok(worst == 0, f"{count} moments are the source files' own values, bit for bit (worst difference {worst} km)")
    return bad


def sums(craft, out):
    with open(os.path.join(out, "SHA256SUMS"), "w") as f:
        for n in (f"{craft}_clean.bsp", "CHANGES.csv", "README.txt"):
            f.write(f"{sha256(os.path.join(out, n))}  {n}\n")


def write(craft):
    man, flags, head = load(craft)
    if not flags["files"]:
        raise SystemExit(f"{craft}: not exported. No file behind its Horizons record is public, and the reconstructions have gaps "
                         "(flags.json: cleaned); use the mission's files with the flags.")
    if man.get("cleaned"):
        return write_splice(craft, man, flags, head)
    out = os.path.join(CLEAN, craft)
    spans = C.used_files(man, craft)
    if not all(s["track"].plain for s in spans):
        raise SystemExit(f"{craft}: nothing to export. Its file already breaks at every jump (flags.json), so the mission's own file "
                         "is the clean one; use it with the flags.")
    os.makedirs(out, exist_ok=True)
    ps = pieces(man, flags, spans)
    gaps = [b["t0"] - a["t1"] for a, b in zip(ps, ps[1:])]
    holes = float(sum(g for g in gaps if 0 < g < 86400))
    rows = changes(flags)
    with open(os.path.join(out, "CHANGES.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    text = readme(man, flags, head, ps, rows, spans, holes)
    with open(os.path.join(out, "README.txt"), "w") as f:
        f.write("\n".join(text))
    bsp = os.path.join(out, f"{craft}_clean.bsp")
    if os.path.exists(bsp):
        os.remove(bsp)                 # our own earlier export
    note = [t.encode("ascii", "replace").decode() or " " for t in text] + [" ", "Source files (SHA-256)"] + \
           [f"  {e['sha256']}  {e['url']}" for e in man["files"] if e.get("url") and e.get("horizonsStart")]
    h = sp.spkopn(bsp, f"{man['record']} checked"[:60], 200000)
    sp.dafac(h, note)
    for p in ps:
        w = min(WINDOW, len(p["t"]))
        seg = f"{p['file'].rsplit('.', 1)[0][-20:]} {p['rows'][0]}-{p['rows'][1]}" + (" PRED" if p["kind"] == "predicted" else "")
        sp.spkw13(h, int(man["horizonsId"]), p["centre"], "J2000", p["t0"], p["t1"], seg[:40], 2 * w - 1, len(p["t"]), p["x"], p["t"])
    sp.spkcls(h)
    sums(craft, out)
    print(f"{craft}: {len(ps)} segments, {sum(len(p['t']) for p in ps)} rows, {len(rows)} changes, "
          f"{holes / 3600:.1f} h without data; {os.path.getsize(bsp) / 1e6:.0f} MB in {os.path.relpath(out)}")


def verify(craft):
    """Read the file back with NAIF's own toolkit. Returns the list of failures."""
    man, flags, _ = load(craft)
    if man.get("cleaned"):
        return verify_splice(craft, man, flags)
    out, bad = os.path.join(CLEAN, craft), []

    def ok(cond, what):
        print(("ok   " if cond else "FAIL ") + what, flush=True)
        if not cond:
            bad.append(what)

    with open(os.path.join(out, "SHA256SUMS")) as f:
        ok(all(sha256(os.path.join(out, n)) == h for h, n in (q.split() for q in f)), "checksums")
    body, bsp = int(man["horizonsId"]), os.path.join(out, f"{craft}_clean.bsp")
    spans = C.used_files(man, craft)
    ps = pieces(man, flags, spans)
    sp.kclear()
    sp.furnsh(bsp)
    cov = sp.spkcov(bsp, body)
    win = [sp.wnfetd(cov, i) for i in range(sp.wncard(cov))]
    want = []
    for p in ps:
        if want and p["t0"] <= want[-1][1]:
            want[-1][1] = max(want[-1][1], p["t1"])
        else:
            want.append([p["t0"], p["t1"]])
    ok(np.allclose(win, want, atol=0, rtol=0), f"coverage: {len(win)} runs, exactly the unflagged rows")
    # Stored rows: every segment's first and last, and every 37th between. Between rows: the source file's own interpolation,
    # wherever its window touches nothing flagged.
    worst_row, mid = 0.0, []
    for n, p in enumerate(ps):
        inside = np.where((p["t"] >= p["t0"]) & (p["t"] < p["t1"]))[0]
        for i in sorted({inside[0], *inside[::37].tolist()}):
            worst_row = max(worst_row, float(np.abs(sp.spkgeo(body, p["t"][i], "J2000", p["centre"])[0] - p["x"][i]).max()))
        if len(p["t"]) > 14:
            mid += [(p, 0.5 * (p["t"][i] + p["t"][i + 1])) for i in range(6, len(p["t"]) - 7, 211)]
    ok(worst_row < 1e-7, f"stored rows come back as they were (worst difference {worst_row:.1e} km)")
    tr = {s["name"]: s["track"] for s in spans}
    d = 0.0
    for name in tr:
        q = [(p, t) for p, t in mid if p["file"] == name]
        skip = [(C.et_of(C.hf.utc(e["dontInterpolate"]["from"])) - 1, C.et_of(C.hf.utc(e["dontInterpolate"]["to"])) + 1)
                for e in flags["events"] if e.get("file") == name and "dontInterpolate" in e]
        q = [(p, t) for p, t in q if not any(a <= t <= b for a, b in skip)]
        if q:
            src = tr[name].states([t for _, t in q])
            got = np.array([sp.spkgeo(body, t, "J2000", p["centre"])[0] for p, t in q])
            d = max(d, float(np.linalg.norm((got - src)[:, :3], axis=1).max()))
    ok(d < 1e-5, f"{len(mid)} moments between rows equal the source files' (worst {d * 1e5:.2f} cm)")
    pl = C.planets_for(next(local_path(craft, e) for e in man["files"] if e.get("shared")))
    left = []
    for e in flags["events"]:            # each bridged row: flown against interpolated
        if "misplaced-row" in e["flags"]:
            t = tr[e["file"]].t[e["rows"][0] + 1]
            i = e["rows"][0]
            f = C.fly(pl, "Sun", tr[e["file"]].t[i:i + 1], tr[e["file"]].x[i:i + 1], np.array([t]))[0]
            left.append(float(np.linalg.norm(sp.spkgeo(body, t, "J2000", 10)[0][:3] - f[:3])))
    ok(all(q < 1e-3 for q in left), f"left-out rows: interpolation agrees with the flown path ({', '.join(f'{q * 1000:.2f} m' for q in left)})")
    jumps = [e for e in flags["events"] if e["flags"][0] in ("solution-jump", "listed-burn", "possible-burn")]
    served = 0
    for e in jumps:
        t = 0.5 * sum(tr[e["file"]].t[k] for k in e["rows"])
        try:
            sp.spkgeo(body, t, "J2000", 10)
            served += 1
        except sp.stypes.SpiceyError:
            pass
    ok(served == 0, f"nothing is served inside the {len(jumps)} flagged steps")
    sp.kclear()
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("craft")
    ap.add_argument("--verify", action="store_true", help="only read the held file back")
    a = ap.parse_args()
    if not a.verify:
        write(a.craft)
    return 1 if verify(a.craft) else 0


if __name__ == "__main__":
    sys.exit(main())
