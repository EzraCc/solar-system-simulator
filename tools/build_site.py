#!/usr/bin/env python3
"""Build the deployed copy of the site: v2's code joined and without comments.

GitHub Pages used to serve `main` as it is, so every visitor downloaded the
source comments (about half the boot code, gzipped). This copies the tracked
files to an output folder and strips comments and whitespace from the JS and
CSS of the live app there (v2/ and engine/). The source in git stays
commented; no names are mangled, so stack traces still read. The modules v2
needs at the start are first joined into two files (tools/bundle_v2.py).

- v1 (index.html, src/, v1/) and data/ are copied byte for byte.
- Paths don't change, so links, the service worker and the v2 data hashes
  work the same; engine/bundle.js is the one new file.
- Tracked files only (git ls-files): local notes, staging/ and source
  archives can't be published by accident.

Run by .github/workflows/pages.yml on each push to main. No Node: rjsmin and
rcssmin are Python packages (tools/requirements-site.txt).

    tools/.venv/bin/python tools/build_site.py --out DIR
    tools/.venv/bin/python tools/check_v2_ui.py --root DIR     # then check it
"""
import argparse
import gzip
import os
import shutil
import subprocess
import sys

import rcssmin
import rjsmin

import bundle_v2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINIFY_DIRS = ("v2/", "engine/")
MINIFIERS = {".js": rjsmin.jsmin, ".css": rcssmin.cssmin}


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, help="output folder: must be new or empty")
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    if os.path.isdir(out) and os.listdir(out):
        sys.exit(f"{out} is not empty: give a new folder")

    for rel in tracked():
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), dst)
    try:
        start, written = bundle_v2.join(out)
    except bundle_v2.BundleError as e:
        sys.exit(f"tools/bundle_v2.py: {e}")

    n = 0
    size = {}  # path -> KB gzipped
    for rel in sorted({*tracked(), *written}):
        path = os.path.join(out, rel)
        minify = MINIFIERS.get(os.path.splitext(rel)[1]) if rel.startswith(MINIFY_DIRS) else None
        if not minify:
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        small = minify(text)
        if text.strip() and not small.strip():
            sys.exit(f"{rel}: nothing left after minifying")
        with open(path, "w", encoding="utf-8") as f:
            f.write(small + "\n")
        n += 1
        size[rel] = len(gzip.compress(small.encode(), 9)) / 1024
    two = [bundle_v2.ENGINE, bundle_v2.MAIN]
    print(f"{n} files minified; {len(start)} start-up modules joined into "
          + " and ".join(f"{p} ({size[p]:.0f} KB gzipped)" for p in two) + f"; site in {out}")


if __name__ == "__main__":
    main()
