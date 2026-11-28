"""Build docs/index.html from results/*.json (static page, no JavaScript needed)."""
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from leopnt import __version__
R = ROOT / "results"
pos = json.load(open(R / "doppler_positioning.json"))
se = json.load(open(R / "orbit_error_sensitivity.json"))
io = json.load(open(R / "ionosphere_effect.json"))
oe = json.load(open(R / "orbit_error.json"))
geo = json.load(open(R / "geometry.json"))
hyb = json.load(open(R / "hybrid_formal.json"))
pe = json.load(open(R / "pass_example.json"))
hm = json.load(open(R / "hybrid_montecarlo.json"))
ob = json.load(open(R / "observability.json"))
_oe = [r for r in ob["rows"] if r["mode"] == "orbit_error"]
obs_line = "; ".join(f"N={r['N']}: {r['pooled_rms_h_m']:.0f} m against {r['rule_of_thumb_m']:.0f} m" for r in _oe if r["N"] >= 2)
n1 = _oe[0]["pooled_rms_h_m"]; e1 = _oe[0]["pooled_rms_east_m"]; n1e = _oe[0]["pooled_rms_north_m"]; e2 = _oe[1]["pooled_rms_east_m"]; n2 = _oe[1]["pooled_rms_north_m"]

def f(v, d=0):
    return "n/a" if v is None else f"{v:,.{d}f}"

def ci(d):
    v = d.get('cep50_ci95')
    return 'n/a' if not v else f'{v[0]:,.0f} to {v[1]:,.0f}'

def pos_rows():
    rows = []
    for city in ("Cairo", "Riyadh", "Dubai"):
        for kinds in ("iridium", "orbcomm", "iridium+orbcomm"):
            a, b, c = (pos[f"{city}|{kinds}|{m}"] for m in ("none", "fresh", "aged"))
            rows.append(f"<tr><td>{city}</td><td>{kinds.replace('+', ' + ')}</td><td>{f(a['sats_median'],1)}</td><td>{a['n_solutions']}</td>"
                        f"<td>{f(a['cep50'])}</td><td>{f(b['cep50'])} <span class='small'>({ci(b)})</span></td><td>{f(b['cep95'])}</td><td>{f(c['cep50'])} <span class='small'>({ci(c)})</span></td><td>{f(c['cep95'])}</td></tr>")
    return "\n".join(rows)

def oe_rows():
    out = []
    for k in ("iridium", "orbcomm", "oneweb"):
        for b in oe[k]:
            out.append(f"<tr><td>{k}</td><td>{b['age_from']} to {b['age_to']} d</td><td>{b['n_sats']}</td><td>{b['n']}</td><td>{f(b['R_med'])}</td><td>{f(b['T_med'])}</td><td>{f(b['N_med'])}</td><td>{f(b['e3_p90'])}</td><td>{f(b['e3_p95'])}</td></tr>")
    return "\n".join(out)

def hyb_rows():
    out = []
    for city in ("Cairo", "Riyadh", "Dubai"):
        for m in (10, 30, 45, 60):
            h = hyb[f"{city}|{m}"]
            g, l = h["gps_only"], h["gps_leo"]
            out.append(f"<tr><td>{city}</td><td>{m}</td><td>{g['fixes']}/{g['windows']}</td><td>{f(g['median'],1)}</td><td>{l['fixes']}/{l['windows']}</td><td>{f(l['median'],1)}</td></tr>")
    return "\n".join(out)

def hm_rows():
    out = []
    for city in ("Cairo", "Riyadh", "Dubai"):
        for m in (30, 45, 60):
            h = hm[f"{city}|{m}"]
            g, l = h["gps_only"], h["gps_leo"]
            out.append(f"<tr><td>{city}</td><td>{m}</td><td>{g['solved']}/{g['total']}</td><td>{f(g['median'],1)}</td><td>{f(g['p95'],1)}</td><td>{l['solved']}/{l['total']}</td><td>{f(l['median'],1)}</td><td>{f(l['p95'],1)}</td></tr>")
    return "\n".join(out)

