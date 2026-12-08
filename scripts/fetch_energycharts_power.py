#!/usr/bin/env python3
"""Fetch German net public power data from the Energy-Charts API (Fraunhofer ISE).

Source: https://api.energy-charts.info (public, no key). Re-runnable; history chunks
that lie fully in the past are cached in data/raw/energycharts/ (use --refresh to refetch).
"""
import argparse, json, re, sys, time
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "energycharts"
OUT = ROOT / "data" / "processed"
BASE = "https://api.energy-charts.info"
TZ = ZoneInfo("Europe/Berlin")
NOW = datetime.now(TZ)
TODAY = NOW.date()
RAW.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "energy-situation-report/1.0 (research script)"
REFRESH = False
LOG = []  # attempted URLs and outcome


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s


def get(endpoint, params, rawname, cache_ok=False):
    path = RAW / rawname
    if cache_ok and path.exists() and not REFRESH:
        return json.loads(path.read_text())
    url = f"{BASE}{endpoint}"
    time.sleep(0.5)
    for attempt in range(4):
        try:
            r = SESSION.get(url, params=params, timeout=120)
            LOG.append((r.url, r.status_code))
            if r.status_code == 200:
                path.write_text(r.text)
                return r.json()
            print(f"  HTTP {r.status_code} for {r.url}", file=sys.stderr)
            if r.status_code in (400, 404, 422):
                return None
        except requests.RequestException as e:
            print(f"  error {e} for {url}", file=sys.stderr)
        time.sleep(2 * (attempt + 1))
    return None


def unit_for(name):
    return "pct" if "share" in name.lower() else "mw"


def to_wide(js):
    """API json -> wide DataFrame indexed by Berlin timestamp, columns <slug>_mw / _pct."""
    idx = pd.to_datetime(js["unix_seconds"], unit="s", utc=True).tz_convert(TZ)
    cols = {}
    for pt in js["production_types"]:
        name = pt["name"]
        cols[f"{slug(name)}_{unit_for(name)}"] = pd.Series(pt["data"], index=idx, dtype="float64")
    df = pd.DataFrame(cols)
    df.index.name = "timestamp"
    return df[~df.index.duplicated()].sort_index()


def fmt_ts(df):
    df = df.copy()
    df.index = df.index.map(lambda t: t.isoformat())
    return df


def report(name, df):
    print(f"[{name}] rows={len(df)} min={df.index.min()} max={df.index.max()} "
          f"NaN share={df.isna().mean().mean():.3%}")


def fetch_range(endpoint, start, end, tag, cache_ok):
    """Fetch [start,end] dates (inclusive) in monthly chunks; returns wide frame."""
    frames = []
    cur = start
    while cur <= end:
        nxt = min((cur.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1), end)
        past = nxt < TODAY - timedelta(days=3)
        js = get(endpoint, {"country": "de", "start": cur.isoformat(), "end": nxt.isoformat()},
                 f"{tag}_{cur.isoformat()}_{nxt.isoformat()}.json", cache_ok=cache_ok and past)
        if js is None:
            print(f"  FAILED chunk {tag} {cur}..{nxt}", file=sys.stderr)
        else:
            frames.append(to_wide(js))
        cur = nxt + timedelta(days=1)
    df = pd.concat(frames).sort_index()
    return df[~df.index.duplicated(keep="last")]


GEN_TYPES = ["hydro_run_of_river", "biomass", "fossil_brown_coal_lignite", "fossil_hard_coal",
             "fossil_oil", "fossil_coal_derived_gas", "fossil_gas", "geothermal",
             "hydro_water_reservoir", "hydro_pumped_storage", "others", "waste",
             "wind_offshore", "wind_onshore", "solar", "nuclear"]
FOSSIL = {"fossil_brown_coal_lignite": "Fossil brown coal / lignite",
          "fossil_hard_coal": "Fossil hard coal", "fossil_gas": "Fossil gas"}


def long_format(df):
    l = df.reset_index().melt(id_vars="timestamp", var_name="series", value_name="value")
    l["unit"] = l["series"].str.extract(r"_(mw|pct)$")[0]
    l["production_type"] = l["series"].str.replace(r"_(mw|pct)$", "", regex=True)
    l["timestamp"] = l["timestamp"].map(lambda t: t.isoformat())
    return l[["timestamp", "production_type", "unit", "value"]]


