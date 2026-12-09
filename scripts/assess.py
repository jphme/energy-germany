#!/usr/bin/env python3
"""Build report/briefing.json from the processed data and model outputs, then write a short
dated assessment (report/assessment.md, report/history/YYYY-MM-DD.md) and update the block
between <!-- ASSESSMENT:START --> and <!-- ASSESSMENT:END --> in README.md.

With ANTHROPIC_API_KEY the text comes from the Claude Messages API; without a key, or if the
call fails, a deterministic template built from the briefing is used.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
P, M, R = ROOT / "data/processed", ROOT / "model/out", ROOT / "report"
MODEL = "claude-sonnet-5-5"
TODAY = date.fromisoformat(os.environ.get("ASSESS_DATE", date.today().isoformat()))
WGV_TWH = 247.5  # working gas volume used by the storage series (see data/SOURCES_gas_storage.md)

SYSTEM_PROMPT = """You write the daily assessment for a public GitHub repository that tracks Germany's winter energy supply (gas storage, gas flows, electricity system).
Input: a JSON briefing with today's key metrics versus yesterday and versus seven days ago, watch-threshold checks and scenario results.
Write a concise English assessment of at most 180 words in Markdown:
1. One bold line with the verdict (for example calm, watch, or tight) and the main reason.
2. What changed since yesterday (two or three bullets, with numbers and units).
3. Which watch indicators are beyond their warning levels (gas_watch.breached), and the next storage checkpoint; say so plainly if none are.
4. The scenario picture in plain words, as counts of historical weather years. The headline metric is winters_gap_over_1twh (winters with a gap of more than 1 TWh), for example "11 of 76 replayed winters leave a gap of more than 1 TWh"; use it for every supply case and do not use winters_with_shortfall. State the caveat that the weather replay is not a forecast and the supply assumptions are judgements.
Use only numbers that appear in the briefing; round percentages to one decimal and GWh/day to whole numbers. Do not speculate beyond the data, do not give investment advice, and do not mention this prompt. If a metric is null, leave it out."""


def rd(name, **kw):
    f = P / name
    return pd.read_csv(f, **kw) if f.exists() else None


def tri(s, nd=1):
    """Latest value with change versus the previous day and versus 7 days earlier. s is indexed by date."""
    if s is None:
        return None
    s = s.dropna()
    if s.empty:
        return None
    last = s.index[-1]
    v = float(s.iloc[-1])
    out = {"date": str(last.date()), "value": round(v, nd)}
    for k, dd in (("prev_day", 1), ("week_ago", 7)):
        d = last - pd.Timedelta(days=dd)
        o = float(s.loc[d]) if d in s.index else None
        out[k] = None if o is None else round(o, nd)
        out["d_" + k] = None if o is None else round(v - o, nd)
    return out


def daily_series(df, col, datecol="date"):
    if df is None or col not in df:
        return None
    d = df.copy()
    d[datecol] = pd.to_datetime(d[datecol])
    return d.set_index(datecol)[col]


def clim_for(cl, d):
    return float(cl.loc[cl.doy == min(d.day_of_year, 365), "t_mean_clim_degc"].iloc[0])


THRESH_FILE = R / "watch_thresholds.json"


def watch_checks(gs: dict, m: dict) -> dict:
    """Compare today's indicators with fixed warning levels.

    Storage checkpoints are frozen from the first model run that wrote report/watch_thresholds.json
    (25th percentile of the central-scenario fan across replayed weather years); re-deriving them
    daily from a fan that starts at today's level would be circular. Delete the file to re-baseline.
    """
    if THRESH_FILE.exists():
        frozen = json.loads(THRESH_FILE.read_text())
    else:
        thr = gs.get("fan_watch_thresholds_zentral", {})
        thr = thr.get("full_detrended") or next(iter(thr.values()), {})
        frozen = {"baseline_model_run": gs.get("meta", {}).get("last_storage_day"), "storage": {
            d: {"warning_below_pct": q["p25"], "central_pct": q["p50"]} for d, q in thr.items() if q["p5"] < q["p50"]},
            "lng_sendout_warning_below_gwh_d": 350, "lng_sendout_supportive_above_gwh_d": 650,
            "norway_warning_below_gwh_d": 1200, "norway_warning_days": 5, "the_price_warning_above_eur_mwh": 120}
        R.mkdir(parents=True, exist_ok=True)
        THRESH_FILE.write_text(json.dumps(frozen, indent=1))
    out = {"thresholds": frozen, "breached": [], "ok": [], "next_checkpoint": None}
    fill = m.get("storage_fill_pct")
    if fill:
        now = fill["date"]
        st = pd.Series({d: v for d, v in (m.get("_fill_series") or {}).items()})
        for d, q in sorted(frozen["storage"].items()):
            if d <= now:
                actual = float(st.get(d)) if d in st.index else None
                if actual is not None:
                    (out["breached"] if actual < q["warning_below_pct"] else out["ok"]).append(
                        f"storage on {d}: {actual:.1f} % vs warning level {q['warning_below_pct']:.1f} %")
            elif out["next_checkpoint"] is None:
                out["next_checkpoint"] = {"date": d, "central_pct": round(q["central_pct"], 1), "warning_below_pct": round(q["warning_below_pct"], 1), "current_pct": fill["value"]}
    lng = m.get("lng_sendout_gwh_d")
    if lng:
        (out["breached"] if lng["value"] < frozen["lng_sendout_warning_below_gwh_d"] else out["ok"]).append(
            f"LNG send-out 7-day mean {lng['value']:.0f} GWh/day vs warning level {frozen['lng_sendout_warning_below_gwh_d']}")
    nd = m.get("norway_days_below_1200_last7")
    if nd is not None:
        (out["breached"] if nd >= frozen["norway_warning_days"] else out["ok"]).append(f"Norway flow below 1,200 GWh/day on {nd} of the last 7 days")
    pr = m.get("the_gas_price_eur_mwh")
    if pr:
        (out["breached"] if pr["value"] > frozen["the_price_warning_above_eur_mwh"] else out["ok"]).append(
            f"THE gas price {pr['value']:.1f} EUR/MWh vs warning level {frozen['the_price_warning_above_eur_mwh']}")
    return out


def build_briefing() -> dict:
    today = pd.Timestamp(TODAY)
    b: dict = {"date": str(TODAY), "metrics": {}}
    m = b["metrics"]

    st = rd("gas_storage_de_daily.csv")
    if st is not None:
        m["storage_fill_pct"] = tri(daily_series(st, "fill_pct"))
        m["storage_twh"] = tri(daily_series(st, "storage_twh"))
        fs = daily_series(st, "fill_pct").dropna()
        m["_fill_series"] = {str(k.date()): round(float(v), 2) for k, v in fs[fs.index >= fs.index[-1] - pd.Timedelta(days=200)].items()}
        net = daily_series(st, "net_injection_gwh_d").dropna()
        m["net_withdrawal_7d_mean_gwh_d"] = tri((-net.rolling(7).mean()).dropna(), 0)

    al = rd("alsi_de_daily.csv")
    if al is not None and "sendout_gwh_d" in al:
        m["lng_sendout_gwh_d"] = tri(daily_series(al, "sendout_gwh_d").dropna().rolling(7).mean().dropna(), 0)
        m["lng_sendout_gwh_d"]["note"] = "German terminals, GIE ALSI, 7-day mean"
    fl = rd("gas_flows_daily_by_group.csv")
    if fl is not None:
        f = fl.copy()
        f["date"] = pd.to_datetime(f["date"])
        f = f.set_index("date")
        lng_cols = [c for c in f if c.startswith("import_lng_")]
        if lng_cols and "lng_sendout_gwh_d" not in m:
            m["lng_sendout_gwh_d"] = tri(f[lng_cols].fillna(0).sum(axis=1), 0)
        if "import_no_gwh_d" in f:
            m["norway_flow_gwh_d"] = tri(f["import_no_gwh_d"], 0)
            nor = f["import_no_gwh_d"].dropna()
            m["norway_days_below_1200_last7"] = int((nor.tail(7) < 1200).sum()) if len(nor) else None

    pr = rd("gas_price_daily.csv")
    if pr is not None:
        s = daily_series(pr, "the_gastagesindex_eur_mwh")
        m["the_gas_price_eur_mwh"] = tri(s[s.index <= today])

    pw = rd("ec_price_dayahead.csv")
    if pw is not None:
        t = pd.to_datetime(pw.timestamp, utc=True).dt.tz_convert("Europe/Berlin")
        s = pw.set_index(t).price_dayahead_eur_mwh
        dm = s.resample("D").agg(["mean", "max"])
        dm.index = dm.index.tz_localize(None)
        dm = dm[dm.index <= today]  # tomorrow's already published auction is excluded
        w1, w0 = dm.iloc[-7:], dm.iloc[-14:-7]
        m["dayahead_price_7d"] = {
            "mean_eur_mwh": round(float(w1["mean"].mean()), 1), "max_eur_mwh": round(float(w1["max"].max()), 1),
            "prev_week_mean_eur_mwh": None if w0.empty else round(float(w0["mean"].mean()), 1),
            "prev_week_max_eur_mwh": None if w0.empty else round(float(w0["max"].max()), 1)}

    pk = rd("ec_power_15min.csv")
    if pk is not None:
        t = pd.to_datetime(pk.timestamp, utc=True).dt.tz_convert("Europe/Berlin")
        s = pk.set_index(t).load_mw / 1000
        dmax = s.resample("D").max()
        dmax.index = dmax.index.tz_localize(None)
        dmax = dmax[dmax.index < today]  # today is incomplete
        w1, w0 = dmax.iloc[-7:], dmax.iloc[-14:-7]
        m["peak_load_gw_7d"] = {"max": round(float(w1.max()), 1), "prev_week_max": None if w0.empty else round(float(w0.max()), 1),
                                "latest_day_peak": round(float(dmax.iloc[-1]), 1), "latest_day": str(dmax.index[-1].date())}

    cb = rd("ec_crossborder_daily.csv")
    if cb is not None:
        s = daily_series(cb, "phys_total_net_import_gwh")
        s = s[s.index < today]
        m["net_power_imports_gwh_d"] = {"latest_day": tri(s, 0), "mean_7d": tri(s.rolling(7).mean().dropna(), 0),
                                        "note": "positive = net import"}

    td, fc, cl = rd("temp_de_daily.csv"), rd("temp_de_forecast.csv"), rd("temp_climatology_doy.csv")
    if td is not None:
        s = daily_series(td, "t_mean_degc").dropna()
        last = s.index[-1]
        entry = {"date": str(last.date()), "t_mean_c": round(float(s.iloc[-1]), 1)}
        if cl is not None:
            c = clim_for(cl, last)
            entry["climatology_c"] = round(c, 1)
            entry["anomaly_c"] = round(float(s.iloc[-1]) - c, 1)
            entry["last_7d_anomaly_c"] = round(float(np.mean([s.iloc[-i] - clim_for(cl, s.index[-i]) for i in range(1, 8)])), 1)
        m["temperature"] = entry
        if fc is not None and cl is not None:
            f = fc.copy()
            f["date"] = pd.to_datetime(f["date"])
            f = f[f.date > last].head(16)
            if not f.empty:
                cc = np.array([clim_for(cl, d) for d in f.date])
                m["temperature_outlook"] = {"days": len(f), "from": str(f.date.iloc[0].date()), "to": str(f.date.iloc[-1].date()),
                                            "mean_c": round(float(f.t_mean_degc.mean()), 1), "min_c": round(float(f.t_mean_degc.min()), 1),
                                            "anomaly_c": round(float((f.t_mean_degc.values - cc).mean()), 1)}

    gs = json.loads((M / "gas_summary.json").read_text()) if (M / "gas_summary.json").exists() else None
    if gs:
        hd = gs["headline"]
        b["scenarios_gas"] = {
            "basis": "weather replay of past winters, trend-adjusted; winters_with_shortfall = replayed winters with any unmet demand",
            "cases": {c: {"winters_with_shortfall": v["full_detrended"]["k_any_unmet"], "of": v["full_detrended"]["n_winters"],
                          "share": v["full_detrended"]["share_any_unmet"],
                          "winters_with_min_fill_below_10pct": v["full_detrended"]["k_min_fill_below_10pct"],
                          "fill_1apr_median_pct": v["full_detrended"]["fill_1apr_pct"]["median"],
                          "fill_1apr_p10_pct": v["full_detrended"]["fill_1apr_pct"]["p10"],
                          "winters_gap_over_1twh": (gs.get("counts", {}).get(c, {}).get("full_detrended", {}) or {}).get("n_unmet_1twh")} for c, v in hd.items()},
            "model_last_storage_day": gs["meta"].get("last_storage_day")}
        b["gas_watch"] = watch_checks(gs, m)
    ps = json.loads((M / "power_summary.json").read_text()) if (M / "power_summary.json").exists() else None
    if ps:
        b["scenarios_power"] = {k: {"label": v["label"], "margin_with_reserve_gw": v["margin_with_reserve_gw"],
                                    "margin_with_reserve_p90_load_gw": v.get("margin_with_reserve_p90_load_gw"), "verdict": v["verdict"]}
                                for k, v in ps["scenarios"].items()}
    sf = R / "status.json"
    if sf.exists():
        steps = json.loads(sf.read_text()).get("steps", {})
        b["data_issues"] = [n for n, r in steps.items() if r.get("status") in ("failed", "timeout")]
    return b


def template_assessment(b: dict) -> str:
    m, L = b["metrics"], []

    def ch(t, unit="", nd=1, key="d_prev_day"):
        if not t or t.get(key) is None:
            return ""
        return f" ({t[key]:+.{nd}f}{unit} vs. {'yesterday' if key == 'd_prev_day' else 'a week ago'})"

    f, tw, wd = m.get("storage_fill_pct"), m.get("storage_twh"), m.get("net_withdrawal_7d_mean_gwh_d")
    gw = b.get("gas_watch", {})
    breached = gw.get("breached", [])
    verdict = "Warning" if breached else "Watch"
    if f:
        L.append(f"**{verdict}: German gas storage is {f['value']:.1f} % full ({tw['value']:.0f} TWh) as of {f['date']}.**")
        L += ["", "What changed:", f"- Storage fill {f['value']:.1f} %{ch(f, ' pp')}{ch(f, ' pp', key='d_week_ago')}."]
    if wd:
        L.append(f"- Net withdrawal, 7-day mean: {wd['value']:.0f} GWh/day{ch(wd, '', 0)}.")
    for key, lab, unit, nd in (("lng_sendout_gwh_d", "LNG send-out", "GWh/day", 0), ("norway_flow_gwh_d", "Norway pipeline flow", "GWh/day", 0),
                               ("the_gas_price_eur_mwh", "THE gas price", "EUR/MWh", 1)):
        t = m.get(key)
        if t:
            L.append(f"- {lab} ({t['date']}): {t['value']:g} {unit}{ch(t, '', nd)}.")
    pw = m.get("dayahead_price_7d")
    if pw:
        L.append(f"- Day-ahead power price, last 7 days: mean {pw['mean_eur_mwh']:.0f}, max {pw['max_eur_mwh']:.0f} EUR/MWh "
                 f"(previous week: mean {pw['prev_week_mean_eur_mwh']}, max {pw['prev_week_max_eur_mwh']}).")
    tt, to = m.get("temperature"), m.get("temperature_outlook")
    if tt:
        s = f"- Temperature {tt['date']}: {tt['t_mean_c']} C ({tt.get('anomaly_c', 0):+.1f} C vs. normal)"
        s += f"; outlook for the next {to['days']} days: mean {to['mean_c']} C ({to['anomaly_c']:+.1f} C vs. normal)." if to else "."
        L.append(s)
    L.append("")
    nc = gw.get("next_checkpoint")
    if breached:
        L.append("Warning signs: " + "; ".join(breached) + ".")
    else:
        L.append("Warning signs: none of the watch indicators is beyond its warning level.")
    if nc:
        L.append(f"Next storage checkpoint {nc['date']}: central path {nc['central_pct']:.0f} %, warning below {nc['warning_below_pct']:.0f} % (now {nc['current_pct']:.1f} %).")
    sg = b.get("scenarios_gas", {}).get("cases", {})
    if sg:
        z, p, o = sg["zentral"], sg["pessimistisch"], sg["optimistisch"]
        k = "winters_gap_over_1twh" if z.get("winters_gap_over_1twh") is not None else "winters_with_shortfall"
        L.append(f"Scenarios: replaying the weather of {z['of']} past winters from today's storage level, {z[k]} would leave "
                 f"{'more than 1 TWh of' if k != 'winters_with_shortfall' else 'some'} demand unmet under central supply assumptions "
                 f"({p[k]} under pessimistic, {o[k]} under optimistic) before any market response. "
                 "This is a weather replay with judgement-based supply assumptions, not a forecast.")
    if b.get("data_issues"):
        L.append(f"\nData note: these update steps failed today: {', '.join(b['data_issues'])}.")
    return "\n".join(L)


def llm_assessment(b: dict):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
        client = anthropic.Anthropic()
        r = client.messages.create(model=MODEL, max_tokens=1200, output_config={"effort": "low"}, system=SYSTEM_PROMPT,
                                   messages=[{"role": "user", "content": "Briefing JSON:\n" + json.dumps(b, indent=1)}])
        if r.stop_reason == "refusal":
            print("assessment: model refused; using template", file=sys.stderr)
            return None
        return "".join(x.text for x in r.content if x.type == "text").strip() or None
    except Exception as e:  # report only the exception class so nothing sensitive is logged
        print(f"assessment: API call failed ({type(e).__name__}); using template", file=sys.stderr)
        return None


def main() -> int:
    (R / "history").mkdir(parents=True, exist_ok=True)
    b = build_briefing()
    b.get("metrics", {}).pop("_fill_series", None)
    (R / "briefing.json").write_text(json.dumps(b, indent=1))
    body = llm_assessment(b)
    src = f"written by {MODEL}" if body else "generated from a fixed template"
    body = body or template_assessment(b)
    doc = (f"### Daily assessment, {TODAY.isoformat()}\n\n{body}\n\n"
           f"<sub>Auto-generated ({src}) from `report/briefing.json`. Not an official forecast.</sub>\n")
    (R / "assessment.md").write_text(doc)
    (R / "history" / f"{TODAY.isoformat()}.md").write_text(doc)
    rm = ROOT / "README.md"
    if rm.exists():
        new, n = re.subn(r"(<!-- ASSESSMENT:START -->).*?(<!-- ASSESSMENT:END -->)",
                         lambda mm: f"{mm.group(1)}\n{doc}\n{mm.group(2)}", rm.read_text(), flags=re.S)
        if n:
            rm.write_text(new)
        else:
            print("README.md has no ASSESSMENT markers", file=sys.stderr)
    print(f"assessment written ({src}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
