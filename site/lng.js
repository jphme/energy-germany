{
// LNG deliveries and spare capacity (GIE ALSI); research facts carry their date and source
const TERM = [
  {k: "Wilhelmshaven LNG Terminal 1", n: "Wilhelmshaven 1", c: "--c-woff"},
  {k: "Wilhelmshaven LNG Terminal 2", n: "Wilhelmshaven 2", c: "--c-won"},
  {k: "Brunsbuettel", n: "Brunsbüttel", c: "--c-solar"},
  {k: "Stade", n: "Stade", c: "--c-import"},
  {k: "Mukran", n: "Mukran", c: "--c-coal"},
];
window.renderLNG = (L, LNG) => {
  const H = window.__helpers; if (!LNG || !H) return;
  const {d3, f0, f1, $, esc, css, mount, axes, legend, showTip, hideTip, tloc, pD, fDate, fDM, overlay, row} = H;
  const S = LNG.summary, de = S.current.DE.last_7d, eu = S.current.EU.last_7d;
  const terms = S.german_terminals.filter(t => t.dtrs_latest && t.sendout_last7d_mean != null);
  const main = terms.filter(t => !/Mukran/.test(t.terminal)), muk = terms.find(t => /Mukran/.test(t.terminal));
  const mainCap = d3.sum(main, t => t.dtrs_latest), mainOut = d3.sum(main, t => t.sendout_last7d_mean);
  window.__lngNow = de.sendout_mean / 1000;
  const ramp = (S.ramp_evidence_14d && S.ramp_evidence_14d.DE && S.ramp_evidence_14d.DE.all_windows_incl_capacity_additions || [])[0];
  $("lng-h").textContent = "LNG: Germany's terminals are not the bottleneck, cargoes are";
  $("lng-body").innerHTML = `<p>German LNG terminals sent out ${f0(de.sendout_mean)} GWh per day in the week to ${fDM(pD(S.data_through))}, ${f0(de.utilisation_pct)} % of their declared capacity of ${f0(de.dtrs_mean)} GWh per day. That looks like a lot of headroom, but it is almost all in one place: the four North Sea and Elbe terminals ran at ${f0(mainOut / mainCap * 100)} % (${f0(mainOut)} of ${f0(mainCap)} GWh/day) and have no unbooked capacity left, while Mukran on Rügen (${f0(muk ? muk.dtrs_latest : 0)} GWh/day) sent out almost nothing. Germany's highest 7-day send-out so far was ${f0(S.record_7d_mean_sendout.DE.gwh_d)} GWh/day (${fDate(pD(S.record_7d_mean_sendout.DE.end))}), the record day ${f0(S.record_sendout_day.DE.gwh_d)} GWh. Across the EU, terminals ran at ${f0(eu.utilisation_pct)} % with ${f1(eu.spare_mean / 1000)} TWh/day spare; LNG landed in the Netherlands and Belgium reaches Germany by pipeline, so European cargoes matter as much as German terminals.</p>
  <div class="kpis">
   <div class="kpi"><div class="v">${f0(de.sendout_mean)} GWh/d</div><div class="k">German send-out, 7-day mean</div></div>
   <div class="kpi"><div class="v">${f0(mainOut / mainCap * 100)} %</div><div class="k">utilisation of the four mainland terminals</div></div>
   <div class="kpi"><div class="v">${f0(S.record_7d_mean_sendout.DE.gwh_d)} GWh/d</div><div class="k">highest German 7-day send-out ever</div></div>
   <div class="kpi"><div class="v">${f0(eu.utilisation_pct)} %</div><div class="k">EU terminal utilisation (${f1(eu.spare_mean / 1000)} TWh/day spare)</div></div>
   ${ramp ? `<div class="kpi"><div class="v">+${f0(ramp.increase_gwh_d)} GWh/d</div><div class="k">fastest German rise within 14 days (to ${fDM(pD(ramp.window_end))} ${pD(ramp.window_end).getFullYear()})</div></div>` : ""}
  </div>
  <div class="grid2">
   <div><h3>German LNG send-out and capacity <small class="cap">· GWh per day, 7-day mean</small></h3><div class="legend" id="lng-de-legend"></div><div class="fig" id="fig-lng-de"><svg></svg></div></div>
   <div><h3>Send-out by German terminal <small class="cap">· GWh per day, 7-day mean, since Oct 2025</small></h3><div class="legend" id="lng-t-legend"></div><div class="fig" id="fig-lng-t"><svg></svg></div></div>
  </div>
  <div class="grid2" style="margin-top:20px">
   <div><h3>EU LNG send-out and capacity <small class="cap">· TWh per day, 7-day mean</small></h3><div class="legend" id="lng-eu-legend"></div><div class="fig short" id="fig-lng-eu"><svg></svg></div></div>
   <div><h3>LNG per winter (October to March) <small class="cap">· send-out and use of capacity</small></h3><div class="scrollx"><table id="lng-table"></table></div><p class="cap">2026/27 to date. Utilisation = send-out ÷ declared total reference send-out (DTRS). German terminals started in December 2022.</p></div>
  </div>
  <h3 style="margin-top:20px">Short-term capacity and the market</h3>
  <ul>
   <li><b>Bookings:</b> GIE ALSI shows no unbooked primary capacity at Wilhelmshaven 1 and 2, Brunsbüttel and Stade; Deutsche Energy Terminal only auctions remaining Wilhelmshaven slots (as of 8 Dec 2026). Short-term auctions in 2025/26 were mixed: all Wilhelmshaven slots sold in July 2025 and all Brunsbüttel slots for January to May 2026, but none in the Wilhelmshaven auction of November 2025.</li>
   <li><b>Mukran</b> is the only German terminal with real headroom (unbooked ${f0(muk ? muk.unbooked_latest : 0)} GWh/day). Its best 7-day send-out was ${f0(muk ? muk.record_7d_mean_sendout : 0)} GWh/day; why it is nearly idle now is not visible in public data.</li>
   <li><b>Supply:</b> Qatar shipped about 2.1 Mt in October 2026, a third of its pre-war monthly average; Europe imported an estimated 10.1 Mt in November against 11.8 Mt a year earlier (Kpler via Reuters, 16 Nov 2026). The IEA (3 Nov 2026) warns that EU storage could fall below 10 % by end of March in a cold winter with Hormuz still disrupted, and that Asia competes for flexible cargoes.</li>
   <li><b>Price signal:</b> North Asian spot LNG cost about 31 $/MMBtu in mid-November against about 10 $/MMBtu before the war; TTF was about 84 €/MWh on 1 December. Europe has to outbid Asia for extra cargoes; a cargo from the US Gulf takes about two weeks to reach Northwest Europe.</li>
   <li><b>What this means for the scenarios:</b> German terminals could add perhaps 0.1 to 0.2 TWh/day at record rates, Mukran more if cargoes come. The optimistic case (+0.3 TWh/day from January) therefore needs more LNG across Europe, not just in Germany.</li>
  </ul>`;
  const ma = (arr, n = 7) => arr.map((v, i) => { const w = arr.slice(Math.max(0, i - n + 1), i + 1).filter(x => x != null); return w.length >= Math.min(n, 3) ? d3.mean(w) : null; });
  const daily = (key, scale = 1) => { const a = LNG[key]; if (!a) return null; return {D: a.d.map(pD), s: ma(a.sendout).map(v => v == null ? null : v / scale), c: a.dtrs.map(v => v == null ? null : v / scale)}; };
  const capLine = (svg, x, y, D, c) => svg.append("path").attr("d", d3.line().defined(v => v != null).x((v, i) => x(D[i])).y(v => y(v)).curve(d3.curveStepAfter)(c)).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 1.5).attr("stroke-dasharray", "5 4");
  legend("lng-de-legend", [{n: "send-out", c: css("--c-import"), line: 1}, {n: "declared capacity (DTRS)", c: css("--ink2"), line: 1, dash: 1}]);
  const dd = daily("daily_de");
  if (dd) mount("fig-lng-de", (svg, W, Hh) => {
    const m = {l: 44, r: 12, t: 28, b: 28};
    const x = d3.scaleTime(d3.extent(dd.D), [m.l, W - m.r]), y = d3.scaleLinear([0, d3.max(dd.c.filter(v => v != null)) * 1.1], [Hh - m.b, m.t]).nice();
    axes(svg, x, y, W, Hh, m, {xf: tloc.format("%b %y"), yl: "GWh/day", xt: 6});
    capLine(svg, x, y, dd.D, dd.c);
    svg.append("path").attr("d", d3.area().defined(v => v != null).x((v, i) => x(dd.D[i])).y0(y(0)).y1(v => y(v))(dd.s)).attr("fill", d3.interpolateRgb(css("--card"), css("--c-import"))(.35));
    svg.append("path").attr("d", d3.line().defined(v => v != null).x((v, i) => x(dd.D[i])).y(v => y(v))(dd.s)).attr("fill", "none").attr("stroke", css("--c-import")).attr("stroke-width", 2);
    overlay(svg, m, W, Hh, (px, ev) => { const t = x.invert(px); const i = Math.min(dd.D.length - 1, d3.bisectLeft(dd.D, t)); showTip(ev, `<b>${fDate(dd.D[i])}</b>${row("send-out (7-day)", dd.s[i] == null ? "–" : f0(dd.s[i]))}${row("capacity", dd.c[i] == null ? "–" : f0(dd.c[i]))}`); return x(dd.D[i]); });
  });
  const de2 = daily("daily_eu", 1000);
  legend("lng-eu-legend", [{n: "send-out", c: css("--c-woff"), line: 1}, {n: "declared capacity (DTRS)", c: css("--ink2"), line: 1, dash: 1}]);
  if (de2) mount("fig-lng-eu", (svg, W, Hh) => {
    const m = {l: 40, r: 12, t: 28, b: 28};
    const x = d3.scaleTime(d3.extent(de2.D), [m.l, W - m.r]), y = d3.scaleLinear([0, 9], [Hh - m.b, m.t]);
    axes(svg, x, y, W, Hh, m, {xf: tloc.format("%b %y"), yl: "TWh/day", xt: 6, yt: 4});
    capLine(svg, x, y, de2.D, de2.c);
    svg.append("path").attr("d", d3.line().defined(v => v != null).x((v, i) => x(de2.D[i])).y(v => y(v))(de2.s)).attr("fill", "none").attr("stroke", css("--c-woff")).attr("stroke-width", 2);
    overlay(svg, m, W, Hh, (px, ev) => { const t = x.invert(px); const i = Math.min(de2.D.length - 1, d3.bisectLeft(de2.D, t)); showTip(ev, `<b>${fDate(de2.D[i])}</b>${row("send-out (7-day)", de2.s[i] == null ? "–" : f1(de2.s[i]) + " TWh")}${row("capacity", de2.c[i] == null ? "–" : f1(de2.c[i]) + " TWh")}`); return x(de2.D[i]); });
  });
  const T = LNG.terminals;
  if (T) {
    const cols = Object.keys(T).filter(k => k !== "d");
    const keys = TERM.map(t => ({...t, col: cols.find(c => c.includes(t.k))})).filter(t => t.col);
    legend("lng-t-legend", keys.map(t => ({n: t.n, c: `var(${t.c})`})));
    const D = T.d.map(pD);
    mount("fig-lng-t", (svg, W, Hh) => {
      const m = {l: 44, r: 12, t: 28, b: 28};
      const rows = D.map((d, i) => { const o = {d}; keys.forEach(t => o[t.n] = 0); return o; });
      keys.forEach(t => { const sm = ma(T[t.col].map(v => v ?? 0)); rows.forEach((r, i) => r[t.n] = sm[i] || 0); });
      const st = d3.stack().keys(keys.map(t => t.n))(rows);
      const x = d3.scaleTime(d3.extent(D), [m.l, W - m.r]), y = d3.scaleLinear([0, Math.max(700, d3.max(st[st.length - 1], d => d[1]) * 1.1)], [Hh - m.b, m.t]).nice();
      axes(svg, x, y, W, Hh, m, {xf: tloc.format("%b %y"), yl: "GWh/day", xt: 6});
      st.forEach((s, i) => svg.append("path").attr("d", d3.area().x(d => x(d.data.d)).y0(d => y(d[0])).y1(d => y(d[1]))(s)).attr("fill", `var(${keys[i].c})`).attr("stroke", css("--card")).attr("stroke-width", .7));
      overlay(svg, m, W, Hh, (px, ev) => { const t = x.invert(px); const i = Math.min(D.length - 1, d3.bisectLeft(D, t)); const r = rows[i]; showTip(ev, `<b>${fDate(D[i])}</b>` + keys.slice().reverse().map(k => row(k.n, f0(r[k.n]))).join("")); return x(D[i]); });
    });
  }
  const ws = LNG.winters || [];
  const byW = d3.group(ws, r => r.winter);
  $("lng-table").innerHTML = `<thead><tr><th>Winter</th><th class="n">DE TWh</th><th class="n">DE use</th><th class="n">EU TWh</th><th class="n">EU use</th></tr></thead><tbody>` +
    [...byW.keys()].filter(w => /^[0-9]{4}\/[0-9]{2}$/.test(w)).sort().map(w => { const g = byW.get(w), d = g.find(r => r.region === "DE"), e = g.find(r => r.region === "EU");
      return `<tr${w === "2026/27" ? ' style="font-weight:600"' : ""}><td>${esc(w)}</td><td class="n">${d && d.sendout_twh ? f1(d.sendout_twh) : "–"}</td><td class="n">${d && d.utilisation_pct != null ? f0(d.utilisation_pct) + " %" : "–"}</td><td class="n">${e ? f0(e.sendout_twh) : "–"}</td><td class="n">${e && e.utilisation_pct != null ? f0(e.utilisation_pct) + " %" : "–"}</td></tr>`; }).join("") + `</tbody>`;
};
}
