#!/usr/bin/env python3
"""Compare the DWD station series with the earlier Open-Meteo (ERA5) series and summarise winters.

Reads data/processed/temp_de_daily.csv (DWD) and the Open-Meteo snapshot saved before the
switch (data/raw/open_meteo/temp_de_daily_openmeteo_snapshot_2026-12-08.csv). Prints bias,
correlation and RMSE, mean Dec-Feb temperature per decade, and the Dec-Mar linear trend.
Writes nothing.

Run: cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/validate_temperature_dwd.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
dwd = pd.read_csv(ROOT / "data/processed/temp_de_daily.csv", parse_dates=["date"], index_col="date")
om = pd.read_csv(ROOT / "data/raw/open_meteo/temp_de_daily_openmeteo_snapshot_2026-12-08.csv", parse_dates=["date"], index_col="date")

print("== DWD (stations) minus Open-Meteo (ERA5 grid), 2010-01-01 .. last common day")
j = dwd.join(om, how="inner", lsuffix="_dwd", rsuffix="_om")
print(f"common days: {len(j)} ({j.index.min().date()} .. {j.index.max().date()})")


def stats(a: pd.Series, b: pd.Series) -> dict:
    d = a - b
    return {"n": len(d), "bias_K": d.mean(), "rmse_K": np.sqrt((d ** 2).mean()), "sd_diff_K": d.std(),
            "corr": a.corr(b), "corr_anom": np.nan}


rows = {}
for v in ["t_mean_degc", "t_min_degc", "t_max_degc"]:
    rows[v] = stats(j[f"{v}_dwd"], j[f"{v}_om"])
print(pd.DataFrame(rows).T.drop(columns="corr_anom").round(3).to_string())

d = j["t_mean_degc_dwd"] - j["t_mean_degc_om"]
print("\nbias of daily mean by season (DWD - ERA5, K):")
print(d.groupby(d.index.month).mean().round(2).rename_axis("month").to_frame("bias").T.to_string())
print("\nbias by year (K):")
print(d.groupby(d.index.year).mean().round(2).to_frame("bias").T.to_string())
winter = j[j.index.month.isin([12, 1, 2, 3])]
print(f"\nDec-Mar only: {stats(winter['t_mean_degc_dwd'], winter['t_mean_degc_om'])}")
# anomaly correlation (seasonal cycle removed) as a measure of day-to-day agreement
doy = j.index.day_of_year
an = lambda s: s - s.groupby(doy).transform("mean")
print(f"anomaly correlation of daily means: {an(j['t_mean_degc_dwd']).corr(an(j['t_mean_degc_om'])):.4f}")

print("\n== Winters (complete only). Winter year Y = Dec Y .. Feb/Mar Y+1")
t = dwd["t_mean_degc"]
last = t.index.max()
res = []
for y in range(1950, last.year + 1):
    djf = t[f"{y}-12-01":f"{y + 1}-02-28"]  # leap days: use end-of-month below
    djf = t[(t.index >= f"{y}-12-01") & (t.index < f"{y + 1}-03-01")]
    djfm = t[(t.index >= f"{y}-12-01") & (t.index < f"{y + 1}-04-01")]
    if t.index.min() > pd.Timestamp(f"{y}-12-01") or last < pd.Timestamp(f"{y + 1}-03-31"):
        continue
    res.append({"y": y, "djf": djf.mean(), "djfm": djfm.mean()})
w = pd.DataFrame(res).set_index("y")
print(f"complete winters: {w.index.min()}/{str(w.index.min() + 1)[-2:]} .. {w.index.max()}/{str(w.index.max() + 1)[-2:]} ({len(w)})")
dec = (w.index // 10 * 10)
print("mean Dec-Feb temperature by decade of the winter's start year (degC):")
print(w.groupby(dec)["djf"].agg(["mean", "count"]).round(2).T.to_string())
for col, lab in [("djfm", "Dec-Mar"), ("djf", "Dec-Feb")]:
    X = sm.add_constant(w.index.values / 10.0)
    m = sm.OLS(w[col].values, X).fit()
    hac = sm.OLS(w[col].values, X).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
    print(f"{lab} trend: {m.params[1]:.3f} degC/decade, OLS SE {m.bse[1]:.3f}, HAC SE {hac.bse[1]:.3f}, n={len(w)}")
