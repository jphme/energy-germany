"""Fetch SMARD (Bundesnetzagentur) public chart data and build tidy CSVs.

Run:  cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_smard.py
Options: --skip-history  (skip the big hourly history since 2018, reuse cached raw chunks otherwise)

Source: https://www.smard.de/app/chart_data/{filter}/{region}/{filter}_{region}_{resolution}_{timestamp}.json
Filter IDs were verified against https://www.smard.de/app/chart_configuration/market_data_configuration.json
NOTE: the task brief had 4067/4069 swapped. SMARD: 4067 = Wind Onshore, 4069 = Steinkohle.
Units: quarterhour values are MWh per 15 min (x4 = MW); hour values MWh per hour (= MW);
day values MWh per day (generation/load) or mean EUR/MWh (price).
"""
import sys, json, time, datetime as dt, concurrent.futures as cf
from pathlib import Path
import numpy as np, pandas as pd, requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/smard"
OUT = ROOT / "data/processed"
RAW.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.smard.de/app/chart_data"
TZ = "Europe/Berlin"
NOW = pd.Timestamp.now(tz=TZ)
TODAY = NOW.normalize()
WIN_START = pd.Timestamp("2026-11-23", tz=TZ)  # window start required by the task
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "energy-situation-report/1.0 (research, public SMARD chart data)"

# ---- series catalogue: name -> (filter, region, kind) ; kind: mw (MWh/qh -> MW) | price
ACTUAL = {  # region DE
    "actual_load_mw": (410, "DE"), "actual_residual_mw": (4359, "DE"),
    "pumped_storage_consumption_mw": (4387, "DE"), "actual_load_incl_storage_mw": (5140, "DE"),
    "gen_lignite_mw": (1223, "DE"), "gen_hard_coal_mw": (4069, "DE"), "gen_gas_mw": (4071, "DE"),
    "gen_nuclear_mw": (1224, "DE"), "gen_pv_mw": (4068, "DE"), "gen_wind_onshore_mw": (4067, "DE"),
    "gen_wind_offshore_mw": (1225, "DE"), "gen_biomass_mw": (4066, "DE"), "gen_hydro_mw": (1226, "DE"),
    "gen_other_conventional_mw": (1227, "DE"), "gen_other_renewable_mw": (1228, "DE"),
    "gen_pumped_storage_mw": (4070, "DE"),
}
FORECAST = {  # region DE, day-ahead (and intraday) forecasts
    "forecast_load_mw": (411, "DE"), "forecast_residual_mw": (4362, "DE"),
    "forecast_gen_total_mw": (122, "DE"), "forecast_wind_onshore_mw": (123, "DE"),
    "forecast_wind_offshore_mw": (3791, "DE"), "forecast_pv_mw": (125, "DE"),
    "forecast_other_mw": (715, "DE"), "forecast_wind_pv_mw": (5097, "DE"),
    "forecast_intraday_pv_mw": (5126, "DE"), "forecast_intraday_wind_onshore_mw": (5127, "DE"),
    "forecast_intraday_wind_offshore_mw": (5128, "DE"), "forecast_intraday_wind_pv_mw": (5129, "DE"),
}
PRICES = {  # region DE-LU, EUR/MWh
    "price_dayahead_de_lu_eur_mwh": 4169, "price_dayahead_at_eur_mwh": 4170, "price_dayahead_be_eur_mwh": 4996,
    "price_dayahead_dk1_eur_mwh": 252, "price_dayahead_dk2_eur_mwh": 253, "price_dayahead_fr_eur_mwh": 254,
    "price_dayahead_it_north_eur_mwh": 255, "price_dayahead_nl_eur_mwh": 256, "price_dayahead_no2_eur_mwh": 4997,
    "price_dayahead_pl_eur_mwh": 257, "price_dayahead_se4_eur_mwh": 258, "price_dayahead_ch_eur_mwh": 259,
    "price_dayahead_si_eur_mwh": 260, "price_dayahead_cz_eur_mwh": 261, "price_dayahead_hu_eur_mwh": 262,
    "price_neighbours_avg_eur_mwh": 5078, "price_imbalance_eur_mwh": 4382,
}
# commercial exchange (scheduled), region DE-LU bidding zone
NB = ["dk1", "dk2", "fr", "nl", "pl", "se4", "ch", "cz", "at", "be", "no2"]
COM_EXP = dict(zip(NB, [4486, 4487, 4488, 4489, 4490, 4491, 4492, 4493, 4494, 4706, 4718]))
COM_IMP = dict(zip(NB, [4504, 4505, 4506, 4507, 4508, 4509, 4510, 4511, 4512, 4708, 4720]))
# physical flows, region DE (country level)
PNB = ["dk", "fr", "lu", "nl", "at", "pl", "se", "ch", "cz", "be", "no"]
PHY_EXP = dict(zip(PNB, [4736, 4737, 4738, 4739, 4740, 4741, 4742, 4743, 4744, 4992, 4988]))
PHY_IMP = dict(zip(PNB, [4880, 4881, 4882, 4883, 4884, 4885, 4886, 4887, 4888, 4994, 4990]))
NET = {"commercial_net_export_total_mw": (4629, "DE-LU"), "physical_net_export_total_mw": (4963, "DE")}

