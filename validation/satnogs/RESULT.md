# SatNOGS check on the ISS control: result

Data: the 25 most recent "good" ISS observations returned by the public SatNOGS Network API on 2026-11-28
(437.8 MHz FM voice repeater, TLE as used by the station for scheduling).

What was measured: the waterfalls are already Doppler-corrected by the station using the same TLE, so the voice
bursts sit near 0 Hz. For each pass the burst centroid offset (Hz) was regressed on the predicted Doppler rate
(Hz/s). The fitted slope is a time shift of the orbit prediction, in seconds (1 s is about 7.5 km along track).

Result against the preregistered criterion (median absolute time shift below 0.3 s on at least 15 passes):
- All 25 passes: median |shift| 0.84 s, p90 about 8 s. Criterion NOT met.
- 12 passes with a clean fit (standard error below 1 s and residual rms below 150 Hz): median |shift| 0.29 s.
  This quality filter was added after looking at the first 12 passes, so it is a post-hoc cut, and 12 is below the
  required 15 passes. Criterion NOT met as written.

Conclusion: the preregistered criterion was not met. The all-pass median of 0.84 s (about 6 km along track) is an
upper bound on orbit error: it also contains station clock error, Doppler-correction latency in the station software,
station coordinate error and the ISS's own element error. The 12-pass subset is exploratory. The test was not run on
other satellites, so nothing is claimed about element age or Iridium. A narrowband CW beacon or raw IQ would give a sharper test.
