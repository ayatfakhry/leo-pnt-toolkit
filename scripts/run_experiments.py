"""Run all experiments on the pinned snapshot in data/tle and write results/*.json.

Usage: python scripts/run_experiments.py [--quick] [--stages=2,3,4,5,6,7]
Stage 1 (measured orbit error) always runs because later stages use it. Every stage draws its random numbers
from its own generator seeded with (SEED, stage), so a stage gives the same numbers whether it is run alone or
together with others. results/manifest.json records the command, version and seeds of each stage that ran."""
import sys, json, time, datetime as dt, pathlib, platform
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from leopnt.constellation import Constellation, parse_tle
from leopnt.frames import jd_from_datetime, geodetic_to_ecef
from leopnt.dop import dop_series, visible
from leopnt.doppler import Problem, solve, ranges, horizontal_error, horizontal_sigma
from leopnt.scenario import CITIES, FREQ, window_tracks, draw_orbit_error
from leopnt import orberr, iono, __version__

QUICK = "--quick" in sys.argv
STAGES = [a.split("=")[1] for a in sys.argv if a.startswith("--stages=")]
STAGES = STAGES[0].split(",") if STAGES else list("1234567")
ROOT = pathlib.Path(__file__).resolve().parents[1]
D, RES = ROOT / "data" / "tle", ROOT / "results"
RES.mkdir(exist_ok=True)
T0 = dt.datetime(2026, 11, 28, 0, 0, 0)
JD0, FR0 = jd_from_datetime(T0)
SEED = 20261128
RNG = None


def stage_rng(stage):
    """Independent, order-free random stream for one stage."""
    global RNG
    RNG = np.random.default_rng([SEED, int(stage)])
    return RNG


def record_manifest(stage, files, **extra):
    path = RES / "manifest.json"
    try:
        man = json.load(open(path))
    except (OSError, ValueError):
        man = {}
    man.setdefault("stages", {})[str(stage)] = dict(
        files=files, seed=[SEED, int(stage)], quick=QUICK, version=__version__,
        command="python scripts/run_experiments.py " + " ".join(sys.argv[1:]),
        run_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        python=platform.python_version(), numpy=np.__version__, **extra)
    man["snapshot"] = (D / "SNAPSHOT.txt").read_text().strip().splitlines()
    json.dump(man, open(path, "w"), indent=1)
SIG_RR = 0.2     # m/s, range-rate noise per epoch
H_SIG = 10.0     # m, height prior when used
STEP = 10.0
DUR = 900.0

cons = {k: Constellation(parse_tle(D / f"{k}_gp.tle"), k) for k in ("iridium", "orbcomm", "oneweb", "gps")}

# ---- 1. measured orbit error (GP vs operator-derived SupGP)
if True:
    err = {}
    for k in ("iridium", "orbcomm", "oneweb"):
        rows = orberr.compare(D / f"{k}_gp.tle", D / f"{k}_supgp.tle")
        err[k] = orberr.summarize(rows)
    json.dump(err, open(RES / "orbit_error.json", "w"), indent=1)

    def sigma_rtn(k, age_from, age_to):
        """RMS (R, T, N) of the age bin [age_from, age_to) days, selected by value, not by list position
        (summarize() drops bins with fewer than 5 samples, which would shift positions)."""
        hit = [b for b in err[k] if b["age_from"] == age_from and b["age_to"] == age_to]
        if not hit:
            raise SystemExit(f"{k}: no orbit-error bin {age_from}-{age_to} d in this snapshot")
        s = hit[0]
        return (s["R_rms"], min(s["T_rms"], 3000.0), s["N_rms"])   # cap along-track at 3 km: outliers dominate rms
    FRESH_BIN, AGED_BIN = (0, 0.5), (1, 2)
    FRESH = {k: sigma_rtn(k, *FRESH_BIN) for k in ("iridium", "orbcomm")}
    AGED = {k: sigma_rtn(k, *AGED_BIN) for k in ("iridium", "orbcomm")}
    record_manifest(1, ["orbit_error.json"], orbit_error_bins_days=dict(fresh=list(FRESH_BIN), aged=list(AGED_BIN)),
                    along_track_cap_m=3000.0, sigma_rtn_m=dict(fresh=FRESH, aged=AGED))


