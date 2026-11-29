#!/usr/bin/env python3
"""Build the mission list (data/catalog/missions.json) from the definitive
and cross-check sources, for the in-app Sources page (sources.html).

Scope (maintainer, 2026-11-28): every mission that left Earth orbit, or
tried to, from 1958 on: planets, moons (our Moon included), small bodies,
the Sun, and Sun-Earth / Earth-Moon Lagrange points. Earth-orbit missions
are out of scope. There is no date cutoff.

Sources (fetched once, cached in tools/.cache/missionlist/):

  definitive
    NSSDCA  NASA NSSDCA Chronology of Lunar and Planetary Exploration
            https://nssdc.gsfc.nasa.gov/planetary/chronology.xml
    Siddiqi A. A. Siddiqi, Beyond Earth (NASA SP-2018-4041), 1958-2016,
            one entry per mission (text from tools/check_siddiqi.py's cache)
  cross-check
    Horizons  JPL Horizons spacecraft list (COMMAND='MB')
    Wikipedia "List of Solar System probes" and "List of missions to the
              Moon" (MediaWiki API wikitext)

Records are merged by international designator (COSPAR ID) where a source
gives one, else by launch date plus name. Each record keeps a link to every
source that lists it. Scope is classified from the sources' own words
(e.g. "failed to reach Earth orbit") plus the SCOPE overrides below, which
record the maintainer-reviewed calls.

    tools/.venv/bin/python tools/build_mission_list.py            # build
    tools/.venv/bin/python tools/build_mission_list.py --refresh  # refetch
    tools/.venv/bin/python tools/build_mission_list.py --report   # also
        # print unmatched app flights and records needing review
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_siddiqi import PDF_URL as SIDDIQI_PDF, book_text  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "tools", ".cache", "missionlist")
OUT = os.path.join(ROOT, "data", "catalog", "missions.json")
UA = "solar-simulator-catalog-check/1.0"

NSSDCA_XML = "https://nssdc.gsfc.nasa.gov/planetary/chronology.xml"
NSSDCA_PAGE = "https://nssdc.gsfc.nasa.gov/planetary/chrono.html"
HORIZONS_API = "https://ssd.jpl.nasa.gov/api/horizons.api"
HORIZONS_APP = "https://ssd.jpl.nasa.gov/horizons/app.html"
WP_API = "https://en.wikipedia.org/w/api.php"
WP_PAGES = {"probes": "List_of_Solar_System_probes", "moon": "List_of_missions_to_the_Moon"}

SOURCES = {
    "nssdca": {"title": "NASA NSSDCA, Chronology of Lunar and Planetary Exploration",
               "url": NSSDCA_PAGE, "kind": "definitive",
               "covers": "Lunar and planetary launches 1957 on (also many Earth-orbit flights, filtered out). Leaves out solar and astronomy missions."},
    "siddiqi": {"title": "A. A. Siddiqi, Beyond Earth: A Chronicle of Deep Space Exploration, 1958–2016 (NASA SP-2018-4041)",
                "url": SIDDIQI_PDF, "kind": "definitive",
                "covers": "Every mission beyond Earth orbit, attempted or flown, 1958–2016. Ends in 2016."},
    "horizons": {"title": "JPL Horizons, spacecraft list",
                 "url": HORIZONS_APP, "kind": "cross-check",
                 "covers": "Craft JPL has a trajectory for. Many Soviet and older craft are absent; some tracked craft are missing from the list itself."},
    "wikipedia": {"title": "Wikipedia, List of Solar System probes and List of missions to the Moon",
                  "url": "https://en.wikipedia.org/wiki/List_of_Solar_System_probes", "kind": "cross-check",
                  "covers": "Organised by target, includes recent and private missions. Not authoritative: used to catch omissions."},
}

# NSSDCA chronology targets that are Earth-orbit flights (out of scope).
# NSSDCA chronology targets that aren't Solar System bodies: an entry only
# NSSDCA lists, with one of these targets, is an Earth-orbit observatory or
# experiment (OSO, Pegasus, IUE, HST...) and is left out of the list.
NSSDCA_NONBODY = re.compile(r"Cosmic|Gamma|Meteor|Micromet|Milky Way|Galax|Black Holes|Charged Particles|"
                            r"Magnetic Fields|Exploration|High Energy|Solar Activity|Cosmic Dust|Energetic Particles", re.I)
NSSDCA_EARTH = re.compile(
    r"^(ISS|Earths Orbit.*|Mir Space Station|Salyut.*|Skylab|HST|Tiangong.*|Chinese Space Station|"
    r"Space Shuttle.*|Gemini.*|Soyuz \d+|Dock with.*|MIR-Progress.*|Augmented Target.*|Deploy and .*|"
    r"Carry, Release.*|Ballistic Missles|Auroral.*|Atmospheric.*|Ionosphere|Upper Atmosphere|"
    r"Circumterrestrial Space|Electromagnetic Fields and Waves in Near-Earth Space|Chemicals Released.*|"
    r"Aurora and Airglow Emissions|Earth)$")

# ----------------------------------------------------------------------------
# Reviewed calls. Keys are record ids (see rec_id) or COSPAR IDs.
#   scope: "in" | "earth-orbit" | "no-escape" (launch failed or stuck in
#   Earth orbit) | "not-launched" | "carried" (lander/probe carried by
#   another record; listed under it) | "duplicate"
# Each override says why.
SCOPE = {
    "Venera 1965A": ("no-escape", "reported launch failure (NSSDCA, Wikipedia: “launch vehicle failure?”); Siddiqi has no entry for it"),
    "TESS": ("earth-orbit", "TESS: high Earth orbit in resonance with the Moon (one lunar flyby to get there)"),
    "Geotail": ("earth-orbit", "Geotail: Earth orbit, shaped by lunar flybys"),
    "HGS-1": ("earth-orbit", "HGS-1: a stranded communications satellite moved to geostationary orbit by two lunar flybys"),
    "Yinghuo-1": ("no-escape", "Yinghuo-1 rode on Fobos-Grunt and was stranded with it in low Earth orbit"),
    "CONTOUR": ("in", "CONTOUR broke apart during its Earth-departure burn (Siddiqi); Horizons tracks three fragments in solar orbit, so it did leave Earth orbit"),
    "Mars 94": ("not-launched", "NSSDCA's entry for the 1994 plan; the spacecraft flew in 1996 as Mars 96"),
    "1961-08-23 Ranger I": ("no-escape", "Ranger 1: the Agena upper stage didn't restart; stranded in low Earth orbit (Siddiqi)"),
    "Ranger II": ("no-escape", "Ranger 2: the Agena upper stage didn't restart; stranded in low Earth orbit (Siddiqi)"),
    "1965-03-02 [Atlas Centaur 5]": ("no-escape", "Atlas-Centaur 5 (Surveyor mass model) exploded on the pad (Siddiqi)"),
    "1965-08-11 Surveyor Model 1": ("earth-orbit", "Surveyor mass-model test flight into a highly elliptical Earth orbit (Siddiqi)"),
    "1966-04-08 Surveyor Model 2": ("earth-orbit", "Surveyor mass-model test flight; Centaur failed and it stayed in Earth orbit (Siddiqi)"),
    "1967-05-16 Kosmos 159 [Luna]": ("earth-orbit", "Kosmos 159: Luna test flight in a highly elliptical Earth orbit (Siddiqi)"),
    "1968-03-02 Zond 4": ("earth-orbit", "Zond 4: test flight into a highly elliptical Earth orbit, aimed away from the Moon (Siddiqi)"),
    "Apollo 9 SIVB": ("earth-orbit", "Apollo 9 was an Earth-orbit mission; NSSDCA lists its S-IVB stage, which went into solar orbit"),
    "IUE": ("earth-orbit", "IUE: geosynchronous Earth orbit"),
    "SARA": ("earth-orbit", "SARA: Earth-orbit radio receiver for Jupiter's emissions"),
    "WISE/NEOWISE": ("earth-orbit", "WISE: Sun-synchronous Earth orbit"),
    "Starliner Calypso 1": ("earth-orbit", "Starliner crew flight test to the ISS"),
    "PROBA-3 OSC": ("earth-orbit", "PROBA-3: highly elliptical Earth orbit"),
    "1964-06-04 Zond 1964A": ("no-escape", "launch failure: NSSDCA gives it no international designator (catalogued only by name)"),
    "1966-04-30 Luna 1966A": ("no-escape", "launch failure: NSSDCA gives it no international designator"),
    "1969-04-15 Luna 1969B": ("no-escape", "launch failure: NSSDCA gives it no international designator"),
    "1970-02-19 Luna 1970B": ("no-escape", "launch failure: NSSDCA gives it no international designator"),
    "Ranger 3 (P-34)": ("in", "Ranger 3: a guidance fault sent it past the Moon (missed by 36,793 km) into solar orbit (Siddiqi p. 26); Wikipedia's 'launch failure' refers to that fault"),
    "Explorer 33 (AIMP-D)": ("earth-orbit", "Explorer 33: couldn't enter lunar orbit and was put in a highly elliptical Earth orbit of 449,174 x 30,550 km (Siddiqi)"),
    "Chimera-1": ("earth-orbit", "Chimera-1: a space tug riding IM-2's trans-lunar trajectory to test a lunar-flyby route to geosynchronous orbit (Wikipedia, List of missions to the Moon); communication failure"),
    "1959-004": ("earth-orbit", "Explorer 6: a highly elliptical Earth orbit (apogee about 42,000 km)"),
}
# app flight key -> COSPAR ID (or record id) of its main craft, for flights
# the automatic name/date match misses.
APP_IDS = {
    "stereo_a": ["2006-047A"],
    "stereo_b": ["2006-047B"],
    "chunge2_toutatis": ["2010-050A"],  # Chang'e 2 (the flight file starts at its 2011 departure from the Moon)
    "psp": ["2018-065A"],               # Parker Solar Probe
}


def fetch(url, path, binary=False):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        open(path, "wb").write(data)
    return open(path, "rb").read() if binary else open(path, encoding="utf-8").read()


# ----------------------------------------------------------------------------
# source parsers -> lists of dicts {name, date, cospar, ...}

def norm_cospar(c):
    c = (c or "").strip().upper()
    m = re.match(r"^(\d{4})-(\d{3})([A-Z]{1,3})$", c)
    return f"{m.group(1)}-{m.group(2)}{m.group(3)}" if m else ""


def launch_of(c):
    return c[:8] if c else ""


def parse_nssdca():
    x = fetch(NSSDCA_XML, os.path.join(CACHE, "chronology.xml"))
    out = []
    for e in re.findall(r"<Planetary>(.*?)</Planetary>", x, re.S):
        def g(t):
            m = re.search(rf"<{t}>(.*?)</{t}>", e, re.S)
            return html.unescape(m.group(1).strip()) if m else ""
        url = g("NmcUrl")
        nid = url.split("id=")[-1] if "id=" in url else ""
        date = g("Date")
        if not re.match(r"\d{4}-\d\d-\d\d", date):
            continue  # "Never Launched"
        out.append({"name": g("Name"), "date": date, "target": g("Target"), "status": g("Status"),
                    "agency": g("Agency"), "url": url, "nssdcId": nid, "cospar": norm_cospar(nid),
                    "earth": bool(NSSDCA_EARTH.match(g("Target")))})
    return out


def parse_siddiqi():
    text = book_text()
    toc_end = text.index("<<<PAGE", text.index("OSIRIS-REx"))
    body = text[toc_end:]
    blocks = list(re.finditer(r"^Nation: (.+)$", body, re.M))
    out = []
    for num, m in enumerate(blocks, 1):
        # the entry heading: up to two lines above "Nation:", after the entry number
        got = []
        for line in reversed(body[max(0, m.start() - 300): m.start()].split("\n")[:-1]):
            line = line.strip()
            if (re.fullmatch(r"\d{1,3}|(19|20)\d\d", line) or line.startswith("<<<PAGE")
                    or line.startswith("BEYOND EARTH")):
                break
            numbered = re.match(r"^\d{1,3}\s+(\S.*)$", line)
            got.append(numbered.group(1) if numbered else line)
            if numbered or len(got) == 2:
                break
        name = " ".join(reversed(got))
        seg = body[m.start(): m.start() + 1500]
        nxt = blocks[num].start() if num < len(blocks) else len(body)
        res = re.search(r"Results:\s*(.*)", body[m.start():nxt], re.S)
        results = re.sub(r"\s+", " ", re.sub(r"<<<PAGE \d+>>>|BEYOND EARTH: A CHRONICLE[^\n]*", " ",
                                             res.group(1).replace("\xad\n", "").replace("\xad", ""))) if res else ""
        lt = re.search(r"Launch Date and Time:\s*(.+?)\s*(?:/|\n)", seg)
        obj = re.search(r"Objective\(s\):\s*(.+?)\n(?=[A-Z][a-z ]+:)", seg, re.S)
        page = (text[:toc_end] + body[:m.start()]).count("<<<PAGE ")
        date = ""
        if lt:
            try:
                date = dt.datetime.strptime(lt.group(1).replace("\xad", "").strip(), "%d %B %Y").date().isoformat()
            except ValueError:
                date = ""
        name = re.sub(r"\s+", " ", name.replace("\xad", "")).strip()
        out.append({"num": num, "name": name, "date": date, "page": page,
                    "nation": m.group(1).strip(),
                    "objective": re.sub(r"\s+", " ", obj.group(1)).strip() if obj else "",
                    "results": results[:900], "url": f"{SIDDIQI_PDF}#page={page}"})
    return out


def parse_horizons():
    q = urllib.parse.urlencode({"format": "text", "COMMAND": "'MB'"})
    t = fetch(f"{HORIZONS_API}?{q}", os.path.join(CACHE, "hz_mb.txt"))
    out = []
    for line in t.splitlines():
        m = re.match(r"^\s*(-\d+)\s{2}(.{34})\s(.{11})\s?(.*)$", line)
        if not m:
            continue
        out.append({"id": m.group(1), "name": m.group(2).strip(), "cospar": norm_cospar(m.group(3)),
                    "alias": m.group(4).strip()})
    return out


def wikitext(page):
    q = urllib.parse.urlencode({"action": "parse", "page": WP_PAGES[page], "prop": "wikitext",
                                "format": "json", "formatversion": 2, "redirects": 1})
    d = json.loads(fetch(f"{WP_API}?{q}", os.path.join(CACHE, f"wp_{WP_PAGES[page]}.json")))
    return d["parse"]["wikitext"]


def strip_wiki(s):
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{(?:dts|date)\|([^}]*)\}\}", lambda m: m.group(1).replace("|", " "), s)
    s = re.sub(r"\{\{(?:no|yes|partial|n/a|unk|dunno|active|planned|pending)\|([^}]*)\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{(Success|Operational|Failure|Partial success|Partial failure|Launch failure|In progress|Planned|Active|Lost|Ongoing)\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{(?:no2|yes2|partial2|unk2)\|([^}]*)\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{flagicon\|[^}]*\}\}", "", s)
    s = re.sub(r"\{\{convert\|([\d.,]+)\|(\w+)[^}]*\}\}", r"\1 \2", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", s)
    s = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", s)
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>|'''?|&nbsp;|⚀|†", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def first_link(s):
    m = re.search(r"\[\[([^\]|#]+)", s)
    return ("https://en.wikipedia.org/wiki/" + urllib.parse.quote(m.group(1).strip().replace(" ", "_"))) if m else ""


def wp_date(s):
    s = strip_wiki(s)
    for pat in (r"(\d{1,2}) (\w+) (\d{4})", r"(\w+) (\d{1,2}), (\d{4})"):
        m = re.search(pat, s)
        if m:
            g = m.groups()
            d, mo, y = (g[0], g[1], g[2]) if pat.startswith("(\\d") else (g[1], g[0], g[2])
            for f in ("%d %B %Y", "%d %b %Y"):
                try:
                    return dt.datetime.strptime(f"{d} {mo} {y}", f).date().isoformat()
                except ValueError:
                    pass
    m = re.search(r"\b(19[5-9]\d|20\d\d)\b", s)
    return m.group(1) if m else ""


ATTR = re.compile(r'^\s*((?:(?:colspan|rowspan|style|class|id|align|scope|width|bgcolor)\s*=\s*"?[^"|]*"?\s*)+)\|(?!\|)(.*)$', re.S)


def tables(text):
    """Each {| ... |} wikitable in text as a grid: list of rows, each a list of
    (cell text, is_note) with rowspan/colspan expanded. A cell spanning 6+
    columns is a note row (the Moon list's per-mission notes)."""
    out = []
    for tm in re.finditer(r"(?ms)^\{\|.*?^\|\}", text):
        rows, spans = [], {}
        for raw in re.split(r"(?m)^\|-.*$", tm.group(0))[1:]:
            parsed = []
            for line in raw.split("\n"):
                if line.startswith("|}") or line.startswith("!"):
                    continue
                if line.startswith("|"):
                    parsed.extend(c for c in re.split(r"\|\|", line[1:]))
                elif parsed:
                    parsed[-1] += "\n" + line
            if not parsed:
                continue
            row, col = [], 0
            for c in parsed:
                while col in spans:
                    txt, left = spans[col]
                    row.append((txt, False))
                    spans[col] = (txt, left - 1)
                    if left - 1 == 0:
                        del spans[col]
                    col += 1
                m = ATTR.match(c)
                attrs, txt = (m.group(1), m.group(2)) if m else ("", c)
                rs = re.search(r'rowspan\s*=\s*"?(\d+)', attrs)
                cs = re.search(r'colspan\s*=\s*"?(\d+)', attrs)
                rs, cs = int(rs.group(1)) if rs else 1, int(cs.group(1)) if cs else 1
                for k in range(cs):
                    row.append((txt, cs >= 6))
                    if rs > 1:
                        spans[col] = (txt, rs - 1)
                    col += 1
            while col in spans:
                txt, left = spans[col]
                row.append((txt, False))
                spans[col] = (txt, left - 1)
                if left - 1 == 0:
                    del spans[col]
                col += 1
            rows.append(row)
        out.append(rows)
    return out


def parse_wp_probes():
    t = wikitext("probes")
    out, section, sub = [], "", ""
    for part in re.split(r"(?m)^(==+[^=].*?==+)\s*$", t):
        h = re.match(r"^(==+)\s*(.*?)\s*==+$", part)
        if h:
            if len(h.group(1)) == 2:
                section, sub = h.group(2), ""
            else:
                sub = h.group(2)
            continue
        if section in ("Key", "See also", "References", "External links"):
            continue
        for grid in tables(part):
            for row in grid:
                c = [x for x, _ in row]
                if len(c) < 9:
                    continue
                # Spacecraft (2 columns: craft, sub-craft), Organization, Date, Type, Status, Notes, Image, Ref
                cos = re.search(r"\{\{COSPAR\|([^}|]+)", c[8] + c[0])
                name = strip_wiki(c[0])
                part_name = strip_wiki(c[1]) if c[1] != c[0] else ""
                out.append({"section": section, "sub": sub, "name": name, "part": part_name,
                            "article": first_link(c[1] if part_name and first_link(c[1]) else c[0]),
                            "org": strip_wiki(c[2]), "date": wp_date(c[3]),
                            "dateText": strip_wiki(c[3])[:80], "type": strip_wiki(c[4]), "status": strip_wiki(c[5]),
                            "notes": strip_wiki(c[6])[:300],
                            "cospar": norm_cospar(cos.group(1)) if cos else "",
                            "wpId": cos.group(1).strip() if cos else ""})
    return [r for r in out if r["name"]]


def parse_wp_moon():
    t = wikitext("moon")
    t = t[: t.index("== Statistics ==")]
    out = []
    for grid in tables(t):
        for row in grid:
            c = [x for x, _ in row]
            if len(c) < 8:
                continue
            if row[2][1]:  # note row: attach to the previous record(s) of this mission
                for r in reversed(out):
                    if r["num"] != strip_wiki(c[0]):
                        break
                    r["notes"] = strip_wiki(c[2])[:300]
                continue
            # number, mission, launch date, operator, rocket, spacecraft, type, outcome
            out.append({"section": "Moon", "sub": "", "num": strip_wiki(c[0]), "name": strip_wiki(c[1]),
                        "cubesat": "\u2680" in c[5],
                        "part": strip_wiki(c[5]) if strip_wiki(c[5]) != strip_wiki(c[1]) else "",
                        "article": first_link(c[5]) or first_link(c[1]),
                        "date": wp_date(c[2]), "dateText": strip_wiki(c[2])[:80], "org": strip_wiki(c[3]),
                        "type": strip_wiki(c[6]), "status": strip_wiki(c[7]), "notes": "",
                        "cospar": "", "wpId": ""})
    return [r for r in out if r["name"] and r["date"]]


# ----------------------------------------------------------------------------
# merging

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
         "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19}
STOP = {"the", "of", "and", "no", "mission", "spacecraft", "probe", "orbiter", "lander", "space", "station",
        "automatic", "interplanetary", "soviet", "rocket", "a", "s", "de", "la"}


def tokens(name):
    name = re.sub(r"\(spacecraft\)", "", name or "")
    out = set()
    for w in re.findall(r"[A-Za-z]+|\d+", name):
        if w in ROMAN:
            w = str(ROMAN[w])
        w = w.lower()
        if w not in STOP and (len(w) > 1 or w.isdigit()):
            out.add(w)
    return out


def near(d1, d2, days=1):
    try:
        a, b = dt.date.fromisoformat(d1), dt.date.fromisoformat(d2)
    except ValueError:
        return False
    return abs((a - b).days) <= days


# Source errors found while building the list (reviewed by hand).
KNOWN_DISCREPANCIES = [
    {"source": "horizons", "mission": "IMAP, Webb, Spitzer",
     "note": "Horizons tracks these (IDs -43, -170, -79) but leaves them out of its own spacecraft list (COMMAND='MB'); look a craft up by name before deciding Horizons lacks it."},
    {"source": "nssdca", "mission": "solar and astronomy missions",
     "note": "NSSDCA's planetary chronology leaves out most solar and astronomy craft (among them Ulysses, SOHO, ACE, Wind, STEREO, Parker Solar Probe, Solar Orbiter, Aditya-L1 and Roman) and also Deep Space 1; Siddiqi and Wikipedia cover them."},
    {"source": "wikipedia", "mission": "Luna 11",
     "note": "Wikipedia's List of missions to the Moon gives the launch as 21 August 1966; NSSDCA and Siddiqi give 24 August 1966. Matched by hand."},
    {"source": "siddiqi", "mission": "Helios 1",
     "note": "Siddiqi gives the launch as 10 November 1974 (entry and data table); NSSDCA and every other source give 10 December 1974. Matched by hand."},
]

# Records the name/date match gets wrong: (source, name) -> group id.
ALIAS = {
    ("wp", "Pioneer Venus Multiprobe"): "1978-078",  # listed by arrival date
    ("moon", "Luna 11"): "1966-078",           # Wikipedia's date is three days early (KNOWN_DISCREPANCIES)
    ("siddiqi", "IKAROS"): "2010-020E",
    ("wp", "IKAROS"): "2010-020E",
    ("siddiqi", "Helios 1"): "1974-097",       # Siddiqi's launch date is a month off (see KNOWN_DISCREPANCIES)
    ("siddiqi", "STEREO A and STEREO B"): "2006-047A",  # one book entry for the pair
    ("moon", "STEREO A"): "2006-047A",
    ("moon", "STEREO B"): "2006-047B",
    ("moon", "PFS-1"): "1971-063",             # Apollo 15's subsatellite, released from the CSM
    ("moon", "PFS-2"): "1972-031",             # Apollo 16's
    ("moon", "SORA-Q"): "2022-168A",           # carried by the Hakuto-R M1 lander
    ("moon", "Rashid"): "2022-168A",
    ("nssdca", "Juventas"): "2024-10-07 Hera",  # Hera's cubesats
    ("nssdca", "Milani"): "2024-10-07 Hera",
    ("moon", "Brokkr-2"): "2025-038D",         # AstroForge's Odin (Brokkr-2)
    ("nssdca", "Intuitive Machines 2 (PRIME 1)"): "2025-038A",
    ("moon", "CubeSat for Solar Particles"): "2022-11-16 CuSP",
    ("moon", "Nova-C"): "2025-038A",           # IM-2 lander Athena and what it carried
    ("moon", "\u03bcNova"): "2025-038A",
    ("moon", "MAPP"): "2025-038A",
    ("moon", "AstroAnt"): "2025-038A",
    ("moon", "Yaoki"): "2025-038A",
    ("moon", "ICUBE-Q"): "2024-05-03 ICUBE-Q",  # separate cubesat, released from the Chang'e 6 orbiter
}

# Launches that carried more than one separate mission: launch -> {letter: name}.
# Objects not listed attach to the first entry (the main craft).
SPLIT = {
    "2006-047": {"A": "STEREO A", "B": "STEREO B"},
    "2009-026": {"A": "Herschel", "B": "Planck"},
    "2009-031": {"A": "Lunar Reconnaissance Orbiter", "B": "LCROSS"},
    "2010-020": {"D": "Akatsuki", "E": "IKAROS", "F": "Shin'en"},
    "2014-076": {"A": "Hayabusa2", "B": "Shin'en 2", "C": "DESPATCH"},
    "2018-042": {"A": "InSight", "B": "MarCO-A", "C": "MarCO-B"},
    "2022-156": {"A": "Artemis I", "C": "Lunar IceCube", "D": "OMOTENASHI", "E": "EQUULEUS",
                 "F": "BioSentinel", "H": "NEA Scout", "J": "LunaH-Map"},
    "2022-168": {"A": "Hakuto-R M1", "B": "Lunar Flashlight"},
    "2018-045": {"B": "Longjiang-1", "C": "Longjiang-2"},
    "2025-215": {"A": "IMAP", "B": "SWFO-L1", "C": "Carruthers Geocorona Observatory"},
    "2025-038": {"A": "IM-2", "C": "Lunar Trailblazer", "D": "Odin"},
}


class Group:
    def __init__(self, gid):
        self.id, self.date, self.cospars = gid, "", set()
        self.nssdca, self.siddiqi, self.horizons, self.wp, self.moon = [], [], [], [], []
        self.extra = []

    def names(self):
        out = [r.get("part") or r["name"] for r in self.moon + self.wp] + [r["name"] for r in self.siddiqi + self.nssdca]
        out += [r["name"].replace(" (spacecraft)", "") for r in self.horizons]
        return out + self.extra

    def toks(self):
        t = set()
        for n in self.names():
            t |= tokens(n)
        return t


def unit_of(cospar):
    """Mission unit for a COSPAR ID: the launch, unless SPLIT says otherwise."""
    launch, letter = cospar[:8], cospar[8:]
    if launch in SPLIT:
        parts = SPLIT[launch]
        return f"{launch}{letter}" if letter in parts else f"{launch}{next(iter(parts))}"
    return launch


def merge(nssdca, siddiqi, horizons, wp, moon):
    groups = {}

    def g(gid):
        if gid not in groups:
            groups[gid] = Group(gid)
        return groups[gid]

    # 1. everything with a COSPAR ID
    for r in nssdca:
        if r["cospar"]:
            if r["earth"] and not any(x["cospar"] == r["cospar"] for x in wp):
                continue  # Earth-orbit flight, not listed as a probe anywhere
            G = g(unit_of(r["cospar"])); G.nssdca.append(r); G.cospars.add(r["cospar"]); G.date = G.date or r["date"]
    for r in wp:
        if r["cospar"]:
            G = g(unit_of(r["cospar"])); G.wp.append(r); G.cospars.add(r["cospar"])
            if len(r["date"]) == 10:
                G.date = G.date or r["date"]
    launches = {gid[:8]: G.date for gid, G in groups.items()}
    for launch, parts in SPLIT.items():
        for letter, name in parts.items():
            if launch in launches:
                G = g(launch + letter); G.extra.append(name); G.date = G.date or launches[launch]
    for r in horizons:
        u = unit_of(r["cospar"]) if r["cospar"] else ""
        if u and (u in groups or (u[:8] in launches and u[:8] in SPLIT)):
            G = g(u); G.horizons.append(r); G.cospars.add(r["cospar"]); G.date = G.date or launches[u[:8]]

    # token weights: rare words ("ikaros") count for more than common ones ("luna")
    df = {}
    for r in nssdca + siddiqi + horizons + wp + moon:
        for w in tokens(r["name"]) | tokens(r.get("part") or ""):
            df[w] = df.get(w, 0) + 1
    wt = lambda ws: sum(1.0 / df.get(w, 1) for w in ws) if any(not w.isdigit() for w in ws) else 0
    compact = lambda n: re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)|\[|\]", "", (n or "").lower()))
    split_dates = {G.date for gid, G in groups.items() if gid[:8] in SPLIT}

    def rec_tokens(r):
        if r.get("part") and (r.get("cubesat") or r["date"] in split_dates):
            return tokens(r["part"])
        return tokens(r["name"]) | tokens(r.get("part") or "")

    def by_date(r, src, allow_new=True, fallback=False):
        """Best existing group for a record without a COSPAR ID: same launch
        date (or one day off) and the best name match."""
        alias = ALIAS.get((src, r.get("part") or r["name"])) or ALIAS.get((src, r["name"]))
        if alias:
            G = g(alias)
            G.date = G.date or r["date"]
            return G
        if not r["date"] or len(r["date"]) < 10:
            return None
        t = rec_tokens(r)
        names = ({compact(r["part"])} if r.get("part") and t == tokens(r["part"]) else {compact(r["name"]), compact(r.get("part"))}) - {""}
        for days in (0, 1):
            cands = [G for G in groups.values() if G.date and near(G.date, r["date"], days)]
            exact = [G for G in cands if names & {compact(n) for n in G.names()}]
            if len(exact) == 1:
                return exact[0]
            scored = sorted(((wt(G.toks() & t), G) for G in cands), key=lambda x: -x[0])
            if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                return scored[0][1]
            if fallback and days == 0:
                free = [G for G in cands if not getattr(G, src)]
                if len(cands) == 1 and free:
                    return free[0]
        if src == "wp":
            # Wikipedia's per-target tables date the encounter (Juice at Venus):
            # the same name on an earlier launch is that mission
            same = [G for G in groups.values() if G.date and G.date <= r["date"]
                    and names & {compact(n) for n in G.names()}]
            if len(same) == 1:
                return same[0]
        # groups known only by COSPAR ID and a year (no exact launch date)
        yr = sorted(((wt(G.toks() & t), G) for G in groups.values() if not G.date and G.id[:4] == r["date"][:4]),
                    key=lambda x: -x[0])
        if yr and yr[0][0] > 0:
            yr[0][1].date = r["date"]
            return yr[0][1]
        if not allow_new:
            return None
        G = g(f"{r['date']} {r.get('part') if r.get('part') and r['date'] in split_dates else r['name']}")
        G.date = r["date"]
        return G

    # 2. records without COSPAR IDs, matched by launch date and name; a second
    # pass takes the lone launch of that day for names no other source uses
    # (Siddiqi's "[Venera, 2MV-1 no. 3]" is NSSDCA's "Sputnik 19").
    todo = [("siddiqi", r) for r in siddiqi] + [("moon", r) for r in moon] + \
           [("nssdca", r) for r in nssdca if not r["cospar"] and not r["earth"]] + [("wp", r) for r in wp if not r["cospar"]]
    later = []
    for src, r in todo:
        G = by_date(r, src, allow_new=False)
        (getattr(G, src).append(r) if G else later.append((src, r)))
    for src, r in later:
        G = by_date(r, src, allow_new=bool(r["date"]) and len(r["date"]) == 10, fallback=True)
        if G:
            getattr(G, src).append(r)
    # NSSDCA files some deep-space craft under target "Earth" (Hiten, Helios,
    # Cassini): attach those when their name and date match a group.
    for r in nssdca:
        if r["earth"] and r["cospar"] and not any(r in G.nssdca for G in groups.values()):
            G = by_date(r, "nssdca", allow_new=False)
            if G and G.toks() & tokens(r["name"]):
                G.nssdca.append(r); G.cospars.add(r["cospar"])
    # groups that share a launch (outside SPLIT) are one mission
    by_launch = {}
    for gid in list(groups):
        G = groups[gid]
        for L in {c[:8] for c in G.cospars} - set(SPLIT):
            H = by_launch.setdefault(L, G)
            if H is not G and gid in groups:
                for k in ("nssdca", "siddiqi", "horizons", "wp", "moon", "extra"):
                    getattr(H, k).extend(getattr(G, k))
                H.cospars |= G.cospars
                H.date = min(x for x in (H.date, G.date) if x) if (H.date or G.date) else ""
                del groups[gid]
    # 3. Horizons craft whose COSPAR launch has no group yet: by date can't
    # work (no dates in the list); kept aside for the report.
    # 4. Horizons craft whose launch has no COSPAR-keyed group: same year and name
    attached = {id(r) for G in groups.values() for r in G.horizons}
    for r in horizons:
        if id(r) in attached or not r["cospar"]:
            continue
        t = tokens(r["name"]) | tokens(r["alias"])
        cands = sorted(((wt(G.toks() & t), G) for G in groups.values()
                        if (G.date or G.id)[:4] == r["cospar"][:4]), key=lambda x: -x[0])
        if cands and cands[0][0] > 0 and (len(cands) == 1 or cands[0][0] > cands[1][0]):
            cands[0][1].horizons.append(r); cands[0][1].cospars.add(r["cospar"]); attached.add(id(r))
    hz_left = [r for r in horizons if id(r) not in attached]

    # 5. Wikipedia rows whose name matches nothing else in their COSPAR group
    # (Wikipedia gives ISEE-3 the ID of Helios B): move them to the group
    # their name matches and log the discrepancy.
    discrepancies = [dict(d) for d in KNOWN_DISCREPANCIES]
    for G in list(groups.values()):
        others = set()
        for r in G.nssdca + G.siddiqi + G.horizons + G.moon:
            others |= tokens(r["name"]) | tokens(r.get("part") or "")
        if not others:
            continue
        for r in list(G.wp):
            t = tokens(r["part"] or r["name"])
            if wt(t & others) > 0 or wt(t & tokens(" ".join(G.extra))) > 0 or not r["cospar"]:
                continue
            if not any(x.get("cospar") == r["cospar"] for x in G.nssdca + G.horizons):
                continue  # another object of the same launch (a rideshare), not a wrong ID
            dest = sorted(((wt(H.toks() & t), H) for H in groups.values() if H is not G), key=lambda x: -x[0])
            if dest and dest[0][0] > 0:
                G.wp.remove(r); dest[0][1].wp.append(r)
                discrepancies.append({"source": "wikipedia", "mission": r["part"] or r["name"],
                                      "note": f"Wikipedia's List of Solar System probes ({r['section']}) gives it COSPAR ID "
                                              f"{r['cospar']}, which belongs to {pick_name(G)}"})
    # launch date: the definitive sources first (Wikipedia's probe list
    # often dates the encounter, not the launch)
    for G in groups.values():
        for r in G.nssdca + G.siddiqi + G.moon:
            if len(r["date"]) == 10:
                G.date = r["date"]
                break
        else:
            ds = sorted(r["date"] for r in G.wp if len(r["date"]) == 10)
            if ds and not (G.date and len(G.date) == 10 and any(not r["date"] for r in G.wp)):
                G.date = ds[0] if not G.date else min(G.date, ds[0])
    return groups, hz_left, discrepancies