_log = []
def log(*a):
    s = " ".join(str(x) for x in a); print(s); _log.append(s)

def _get_json(url, tries=4):
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=40)
            if r.status_code == 200: return r.json()
            if r.status_code == 404: return None
        except requests.RequestException:
            pass
        time.sleep(1.5 * (i + 1))
    return None

_index_cache = {}
def index(f, r, res):
    k = (f, r, res)
    if k not in _index_cache:
        j = _get_json(f"{BASE}/{f}/{r}/index_{res}.json")
        _index_cache[k] = (j or {}).get("timestamps", [])
    return _index_cache[k]

def fetch_chunk(f, r, res, ts):
    p = RAW / f"{f}_{r}_{res}_{ts}.json"
    fresh = (NOW.timestamp() * 1000 - ts) < 15 * 86400 * 1000  # re-download recent chunks
    if p.exists() and not fresh:
        return json.loads(p.read_text())
    j = _get_json(f"{BASE}/{f}/{r}/{f}_{r}_{res}_{ts}.json")
    if j is not None:
        p.write_text(json.dumps(j))
    return j

def fetch_series(f, r, res, start):
    """Return pd.Series (UTC index) of raw values for [start, now+future)."""
    span = {"quarterhour": 8, "hour": 8, "day": 367}[res] * 86400 * 1000
    s_ms = int(start.timestamp() * 1000)
    chunks = [t for t in index(f, r, res) if t + span > s_ms]
    pts = []
    for t in chunks:
        j = fetch_chunk(f, r, res, t)
        if j: pts += [(a, b) for a, b in j["series"] if b is not None and a >= s_ms]
    if not pts:
        log(f"WARNING: no data for filter={f} region={r} res={res}")
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    ser = pd.Series({pd.Timestamp(a, unit="ms", tz="UTC"): b for a, b in pts}).sort_index()
    return ser[~ser.index.duplicated()]

def fetch_many(spec, res, start, workers=8):
    """spec: name -> (filter, region). returns DataFrame (UTC index)."""
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {n: ex.submit(fetch_series, f, r, res, start) for n, (f, r) in spec.items()}
        return pd.DataFrame({n: fu.result() for n, fu in futs.items()})

def to_local_iso(idx):
    return pd.Index([t.tz_convert(TZ).isoformat() for t in idx], name="timestamp_berlin")

def save(df, name, idx_name="timestamp_berlin"):
    d = df.copy(); d.index = to_local_iso(df.index)
    d = d.round(3); d.to_csv(OUT / name, encoding="utf-8")
    return d

