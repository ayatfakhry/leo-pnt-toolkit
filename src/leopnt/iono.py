"""First-order ionospheric effect on LEO Doppler. Group delay (m) = 40.3 * TEC / f^2 with TEC in electrons/m^2.
Thin-shell single-layer mapping function (shell height 350 km). A teaching model, not a TEC product."""
import numpy as np
from .frames import WGS84_A, az_el, geodetic_to_ecef, rot_z, gmst
from .doppler import DT

TECU = 1e16
SHELL_KM = 350.0


def mapping(el_deg):
    re = 6371.0
    z = np.cos(np.radians(el_deg)) * re / (re + SHELL_KM)
    return 1.0 / np.sqrt(1.0 - z ** 2)


def delay_m(stec_tecu, f_hz):
    return 40.3 * stec_tecu * TECU / f_hz ** 2


def ratio_to_gps(f_hz, f_gps=1.57542e9):
    """How much larger the first-order delay is at f than at GPS L1."""
    return (f_gps / f_hz) ** 2


def rdot_error(track, site, vtec_tecu, roti_tecu_min, rng):
    """Range-rate error (m/s) from ionosphere for each epoch of a track: the systematic change of slant TEC
    along the pass (with the carrier-phase sign) plus white fluctuations with sigma = ROTI/60 TECU per second (an illustration that treats the
    ROTI index as a rate noise level)."""
    xyz = geodetic_to_ecef(*site)
    f = track.freq
    els = []
    for k in (0, 2):
        th = gmst(track.jd + track.fr + (-DT if k == 0 else DT) / 86400.0)
        R = rot_z(th)
        sat = np.einsum("tij,tj->ti", R, track.r[k]) * 1e3
        _, el, _ = az_el(sat, xyz, site[0], site[1])
        els.append(el)
    d = delay_m(vtec_tecu * mapping(els[1]), f) - delay_m(vtec_tecu * mapping(els[0]), f)
    # Doppler is a carrier-phase rate. The ionosphere advances the carrier phase by the same amount it delays the
    # group, so the phase-derived range rate sees minus the rate of change of the group delay.
    sys_rate = -d / (2 * DT)
    noise = rng.normal(0, 40.3 * TECU * (roti_tecu_min / 60.0) / f ** 2, track.fr.size)
    return sys_rate + noise
