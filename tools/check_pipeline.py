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
os.environ.pop("SS_PIPELINE_AGENT", None)       # the engine and UI agents run this check too
import audit_text  # noqa: E402
import launch_report  # noqa: E402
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
    c = P.command("live", "verify", "NEW", False)
    ok("a live mission is verified fresh, by the reviewer, with no audit jobs before it", "--resume" not in c and c[c.index("--agent") + 1] == "reviewer" and not P.JOBS["verify"]["needs"])
    with contextlib.redirect_stdout(io.StringIO()) as out:
        P.status("m")
    ok("a verify job shows only once it has run", "verify" not in out.getvalue() and "review" in out.getvalue())
    ok("no job may skip permission checks", not any("dangerously" in x or "bypass" in x for x in c))
    row = P.usage_row("m", "text", {"total_cost_usd": 1.25, "usage": {}}, "NEW", 1, "B")
    ok("a branch's cost leaves out its parent's", row["costUsd"] == 0.25 and row["totalUsd"] == 1.25)
    with contextlib.redirect_stdout(io.StringIO()):
        for kind in ("coordinator", "elevate", "review"):
            P.report("m", "base", kind, f"say\n{kind}")
    text = {n: open(os.path.join(P.PIPE, n)).read() for n in ("LOG.md", "ELEVATED.md", "REVIEW.md")}
    ok("reports go to the right files", text["LOG.md"].count("\n") == 3 and text["ELEVATED.md"].count("\n") == 1 and "[YOU]" in text["REVIEW.md"]
       and "[COORDINATOR]" not in text["REVIEW.md"] + text["ELEVATED.md"])
    for job in P.JOBS:
        p = P.prompt("m", job, None, False)
        ok(f"{job}: the message names the mission and folder", "MISSION" not in p and "FOLDER" not in p and f"staging/pipeline/m/{job}/" in p)
    names = " ".join(j["task"] for j in P.JOBS.values())
    for a in ("mission", "reviewer", "engine", "ui"):
        with open(os.path.join(ROOT, ".claude", "agents", a + ".md")) as f:
            names += f.read()
    gone = sorted({t for t in re.findall(r"tools/([a-z_0-9]+\.py)", names) if not os.path.exists(os.path.join(HERE, t))})
    ok("every tool the agents are told to use exists" + (": " + ", ".join(gone) if gone else ""), not gone)
    script = os.path.join(TMP.name, "net.py")
    with open(script, "w") as f:
        f.write("import urllib.request as u\nu.urlopen('https://ssd.jpl.nasa.gov/')\n")
    r = subprocess.run([sys.executable, os.path.join(HERE, "pipeline.py"), "offline", "--", script], capture_output=True, text=True)
    w = lambda m: {"waitMin": m}  # noqa: E731
    psp = launch_report.report(["psp"])["psp"]                    # audited: its file's agencies have roles
    ok(f"the launch report has the app's launch site: {psp['site']}", "Canaveral" in psp["site"] and 15 < psp["waitMin"] < 30)
    ok("a wait of nearly a whole turn is called out, a short one isn't", launch_report.near_turn(w(78)) and not launch_report.near_turn(w(25)) and not launch_report.near_turn(None))
    ok("offline blocks the network, and says so", r.returncode != 0 and "OFFLINE" in r.stderr)


