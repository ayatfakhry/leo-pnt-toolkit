"""LEO-PNT Toolkit dashboard (Streamlit).

Run from the repository root:  streamlit run dashboard/app.py
Every number shown is read from the repository's results files through dashboard/data.py.
"""
import datetime as dt
import pathlib
import sys

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import data  # noqa: E402

BLUE, ORANGE, GREY, RED = "#1f5fa8", "#d95f02", "#7a8696", "#b42318"

st.set_page_config(page_title="LEO-PNT Toolkit dashboard", layout="wide")


def src(*items):
    """Caption naming the file and key behind each number."""
    seen = []
    for it in items:
        label = f"`{it['source']}` → `{it['path']}`"
        if label not in seen:
            seen.append(label)
    st.caption("Source: " + "; ".join(seen))


def m(v, d=0):
    return "n/a" if v is None else f"{v:,.{d}f}"


# ------------------------------------------------------------------ header
st.title("LEO-PNT Toolkit")
st.markdown(
    f"Doppler positioning of a static receiver from Iridium and Orbcomm, **simulated** with public orbit elements. "
    f"Version {data.version()}. Every number on this page is read from the repository's `results/` and "
    f"`validation/` files; the caption under each chart says which file and key.")
st.warning("Simulation only. No real Iridium or Orbcomm signal was processed. "
           "The real-data check (SatNOGS, ISS) did **not** meet its preregistered criterion. See the last tab.")

tab1, tab2, tab3, tab4 = st.tabs(["Error vs number of satellites", "Error vs element age", "Pass planner",
                                  "Limits and negative results"])

