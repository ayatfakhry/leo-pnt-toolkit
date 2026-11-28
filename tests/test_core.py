import sys, pathlib, datetime as dt
import numpy as np
import pytest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sgp4.api import Satrec, WGS72
from leopnt.frames import *
from leopnt.constellation import Constellation, parse_tle
from leopnt.doppler import *
from leopnt.scenario import window_tracks, CITIES, FREQ
from leopnt import iono, passes, dop

TLE = ROOT / "data" / "tle"
JD0, FR0 = jd_from_datetime(dt.datetime(2026, 11, 28, 0, 0, 0))


def test_sgp4_vallado_vector_sat00005():
    """First reference vector from the public SGP4 verification set (Vallado et al.), epoch state."""
    l1 = "1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753"
    l2 = "2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667"
    s = Satrec.twoline2rv(l1, l2, WGS72)
    e, r, v = s.sgp4(s.jdsatepoch, s.jdsatepochF)
    assert e == 0
    assert np.allclose(r, [7022.46529266, -1400.08296755, 0.03995155], atol=1e-6)
    assert np.allclose(v, [1.893841015, 6.405893759, 4.534807250], atol=1e-8)
    e, r, v = s.sgp4_tsince(360.0)
    assert np.allclose(r, [-7154.03120202, -3783.17682504, -3536.19412294], atol=1e-6)


def test_gmst_matches_sgp4():
    from sgp4.propagation import gstime
    assert abs(gmst(2461000.3)[0] - gstime(2461000.3)) < 1e-9


def test_geodetic_roundtrip():
    for lat, lon, h in [(30.04, 31.23, 20.0), (-33.9, 18.4, 1500.0), (64.1, -21.9, 5.0)]:
        la, lo, hh = ecef_to_geodetic(geodetic_to_ecef(lat, lon, h))
        assert abs(la - lat) < 1e-8 and abs(lo - lon) < 1e-8 and abs(hh - h) < 1e-4


def test_zenith_elevation_is_90():
    x = geodetic_to_ecef(30.0, 31.0, 0.0)
    up = enu_matrix(30.0, 31.0)[2]
    az, el, rng = az_el(x + up * 800e3, x, 30.0, 31.0)
    assert abs(el - 90) < 1e-6 and abs(rng - 800e3) < 1e-3


@pytest.fixture(scope="module")
def iridium():
    return Constellation(parse_tle(TLE / "iridium_gp.tle"))


def test_light_time_consistent(iridium):
    site = CITIES["Cairo"]
    tr, _ = window_tracks(iridium, JD0, FR0, site, 3600, 900, 10, 10, FREQ["iridium"])
    x = geodetic_to_ecef(*site)
    rho, rd = ranges(tr[0], x)
    assert np.all((rho > 7e5) & (rho < 3.6e6))
    assert np.all(np.abs(rd) < 7e3)


def test_noise_free_recovery(iridium):
    site = CITIES["Cairo"]
    x = geodetic_to_ecef(*site)
    tr, _ = window_tracks(iridium, JD0, FR0, site, 3600, 900, 10, 10, FREQ["iridium"])
    pb = Problem([(t, 0.2) for t in tr], height=site[2], h_sigma=10.0)
    obs = np.concatenate([ranges(t, x)[1] + 0.7 for t in tr])
    p0 = np.concatenate([geodetic_to_ecef(site[0] + 0.3, site[1] - 0.3, site[2]), np.zeros(len(tr))])
    p, cov, _ = solve(pb, obs, p0)
    assert horizontal_error(p, x)[0] < 1e-3


def test_monte_carlo_matches_formal_covariance(iridium):
    """Noise-only Monte Carlo scatter must agree with the formal covariance (a self-consistency check of the estimator)."""
    site = CITIES["Cairo"]
    x = geodetic_to_ecef(*site)
    rng = np.random.default_rng(3)
    ratios = []
    for ts in (3600, 4500, 5400):
        tr, _ = window_tracks(iridium, JD0, FR0, site, ts, 900, 10, 10, FREQ["iridium"])
        if len(tr) < 2:
            continue
        pb = Problem([(t, 0.2) for t in tr], height=site[2], h_sigma=10.0)
        truth = [ranges(t, x)[1] for t in tr]
        errs, sig = [], None
        for _ in range(150):
            obs = np.concatenate([a + rng.normal(0, 0.2, a.size) for a in truth])
            p0 = np.concatenate([x + [50, -50, 20], np.zeros(len(tr))])
            p, cov, _ = solve(pb, obs, p0)
            errs.append(horizontal_error(p, x)[0] ** 2)
            sig = horizontal_sigma(cov, x)[0]
        ratios.append(np.sqrt(np.mean(errs)) / sig)
    assert ratios and all(0.8 < r < 1.25 for r in ratios), ratios


