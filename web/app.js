/* Germany Winter Energy Monitor: renders web/data/dashboard.json with D3.
   Texts come from i18n/en.json; German from data/i18n_de.json (written daily by scripts/translate_de.py).
   Missing German strings fall back to English. */
(async function () {
  const $ = id => document.getElementById(id);
  const [EN, DE, D] = await Promise.all([
    fetch("i18n/en.json").then(r => r.json()),
    fetch("data/i18n_de.json").then(r => (r.ok ? r.json() : {ui: {}, dyn: {}})).catch(() => ({ui: {}, dyn: {}})),
    fetch("data/dashboard.json").then(r => r.json()),
  ]);

  const qp = new URLSearchParams(location.search).get("lang");
  let lang = qp || localStorage.getItem("lang") || ((navigator.language || "").toLowerCase().startsWith("de") ? "de" : "en");
  if (!["en", "de"].includes(lang)) lang = "en";

  const t = (k, v = {}) => {
    let s = (lang === "de" && DE.ui && DE.ui[k]) || EN[k] || k;
    return s.replace(/\{(\w+)\}/g, (_, x) => (v[x] ?? `{${x}}`));
  };
  const tr = s => (lang === "de" && DE.dyn && DE.dyn[s]) || s;  // model-generated English text
  const loc = () => (lang === "de" ? "de-DE" : "en-GB");
  const nf = (x, nd = 0) => (x == null || isNaN(x) ? "–" : new Intl.NumberFormat(loc(), {minimumFractionDigits: nd, maximumFractionDigits: nd}).format(x));
  const sg = (x, nd = 1) => (x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "±") + nf(Math.abs(x), nd));
  const dt = (s, o = {day: "numeric", month: "short"}) => new Date(s + (s.length === 10 ? "T12:00:00" : "")).toLocaleDateString(loc(), o);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

  // ---------- shared chart helpers
  const tip = $("tip");
  function showTip(ev, html) {
    tip.innerHTML = html; tip.style.display = "block";
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.pageX + 14, y = ev.pageY - h - 10;
    if (x + w > window.scrollX + document.documentElement.clientWidth - 8) x = ev.pageX - w - 14;
    if (y < window.scrollY + 4) y = ev.pageY + 16;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  const hideTip = () => (tip.style.display = "none");
  const row = (k, v, color) => `<div class="r"><span>${color ? `<i style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${color};margin-right:5px"></i>` : ""}${k}</span><span>${v}</span></div>`;
  function frame(id, height, m) {
    const el = $(id); el.innerHTML = "";
    const W = el.clientWidth || 600, H = height;
    const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("height", H);
    return {svg, W, H, iw: W - m.l - m.r, ih: H - m.t - m.b, g: svg.append("g").attr("transform", `translate(${m.l},${m.t})`)};
  }
  const legend = (id, items) => ($(id).innerHTML = items.map(([c, l, kind]) => `<span><i class="${kind || ""}" style="${kind === "dash" ? "" : `background:${c}`}"></i>${l}</span>`).join(""));
  const narrow = () => document.documentElement.clientWidth < 640;
  // write a label into <text>, wrapping onto extra lines (14 px apart) when wider than maxW; returns the line count
  function wrapLabel(sel, str, maxW) {
    const words = String(str).split(/\s+/); let line = [], n = 0;
    let ts = sel.text(null).append("tspan").attr("x", sel.attr("x")).attr("dy", 0);
    words.forEach(w => {
      line.push(w); ts.text(line.join(" "));
      if (ts.node().getComputedTextLength() > maxW && line.length > 1) {
        line.pop(); ts.text(line.join(" ")); line = [w]; n++;
        ts = sel.append("tspan").attr("x", sel.attr("x")).attr("dy", 14).text(w);
      }
    });
    return n + 1;
  }

  // ---------- header, verdict, KPIs
  function renderTop() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-t]").forEach(e => (e.textContent = t(e.dataset.t)));
    document.title = t("title");
    $("lang").textContent = lang === "de" ? "English" : "Deutsch";
    $("full").textContent = t("full_report");
    $("updated").textContent = t("updated", {date: dt(D.kpi.storage_fill_pct.date, {day: "numeric", month: "long", year: "numeric"}), built: D.generated_utc.replace("T", " ").slice(0, 16)});

    const h = D.headline, V = D.verdict;
    const k = Math.max(1, Math.round(h.of / Math.max(1, h.n1)));
    const warn = V.level === "warning";
    $("verdict").className = "verdict" + (warn ? " warning" : "");
    $("verdict").innerHTML = `<span class="badge">${t(warn ? "verdict_warning" : "verdict_watch")}</span>
      <div><p class="big">${esc(t("headline", {n: h.n1, of: h.of, k}))}</p>
      <p class="small">${esc(t("headline_sub", {n91: h.n1_91, of91: h.of_91, apr: nf(D.named.normal ? D.named.normal.apr : h.apr_median)}))}
      ${warn ? `<br><b>${t("verdict_warning_text")}</b> ${V.breached.map(x => esc(tr(x))).join("; ")}` : " " + esc(t("verdict_watch_text"))}</p></div>`;

    const M = D.kpi, nc = V.next_checkpoint || {};
    const st = M.storage_fill_pct, wd = M.net_withdrawal_7d_mean_gwh_d, ln = M.lng_sendout_gwh_d, no = M.norway_flow_gwh_d, gp = M.the_gas_price_eur_mwh, pp = M.dayahead_price_7d, tp = M.temperature || {}, to = M.temperature_outlook || {};
    const below = nc.current_pct != null && nc.warning_below_pct != null && nc.current_pct < nc.warning_below_pct;
    const tiles = [
      [t("kpi_storage"), `${nf(st.value, 1)}<small>%</small>`, t("kpi_storage_d", {d: sg(st.d_week_ago)}), below],
      [t("kpi_withdrawal"), nf(wd.value), t("kpi_withdrawal_d")],
      [t("kpi_lng"), `${nf(ln.value)}<small>${t("unit_gwh_d")}</small>`, t("kpi_lng_d", {cap: nf(D.lng.current.dtrs_mean)}), ln.value < 350],
      [t("kpi_norway"), nf(no.value), t("kpi_norway_d", {date: dt(no.date)}), no.value < 1200],
      [t("kpi_gasprice"), nf(gp.value, 1), t("kpi_gasprice_d", {d: sg(gp.d_week_ago)}), gp.value > 120],
      [t("kpi_power"), nf(pp.mean_eur_mwh), t("kpi_power_d", {max: nf(pp.max_eur_mwh)})],
      [t("kpi_temp"), `${nf(tp.t_mean_c, 1)}<small>°C</small>`, t("kpi_temp_d", {a: sg(tp.anomaly_c), date: dt(tp.date), o: nf(to.mean_c, 1)})],
      [t("kpi_check"), `${nf(nc.central_pct, 0)}<small>%</small>`, t("kpi_check_d", {date: dt(nc.date), c: nf(nc.central_pct), w: nf(nc.warning_below_pct)})],
    ];
    $("kpis").innerHTML = tiles.map(([k, v, d, a]) => `<div class="kpi${a ? " alarm" : ""}"><div class="k">${esc(k)}</div><div class="v">${v}</div><div class="d">${esc(d)}</div></div>`).join("");
    const iss = $("issues");
    iss.hidden = !(D.data_issues || []).length;
    iss.textContent = iss.hidden ? "" : t("data_issue", {list: D.data_issues.join(", ")});
  }

  // ---------- storage chart (TWh by day since 1 Oct)
  function renderStorage() {
    const S = D.storage, nar = narrow();
    const m = {t: 10, r: nar ? 12 : 64, b: 28, l: 44};
    const f = frame("f-storage", nar ? 330 : 420, m);
    const x = d3.scaleLinear().domain([0, 212]).range([0, f.iw]);
    const allV = Object.values(S.winters).flat().map(d => d[1]).concat(S.fan.map(d => d[5]));
    const y = d3.scaleLinear().domain([0, Math.max(260, d3.max(allV))]).nice().range([f.ih, 0]);
    const y0 = new Date(+S.current.slice(0, 4), 9, 1);
    const dOf = i => new Date(y0.getFullYear(), 9, 1 + i);
    const monthStarts = d3.range(0, 7).map(k => (new Date(y0.getFullYear(), 9 + k, 1) - y0) / 864e5);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(6).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(monthStarts.map(Math.round)).tickFormat(i => dOf(i).toLocaleDateString(loc(), {month: "short"})));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(6).tickFormat(v => nf(v)));
    f.g.append("text").attr("x", -m.l + 2).attr("y", -2).text("TWh").style("font-size", "12px");
    const line = d3.line().x(d => x(d[0])).y(d => y(d[1])).defined(d => d[1] != null);
    const past = Object.keys(S.winters).filter(w => w !== S.current);
    past.forEach((w, k) => {
      const recent = k >= past.length - 2;
      f.g.append("path").datum(S.winters[w]).attr("d", line).style("fill", "none").style("stroke", recent ? "var(--past)" : "var(--past2)").style("stroke-width", recent ? 1.6 : 1.1);
      if (recent && !nar) {
        const last = S.winters[w][S.winters[w].length - 1];
        f.g.append("text").attr("x", x(last[0]) + 5).attr("y", y(last[1]) + 4).text(w).attr("class", "halo");
      }
    });
    const fan = S.fan;
    f.g.append("path").datum(fan).attr("d", d3.area().x(d => x(d[0])).y0(d => y(d[1])).y1(d => y(d[5]))).style("fill", "var(--alarm)").style("opacity", 0.13);
    f.g.append("path").datum(fan).attr("d", d3.area().x(d => x(d[0])).y0(d => y(d[2])).y1(d => y(d[4]))).style("fill", "var(--alarm)").style("opacity", 0.26);
    f.g.append("path").datum(fan.map(d => [d[0], d[3]])).attr("d", line).style("fill", "none").style("stroke", "var(--alarm)").style("stroke-width", 1.6).style("stroke-dasharray", "5 4");
    const cur = S.winters[S.current];
    f.g.append("path").datum(cur).attr("d", line).style("fill", "none").style("stroke", "var(--alarm)").style("stroke-width", 3).style("stroke-linecap", "round");
    const lc = cur[cur.length - 1];
    f.g.append("circle").attr("cx", x(lc[0])).attr("cy", y(lc[1])).attr("r", 4.5).style("fill", "var(--alarm)").style("stroke", "var(--card)").style("stroke-width", 2);
    f.g.append("text").attr("x", x(lc[0]) + 8).attr("y", y(lc[1]) - 8).attr("class", "lbl halo").text(`${nf(lc[1])} TWh`);
    S.checkpoints.forEach(c => {
      if (c.i > 212) return;
      f.g.append("path").attr("d", d3.symbol(d3.symbolDiamond, 46)()).attr("transform", `translate(${x(c.i)},${y(c.warn_twh)})`).style("fill", "var(--card)").style("stroke", "var(--alarm)").style("stroke-width", 1.6);
    });
    legend("lg-storage", [["var(--alarm)", t("storage_this"), "ln"], ["var(--alarm)", t("storage_median"), "dash"], ["rgb(232 37 26/.32)", t("storage_fan50")], ["rgb(232 37 26/.14)", t("storage_fan90")], ["var(--past)", t("storage_past"), "ln"]]);
    // hover
    const byI = w => new Map(S.winters[w].map(d => [d[0], d[1]]));
    const maps = Object.fromEntries(Object.keys(S.winters).map(w => [w, byI(w)]));
    const fanM = new Map(fan.map(d => [d[0], d]));
    const cross = f.g.append("line").attr("y1", 0).attr("y2", f.ih).style("stroke", "var(--ink2)").style("stroke-dasharray", "2 3").style("display", "none");
    f.g.append("rect").attr("width", f.iw).attr("height", f.ih).style("fill", "transparent")
      .on("mousemove", ev => {
        const i = Math.max(0, Math.min(212, Math.round(x.invert(d3.pointer(ev)[0]))));
        cross.attr("x1", x(i)).attr("x2", x(i)).style("display", null);
        const fd = fanM.get(i), cv = maps[S.current].get(i);
        let h = `<b>${dOf(i).toLocaleDateString(loc(), {day: "numeric", month: "long"})}</b>`;
        if (cv != null) h += row(t("storage_this"), `${nf(cv)} TWh`, "var(--alarm)");
        if (fd) h += row(t("storage_median"), `${nf(fd[3])} TWh`) + row(t("storage_fan90"), `${nf(fd[1])}–${nf(fd[5])}`);
        past.slice(-4).reverse().forEach(w => { const v = maps[w].get(i); if (v != null) h += row(w, `${nf(v)} TWh`); });
        showTip(ev, h);
      })
      .on("mouseleave", () => { cross.style("display", "none"); hideTip(); });
  }

  // ---------- weather-year replay (gap per past winter)
  function renderReplay() {
    const R = D.replay, nar = narrow();
    const m = {t: 22, r: 8, b: 30, l: 40};
    let hgt = nar ? 300 : 380;
    if (!nar) {  // fill the panel down to the height of the column next to it
      const fig = $("f-replay"), panel = fig.parentElement, side = panel.nextElementSibling;
      fig.innerHTML = "";
      const head = fig.getBoundingClientRect().top - panel.getBoundingClientRect().top;
      hgt = Math.max(hgt, Math.floor(side.getBoundingClientRect().height - head - 18));
    }
    const f = frame("f-replay", hgt, m);
    const x = d3.scaleBand().domain(R.map(d => d.w)).range([0, f.iw]).padding(0.18);
    const y = d3.scaleLinear().domain([0, Math.max(10, d3.max(R, d => d.unmet))]).nice().range([f.ih, 0]);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(v => nf(v)));
    f.g.append("text").attr("x", -m.l + 2).attr("y", -10).text("TWh").style("font-size", "12px");
    const decades = R.filter(d => /^(19[5-9]0|20[0-2]0)\//.test(d.w));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(decades.map(d => d.w)).tickFormat(w => w.slice(0, 4)));
    f.g.selectAll("rect.b").data(R).join("rect").attr("class", "b")
      .attr("x", d => x(d.w)).attr("width", x.bandwidth())
      .attr("y", d => (d.unmet > 0.05 ? y(d.unmet) : f.ih - 2)).attr("height", d => (d.unmet > 0.05 ? f.ih - y(d.unmet) : 2))
      .attr("rx", Math.min(2, x.bandwidth() / 2))
      .style("fill", d => (d.unmet > 1 ? "var(--alarm)" : d.unmet > 0.05 ? "rgb(232 37 26/.45)" : "var(--past2)"));
    const top = [...R].sort((a, b) => b.unmet - a.unmet).slice(0, nar ? 2 : 4);
    top.forEach(d => f.g.append("text").attr("x", x(d.w) + x.bandwidth() / 2).attr("y", y(d.unmet) - 6).attr("text-anchor", "middle").attr("class", "lbl halo").text(d.w));
    f.g.selectAll("rect.hit").data(R).join("rect").attr("class", "hit").attr("x", d => x(d.w) - x.step() * x.paddingInner() / 2).attr("width", x.step()).attr("y", 0).attr("height", f.ih).style("fill", "transparent")
      .on("mousemove", (ev, d) => showTip(ev, d.unmet > 0.05 ? t("replay_tip", {w: d.w, u: nf(d.unmet, 1), a: nf(d.apr)}) : `${t("replay_tip", {w: d.w, u: "0", a: nf(d.apr)})}`))
      .on("mouseleave", hideTip);
  }

  // ---------- scenario bars
  function renderScen() {
    const S = [...D.scenarios].sort((a, b) => a.n1 - b.n1);
    const m = {t: 4, r: 64, b: 4, l: 0};
    const f = frame("f-scen", S.length * 54 + 8, m);
    const x = d3.scaleLinear().domain([0, S[0].of]).range([0, f.iw]);
    let yy = 0;
    S.forEach(s => {
      const z = s.case === "zentral";
      const tx = f.g.append("text").attr("x", 0).attr("y", yy + 13).attr("class", z ? "lbl" : "");
      const lines = wrapLabel(tx, t("case_" + s.case), f.W - 8);
      const yb = yy + 19 + (lines - 1) * 14;
      f.g.append("rect").attr("x", 0).attr("y", yb).attr("width", f.iw).attr("height", 12).attr("rx", 3).style("fill", "var(--grid)");
      f.g.append("rect").attr("x", 0).attr("y", yb).attr("width", Math.max(2, x(s.n1))).attr("height", 12).attr("rx", 3).style("fill", z ? "var(--alarm)" : "var(--past)");
      f.g.append("text").attr("x", f.iw + 8).attr("y", yb + 11).text(t("scen_of", {n: s.n1, of: s.of})).attr("class", z ? "lbl" : "").style("font-variant-numeric", "tabular-nums");
      yy = yb + 21;
    });
    f.svg.attr("viewBox", `0 0 ${f.W} ${yy + 8}`).attr("height", yy + 8);
  }

  function renderNamed() {
    const order = ["mild", "normal", "cold_2010_11", "very_cold_2012_13", "cold_2009_10", "coldsnap_stress", "extreme_coldest"];
    $("named").innerHTML = order.filter(k => D.named[k]).map(k => {
      const v = D.named[k], gap = v.unmet > 0.05;
      return `<div><span>${esc(t("named_" + k))}</span><span class="n ${gap ? "gap" : ""}">${gap ? esc(t("named_gap", {u: nf(v.unmet, 0)})) : esc(t("replay_none"))}</span><span class="n">${esc(t("named_apr", {a: nf(v.apr)}))}</span></div>`;
    }).join("");
  }

  // ---------- LNG
  function renderLNG() {
    const L = D.lng, nar = narrow();
    $("lng-cap").textContent = t("lng_cap", {u: nf(L.current.utilisation_pct)});
    const data = L.d.map((d, i) => ({d: new Date(d + "T12:00:00"), s: L.sendout[i], c: L.dtrs[i]})).filter(d => d.s != null);
    const m = {t: 10, r: 10, b: 26, l: 46};
    const f = frame("f-lng", nar ? 240 : 280, m);
    const x = d3.scaleTime().domain(d3.extent(data, d => d.d)).range([0, f.iw]);
    const y = d3.scaleLinear().domain([0, d3.max(data, d => Math.max(d.s, d.c || 0)) * 1.05]).nice().range([f.ih, 0]);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).ticks(nar ? 4 : 7).tickFormat(d => d.toLocaleDateString(loc(), {month: "short", year: "2-digit"})));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(v => nf(v)));
    f.g.append("path").datum(data).attr("d", d3.area().x(d => x(d.d)).y0(f.ih).y1(d => y(d.s))).style("fill", "var(--c-woff)").style("opacity", 0.85);
    f.g.append("path").datum(data.filter(d => d.c != null)).attr("d", d3.line().x(d => x(d.d)).y(d => y(d.c))).style("fill", "none").style("stroke", "var(--ink)").style("stroke-width", 1.6);
    legend("lg-lng", [["var(--c-woff)", t("lng_sendout")], ["var(--ink)", t("lng_capacity"), "ln"]]);
    hoverTime(f, x, data, d => `<b>${d.d.toLocaleDateString(loc(), {day: "numeric", month: "short", year: "numeric"})}</b>` + row(t("lng_sendout"), `${nf(d.s)} ${t("unit_gwh_d")}`, "var(--c-woff)") + row(t("lng_capacity"), `${nf(d.c)} ${t("unit_gwh_d")}`));
  }

  function hoverTime(f, x, data, html) {
    const bis = d3.bisector(d => d.d).center;
    const cross = f.g.append("line").attr("y1", 0).attr("y2", f.ih).style("stroke", "var(--ink2)").style("stroke-dasharray", "2 3").style("display", "none");
    f.g.append("rect").attr("width", f.iw).attr("height", f.ih).style("fill", "transparent")
      .on("mousemove", ev => { const d = data[bis(data, x.invert(d3.pointer(ev)[0]))]; if (!d) return; cross.attr("x1", x(d.d)).attr("x2", x(d.d)).style("display", null); showTip(ev, html(d)); })
      .on("mouseleave", () => { cross.style("display", "none"); hideTip(); });
  }

  // ---------- temperature
  function renderTemp() {
    const T = D.temp, nar = narrow();
    const P = s => new Date(s + "T12:00:00");
    const obs = T.obs.d.map((d, i) => ({d: P(d), v: T.obs.t[i]}));
    const fc = T.fc.d.map((d, i) => ({d: P(d), lo: T.fc.p10[i], md: T.fc.p50[i], hi: T.fc.p90[i]})).filter(d => d.d > obs[obs.length - 1].d);
    const cl = T.clim.d.map((d, i) => ({d: P(d), m: T.clim.mean[i], lo: T.clim.p10[i], hi: T.clim.p90[i]}));
    const m = {t: 10, r: 10, b: 26, l: 36};
    const f = frame("f-temp", nar ? 240 : 280, m);
    const x = d3.scaleTime().domain(d3.extent(cl, d => d.d)).range([0, f.iw]);
    const vals = obs.map(d => d.v).concat(fc.flatMap(d => [d.lo, d.hi]), cl.flatMap(d => [d.lo, d.hi])).filter(v => v != null);
    const y = d3.scaleLinear().domain(d3.extent(vals)).nice().range([f.ih, 0]);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).ticks(nar ? 4 : 6).tickFormat(d => d.toLocaleDateString(loc(), {day: "numeric", month: "short"})));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(v => nf(v)));
    if (y.domain()[0] < 0 && y.domain()[1] > 0) f.g.append("line").attr("x1", 0).attr("x2", f.iw).attr("y1", y(0)).attr("y2", y(0)).style("stroke", "var(--line)");
    const ln = (acc) => d3.line().x(d => x(d.d)).y(acc).defined(d => acc(d) != null && !isNaN(acc(d)));
    f.g.append("path").datum(cl).attr("d", ln(d => y(d.m))).style("fill", "none").style("stroke", "var(--past)").style("stroke-width", 1.6);
    ["lo", "hi"].forEach(k => f.g.append("path").datum(cl).attr("d", ln(d => y(d[k]))).style("fill", "none").style("stroke", "var(--past)").style("stroke-width", 1).style("stroke-dasharray", "3 3"));
    if (fc.length) {
      f.g.append("path").datum(fc).attr("d", d3.area().defined(d => d.lo != null && d.hi != null).x(d => x(d.d)).y0(d => y(d.lo)).y1(d => y(d.hi))).style("fill", "var(--alarm)").style("opacity", 0.16);
      f.g.append("path").datum(fc).attr("d", ln(d => y(d.md))).style("fill", "none").style("stroke", "var(--alarm)").style("stroke-width", 2);
    }
    f.g.append("path").datum(obs).attr("d", ln(d => y(d.v))).style("fill", "none").style("stroke", "var(--ink)").style("stroke-width", 2);
    legend("lg-temp", [["var(--ink)", t("temp_obs"), "ln"], ["var(--alarm)", t("temp_fc"), "ln"], ["var(--past)", t("temp_normal"), "ln"]]);
    const om = new Map(obs.map(d => [+d.d, d.v])), fm = new Map(fc.map(d => [+d.d, d]));
    hoverTime(f, x, cl, d => {
      let h = `<b>${d.d.toLocaleDateString(loc(), {weekday: "short", day: "numeric", month: "short"})}</b>`;
      if (om.has(+d.d)) h += row(t("temp_obs"), `${nf(om.get(+d.d), 1)} °C`, "var(--ink)");
      if (fm.has(+d.d)) { const q = fm.get(+d.d); h += row(t("temp_fc"), `${nf(q.md, 1)} °C (${nf(q.lo, 0)} … ${nf(q.hi, 0)})`, "var(--alarm)"); }
      return h + row(t("temp_normal"), `${nf(d.m, 1)} °C`, "var(--past)");
    });
  }

  // ---------- power mix (stacked, hourly)
  const FUELS = [["lignite", "--c-lignite"], ["hard_coal", "--c-coal"], ["gas", "--c-gas"], ["biomass", "--c-bio"], ["other", "--c-other"], ["wind_off", "--c-woff"], ["wind_on", "--c-won"], ["solar", "--c-solar"], ["import", "--c-import"]];
  function renderMix() {
    const X = D.power.mix, nar = narrow();
    const data = X.t.map((s, i) => {
      const o = {d: new Date(s)};
      FUELS.forEach(([k]) => (o[k] = k === "other" ? (X.other[i] || 0) + (X.hydro[i] || 0) : X[k][i] || 0));
      o.load = X.load[i];
      return o;
    });
    const m = {t: 10, r: 10, b: 26, l: 40};
    const f = frame("f-mix", nar ? 280 : 340, m);
    const stack = d3.stack().keys(FUELS.map(d => d[0])).offset(d3.stackOffsetDiverging)(data);
    const x = d3.scaleTime().domain(d3.extent(data, d => d.d)).range([0, f.iw]);
    const y = d3.scaleLinear().domain([Math.min(0, d3.min(stack, s => d3.min(s, d => d[0]))), Math.max(d3.max(stack, s => d3.max(s, d => d[1])), d3.max(data, d => d.load || 0))]).nice().range([f.ih, 0]);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).ticks(nar ? 4 : 7).tickFormat(d => d.toLocaleDateString(loc(), {day: "numeric", month: "short"})));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(v => nf(v)));
    f.g.append("text").attr("x", -m.l + 2).attr("y", -1).text("GW").style("font-size", "12px");
    const area = d3.area().x(d => x(d.data.d)).y0(d => y(d[0])).y1(d => y(d[1])).curve(d3.curveStepAfter);
    f.g.selectAll("path.s").data(stack).join("path").attr("class", "s").attr("d", area).style("fill", (d, k) => `var(${FUELS[k][1]})`);
    f.g.append("path").datum(data).attr("d", d3.line().x(d => x(d.d)).y(d => y(d.load)).defined(d => d.load != null).curve(d3.curveStepAfter)).style("fill", "none").style("stroke", "var(--ink)").style("stroke-width", 1.6);
    legend("lg-mix", FUELS.map(([k, c]) => [`var(${c})`, t("fuel_" + k)]).concat([["var(--ink)", t("fuel_load"), "ln"]]));
    hoverTime(f, x, data, d => `<b>${d.d.toLocaleString(loc(), {weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"})}</b>` +
      FUELS.slice().reverse().map(([k, c]) => (Math.abs(d[k]) >= 0.05 ? row(t("fuel_" + k), `${nf(d[k], 1)} GW`, `var(${c})`) : "")).join("") + row(t("fuel_load"), `${nf(d.load, 1)} GW`, "var(--ink)"));
  }

  function renderPrice() {
    const P = D.power.price_daily, nar = narrow();
    const data = P.d.map((d, i) => ({d, mean: P.mean[i], lo: P.min[i], hi: P.max[i]})).filter(d => d.mean != null).slice(-14);
    const m = {t: 10, r: 8, b: 26, l: 44};
    const f = frame("f-price", nar ? 230 : 260, m);
    const x = d3.scaleBand().domain(data.map(d => d.d)).range([0, f.iw]).padding(0.3);
    const y = d3.scaleLinear().domain([Math.min(0, d3.min(data, d => d.lo)), d3.max(data, d => d.hi)]).nice().range([f.ih, 0]);
    f.g.append("g").attr("class", "gridl").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${y(0)})`).call(d3.axisBottom(x).tickValues(data.filter((d, i) => i % (nar ? 3 : 2) === 0).map(d => d.d)).tickFormat(d => dt(d)));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(v => nf(v)));
    f.g.selectAll("line.w").data(data).join("line").attr("class", "w").attr("x1", d => x(d.d) + x.bandwidth() / 2).attr("x2", d => x(d.d) + x.bandwidth() / 2).attr("y1", d => y(d.lo)).attr("y2", d => y(d.hi)).style("stroke", "var(--ink2)").style("stroke-width", 1.2);
    f.g.selectAll("rect.b").data(data).join("rect").attr("class", "b").attr("x", d => x(d.d)).attr("width", x.bandwidth()).attr("y", d => y(Math.max(0, d.mean))).attr("height", d => Math.abs(y(d.mean) - y(0))).attr("rx", 2).style("fill", "var(--c-coal)");
    f.g.selectAll("rect.h").data(data).join("rect").attr("class", "h").attr("x", d => x(d.d) - x.step() * 0.15).attr("width", x.step()).attr("y", 0).attr("height", f.ih).style("fill", "transparent")
      .on("mousemove", (ev, d) => showTip(ev, `<b>${dt(d.d, {weekday: "short", day: "numeric", month: "short"})}</b>` + row("Ø", `${nf(d.mean)} ${t("unit_eur_mwh")}`) + row("min–max", `${nf(d.lo)}–${nf(d.hi)}`)))
      .on("mouseleave", hideTip);
  }

  function renderPScen() {
    const S = D.power.scenarios;
    const m = {t: 4, r: 64, b: 22, l: 0};
    const f = frame("f-pscen", S.length * 56 + 30, m);
    const lim = Math.max(10, d3.max(S, d => Math.abs(d.margin)));
    const x = d3.scaleLinear().domain([-lim, lim]).nice().range([0, f.iw]);
    let yy = 0;
    S.forEach(s => {
      const neg = s.margin < 0;
      const tx = f.g.append("text").attr("x", 0).attr("y", yy + 13);
      const lines = wrapLabel(tx, `${s.key}: ${tr(s.label)}`, f.W - 8);
      const yb = yy + 19 + (lines - 1) * 14;
      f.g.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", yb - 4).attr("y2", yb + 16).style("stroke", "var(--ink2)");
      f.g.append("rect").attr("x", x(Math.min(0, s.margin))).attr("y", yb).attr("width", Math.abs(x(s.margin) - x(0))).attr("height", 12).attr("rx", 3).style("fill", neg ? "var(--alarm)" : "var(--ok)");
      f.g.append("text").attr("x", f.iw + 6).attr("y", yb + 11).text(`${sg(s.margin, 1)} GW`).attr("class", neg ? "lbl" : "").style("font-variant-numeric", "tabular-nums");
      yy = yb + 22;
    });
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${yy})`).call(d3.axisBottom(x).ticks(5).tickFormat(v => nf(v)));
    f.svg.attr("viewBox", `0 0 ${f.W} ${yy + m.t + m.b}`).attr("height", yy + m.t + m.b);
  }

  // ---------- assessment (minimal markdown: bold, bullets, paragraphs)
  function renderAssess() {
    const md = tr(D.assessment_en || "");
    const inline = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
    let html = "", inList = false;
    md.split("\n").forEach(l => {
      const li = l.match(/^\s*[-*]\s+(.*)/);
      if (li) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${inline(li[1])}</li>`; return; }
      if (inList) { html += "</ul>"; inList = false; }
      if (l.trim()) html += `<p>${inline(l.trim())}</p>`;
    });
    if (inList) html += "</ul>";
    $("assess").innerHTML = html;
    const llm = /^written by/.test(D.assessment_source || "");
    const translated = lang === "de" && DE.dyn && DE.dyn[D.assessment_en];
    $("assess-note").textContent = (llm ? t("assess_note_llm", {src: D.assessment_source.replace("written by ", "")}) : t("assess_note_tpl")) + (translated ? " " + t("assess_translated") : "");
  }

  function renderAll() {
    renderTop(); renderStorage(); renderScen(); renderNamed(); renderReplay(); renderLNG(); renderTemp(); renderMix(); renderPrice(); renderPScen(); renderAssess();
  }
  $("lang").addEventListener("click", () => {
    lang = lang === "de" ? "en" : "de"; localStorage.setItem("lang", lang);
    const u = new URL(location.href); u.searchParams.set("lang", lang); history.replaceState(null, "", u);
    renderAll();
  });
  let rt; let lastW = document.documentElement.clientWidth;
  window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { const w = document.documentElement.clientWidth; if (w !== lastW) { lastW = w; renderAll(); } }, 150); });
  renderAll();
})();