# ------------------------------------------------------------------ 1. observability
with tab1:
    ob = data.observability()
    meta = ob["meta"]
    sig = meta["sigma_along_m"]["value"]
    st.subheader("Error against number of satellites, Monte Carlo against σ·√(2/N)")
    st.markdown(
        f"Each satellite gets an independent along-track orbit error with σ = {sig:,.0f} m and nothing else "
        f"({meta['site']}, {meta['constellation']}, 15 min windows). The statistic is the pooled rms horizontal error, "
        f"the one the rule of thumb predicts.")
    include_n1 = st.toggle("Include N = 1 (poorly conditioned, off the scale)", value=False)
    rows = [r for r in ob["rows"] if include_n1 or r["N"] >= 2]
    df = pd.DataFrame([dict(N=r["N"], value=r["pooled_rms_m"]["value"], series="Monte Carlo (pooled rms)",
                            cases=r["n_cases"]["value"]) for r in rows] +
                      [dict(N=r["N"], value=r["rule_m"]["value"], series="Rule σ·√(2/N)", cases=None) for r in rows])
    scale = alt.Scale(type="log") if include_n1 else alt.Scale(zero=True)
    color = alt.Color("series:N", scale=alt.Scale(domain=["Monte Carlo (pooled rms)", "Rule σ·√(2/N)"],
                                                  range=[BLUE, ORANGE]), legend=alt.Legend(orient="top", title=None))
    base = alt.Chart(df).encode(x=alt.X("N:O", title="number of satellites N", axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("value:Q", title="horizontal error (m)", scale=scale), color=color,
                                tooltip=["series", "N", alt.Tooltip("value:Q", format=",.0f"), "cases"])
    st.altair_chart(base.mark_line(point=True, strokeWidth=2.5), width="stretch")
    tbl = pd.DataFrame([{"N": r["N"], "cases": r["n_cases"]["value"],
                         "Monte Carlo pooled rms (m)": round(r["pooled_rms_m"]["value"]),
                         "rule σ·√(2/N) (m)": round(r["rule_m"]["value"]),
                         "difference": f"{(r['ratio'] - 1) * 100:+.0f} %"} for r in ob["rows"]])
    st.dataframe(tbl, hide_index=True, width="stretch")
    st.info("N = 1 is shown in the table but should not be read against the rule: with one satellite the geometry "
            "is poorly conditioned and a few windows dominate the pooled rms. Errors here are along-track only and "
            "independent across satellites; real orbit errors also have a common part that more satellites do not "
            "remove.")
    if meta.get("complete") is False:
        st.error(f"This observability run was cut short by a time budget ({meta.get('hours_run')} of 24 hours).")
    src(ob["rows"][0]["pooled_rms_m"], ob["rows"][0]["rule_m"], meta["sigma_along_m"])

# ------------------------------------------------------------------ 2. element age
with tab2:
    st.subheader("Error against orbit-element age")
    cities, cons = data.positioning_options()
    c1, c2 = st.columns(2)
    city = c1.selectbox("City", cities, index=cities.index("Cairo"))
    con = c2.selectbox("Satellites", cons, index=cons.index("iridium"))
    pos = data.positioning(city, con)
    bins = data.age_bins()
    fb, ab = bins["fresh"]["value"], bins["aged"]["value"]
    labels = {"none": "Perfect orbits", "fresh": f"Fresh elements ({fb[0]}–{fb[1]} d)",
              "aged": f"Old elements ({ab[0]}–{ab[1]} d)"}
    k = st.columns(3)
    for col, mode in zip(k, data.MODES):
        r = pos[mode]
        col.metric(labels[mode], f"{m(r['cep50']['value'])} m")
        ci = r["ci95"]["value"]
        col.caption(f"median horizontal error; 95 % CI {m(ci[0])}–{m(ci[1])} m; 95th pct {m(r['cep95']['value'])} m; "
                    f"{r['n_solutions']['value']} solutions")
    dfa = pd.DataFrame([dict(case=labels[mo], order=i, median=pos[mo]["cep50"]["value"], lo=pos[mo]["ci95"]["value"][0],
                             hi=pos[mo]["ci95"]["value"][1], p95=pos[mo]["cep95"]["value"])
                        for i, mo in enumerate(data.MODES)])
    x = alt.X("case:N", sort=alt.SortField("order"), title=None, axis=alt.Axis(labelAngle=0))
    bars = alt.Chart(dfa).mark_bar(color=BLUE, size=60).encode(
        x=x, y=alt.Y("median:Q", title="median horizontal error (m)"),
        tooltip=[alt.Tooltip("median:Q", format=",.1f"), alt.Tooltip("lo:Q", format=",.0f", title="CI low"),
                 alt.Tooltip("hi:Q", format=",.0f", title="CI high"), alt.Tooltip("p95:Q", format=",.0f")])
    err = alt.Chart(dfa).mark_rule(color="#12304f", strokeWidth=2).encode(x=x, y="lo:Q", y2="hi:Q")
    st.altair_chart(bars + err, width="stretch")
    src(pos["none"]["cep50"], pos["fresh"]["cep50"], pos["aged"]["cep50"], bins["fresh"])
    st.markdown("**Where the orbit error comes from:** public (GP) elements against operator-derived (SupGP) elements, "
                "propagated to common times. SupGP is not ground truth and ages too.")
    growth = data.orbit_error_growth(con.split("+")[0])
    dfg = pd.DataFrame([dict(age=(g["age_from"] + g["age_to"]) / 2, component=c, value=g[key]["value"],
                             bin=f"{g['age_from']}–{g['age_to']} d", sats=g["n_sats"])
                        for g in growth for c, key in (("along-track median", "along_med"),
                                                       ("radial median", "radial_med"),
                                                       ("cross-track median", "cross_med"))])
    st.altair_chart(alt.Chart(dfg).mark_line(point=True).encode(
        x=alt.X("age:Q", title="age of the public element set (days, bin centre)"),
        y=alt.Y("value:Q", title="median |difference| (m)", scale=alt.Scale(type="log")),
        color=alt.Color("component:N", scale=alt.Scale(range=[BLUE, ORANGE, GREY]), legend=alt.Legend(orient="top")),
        tooltip=["bin", "component", alt.Tooltip("value:Q", format=",.0f"), "sats"]), width="stretch")
    if "+" in con:
        st.caption("For Iridium + Orbcomm the growth chart shows Iridium; each constellation uses its own error.")
    src(growth[0]["along_med"])

# ------------------------------------------------------------------ 3. pass planner
with tab3:
    st.subheader("Pass planner")
    snap = data.snapshot_utc()
    st.markdown(f"Uses the pinned element snapshot fetched {snap:%Y-%m-%d %H:%M} UTC (`data/tle/SNAPSHOT.txt`). "
                "Predictions get worse as the elements age; the table shows the measured median along-track "
                "discrepancy for each pass's element age.")
    preset = st.selectbox("Location", list(data.CITIES) + ["Custom"])
    c1, c2, c3 = st.columns(3)
    lat0, lon0, h0 = data.CITIES.get(preset, data.CITIES["Cairo"])
    lat = c1.number_input("Latitude (deg)", -90.0, 90.0, float(lat0), 0.01, format="%.4f", disabled=preset != "Custom")
    lon = c2.number_input("Longitude (deg)", -180.0, 180.0, float(lon0), 0.01, format="%.4f",
                          disabled=preset != "Custom")
    h = c3.number_input("Height (m)", -500.0, 9000.0, float(h0), 10.0, disabled=preset != "Custom")
    c4, c5, c6, c7 = st.columns(4)
    con_p = c4.selectbox("Constellation", data.PLANNER_CONSTELLATIONS)
    day = c5.date_input("Start date (UTC)", (snap + dt.timedelta(minutes=1)).date())
    snap_min = (snap + dt.timedelta(minutes=1)).replace(second=0, microsecond=0)   # first whole minute after it
    tm = c6.time_input("Start time (UTC)", snap_min.time())
    hours = c7.slider("Hours", 1, 48, 12)
    c8, c9 = st.columns(2)
    mask = c8.slider("Elevation mask (deg)", 0, 60, 10)
    rot = c9.number_input("Rotator azimuth limit (deg/s)", 0.5, 30.0, 6.0, 0.5)
    start = dt.datetime.combine(day, tm)
    gap = (start - snap).total_seconds() / 86400
    if gap < 0:
        st.warning("The start is before the element snapshot; elements are being propagated backwards.")
    elif gap > 2:
        st.warning(f"The start is {gap:.1f} days after the snapshot. The measured along-track discrepancy grows to "
                   "kilometres after 2 days (Error vs element age tab), so pass times shift by seconds or more.")

    @st.cache_data(show_spinner="Predicting passes…")
    def _plan(lat, lon, h, con_p, start, hours, mask, rot):
        return data.plan_passes(lat, lon, h, con_p, start, float(hours), float(mask), max_az_rate=rot)

    plan = _plan(lat, lon, h, con_p, start, hours, mask, rot)
    ps = plan["passes"]
    st.write(f"**{len(ps)} passes** of {con_p} above {mask}° in {hours} h, at {plan['freq_hz'] / 1e6:g} MHz "
             f"(nominal).")
    if ps:
        table = pd.DataFrame([{
            "satellite": p["name"], "start (UTC)": p["aos_utc"].strftime("%m-%d %H:%M:%S") + (" *" if p["in_progress_at_start"] else ""),
            "minutes": round(p["duration_s"] / 60, 1), "max el (deg)": round(p["max_el"], 1),
            "max |Doppler| (kHz)": round(p["doppler_max_hz"] / 1e3, 1),
            "max az rate (deg/s)": round(p["report"]["max_az_rate"], 2),
            "rotator OK": "no" if p["report"]["exceeds_az"] or p["report"]["exceeds_el"] else "yes",
            "element age (d)": round(p["element_age_days"], 2),
            "measured along-track error for that age (m)": None if p["age_note"] is None else round(p["age_note"]["along_med"]["value"]),
        } for p in ps])
        st.dataframe(table, hide_index=True, width="stretch", height=280)
        st.caption("* already above the mask at the start time. Along-track error: median GP − SupGP discrepancy for "
                   "the element-age bin, from `results/orbit_error.json`.")
        names = [f"{p['name']}  {p['aos_utc']:%m-%d %H:%M}  max el {p['max_el']:.0f}°" for p in ps]
        best = int(np.argmax([p["max_el"] for p in ps]))
        sel = ps[names.index(st.selectbox("Pass to plot", names, index=best))]
        cA, cB = st.columns(2)
        r = 90 - np.array(sel["el"])
        az = np.radians(sel["az"])
        sky = pd.DataFrame(dict(x=r * np.sin(az), y=r * np.cos(az), t=sel["t_s"], el=sel["el"], az=sel["az"]))
        rings = pd.DataFrame([dict(x=(90 - e) * np.sin(a), y=(90 - e) * np.cos(a), ring=f"{e}°", i=i)
                              for e in (0, 30, 60) for i, a in enumerate(np.radians(np.arange(0, 361, 5)))])
        lim = alt.Scale(domain=[-95, 95])
        ring_c = alt.Chart(rings).mark_line(color="#c9d3df", strokeDash=[3, 3]).encode(
            x=alt.X("x:Q", scale=lim, axis=None), y=alt.Y("y:Q", scale=lim, axis=None), detail="ring:N", order="i:Q")
        track = alt.Chart(sky).mark_line(color=BLUE, strokeWidth=3).encode(
            x="x:Q", y="y:Q", order="t:Q", tooltip=[alt.Tooltip("az:Q", format=".0f"), alt.Tooltip("el:Q", format=".1f")])
        aos = alt.Chart(sky.head(1)).mark_point(color="green", size=90, filled=True).encode(x="x:Q", y="y:Q")
        cA.markdown("**Sky track** (centre = zenith, rings at 0°, 30°, 60°; north up, east right)")
        cA.altair_chart((ring_c + track + aos).properties(height=330, width=330))
        dop = pd.DataFrame(dict(t=np.array(sel["t_s"]) / 60, kHz=np.array(sel["doppler_hz"]) / 1e3))
        cB.markdown("**Doppler shift**")
        cB.altair_chart(alt.Chart(dop).mark_line(color=ORANGE, strokeWidth=2.5).encode(
            x=alt.X("t:Q", title="minutes after start of pass"), y=alt.Y("kHz:Q", title="Doppler (kHz)")).properties(height=330),
            width="stretch")
        rep = sel["report"]
        msg = (f"Max azimuth rate {rep['max_az_rate']:.2f} deg/s, max elevation rate {rep['max_el_rate']:.2f} deg/s, "
               f"azimuth travel {rep['az_travel_deg']:.0f} deg.")
        if rep["keyhole"]:
            msg += " Near-zenith pass: an az/el rotator loses the satellite briefly at the top (keyhole)."
        (st.error if rep["exceeds_az"] or rep["exceeds_el"] else st.success)(msg)
    st.caption("Computed live with `leopnt.passes.find_passes` (SGP4, TEME→ECEF, 10 s steps). Frequencies are nominal.")

# ------------------------------------------------------------------ 4. limits
with tab4:
    st.subheader("Limits and negative results")
    lim = data.limits()
    s = lim["satnogs"]
    cr = s["criterion"]
    st.error(
        f"**Real-data check NOT met.** Preregistered criterion: median absolute time shift below "
        f"{cr['max_median_shift_s']['value']} s on at least {cr['min_passes']['value']} ISS passes. Result: median "
        f"{s['median_abs_shift_s']['value']:.2f} s on {s['n_passes']['value']} passes (90th percentile "
        f"{s['p90_abs_shift_s']['value']:.1f} s). A clean subset of {s['n_clean']['value']} passes has "
        f"{s['clean_median_abs_shift_s']['value']:.2f} s, but that cut was chosen after looking at the data and "
        f"{s['n_clean']['value']} is below {cr['min_passes']['value']}, so it does not meet the criterion either.")
    dfs = pd.DataFrame(s["per_pass"]).assign(abs_shift=lambda d: d.dt_s.abs(),
                                             subset=lambda d: np.where(d.clean, "clean subset (post hoc)", "other"))
    dfs = dfs.sort_values("abs_shift").reset_index(drop=True).assign(rank=lambda d: d.index + 1)
    thr = pd.DataFrame(dict(y=[cr["max_median_shift_s"]["value"]]))
    st.altair_chart(
        alt.Chart(dfs).mark_bar().encode(
            x=alt.X("rank:O", title="ISS pass (sorted)", axis=alt.Axis(labelAngle=0)), y=alt.Y("abs_shift:Q", title="|fitted time shift| (s)",
                                                                   scale=alt.Scale(type="symlog")),
            color=alt.Color("subset:N", scale=alt.Scale(range=[GREY, BLUE]), legend=alt.Legend(orient="top", title=None)),
            tooltip=["id", alt.Tooltip("dt_s:Q", format=".2f"), alt.Tooltip("dt_se:Q", format=".2f")])
        + alt.Chart(thr).mark_rule(color=RED, strokeDash=[6, 3], strokeWidth=2).encode(y="y:Q"),
        width="stretch")
    st.caption("Red line: the criterion threshold. The time shift is an upper bound on orbit error: it also contains "
               "station clock, software latency and station coordinates. Nothing about Iridium, Orbcomm or element "
               "age is validated.")
    src(s["median_abs_shift_s"], cr["max_median_shift_s"])
    st.markdown("#### Assumptions and limits (README, as written)")
    for b in lim["readme"]:
        st.markdown(f"- {b}")
    st.markdown("#### Further limits")
    for r in lim["further"]:
        st.markdown(f"- **{r['title']}.** {r['text']}  \n  <span style='color:#5a6677;font-size:.85em'>Source: "
                    f"{r['source']}</span>", unsafe_allow_html=True)

with st.expander("Provenance: how each results file was produced"):
    man = data.manifest()
    st.dataframe(pd.DataFrame([dict(stage=k, files=", ".join(v["files"]), seed=str(v["seed"]), command=v["command"],
                                    version=v["version"], run_utc=v["run_utc"]) for k, v in sorted(man["stages"].items())]),
                 hide_index=True, width="stretch")
    st.caption("Snapshot: " + " · ".join(man.get("snapshot", [])))
