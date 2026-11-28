# SatNOGS Doppler check: criteria written before looking at residuals

Data: public SatNOGS Network observations (no account), status "good", waterfall with signal.
Each record carries the station position and the TLE used for scheduling; both are used as given.

Method: extract the signal ridge from the waterfall image, predict the Doppler curve from that TLE
with SGP4 at the station, fit a per-pass time shift, frequency offset and linear drift to the ridge,
and report the fitted time shift as along-track equivalent (about 7.5 km per second).

Controls: ISS passes (frequently updated, accurate elements) set the floor of the whole pipeline
(station clock, coordinates, pixel resolution).

Pass criterion: for ISS the median absolute fitted time shift is below 0.3 s on at least 15 passes.
If not, the extraction is too coarse and no claim is made for any other satellite.
Reported: median, p90 and n of the fitted shift for each TLE-age bin, for satellites other than ISS.
Not claimed: anything about Iridium or Orbcomm (not covered by SatNOGS), or about the 200 m regime.

## Feasibility note (first look, one ISS observation, id 15542857)
Waterfalls are rendered plots (axes, colour bar), 48 kHz wide, about 0.2 s per row. In this example the
satellite carrier is a faint ridge visible only in part of the pass, with strong interference lines across
the image. Extraction needs axis calibration and a ridge tracker robust to interference; many passes may
have no usable ridge. The pass criterion above decides whether any result is reported.
