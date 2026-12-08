"""Summaries for price spikes, week comparisons and import share (reads outputs of fetch_energycharts_prices_flows.py)."""
import json
from pathlib import Path
import pandas as pd
R = Path(__file__).resolve().parents[1]; P = R / "data/processed"
rd = lambda f, c: pd.read_csv(P / f).assign(**{c: lambda d: pd.to_datetime(d[c], utc=True).dt.tz_convert("Europe/Berlin")}).set_index(c)
pr = rd("ec_price_dayahead.csv", "timestamp")["price_dayahead_eur_mwh"]
fl = rd("ec_crossborder_15min.csv", "timestamp")
gen = pd.read_csv(R / "data/raw/energycharts_prices_flows/public_power_window_tidy.csv")
gen["timestamp"] = pd.to_datetime(gen["timestamp"], utc=True).dt.tz_convert("Europe/Berlin"); gen = gen.set_index("timestamp")
today = fl.index.max().normalize()
def stats(a, b):
    s = pr[(pr.index >= a) & (pr.index < b + pd.Timedelta(days=1))]
    return dict(start=str(a.date()), end=str(b.date()), n=int(len(s)), mean=round(s.mean(), 1), max=round(s.max(), 1), min=round(s.min(), 1))
out = {"windows": {
  "last_7d_actual (Dec2-8)": stats(today - pd.Timedelta(days=6), today),
  "prev_7d (Nov25-Dec1)": stats(today - pd.Timedelta(days=13), today - pd.Timedelta(days=7)),
  "this_cal_week Mon-Tue + tomorrow": stats(today - pd.Timedelta(days=1), today + pd.Timedelta(days=1)),
  "last_cal_week (Nov30-Dec6)": stats(today - pd.Timedelta(days=8), today - pd.Timedelta(days=2)),
}}
top = pr.nlargest(10).to_frame("price_dayahead_eur_mwh")
cols = {"Load": "load_mw", "Residual load": "residual_load_mw", "Wind onshore": "wind_onshore_mw", "Wind offshore": "wind_offshore_mw",
        "Solar": "solar_mw", "Fossil gas": "gas_mw", "Fossil hard coal": "hard_coal_mw", "Fossil brown coal / lignite": "lignite_mw"}
g = gen[list(cols)].rename(columns=cols)
g["wind_total_mw"] = g.wind_onshore_mw + g.wind_offshore_mw
top = top.join(g, how="left").join(fl["comm_total_net_import_mw"], how="left")
top.round(0).reset_index().to_csv(P / "ec_price_spikes_top10.csv", index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
print(top.round(0).to_string())
# net import share of load over window (physical, energy-weighted)
j = g.join(fl[["phys_total_net_import_mw", "comm_total_net_import_mw"]], how="inner").dropna()
for lab, (a, b) in {"window": (j.index.min(), j.index.max()), "last_7d": (today - pd.Timedelta(days=6), today + pd.Timedelta(days=1)),
                    "prev_7d": (today - pd.Timedelta(days=13), today - pd.Timedelta(days=6))}.items():
    s = j[(j.index >= a) & (j.index < b)]
    out[f"import_share_{lab}"] = dict(phys_net_import_pct_of_load=round(100 * s.phys_total_net_import_mw.sum() / s.load_mw.sum(), 2),
        comm_net_import_pct_of_load=round(100 * s.comm_total_net_import_mw.sum() / s.load_mw.sum(), 2),
        phys_net_import_gwh=round(s.phys_total_net_import_mw.sum() / 4000, 0), mean_load_gw=round(s.load_mw.mean() / 1000, 1))
# correlation spikes vs wind
d = g.join(pr, how="inner").dropna(); out["corr_price_vs_wind_total"] = round(d.price_dayahead_eur_mwh.corr(d.wind_total_mw), 2)
out["corr_price_vs_residual_load"] = round(d.price_dayahead_eur_mwh.corr(d.residual_load_mw), 2)
dd = d.resample("D").mean(); out["wind_mean_gw_daily"] = (dd.wind_total_mw / 1000).round(1).rename(lambda x: str(x.date())).to_dict()
print(json.dumps(out, indent=1))
(P / "ec_prices_flows_summary.json").write_text(json.dumps(out, indent=1))
