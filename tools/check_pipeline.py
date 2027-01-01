#!/usr/bin/env python3
"""Checks the mission-audit tools without network or agents: the runner (tools/pipeline.py), the text tool
(tools/audit_text.py), the to-do folder (tools/work.py), the thrust pieces (tools/thrust_pieces.py), and that the agent definitions name tools that exist.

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
os.environ["SS_WORK_DIR"] = os.path.join(TMP.name, "work")
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)  # the session that runs this check may itself be full
os.environ.pop("SS_PIPELINE_AGENT", None)       # the engine and UI agents run this check too
import audit_text  # noqa: E402
import launch_report  # noqa: E402
import pipeline as P  # noqa: E402
import thrust_pieces as tp  # noqa: E402
import work as W  # noqa: E402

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


def models():
    """The cheaper model unless the coordinator asks for more, and an agent that goes on keeps its own."""
    def default(agent):
        with open(os.path.join(ROOT, ".claude", "agents", agent + ".md")) as f:
            return re.search(r"^model: (\S+)$", f.read(), re.M).group(1)
    ok("mission, engine, and ui agents use Sonnet unless told otherwise; the reviewer uses Opus",
       [default(a) for a in ("mission", "engine", "ui", "reviewer")] == ["sonnet", "sonnet", "sonnet", "opus"])
    first, on = P.model_for("m", "text", "opus", False), P.model_for("m", "text", None, True)
    ok("an agent that goes on keeps the model it was given", first == "opus" and on == "opus")
    ok("  unless another is asked for, and a new start forgets it",
       P.model_for("m", "text", "sonnet", True) == "sonnet" and P.model_for("m", "text", None, False) is None and P.model_for("m", "text", None, True) is None)


def full_context():
    """A coordinator whose context is full starts nothing new, but can finish."""
    home = os.path.join(TMP.name, "claude")
    path = os.path.join(home, "projects", "x", "sid.jsonl")
    os.makedirs(os.path.dirname(path))

    def says(n, **more):
        u = {"input_tokens": 2, "cache_read_input_tokens": n - 1002, "cache_creation_input_tokens": 1000} if n else {"input_tokens": 0}
        return json.dumps({"type": "assistant", "message": {"usage": u}, **more}) + "\n"

    def holds(*lines):
        with open(path, "w") as f:
            f.write("".join(lines))
        return P.context_size()
    ok("outside a Claude Code session nothing is held back", P.context_size() is None and stops(P.room_for_more) is None)
    os.environ.update(CLAUDE_CODE_SESSION_ID="sid", CLAUDE_CONFIG_DIR=home)
    try:
        ok("the context is the last step's, whatever came before", holds(says(300_000), says(90_000)) == 90_000 and stops(P.room_for_more) is None)
        ok("  not a subagent's, a message without tokens, or a line half written",
           holds(says(90_000), says(200_000, isSidechain=True), says(0), '{"type": "assistant", "message": {"usage"') == 90_000)
        holds(says(P.FULL))
        new = [stops(P.build, ["R001"]), stops(P.run, "m", "base"), stops(W.start, ["R001"])]
        ok("a full coordinator starts no build, job, or task", all("Start nothing new" in (x or "") for x in new))
        on = [stops(P.build, ["R001"], again=True), stops(P.run, "no_such", "base", again=True)]
        ok("  but can go on with one", not any("Start nothing new" in (x or "") for x in on))
    finally:
        del os.environ["CLAUDE_CODE_SESSION_ID"], os.environ["CLAUDE_CONFIG_DIR"]


def inbox():
    """Messages reach an agent while it works, once, and it can't write them itself."""
    box, mark = P.inbox_of("m", "text")
    cmd = P.command("m", "text", "NEW", False)
    hooks = json.loads(cmd[cmd.index("--settings") + 1])["hooks"]
    run = lambda event: subprocess.run(hooks[event][0]["hooks"][0]["command"], shell=True, input=json.dumps({"hook_event_name": event}), capture_output=True, text=True)  # noqa: E731
    ok("an empty inbox says nothing", run("PostToolUse").stdout == "" and run("Stop").stdout == "")
    stops(P.tell, "m/text", "use the\nother file")
    got = json.loads(run("PostToolUse").stdout or "{}").get("hookSpecificOutput") or {}
    ok("a message comes after the next step, whole", got.get("hookEventName") == "PostToolUse" and "use the\nother file" in got.get("additionalContext", ""))
    ok("  and only once", run("PostToolUse").stdout == "" and run("Stop").stdout == "")
    stops(P.tell, "m/text", "one more thing")
    late = json.loads(run("Stop").stdout or "{}")
    ok("one that comes as it ends keeps it working", late.get("decision") == "block" and "one more thing" in late.get("reason", "") and "other file" not in late["reason"])
    with open(box, "a") as f:
        f.write('{"at": "half')
    ok("a line still being written waits", run("PostToolUse").stdout == "" and run("PostToolUse").returncode == 0)
    os.replace(mark, mark + ".old")
    os.mkdir(mark)
    r = run("PostToolUse")
    ok("an inbox that fails never stops the agent", r.returncode == 0 and r.stdout == "" and "Error" in r.stderr)
    os.rmdir(mark)
    os.replace(mark + ".old", mark)
    ok("a message for nobody is refused", "isn't being built" in (stops(P.tell, "no-such-task", "x") or "") and "no such job" in (stops(P.tell, "m/nothing", "x") or ""))
    who = lambda cmd: subprocess.run(P.sandbox(cmd, "m/text", P.may_write("m", "text")), capture_output=True, text=True)  # noqa: E731
    ok("the agent can't write its inbox, but can mark it read", who(["touch", box]).returncode != 0 and who(["touch", mark]).returncode == 0)


