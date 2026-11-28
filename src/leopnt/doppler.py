"""Range, range-rate and positioning with LEO Doppler (plus optional GPS pseudorange).

Forward model (all in the ECEF frame of the reception epoch):
  tau  : light time, found by iteration, so Earth rotation during signal flight (Sagnac) is included
  rho  : |R_z(gmst(t_rx)) (r_teme(t_rx) - v_teme tau) - x_rx|
  rdot : (rho(t + d) - rho(t - d)) / (2 d), a counted-Doppler style range difference
Unknowns: receiver ECEF position, receiver clock bias and drift (when pseudoranges are used),
and one constant range-rate offset per LEO satellite (transmitter oscillator offset).
"""
import numpy as np
from .frames import rot_z, gmst, C, geodetic_to_ecef, ecef_to_geodetic, enu_matrix

DT = 0.5  # half-width of the range-difference window, seconds


class Track:
    """TEME states of one satellite at times t-d, t, t+d for each epoch."""
    def __init__(self, name, jd, fr, r, v, freq_hz=None, kind="leo"):
        self.name, self.jd, self.fr, self.r, self.v, self.freq, self.kind = name, jd, fr, r, v, freq_hz, kind

    def apply_error(self, d_radial, d_along, d_cross, dt_along_s):
        """Return a copy with a constant RTN position offset (metres) and an along-track time shift (s).
        The time shift moves the satellite along its velocity vector; velocity is left unchanged."""
        r, v = self.r.copy(), self.v
        rh = r / np.linalg.norm(r, axis=-1, keepdims=True)
        ch = np.cross(r, v); ch /= np.linalg.norm(ch, axis=-1, keepdims=True)
        th = np.cross(ch, rh)
        r = r + (d_radial * rh + d_along * th + d_cross * ch) * 1e-3 + v * dt_along_s
        return Track(self.name, self.jd, self.fr, r, v, self.freq, self.kind)


def make_track(const, idx, jd0, fr_grid, freq_hz=None, kind="leo"):
    """Propagate satellite idx at epoch grid +-DT. fr_grid is the fractional day array of epochs."""
    sat = const.sats[idx]
    from sgp4.api import SatrecArray
    arr = SatrecArray([sat])
    out = []
    for off in (-DT, 0.0, DT):
        fr = fr_grid + off / 86400.0
        e, r, v = arr.sgp4(np.full(fr.shape, jd0), fr)
        out.append((r[0], v[0], e[0]))
    r = np.stack([o[0] for o in out]); v = np.stack([o[1] for o in out])
    return Track(const.names[idx], jd0, fr_grid, r, v, freq_hz, kind)


def _range_at(rteme, vteme, theta, x_rx):
    R = rot_z(theta)
    tau = np.zeros(rteme.shape[0])
    rho = None
    for _ in range(3):
        rt = rteme - vteme * tau[:, None]
        rho_vec = np.einsum("tij,tj->ti", R, rt) * 1e3 - x_rx
        rho = np.linalg.norm(rho_vec, axis=-1)
        tau = rho / C
    return rho


def ranges(track, x_rx):
    """Returns rho (nt,) at the epoch and rdot (nt,) from the +-DT window."""
    th = np.array([gmst(track.jd + track.fr + off / 86400.0) for off in (-DT, 0.0, DT)])
    rho_m = _range_at(track.r[0], track.v[0], th[0], x_rx)
    rho_0 = _range_at(track.r[1], track.v[1], th[1], x_rx)
    rho_p = _range_at(track.r[2], track.v[2], th[2], x_rx)
    return rho_0, (rho_p - rho_m) / (2 * DT)


