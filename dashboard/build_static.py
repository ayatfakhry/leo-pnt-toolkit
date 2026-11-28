"""Build docs/dashboard.html: a single self-contained page (no network needed) with the same four panels as the
Streamlit app. The numbers are taken from the results files through dashboard/data.py and embedded as JSON; the
pass planner runs in the browser (satellite.js + dashboard/static/planner.js, checked against the Python planner
in tests/test_dashboard.py).

Usage: python dashboard/build_static.py [output.html]
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import data  # noqa: E402

STATIC = HERE / "static"


def payload():
    cities, cons = data.positioning_options()
    lim = data.limits()
    return dict(
        version=data.version(),
        observability=data.observability(),
        cities=cities, constellations=cons,
        positioning={f"{c}|{k}": data.positioning(c, k) for c in cities for k in cons},
        age_bins=data.age_bins(),
        growth={k: data.orbit_error_growth(k) for k in data.PLANNER_CONSTELLATIONS},
        orbit_error={k: [dict(age_from=b["age_from"], age_to=b["age_to"], T_med=b["T_med"])
                         for b in data.load("results/orbit_error.json")[k]] for k in data.PLANNER_CONSTELLATIONS},
        limits=lim,
        manifest=data.manifest(),
        snapshot_utc=data.snapshot_utc().isoformat(timespec="seconds"),
        tle={k: (data.TLE_DIR / f"{k}_gp.tle").read_text() for k in data.PLANNER_CONSTELLATIONS},
        freq={k: data.FREQ[k] for k in data.PLANNER_CONSTELLATIONS},
        cities_xyz={k: list(v) for k, v in data.CITIES.items()},
    )


def script_safe(text):
    """Keep embedded text from closing the <script> element."""
    return text.replace("</", "<\\/")


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LEO-PNT Toolkit dashboard</title>
<style>__CSS__</style></head><body>
<header><div class="wrap">
<h1>LEO-PNT Toolkit dashboard</h1>
<p>Doppler positioning of a static receiver from Iridium and Orbcomm, <b>simulated</b> with public orbit elements.
Version __VERSION__. Every number on this page is read from the repository's <code style="color:#12304f">results/</code>
and <code style="color:#12304f">validation/</code> files; the line under each chart names the file and key.</p>
<nav class="tabs" role="tablist">
<button data-tab="t1" aria-selected="true">Error vs satellites</button>
<button data-tab="t2" aria-selected="false">Error vs element age</button>
<button data-tab="t3" aria-selected="false">Pass planner</button>
<button data-tab="t4" aria-selected="false">Limits and negative results</button>
</nav></div></header>
<main class="wrap">
<div class="banner"><b>Simulation only.</b> No real Iridium or Orbcomm signal was processed. The real-data check
(SatNOGS, ISS) did <b>not</b> meet its preregistered criterion. See "Limits and negative results".</div>

<section class="panel active" id="t1">
<h2>Error against number of satellites: Monte Carlo against σ·√(2/N)</h2>
<p id="obs-intro"></p>
<label style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="obs-n1" style="min-width:0">
Include N = 1 (poorly conditioned, log scale)</label>
<div class="card" id="obs-chart"></div>
<div class="tw" id="obs-table"></div>
<div class="card note">N = 1 is in the table but should not be read against the rule: with one satellite the geometry
is poorly conditioned and a few windows dominate the pooled rms. Errors here are along-track only and independent
across satellites; real orbit errors also have a common part that more satellites do not remove.</div>
<div id="obs-src"></div>
</section>

<section class="panel" id="t2">
<h2>Error against orbit-element age</h2>
<div class="row"><label>City<select id="age-city"></select></label><label>Satellites<select id="age-con"></select></label></div>
<div class="kpis" id="age-kpis" style="margin-top:12px"></div>
<div class="card" id="age-chart"></div>
<div id="age-src"></div>
<h3>Where the orbit error comes from</h3>
<p>Public (GP) elements against operator-derived (SupGP) elements, propagated to common times. SupGP is not ground
truth and ages too.</p>
<div class="card" id="growth-chart"></div>
</section>

<section class="panel" id="t3">
<h2>Pass planner</h2>
<p>Uses the pinned element snapshot fetched <span id="pp-snap"></span> UTC (<code>data/tle/SNAPSHOT.txt</code>),
embedded in this page. Predictions get worse as the elements age; the table shows the measured median along-track
discrepancy for each pass's element age (<code>results/orbit_error.json</code>, <code>T_med</code>).</p>
<div class="card"><div class="row">
<label>Location<select id="pp-loc"></select></label>
<label>Latitude (deg)<input id="pp-lat" type="number" step="0.0001" min="-90" max="90"></label>
<label>Longitude (deg)<input id="pp-lon" type="number" step="0.0001" min="-180" max="180"></label>
<label>Height (m)<input id="pp-h" type="number" step="1"></label>
<label>Constellation<select id="pp-con"></select></label>
<label>Start (UTC)<input id="pp-start" type="datetime-local"></label>
<label>Hours<input id="pp-hours" type="number" min="1" max="48" value="12"></label>
<label>Mask (deg)<input id="pp-mask" type="number" min="0" max="60" value="10"></label>
<label>Rotator az limit (deg/s)<input id="pp-rot" type="number" min="0.5" max="30" step="0.5" value="6"></label>
<button class="primary" id="pp-go">Predict passes</button>
</div></div>
<div id="pp-msg"></div><p id="pp-count"></p>
<div class="tw" id="pp-table"></div>
<div class="src">* already above the mask at the start time. Click a row to plot that pass.</div>
<div class="grid2"><div class="card" id="pp-sky"></div><div class="card" id="pp-dop"></div></div>
<div id="pp-rep"></div>
<div class="src">SGP4 via satellite.js (MIT licence), TEME→ECEF and passes ported from <code>leopnt.passes</code>
(10 s steps). Frequencies are nominal.</div>
</section>

<section class="panel" id="t4">
<h2>Limits and negative results</h2>
<div class="card alert" id="lim-satnogs"></div>
<div class="card" id="lim-chart"></div>
<h3>Assumptions and limits (README, as written)</h3>
<ul class="limits" id="lim-readme"></ul>
<h3>Further limits</h3>
<ul class="limits" id="lim-further"></ul>
</section>

<details class="card"><summary><b>Provenance: how each results file was produced</b></summary><div class="tw" id="prov"></div></details>
</main>
<footer><div class="wrap">LEO-PNT Toolkit v__VERSION__. MIT licence. Built by <code>dashboard/build_static.py</code>.</div></footer>
<script>__SATJS__</script>
<script>__PLANNER__</script>
<script>window.DATA = __DATA__;</script>
<script>__APP__</script>
</body></html>
"""


def build(out=None):
    out = pathlib.Path(out) if out else data.ROOT / "docs" / "dashboard.html"
    html = TEMPLATE
    for key, text in (("__CSS__", (STATIC / "style.css").read_text()),
                      ("__SATJS__", script_safe((STATIC / "vendor" / "satellite.min.js").read_text())),
                      ("__PLANNER__", script_safe((STATIC / "planner.js").read_text())),
                      ("__DATA__", script_safe(json.dumps(payload(), default=str, separators=(",", ":")))),
                      ("__APP__", script_safe((STATIC / "app.js").read_text())),
                      ("__VERSION__", data.version())):
        html = html.replace(key, text)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    return out


if __name__ == "__main__":
    p = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"wrote {p} ({p.stat().st_size / 1024:.0f} KiB)")
