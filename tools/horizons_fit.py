#!/usr/bin/env python3
"""Shared code for the schema-2 Horizons tools (docs/v2-port-plan.md §7, §8;
data/README.md "Flight file schema 2").

Used by tools/pull_horizons.py (the writer, H2') and tools/check_schema2.py.
tools/fit_horizons_path.py (the H1 report) keeps its own copies of the older
helpers, which assume the TDB clock reading; everything here is on UTC.

What lives here:
- Horizons vector queries on **UTC** (`TIME_TYPE=UT`), with the exact query,
  the response header (revision, fit-to-tracking line, trajectory kernels)
  and a sha256 over the raw responses, so a fix can name what it came from.
  Cached in tools/.cache/horizons/ (git-ignored) by the same key scheme as
  fit_horizons_path.py.
- UTC -> TDB (leap-second table + the two-term TDB-TT series), so every fix
  stores both `t` (UTC) and `tdbJd`.
- Two-body maths for any centre: universal-variable Kepler propagation
  (elliptic and hyperbolic) and a zero-revolution Lambert solver that picks
  the branch the way the engine does (engine/multileg.js getSolvedLeg: the
  prograde sweep, from the z of r1 x r2).
- The §7.1 error measures (radial / along / cross, timing, speed) and the
  §7.2 forward horizon.
- The dirty-tree guard: writers refuse --write when engine/ or tools/ has
  uncommitted changes, and record the HEAD commit (data/README.md rules).
"""

import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess

import numpy as np

import fit_horizons_path as h1   # hz_get (cache, back-off), parse_header, run_engine

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
AU_KM = 149597870.7
SEC_PER_DAY = 86400.0
J2000_JD = 2451545.0
EPOCH = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)

# GM (km^3/s^2): the engine's own values (engine/constants.js), so the
# arcs placed here are the arcs the engine draws. Titan from JPL SSD
# (sat441: 8978.14 km^3/s^2); the engine has no Titan GM (Huygens fixes only).
# Mercury: engine/constants.js. Moon: DE440 (the engine has no separate Moon GM).
GM_KM3_S2 = {"Sun": 1.32712440018e11, "Mercury": 2.2032e4, "Venus": 3.24859e5, "Earth": 3.986004418e5,
             "Moon": 4902.800118, "Mars": 4.282837e4, "Jupiter": 1.26686534e8, "Saturn": 3.7931187e7, "Titan": 8978.14,
             "Uranus": 5.793951e6, "Neptune": 6.836529e6, "Pluto": 975.5}
HZ_CENTRE = {"Sun": "500@10", "Saturn": "500@699", "Titan": "500@606", "Mercury": "500@199", "Moon": "500@301",
             "Venus": "500@299", "Earth": "500@399", "Mars": "500@499", "Jupiter": "500@599", "Uranus": "500@799",
             "Neptune": "500@899", "Pluto": "500@999"}
HZ_BODY = {"Mercury": "199", "Venus": "299", "Earth": "399", "Moon": "301", "Jupiter": "599", "Saturn": "699",
           "Titan": "606", "Mars": "499", "Uranus": "799", "Neptune": "899", "Pluto": "999"}
# Mean radii (km): IAU WGCCRE 2015 (Archinal et al. 2018) for Mercury, the Moon, Mars, Uranus, Neptune, and Pluto.
RADIUS_KM = {"Mercury": 2439.4, "Venus": 6051.8, "Earth": 6371.0, "Moon": 1737.4, "Jupiter": 69911.0,
             "Saturn": 58232.0, "Titan": 2574.7, "Mars": 3389.5, "Uranus": 25362.0, "Neptune": 24622.0, "Pluto": 1188.3}

def soi_km(body, sun_dist_km):
    """Laplace sphere of influence (km) of a body at sun_dist_km from the Sun
    (engine/constants.js computeSOIAU). The Moon's is about Earth, at its mean
    distance (384,400 km)."""
    if body == "Moon":
        return 384400.0 * (GM_KM3_S2["Moon"] / GM_KM3_S2["Earth"]) ** 0.4
    return sun_dist_km * (GM_KM3_S2[body] / GM_KM3_S2["Sun"]) ** 0.4


