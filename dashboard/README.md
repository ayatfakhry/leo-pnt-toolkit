# LEO-PNT dashboard

Two front ends for the same numbers:

| | Streamlit (`dashboard/app.py`) | Static page (`docs/dashboard.html`) |
|---|---|---|
| Run | `streamlit run dashboard/app.py` | open the file, or serve `docs/` with GitHub Pages |
| Needs | Python + `requirements-dashboard.txt` | a browser, nothing else (works offline) |
| Pass planner | `leopnt.passes` (Python) | port of `leopnt.passes` in `static/planner.js` + satellite.js |

```
pip install -r requirements-dashboard.txt
streamlit run dashboard/app.py
python dashboard/build_static.py        # rebuilds docs/dashboard.html after results change
```

## Panels
1. **Error vs number of satellites.** Monte Carlo pooled rms horizontal error against σ·√(2/N), N = 1 to 5
   (`results/observability.json`). N = 1 is in the table and behind a toggle, marked poorly conditioned.
2. **Error vs element age.** Median horizontal error with 95 % bootstrap interval for perfect orbits, fresh
   elements and 1 to 2 day old elements, for any city and constellation (`results/doppler_positioning.json`); the
   age-bin definitions come from `results/manifest.json`, the growth chart from `results/orbit_error.json`.
3. **Pass planner.** Passes over any location from the pinned element snapshot (`data/tle/`): table, sky track,
   Doppler curve, rotator check, and the measured orbit discrepancy for each pass's element age. It warns when the
   start is before the snapshot or more than 2 days after it.
4. **Limits and negative results.** The SatNOGS real-data check, recomputed from
   `validation/satnogs/iss_fit_all.json` and tested against the criterion parsed from `PREREGISTRATION.md`
   (not met); the README's "Assumptions and limits" quoted as written; and further limits.

## Where the numbers come from
`dashboard/data.py` is the only place that reads results. Every value it returns carries its source file and key,
and both front ends print that under each chart. Nothing is typed in by hand:

- `tests/test_dashboard.py` checks that displayed values equal the JSON values, and fails if any result number
  appears literally in the dashboard code.
- It rebuilds the static page and fails if `docs/dashboard.html` differs (stale page).
- It runs the browser planner in Node and compares every pass with the Python planner (start time, maximum
  elevation within 0.001°, Doppler within 1 Hz).
- It starts the Streamlit app headless and checks the headline metrics against the file.

If you rerun the experiments, rebuild the static page; the Streamlit app picks the new files up on reload.

## Licences
satellite.js 5.0.0 (MIT) is vendored in `static/vendor/` with its licence and inlined into the static page.
