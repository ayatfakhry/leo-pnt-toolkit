"""Data layer shared by the Streamlit app and the static page.

Rule: no result number is typed in here or in the apps. Every value comes from a file in the repository and carries
its source, so each number on screen can be traced to ``results/<file>.json`` and a key inside it.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
from functools import lru_cache

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from leopnt import __version__  # noqa: E402
from leopnt.constellation import parse_tle  # noqa: E402
from leopnt.frames import jd_from_datetime  # noqa: E402
from leopnt.passes import find_passes, pointing_report  # noqa: E402
from leopnt.scenario import CITIES, FREQ  # noqa: E402

RESULTS = ROOT / "results"
SATNOGS = ROOT / "validation" / "satnogs"
TLE_DIR = ROOT / "data" / "tle"
MODES = ("none", "fresh", "aged")
PLANNER_CONSTELLATIONS = ("iridium", "orbcomm")


def sourced(value, file, path):
    """A number together with where it came from."""
    return {"value": value, "source": file, "path": path}


@lru_cache(maxsize=None)
def load(name):
    """Load a JSON file relative to the repository root, e.g. 'results/observability.json'."""
    with open(ROOT / name) as fh:
        return json.load(fh)


# ---------------------------------------------------------------- panel 1: error against number of satellites
def observability():
    """Monte Carlo pooled rms horizontal error against the sigma*sqrt(2/N) rule, from results/observability.json."""
    f = "results/observability.json"
    d = load(f)
    rows = d["rows"]
    out = []
    for i, r in enumerate(rows):
        if r["mode"] != "orbit_error":
            continue
        noise = next((x for x in rows if x["mode"] == "noise_only" and x["N"] == r["N"]), None)
        out.append(dict(
            N=r["N"],
            n_cases=sourced(r["n_cases"], f, f"rows[{i}].n_cases"),
            pooled_rms_m=sourced(r["pooled_rms_h_m"], f, f"rows[{i}].pooled_rms_h_m"),
            median_rms_m=sourced(r["median_rms_h_m"], f, f"rows[{i}].median_rms_h_m"),
            rule_m=sourced(r["rule_of_thumb_m"], f, f"rows[{i}].rule_of_thumb_m"),
            ratio=r["pooled_rms_h_m"] / r["rule_of_thumb_m"],
            noise_only_pooled_m=None if noise is None else sourced(noise["pooled_rms_h_m"], f,
                                                                   f"rows[{rows.index(noise)}].pooled_rms_h_m"),
        ))
    meta = dict(sigma_along_m=sourced(d["sigma_along_m"], f, "sigma_along_m"),
                site=d.get("site", "Cairo"), constellation=d.get("constellation", "iridium"),
                complete=d.get("complete"), hours_run=d.get("hours_run"), seed=d.get("seed"))
    return dict(rows=out, meta=meta, source=f)


# ---------------------------------------------------------------- panel 2: error against element age
def age_bins():
    """Definitions of 'fresh' and 'aged' (days since the public element epoch), from results/manifest.json."""
    f = "results/manifest.json"
    b = load(f)["stages"]["1"]["orbit_error_bins_days"]
    return dict(fresh=sourced(b["fresh"], f, "stages.1.orbit_error_bins_days.fresh"),
                aged=sourced(b["aged"], f, "stages.1.orbit_error_bins_days.aged"))


def positioning(city="Cairo", constellation="iridium"):
    """Median (CEP50), 95th percentile and bootstrap interval of horizontal error for the three orbit cases."""
    f = "results/doppler_positioning.json"
    d = load(f)
    out = {}
    for m in MODES:
        key = f"{city}|{constellation}|{m}"
        r = d[key]
        out[m] = dict(
            cep50=sourced(r["cep50"], f, f"{key}.cep50"),
            cep95=sourced(r["cep95"], f, f"{key}.cep95"),
            ci95=sourced(r["cep50_ci95"], f, f"{key}.cep50_ci95"),
            n_solutions=sourced(r["n_solutions"], f, f"{key}.n_solutions"),
            windows=r["windows"], windows_with_any_pass=r["windows_with_any_pass"],
            sats_median=r["sats_median"])
    return out


def positioning_options():
    d = load("results/doppler_positioning.json")
    cities = sorted({v["city"] for v in d.values()}, key=list(CITIES).index)
    cons = []
    for v in d.values():
        if v["constellation"] not in cons:
            cons.append(v["constellation"])
    return cities, cons


def orbit_error_growth(constellation="iridium"):
    """Public (GP) minus operator-derived (SupGP) element discrepancy by age bin, from results/orbit_error.json."""
    f = "results/orbit_error.json"
    rows = []
    for i, b in enumerate(load(f)[constellation]):
        p = f"{constellation}[{i}]"
        rows.append(dict(age_from=b["age_from"], age_to=b["age_to"], n=b["n"], n_sats=b["n_sats"],
                         along_med=sourced(b["T_med"], f, f"{p}.T_med"), radial_med=sourced(b["R_med"], f, f"{p}.R_med"),
                         cross_med=sourced(b["N_med"], f, f"{p}.N_med"), e3_med=sourced(b["e3_med"], f, f"{p}.e3_med"),
                         e3_p95=sourced(b["e3_p95"], f, f"{p}.e3_p95")))
    return rows


# ---------------------------------------------------------------- panel 4: limits and negative results
def preregistered_criterion():
    """Parse the pass criterion out of PREREGISTRATION.md so the threshold is not retyped."""
    f = "validation/satnogs/PREREGISTRATION.md"
    text = (ROOT / f).read_text()
    m = re.search(r"median absolute fitted time shift is below ([0-9.]+) s on at least (\d+) passes", text)
    if not m:
        raise ValueError("criterion sentence not found in PREREGISTRATION.md")
    return dict(max_median_shift_s=sourced(float(m.group(1)), f, "Pass criterion"),
                min_passes=sourced(int(m.group(2)), f, "Pass criterion"), sentence=m.group(0))


def satnogs():
    """Recompute the SatNOGS ISS check from the per-pass fits, and test it against the preregistered criterion.

    The 'clean' subset uses the cut given in RESULT.md (standard error below 1 s, residual rms below 150 Hz),
    which RESULT.md itself labels post hoc."""
    f = "validation/satnogs/iss_fit_all.json"
    fits = load(f)
    ok = [x for x in fits if x.get("ok")]
    shifts = np.abs([x["dt_s"] for x in ok])
    clean = [x for x in ok if x["dt_se"] < 1.0 and x["rms_hz"] < 150.0]
    crit = preregistered_criterion()
    med = float(np.median(shifts))
    met = med < crit["max_median_shift_s"]["value"] and len(ok) >= crit["min_passes"]["value"]
    clean_med = float(np.median(np.abs([x["dt_s"] for x in clean]))) if clean else None
    clean_met = (clean_med is not None and clean_med < crit["max_median_shift_s"]["value"]
                 and len(clean) >= crit["min_passes"]["value"])
    return dict(
        n_passes=sourced(len(ok), f, "count of ok fits"),
        median_abs_shift_s=sourced(med, f, "median |dt_s|"),
        p90_abs_shift_s=sourced(float(np.percentile(shifts, 90)), f, "90th percentile |dt_s|"),
        n_clean=sourced(len(clean), f, "dt_se < 1 s and rms_hz < 150"),
        clean_median_abs_shift_s=sourced(clean_med, f, "median |dt_s| of clean subset"),
        criterion=crit, criterion_met=bool(met), clean_subset_meets_criterion=bool(clean_met),
        per_pass=[dict(id=x["id"], dt_s=x["dt_s"], dt_se=x["dt_se"], clean=x in clean) for x in ok])


def readme_limits():
    """The 'Assumptions and limits' bullets of README.md, verbatim (markdown)."""
    text = (ROOT / "README.md").read_text()
    m = re.search(r"## Assumptions and limits\n(.*?)\n## ", text, re.S)
    if not m:
        raise ValueError("'Assumptions and limits' section not found in README.md")
    return [b.strip()[2:].strip() for b in re.split(r"\n(?=- )", m.group(1).strip()) if b.strip().startswith("- ")]


def limits():
    """Everything for the limits panel. Numbers come from the functions above; README text is quoted as written."""
    s = satnogs()
    ob = observability()
    n1 = next(r for r in ob["rows"] if r["N"] == 1)
    geo_note = load("results/geometry.json").get("_note")
    further = [
        dict(title="SatNOGS check: method differs from the preregistration in one respect",
             text="PREREGISTRATION.md says a per-pass time shift, frequency offset and linear drift are fitted. "
                  "validation/satnogs/iss_fit.py fits only an offset and the time shift (no drift term), on waterfalls "
                  "that the stations had already Doppler-corrected.",
             source="validation/satnogs/PREREGISTRATION.md, validation/satnogs/iss_fit.py"),
        dict(title="One satellite is not enough",
             text=f"With N = 1 the pooled rms error is {n1['pooled_rms_m']['value']:,.0f} m against "
                  f"{n1['rule_m']['value']:,.0f} m from the rule of thumb: the geometry is poorly conditioned.",
             source=n1["pooled_rms_m"]["source"]),
        dict(title="Monte Carlo numbers are approximate",
             text="Medians come from 24 start times on one day with a few draws each. The 95 % bootstrap intervals on "
                  "the age panel show the sampling spread; with a different random seed the medians move within "
                  "roughly that range.",
             source="results/doppler_positioning.json (cep50_ci95)"),
    ]
    if geo_note:
        further.append(dict(title="Combined HDOP is a geometry indicator only", text=geo_note,
                           source="results/geometry.json (_note)"))
    return dict(satnogs=s, readme=readme_limits(), further=further)


# ---------------------------------------------------------------- panel 3: pass planner
def snapshot_utc():
    for line in (TLE_DIR / "SNAPSHOT.txt").read_text().splitlines():
        if line.startswith("fetched_utc="):
            return dt.datetime.fromisoformat(line.split("=", 1)[1].rstrip("Z"))
    raise ValueError("fetched_utc missing in SNAPSHOT.txt")


@lru_cache(maxsize=None)
def satellites(constellation):
    if constellation not in PLANNER_CONSTELLATIONS:
        raise ValueError(f"planner supports {PLANNER_CONSTELLATIONS}, not {constellation!r}")
    return tuple(parse_tle(TLE_DIR / f"{constellation}_gp.tle"))


def element_age_note(age_days, constellation):
    """Measured median along-track discrepancy for the age bin that contains age_days (None if outside the table)."""
    for i, b in enumerate(load("results/orbit_error.json")[constellation]):
        if b["age_from"] <= age_days < b["age_to"]:
            return dict(age_from=b["age_from"], age_to=b["age_to"],
                        along_med=sourced(b["T_med"], "results/orbit_error.json", f"{constellation}[{i}].T_med"))
    return None


def plan_passes(lat, lon, height_m, constellation="iridium", start_utc=None, hours=12.0, mask_deg=10.0,
                step_s=10.0, max_az_rate=6.0, max_el_rate=6.0):
    """Passes of every satellite of a constellation over a site, using the pinned element snapshot.

    Returns the passes sorted by start time, each with its pointing report, the curves for plotting, and the age of
    its element set at the pass so the measured orbit error for that age can be shown next to it."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("latitude must be in [-90, 90] and longitude in [-180, 180]")
    if not (0 < hours <= 72):
        raise ValueError("hours must be in (0, 72]")
    start = start_utc or snapshot_utc().replace(second=0, microsecond=0)
    jd0, fr0 = jd_from_datetime(start)
    freq = FREQ[constellation]
    out = []
    for name, sat in satellites(constellation):
        for p in find_passes(sat, name, (lat, lon, height_m), jd0, fr0, hours=hours, mask_deg=mask_deg,
                             freq_hz=freq, step_s=step_s):
            if p.t_s.size < 2:
                continue
            rep = pointing_report(p, max_az_rate=max_az_rate, max_el_rate=max_el_rate)
            epoch = sat.jdsatepoch + sat.jdsatepochF
            age = (jd0 + fr0 + p.aos / 86400.0) - epoch
            out.append(dict(
                name=name, aos_utc=start + dt.timedelta(seconds=p.aos), los_utc=start + dt.timedelta(seconds=p.los),
                duration_s=p.duration_s, max_el=p.max_el, in_progress_at_start=bool(p.aos == 0.0),
                doppler_max_hz=float(np.max(np.abs(p.doppler_hz))), element_age_days=float(age),
                age_note=element_age_note(age, constellation), report=rep,
                t_s=(p.t_s - p.aos).tolist(), az=p.az.tolist(), el=p.el.tolist(), doppler_hz=p.doppler_hz.tolist()))
    out.sort(key=lambda r: r["aos_utc"])
    return dict(start_utc=start, constellation=constellation, freq_hz=freq, mask_deg=mask_deg, passes=out)


def manifest():
    return load("results/manifest.json")


def version():
    return __version__