def test_zero_orbit_error_is_identity(iridium):
    tr, _ = window_tracks(iridium, JD0, FR0, CITIES["Cairo"], 3600, 900, 10, 10, FREQ["iridium"])
    t2 = tr[0].apply_error(0, 0, 0, 0.0)
    assert np.allclose(t2.r, tr[0].r)


def test_along_track_error_moves_position(iridium):
    tr, _ = window_tracks(iridium, JD0, FR0, CITIES["Cairo"], 3600, 900, 10, 10, FREQ["iridium"])
    t2 = tr[0].apply_error(0, 1000.0, 0, 0.0)
    d = np.linalg.norm(t2.r - tr[0].r, axis=-1) * 1e3
    assert np.allclose(d, 1000.0, atol=1e-6)


def test_iono_ratio():
    assert abs(iono.ratio_to_gps(137.5e6) - 131.3) < 0.2
    assert abs(iono.delay_m(1.0, 1.57542e9) - 0.1624) < 1e-3   # 1 TECU at L1 = 0.162 m


def test_pass_prediction_matches_skyfield():
    from skyfield.api import load, EarthSatellite, wgs84
    ts = load.timescale()
    l = [x.rstrip() for x in open(TLE / "iridium_gp.tle") if x.strip()][:3]
    sat = Satrec.twoline2rv(l[1], l[2], WGS72)
    site = CITIES["Cairo"]
    ps = passes.find_passes(sat, l[0], site, JD0, FR0, hours=24, mask_deg=10, freq_hz=1.6215e9, step_s=10)
    assert ps
    p = max(ps, key=lambda q: q.max_el)
    sf = EarthSatellite(l[1], l[2], l[0], ts)
    topos = wgs84.latlon(site[0], site[1], elevation_m=site[2])
    k = len(p.t_s) // 2
    t = ts.tt_jd(JD0 + FR0 + p.t_s[k] / 86400.0 + 69.184 / 86400.0)   # TT-UTC about 69.2 s in 2026
    alt, az, dist = (sf - topos).at(t).altaz()
    assert abs(alt.degrees - p.el[k]) < 0.15
    d_az = (az.degrees - p.az[k] + 180) % 360 - 180
    assert abs(d_az) < 0.3 or p.el[k] > 80


def test_doppler_curve_sign_and_magnitude():
    sat = Satrec.twoline2rv(*[x.rstrip() for x in open(TLE / "iridium_gp.tle") if x.startswith(("1 ", "2 "))][:2], WGS72)
    ps = passes.find_passes(sat, "x", CITIES["Cairo"], JD0, FR0, 24, 10, 1.6215e9)
    p = max(ps, key=lambda q: q.max_el)
    assert p.doppler_hz[0] > 0 > p.doppler_hz[-1]            # approaching then receding
    assert 25e3 < abs(p.doppler_hz[0]) < 45e3                 # tens of kHz at L-band


def test_dop_sanity():
    gps = Constellation(parse_tle(TLE / "gps_gp.tle"))
    fr = FR0 + np.arange(0, 3600, 60) / 86400.0
    r, v = gps.propagate_ecef(np.full(fr.shape, JD0), fr)
    h, vv, p, n = dop.dop_series([r], CITIES["Cairo"], 10)
    assert np.nanmedian(p) < 3.0 and n.min() >= 4


def test_iono_rate_has_carrier_phase_sign(iridium):
    """Rising satellite: slant TEC falls, group delay falls, so the phase-derived range rate error is positive."""
    site = CITIES["Cairo"]
    tr, _ = window_tracks(iridium, JD0, FR0, site, 0.0, 900.0, 10.0, 10, FREQ["orbcomm"])
    t = tr[0]
    xyz = geodetic_to_ecef(*site)
    th = gmst(t.jd + t.fr)
    sat = np.einsum("tij,tj->ti", rot_z(th), t.r[1]) * 1e3
    _, el, _ = az_el(sat, xyz, site[0], site[1])
    err = iono.rdot_error(t, site, 30.0, 0.0, np.random.default_rng(0))
    rising = np.gradient(el) > 0
    assert np.all(err[rising] > 0) and np.all(err[~rising] <= 0)


def test_height_prior_needs_sigma(iridium):
    site = CITIES["Cairo"]
    tr, _ = window_tracks(iridium, JD0, FR0, site, 0.0, 900.0, 10.0, 10, FREQ["iridium"])
    pb = Problem([(t, 0.2) for t in tr], height=site[2], h_sigma=None)
    x = geodetic_to_ecef(*site)
    with pytest.raises(ValueError):
        solve(pb, np.concatenate([ranges(t, x)[1] for t in tr]), np.concatenate([x, np.zeros(len(tr))]))


def test_results_manifest_covers_every_stage():
    import json
    man = json.load(open(ROOT / "results" / "manifest.json"))
    assert set(man["stages"]) >= set("1234567")
    for st, m in man["stages"].items():
        assert m["seed"] == [20261128, int(st)] and not m["quick"]
        for f in m["files"]:
            assert (ROOT / "results" / f).exists()