# ----------------------------------------------------------------------------
# scope, app flights, output

NO_ESCAPE = re.compile(
    r"fail\w* to (?:reach|achieve|attain) orbit|fail\w* to (?:reach|achieve|attain|enter) (?:a )?(?:low )?(?:earth|parking) orbit|"
    r"failed to orbit|launch failure|"
    r"did not reach (?:earth )?orbit|never reached (?:earth )?orbit|"
    r"(?:stranded|remained|stuck|left) in (?:a )?(?:low )?earth orbit|"
    r"fail\w* to (?:leave|depart|escape) (?:from )?(?:low )?(?:earth|parking) orbit|never left (?:its )?parking orbit|"
    r"remained in (?:a |its )?parking orbit|exploded in or en route to earth orbit|broke up during transfer|"
    r"third stage exploded|never left (?:low )?earth orbit|"
    r"did not leave (?:low )?earth orbit|never left (?:the )?earth.s atmosphere|exploded (?:at|during|shortly after) launch|destroyed (?:at|during) launch",
    re.I)
WP_TARGET = {"Solar probes": "Sun", "Mercury probes": "Mercury", "Venus probes": "Venus", "Mars probes": "Mars",
             "Ceres probes": "Ceres", "Asteroid probes": "asteroid", "Jupiter probes": "Jupiter",
             "Saturn probes": "Saturn", "Uranus probes": "Uranus", "Neptune probes": "Neptune",
             "Pluto probes": "Pluto", "Comet probes": "comet", "Kuiper belt probes": "Kuiper belt object",
             "Probes leaving the Solar System": "outer planets and interstellar space", "Earth flybys": "Earth flyby"}


