"""Fetch German gas storage, consumption, import/export data from public sources.

Sources (no API keys):
  * Bundesnetzagentur "Aktuelle Lage Gasversorgung" CSV exports (storage fill %, imports, exports,
    LNG utilisation, production, consumption, temperature)
  * Bundesnetzagentur situation text (TWh anchor for working gas volume)
  * Eurostat nrg_stk_gasm (monthly closing stock, national territory) for prior winters

Run: cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_gas_storage.py
"""
from __future__ import annotations

import io
import re
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_BN = ROOT / "data/raw/bnetza"
RAW_ES = ROOT / "data/raw/eurostat"
OUT = ROOT / "data/processed"
for p in (RAW_BN, RAW_ES, OUT):
    p.mkdir(parents=True, exist_ok=True)

BN = "https://www.bundesnetzagentur.de"
CSV = BN + "/SiteGlobals/Functions/SVG/_functions/csv_export.html?view=renderCSV&id={id}"
BN_IDS = {
    "storage_pct": 870304,
    "storage_change_daily": 870306,
    "imports": 870296,
    "exports": 870298,
    "lng_utilisation": 1115558,
    "production": 870300,
    "consumption_monthly": 870328,
    "consumption_change_total_w": 870326,
    "consumption_change_rlm_w": 870310,
    "consumption_change_slp_w": 870318,
    "consumption_change_total_m": 870324,
    "consumption_change_rlm_m": 870308,
    "consumption_change_slp_m": 870316,
    "temperature_weekly": 870332,
}
ARTICLE = BN + "/DE/Gasversorgung/aktuelle_gasversorgung/artikel.html"
EUROSTAT = ("https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/nrg_stk_gasm"
            "?format=SDMX-CSV")
UA = {"User-Agent": "energy-germany-research/0.1 (public-data fetch)"}
MONTHS_DE = {"Januar": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6, "Juli": 7,
             "August": 8, "September": 9, "Oktober": 10, "November": 11, "Dezember": 12}


def get(url: str, path: Path) -> bytes:
    r = requests.get(url, headers=UA, timeout=90)
    r.raise_for_status()
    path.write_bytes(r.content)
    return r.content


def de_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";", decimal=",", encoding="utf-8")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "key"})
    return df


def check(name: str, df: pd.DataFrame, datecol: str | None = "date") -> None:
    msg = f"[{name}] rows={len(df)} nan_share={df.isna().mean().mean():.3f}"
    if datecol and datecol in df:
        msg += f" min={df[datecol].min()} max={df[datecol].max()}"
    print(msg)


# ---------------------------------------------------------------- fetch raw
raw = {k: get(CSV.format(id=i), RAW_BN / f"{k}.csv") for k, i in BN_IDS.items()}
article = get(ARTICLE, RAW_BN / "artikel.html").decode("utf-8", "ignore")
fetched_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")

# ------------------------------------------- working gas volume anchor (TWh)
text = re.sub(r"<[^>]+>", " ", article)
text = re.sub(r"\s+", " ", text)
m = re.search(r"liegen derzeit bei ([\d,]+) ?% ?\(([\d,]+) ?TWh", text)
d = re.search(r"Lagebewertung vom (\d+)\. (\w+) (\d{4})", text)
assert m, "TWh anchor not found in BNetzA article"
anchor_pct = float(m.group(1).replace(",", "."))
anchor_twh = float(m.group(2).replace(",", "."))
anchor_date = (dt.date(int(d.group(3)), MONTHS_DE[d.group(2)], int(d.group(1)))
               if d else None)
WGV_TWH = anchor_twh / (anchor_pct / 100)  # derived; +-0.3 TWh from rounding
print(f"anchor: {anchor_pct}% = {anchor_twh} TWh on {anchor_date} -> WGV~{WGV_TWH:.1f} TWh")

# ---------------------------------------------------- daily storage (BNetzA)
s = de_csv(RAW_BN / "storage_pct.csv")
rows = []
for col in s.columns[1:]:
    start = int(col.split("-")[0].split("/")[1])  # "04/2025-03/2026" -> 2025
    for key, v in zip(s["key"], s[col]):
        if pd.isna(v):
            continue
        dd, mm = int(key[:2]), int(key[3:5])
        yr = start if mm >= 4 else start + 1
        rows.append((dt.date(yr, mm, dd), float(v)))