# ---------------------------------------------------------------- 1) + 3) current weeks
def current_power():
    mon = TODAY - timedelta(days=TODAY.weekday())
    start = mon - timedelta(days=14)  # = 2026-11-23 for 2026-12-08
    out = {}
    for ep, tag, fn in [("/public_power", "public_power", "ec_power_15min"),
                        ("/total_power", "total_power", "ec_total_power_15min")]:
        js = get(ep, {"country": "de", "start": start.isoformat(), "end": TODAY.isoformat()},
                 f"{tag}_current_{start.isoformat()}.json")
        if js is None:
            print(f"FAILED {ep}"); continue
        df = to_wide(js)
        # drop trailing all-NaN future rows
        last = df.dropna(how="all").index.max()
        df = df.loc[:last]
        report(fn, df)
        fmt_ts(df).to_csv(OUT / f"{fn}.csv")
        if tag == "public_power":
            long_format(df).to_csv(OUT / "ec_power_15min_long.csv", index=False)
        out[tag] = df
    return out, mon


# ---------------------------------------------------------------- 2) forecasts
def forecasts(mon):
    rows = []
    start = (mon - timedelta(days=14)).isoformat()
    end = (TODAY + timedelta(days=7)).isoformat()
    combos = [(t, f) for t in ["solar", "wind_onshore", "wind_offshore"]
              for f in ["current", "intraday", "day-ahead"]] + [("load", "day-ahead")]
    for t, f in combos:
        js = get("/public_power_forecast", {"country": "de", "production_type": t, "forecast_type": f,
                                            "start": start, "end": end}, f"forecast_{t}_{f}.json")
        if js is None or not js.get("unix_seconds"):
            print(f"  no forecast data for {t}/{f}"); continue
        idx = pd.to_datetime(js["unix_seconds"], unit="s", utc=True).tz_convert(TZ)
        s = pd.DataFrame({"timestamp": [i.isoformat() for i in idx], "production_type": t,
                          "forecast_type": f, "forecast_mw": js["forecast_values"]})
        rows.append(s)
    if rows:
        d = pd.concat(rows, ignore_index=True)
        d.to_csv(OUT / "ec_power_forecast.csv", index=False)
        print(f"[ec_power_forecast] rows={len(d)} min={d.timestamp.min()} max={d.timestamp.max()} "
              f"NaN={d.forecast_mw.isna().mean():.2%}")
        print(d.groupby(["production_type", "forecast_type"]).timestamp.agg(["count", "min", "max"]))
        return d


# ---------------------------------------------------------------- 4) installed
def installed():
    js = get("/installed_power", {"country": "de", "time_step": "yearly"}, "installed_power_yearly.json")
    if js is None:
        return None
    rows = {"year": [int(str(t)[:4]) for t in js["time"]]}
    for pt in js["production_types"]:
        rows[f"{slug(pt['name'])}_{'gwh' if 'capacity' in pt['name'] else 'gw'}"] = pt["data"]  # API delivers GW (battery capacity: GWh)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "ec_installed_power.csv", index=False)
    print(f"[ec_installed_power] rows={len(df)} years={df.year.min()}-{df.year.max()}")
    print(df.tail(4).T.to_string())
    return df


