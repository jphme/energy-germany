{
// ---------------------------------------------------------------- shared scenario helpers
const TEMP_EN = {mild: "mild (warm decile)", normal: "normal (median winter)", cold_2009_10: "cold like 2009/10 (INES reference)", cold_2010_11: "cold like 2010/11 (cold December)", very_cold_2012_13: "very cold like 2012/13 (cold March)", extreme_coldest: "coldest replayed winter, today's climate", coldsnap_stress: "2010/11 plus the Feb 2012 cold wave"};
const SUP_EN = {zentral: "central (calibrated)", pessimistisch: "pessimistic (imports as in the last two weeks)", optimistisch: "optimistic (+0.3 TWh/day more LNG from January)", lng_squeeze: "LNG halves from January", norway_outage: "Norway −0.5 TWh/day for 3 weeks", demand_response: "industry saves 10 %"};
const SUP_SHORT = {zentral: "central", pessimistisch: "pessimistic", optimistisch: "optimistic", lng_squeeze: "LNG halves", norway_outage: "Norway outage", demand_response: "industry −10 %"};
window.__SUP_EN = SUP_EN;
window.__gasCountsFrom = MD => {
  if (!MD || !MD.gas_replay_summary || !MD.gas_summary) return null;
  const rp = MD.gas_replay_summary.filter(r => r.variant === "detrended");
  if (!rp.length) return null;
  const cnt = (sup, f) => rp.filter(r => r.supply_case === sup && f(r)).length;
  const zs = rp.filter(r => r.supply_case === "zentral").map(r => r.winter).sort();
  const set = MD.gas_summary.headline.zentral.full_detrended ? "full_detrended" : Object.keys(MD.gas_summary.headline.zentral)[0];
  return {rp, cnt, nW: zs.length, set, label: `${zs[0]}–${zs[zs.length - 1]}, shifted to today's climate`};
};
}

