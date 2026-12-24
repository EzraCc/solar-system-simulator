#!/usr/bin/env python3
"""The preload links in v2/index.html: every module v2/src/main.js needs at
start, the manifest, the startup file, and the index. Without them the browser learns of each
module only when the one importing it has arrived, several round trips deep.

Modules imported on demand (`import(...)`, the 3D spheres) are left out. The
block between the two markers is written by this tool; tools/build_v2_data.py
runs it, since the index's name changes with the data. Run it by hand after
adding or removing a module; tools/check_v2_budget.py fails when it is stale.

    tools/.venv/bin/python tools/v2_preloads.py            # rewrite the block
    tools/.venv/bin/python tools/v2_preloads.py --check    # exit 1 if stale
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V2 = os.path.join(ROOT, "v2")
HTML = os.path.join(V2, "index.html")
START, END = "<!-- preloads: tools/v2_preloads.py -->\n", "<!-- /preloads -->\n"
IMPORT = re.compile(r"""^\s*(?:import|export)\b[^'";]*?\bfrom\s*['"]([^'"]+)['"]|^\s*import\s*['"]([^'"]+)['"]""", re.M)


def modules():
    """main.js and everything it imports statically, nearest first."""
    out, queue = [], [os.path.join(V2, "src", "main.js")]
    while queue:
        path = queue.pop(0)
        if path in out:
            continue
        out.append(path)
        with open(path, encoding="utf-8") as f:
            src = f.read()
        queue += [os.path.normpath(os.path.join(os.path.dirname(path), a or b)) for a, b in IMPORT.findall(src)]
    return out


def block():
    with open(os.path.join(V2, "data", "manifest.json")) as f:
        man = json.load(f)
    rel = lambda p: os.path.relpath(p, V2).replace(os.sep, "/")
    lines = [f'<link rel="preload" as="fetch" crossorigin href="data/{f}">' for f in ("manifest.json", man.get("startup"), man["index"]) if f]
    lines += [f'<link rel="modulepreload" href="{rel(p)}">' for p in modules()]
    return "\n".join(lines) + "\n"


def stale():
    with open(HTML, encoding="utf-8") as f:
        html = f.read()
    return html[html.index(START) + len(START):html.index(END)] != block()


def write():
    with open(HTML, encoding="utf-8") as f:
        html = f.read()
    new = html[:html.index(START) + len(START)] + block() + html[html.index(END):]
    if new != html:
        with open(HTML, "w", encoding="utf-8") as f:
            f.write(new)


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit("v2/index.html: preload links are stale; run tools/v2_preloads.py" if stale() else 0)
    write()