def classify(G, today):
    """(scope, why) from the sources' own words; SCOPE overrides win."""
    for key in [G.id, pick_name(G)] + sorted(G.cospars):
        if key in SCOPE:
            return SCOPE[key]
    if G.date and G.date > today:
        return "not-launched", "launch date is in the future"
    texts = [(f"Wikipedia: {r['status']}; {r['notes']}", r["status"] + " " + r["notes"]) for r in G.wp + G.moon]
    texts += [(f"Siddiqi: {r['results'][:200]}", r["results"][:300]) for r in G.siddiqi]
    own = tokens(" ".join(G.names()))
    for label, t in texts:
        for sent in re.split(r"(?<=[.;])\s+", t):
            m = NO_ESCAPE.search(sent)
            other = [x for x in re.findall(r"\b([A-Z][a-z]+ \d+)\b", sent) if not tokens(x) <= own]
            if m and not other:  # skip "The first spacecraft, Mariner 8, failed to reach Earth orbit."
                return "no-escape", f"“{m.group(0)}” ({label.split(':')[0]})"
    ids = [r.get("wpId") or "" for r in G.wp] + [r["nssdcId"] for r in G.nssdca]
    if not G.cospars and any(i for i in ids) and G.date < "1990":  # later cubesats often lack one
        return "no-escape", "no international designator (catalogued objects that reached orbit get one)"
    return "in", ""


