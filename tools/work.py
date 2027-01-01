#!/usr/bin/env python3
"""The to-do folder: one small file per task, claims on the files a task changes, and a generated board.

    work.py board                      write and print work/BOARD.md: what runs, what is ready, what waits
    work.py sort NAME --touches a,b    the coordinator's part: which files the task changes (--needs: what comes first)
    work.py start NAME [NAME ...]      claim the tasks' files and make one worktree and branch for them together
    work.py done NAME [NAME ...]       merged or finished: move the task to work/done/, let its files go
    work.py release NAME [NAME ...]    given up: let its files go, the task stays

Engine and UI tasks can go to an agent instead of `start`: pipeline.py build NAME [NAME ...].

work/ is not in git. The user writes the tasks, in plain words; agents never edit them. A task is any .md or .txt file in
a folder of work/. The user is never asked which files of the project it concerns: the coordinator finds that out in the
code and says it with `sort`, which keeps it in work/sorted.json. Without it, engine/ and ui/ tasks take their whole area
and others don't start. A task may open with `priority: high` (or low) or `hold: which color?` (waits for the user),
closed by a line of three dashes; nobody has to. `after: 2027-01-15` keeps a task off the board until that day has passed:
there is nothing to do before, so nothing is said.

work/HANDOFF.md is the coordinator's own page for the next session (open pull requests, what is half done), rewritten at
every pause. What to do next isn't in it: that is the board, which also says when a data pull is due (refresh_check.py).

work/inbox/ takes notes in any form; the coordinator makes tasks of them, in the user's words. A request of the pipeline (R019) is on the board by itself; a file
named after it (work/engine/R019.md) gives it a header and notes.

Races: work/claims.json is written by this tool alone, under a lock. A task whose files overlap with a claimed one
doesn't start. A claim lasts until the change is merged, not until the agent ends: a branch waiting for its merge would
conflict just the same. It is a copy made at the start, so editing a task file later changes nothing under way.
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import re

import pipeline as P
import refresh_check

WORK = os.environ.get("SS_WORK_DIR") or os.path.join(P.ROOT, "work")
KEPT = ("inbox", "reports", "done")                      # not folders of tasks
FOLDERS = KEPT + ("ui", "engine", "missions", "data")
PRIORITIES = ("high", "normal", "low")
FIELDS = ("priority", "touches", "needs", "hold", "after")
# Nearly every change adds a line to these: they are no reason to wait, and a conflict means keeping both.
SHARED = ("CHANGELOG.md", "docs/CREDITS.md", "tools/README.md", "tools/check_all.py")


def setup():
    for d in FOLDERS:
        os.makedirs(os.path.join(WORK, d), exist_ok=True)


@contextlib.contextmanager
def locked():
    setup()
    with open(os.path.join(WORK, ".lock"), "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def write(path, text):
    """Whole or not at all: a reader never sees half a file."""
    with open(path + ".new", "w") as f:
        f.write(text)
    os.replace(path + ".new", path)


# ---- tasks

def listed(value):
    return [x for x in (y.strip().removeprefix("./") for y in value.split(",")) if x]


def parse(text):
    """(header, body, problems) of a task file."""
    lines = text.strip().splitlines()
    if lines and lines[0].strip() == "---":
        lines = lines[1:]
    pair = lambda x: re.fullmatch(r"([A-Za-z]+):(?:\s+(.*))?", x.strip())  # noqa: E731
    known = lambda x: bool(pair(x)) and pair(x)[1].lower() in FIELDS  # noqa: E731
    end = next((n for n, x in enumerate(lines) if x.strip() == "---"), None)
    if end is None or not all(pair(x) for x in lines[:end] if x.strip()):
        bad = ["the header needs a line of three dashes (---) under it"] if lines and known(lines[0]) else []
        return {}, "\n".join(lines).strip(), bad
    head, bad = {}, []
    for x in filter(str.strip, lines[:end]):
        key, value = pair(x)[1].lower(), (pair(x)[2] or "").strip()
        if key not in FIELDS:
            bad.append(f"unknown field '{key}' (there are: {', '.join(FIELDS)})")
        elif value:
            head[key] = listed(value) if key in ("touches", "needs") else value
    if head.get("priority", "normal").lower() not in PRIORITIES:
        bad.append(f"priority '{head.pop('priority')}' isn't one of: {', '.join(PRIORITIES)}")
    if "after" in head:
        try:
            dt.date.fromisoformat(head["after"])
        except ValueError:
            bad.append(f"after '{head.pop('after')}' isn't a date like 2027-01-15")
    if any(x.startswith(("/", "..")) or x == "." for x in head.get("touches", [])):
        bad.append("touches takes paths inside the project, like v2/src/render/")
    return head, "\n".join(lines[end + 1:]).strip(), bad


def sorted_():
    """What the coordinator found out: {name: {"touches": [...], "needs": [...]}}."""
    path = os.path.join(WORK, "sorted.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def sort(name, touches=None, needs=None):
    P.coordinator_only("sorting a task")
    if name not in tasks():
        raise SystemExit(f"no open task {name}")
    if wrong := [x for x in touches or [] if x.startswith(("/", "..")) or x == "."]:
        raise SystemExit(f"paths inside the project, please: {', '.join(wrong)}")
    with locked():
        every = sorted_()
        every.setdefault(name, {}).update({k: v for k, v in (("touches", touches), ("needs", needs)) if v is not None})
        write(os.path.join(WORK, "sorted.json"), json.dumps(every, indent=1) + "\n")


def named(filename):
    """A task's name from its file's, whatever the user called it: 'Moon labels.md' is Moon-labels."""
    return re.sub(r"[^A-Za-z0-9_]+", "-", os.path.splitext(filename)[0]).strip("-") or "task"


def files():
    """Every task file as (folder, name, path)."""
    out = []
    for folder in sorted(os.listdir(WORK)) if os.path.isdir(WORK) else []:
        if folder in KEPT or folder.startswith(".") or not os.path.isdir(os.path.join(WORK, folder)):
            continue
        for here, _, names in os.walk(os.path.join(WORK, folder)):
            out += [(folder, named(n), os.path.join(here, n)) for n in sorted(names) if n.endswith((".md", ".txt")) and not n.startswith(".")]
    return out


def tasks():
    """{name: task}: the task files, and the pipeline's open requests."""
    out = {}
    requests, found = P.requests(), sorted_()
    for folder, name, path in files():
        if name in requests and requests[name]["answer"] in P.CLOSED:
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            head, body, bad = parse(f.read())
        t = {"name": name, "folder": folder, "path": path, "body": body, "priority": head.get("priority", "normal").lower(),
             "touches": head.get("touches", []), "needs": head.get("needs", []), "hold": head.get("hold"), "after": head.get("after"), "bad": bad,
             "area": folder if P.AREAS.get(folder) else None, "request": None}
        if name in out:
            out[name]["bad"].append(f"two tasks have this name, also in {folder}/")
            continue
        out[name] = t
    for rid, q in requests.items():
        if q["answer"] in P.CLOSED:
            continue
        t = out.setdefault(rid, {"name": rid, "folder": q["area"], "path": None, "body": "", "priority": "normal", "touches": [],
                                 "needs": [], "hold": None, "after": None, "bad": []})
        t.update(request=q, area=q["area"] if P.AREAS[q["area"]] else None)
        if q["answer"] == "elevate":
            t["hold"] = t["hold"] or q["why"]
    for t in out.values():
        for k in ("touches", "needs"):
            t[k] = t[k] or found.get(t["name"], {}).get(k, [])
        if not t["touches"] and t["area"]:
            t["touches"], t["whole"] = list(P.AREAS[t["area"]].get("claims", P.AREAS[t["area"]]["owns"])), True
        if not t["touches"]:
            t["bad"].append("Claude still has to find out what it changes (work.py sort)")
    return out