def verify(df, name):
    nan = df.isna().mean().mean()
    log(f"[{name}] rows={len(df)} cols={df.shape[1]} min={df.index.min().tz_convert(TZ)} max={df.index.max().tz_convert(TZ)} NaN-share={nan:.3f}")

def qh_to_hourly(df_mwh_qh, mode="mw"):
    """15-min MWh -> hourly mean MW (needs all 4 quarter hours, else NaN)."""
    mw = df_mwh_qh * 4.0
    g = mw.resample("1h")
    out = g.mean(); out[g.count() < 4] = np.nan
    return out

# ===================================================================== window data (quarter-hour)
def build_window():
    log("== fetching window data from", WIN_START)
    act = fetch_many(ACTUAL, "quarterhour", WIN_START)
    fc = fetch_many(FORECAST, "quarterhour", WIN_START)
    pr = fetch_many({k: (v, "DE-LU") for k, v in PRICES.items()}, "quarterhour", WIN_START)
    cexp = fetch_many({f"commercial_export_{k}_mw": (v, "DE-LU") for k, v in COM_EXP.items()}, "quarterhour", WIN_START)
    cimp = fetch_many({f"commercial_import_{k}_mw": (v, "DE-LU") for k, v in COM_IMP.items()}, "quarterhour", WIN_START)
    pexp = fetch_many({f"physical_export_{k}_mw": (v, "DE") for k, v in PHY_EXP.items()}, "quarterhour", WIN_START)
    pimp = fetch_many({f"physical_import_{k}_mw": (v, "DE") for k, v in PHY_IMP.items()}, "quarterhour", WIN_START)
    net = fetch_many(NET, "quarterhour", WIN_START)

    # --- forecast vs actual (15-min and hourly)
    pairs = [("load", "forecast_load_mw", "actual_load_mw"), ("residual", "forecast_residual_mw", "actual_residual_mw"),
             ("wind_onshore", "forecast_wind_onshore_mw", "gen_wind_onshore_mw"),
             ("wind_offshore", "forecast_wind_offshore_mw", "gen_wind_offshore_mw"),
             ("pv", "forecast_pv_mw", "gen_pv_mw")]
    fa_cols = {"actual_load_mw": "actual_load_mw", "actual_residual_mw": "actual_residual_mw",
               "gen_wind_onshore_mw": "actual_wind_onshore_mw", "gen_wind_offshore_mw": "actual_wind_offshore_mw",
               "gen_pv_mw": "actual_pv_mw"}
    fa_qh = pd.concat([fc, act[list(fa_cols)].rename(columns=fa_cols)], axis=1).sort_index() * 4.0
    fa_qh["actual_wind_pv_mw"] = fa_qh["actual_wind_onshore_mw"] + fa_qh["actual_wind_offshore_mw"] + fa_qh["actual_pv_mw"]
    order = ["forecast_load_mw", "actual_load_mw", "forecast_residual_mw", "actual_residual_mw",
             "forecast_wind_onshore_mw", "actual_wind_onshore_mw", "forecast_wind_offshore_mw", "actual_wind_offshore_mw",
             "forecast_pv_mw", "actual_pv_mw", "forecast_wind_pv_mw", "actual_wind_pv_mw", "forecast_gen_total_mw",
             "forecast_other_mw", "forecast_intraday_pv_mw", "forecast_intraday_wind_onshore_mw",
             "forecast_intraday_wind_offshore_mw", "forecast_intraday_wind_pv_mw"]
    fa_qh = fa_qh[order]
    fa_h = qh_to_hourly(fa_qh / 4.0)[order]
    for d, n in [(fa_qh, "smard_forecast_vs_actual_15min.csv"), (fa_h, "smard_forecast_vs_actual.csv")]:
        verify(d, n); save(d, n)

    # --- generation hourly
    gen = qh_to_hourly(act)
    gen["gen_wind_total_mw"] = gen["gen_wind_onshore_mw"] + gen["gen_wind_offshore_mw"]
    gen["gen_renewable_total_mw"] = gen[["gen_wind_total_mw", "gen_pv_mw", "gen_biomass_mw", "gen_hydro_mw", "gen_other_renewable_mw"]].sum(axis=1, min_count=5)
    gen["gen_fossil_total_mw"] = gen[["gen_lignite_mw", "gen_hard_coal_mw", "gen_gas_mw", "gen_other_conventional_mw"]].sum(axis=1, min_count=4)
    gen = gen.dropna(how="all")
    verify(gen, "smard_generation_hourly.csv"); save(gen, "smard_generation_hourly.csv")

    # --- prices
    pr_h = pr.resample("1h").mean()
    pr_h["price_dayahead_de_lu_min_15min_eur_mwh"] = pr["price_dayahead_de_lu_eur_mwh"].resample("1h").min()
    pr_h["price_dayahead_de_lu_max_15min_eur_mwh"] = pr["price_dayahead_de_lu_eur_mwh"].resample("1h").max()
    pr_h = pr_h.dropna(how="all")
    verify(pr_h, "smard_price_dayahead.csv"); save(pr_h, "smard_price_dayahead.csv")
    verify(pr[["price_dayahead_de_lu_eur_mwh"]].dropna(), "smard_price_dayahead_15min.csv")
    save(pr[["price_dayahead_de_lu_eur_mwh", "price_imbalance_eur_mwh"]].dropna(how="all"), "smard_price_dayahead_15min.csv")

    # --- crossborder
    cb = pd.concat([qh_to_hourly(x) for x in (cexp, cimp, pexp, pimp, net)], axis=1)
    # SMARD reports import series as NEGATIVE values (flow convention); store imports as positive MW.
    imp_cols = [c for c in cb.columns if "_import_" in c]
    assert (cb[imp_cols].max().max() <= 1e-9), "unexpected positive import values"
    cb[imp_cols] = -cb[imp_cols]
    for k in NB:
        cb[f"commercial_net_export_{k}_mw"] = cb[f"commercial_export_{k}_mw"] - cb[f"commercial_import_{k}_mw"]
    for k in PNB:
        cb[f"physical_net_export_{k}_mw"] = cb[f"physical_export_{k}_mw"] - cb[f"physical_import_{k}_mw"]
    cb["commercial_export_sum_mw"] = cb[[f"commercial_export_{k}_mw" for k in NB]].sum(axis=1, skipna=False)
    cb["commercial_import_sum_mw"] = cb[[f"commercial_import_{k}_mw" for k in NB]].sum(axis=1, skipna=False)
    cb["physical_export_sum_mw"] = cb[[f"physical_export_{k}_mw" for k in PNB]].sum(axis=1, skipna=False)
    cb["physical_import_sum_mw"] = cb[[f"physical_import_{k}_mw" for k in PNB]].sum(axis=1, skipna=False)
    cb = cb.dropna(how="all")
    verify(cb, "smard_crossborder.csv"); save(cb, "smard_crossborder.csv")
    return fa_h, fa_qh, gen, pr_h, cb