# TAI-UTC (s) from each date on (IERS Bulletin C). Covers 1972 onward.
LEAP_SECONDS = [
    (dt.date(1972, 1, 1), 10), (dt.date(1972, 7, 1), 11), (dt.date(1973, 1, 1), 12), (dt.date(1974, 1, 1), 13),
    (dt.date(1975, 1, 1), 14), (dt.date(1976, 1, 1), 15), (dt.date(1977, 1, 1), 16), (dt.date(1978, 1, 1), 17),
    (dt.date(1979, 1, 1), 18), (dt.date(1980, 1, 1), 19), (dt.date(1981, 7, 1), 20), (dt.date(1982, 7, 1), 21),
    (dt.date(1983, 7, 1), 22), (dt.date(1985, 7, 1), 23), (dt.date(1988, 1, 1), 24), (dt.date(1990, 1, 1), 25),
    (dt.date(1991, 1, 1), 26), (dt.date(1992, 7, 1), 27), (dt.date(1993, 7, 1), 28), (dt.date(1994, 7, 1), 29),
    (dt.date(1996, 1, 1), 30), (dt.date(1997, 7, 1), 31), (dt.date(1999, 1, 1), 32), (dt.date(2006, 1, 1), 33),
    (dt.date(2009, 1, 1), 34), (dt.date(2012, 7, 1), 35), (dt.date(2015, 7, 1), 36), (dt.date(2017, 1, 1), 37),
]


# ------------------------------------------------------------------ time
def utc(s):
    """ISO string ('2004-07-01', '...T02:38:00Z') -> aware UTC datetime."""
    s = s.rstrip("Z")
    d = dt.datetime.fromisoformat(s if "T" in s else s + "T00:00:00")
    return d.replace(tzinfo=dt.timezone.utc)


def iso(d):
    """Aware datetime -> '1998-04-26T13:44:00Z' (seconds kept, no fraction
    unless there is one)."""
    d = d.astimezone(dt.timezone.utc)
    if d.microsecond:
        return d.strftime("%Y-%m-%dT%H:%M:%S.%f").rstrip("0") + "Z"
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def jd_utc(d):
    return (d - EPOCH).total_seconds() / SEC_PER_DAY + J2000_JD


def dt_of_jd_utc(jd):
    # Round to the millisecond: Horizons' JDUT column has ~10 microsecond
    # resolution, and the grid instants are whole minutes anyway.
    d = EPOCH + dt.timedelta(days=jd - J2000_JD)
    return d.replace(microsecond=int(round(d.microsecond / 1000.0)) * 1000 % 1000000) + \
        (dt.timedelta(seconds=1) if round(d.microsecond / 1000.0) == 1000 else dt.timedelta(0))


def tai_minus_utc(d):
    day = d.date()
    out = None
    for start, n in LEAP_SECONDS:
        if day >= start:
            out = n
    if out is None:
        raise ValueError(f"no leap-second entry for {d} (table starts 1972)")
    return out


def tdb_minus_utc_s(d):
    """TDB - UTC (s): leap seconds + 32.184 s (TT - TAI) + the periodic
    TDB - TT term (two-term series, good to ~30 microseconds)."""
    jd = jd_utc(d)
    g = math.radians(357.53 + 0.98560028 * (jd - J2000_JD))
    return tai_minus_utc(d) + 32.184 + 0.001657 * math.sin(g) + 0.000014 * math.sin(2 * g)


def tdb_jd(d):
    return jd_utc(d) + tdb_minus_utc_s(d) / SEC_PER_DAY


def utc_of_tdb_jd(jd):
    """TDB JD -> aware UTC datetime (inverse of tdb_jd; one correction step,
    good to microseconds except across a leap second)."""
    d = EPOCH + dt.timedelta(days=jd - J2000_JD)
    return d - dt.timedelta(seconds=tdb_minus_utc_s(d))


def engine_days(d):
    """The engine's time argument: days since J2000 on the UTC clock
    (engine/time.js parses catalog dates as UTC)."""
    return (d - EPOCH).total_seconds() / SEC_PER_DAY


# ------------------------------------------------------------------ Horizons
def vector_query(target, centre, start, stop, step, units="AU-D"):
    """The exact Horizons API parameters for a UTC vector table (pos + vel,
    ecliptic J2000). start/stop are aware UTC datetimes."""
    return {"COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'{centre}'",
            "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000", "VEC_TABLE": "2",
            "OUT_UNITS": units, "CSV_FORMAT": "YES", "OBJ_DATA": "YES", "TIME_TYPE": "UT",
            "START_TIME": f"'{start:%Y-%m-%d %H:%M}'", "STOP_TIME": f"'{stop:%Y-%m-%d %H:%M}'",
            "STEP_SIZE": f"'{step}'"}


