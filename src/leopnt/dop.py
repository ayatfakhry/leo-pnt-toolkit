"""Visibility and dilution of precision."""
import numpy as np
from .frames import az_el, geodetic_to_ecef, enu_matrix


def visible(sat_ecef, site, mask_deg):
    """sat_ecef (ns, nt, 3); returns boolean (ns, nt) and elevation (ns, nt)."""
    xyz = geodetic_to_ecef(*site)
    _, el, _ = az_el(sat_ecef, xyz, site[0], site[1])
    return (el >= mask_deg) & np.isfinite(el), el


def dop_series(groups, site, mask_deg, with_clock=True):
    """groups: list of sat_ecef arrays (ns_i, nt, 3) merged into one geometry.
    Returns hdop, vdop, pdop, n_visible (nt,). DOP is for pseudorange-type geometry
    (unit line-of-sight vectors plus one clock column); it is a geometry measure only."""
    xyz = geodetic_to_ecef(*site)
    E = enu_matrix(site[0], site[1])
    allsat = np.concatenate(groups, axis=0)
    vis, _ = visible(allsat, site, mask_deg)
    nt = allsat.shape[1]
    h = np.full(nt, np.nan); v = np.full(nt, np.nan); p = np.full(nt, np.nan); nvis = vis.sum(0)
    for t in range(nt):
        idx = np.where(vis[:, t])[0]
        if len(idx) < (4 if with_clock else 3):
            continue
        d = allsat[idx, t, :] - xyz
        u = d / np.linalg.norm(d, axis=1)[:, None]
        ue = u @ E.T
        G = np.hstack([-ue, np.ones((len(idx), 1))]) if with_clock else -ue
        try:
            Q = np.linalg.inv(G.T @ G)
        except np.linalg.LinAlgError:
            continue
        h[t] = np.sqrt(Q[0, 0] + Q[1, 1]); v[t] = np.sqrt(Q[2, 2]); p[t] = np.sqrt(Q[0, 0] + Q[1, 1] + Q[2, 2])
    return h, v, p, nvis