# ===================================================================== forecast error summary
def forecast_errors(fa_h):
    rows = []
    for lab, lo, hi in [("last_7_full_days", 7, 0), ("previous_7_days", 14, 7)]:
        a0, a1 = TODAY - pd.Timedelta(days=lo), TODAY - pd.Timedelta(days=hi)
        wk = fa_h.loc[(fa_h.index >= a0.tz_convert("UTC")) & (fa_h.index < a1.tz_convert("UTC"))]
        for n, f, a in [("load", "forecast_load_mw", "actual_load_mw"), ("residual_load", "forecast_residual_mw", "actual_residual_mw"),
                        ("wind_onshore", "forecast_wind_onshore_mw", "actual_wind_onshore_mw"),
                        ("wind_offshore", "forecast_wind_offshore_mw", "actual_wind_offshore_mw"),
                        ("pv", "forecast_pv_mw", "actual_pv_mw"), ("wind_plus_pv", "forecast_wind_pv_mw", "actual_wind_pv_mw")]:
            d = wk[[f, a]].dropna()
            if d.empty: continue
            e = d[f] - d[a]   # bias < 0: forecast below actual
            rows.append(dict(period=lab, series=n, window=f"{a0.date()}..{(a1 - pd.Timedelta(days=1)).date()}", hours=len(d),
                             mae_mw=e.abs().mean(), bias_forecast_minus_actual_mw=e.mean(), rmse_mw=np.sqrt((e ** 2).mean()),
                             mean_actual_mw=d[a].mean(), mae_pct_of_mean_actual=100 * e.abs().mean() / d[a].mean(),
                             max_abs_error_mw=e.abs().max()))
    df = pd.DataFrame(rows).round(2)
    df.to_csv(OUT / "smard_forecast_error_summary.csv", index=False)
    log("Forecast errors (hourly, day-ahead forecast vs actual):\n" + df.to_string(index=False))
    return df

