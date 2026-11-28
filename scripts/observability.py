"""How position error from along-track orbit error scales with the number of satellites N.
Independent along-track errors (std SIGMA) per satellite, noise as in run_experiments. Compares the Monte Carlo rms
horizontal error with SIGMA * sqrt(2/N) (a rule of thumb for N independent errors on a 2-D position)."""
import sys, json, pathlib, time
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from leopnt.constellation import Constellation, parse_tle
from leopnt.frames import jd_from_datetime, geodetic_to_ecef
from leopnt.doppler import Problem, solve, ranges, horizontal_error
from leopnt.scenario import CITIES, FREQ, window_tracks
import datetime as dt
ROOT = pathlib.Path(__file__).resolve().parents[1]
JD0, FR0 = jd_from_datetime(dt.datetime(2026, 11, 28))
SIGMA = 500.0
rng = np.random.default_rng(7)
cons = Constellation(parse_tle(ROOT / "data/tle/iridium_gp.tle"), "iridium")
site = CITIES["Cairo"]; x = geodetic_to_ecef(*site)
rows = {}
# Optional wall-clock budget in seconds (python scripts/observability.py 120). Without it all 24 hourly windows run,
# so the result does not depend on machine speed. A budget-limited run is marked in the output file.
budget = float(sys.argv[1]) if len(sys.argv) > 1 else None
t_end = time.time() + budget if budget else float("inf")
hours_done = 0
for hr in range(0, 24):
    if time.time() > t_end: break
    hours_done = hr + 1
    tr, _ = window_tracks(cons, JD0, FR0, site, hr * 3600.0, 900.0, 10.0, 10, FREQ["iridium"])
    if len(tr) < 2: continue
    truth = [ranges(t, x)[1] for t in tr]
    for n in range(1, min(len(tr), 5) + 1):
        for rep in range(2):
            idx = rng.choice(len(tr), n, replace=False)
            sel = [tr[i] for i in idx]
            for mode in ("noise_only", "orbit_error"):
                errs = []; enus = []
                for m in range(6):
                    obs, est = [], []
                    for i in idx:
                        o = truth[i] + rng.normal(0, 0.2, truth[i].size) + rng.normal(0, 1.0)
                        obs.append(o)
                        est.append(tr[i].apply_error(0.0, rng.normal(0, SIGMA) if mode == "orbit_error" else 0.0, 0.0, 0.0))
                    pb = Problem([(t, 0.2) for t in sel], height=site[2], h_sigma=10.0)
                    p0 = np.concatenate([geodetic_to_ecef(site[0] + rng.normal(0, .2), site[1] + rng.normal(0, .2), site[2]), np.zeros(n)])
                    p, cov, _ = solve(pb, np.concatenate(obs), p0, tracks_leo=est)
                    if cov is None: continue
                    errs.append(horizontal_error(p, x)[0]); enus.append(horizontal_error(p, x)[2])
                if errs:
                    rows.setdefault((n, mode), []).append((float(np.sqrt(np.mean(np.square(errs)))), float(np.sqrt(np.mean([e[0]**2 for e in enus]))), float(np.sqrt(np.mean([e[1]**2 for e in enus])))))
out = []
for (n, mode), v in sorted(rows.items()):
    a = np.array(v)
    out.append(dict(N=n, mode=mode, n_cases=len(v), median_rms_h_m=float(np.median(a[:, 0])), p90=float(np.percentile(a[:, 0], 90)),
                    pooled_rms_h_m=float(np.sqrt(np.mean(a[:, 0] ** 2))), pooled_rms_east_m=float(np.sqrt(np.mean(a[:, 1] ** 2))), pooled_rms_north_m=float(np.sqrt(np.mean(a[:, 2] ** 2))),
                    rule_of_thumb_m=float(SIGMA * np.sqrt(2.0 / n)) if mode == "orbit_error" else None))
json.dump(dict(sigma_along_m=SIGMA, site="Cairo", constellation="iridium", seed=7, hours_run=hours_done,
               complete=hours_done == 24, rows=out), open(ROOT / "results/observability.json", "w"), indent=1)
for r in out: print(r)
