"""Waterfall decoding and Doppler matched filter for SatNOGS observations (public data)."""
import json, io, urllib.request
import numpy as np
from PIL import Image
from matplotlib import cm
from sgp4.api import Satrec, jday
from datetime import datetime, timezone, timedelta
import sys; sys.path.insert(0, '../../src')
from leopnt.frames import geodetic_to_ecef, gmst, rot_z

C = 299792458.0
_lut = (cm.get_cmap('viridis')(np.linspace(0, 1, 256))[:, :3] * 255)


def load_waterfall(url):
    im = np.array(Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=40).read())).convert('RGB')).astype(int)
    sat = (im.max(axis=2) - im.min(axis=2)) > 30
    cs = np.where(sat.sum(axis=0) > 300)[0]; rs = np.where(sat.sum(axis=1) > 300)[0]
    gap = np.where(np.diff(cs) > 3)[0]
    x0, x1 = cs.min(), cs[gap[0]]
    y0, y1 = rs.min(), rs.max()
    sub = im[y0:y1 + 1, x0:x1 + 1]
    # block-average to about 300 x 515 to limit memory, then invert viridis (nearest LUT entry)
    ky, kx = 3, 2
    h, w = (sub.shape[0] // ky) * ky, (sub.shape[1] // kx) * kx
    sub = sub[:h, :w].reshape(h // ky, ky, w // kx, kx, 3).mean(axis=(1, 3))
    flat = sub.reshape(-1, 3)
    lut = _lut.astype(np.float32); flat = flat.astype(np.float32)
    idx = np.empty(len(flat), dtype=np.uint8)
    for i in range(0, len(flat), 4000):
        d = ((flat[i:i + 4000, None, :] - lut[None]) ** 2).sum(axis=2)
        idx[i:i + 4000] = d.argmin(axis=1)
    return idx.reshape(sub.shape[:2]).astype(float) / 255.0   # 0..1 power, row 0 = end of pass


def doppler_curve(tle1, tle2, lat, lon, alt_m, f_hz, t0, secs):
    """Predicted Doppler (Hz) at times t0 + secs (array, s), t0 aware datetime."""
    sat = Satrec.twoline2rv(tle1, tle2)
    rx = geodetic_to_ecef(lat, lon, alt_m)  # metres
    out = []
    for s in secs:
        out.append(None)
    def rho(ts):
        t = t0 + timedelta(seconds=float(ts))
        jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond * 1e-6)
        e, r, v = sat.sgp4(jd, fr)
        th = gmst(jd + fr)
        R = rot_z(th)
        re = R @ np.array(r) * 1e3
        return np.linalg.norm(re - rx)
    d = 0.5
    return np.array([-(rho(s + d) - rho(s - d)) / (2 * d) / C * f_hz for s in secs])


def prep(W):
    """Row-wise background removal; rows are time (row 0 = end of pass), columns frequency, +-24 kHz."""
    X = W - np.median(W, axis=1, keepdims=True)
    X = X - np.median(X, axis=0, keepdims=True) * 0.0
    return np.clip(X, 0, None)


def score_map(X, dur_s, dop, secs, sign, dts, foffs_khz, half_khz=24.0):
    """Mean power along predicted curve shifted by dt (s) and offset foff: returns array (len(dts), len(foffs))."""
    nr, nc = X.shape
    kcol = nc / (2 * half_khz)           # columns per kHz
    S = np.zeros((len(dts), len(foffs_khz)))
    for i, dt in enumerate(dts):
        # time of each curve sample (secs) shifted by dt; frequency from prediction at secs (curve shifts in time)
        tt = secs - dt
        d = np.interp(tt, secs, dop, left=np.nan, right=np.nan) * sign / 1e3     # kHz
        rows = np.round((dur_s - secs) / dur_s * (nr - 1)).astype(int)
        ok = ~np.isnan(d)
        for j, fo in enumerate(foffs_khz):
            cols = np.round((d[ok] + fo + half_khz) * kcol).astype(int)
            m = (cols >= 0) & (cols < nc)
            if m.sum() > 20:
                S[i, j] = X[rows[ok][m], cols[m]].mean()
    return S
