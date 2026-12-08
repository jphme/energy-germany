"""Build the JSON files the report page reads (site/data/*.json) from data/processed and model/out.

Run: cd ~/dev/energy-germany && uv run --frozen python scripts/build_site_data.py
Every number on the page comes from these files; the page itself computes nothing but layout.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
M = ROOT / "model" / "out"
OUT = ROOT / "site" / "data"
OUT.mkdir(parents=True, exist_ok=True)

TODAY = pd.Timestamp.now(tz="Europe/Berlin").tz_localize(None).normalize()
MON = TODAY - pd.Timedelta(days=TODAY.weekday())  # Monday of the current week
fd = lambda t: f"{t.day} {t.strftime('%b')}"


def clean(o):
    """Make an object JSON-safe: NaN/inf -> None, numpy -> python, round floats."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 3)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    return o


def cols(df: pd.DataFrame, names: list[str]) -> dict:
    return {n: df[n].tolist() for n in names}


# ---------------------------------------------------------------- power, hourly mix
pw = pd.read_csv(P / "ec_power_15min.csv")
pw["t"] = pd.to_datetime(pw["timestamp"], utc=True).dt.tz_convert("Europe/Berlin")
pw = pw.set_index("t")
mix_map = {
    "lignite": ["fossil_brown_coal_lignite_mw"],
    "hard_coal": ["fossil_hard_coal_mw", "fossil_coal_derived_gas_mw"],
    "gas": ["fossil_gas_mw"],
    "oil": ["fossil_oil_mw"],
    "biomass": ["biomass_mw", "waste_mw", "geothermal_mw"],
    "hydro": ["hydro_run_of_river_mw", "hydro_water_reservoir_mw"],
    "pumped": ["hydro_pumped_storage_mw"],
    "other": ["others_mw"],
    "wind_off": ["wind_offshore_mw"],
    "wind_on": ["wind_onshore_mw"],
    "solar": ["solar_mw"],
}
mix = pd.DataFrame({k: pw[v].sum(axis=1, min_count=1) for k, v in mix_map.items()})
mix["import"] = pw["cross_border_electricity_trading_mw"]  # + = net import
mix["load"] = pw["load_mw"]
mix["residual"] = pw["residual_load_mw"]
hourly = (mix.resample("1h").mean() / 1000).round(2)  # GW
hourly = hourly.dropna(subset=["load"])
power_mix = {"t": [t.strftime("%Y-%m-%dT%H:%M") for t in hourly.index], **{c: hourly[c].tolist() for c in hourly.columns}}

# Dunkelflaute hours: wind + solar < 10 GW (hourly mean)
ws = hourly["wind_on"] + hourly["wind_off"] + hourly["solar"]
df_flag = (ws < 10).astype(int)
runs, start = [], None
for t, f in df_flag.items():
    if f and start is None:
        start = t
    if not f and start is not None:
        runs.append([start.strftime("%Y-%m-%dT%H:%M"), t.strftime("%Y-%m-%dT%H:%M")])
        start = None
if start is not None:
    runs.append([start.strftime("%Y-%m-%dT%H:%M"), (hourly.index[-1] + pd.Timedelta("1h")).strftime("%Y-%m-%dT%H:%M")])

# ---------------------------------------------------------------- fossil utilisation heatmap (hour x day)
inst = pd.read_csv(P / "ec_installed_power.csv")
week_summary = json.load(open(P / "ec_week_summary.json"))
util = {}
for key, col in [("lignite", "fossil_brown_coal_lignite_mw"), ("hard_coal", "fossil_hard_coal_mw"), ("gas", "fossil_gas_mw")]:
    s = (pw[col].resample("1h").mean() / 1000).dropna()
    util[key] = {
        "days": sorted({t.strftime("%Y-%m-%d") for t in s.index}),
        "cells": [[t.strftime("%Y-%m-%d"), t.hour, round(float(v), 2)] for t, v in s.items()],
        "max_gw": round(float(s.max()), 2),
    }