st = pd.DataFrame(rows, columns=["date", "fill_pct"]).sort_values("date").reset_index(drop=True)
st["date"] = pd.to_datetime(st["date"])
st = st.set_index("date").asfreq("D").reset_index()
st["working_gas_volume_twh"] = round(WGV_TWH, 1)
st["storage_twh"] = (st["fill_pct"] / 100 * WGV_TWH).round(2)
net = st["fill_pct"].diff() / 100 * WGV_TWH * 1000  # GWh/d, + = net injection
st["net_injection_gwh_d"] = net.round(0)
st["injection_gwh_d"] = net.clip(lower=0).round(0)
st["withdrawal_gwh_d"] = (-net).clip(lower=0).round(0)
st["date"] = st["date"].dt.strftime("%Y-%m-%d")
st["source"] = "BNetzA fill_pct (AGSI+ via THE/BNetzA); TWh and GWh/d derived with constant WGV"
st = st[["date", "storage_twh", "fill_pct", "injection_gwh_d", "withdrawal_gwh_d",
         "net_injection_gwh_d", "working_gas_volume_twh", "source"]]
# fetch_gie.py later rewrites this file from AGSI+ with daily history since 2011. When that
# version is already there (committed, or from an earlier run), keep it and only append the
# BNetzA days it does not have yet, so a run without AGSI_API_KEY never shrinks the history.
_out = OUT / "gas_storage_de_daily.csv"
_prev = pd.read_csv(_out) if _out.exists() else None
AGSI_BASE = _prev is not None and len(_prev) and str(_prev["source"].iloc[0]).startswith("GIE AGSI+")
if AGSI_BASE:
    _prev_valid = _prev.dropna(subset=["fill_pct"])
    _last = _prev_valid.iloc[-1]
    _wgv = float(_last["working_gas_volume_twh"])
    new_rows = st[(st["date"] > _last["date"]) & st["fill_pct"].notna()].copy()
    if len(new_rows):
        _fill = pd.concat([pd.Series([_last["fill_pct"]]), new_rows["fill_pct"]], ignore_index=True)
        _net = (_fill.diff() / 100 * _wgv * 1000).iloc[1:].round(0).to_numpy()
        new_rows["working_gas_volume_twh"] = _wgv
        new_rows["storage_twh"] = (new_rows["fill_pct"] / 100 * _wgv).round(3)
        new_rows["net_injection_gwh_d"] = _net
        new_rows["injection_gwh_d"] = _net.clip(min=0)
        new_rows["withdrawal_gwh_d"] = (-_net).clip(min=0)
        new_rows["source"] = "BNetzA fill_pct, appended until fetch_gie.py refreshes from AGSI+"
    merged = pd.concat([_prev[_prev["date"] <= _last["date"]], new_rows[_prev.columns]], ignore_index=True)
    merged.to_csv(_out, index=False, encoding="utf-8")
    print(f"gas_storage_de_daily: kept {len(_prev)} AGSI+ rows, appended {len(new_rows)} BNetzA day(s)")
    check("gas_storage_de_daily", merged)
else:
    st.to_csv(_out, index=False, encoding="utf-8")
    check("gas_storage_de_daily", st)
last = st.dropna(subset=["fill_pct"]).iloc[-1]
last_date = pd.Timestamp(last["date"])
stx = st.set_index(pd.to_datetime(st["date"]))

# ------------------------------------------- by-winter daily table (BNetzA)
hist = pd.DataFrame({"fill_pct": stx["fill_pct"]}).dropna()
hist["winter"] = np.where(hist.index.month >= 10, hist.index.year, hist.index.year - 1)
hist["md"] = hist.index.strftime("%m-%d")
order = [(d0.strftime("%m-%d")) for d0 in pd.date_range("2025-10-01", "2026-09-30")]  # non-leap
wide = hist.pivot_table(index="md", columns="winter", values="fill_pct").reindex(order)
wide.columns = [f"winter_{w}_{str(w + 1)[2:]}_fill_pct" for w in wide.columns]
wide = wide.reset_index().rename(columns={"md": "month_day"})
wide.insert(0, "day_index_from_oct1", range(len(wide)))
if not AGSI_BASE:  # the AGSI+ version from fetch_gie.py reaches back to 2011; keep it
    wide.to_csv(OUT / "gas_storage_history_by_winter.csv", index=False)
    check("gas_storage_history_by_winter", wide, None)

