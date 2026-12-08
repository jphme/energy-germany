{
// ---------------------------------------------------------------- helpers
const loc = d3.formatLocale({decimal: ".", thousands: ",", grouping: [3], currency: ["€", ""]});
const f0 = loc.format(",.0f"), f1 = loc.format(",.1f"), f2 = loc.format(",.2f"), fp = loc.format("+,.0f"), fp1 = loc.format("+,.1f");
const tloc = d3.timeFormatLocale({dateTime: "%a %-d %b %Y %X", date: "%d/%m/%Y", time: "%H:%M:%S", periods: ["AM", "PM"],
  days: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], shortDays: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
  months: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  shortMonths: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]});
const pT = d3.timeParse("%Y-%m-%dT%H:%M"), pD = d3.timeParse("%Y-%m-%d");
const fDay = tloc.format("%a %-d %b"), fDayH = tloc.format("%a %-d %b, %H:%M"), fDM = tloc.format("%-d %b"), fDate = tloc.format("%-d %b %Y");
const probe = document.createElement("span"); probe.style.display = "none"; document.body.appendChild(probe);
const css = n => { probe.style.color = `var(${n})`; return getComputedStyle(probe).color; };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const $ = id => document.getElementById(id);
const tip = $("tip");
const WGV = 247.5;
const FUELS = [
  {k: "bio", n: "Biomass, hydro, other", c: "--c-bio"},
  {k: "lignite", n: "Lignite", c: "--c-lignite"},
  {k: "coal", n: "Hard coal, oil", c: "--c-coal"},
  {k: "gas", n: "Natural gas", c: "--c-gas"},
  {k: "woff", n: "Wind offshore", c: "--c-woff"},
  {k: "won", n: "Wind onshore", c: "--c-won"},
  {k: "solar", n: "Solar", c: "--c-solar"},
  {k: "imp", n: "Net imports", c: "--c-import"},
];
const NEIGH = {netherlands: "Netherlands", france: "France", denmark: "Denmark", norway: "Norway", switzerland: "Switzerland", belgium: "Belgium", sweden: "Sweden", luxembourg: "Luxembourg", austria: "Austria", czech_republic: "Czechia", poland: "Poland"};

function showTip(ev, html) {
  tip.innerHTML = html; tip.style.display = "block";
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  let x = ev.clientX + window.scrollX + 14, y = ev.clientY + window.scrollY - th - 12;
  if (ev.clientX + tw + 24 > window.innerWidth) x = ev.clientX + window.scrollX - tw - 14;
  if (y < window.scrollY + 4) y = ev.clientY + window.scrollY + 16;
  tip.style.left = Math.max(4, x) + "px"; tip.style.top = y + "px";
}
const hideTip = () => { tip.style.display = "none"; };
document.addEventListener("scroll", hideTip, {passive: true});
const row = (a, b) => `<div class="r"><span>${a}</span><span>${b}</span></div>`;

const observers = [];
function mount(id, draw) {
  const box = $(id); if (!box) return;
  const svg = box.querySelector("svg");
  const run = () => {
    const W = box.clientWidth, H = box.clientHeight; if (W < 20) return; svg.innerHTML = "";
    try { draw(d3.select(svg), W, H, box); } catch (e) { console.error(`chart ${id}:`, e); }
  };
  const ro = new ResizeObserver(run); ro.observe(box); observers.push(ro);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", run);
  new MutationObserver(run).observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]});
}
function axes(g, x, y, W, H, m, o = {}) {
  const narrow = W < 520;
  g.append("g").attr("class", "gridl").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(o.yt || 5).tickSize(-(W - m.l - m.r)).tickFormat(""));
  g.append("g").attr("class", "axis xaxis").attr("transform", `translate(0,${H - m.b})`)
    .call(d3.axisBottom(x).ticks(o.xt ? (narrow ? Math.ceil(o.xt / 2) : o.xt) : (narrow ? 4 : 8)).tickFormat(o.xf || null).tickSizeOuter(0));
  g.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(o.yt || 5).tickFormat(o.yf || (v => f0(v))).tickSizeOuter(0)).call(a => a.select(".domain").remove());
  if (o.yl) g.append("text").attr("x", 0).attr("y", m.t - 14).text(o.yl);
}
function legend(id, items) {
  const el = $(id); if (!el) return;
  el.innerHTML = items.map(it => `<span><i class="${it.line ? "ln" : ""}" style="background:${it.dash ? "repeating-linear-gradient(90deg," + it.c + " 0 4px,transparent 4px 7px)" : it.c}"></i>${esc(it.n)}</span>`).join("");
}
function spark(svgEl, vals, color) {
  const W = 96, H = 44, v = vals.filter(d => d != null && !isNaN(d));
  if (!v.length) return;
  const x = d3.scaleLinear([0, vals.length - 1], [2, W - 4]), y = d3.scaleLinear(d3.extent(v), [H - 4, 4]);
  const s = d3.select(svgEl).attr("viewBox", `0 0 ${W} ${H}`);
  s.append("path").attr("d", d3.line().defined(d => d != null).x((d, i) => x(i)).y(d => y(d))(vals)).attr("fill", "none").attr("stroke", color).attr("stroke-width", 2);
  const li = vals.length - 1; s.append("circle").attr("cx", x(li)).attr("cy", y(vals[li])).attr("r", 3).attr("fill", color);
}
function overlay(svg, m, W, H, onMove) {
  const ov = svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", Math.max(0, W - m.l - m.r)).attr("height", Math.max(0, H - m.t - m.b)).attr("fill", "transparent");
  const cross = svg.append("line").attr("y1", m.t).attr("y2", H - m.b).attr("stroke", css("--ink2")).attr("opacity", 0);
  ov.on("pointermove", ev => { const px = d3.pointer(ev)[0]; const r = onMove(px, ev); if (r != null) cross.attr("x1", r).attr("x2", r).attr("opacity", .5); })
    .on("pointerleave", () => { cross.attr("opacity", 0); hideTip(); });
}
const doy = d => Math.floor((d - new Date(d.getFullYear(), 0, 0)) / 864e5);
window.__helpers = {d3, loc, f0, f1, f2, fp, fp1, tloc, pD, pT, fDay, fDM, fDate, css, esc, $, showTip, hideTip, mount, axes, legend, overlay, row, WGV};

Promise.all([fetch("data/lage.json").then(r => r.json()), fetch("data/model.json").then(r => r.ok ? r.json() : null).catch(() => null), fetch("data/lng.json").then(r => r.ok ? r.json() : null).catch(() => null)])
  .then(([L, MD, LNG]) => { window.__L = L; window.__M = MD; render(L, MD, LNG); })
  .catch(e => { $("lede").insertAdjacentHTML("afterend", `<p class="callout">Data could not be loaded: ${esc(e.message)}</p>`); });