# ---------------------------------------------------------------- 5) history
def history(current):
    frames = []
    for y in range(2021, 2026):  # winters 2021/22 .. 2025/26: Oct y .. Mar y+1
        df = fetch_range("/public_power", date(y, 10, 1), date(y + 1, 3, 31), "hist_public_power", True)
        frames.append(df)
        print(f"  hist winter {y}/{y+1}: rows={len(df)}")
    cur = fetch_range("/public_power", date(2026, 10, 1), TODAY, "hist_public_power", True)
    frames.append(cur)
    allp = pd.concat(frames).sort_index()
    allp = allp[~allp.index.duplicated(keep="last")]
    allp = allp.dropna(how="all")
    energy_cols = [c for c in allp.columns if c.endswith("_mw")]
    pct_cols = [c for c in allp.columns if c.endswith("_pct")]

    def agg(g):
        e = (g[energy_cols].sum(min_count=1) * 0.25 / 1000).rename(lambda c: c[:-3] + "_gwh")
        p = g[pct_cols].mean().rename(lambda c: c[:-4] + "_mean_pct")
        out = pd.concat([e, p])
        out["n_intervals"] = g[energy_cols[0]].notna().sum()
        # peak/min stats useful for stress comparisons
        out["load_peak_mw"] = g["load_mw"].max()
        out["residual_load_min_mw"] = g["residual_load_mw"].min()
        ws = g[["wind_onshore_mw", "wind_offshore_mw", "solar_mw"]].sum(axis=1, min_count=3)
        out["wind_solar_min_mw"] = ws.min()
        return out

    d = allp.copy()
    d["date"] = d.index.map(lambda t: t.date())
    daily = d.groupby("date").apply(lambda g: agg(g), include_groups=False)
    daily.index = pd.to_datetime(daily.index)
    daily["expected_intervals"] = [
        int((pd.Timestamp(i).tz_localize(TZ) + pd.Timedelta(days=1) - pd.Timestamp(i).tz_localize(TZ)) / pd.Timedelta(minutes=15))
        for i in daily.index]
    daily["complete_day"] = daily.n_intervals >= daily.expected_intervals - 1
    daily.insert(0, "winter", [f"{i.year}/{str(i.year+1)[2:]}" if i.month >= 7 else f"{i.year-1}/{str(i.year)[2:]}" for i in daily.index])
    daily.insert(1, "days_since_nov23", [(i - pd.Timestamp(i.year if i.month >= 7 else i.year - 1, 11, 23)).days for i in daily.index])
    daily.index.name = "date"
    # requested comparison window: Nov 23 - Dec 31 for 2021..2026
    win = daily[[(i.month == 11 and i.day >= 23) or (i.month == 12) for i in daily.index]]
    win.to_csv(OUT / "ec_power_daily_history.csv")
    daily.to_csv(OUT / "ec_power_daily_all_oct_mar.csv")
    report("ec_power_daily_history", win.set_index(win.index.astype(str)))
    # monthly Oct-Mar totals
    m = daily.copy()
    m["month"] = m.index.to_period("M").astype(str)
    gw = [c for c in m.columns if c.endswith("_gwh")]
    mp = [c for c in m.columns if c.endswith("_mean_pct")]
    mon = m.groupby(["winter", "month"]).agg({**{c: "sum" for c in gw}, **{c: "mean" for c in mp},
                                              "n_intervals": "sum", "load_peak_mw": "max",
                                              "residual_load_min_mw": "min", "wind_solar_min_mw": "min"})
    mon["days_with_data"] = m.groupby(["winter", "month"]).size()
    mon["days_in_month"] = [pd.Period(i[1]).days_in_month for i in mon.index]
    mon.to_csv(OUT / "ec_power_monthly_history.csv")
    print(f"[ec_power_monthly_history] rows={len(mon)}")
    return allp


