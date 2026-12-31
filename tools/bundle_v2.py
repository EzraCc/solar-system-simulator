#!/usr/bin/env python3
"""Join v2's start-up code into one file, for the published copy of the site.

v2/src/main.js needs about 58 modules before anything runs. Unjoined, a phone
asks for each one, and can end up with old copies of some beside new ones: then
an import finds nothing and the page is dead (2026-12-29, an iPhone, after #171
moved code between files). tools/build_site.py calls join() on its output
folder, which leaves one v2/src/main.js with all of them, asked for by a
versioned address (?v=, a hash of the code), as are the styles and the views
loaded on demand. The page carries the same version: code that finds itself on
an older page fetches the page again, once.

How it works: each module becomes a function that returns its exports, kept in
one table (globalThis.__mod) under the module's path. An import becomes a look-up
in that table. Modules that import each other in a circle need each other's
functions before they have run: each hands over its functions first, then all
run in order, then each hands over the rest (ring_code).

- Views loaded on demand (system.js, helio.js, sphere.js) stay their own files
  and read the same table, so there is one engine and one state.
- The worker that solves paths (pathworker.js) is started from main.js itself:
  one download, one version. What it needs comes first; the page's own modules
  run only where there is a page, the worker's code only where there is none.
- The other modules' files become short stand-ins that export from the table:
  a check, or anything else, that imports one gets the running copy.
- Code this can't read (a default export, an exported `let`) stops the build.

No Node: the source is read with patterns, so an import or export statement has
to begin its line, lists hold names only, and each exported constant has its
own `export const`. tools/check_bundle.py compares the result with the source.
"""
import hashlib
import os
import re

import v2_preloads

MAIN = "v2/src/main.js"
WORKER = "v2/src/data/pathworker.js"
CSS = "v2/src/ui/style.css"
BUILD = "@BUILD@"  # stands for the version until it is known
TABLE = "globalThis.__mod"
NAME = r"[A-Za-z_$][\w$]*"
IMPORT = re.compile(r"""^import\s+(?:(?:\*\s*as\s+(?P<ns>[\w$]+)|\{(?P<list>[^}]*)\})\s*from\s*)?['"](?P<src>[^'"]+)['"][ \t]*;?""", re.M)
STAR = re.compile(r"""^export\s*\*\s*from\s*['"]([^'"]+)['"][ \t]*;?""", re.M)
LIST = re.compile(r"""^export\s*\{([^}]*)\}(?:\s*from\s*['"]([^'"]+)['"])?[ \t]*;?""", re.M)
DECL = re.compile(rf"^export\s+(?=(?:async\s+)?(?:function\b\s*\*?|const\b|class\b)\s*({NAME}))", re.M)
FUNCTION = re.compile(rf"^(?:export\s+)?(?:async\s+)?function\b\s*\*?\s*({NAME})", re.M)
WORKER_URL = re.compile(r"""\bnew Worker\(new URL\(('|")(\.[^'"]+)\1, import\.meta\.url\)""")
LAZY = re.compile(r"""\bimport\(\s*(['"])(\.[^'"]+)\1""")
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


# Runs before anything else: an older page (kept by the browser) with this code.
# Fetch the page past the cache and start over; once, so it can't go round.
START_OVER = f"""{{
  let again = false;
  try {{ again = sessionStorage.getItem('v2.build') !== '{BUILD}'; sessionStorage.setItem('v2.build', '{BUILD}'); }} catch (e) {{ /* private mode */ }}
  if (again && await fetch(location.href, {{ cache: 'reload' }}).then((r) => r.ok, () => false)) {{
    location.reload();
    await new Promise(() => {{}});
  }}
}}
"""
PAGE_CHECK = f"if (document.documentElement.dataset.build !== '{BUILD}') {START_OVER}"


class BundleError(Exception):
    pass


def names(text):
    """'a, b as c' -> [('a', 'a'), ('b', 'c')]"""
    out = []
    for part in COMMENT.sub("", text).split(","):
        if part.strip():
            m = re.fullmatch(rf"({NAME})(?:\s+as\s+({NAME}))?", part.strip())
            if not m or "default" in m.groups():
                raise BundleError(f"can't read the import or export {part.strip()!r}")
            out.append((m[1], m[2] or m[1]))
    return out


def relative(path, folder):
    rel = os.path.relpath(path, folder).replace(os.sep, "/")
    return rel if rel.startswith(".") else "./" + rel