# ===================================================================== history
def build_history(skip=False):
    start_h = pd.Timestamp("2017-12-31", tz=TZ)
    log("== daily generation history (day resolution)")
    dgen = fetch_many({k.replace("_mw", "_mwh"): v for k, v in ACTUAL.items() if k.startswith("gen_")}, "day", start_h)
    dload = fetch_many({"load_total_mwh": (410, "DE"), "residual_load_mwh": (4359, "DE"), "pumped_storage_consumption_mwh": (4387, "DE")}, "day", start_h)
    dprice = fetch_many({"price_dayahead_mean_eur_mwh": (4169, "DE-LU")}, "day", start_h)
    d = pd.concat([dload, dgen, dprice], axis=1)
    d.index = d.index.tz_convert(TZ).normalize().tz_localize(None) if False else d.index.tz_convert(TZ)
    d.index = pd.DatetimeIndex([t.date() for t in d.index], name="date")
    # drop an incomplete current day
    d = d[d.index < pd.Timestamp(TODAY.date())]
    hrs = pd.Series([ (pd.Timestamp(x, tz=TZ) + pd.Timedelta(days=1)).tz_convert("UTC").value - pd.Timestamp(x, tz=TZ).tz_convert("UTC").value for x in d.index], index=d.index) / 3.6e12
    for c in [c for c in d.columns if c.endswith("_mwh") and c != "price_dayahead_mean_eur_mwh"]:
        d[c.replace("_mwh", "_mean_mw")] = d[c] / hrs
    log("== hourly history for peaks/minima (hour resolution)", "(cached raw chunks reused)")
    hh = fetch_many({"load": (410, "DE"), "res": (4359, "DE"), "price": (4169, "DE-LU")}, "hour", start_h, workers=10)
    hh.index = hh.index.tz_convert(TZ)
    day = pd.DatetimeIndex([t.date() for t in hh.index])
    g = hh.groupby(day)
    ex = pd.DataFrame({"load_peak_mw": g["load"].max(), "load_min_mw": g["load"].min(),
                       "residual_load_peak_mw": g["res"].max(), "residual_load_min_mw": g["res"].min(),
                       "price_dayahead_max_eur_mwh": g["price"].max(), "price_dayahead_min_eur_mwh": g["price"].min(),
                       "hours_with_data": g["load"].count()})
    ex.index.name = "date"
    d = d.join(ex)
    d = d[(d.index < pd.Timestamp(TODAY.date())) & (d.index >= pd.Timestamp('2018-01-01'))].dropna(how="all")
    d = d.round(3); d.to_csv(OUT / "smard_load_daily_history.csv", encoding="utf-8")
    log(f"[smard_load_daily_history.csv] rows={len(d)} {d.index.min()}..{d.index.max()} NaN-share={d.isna().mean().mean():.3f}")
    return d, hh

