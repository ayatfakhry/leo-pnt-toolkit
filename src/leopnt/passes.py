"""Pass prediction, Doppler curves and antenna pointing demands for a ground station."""
import numpy as np
from dataclasses import dataclass
from .frames import az_el, geodetic_to_ecef, gmst, teme_to_ecef, C
from sgp4.api import Satrec


@dataclass
class Pass:
    name: str
    t_s: np.ndarray       # seconds since start epoch
    az: np.ndarray
    el: np.ndarray
    rng_m: np.ndarray
    rdot_ms: np.ndarray
    doppler_hz: np.ndarray

    @property
    def aos(self): return float(self.t_s[0])
    @property
    def los(self): return float(self.t_s[-1])
    @property
    def duration_s(self): return float(self.t_s[-1] - self.t_s[0])
    @property
    def max_el(self): return float(self.el.max())

    def slew_rates(self):
        """Azimuth and elevation rates in deg/s needed to follow the satellite (azimuth unwrapped)."""
        az = np.degrees(np.unwrap(np.radians(self.az)))
        return np.gradient(az, self.t_s), np.gradient(self.el, self.t_s)


def _state_ecef(sat, jd0, fr0, t_s):
    fr = fr0 + np.asarray(t_s) / 86400.0
    e, r, v = sat.sgp4_array(np.full(fr.shape, jd0), fr)
    th = gmst(jd0 + fr)
    return teme_to_ecef(r, v, th)


def find_passes(sat, name, site, jd0, fr0, hours=24.0, mask_deg=5.0, freq_hz=137.5e6, step_s=10.0):
    """All passes above the mask within `hours` of the start epoch, sampled every step_s seconds."""
    t = np.arange(0, hours * 3600.0, step_s)
    r, v = _state_ecef(sat, jd0, fr0, t)
    x = geodetic_to_ecef(*site)
    az, el, rng = az_el(r, x, site[0], site[1])
    up = el >= mask_deg
    passes = []
    i = 0
    while i < len(t):
        if up[i]:
            j = i
            while j + 1 < len(t) and up[j + 1]:
                j += 1
            sl = slice(i, j + 1)
            los = (r[sl] - x)
            los_hat = los / np.linalg.norm(los, axis=1, keepdims=True)
            rdot = (v[sl] * los_hat).sum(1)   # receiver static in ECEF, v is the ECEF velocity of the satellite
            passes.append(Pass(name, t[sl], az[sl], el[sl], rng[sl], rdot, -freq_hz * rdot / C))
            i = j + 1
        else:
            i += 1
    return passes


def pointing_report(p, max_az_rate=6.0, max_el_rate=6.0, cable_limits=(0.0, 450.0)):
    """Check a pass against a rotator: deg/s limits and azimuth travel (cable wrap, not 360 degrees)."""
    daz, delv = p.slew_rates()
    az_unw = np.degrees(np.unwrap(np.radians(p.az)))
    start = az_unw[0]
    # a rotator can choose its starting turn; test travel only
    travel = az_unw.max() - az_unw.min()
    return dict(max_az_rate=float(np.max(np.abs(daz))), max_el_rate=float(np.max(np.abs(delv))),
                az_travel_deg=float(travel),
                exceeds_az=bool(np.max(np.abs(daz)) > max_az_rate), exceeds_el=bool(np.max(np.abs(delv)) > max_el_rate),
                keyhole=bool(p.max_el > 85.0), cable_ok=bool(travel <= cable_limits[1] - cable_limits[0]))


def tracking_loss_db(pointing_error_deg, beamwidth_deg):
    """Gaussian beam pointing loss: 12 (e/theta_3dB)^2 dB."""
    return 12.0 * (np.asarray(pointing_error_deg) / beamwidth_deg) ** 2


def tle_age_pointing_error_deg(sat, pert_along_m, site, jd0, fr0, p):
    """Pointing error (deg) at each epoch of a pass if the orbit is displaced along track by pert_along_m."""
    x = geodetic_to_ecef(*site)
    r, v = _state_ecef(sat, jd0, fr0, p.t_s)
    vh = v / np.linalg.norm(v, axis=1, keepdims=True)
    r2 = r + vh * pert_along_m
    a = (r - x); b = (r2 - x)
    cosang = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return np.degrees(np.arccos(np.clip(cosang, -1, 1)))


def doppler_error_hz(sat, along_m, site, jd0, fr0, p, freq_hz):
    """Doppler error (Hz) at each epoch of a pass if the satellite is `along_m` metres ahead along its track
    (equal to a timing error of along_m / speed). Uses the same ECEF range-rate as find_passes."""
    x = geodetic_to_ecef(*site)
    r, v = _state_ecef(sat, jd0, fr0, p.t_s)
    dt = along_m / np.linalg.norm(v[0])
    r2, v2 = _state_ecef(sat, jd0, fr0, p.t_s + dt)
    def rdot(rr, vv):
        d = rr - x
        return (vv * d / np.linalg.norm(d, axis=1, keepdims=True)).sum(1)
    return -freq_hz * (rdot(r2, v2) - rdot(r, v)) / C
