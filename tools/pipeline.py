"""Mission audits by agents: folders, job states, sessions, the Horizons lock, and usage.

One session per mission builds the context once (job `base`: sources, events, path data, data check). The jobs that
follow are branches of it (`claude --resume BASE --fork-session`), so they know the sources without reading them again.
The reviewer starts fresh on purpose. Agent definitions: .claude/agents/mission.md and reviewer.md.

    pipeline.py new hayabusa                     make the folder and an empty brief.md to fill in
    pipeline.py status [MISSION]                 state of every job, tokens, and cost
    pipeline.py run hayabusa base                start a job and wait for it (several can run side by side)
    pipeline.py run hayabusa text                a branch of base
    pipeline.py run hayabusa path --note "..."   the same, with something extra to say
    pipeline.py run hayabusa base --again        go on in the job's own session (after a stop or a review)
    pipeline.py report MISSION JOB KIND "TEXT"   used by the agents; KIND: coordinator, engine, review
    pipeline.py online -- tools/X.py ...         run a tool that may ask Horizons: one at a time, all missions
    pipeline.py offline -- tools/X.py ...        run a tool with the network blocked

Everything is in staging/pipeline/ (not in git): LOG.md (all reports), ENGINE.md (engine problems, for the user at
once), REVIEW.md (for the user at the end), and a folder per mission. A job may start when the jobs it needs say
"done" in their done.json, so an interrupted run goes on from the files.
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
import uuid

from source_store import _main_checkout

ROOT = _main_checkout()
PIPE = os.environ.get("SS_PIPELINE_DIR") or os.path.join(ROOT, "staging", "pipeline")

# needs: jobs that must be done first. base: the session it branches from (None: a fresh one).
JOBS = {
    "base": dict(agent="mission", needs=[], base=None, task="""\
Read the brief, then checklist sections 1, 2, and 3 ("Source states" and "Events").
1. Find and read the sources. Write `sources.json` (the flight file's `sources` entries: id, type, authors, year, title, venue, doi, url, accessed, tier, read, note; the note says what it supports).
2. Write `events.json`: every dated event (launch, engine on and off, flybys, arrivals, departures, corrections, failures, end), each with time, precision, distances, bodies, and source ids. Include published facts that can test a path (distance from Earth or the Sun on a date, perihelion, aphelion, speed change).
3. Path data: skip what the brief says is done. Otherwise `tools/fetch_trajectory_files.py`, then `tools/horizons_data_check.py MISSION --out FOLDER`. Compare the record with events.json: mark each stretch tracked, plan, or missing in `stretches.json`.
Later jobs branch from this session, so read here whatever text, bodies, and path will all need."""),
    "text": dict(agent="mission", needs=["base"], base="base", task="""\
Checklist sections 1, 2, 5, and 6. Write `text.json`: the flight file's text fields (name, aka, destinationLabel, rocket, payload, status, agencies, craft, launch, statusDetail, ids, summary, goals, goalsSource, route, routeSource, findings, surprises, milestones, chapters, story, timeline, dataSources), with source ids from base/sources.json. A new source goes in `sources.json` in your folder.
Then run `tools/audit_text.py check staging/pipeline/MISSION/text/text.json --sources staging/pipeline/MISSION/base/sources.json staging/pipeline/MISSION/text/sources.json` (leave the second out if you have none) and put right what it finds. modelNote is written later, by the path job."""),
    "bodies": dict(agent="mission", needs=["base"], base="base", task="""\
Checklist section 3, "Bodies" and "Small bodies". List every body the craft met or observed in `bodies.json` (key, how, when, distance, source ids, whether the app draws it: `engine/bodies.js`). For asteroids and comets: `tools/fit_small_body_fixes.py MISSION --out FOLDER/small_body_fixes.json --json FOLDER/small_body_report.json`. For planets: `tools/planet_encounters.py MISSION`; list the waypoints that are missing in done.json, the coordinator adds them."""),
    "path": dict(agent="mission", needs=["base", "bodies"], base="bodies", task="""\
Checklist section 3. Place the path from the checked record: `tools/pull_horizons.py MISSION --coast --bound event --out FOLDER/MISSION.json --json FOLDER/report.json`, with bodies/small_body_fixes.json if there is one. Engine thrust first, if the craft has it: tools/thrust_fit.py, thrust_model.py, thrust_refit.py, one piece per orbit solution, split and joined with `tools/thrust_pieces.py`. Stretches marked missing: `tools/anchor_path.py`, with the published distances from events.json as checks. Write `path.md`: the worst legs against the limit, forces with published values beside ours, each check and its miss, the modelNote text, and what isn't done."""),
    "review": dict(agent="reviewer", needs=["base", "text", "bodies", "path"], base=None, task="""\
Read base/sources.json, base/events.json, text/text.json, bodies/bodies.json, path/path.md, path/report.json, and the staged flight file in path/."""),
}
STATES = ("done", "blocked", "failed")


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
    tag = {"coordinator": "[COORDINATOR]", "engine": "[YOU] engine:", "review": "[YOU]"}[kind]
    line = f"- {now()} {tag} {mission}/{job}: {' '.join(text.split())}"
    append("LOG.md", line)
    if kind == "engine":
        append("ENGINE.md", line)
    if kind == "review":
        append("REVIEW.md", line)
    print(line)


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


