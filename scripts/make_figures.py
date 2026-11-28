"""Make figures in docs/img from results/*.json and the passes module."""
import sys, json, pathlib, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sgp4.api import Satrec, WGS72
from leopnt import passes
from leopnt.frames import jd_from_datetime
from leopnt.scenario import CITIES
R = ROOT / "results"; OUT = ROOT / "docs" / "img"; OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": .25, "figure.dpi": 110})
BLUE, ORANGE, GREEN, PURPLE, GREY, RED = "#1f5fa8", "#d95f02", "#2a9d6f", "#7b4fc0", "#7a8594", "#c62828"

# 1 orbit error growth
oe = json.load(open(R / "orbit_error.json"))
fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
for k, c in (("iridium", BLUE), ("orbcomm", GREEN)):
    mid = [(b["age_from"] + b["age_to"]) / 2 for b in oe[k]]
    ax[0].plot(mid, [b["T_med"] for b in oe[k]], "o-", color=c, label=f"{k}: along-track")
    ax[0].plot(mid, [b["R_med"] for b in oe[k]], "s--", color=c, alpha=.6, label=f"{k}: radial")
    ax[1].plot(mid, [b["e3_p95"] for b in oe[k]], "o-", color=c, label=k)
ax[0].set_yscale("log"); ax[0].set_xlabel("age of the public element set (days)"); ax[0].set_ylabel("median |difference| (m)")
ax[0].set_title("Public elements vs operator-derived elements"); ax[0].legend(fontsize=8)
ax[1].set_yscale("log"); ax[1].set_xlabel("age of the public element set (days)"); ax[1].set_ylabel("95th percentile 3D difference (m)")
ax[1].set_title("Tail of the error"); ax[1].legend(fontsize=9)
fig.tight_layout(); fig.savefig(OUT / "orbit_error.png"); plt.close(fig)

# 2 sensitivity
se_all = json.load(open(R / "orbit_error_sensitivity.json"))
se = {k: v for k, v in se_all.items() if not k.startswith("correlated")}
sc = [float(k) for k in se]
fig, ax = plt.subplots(figsize=(6.2, 4.2))
ax.plot(sc, [se[k]["cep50"] for k in se], "o-", color=BLUE, label="median (CEP50)")
ax.plot(sc, [se[k]["cep95"] for k in se], "s-", color=ORANGE, label="95th percentile")
ax.axvline(1, color=GREY, ls=":"); ax.text(1.03, 5, "measured level", color=GREY, fontsize=9)
ax.plot([1, 3], [se_all["correlated_1.0"]["cep50"], se_all["correlated_3.0"]["cep50"]], "^:", color=PURPLE, label="median, errors shared by all satellites")
ax.set_xlabel("element-set discrepancy as a multiple of the measured level"); ax.set_ylabel("horizontal position error (m)")
ax.set_title("Cairo, Iridium Doppler fix: orbit data sets the floor"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "orbit_sensitivity.png"); plt.close(fig)

# 3 positioning by city
pos = json.load(open(R / "doppler_positioning.json"))
fig, axs = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
for ax, city in zip(axs, CITIES):
    w = 0.25
    for j, (kinds, col) in enumerate((("iridium", BLUE), ("orbcomm", GREEN), ("iridium+orbcomm", PURPLE))):
        v = [pos[f"{city}|{kinds}|{m}"]["cep50"] for m in ("none", "fresh", "aged")]
        ax.bar(np.arange(3) + (j - 1) * w, v, w, color=col, label=kinds)
    ax.set_xticks(range(3)); ax.set_xticklabels(["perfect\norbits", "fresh\nelements", "1-2 day old\nelements"])
    ax.set_title(city); ax.set_yscale("log")
axs[0].set_ylabel("median horizontal error (m)"); axs[0].legend(fontsize=8)
fig.suptitle("Doppler fix from one 15 minute window, static receiver, height known to 10 m", y=1.0)
fig.tight_layout(); fig.savefig(OUT / "doppler_positioning.png"); plt.close(fig)