def lock():
    """A job really can't write outside its own files, whatever program it uses."""
    here = P.folder("m", "text")
    tries = {"engine": "engine/VERSION", "tools": "tools/pipeline.py", "the app": "v2/index.html", "v1": "index.html", "docs": "docs/CREDITS.md",
             "git": ".git/HEAD", "another mission's file": "data/flights/deep_space_1.json", "shared waypoints": "data/bodies/small_body_fixes.json",
             "the agents' own rules": ".claude/agents/mission.md", "the shared citation list": os.path.join(P.HORIZONS, "CITATIONS.md"),
             "the job before it": os.path.join(P.folder("m", "base"), "done.json")}
    code = ("import json, os, sys\nout = {}\n"
            "for k, p in json.loads(sys.argv[1]).items():\n"
            "    try:\n        os.close(os.open(p, os.O_WRONLY)); out[k] = 'open'\n"        # opened for writing, nothing written
            "    except OSError as e:\n        out[k] = e.strerror\n"
            "print(json.dumps(out))\n")
    paths = {k: os.path.join(P.ROOT, p) for k, p in tries.items()}
    script = os.path.join(TMP.name, "try.py")
    with open(script, "w") as f:
        f.write(code)
    who = lambda cmd: subprocess.run(P.sandbox(cmd, "m/text", P.may_write("m", "text")), capture_output=True, text=True)  # noqa: E731
    r = who([sys.executable, script, json.dumps(paths)])
    got = json.loads(r.stdout) if r.returncode == 0 else {}
    for k in tries:
        ok(f"a mission agent can't write: {k}", got.get(k) == "Read-only file system")
    r = who(["touch", os.path.join(here, "x"), os.path.join(P.HORIZONS, ".try")])
    ok("it can write in its own folder and the source archive", r.returncode == 0 and os.path.exists(os.path.join(here, "x")))
    with contextlib.suppress(OSError):
        os.remove(os.path.join(P.HORIZONS, ".try"))
    ok("only `base` may write the mission's list of trajectory files, and only that mission's",
       [d for d in P.may_write("m", "base") if d.startswith(P.ROOT + os.sep)] == [os.path.join(P.ROOT, "data", "horizons-check", "m")]
       and P.may_write("m", "path") == [P.folder("m", "path")])
    me = [sys.executable, os.path.join(P.ROOT, "tools", "pipeline.py")] if P.ROOT == ROOT else [sys.executable, os.path.join(HERE, "pipeline.py")]
    r = who(me + ["request", "m", "text", "engine", "the flyby is\n9,000 km off", "--blocks", "the second leg"])
    q = P.requests().get("R001") or {}
    ok("it can file a request", r.returncode == 0 and q.get("area") == "engine" and q["blocks"] == "the second leg" and q["answer"] is None)
    ok("it can't answer one, or start an agent", all("the coordinator's" in who(me + c).stderr for c in (["decide", "R001", "build", "me"], ["build", "R001"], ["run", "m", "text"])))


def asked():
    quiet = lambda f, *a: stops(f, *a)  # noqa: E731
    ok("nothing is built before the coordinator says so", "not decided" in (stops(P.build, "R001") or ""))
    quiet(P.decide, "R001", "elevate", "a new force")
    with open(os.path.join(P.PIPE, "ELEVATED.md")) as f:
        last = f.read().splitlines()[-1]
    ok("an elevated request reaches the user with what was asked", "[YOU]" in last and "9,000 km off" in last and "with the user" in (stops(P.build, "R001") or ""))
    quiet(P.request, "m", "bodies", "data", "Mars needs a waypoint")
    ok("shared data has no agent: the coordinator does it", "coordinator makes the change" in (stops(P.decide, "R002", "build", "ok") or ""))
    quiet(P.decide, "R002", "merged", "done")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        P.list_requests()
    ok("answered requests leave the open list", "R001" in out.getvalue() and "R002" not in out.getvalue())
    with P.locked("build-engine"):
        quiet(P.decide, "R001", "build", "the user said yes")
        ok("one engine change at a time", "one at a time" in (stops(P.build, "R001") or ""))
    repo = os.path.join(TMP.name, "repo")
    os.makedirs(os.path.join(repo, "tools"))
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, check=True, capture_output=True)  # noqa: E731
    for name in ("tools/a.py", "index.html"):
        open(os.path.join(repo, name), "w").close()
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-q", "-m", "x")
    os.makedirs(os.path.join(repo, "tools", ".venv"))
    real, P.ROOT = P.ROOT, repo
    try:
        tree = os.path.join(TMP.name, "tree")
        P.make_tree("R001", tree, "main")
        clean = P.changed_in(tree) == []
        for name in ("tools/b.py", "index.html"):
            with open(os.path.join(tree, name), "w") as f:
                f.write("1")
        left = P.changed_in(tree)
    finally:
        P.ROOT = real
    ok("a request gets its own worktree, and what changes in it is seen", clean and left == ["index.html", "tools/b.py"])
    ok("a change outside the agent's area is caught", [x for x in left if not x.startswith(P.AREAS["engine"]["owns"])] == ["index.html"])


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
    # a craft with no public file has its jumps in the part checked on Horizons' rows alone
    q = tp.solutions({"craft": "hayabusa", "from": "2009-01-27T00:00:00Z", "to": "2010-06-08T00:00:00Z", "jumpKm": 250})
    ok("Hayabusa's thrust parts at the jump of 4 December 2009", [str(x)[:10] for x in (q[0][1], q[-1][0])] == ["2009-12-04"] * 2 and len(q) == 2)


if __name__ == "__main__":
    runner()
    lock()
    asked()
    text_tool()
    pieces()
    print(f"{len(BAD)} failed" if BAD else "all passed")
    sys.exit(1 if BAD else 0)
