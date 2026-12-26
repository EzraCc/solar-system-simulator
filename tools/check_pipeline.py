#!/usr/bin/env python3
"""Checks the mission-audit tools without network or agents: the runner (tools/pipeline.py), the text tool
(tools/audit_text.py), the thrust pieces (tools/thrust_pieces.py), and that the agent definitions name tools that exist.

    tools/.venv/bin/python tools/check_pipeline.py
"""
import contextlib
import copy
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
TMP = tempfile.TemporaryDirectory()
os.environ["SS_PIPELINE_DIR"] = TMP.name
import audit_text  # noqa: E402
import pipeline as P  # noqa: E402
import thrust_pieces as tp  # noqa: E402

BAD = []


def ok(what, good):
    print(("ok   " if good else "FAIL ") + what)
    if not good:
        BAD.append(what)


def stops(f, *a, **k):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            f(*a, **k)
    except SystemExit as e:
        return str(e)
    return None


def put(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


def runner():
    ok("a job without a brief doesn't start", "no brief" in (stops(P.run, "m", "base") or ""))
    with contextlib.redirect_stdout(io.StringIO()):
        P.new("m")
    ok("a second `new` keeps the brief", "exists" in (stops(P.new, "m") or ""))
    ok("a job waits for the jobs it needs", "waits for: base" in (stops(P.run, "m", "text") or ""))
    put(os.path.join(P.folder("m", "base"), "done.json"), {"state": "nonsense"})
    ok("an unknown state counts as failed", P.state("m", "base") == "failed")
    put(os.path.join(P.folder("m", "base"), "done.json"), {"state": "done"})
    ok("a finished job doesn't start again unasked", "is done" in (stops(P.run, "m", "base") or ""))
    ok("no branch without a session to branch from", "no session" in (stops(P.command, "m", "text", "s", False) or ""))
    put(os.path.join(P.folder("m"), "usage.json"), [{"job": "base", "session": "B", "totalUsd": 1.0}])
    c = P.command("m", "text", "NEW", False)
    ok("a branch resumes the base and forks it", c[c.index("--resume") + 1] == "B" and "--fork-session" in c and c[c.index("--session-id") + 1] == "NEW")
    c = P.command("m", "review", "NEW", False)
    ok("the reviewer starts fresh, as the reviewer", "--resume" not in c and c[c.index("--agent") + 1] == "reviewer")
    ok("no job may skip permission checks", not any("dangerously" in x or "bypass" in x for x in c))
    row = P.usage_row("m", "text", {"total_cost_usd": 1.25, "usage": {}}, "NEW", 1, "B")
    ok("a branch's cost leaves out its parent's", row["costUsd"] == 0.25 and row["totalUsd"] == 1.25)
    with contextlib.redirect_stdout(io.StringIO()):
        for kind in ("coordinator", "engine", "review"):
            P.report("m", "base", kind, f"say\n{kind}")
    text = {n: open(os.path.join(P.PIPE, n)).read() for n in ("LOG.md", "ENGINE.md", "REVIEW.md")}
    ok("reports go to the right files", text["LOG.md"].count("\n") == 3 and text["ENGINE.md"].count("\n") == 1 and "[YOU]" in text["REVIEW.md"]
       and "[COORDINATOR]" not in text["REVIEW.md"] + text["ENGINE.md"])
    for job in P.JOBS:
        p = P.prompt("m", job, None, False)
        ok(f"{job}: the message names the mission and folder", "MISSION" not in p and "FOLDER" not in p and f"staging/pipeline/m/{job}/" in p)
    names = " ".join(j["task"] for j in P.JOBS.values())
    for a in ("mission", "reviewer"):
        with open(os.path.join(ROOT, ".claude", "agents", a + ".md")) as f:
            names += f.read()
    gone = sorted({t for t in re.findall(r"tools/([a-z_0-9]+\.py)", names) if not os.path.exists(os.path.join(HERE, t))})
    ok("every tool the agents are told to use exists" + (": " + ", ".join(gone) if gone else ""), not gone)
    script = os.path.join(TMP.name, "net.py")
    with open(script, "w") as f:
        f.write("import urllib.request as u\nu.urlopen('https://ssd.jpl.nasa.gov/')\n")
    r = subprocess.run([sys.executable, os.path.join(HERE, "pipeline.py"), "offline", "--", script], capture_output=True, text=True)
    ok("offline blocks the network, and says so", r.returncode != 0 and "OFFLINE" in r.stderr)


def text_tool():
    with open(os.path.join(ROOT, "data", "flights", "deep_space_1.json")) as f:
        flight = json.load(f)
    text = {k: v for k, v in flight.items() if k not in audit_text.PATH_FIELDS + ("auditRecord",)}
    must = lambda t, s=flight["sources"]: [w for level, w in audit_text.check(t, s) if level == "must"]  # noqa: E731
    ok("Deep Space 1's text passes", not must(text))
    ok("applied over its own file it changes nothing", audit_text.apply(text, flight["sources"], flight, None, flight["auditRecord"], "2026-01-01") == flight)
    t = copy.deepcopy(text)
    t["findings"][0]["source"] = "nobody"
    ok("an unknown source is caught", any("nobody" in w for w in must(t)))
    t = copy.deepcopy(text)
    del t["milestones"][0]["source"]
    ok("a milestone without a source is caught", any("milestones[0]" in w for w in must(t)))
    t = copy.deepcopy(text)
    del t["timeline"][0]["distanceFrom"]
    ok("a distance from nowhere is caught", any("timeline[0]" in w for w in must(t)))
    t = copy.deepcopy(text)
    t["goals"] = t["summary"]
    ok("a fact told twice is noted", any("say nearly the same" in w for _, w in audit_text.check(t, flight["sources"])))
    s = copy.deepcopy(flight["sources"])
    s[-1]["url"] = "https://en.wikipedia.org/wiki/X"
    ok("Wikipedia as a source is caught", any("Wikipedia" in w for w in must(text, s)))


def pieces():
    day = lambda n: (dt.datetime(2000, 1, 1) + dt.timedelta(days=n)).strftime(tp.ISO)  # noqa: E731
    arc = lambda a, b, mn: {"tRef": day(a), "on": [[day(a), day(b)]], "thrustMn": [mn], "alphaDeg": [0], "betaDeg": [0]}  # noqa: E731
    model = os.path.join(TMP.name, "model.json")
    put(model, {"thrust": {"arcs": [arc(1, 30, 50.0), arc(45, 50, 40.0)], "kicks": [{"t": day(35), "dvMs": [1, 0, 0]}]}})
    plan = {"craft": "x", "from": day(0), "to": day(60), "jumpKm": 250, "models": [{"until": day(99), "file": model, "isp": 3000}],
            "mass": {"t": day(0), "kg": 500.0, "source": "s"}, "srp": {"cr": 1.3, "areaM2": 10}, "maxMn": 60, "chemical": [[day(0), 10.0], [day(60), 4.0]]}
    jumps = [{"from": day(20), "to": day(20.5), "flags": ["solution-jump"], "gapKm": 900}, {"from": day(40), "to": day(40), "flags": ["solution-jump"], "gapKm": 5}]
    real, tp.solutions = tp.solutions, lambda plan, events=None: real(plan, jumps)
    try:
        ok("solutions part at a big jump only", len(tp.solutions(plan)) == 2)
        folder = os.path.join(TMP.name, "tp")
        os.makedirs(folder)
        rows = tp.split(plan, folder)
        first, second = (tp.solutions(plan))
        with open(os.path.join(folder, "in-00.json")) as f:
            a = json.load(f)["thrust"]["arcs"]
        ok("no thrust crosses the jump", a[0]["on"][0][1] == first[1].strftime(tp.ISO) and rows[1][3] == 2)
        ok("join refuses a piece that wasn't refitted", "no refit" in (stops(tp.join, plan, folder) or ""))
        for n in (0, 1):
            with open(os.path.join(folder, f"in-{n:02d}.json")) as f:
                q = json.load(f)
            q["thrust"]["command"] = "c"
            put(os.path.join(folder, f"refit-{n:02d}.json"), q)
        with contextlib.redirect_stdout(io.StringIO()):
            phys, good = tp.join(plan, folder)
        days = 19 * 50 + 9.5 * 50 + 5 * 40
        kg = days * 86400 * 1e-3 / (3000 * 9.80665)
        ok("mass goes down by the xenon and the published propellant", good and abs(phys["mass"][-1]["kg"] - (500 - kg - 6)) < 0.02)
        with contextlib.redirect_stdout(io.StringIO()):
            ok("more thrust than the engine gives is refused", not tp.join({**plan, "maxMn": 45}, folder)[1])
        rows = tp.split({**plan, "leaveOut": [{"from": day(44), "to": day(51), "why": "error"}]}, folder)
        ok("days left out aren't flown", rows[1][3] == 1)
    finally:
        tp.solutions = real


if __name__ == "__main__":
    runner()
    text_tool()
    pieces()
    print(f"{len(BAD)} failed" if BAD else "all passed")
    sys.exit(1 if BAD else 0)
