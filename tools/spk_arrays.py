#!/usr/bin/env python3
"""SPICE trajectory files as numpy arrays: the raw rows of type 13 files and
fast evaluation at many times (types 2 and 13), for the Horizons data check.

tools/spk_type13.py reads the file structure; this adds nothing to the
format, only speed and access to the stored rows. Times are seconds past
J2000 TDB, km and km/s, equatorial J2000 (NAIF SPK Required Reading).
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from spk_type13 import SPK  # noqa: E402


def words(spk, a, b):
    """1-based inclusive double-precision addresses, as an array."""
    return np.frombuffer(spk.data, spk.order + "f8", b - a + 1, (a - 1) * 8).astype(float)


class RawTrack:
    """One type 13 file: its segments' stored states and epochs."""

    def __init__(self, path, target):
        spk = SPK(path)
        self.segs = []          # (epochs, states [n,6], window), by start time
        segs = [s for s in spk.segments if s["target"] == target]
        if not segs:
            raise SystemExit(f"spk_arrays: {path} has no segment for {target}")
        self.centre = segs[0]["centre"]
        for s in sorted(segs, key=lambda s: s["et0"]):
            if s["type"] != 13 or s["frame"] != 1 or s["centre"] != self.centre:
                raise SystemExit(f"spk_arrays: {path}: segment type {s['type']}, frame {s['frame']}, centre {s['centre']}")
            wm1, n = words(spk, s["end"] - 1, s["end"])
            n = int(n)
            w = words(spk, s["begin"], s["begin"] + 7 * n - 1)
            self.segs.append((w[6 * n:].copy(), w[:6 * n].reshape(n, 6).copy(), int(wm1) + 1))
        t = np.concatenate([s[0] for s in self.segs])
        x = np.concatenate([s[1] for s in self.segs])
        self.t, first = np.unique(t, return_index=True)     # segments share their end rows
        self.x = x[first]

    def states(self, et):
        """Interpolated states [n,6] (NaN outside coverage), as SPICE does: per segment, Hermite over the window."""
        et = np.asarray(et, float)
        out = np.full((len(et), 6), np.nan)
        for ep, st, w in self.segs:
            m = np.where((et >= ep[0]) & (et <= ep[-1]))[0]
            if len(m):
                out[m] = hermite(ep, st, w, et[m])
        return out


def hermite(ep, st, w, et):
    n = len(ep)
    w = min(w, n)
    i = np.searchsorted(ep, et, side="right") - 1
    lo = np.clip(i - w // 2 + 1, 0, n - w)
    idx = lo[:, None] + np.arange(w)
    t0 = ep[lo + w // 2]
    z = np.repeat(ep[idx] - t0[:, None], 2, axis=1)               # [k, 2w]
    p, v = st[idx, :3], st[idx, 3:]                                # [k, w, 3]
    q = np.repeat(p, 2, axis=1)                                    # divided differences, order 0
    coef = [q[:, 0]]
    d = np.empty((len(et), 2 * w - 1, 3))
    d[:, 0::2] = v
    d[:, 1::2] = (p[:, 1:] - p[:, :-1]) / (z[:, 2::2] - z[:, 1:-1:2])[:, :, None]
    coef.append(d[:, 0])
    for k in range(2, 2 * w):
        d = (d[:, 1:] - d[:, :-1]) / (z[:, k:] - z[:, :-k])[:, :, None]
        coef.append(d[:, 0])
    x = (et - t0)[:, None]
    val, dval = coef[-1], np.zeros_like(coef[-1])
    for k in range(2 * w - 2, -1, -1):
        s = x - z[:, k:k + 1]
        dval = dval * s + val
        val = val * s + coef[k]
    return np.hstack([val, dval])


class Planets:
    """Positions of the Sun, planets and Moon from a DE file (type 2)."""

    CHAIN = {"Sun": [10], "Mercury": [1], "Venus": [2], "Earth": [3, 399], "Moon": [3, 301], "Mars": [4],
             "Jupiter": [5], "Saturn": [6], "Uranus": [7], "Neptune": [8]}

    def __init__(self, path):
        spk = SPK(path)
        self.seg = {}
        for s in spk.segments:
            if s["type"] != 2:
                raise SystemExit(f"spk_arrays: {path}: type {s['type']} not supported")
            init, step, rsize, n = words(spk, s["end"] - 3, s["end"])
            rec = words(spk, s["begin"], s["end"] - 4).reshape(int(n), int(rsize))
            self.seg[s["target"]] = (init, step, rec)

    def _pos(self, target, et):
        init, step, rec = self.seg[target]
        i = np.clip(((et - init) // step).astype(int), 0, len(rec) - 1)
        r = rec[i]
        x = (et - r[:, 0]) / r[:, 1]
        c = r[:, 2:].reshape(len(et), 3, -1)
        t0, t1 = np.ones_like(x), x
        out = c[:, :, 0] + c[:, :, 1] * x[:, None]
        for k in range(2, c.shape[2]):
            t0, t1 = t1, 2 * x * t1 - t0
            out = out + c[:, :, k] * t1[:, None]
        return out

    def from_sun(self, body, et):
        et = np.asarray(et, float)
        return sum(self._pos(k, et) for k in self.CHAIN[body]) - self._pos(10, et)
