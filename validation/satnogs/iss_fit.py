import json, sys, numpy as np
from datetime import datetime
import extract as E
obs = json.load(open(sys.argv[1])); lo, hi = int(sys.argv[2]), int(sys.argv[3])
out = []
for o in obs[lo:hi]:
    try:
        t0 = datetime.fromisoformat(o['start'].replace('Z', '+00:00')); t1 = datetime.fromisoformat(o['end'].replace('Z', '+00:00'))
        dur = (t1 - t0).total_seconds()
        W = E.load_waterfall(o['waterfall']); X = E.prep(W)
        nr, nc = X.shape; kc = nc / 48.0
        f = (np.arange(nc) + 0.5) / kc - 24.0                    # kHz
        band = np.abs(f) < 8.0
        Xb = X[:, band] ** 2; fb = f[band]
        e = Xb.sum(axis=1)
        strong = e > max(np.quantile(e, 0.9), 1e-9)
        cen = (Xb * fb).sum(axis=1) / (e + 1e-12)                # kHz
        t = dur - np.arange(nr) / (nr - 1) * dur
        secs = np.arange(0, dur + 1, 1.0)
        dop = E.doppler_curve(o['tle1'], o['tle2'], float(o['station_lat']), float(o['station_lng']), float(o['station_alt']), float(o['observation_frequency']), t0, secs)
        ddot = np.gradient(dop, secs)                              # Hz/s
        dd = np.interp(t, secs, ddot)
        m = strong
        if m.sum() < 15:
            out.append(dict(id=o['id'], ok=False, why='few strong rows')); continue
        y = cen[m] * 1e3                                           # Hz
        A = np.stack([np.ones(m.sum()), dd[m]], axis=1)
        coef, res, *_ = np.linalg.lstsq(A, y, rcond=None)
        r = y - A @ coef
        cov = np.linalg.inv(A.T @ A) * (r @ r) / (m.sum() - 2)
        out.append(dict(id=o['id'], ok=True, n=int(m.sum()), offset_hz=float(coef[0]), dt_s=float(coef[1]), dt_se=float(np.sqrt(cov[1, 1])), max_alt=float(o['max_altitude']), ddot_span=float(np.ptp(dd[m])), rms_hz=float(np.sqrt((r**2).mean()))))
    except Exception as ex:
        out.append(dict(id=o['id'], ok=False, why=str(ex)[:80]))
    print(out[-1], flush=True)
json.dump(out, open(f'iss_fit_{lo}_{hi}.json', 'w'), indent=1)