class Problem:
    """Positioning problem for one static receiver over a window.

    leo: list of (Track, sigma_rdot_m_s) used with Doppler.  gps: list of (Track, sigma_pr_m) used with pseudorange.
    height_sigma: if not None, a pseudo-observation holds the ellipsoidal height at h0 (m).
    """
    def __init__(self, leo, gps=None, fr_ref=None, height=None, h_sigma=None):
        self.leo, self.gps = leo, gps or []
        self.fr_ref = fr_ref  # reference fractional day for the receiver clock model
        self.h0, self.h_sigma = height, h_sigma
        self.nleo = len(leo)

    def n_params(self):
        n = 3
        if self.gps:
            n += 2
        n += self.nleo
        return n

    def model(self, p, tracks_leo=None, tracks_gps=None):
        x = p[:3]; k = 3
        b0 = b1 = 0.0
        if self.gps:
            b0, b1 = p[3], p[4]; k = 5
        leo_b = p[k:k + self.nleo]
        tl = tracks_leo or [t for t, _ in self.leo]
        tg = tracks_gps or [t for t, _ in self.gps]
        out = []
        for i, t in enumerate(tl):
            _, rd = ranges(t, x)
            out.append(rd + leo_b[i] + (b1 if self.gps else 0.0))
        for t in tg:
            rho, _ = ranges(t, x)
            out.append(rho + b0 + b1 * (t.fr - self.fr_ref) * 86400.0)
        return out

    def stack(self, parts):
        return np.concatenate(parts)

    def weights(self):
        w = []
        for t, s in self.leo:
            w.append(np.full(t.fr.size, 1 / s ** 2))
        for t, s in self.gps:
            w.append(np.full(t.fr.size, 1 / s ** 2))
        return np.concatenate(w)

    def jacobian(self, p, tracks_leo=None, tracks_gps=None):
        n = self.n_params()
        base = self.stack(self.model(p, tracks_leo, tracks_gps))
        J = np.zeros((base.size, n))
        for j in range(n):
            step = 1.0 if j < 3 else (1.0 if j == 3 else (1e-2 if j == 4 else 1e-2))
            q = p.copy(); q[j] += step
            J[:, j] = (self.stack(self.model(q, tracks_leo, tracks_gps)) - base) / step
        return J, base


def solve(problem, obs, p0, tracks_leo=None, tracks_gps=None, iters=8):
    """Weighted least squares with a height pseudo-observation. Returns (p, cov, rms_postfit)."""
    if problem.h0 is not None and not problem.h_sigma:
        raise ValueError("a height prior needs a positive h_sigma")
    w = problem.weights()
    p = p0.copy()
    lat0, lon0, _ = ecef_to_geodetic(p0[:3])
    for _ in range(iters):
        J, pred = problem.jacobian(p, tracks_leo, tracks_gps)
        res = obs - pred
        A = J.T @ (w[:, None] * J); b = J.T @ (w * res)
        if problem.h0 is not None:
            la, lo, h = ecef_to_geodetic(p[:3])
            up = enu_matrix(la, lo)[2]
            hrow = np.zeros(problem.n_params()); hrow[:3] = up
            A += np.outer(hrow, hrow) / problem.h_sigma ** 2
            b += hrow * (problem.h0 - h) / problem.h_sigma ** 2
        A += np.eye(A.shape[0]) * 1e-12
        try:
            dp = np.linalg.solve(A, b)
        except np.linalg.LinAlgError:
            return p, None, np.nan
        p = p + dp
        if np.linalg.norm(dp[:3]) < 1e-3:
            break
    J, pred = problem.jacobian(p, tracks_leo, tracks_gps)
    A = J.T @ (w[:, None] * J)
    if problem.h0 is not None:
        la, lo, h = ecef_to_geodetic(p[:3])
        up = enu_matrix(la, lo)[2]
        hrow = np.zeros(problem.n_params()); hrow[:3] = up
        A += np.outer(hrow, hrow) / problem.h_sigma ** 2
    try:
        cov = np.linalg.inv(A + np.eye(A.shape[0]) * 1e-12)
    except np.linalg.LinAlgError:
        cov = None
    rms = np.sqrt(np.mean(w * (obs - pred) ** 2) ) if obs.size else np.nan
    return p, cov, rms


def horizontal_error(p_est, x_true):
    la, lo, _ = ecef_to_geodetic(x_true)
    E = enu_matrix(la, lo)
    e = E @ (p_est[:3] - x_true)
    return np.hypot(e[0], e[1]), abs(e[2]), e


def horizontal_sigma(cov, x_true):
    la, lo, _ = ecef_to_geodetic(x_true)
    E = enu_matrix(la, lo)
    C3 = E @ cov[:3, :3] @ E.T
    return float(np.sqrt(C3[0, 0] + C3[1, 1])), float(np.sqrt(C3[2, 2]))