def pick_name(G, app_name=None):
    if app_name:
        return app_name
    if G.extra:
        return G.extra[0]
    for r in G.wp:
        if r["cospar"] or r["date"]:
            return r["part"] or r["name"]
    for r in G.moon:
        return r["part"] if r.get("cubesat") and r["part"] else r["name"]
    for r in G.siddiqi + G.nssdca:
        return r["name"]
    return G.horizons[0]["name"].replace(" (spacecraft)", "") if G.horizons else G.id


# A probe appears in every target table it passed (Juice under Venus); its
# destination is the table highest in this list.
SECTION_RANK = ["Other probes to leave Earth orbit", "Probes leaving the Solar System", "Pluto probes",
                "Kuiper belt probes", "Neptune probes", "Uranus probes", "Saturn probes", "Jupiter probes",
                "Ceres probes", "Comet probes", "Asteroid probes", "Mercury probes", "Solar probes",
                "Mars probes", "Venus probes", "Earth flybys"]
TARGET = {  # reviewed destinations where the rule above misleads (mission name or app flight key)
    "zond_3": "Moon flyby, then interplanetary space", "pioneer_11": "Jupiter and Saturn",
    "voyager_1": "Jupiter, Saturn, interstellar space", "voyager_2": "Jupiter, Saturn, Uranus, Neptune",
    "ulysses": "Sun (polar orbit, via Jupiter)", "rosetta": "Comet 67P/Churyumov-Gerasimenko",
    "lucy": "Jupiter Trojan asteroids", "psyche": "16 Psyche", "hera": "Didymos and Dimorphos",
    "chunge2_toutatis": "Moon, Sun-Earth L2, asteroid Toutatis",
    "WIND": "Sun-Earth L1 point (after lunar flybys)", "SOHO": "Halo orbit around Sun-Earth L1 point",
    "ACE": "Halo orbit around Sun-Earth L1 point", "DSCOVR": "Sun-Earth L1 point", "SWFO-L1": "Sun-Earth L1 point",
    "MarCO-A": "Mars flyby", "MarCO-B": "Mars flyby",
    "NEA Scout": "asteroid 2020 GE (planned flyby)", "Odin": "asteroid 2022 OB5 (planned flyby)",
    "Chang'e 5": "Moon (orbiter later to Sun-Earth L1)",
    "Chang'e 6": "Moon (orbiter later to Sun-Earth L2)",
}