inst_cap = {k: week_summary["installed_capacity_mw"].get(k) for k in week_summary["installed_capacity_mw"]}

# ---------------------------------------------------------------- weekly shares
weeks = {}
for name, (a, b) in {
    f"Week before last ({fd(MON - pd.Timedelta(days=14))}–{fd(MON - pd.Timedelta(days=8))})": (MON - pd.Timedelta(days=14), MON - pd.Timedelta(days=7)),
    f"Last week ({fd(MON - pd.Timedelta(days=7))}–{fd(MON - pd.Timedelta(days=1))})": (MON - pd.Timedelta(days=7), MON),
    f"This week (from {fd(MON)})": (MON, MON + pd.Timedelta(days=7)),
}.items():
    a, b = a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")
    w = mix
    w = w[(w.index >= pd.Timestamp(a, tz="Europe/Berlin")) & (w.index < pd.Timestamp(b, tz="Europe/Berlin"))]
    e = (w.drop(columns=["load", "residual"]).clip(lower=None) * 0.25 / 1000)  # GWh per quarter hour
    gen_cols = [c for c in mix_map]
    gen = e[gen_cols].sum()
    weeks[name] = {
        "hours": round(len(w) / 4, 1),
        "gen_gwh": gen.round(0).to_dict(),
        "gen_total_gwh": round(float(gen.sum()), 0),
        "net_import_gwh": round(float(e["import"].sum()), 0),
        "load_gwh": round(float((w["load"] * 0.25 / 1000).sum()), 0),
        "peak_load_gw": round(float(w["load"].max() / 1000), 1),
        "max_residual_gw": round(float(w["residual"].max() / 1000), 1),
        "wind_solar_mean_gw": round(float((w["wind_on"] + w["wind_off"] + w["solar"]).mean() / 1000), 1),
        "dunkelflaute_hours": int(((w["wind_on"] + w["wind_off"] + w["solar"]).resample("1h").mean() < 10000).sum()),
    }

# ---------------------------------------------------------------- price
pr = pd.read_csv(P / "ec_price_dayahead.csv")
pr["t"] = pd.to_datetime(pr["timestamp"], utc=True).dt.tz_convert("Europe/Berlin")
price_qh = {"t": [t.strftime("%Y-%m-%dT%H:%M") for t in pr["t"]], "p": pr["price_dayahead_eur_mwh"].tolist()}
prd = pr.set_index("t")["price_dayahead_eur_mwh"].resample("1D").agg(["mean", "max", "min"]).round(1)
price_daily = {"d": [t.strftime("%Y-%m-%d") for t in prd.index], **{c: prd[c].tolist() for c in prd.columns}}
pm = pd.read_csv(P / "ec_price_history_monthly.csv")
price_monthly = pm[["winter", "month", "price_mean_eur_mwh", "price_max_eur_mwh", "price_min_eur_mwh"]].to_dict("records")
spikes = pd.read_csv(P / "ec_price_spikes_top10.csv").to_dict("records")

# ---------------------------------------------------------------- cross-border
cb = pd.read_csv(P / "ec_crossborder_daily.csv")
neigh = [c for c in cb.columns if c.startswith("phys_") and c.endswith("_gwh") and "total" not in c]
cb_window = {c.replace("phys_", "").replace("_gwh", ""): round(float(cb[c].mean() / 24), 2) for c in neigh}  # GW mean
lastweek = cb[(cb["date"] >= (MON - pd.Timedelta(days=7)).strftime("%Y-%m-%d")) & (cb["date"] < MON.strftime("%Y-%m-%d"))]
cb_lastweek = {c.replace("phys_", "").replace("_gwh", ""): round(float(lastweek[c].mean() / 24), 2) for c in neigh}
cbh = pd.read_csv(P / "ec_crossborder_daily_history.csv")
cb_hist = cbh.groupby("winter")[["phys_net_import_gwh", "comm_net_import_gwh"]].mean().round(1).reset_index().to_dict("records")
cb_daily = {"d": cb["date"].tolist(), "net": cb["phys_total_net_import_gwh"].tolist()}

