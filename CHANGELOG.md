# Changelog

## 0.1.1 (2026-11-28)

Corrections after re-running and checking the results. All results files were regenerated with the fixed code, so some numbers changed.

- Reproducibility: every stage of `scripts/run_experiments.py` now has its own random generator seeded with
  (20261128, stage). Before, one generator was shared, so a stage's numbers depended on which other stages ran in the
  same call, and the stored ionosphere and hybrid Monte Carlo results could not be reproduced with the README commands.
  `results/manifest.json` records command, version and seed per stage.
- The default run now includes stage 7 (it was left out of the default list).
- `scripts/observability.py` no longer stops after an 80 s time budget by default, so its result does not depend on
  machine speed. The output records `hours_run` and `complete`.
- Orbit-error bins for "fresh" (0 to 0.5 d) and "old" (1 to 2 d) are chosen by age value, not by list position.
- Ionosphere: the range-rate effect now has the carrier-phase sign (phase advance), not the group-delay sign. The
  magnitude is unchanged.
- The Orbcomm and Iridium ionosphere runs use 6 draws per window (was 3) to reduce Monte Carlo noise.
- `solve()` no longer builds an unused dense n by n weight matrix (memory), and raises a clear error when a height
  prior has no sigma.
- Combined HDOP in `geometry.json` is marked as a geometry indicator: it treats Doppler-only LEO satellites as
  pseudorange sources.
- Results page: the hybrid GPS + LEO verdict and the perfect-orbit range are computed from the results files instead
  of written by hand. The old sentence "no better than GPS alone in any case tested" did not hold at a 60 degree mask,
  where LEO increases the number of draws with a solution.
- Headline numbers after regeneration (Cairo, Iridium, median horizontal error): 15.8 m with perfect orbits (was
  15.7), 186.9 m with fresh elements (was 208.7), 640.2 m with 1 to 2 day old elements (was 524.8). The differences are
  Monte Carlo sampling between random sequences.
- New: interactive dashboard in `dashboard/` (Streamlit) and `docs/dashboard.html` (static).
