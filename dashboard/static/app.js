/* Static dashboard. All numbers come from the embedded DATA object, which dashboard/build_static.py fills from
 * the repository's results files through dashboard/data.py (the same functions the Streamlit app uses). */
(function () {
  "use strict";
  const D = window.DATA;
  const C = { blue: "#1f5fa8", or: "#d95f02", grey: "#7a8696", red: "#b42318", navy: "#12304f", ring: "#c9d3df" };
  const $ = (s, el) => (el || document).querySelector(s);
  const fmt = (v, d = 0) => v == null || !isFinite(v) ? "n/a" : Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const md = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const src = (...items) => {
    const seen = [];
    items.forEach(it => { const l = `<code>${esc(it.source)}</code> → <code>${esc(it.path)}</code>`; if (!seen.includes(l)) seen.push(l); });
    return `<div class="src">Source: ${seen.join("; ")}</div>`;
  };

  // ------------------------------------------------------------------ tiny SVG chart helpers
  function scale(d0, d1, r0, r1, log) {
    const f = log ? Math.log10 : x => x;
    const a = f(d0), b = f(d1);
    const s = v => r0 + (f(v) - a) / (b - a) * (r1 - r0);
    s.ticks = () => {
      if (log) { const t = []; for (let e = Math.floor(a); e <= Math.ceil(b); e++) { const v = 10 ** e; if (v >= d0 * 0.999 && v <= d1 * 1.001) t.push(v); } return t; }
      const span = d1 - d0, step0 = 10 ** Math.floor(Math.log10(span / 5)), step = [1, 2, 5, 10].map(k => k * step0).find(k => span / k <= 6);
      const t = []; for (let v = Math.ceil(d0 / step) * step; v <= d1 + 1e-9; v += step) t.push(+v.toFixed(10)); return t;
    };
    return s;
  }
  const niceMax = v => { const p = 10 ** Math.floor(Math.log10(v)); return Math.ceil(v / p * 2) / 2 * p; };

  function frame(w, h, m, xs, ys, xLabel, yLabel, xTickLabels) {
    let g = `<svg viewBox="0 0 ${w} ${h}" role="img">`;
    ys.ticks().forEach(t => { const y = ys(t); g += `<line x1="${m.l}" x2="${w - m.r}" y1="${y}" y2="${y}" stroke="#e7edf4"/><text x="${m.l - 6}" y="${y + 4}" text-anchor="end">${fmt(t, t !== 0 && Math.abs(t) < 1 ? 2 : 0)}</text>`; });
    (xTickLabels || xs.ticks().map(t => [t, fmt(t, t % 1 ? 1 : 0)])).forEach(([t, lab]) => { g += `<text x="${xs(t)}" y="${h - m.b + 16}" text-anchor="middle">${esc(lab)}</text>`; });
    g += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="#9aa6b5"/>`;
    g += `<text x="${(m.l + w - m.r) / 2}" y="${h - 4}" text-anchor="middle">${esc(xLabel)}</text>`;
    g += `<text transform="translate(12 ${(m.t + h - m.b) / 2}) rotate(-90)" text-anchor="middle">${esc(yLabel)}</text>`;
    return g;
  }
  const poly = (pts, color, width, dash) => `<polyline fill="none" stroke="${color}" stroke-width="${width}" ${dash ? `stroke-dasharray="${dash}"` : ""} stroke-linejoin="round" points="${pts.map(p => p.join(",")).join(" ")}"/>`;
  const legend = items => `<div class="legend">${items.map(([n, c, dash]) => `<span><i style="background:${c};${dash ? "background:repeating-linear-gradient(90deg," + c + " 0 4px,transparent 4px 7px)" : ""}"></i>${esc(n)}</span>`).join("")}</div>`;

  // ------------------------------------------------------------------ tabs
  document.querySelectorAll("nav.tabs button").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll("nav.tabs button").forEach(x => x.setAttribute("aria-selected", x === b));
    document.querySelectorAll("section.panel").forEach(p => p.classList.toggle("active", p.id === b.dataset.tab));
  }));

  // ------------------------------------------------------------------ 1. observability
  function renderObs() {
    const ob = D.observability, inc = $("#obs-n1").checked;
    const rows = ob.rows.filter(r => inc || r.N >= 2);
    const w = 720, h = 330, m = { l: 62, r: 16, t: 14, b: 40 };
    const Ns = rows.map(r => r.N);
    const xs = scale(Math.min(...Ns) - 0.4, Math.max(...Ns) + 0.4, m.l, w - m.r);
    const vals = rows.flatMap(r => [r.pooled_rms_m.value, r.rule_m.value]);
    const ys = inc ? scale(100, niceMax(Math.max(...vals)) * 1.2, h - m.b, m.t, true) : scale(0, niceMax(Math.max(...vals)), h - m.b, m.t);
    let g = frame(w, h, m, xs, ys, "number of satellites N", "horizontal error (m)", Ns.map(n => [n, String(n)]));
    const mc = rows.map(r => [xs(r.N), ys(r.pooled_rms_m.value)]), rule = rows.map(r => [xs(r.N), ys(r.rule_m.value)]);
    g += poly(rule, C.or, 2.5, "6 4") + poly(mc, C.blue, 2.5);
    rows.forEach((r, i) => {
      g += `<circle cx="${mc[i][0]}" cy="${mc[i][1]}" r="4.5" fill="${C.blue}"><title>N=${r.N}: ${fmt(r.pooled_rms_m.value)} m (${r.n_cases.value} cases)</title></circle>`;
      g += `<circle cx="${rule[i][0]}" cy="${rule[i][1]}" r="4" fill="#fff" stroke="${C.or}" stroke-width="2"><title>rule: ${fmt(r.rule_m.value)} m</title></circle>`;
    });
    $("#obs-chart").innerHTML = legend([["Monte Carlo (pooled rms)", C.blue], ["Rule σ·√(2/N)", C.or, 1]]) + g + "</svg>";
  }
  function initObs() {
    const ob = D.observability, sig = ob.meta.sigma_along_m.value;
    $("#obs-intro").innerHTML = `Each satellite gets an independent along-track orbit error with σ = ${fmt(sig)} m and nothing else (${esc(ob.meta.site)}, ${esc(ob.meta.constellation)}, 15 min windows). The statistic is the pooled rms horizontal error, the one the rule of thumb predicts.`;
    $("#obs-table").innerHTML = `<table><thead><tr><th>N</th><th>cases</th><th>Monte Carlo pooled rms (m)</th><th>rule σ·√(2/N) (m)</th><th>difference</th></tr></thead><tbody>` +
      ob.rows.map(r => `<tr><td>${r.N}</td><td>${r.n_cases.value}</td><td>${fmt(r.pooled_rms_m.value)}</td><td>${fmt(r.rule_m.value)}</td><td>${(r.ratio - 1) * 100 >= 0 ? "+" : ""}${fmt((r.ratio - 1) * 100)} %</td></tr>`).join("") + "</tbody></table>";
    if (ob.meta.complete === false) $("#obs-intro").innerHTML += ` <span class="bad">This run was cut short (${ob.meta.hours_run} of 24 hours).</span>`;
    $("#obs-src").innerHTML = src(ob.rows[0].pooled_rms_m, ob.rows[0].rule_m, ob.meta.sigma_along_m);
    $("#obs-n1").addEventListener("change", renderObs);
    renderObs();
  }

  // ------------------------------------------------------------------ 2. element age
  function renderAge() {
    const city = $("#age-city").value, con = $("#age-con").value, pos = D.positioning[`${city}|${con}`];
    const fb = D.age_bins.fresh.value, ab = D.age_bins.aged.value;
    const labels = { none: "Perfect orbits", fresh: `Fresh elements (${fb[0]}–${fb[1]} d)`, aged: `Old elements (${ab[0]}–${ab[1]} d)` };
    const modes = ["none", "fresh", "aged"];
    $("#age-kpis").innerHTML = modes.map(mo => { const r = pos[mo], ci = r.ci95.value;
      return `<div class="card kpi"><span>${labels[mo]}</span><b>${fmt(r.cep50.value)} m</b><span>median horizontal error; 95 % CI ${fmt(ci[0])}–${fmt(ci[1])} m; 95th pct ${fmt(r.cep95.value)} m; ${r.n_solutions.value} solutions</span></div>`; }).join("");
    const w = 720, h = 300, m = { l: 62, r: 16, t: 14, b: 40 };
    const xs = scale(-0.5, 2.5, m.l, w - m.r), top = niceMax(Math.max(...modes.map(mo => pos[mo].ci95.value[1])));
    const ys = scale(0, top, h - m.b, m.t);
    let g = frame(w, h, m, xs, ys, "", "median horizontal error (m)", modes.map((mo, i) => [i, labels[mo]]));
    modes.forEach((mo, i) => { const r = pos[mo], x = xs(i), bw = 90;
      g += `<rect x="${x - bw / 2}" y="${ys(r.cep50.value)}" width="${bw}" height="${ys(0) - ys(r.cep50.value)}" fill="${C.blue}" rx="3"><title>${fmt(r.cep50.value, 1)} m</title></rect>`;
      g += `<line x1="${x}" x2="${x}" y1="${ys(r.ci95.value[0])}" y2="${ys(r.ci95.value[1])}" stroke="${C.navy}" stroke-width="2"/>` +
           [0, 1].map(k => `<line x1="${x - 10}" x2="${x + 10}" y1="${ys(r.ci95.value[k])}" y2="${ys(r.ci95.value[k])}" stroke="${C.navy}" stroke-width="2"/>`).join("");
      g += `<text x="${x}" y="${ys(r.ci95.value[1]) - 6}" text-anchor="middle" style="font-weight:600">${fmt(r.cep50.value)} m</text>`; });
    $("#age-chart").innerHTML = g + "</svg><div class='src'>Bars: median; lines: 95 % bootstrap interval of the median (resampling start times).</div>";
    $("#age-src").innerHTML = src(pos.none.cep50, pos.fresh.cep50, pos.aged.cep50, D.age_bins.fresh);
    // growth
    const gc = con.split("+")[0], gr = D.growth[gc];
    const comps = [["along-track median", "along_med", C.blue], ["radial median", "radial_med", C.or], ["cross-track median", "cross_med", C.grey]];
    const all = gr.flatMap(b => comps.map(c => b[c[1]].value));
    const xs2 = scale(0, Math.max(...gr.map(b => b.age_to)), m.l, w - m.r), ys2 = scale(10, niceMax(Math.max(...all)), h - m.b, m.t, true);
    let g2 = frame(w, h, m, xs2, ys2, "age of the public element set (days, bin centre)", "median |difference| (m)");
    comps.forEach(([n, k, col]) => { const pts = gr.map(b => [xs2((b.age_from + b.age_to) / 2), ys2(b[k].value)]);
      g2 += poly(pts, col, 2.2) + pts.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="3.5" fill="${col}"><title>${n}, ${gr[i].age_from}–${gr[i].age_to} d: ${fmt(gr[i][k].value)} m (${gr[i].n_sats} satellites)</title></circle>`).join(""); });
    $("#growth-chart").innerHTML = legend(comps.map(c => [c[0], c[2]])) + g2 + "</svg>" +
      (con.includes("+") ? "<div class='src'>For Iridium + Orbcomm the chart shows Iridium; each constellation uses its own error.</div>" : "") + src(gr[0].along_med);
  }
  function initAge() {
    $("#age-city").innerHTML = D.cities.map(c => `<option ${c === "Cairo" ? "selected" : ""}>${esc(c)}</option>`).join("");
    $("#age-con").innerHTML = D.constellations.map(c => `<option ${c === "iridium" ? "selected" : ""}>${esc(c)}</option>`).join("");
    $("#age-city").addEventListener("change", renderAge); $("#age-con").addEventListener("change", renderAge);
    renderAge();
  }

  // ------------------------------------------------------------------ 3. pass planner
  let PASSES = [];
  function ageNote(age, con) {
    const t = D.orbit_error[con];
    for (let i = 0; i < t.length; i++) if (t[i].age_from <= age && age < t[i].age_to) return t[i].T_med;
    return null;
  }
  function runPlanner() {
    const con = $("#pp-con").value, lat = +$("#pp-lat").value, lon = +$("#pp-lon").value, h = +$("#pp-h").value;
    const hours = +$("#pp-hours").value, mask = +$("#pp-mask").value, rot = +$("#pp-rot").value;
    const start = new Date($("#pp-start").value + "Z");
    const msg = $("#pp-msg");
    if (!(lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) || isNaN(start) || !(hours > 0 && hours <= 48)) {
      msg.innerHTML = `<div class="card alert">Check the inputs: latitude −90…90, longitude −180…180, hours 1…48, a valid start time.</div>`; return;
    }
    const gap = (start - new Date(D.snapshot_utc + "Z")) / 86400000;
    msg.innerHTML = gap < -1 / 1440 ? `<div class="card warnbox">The start is before the element snapshot; elements are being propagated backwards.</div>`
      : gap > 2 ? `<div class="card warnbox">The start is ${fmt(gap, 1)} days after the snapshot. The measured along-track discrepancy grows to kilometres after 2 days (Error vs element age tab), so pass times shift by seconds or more.</div>` : "";
    const t0 = performance.now();
    PASSES = window.LeoPlanner.plan(D.tle[con], [lat, lon, h], start, hours, mask, D.freq[con], rot, 10.0);
    $("#pp-count").innerHTML = `<b>${PASSES.length} passes</b> of ${esc(con)} above ${mask}° in ${hours} h at ${D.freq[con] / 1e6} MHz (nominal), computed in your browser in ${fmt(performance.now() - t0)} ms.`;
    const best = PASSES.reduce((bi, p, i, a) => p.max_el > a[bi].max_el ? i : bi, 0);
    const iso = d => new Date(d).toISOString().slice(5, 19).replace("T", " ");
    $("#pp-table").innerHTML = PASSES.length ? `<table><thead><tr><th>satellite</th><th>start (UTC)</th><th>minutes</th><th>max el (deg)</th><th>max |Doppler| (kHz)</th><th>max az rate (deg/s)</th><th>rotator OK</th><th>element age (d)</th><th>measured along-track error for that age (m)</th></tr></thead><tbody>` +
      PASSES.map((p, i) => { const ok = !(p.report.exceeds_az || p.report.exceeds_el), an = ageNote(p.element_age_days, con);
        return `<tr data-i="${i}"><td>${esc(p.name)}</td><td>${iso(start.getTime() + p.aos * 1000)}${p.in_progress_at_start ? " *" : ""}</td><td>${fmt(p.duration_s / 60, 1)}</td><td>${fmt(p.max_el, 1)}</td><td>${fmt(p.doppler_max_hz / 1e3, 1)}</td><td>${fmt(p.report.max_az_rate, 2)}</td><td class="${ok ? "good" : "bad"}">${ok ? "yes" : "no"}</td><td>${fmt(p.element_age_days, 2)}</td><td>${an == null ? "n/a" : fmt(an)}</td></tr>`; }).join("") + "</tbody></table>" : "<p>No passes in this window.</p>";
    document.querySelectorAll("#pp-table tbody tr").forEach(tr => tr.addEventListener("click", () => showPass(+tr.dataset.i)));
    if (PASSES.length) showPass(best); else { $("#pp-sky").innerHTML = ""; $("#pp-dop").innerHTML = ""; $("#pp-rep").innerHTML = ""; }
  }
  function showPass(i) {
    const p = PASSES[i];
    document.querySelectorAll("#pp-table tbody tr").forEach(tr => tr.classList.toggle("sel", +tr.dataset.i === i));
    const S = 300, c = S / 2, R = c - 18, rr = el => (90 - el) / 90 * R;
    let g = `<svg viewBox="0 0 ${S} ${S}" role="img" style="max-width:340px;margin:auto">`;
    [0, 30, 60].forEach(e => { g += `<circle cx="${c}" cy="${c}" r="${rr(e)}" fill="none" stroke="${C.ring}" stroke-dasharray="3 3"/><text x="${c + 3}" y="${c - rr(e) + 11}">${e}°</text>`; });
    g += `<line x1="${c}" x2="${c}" y1="${c - R}" y2="${c + R}" stroke="${C.ring}"/><line x1="${c - R}" x2="${c + R}" y1="${c}" y2="${c}" stroke="${C.ring}"/>`;
    [["N", 0, -R - 6], ["E", R + 8, 4], ["S", 0, R + 14], ["W", -R - 8, 4]].forEach(([l, dx, dy]) => g += `<text x="${c + dx}" y="${c + dy}" text-anchor="middle" style="font-weight:600">${l}</text>`);
    const pts = p.az.map((a, k) => [c + rr(p.el[k]) * Math.sin(a * Math.PI / 180), c - rr(p.el[k]) * Math.cos(a * Math.PI / 180)]);
    g += poly(pts, C.blue, 3) + `<circle cx="${pts[0][0]}" cy="${pts[0][1]}" r="5" fill="#1a7f4b"><title>start</title></circle>`;
    $("#pp-sky").innerHTML = `<h3>Sky track: ${esc(p.name)}</h3><div class="src">Centre = zenith, rings at 0°, 30°, 60°. Green dot = start.</div>` + g + "</svg>";
    const w = 520, h = 300, m = { l: 56, r: 12, t: 12, b: 40 };
    const tm = p.t_s.map(t => (t - p.aos) / 60), kHz = p.doppler_hz.map(v => v / 1e3), ext = Math.max(...kHz.map(Math.abs));
    const xs = scale(0, Math.max(...tm) || 1, m.l, w - m.r), ys = scale(-niceMax(ext), niceMax(ext), h - m.b, m.t);
    $("#pp-dop").innerHTML = "<h3>Doppler shift</h3>" + frame(w, h, m, xs, ys, "minutes after start of pass", "Doppler (kHz)") +
      poly(tm.map((t, k) => [xs(t), ys(kHz[k])]), C.or, 2.5) + "</svg>";
    const r = p.report, bad = r.exceeds_az || r.exceeds_el;
    $("#pp-rep").innerHTML = `<div class="card ${bad ? "alert" : "okbox"}">Max azimuth rate ${fmt(r.max_az_rate, 2)} deg/s, max elevation rate ${fmt(r.max_el_rate, 2)} deg/s, azimuth travel ${fmt(r.az_travel_deg)} deg.${r.keyhole ? " Near-zenith pass: an az/el rotator loses the satellite briefly at the top (keyhole)." : ""}</div>`;
  }
  function initPlanner() {
    const sel = $("#pp-loc");
    sel.innerHTML = Object.keys(D.cities_xyz).map(c => `<option>${esc(c)}</option>`).join("") + "<option>Custom</option>";
    const setLoc = () => { const v = D.cities_xyz[sel.value]; ["lat", "lon", "h"].forEach((k, i) => { const el = $("#pp-" + k); el.disabled = !!v; if (v) el.value = v[i]; }); };
    sel.addEventListener("change", setLoc); setLoc();
    $("#pp-con").innerHTML = Object.keys(D.tle).map(c => `<option>${esc(c)}</option>`).join("");
    const s = new Date(D.snapshot_utc + "Z"); s.setUTCSeconds(0, 0); s.setUTCMinutes(s.getUTCMinutes() + 1);
    $("#pp-start").value = s.toISOString().slice(0, 16);
    $("#pp-snap").textContent = D.snapshot_utc.slice(0, 16).replace("T", " ");
    $("#pp-go").addEventListener("click", runPlanner);
    runPlanner();
  }

  // ------------------------------------------------------------------ 4. limits
  function initLimits() {
    const L = D.limits, s = L.satnogs, cr = s.criterion;
    $("#lim-satnogs").innerHTML = `<b>Real-data check NOT met.</b> Preregistered criterion: median absolute time shift below ${cr.max_median_shift_s.value} s on at least ${cr.min_passes.value} ISS passes. Result: median ${fmt(s.median_abs_shift_s.value, 2)} s on ${s.n_passes.value} passes (90th percentile ${fmt(s.p90_abs_shift_s.value, 1)} s). A clean subset of ${s.n_clean.value} passes has ${fmt(s.clean_median_abs_shift_s.value, 2)} s, but that cut was chosen after looking at the data and ${s.n_clean.value} is below ${cr.min_passes.value}, so it does not meet the criterion either.`;
    const pp = s.per_pass.map(p => ({ ...p, a: Math.abs(p.dt_s) })).sort((a, b) => a.a - b.a);
    const w = 720, h = 280, m = { l: 56, r: 12, t: 12, b: 40 };
    const xs = scale(0, pp.length, m.l, w - m.r), ys = scale(0.01, niceMax(Math.max(...pp.map(p => p.a))), h - m.b, m.t, true);
    let g = frame(w, h, m, xs, ys, "ISS pass (sorted by |shift|)", "|fitted time shift| (s)", []);
    const bw = (w - m.l - m.r) / pp.length * 0.8;
    pp.forEach((p, i) => { const y = ys(Math.max(p.a, 0.01));
      g += `<rect x="${xs(i + 0.1)}" y="${y}" width="${bw}" height="${ys(0.01) - y}" fill="${p.clean ? C.blue : C.grey}"><title>id ${p.id}: ${fmt(p.dt_s, 2)} s ± ${fmt(p.dt_se, 2)}</title></rect>`; });
    const yt = ys(cr.max_median_shift_s.value);
    g += `<line x1="${m.l}" x2="${w - m.r}" y1="${yt}" y2="${yt}" stroke="${C.red}" stroke-width="2" stroke-dasharray="6 3"/><text x="${w - m.r - 4}" y="${yt - 5}" text-anchor="end" style="fill:${C.red}">criterion ${cr.max_median_shift_s.value} s (median)</text>`;
    $("#lim-chart").innerHTML = legend([["clean subset (post hoc)", C.blue], ["other passes", C.grey], ["criterion threshold", C.red, 1]]) + g + "</svg>" +
      `<div class="src">The time shift is an upper bound on orbit error: it also contains station clock, software latency and station coordinates. Nothing about Iridium, Orbcomm or element age is validated.</div>` + src(s.median_abs_shift_s, cr.max_median_shift_s);
    $("#lim-readme").innerHTML = L.readme.map(b => `<li>${md(b)}</li>`).join("");
    $("#lim-further").innerHTML = L.further.map(r => `<li><b>${esc(r.title)}.</b> ${md(r.text)}<div class="src">Source: ${esc(r.source)}</div></li>`).join("");
  }

  function initProvenance() {
    const st = D.manifest.stages;
    $("#prov").innerHTML = `<table><thead><tr><th>stage</th><th>files</th><th>seed</th><th>command</th><th>version</th><th>run (UTC)</th></tr></thead><tbody>` +
      Object.keys(st).sort().map(k => `<tr><td>${k}</td><td>${esc(st[k].files.join(", "))}</td><td>${esc(JSON.stringify(st[k].seed))}</td><td><code>${esc(st[k].command)}</code></td><td>${esc(st[k].version)}</td><td>${esc(st[k].run_utc)}</td></tr>`).join("") +
      `</tbody></table><div class="src">Snapshot: ${esc((D.manifest.snapshot || []).join(" · "))}. Page built from these files by <code>dashboard/build_static.py</code>.</div>`;
  }

  initObs(); initAge(); initPlanner(); initLimits(); initProvenance();
})();