def command(mission, job, sid, again, model=None):
    j = JOBS[job]
    cmd = ["claude", "-p", "--agent", j["agent"], "--output-format", "json", "--strict-mcp-config",
           "--permission-mode", "auto", "--permission-prompts", "none", "--name", f"{mission}-{job}"]
    if model:
        cmd += ["--model", model]
    if again:
        return cmd + ["--resume", sid]
    if j["base"]:
        parent = session_of(mission, j["base"])
        if not parent:
            raise SystemExit(f"{mission}/{j['base']} has no session to branch from")
        cmd += ["--resume", parent, "--fork-session"]
    return cmd + ["--session-id", sid]


def outside_changes():
    """Tracked or new files outside the ignored folders: jobs must not make any."""
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    return set(r.stdout.splitlines())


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


def run(mission, job, note=None, again=False, model=None):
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
        cmd = command(mission, job, sid, again, model)
        done = os.path.join(here, "done.json")
        if os.path.exists(done):
            os.replace(done, os.path.join(here, "done.previous.json"))
        report(mission, job, "coordinator", "started" + (" again" if again else ""))
        before, t0 = outside_changes(), dt.datetime.now()
        r = subprocess.run(cmd, input=prompt(mission, job, note, again), cwd=ROOT, capture_output=True, text=True)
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
        s = state(mission, job)
        text = f"ended: {s or 'no done.json'}, {row['seconds']} s, {row['turns']} turns, ${row['costUsd'] or 0:.2f}"
        if row["denied"]:
            text += f"; refused: {', '.join(map(str, row['denied']))}"
        new = outside_changes() - before
        if new:
            text += f"; CHANGED OUTSIDE ITS FOLDER (this job or one beside it): {', '.join(sorted(x[3:] for x in new))}"
        report(mission, job, "coordinator", text)
        print(out.get("result") or "")
        return 0 if row["ok"] and s == "done" else 1


def status(mission=None):
    names = [mission] if mission else sorted(
        d for d in (os.listdir(PIPE) if os.path.isdir(PIPE) else []) if os.path.exists(os.path.join(PIPE, d, "brief.md")))
    for m in names:
        print(m)
        rows = sessions(m)
        for job, j in JOBS.items():
            s = state(m, job) or ("ready" if all(state(m, n) == "done" for n in j["needs"]) else "waiting")
            with contextlib.suppress(OSError), open(os.path.join(folder(m, job), ".running")) as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    s = "running"
            mine = [r for r in rows if r["job"] == job]
            n = lambda k: sum(r.get(k) or 0 for r in mine)
            extra = (f"  runs {len(mine)}  {n('seconds') / 60:.0f} min  new {n('input') + n('cacheWrite'):,}  "
                     f"reused {n('cacheRead'):,}  written {n('output'):,}  ${n('costUsd'):.2f}") if mine else ""
            print(f"  {job:8}{s:9}{extra}")


def new(mission):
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
    a.add_argument("kind", choices=("coordinator", "engine", "review"))
    a.add_argument("text")
    a = p.parse_args()
    if a.cmd == "new":
        new(a.mission)
    elif a.cmd == "status":
        status(a.mission)
    elif a.cmd == "report":
        report(a.mission, a.job, a.kind, a.text)
    else:
        sys.exit(run(a.mission, a.job, a.note, a.again, a.model))


if __name__ == "__main__":
    main()
