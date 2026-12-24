#!/usr/bin/env python3
"""Checks v2/data/ against the size budgets in docs/v2-port-plan.md section
1.2 (gzip -9 sizes):

    manifest + index      <= 30 KB
    any path file         <= 40 KB
    any info file         <= 10 KB
    any sys legs file     <= 80 KB
    any orbit-year file   <= 40 KB
    any planet chunk      <= 25 KB (PL1, one decade; lazy)
    any moon chunk        <= 110 KB (PL1c, one system and decade; lazy,
                                    loaded by that system's view; provisional)

Reads v2/data/manifest.json, follows it to the index and every file the index
names, and prints one row per category (file count, total and largest gzip
size, limit) plus each breach. In Phase 1 a breach is a warning (exit 0);
--strict makes it fail (exit 1), as the check will from Phase 2 onwards.
A file the index names but that is missing is always an error.

    tools/.venv/bin/python tools/check_v2_budget.py
    tools/.venv/bin/python tools/check_v2_budget.py --strict
"""

import argparse
import gzip
import json
import os
import sys

import v2_preloads

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(REPO_ROOT, "v2", "data")

KB = 1024
# category -> (limit in gzip KB, applies to the "total" or to "each" file)
BUDGETS = {
    "manifest+index": (30, "total"),
    "startup": (6, "total"),
    "path": (40, "each"),
    "info": (10, "each"),
    "sys legs": (80, "each"),
    "orbit-year": (40, "each"),
    "sub-craft orbits": (40, "each"),
    "orbit lists": (5, "each"),
    "dwarf planets": (15, "each"),
    # PL1 planet fixes, one chunk per decade, fetched lazily around the
    # view's date (boot: one or two; check_v2_ui.py checks that).
    "planet chunk": (25, "each"),
    # PL1c moon fixes, one chunk per system and decade, fetched by the
    # system view (provisional limit, pending the moon bound decision).
    "moon chunk": (110, "each"),
}
ORDER = ["manifest+index", "startup", "planet chunk", "planet meta", "moon chunk", "moon meta", "path", "info", "sys legs", "sub-craft orbits", "orbit lists", "orbit-year", "dwarf planets", "helio", "bodies", "credits"]


def read(rel):
    with open(os.path.join(DATA_DIR, rel), "rb") as f:
        return f.read()


def gz_len(data):
    return len(gzip.compress(data, compresslevel=9, mtime=0))


def referenced_files(index_rel, index):
    """-> {category: [relative paths]} for everything the index names."""
    cats = {c: [] for c in ORDER}
    cats["manifest+index"] = ["manifest.json", index_rel]
    cats["startup"] = [json.loads(read("manifest.json"))["startup"]]
    for c in ("helio", "bodies", "credits"):
        cats[c].append(index[c])
    if index.get("planets"):  # PL1 planet fixes (optional), lazy chunks + provenance
        cats["planet meta"].append(index["planets"]["meta"])
        cats["planet chunk"].extend(c["file"] for c in index["planets"]["chunks"])
    if index.get("moons"):  # PL1c moon fixes (optional), lazy per system + provenance
        cats["moon meta"].append(index["moons"]["meta"])
        for table in index["moons"]["chunks"].values():
            cats["moon chunk"].extend(c["file"] for c in table)
    if index.get("dwarfs"):
        cats["dwarf planets"].append(index["dwarfs"])
    for rel in index.get("orbitFiles", {}).values():   # one list per system, fetched by its view
        cats["orbit lists"].append(rel)
        for years in json.loads(read(rel)).values():
            cats["orbit-year"].extend(years.values())
    for key in index["order"]:
        files = index["flights"][key]["files"]
        if "path" in files:
            cats["path"].append(files["path"])
        cats["info"].append(files["info"])
        for prim in files.get("sys", {}).values():
            if "legs" in prim:
                cats["sys legs"].append(prim["legs"])
            if "subcraftFile" in prim:
                cats["sub-craft orbits"].append(prim["subcraftFile"])
    return cats


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--strict", action="store_true", help="exit 1 on any budget breach")
    args = ap.parse_args()

    manifest = json.loads(read("manifest.json"))
    index_rel = manifest["index"]
    index = json.loads(read(index_rel))
    cats = referenced_files(index_rel, index)

    missing, breaches = [], []
    print(f"{'category':<16}{'files':>6}{'total KB':>10}{'max KB':>9}{'limit KB':>10}  status")
    for cat in ORDER:
        sizes = []
        for rel in cats[cat]:
            try:
                sizes.append((rel, gz_len(read(rel))))
            except FileNotFoundError:
                missing.append(rel)
        total = sum(s for _, s in sizes)
        biggest = max((s for _, s in sizes), default=0)
        limit, mode = BUDGETS.get(cat, (None, None))
        status = "-"
        if limit is not None:
            if mode == "total":
                over = [(cat, total)] if total > limit * KB else []
            else:
                over = [(rel, s) for rel, s in sizes if s > limit * KB]
            breaches += [(cat, rel, s, limit) for rel, s in over]
            status = f"OVER ({len(over)})" if over else "ok"
        lim = f"{limit}{' tot' if mode == 'total' else ''}" if limit else "-"
        print(f"{cat:<16}{len(sizes):>6}{total / KB:>10.1f}{biggest / KB:>9.1f}{lim:>10}  {status}")

    for rel in missing:
        print(f"ERROR: index names {rel}, which is missing")
    for cat, rel, s, limit in breaches:
        print(f"{'FAIL' if args.strict else 'WARN'}: {cat} {rel} is {s / KB:.1f} KB gzip > {limit} KB")
    if v2_preloads.stale():
        print("ERROR: v2/index.html's preload links are stale: run tools/v2_preloads.py")
        missing.append("preloads")
    if not breaches and not missing:
        print("all budgets met")
    return 1 if missing or (args.strict and breaches) else 0


if __name__ == "__main__":
    sys.exit(main())
