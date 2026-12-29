#!/usr/bin/env python3
"""Join v2's start-up code into two files, for the published copy of the site.

v2/src/main.js needs about 58 modules before anything runs. Unjoined, a phone
asks for each one. tools/build_site.py calls join() on its output folder:

    engine/bundle.js   the engine modules the app needs at the start
    v2/src/main.js     the rest of them, with main.js itself at the end

How it works: each module becomes a function that returns its exports, kept in
one table (window.__mod) under the module's path. An import becomes a look-up
in that table. Modules that import each other in a circle need each other's
functions before they have run: each hands over its functions first, then all
run in order, then each hands over the rest (ring_code).

- Views loaded on demand (system.js, helio.js, sphere.js) stay their own files
  and read the same table, so there is one engine and one state.
- The other modules' files become short stand-ins that export from the table:
  a check, or anything else, that imports one gets the running copy.
- Code this can't read (a default export, an exported `let`) stops the build.

No Node: the source is read with patterns, so an import or export statement has
to begin its line, lists hold names only, and each exported constant has its
own `export const`. tools/check_bundle.py compares the result with the source.
"""
import os
import re

import v2_preloads

MAIN = "v2/src/main.js"
ENGINE = "engine/bundle.js"
TABLE = "window.__mod"
NAME = r"[A-Za-z_$][\w$]*"
IMPORT = re.compile(r"""^import\s+(?:(?:\*\s*as\s+(?P<ns>[\w$]+)|\{(?P<list>[^}]*)\})\s*from\s*)?['"](?P<src>[^'"]+)['"][ \t]*;?""", re.M)
STAR = re.compile(r"""^export\s*\*\s*from\s*['"]([^'"]+)['"][ \t]*;?""", re.M)
LIST = re.compile(r"""^export\s*\{([^}]*)\}(?:\s*from\s*['"]([^'"]+)['"])?[ \t]*;?""", re.M)
DECL = re.compile(rf"^export\s+(?=(?:async\s+)?(?:function\b\s*\*?|const\b|class\b)\s*({NAME}))", re.M)
FUNCTION = re.compile(rf"^(?:export\s+)?(?:async\s+)?function\b\s*\*?\s*({NAME})", re.M)
LAZY = re.compile(r"""\bimport\(\s*(['"])(\.[^'"]+)\1""")
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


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
        s = s.replace("import.meta.url", f"new URL('{relative(self.path, folder)}', import.meta.url).href")
        return LAZY.sub(lambda m: f"import({m[1]}{relative(self.resolve(m[2]), folder)}{m[1]}", s)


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
    """Rewrites the copied site in `site` (sources not yet minified). Returns the paths it wrote."""
    mods, lazy, queue = {}, [], [MAIN]
    while queue:
        p = queue.pop(0)
        if p in mods:
            continue
        m = mods[p] = Module(site, p)
        found = [m.resolve(s) for _, s in LAZY.findall(COMMENT.sub("", m.src))]
        lazy += [q for q in found if q not in lazy]
        queue += m.needs + found
    order = groups(mods, MAIN)
    start = {p for ring in order for p in ring}
    if order[-1] != [MAIN]:
        raise BundleError(f"{MAIN} is imported by another module")

    out = {ENGINE: f"{TABLE} = {{}};\n", MAIN: f"import '{relative(ENGINE, os.path.dirname(MAIN))}';\n"}
    for ring in order[:-1]:
        inside = {p.startswith("engine/") for p in ring}
        if len(inside) > 1:
            raise BundleError(f"the engine and the app import each other: {', '.join(ring)}")
        home = ENGINE if inside == {True} else MAIN
        if home == ENGINE and any(not q.startswith("engine/") for p in ring for q in mods[p].needs):
            raise BundleError(f"the engine imports from the app: {', '.join(ring)}")
        out[home] += ring_code(mods, ring, home) if len(ring) > 1 else module_code(mods, ring[0], home)
    # main.js itself: top level, since it awaits there.
    out[MAIN] += lookups(mods, MAIN) + mods[MAIN].body(MAIN)

    for p in start - {MAIN}:
        have = sorted(exported(mods, p))
        out[p] = f"export const {{ {', '.join(have)} }} = {TABLE}['{p}'];\n" if have else "export {};\n"
    for p in lazy:
        m = mods[p]
        other = [q for q in m.needs if q not in start]
        if other or m.stars:
            raise BundleError(f"{p}, loaded on demand, needs modules that aren't loaded at the start: {', '.join(other or m.stars)}")
        out[p] = lookups(mods, p) + IMPORT.sub("", m.src)

    for p, text in out.items():
        with open(os.path.join(site, p), "w", encoding="utf-8") as f:
            f.write(text)

    # The page preloads the two files instead of every module.
    html = os.path.join(site, "v2", "index.html")
    with open(html, encoding="utf-8") as f:
        text = f.read()
    a, b = text.index(v2_preloads.START), text.index(v2_preloads.END)
    keep = [line for line in text[a:b].splitlines(True) if "modulepreload" not in line]
    keep += [f'<link rel="modulepreload" href="{os.path.relpath(p, "v2")}">\n' for p in (MAIN, ENGINE)]
    with open(html, "w", encoding="utf-8") as f:
        f.write(text[:a] + "".join(keep) + text[b:])
    return start, list(out)
