"""Mission audits by agents: folders, job states, sessions, the Horizons lock, and usage.

One session per mission builds the context once (job `base`: sources, events, path data, data check). The jobs that
follow are branches of it (`claude --resume BASE --fork-session`), so they know the sources without reading them again.
The reviewer starts fresh on purpose. Agent definitions: .claude/agents/mission.md and reviewer.md.

    pipeline.py new hayabusa                     make the folder and an empty brief.md to fill in
    pipeline.py status [MISSION]                 state of every job, tokens, and cost
    pipeline.py run hayabusa base                start a job and wait for it (several can run side by side)
    pipeline.py run hayabusa text                a branch of base
    pipeline.py run hayabusa path --note "..."   the same, with something extra to say
    pipeline.py run psp verify                   check a mission that is audited and live (needs only its brief)
    pipeline.py run hayabusa base --again        go on in the job's own session (after a stop or a review)
    pipeline.py report MISSION JOB KIND "TEXT"   used by the agents; KIND: coordinator, review
    pipeline.py online -- tools/X.py ...         run a tool that may ask Horizons: one at a time, all missions
    pipeline.py offline -- tools/X.py ...        run a tool with the network blocked

Mission agents touch their mission's data and nothing else. The project is read-only to them (`sandbox`: the system
refuses the write, whatever tool they use), except their job's folder and the source archives. What they need changed
in the engine, the tools, the app, or shared data, they ask for:

    pipeline.py request MISSION JOB AREA "TEXT"  used by the agents; AREA: engine, ui, data. --blocks "what waits"
    pipeline.py requests [--all]                 the open ones
    pipeline.py decide R001 build "why"          the coordinator's answer: build, elevate (to the user), decline, merged
    pipeline.py build R001 [R002 moon-labels]    a dedicated agent (.claude/agents/engine.md, ui.md) makes the change in
                                                 a worktree of its own, several of one area together if you name them;
                                                 nothing is committed. Two builds run side by side unless they change
                                                 the same files (tools/work.py, the to-do folder, keeps track)

    pipeline.py tell moon-labels "TEXT"          a message for an agent that is working (or mission/job): it gets it after
                                                 its next step, and before it ends (tools/agent_inbox.py)

    pipeline.py context                          how full the coordinator's context is. Once it is full (`FULL`) it starts
                                                 nothing new (`build`, `run`, and work.py `start` refuse; --again still
                                                 works): finish and merge what is under way, then the user clears

Everything is in staging/pipeline/ (not in git): LOG.md (all reports), ELEVATED.md (requests for the user to decide, at
once), REVIEW.md (for the user at the end), REQUESTS.jsonl, and a folder per mission and per request built. A job may
start when the jobs it needs say "done" in their done.json, so an interrupted run goes on from the files.
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid

from source_store import HORIZONS, PDFS, SOURCES, _main_checkout

ROOT = _main_checkout()
PIPE = os.environ.get("SS_PIPELINE_DIR") or os.path.join(ROOT, "staging", "pipeline")

# needs: jobs that must be done first. base: the session it branches from (None: a fresh one).
JOBS = {
    "base": dict(agent="mission", needs=[], base=None, task="""\
