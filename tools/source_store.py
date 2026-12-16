"""Local archives of source material, kept out of git.

    sources/horizons/   raw JPL Horizons responses, one sub-folder per tool
    sources/pdfs/       PDFs we read and cite (reports, books, licences)

Both folders are git-ignored except their CITATIONS.md. They live in the
main checkout, so every git worktree shares one archive (no re-fetching
per worktree). Set SS_SOURCES_DIR to put them somewhere else.

Horizons policy (user, 2026-12-16): Horizons is not polled again for data
we already hold. Fetch only for active craft (new days since the last
pull) and new craft, and only add files; never rewrite archived ones.
After a fetch, run `tools/source_store.py --citations` to refresh the
access-date table in sources/horizons/CITATIONS.md.
"""
import datetime as dt
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _main_checkout():
    """The main checkout's root, also when run from a linked worktree."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=HERE, capture_output=True, text=True, check=True).stdout.strip()
        return os.path.dirname(common)
    except (OSError, subprocess.CalledProcessError):
        return os.path.dirname(HERE)


SOURCES = os.environ.get("SS_SOURCES_DIR") or os.path.join(_main_checkout(), "sources")
HORIZONS = os.path.join(SOURCES, "horizons")
PDFS = os.path.join(SOURCES, "pdfs")


def horizons_dir(name):
    """The archive folder for one tool's Horizons responses (created if missing)."""
    path = os.path.join(HORIZONS, name)
    os.makedirs(path, exist_ok=True)
    return path


def pdf_path(filename):
    os.makedirs(PDFS, exist_ok=True)
    return os.path.join(PDFS, filename)


# Which tools write to each Horizons sub-folder (for the citations table).
HORIZONS_FOLDERS = {
    "check_horizons": "check_horizons.py, build_planet_tour.py, build_orbit_phases.py (JSON, keyed by query hash)",
    "fit_horizons_path": "fit_horizons_path.py (vector tables for flight path fits)",
    "extend_path": "extend_path.py (vector tables past a path's end)",
    "build_voyager": "build_voyager.py (Voyager 1/2 vectors)",
    "fit_belt_rings": "fit_belt_rings.py (asteroid elements for the belt rings)",
    "build_heliosphere_path": "build_heliosphere_path.py (outer-craft vectors)",
    "build_solar_orbit": "build_solar_orbit.py, build_solar_orbit_h.py (heliocentric craft)",
    "moon_passes": "moon_passes.py (lunar flyby passes)",
}

BEGIN = "<!-- access-table:start -->"
END = "<!-- access-table:end -->"


def _day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d")


def horizons_access_table():
    """Per folder: files, size, first and last access (fetch) date from file mtimes."""
    rows = ["| Folder | Written by | Files | Size | First accessed | Last accessed |",
            "|---|---|---:|---:|---|---|"]
    names = sorted(set(HORIZONS_FOLDERS) | {
        d for d in (os.listdir(HORIZONS) if os.path.isdir(HORIZONS) else [])
        if os.path.isdir(os.path.join(HORIZONS, d))})
    for name in names:
        folder = os.path.join(HORIZONS, name)
        n = size = 0
        lo = hi = None
        if os.path.isdir(folder):
            with os.scandir(folder) as it:
                for e in it:
                    if not e.is_file():
                        continue
                    st = e.stat()
                    n += 1
                    size += st.st_size
                    lo = st.st_mtime if lo is None else min(lo, st.st_mtime)
                    hi = st.st_mtime if hi is None else max(hi, st.st_mtime)
        rows.append("| `%s/` | %s | %d | %.1f MB | %s | %s |" % (
            name, HORIZONS_FOLDERS.get(name, "?"), n, size / 1e6,
            _day(lo) if lo else "-", _day(hi) if hi else "-"))
    return "\n".join(rows)


def update_citations():
    path = os.path.join(HORIZONS, "CITATIONS.md")
    text = open(path, encoding="utf-8").read()
    i, j = text.index(BEGIN) + len(BEGIN), text.index(END)
    stamp = "\nTable rebuilt %s by `tools/source_store.py --citations` (dates are file write times, UTC).\n\n" % (
        dt.date.today().isoformat())
    text = text[:i] + stamp + horizons_access_table() + "\n" + text[j:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("updated", path)


if __name__ == "__main__":
    if sys.argv[1:] == ["--citations"]:
        update_citations()
    else:
        print("sources:", SOURCES)
        print(horizons_access_table())