class Pull:
    """Accumulates every Horizons response one source block is built from:
    rows by UTC instant, the raw texts (for the sha256), the header."""

    def __init__(self, target, centre, units):
        self.target, self.centre, self.units = target, centre, units
        self.rows = {}         # ms since epoch -> (datetime, jdut, [pos], [vel])
        self.texts = []
        self.header = None
        self.header_text = None
        self.zero = []
        self.fetched = None

    def fetch(self, start, stop, step):
        """Fetch [start, stop] at step, clipped to coverage. Returns the
        number of rows added."""
        p = vector_query(self.target, self.centre, start, stop, step, self.units)
        text = h1.hz_get(p)
        if "$$SOE" not in text:
            pr = re.search(r"prior to A\.D\. (\d{4}-[A-Z]{3}-\d{2} [\d:.]+)", text)
            af = re.search(r"after A\.D\. (\d{4}-[A-Z]{3}-\d{2} [\d:.]+)", text)
            n, unit = step.split()
            sec = int(n) * {"h": 3600, "d": 86400, "m": 60}[unit[0]]
            if pr:
                first = h1._hz_time(pr.group(1)).replace(tzinfo=dt.timezone.utc) + dt.timedelta(minutes=1)
                first = start + dt.timedelta(seconds=math.ceil((first - start).total_seconds() / sec) * sec)
                if first < stop:
                    return self.fetch(first, stop, step)
                return 0
            if af:
                last = h1._hz_time(af.group(1)).replace(tzinfo=dt.timezone.utc) - dt.timedelta(minutes=1)
                last = start + dt.timedelta(seconds=math.floor((last - start).total_seconds() / sec) * sec)
                if last > start:
                    return self.fetch(start, last, step)
                return 0
            raise h1.HorizonsUnavailable(f"Horizons gave no vectors for {self.target}:\n{text[-600:]}")
        self.texts.append(text)
        if self.header is None:
            self.header = h1.parse_header(text)
            self.header_text = text.split("$$SOE")[0]
        if self.fetched is None:
            self.fetched = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        added = 0
        for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            jd = float(p[0])
            st = [float(v) for v in p[2:8]]
            if not any(st):
                self.zero.append(jd)
                continue
            # The instant from the calendar column ("A.D. 1998-Apr-26
            # 13:44:00.0000"), exact to the stated digits.
            cal = p[1].replace("A.D. ", "").strip()
            d = dt.datetime.strptime(cal.split(".")[0], "%Y-%b-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
            frac = cal.split(".")[1] if "." in cal else "0"
            d += dt.timedelta(microseconds=round(float("0." + frac) * 1e6))
            key = round((d - EPOCH).total_seconds() * 1000)
            if key not in self.rows:
                self.rows[key] = (d, jd, st[:3], st[3:])
                added += 1
        return added

    def arrays(self, since=None, until=None):
        keys = sorted(k for k in self.rows if (since is None or self.rows[k][0] >= since)
                      and (until is None or self.rows[k][0] <= until))
        ds = [self.rows[k][0] for k in keys]
        jd = np.array([jd_utc(d) for d in ds])
        pos = np.array([self.rows[k][2] for k in keys], float)
        vel = np.array([self.rows[k][3] for k in keys], float)
        return ds, jd, pos, vel

    def sha256(self):
        hsh = hashlib.sha256()
        for t in self.texts:
            hsh.update(t.encode("utf-8"))
        return hsh.hexdigest()

    def kernel_table(self):
        """Trajectory-segment table from the header, both layouts Horizons
        uses ('name start stop' and 'name start to stop'), times TDB."""
        out = []
        for m in re.finditer(r"^\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s+(?:to\s+)?"
                             r"(\d{4}-[A-Z][a-z]{2}-\d{2}(?: \d{2}:\d{2})?)\s*$", self.header_text or "", re.M):
            out.append({"name": m.group(1), "start": m.group(2), "stop": m.group(3)})
        return out

    def kernels(self):
        return [k["name"] for k in self.kernel_table()]

    def seams(self):
        """Kernel boundaries as UTC datetimes (the table is in TDB; the
        ~1 min difference is ignored: seams only steer fix placement)."""
        out = []
        rows = self.kernel_table()
        for prev, k in zip(rows, rows[1:]):
            # a start after its own stop is a typing error in the header (New Horizons' second file: 2007-Dec-31
            # for 2006-Dec-31): the file before it ends there
            start = k["start"] if h1._hz_time(k["start"]) <= h1._hz_time(k["stop"]) else prev["stop"]
            out.append(h1._hz_time(start).replace(tzinfo=dt.timezone.utc))
        return out


# ------------------------------------------------------------------ two-body
def _stumpff_arr(z):
    z = np.asarray(z, float)
    C = np.empty_like(z)
    S = np.empty_like(z)
    pos = z > 1e-6
    neg = z < -1e-6
    mid = ~(pos | neg)
    s = np.sqrt(z[pos])
    C[pos] = (1 - np.cos(s)) / z[pos]
    S[pos] = (s - np.sin(s)) / s ** 3
    s = np.sqrt(-z[neg])
    C[neg] = (np.cosh(s) - 1) / -z[neg]
    S[neg] = (np.sinh(s) - s) / s ** 3
    zm = z[mid]
    C[mid] = 0.5 - zm / 24 + zm * zm / 720
    S[mid] = 1 / 6 - zm / 120 + zm * zm / 5040
    return C, S


def propagate(r0, v0, dts, mu):
    """Two-body states from (r0, v0) after dts (array, same time unit as mu),
    universal variables: any conic. Kepler's equation in chi is solved by
    Newton safeguarded with a bracket (F is increasing in chi, dF/dchi = r),
    so far-out hyperbolic arcs can't diverge. Returns (pos, vel) (n, 3)."""
    r0 = np.asarray(r0, float)
    v0 = np.asarray(v0, float)
    dts = np.atleast_1d(np.asarray(dts, float))
    rn = np.linalg.norm(r0)
    vr0 = r0 @ v0 / rn
    alpha = 2.0 / rn - (v0 @ v0) / mu
    sq = math.sqrt(mu)
    k1 = rn * vr0 / sq
    k2 = 1 - alpha * rn

    def FandR(chi):
        z = alpha * chi * chi
        C, S = _stumpff_arr(z)
        F = k1 * chi * chi * C + k2 * chi ** 3 * S + rn * chi - sq * dts
        r = chi * chi * C + k1 * chi * (1 - z * S) + rn * (1 - z * C)
        return F, r

    sgn = np.where(dts >= 0, 1.0, -1.0)
    with np.errstate(all="ignore"):
        # Bracket: chi has the sign of dt; grow |hi| by doubling from a
        # small start until F changes sign (never overshoots by > 2x).
        lo = np.zeros_like(dts)
        hi = sgn * np.maximum(sq * np.abs(dts) / max(rn, 1e-300), 1e-12)
        for _ in range(200):
            F, _ = FandR(hi)
            need = (sgn * F < 0) & np.isfinite(F)
            if not need.any():
                break
            lo = np.where(need, hi, lo)
            hi = np.where(need, hi * 2, hi)
        chi = 0.5 * (lo + hi)
        a_, b_ = np.minimum(lo, hi), np.maximum(lo, hi)
        for _ in range(200):
            F, r = FandR(chi)
            b_ = np.where(F > 0, chi, b_)
            a_ = np.where(F <= 0, chi, a_)
            nxt = chi - F / r
            bad = ~np.isfinite(nxt) | (nxt <= a_) | (nxt >= b_)
            nxt = np.where(bad, 0.5 * (a_ + b_), nxt)
            done = np.abs(nxt - chi) <= 1e-13 * np.maximum(1.0, np.abs(chi))
            chi = nxt
            if done.all():
                break
        z = alpha * chi * chi
        C, S = _stumpff_arr(z)
        f = 1 - chi * chi / rn * C
        g = dts - chi ** 3 / sq * S
        pos = np.outer(f, r0) + np.outer(g, v0)
        rr = np.linalg.norm(pos, axis=1)
        fd = sq / (rr * rn) * (alpha * chi ** 3 * S - chi)
        gd = 1 - chi * chi / rr * C
        vel = np.outer(fd, r0) + np.outer(gd, v0)
    return pos, vel


def lambert(r1, r2, tof, mu, short=None):
    """Zero-revolution universal-variable Lambert. Branch: as the engine
    picks it (prograde sweep from the z of r1 x r2) unless `short` is given
    (True = transfer angle under 180 deg). Returns v1."""
    r1 = np.asarray(r1, float)
    r2 = np.asarray(r2, float)
    r1n, r2n = np.linalg.norm(r1), np.linalg.norm(r2)
    cosd = float(r1 @ r2) / (r1n * r2n)
    if short is None:
        short = (r1[0] * r2[1] - r1[1] * r2[0]) >= 0
    A = (1 if short else -1) * math.sqrt(max(r1n * r2n * (1 + cosd), 0.0))
    sq = math.sqrt(mu)

    def tof_of(z):
        C, S = h1._stumpff(z)
        y = r1n + r2n + A * (z * S - 1) / math.sqrt(C)
        if y < 0:
            return None
        chi = math.sqrt(y / C)
        return (chi ** 3 * S + A * math.sqrt(y)) / sq

    zpole = 4 * math.pi ** 2
    t0 = tof_of(0.0)
    if t0 is not None and t0 < tof:
        lo, k = 0.0, 1
        while True:
            hi = zpole * (1 - 0.5 ** k)
            th = tof_of(hi)
            if th is not None and th > tof:
                break
            lo = hi
            k += 1
            if k > 60:
                raise ValueError("lambert: no bracket (beyond zero-rev)")
    else:
        hi, lo = 0.0, -1.0
        while True:
            tl = tof_of(lo)
            if tl is None:
                bad, good = lo, hi
                for _ in range(100):
                    m = (bad + good) / 2
                    if tof_of(m) is None:
                        bad = m
                    else:
                        good = m
                lo = good
                break
            if tl < tof:
                break
            hi = lo
            lo *= 2
            if lo < -1e7:
                raise ValueError("lambert: no bracket")
    for _ in range(300):
        m = (lo + hi) / 2
        tm = tof_of(m)
        if tm is None or tm < tof:
            lo = m
        else:
            hi = m
        if hi - lo < 1e-15 * max(1.0, abs(m)):
            break
    z = (lo + hi) / 2
    C, S = h1._stumpff(z)
    y = r1n + r2n + A * (z * S - 1) / math.sqrt(C)
    f = 1 - y / r1n
    g = A * math.sqrt(y / mu)
    return (r2 - f * r1) / g


def sweep_deg(r1, r2):
    """Prograde sweep angle (deg) from r1 to r2, as the engine measures it."""
    c = float(np.dot(r1, r2)) / (np.linalg.norm(r1) * np.linalg.norm(r2))
    a = math.degrees(math.acos(max(-1.0, min(1.0, c))))
    return a if (r1[0] * r2[1] - r1[1] * r2[0]) >= 0 else 360 - a


# ------------------------------------------------------------------ bounds
class Bounds:
    """§7.1 bounds. Lengths in km, speeds in km/s. `floor_km` is the source
    accuracy floor (no bound tighter than this)."""

    def __init__(self, rel_pos=1e-5, timing_s=60.0, rel_vel=1e-3, floor_km=1.0, floor_kms=1e-6,
                 mode="rel", shape_km=1000.0, enc_frac=0.02, enc_floor_km=10.0):
        """mode "rel": position within rel_pos * r (distance from the centre), timing within
        timing_s. mode "event" (2026-12-21 trial): timing (along the path) within timing_s;
        shape (radial and out-of-plane, the part where the paths differ) within shape_km;
        inside an encounter (sample with a body distance) the whole error within
        max(enc_frac * distance to the body, enc_floor_km)."""
        self.rel_pos, self.timing_s, self.rel_vel = rel_pos, timing_s, rel_vel
        self.floor_km, self.floor_kms = floor_km, floor_kms
        self.mode, self.shape_km, self.enc_frac, self.enc_floor_km = mode, shape_km, enc_frac, enc_floor_km

    def as_json(self):
        if self.mode == "event":
            return {"mode": "event", "status": "beta",
                    "review": "adopted as a beta 2026-12-21 (docs/fit-reports/audit-bounds.md §4): reconsider if paths "
                              "drift too far out of position with it",
                    "timingS": self.timing_s, "shapeKm": self.shape_km,
                    "encounter": {"fracOfBodyDistance": self.enc_frac, "floorKm": self.enc_floor_km},
                    "relVel": self.rel_vel, "floor": "source"}
        return {"relPos": self.rel_pos, "timingS": self.timing_s, "relVel": self.rel_vel,
                "floorKm": self.floor_km, "floor": "source"}


def errors(tp, tv, mp, mv):
    """Model minus truth (km, km/s inputs), split on the true state's frame.
    Returns dict of arrays: tot, radial, along, cross (km), timing (s,
    + = model ahead), dspeed (km/s, signed), dv (km/s, vector), speed."""
    d = mp - tp
    vn = np.linalg.norm(tv, axis=1)
    vhat = tv / vn[:, None]
    h = np.cross(tp, tv)
    hhat = h / np.linalg.norm(h, axis=1)[:, None]
    rhat = np.cross(vhat, hhat)
    along = np.einsum("ij,ij->i", d, vhat)
    return {"tot": np.linalg.norm(d, axis=1), "radial": np.einsum("ij,ij->i", d, rhat), "along": along,
            "cross": np.einsum("ij,ij->i", d, hhat), "timing": along / vn,
            "dspeed": np.linalg.norm(mv, axis=1) - vn, "dv": np.linalg.norm(mv - tv, axis=1), "speed": vn}


def ratio(err, r_km, bounds, speed_on, enc_km=None):
    """Worst-bound ratio per sample (<= 1 means within every bound).
    speed_on: bool array, False where the speed bound is relaxed (flyby
    zones, burn windows). enc_km: distance to the encounter body per sample
    (inf outside encounters), for mode "event"."""
    if getattr(bounds, "mode", "rel") == "event":
        rt = np.abs(err["timing"]) / bounds.timing_s
        rs = np.hypot(err["radial"], err["cross"]) / bounds.shape_km
        rp = np.maximum(rt, rs)
        if enc_km is not None:
            inside = np.isfinite(enc_km)
            re = err["tot"] / np.maximum(bounds.enc_frac * np.where(inside, enc_km, 1.0), bounds.enc_floor_km)
            rp = np.where(inside, np.maximum(rp, re), rp)
        rv = err["dv"] / np.maximum(bounds.rel_vel * err["speed"], bounds.floor_kms)
        return np.maximum(rp, np.where(speed_on, rv, 0.0))
    rp = err["tot"] / np.maximum(bounds.rel_pos * r_km, bounds.floor_km)
    rt = np.abs(err["timing"]) / np.maximum(bounds.timing_s, bounds.floor_km / err["speed"])
    rv = err["dv"] / np.maximum(bounds.rel_vel * err["speed"], bounds.floor_kms)
    return np.maximum(np.maximum(rp, rt), np.where(speed_on, rv, 0.0))


class Track:
    """A truth track in one centre's frame, converted to km and km/s, with
    engine-compatible two-body arcs between samples."""

    def __init__(self, ds, pos, vel, units, centre, branch="engine"):
        """branch: 'engine' picks the Lambert branch the engine draws (legs);
        'truth' follows the true motion (fixes-only tracks, any inclination)."""
        self.branch = branch
        self.enc_km = None        # distance to the encounter body per sample (inf outside), bound mode "event"
        self.ds = list(ds)
        self.t = np.array([engine_days(d) for d in ds])          # days
        self.ts = self.t * SEC_PER_DAY                             # seconds
        if units == "AU-D":
            self.p = np.asarray(pos) * AU_KM
            self.v = np.asarray(vel) * AU_KM / SEC_PER_DAY
        else:
            self.p = np.asarray(pos, float)
            self.v = np.asarray(vel, float)
        self.mu = GM_KM3_S2[centre]
        self.r = np.linalg.norm(self.p, axis=1)
        self.n = len(self.ds)

    def arc(self, i, j):
        """Lambert arc i -> j: (v1 at i, v2 at j, model pos/vel at i+1..j-1)."""
        tof = self.ts[j] - self.ts[i]
        short = None
        if self.branch == "truth":
            short = float(np.cross(self.p[i], self.p[j]) @ np.cross(self.p[i], self.v[i])) >= 0
        v1 = lambert(self.p[i], self.p[j], tof, self.mu, short)
        dts = np.append(self.ts[i + 1:j] - self.ts[i], tof)
        mp, mv = propagate(self.p[i], v1, dts, self.mu)
        return v1, mv[-1], mp[:-1], mv[:-1]

    def arc_ratio(self, i, j, bounds, speed_on, max_sweep=150.0):
        """(worst ratio, index of the worst sample, err dict) for arc i->j."""
        if j - i < 2:
            return 0.0, None, None
        if sweep_deg(self.p[i], self.p[j]) > max_sweep and self.mu == GM_KM3_S2["Sun"]:
            return math.inf, (i + j) // 2, None
        try:
            _, _, mp, mv = self.arc(i, j)
        except (ValueError, ZeroDivisionError, FloatingPointError):
            return math.inf, (i + j) // 2, None
        sl = slice(i + 1, j)
        e = errors(self.p[sl], self.v[sl], mp, mv)
        rr = ratio(e, self.r[sl], bounds, speed_on[sl], None if self.enc_km is None else self.enc_km[sl])
        if not np.all(np.isfinite(rr)):
            return math.inf, (i + j) // 2, e
        k = int(np.argmax(rr))
        return float(rr[k]), i + 1 + k, e

    def horizon(self, i, bounds, speed_on, max_days=800.0):
        """§7.2 check 3: propagate the true state at i forward (two-body
        about this track's centre) and return (last index still within
        every bound, horizon in days to the first breach; max_days if
        none within the window)."""
        tmax = self.t[i] + max_days
        j1 = int(np.searchsorted(self.t, tmax, side="right"))
        if j1 <= i + 1:
            return min(i + 1, self.n - 1), max_days
        dts = self.ts[i + 1:j1] - self.ts[i]
        with np.errstate(all="ignore"):   # far-out hyperbolic samples overflow: count as a breach
            try:
                mp, mv = propagate(self.p[i], self.v[i], dts, self.mu)
            except (ValueError, FloatingPointError):
                return i + 1, 0.0
            sl = slice(i + 1, j1)
            e = errors(self.p[sl], self.v[sl], mp, mv)
            rr = ratio(e, self.r[sl], bounds, speed_on[sl], None if self.enc_km is None else self.enc_km[sl])
        bad = np.nonzero(~(rr <= 1.0))[0]
        if len(bad) == 0:
            return j1 - 1, float(self.t[j1 - 1] - self.t[i]) if j1 - 1 > i else max_days
        k = int(bad[0])
        last_ok = i + k            # index i+1+k breaks; i+k is the last good one
        return max(last_ok, i + 1), float(self.t[i + 1 + k] - self.t[i])


def place_fixes(track, anchors, bounds, speed_on, max_sweep=150.0, log=None):
    """Fix placement on one track (§7.1 refine/thin, §7.2 horizons):
    1. between consecutive anchors, walk forward and make each arc as long
       as the bounds allow (galloping + binary search on the end sample;
       the forward horizon from the arc's start is the first trial length,
       since a two-ended arc holds at least that long, plan §7.2);
    2. refine: split any arc that still breaks a bound at its worst sample;
    3. thin: drop a non-anchor fix if the merged arc stays within bounds.
    Returns (sorted fix indices, {index: horizonDays})."""
    anchors = sorted(set(int(a) for a in anchors))
    horizons = {}

    def ok(i, j):
        return track.arc_ratio(i, j, bounds, speed_on, max_sweep)[0] <= 1

    pts = [anchors[0]]
    for a, b in zip(anchors, anchors[1:]):
        i = a
        while i < b:
            if ok(i, b):
                j = b
            else:
                h_idx, hd = track.horizon(i, bounds, speed_on)
                horizons[i] = hd
                lo = i + 1                        # always acceptable (no interior samples)
                trial = min(max(h_idx, i + 2), b - 1)
                # Gallop out from the horizon, then bisect.
                if ok(i, trial):
                    lo = trial
                    step = max(trial - i, 1)
                    hi = b
                    while lo + step < b:
                        if ok(i, lo + step):
                            lo += step
                            step *= 2
                        else:
                            hi = lo + step
                            break
                else:
                    hi = trial
                while hi - lo > 1:
                    m = (lo + hi) // 2
                    if ok(i, m):
                        lo = m
                    else:
                        hi = m
                j = lo
            pts.append(j)
            i = j

    def refine(pts):
        out = list(pts)
        changed = True
        while changed:
            changed = False
            new = [out[0]]
            for a, b in zip(out, out[1:]):
                rr, k, _ = track.arc_ratio(a, b, bounds, speed_on, max_sweep)
                if rr > 1 and k is not None and a < k < b:
                    new += [k, b]
                    changed = True
                else:
                    new.append(b)
            out = new
        return out

    pts = refine(sorted(set(pts)))
    anchor_set = set(anchors)
    changed = True
    while changed:
        changed = False
        k = 1
        while k < len(pts) - 1:
            if pts[k] not in anchor_set and ok(pts[k - 1], pts[k + 1]):
                del pts[k]
                changed = True
            else:
                k += 1
    for i in pts:
        if i not in horizons:
            horizons[i] = track.horizon(i, bounds, speed_on)[1]
    if log:
        log(f"  {len(pts)} fixes ({len(anchors)} anchors)")
    return pts, horizons


# ------------------------------------------------------------------ git
def git_head_and_clean(paths=("engine", "tools")):
    """(HEAD short sha, list of dirty paths under `paths`)."""
    head = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()
    st = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=ROOT, capture_output=True,
                        text=True, check=True).stdout
    # Untracked symlinks (a worktree linking tools/.venv, tools/.cache to
    # the main checkout) are not code.
    dirty = [ln for ln in st.splitlines() if ln.strip()
             and not (ln.startswith("?? ") and os.path.islink(os.path.join(ROOT, ln[3:].rstrip("/"))))]
    return head, dirty


