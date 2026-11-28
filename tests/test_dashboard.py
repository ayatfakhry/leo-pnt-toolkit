"""Tests for the dashboard: numbers on screen equal the results files, nothing is hard-coded, the static page is in
sync with the files, and the browser pass planner agrees with the Python one."""
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import data  # noqa: E402
import build_static  # noqa: E402

APP_SOURCES = [ROOT / "dashboard" / "app.py", ROOT / "dashboard" / "static" / "app.js",
               ROOT / "dashboard" / "build_static.py", ROOT / "dashboard" / "data.py"]


def raw(name):
    return json.load(open(ROOT / name))


def test_headline_values_come_from_results_file():
    pos = raw("results/doppler_positioning.json")
    shown = data.positioning("Cairo", "iridium")
    for mode in data.MODES:
        r = pos[f"Cairo|iridium|{mode}"]
        assert shown[mode]["cep50"]["value"] == r["cep50"]
        assert shown[mode]["ci95"]["value"] == r["cep50_ci95"]
        assert shown[mode]["cep50"]["source"] == "results/doppler_positioning.json"


def test_observability_rows_and_rule():
    ob = raw("results/observability.json")
    rows = data.observability()["rows"]
    assert [r["N"] for r in rows] == [r["N"] for r in ob["rows"] if r["mode"] == "orbit_error"]
    for r in rows:
        assert r["rule_m"]["value"] == pytest.approx(ob["sigma_along_m"] * np.sqrt(2.0 / r["N"]))
    assert data.observability()["meta"]["complete"] is True


def test_age_bins_match_manifest_and_orbit_table():
    b = data.age_bins()
    assert b["fresh"]["value"] == [0, 0.5] and b["aged"]["value"] == [1, 2]
    ages = [(x["age_from"], x["age_to"]) for x in raw("results/orbit_error.json")["iridium"]]
    assert (0, 0.5) in ages and (1, 2) in ages


def _result_numbers():
    """Rounded forms of the numbers the dashboards display, used to catch hard-coded copies in the code."""
    vals = [v["cep50"] for v in raw("results/doppler_positioning.json").values() if v["cep50"]]
    vals += [r["pooled_rms_h_m"] for r in raw("results/observability.json")["rows"]]
    s = data.satnogs()
    out = {f"{v:.1f}" for v in vals if v >= 10} | {f"{v:,.0f}" for v in vals if v >= 100}
    out |= {f"{s['median_abs_shift_s']['value']:.2f}", f"{s['clean_median_abs_shift_s']['value']:.2f}",
            f"{s['p90_abs_shift_s']['value']:.1f}"}
    return out


def test_no_result_numbers_hard_coded_in_dashboard_code():
    nums = _result_numbers()
    for path in APP_SOURCES:
        text = path.read_text()
        found = [n for n in nums if re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", text)]
        assert not found, f"{path.name} contains result numbers {found}; read them from results/ instead"


def test_satnogs_recomputed_and_criterion_not_met():
    s = data.satnogs()
    crit = s["criterion"]
    assert crit["max_median_shift_s"]["value"] == 0.3 and crit["min_passes"]["value"] == 15
    assert s["criterion_met"] is False and s["clean_subset_meets_criterion"] is False
    # the README sentence agrees with the per-pass fits
    readme = (ROOT / "README.md").read_text()
    assert f"median fitted time shift {s['median_abs_shift_s']['value']:.2f} s" in readme
    assert f"p90 {s['p90_abs_shift_s']['value']:.1f} s" in readme
    assert f"{s['n_clean']['value']} passes has {s['clean_median_abs_shift_s']['value']:.2f} s" in readme


def test_limits_panel_contents():
    lim = data.limits()
    assert any("SatNOGS" in b for b in lim["readme"])
    assert any("preregistration" in r["title"].lower() for r in lim["further"])


def test_static_page_is_in_sync_with_results(tmp_path):
    fresh = build_static.build(tmp_path / "d.html").read_text()
    committed = (ROOT / "docs" / "dashboard.html").read_text()
    assert fresh == committed, "docs/dashboard.html is stale: run python dashboard/build_static.py"


def test_static_page_embeds_the_same_numbers():
    html = (ROOT / "docs" / "dashboard.html").read_text()
    m = re.search(r"window\.DATA = (\{.*?\});</script>", html, re.S)
    payload = json.loads(m.group(1).replace("<\\/", "</"))
    pos = raw("results/doppler_positioning.json")
    for k, v in payload["positioning"].items():
        for mode in data.MODES:
            assert v[mode]["cep50"]["value"] == pos[f"{k}|{mode}"]["cep50"]
    assert payload["limits"]["satnogs"]["criterion_met"] is False


def test_python_planner_basic_sanity():
    lat, lon, h = data.CITIES["Cairo"]
    p = data.plan_passes(lat, lon, h, "iridium", dt.datetime(2026, 11, 28, 4, 0), hours=6, mask_deg=10)
    assert p["passes"]
    for x in p["passes"]:
        assert x["max_el"] >= 10 and x["duration_s"] > 0
        assert x["doppler_max_hz"] < 1.6215e9 * 7.5e3 / 299792458.0 * 1.01   # |rdot| below orbital speed
    with pytest.raises(ValueError):
        data.plan_passes(100, 0, 0)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("city,con", [("Cairo", "iridium"), ("Dubai", "orbcomm")])
def test_browser_planner_matches_python(city, con, tmp_path):
    lat, lon, h = data.CITIES[city]
    start = dt.datetime(2026, 11, 28, 4, 0)
    py = data.plan_passes(lat, lon, h, con, start, hours=12, mask_deg=10)["passes"]
    script = tmp_path / "run.js"
    script.write_text(
        "global.satellite = require(process.argv[2]); const P = require(process.argv[3]); const a = JSON.parse(process.argv[4]);"
        "const ps = P.plan(require('fs').readFileSync(a.tle, 'utf8'), a.site, new Date(a.start), a.hours, a.mask, a.freq, 6.0, 10.0);"
        "console.log(JSON.stringify(ps.map(p => [p.name, p.aos, p.max_el, p.doppler_max_hz, p.report.max_az_rate, p.element_age_days])));")
    arg = json.dumps(dict(tle=str(data.TLE_DIR / f"{con}_gp.tle"), site=[lat, lon, h], start=start.isoformat() + "Z",
                          hours=12, mask=10, freq=data.FREQ[con]))
    static = ROOT / "dashboard" / "static"
    js = json.loads(subprocess.check_output(["node", str(script), str(static / "vendor" / "satellite.min.js"),
                                             str(static / "planner.js"), arg]))
    assert len(js) == len(py)
    for p, j in zip(py, js):
        assert j[0] == p["name"] and j[1] == (p["aos_utc"] - start).total_seconds()
        assert j[2] == pytest.approx(p["max_el"], abs=1e-3)
        assert j[3] == pytest.approx(p["doppler_max_hz"], abs=1.0)
        assert j[4] == pytest.approx(p["report"]["max_az_rate"], abs=1e-3)
        assert j[5] == pytest.approx(p["element_age_days"], abs=1e-6)


def test_streamlit_app_runs_and_shows_file_values():
    st_testing = pytest.importorskip("streamlit.testing.v1")
    at = st_testing.AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=180).run()
    assert not at.exception
    pos = data.positioning("Cairo", "iridium")
    shown = [m.value for m in at.metric]
    assert shown == [f"{pos[k]['cep50']['value']:,.0f} m" for k in data.MODES]
    assert any("NOT met" in e.value for e in at.error)
