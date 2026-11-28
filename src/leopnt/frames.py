"""Coordinate frames. TEME -> ECEF uses Earth rotation (GMST) only. Polar motion and
UT1-UTC are ignored, which is worth roughly 10 m on the ground and is stated as a limit."""
import numpy as np
from sgp4.api import jday

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)
OMEGA_E = 7.2921150e-5  # rad/s
C = 299792458.0


def jd_from_datetime(dt):
    """datetime (UTC) -> (jd, fr)"""
    return jday(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second + dt.microsecond * 1e-6)


def gmst(jd):
    """GMST in radians for an array-like of full Julian dates (UT1 ~ UTC)."""
    jd = np.atleast_1d(np.asarray(jd, float))
    t = (jd - 2451545.0) / 36525.0
    sec = 67310.54841 + (876600.0 * 3600 + 8640184.812866) * t + 0.093104 * t ** 2 - 6.2e-6 * t ** 3
    return np.radians((sec % 86400.0) / 240.0)


def rot_z(theta):
    c, s = np.cos(theta), np.sin(theta)
    z, o = np.zeros_like(c), np.ones_like(c)
    return np.stack([np.stack([c, s, z], -1), np.stack([-s, c, z], -1), np.stack([z, z, o], -1)], -2)


def teme_to_ecef(r, v, theta):
    """r, v: (...,3) TEME in km and km/s; theta: GMST (...). Returns ECEF r (m), v (m/s)."""
    R = rot_z(theta)
    re = np.einsum("...ij,...j->...i", R, r) * 1e3
    ve = np.einsum("...ij,...j->...i", R, v) * 1e3
    ve = ve - np.cross(np.array([0, 0, OMEGA_E]), re)
    return re, ve


def geodetic_to_ecef(lat, lon, h):
    lat, lon = np.radians(lat), np.radians(lon)
    n = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
    return np.array([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon),
                     (n * (1 - WGS84_E2) + h) * np.sin(lat)])


def ecef_to_geodetic(x):
    x = np.asarray(x, float)
    p = np.hypot(x[0], x[1])
    lon = np.arctan2(x[1], x[0])
    lat = np.arctan2(x[2], p * (1 - WGS84_E2))
    for _ in range(6):
        n = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
        h = p / np.cos(lat) - n
        lat = np.arctan2(x[2], p * (1 - WGS84_E2 * n / (n + h)))
    return np.degrees(lat), np.degrees(lon), h


def enu_matrix(lat, lon):
    lat, lon = np.radians(lat), np.radians(lon)
    sl, cl, so, co = np.sin(lat), np.cos(lat), np.sin(lon), np.cos(lon)
    return np.array([[-so, co, 0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def az_el(sat_ecef, site_ecef, lat, lon):
    """Azimuth/elevation in degrees for sat_ecef (...,3) seen from a site."""
    d = np.asarray(sat_ecef) - site_ecef
    e = d @ enu_matrix(lat, lon).T
    rng = np.linalg.norm(e, axis=-1)
    el = np.degrees(np.arcsin(e[..., 2] / rng))
    az = np.degrees(np.arctan2(e[..., 0], e[..., 1])) % 360
    return az, el, rng