# 4 geometry
geo = json.load(open(R / "geometry.json"))
ts = json.load(open(R / "geometry_timeseries_cairo.json"))
fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.2))
masks = [10, 30, 50, 70]
for city, c in zip(["Cairo"], (BLUE,)):
    ax[0].plot(masks, [geo[f"{city}|{m}"]["gps_fix_pct"] for m in masks], "o-", color=c, label=f"{city}: GPS only")
    ax[0].plot(masks, [geo[f"{city}|{m}"]["gps_plus_leo_ge4_pct"] for m in masks], "s--", color=ORANGE, label=f"{city}: GPS + Iridium + Orbcomm")
ax[0].set_xlabel("elevation mask (degrees)"); ax[0].set_ylabel("time with 4 or more satellites (%)"); ax[0].legend(fontsize=7)
ax[0].set_title("Satellite count by elevation mask")
t = np.array(ts["50"]["t_min"]) / 60
ax[1].plot(t, ts["50"]["n_gps"], color=BLUE, label="GPS visible above 50 degrees")
ax[1].axhline(4, color=RED, ls=":"); ax[1].text(0.2, 4.15, "4 needed", color=RED, fontsize=9)
ax[1].set_xlabel("hours since 2026-11-28 00:00 UTC"); ax[1].set_ylabel("satellites"); ax[1].set_title("Cairo with a 50 degree mask (narrow street)")
ax[1].legend(fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "geometry.png"); plt.close(fig)

# 5 ionosphere
io = json.load(open(R / "ionosphere_effect.json"))
fig, ax = plt.subplots(figsize=(7, 4.2))
names = ["none", "quiet (VTEC 30, ROTI 0.07)", "storm-like (VTEC 60, ROTI 1.82)"]
lab = ["no ionosphere", "quiet\n(30 TECU)", "storm-like\n(60 TECU, ROTI 1.82)"]
for j, (k, c, f) in enumerate((("iridium", BLUE, "1.62 GHz"), ("orbcomm", GREEN, "137 MHz"))):
    ax.bar(np.arange(3) + (j - .5) * .35, [io[f"{k}|{n}"]["cep50"] for n in names], .35, color=c, label=f"{k} ({f})")
ax.set_xticks(range(3)); ax.set_xticklabels(lab); ax.set_yscale("log"); ax.set_ylabel("median horizontal error (m)")
ax.set_title("Uncorrected ionosphere, Cairo, single-frequency Doppler"); ax.legend()
fig.tight_layout(); fig.savefig(OUT / "ionosphere.png"); plt.close(fig)

# 6 pass planner example
jd0, fr0 = jd_from_datetime(dt.datetime(2026, 11, 28, 0, 0, 0))
site = CITIES["Cairo"]
lines = [l.rstrip() for l in open(ROOT / "data/tle/iridium_gp.tle") if l.strip()]
best = None
for i in range(0, len(lines), 3):
    sat = Satrec.twoline2rv(lines[i + 1], lines[i + 2], WGS72)
    for p in passes.find_passes(sat, lines[i].strip(), site, jd0, fr0, 24, 10, 1.6215e9, 5.0):
        if best is None or p.max_el > best[0].max_el:
            best = (p, sat)
p, sat = best
daz, delv = p.slew_rates()
rep = passes.pointing_report(p)
fig, ax = plt.subplots(2, 2, figsize=(11.5, 7))
tm = (p.t_s - p.t_s[0]) / 60
ax[0, 0].plot(tm, p.el, color=BLUE); ax[0, 0].set_ylabel("elevation (deg)"); ax[0, 0].set_title(f"{p.name}: highest Iridium pass over Cairo, {p.max_el:.0f} deg")
ax[0, 1].plot(tm, p.doppler_hz / 1e3, color=ORANGE); ax[0, 1].set_ylabel("Doppler at 1.6215 GHz (kHz)"); ax[0, 1].set_title("Doppler curve")
ax[1, 0].plot(tm, np.abs(daz), color=PURPLE, label="azimuth rate"); ax[1, 0].plot(tm, np.abs(delv), color=GREEN, label="elevation rate")
ax[1, 0].axhline(6, color=RED, ls=":"); ax[1, 0].text(0.1, 6.3, "typical rotator limit 6 deg/s", color=RED, fontsize=9)
ax[1, 0].set_ylabel("deg/s"); ax[1, 0].set_xlabel("minutes after AOS"); ax[1, 0].legend(); ax[1, 0].set_title("Rotator demand (keyhole at high elevation)")
maxpoint = {}
for off, col in ((200, BLUE), (1000, ORANGE), (3000, RED)):
    ax[1, 1].plot(tm, passes.doppler_error_hz(sat, off, site, jd0, fr0, p, 1.6215e9), color=col, label=f"{off} m along-track error")
    maxpoint[off] = float(np.max(passes.tle_age_pointing_error_deg(sat, off, site, jd0, fr0, p)))