# --------------------------------- Eurostat monthly closing stock (history)
es_bytes = get(EUROSTAT, RAW_ES / "nrg_stk_gasm_all.csv")
es = pd.read_csv(io.BytesIO(es_bytes))
es = es[(es.geo == "DE") & (es.stk_flow == "STKCL_NAT") & (es.unit == "TJ_GCV")].copy()
es["month"] = pd.PeriodIndex(es["TIME_PERIOD"], freq="M")
es["month_end"] = es["month"].dt.to_timestamp(how="end").dt.normalize()
es["closing_stock_twh"] = (es["OBS_VALUE"] / 3600).round(2)  # 1 TWh = 3600 TJ
# Eurostat reports 0.0 where no data exist (before ~Oct 2013 and Eurostat gaps) -> missing
es.loc[es["closing_stock_twh"] <= 0, "closing_stock_twh"] = np.nan
es = es[["month_end", "closing_stock_twh"]].sort_values("month_end")
es["month_end"] = es["month_end"].dt.strftime("%Y-%m-%d")
es.to_csv(OUT / "gas_storage_eurostat_monthly.csv", index=False)
check("gas_storage_eurostat_monthly", es, "month_end")

# winter table: row = first of month (Oct 1 ... Sep 1) -> closing stock of previous month
e2 = es.copy()
e2["month_end"] = pd.to_datetime(e2["month_end"])
e2["date_start"] = e2["month_end"] + pd.Timedelta(days=1)  # first day of next month
e2["winter"] = np.where(e2["date_start"].dt.month >= 10, e2["date_start"].dt.year,
                        e2["date_start"].dt.year - 1)
e2["md"] = e2["date_start"].dt.strftime("%m-%d")
ew = e2.pivot_table(index="md", columns="winter", values="closing_stock_twh")
ew = ew.reindex(["10-01", "11-01", "12-01", "01-01", "02-01", "03-01", "04-01", "05-01",
                 "06-01", "07-01", "08-01", "09-01"])
ew = ew.dropna(axis=1, how="all")
ew.columns = [f"winter_{w}_{str(w + 1)[2:]}_twh" for w in ew.columns]
ew = ew.reset_index().rename(columns={"md": "month_day_stock_at_start_of_day"})
ew.to_csv(OUT / "gas_storage_eurostat_by_winter.csv", index=False)
check("gas_storage_eurostat_by_winter", ew, None)

# --------------------------------------------------- consumption (BNetzA)
mon = de_csv(RAW_BN / "consumption_monthly.csv").rename(columns={
    "key": "month_2026", "Haushalt & Gewerbe": "hh_commerce_2026_gwh_d",
    "Industrie": "industry_2026_gwh_d", "Gesamtverbrauch 2025": "total_2025_gwh_d",
    "Durchschnittsverbrauch 2018-2021": "avg_2018_2021_gwh_d",
    "Durchschnittstemperatur 2026": "temp_2026_degc"})
mon["total_2026_gwh_d"] = mon["hh_commerce_2026_gwh_d"] + mon["industry_2026_gwh_d"]
for k, n in [("total", "total"), ("rlm", "industry_rlm"), ("slp", "hh_commerce_slp")]:
    c = de_csv(RAW_BN / f"consumption_change_{k}_m.csv")
    mon[f"change_vs_avg2018_2021_{n}_pct"] = c.iloc[:, 1].values[: len(mon)]
mon.to_csv(OUT / "bnetza_gas_consumption.csv", index=False)
check("bnetza_gas_consumption (monthly)", mon, None)

wk = de_csv(RAW_BN / "temperature_weekly.csv").rename(columns={
    "key": "week", "2018-2021": "temp_avg_2018_2021_degc", "2024": "temp_2024_degc",
    "2025": "temp_2025_degc", "2026": "temp_2026_degc"})
for k, n in [("total", "total"), ("rlm", "industry_rlm"), ("slp", "hh_commerce_slp")]:
    c = de_csv(RAW_BN / f"consumption_change_{k}_w.csv")
    wk[f"change_vs_avg2018_2021_{n}_pct"] = c.iloc[:, 1].values[: len(wk)]
wk.to_csv(OUT / "bnetza_gas_consumption_weekly.csv", index=False)
check("bnetza_gas_consumption_weekly", wk, None)

# --------------------------------------------- imports / exports / LNG / prod
def daily(name: str, mapping: dict[str, str], out: str) -> pd.DataFrame:
    df = de_csv(RAW_BN / f"{name}.csv")
    # The live export of imports/exports currently returns only the current year (341 rows),
    # while an earlier fetch on 2026-12-08 returned 2022-2026. Keep the older snapshot and
    # let live rows override overlapping dates.
    for snap in sorted(RAW_BN.glob(f"{name}_snapshot_*.csv")):
        old = de_csv(snap)
        old = old[~old["key"].isin(df["key"])]
        df = pd.concat([old, df], ignore_index=True)
    df["date"] = pd.to_datetime(df["key"], format="%d.%m.%Y").dt.strftime("%Y-%m-%d")
    df = df.drop(columns="key").rename(columns=mapping)
    df = df[["date"] + [c for c in df.columns if c != "date"]]
    df.to_csv(OUT / out, index=False)
    check(out, df)
    return df