# ---------------------------------------------------------------- 6) summary
def week_summary(df, inst, mon):
    last_inst_year = inst.dropna(subset=["fossil_gas_gw"]).year.max() if inst is not None else None
    cap = {}
    if inst is not None:
        row = inst[inst.year == last_inst_year].iloc[0]
        cap = {k: float(row[f"{slug(v)}_gw"]) * 1000 for k, v in FOSSIL.items()}  # GW -> MW
    weeks = {"week_before_last": (mon - timedelta(days=14), mon - timedelta(days=8)),
             "last_week": (mon - timedelta(days=7), mon - timedelta(days=1)),
             "this_week_to_date": (mon, TODAY)}
    res = {"generated_at": NOW.isoformat(), "timezone": "Europe/Berlin",
           "installed_capacity_year": int(last_inst_year) if last_inst_year else None,
           "installed_capacity_mw": cap,
           "notes": ["Shares are of net public generation (sum of generation types, incl. pumped storage generation, excl. imports).",
                     "Installed capacity (Energy-Charts) includes plants in reserve/standby, so utilization is a lower bound for market-active fleet.",
                     "Cross border trading: positive = net import to Germany (verify in data)."], "weeks": {}}
    hourly_rows = []
    for name, (a, b) in weeks.items():
        w = df.loc[pd.Timestamp(a).tz_localize(TZ): pd.Timestamp(b).tz_localize(TZ) + pd.Timedelta(days=1) - pd.Timedelta(minutes=1)].dropna(how="all")
        gcols = [f"{t}_mw" for t in GEN_TYPES if f"{t}_mw" in w.columns]
        gen_gwh = (w[gcols].sum() * 0.25 / 1000)
        tot = gen_gwh.sum()
        r = {"start": w.index.min().isoformat(), "end": w.index.max().isoformat(), "n_intervals": int(len(w)),
             "generation_total_gwh": round(float(tot), 1),
             "generation_gwh": {k[:-3]: round(float(v), 1) for k, v in gen_gwh.items()},
             "share_of_generation_pct": {k[:-3]: round(float(v / tot * 100), 2) for k, v in gen_gwh.items()},
             "load_total_gwh": round(float(w.load_mw.sum() * 0.25 / 1000), 1),
             "cross_border_net_gwh": round(float(w.cross_border_electricity_trading_mw.sum() * 0.25 / 1000), 1),
             "pumped_storage_consumption_gwh": round(float(w.hydro_pumped_storage_consumption_mw.sum() * 0.25 / 1000), 1),
             "renewable_share_of_load_mean_pct": round(float(w.renewable_share_of_load_pct.mean()), 1),
             "renewable_share_of_generation_mean_pct": round(float(w.renewable_share_of_generation_pct.mean()), 1)}
        pk = w.load_mw.idxmax(); r["peak_load_mw"] = round(float(w.load_mw.max())); r["peak_load_at"] = pk.isoformat()
        mn = w.load_mw.idxmin(); r["min_load_mw"] = round(float(w.load_mw.min())); r["min_load_at"] = mn.isoformat()
        rl = w.residual_load_mw.idxmin(); r["min_residual_load_mw"] = round(float(w.residual_load_mw.min())); r["min_residual_load_at"] = rl.isoformat()
        rx = w.residual_load_mw.idxmax(); r["max_residual_load_mw"] = round(float(w.residual_load_mw.max())); r["max_residual_load_at"] = rx.isoformat()
        # hourly means
        h = w.resample("1h").mean()
        cnt = w.load_mw.resample("1h").count()
        h = h[cnt >= 4]
        ws = h[["wind_onshore_mw", "wind_offshore_mw", "solar_mw"]].sum(axis=1, min_count=3)
        dark = ws[ws < 10000]
        r["wind_solar_mean_mw"] = round(float(ws.mean()))
        r["wind_solar_min_hourly_mw"] = round(float(ws.min())); r["wind_solar_min_at"] = ws.idxmin().isoformat()
        r["dunkelflaute_hours_wind_solar_lt_10gw"] = int(len(dark))
        r["hours_evaluated"] = int(len(ws))
        # contiguous runs
        runs, cur = [], None
        for t in ws.index:
            if ws[t] < 10000:
                if cur and t - cur[1] == pd.Timedelta(hours=1): cur[1] = t
                else:
                    if cur: runs.append(cur)
                    cur = [t, t]
            else:
                if cur: runs.append(cur); cur = None
        if cur: runs.append(cur)
        r["dunkelflaute_runs"] = [{"start": a_.isoformat(), "end": b_.isoformat(), "hours": int((b_ - a_) / pd.Timedelta(hours=1)) + 1} for a_, b_ in runs]
        r["longest_dunkelflaute_run_hours"] = max([x["hours"] for x in r["dunkelflaute_runs"]], default=0)
        # fossil
        r["fossil"] = {}
        for k in FOSSIL:
            c = f"{k}_mw"
            s = w[c]; hs = h[c]
            util = hs / cap[k] if k in cap else hs * np.nan
            info = {"max_output_mw": round(float(s.max())), "max_output_at": s.idxmax().isoformat(),
                    "mean_output_mw": round(float(s.mean())), "min_output_mw": round(float(s.min())),
                    "energy_gwh": round(float(s.sum() * 0.25 / 1000), 1),
                    "mean_utilization_pct": round(float(util.mean() * 100), 1),
                    "max_hourly_utilization_pct": round(float(util.max() * 100), 1),
                    "hours_above_50pct_of_week_max": int((hs > 0.5 * hs.max()).sum()),
                    "mean_output_by_hour_of_day_mw": {int(i): round(float(v)) for i, v in hs.groupby(hs.index.hour).mean().items()},
                    "mean_utilization_by_hour_of_day_pct": {int(i): round(float(v * 100), 1) for i, v in util.groupby(util.index.hour).mean().items()},
                    "daily_mean_utilization_pct": {str(i.date()): round(float(v * 100), 1) for i, v in util.resample("1D").mean().items()}}
            r["fossil"][k] = info
            for t, v in hs.items():
                hourly_rows.append((name, t.isoformat(), k, float(v), float(util[t]) * 100 if k in cap else np.nan))
        res["weeks"][name] = r
    # price/other: also top-level comparison last vs this
    pd.DataFrame(hourly_rows, columns=["week", "timestamp", "fuel", "output_mw", "utilization_pct"]).to_csv(
        OUT / "ec_fossil_utilization_hourly.csv", index=False)
    (OUT / "ec_week_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("[ec_week_summary.json] written")
    return res


def main():
    global REFRESH
    ap = argparse.ArgumentParser(); ap.add_argument("--refresh", action="store_true")
    REFRESH = ap.parse_args().refresh
    print("now:", NOW.isoformat())
    cur, mon = current_power()
    forecasts(mon)
    inst = installed()
    history(cur.get("public_power"))
    if "public_power" in cur:
        week_summary(cur["public_power"], inst, mon)
    (RAW / "_request_log.json").write_text(json.dumps(LOG, indent=0))
    print(f"{len(LOG)} requests made")


if __name__ == "__main__":
    main()