def too_early(task):
    """Its day hasn't passed yet."""
    return bool(task["after"]) and dt.date.today() <= dt.date.fromisoformat(task["after"])


def unmet(task, known):
    """What it still waits for."""
    requests, out = P.requests(), []
    for n in task["needs"]:
        if n in requests:
            if requests[n]["answer"] != "merged":
                out.append(n + (" (declined)" if requests[n]["answer"] == "decline" else ""))
        elif n in known:
            out.append(n)
        elif not os.path.exists(os.path.join(WORK, "done", n + ".md")):
            out.append(n + " (no such task)")
    return out


# ---- claims

def claims():
    path = os.path.join(WORK, "claims.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:          # unreadable: stop, rather than start work as if nothing were claimed
        return json.load(f)


def save(all_):
    write(os.path.join(WORK, "claims.json"), json.dumps(all_, indent=1) + "\n")


def overlap(a, b):
    """The files two lists have in common, as the narrower path of each pair."""
    return sorted({max(x, y, key=len) for x in a for y in b
                   if x not in SHARED and y not in SHARED and (x.startswith(y) or y.startswith(x))})


def claim_of(name):
    """(the claim's own name, claim) that a task is part of."""
    return next(((lead, c) for lead, c in claims().items() if name in c["members"]), (None, None))


def claim(names, touches, state="working"):
    """Take the files for these tasks together, under the first one's name; stops when somebody else has one of them."""
    with locked():
        every = claims()
        for lead, c in every.items():
            if lead != names[0]:
                if twice := [n for n in names if n in c["members"]]:
                    raise SystemExit(f"{', '.join(twice)} is under way already, with {lead}")
                if both := overlap(touches, c["files"]):
                    raise SystemExit(f"{names[0]} waits for {lead}, which has {', '.join(both)} ({c['state']}). "
                                     "If it changes other files, say which with work.py sort")
        every[names[0]] = {"members": names, "files": touches, "touches": touches, "state": state, "at": P.now()}
        save(every)


def update(lead, **what):
    with locked():
        every = claims()
        if lead in every:
            every[lead].update(what)
            save(every)


def release(name):
    """One task out of its claim; the files go when the last task of it does."""
    with locked():
        every = claims()
        for lead, c in list(every.items()):
            if name in c["members"]:
                c["members"].remove(name)
                if not c["members"]:
                    del every[lead]
        save(every)


def startable(names, again=False):
    """The tasks, checked: they exist, are sorted, and wait for nothing."""
    known, out = tasks(), []
    for n in dict.fromkeys(names):
        t = known.get(n)
        if not t:
            raise SystemExit(f"no open task {n}")
        if t["bad"]:
            raise SystemExit(f"{n}: {'; '.join(t['bad'])}")
        if too_early(t):
            raise SystemExit(f"{n} is for after {t['after']}")
        if t["hold"]:
            raise SystemExit(f"{n} waits for the user: {t['hold']}")
        if (wait := [w for w in unmet(t, known) if w not in names]) and not again:
            raise SystemExit(f"{n} waits for: {', '.join(wait)}")
        out.append(t)
    return out


def start(names):
    P.coordinator_only("starting a task")
    P.room_for_more()
    todo = startable(names)
    names = [t["name"] for t in todo]
    if claim_of(names[0])[0]:
        raise SystemExit(f"{names[0]} is under way already")
    tree = P.tree_of(names[0])
    if os.path.exists(tree):
        raise SystemExit(f"{tree} is still there from before")
    claim(names, sorted({x for t in todo for x in t["touches"]}))
    try:
        P.fresh_tree(names[0], tree)
    except BaseException:
        for n in names:
            release(n)
        raise
    print(f"{', '.join(names)}: work in {tree}\nReport: {os.path.join(WORK, 'reports', names[0] + '.md')}")


def finish(name):
    """Done: out of the claim, and its file into done/."""
    release(name)
    with locked():
        every = sorted_()
        if every.pop(name, None):
            write(os.path.join(WORK, "sorted.json"), json.dumps(every, indent=1) + "\n")
    for _, n, path in files():
        if n == name:
            to = os.path.join(WORK, "done", name + ".md")
            if os.path.exists(to):
                os.replace(to, os.path.join(WORK, "done", f"{name}.{P.now()[:16].replace(' ', '-').replace(':', '')}.md"))
            os.replace(path, to)


def done(names):
    P.coordinator_only("closing a task")
    known = tasks()
    for n in names:
        if n not in known:
            raise SystemExit(f"no open task {n}")
        if known[n]["request"]:
            raise SystemExit(f"{n} is a request: pipeline.py decide {n} merged \"why\"")
    for n in names:
        finish(n)
        if os.path.exists(P.tree_of(n)):
            print(f"{n}: its worktree is still there, remove it when nothing in it is needed: {P.tree_of(n)}")


# ---- board

def line(t):
    text = (t["body"] or (t["request"] or {}).get("text") or "(empty)").splitlines()[0]      # the first line says it, details may follow
    return f"**{t['name']}** ({t['folder']}{', ' + t['priority'] if t['priority'] != 'normal' else ''}): " + (text if len(text) < 160 else text[:157] + "...")


def groups(ready):
    """Ready tasks of one folder that change the same files: cheaper in one go. Tasks that take a whole area don't count."""
    out = []
    for t in (t for t in ready if not t.get("whole")):
        near = [g for g in out if any(t["folder"] == o["folder"] and overlap(t["touches"], o["touches"]) for o in g)]
        out = [g for g in out if g not in near] + [[o for g in near for o in g] + [t]]
    return [sorted(t["name"] for t in g) for g in out if len(g) > 1]


def board():
    known, held = tasks(), claims()
    part = {k: [] for k in ("Waiting for you", "Under way", "Ready", "Waiting for files or other tasks", "For Claude to sort")}
    ready = []
    for lead, c in held.items():
        state = c["state"]
        if state == "building" and not P.held(os.path.join(P.folder("requests"), lead, ".running")):
            state = f"STOPPED before its end: go on with pipeline.py build {lead} --again"
        report = os.path.join("reports", lead + ".md")
        part["Under way"].append(f"**{' + '.join(c['members'])}**: {state}, since {c['at']}"
                                 + (f". Report: work/{report}" if os.path.exists(os.path.join(WORK, report)) else ""))
    for m in P.missions():
        part["Under way"] += [f"mission **{m}**: {job} job running" for job in P.JOBS if P.held(os.path.join(P.folder(m, job), ".running"))]
    taken = {n for c in held.values() for n in c["members"]}
    for t in sorted(known.values(), key=lambda t: (PRIORITIES.index(t["priority"]), t["name"])):
        if t["name"] in taken or too_early(t):
            continue
        wait = unmet(t, known)
        busy = [lead for lead, c in held.items() if overlap(t["touches"], c["files"])]
        if t["hold"]:
            part["Waiting for you"].append(f"{line(t)} — {t['hold']}")
        elif t["bad"]:
            part["For Claude to sort"].append(f"{line(t)} — {'; '.join(t['bad'])}")
        elif t["request"] and t["request"]["answer"] != "build":
            part["For Claude to sort"].append(f"{line(t)} — not decided: pipeline.py decide {t['name']} ...")
        elif wait or busy:
            part["Waiting for files or other tasks"].append(line(t) + (f" — needs {', '.join(wait)}" if wait else "")
                                                            + (f" — {', '.join(busy)} has its files" if busy else ""))
        else:
            ready.append(t)
            part["Ready"].append(line(t))
    if due := refresh_check.pull_due(dt.date.today()):
        part["Ready"].append(due)
    box = os.path.join(WORK, "inbox")
    part["For Claude to sort"] += [f"inbox/{n}" for n in sorted(os.listdir(box) if os.path.isdir(box) else []) if not n.startswith(".")]
    out = [f"# Board\n\nWritten by `tools/work.py board`, {P.now()} UTC. Don't edit: change the task files.\n"]
    for k, rows in part.items():
        out.append(f"## {k} ({len(rows)})\n" + "".join(f"- {r}\n" for r in rows))
        if k == "Ready" and (same := groups(ready)):
            out.append("Change the same files, do together: " + "; ".join(" + ".join(g) for g in same) + "\n")
    text = "\n".join(out)
    with locked():
        write(os.path.join(WORK, "BOARD.md"), text)
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("board")
    for c in ("start", "done", "release"):
        sub.add_parser(c).add_argument("names", nargs="+")
    a = sub.add_parser("sort")
    a.add_argument("name")
    a.add_argument("--touches", type=listed)
    a.add_argument("--needs", type=listed)
    a = p.parse_args()
    if a.cmd == "board":
        print(board())
        return
    if a.cmd == "sort":
        sort(a.name, a.touches, a.needs)
    elif a.cmd == "start":
        start(a.names)
    elif a.cmd == "done":
        done(a.names)
    else:
        P.coordinator_only("releasing a task")
        for n in a.names:
            if not claim_of(n)[0]:
                raise SystemExit(f"{n} isn't under way")
            release(n)
    board()


if __name__ == "__main__":
    main()