def pick_target(G):
    if pick_name(G) in TARGET:
        return TARGET[pick_name(G)]
    rows = sorted((r for r in G.wp if r["section"] in SECTION_RANK), key=lambda r: SECTION_RANK.index(r["section"]))
    if rows:
        r = rows[0]
        return r["type"] if r["section"] == "Other probes to leave Earth orbit" else WP_TARGET[r["section"]]
    if G.moon:
        return "Moon"
    for r in G.nssdca:
        if r["target"] and not r["earth"]:
            return r["target"]
    for r in G.siddiqi:
        return r["objective"]
    return ""


def pick_agency(G):
    for r in G.wp + G.moon:
        if r["org"]:
            return r["org"]
    for r in G.nssdca:
        return r["agency"]
    for r in G.siddiqi:
        return re.sub(r"\s*\(\d+\)", "", r["nation"])
    return ""


def app_flights():
    from check_nssdca import NSSDCA_IDS, flight_dates
    order = json.load(open(os.path.join(ROOT, "data", "flights", "manifest.json")))["order"]
    out = []
    for key in order:
        raw = json.load(open(os.path.join(ROOT, "data", "flights", key + ".json"), encoding="utf-8"))
        launch, _ = flight_dates(raw)
        dest = [l["toBody"] for l in raw.get("legs", []) if isinstance(l.get("toBody"), str)]
        dest = dest[-1] if dest else ""
        out.append({"key": key, "name": raw.get("name", key), "launch": launch,
                    "dest": dest[0].upper() + dest[1:] if dest else "",
                    "ids": APP_IDS.get(key, NSSDCA_IDS.get(key, []))})
    return out