def one_window(site, ts, kinds, mode, mc, iono_cfg=None, scale_err=None):
    x = geodetic_to_ecef(*site)
    tracks = []
    for k in kinds:
        tr, _ = window_tracks(cons[k], JD0, FR0, site, ts, DUR, STEP, 10, FREQ[k])
        for t in tr:
            t.cname = k
        tracks += tr
    if not tracks:
        return None
    leo = [(t, SIG_RR) for t in tracks]
    pb = Problem(leo, height=site[2], h_sigma=H_SIG)
    truth_rd = [ranges(t, x)[1] for t in tracks]
    out = []
    for m in range(mc):
        obs, est_tracks = [], []
        for t, rd in zip(tracks, truth_rd):
            o = rd + RNG.normal(0, SIG_RR, rd.size) + RNG.normal(0, 1.0)   # 1 m/s transmitter offset
            if iono_cfg is not None:
                o = o + iono.rdot_error(t, site, iono_cfg[0], iono_cfg[1], RNG)
            obs.append(o)
            if mode == "none":
                est_tracks.append(t)
            else:
                sg = (FRESH if mode == "fresh" else AGED)[t.cname]
                est_tracks.append(t.apply_error(**draw_orbit_error(RNG, sg)))
        p0 = np.concatenate([geodetic_to_ecef(site[0] + RNG.normal(0, .2), site[1] + RNG.normal(0, .2), site[2]), np.zeros(len(tracks))])
        p, cov, rms = solve(pb, np.concatenate(obs), p0, tracks_leo=est_tracks)
        if cov is None:
            continue
        he, ve, _ = horizontal_error(p, x)
        sh, sv = horizontal_sigma(cov, x)
        out.append((he, ve, sh, len(tracks)))
    return out


nstart = 8 if QUICK else 24

def boot_ci(per_win, n=400):
    """95% bootstrap interval of the median, resampling whole start-time windows (draws inside a window are not independent)."""
    per_win = [np.array(w) for w in per_win if len(w)]
    if len(per_win) < 3:
        return None
    rg = np.random.default_rng(1)
    meds = []
    for _ in range(n):
        pick = rg.integers(0, len(per_win), len(per_win))
        meds.append(np.median(np.concatenate([per_win[i] for i in pick])))
    return [float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))]
mc = 4 if QUICK else 6

# ---- 2. Doppler positioning Monte Carlo
if '2' in STAGES:
    stage_rng(2)

    pos = {}
    t_start = time.time()
    for city, site in CITIES.items():
        for kinds in (["iridium"], ["orbcomm"], ["iridium", "orbcomm"]):
            for mode in ("none", "fresh", "aged"):
                he, sh, ns, win_total, win_fix = [], [], [], 0, 0
                per_win = []
                for s in range(nstart):
                    ts = s * (86400 / nstart)
                    r = one_window(site, ts, kinds, mode, mc)
                    win_total += 1
                    if r:
                        win_fix += 1
                        per_win.append([a for a, b, c, n in r if c < 500.0])
                        for a, b, c, n in r:
                            he.append(a); sh.append(c); ns.append(n)
                key = f"{city}|{'+'.join(kinds)}|{mode}"
                he, sh = np.array(he), np.array(sh)
                ok = sh < 500.0
                pos[key] = dict(city=city, constellation="+".join(kinds), orbit_error=mode, windows=win_total,
                                windows_with_any_pass=win_fix, n_solutions=int(ok.sum()),
                                cep50=float(np.median(he[ok])) if ok.any() else None,
                                cep95=float(np.percentile(he[ok], 95)) if ok.any() else None,
                                pred_sigma_h_med=float(np.median(sh[ok])) if ok.any() else None,
                                rms_h=float(np.sqrt(np.mean(he[ok] ** 2))) if ok.any() else None,
                                mean_pred_rms=float(np.sqrt(np.mean(sh[ok] ** 2))) if ok.any() else None,
                                sats_median=float(np.median(ns)) if ns else None,
                            cep50_ci95=boot_ci(per_win))
                print(key, {k: (round(v, 1) if isinstance(v, float) else v) for k, v in pos[key].items() if k in ("cep50", "cep95", "pred_sigma_h_med", "rms_h", "n_solutions")}, round(time.time() - t_start))
    json.dump(pos, open(RES / "doppler_positioning.json", "w"), indent=1)
    record_manifest(2, ["doppler_positioning.json"])