# ---------------------------------------------------------------- same-window comparison by winter
dh = pd.read_csv(P / "ec_power_daily_history.csv")
dh = dh[dh["complete_day"] & (dh["days_since_nov23"] <= 14)]
agg_cols = {
    "fossil_gas_gwh": "gas", "fossil_brown_coal_lignite_gwh": "lignite", "fossil_hard_coal_gwh": "hard_coal",
    "wind_onshore_gwh": "wind_on", "wind_offshore_gwh": "wind_off", "solar_gwh": "solar", "load_gwh": "load",
    "cross_border_electricity_trading_gwh": "net_import", "nuclear_gwh": "nuclear",
}
comp = dh.groupby("winter")[list(agg_cols)].mean().rename(columns=agg_cols).round(0)
comp["res_share"] = dh.groupby("winter")["renewable_share_of_load_mean_pct"].mean().round(1)
same_window = comp.reset_index().fillna(0).to_dict("records")

# monthly generation by winter (gas) for context
mh = pd.read_csv(P / "ec_power_monthly_history.csv")

# ---------------------------------------------------------------- forecasts (SMARD)
fc = pd.read_csv(P / "smard_forecast_vs_actual.csv")
fc["t"] = pd.to_datetime(fc["timestamp_berlin"], utc=True).dt.tz_convert("Europe/Berlin")
fc = fc[fc["t"] >= pd.Timestamp(TODAY - pd.Timedelta(days=7), tz="Europe/Berlin")]
forecast = {
    "t": [t.strftime("%Y-%m-%dT%H:%M") for t in fc["t"]],
    **{c: (fc[c] / 1000).round(2).tolist() for c in ["forecast_load_mw", "actual_load_mw", "forecast_wind_pv_mw", "actual_wind_pv_mw", "forecast_residual_mw", "actual_residual_mw"]},
}
fcerr = pd.read_csv(P / "smard_forecast_error_summary.csv").to_dict("records")

# ---------------------------------------------------------------- gas storage
gs = pd.read_csv(P / "gas_storage_de_daily.csv")
storage_daily = {"d": gs["date"].tolist(), "fill": gs["fill_pct"].tolist(), "twh": gs["storage_twh"].tolist(), "net": gs["net_injection_gwh_d"].tolist()}
es = pd.read_csv(P / "gas_storage_eurostat_by_winter.csv")
storage_eurostat = {"month_day": es.iloc[:, 0].tolist(), **{c.replace("winter_", "").replace("_twh", ""): es[c].tolist() for c in es.columns[1:]}}
gsum = pd.read_csv(P / "gas_storage_summary.csv").to_dict("records")

# gas imports by source, since 2025-10-01
gi = pd.read_csv(P / "gas_imports.csv")
gi = gi[gi["date"] >= "2025-10-01"]
ge = pd.read_csv(P / "gas_exports.csv")
ge = ge[ge["date"] >= "2025-10-01"]
gas_flows = {
    "d": gi["date"].tolist(),
    "norway": gi["no_gwh_d"].tolist(), "nl": gi["nl_gwh_d"].tolist(), "be": gi["be_gwh_d"].tolist(),
    "lng": gi["lng_de_terminals_gwh_d"].tolist(),
    "other": (gi[["cz_gwh_d", "pl_gwh_d", "dk_gwh_d", "fr_gwh_d", "at_gwh_d", "ch_gwh_d", "ru_gwh_d"]].sum(axis=1)).tolist(),
    "export": ge.set_index("date").reindex(gi["date"])["total_export_gwh_d"].tolist(),
}

# gas consumption vs temperature (THE) — daily since 2023-10
gc = pd.read_csv(P / "the_gas_consumption_daily.csv")
tt = pd.read_csv(P / "temp_de_daily.csv")
gct = gc.merge(tt, on="date", how="left")
gct = gct[(gct["date"] >= "2021-10-01")]
gct["winter"] = gct["date"].apply(lambda d: f"{int(d[:4]) if int(d[5:7]) >= 7 else int(d[:4]) - 1}/{str((int(d[:4]) if int(d[5:7]) >= 7 else int(d[:4]) - 1) + 1)[2:]}")
gct = gct[pd.to_datetime(gct["date"]).dt.month.isin([10, 11, 12, 1, 2, 3])]
gas_cons = gct[["date", "winter", "total_gwh", "slp_gwh", "rlm_gwh", "t_mean_degc", "status"]].to_dict("records")

