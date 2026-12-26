#!/usr/bin/env python3
"""A mission's audited text: check it, and put it into the flight file. Replaces the script each audit used to copy.

    audit_text.py check text.json --sources sources.json [more.json]
    audit_text.py apply text.json --sources sources.json --flight placed.json --out flight.json [--old data/flights/X.json] [--record docs/audits/X.md]

text.json holds the flight file's own text fields (docs/flight-audit-checklist.md sections 1, 2, 5, and 6); its source ids
are those of sources.json ({"sources": [...]} or a list). `apply` lays them over the placed flight file (the path tool's
output, whose own trajectory sources are kept), moves the fields it replaces to `history`, and drops the retired
`significance` and `statusNote`. In text.json the id "TRACK" stands for the placed file's trajectory source.
"""
import argparse
import datetime as dt
import difflib
import json
import re
import sys

NEEDS = ("name", "summary", "goals", "route", "routeSource", "findings", "chapters", "story", "launch", "craft", "agencies", "statusDetail", "timeline")
RETIRED = ("significance", "statusNote")
PATH_FIELDS = ("legs", "fixes", "fixColumns", "frame", "calculated", "physical", "schemaVersion", "sources", "history", "key", "assets")
SOURCE_NEEDS = ("id", "type", "title", "url", "accessed", "tier", "note", "read")
TIERS = ("navigation", "primary", "secondary")
CHAPTERS = ("flyby", "orbit", "landing", "impact", "release", "entry", "lagrange", "observation", "assist")
SOURCE_KEYS = re.compile(r"[sS]ource$")


def load_sources(paths):
    out = []
    for p in paths:
        with open(p) as f:
            d = json.load(f)
        out += d["sources"] if isinstance(d, dict) else d
    return out