def engine_version():
    with open(os.path.join(ROOT, "engine", "VERSION")) as f:
        return f.read().strip()


def dumps_compact(obj):
    """indent=2, but any array of scalars (a position, a fix row) on one
    line: readable diffs, a fraction of the plain indent=2 size."""
    import re
    s = json.dumps(obj, indent=2, ensure_ascii=False)
    string = r'"(?:[^"\\]|\\.)*"'
    scalar = r'(?:-?\d[\d.eE+-]*|' + string + r'|true|false|null)'
    # a string is matched first and kept as it is, brackets and commas in its text included
    pat = re.compile(string + r'|\[\s*(' + scalar + r'(?:\s*,\s*' + scalar + r')*)\s*\]')
    return pat.sub(lambda m: m[0] if m[1] is None else "[" + ", ".join(re.findall(scalar, m[1])) + "]", s)


def write_json(path, obj):
    """Flight files: indent=2 with scalar arrays inline (dumps_compact), UTF-8."""
    text = dumps_compact(obj)
    assert json.loads(text) == obj
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
        f.write("\n")


# Schema-2 fix storage (data/README.md): rows under `fixColumns`, not one
# object per fix; keys outside the columns (D2 `history`) go in `fixExtras`
# by fix id. The values themselves are Horizons' own, unaltered.
FIX_COLUMNS = ["id", "t", "tdbJd", "x", "y", "z", "vx", "vy", "vz", "source", "kind"]


