#!/usr/bin/env python3
"""Read-only report of what in the flight catalog may be out of date.

Run it before a data-refresh pass (by hand or from the weekly scheduled
routine in docs/TODO.md). It edits nothing except, with
--update-baseline, its own baseline file.

It checks three things:

1. Horizons trajectories. For each flight in tools/horizons_ids.json it
   fetches the Horizons object header (no ephemeris) and reads:
     - "Revised:" date
     - the trajectory kernel names and their coverage
     - the "Data fit through <date>, prediction thereafter" line
   and compares them with tools/horizons_baseline.json, the snapshot
   taken at the last refresh pass. A change means the trajectory we
   fitted may have moved: rerun the fit (build_orbit_phases.py for
   planet orbits, check_horizons.py for cruise legs).
   It also tries a Horizons name search for flights with no ID yet.

2. Dated notes. Every date written in a flight's modelNote (statusNote
   on flights not yet audited) that falls between the last pass and today, or that sits next to a word like
   "planned", "estimated", "target" or "expected". Those are the
   placeholders to replace with real numbers once the event happens.

3. Ongoing timeline entries ("ongoing": true): listed so each can be
   confirmed still true (spacecraft still operating, still in orbit).

Output is markdown on stdout (or --out FILE).

Pull log and to-do reminder (no scheduler; pulls are done by hand):
  --log "summary" [--pr "#N"]  records a pull in docs/data-pulls.md.
  --todo                       rewrites the "data pulls" block in
                               docs/TODO.md: the last pull's date and,
                               once it's more than DUE_DAYS old, a
                               "data pull due" item. No network.
CLAUDE.md asks for --todo at the start of each work session.

Per craft (--only key,key), for audits: checks only the named craft, and
compares each one's Horizons header with the newest Horizons source its own
flight file holds (data/flights/<key>.json, else the audit's staged
staging/<key>/<key>.json): "newer than held" means there is new data to
pull for that audit. With --update-baseline it updates only those craft and
leaves the baseline date (the catalog-wide pass) alone. --log is refused
with --only: one craft's check isn't a catalog pull, so it mustn't reset
the next pull's due date.

Usage:
  tools/.venv/bin/python tools/refresh_check.py
  tools/.venv/bin/python tools/refresh_check.py --only stereo_a,psp,bepicolombo
  tools/.venv/bin/python tools/refresh_check.py --since 2026-11-17 --out report.md
  tools/.venv/bin/python tools/refresh_check.py --update-baseline --log "what changed" --pr "#12"
  tools/.venv/bin/python tools/refresh_check.py --todo   # is a pull due?
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FLIGHTS = os.path.join(ROOT, "data", "flights")
IDS = os.path.join(HERE, "horizons_ids.json")
BASELINE = os.path.join(HERE, "horizons_baseline.json")
API = "https://ssd.jpl.nasa.gov/api/horizons.api"
UA = "solar-sim-refresh-check/1.0 (educational)"
PULL_LOG = os.path.join(ROOT, "docs", "data-pulls.md")
TODO = os.path.join(ROOT, "docs", "TODO.md")
DUE_DAYS = 10

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
TENTATIVE = re.compile(r"\b(planned|plan|estimate[sd]?|expected|target(?:ed)?|scheduled|predicted|tentative|TBD|approx\.?|~)\b", re.I)


def get(params):
    params = {"format": "text", **params}
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - retry network errors
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return ""


def parse_header(text):
    """Pull the revision, trajectory kernels and fit line from a header."""
    out = {"revised": None, "kernels": [], "dataFit": None, "name": None}
    m = re.search(r"Revised:\s*([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})\s+(.+?)\s{2,}", text)
    if m:
        out["revised"] = f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
        out["name"] = m.group(4).strip()
    # Worded per craft: "Data fit through ..." (Lucy), "Fit to post-launch tracking
    # data through ..." (Parker), "Fit to tracking data through ..." (STEREO-A).
    m = re.search(r"(?:[Dd]ata fit|[Ff]it to [\w -]*?tracking data) through\s+(\d{4}-[A-Z][a-z]{2}-\d{1,2})", text)
    if m:
        y, mo, d = m.group(1).split("-")
        out["dataFit"] = f"{y}-{MONTHS[mo]:02d}-{int(d):02d}"
    else:                                             # "tracking data cut-off July 20, 2026" (New Horizons)
        m = re.search(r"tracking\s+data\s+cut-off\s+([A-Z][a-z]{2})[a-z]*\s+(\d{1,2}),\s*(\d{4})", text)
        if m:
            out["dataFit"] = f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
    # Kernel table rows: name  YYYY-Mon-DD [HH:MM]  YYYY-Mon-DD [HH:MM]
    for km in re.finditer(r"^\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s+(?:to\s+)?"
                          r"(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s*$", text, re.M):
        out["kernels"].append({"name": km.group(1), "start": km.group(2), "stop": km.group(3)})
    return out


def horizons_header(target_id):
    return parse_header(get({"COMMAND": f"'{target_id}'", "MAKE_EPHEM": "NO", "OBJ_DATA": "YES"}))


def name_search(name):
    """Spacecraft matches for a name, as (id, name) pairs."""
    text = get({"COMMAND": f"'{name}'", "MAKE_EPHEM": "NO", "OBJ_DATA": "NO"})
    hits = re.findall(r"^\s*(-\d+)\s+(.+?)\s{2,}", text, re.M)
    if not hits:
        m = re.search(r"Revised:.*?\s{2,}(.+?)\s{2,}(-\d+)", text)
        if m:
            hits = [(m.group(2), m.group(1))]
    return hits


def load_flights():
    order = json.load(open(os.path.join(FLIGHTS, "manifest.json")))["order"]
    out = {}
    for key in order:
        path = os.path.join(FLIGHTS, f"{key}.json")
        if os.path.exists(path):
            out[key] = json.load(open(path))
    return out


def held_horizons(key):
    """The newest Horizons source (revision, fit-through, fetched, file) the craft's
    own flight file holds: data/flights first, else the audit's staged file."""
    for path in (os.path.join(FLIGHTS, f"{key}.json"), os.path.join(ROOT, "staging", key, f"{key}.json")):
        if not os.path.exists(path):
            continue
        srcs = [s for s in json.load(open(path)).get("sources", []) if s.get("type") == "horizons" or s.get("recordFitThrough")]
        if srcs:
            s = max(srcs, key=lambda s: (s.get("revision") or "", s.get("fetched") or ""))
            return {"revised": s.get("revision"), "dataFit": s.get("recordFitThrough") or s.get("fitThrough"),
                    "fetched": (s.get("fetched") or "")[:10], "file": os.path.relpath(path, ROOT)}
    return None


DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def dated_notes(flights, since, today):
    rows = []
    for key, f in flights.items():
        note = f.get("modelNote") or f.get("statusNote") or ""  # modelNote replaces statusNote on audited flights
        for m in DATE_RE.finditer(note):
            try:
                d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                continue
            ctx_start = max(0, m.start() - 90)
            ctx = note[ctx_start:m.end() + 60]
            tentative = bool(TENTATIVE.search(note[max(0, m.start() - 60):m.end() + 40]))
            passed = since < d <= today
            if passed or (tentative and d > since):
                state = "passed" if d <= today else "upcoming"
                rows.append((key, d.isoformat(), state, tentative, ctx.replace("\n", " ").strip()))
    return rows


def ongoing_entries(flights):
    rows = []
    for key, f in flights.items():
        for t in f.get("timeline", []) or []:
            if t.get("ongoing"):
                rows.append((key, t.get("body", ""), t.get("kind", ""), t.get("start", ""), t.get("label", "")))
    return rows


def pull_dates():
    """Dates of logged pulls, newest first."""
    if not os.path.exists(PULL_LOG):
        return []
    return [dt.date.fromisoformat(m.group(1))
            for m in re.finditer(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|", open(PULL_LOG).read(), re.M)]


def log_pull(today, summary, pr):
    text = open(PULL_LOG).read()
    head = "|---|---|---|\n"
    assert head in text, "data-pulls.md has no log table"
    row = f"| {today.isoformat()} | {summary.replace('|', '/')} | {pr or ''} |\n"
    text = text.replace(head, head + row, 1)
    with open(PULL_LOG, "w") as f:
        f.write(text)


def update_todo(today):
    """Rewrite the generated block in docs/TODO.md. Returns its text."""
    dates = pull_dates()
    start, end = "<!-- pulls:start -->", "<!-- pulls:end -->"
    if dates:
        last = max(dates)
        age = (today - last).days
        due = last + dt.timedelta(days=DUE_DAYS)
        lines = [f"**Last data pull: {last.isoformat()}** ({age} day{'s' if age != 1 else ''} ago; "
                 f"log: `docs/data-pulls.md`)."]
        if age > DUE_DAYS:
            lines.append(f"- [ ] **Data pull due.** The last one was {age} days ago (more than {DUE_DAYS}). "
                         "Follow the steps in `docs/data-pulls.md`, then log it with "
                         "`refresh_check.py --update-baseline --log ...`.")
        else:
            lines.append(f"Next pull due after {due.isoformat()}.")
    else:
        lines = ["- [ ] **Data pull due.** No pull logged yet in `docs/data-pulls.md`."]
    block = "\n".join(lines)
    text = open(TODO).read()
    if start not in text:
        print("docs/TODO.md has no pulls markers; not updated", file=sys.stderr)
        return block
    pre, rest = text.split(start, 1)
    _, post = rest.split(end, 1)
    with open(TODO, "w") as f:
        f.write(pre + start + "\n" + block + "\n" + end + post)
    return block


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=None, help="last pass date (default: baseline's date)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--update-baseline", action="store_true",
                    help="record the current Horizons headers as the new baseline")
    ap.add_argument("--no-horizons", action="store_true", help="skip network checks")
    ap.add_argument("--log", metavar="SUMMARY", help="record a completed pull in docs/data-pulls.md")
    ap.add_argument("--pr", default="", help="PR number for --log")
    ap.add_argument("--only", metavar="KEYS",
                    help="comma-separated flight keys: check only these craft (audits), against the baseline "
                         "and against the Horizons source each one's flight file holds")
    ap.add_argument("--todo", action="store_true",
                    help="only refresh the data-pull block in docs/TODO.md (no network)")
    args = ap.parse_args()

    today = dt.date.today()
    only = [k.strip() for k in args.only.split(",") if k.strip()] if args.only else None
    if only and args.log:
        ap.error("--log records a catalog-wide pull; a --only check is per craft and isn't logged")
    if args.todo and not (args.log or args.update_baseline):
        print(update_todo(today))
        return 0
    baseline = json.load(open(BASELINE)) if os.path.exists(BASELINE) else {"date": None, "targets": {}}
    logged = pull_dates()
    since = (dt.date.fromisoformat(args.since) if args.since
             else max(logged) if logged
             else dt.date.fromisoformat(baseline.get("date") or "2026-11-17"))
    ids = {k: v for k, v in json.load(open(IDS)).items() if isinstance(v, dict) and k != "smallBodies"}
    flights = load_flights()
    if only:
        unknown = [k for k in only if k not in ids]
        if unknown:
            ap.error(f"not in tools/horizons_ids.json: {', '.join(unknown)}")
        ids = {k: ids[k] for k in only}
        flights = {k: v for k, v in flights.items() if k in only}

    lines = [f"# Refresh check, {today.isoformat()}" + (f" (only {', '.join(only)})" if only else ""), "",
             f"Changes since the last pass ({since.isoformat()}). Read-only; nothing was edited.", ""]

    current = {}
    if not args.no_horizons:
        changed, same, failed = [], [], []
        for key, v in ids.items():
            if not v.get("id"):
                continue
            try:
                h = horizons_header(v["id"])
            except Exception as e:  # noqa: BLE001
                failed.append((key, str(e)))
                continue
            current[key] = h
            old = baseline["targets"].get(key)
            if old is None:
                changed.append((key, v["id"], "no baseline yet", h))
                continue
            diffs = []
            if h["revised"] != old.get("revised"):
                diffs.append(f"revised {old.get('revised')} → {h['revised']}")
            if h["dataFit"] != old.get("dataFit"):
                diffs.append(f"data fit through {old.get('dataFit')} → {h['dataFit']}")
            if [k["name"] for k in h["kernels"]] != [k["name"] for k in old.get("kernels", [])]:
                diffs.append("trajectory kernels changed")
            (changed if diffs else same).append((key, v["id"], "; ".join(diffs), h))
            time.sleep(0.5)

        lines += ["## 1. Horizons trajectories", ""]
        if changed:
            lines += ["Changed since the baseline. Re-fit these:", "",
                      "| Flight | ID | Change | Revised | Data fit through | Latest kernel (stop) |",
                      "|---|---|---|---|---|---|"]
            for key, tid, why, h in changed:
                k = h["kernels"][-1] if h["kernels"] else {}
                lines.append(f"| {key} | {tid} | {why} | {h['revised'] or ''} | {h['dataFit'] or ''} | "
                             f"{k.get('name', '')} ({k.get('stop', '')}) |")
            lines.append("")
        lines.append(f"Unchanged: {', '.join(k for k, *_ in same) or 'none'}.")
        lines.append("")
        if failed:
            lines += ["Fetch failed: " + ", ".join(f"{k} ({e})" for k, e in failed), ""]
        missing = [k for k, v in ids.items() if not v.get("id")]
        if missing:
            lines += ["No Horizons ID yet:", ""]
            for key in missing:
                name = flights.get(key, {}).get("name", key).split(" (")[0]
                try:
                    hits = name_search(name)
                except Exception as e:  # noqa: BLE001
                    hits = []
                    lines.append(f"- {key}: search failed ({e})")
                    continue
                lines.append(f"- {key} (searched '{name}'): " +
                             (", ".join(f"{i} {n}" for i, n in hits[:5]) if hits else "no spacecraft match"))
            lines.append("")
        if only:
            lines += ["Against the Horizons source each flight file holds:", "",
                      "| Flight | Horizons now: revised, fit through | Held: revised, fit through (fetched) | File | New data? |",
                      "|---|---|---|---|---|"]
            for key in only:
                h, held = current.get(key), held_horizons(key)
                if h is None:
                    lines.append(f"| {key} | fetch failed | | | |")
                    continue
                now_s = f"{h['revised'] or '?'}, {h['dataFit'] or '-'}"
                if held is None:
                    lines.append(f"| {key} | {now_s} | no schema-2 Horizons source in its file | | yes (none held) |")
                    continue
                newer = (h["revised"] or "") > (held["revised"] or "") or (h["dataFit"] or "") > (held["dataFit"] or "")
                lines.append(f"| {key} | {now_s} | {held['revised'] or '?'}, {held['dataFit'] or '-'} ({held['fetched']}) | "
                             f"{held['file']} | {'**yes: newer than held**' if newer else 'no'} |")
            lines.append("")
        unlisted = [k for k in flights if k not in ids]
        if unlisted:
            lines += [f"Flights not in horizons_ids.json (never checked): {', '.join(unlisted)}", ""]

    lines += ["## 2. Dated notes to revisit", "",
              "Dates in a modelNote/statusNote that have passed since the last pass, or that are marked as planned/estimated.", "",
              "| Flight | Date | State | Tentative | Context |", "|---|---|---|---|---|"]
    for key, d, state, tent, ctx in sorted(dated_notes(flights, since, today), key=lambda r: r[1]):
        lines.append(f"| {key} | {d} | {state} | {'yes' if tent else ''} | …{ctx.replace('|', '/')}… |")
    lines.append("")

    lines += ["## 3. Ongoing timeline entries", "",
              "Confirm each is still true; set an end date if not.", "",
              "| Flight | Body | Kind | Since | Label |", "|---|---|---|---|---|"]
    for row in ongoing_entries(flights):
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    lines.append("")

    report = "\n".join(lines)
    if args.out:
        with open(args.out, "w") as f:
            f.write(report)
    else:
        print(report)

    if args.update_baseline and current:
        baseline = {"_comment": "Horizons object headers at the last refresh pass. Written by tools/refresh_check.py --update-baseline; compared on the next run.",
                    "date": baseline.get("date") if only else today.isoformat(),
                    "targets": {**baseline.get("targets", {}), **current}}
        with open(BASELINE, "w") as f:
            json.dump(baseline, f, indent=1)
            f.write("\n")
        print(f"baseline updated ({len(current)} targets)", file=sys.stderr)

    if args.log:
        log_pull(today, args.log, args.pr)
        print(f"logged pull {today.isoformat()} in docs/data-pulls.md", file=sys.stderr)
    if args.log or args.todo:
        update_todo(today)


if __name__ == "__main__":
    sys.exit(main())