def map_flights(groups, flights):
    """flight key -> group id."""
    out, missed = {}, []
    for f in flights:
        gid = None
        for c in ([f["ids"]] if isinstance(f["ids"], str) else f["ids"]):
            u = c if c in groups else (unit_of(norm_cospar(c)) if norm_cospar(c) else None)
            if u in groups:
                gid = u
                break
        if not gid and f["launch"]:
            t = tokens(f["name"])
            cands = [(len(G.toks() & t), G.id) for G in groups.values()
                     if G.date and near(G.date, f["launch"], 1) and any(not w.isdigit() for w in G.toks() & t)]
            cands.sort(reverse=True)
            if cands and (len(cands) == 1 or cands[0][0] > cands[1][0]):
                gid = cands[0][1]
        if gid:
            out[f["key"]] = gid
        else:
            missed.append(f)
    return out, missed


def slug(s):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")


def build(report=False):
    os.makedirs(CACHE, exist_ok=True)
    n, s, h, w, m = parse_nssdca(), parse_siddiqi(), parse_horizons(), parse_wp_probes(), parse_wp_moon()
    groups, hz_left, discrepancies = merge(n, s, h, w, m)
    for gid in [gid for gid, G in groups.items()
                if G.nssdca and not (G.siddiqi or G.wp or G.moon or G.horizons)
                and all(NSSDCA_NONBODY.search(r["target"]) or r["earth"] or r["status"] == "Cancelled"
                        for r in G.nssdca)]:
        del groups[gid]
    flights = app_flights()
    fmap, missed = map_flights(groups, flights)
    by_group = {}
    for k, gid in fmap.items():
        by_group.setdefault(gid, []).append(k)
    names = {f["key"]: f["name"] for f in flights}
    today = dt.date.today().isoformat()
    missions, seen = [], set()
    for G in sorted(groups.values(), key=lambda G: (G.date or G.id, G.id)):
        keys = by_group.get(G.id, [])
        scope, why = classify(G, today)
        if keys and scope != "in":
            why = f"(in the app; auto-classified {scope}: {why})"
            scope = "in"
        name = pick_name(G, names[keys[0]] if keys else None)
        launch, launch_src = G.date, "nssdca" if G.nssdca else "siddiqi" if G.siddiqi else "moon" if G.moon else "wikipedia"
        if launch_src == "wikipedia" and keys:
            launch, launch_src = next(f["launch"] for f in flights if f["key"] == keys[0]), "app"
        mid = slug(f"{(G.date or G.id)[:4]} {name}")
        while mid in seen:
            mid += "-b"
        seen.add(mid)
        aka = []
        for x in G.names():
            x = x.replace(" (spacecraft)", "").strip()
            if re.search(r"stage|\bRB\b|booster|centaur", x, re.I):
                continue
            if x and x != name and x not in aka and len(aka) < 6:
                aka.append(x)
        missions.append({
            "id": mid, "name": name, "aka": aka, "launch": launch, "agency": pick_agency(G),
            "target": (TARGET.get(keys[0]) if keys else None) or pick_target(G), "cospar": sorted(G.cospars), "scope": scope, "scopeNote": why,
            "flights": keys,
            "sources": {
                "nssdca": [{"name": r["name"], "url": r["url"], "status": r["status"], "target": r["target"]} for r in G.nssdca],
                "siddiqi": [{"entry": r["name"], "num": r["num"], "page": r["page"], "url": r["url"]} for r in G.siddiqi],
                "horizons": [{"id": r["id"], "name": r["name"]} for r in G.horizons],
                "wikipedia": [{"list": "Moon" if r in G.moon else "Solar System probes", "section": r["section"],
                               "name": r["part"] or r["name"], "url": r["article"]}
                              for i, r in enumerate(G.wp + G.moon)
                              if (r["part"] or r["name"], r["article"]) not in
                              {(x["part"] or x["name"], x["article"]) for x in (G.wp + G.moon)[:i]}],
            }})
    doc = {
        "_meta": {
            "built": today, "builder": "tools/build_mission_list.py",
            "scope": "Every mission that left Earth orbit or tried to, 1958 on: planets, moons (our Moon included), small bodies, the Sun, and Sun-Earth / Earth-Moon Lagrange points. Earth-orbit missions are out of scope.",
            "scopes": {"in": "in scope (mapped in the app if 'flights' is set)",
                       "no-escape": "launched but never left Earth orbit (launch failure or stranded); listed for completeness, not mapped",
                       "earth-orbit": "an Earth-orbit mission some source lists; out of scope",
                       "not-launched": "not launched yet (watch list)"},
            "sources": SOURCES,
            "matching": "Merged by international designator (COSPAR ID), else by launch date (within a day) and name. Matching and scope calls the automatic rules get wrong are fixed in the builder's ALIAS, SPLIT and SCOPE tables.",
        },
        "discrepancies": discrepancies,
        "missions": missions,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    c = {}
    for x in missions:
        c[x["scope"]] = c.get(x["scope"], 0) + 1
    print(f"{len(missions)} missions -> {os.path.relpath(OUT, ROOT)}: {c}; "
          f"{sum(1 for x in missions if x['flights'])} with app flights")
    if report:
        print("\nApp flights not matched:", [(f["key"], f["launch"]) for f in missed])
        print("\nHorizons craft not matched (deep-space ones need a group):")
        for r in hz_left:
            print(f"   {r['id']:>9} {r['cospar']:<10} {r['name']}  {r['alias']}")
        print("\nIn-scope missions only NSSDCA and/or Siddiqi list (check scope):")
        for x in missions:
            if x["scope"] == "in" and not x["sources"]["wikipedia"] and not x["flights"]:
                print(f"   {x['launch']} {x['name']}  [{x['target']}]")
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="refetch the cached source lists")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.refresh:
        for f in os.listdir(CACHE) if os.path.isdir(CACHE) else []:
            os.remove(os.path.join(CACHE, f))
    build(a.report)


if __name__ == "__main__":
    sys.exit(main())