# gas price
gp = pd.read_csv(P / "gas_price_daily.csv")
gas_price = {"d": gp["date"].tolist(), "p": gp["the_gastagesindex_eur_mwh"].tolist()}

# ---------------------------------------------------------------- temperature
tclim = pd.read_csv(P / "temp_climatology_doy.csv")
tw = tt[tt["date"] >= "2025-10-01"]
tf = pd.read_csv(P / "temp_de_forecast.csv")
temp = {
    "obs": {"d": tw["date"].tolist(), "t": tw["t_mean_degc"].tolist()},
    "clim": {"doy": tclim["doy"].tolist(), "mean": tclim["t_mean_clim_degc"].tolist(), "p10": tclim["t_p10_clim_degc"].tolist(), "p90": tclim["t_p90_clim_degc"].tolist()},
    "fc": {"d": tf["date"].tolist(), "p10": tf["ens_p10"].tolist(), "p50": tf["ens_p50"].tolist(), "p90": tf["ens_p90"].tolist()},
    "winters": pd.read_csv(P / "temp_winter_stats.csv").to_dict("records"),
}

# ---------------------------------------------------------------- facts tables (research)
facts = {
    "gas": pd.read_csv(P / "gas_scenario_facts.csv").to_dict("records"),
    "power": pd.read_csv(P / "power_adequacy_facts.csv").to_dict("records"),
}
freq = pd.read_csv(P / "ec_frequency_daily_stats.csv").to_dict("records")

lage = {
    "generated": TODAY.strftime("%Y-%m-%d"),
    "power_mix": power_mix,
    "dunkelflaute_runs": runs,
    "fossil_util": util,
    "installed_mw": inst_cap,
    "installed": inst.to_dict("records"),
    "weeks": weeks,
    "price_qh": price_qh,
    "price_daily": price_daily,
    "price_monthly": price_monthly,
    "price_spikes": spikes,
    "cb_window_gw": cb_window,
    "cb_lastweek_gw": cb_lastweek,
    "cb_hist": cb_hist,
    "cb_daily": cb_daily,
    "same_window": same_window,
    "monthly_gen": mh.to_dict("records"),
    "forecast": forecast,
    "forecast_err": fcerr,
    "storage_daily": storage_daily,
    "storage_eurostat": storage_eurostat,
    "storage_summary": gsum,
    "gas_flows": gas_flows,
    "gas_cons": gas_cons,
    "gas_price": gas_price,
    "temp": temp,
    "frequency": freq,
}
# ---------------------------------------------------------------- storage history by winter (GIE AGSI+, daily TWh)
f = P / "gas_storage_history_by_winter_twh.csv"
if f.exists():
    hw = pd.read_csv(f)
    wcols = [c for c in hw.columns if c.startswith("winter_") and c.endswith("_twh")]
    lage["storage_winters"] = {}
    for c in wcols:
        y0 = int(c.split("_")[1]); lab = f"{y0}/{str(y0 + 1)[2:]}"
        sub = hw[["day_index_from_oct1", c]].dropna()
        sub = sub[sub["day_index_from_oct1"] <= 212]
        if len(sub) > 30:
            lage["storage_winters"][lab] = {"i": sub["day_index_from_oct1"].astype(int).tolist(), "twh": sub[c].round(2).tolist()}
    dec1 = hw[hw["month_day"] == "12-01"]
    lage["storage_dec1"] = [{"winter": f"{int(c.split('_')[1])}/{str(int(c.split('_')[1]) + 1)[2:]}", "twh": round(float(dec1[c].iloc[0]), 1)}
                            for c in wcols if len(dec1) and pd.notna(dec1[c].iloc[0])]