# ---- 3. orbit-error sensitivity (Cairo, Iridium)
if '3' in STAGES:
    stage_rng(3)

    sens = {}
    site = CITIES["Cairo"]
    for scale in (0.0, 0.1, 0.3, 1.0, 3.0):
        he = []
        for s in range(nstart):
            ts = s * (86400 / nstart)
            x = geodetic_to_ecef(*site)
            tr, _ = window_tracks(cons["iridium"], JD0, FR0, site, ts, DUR, STEP, 10, FREQ["iridium"])
            if not tr:
                continue
            pb = Problem([(t, SIG_RR) for t in tr], height=site[2], h_sigma=H_SIG)
            truth = [ranges(t, x)[1] for t in tr]
            for m in range(mc):
                obs = [rd + RNG.normal(0, SIG_RR, rd.size) + RNG.normal(0, 1.0) for rd in truth]
                est = [t.apply_error(**draw_orbit_error(RNG, FRESH["iridium"], scale)) for t in tr]
                p0 = np.concatenate([geodetic_to_ecef(site[0] + .1, site[1] - .1, site[2]), np.zeros(len(tr))])
                p, cov, _ = solve(pb, np.concatenate(obs), p0, tracks_leo=est)
                if cov is not None and horizontal_sigma(cov, x)[0] < 500:
                    he.append(horizontal_error(p, x)[0])
        sens[str(scale)] = dict(cep50=float(np.median(he)), cep95=float(np.percentile(he, 95)), n=len(he))
        print("scale", scale, sens[str(scale)])
    # same error draw applied to every satellite in the window (fully correlated across satellites)
    for scale in (1.0, 3.0):
        he = []
        for s_ in range(nstart):
            ts = s_ * (86400 / nstart)
            x = geodetic_to_ecef(*site)
            tr, _ = window_tracks(cons["iridium"], JD0, FR0, site, ts, DUR, STEP, 10, FREQ["iridium"])
            if not tr:
                continue
            pb = Problem([(t, SIG_RR) for t in tr], height=site[2], h_sigma=H_SIG)
            truth = [ranges(t, x)[1] for t in tr]
            for m in range(mc):
                obs = [rd + RNG.normal(0, SIG_RR, rd.size) + RNG.normal(0, 1.0) for rd in truth]
                kw = draw_orbit_error(RNG, FRESH["iridium"], scale)
                est = [t.apply_error(**kw) for t in tr]
                p0 = np.concatenate([geodetic_to_ecef(site[0] + .1, site[1] - .1, site[2]), np.zeros(len(tr))])
                p, cov, _ = solve(pb, np.concatenate(obs), p0, tracks_leo=est)
                if cov is not None and horizontal_sigma(cov, x)[0] < 500:
                    he.append(horizontal_error(p, x)[0])
        sens[f"correlated_{scale}"] = dict(cep50=float(np.median(he)), cep95=float(np.percentile(he, 95)), n=len(he))
        print("correlated scale", scale, sens[f"correlated_{scale}"])
    json.dump(sens, open(RES / "orbit_error_sensitivity.json", "w"), indent=1)
    record_manifest(3, ["orbit_error_sensitivity.json"])


# ---- 4. ionosphere effect (Cairo): systematic slant-TEC change + fluctuations
if '4' in STAGES:
    stage_rng(4)
    site = CITIES['Cairo']

    iono_res = {}
    cases = {"none": None, "quiet (VTEC 30, ROTI 0.07)": (30.0, 0.07), "storm-like (VTEC 60, ROTI 1.82)": (60.0, 1.82)}
    for kind in ("iridium", "orbcomm"):
        for name, cfg in cases.items():
            he = []
            for s in range(nstart):
                r = one_window(site, s * (86400 / nstart), [kind], "fresh", mc, iono_cfg=cfg)
                if r:
                    he += [a for a, b, c, n in r if c < 500]
            iono_res[f"{kind}|{name}"] = dict(cep50=float(np.median(he)), cep95=float(np.percentile(he, 95)), n=len(he),
                                              delay_ratio_vs_L1=iono.ratio_to_gps(FREQ[kind]))
            print(kind, name, iono_res[f"{kind}|{name}"])
    json.dump(iono_res, open(RES / "ionosphere_effect.json", "w"), indent=1)
    record_manifest(4, ["ionosphere_effect.json"])