class Module:
    def __init__(self, root, path):
        self.path = path
        with open(os.path.join(root, path), encoding="utf-8") as f:
            self.src = f.read()
        self.imports = []  # (path, namespace name or None, [(theirs, ours)]), in order
        for m in IMPORT.finditer(self.src):
            self.imports.append((self.resolve(m["src"]), m["ns"], names(m["list"] or "")))
        self.stars = [self.resolve(s) for s in STAR.findall(self.src)]
        self.exports = {n: n for n in DECL.findall(self.src)}  # exported name -> own name
        for text, src in LIST.findall(self.src):
            if src:
                raise BundleError(f"{path}: `export {{...}} from` isn't supported")
            self.exports.update({theirs: ours for ours, theirs in names(text)})

    def resolve(self, spec):
        return os.path.normpath(os.path.join(os.path.dirname(self.path), spec)).replace(os.sep, "/")

    @property
    def needs(self):
        return [p for p, _, _ in self.imports] + self.stars

    def body(self, home):
        """The source without import and export statements, as run from the file `home`."""
        s = IMPORT.sub("", self.src)
        s = DECL.sub("", LIST.sub("", STAR.sub("", s)))
        left = re.search(r"^(?:export\b|import\b(?!\s*[(.])).*", s, re.M)
        if left:
            raise BundleError(f"{self.path}: can't read `{left[0][:80]}`")
        folder = os.path.dirname(home)
        # A worker is started from the joined file itself, which knows where it runs (join).
        s = WORKER_URL.sub(lambda m: f"new Worker(new URL('{relative(MAIN, os.path.dirname(self.path))}?v={BUILD}', import.meta.url)"
                           if self.resolve(m[2]) == WORKER else m[0], s)
        s = s.replace("import.meta.url", f"new URL('{relative(self.path, folder)}', import.meta.url).href")
        return LAZY.sub(lambda m: f"import({m[1]}{relative(self.resolve(m[2]), folder)}?v={BUILD}{m[1]}", s)


def groups(mods, start):
    """The modules `start` needs, itself last, in the order they must run. Each
    entry is a list: one module, or those of one import circle (Tarjan)."""
    index, low, stack, out = {}, {}, [], []

    def visit(p):
        index[p] = low[p] = len(index)
        stack.append(p)
        for q in mods[p].needs:
            if q not in index:
                visit(q)
                low[p] = min(low[p], low[q])
            elif q in stack:
                low[p] = min(low[p], index[q])
        if low[p] == index[p]:
            ring = stack[stack.index(p):]
            del stack[stack.index(p):]
            out.append(ring)
    visit(start)
    # Inside a circle: the order the browser would run them in (a module after what it imports).
    order, seen = [], set()

    def walk(p):
        if p not in seen:
            seen.add(p)
            for q in mods[p].needs:
                walk(q)
            order.append(p)
    walk(start)
    return [sorted(ring, key=order.index) for ring in out]


def exported(mods, path):
    out = set(mods[path].exports)
    for p in mods[path].stars:
        out |= exported(mods, p)
    return out


def lookups(mods, path, ring=()):
    """`const {a, b: c} = __mod['x'];` for what a module imports from outside its circle."""
    lines = []
    for src, ns, pairs in mods[path].imports:
        have = exported(mods, src)
        missing = [theirs for theirs, _ in pairs if theirs not in have]
        if missing:
            raise BundleError(f"{path} imports {', '.join(missing)}, which {src} doesn't export")
        if src in ring:
            if ns or any(theirs != ours for theirs, ours in pairs):
                raise BundleError(f"{path}: {src} imports it back, so its exports have to be imported by their own names")
        elif ns:
            lines.append(f"const {ns} = {TABLE}['{src}'];")
        elif pairs:
            lines.append(f"const {{ {', '.join(a if a == b else f'{a}: {b}' for a, b in pairs)} }} = {TABLE}['{src}'];")
    return "\n".join(lines) + "\n"


def fields(exports):
    return ", ".join(name if name == own else f"{name}: {own}" for name, own in exports.items())


def module_code(mods, path, home):
    m = mods[path]
    out = ", ".join([f"...{TABLE}['{s}']" for s in m.stars] + ([fields(m.exports)] if m.exports else []))
    return f"{TABLE}['{path}'] = (() => {{\n{lookups(mods, path)}{m.body(home)}\nreturn {{ {out} }};\n}})();\n"


