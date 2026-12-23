#!/usr/bin/env python3
"""Fetch the public trajectory files a Horizons record is built from.

Horizons merges files made by each mission's navigation team. Where those
files are public, data/horizons-check/<craft>/files.json lists the ones the
record's header names, with address, size and SHA-256. The files themselves
stay out of git (sources/naif/<craft>/).

    tools/.venv/bin/python tools/fetch_trajectory_files.py stereo_a            # fetch what's missing, verify all
    tools/.venv/bin/python tools/fetch_trajectory_files.py stereo_a --verify   # verify only, no network
    tools/.venv/bin/python tools/fetch_trajectory_files.py stereo_a --record   # also write checksums of new entries

A file whose checksum differs from the recorded one is reported and never
replaces the held copy: the publisher changed it, which is itself a finding.
One request at a time.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import source_store  # noqa: E402

CHECKS = os.path.join(ROOT, "data", "horizons-check")
NAIF = os.path.join(source_store.SOURCES, "naif")
SHARED = os.path.join(NAIF, "generic")      # files every craft's check needs (planet positions)


def manifest_path(craft):
    return os.path.join(CHECKS, craft, "files.json")


def local_path(craft, entry):
    return os.path.join(SHARED if entry.get("shared") else os.path.join(NAIF, craft), entry["file"])


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("craft")
    ap.add_argument("--verify", action="store_true", help="check the held files, fetch nothing")
    ap.add_argument("--record", action="store_true", help="write size, checksum and date of files that have none yet")
    a = ap.parse_args()
    with open(manifest_path(a.craft)) as f:
        man = json.load(f)
    bad = 0
    for e in man["files"]:
        if not e.get("url"):
            print(f"none  {e['name']}: {e.get('note', 'no public file')}")
            continue
        path = local_path(a.craft, e)
        if not os.path.exists(path):
            if a.verify:
                print(f"MISS  {e['file']}")
                bad += 1
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".part"
            req = urllib.request.Request(e["url"], headers={"User-Agent": "python-urllib"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                while block := r.read(1 << 20):
                    f.write(block)
            if e.get("sha256") and sha256(tmp) != e["sha256"]:
                os.replace(tmp, path + ".changed")
                print(f"DIFF  {e['file']}: the server's file isn't the recorded one; kept as {path}.changed")
                bad += 1
                continue
            os.replace(tmp, path)
            print(f"got   {e['file']}", flush=True)
            time.sleep(1)
        got = sha256(path)
        if not e.get("sha256"):
            if a.record:
                e.update(bytes=os.path.getsize(path), sha256=got,
                         accessed=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"))
            else:
                print(f"new   {e['file']}: no checksum recorded (use --record)")
        elif got != e["sha256"]:
            print(f"DIFF  {e['file']}: held copy differs from the recorded checksum")
            bad += 1
    if a.record:
        with open(manifest_path(a.craft), "w") as f:
            json.dump(man, f, indent=1, ensure_ascii=False)
            f.write("\n")
    print(f"{len([e for e in man['files'] if e.get('url')]) - bad} files good, {bad} bad")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