(OUT / "lage.json").write_text(json.dumps(clean(lage), ensure_ascii=False, separators=(",", ":")))
(OUT / "facts.json").write_text(json.dumps(clean(facts), ensure_ascii=False, separators=(",", ":")))
print("lage.json", round((OUT / "lage.json").stat().st_size / 1024), "KB")

# ---------------------------------------------------------------- model outputs (if present)
if (M / "gas_summary.json").exists():
    model = {"gas_summary": json.load(open(M / "gas_summary.json"))}
    fan = pd.read_csv(M / "gas_fan.csv")
    if "set" in fan.columns:  # headline fan: central supply, detrended replay set
        fan = fan[(fan["set"] == "full_detrended") & (fan["supply_case"] == "zentral")]
    model["gas_fan"] = fan[["date", "p5", "p25", "p50", "p75", "p95"]].to_dict("records")
    model["gas_replay_summary"] = pd.read_csv(M / "gas_replay_summary.csv").to_dict("records")
    bt = pd.read_csv(M / "gas_backtest.csv")
    model["gas_backtest"] = bt[bt["variant"].isin(["zentral_anchored", "pessimistisch_anchored"])][
        ["backtest", "variant", "date", "actual_fill_pct", "sim_fill_pct"]].to_dict("records")
    f = M / "gas_scenarios_daily.csv"
    if f.exists():
        sd = pd.read_csv(f)
        model["gas_scen"] = {
            sid: {"d": g["date"].tolist(), "fill": g["fill_pct"].round(2).tolist(), "unmet": g["unmet_gwh"].round(0).tolist(),
                  "demand": g["demand_gwh"].round(0).tolist(), "supply": g["net_supply_gwh"].round(0).tolist(),
                  "withdrawal": g["withdrawal_gwh"].round(0).tolist(), "t": g["t_degc"].round(1).tolist(),
                  "temp_case": g["temp_case"].iloc[0], "supply_case": g["supply_case"].iloc[0]}
            for sid, g in sd.groupby("scenario_id")
        }
    if (M / "power_summary.json").exists():
        model["power_summary"] = json.load(open(M / "power_summary.json"))
        for name in ["power_scenarios", "power_peak_temp", "power_resload_by_winter"]:
            f = M / f"{name}.csv"
            if f.exists():
                model[name] = pd.read_csv(f).to_dict("records")
    (OUT / "model.json").write_text(json.dumps(clean(model), ensure_ascii=False, separators=(",", ":")))
    print("model.json", round((OUT / "model.json").stat().st_size / 1024), "KB")

# ---------------------------------------------------------------- LNG (GIE ALSI)
if (P / "lng_summary.json").exists():
    lng = {"summary": json.load(open(P / "lng_summary.json"))}
    ws = pd.read_csv(P / "lng_winter_summary.csv")
    lng["winters"] = ws.to_dict("records")
    for reg in ["de", "eu"]:
        f = P / f"alsi_{reg}_daily.csv"
        if f.exists():
            a = pd.read_csv(f)
            a = a[a["date"] >= "2022-10-01"]
            lng[f"daily_{reg}"] = {"d": a["date"].tolist(), "sendout": a["sendout_gwh_d"].tolist(), "dtrs": a["dtrs_gwh_d"].tolist(), "inventory": a["lng_inventory_gwh"].tolist()}
    f = P / "alsi_de_facility_daily.csv"
    if f.exists():
        fa = pd.read_csv(f)
        fa = fa[fa["date"] >= "2025-10-01"]
        piv = fa.pivot_table(index="date", columns="facility", values="sendout_gwh_d", aggfunc="sum").sort_index()
        lng["terminals"] = {"d": piv.index.tolist(), **{c: piv[c].tolist() for c in piv.columns if piv[c].fillna(0).sum() > 0}}
    (OUT / "lng.json").write_text(json.dumps(clean(lng), ensure_ascii=False, separators=(",", ":")))
    print("lng.json", round((OUT / "lng.json").stat().st_size / 1024), "KB")