# ---- 5. visibility and geometry (24 h, 60 s)
if '5' in STAGES:
    stage_rng(5)

    tgrid = np.arange(0, 86400, 60.0)
    fr = FR0 + tgrid / 86400
    ecef = {}
    for k, c in cons.items():
        r, v = c.propagate_ecef(np.full(fr.shape, JD0), fr)
        ecef[k] = r
    geo = {}
    for city, site in CITIES.items():
        for mask in (10, 30, 50, 70):
            g_h, g_v, g_p, g_n = dop_series([ecef["gps"]], site, mask)
            nl = {k: visible(ecef[k], site, mask)[0].sum(0) for k in ("iridium", "orbcomm", "oneweb")}
            geo[f"{city}|{mask}"] = dict(city=city, mask=mask,
                gps_sats_median=float(np.median(g_n)), gps_sats_min=int(g_n.min()),
                gps_fix_pct=float(100 * np.mean(g_n >= 4)),
                gps_hdop_median=float(np.nanmedian(g_h)) if np.isfinite(g_h).any() else None,
                gps_hdop_p95=float(np.nanpercentile(g_h, 95)) if np.isfinite(g_h).any() else None,
                iridium_median=float(np.median(nl["iridium"])), orbcomm_median=float(np.median(nl["orbcomm"])),
                oneweb_median=float(np.median(nl["oneweb"])),
                iridium_gap_pct=float(100 * np.mean(nl["iridium"] == 0)),
                leo_any_pct=float(100 * np.mean((nl["iridium"] + nl["orbcomm"] + nl["oneweb"]) > 0)),
                gps_plus_leo_ge4_pct=float(100 * np.mean((g_n + nl["iridium"] + nl["orbcomm"]) >= 4)))
            h_all, _, _, n_all = dop_series([ecef["gps"], ecef["iridium"], ecef["orbcomm"], ecef["oneweb"]], site, mask)
            # NOTE: this treats Iridium, Orbcomm and OneWeb as if they gave pseudoranges like GPS. They do not in this
            # study (Doppler only, and OneWeb not at all), so it is a sky-geometry indicator, not an achievable HDOP.
            geo[f"{city}|{mask}"]["combined_hdop_median"] = float(np.nanmedian(h_all)) if np.isfinite(h_all).any() else None
            geo[f"{city}|{mask}"]["combined_fix_pct"] = float(100 * np.mean(n_all >= 4))
    geo["_note"] = ("combined_hdop_median and combined_fix_pct treat every visible LEO satellite (including OneWeb) as a "
                    "pseudorange source. The LEO satellites are Doppler-only here, so these are sky-geometry indicators, "
                    "not achievable accuracy.")
    json.dump(geo, open(RES / "geometry.json", "w"), indent=1)
    # time series for plot (Cairo, mask 30)
    site = CITIES["Cairo"]
    ts = {}
    for mask in (10, 50):
        h_g, _, _, n_g = dop_series([ecef["gps"]], site, mask)
        h_c, _, _, n_c = dop_series([ecef["gps"], ecef["iridium"], ecef["orbcomm"], ecef["oneweb"]], site, mask)
        ts[str(mask)] = dict(t_min=(tgrid / 60).tolist(), n_gps=n_g.tolist(), n_all=n_c.tolist(),
                             hdop_gps=[None if not np.isfinite(a) else round(float(a), 2) for a in h_g],
                             hdop_all=[None if not np.isfinite(a) else round(float(a), 2) for a in h_c])
    ts["_note"] = "hdop_all and n_all treat LEO satellites as pseudorange sources; geometry indicator only."
    json.dump(ts, open(RES / "geometry_timeseries_cairo.json", "w"))
    record_manifest(5, ["geometry.json", "geometry_timeseries_cairo.json"])


# ---- 6. hybrid GPS + LEO Doppler: formal horizontal sigma over a 10 min static window (no height prior)
if '6' in STAGES:
    stage_rng(6)

    hyb = {}
    for city, site in CITIES.items():
        x = geodetic_to_ecef(*site)
        for mask in (10, 30, 45, 60):
            res = {"gps_only": [], "gps_leo": []}
            for s in range(6 if QUICK else 12):
                ts_ = s * (86400 / (6 if QUICK else 12))
                tg, tsel_g = window_tracks(cons["gps"], JD0, FR0, site, ts_, 600, 30, mask, FREQ["gps"], "gps")
                tl = []
                for k in ("iridium", "orbcomm"):
                    a, _ = window_tracks(cons[k], JD0, FR0, site, ts_, 600, 30, mask, FREQ[k]); tl += a
                tr_all = tg
                # shared time axis: use per-track epochs; t_s for each gps track
                def sigma_for(gps, leo):
                    if not gps:
                        return None
                    # clock model needs t_s per measurement: stack per-track times
                    pb = Problem([(t, SIG_RR) for t in leo], gps=[(t, 3.0) for t in gps], fr_ref=FR0 + ts_ / 86400.0)
                    p = np.concatenate([x, [0.0, 0.0], np.zeros(len(leo))])
                    J, _ = pb.jacobian(p)
                    w = pb.weights()
                    A = J.T @ (w[:, None] * J)
                    if np.linalg.matrix_rank(A) < A.shape[0] or np.linalg.cond(A) > 1e13:
                        return None
                    cov = np.linalg.inv(A)
                    return horizontal_sigma(cov, x)[0]
                # note: in Problem.model the LEO rows put clock drift b1 into rdot; per-satellite offsets absorb bias
                res["gps_only"].append(sigma_for(tg, []))
                res["gps_leo"].append(sigma_for(tg, tl))
            def stat(v):
                vv = [a for a in v if a is not None]
                return dict(windows=len(v), fixes=len(vv), median=float(np.median(vv)) if vv else None,
                            p95=float(np.percentile(vv, 95)) if vv else None)
            hyb[f"{city}|{mask}"] = dict(city=city, mask=mask, gps_only=stat(res["gps_only"]), gps_leo=stat(res["gps_leo"]))
            print("hybrid", city, mask, hyb[f"{city}|{mask}"]["gps_only"], hyb[f"{city}|{mask}"]["gps_leo"])
    json.dump(hyb, open(RES / "hybrid_formal.json", "w"), indent=1)
    record_manifest(6, ["hybrid_formal.json"])
    print("done")