def geo_rows():
    out = []
    for city in ("Cairo", "Riyadh", "Dubai"):
        for m in (10, 30, 50, 70):
            g = geo[f"{city}|{m}"]
            out.append(f"<tr><td>{city}</td><td>{m}</td><td>{f(g['gps_sats_median'],0)}</td><td>{f(g['gps_fix_pct'],1)}</td><td>{f(g['iridium_median'],0)}</td><td>{f(g['iridium_gap_pct'],0)}</td><td>{f(g['gps_plus_leo_ge4_pct'],1)}</td></tr>")
    return "\n".join(out)

def _rng(keys):
    v = [pos[k]["cep50"] for k in keys if pos[k]["cep50"] is not None]
    return f"{min(v):,.0f} to {max(v):,.0f}"
_cities = ("Cairo", "Riyadh", "Dubai")
perfect_range = _rng([f"{c_}|{k}|none" for c_ in _cities for k in ("iridium", "iridium+orbcomm")])
fresh_range = _rng([f"{c_}|{k}|fresh" for c_ in _cities for k in ("iridium", "orbcomm", "iridium+orbcomm")])
aged_range = _rng([f"{c_}|{k}|aged" for c_ in _cities for k in ("iridium", "orbcomm", "iridium+orbcomm")])

def hybrid_summary():
    """Plain-language summary computed from hybrid_montecarlo.json (no hand-written verdict)."""
    better_med, more_solved, worse_med = [], [], []
    for key, h in hm.items():
        g, l = h["gps_only"], h["gps_leo"]
        lab = key.replace("|", " at ") + " deg"
        if l["solved"] > g["solved"]:
            more_solved.append(f"{lab} ({l['solved']} against {g['solved']} of {g['total']} draws)")
        if g["median"] is not None and l["median"] is not None:
            if l["median"] < 0.9 * g["median"]:
                better_med.append(lab)
            elif l["median"] > 1.1 * g["median"]:
                worse_med.append(lab)
    parts = []
    parts.append("lower median error by more than 10 % in: " + (", ".join(better_med) if better_med else "no case"))
    parts.append("higher median error by more than 10 % in: " + (", ".join(worse_med) if worse_med else "no case"))
    parts.append("more draws with a solution in: " + (", ".join(more_solved) if more_solved else "no case"))
    return "With the measured element error included, adding LEO Doppler to GPS gives " + "; ".join(parts) + "."

c, fr, ag = pos["Cairo|iridium|none"], pos["Cairo|iridium|fresh"], pos["Cairo|iridium|aged"]