def asked():
    quiet = lambda f, *a: stops(f, *a)  # noqa: E731
    ok("nothing is built before the coordinator says so", "not decided" in (stops(P.build, ["R001"]) or ""))
    quiet(P.decide, "R001", "elevate", "a new force")
    with open(os.path.join(P.PIPE, "ELEVATED.md")) as f:
        last = f.read().splitlines()[-1]
    ok("an elevated request reaches the user with what was asked", "[YOU]" in last and "9,000 km off" in last and "waits for the user" in (stops(P.build, ["R001"]) or ""))
    quiet(P.request, "m", "bodies", "data", "Mars needs a waypoint")
    ok("shared data has no agent: the coordinator does it", "coordinator makes the change" in (stops(P.decide, "R002", "build", "ok") or ""))
    quiet(P.decide, "R002", "merged", "done")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        P.list_requests()
    ok("answered requests leave the open list", "R001" in out.getvalue() and "R002" not in out.getvalue())
    quiet(P.decide, "R001", "build", "the user said yes")
    W.claim(["other"], ["engine/bodies.js"])
    ok("no build while another change has its files", "waits for other" in (stops(P.build, ["R001"]) or ""))
    W.release("other")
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


def task(path, text):
    path = os.path.join(W.WORK, path + ".md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def todo_folder():
    """The to-do folder (tools/work.py). R001 is an engine request, decided `build`; R002 is merged."""
    h, body, bad = W.parse("priority: High\ntouches: v2/src/a.js, ./v2/src/b.js\nneeds: R002\n---\nLabels: overlap\n---\nmore")
    ok("a task's header and text are read", h["touches"] == ["v2/src/a.js", "v2/src/b.js"] and h["needs"] == ["R002"] and body == "Labels: overlap\n---\nmore" and not bad)
    ok("plain text is a task too, a line of dashes in it included", W.parse("Fix this\n---\nand that") == ({}, "Fix this\n---\nand that", []))
    ok("mistakes in a header are said, not swallowed", all(W.parse(x)[2] for x in (
        "priority: high\nno dashes", "prio: high\n---\nx", "priority: urgent\n---\nx", "touches: /etc\n---\nx", "touches: .\n---\nx", "after: soon\n---\nx")))
    ok("a folder overlaps with what is in it, two files don't", W.overlap(["v2/src/"], ["v2/src/a.js"]) == ["v2/src/a.js"] and not W.overlap(["v2/src/a.js"], ["v2/src/b.js"]))
    ok("lists that every change adds to are no reason to wait", not W.overlap(["tools/check_all.py"], ["tools/check_all.py"]))
    task("ui/one", "touches: v2/src/a.js\npriority: high\n---\nOne")
    task("ui/two", "touches: v2/src/a.js, v2/src/b.js\n---\nTwo")
    task("ui/three", "touches: v2/src/c.js\nneeds: one\n---\nThree")
    task("ui/four", "hold: which color?\n---\nFour")
    task("data/five", "Five")
    task("ui/six", "touches: v2/src/d.js\nneeds: nobody\n---\nSix")
    day = lambda n: (dt.date.today() + dt.timedelta(n)).isoformat()  # noqa: E731
    task("data/not-yet", f"after: {day(0)}\ntouches: data/y.json\n---\nNot yet")
    task("data/now", f"after: {day(-1)}\ntouches: data/z.json\n---\nNow")
    task("inbox/a thought", "hm")
    part = lambda: {x.split(" (")[0]: x for x in W.board().split("## ")}  # noqa: E731
    b = part()
    ok("the board sorts them", "**one**" in b["Ready"] and "**two**" in b["Ready"] and "which color?" in b["Waiting for you"] and "needs one" in b["Waiting for files or other tasks"]
       and "find out what" in b["For Claude to sort"] and "a thought" in b["For Claude to sort"] and "nobody (no such task)" in b["Waiting for files or other tasks"])
    ok("a task with a date is on the board once its day has passed, not before", "**now**" in b["Ready"] and "not-yet" not in "".join(b.values())
       and "is for after" in (stops(W.start, ["not-yet"]) or ""))
    ok("a data pull is due after 10 days", all(bool(W.refresh_check.pull_due(max(W.refresh_check.pull_dates()) + dt.timedelta(n))) == due for n, due in ((10, False), (11, True))))
    ok("high priority first", b["Ready"].index("**one**") < b["Ready"].index("**two**"))
    ok("tasks on the same files are named together, and only they", "do together: one + two\n" in b["Ready"])
    ok("an open request is on the board by itself, a merged one isn't", "**R001**" in b["Ready"] and "R002" not in "".join(b.values()))
    for n, why in (("three", "waits for: one"), ("four", "waits for the user"), ("five", "find out what"), ("none", "no open task")):
        ok(f"it doesn't start: {why}", why in (stops(W.start, [n]) or ""))
    task("data/Six moons, please!", "plain words")
    stops(W.sort, "Six-moons-please", ["data/x.json"], ["one"])
    t = W.tasks()["Six-moons-please"]
    ok("the user names a task as they like, Claude adds the files beside it", t["touches"] == ["data/x.json"] and t["needs"] == ["one"] and not t["bad"]
       and open(t["path"]).read() == "plain words")
    stops(W.done, ["Six-moons-please"])
    ok("what was found out goes when the task is done", "Six-moons-please" not in W.sorted_())
    ok("an agent can't change what it wasn't given", "may not change data/" in (task("ui/seven", "touches: data/x.json\n---\nx") or stops(P.build, ["seven"]) or ""))
    ok("two areas aren't one build", "different agents" in (stops(P.build, ["one", "R001"]) or ""))

    real, trees = (P.fresh_tree, P.launch, P.changed_in, P.sandbox), []
    sent = []

    def launch(mission, job, cmd, text, *a):
        sent.append(text)
        ok("while it runs the board says so, and its files are taken", "**one + two**: building" in W.board() and "waits for one" in (stops(W.claim, ["x"], ["v2/src/b.js"]) or ""))
        ok("an engine change can run beside it", stops(W.claim, ["e"], list(P.AREAS["engine"]["owns"])) is None)
        W.release("e")
        with open(os.path.join(P.folder(mission, job), "report.md"), "w") as f:
            f.write("did it")
        return {"ok": True}, "done", "ended"
    P.fresh_tree, P.launch, P.changed_in, P.sandbox = lambda n, t: trees.append(n), launch, lambda t: ["v2/src/a.js"], lambda cmd, *a: cmd
    try:
        failed = stops(P.build, ["one", "two"])
        c = W.claims()["one"]
        ok("several tasks are one build", failed is None and trees == ["one"] and "Task one" in sent[0] and "Task two" in sent[0] and c["members"] == ["one", "two"])
        ok("built, it holds only what it changed, until the merge", c["files"] == ["v2/src/a.js"] and "waits for one" in (stops(W.claim, ["x"], ["v2/src/a.js"]) or "")
           and stops(W.claim, ["x"], ["v2/src/b.js"]) is None)
        W.release("x")
        ok("its report is in work/reports/", os.path.exists(os.path.join(W.WORK, "reports", "one.md")))
        ok("it isn't built twice", "under way" in (stops(P.build, ["two"]) or ""))
        W.update("one", state="building")
        ok("a build that died is called out", "STOPPED" in W.board())
        P.fresh_tree = lambda n, t: (_ for _ in ()).throw(OSError("no disk"))
        task("ui/eight", "touches: v2/src/e.js\n---\nx")
        with contextlib.suppress(OSError):
            W.start(["eight"])
        ok("no worktree, no claim left behind", "eight" not in W.claims())
    finally:
        P.fresh_tree, P.launch, P.changed_in, P.sandbox = real
    stops(W.done, ["one"])
    ok("done: the file is in done/, what waited for it is ready, the rest keeps its claim", os.path.exists(os.path.join(W.WORK, "done", "one.md")) and "**three**" in part()["Ready"]
       and W.claims()["one"]["members"] == ["two"])
    stops(W.done, ["two"])
    ok("the last one done lets the files go", "one" not in W.claims())
    ok("a request is closed by `decide`", "decide R001" in (stops(W.done, ["R001"]) or ""))
    task("engine/R001", "touches: engine/x.js\n---\nmind the poles")
    ok("a file named after a request gives it a header and notes", W.tasks()["R001"]["touches"] == ["engine/x.js"] and "mind the poles" in P.asked_for(W.tasks()["R001"]))
    stops(P.decide, "R001", "merged", "PR")
    ok("a merged request leaves the board, its file goes to done/", "R001" not in W.board() and os.path.exists(os.path.join(W.WORK, "done", "R001.md")))
    racer = "import sys; sys.path.insert(0, sys.argv[1]); import work as W; W.claim([sys.argv[2]], ['v2/src/race.js']); print('got it')"
    runs = [subprocess.Popen([sys.executable, "-c", racer, HERE, f"r{n}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) for n in range(8)]
    ok("of eight that start at once, one gets the files", sum("got it" in r.communicate()[0] for r in runs) == 1)
    with open(os.path.join(W.WORK, "claims.json"), "w") as f:
        f.write("{")
    try:
        W.claims()
        ok("unreadable claims stop it", False)
    except ValueError:
        ok("unreadable claims stop it", True)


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
    models()
    full_context()
    inbox()
    asked()
    todo_folder()
    text_tool()
    pieces()
    print(f"{len(BAD)} failed" if BAD else "all passed")
    sys.exit(1 if BAD else 0)
