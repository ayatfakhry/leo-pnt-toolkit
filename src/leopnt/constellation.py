"""Load TLE files and propagate many satellites at once with SGP4."""
import numpy as np
from sgp4.api import Satrec, SatrecArray, WGS72
from .frames import gmst, teme_to_ecef


def parse_tle(path):
    lines = [l.rstrip() for l in open(path) if l.strip()]
    sats = []
    for i in range(0, len(lines) - 2, 3):
        name, l1, l2 = lines[i].strip(), lines[i + 1], lines[i + 2]
        if not (l1.startswith("1 ") and l2.startswith("2 ")):
            continue
        sats.append((name, Satrec.twoline2rv(l1, l2, WGS72)))
    return sats


class Constellation:
    def __init__(self, sats, label=""):
        self.names = [n for n, _ in sats]
        self.sats = [s for _, s in sats]
        self.label = label
        self.arr = SatrecArray(self.sats)

    def __len__(self):
        return len(self.sats)

    def epochs_jd(self):
        return np.array([s.jdsatepoch + s.jdsatepochF for s in self.sats])

    def propagate_teme(self, jd, fr):
        """jd, fr arrays (nt,). Returns r, v (ns, nt, 3) km, km/s; failed propagations are NaN."""
        e, r, v = self.arr.sgp4(np.asarray(jd), np.asarray(fr))
        bad = e != 0
        r = np.where(bad[..., None], np.nan, r)
        v = np.where(bad[..., None], np.nan, v)
        return r, v

    def propagate_ecef(self, jd, fr):
        r, v = self.propagate_teme(jd, fr)
        th = gmst(np.asarray(jd) + np.asarray(fr))
        return teme_to_ecef(r, v, th[None, :])
