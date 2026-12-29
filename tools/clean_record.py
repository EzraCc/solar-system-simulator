#!/usr/bin/env python3
"""The checked trajectory of a craft, as tools/pull_horizons.py reads it.

Where the Horizons data check covers a craft (data/horizons-check/<craft>/), its path is read from the mission's own
public files, the ones Horizons merges, and not from Horizons' responses: interpolated only inside the stretches the
check left unflagged, so no value comes from across a jump, and with the mission's reconstructions where Horizons serves
an old plan (files.json: "cleaned"). There is no value inside a flagged step: a time that falls there is left out.
A file made on an older planet table is moved to DE440's planets first (files.json: "madeWith", tools/planet_tables.py), one that
isn't fitted to tracking is marked ("approximate"), and a gap left to our own flown path has no rows at all.
Where no public file covers a time (later predictions), the Horizons row is used, as before.

    CleanPull(craft, target, centre, units)     a horizons_fit.Pull whose rows come from those files
    HeldPull(craft, target)                     the same for a craft with no public file: the Horizons rows the check read
    record_pull(craft, target)                  whichever of the two the craft has
    jumps(craft)                                the position jumps, for the path to break at
    burns(craft)                                the burns the check found
    calculated_gaps(craft)                      the stretches no file covers that our own flown path fills
    asteroid_fixes(craft, body, dates)          where an asteroid was, from the mission's file
    daily(craft, start, stop, skip)             a state a day, as the thrust tools take them

Needs the raw files (tools/fetch_trajectory_files.py <craft>).
"""
import datetime as dt
import hashlib
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_data_check as C  # noqa: E402
import horizons_fit as hf  # noqa: E402
from fetch_trajectory_files import CHECKS, local_path, manifest_path  # noqa: E402

JUMP_KM = 0.01          # a file join that moves the craft less is no jump
ROUGH_MS = 0.05         # an interpolated velocity this uncertain can't show a burn (the detector's own threshold)