def winter_comparison(d):
    """Season-to-date (1 Nov..same day-of-year as yesterday) and full winter (Nov..Mar) per winter."""
    rows = []
    d = d.copy(); d.index = pd.to_datetime(d.index)
    y = TODAY.date() - dt.timedelta(days=1)
    for yr in range(2018, TODAY.year + 1):
        if yr == 2018 and False: continue
        s = pd.Timestamp(yr, 11, 1)
        for lab, e in [("to_date_Nov1_Dec%d" % y.day, pd.Timestamp(yr, y.month, y.day)), ("full_Nov_Mar", pd.Timestamp(yr + 1, 3, 31))]:
            w = d.loc[s:e]
            if len(w) < 20: continue
            if lab == "full_Nov_Mar" and e > pd.Timestamp(y): continue
            rows.append(dict(winter=f"{yr}/{str(yr + 1)[2:]}", period=lab, days=len(w),
                             load_peak_mw=w["load_peak_mw"].max(), load_mean_mw=w["load_total_mean_mw"].mean(),
                             residual_peak_mw=w["residual_load_peak_mw"].max(), residual_min_mw=w["residual_load_min_mw"].min(),
                             residual_mean_mw=w["residual_load_mean_mw"].mean(),
                             wind_mean_mw=(w["gen_wind_onshore_mean_mw"] + w["gen_wind_offshore_mean_mw"]).mean(),
                             pv_mean_mw=w["gen_pv_mean_mw"].mean(), gas_mean_mw=w["gen_gas_mean_mw"].mean(),
                             lignite_mean_mw=w["gen_lignite_mean_mw"].mean(), hard_coal_mean_mw=w["gen_hard_coal_mean_mw"].mean(),
                             price_mean_eur_mwh=w["price_dayahead_mean_eur_mwh"].mean(), price_max_eur_mwh=w["price_dayahead_max_eur_mwh"].max(),
                             price_min_eur_mwh=w["price_dayahead_min_eur_mwh"].min(),
                             days_wind_below_5gw=int(((w["gen_wind_onshore_mean_mw"] + w["gen_wind_offshore_mean_mw"]) < 5000).sum())))
    df = pd.DataFrame(rows).round(1)
    df.to_csv(OUT / "smard_winter_comparison.csv", index=False)
    log("Winter comparison:\n" + df.to_string(index=False))
    return df

def build_winter_hourly(first_winter=2023):
    """Hourly load, generation by source and physical net export for Nov-Feb of winters first_winter/..+1 up to now.
    Used by model/power_model.py (demonstrated availability per technology in winter evening peaks).
    Output: data/processed/smard_winter_hourly.csv (MW; hour start, Europe/Berlin)."""
    spec = {k: v for k, v in ACTUAL.items()}
    spec["physical_net_export_mw"] = (4963, "DE")
    spec["price_dayahead_eur_mwh"] = (4169, "DE-LU")
    start = pd.Timestamp(f"{first_winter}-10-30", tz=TZ)
    log("== hourly winter data since", start)
    df = fetch_many(spec, "hour", start, workers=10)
    df.index = df.index.tz_convert(TZ)
    df = df[df.index.month.isin([11, 12, 1, 2]) | ((df.index.month == 10) & (df.index.day >= 30))]
    df = df.dropna(how="all")
    verify(df.tz_convert("UTC"), "smard_winter_hourly.csv")
    d = df.round(3); d.index = [t.isoformat() for t in d.index]
    d.index.name = "timestamp_berlin"
    d.to_csv(OUT / "smard_winter_hourly.csv", encoding="utf-8")

def main():
    if "--winter-hourly" in sys.argv:
        build_winter_hourly()
        return
    skip = "--skip-history" in sys.argv
    fa_h, fa_qh, gen, pr_h, cb = build_window()
    forecast_errors(fa_h)
    if not skip:
        d, hh = build_history()
        winter_comparison(d)
    (OUT / "smard_fetch_log.txt").write_text("\n".join(_log), encoding="utf-8")

if __name__ == "__main__":
    main()
