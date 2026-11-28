# LEO-PNT Toolkit

A reproducible simulation study of Doppler positioning from Iridium and Orbcomm satellites using only public data, for Cairo, Riyadh and Dubai. With element-set errors estimated from public elements against operator-derived elements, a static receiver reaches roughly 160 to 210 m median error with fresh elements and 580 to 760 m with 1 to 2 day old elements (medians across cities and constellations; Cairo with Iridium: 16 m with perfect orbits, 187 m fresh, 640 m old). The age of the orbit data, not the geometry, is the dominant limit. Uncorrected ionosphere at 137 MHz adds kilometre-level error under assumed TEC scenarios. **Simulation only. Not validated against real signal recordings.**

Results page: `docs/index.html` (GitHub Pages). Interactive dashboard: `dashboard/` (Streamlit) and `docs/dashboard.html` (static). Version 0.1.1, see `CHANGELOG.md`.

## What is in it
- `src/leopnt/`: SGP4 propagation of public elements, TEME to ECEF with Sagnac and light time, Doppler positioning by weighted least squares (with per-satellite offsets and optional GPS pseudoranges), DOP and visibility, a first-order ionosphere model, and a pass-planner module (passes, Doppler curves, rotator demands).
- `scripts/fetch_snapshot.py`: downloads a snapshot of public elements from CelesTrak (no account). A pinned snapshot from 28 November 2026 is in `data/tle/`.
- `scripts/run_experiments.py`, `make_figures.py`, `build_site.py`: regenerate every number, figure and the results page.
- `tests/`: tests, including the public SGP4 verification vectors, a Skyfield cross-check, noise-free recovery and a Monte Carlo versus covariance check.

## Dashboard
`streamlit run dashboard/app.py` (after `pip install -r requirements-dashboard.txt`), or open `docs/dashboard.html`
in a browser. Four panels: error against number of satellites, error against element age, a pass planner, and limits
and negative results. Every number is read from `results/` and `validation/`, with its source shown. See
`dashboard/README.md`.

## Method in short
1. Measure how far public general-perturbation elements are from supplemental elements derived from operator ephemerides (radial, along-track, cross-track), by element age.
2. Simulate a static receiver observing LEO range-rate for 15 minutes. Truth uses the pinned elements. The estimator uses the same orbit displaced by a random draw at the measured level.
3. Solve for position, with a height aid and one unknown offset per satellite. Repeat for many start times and noise draws.
4. Add the ionosphere at 137 MHz and 1.62 GHz, and the GPS plus LEO hybrid case with the measured element error.

## Assumptions and limits
- Simulation. No real Iridium or Orbcomm signal was processed. Doppler noise (0.2 m/s), transmitter offset (1 m/s) and the 10 m height aid are assumptions.
- The discrepancy between element sets is a proxy for orbit error, measured from a single snapshot. Along-track draws are capped at 3 km. Draws are independent per satellite in the main runs.
- Polar motion and UT1-UTC are ignored (about 10 m on the ground). Frequencies are nominal.
- Starlink is not included. OneWeb appears only in satellite counts.
- Ionosphere values are illustrative scenarios with a thin-shell model.
- Real-data check: public SatNOGS ISS observations (25 passes) did not meet the preregistered criterion (median fitted time shift 0.84 s, about 6 km along track, p90 7.8 s; an exploratory clean subset of 12 passes has 0.29 s). The shift is an upper bound that includes station clock, software latency, coordinates and ISS element error. Nothing about Iridium, Orbcomm or element age is validated. See `validation/satnogs/RESULT.md`.
- With one static receiver an along-track orbit error is confounded with position. Monte Carlo pooled rms error agrees with sigma x sqrt(2/N) within about 15 % for N = 2 to 5 satellites (N = 1 is poorly conditioned). Errors are along-track only and independent across satellites (`scripts/observability.py`).
- Not peer reviewed.

## Reproduce
```
pip install -r requirements.txt
python scripts/fetch_snapshot.py            # optional
python scripts/run_experiments.py           # all stages, about 4 minutes
python scripts/observability.py             # about 1 minute
python scripts/make_figures.py && python scripts/build_site.py
python dashboard/build_static.py            # docs/dashboard.html
PYTHONPATH=src python -m pytest -q
```
Each stage uses its own random generator seeded with (20261128, stage), so `--stages=4` alone gives the same numbers as a full run. `results/manifest.json` records the command, version and seed behind every results file. Monte Carlo medians move by roughly 10 to 20 % between seeds (see the bootstrap intervals), so read them as approximate.

Data: CelesTrak (GP and SupGP elements). MIT licence. Author: Ayat Fakhry.