def checked(craft, folder=None):
    """The craft's flags.json, or None if it has not been checked."""
    path = os.path.join(folder or CHECKS, craft, "flags.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def has_files(craft):
    """Whether a checked record of the craft can be read from files: False with no check, and where Horizons alone has its
    path (none of Hayabusa's files is public)."""
    if not checked(craft) or not os.path.exists(manifest_path(craft)):
        return False
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    return bool(man.get("cleaned")) or any(e.get("url") and e.get("horizonsStart") for e in man["files"])


def in_use(flags):
    """The events and stretches of the path we use: the served files up to where the reconstructions take over, then those."""
    z = flags.get("cleaned")
    if not z:
        return flags["events"], flags["stretches"]
    # ISO times in one format sort as text
    return ([e for e in flags["events"] if e["from"] < z["from"]] + z["events"],
            [s for s in flags["stretches"] if s["from"] < z["from"]] + z["stretches"])


def unbroken(events, stretches):
    """The stretches, joined where the step between two is no break in the data: a burn the file follows with its own
    values (no interpolation spoiled), and the rows run backwards from before liftoff, which are the same orbit."""
    whole = {(e["file"], *e["rows"]) for e in events if "rows" in e and "dontInterpolate" not in e
             and not {"solution-jump", "arc-join", "misplaced-row", "rough-rows"} & set(e["flags"])}
    out = []
    for k in stretches:
        a, b = k["rows"]
        last = out[-1] if out and out[-1]["file"] == k["file"] else None
        first = next((e for e in whole if e[0] == k["file"] and e[2] == a), None) if last is None else None
        if last and (k["file"], last["rows"][1], a) in whole:
            last["rows"][1] = b
        else:
            out.append({"file": k["file"], "rows": [first[1] if first else a, b]})
    return out


def jumps(craft, folder=None):
    """[(from, to, km, m/s)] JD UTC where the path we use jumps in position: solution jumps inside a file, and file joins
    that move the craft by over 10 m; and where two solutions meet in position but not in velocity (arc joins). [] for a craft with no check. 0 m/s where the check couldn't measure the velocity
    step (near Vesta and Ceres)."""
    flags = checked(craft, folder)
    if not flags:
        return []
    out = [(e["from"], e["to"], e["gapKm"], e.get("dvMs") or 0.0) for e in in_use(flags)[0]
           if {"solution-jump", "arc-join"} & set(e["flags"]) or ("file-join" in e["flags"] and e["gapKm"] > JUMP_KM)]
    if moved := flags.get("onDE440"):       # files made on older planets: the joins as they are on ours, and the conversion's own steps
        at = {q["at"] for q in moved["joins"]}
        out = [q for q in out if not (q[0] == q[1] and q[0] in at)] + [(q["at"], q["at"], q["gapKm"], q["dvMs"]) for q in moved["joins"] if q["gapKm"] > JUMP_KM]
        out += [(q["at"], q["at"], 0.0, q["leftMs"]) for f in moved["files"] for q in f["changes"] if q["leftMs"]]
    with open(os.path.join(folder or CHECKS, craft, "files.json")) as f:
        if json.load(f).get("pathOn") == "horizons":    # the path breaks where a file passes from one centre to another
            sec, z = dt.timedelta(seconds=1), flags.get("cleaned")
            at = [q for q in flags.get("horizonsPlanetJumps", []) if not z or q["at"] < z["from"]] + (z or {}).get("horizonsPlanetJumps", [])
            out += [((hf.utc(q["at"]) - sec).strftime("%Y-%m-%dT%H:%M:%SZ"), (hf.utc(q["at"]) + sec).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     q["servedKm"], 0.0) for q in at]
    for z in flags.get("horizonsOnly", []):
        if flags.get("cleaned") and z["from"] < flags["cleaned"]["to"]:
            out += [(e["from"], e["to"], e["gapKm"], e.get("dvMs") or 0.0) for e in z.get("events", [])
                    if "solution-jump" in e["flags"] and e["from"] >= flags["cleaned"]["to"]]
        else:
            out += [(e["from"], e["to"], e["gapKm"], e.get("dvMs") or 0.0) for e in z.get("events", []) if "solution-jump" in e["flags"]]
    return sorted((hf.jd_utc(hf.utc(a)), hf.jd_utc(hf.utc(b)), km, ms) for a, b, km, ms in out)


def calculated_gaps(craft, folder=None):
    """[(from, to)] UTC datetimes files.json leaves to our own flown path ("cleaned": "gaps" with "path": "calculated"): no
    row is read there, from a file or from Horizons, and no burn is looked for across them."""
    path = os.path.join(folder or CHECKS, craft, "files.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        man = json.load(f)
    return [(hf.utc(g["from"]), hf.utc(g["to"])) for g in (man.get("cleaned") or {}).get("gaps", []) if g.get("path") == "calculated"]


def burns(craft, folder=None, least=0.05):
    """The burns the check found in the path we use, of `least` m/s or more: [{jd0, jd1 (UTC), dvMs}]."""
    flags = checked(craft, folder)
    return [{"jd0": hf.jd_utc(hf.utc(e["from"])), "jd1": hf.jd_utc(hf.utc(e["to"])), "dvMs": e["dvMs"]}
            for e in (in_use(flags)[0] if flags else []) if {"possible-burn", "listed-burn"} & set(e["flags"]) and e["dvMs"] >= least]


def asteroid_states(craft, body, et):
    """An asteroid of the craft's check (files.json "smallBodies") at `et` (TDB seconds past J2000), from the mission's own
    path of it: its GM (km^3/s^2), positions and velocities, AU and AU/day, Sun-centred ecliptic J2000. NaN outside the file."""
    with open(manifest_path(craft)) as f:
        man = json.load(f)
    pl = C.with_small(craft, man, C.de_path(craft, man))
    p, v = pl.state_from_sun(body, np.asarray(et, float))
    e = math.radians(C.OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])
    p[np.isnan(v).any(axis=1)] = np.nan            # the file reader puts it far away there
    gm = next(b["gmKm3s2"] for b in man["smallBodies"] if b["name"] == body)
    return gm, p @ m.T / hf.AU_KM, v @ m.T / hf.AU_KM * hf.SEC_PER_DAY


def asteroid_fixes(craft, body, dates):
    """asteroid_states at `dates` (UTC datetimes) as rows of small_body_fixes.json: [jdUt, x, y, z, vx, vy, vz].
    Dates outside the file give no row."""
    _, p, v = asteroid_states(craft, body, [C.et_of(d) for d in dates])
    return [[hf.jd_utc(d), *map(float, a), *map(float, b)] for d, a, b in zip(dates, p, v) if not np.isnan(a).any()]


def daily(craft, start, stop, skip=()):
    """The path we use, a state a day at 0h TDB (the grid of tools/arc_fit.py's planets): (jd TDB, positions AU, velocities
    AU/day), Sun-centred ecliptic J2000. From the files; where none covers a day, from the Horizons rows we hold (no
    network). Days inside a flagged step, days with neither, and those inside `skip` ([(from, to)] UTC) are left out."""
    t0, t1 = (dt.datetime.fromisoformat(s[:10]) for s in (start, stop))
    et = np.array([(t0 - dt.datetime(2000, 1, 1, 12)).total_seconds() + 86400.0 * k for k in range((t1 - t0).days + 1)])
    pull = CleanPull(craft, "0") if has_files(craft) else HeldPull(craft, "0")
    x = pull.states(et)
    # A file's own row inside a burn's step is good (what can't be used there is the interpolation); inside a jump it isn't.
    broken = [(C.et_of(hf.utc(e["from"])), C.et_of(hf.utc(e["to"]))) for e in in_use(pull.flags)[0]
              if {"solution-jump", "misplaced-row", "rough-rows"} & set(e["flags"])]
    for i in np.where(np.isnan(x[:, 0]) & pull.covered(et))[0]:
        if not any(a - 1 < et[i] < b + 1 for a, b in broken):
            x[i] = pull.own_row(et[i])
    bare = np.array([i for i in np.where(~pull.covered(et))[0] if not (has_files(craft) and pull.in_hole(et[i]))], int)
    if len(bare):
        ht, hx = C.held_rows(int(pull.man["horizonsId"]), pull.man["horizonsRevised"])
        for i in bare:
            k = int(np.argmin(np.abs(ht - et[i]))) if len(ht) else 0
            if len(ht) and abs(ht[k] - et[i]) < 0.01:
                x[i] = hx[k]
    keep = ~np.isnan(x[:, 0])
    for a, b in skip:
        keep &= ~((et > C.et_of(a)) & (et < C.et_of(b)))
    e = math.radians(C.OBLIQUITY_J2000_DEG)
    m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])
    return 2451545.0 + et[keep] / 86400, x[keep, :3] @ m.T / hf.AU_KM, x[keep, 3:] @ m.T / hf.AU_KM * hf.SEC_PER_DAY