Read the brief, then checklist sections 1, 2, and 3 ("Source states" and "Events").
1. Find and read the sources. Write `sources.json` (the flight file's `sources` entries: id, type, authors, year, title, venue, doi, url, accessed, tier, read, note; the note says what it supports).
2. Write `events.json`: every dated event (launch, and how it left Earth: straight out or by way of a parking orbit, the length of the coast, injection, engine on and off, flybys, arrivals, departures, corrections, failures, end), each with time, precision, distances, bodies, and source ids. Include published facts that can test a path (distance from Earth or the Sun on a date, perihelion, aphelion, speed change).
3. Path data: skip what the brief says is done. Otherwise `tools/fetch_trajectory_files.py`, then `tools/horizons_data_check.py MISSION --out FOLDER`. Compare the record with events.json: mark each stretch tracked, plan, or missing in `stretches.json`.
Later jobs branch from this session, so read here whatever text, bodies, and path will all need."""),
    "text": dict(agent="mission", needs=["base"], base="base", task="""\
Checklist sections 1, 2, 5, and 6. Write `text.json`: the flight file's text fields (name, aka, destinationLabel, rocket, payload, status, agencies, craft, launch, statusDetail, ids, summary, goals, goalsSource, route, routeSource, findings, surprises, milestones, chapters, story, timeline, dataSources), with source ids from base/sources.json. Every flyby the app highlights is in the story and, for a moon passed in a planet's system, has its own `timeline` line with a snippet of what was found there (section 5). A new source goes in `sources.json` in your folder.
Then run `tools/audit_text.py check staging/pipeline/MISSION/text/text.json --sources staging/pipeline/MISSION/base/sources.json staging/pipeline/MISSION/text/sources.json` (leave the second out if you have none) and put right what it finds. modelNote is written later, by the path job."""),
    "bodies": dict(agent="mission", needs=["base"], base="base", task="""\
Checklist section 3, "Bodies" and "Small bodies". List every body the craft met or observed in `bodies.json` (key, how, when, distance, source ids, whether the app draws it: `engine/bodies.js`). For asteroids and comets: `tools/fit_small_body_fixes.py MISSION --out FOLDER/small_body_fixes.json --json FOLDER/small_body_report.json`. For planets: `tools/planet_encounters.py MISSION`; if waypoints are missing, file one `data` request that lists them."""),
    "path": dict(agent="mission", needs=["base", "bodies"], base="bodies", task="""\
Checklist section 3. Place the path from the checked record: `tools/pull_horizons.py MISSION --coast --bound event --out FOLDER/MISSION.json --json FOLDER/report.json`, with bodies/small_body_fixes.json if there is one. Engine thrust first, if the craft has it: tools/thrust_fit.py, thrust_model.py, thrust_refit.py, one piece per orbit solution, split and joined with `tools/thrust_pieces.py`. Stretches marked missing: `tools/anchor_path.py`, with the published distances from events.json as checks. Write `path.md`: the worst legs against the limit, forces with published values beside ours, each check and its miss, the modelNote text, and what isn't done."""),
    "review": dict(agent="reviewer", needs=["base", "text", "bodies", "path"], base=None, task="""\
Read base/sources.json, base/events.json, text/text.json, bodies/bodies.json, path/path.md, path/report.json, and the staged flight file in path/."""),
    "verify": dict(agent="reviewer", needs=[], base=None, live=True, task="""\
This mission is audited and live. Check what is live, not staged output: data/flights/MISSION.json, its audit record in docs/audits/, and data/horizons-check/MISSION/. Write in FOLDER where your instructions say review/. The record is what the audit claims, not evidence.
1. Launch first (checklist section 2). `tools/pipeline.py offline -- tools/launch_report.py MISSION` prints what the app shows from liftoff until the craft leaves Earth. From sources, find how it was really launched: straight out, or by way of a parking orbit, how long it coasted, and when it was injected or separated. List each published time beside ours. A coast that no source supports is a **must**.
2. Then the checks of your instructions, in their order.
Each finding also says who fixes it: this mission's data, or a request for the engine or the app. File each request once."""),
}
STATES = ("done", "blocked", "failed")

# Who changes what a mission agent may not. owns: the paths its agent may change; None: the coordinator does it by hand.
AREAS = {
    "engine": dict(agent="engine", owns=("engine/", "tools/", "docs/fit-reports/")),
    "ui": dict(agent="ui", owns=("v2/index.html", "v2/sw.js", "v2/src/", "v2/dev/", "tools/check_v2_"),
               claims=("v2/index.html", "v2/sw.js", "v2/src/", "v2/dev/")),       # what it takes when a task doesn't say: an engine change may run beside it
    "data": None,        # shared by missions: planet and small-body fixes, the catalog, credits
}
ANSWERS = {"build": "to be built", "elevate": "with the user", "decline": "declined", "merged": "merged"}
CLOSED = ("decline", "merged")
SHARED_FILES = ("LOG.md", "REVIEW.md", "REQUESTS.jsonl", "log.lock", "horizons.lock")      # every agent adds to these
INSIDE = "SS_PIPELINE_AGENT"       # set for every agent: who it is


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def folder(mission, job=None):
    return os.path.join(PIPE, mission, job) if job else os.path.join(PIPE, mission)