def cited(node, path=""):
    """Every (where, id) that cites a source."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "lastContactSource":                # prose, from before sources had ids
                continue
            if SOURCE_KEYS.search(k):
                for s in v if isinstance(v, list) else [v]:
                    if isinstance(s, str):
                        yield f"{path}.{k}", s
            else:
                yield from cited(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from cited(v, f"{path}[{i}]")


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", re.sub(r"^#+ .*$", "", text, flags=re.M)) if len(s.strip()) > 30]


def check(text, sources):
    """[(must or could, what)]"""
    bad = []
    must, could = (lambda s: bad.append(("must", s))), (lambda s: bad.append(("could", s)))
    for k in NEEDS:
        if not text.get(k):
            must(f"{k} is missing")
    for k in RETIRED:
        if k in text:
            must(f"{k} is retired")
    for k in PATH_FIELDS:
        if k in text:
            must(f"{k} belongs to the path, not the text")
    ids = [s.get("id") for s in sources]
    for i in {i for i in ids if ids.count(i) > 1}:
        must(f"source id {i} is used twice")
    for s in sources:
        if s.get("type") in ("spice", "horizons") and "title" not in s:      # the path tool's own record of the trajectory
            continue
        lack = [k for k in SOURCE_NEEDS if k not in s]
        if lack:
            must(f"source {s.get('id')}: no {', '.join(lack)}")
        if s.get("tier") not in TIERS:
            must(f"source {s.get('id')}: tier is one of {', '.join(TIERS)}")
        if "wikipedia.org" in str(s.get("url")):
            must(f"source {s['id']}: Wikipedia isn't a source")
        if s.get("read") is False:
            could(f"source {s['id']} wasn't read")
        if str(s.get("doi", "")).startswith("http"):
            must(f"source {s['id']}: the DOI is given without https://doi.org/")
    used = list(cited(text))
    for where, i in used:
        if i != "TRACK" and i not in ids:
            must(f"{where.lstrip('.')} cites {i}, which isn't in the sources")
    for i in set(ids) - {u for _, u in used}:
        could(f"source {i} is cited nowhere")
    for name in ("findings", "surprises", "milestones", "timeline", "chapters", "craft", "agencies"):
        for n, item in enumerate(text.get(name) or []):
            if not item.get("source"):
                must(f"{name}[{n}] has no source")
    for name in ("findings", "surprises", "milestones"):
        for n, item in enumerate(text.get(name) or []):
            if not re.match(r"\d{4}(-\d\d(-\d\d)?)?$", str(item.get("date", ""))):
                must(f"{name}[{n}] has no date")
    story = text.get("story") or ""
    heads = [re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-") for h in re.findall(r"^## (.+)$", story, flags=re.M)]
    for n, c in enumerate(text.get("chapters") or []):
        if c.get("kind") not in CHAPTERS:
            could(f"chapters[{n}] kind {c.get('kind')} isn't one of {', '.join(CHAPTERS)}")
        if c.get("story") and c["story"] not in heads:
            must(f"chapters[{n}] points at the story heading {c['story']}, which isn't there ({', '.join(heads)})")
        for f in c.get("findings") or []:
            if not (isinstance(f, int) and 0 <= f < len(text.get("findings") or [])):
                must(f"chapters[{n}] points at finding {f}, which isn't there")
    for n, t in enumerate(text.get("timeline") or []):
        if "distanceKm" in t and not t.get("distanceFrom"):
            must(f"timeline[{n}]: distance from the center or the surface?")
    # each fact in one field only: sentences that say nearly the same in two fields
    parts = {k: text[k] for k in ("summary", "goals", "route") if isinstance(text.get(k), str)}
    for name in ("findings", "surprises", "milestones"):
        parts.update({f"{name}[{n}]": x.get("text", "") for n, x in enumerate(text.get(name) or [])})
    rows = [(k, s) for k, v in parts.items() for s in sentences(v)]
    for i, (k, s) in enumerate(rows):
        for q, u in rows[i + 1:]:
            if q != k and difflib.SequenceMatcher(None, s.lower(), u.lower()).ratio() > 0.7:
                could(f"{k} and {q} say nearly the same: \"{s[:70]}\"")
    for s in sentences(story):
        for k, u in rows:
            if difflib.SequenceMatcher(None, s.lower(), u.lower()).ratio() > 0.85:
                could(f"the story repeats {k}: \"{s[:70]}\"")
    return bad


def apply(text, sources, flight, old, record, today):
    track = [s["id"] for s in flight.get("sources", []) if s.get("type") in ("spice", "horizons")]
    if any(i == "TRACK" for _, i in cited(text)):
        if not track:
            raise SystemExit("the text cites TRACK, and the flight file has no trajectory source")
        text = json.loads(json.dumps(text).replace('"TRACK"', json.dumps(track[0])))
    old = old or flight
    replaced = {k: old[k] for k in [*RETIRED, *text] if k in old and old[k] != text.get(k)}
    out = {k: v for k, v in flight.items() if k not in RETIRED}
    out.update(text)
    have = {s["id"] for s in out.get("sources", [])}
    out["sources"] = out.get("sources", []) + [s for s in sources if s["id"] not in have]
    if replaced:
        out["history"] = {**flight.get("history", {}), f"replaced-{today}": replaced}
    if record:
        out["auditRecord"] = record
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("check", "apply"))
    ap.add_argument("text")
    ap.add_argument("--sources", nargs="+", required=True)
    ap.add_argument("--flight")
    ap.add_argument("--old")
    ap.add_argument("--record")
    ap.add_argument("--out")
    a = ap.parse_args()
    with open(a.text) as f:
        text = json.load(f)
    sources = load_sources(a.sources)
    bad = check(text, sources)
    for level, what in sorted(bad, key=lambda b: b[0] != "must"):
        print(f"{level}: {what}")
    musts = sum(b[0] == "must" for b in bad)
    print(f"{musts} must, {len(bad) - musts} could")
    if a.what == "check" or musts:
        sys.exit(1 if musts else 0)
    if not a.flight or not a.out:
        ap.error("apply needs --flight and --out")
    with open(a.flight) as f:
        flight = json.load(f)
    old = None
    if a.old:
        with open(a.old) as f:
            old = json.load(f)
    import horizons_fit
    horizons_fit.write_json(a.out, apply(text, sources, flight, old, a.record, dt.date.today().isoformat()))
    print(a.out)


if __name__ == "__main__":
    main()