ion_q = io["orbcomm|quiet (VTEC 30, ROTI 0.07)"]; ion_s = io["orbcomm|storm-like (VTEC 60, ROTI 1.82)"]; ion_0 = io["orbcomm|none"]
html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LEO-PNT Toolkit: positioning from satellites of opportunity</title>
<style>
:root{{--navy:#12304f;--ink:#1b2430;--mut:#5a6677;--bg:#f4f7fb;--card:#fff;--line:#dbe3ee;--blue:#1f5fa8;--or:#d95f02}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg)}}
.wrap{{max-width:1040px;margin:0 auto;padding:0 20px}}header{{background:var(--navy);color:#fff;padding:36px 0 30px}}
h1{{margin:0 0 8px;font-size:2rem;line-height:1.2}}header p{{margin:0;max-width:760px;color:#d3e0ef}}
nav a{{color:#cfe0f3;margin-right:16px;font-size:.95rem}}h2{{margin:38px 0 8px;font-size:1.4rem}}h3{{margin:20px 0 6px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:18px 0}}
.kpi b{{display:block;font-size:1.7rem;color:var(--blue)}}.kpi span{{color:var(--mut);font-size:.92rem}}
img{{max-width:100%;height:auto;border:1px solid var(--line);border-radius:8px;background:#fff}}
table{{border-collapse:collapse;width:100%;font-size:.88rem;background:#fff}}th,td{{border:1px solid var(--line);padding:5px 8px;text-align:right}}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){{text-align:left}}th{{background:#eef3fa}}.tw{{overflow-x:auto}}
.small{{font-size:.88rem;color:var(--mut)}}code{{background:#eef3fa;padding:1px 5px;border-radius:4px}}
.warn{{border-left:4px solid var(--or)}}footer{{padding:30px 0;color:var(--mut);font-size:.9rem}}
@media(max-width:600px){{h1{{font-size:1.5rem}}}}
</style></head><body>
<header><div class="wrap"><nav><a href="#results">Results</a><a href="#orbit">Orbit error</a><a href="#iono">Ionosphere</a><a href="#geometry">Geometry</a><a href="#pass">Pass planner</a><a href="#limits">Limits</a><a href="dashboard.html">Interactive dashboard</a><a href="https://github.com/ayatfakhry/leo-pnt-toolkit">Code</a></nav>
<h1 style="margin-top:14px">LEO-PNT Toolkit</h1>
<p>A reproducible simulation study of Doppler positioning from Iridium and Orbcomm satellites using only public data, for Cairo, Riyadh and Dubai. With element-set errors estimated from public elements against operator-derived elements, a static receiver reaches {fresh_range} m median error with fresh elements and {aged_range} m with 1 to 2 day old elements (medians across cities and constellations). The age of the orbit data, not the geometry, is the dominant limit. Not validated against real signal recordings.</p></div></header>
<main class="wrap">
<div class="kpis">
<div class="kpi card"><b>{f(c['cep50'])} m</b><span>median horizontal error with perfect orbits (Cairo, Iridium, 15 min)</span></div>
<div class="kpi card"><b>{f(fr['cep50'])} m</b><span>with the measured error of fresh public orbit elements</span></div>
<div class="kpi card"><b>{f(ag['cep50'])} m</b><span>with 1 to 2 day old elements</span></div>
<div class="kpi card"><b>{f(ion_q['cep50']/ion_0['cep50'],0)}x</b><span>worse at 137 MHz (Orbcomm) when the ionosphere is left uncorrected</span></div>
</div>
<div class="card warn"><b>Read this first.</b> Everything here is a simulation under public-data constraints (feasibility, not performance). Real Iridium and Orbcomm signals were not recorded or processed, so nothing is validated against real data. The noise level (0.2 m/s), the per-satellite offset (1 m/s) and the 10 m height aid are assumptions. The element-set discrepancy is measured from one snapshot; applying it to the simulated satellites is an assumption (see Limits). A comparison with public SatNOGS Doppler tracks was tried; its preregistered criterion was not met (see below).</div>

<h2 id="results">What the simulation shows</h2>
<ul>
<li><b>The age of the orbit data sets the floor.</b> With perfect orbits a 15 minute Doppler fix from Iridium lands within about {f(c['cep50'])} m (median). With the measured error of fresh public elements, about {f(fr['cep50'])} m. With 1 to 2 day old elements, about {f(ag['cep50'])} m.</li>
<li><b>The estimator is self-consistent.</b> Without orbit error, Monte Carlo scatter matches the formal covariance within 25 percent (unit test). That check covers noise only. The {perfect_range} m perfect-orbit figure (Iridium and Iridium + Orbcomm, all cities) is estimator performance under the stated assumptions, not system performance.</li>
<li><b>Low frequency is expensive.</b> The first-order ionospheric delay at Orbcomm's 137 MHz is {io['orbcomm|none']['delay_ratio_vs_L1']:.0f} times that at GPS L1. Uncorrected, the median fix error grows from {f(ion_0['cep50'])} m to {f(ion_q['cep50'])} m (30 TECU) and {f(ion_s['cep50'])} m (60 TECU with ROTI 1.82, the value seen at Rabat on 10 May 2024 in the companion ionosphere observatory). At 1.6 GHz the effect is negligible next to the element-set discrepancy. The TEC values are scenarios, and ROTI 1.82 is a rate index, not a TEC value. At that irregularity level, scintillation at 137 MHz would probably break signal tracking, so the numbers are a lower bound. Real systems use dual-frequency or model corrections, which are not simulated.</li>
<li><b>LEO adds little to GPS here.</b> Few Iridium or Orbcomm satellites are overhead at once. {hybrid_summary()} At low masks GPS alone is already at the metre level (see the hybrid table).</li>
</ul>
<h3>Doppler positioning, by city and orbit quality</h3>
<p class="small">Static receiver, 15 minute window, 10 second sampling, elevation mask 10 degrees, height known to 10 m, range-rate noise 0.2 m/s, one unknown 1 m/s transmitter offset per satellite. 24 start times per row, 6 noise and orbit-error draws each. Errors are horizontal, in metres.</p>
<div class="card"><img src="img/doppler_positioning.png" alt="Median horizontal error by city, constellation and orbit quality"></div>
<div class="tw"><table><tr><th>City</th><th>Satellites</th><th>Median sats</th><th>Fixes</th><th>Perfect orbit, median</th><th>Fresh, median (95% CI)</th><th>Fresh, 95th</th><th>1-2 d old, median (95% CI)</th><th>1-2 d old, 95th</th></tr>
{pos_rows()}</table></div>
<div class="card"><img src="img/orbit_sensitivity.png" alt="Position error against orbit error scale" style="max-width:520px"></div>
<p class="small">Errors above are drawn independently per satellite. If one draw is shared by all satellites in the window (fully correlated), the Cairo Iridium median at 1x rises from {f(se['1.0']['cep50'])} to {f(se['correlated_1.0']['cep50'])} m, and at 3x from {f(se['3.0']['cep50'])} to {f(se['correlated_3.0']['cep50'])} m. Scaling the measured error by 0.1, 0.3, 1 and 3 moves the Cairo Iridium median from {f(se['0.1']['cep50'])} to {f(se['0.3']['cep50'])}, {f(se['1.0']['cep50'])} and {f(se['3.0']['cep50'])} m, against {f(se['0.0']['cep50'])} m at zero.</p>

<h2 id="orbit">Measured element-set discrepancy</h2>
<p>CelesTrak publishes ordinary general-perturbation elements (GP) and supplemental elements (SupGP) derived from operator ephemerides. Both sets are propagated with SGP4 to common times, every 3 hours over 72 hours starting at the later of the two epochs, and compared in radial, along-track and cross-track components. Age is the time since the GP epoch. The discrepancy is a proxy for the error of the public elements. SupGP is not ground truth and also ages, so the numbers describe the pair together. One snapshot only (28 November 2026), and the rise at 2 to 3 days may include manoeuvres, outliers and small samples. Only Iridium (80 satellites) has enough data for a firm statement; Orbcomm has 6 satellites and OneWeb is shown for reference but not used in positioning.</p>
<div class="card"><img src="img/orbit_error.png" alt="Orbit error growth with element age"></div>
<div class="tw"><table><tr><th>Constellation</th><th>Age of GP set</th><th>Satellites</th><th>Samples</th><th>Radial median (m)</th><th>Along-track median (m)</th><th>Cross-track median (m)</th><th>3D 90th pct (m)</th><th>3D 95th pct (m)</th></tr>{oe_rows()}</table></div>

<h2 id="iono">Ionosphere at VHF versus L-band</h2>
<div class="card"><img src="img/ionosphere.png" alt="Effect of ionosphere on Doppler position error"></div>
<p class="small">First-order delay 40.3 TEC / f^2, single-layer mapping function at 350 km. VTEC 30 and 60 TECU and ROTI 0.07 and 1.82 TECU/min are illustrative values; the fluctuation part treats ROTI as a white rate-noise level, which is a simplification. Most of the Orbcomm error comes from the systematic slant-TEC change during the pass.</p>

<h2 id="geometry">Geometry and the hybrid case</h2>
<div class="card"><img src="img/geometry.png" alt="Satellite count by elevation mask"></div>
<div class="tw"><table><tr><th>City</th><th>Mask (deg)</th><th>GPS sats, median</th><th>Time with 4+ GPS (%)</th><th>Iridium sats, median</th><th>Time with no Iridium (%)</th><th>Time 4+ with GPS + Iridium + Orbcomm (%)</th></tr>{geo_rows()}</table></div>
<p class="small">GPS geometry uses public GP elements, which are good enough for counting satellites and DOP but not for positioning. Counts use 60 second steps over 24 hours on 28 November 2026.</p>
<h3>Hybrid GPS plus LEO Doppler, Monte Carlo with measured element error</h3>
<p class="small">10 minute window, no height aid, GPS pseudorange noise 3 m (GPS orbits treated as error-free), LEO range-rate noise 0.2 m/s with per-satellite offsets, receiver clock bias and drift. The LEO satellites carry the measured fresh-element error. True horizontal error in metres, 12 windows with 6 draws each; "solved" counts draws with a well-conditioned solution. {hybrid_summary()}</p>
<div class="tw"><table><tr><th>City</th><th>Mask (deg)</th><th>GPS only: solved</th><th>median (m)</th><th>95th (m)</th><th>GPS + LEO: solved</th><th>median (m)</th><th>95th (m)</th></tr>{hm_rows()}</table></div>
<h3>Formal covariance, ignoring LEO element error (optimistic)</h3>
<p class="small">The same window with only measurement noise. Included to show how misleading it is to leave the element error out: this version suggests a gain at the 45 degree mask that the Monte Carlo above does not support. The sub-metre values at low masks are white-noise averages and are optimistic.</p>
<div class="tw"><table><tr><th>City</th><th>Mask (deg)</th><th>GPS only: windows solved</th><th>GPS only: median sigma (m)</th><th>GPS + LEO: windows solved</th><th>GPS + LEO: median sigma (m)</th></tr>{hyb_rows()}</table></div>

<h2 id="pass">Pass planner module</h2>
<p>The same engine predicts passes, Doppler curves and rotator demands for a ground station. The example is the highest Iridium pass over Cairo on 28 November 2026 ({pe['name']}, {pe['max_el']:.0f} degrees maximum elevation, {pe['duration_s']/60:.1f} minutes above 10 degrees, Doppler up to {pe['doppler_hz_max']/1e3:.1f} kHz at 1.6215 GHz).</p>
<div class="card"><img src="img/pass_planner.png" alt="Elevation, Doppler, rotator rates and Doppler error for one pass"></div>
<p>The near-zenith keyhole shows clearly: the azimuth rate peaks at {pe['max_az_rate']:.0f} degrees per second against a typical rotator limit of 6, so a simple az/el mount loses the satellite for a few seconds at the top of the pass. An along-track orbit error of 3 km moves the pointing by only {pe['max_pointing_error_deg']['3000']:.2f} degrees, so pointing is not the problem. The Doppler prediction error is.</p>

<h2 id="observability">Why more satellites help only slowly</h2>
<p>With one static receiver, a constant along-track error in a satellite orbit looks like a shift of the receiver along that satellite's ground track, so it cannot be told apart from position. Averaging over several satellites helps only slowly. In the Monte Carlo below each satellite gets an independent 500 m along-track error and nothing else. Pooled rms horizontal error (the same statistic the rule of thumb 500 m x sqrt(2/N) predicts): {obs_line}. For N of 2 to 5 the rule is within about 15 %. With one satellite the geometry is poorly conditioned (pooled rms {n1:.0f} m, dominated by a few windows with almost no cross-track information), so the rule should be read from N = 3 up. The error is split unevenly between directions: at N = 1 it is almost all east (pooled rms east against north {e1:.0f} m against {n1e:.0f} m), and from N = 2 the north component is the larger (N = 2: {e2:.0f} m east against {n2:.0f} m north). I have not analysed why.</p>
<div class="card"><img src="img/observability.png" alt="Position error against number of satellites" style="max-width:520px"></div>
<p class="small">Idealisations: errors are along-track only and independent across satellites. Real errors also have radial and cross-track parts and a common mode that no number of satellites removes. Other assumptions: 0.2 m/s Doppler noise, 10 m height aid, 24 hourly Cairo windows, random subsets of visible Iridium satellites, 6 draws per subset. The rule of thumb is an approximation, not a derived bound. Whether a joint estimate of the orbit offsets would do better than a properly weighted least squares on position was not tested here; theory for a linear Gaussian model says it should not.</p>

<h2 id="satnogs">Real-data check against SatNOGS: criterion not met</h2>
<p>The prediction chain was tried on public SatNOGS observations of the ISS (25 passes, 437.8 MHz FM voice, the station's own element set and position, no account needed). The waterfall images were already Doppler-corrected by the station, so for each pass the burst-centroid offset was regressed on the predicted Doppler rate: the slope is a time shift of the prediction and the intercept bundles transmitter offset, receiver frequency error and centroid bias. Criterion written in advance: median absolute shift below 0.3 s on at least 15 passes. <b>It was not met.</b> Over all 25 passes the median absolute shift was 0.84 s (about 6 km along track), the 90th percentile 7.8 s. The 12 passes with a clean fit (standard error below 1 s, residual below 150 Hz) have a median of 0.29 s, but that subset was chosen after looking at the data and is exploratory only.</p>
<div class="card"><img src="img/satnogs_iss.png" alt="Fitted time shift for each of 25 ISS passes"></div>
<p>The shift is an upper bound on orbit error, not a measure of it: it also contains station clock error, Doppler-correction latency in the station software (which looks exactly like a time shift), station coordinate error, and the ISS's own element error (low altitude, drag, reboosts). Passes with a small range of Doppler rate constrain the shift poorly, which probably explains the long tail. The test was not run on other satellites, so the element-age and Iridium questions remain open. See validation/satnogs/RESULT.md.</p>

<h2 id="limits">Limits</h2>
<ul>
<li><b>Simulation only.</b> No real Iridium or Orbcomm signals were processed. Real receivers face signal acquisition, multipath, unknown message structure and clock issues that are not modelled.</li>
<li><b>Element-error transfer.</b> The discrepancy is measured for one snapshot, then applied as random constant offsets over a 15 minute window, independent per satellite in the main runs (a correlated variant is shown). Along-track error is capped at 3 km in the draws, because outliers dominate the RMS. Confidence intervals resample start times; draws within a window are not independent, and all samples come from a single day of element sets.</li>
<li><b>Assumed inputs.</b> Doppler noise 0.2 m/s, transmitter offset 1 m/s, height aid 10 m and the white measurement model are assumptions. Iridium's burst structure is not modelled. The estimator floor is not system performance.</li>
<li><b>No real-data validation of the error numbers.</b> A SatNOGS check on the ISS did not meet its preregistered criterion (median unexplained shift 0.84 s, about 6 km, an upper bound that includes station and measurement effects). It says nothing about Iridium or Orbcomm.</li>
<li><b>Frames.</b> TEME to ECEF uses Earth rotation only. Polar motion and UT1-UTC are ignored, worth about 10 m on the ground. Light time and Sagnac effect are included.</li>
<li><b>Signals.</b> Iridium and Orbcomm centre frequencies are nominal. Starlink is not included. OneWeb appears only in satellite counts, not in positioning, because its signals are not available for navigation.</li>
<li><b>Ionosphere.</b> Illustrative values and a thin-shell model. No TEC map or dual-frequency correction.</li>
<li><b>Hybrid table.</b> Formal white-noise covariance, 12 windows per row, TLE-based GPS geometry. Not an accuracy claim.</li>
<li>Not peer reviewed. Please check numbers against the code and data before reuse.</li>
</ul>
<h2>Reproduce</h2>
<div class="card"><code>pip install -r requirements.txt</code><br><code>python scripts/fetch_snapshot.py</code> (optional, the pinned snapshot is in <code>data/tle</code>)<br><code>python scripts/run_experiments.py</code> (all stages; each stage has its own seed, see <code>results/manifest.json</code>)<br><code>python scripts/observability.py</code><br><code>python scripts/make_figures.py &amp;&amp; python scripts/build_site.py</code><br><code>PYTHONPATH=src python -m pytest -q</code></div>
<p class="small">Data: CelesTrak (GP and SupGP elements, snapshot 28 November 2026). Code: MIT licence. Author: Ayat Fakhry.</p>
</main>
<footer><div class="wrap">LEO-PNT Toolkit v{__version__}. Author: Ayat Fakhry. MIT licence. Companion project: GNSS Ionosphere &amp; Positioning Quality Observatory.</div></footer>
</body></html>"""
(ROOT / "docs" / "index.html").write_text(html)
print("site built", len(html))