def load(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


@contextlib.contextmanager
def locked(name):
    """Hold staging/pipeline/<name>.lock; the system frees it if the holder dies."""
    os.makedirs(PIPE, exist_ok=True)
    with open(os.path.join(PIPE, name + ".lock"), "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def held(path):
    """Whether a running program holds this lock file."""
    with contextlib.suppress(OSError), open(path) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
    return False


def append(name, line):
    with locked("log"):
        with open(os.path.join(PIPE, name), "a") as f:
            f.write(line + "\n")


def state(mission, job):
    d = load(os.path.join(folder(mission, job), "done.json"))
    if not isinstance(d, dict):
        return None
    return d.get("state") if d.get("state") in STATES else "failed"


def sessions(mission):
    """Every run of a mission's jobs, oldest first."""
    return load(os.path.join(folder(mission), "usage.json"), [])


def session_of(mission, job):
    ids = [r["session"] for r in sessions(mission) if r["job"] == job and r.get("session")]
    return ids[-1] if ids else None


def report(mission, job, kind, text):
    tag = {"coordinator": "[COORDINATOR]", "elevate": "[YOU] decide:", "review": "[YOU]"}[kind]
    line = f"- {now()} {tag} {mission}/{job}: {' '.join(text.split())}"
    append("LOG.md", line)
    if kind == "elevate":
        append("ELEVATED.md", line)
    if kind == "review":
        append("REVIEW.md", line)
    print(line)


def coordinator_only(what):
    if os.environ.get(INSIDE):
        raise SystemExit(f"{what} is the coordinator's; you are {os.environ[INSIDE]}. Use `request` or `report`.")


# Every step reads the whole context again, and a clear costs a new start (an estimated 52,000 tokens until it can work, since the
# cuts of 2027-01-01; 70,000 before). Replayed on the long session of 2026-12-31, clearing anywhere from 120,000 to 170,000 costs least,
# within 2%. New work stops near the low end, because finishing and merging what runs takes room too (that day about 45,000 tokens a
# merged pull request, talk included). If the start gets larger or smaller, this moves with it by about as much.
FULL = 130_000


def context_size():
    """Tokens in this Claude Code session's context at its last step, or None outside one (or if its record can't be read)."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    size = None
    for path in glob.glob(os.path.join(home, "projects", "*", glob.escape(sid) + ".jsonl")) if sid else []:
        with open(path, errors="replace") as f:
            for line in f:
                if '"usage"' not in line:
                    continue
                with contextlib.suppress(ValueError, AttributeError, TypeError):      # a line half written, or of another shape
                    d = json.loads(line)
                    u = d["message"].get("usage") if d.get("type") == "assistant" and not d.get("isSidechain") else None
                    n = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")) if u else 0
                    size = n or size                       # a message Claude Code wrote itself says 0
    return size


def context_line():
    n = context_size()
    if n is None:
        return "context: unknown (not in a Claude Code session)"
    return f"context: {n:,} of {FULL:,} tokens. " + (
        "Start nothing new: finish and merge what is under way, bring work/HANDOFF.md up to date, and end with \"ready to clear\"."
        if n >= FULL else "Room for more work.")


def room_for_more():
    """New work waits for a clear once the coordinator's context is full."""
    if (context_size() or 0) >= FULL:
        raise SystemExit(context_line())


def inbox_of(key, job):
    """(the inbox, the mark of what was read) of one agent. The inbox lies outside its folder, where it can't write."""
    return os.path.join(PIPE, "inbox", f"{key.replace(os.sep, '-')}-{job}.jsonl"), os.path.join(folder(key, job), ".inbox-read")


def inbox_hooks(key, job):
    """The settings that make Claude Code give an agent its messages (tools/agent_inbox.py)."""
    inbox, mark = inbox_of(key, job)
    os.makedirs(os.path.dirname(inbox), exist_ok=True)
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_inbox.py")
    # "|| true": Claude Code takes some errors of a hook as a no to the step, and an inbox must never stop an agent
    look = {"hooks": [{"type": "command", "timeout": 10, "command": shlex.join([sys.executable, script, inbox, mark]) + " || true"}]}
    return ["--settings", json.dumps({"hooks": {e: [look] for e in ("UserPromptSubmit", "PostToolUse", "Stop")}})]


def tell(name, text):
    """Leave a message for the agent of a build (a request or task) or of a mission's job (mission/job)."""
    import work
    coordinator_only("leaving a message")
    if "/" in name:
        key, job = name.split("/", 1)
        if job not in JOBS or not os.path.isdir(folder(key, job)):
            raise SystemExit(f"no such job: {name}")
        running = held(os.path.join(folder(key, job), ".running"))
    else:
        lead, _ = work.claim_of(name)
        if not lead or not os.path.isdir(folder(os.path.join("requests", lead), "build")):
            raise SystemExit(f"{name} isn't being built")
        key, job = os.path.join("requests", lead), "build"
        running = held(os.path.join(folder(key), ".running"))
    inbox, _ = inbox_of(key, job)
    os.makedirs(os.path.dirname(inbox), exist_ok=True)
    with locked("inbox"), open(inbox, "a") as f:
        f.write(json.dumps({"at": now(), "text": text}) + "\n")
    append("LOG.md", f"- {now()} [COORDINATOR] to {name}: {' '.join(text.split())}")
    print("left for it: it gets this after its next step" if running else "left for it: it isn't running, so it gets this when it goes on (--again)")


def requests():
    """{id: request}, each with its latest answer. The file is only ever added to."""
    out = {}
    with contextlib.suppress(OSError), open(os.path.join(PIPE, "REQUESTS.jsonl")) as f:
        for line in f:
            with contextlib.suppress(ValueError):
                e = json.loads(line)
                if "area" in e:
                    out[e["id"]] = dict(e, answer=None, why=None)
                elif e.get("id") in out:
                    out[e["id"]].update(answer=e["answer"], why=e["why"])
    return out


def request(mission, job, area, text, blocks=None):
    text = " ".join(text.split())
    with locked("log"):
        rid = f"R{len(requests()) + 1:03d}"
        with open(os.path.join(PIPE, "REQUESTS.jsonl"), "a") as f:
            f.write(json.dumps({"id": rid, "at": now(), "mission": mission, "job": job, "area": area, "text": text, "blocks": blocks}) + "\n")
    report(mission, job, "coordinator", f"request {rid} ({area}): {text}" + (f" WAITING FOR IT: {blocks}" if blocks else ""))
    return rid


def get_request(rid):
    q = requests().get(rid)
    if not q:
        raise SystemExit(f"no request {rid}")
    return q


def decide(rid, answer, why):
    coordinator_only("deciding a request")
    q = get_request(rid)
    if answer == "build" and not AREAS[q["area"]]:
        raise SystemExit(f"{rid} is about shared data: no agent for that, the coordinator makes the change")
    with locked("log"):
        with open(os.path.join(PIPE, "REQUESTS.jsonl"), "a") as f:
            f.write(json.dumps({"id": rid, "at": now(), "answer": answer, "why": why}) + "\n")
    report(q["mission"], q["job"], "elevate" if answer == "elevate" else "coordinator",
           f"{rid} ({q['area']}) {ANSWERS[answer]}: {why}" + (f" Asked for: {q['text']}" if answer == "elevate" else ""))
    import work
    if answer in CLOSED:
        work.finish(rid)
    work.board()


def list_requests(everything=False):
    for rid, q in requests().items():
        if everything or q["answer"] not in CLOSED:
            print(f"{rid} {q['area']:7}{ANSWERS.get(q['answer'], 'NEW'):14}{q['mission']}/{q['job']}: {q['text']}"
                  + (f" [waiting: {q['blocks']}]" if q["blocks"] else ""))


def sandbox(cmd, who, writable, cwd=ROOT):
    """`cmd` with the whole project read-only but for `writable`. The kernel enforces it, for every program the agent
    starts. No sandbox, no run."""
    if not shutil.which("bwrap"):
        raise SystemExit("bwrap (bubblewrap) isn't installed: agents don't run without it, it keeps them out of the engine and the app")
    os.makedirs(PIPE, exist_ok=True)
    out = ["bwrap", "--dev-bind", "/", "/", "--ro-bind", ROOT, ROOT, "--ro-bind", PIPE, PIPE]
    for d in (HORIZONS, PDFS, os.path.join(SOURCES, "naif"), os.path.join(ROOT, "tools", ".cache"), *writable):
        os.makedirs(d, exist_ok=True)
        out += ["--bind", d, d]
    for name in SHARED_FILES:
        path = os.path.join(PIPE, name)
        open(path, "a").close()
        out += ["--bind", path, path]
    for d in (HORIZONS, PDFS, os.path.join(SOURCES, "naif")):       # tracked, and shared by all missions
        path = os.path.join(d, "CITATIONS.md")
        if os.path.exists(path):
            out += ["--ro-bind", path, path]
    return out + ["--die-with-parent", "--setenv", INSIDE, who, "--chdir", cwd, *cmd]


def may_write(mission, job):
    """What one job may write, beside the shared archives and logs."""
    out = [folder(mission, job)]
    if job == "base":        # the tools keep a mission's list of trajectory files here; no other mission uses the folder
        out.append(os.path.join(ROOT, "data", "horizons-check", mission))
    return out


def code_version():
    """What every mission works with, as it is now, uncommitted changes included: it must not change under a running job."""
    r = subprocess.run("git rev-parse HEAD:engine HEAD:tools HEAD:data/bodies; git diff HEAD -- engine tools data/bodies", shell=True, cwd=ROOT, capture_output=True, text=True)
    return r.stdout


def prompt(mission, job, note, again):
    j = JOBS[job]
    where = f"staging/pipeline/{mission}/{job}/"
    head = f"Mission: {mission}. Job: {job}. Your folder: {where}\n"
    if again:
        return head + "Go on with this job. " + (note or "Read what your folder already holds, and finish what is missing.")
    if j["base"]:
        head += (f"This is a new job. You are a branch of the {j['base']} session: use what it read, don't read it again. "
                 "Its folder is finished: don't write there.\n")
    text = head + "\n" + j["task"].replace("MISSION", mission).replace("FOLDER", where.rstrip("/"))
    return text + (f"\n\nAlso: {note}" if note else "")


def model_for(key, job, model, again):
    """The model asked for with --model. An agent that goes on keeps the one it started with. None: its definition's own."""
    path = os.path.join(folder(key, job), ".model")
    if again and not model:
        with contextlib.suppress(OSError), open(path) as f:
            return f.read().strip() or None
        return None
    with open(path, "w") as f:
        f.write(model or "")
    return model


def claude(agent, name, model=None):
    return ["claude", "-p", "--agent", agent, "--output-format", "json", "--strict-mcp-config",
            "--permission-mode", "auto", "--permission-prompts", "none", "--name", name] + (["--model", model] if model else [])


def command(mission, job, sid, again, model=None):
    j = JOBS[job]
    cmd = claude(j["agent"], f"{mission}-{job}", model) + inbox_hooks(mission, job)
    if again:
        return cmd + ["--resume", sid]
    if j["base"]:
        parent = session_of(mission, j["base"])
        if not parent:
            raise SystemExit(f"{mission}/{j['base']} has no session to branch from")
        cmd += ["--resume", parent, "--fork-session"]
    return cmd + ["--session-id", sid]


def usage_row(mission, job, out, sid, seconds, parent=None):
    """One run. Claude Code's cost for a branch or a continued session includes what came before it (its tokens don't):
    take off the parent's total."""
    u = out.get("usage") or {}
    total = out.get("total_cost_usd")
    before = next((r["totalUsd"] for r in reversed(sessions(mission)) if r["session"] == parent and r.get("totalUsd")), 0)
    return {"job": job, "from": parent, "totalUsd": total, "session": out.get("session_id") or sid, "at": now(), "seconds": round(seconds),
            "turns": out.get("num_turns"), "costUsd": None if total is None else round(max(total - before, 0), 4),
            "input": u.get("input_tokens"), "cacheWrite": u.get("cache_creation_input_tokens"),
            "cacheRead": u.get("cache_read_input_tokens"), "output": u.get("output_tokens"),
            "models": sorted(out.get("modelUsage") or {}), "ok": not out.get("is_error", True),
            "denied": [d.get("tool_name") for d in out.get("permission_denials") or []]}


def launch(mission, job, cmd, text, sid, parent=None, cwd=ROOT):
    """Run one agent to its end; write its usage and last message. Returns (row, state, what to say of it)."""
    here = folder(mission, job)
    done = os.path.join(here, "done.json")
    if os.path.exists(done):
        os.replace(done, os.path.join(here, "done.previous.json"))
    t0 = dt.datetime.now()
    r = subprocess.run(cmd, input=text, cwd=cwd, capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {"is_error": True, "result": (r.stderr or r.stdout)[-2000:]}
    row = usage_row(mission, job, out, sid, (dt.datetime.now() - t0).total_seconds(), parent)
    with locked("usage"):
        rows = sessions(mission) + [row]
        with open(os.path.join(folder(mission), "usage.json"), "w") as f:
            json.dump(rows, f, indent=1)
    with open(os.path.join(here, "last-message.md"), "w") as f:
        f.write(str(out.get("result") or "") + "\n")
    print(out.get("result") or "")
    s = state(mission, job)
    say = f"ended: {s or 'no done.json'}, {row['seconds']} s, {row['turns']} turns, ${row['costUsd'] or 0:.2f}"
    if row["denied"]:
        say += f"; refused: {', '.join(map(str, row['denied']))}"
    return row, s, say


def run(mission, job, note=None, again=False, model=None):
    coordinator_only("starting a job")
    if not again:
        room_for_more()
    if not os.path.exists(os.path.join(folder(mission), "brief.md")):
        raise SystemExit(f"no brief: pipeline.py new {mission}, then fill in {folder(mission)}/brief.md")
    missing = [n for n in JOBS[job]["needs"] if state(mission, n) != "done"]
    if missing:
        raise SystemExit(f"{mission}/{job} waits for: {', '.join(missing)}")
    if state(mission, job) == "done" and not again:
        raise SystemExit(f"{mission}/{job} is done; --again goes on in its session")
    here = folder(mission, job)
    os.makedirs(here, exist_ok=True)
    with open(os.path.join(here, ".running"), "a") as hold:
        try:
            fcntl.flock(hold, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"{mission}/{job} is already running")
        sid = session_of(mission, job) if again else str(uuid.uuid4())
        if not sid:
            raise SystemExit(f"{mission}/{job} has no session to go on with")
        parent = sid if again else JOBS[job]["base"] and session_of(mission, JOBS[job]["base"])
        model = model_for(mission, job, model, again)
        cmd = sandbox(command(mission, job, sid, again, model), f"{mission}/{job}", may_write(mission, job))
        report(mission, job, "coordinator", "started" + (" again" if again else ""))
        code = code_version()
        row, s, say = launch(mission, job, cmd, prompt(mission, job, note, again), sid, parent)
        if code_version() != code:
            say += "; THE ENGINE, TOOLS, OR SHARED BODIES CHANGED WHILE IT RAN (not by it): its results may mix two versions, run it again"
        report(mission, job, "coordinator", say)
        return 0 if row["ok"] and s == "done" else 1


def changed_in(tree):
    """Files changed or added in a request's worktree (links to the main checkout's archives left out)."""
    r = subprocess.run(["git", "status", "--porcelain", "-z", "--no-renames", "-uall"], cwd=tree, capture_output=True, text=True, check=True)
    return sorted(x[3:] for x in r.stdout.split("\0") if x and not os.path.islink(os.path.join(tree, x[3:])))


def make_tree(rid, tree, start="origin/main"):
    """A worktree on a branch of its own, with the main checkout's Python and held data linked in."""
    branch = f"agents/{rid.lower()}"
    subprocess.run(["git", "worktree", "add", "-q", "-b", branch, tree, start], cwd=ROOT, check=True)
    os.symlink(os.path.join(ROOT, "tools", ".venv"), os.path.join(tree, "tools", ".venv"))
    cache = os.path.join(tree, "tools", ".cache")
    os.makedirs(cache)
    held = os.path.join(ROOT, "tools", ".cache")
    for name in os.listdir(held) if os.path.isdir(held) else []:
        if name not in ("checks", "candidate"):         # written by every run: each tree has its own
            os.symlink(os.path.join(held, name), os.path.join(cache, name))
    return branch


def tree_of(name):
    return os.path.join(folder("requests"), name, "tree")


def fresh_tree(name, tree):
    os.makedirs(os.path.dirname(tree), exist_ok=True)
    subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, check=True)
    return make_tree(name, tree)


def asked_for(t):
    """One task, as the agent reads it."""
    q = t["request"]
    if not q:
        return f"Task {t['name']}, from the user: {t['body']}\n"
    return (f"Request {t['name']}, from {q['mission']}/{q['job']}: {q['text']}\nThe coordinator says: {q['why']}\n"
            + (f"Notes: {t['body']}\n" if t["body"] else ""))


def build(names, note=None, again=False, model=None):
    import work
    coordinator_only("building a request")
    if not again:
        room_for_more()
    lead, old = work.claim_of(names[0])
    if again:
        if old and names != [lead] and names != old["members"]:
            raise SystemExit(f"{names[0]} is built with {lead}: pipeline.py build {lead} --again")
        names = old["members"] if old else names
    elif old:
        raise SystemExit(f"{names[0]} is under way already, with {lead}: --again goes on with it")
    todo = work.startable(names, again)
    names = [t["name"] for t in todo]
    for t in todo:
        if t["request"] and t["request"]["answer"] != "build":
            raise SystemExit(f"{t['name']} is {ANSWERS.get(t['request']['answer'], 'not decided')}: pipeline.py decide {t['name']} build \"why\" first")
        if not t["area"]:
            raise SystemExit(f"{t['name']} is in {t['folder']}/, which has no agent: tools/work.py start {t['name']}")
    if len({t["area"] for t in todo}) > 1:
        raise SystemExit("these are for different agents: build them apart")
    lead = lead if again and lead else names[0]
    area, key, tree = AREAS[todo[0]["area"]], os.path.join("requests", lead), tree_of(lead)
    touches = sorted({x for t in todo for x in t["touches"]})
    if wrong := [x for x in touches if not x.startswith(area["owns"])]:
        raise SystemExit(f"the {area['agent']} agent may not change {', '.join(wrong)}: split the task, or do it with tools/work.py start")
    here = folder(key, "build")
    os.makedirs(here, exist_ok=True)
    with open(os.path.join(folder(key), ".running"), "a") as hold:
        try:
            fcntl.flock(hold, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"{lead} is being built already")
        sid = session_of(key, "build") if again else str(uuid.uuid4())
        if not sid:
            raise SystemExit(f"{lead} has no session to go on with")
        if not again and os.path.exists(tree):
            raise SystemExit(f"{tree} exists; --again goes on with it")
        # going on: what it changed already stays its own
        work.claim(names, sorted({*touches, *(old["files"] if old else [])}), "building")
        if not again:
            try:
                fresh_tree(lead, tree)
            except BaseException:
                for n in names:
                    work.release(n)
                raise
        model = model_for(key, "build", model, again)
        cmd = claude(area["agent"], f"{lead}-{area['agent']}", model) + inbox_hooks(key, "build") + (["--resume", sid] if again else ["--session-id", sid])
        text = "\n".join(map(asked_for, todo))
        text += (f"Work in this folder, a worktree of its own: {tree}\nYour report goes in: {here}\n"
                 f"Files that are yours: {', '.join(touches)}. Others may be changing the rest right now: a new file, a check for your change, "
                 "and the lists every change adds to are fine, for anything else say in your report what is needed.\n")
        text += "It is one piece of work: one report, with a part for each task.\n" if len(todo) > 1 else ""
        text += ("Go on with it. " if again else "") + (f"Also: {note}" if note else "")
        q = todo[0]["request"] or {"mission": "work", "job": lead}
        who = "+".join(names)
        report(q["mission"], q["job"], "coordinator", f"{who}: the {area['agent']} agent started" + (" again" if again else ""))
        work.board()
        row, s, say = launch(key, "build", sandbox(cmd, f"{lead}/{area['agent']}", [here, tree], tree), text, sid, sid if again else None, tree)
        changed = changed_in(tree)
        out = [x for x in changed if not x.startswith(area["owns"])]
        extra = [x for x in changed if x not in out and not x.startswith(tuple(touches)) and x not in work.SHARED and os.path.exists(os.path.join(ROOT, x))]
        if out:
            say += f"; OUTSIDE ITS AREA: {', '.join(out)}"
        if extra:
            say += f"; not in its task's files: {', '.join(extra)}"
        good = row["ok"] and s == "done" and not out
        # from here to the merge it holds only what it really changed
        work.update(lead, files=changed, state="built, to be reviewed and merged" if good else f"ended without a result to merge ({s or 'no done.json'})")
        if os.path.exists(os.path.join(here, "report.md")):
            shutil.copyfile(os.path.join(here, "report.md"), os.path.join(work.WORK, "reports", lead + ".md"))
        work.board()
        report(q["mission"], q["job"], "coordinator", f"{who}: the {area['agent']} agent {say}")
        return 0 if good else 1


def missions():
    return sorted(d for d in (os.listdir(PIPE) if os.path.isdir(PIPE) else []) if os.path.exists(os.path.join(PIPE, d, "brief.md")))


def status(mission=None):
    for m in [mission] if mission else missions():
        print(m)
        rows = sessions(m)
        for job, j in JOBS.items():
            if j.get("live") and not state(m, job) and not any(r["job"] == job for r in rows):
                continue                                  # not part of an audit: shown once it has run
            s = state(m, job) or ("ready" if all(state(m, n) == "done" for n in j["needs"]) else "waiting")
            if held(os.path.join(folder(m, job), ".running")):
                s = "running"
            mine = [r for r in rows if r["job"] == job]
            n = lambda k: sum(r.get(k) or 0 for r in mine)
            extra = (f"  runs {len(mine)}  {n('seconds') / 60:.0f} min  new {n('input') + n('cacheWrite'):,}  "
                     f"reused {n('cacheRead'):,}  written {n('output'):,}  ${n('costUsd'):.2f}") if mine else ""
            print(f"  {job:8}{s:9}{extra}")
    if any(q["answer"] not in CLOSED for q in requests().values()):
        print("requests")
        list_requests()


def new(mission):
    coordinator_only("a new mission")
    os.makedirs(folder(mission), exist_ok=True)
    path = os.path.join(folder(mission), "brief.md")
    if os.path.exists(path):
        raise SystemExit(f"{path} exists")
    with open(path, "w") as f:
        f.write(f"# {mission}\n\n## Known\n\n## Odd about this mission\n\n## Already done (don't repeat)\n\n## Steps that don't apply\n")
    print(path)


def tool(args, online):
    if not args:
        raise SystemExit("which tool? pipeline.py online -- tools/X.py ...")
    if not online:
        sys.argv = args
        sys.path.insert(0, os.path.dirname(os.path.abspath(args[0])))
        import runpy
        import socket

        class Blocked(socket.socket):
            def connect(self, address):
                host = address[0] if isinstance(address, tuple) else None
                if host not in (None, "127.0.0.1", "::1", "localhost"):
                    raise SystemExit(f"OFFLINE: {args[0]} asked for {host}; it isn't in the archive")
                return super().connect(address)
        socket.socket = Blocked

        def lookup(host, *a, **k):
            if host not in (None, "", "127.0.0.1", "::1", "localhost"):
                raise SystemExit(f"OFFLINE: {args[0]} asked for {host}; it isn't in the archive")
            return real(host, *a, **k)
        real, socket.getaddrinfo = socket.getaddrinfo, lookup
        runpy.run_path(args[0], run_name="__main__")
        return 0
    with locked("horizons"):
        return subprocess.run([sys.executable] + args).returncode


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("online", "offline"):
        args = sys.argv[2:]
        sys.exit(tool(args[1:] if args[:1] == ["--"] else args, sys.argv[1] == "online"))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("new")
    a.add_argument("mission")
    sub.add_parser("context")
    a = sub.add_parser("status")
    a.add_argument("mission", nargs="?")
    a = sub.add_parser("run")
    a.add_argument("mission")
    a.add_argument("job", choices=JOBS)
    a.add_argument("--note")
    a.add_argument("--again", action="store_true")
    a.add_argument("--model")
    a = sub.add_parser("report")
    a.add_argument("mission")
    a.add_argument("job", choices=JOBS)
    a.add_argument("kind", choices=("coordinator", "review"))
    a.add_argument("text")
    a = sub.add_parser("request")
    a.add_argument("mission")
    a.add_argument("job", choices=JOBS)
    a.add_argument("area", choices=AREAS)
    a.add_argument("text")
    a.add_argument("--blocks", help="the part of the job that can't go on without it")
    a = sub.add_parser("requests")
    a.add_argument("--all", action="store_true")
    a = sub.add_parser("decide")
    a.add_argument("id")
    a.add_argument("answer", choices=ANSWERS)
    a.add_argument("why")
    a = sub.add_parser("build")
    a.add_argument("ids", nargs="+", help="requests or tasks; the agent does them as one piece of work")
    a.add_argument("--note")
    a.add_argument("--again", action="store_true")
    a.add_argument("--model")
    a = sub.add_parser("tell")
    a.add_argument("name", help="a request or task being built, or mission/job")
    a.add_argument("text")
    a = p.parse_args()
    if not re.fullmatch(r"[a-z0-9_]+", getattr(a, "mission", None) or "x"):
        raise SystemExit("a mission's name is its flight id: small letters, digits, and _")
    if a.cmd == "new":
        new(a.mission)
    elif a.cmd == "context":
        print(context_line())
    elif a.cmd == "status":
        status(a.mission)
    elif a.cmd == "report":
        report(a.mission, a.job, a.kind, a.text)
    elif a.cmd == "request":
        request(a.mission, a.job, a.area, a.text, a.blocks)
    elif a.cmd == "requests":
        list_requests(a.all)
    elif a.cmd == "decide":
        decide(a.id, a.answer, a.why)
    elif a.cmd == "tell":
        tell(a.name, a.text)
    elif a.cmd == "build":
        sys.exit(build(a.ids, a.note, a.again, a.model))
    else:
        sys.exit(run(a.mission, a.job, a.note, a.again, a.model))


if __name__ == "__main__":
    main()