ax[1, 1].set_xlabel("minutes after AOS"); ax[1, 1].set_ylabel("Doppler prediction error (Hz)"); ax[1, 1].legend(fontsize=8)
ax[1, 1].set_title("Doppler error from an along-track orbit error")
for a in ax.ravel(): a.grid(alpha=.25)
fig.tight_layout(); fig.savefig(OUT / "pass_planner.png"); plt.close(fig)
json.dump(dict(max_pointing_error_deg=maxpoint, name=p.name, duration_s=p.duration_s, max_el=p.max_el, doppler_hz_max=float(p.doppler_hz.max()), **rep),
          open(R / "pass_example.json", "w"), indent=1)
print("figures ok", rep)


# ---- observability: error vs number of satellites
import json as _j, pathlib as _p
_o = _j.load(open(_p.Path(__file__).resolve().parents[1] / "results/observability.json"))
import matplotlib.pyplot as _plt
_fig, _ax = _plt.subplots(figsize=(6.4, 4))
_oe = [r for r in _o["rows"] if r["mode"] == "orbit_error"]
_ne = [r for r in _o["rows"] if r["mode"] == "noise_only"]
_ax.plot([r["N"] for r in _oe], [r["pooled_rms_h_m"] for r in _oe], "o-", label="Monte Carlo pooled rms, along-track error 500 m")
_ax.plot([r["N"] for r in _oe], [r["rule_of_thumb_m"] for r in _oe], "k--", label="rule of thumb: sigma * sqrt(2/N)")
_ax.plot([r["N"] for r in _ne], [r["pooled_rms_h_m"] for r in _ne], "s-", label="noise only, no orbit error")
_ax.set_xlim(1.8, 5.2)
_ax.set_xlabel("Satellites used (Iridium, Cairo, 15 min window)"); _ax.set_ylabel("Horizontal error (m)"); _ax.set_yscale("log"); _ax.grid(alpha=.3); _ax.legend(fontsize=7)
_fig.tight_layout(); _fig.savefig(_p.Path(__file__).resolve().parents[1] / "docs/img/observability.png", dpi=150)


# ---- SatNOGS ISS passes: fitted time shift per pass
_fit = [x for x in _j.load(open(_p.Path(__file__).resolve().parents[1] / "validation/satnogs/iss_fit_all.json")) if x.get("ok")]
_st = _j.load(open(_p.Path(__file__).resolve().parents[1] / "validation/satnogs/stations.json"))
_fig, _ax = _plt.subplots(figsize=(8, 4))
for i, x in enumerate(sorted(_fit, key=lambda z: str(_st.get(str(z["id"]), ("?",))[0]))):
    clean = x["dt_se"] < 1.0 and x["rms_hz"] < 150
    _ax.errorbar(i, x["dt_s"], yerr=x["dt_se"], fmt="o" if clean else "x", color="#1f5fa8" if clean else "#999999", capsize=2)
_ax.axhspan(-0.3, 0.3, color="#d95f02", alpha=.15, label="criterion: |shift| < 0.3 s (median)")
_ax.set_ylim(-14, 14); _ax.set_xlabel("ISS pass (sorted by station id)"); _ax.set_ylabel("Fitted time shift (s)")
_ax.set_title("25 ISS passes: all shown; blue = exploratory clean subset (chosen after the fact), grey = rest; bars = fit s.e.", fontsize=8)
_ax.grid(alpha=.3); _ax.legend(fontsize=7)
_fig.tight_layout(); _fig.savefig(_p.Path(__file__).resolve().parents[1] / "docs/img/satnogs_iss.png", dpi=150)