imp = daily("imports", {
    "Tschechien": "cz_gwh_d", "Niederlande": "nl_gwh_d", "Belgien": "be_gwh_d", "Polen": "pl_gwh_d",
    "Norwegen": "no_gwh_d", "Dänemark": "dk_gwh_d", "Frankreich": "fr_gwh_d",
    "Österreich": "at_gwh_d", "Schweiz": "ch_gwh_d", "Russland": "ru_gwh_d",
    "LNG": "lng_de_terminals_gwh_d", "Deutschland Import": "total_import_gwh_d"},
    "gas_imports.csv")
daily("exports", {
    "Tschechien": "cz_gwh_d", "Niederlande": "nl_gwh_d", "Belgien": "be_gwh_d", "Polen": "pl_gwh_d",
    "Dänemark": "dk_gwh_d", "Frankreich": "fr_gwh_d", "Österreich": "at_gwh_d",
    "Schweiz": "ch_gwh_d", "Deutschland Exporte": "total_export_gwh_d"}, "gas_exports.csv")
daily("lng_utilisation", {"Deutschland": "de_terminals_util_pct",
                          "Belgien, Niederlande, Dünkirchen": "be_nl_dunkirk_util_pct",
                          "Restliche EU": "rest_eu_util_pct"}, "gas_lng_utilisation.csv")
daily("production", {c: c for c in de_csv(RAW_BN / "production.csv").columns[1:]},
      "gas_production_de.csv")

# --------------------------------------------------------------- summary
def val_at(date: pd.Timestamp) -> float | None:
    return stx["fill_pct"].get(date, np.nan)

summ = []
def add(k, v, unit, note=""):
    summ.append((k, v, unit, note))

add("as_of_date", last["date"], "date", "last BNetzA daily value")
add("fill_pct", last["fill_pct"], "pct")
add("storage_twh", last["storage_twh"], "TWh", f"derived, WGV~{WGV_TWH:.1f} TWh")
add("bnetza_text_anchor", f"{anchor_pct}% = {anchor_twh} TWh", "text", f"assessment {anchor_date}")
for n in (7, 14, 30):
    d0 = last_date - pd.Timedelta(days=n)
    dp = last["fill_pct"] - val_at(d0)
    add(f"net_withdrawal_last_{n}d_avg", round(-dp / n / 100 * WGV_TWH * 1000, 0), "GWh/d",
        f"{dp:+.2f} pp over {n} d")
    add(f"fill_change_last_{n}d", round(dp, 2), "pp")
for y in (2025,):
    same = pd.Timestamp(year=y, month=last_date.month, day=last_date.day)
    v = val_at(same)
    add(f"fill_pct_same_date_{y}", v, "pct", f"{same.date()}; diff {last['fill_pct'] - v:+.2f} pp")
# Eurostat end-Nov comparison
nov = stx["fill_pct"].get(pd.Timestamp("2026-11-30"))
add("fill_pct_2026-11-30", nov, "pct")
add("twh_2026-11-30_derived", round(nov / 100 * WGV_TWH, 1), "TWh")
for y in range(2015, 2026):
    r = es[es.month_end == f"{y}-11-30"]
    if len(r):
        add(f"eurostat_stock_end_nov_{y}", r.closing_stock_twh.iloc[0], "TWh")
for y in range(2015, 2027):
    r = es[es.month_end == f"{y}-09-30"]
    if len(r):
        add(f"eurostat_stock_end_sep_{y}", r.closing_stock_twh.iloc[0], "TWh")
# BNetzA 2025/26 trajectory
for md in ("2025-09-30", "2025-11-01", "2025-11-30", "2026-02-01", "2026-03-31"):
    add(f"fill_pct_{md}", stx["fill_pct"].get(pd.Timestamp(md)), "pct", "BNetzA")
pd.DataFrame(summ, columns=["metric", "value", "unit", "note"]).to_csv(
    OUT / "gas_storage_summary.csv", index=False)
print(pd.DataFrame(summ, columns=["metric", "value", "unit", "note"]).to_string())

# sanity
assert 200 < WGV_TWH < 300
assert st["fill_pct"].dropna().between(0, 100).all()
assert imp["total_import_gwh_d"].dropna().between(0, 10000).all()
print("fetched_at", fetched_at)