def pack_fixes(fixes):
    rows, extras = [], {}
    for f in fixes:
        rows.append([f["id"], f["t"], f["tdbJd"], *f["pos"], *f["vel"], f["source"], f["kind"]])
        ex = {k: v for k, v in f.items() if k not in ("id", "t", "tdbJd", "pos", "vel", "source", "kind")
              and v not in ([], {}, None)}
        if ex:
            extras[f["id"]] = ex
    return rows, extras


def unpack_fixes(raw):
    """A flight's fixes as objects ({id, t, tdbJd, pos, vel, source, kind,
    ...extras}), from the row form (or the older object form)."""
    fx = raw.get("fixes") or []
    if not fx or isinstance(fx[0], dict):
        return [dict(f) for f in fx]
    cols = raw.get("fixColumns") or FIX_COLUMNS
    if cols != FIX_COLUMNS:
        raise ValueError(f"unknown fixColumns {cols}")
    extras = raw.get("fixExtras") or {}
    out = []
    for r in fx:
        f = {"id": r[0], "t": r[1], "tdbJd": r[2], "pos": r[3:6], "vel": r[6:9], "source": r[9], "kind": r[10]}
        f.update(extras.get(r[0], {}))
        out.append(f)
    return out


def detect_burns(jd, pos, vel, quiet_mask, min_ms, seams_jd, zone_mask):
    """fit_horizons_path.detect_burns on any conic (heliocentric AU, AU/day):
    the velocity left after two-body propagation between consecutive
    Horizons states, merged into events and classified seam / near planet /
    continuous / impulsive (a candidate manoeuvre). Returns (events,
    residual floor m/s, threshold m/s)."""
    mu = GM_KM3_S2["Sun"] * SEC_PER_DAY ** 2 / AU_KM ** 3
    n = len(jd) - 1
    res = np.zeros(n)
    vec = np.zeros((n, 3))
    dpos = np.zeros(n)
    for i in range(n):
        p1, v1 = propagate(pos[i], vel[i], [jd[i + 1] - jd[i]], mu)
        vec[i] = (vel[i + 1] - v1[0]) * AU_KM / SEC_PER_DAY * 1000
        res[i] = np.linalg.norm(vec[i])
        dpos[i] = np.linalg.norm(pos[i + 1] - p1[0]) * AU_KM
    quiet = quiet_mask[:-1] & quiet_mask[1:] & (np.diff(jd) < 0.26)
    floor = float(np.median(res[quiet])) if quiet.any() else 0.0
    thr = max(min_ms, 20 * floor)
    events = []
    i = 0
    while i < n:
        if quiet[i] and res[i] > thr:
            j = i
            tot = vec[i].copy()
            while j + 1 < n and quiet[j + 1] and res[j + 1] > thr:
                j += 1
                tot += vec[j]
            vhat = vel[i] / np.linalg.norm(vel[i])
            ev = {"jd0": float(jd[i]), "jd1": float(jd[j + 1]), "dv_ms": float(np.linalg.norm(tot)),
                  "along_ms": float(tot @ vhat), "maxJumpKm": float(dpos[i:j + 1].max()),
                  "rAU": float(np.linalg.norm(pos[i:j + 2], axis=1).min())}
            # A seam is a jump between neighbouring samples: an event over a day that holds a seam time is
            # the two-body residuals of a craft in a planet's well (STEREO-A 2006-10-29 .. 12-26 read as one
            # 629 m/s "seam", blocking every coast across two months), not a seam.
            if jd[j + 1] - jd[i] <= 1.0 and any(jd[i] - 0.26 <= sj <= jd[j + 1] + 0.26 for sj in seams_jd):
                ev["kind"] = "seam"
            elif zone_mask[i:j + 2].any():
                ev["kind"] = "near planet"
            elif jd[j + 1] - jd[i] > 1.0:
                ev["kind"] = "continuous"
            else:
                ev["kind"] = "impulsive"
            events.append(ev)
            i = j + 1
        else:
            i += 1
    return events, floor, thr
