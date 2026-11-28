"""Measured orbit disagreement between public general-perturbation elements (GP) and supplemental
elements (SupGP) that CelesTrak derives from operator ephemerides. SupGP is not ground truth, but it
is fitted to operator data and is far tighter than GP, so GP minus SupGP is a usable error proxy."""
import numpy as np
from .constellation import parse_tle


def norad(sat):
    return sat.satnum


def rtn_diff(sat_test, sat_ref, jd, fr):
    """Radial/along/cross differences (m) of test relative to ref at times (jd, fr arrays)."""
    et, rt, vt = sat_test.sgp4_array(jd, fr)
    er, rr, vr = sat_ref.sgp4_array(jd, fr)
    ok = (et == 0) & (er == 0)
    d = (rt - rr)
    rh = rr / np.linalg.norm(rr, axis=1, keepdims=True)
    ch = np.cross(rr, vr); ch /= np.linalg.norm(ch, axis=1, keepdims=True)
    th = np.cross(ch, rh)
    out = np.stack([(d * rh).sum(1), (d * th).sum(1), (d * ch).sum(1)], 1) * 1e3
    out[~ok] = np.nan
    return out


def compare(gp_path, sup_path, hours=np.arange(0, 73, 3)):
    gp = {s.satnum: (n, s) for n, s in parse_tle(gp_path)}
    sup = {s.satnum: (n, s) for n, s in parse_tle(sup_path)}
    common = sorted(set(gp) & set(sup))
    rows = []
    for k in common:
        g, s = gp[k][1], sup[k][1]
        t0 = max(g.jdsatepoch + g.jdsatepochF, s.jdsatepoch + s.jdsatepochF)
        jd = np.full(hours.shape, np.floor(t0))
        fr = (t0 - np.floor(t0)) + hours / 24.0
        d = rtn_diff(g, s, jd, fr)
        age = (jd + fr) - (g.jdsatepoch + g.jdsatepochF)
        for i in range(len(hours)):
            if np.all(np.isfinite(d[i])):
                rows.append((k, age[i], *d[i]))
    return np.array(rows)


def summarize(rows, edges=(0, 0.5, 1, 2, 3, 4)):
    """Per age bin (days since GP epoch): median and 95th percentile absolute error on R, T, N and 3D."""
    out = []
    age = rows[:, 1]
    for a, b in zip(edges[:-1], edges[1:]):
        m = (age >= a) & (age < b)
        if m.sum() < 5:
            continue
        r = rows[m, 2:5]
        e3 = np.linalg.norm(r, axis=1)
        out.append(dict(age_from=a, age_to=b, n=int(m.sum()),
                        R_med=float(np.median(np.abs(r[:, 0]))), T_med=float(np.median(np.abs(r[:, 1]))),
                        N_med=float(np.median(np.abs(r[:, 2]))), e3_med=float(np.median(e3)),
                        e3_p90=float(np.percentile(e3, 90)), e3_p95=float(np.percentile(e3, 95)), n_sats=int(len(set(rows[m, 0]))),
                        R_rms=float(np.sqrt(np.mean(r[:, 0] ** 2))), T_rms=float(np.sqrt(np.mean(r[:, 1] ** 2))),
                        N_rms=float(np.sqrt(np.mean(r[:, 2] ** 2)))))
    return out
