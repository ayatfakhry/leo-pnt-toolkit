"""Build positioning scenarios: which satellites a static receiver sees in a time window."""
import numpy as np
from .frames import geodetic_to_ecef
from .dop import visible
from .doppler import make_track, Problem, solve, horizontal_error, horizontal_sigma, ranges

CITIES = {"Cairo": (30.0444, 31.2357, 20.0), "Riyadh": (24.7136, 46.6753, 600.0), "Dubai": (25.2048, 55.2708, 10.0)}
FREQ = {"iridium": 1.6215e9, "orbcomm": 137.5e6, "oneweb": 11.7e9, "gps": 1.57542e9}  # nominal downlink centres, Hz


def window_tracks(const, jd0, fr0, site, t_start_s, dur_s, step_s, mask_deg, freq, kind="leo", min_epochs=3):
    t = np.arange(t_start_s, t_start_s + dur_s + 1e-9, step_s)
    fr = fr0 + t / 86400.0
    r, v = const.propagate_ecef(np.full(fr.shape, jd0), fr)
    vis, _ = visible(r, site, mask_deg)
    tracks, tsel = [], []
    for i in range(len(const)):
        m = vis[i]
        if m.sum() >= min_epochs:
            tr = make_track(const, i, jd0, fr[m], freq, kind)
            tracks.append(tr); tsel.append(t[m])
    return tracks, tsel


def draw_orbit_error(rng, sigma_rtn, scale=1.0):
    """sigma_rtn = (R, T, N) metres; T is along-track. Returns kwargs for Track.apply_error."""
    s = np.asarray(sigma_rtn) * scale
    d = rng.normal(0, s)
    return dict(d_radial=d[0], d_along=d[1], d_cross=d[2], dt_along_s=0.0)