# ---- 7. hybrid GPS + LEO Doppler with measured LEO orbit error (Monte Carlo, true horizontal error)
if '7' in STAGES:
    stage_rng(7)
    hmc = {}
    mc7 = 3 if QUICK else 6
    for city, site in CITIES.items():
        x = geodetic_to_ecef(*site)
        for mask in (30, 45, 60):
            eg, eh, nwin = [], [], 0
            for s_ in range(6 if QUICK else 12):
                ts_ = s_ * (86400 / (6 if QUICK else 12))
                tg, _ = window_tracks(cons["gps"], JD0, FR0, site, ts_, 600, 30, mask, FREQ["gps"], "gps")
                tl = []
                for k in ("iridium", "orbcomm"):
                    a, _ = window_tracks(cons[k], JD0, FR0, site, ts_, 600, 30, mask, FREQ[k])
                    for t in a:
                        t.cname = k
                    tl += a
                if not tg:
                    continue
                nwin += 1
                fr_ref = FR0 + ts_ / 86400.0
                for m in range(mc7):
                    clk = [RNG.uniform(-100, 100), RNG.uniform(-0.1, 0.1)]
                    off = RNG.normal(0, 1.0, len(tl))
                    p_true = np.concatenate([x, clk, off])
                    pb_true = Problem([(t, SIG_RR) for t in tl], gps=[(t, 3.0) for t in tg], fr_ref=fr_ref)
                    clean = np.concatenate(pb_true.model(p_true))
                    obs = clean + RNG.normal(0, 1, clean.size) * np.sqrt(1.0 / pb_true.weights())
                    # estimator: GPS only
                    pb_g = Problem([], gps=[(t, 3.0) for t in tg], fr_ref=fr_ref)
                    n_g = sum(t.fr.size for t in tl)
                    obs_g = obs[n_g:]
                    # estimator: GPS + LEO with measured element error on the LEO tracks
                    est_leo = [t.apply_error(**draw_orbit_error(RNG, FRESH[t.cname])) for t in tl]
                    p0g = np.concatenate([x + RNG.normal(0, 200, 3), [0.0, 0.0]])
                    pg, covg, _ = solve(pb_g, obs_g, p0g)
                    p0h = np.concatenate([x + RNG.normal(0, 200, 3), [0.0, 0.0], np.zeros(len(tl))])
                    ph, covh, _ = solve(pb_true, obs, p0h, tracks_leo=est_leo)
                    if covg is not None and horizontal_sigma(covg, x)[0] < 500:
                        eg.append(horizontal_error(pg, x)[0])
                    else:
                        eg.append(np.nan)
                    if covh is not None and horizontal_sigma(covh, x)[0] < 500:
                        eh.append(horizontal_error(ph, x)[0])
                    else:
                        eh.append(np.nan)
            eg, eh = np.array(eg), np.array(eh)
            def st(v):
                ok = np.isfinite(v)
                return dict(solved=int(ok.sum()), total=int(v.size), median=float(np.median(v[ok])) if ok.any() else None,
                            p95=float(np.percentile(v[ok], 95)) if ok.any() else None)
            hmc[f"{city}|{mask}"] = dict(city=city, mask=mask, gps_only=st(eg), gps_leo=st(eh))
            print("hybrid MC", city, mask, hmc[f"{city}|{mask}"]["gps_only"], hmc[f"{city}|{mask}"]["gps_leo"])
    json.dump(hmc, open(RES / "hybrid_montecarlo.json", "w"), indent=1)
    record_manifest(7, ["hybrid_montecarlo.json"])