class CleanPull(hf.Pull):
    """A Pull filled from the checked files. `fromFile` holds the row keys that came from them."""

    def __init__(self, craft, target, centre="500@10", units="AU-D"):
        super().__init__(target, centre, units)
        if (centre, units) != ("500@10", "AU-D"):
            raise SystemExit("clean_record: Sun-centred AU and AU/day only")
        with open(manifest_path(craft)) as f:
            self.man = json.load(f)
        lost = [e["file"] for e in self.man["files"] if e.get("url") and not os.path.exists(local_path(craft, e))]
        if lost:
            raise SystemExit(f"clean_record: {', '.join(lost)} missing (tools/fetch_trajectory_files.py {craft})")
        self.flags, self.craft = checked(craft), craft
        spans = C.path_spans(craft, self.man)
        if self.man.get("pathOn") == "horizons":        # planet-centred parts on Horizons' planets, the ones we draw
            spans = C.on_horizons_planets(craft, spans)[0]
        self.spans = spans
        # The craft's own; a file made with another one names it. For the whole record, one that covers all of it (DE424,
        # OSIRIS-REx's, ends in January 2025).
        self.planets = next((p for p in map(C.planets_for, [C.de_path(craft, self.man)] + [q["de"] for q in reversed(spans)])
                             if p.covers(spans[0]["start"], spans[-1]["end"])), C.planets_for(C.de_path(craft, self.man)))
        self.runs = unbroken(*in_use(self.flags))
        self.up = C.et_of(hf.utc(self.man["liftoff"]["utc"])) if self.man.get("liftoff") else -math.inf
        self.cover = []                             # [(from, to)] ET, unbroken
        for q in spans:
            if self.cover and q["start"] - self.cover[-1][1] < 1:
                self.cover[-1][1] = max(self.cover[-1][1], q["end"])
            else:
                self.cover.append([q["start"], q["end"]])
        self.from_file, self.left_out, self.rough = set(), set(), set()
        self.holes = [(C.et_of(a), C.et_of(b)) for a, b in calculated_gaps(craft)]

    def covered(self, et):
        return np.any([(et >= a) & (et <= b) for a, b in self.cover], axis=0)

    def fetch(self, start, stop, step):
        n, unit = step.split()
        sec = int(n) * {"h": 3600, "d": 86400, "m": 60}[unit[0]]
        ds = [start + dt.timedelta(seconds=k * sec) for k in range(int((stop - start).total_seconds() // sec) + 1)]
        et = np.array([C.et_of(d) for d in ds])
        mine = self.covered(et)
        before = len(self.rows)
        if not mine.all() and any(a < stop and b > start for a, b in self.gaps()):
            held = set(self.rows)
            if self.header_text is None:
                self.header = None                  # let the first response give the real one
            super().fetch(start, stop, step)        # the same request as ever, so the archive answers it
            for k in [k for k in self.rows if k not in held]:
                t = C.et_of(self.rows[k][0])
                if self.covered(np.array([t]))[0] or self.in_hole(t):
                    del self.rows[k]
        if mine.any():
            i = np.where(mine)[0]
            x = self.states(et[i])
            # Between a file's own rows the velocity is only as good as the interpolation: near a perigee, metres a second
            # off next to a break. Kept for the path (the position is metres off at most), named for the burn search.
            wild = np.linalg.norm(x[:, 3:] - self.states(et[i], less=2)[:, 3:], axis=1) * 1000 > ROUGH_MS if sec < 3600 else np.zeros(len(i), bool)
            e = math.radians(C.OBLIQUITY_J2000_DEG)
            m = np.array([[1, 0, 0], [0, math.cos(e), math.sin(e)], [0, -math.sin(e), math.cos(e)]])     # to the ecliptic
            p, v = x[:, :3] @ m.T / hf.AU_KM, x[:, 3:] @ m.T / hf.AU_KM * hf.SEC_PER_DAY
            for k, a, b, z in zip(i, p, v, wild):
                key = round((ds[k] - hf.EPOCH).total_seconds() * 1000)
                if np.isnan(a[0]):
                    self.left_out.add(key)
                elif key not in self.rows:
                    self.rows[key] = (ds[k], hf.jd_utc(ds[k]), [float(q) for q in a], [float(q) for q in b])
                    self.from_file.add(key)
                    if z:
                        self.rough.add(key)
        self.header = {**(self.header or {}), "revised": self.man["horizonsRevised"], "fitThrough": self.fit_through()}
        if self.fetched is None:
            self.fetched = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        return len(self.rows) - before

    def states(self, et, less=0):
        """[n,6] km, km/s from the Sun, equatorial; NaN inside a flagged step. A file relative to Earth gets Earth's state
        from the planet file its check used."""
        out = np.full((len(et), 6), np.nan)
        for q in self.spans:
            m = np.where((et >= q["start"]) & (et <= q["end"]) & (et >= self.up))[0]
            if len(m):
                x = C.clean_states([q], {"stretches": [k for k in self.runs if k["file"] == q["name"]]}, et[m], less)
                if q["track"].centre != 10:
                    x += np.hstack(C.planets_for(q["de"]).state_from_sun(C.CENTRES[q["track"].centre], et[m]))
                good = ~np.isnan(x[:, 0])
                out[m[good]] = x[good] + (q["moved"].at(et[m[good]]) if q.get("moved") else 0)
        return out

    def own_row(self, et):
        """The row a file itself has at `et`, as states() gives it; NaN if none has one."""
        for q in self.spans:
            k = int(np.argmin(np.abs(q["track"].t - et)))
            if q["start"] <= et <= q["end"] and et >= self.up and abs(q["track"].t[k] - et) < 0.01:
                sun = 0 if q["track"].centre == 10 else np.hstack(C.planets_for(q["de"]).state_from_sun(C.CENTRES[q["track"].centre], np.array([et])))[0]
                return q["track"].x[k] + sun + (q["moved"].at([et])[0] if q.get("moved") else 0)
        return np.full(6, np.nan)

    def gaps(self):
        """The parts of the Horizons record no file covers, as UTC datetimes. Not those files.json leaves to a calculated path:
        there Horizons' rows aren't used."""
        far = dt.datetime(2100, 1, 1, tzinfo=dt.timezone.utc)
        ends = [b for _, b in self.cover]
        out = [(a, b) for a, b in zip(ends, [a for a, _ in self.cover[1:]] + [None]) if b is None or not self.in_hole((a + b) / 2)]
        return [(C.utc(a), far if b is None else C.utc(b)) for a, b in out]

    def in_hole(self, et):
        return any(a < et < b for a, b in self.holes)

    def is_rough(self, d):
        return round((d - hf.EPOCH).total_seconds() * 1000) in self.rough

    def is_approximate(self, d):
        """Whether a time is read from a file files.json calls approximate: no fit to tracking (Voyager 2's old path)."""
        t = C.et_of(d)
        q = next((s for s in reversed(self.spans) if s["start"] <= t <= s["end"]), None)
        return bool(q and next(e for e in self.man["files"] if e["name"] == q["name"]).get("approximate"))

    def is_file(self, d):
        return round((d - hf.EPOCH).total_seconds() * 1000) in self.from_file

    def seams(self):
        """Where one file takes over from the next: the check's own times inside the files, the header's after them."""
        own = [C.utc(q["start"]) for q in self.spans[1:]] + [C.utc(b) for _, b in self.cover]
        return sorted(set(own + [q for q in super().seams() if any(a < q < b for a, b in self.gaps())]))

    def fit_through(self):
        """The last day of tracking in what we read. Where reconstructions end, so does the tracking: what Horizons
        serves after them is a plan."""
        z = self.flags.get("cleaned")
        if z and not (self.man.get("cleaned") or {}).get("trackedAfter"):         # after the reconstructions Horizons serves a plan, unless files.json says it has newer tracking
            return (hf.utc(z["to"]) - dt.timedelta(days=1)).date().isoformat()
        return self.man["trackedThrough"]

    def file_source(self, sid):
        """The sources[] entry of the rows read from the files."""
        used = {s["name"] for s in self.spans}
        moved = {s["name"]: {"madeWith": e["madeWith"]["planets"], "movedTo": "DE440, tools/planet_tables.py: the file's states plus the move that "
                             "keeps the craft where it was from each planet"} for s in self.spans if s.get("moved") for e in self.man["files"] if e["name"] == s["name"]}
        files = [{"name": e["name"], "url": e["url"], "sha256": e["sha256"], "accessed": e["accessed"], **moved.get(e["name"], {}),
                  **({"approximate": e["approximate"]} if e.get("approximate") else {})}
                 for e in self.man["files"] if e.get("url") and e["name"] in used]
        planets = next(e for e in self.man["files"] if e.get("shared"))
        keys = sorted(self.from_file)
        text = "\n".join(json.dumps([k, self.rows[k][2], self.rows[k][3]]) for k in keys)
        return {"id": sid, "type": "spice", "target": self.target.strip("'"), "record": self.man["record"],
                "revision": self.man["horizonsRevised"], "fitThrough": self.fit_through(), "recordFitThrough": self.man["trackedThrough"], "producer": self.man["producer"],
                "files": files, "planets": {"name": planets["name"], "url": planets["url"], "sha256": planets["sha256"]},
                "check": f"data/horizons-check/{self.craft}/flags.json ({self.flags['tool']})",
                "how": "states of the mission's own files, interpolated only inside the stretches the check left unflagged "
                       "(tools/clean_record.py); turned from equatorial to ecliptic J2000 (84381.448 arcseconds), km to AU",
                "fetched": hf.iso(self.fetched), "rows": len(keys), "sha256": hashlib.sha256(text.encode()).hexdigest()}


class HeldPull(hf.Pull):
    """A Pull for a checked craft with no public file (Hayabusa): the Horizons rows we hold, the ones the check read, as
    received. They answer a request for steps no finer than they are; a finer one is asked for as usual."""
    time_type = "TDB"           # what the held tables were asked in (source_block)

    def __init__(self, craft, target, centre="500@10", units="AU-D"):
        super().__init__(target, centre, units)
        if (centre, units) != ("500@10", "AU-D"):
            raise SystemExit("clean_record: Sun-centred AU and AU/day only")
        with open(manifest_path(craft)) as f:
            self.man = json.load(f)
        self.flags, self.craft, self.held, self.used = checked(craft), craft, {}, {}
        for path, text, table in sorted(C.held_tables(int(self.man["horizonsId"]), self.man["horizonsRevised"]), key=lambda q: q[0]):
            for d, ut, x in table:
                t = d if ut else d - dt.timedelta(seconds=hf.tdb_minus_utc_s(d - dt.timedelta(seconds=69)))
                if any(x):                  # all zeros: a hole in Horizons' record
                    self.held.setdefault(round((t - hf.EPOCH).total_seconds() * 1000), (t, x, path, text))
        if not self.held:
            raise SystemExit(f"clean_record: no Horizons rows of {craft} held since {self.man['horizonsRevised']}")
        self.keys = np.array(sorted(self.held))

    def fetch(self, start, stop, step):
        n, unit = step.split()
        ms = int(n) * {"h": 3600, "d": 86400, "m": 60}[unit[0]] * 1000
        a, b = (round((d - hf.EPOCH).total_seconds() * 1000) for d in (start, stop))
        k = self.keys[(self.keys >= a - 100000) & (self.keys <= b)]       # a table on TDB runs 64 to 69 s ahead of UTC
        edge = lambda d, own: abs(d) <= ms + 100000 or own                 # noqa: E731  short of the asked end only where the record ends
        if not len(k) or (len(k) > 1 and np.diff(k).max() > ms + 1) or not edge(k[0] - a, k[0] == self.keys[0]) or not edge(b - k[-1], k[-1] == self.keys[-1]):
            return super().fetch(start, stop, step)
        before = len(self.rows)
        for q in k:
            t, x, path, text = self.held[int(q)]
            self.rows.setdefault(int(q), (t, hf.jd_utc(t), x[:3], x[3:]))
            if path not in self.used:
                self.used[path] = text
                self.texts.append(text)
                got = dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).replace(microsecond=0)
                self.fetched = got if self.fetched is None else max(self.fetched, got)
        self.header_text = self.header_text or self.texts[0].split("$$SOE")[0]
        self.header = {**(self.header or {}), "revised": self.man["horizonsRevised"], "fitThrough": self.man["trackedThrough"]}
        return len(self.rows) - before

    def states(self, et):
        """No file has a state (daily() takes the held rows)."""
        return np.full((len(et), 6), np.nan)

    def covered(self, et):
        return np.zeros(len(et), bool)

    def kernels(self):
        return [n for z in self.man.get("servedOnly", []) for n in z.get("names", [])] or super().kernels()

    def seams(self):
        """Where one file takes over from the next: the joins the check lists (TDB, as Horizons' header gives them)."""
        return [hf.utc_of_tdb_jd(hf.jd_utc(hf.utc(t))) for z in self.man.get("servedOnly", []) for t in z.get("joins", [])] or super().seams()


def record_pull(craft, target):
    return CleanPull(craft, target) if has_files(craft) else HeldPull(craft, target)
