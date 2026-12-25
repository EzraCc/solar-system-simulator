#!/usr/bin/env python3
"""Reads SPICE SPK files of type 13 (Hermite interpolation, unequal time
steps) without SPICE: the DAF file record and summaries, then each segment's
states, epochs and window size, evaluated by Hermite interpolation of
position with velocity as its derivative (NAIF SPK Required Reading,
"Type 13"). No pip install: spiceypy is not in tools/.venv and this is the
one SPK type we need (ESA's BepiColombo kernels for Mio, NAIF -68).

Little-endian ("LTL-IEEE", every ESA SPICE kernel) and big-endian
("BIG-IEEE", STEREO's files of 2006-2010) files, and older ones that don't
name their byte order (Deep Space 1's, "NAIF/DAF"): an SPK's summaries always
hold 2 doubles and 6 integers, so those two numbers show it.
Times are ephemeris seconds past J2000 TDB, positions km, velocities km/s,
in the segment's own frame (J2000 = ICRF equatorial for these files; use
equatorial_to_ecliptic for the engine's ecliptic J2000).

    tools/.venv/bin/python tools/spk_type13.py FILE.bsp            # list segments
    tools/.venv/bin/python tools/spk_type13.py FILE.bsp -68 199 ET  # state at ET
"""

import bisect
import math
import struct
import sys

OBLIQUITY_J2000_DEG = 84381.448 / 3600   # IAU 1976, the obliquity of JPL's ecliptic J2000 frame


def equatorial_to_ecliptic(v):
    e = math.radians(OBLIQUITY_J2000_DEG)
    c, s = math.cos(e), math.sin(e)
    return [v[0], c * v[1] + s * v[2], -s * v[1] + c * v[2]]


class SPK:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        self.order = {b"LTL-IEEE": "<", b"BIG-IEEE": ">"}.get(d[88:96])
        if not self.order and d[:8] == b"NAIF/DAF":     # before 2002 or so files didn't name their byte order
            self.order = next((o for o in "<>" if struct.unpack(o + "ii", d[8:16]) == (2, 6)), None)
        if not self.order:
            raise SystemExit(f"spk_type13: {path} is not an IEEE DAF")
        o_ = self.order
        nd, ni = struct.unpack(o_ + "ii", d[8:16])
        fward = struct.unpack(o_ + "i", d[76:80])[0]
        self.segments = []
        rec = fward
        ss = nd + (ni + 1) // 2
        while rec:
            o = (rec - 1) * 1024
            nxt, _prev, n = struct.unpack(o_ + "ddd", d[o:o + 24])
            for i in range(int(n)):
                p = o + 24 + i * ss * 8
                et0, et1 = struct.unpack(o_ + "dd", d[p:p + 16])
                target, centre, frame, typ, a, b = struct.unpack(o_ + "6i", d[p + 16:p + 40])
                self.segments.append({"et0": et0, "et1": et1, "target": target, "centre": centre,
                                      "frame": frame, "type": typ, "begin": a, "end": b})
            rec = int(nxt)
        self._cache = {}

    def _doubles(self, a, b):   # 1-based inclusive word addresses
        return struct.unpack(self.order + "%dd" % (b - a + 1), self.data[(a - 1) * 8:b * 8])

    def _seg(self, s):
        k = s["begin"]
        if k not in self._cache:
            if s["type"] != 13:
                raise SystemExit(f"spk_type13: segment type {s['type']} not supported")
            wm1, n = self._doubles(s["end"] - 1, s["end"])
            n = int(n)
            states = self._doubles(s["begin"], s["begin"] + 6 * n - 1)
            epochs = self._doubles(s["begin"] + 6 * n, s["begin"] + 7 * n - 1)
            self._cache[k] = (list(epochs), states, int(wm1) + 1)
        return self._cache[k]

    def coverage(self, target, centre):
        segs = [s for s in self.segments if s["target"] == target and s["centre"] == centre]
        return (min(s["et0"] for s in segs), max(s["et1"] for s in segs)) if segs else None

    def state(self, target, centre, et):
        """(pos km, vel km/s) of target about centre at et (TDB seconds past J2000)."""
        segs = [s for s in self.segments if s["target"] == target and s["centre"] == centre and s["et0"] <= et <= s["et1"]]
        if not segs:
            raise ValueError(f"spk_type13: no segment for {target} about {centre} at ET {et}")
        ep, st, w = self._seg(segs[-1])   # the last segment covering et wins, as in SPICE
        n = len(ep)
        i = bisect.bisect_right(ep, et) - 1
        lo = max(0, min(i - w // 2 + 1, n - w))
        idx = range(lo, lo + w)
        z = [ep[j] for j in idx for _ in (0, 1)]
        m = 2 * w
        pos, vel = [], []
        for c in range(3):
            # Newton divided differences with each epoch doubled (Hermite)
            Q = [[0.0] * m for _ in range(m)]
            for k, j in enumerate(idx):
                p, v = st[6 * j + c], st[6 * j + 3 + c]
                Q[2 * k][0] = Q[2 * k + 1][0] = p
                Q[2 * k + 1][1] = v
                if k:
                    Q[2 * k][1] = (Q[2 * k][0] - Q[2 * k - 1][0]) / (z[2 * k] - z[2 * k - 1])
            for jj in range(2, m):
                for ii in range(jj, m):
                    Q[ii][jj] = (Q[ii][jj - 1] - Q[ii - 1][jj - 1]) / (z[ii] - z[ii - jj])
            val, dval = Q[m - 1][m - 1], 0.0
            for k in range(m - 2, -1, -1):
                dval = dval * (et - z[k]) + val
                val = val * (et - z[k]) + Q[k][k]
            pos.append(val)
            vel.append(dval)
        return pos, vel


def main():
    spk = SPK(sys.argv[1])
    if len(sys.argv) == 2:
        for s in spk.segments:
            print(s)
        return
    target, centre, et = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
    print(spk.state(target, centre, et))


if __name__ == "__main__":
    main()