{
// ---------------------------------------------------------------- gas scenarios
const TEMP_EN = {mild: "mild (warm decile)", normal: "normal (median winter)", cold_2009_10: "cold like 2009/10 (INES reference)", cold_2010_11: "cold like 2010/11 (cold December)", very_cold_2012_13: "very cold like 2012/13 (cold March)", extreme_coldest: "coldest replayed winter, today's climate", coldsnap_stress: "2010/11 plus the Feb 2012 cold wave"};
const SUP_SHORT = {zentral: "central", pessimistisch: "pessimistic", optimistisch: "optimistic", lng_squeeze: "LNG halves", norway_outage: "Norway outage", demand_response: "industry −10 %"};
window.renderGasScenarios = (L, MD) => {
  const H = window.__helpers, {d3, f0, f1, $, esc, css, mount, axes, legend, showTip, hideTip, tloc, pD, fDate, overlay, row} = H;
  const SUP_EN = window.__SUP_EN;
  if (!MD || !MD.gas_summary || !MD.gas_scen) { $("sg-intro").innerHTML = `<p class="loading">The scenario model has not run yet.</p>`; return; }
  const GS = MD.gas_summary, scen = MD.gas_scen, gc = window.__gasCountsFrom(MD);
  const hl = GS.headline, z = hl.zentral[gc.set];
  const get = (t, s) => scen[`${t}__${s}`];
  const stat = sc => { const fi = sc.d.indexOf("2027-02-01"), ai = sc.d.indexOf("2027-04-01"); const mi = d3.maxIndex(sc.unmet); return {feb: sc.fill[fi], apr: sc.fill[ai], min: d3.min(sc.fill), unmet: d3.sum(sc.unmet) / 1000, days: sc.unmet.filter(v => v > 0).length, maxd: sc.unmet[mi] / 1000, maxshare: sc.unmet[mi] / sc.demand[mi]}; };
  const {cnt, nW} = gc;
  const z1 = cnt("zentral", r => r.unmet_twh > 1), z5 = cnt("zentral", r => r.unmet_twh > 5), zAny = cnt("zentral", r => r.unmet_twh > 0.05);
  const zMed = d3.median(gc.rp.filter(r => r.supply_case === "zentral" && r.unmet_twh > 1), r => r.unmet_twh);
  const pct = k => `${f0(k / nW * 100)} %`;
  const nz = get("normal", "zentral") ? stat(get("normal", "zentral")) : null;
  const vsKey = get("very_cold_2012_13", "zentral") ? "very_cold_2012_13" : null, vs = vsKey ? stat(get(vsKey, "zentral")) : null;
  const inesKey = get("cold_2009_10", "zentral") ? "cold_2009_10" : null, ines = inesKey ? stat(get(inesKey, "zentral")) : null;
  const since91 = ((GS.counts || {}).zentral || {}).since_1991_detrended || null;
  const wcs = GS.withdrawal_curve_sensitivity_replay_zentral || null;
  $("sg-h").textContent = `Gas scenarios: a normal winter just about works; a cold late winter brings a supply gap in ${pct(z1)} of weather years`;
  $("sg-intro").innerHTML = `<p>The model runs day by day to the end of April: consumption depends on temperature, imports minus exports are set by the supply case, and storage covers the rest as far as it can. After the 16-day forecast it replays the weather of each of ${nW} past winters (${esc(gc.label)}). The less gas a store holds, the less it can deliver per day, so gaps appear on cold days at 10 to 15 % fill, before storage is empty.</p>
  <div class="kpis">
   <div class="kpi bad"><div class="v">${z1} of ${nW}</div><div class="k">weather years with a gap over 1 TWh, central case (${pct(z1)}); ${z5} over 5 TWh</div></div>
   <div class="kpi"><div class="v">${f0(z.fill_1feb_pct.median)} %</div><div class="k">storage on 1 Feb, median (10–90 %: ${f0(z.fill_1feb_pct.p10)}–${f0(z.fill_1feb_pct.p90)} %)</div></div>
   <div class="kpi"><div class="v">${f0(z.fill_1apr_pct.median)} %</div><div class="k">storage on 1 Apr, median (10–90 %: ${f0(z.fill_1apr_pct.p10)}–${f0(z.fill_1apr_pct.p90)} %)</div></div>
   <div class="kpi bad"><div class="v">${cnt("lng_squeeze", r => r.unmet_twh > 1)} of ${nW}</div><div class="k">… if LNG deliveries halve from January</div></div>
   <div class="kpi ok"><div class="v">${cnt("optimistisch", r => r.unmet_twh > 1)} of ${nW}</div><div class="k">… if 0.3 TWh/day more LNG arrives from January</div></div>
  </div>
  <p>${nz ? `In the central case a normal winter ends at ${f0(nz.apr)} % on 1 April without a gap, but with no buffer. ` : ""}In ${z1} of ${nW} weather years a cold late winter leaves more than 1 TWh of demand unmet, and when it happens the gap is large: in ${z5} of them more than 5 TWh (median of all gaps ${f0(zMed)} TWh), spread over several weeks of February and March.${ines ? ` With the weather of 2009/10, the cold reference year of the storage operators' association INES, about ${f0(ines.unmet)} TWh would be missing, up to ${f1(ines.maxd)} TWh or ${f0(ines.maxshare * 100)} % of demand on single days.` : ""}${vs ? ` A winter like 2012/13 with its long cold March gives about ${f0(vs.unmet)} TWh.` : ""}${since91 ? ` Using only the warmer winters since 1991, the count is ${since91.n_unmet_1twh} of ${since91.n_winters}.` : ""} All gaps are computed before any market response: high prices would cut demand first; 10 % less industrial use from January lowers the count to ${cnt("demand_response", r => r.unmet_twh > 1)} of ${nW}. What remains would be closed by curtailing industry; households are protected.</p>
  <p class="callout"><b>Two assumptions matter more than the weather.</b> First LNG: if deliveries halve from January, ${cnt("lng_squeeze", r => r.unmet_twh > 1)} of ${nW} weather years have a gap over 1 TWh; with 0.3 TWh/day more LNG, ${cnt("optimistisch", r => r.unmet_twh > 1)}. Second, how much gas nearly empty stores can still deliver per day. There is no public curve; the model uses one built from 16 years of GIE data: 5.5 TWh/day down to 35 % fill, 2.2 at 15 %, 1.1 at 8 % (storage has never been below 14 %, so the bottom end is extrapolated).${wcs ? ` With a more cautious curve that declines from 60 % fill, ${wcs.cautious.full_detrended.n_unmet_any} of ${nW} weather years show a gap; with the sum of each operator's best-ever withdrawal, ${wcs.bottom_up.full_detrended.n_unmet_any} (central case, any gap).` : ""}</p>`;

  // replay strip: one dot per weather year, per supply case
  const supplies = ["optimistisch", "demand_response", "zentral", "norway_outage", "lng_squeeze", "pessimistisch"];
  $("replay-cap").textContent = `· lowest storage level to 30 April, one dot per weather year (${gc.label})`;
  legend("replay-legend", [{n: "no supply gap", c: css("--ink2")}, {n: "small gap, up to 1 TWh (ring)", c: `radial-gradient(circle, var(--card) 45%, var(--alarm) 50%)`}, {n: "gap over 1 TWh", c: css("--alarm")}]);
  mount("fig-replay", (svg, W, Hh) => {
    const narrow = W < 600, m = {l: narrow ? 98 : 300, r: narrow ? 56 : 74, t: 8, b: 28};
    const x = d3.scaleLinear([0, 45], [m.l, W - m.r]), y = d3.scaleBand(supplies, [m.t, Hh - m.b]).padding(.18);
    svg.append("rect").attr("x", x(0)).attr("width", x(10) - x(0)).attr("y", m.t).attr("height", Hh - m.t - m.b).attr("fill", d3.interpolateRgb(css("--card"), css("--alarm"))(.08));
    svg.append("g").attr("class", "axis").attr("transform", `translate(0,${Hh - m.b})`).call(d3.axisBottom(x).ticks(narrow ? 4 : 9).tickFormat(v => `${v} %`).tickSizeOuter(0));
    svg.append("text").attr("x", x(5)).attr("y", m.t + 12).attr("text-anchor", "middle").text("< 10 %");
    supplies.forEach(s => {
      const cy = y(s) + y.bandwidth() / 2, rows = gc.rp.filter(r => r.supply_case === s).sort((a, b) => a.min_fill_pct - b.min_fill_pct);
      svg.append("text").attr("x", m.l - 10).attr("y", cy + 4).attr("text-anchor", "end").attr("class", s === "zentral" ? "lbl" : "").text(narrow ? SUP_SHORT[s] : SUP_EN[s]);
      svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", cy).attr("y2", cy).attr("stroke", css("--grid"));
      // simple beeswarm: stack dots that would overlap
      const placed = []; const rad = Math.max(1.6, Math.min(nW > 40 ? 3.4 : 5, (W - m.l - m.r) / 110, y.bandwidth() / 14));
      rows.forEach(r => { const px = x(Math.min(45, r.min_fill_pct)); let k = 0, py; do { py = cy + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * (rad * 2 + 1); k++; } while (placed.some(p => Math.abs(p[0] - px) < rad * 2 && Math.abs(p[1] - py) < rad * 2) && k < 14); placed.push([px, py]); r._px = px; r._py = py; });
      svg.selectAll(null).data(rows).join("circle").attr("cx", r => r._px).attr("cy", r => r._py).attr("r", rad)
        .attr("fill", r => r.unmet_twh > 1 ? css("--alarm") : r.unmet_twh > 0.05 ? css("--card") : css("--ink2")).attr("stroke", r => r.unmet_twh > 0.05 && r.unmet_twh <= 1 ? css("--alarm") : css("--card")).attr("stroke-width", r => r.unmet_twh > 0.05 && r.unmet_twh <= 1 ? 1.8 : 1)
        .on("pointermove", (ev, r) => showTip(ev, `<b>Weather like ${esc(r.winter)}</b>${row("supply case", esc(SUP_SHORT[s]))}${row("lowest storage", f1(r.min_fill_pct) + " %")}${row("1 April", f1(r.fill_2027_04_01) + " %")}${row("gap", f1(r.unmet_twh) + " TWh")}`)).on("pointerleave", hideTip);
      const k1 = cnt(s, r => r.unmet_twh > 1);
      svg.append("text").attr("x", W - m.r + 8).attr("y", cy + 4).attr("class", k1 ? "lbl" : "").text(`${k1} of ${nW}`);
    });
  });

  // explorer
  const tSel = $("sel-temp"), sSel = $("sel-supply");
  const tempKeys = Object.keys(TEMP_EN).filter(k => get(k, "zentral"));
  tSel.innerHTML = tempKeys.map(k => `<option value="${k}">${TEMP_EN[k]}${GS.named_case_definitions && GS.named_case_definitions[k] ? " · " + esc(GS.named_case_definitions[k].winter || "") : ""}</option>`).join("");
  sSel.innerHTML = Object.keys(SUP_EN).map(k => `<option value="${k}">${SUP_EN[k]}</option>`).join("");
  tSel.value = tempKeys.includes("normal") ? "normal" : tempKeys[0]; sSel.value = "zentral";
  try { const sv = JSON.parse(localStorage.getItem("gasScenEN") || "null"); if (sv && tempKeys.includes(sv.t) && SUP_EN[sv.s]) { tSel.value = sv.t; sSel.value = sv.s; } } catch (e) {}
  const sd = L.storage_daily, obs = sd.d.map((d, i) => ({d: pD(d), f: sd.fill[i]})).filter(p => p.d >= new Date(2026, 9, 1));
  const x0 = new Date(2026, 9, 1), x1 = new Date(2027, 3, 30);
  legend("sg-legend", [{n: "observed", c: css("--ink"), line: 1}, {n: "selected scenario", c: css("--alarm"), line: 1}, {n: "reference: normal winter, central case", c: css("--past"), line: 1, dash: 1}]);
  legend("sg2-legend", [{n: "net imports + production", c: css("--c-woff")}, {n: "from storage", c: css("--c-won")}, {n: "supply gap", c: css("--alarm")}, {n: "demand", c: css("--ink"), line: 1}]);
  const update = () => {
    const t = tSel.value, s = sSel.value, sc = get(t, s); if (!sc) return;
    try { localStorage.setItem("gasScenEN", JSON.stringify({t, s})); } catch (e) {}
    const st = stat(sc);
    $("sg-kpis").innerHTML = [
      {k: "storage on 1 February", v: `${f1(st.feb)} %`, bad: st.feb < 30},
      {k: "storage on 1 April", v: `${f1(st.apr)} %`, bad: st.apr < 10},
      {k: "lowest level", v: `${f1(st.min)} %`, bad: st.min < 10},
      {k: "total supply gap", v: st.unmet > 0.05 ? `${f1(st.unmet)} TWh` : "none", bad: st.unmet > 0.05, ok: st.unmet <= 0.05},
      {k: "days with a gap", v: `${st.days}`, bad: st.days > 0, ok: st.days === 0},
    ].map(k => `<div class="kpi${k.bad ? " bad" : k.ok ? " ok" : ""}"><div class="v">${k.v}</div><div class="k">${k.k}</div></div>`).join("");
    const D = sc.d.map(pD);
    mount("fig-sg", (svg, W, Hh) => {
      const m = {l: 40, r: 44, t: 28, b: 28};
      const x = d3.scaleTime([x0, x1], [m.l, W - m.r]), y = d3.scaleLinear([0, 70], [Hh - m.b, m.t]);
      axes(svg, x, y, W, Hh, m, {xf: tloc.format("%b"), yl: "% full", xt: 7});
      svg.append("rect").attr("x", m.l).attr("width", W - m.l - m.r).attr("y", y(10)).attr("height", y(0) - y(10)).attr("fill", d3.interpolateRgb(css("--card"), css("--alarm"))(.08));
      svg.append("text").attr("class", "halo").attr("x", m.l + 6).attr("y", y(10) + 14).text("below 10 %: deliverability drops sharply");
      const fx = x(new Date(2027, 1, 1));
      svg.append("line").attr("x1", fx - 8).attr("x2", fx + 8).attr("y1", y(30)).attr("y2", y(30)).attr("stroke", css("--ink")).attr("stroke-width", 2);
      svg.append("text").attr("class", "halo").attr("x", fx + 10).attr("y", y(30) - 8).text("1 Feb target");
      const ref = get(tempKeys.includes("normal") ? "normal" : tempKeys[0], "zentral"), RD = ref.d.map(pD);
      if (sc !== ref) svg.append("path").attr("d", d3.line().x((v, i) => x(RD[i])).y(v => y(v))(ref.fill)).attr("fill", "none").attr("stroke", css("--past")).attr("stroke-width", 1.6).attr("stroke-dasharray", "5 4");
      svg.append("path").attr("d", d3.line().x(p => x(p.d)).y(p => y(p.f))(obs)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 2.5);
      svg.append("path").attr("d", d3.line().x((v, i) => x(D[i])).y(v => y(v))(sc.fill)).attr("fill", "none").attr("stroke", css("--alarm")).attr("stroke-width", 2.5);
      const li = sc.fill.length - 1;
      svg.append("text").attr("class", "lbl halo").attr("x", x(D[li]) + 4).attr("y", y(sc.fill[li]) + 4).text(`${f0(sc.fill[li])} %`);
      overlay(svg, m, W, Hh, (px, ev) => { const d = d3.timeDay.round(x.invert(px)); const i = D.findIndex(q => +q === +d); const o = obs.find(p => +p.d === +d);
        showTip(ev, `<b>${fDate(d)}</b>${o ? row("observed", f1(o.f) + " %") : ""}${i >= 0 ? row("scenario", f1(sc.fill[i]) + " %") + row("temperature", f1(sc.t[i]) + " °C") + (sc.unmet[i] > 0 ? row("gap", f0(sc.unmet[i]) + " GWh") : "") : ""}`); return x(d); });
    });
    mount("fig-sg2", (svg, W, Hh) => {
      const m = {l: 44, r: 12, t: 28, b: 28};
      const x = d3.scaleTime(d3.extent(D), [m.l, W - m.r]), y = d3.scaleLinear([0, 7000], [Hh - m.b, m.t]);
      axes(svg, x, y, W, Hh, m, {xf: tloc.format("%b"), yl: "GWh/day", xt: 6});
      const rows = D.map((d, i) => ({d, s: sc.supply[i], w: Math.max(0, sc.withdrawal[i]), u: sc.unmet[i], dem: sc.demand[i]}));
      const ar = (y0, y1, c) => svg.append("path").attr("d", d3.area().x(r => x(r.d)).y0(y0).y1(y1).curve(d3.curveStepAfter)(rows)).attr("fill", c);
      ar(y(0), r => y(r.s), css("--c-woff"));
      ar(r => y(r.s), r => y(r.s + r.w), css("--c-won"));
      ar(r => y(r.s + r.w), r => y(r.s + r.w + r.u), css("--alarm"));
      svg.append("path").attr("d", d3.line().x(r => x(r.d)).y(r => y(r.dem)).curve(d3.curveStepAfter)(rows)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 1.2);
      overlay(svg, m, W, Hh, (px, ev) => { const d = d3.timeDay.round(x.invert(px)); const r = rows.find(q => +q.d === +d); if (!r) return null;
        showTip(ev, `<b>${fDate(d)}</b>${row("demand", f0(r.dem))}${row("net imports", f0(r.s))}${row("storage", f0(r.w))}${row("gap", f0(r.u))}`); return x(d); });
    });
  };
  tSel.addEventListener("change", update); sSel.addEventListener("change", update); update();

  // named-case table
  const sc6 = ["pessimistisch", "zentral", "optimistisch", "lng_squeeze", "norway_outage", "demand_response"];
  $("sg-table").innerHTML = `<thead><tr><th>Weather</th>${sc6.map(s => `<th class="n">${SUP_SHORT[s]}</th>`).join("")}</tr></thead><tbody>` +
    tempKeys.map(t => `<tr><td>${esc(TEMP_EN[t])}</td>${sc6.map(s => { const g = get(t, s); if (!g) return "<td></td>"; const q = stat(g); return `<td class="n" style="${q.unmet > 0.05 ? "color:var(--alarm);font-weight:600" : ""}">${f0(q.apr)} %${q.unmet > 0.05 ? `<br>gap ${f1(q.unmet)} TWh` : ""}</td>`; }).join("")}</tr>`).join("") + `</tbody>`;

  // backtest
  const bt = MD.gas_backtest || [];
  if (bt.length) {
    $("sg-backtest").innerHTML = `<h3 style="margin-top:22px">Check against the past <small class="cap">· model run with observed temperatures from each start date, storage in %</small></h3>
     <div class="legend"><span><i class="ln" style="background:var(--ink)"></i>observed</span><span><i class="ln" style="background:var(--alarm)"></i>model, central</span><span><i class="ln" style="background:repeating-linear-gradient(90deg,var(--past) 0 4px,transparent 4px 7px)"></i>model, pessimistic</span></div>
     <div class="grid2"><div class="fig short" id="fig-bt1"><svg></svg></div><div class="fig short" id="fig-bt2"><svg></svg></div></div>
     <p class="cap">${esc(GS.backtest_note || "With imports held at their recent level the model underestimated storage by 4 to 6 points in both windows. The central case adds one calibrated supply uplift so that the mean end error is zero (±1.4 points). Expect a model error of about 2 to 3 points by April.")}</p>`;
    const bts = [...new Set(bt.map(r => r.backtest))].slice(-2);
    bts.forEach((b, k) => mount(`fig-bt${k + 1}`, (svg, W, Hh) => {
      const rows = bt.filter(r => r.backtest === b), zr_ = rows.filter(r => r.variant === "zentral_anchored"), pr = rows.filter(r => r.variant === "pessimistisch_anchored");
      const D = zr_.map(r => pD(r.date)), m = {l: 36, r: 12, t: 28, b: 28};
      const x = d3.scaleTime(d3.extent(D), [m.l, W - m.r]), y = d3.scaleLinear([d3.min(rows, r => Math.min(r.actual_fill_pct, r.sim_fill_pct)) - 3, d3.max(rows, r => Math.max(r.actual_fill_pct, r.sim_fill_pct)) + 3], [Hh - m.b, m.t]);
      const long = (D[D.length - 1] - D[0]) > 60 * 864e5;
      axes(svg, x, y, W, Hh, m, {xf: tloc.format(long ? "%b %y" : "%-d %b"), yl: `${tloc.format("%b %Y")(D[0])} start, %`, xt: 5, yt: 4});
      const ln = (arr, key, col, w, dash) => svg.append("path").attr("d", d3.line().x(r => x(pD(r.date))).y(r => y(r[key]))(arr)).attr("fill", "none").attr("stroke", col).attr("stroke-width", w).attr("stroke-dasharray", dash || null);
      ln(pr, "sim_fill_pct", css("--past"), 1.6, "5 4"); ln(zr_, "actual_fill_pct", css("--ink"), 2.2); ln(zr_, "sim_fill_pct", css("--alarm"), 2);
    }));
  }
};
}

{
// ---------------------------------------------------------------- assessment
window.renderAssess = (L, MD) => {
  const H = window.__helpers, {d3, f0, f1, $} = H;
  const gc = window.__gasCountsFrom(MD); if (!gc) return;
  const GS = MD.gas_summary, {cnt, nW} = gc;
  const fwAll = GS.fan_watch_thresholds_zentral || {}, fw = fwAll[gc.set] || fwAll.full_detrended || {};
  const th = (k, p) => fw[k] ? fw[k][p] : null;
  const z = GS.headline.zentral[gc.set];
  const rows = [["zentral", "central (calibrated)"], ["pessimistisch", "imports stay as in the last two weeks"], ["optimistisch", "+0.3 TWh/day more LNG from January"], ["lng_squeeze", "LNG halves from January"], ["norway_outage", "Norway −0.5 TWh/day for 3 weeks"], ["demand_response", "industry saves 10 %"]];
  const pct = k => `${f0(k / nW * 100)} %`;
  $("assess").innerHTML = `<p class="lede"><b>Germany has enough gas for a normal winter, but no buffer.</b> Storage would fall to about ${f0(z.fill_1apr_pct.median)} % by the end of March, below last year's low. If the late winter turns cold or a major supplier fails for weeks, gas runs short from February: about 20 to 30 TWh in winters like 2009/10 or 2012/13, roughly a week of German winter consumption. In the central case that happens in about one in six of the replayed weather years. That could only be balanced through very high prices, industrial production cuts or emergency measures. In power, the main risk is price spikes; shortfalls need severe frost, no wind and low imports at the same time.</p>
  <div class="grid2">
   <div><h3>How often it gets tight</h3><div class="scrollx"><table><thead><tr><th>Supply case</th><th class="n">any gap</th><th class="n">gap &gt; 1 TWh</th><th class="n">storage &lt; 10 %</th></tr></thead><tbody>${rows.map(([k, n]) => `<tr><td>${n}</td><td class="n">${pct(cnt(k, r => r.unmet_twh > 0.05))}</td><td class="n">${pct(cnt(k, r => r.unmet_twh > 1))}</td><td class="n">${pct(cnt(k, r => r.min_fill_pct < 10))}</td></tr>`).join("")}</tbody></table></div>
   <p class="cap">Share of ${nW} replayed weather years (${H.esc(gc.label)}) with a supply gap before any market response.${((GS.counts||{}).zentral||{}).since_1991_detrended ? ` Using only winters since 1991: ${GS.counts.zentral.since_1991_detrended.n_unmet_1twh} of ${GS.counts.zentral.since_1991_detrended.n_winters} with a gap over 1 TWh in the central case.` : ""} These shares show how sensitive the outcome is to weather and assumptions; they are not calibrated probabilities. The supply cases themselves have no probabilities attached.</p></div>
   <div><h3>What a gas shortage would mean in practice</h3><ul>
    <li>Prices rise first. Industry whose gas costs exceed its revenue cuts output on its own, as in 2022; this would close most of the gaps in the model.</li>
    <li>If that is not enough, the government declares the emergency level. The Federal Network Agency then allocates gas: industrial customers are curtailed; households, hospitals, district heating for households and system-relevant gas power plants keep their supply.</li>
    <li>Cold homes are not to be expected even in the worst case computed. On single days up to about a third of demand would be missing; curtailing industrial customers could cover that arithmetically, but it would hit industry hard.</li>
    <li>A blackout of the power grid is unlikely even in severe frost. If capacity is short, grid operators disconnect consumers in a targeted, time-limited way to keep the grid stable.</li>
   </ul></div>
  </div>
  <p class="callout calm"><b>The bigger risk may be next winter.</b> Even in the middle case Germany enters summer 2027 with storage near ${f0(z.fill_1apr_pct.median)} %, the fill-level obligations expire on 31 March 2027, and as long as the Strait of Hormuz stays closed refilling hardly pays. The planned 24 TWh state gas reserve is still a draft.</p>`;
  const lngNow = window.__lngNow;
  const watch = [
    `<b>Storage level</b> (GIE AGSI+, daily): the middle path is ${th("2027-01-01", "p50") != null ? f0(th("2027-01-01", "p50")) : "–"} % on 1 January, ${th("2027-01-15", "p50") != null ? f0(th("2027-01-15", "p50")) : "–"} % on 15 January and ${th("2027-02-01", "p50") != null ? f0(th("2027-02-01", "p50")) : "–"} % on 1 February. Warning sign: below ${th("2027-01-01", "p25") != null ? f0(th("2027-01-01", "p25")) : "–"} %, ${th("2027-01-15", "p25") != null ? f0(th("2027-01-15", "p25")) : "–"} % and ${th("2027-02-01", "p25") != null ? f0(th("2027-02-01", "p25")) : "–"} % on those dates (the 25th percentile of the weather years).`,
    `<b>LNG send-out</b> of German terminals, 7-day mean${lngNow ? ` (currently ${f1(lngNow)} TWh/day)` : ""}: below 0.35 TWh/day is a warning sign; above 0.65 TWh/day supports the optimistic case.`,
    `<b>Norwegian deliveries</b> to Germany (recently about 1.5 TWh/day): below 1.2 TWh/day for more than five days, for example through maintenance or an outage at Troll or Kollsnes.`,
    `<b>Gas price</b> (THE, recently about 80 €/MWh): above 120 €/MWh signals that the market expects scarcity; it is also the level at which industry saves noticeably.`,
    `<b>Weather from mid-January</b>: a forecast of five or more days below −5 °C daily mean while storage is below 25 %.`,
    `<b>Power</b>: wind lulls with residual load above 70 GW and imports above 12 GW show how thin the margin is; grid frequency (Energy-Charts) remains the direct indicator of grid stress.`,
  ];
  $("watch").innerHTML = watch.map(w => `<li>${w}</li>`).join("");
};
}

{
// ---------------------------------------------------------------- power scenarios
const SC_EN = {
  S1: "3 Dec 2026, 17:00, as observed (+4 °C)",
  S2: "Cold wind lull, −5 °C daily mean",
  S3: "Severe frost −10 °C (like Feb 2012) and no wind",
  S4: "as S3, but only 5 GW imports (neighbours short too)",
  S5: "as S3, plus gas shortage: gas plants curtailed",
  S6: "as S5, and only 5 GW imports",
};
const GROUPS = [
  {n: "Lignite", c: "--c-lignite", k: ["lignite"]},
  {n: "Hard coal, oil, other fossil", c: "--c-coal", k: ["hard_coal", "other_conventional"]},
  {n: "Natural gas", c: "--c-gas", k: ["gas"]},
  {n: "Biomass, hydro, storage, other", c: "--c-bio", k: ["biomass", "hydro", "pumped_storage", "battery", "other_renewable", "unreported_other"]},
  {n: "Wind (solar 0)", c: "--c-won", k: ["wind", "solar"]},
  {n: "Net imports", c: "--c-import", k: ["net_imports"]},
];
window.renderPowerScenarios = (L, MD) => {
  const H = window.__helpers, {d3, f0, f1, $, esc, css, mount, axes, legend, showTip, hideTip, row} = H;
  const PS = MD && MD.power_summary; if (!PS) return;
  const sc = PS.scenarios, ids = Object.keys(sc);
  const s2 = sc.S2, s3 = sc.S3, s4 = sc.S4, s5 = sc.S5;
  $("ss-intro").innerHTML = `<p>How tight does the power system get when a multi-day wind lull meets cold? For the evening peak (17:00 to 19:00) the model compares expected load with the output each plant type has demonstrably delivered in the last three winters, plus imports. In a wind lull at −5 °C a margin of about ${f0(s2.margin_market_gw)} GW remains. At −10 °C without wind, last seen in February 2012, the model still finds ${f1(s3.margin_market_gw)} GW before grid reserve. That assumes neighbours deliver 15.6 GW (the December lull peaked at 12.8 GW) and about 6 GW of unreported generation; read honestly, the margin is about zero, give or take 5 GW. It turns critical if all of Europe is short at once (imports limited to 5 GW: gap ${f1(-s4.margin_with_reserve_gw)} GW) or if gas plants had to be curtailed in a gas shortage (gap ${f1(-s5.margin_with_reserve_gw)} GW).</p>
  <p class="callout calm">A gap of a few GW does not mean the grid collapses. Grid operators would first call reserve plants, then switch off large consumers and, in the extreme, disconnect consumers regionally and for limited periods (rolling cuts), precisely to prevent a wide-area blackout. Grid frequency shows nothing unusual so far.</p>`;
  legend("ss-legend", GROUPS.map(g => ({n: g.n, c: `var(${g.c})`})).concat([{n: "grid reserve (callable)", c: `repeating-linear-gradient(45deg,var(--ink2) 0 2px,transparent 2px 5px)`}, {n: "expected peak load", c: css("--ink"), line: 1}]));
  const mx = d3.max(ids, i => Math.max(sc[i].available_market_gw + sc[i].netzreserve_callable_gw, sc[i].peak_load_p90_gw)) * 1.04;
  $("ss-bars").innerHTML = ids.map(i => {
    const s = sc[i], comp = s.components;
    const segs = GROUPS.map(g => ({g, v: g.k.reduce((a, k) => a + (comp[k] || 0), 0)}));
    const badge = s.margin_with_reserve_gw < 0 ? `<span class="badge b-bad">gap ${f1(-s.margin_with_reserve_gw)} GW</span>` : s.margin_market_gw < 3 ? `<span class="badge b-warn">tight: +${f1(s.margin_market_gw)} GW</span>` : `<span class="badge b-ok">margin +${f1(s.margin_market_gw)} GW</span>`;
    return `<div style="margin:14px 0"><div style="display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;justify-content:space-between"><b>${i} · ${esc(SC_EN[i] || s.label)}</b><span>${badge}</span></div>
      <div style="position:relative;height:26px;margin-top:6px;display:flex">${segs.map(sg => `<span title="${esc(sg.g.n)}: ${f1(sg.v)} GW" style="width:${sg.v / mx * 100}%;background:var(${sg.g.c});border-right:2px solid var(--bg)"></span>`).join("")}<span title="grid reserve: ${f1(s.netzreserve_callable_gw)} GW" style="width:${s.netzreserve_callable_gw / mx * 100}%;background:repeating-linear-gradient(45deg,var(--ink2) 0 2px,transparent 2px 5px);box-shadow:inset 0 0 0 1px var(--ink2)"></span>
      <span style="position:absolute;left:calc(${s.peak_load_gw / mx * 100}% - 2px);top:-5px;bottom:-5px;width:4px;background:var(--ink);box-shadow:0 0 0 2px var(--bg)"></span></div>
      <div class="cap" style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><span>available ${f1(s.available_market_gw)} GW + reserve ${f1(s.netzreserve_callable_gw)} GW</span><span>peak load ${f1(s.peak_load_gw)} GW (high: ${f1(s.peak_load_p90_gw)} GW)</span></div></div>`;
  }).join("");
  const pt = MD.power_peak_temp, pts = pt.filter(r => r.kind === "data_weekday"), ln = pt.filter(r => r.kind === "line_2026_27_level").sort((a, b) => a.temp_c - b.temp_c);
  legend("peak-legend", [{n: "2026/27", c: css("--alarm")}, {n: "2017/18–2025/26", c: css("--past")}, {n: "expected (2026/27 level)", c: css("--ink"), line: 1}, {n: "high load (90th pct.)", c: css("--ink"), line: 1, dash: 1}]);
  mount("fig-peak", (svg, W, Hh) => {
    const m = {l: 40, r: 12, t: 28, b: 28};
    const x = d3.scaleLinear([-13, 15], [m.l, W - m.r]), y = d3.scaleLinear([50, 85], [Hh - m.b, m.t]);
    axes(svg, x, y, W, Hh, m, {xf: v => `${v} °C`, yl: "GW", xt: 6});
    const isCur = r => String(r.winter).startsWith("2026");
    svg.selectAll(null).data(pts.slice().sort((a, b) => isCur(a) - isCur(b))).join("circle").attr("cx", r => x(r.temp_c)).attr("cy", r => y(r.peak_gw)).attr("r", r => isCur(r) ? 4 : 2.4)
      .attr("fill", r => isCur(r) ? css("--alarm") : css("--past")).attr("opacity", r => isCur(r) ? 1 : .55).attr("stroke", r => isCur(r) ? css("--card") : null)
      .on("pointermove", (ev, r) => showTip(ev, `<b>${esc(r.date)}</b>${row("peak load", f1(r.peak_gw) + " GW")}${row("daily mean", f1(r.temp_c) + " °C")}`)).on("pointerleave", hideTip);
    svg.append("path").attr("d", d3.line().x(r => x(r.temp_c)).y(r => y(r.p90_gw))(ln)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 1.5).attr("stroke-dasharray", "5 4");
    svg.append("path").attr("d", d3.line().x(r => x(r.temp_c)).y(r => y(r.fitted_gw))(ln)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 2.4);
    const e = ln[0]; svg.append("text").attr("class", "halo").attr("x", x(e.temp_c) + 4).attr("y", y(e.p90_gw) - 10).text(`${f1(e.fitted_gw)}–${f1(e.p90_gw)} GW at −12 °C`);
  });
  const rw = MD.power_resload_by_winter || [];
  const byW = d3.rollups(rw, v => d3.max(v, r => r.residual_load_daily_max_gw), r => r.winter).sort((a, b) => a[0].localeCompare(b[0]));
  const rmx = d3.max(byW, d => d[1]);
  $("resload").innerHTML = byW.map(([w, v]) => `<div class="row${w === "2026/27" ? " cur" : ""}"><span>${w}</span><div><div class="bar" style="width:${(v - 40) / (rmx - 40) * 100}%"></div></div><span class="val">${f1(v)}</span></div>`).join("") + `<p class="cap">Bars start at 40 GW. 2026/27 to date; other winters November to February. Hourly values (SMARD).</p>`;
  const ge = PS.gas_energy.find(g => g.scenario === "S1");
  const wsh = PS.winter_stress_hours.filter(r => r.winter === "2026/27");
  const hr65 = wsh.find(r => r.subset === "residual_load_gt_65GW"), hrimp = wsh.find(r => r.subset === "net_import_gt_10GW");
  $("ss-notes").innerHTML = `<h3 style="margin-top:20px">How power and gas are linked</h3><ul>
   <li>In a wind lull gas plants burn about ${f0(ge.gas_gwh_thermal_per_day)} GWh of gas per day, roughly ${f0(ge.share_of_daily_consumption_pct)} % of German gas consumption. Five such days cost ${f1(ge.five_day_twh)} TWh, about ${f1(ge.five_day_pct_of_storage)} % of today's storage.</li>
   <li>This winter already had ${hr65 ? hr65.hours : "–"} hours with residual load above 65 GW (previous three winters: 20, 2 and 12), at an average price of ${hr65 ? f0(hr65.price_mean_eur_mwh) : "–"} €/MWh. In ${hrimp ? hrimp.hours : "–"} hours Germany imported more than 10 GW.</li>
   <li>In a gas emergency, system-relevant gas plants (§13f EnWG) and heat for protected customers keep their supply; industrial gas is cut first. Scenarios S5 and S6 therefore show the unfavourable case where power plants are curtailed too. Reserve coal plants could also return (Montel estimates up to 7.8 GW of hard coal; the rule is still a draft).</li>
   <li>Uncertainty: about 6 GW of supply in the evening peaks does not appear in public data (industrial self-generation, batteries, small CHP); the model infers it from the gap between load and reported generation (±1.5 GW). Cross-check: for the wind lulls of 6 Nov and 12 Dec 2024 the model is 0.9 GW more optimistic than the Federal Network Agency.</li></ul>`;
};
}

{
// ---------------------------------------------------------------- method
window.renderMethod = (L, MD) => {
  const H = window.__helpers, {$, f0, f1, esc} = H;
  const gc = window.__gasCountsFrom(MD);
  const GS = MD && MD.gas_summary;
  const trend = GS && GS.climate_trend ? GS.climate_trend : null;
  $("method-body").innerHTML = `<div class="grid2">
   <div><h3>Gas model</h3><ul>
    <li><b>Demand:</b> daily consumption (Trading Hub Europe, households/commerce plus industry) explained by a weighted temperature of today and the previous two days, weekday, holidays and season; fitted on winters 2023/24 to 2026/27 (R² 0.97, typical error ±5 % per day).</li>
    <li><b>Supply:</b> pipeline imports, LNG and production at their level of the last two weeks; exports rise with cold. LNG does not jump up when gas runs short (extra cargoes take weeks); only the optimistic case sets terminals to full send-out from January. The central case adds one supply uplift calibrated so that the model reproduces the last two winters without bias.</li>
    <li><b>Storage:</b> covers the difference, limited by a deliverability curve that falls with fill level${GS && GS.withdrawal_curve_source ? ` (${esc(GS.withdrawal_curve_source)})` : " (cautious assumption: 5.5 TWh/day above 60 % fill, 1.0 TWh/day at 10 %, 0 at 2 %)"}. This assumption strongly affects how many weather years show a gap.</li>
    <li><b>Weather:</b> 16-day ECMWF ensemble median, then each historical winter replayed${gc ? ` (${esc(gc.label)})` : ""}${trend && trend.degc_per_decade != null ? `, older winters warmed by the observed trend of ${f1(trend.degc_per_decade)} °C per decade` : ""}.</li>
    <li><b>Supply gap</b> is demand that neither imports nor storage can meet, before price response, extra LNG purchases or emergency measures; it is therefore an upper bound. No wind term in demand, a single national balance (no regional or per-store constraints).</li>
   </ul></div>
   <div><h3>Power model</h3><ul>
    <li><b>Peak load:</b> weekday hourly peaks of winters 2017/18 to 2026/27 against daily mean temperature (−0.34 GW per kelvin, with a level per winter). Values below −8.5 °C are extrapolated.</li>
    <li><b>Available capacity:</b> what each plant type demonstrably delivered in evening hours of the last three winters (99th percentile), not installed capacity; wind in a lull 1.7 to 4 GW; batteries 5 GW; half of the domestic grid reserve callable at short notice.</li>
    <li><b>Unreported generation:</b> load exceeds reported generation plus imports by 6 to 7 GW (industrial self-generation, small CHP, batteries); the model counts the lower end as supply.</li>
    <li>A snapshot of the evening peak, not a multi-day simulation; grid congestion and regional effects are not modelled.</li>
   </ul>
   <h3>Data gaps</h3><ul>
    <li>Intraday prices are not freely available; load, wind and solar forecasts reach only to the next day.</li>
    <li>The last days' values are preliminary; consumption for the most recent days is often missing.</li>
    <li>There are no public deliverability curves for German storage sites.</li>
   </ul></div></div>`;
  $("sources").innerHTML = [
    ["Power generation, load, cross-border flows, installed capacity, grid frequency", "https://api.energy-charts.info", "Energy-Charts API (Fraunhofer ISE), CC BY 4.0"],
    ["Forecasts, generation, day-ahead price, commercial exchange", "https://www.smard.de/home/marktdaten", "SMARD (Bundesnetzagentur), CC BY 4.0"],
    ["Gas storage, daily", "https://agsi.gie.eu", "GIE AGSI+"],
    ["LNG send-out, inventory and capacity", "https://alsi.gie.eu", "GIE ALSI"],
    ["Daily gas consumption (SLP/RLM) and THE price index", "https://www.tradinghub.eu/de-de/Ver%C3%B6ffentlichungen/Transparenz/Aggregierte-Verbrauchsdaten", "Trading Hub Europe"],
    ["Gas flows at interconnection points and LNG terminals", "https://transparency.entsog.eu/", "ENTSOG Transparency Platform"],
    ["Gas supply situation and consumption reports", "https://www.bundesnetzagentur.de/DE/Gasversorgung/aktuelle_gasversorgung/start.html", "Bundesnetzagentur"],
    ["Daily station temperatures since 1950", "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/", "DWD Climate Data Center, Datenlizenz Deutschland 2.0"],
    ["Temperature forecast and ensemble", "https://open-meteo.com", "Open-Meteo (ECMWF IFS), CC BY 4.0"],
    ["Gas scenarios for comparison", "https://energien-speichern.de/ines-gas-szenarien-niedrige-speicherfuellstaende-gefaehrden-versorgungssicherheit-bei-extremer-kaelte/", "INES gas scenarios, November 2026"],
    ["Legal framework", "https://www.gesetze-im-internet.de/gasspf_llstv_2025/BJNR0820A0025.html", "Gas storage fill-level ordinance 2025"],
    ["Grid reserve 2026/27", "https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260522_Netzreserve.html", "Bundesnetzagentur, May 2026"],
    ["Winter outlook", "https://www.entsoe.eu/news/2026/11/13/entso-e-winter-outlook-2026-2027-europe-is-prepared-some-risks-remain-in-specific-areas/", "ENTSO-E Winter Outlook 2026/27"],
    ["LNG market", "https://www.iea.org/news/low-storage-buffers-in-europe-could-prolong-global-gas-market-tightness-well-into-2027", "IEA gas market report"],
  ].map(([what, url, name]) => `<li>${esc(what)}: <a href="${url}">${esc(name)}</a></li>`).join("");
};
}
