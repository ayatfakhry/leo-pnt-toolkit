/* Pass planner for the static dashboard.
 * A line-by-line port of leopnt.frames and leopnt.passes (Python), using satellite.js for SGP4 (WGS72, like the
 * Python code). tests/test_dashboard.py runs this file in Node and compares it with the Python planner.
 * Needs the global `satellite` (satellite.js) in a browser, or require("satellite.js") in Node. */
(function (root) {
  "use strict";
  const sat = root.satellite || (typeof require === "function" ? require("satellite.js") : null);
  const WGS84_A = 6378137.0, WGS84_F = 1 / 298.257223563, WGS84_E2 = WGS84_F * (2 - WGS84_F);
  const OMEGA_E = 7.2921150e-5, C = 299792458.0, RAD = Math.PI / 180;

  // Same formula as leopnt.frames.gmst (UT1 taken as UTC)
  function gmst(jdFull) {
    const t = (jdFull - 2451545.0) / 36525.0;
    let sec = 67310.54841 + (876600.0 * 3600 + 8640184.812866) * t + 0.093104 * t * t - 6.2e-6 * t * t * t;
    sec = ((sec % 86400.0) + 86400.0) % 86400.0;
    return (sec / 240.0) * RAD;
  }

  function jdFromDate(d) { return d.getTime() / 86400000 + 2440587.5; }

  function tleToEcef(r, v, theta) {   // TEME km, km/s -> ECEF m, m/s
    const c = Math.cos(theta), s = Math.sin(theta);
    const re = [(c * r.x + s * r.y) * 1e3, (-s * r.x + c * r.y) * 1e3, r.z * 1e3];
    const ve = [(c * v.x + s * v.y) * 1e3, (-s * v.x + c * v.y) * 1e3, v.z * 1e3];
    ve[0] += OMEGA_E * re[1]; ve[1] -= OMEGA_E * re[0];   // v - omega x r
    return [re, ve];
  }

  function geodeticToEcef(lat, lon, h) {
    const la = lat * RAD, lo = lon * RAD;
    const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * Math.sin(la) ** 2);
    return [(n + h) * Math.cos(la) * Math.cos(lo), (n + h) * Math.cos(la) * Math.sin(lo), (n * (1 - WGS84_E2) + h) * Math.sin(la)];
  }

  function enu(lat, lon) {
    const la = lat * RAD, lo = lon * RAD, sl = Math.sin(la), cl = Math.cos(la), so = Math.sin(lo), co = Math.cos(lo);
    return [[-so, co, 0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]];
  }

  function gradient(y, x) {          // numpy.gradient for non-uniform-free, evenly spaced x
    const n = y.length, g = new Array(n);
    if (n < 2) return n ? [0] : [];
    g[0] = (y[1] - y[0]) / (x[1] - x[0]);
    g[n - 1] = (y[n - 1] - y[n - 2]) / (x[n - 1] - x[n - 2]);
    for (let i = 1; i < n - 1; i++) g[i] = (y[i + 1] - y[i - 1]) / (x[i + 1] - x[i - 1]);
    return g;
  }

  function unwrapDeg(a) {           // numpy.unwrap on radians, returned in degrees
    const out = [a[0]];
    for (let i = 1; i < a.length; i++) {
      let d = a[i] - a[i - 1];
      d = ((d + 180) % 360 + 360) % 360 - 180;
      if (d === -180 && a[i] - a[i - 1] > 0) d = 180;
      out.push(out[i - 1] + d);
    }
    return out;
  }

  function satrec(l1, l2) { return sat.twoline2satrec(l1, l2); }

  function epochJd(rec) { return rec.jdsatepoch + (rec.jdsatepochF || 0); }

  /** All passes above maskDeg within `hours` of start (a Date, UTC), sampled every stepS seconds. */
  function findPasses(rec, name, site, start, hours, maskDeg, freqHz, stepS) {
    stepS = stepS || 10.0;
    const x = geodeticToEcef(site[0], site[1], site[2]);
    const E = enu(site[0], site[1]);
    const jd0 = jdFromDate(start);
    const nT = Math.ceil((hours * 3600.0) / stepS - 1e-9);
    const t = [], az = [], el = [], rng = [], R = [], V = [];
    for (let i = 0; i < nT; i++) {
      const ts = i * stepS;
      const pv = sat.propagate(rec, new Date(start.getTime() + ts * 1000));
      t.push(ts);
      if (!pv || !pv.position || rec.error) { az.push(NaN); el.push(NaN); rng.push(NaN); R.push(null); V.push(null); continue; }
      const [re, ve] = tleToEcef(pv.position, pv.velocity, gmst(jd0 + ts / 86400.0));
      const d = [re[0] - x[0], re[1] - x[1], re[2] - x[2]];
      const e = E.map(row => row[0] * d[0] + row[1] * d[1] + row[2] * d[2]);
      const r = Math.hypot(e[0], e[1], e[2]);
      el.push(Math.asin(e[2] / r) / RAD);
      az.push(((Math.atan2(e[0], e[1]) / RAD) % 360 + 360) % 360);
      rng.push(r); R.push(re); V.push(ve);
    }
    const passes = [];
    let i = 0;
    while (i < nT) {
      if (el[i] >= maskDeg) {
        let j = i;
        while (j + 1 < nT && el[j + 1] >= maskDeg) j++;
        const p = { name, t_s: [], az: [], el: [], rng_m: [], rdot_ms: [], doppler_hz: [] };
        for (let k = i; k <= j; k++) {
          const los = [R[k][0] - x[0], R[k][1] - x[1], R[k][2] - x[2]];
          const n = Math.hypot(los[0], los[1], los[2]);
          const rdot = (V[k][0] * los[0] + V[k][1] * los[1] + V[k][2] * los[2]) / n;
          p.t_s.push(t[k]); p.az.push(az[k]); p.el.push(el[k]); p.rng_m.push(rng[k]);
          p.rdot_ms.push(rdot); p.doppler_hz.push(-freqHz * rdot / C);
        }
        p.aos = p.t_s[0]; p.los = p.t_s[p.t_s.length - 1]; p.duration_s = p.los - p.aos;
        p.max_el = Math.max.apply(null, p.el);
        passes.push(p);
        i = j + 1;
      } else i++;
    }
    return passes;
  }

  /** Same checks as leopnt.passes.pointing_report. */
  function pointingReport(p, maxAzRate, maxElRate, cable) {
    maxAzRate = maxAzRate || 6.0; maxElRate = maxElRate || 6.0; cable = cable || [0, 450];
    const azU = unwrapDeg(p.az);
    const daz = gradient(azU, p.t_s).map(Math.abs), dele = gradient(p.el, p.t_s).map(Math.abs);
    const mAz = Math.max.apply(null, daz), mEl = Math.max.apply(null, dele);
    const travel = Math.max.apply(null, azU) - Math.min.apply(null, azU);
    return { max_az_rate: mAz, max_el_rate: mEl, az_travel_deg: travel, exceeds_az: mAz > maxAzRate,
             exceeds_el: mEl > maxElRate, keyhole: p.max_el > 85.0, cable_ok: travel <= cable[1] - cable[0] };
  }

  /** Plan every satellite of a TLE text block (3-line format) and return passes sorted by start. */
  function plan(tleText, site, start, hours, maskDeg, freqHz, maxAzRate, stepS) {
    const lines = tleText.split(/\r?\n/).filter(l => l.trim());
    const jd0 = jdFromDate(start);
    const out = [];
    for (let i = 0; i + 2 < lines.length + 0; i += 3) {
      const name = lines[i].trim(), l1 = lines[i + 1], l2 = lines[i + 2];
      if (!(l1 && l2 && l1.startsWith("1 ") && l2.startsWith("2 "))) continue;
      const rec = satrec(l1, l2);
      for (const p of findPasses(rec, name, site, start, hours, maskDeg, freqHz, stepS)) {
        if (p.t_s.length < 2) continue;
        p.report = pointingReport(p, maxAzRate, 6.0);
        p.element_age_days = jd0 + p.aos / 86400.0 - epochJd(rec);
        p.doppler_max_hz = Math.max.apply(null, p.doppler_hz.map(Math.abs));
        p.in_progress_at_start = p.aos === 0;
        out.push(p);
      }
    }
    out.sort((a, b) => a.aos - b.aos);
    return out;
  }

  const api = { gmst, findPasses, pointingReport, plan, geodeticToEcef };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LeoPlanner = api;
})(typeof window !== "undefined" ? window : globalThis);