def ring_code(mods, ring, home):
    """Modules that import each other. Their exports are variables around all of
    them; each module is a generator that stops once, before its own code runs,
    to hand over its functions. Private names stay inside their module."""
    owner, first, second, code = {}, [], [], []
    for i, p in enumerate(ring):
        m = mods[p]
        if m.stars:
            raise BundleError(f"{p}: `export *` among modules that import each other")
        for n in m.exports:
            if owner.setdefault(n, p) != p:
                raise BundleError(f"{n} is exported by both {p} and {owner[n]}, which import each other: rename one")
        own = set(FUNCTION.findall(m.src))
        early = {n: o for n, o in m.exports.items() if o in own}
        code.append(f"const m{i} = (function* () {{\n{lookups(mods, p, ring)}yield {{ {fields(early)} }};\n"
                    f"{m.body(home)}\nreturn {{ {fields(m.exports)} }};\n}})();")
        first.append(f"({{ {', '.join(early)} }} = m{i}.next().value);")
        second.append(f"({{ {', '.join(m.exports)} }} = {TABLE}['{p}'] = m{i}.next().value);")
    return "\n".join(["(() => {", f"let {', '.join(owner)};", *code, *first, *second, "})();\n"])


def join(site):
    """Rewrites the copied site in `site` (sources not yet minified). Returns the start-up modules and the version."""
    mods, lazy, queue = {}, [], [MAIN]
    while queue:
        p = queue.pop(0)
        if p in mods:
            continue
        m = mods[p] = Module(site, p)
        found = [m.resolve(s) for _, s in LAZY.findall(COMMENT.sub("", m.src))]
        lazy += [q for q in found if q not in lazy]
        queue += m.needs + found
    mods[WORKER] = Module(site, WORKER)
    order = groups(mods, MAIN)
    both = {p for ring in groups(mods, WORKER) for p in ring}
    start = {p for ring in order for p in ring}
    if order[-1] != [MAIN]:
        raise BundleError(f"{MAIN} is imported by another module")

    if not both - {WORKER} <= start:
        raise BundleError(f"{WORKER} needs modules the page doesn't: {', '.join(sorted(both - start - {WORKER}))}")

    page = "typeof document !== 'undefined'"
    code = lambda rings: "".join(ring_code(mods, r, MAIN) if len(r) > 1 else module_code(mods, r[0], MAIN) for r in rings)
    out = {MAIN: f"if ({page}) {{ {PAGE_CHECK}}}\n{TABLE} = {{}};\n"
           + code(r for r in order if r[0] in both)
           # main.js itself: in a block, not a function, since it awaits there.
           + f"if ({page}) {{\n" + code(r for r in order[:-1] if r[0] not in both) + lookups(mods, MAIN) + mods[MAIN].body(MAIN)
           + "\n} else {\n" + lookups(mods, WORKER) + mods[WORKER].body(MAIN) + "\n}\n",
           WORKER: "export {};\n"}

    for p in start - {MAIN}:
        have = sorted(exported(mods, p))
        # Without the table, code from before this one is asking: an old page.
        out[p] = f"if (!{TABLE}) {START_OVER}" + (f"export const {{ {', '.join(have)} }} = {TABLE}['{p}'];\n" if have else "export {};\n")
    for p in lazy:
        m = mods[p]
        other = [q for q in m.needs if q not in start]
        if other or m.stars:
            raise BundleError(f"{p}, loaded on demand, needs modules that aren't loaded at the start: {', '.join(other or m.stars)}")
        out[p] = lookups(mods, p) + IMPORT.sub("", m.src)

    # The page: one preload instead of one per module, and the version on it and its files.
    page = "v2/index.html"
    with open(os.path.join(site, page), encoding="utf-8") as f:
        text = f.read()
    a, b = text.index(v2_preloads.START), text.index(v2_preloads.END)
    keep = [line for line in text[a:b].splitlines(True) if "modulepreload" not in line]
    text = text[:a] + "".join(keep) + '<link rel="modulepreload" href="src/main.js">\n' + text[b:]
    for old, new, times in (("<html ", f'<html data-build="{BUILD}" ', 1), ('"src/main.js"', f'"src/main.js?v={BUILD}"', 2),
                            ('"src/ui/style.css"', f'"src/ui/style.css?v={BUILD}"', 2)):
        if text.count(old) != times:
            raise BundleError(f"{page}: expected {old} {times} time(s), found {text.count(old)}")
        text = text.replace(old, new)
    out[page] = text

    with open(os.path.join(site, CSS), encoding="utf-8") as f:
        version = hashlib.sha256("".join([f.read(), *(out[p] for p in sorted(out))]).encode()).hexdigest()[:10]
    for p, text in out.items():
        with open(os.path.join(site, p), "w", encoding="utf-8") as f:
            f.write(text.replace(BUILD, version))
    return start, version