function render(L, MD, LNG) {
  const pm = L.power_mix, T = pm.t.map(pT);
  const series = {
    bio: pm.biomass.map((v, i) => v + pm.hydro[i] + pm.pumped[i] + pm.other[i]),
    lignite: pm.lignite, coal: pm.hard_coal.map((v, i) => v + pm.oil[i]), gas: pm.gas,
    woff: pm.wind_off, won: pm.wind_on, solar: pm.solar, imp: pm.import,
  };
  const sd = L.storage_daily, sdates = sd.d.map(pD);
  const lastI = sd.d.length - 1, lastFill = sd.fill[lastI], lastTwh = sd.twh[lastI];
  const yAgoI = sd.d.findIndex(d => d === `${+sd.d[lastI].slice(0, 4) - 1}-${sd.d[lastI].slice(5)}`);
  const w7 = d3.mean(sd.net.slice(-7)) / -1000;
  const pdaily = L.price_daily;
  const sw = L.same_window, cur = sw[sw.length - 1], prev = sw[sw.length - 2];
  const tobs = L.temp.obs, clim = L.temp.clim;
  const climAt = d => { const k = clim.doy.indexOf(Math.min(doy(d), 365)); return {m: clim.mean[k], lo: clim.p10[k], hi: clim.p90[k]}; };
  const anom = tobs.d.map((d, i) => tobs.t[i] - climAt(pD(d)).m);
  const last7 = tobs.d.map((d, i) => i).slice(-7);
  const lwT = d3.mean(last7, i => tobs.t[i]), lwA = d3.mean(last7, i => anom[i]);
  const weekKeys = Object.keys(L.weeks), wkLast = L.weeks[weekKeys[1]], wkPrev = L.weeks[weekKeys[0]], wkThis = L.weeks[weekKeys[2]];
  const maxP = d3.max(L.price_qh.p);
  const gc = window.__gasCountsFrom ? window.__gasCountsFrom(MD) : null;

  $("meta").textContent = `Data as of ${fDate(pD(L.generated))} (storage: ${fDate(sdates[lastI])}). Sources: Energy-Charts (Fraunhofer ISE), SMARD and Bundesnetzagentur, GIE AGSI+/ALSI, Trading Hub Europe, ENTSOG, DWD, Open-Meteo. Model and analysis: own calculations.`;

  // ------------------------------------------------------------ hero: storage TWh by winter
  const dayIdx = (d, sy) => Math.round((d - new Date(sy, 9, 1)) / 864e5);
  let pastLines = [];
  if (L.storage_winters) {
    pastLines = Object.entries(L.storage_winters).filter(([w]) => w !== "2025/26" && w !== "2026/27").map(([w, a]) => ({label: w, pts: a.i.map((x, k) => ({x, y: a.twh[k]})).filter(p => p.y != null && p.x <= 212)}));
  } else {
    const es = L.storage_eurostat, md = es.month_day;
    const mdIdx = (mdStr, sy) => { const [mm, dd] = mdStr.split("-").map(Number); return dayIdx(new Date(mm >= 10 ? sy : sy + 1, mm - 1, dd), sy); };
    pastLines = Object.keys(es).filter(k => k !== "month_day" && !k.startsWith("2025") && !k.startsWith("2026")).map(k => {
      const sy = +k.slice(0, 4);
      return {label: `${k.slice(0, 4)}/${k.slice(5, 7)}`, pts: md.map((m, i) => ({x: mdIdx(m, sy), y: es[k][i]})).filter(p => p.y != null && p.x <= 212).sort((a, b) => a.x - b.x)};
    }).filter(l => l.pts.length > 3);
  }
  const dailyWinter = sy => sd.d.map((d, i) => ({d: sdates[i], y: sd.twh[i]})).filter(p => p.d >= new Date(sy, 9, 1) && p.d <= new Date(sy + 1, 3, 30)).map(p => ({x: dayIdx(p.d, sy), y: p.y}));
  const w25 = dailyWinter(2025), w26 = dailyWinter(2026);
  const fan = MD && MD.gas_fan ? MD.gas_fan : null;
  legend("hero-legend", [{n: "2026/27", c: css("--alarm"), line: 1}, {n: "2025/26", c: css("--ink2"), line: 1}, {n: `earlier winters${pastLines.length ? " (" + pastLines[0].label + "–" + pastLines[pastLines.length - 1].label + ")" : ""}`, c: css("--past2"), line: 1}]
    .concat(fan ? [{n: "model: middle 50 % of weather years", c: "color-mix(in srgb,var(--alarm) 35%,var(--card))"}, {n: "5–95 %", c: "color-mix(in srgb,var(--alarm) 15%,var(--card))"}] : []));
  $("hero-cap").textContent = `Red: this winter. Fan: model outlook to 30 April in the central supply case, if the weather of each replayed winter repeated itself. Grey: earlier winters${L.storage_winters ? " (GIE AGSI+, daily)" : " (Eurostat, monthly)"}.`;
  mount("fig-hero", (svg, W, H) => {
    const m = {l: 44, r: W < 520 ? 44 : 64, t: 28, b: 28};
    const x = d3.scaleLinear([0, 212], [m.l, W - m.r]), y = d3.scaleLinear([0, 270], [H - m.b, m.t]);
    const mt = [0, 31, 61, 92, 123, 151, 182, 212], ml = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May"];
    axes(svg, x, y, W, H, m, {yl: "TWh", yt: 6});
    svg.select(".xaxis").call(d3.axisBottom(x).tickValues(mt).tickFormat((v, i) => ml[i]).tickSizeOuter(0));
    svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(WGV)).attr("y2", y(WGV)).attr("stroke", css("--ink2"));
    svg.append("text").attr("x", W - m.r + 6).attr("y", y(WGV) + 4).text("100 %");
    svg.append("text").attr("x", W - m.r + 6).attr("y", y(WGV * .5) + 4).text("50 %");
    const line = d3.line().defined(p => p.y != null).x(p => x(p.x)).y(p => y(p.y));
    pastLines.forEach(l => svg.append("path").attr("d", line(l.pts)).attr("fill", "none").attr("stroke", css("--past2")).attr("stroke-width", 1.3));
    if (fan) {
      const fp_ = fan.map(r => ({x: dayIdx(pD(r.date), 2026), p5: r.p5 * WGV / 100, p25: r.p25 * WGV / 100, p50: r.p50 * WGV / 100, p75: r.p75 * WGV / 100, p95: r.p95 * WGV / 100})).filter(p => p.x <= 212);
      const a = css("--alarm"), cardC = css("--card");
      svg.append("path").attr("class", "fan-in").attr("d", d3.area().x(p => x(p.x)).y0(p => y(p.p5)).y1(p => y(p.p95))(fp_)).attr("fill", d3.interpolateRgb(cardC, a)(.15));
      svg.append("path").attr("class", "fan-in").attr("d", d3.area().x(p => x(p.x)).y0(p => y(p.p25)).y1(p => y(p.p75))(fp_)).attr("fill", d3.interpolateRgb(cardC, a)(.35));
      svg.append("path").attr("d", d3.line().x(p => x(p.x)).y(p => y(p.p50))(fp_)).attr("fill", "none").attr("stroke", a).attr("stroke-width", 1.5).attr("stroke-dasharray", "5 3");
      const e = fp_[fp_.length - 1];
      svg.append("text").attr("class", "halo lbl").attr("x", x(e.x) + 6).attr("y", y(e.p50) + 4).text(`${f0(e.p50 / WGV * 100)} %`);
    }
    svg.append("path").attr("d", line(w25)).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 2);
    svg.append("path").attr("d", line(w26)).attr("fill", "none").attr("stroke", css("--alarm")).attr("stroke-width", 3);
    const last = w26[w26.length - 1];
    svg.append("circle").attr("cx", x(last.x)).attr("cy", y(last.y)).attr("r", 5).attr("fill", css("--alarm")).attr("stroke", css("--card")).attr("stroke-width", 2);
    svg.append("text").attr("class", "lbl halo").attr("x", x(last.x) - 10).attr("y", y(last.y) - 12).attr("text-anchor", "end").text(`${f1(lastFill)} % · ${f0(last.y)} TWh`);
    const l25 = w25.find(p => p.x === last.x);
    if (l25) svg.append("text").attr("class", "halo").attr("x", x(l25.x) + 8).attr("y", y(l25.y) - 8).text(`a year ago ${f0(l25.y / WGV * 100)} %`);
    const xf = 123;
    svg.append("line").attr("x1", x(xf)).attr("x2", x(xf)).attr("y1", y(WGV * .3) - 8).attr("y2", y(WGV * .3) + 8).attr("stroke", css("--ink")).attr("stroke-width", 2);
    svg.append("text").attr("class", "halo").attr("x", x(xf) + 6).attr("y", y(WGV * .3) - 10).text("1 Feb target 30 %");
    overlay(svg, m, W, H, (px, ev) => {
      const xi = Math.round(x.invert(px)); const dt = new Date(2026, 9, 1 + xi); const rows = [];
      const a = w26.find(p => p.x === xi); if (a) rows.push(row("2026/27", `${f0(a.y)} TWh (${f1(a.y / WGV * 100)} %)`));
      if (fan) { const r = fan.find(r => dayIdx(pD(r.date), 2026) === xi); if (r) rows.push(row("model median", `${f1(r.p50)} %`), row("model 5–95 %", `${f0(r.p5)}–${f0(r.p95)} %`)); }
      const b = w25.find(p => p.x === xi); if (b) rows.push(row("2025/26", `${f0(b.y)} TWh`));
      showTip(ev, `<b>${tloc.format("%-d %B")(dt)}</b>` + rows.join("")); return x(xi);
    });
  });

  // ------------------------------------------------------------ strips (scenario first)
  const strips = [];
  if (gc) {
    strips.push({k: "Gas supply gap over 1 TWh, central case", v: `${gc.cnt("zentral", r => r.unmet_twh > 1)} of ${gc.nW}`, d: `replayed weather years (${gc.label}); before market response`, alarm: true});
    strips.push({k: "… if LNG deliveries halve from January", v: `${gc.cnt("lng_squeeze", r => r.unmet_twh > 1)} of ${gc.nW}`, d: "weather years with a gap over 1 TWh"});
    strips.push({k: "… if 0.3 TWh/day more LNG arrives from January", v: `${gc.cnt("optimistisch", r => r.unmet_twh > 1)} of ${gc.nW}`, d: "weather years with a gap over 1 TWh"});
    const z = MD.gas_summary.headline.zentral[gc.set];
    strips.push({k: "Storage on 1 April, central case", v: `${f0(z.fill_1apr_pct.median)} %`, d: `median; 10–90 % of weather years: ${f0(z.fill_1apr_pct.p10)}–${f0(z.fill_1apr_pct.p90)} %`});
  }
  if (MD && MD.power_summary) { const s3 = MD.power_summary.scenarios.S3; strips.push({k: "Power margin at −10 °C without wind", v: "≈ 0 ± 5 GW", d: `model ${fp1(s3.margin_market_gw)} GW before grid reserve, if neighbours deliver ~15 GW`}); }
  strips.push({k: "Gas storage today", v: `${f1(lastFill)} %`, d: `${f0(lastTwh)} TWh on ${fDM(sdates[lastI])} · a year ago <b>${yAgoI >= 0 ? f1(sd.fill[yAgoI]) : "–"} %</b>`, s: sd.fill.slice(-70), alarm: true});
  $("strips").innerHTML = strips.map(s => `<div class="strip${s.alarm ? " alarm" : ""}${s.s ? "" : " nos"}"><div class="k">${s.k}</div><div class="v">${s.v}</div><div class="d">${s.d}</div>${s.s ? '<svg aria-hidden="true"></svg>' : ""}</div>`).join("");
  [...$("strips").querySelectorAll(".strip")].forEach((el, i) => { const sv = el.querySelector("svg"); if (sv) spark(sv, strips[i].s, css("--alarm")); });

  // ------------------------------------------------------------ lede
  if (gc) {
    const z = MD.gas_summary.headline.zentral[gc.set];
    $("lede").textContent = `German gas storage is ${f1(lastFill)} % full, the lowest for early December on record (a year ago: ${yAgoI >= 0 ? f0(sd.fill[yAgoI]) : "–"} %), because the closure of the Strait of Hormuz made LNG scarce and refilling unprofitable. Our model replays the weather of ${gc.nW} past winters: in a normal winter storage ends near ${f0(z.fill_1apr_pct.median)} % on 1 April with no gap. In ${gc.cnt("zentral", r => r.unmet_twh > 1)} of ${gc.nW} weather years, cold days in February or March would leave more than 1 TWh of demand unmet before the market reacts. That would mean very high prices and curtailment of industry; households are protected. The outcome depends more on LNG than on the weather. In power, the risk is mainly price spikes (up to ${f0(maxP)} €/MWh on 3 December); real shortfalls need severe frost, no wind and scarce imports at the same time.`;
  }

  // ------------------------------------------------------------ power mix
  legend("mix-legend", FUELS.map(f => ({n: f.n, c: `var(${f.c})`})).concat([{n: "Load", c: css("--ink"), line: 1}, {n: "wind + solar < 10 GW", c: css("--ink2")}]));
  const dfRuns = L.dunkelflaute_runs.map(r => [pT(r[0]), pT(r[1])]);
  const longest = dfRuns.reduce((a, r) => (r[1] - r[0]) > (a ? a[1] - a[0] : 0) ? r : a, null);
  const peakI = d3.maxIndex(pm.load);
  $("power-p").textContent = `Last week wind and solar delivered ${f1(wkLast.wind_solar_mean_gw)} GW on average, against ${f1(wkPrev.wind_solar_mean_gw)} GW the week before. In ${wkLast.dunkelflaute_hours} of 168 hours they stayed below 10 GW${longest ? `; the longest spell in the window lasted ${f0((longest[1] - longest[0]) / 36e5)} hours from ${fDayH(longest[0])}` : ""}. Gas, lignite and hard coal produced ${f0((wkLast.gen_gwh.gas + wkLast.gen_gwh.lignite + wkLast.gen_gwh.hard_coal) / wkLast.gen_total_gwh * 100)} % of last week's generation; imports of up to ${f0(d3.max(series.imp))} GW covered the rest. The highest load in the window was ${f1(pm.load[peakI])} GW (${fDayH(T[peakI])}).`;
  const xDomain = [T[0], new Date(+T[T.length - 1] + 3600e3)];
  mount("fig-mix", (svg, W, H) => {
    const m = {l: 40, r: 12, t: 30, b: 28};
    const rows = T.map((t, i) => { const o = {t}; FUELS.forEach(f => o[f.k] = series[f.k][i] ?? 0); o.load = pm.load[i]; return o; });
    const st = d3.stack().keys(FUELS.map(f => f.k)).offset(d3.stackOffsetDiverging)(rows);
    const x = d3.scaleTime(xDomain, [m.l, W - m.r]);
    const y = d3.scaleLinear([Math.min(-15, d3.min(st, s => d3.min(s, d => d[0]))), Math.max(85, d3.max(rows, r => r.load))], [H - m.b, m.t]).nice();
    axes(svg, x, y, W, H, m, {xf: tloc.format("%-d %b"), xt: 8});
    svg.append("text").attr("x", 0).attr("y", 12).text("GW");
    st.forEach((s, i) => svg.append("path").attr("d", d3.area().x(d => x(d.data.t)).y0(d => y(d[0])).y1(d => y(d[1])).curve(d3.curveStepAfter)(s)).attr("fill", `var(${FUELS[i].c})`).attr("stroke", css("--card")).attr("stroke-width", .7));
    svg.append("path").attr("d", d3.line().x(r => x(r.t)).y(r => y(r.load)).curve(d3.curveStepAfter)(rows)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 1.6);
    svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", css("--ink2"));
    dfRuns.forEach(r => svg.append("rect").attr("x", x(r[0])).attr("width", Math.max(1, x(r[1]) - x(r[0]))).attr("y", m.t - 12).attr("height", 6).attr("rx", 2).attr("fill", css("--ink2")));
    overlay(svg, m, W, H, (px, ev) => {
      const t = x.invert(px); const i = Math.max(0, Math.min(rows.length - 1, d3.bisectLeft(T, t) - 1)); const r = rows[i];
      showTip(ev, `<b>${fDayH(r.t)}</b>${row("Load", f1(r.load) + " GW")}` + FUELS.slice().reverse().map(f => row(f.n, f1(r[f.k]) + " GW")).join("")); return x(r.t);
    });
  });
  mount("fig-price", (svg, W, H) => {
    const m = {l: 40, r: 12, t: 16, b: 28};
    const pq = L.price_qh, PT = pq.t.map(pT);
    const x = d3.scaleTime(xDomain, [m.l, W - m.r]);
    const pts = PT.map((t, i) => ({t, p: pq.p[i]})).filter(d => d.t >= xDomain[0] && d.t <= xDomain[1]);
    const y = d3.scaleLinear([0, 1000], [H - m.b, m.t]);
    dfRuns.forEach(r => svg.append("rect").attr("x", x(r[0])).attr("width", Math.max(1, x(r[1]) - x(r[0]))).attr("y", m.t).attr("height", H - m.t - m.b).attr("fill", css("--grid")));
    axes(svg, x, y, W, H, m, {xf: tloc.format("%-d %b"), xt: 8, yt: 4});
    svg.append("path").attr("d", d3.line().x(d => x(d.t)).y(d => y(d.p)).curve(d3.curveStepAfter)(pts)).attr("fill", "none").attr("stroke", css("--alarm")).attr("stroke-width", 1.5);
    const mx = pts.reduce((a, b) => b.p > a.p ? b : a);
    svg.append("circle").attr("cx", x(mx.t)).attr("cy", y(mx.p)).attr("r", 4).attr("fill", css("--alarm"));
    svg.append("text").attr("class", "lbl halo").attr("x", x(mx.t) + 8).attr("y", y(mx.p) + 4).text(`${f0(mx.p)} €/MWh, ${fDayH(mx.t)}`);
    overlay(svg, m, W, H, (px, ev) => { const t = x.invert(px); const i = Math.max(0, d3.bisectLeft(PT, t) - 1); showTip(ev, `<b>${fDayH(PT[i])}</b>${row("Day-ahead", f1(pq.p[i]) + " €/MWh")}`); return x(PT[i]); });
  });
  const grp = w => ({bio: w.gen_gwh.biomass + w.gen_gwh.hydro + w.gen_gwh.pumped + w.gen_gwh.other, lignite: w.gen_gwh.lignite, coal: w.gen_gwh.hard_coal + w.gen_gwh.oil, gas: w.gen_gwh.gas, woff: w.gen_gwh.wind_off, won: w.gen_gwh.wind_on, solar: w.gen_gwh.solar});
  const wlab = ["Week before last (23–29 Nov)", "Last week (30 Nov–6 Dec)", "This week (from 7 Dec)"];
  $("week-table").innerHTML = `<thead><tr><th>Share of generation</th>${wlab.map(k => `<th class="n">${k}</th>`).join("")}</tr></thead><tbody>` +
    FUELS.slice(0, 7).map(f => `<tr><td><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(${f.c});margin-right:6px"></i>${f.n}</td>${weekKeys.map(k => `<td class="n">${f0(grp(L.weeks[k])[f.k] / L.weeks[k].gen_total_gwh * 100)} %</td>`).join("")}</tr>`).join("") +
    `<tr><td>Net imports, GWh</td>${weekKeys.map(k => `<td class="n">${f0(L.weeks[k].net_import_gwh)}</td>`).join("")}</tr>` +
    `<tr><td>Peak load, GW</td>${weekKeys.map(k => `<td class="n">${f1(L.weeks[k].peak_load_gw)}</td>`).join("")}</tr>` +
    `<tr><td>Highest residual load, GW</td>${weekKeys.map(k => `<td class="n">${f1(L.weeks[k].max_residual_gw)}</td>`).join("")}</tr>` +
    `<tr><td>Hours wind + solar &lt; 10 GW</td>${weekKeys.map(k => `<td class="n">${L.weeks[k].dunkelflaute_hours} of ${f0(L.weeks[k].hours)}</td>`).join("")}</tr></tbody>`;

  // ------------------------------------------------------------ heatmaps
  const HM = [{k: "lignite", n: "Lignite", c: "--c-lignite", inst: L.installed_mw.fossil_brown_coal_lignite}, {k: "hard_coal", n: "Hard coal", c: "--c-coal", inst: L.installed_mw.fossil_hard_coal}, {k: "gas", n: "Natural gas", c: "--c-gas", inst: L.installed_mw.fossil_gas}];
  $("heatmaps").innerHTML = HM.map(h => `<div><h3>${h.n} <small class="cap">· max ${f1(L.fossil_util[h.k].max_gw)} GW, installed ${f1(h.inst / 1000)} GW</small></h3><div class="fig short" id="hm-${h.k}"><svg></svg></div></div>`).join("");
  HM.forEach(h => mount(`hm-${h.k}`, (svg, W, H) => {
    const u = L.fossil_util[h.k], days = u.days, m = {l: 28, r: 6, t: 6, b: 24};
    const x = d3.scaleBand(days, [m.l, W - m.r]).padding(0.06), y = d3.scaleBand(d3.range(24), [m.t, H - m.b]).padding(0.06);
    const col = d3.scaleLinear([0, u.max_gw], [css("--card"), css(h.c)]).clamp(true);
    svg.selectAll("rect").data(u.cells).join("rect").attr("x", c => x(c[0])).attr("y", c => y(c[1])).attr("width", x.bandwidth()).attr("height", y.bandwidth()).attr("fill", c => col(c[2]))
      .on("pointermove", (ev, c) => showTip(ev, `<b>${fDay(pD(c[0]))}, ${c[1]}–${c[1] + 1} h</b>${row(h.n, f1(c[2]) + " GW")}`)).on("pointerleave", hideTip);
    [0, 6, 12, 18].forEach(hh => svg.append("text").attr("x", m.l - 4).attr("y", y(hh) + y.bandwidth()).attr("text-anchor", "end").text(hh));
    days.filter((d, i) => i % (W < 400 ? 5 : 3) === 0).forEach(d => svg.append("text").attr("x", x(d) + x.bandwidth() / 2).attr("y", H - 6).attr("text-anchor", "middle").text(fDM(pD(d))));
  }));
  const SWM = [{k: "gas", n: "Power from natural gas"}, {k: "lignite", n: "Lignite"}, {k: "hard_coal", n: "Hard coal"}, {k: "wind_on", n: "Wind onshore"}, {k: "load", n: "Load"}, {k: "net_import", n: "Net imports (+) / exports (−)"}];
  $("same-window").innerHTML = SWM.map(s => {
    const mx = d3.max(sw.map(r => Math.abs(r[s.k])));
    return `<div><h3>${s.n}</h3><div class="rows">${sw.map(r => `<div class="row${r.winter === cur.winter ? " cur" : ""}"><span>${r.winter}</span><div><div class="bar" style="width:${Math.abs(r[s.k]) / mx * 100}%;${r[s.k] < 0 ? "opacity:.55" : ""}"></div></div><span class="val">${f0(r[s.k])}</span></div>`).join("")}</div></div>`;
  }).join("");

  // ------------------------------------------------------------ prices
  const pmn = L.price_monthly, winters = [...new Set(pmn.map(r => r.winter))];
  const mp = mo => (pmn.find(r => r.month === mo) || {}).price_mean_eur_mwh;
  $("prices-p").textContent = `In November 2026 day-ahead power averaged ${f0(mp("2026-11"))} €/MWh, more than in any November of the last five winters, the 2022 crisis included (${f0(mp("2022-11"))} €/MWh). December so far averages ${f0(mp("2026-12"))} €/MWh (December 2022: ${f0(mp("2022-12"))}). The main driver is gas: gas plants set the price in most hours, and wholesale gas costs around 80 €/MWh instead of about 30 before the Iran war. Germany imports more power than in years, because power from abroad is cheaper than from domestic gas plants in low-wind hours.`;
  const mOrder = ["10", "11", "12", "01", "02", "03"], mNames = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar"];
  const winStyle = w => w === cur.winter ? {c: css("--alarm"), w: 3} : w === "2022/23" ? {c: css("--c-woff"), w: 2} : w === "2021/22" ? {c: css("--c-solar"), w: 2} : {c: css("--past"), w: 1.4};
  legend("pm-legend", [{n: cur.winter, c: css("--alarm"), line: 1}, {n: "2022/23 (energy crisis)", c: css("--c-woff"), line: 1}, {n: "2021/22", c: css("--c-solar"), line: 1}, {n: "other winters", c: css("--past"), line: 1}]);
  mount("fig-pmonth", (svg, W, H) => {
    const m = {l: 40, r: 64, t: 28, b: 28};
    const x = d3.scalePoint(mOrder, [m.l, W - m.r]), y = d3.scaleLinear([0, 400], [H - m.b, m.t]);
    axes(svg, x, y, W, H, m, {yl: "€/MWh"});
    svg.select(".xaxis").call(d3.axisBottom(x).tickFormat((v, i) => mNames[i]).tickSizeOuter(0));
    winters.slice().sort((a, b) => (a === cur.winter) - (b === cur.winter)).forEach(w => {
      const st = winStyle(w), pts = pmn.filter(r => r.winter === w).map(r => ({m: r.month.slice(5), v: r.price_mean_eur_mwh}));
      svg.append("path").attr("d", d3.line().x(p => x(p.m)).y(p => y(p.v))(pts)).attr("fill", "none").attr("stroke", st.c).attr("stroke-width", st.w);
      svg.selectAll(null).data(pts).join("circle").attr("cx", p => x(p.m)).attr("cy", p => y(p.v)).attr("r", 4).attr("fill", st.c).attr("stroke", css("--card")).attr("stroke-width", 2)
        .on("pointermove", (ev, p) => showTip(ev, `<b>${w}, ${mNames[mOrder.indexOf(p.m)]}</b>${row("mean", f0(p.v) + " €/MWh")}`)).on("pointerleave", hideTip);
      const e = pts[pts.length - 1];
      if (w === cur.winter || w === "2022/23" || w === "2021/22") svg.append("text").attr("class", `halo${w === cur.winter ? " lbl" : ""}`).attr("x", x(e.m) + 8).attr("y", y(e.v) + (w === "2021/22" ? -6 : 4)).text(w);
    });
  });
  const cbl = Object.entries(L.cb_lastweek_gw).sort((a, b) => b[1] - a[1]); const cbmx = d3.max(cbl, d => Math.abs(d[1]));
  $("cb-bars").innerHTML = cbl.map(([k, v]) => `<div class="div"><span>${NEIGH[k] || esc(k)}</span><div class="neg">${v < 0 ? `<span style="width:${-v / cbmx * 100}%"></span>` : ""}</div><div class="pos">${v > 0 ? `<span style="width:${v / cbmx * 100}%"></span>` : ""}</div><span class="v">${fp1(v)}</span></div>`).join("");
  const ch = L.cb_hist, chm = d3.max(ch, r => Math.abs(r.phys_net_import_gwh));
  $("cb-hist").innerHTML = ch.map(r => `<div class="row${r.winter === cur.winter ? " cur" : ""}"><span>${r.winter}</span><div><div class="bar" style="width:${Math.abs(r.phys_net_import_gwh) / chm * 100}%;${r.phys_net_import_gwh < 0 ? "opacity:.5" : ""}"></div></div><span class="val">${fp(r.phys_net_import_gwh)}</span></div>`).join("") + `<p class="cap">Negative: Germany was a net exporter.</p>`;

  // ------------------------------------------------------------ forecasts
  const fc = L.forecast, FT = fc.t.map(pT);
  $("fc-p").textContent = "Transmission system operators publish forecasts only up to the next day. In the last two weeks the day-ahead load forecast ran on average about 3.6 GW below actual load (probably partly a definition issue). Temperatures for the next two weeks are expected slightly above normal on average, with a wide ensemble spread from mid-December.";
  const fline = (id, a, f, col) => mount(id, (svg, W, H) => {
    const m = {l: 40, r: 12, t: 28, b: 28};
    const x = d3.scaleTime(d3.extent(FT), [m.l, W - m.r]);
    const y = d3.scaleLinear([0, d3.max(fc[a].concat(fc[f]).filter(v => v != null)) * 1.08], [H - m.b, m.t]).nice();
    axes(svg, x, y, W, H, m, {xf: tloc.format("%-d %b"), yl: "GW", xt: 6});
    const ln = k => d3.line().defined(v => v != null).x((v, i) => x(FT[i])).y(v => y(v))(fc[k]);
    svg.append("path").attr("d", ln(f)).attr("fill", "none").attr("stroke", col).attr("stroke-width", 2.4);
    svg.append("path").attr("d", ln(a)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 1.3);
    overlay(svg, m, W, H, (px, ev) => { const t = x.invert(px); const i = Math.max(0, d3.bisectLeft(FT, t) - 1); showTip(ev, `<b>${fDayH(FT[i])}</b>${row("actual", fc[a][i] == null ? "–" : f1(fc[a][i]) + " GW")}${row("forecast", fc[f][i] == null ? "–" : f1(fc[f][i]) + " GW")}`); return x(FT[i]); });
  });
  fline("fig-fload", "actual_load_mw", "forecast_load_mw", css("--c-woff"));
  fline("fig-fws", "actual_wind_pv_mw", "forecast_wind_pv_mw", css("--c-solar"));
  const tf = L.temp.fc;
  legend("tfc-legend", [{n: "normal (mean)", c: css("--ink2"), line: 1}, {n: "normal range (10th–90th pct.)", c: css("--ink2"), line: 1, dash: 1}, {n: "ensemble 10th–90th pct.", c: "color-mix(in srgb,var(--c-woff) 30%,var(--card))"}, {n: "ensemble median", c: css("--c-woff"), line: 1}, {n: "observed", c: css("--alarm"), line: 1}]);
  mount("fig-tfc", (svg, W, H) => {
    const m = {l: 40, r: 12, t: 28, b: 28};
    const start = d3.timeDay.offset(pD(tf.d[0]), -18), end = pD(tf.d[tf.d.length - 1]);
    const days = d3.timeDay.range(start, d3.timeDay.offset(end, 1));
    const x = d3.scaleTime([start, end], [m.l, W - m.r]), y = d3.scaleLinear([-8, 14], [H - m.b, m.t]);
    axes(svg, x, y, W, H, m, {xf: tloc.format("%-d %b"), yl: "°C", xt: 8});
    const fpts = tf.d.map((d, i) => ({d: pD(d), lo: tf.p10[i], md: tf.p50[i], hi: tf.p90[i]})).filter(p => p.md != null);
    svg.append("path").attr("d", d3.area().x(p => x(p.d)).y0(p => y(p.lo)).y1(p => y(p.hi))(fpts)).attr("fill", d3.interpolateRgb(css("--card"), css("--c-woff"))(.3));
    const cl = k => d3.line().x(d => x(d)).y(d => y(climAt(d)[k]))(days);
    svg.append("path").attr("d", cl("m")).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 1.5);
    ["lo", "hi"].forEach(k => svg.append("path").attr("d", cl(k)).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 1).attr("stroke-dasharray", "4 3"));
    svg.append("path").attr("d", d3.line().x(p => x(p.d)).y(p => y(p.md))(fpts)).attr("fill", "none").attr("stroke", css("--c-woff")).attr("stroke-width", 2.5);
    const opts = tobs.d.map((d, i) => ({d: pD(d), t: tobs.t[i]})).filter(p => p.d >= start);
    svg.append("path").attr("d", d3.line().x(p => x(p.d)).y(p => y(p.t))(opts)).attr("fill", "none").attr("stroke", css("--alarm")).attr("stroke-width", 2.5);
    overlay(svg, m, W, H, (px, ev) => { const d = d3.timeDay.round(x.invert(px)); const o = opts.find(p => +p.d === +d), f = fpts.find(p => +p.d === +d), c = climAt(d);
      showTip(ev, `<b>${fDay(d)}</b>${o ? row("observed", f1(o.t) + " °C") : ""}${f ? row("ensemble median", f1(f.md) + " °C") + row("10–90 %", `${f1(f.lo)} to ${f1(f.hi)} °C`) : ""}${row("normal", f1(c.m) + " °C")}`); return x(d); });
  });

  // ------------------------------------------------------------ gas now
  const gf = L.gas_flows, GD = gf.d.map(pD);
  const gkeys = [{k: "norway", n: "Norway", c: "--c-woff"}, {k: "nl", n: "Netherlands", c: "--c-won"}, {k: "be", n: "Belgium", c: "--c-solar"}, {k: "lng", n: "LNG terminals", c: "--c-import"}, {k: "other", n: "Other", c: "--c-coal"}];
  legend("gf-legend", gkeys.map(g => ({n: g.n, c: `var(${g.c})`})).concat([{n: "Exports (negative)", c: "var(--c-lignite)"}]));
  const l7 = k => d3.mean(d3.range(gf.d.length - 8, gf.d.length - 1), i => gf[k][i]);
  const sumImp = gkeys.reduce((s, g) => s + l7(g.k), 0);
  $("gas-p").textContent = `Germany currently receives gas from Norway (${f2(l7("norway") / 1000)} TWh/day), via the Netherlands and Belgium (${f2((l7("nl") + l7("be")) / 1000)} TWh/day) and through the LNG terminals on the North Sea and Baltic coasts (${f2(l7("lng") / 1000)} TWh/day). That is about ${f1(sumImp / 1000)} TWh per day, of which some ${f1(l7("export") / 1000)} TWh flow on to neighbouring countries. On cold days consumption is 4 to 4.5 TWh; storage covers the difference, currently ${f1(w7)} TWh per day. Russian pipeline gas has not flowed since 2022.`;
  const gpL = L.gas_price, gpi = gpL.p.length - 1;
  $("gas-kpis").innerHTML = [
    {k: "Storage on 1 Nov 2026", v: "61.0 %", bad: 1}, {k: "Storage on 1 Nov 2025", v: "75.1 %"}, {k: "Storage on 1 Nov 2024", v: "98.2 %"},
    {k: "Withdrawal, 7-day mean", v: `${f1(w7)} TWh/day`}, {k: `THE gas price ${fDM(pD(gpL.d[gpi]))}`, v: `${f0(gpL.p[gpi])} €/MWh`, bad: 1}, {k: "THE mean 2025", v: "37 €/MWh"},
  ].map(k => `<div class="kpi${k.bad ? " bad" : ""}"><div class="v">${k.v}</div><div class="k">${k.k}</div></div>`).join("");
  mount("fig-gflows", (svg, W, H) => {
    const m = {l: 44, r: 12, t: 28, b: 28};
    const rows = GD.map((d, i) => { const o = {d}; gkeys.forEach(g => o[g.k] = gf[g.k][i] ?? 0); o.exp = -(gf.export[i] ?? 0); return o; });
    const st = d3.stack().keys(gkeys.map(g => g.k))(rows);
    const x = d3.scaleTime(d3.extent(GD), [m.l, W - m.r]), y = d3.scaleLinear([-1500, 5500], [H - m.b, m.t]);
    axes(svg, x, y, W, H, m, {xf: tloc.format("%b %y"), yl: "GWh/day", xt: 7});
    st.forEach((s, i) => svg.append("path").attr("d", d3.area().x(d => x(d.data.d)).y0(d => y(d[0])).y1(d => y(d[1]))(s)).attr("fill", `var(${gkeys[i].c})`));
    svg.append("path").attr("d", d3.area().x(r => x(r.d)).y0(y(0)).y1(r => y(r.exp))(rows)).attr("fill", "var(--c-lignite)");
    svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", css("--card")).attr("stroke-width", 1.5);
    overlay(svg, m, W, H, (px, ev) => { const d = d3.timeDay.round(x.invert(px)); const i = GD.findIndex(g => +g === +d); if (i < 0) return null; const r = rows[i];
      showTip(ev, `<b>${fDate(d)}</b>` + gkeys.map(g => row(g.n, f0(r[g.k]))).join("") + row("Exports", f0(-r.exp))); return x(d); });
  });
  const cw = cur.winter, pw = prev.winter;
  const gcData = L.gas_cons.filter(r => r.total_gwh != null && r.t_mean_degc != null && r.date !== "2026-12-04" && (r.status !== "preliminary" || r.winter === cw));
  const gcCol = w => w === cw ? css("--alarm") : w === pw ? css("--c-woff") : css("--past2");
  legend("gc-legend", [{n: cw, c: css("--alarm")}, {n: pw, c: css("--c-woff")}, {n: "earlier winters", c: css("--past2")}].concat(MD && MD.gas_summary && MD.gas_summary.fit_curve ? [{n: "model (weekday, current level)", c: css("--ink"), line: 1}] : []));
  mount("fig-gcons", (svg, W, H) => {
    const m = {l: 44, r: 12, t: 28, b: 28};
    const x = d3.scaleLinear([-12, 18], [m.l, W - m.r]), y = d3.scaleLinear([1000, 6500], [H - m.b, m.t]);
    axes(svg, x, y, W, H, m, {xf: v => `${v} °C`, yl: "GWh/day", xt: 6});
    const ord = w => w === cw ? 2 : w === pw ? 1 : 0;
    const pts = gcData.slice().sort((a, b) => ord(a.winter) - ord(b.winter));
    svg.selectAll(null).data(pts).join("circle").attr("cx", r => x(r.t_mean_degc)).attr("cy", r => y(r.total_gwh)).attr("r", r => ord(r.winter) === 2 ? 4.5 : ord(r.winter) === 1 ? 3.2 : 2.6)
      .attr("fill", r => gcCol(r.winter)).attr("stroke", css("--card")).attr("stroke-width", r => ord(r.winter) ? 1.2 : 0.4)
      .on("pointermove", (ev, r) => showTip(ev, `<b>${fDate(pD(r.date))}</b>${row("consumption", f0(r.total_gwh) + " GWh")}${row("temperature", f1(r.t_mean_degc) + " °C")}`)).on("pointerleave", hideTip);
    if (MD && MD.gas_summary && MD.gas_summary.fit_curve) svg.append("path").attr("d", d3.line().x(p => x(p.t)).y(p => y(p.gwh))(MD.gas_summary.fit_curve)).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 2.2);
  });
  mount("fig-gprice", (svg, W, H) => {
    const m = {l: 40, r: 12, t: 16, b: 28};
    const D = gpL.d.map(pD);
    const x = d3.scaleTime(d3.extent(D), [m.l, W - m.r]), y = d3.scaleLinear([0, 320], [H - m.b, m.t]);
    axes(svg, x, y, W, H, m, {xf: tloc.format("%Y"), yt: 4, xt: 6});
    svg.append("path").attr("d", d3.line().defined(v => v != null).x((v, i) => x(D[i])).y(v => y(v))(gpL.p)).attr("fill", "none").attr("stroke", css("--c-gas")).attr("stroke-width", 1.5);
    svg.append("text").attr("class", "lbl halo").attr("x", x(D[gpi]) - 4).attr("y", y(gpL.p[gpi]) - 10).attr("text-anchor", "end").text(`${f0(gpL.p[gpi])} €/MWh`);
    svg.append("text").attr("class", "halo").attr("x", x(pD("2022-08-26")) + 6).attr("y", y(300)).text("311 in Aug 2022");
    overlay(svg, m, W, H, (px, ev) => { const t = x.invert(px); const i = Math.min(D.length - 1, d3.bisectLeft(D, t)); showTip(ev, `<b>${fDate(D[i])}</b>${row("THE", f1(gpL.p[i]) + " €/MWh")}`); return x(D[i]); });
  });
  const decStart = L.storage_dec1 || [];
  if (decStart.length) {
    const nmx = d3.max(decStart, r => r.twh);
    $("st-nov").innerHTML = decStart.map(r => `<div class="row${r.winter === cw ? " cur" : ""}"><span>${r.winter}</span><div><div class="bar" style="width:${r.twh / nmx * 100}%"></div></div><span class="val">${f0(r.twh)}</span></div>`).join("") + `<p class="cap">Gas in storage on 1 December (GIE AGSI+).</p>`;
  }

  // ------------------------------------------------------------ temperature
  const tws = L.temp.winters.filter(r => !r.is_partial);
  const cwT = L.temp.winters.find(r => r.is_partial);
  $("temp-p").textContent = cwT ? `From 1 October to ${fDM(pD(cwT.period_end_observed))}, ${f0(cwT.hdd_base15_total_degcday)} heating degree days accumulated. The first week of December averaged ${f1(lwT)} °C, ${f1(Math.abs(lwA))} K ${lwA < 0 ? "below" : "above"} normal. What matters for gas storage is whether January to March turn cold, which cannot be forecast today.` : "";
  legend("temp-legend", [{n: "normal (mean)", c: css("--ink2"), line: 1}, {n: "normal range (10th–90th pct.)", c: css("--ink2"), line: 1, dash: 1}, {n: cw, c: css("--alarm"), line: 1}, {n: pw, c: css("--c-woff"), line: 1}]);
  mount("fig-temp", (svg, W, H) => {
    const m = {l: 36, r: 12, t: 28, b: 28};
    const x = d3.scaleLinear([0, 182], [m.l, W - m.r]), y = d3.scaleLinear([-12, 20], [H - m.b, m.t]);
    const mt = [0, 31, 61, 92, 123, 151, 182], ml = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr"];
    axes(svg, x, y, W, H, m, {yl: "°C"});
    svg.select(".xaxis").call(d3.axisBottom(x).tickValues(mt).tickFormat((v, i) => ml[i]).tickSizeOuter(0));
    const climD = d3.range(0, 183).map(i => ({i, ...climAt(new Date(2025, 9, 1 + i))}));
    svg.append("path").attr("d", d3.line().x(p => x(p.i)).y(p => y(p.m))(climD)).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 1.5);
    ["lo", "hi"].forEach(k => svg.append("path").attr("d", d3.line().x(p => x(p.i)).y(p => y(p[k]))(climD)).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-dasharray", "4 3"));
    const wser = sy => tobs.d.map((d, i) => ({i: Math.round((pD(d) - new Date(sy, 9, 1)) / 864e5), t: tobs.t[i]})).filter(p => p.i >= 0 && p.i <= 182);
    svg.append("path").attr("d", d3.line().x(p => x(p.i)).y(p => y(p.t))(wser(2025))).attr("fill", "none").attr("stroke", css("--c-woff")).attr("stroke-width", 1.3).attr("opacity", .85);
    svg.append("path").attr("d", d3.line().x(p => x(p.i)).y(p => y(p.t))(wser(2026))).attr("fill", "none").attr("stroke", css("--alarm")).attr("stroke-width", 2.4);
    overlay(svg, m, W, H, (px, ev) => { const i = Math.round(x.invert(px)); const a = wser(2026).find(p => p.i === i), b = wser(2025).find(p => p.i === i), c = climD[i]; if (!c) return null;
      showTip(ev, `<b>${tloc.format("%-d %B")(new Date(2026, 9, 1 + i))}</b>${a ? row(cw, f1(a.t) + " °C") : ""}${b ? row(pw, f1(b.t) + " °C") : ""}${row("normal", f1(c.m) + " °C")}`); return x(i); });
  });
  $("hdd-sub").textContent = "· sum of max(0; 15 °C − daily mean)";
  const hddCase = new Set(["2009/10", "2010/11", "2012/13"]);
  mount("fig-hdd", (svg, W, H) => {
    const m = {l: 48, r: 12, t: 28, b: 28};
    const ws = tws.map(r => r.winter);
    const x = d3.scaleBand(ws, [m.l, W - m.r]).padding(0.15), y = d3.scaleLinear([0, d3.max(tws, r => r.hdd_base15_total_degcday) * 1.08], [H - m.b, m.t]);
    svg.append("g").attr("class", "gridl").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)).tickFormat(""));
    svg.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(v => f0(v))).call(a => a.select(".domain").remove());
    const step = Math.max(1, Math.ceil(ws.length / (W < 520 ? 5 : 10)));
    svg.append("g").attr("class", "axis xaxis").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickValues(ws.filter((w, i) => i % step === 0)).tickFormat(w => w.slice(0, 4)).tickSizeOuter(0));
    svg.append("text").attr("x", 0).attr("y", m.t - 14).text("°C·days");
    svg.selectAll(null).data(tws).join("rect").attr("x", r => x(r.winter)).attr("width", x.bandwidth()).attr("y", r => y(r.hdd_base15_total_degcday)).attr("height", r => y(0) - y(r.hdd_base15_total_degcday))
      .attr("fill", r => hddCase.has(r.winter) ? css("--c-woff") : css("--past"))
      .on("pointermove", (ev, r) => showTip(ev, `<b>Winter ${esc(r.winter)}</b>${row("heating degree days", f0(r.hdd_base15_total_degcday))}${row("mean Oct–Mar", f1(r.mean_t_degc) + " °C")}${row("coldest 14 days", f1(r.coldest_14d_mean_degc) + " °C")}`)).on("pointerleave", hideTip);
    const cold = tws.slice().sort((a, b) => b.hdd_base15_total_degcday - a.hdd_base15_total_degcday)[0];
    if (cold) svg.append("text").attr("class", "halo").attr("x", x(cold.winter) + x.bandwidth() / 2).attr("y", y(cold.hdd_base15_total_degcday) - 6).attr("text-anchor", "middle").text(cold.winter);
  });
  const firstW = tws[0], lastWt = tws[tws.length - 1];
  $("hdd-cap").textContent = `Each bar is one winter (${firstW ? firstW.winter : ""} to ${lastWt ? lastWt.winter : ""}); taller means colder. Blue: reference cold winters named in the scenarios. Winters have become warmer; the model shifts older winters to today's climate before replaying them.`;

  window.renderLNG?.(L, LNG);
  window.renderGasScenarios?.(L, MD);
  window.renderAssess?.(L, MD);
  window.renderPowerScenarios?.(L, MD);
  window.renderMethod?.(L, MD);
}
}
