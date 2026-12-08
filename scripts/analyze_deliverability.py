#!/usr/bin/env python
"""Empirical storage deliverability (withdrawal) vs fill level for Germany, from GIE AGSI+.

Inputs : data/processed/agsi_de_daily.csv (+ agsi_de_company_daily.csv if present), written by fetch_gie.py
Outputs: data/processed/storage_deliverability_curve.csv        (country aggregate, by fill bin)
         data/processed/storage_deliverability_company.csv      (per operator, by fill bin; if company data exists)
         data/processed/storage_deliverability_summary.json     (headline numbers incl. test of the model's curve)

Run: uv run --frozen python scripts/analyze_deliverability.py

Reading guide: the observed daily maximum is a LOWER bound for deliverability (demand, not the storage, may have
limited withdrawal). The published withdrawalCapacity is the operators' technical capacity (it does not fall with fill
in AGSI+). The truth lies between; the model's curve is tested against the lower bound only.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
# model/gas_model.py Params.w_default / w_optimistic / w_high (knots: fill %, TWh/d); copied, keep in sync
MODEL = {
    "model_default": ((2.0, 0.0), (10.0, 1.0), (60.0, 5.5), (100.0, 5.5)),
    "model_optimistic": ((2.0, 0.0), (10.0, 1.5), (50.0, 5.5), (100.0, 5.5)),
    "model_high": ((2.0, 0.0), (10.0, 2.0), (50.0, 7.0), (100.0, 7.0)),
}
BINS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100.01]


def w_model(name: str, fill: np.ndarray) -> np.ndarray:
    k = np.array(MODEL[name])
    return np.interp(fill, k[:, 0], k[:, 1]) * 1000.0  # GWh/d


def curve(d: pd.DataFrame, fill_col: str, wd_col: str, cap_col: str) -> pd.DataFrame:
    d = d.dropna(subset=[fill_col, wd_col]).copy()
    d["bin"] = pd.cut(d[fill_col], BINS, right=False)
    rows = []
    for b, g in d.groupby("bin", observed=False):
        lo, hi = b.left, min(b.right, 100.0)
        r = {"fill_bin_lo_pct": lo, "fill_bin_hi_pct": hi, "n_days": len(g)}
        if len(g):
            gw = g[g[wd_col] > 0]
            top = g.loc[g[wd_col].idxmax()]
            r.update({
                "n_winter_days_withdrawing": len(gw), "max_withdrawal_gwh_d": round(g[wd_col].max(), 0),
                "max_withdrawal_date": top["date"].strftime("%Y-%m-%d") if "date" in top else None,
                "p99_gwh_d": round(g[wd_col].quantile(0.99), 0), "p95_gwh_d": round(g[wd_col].quantile(0.95), 0),
                "mean_withdrawal_days_gwh_d": round(gw[wd_col].mean(), 0) if len(gw) else np.nan,
                "published_capacity_median_gwh_d": round(g[cap_col].median(), 0) if cap_col in g else np.nan,
                "published_capacity_min_gwh_d": round(g[cap_col].min(), 0) if cap_col in g else np.nan,
                "max_withdrawal_over_published_capacity": round((g[wd_col] / g[cap_col]).max(), 3) if cap_col in g else np.nan,
            })
        rows.append(r)
    out = pd.DataFrame(rows)
    # implied lower bound for capacity: withdrawal seen at fill <= f is also deliverable at any higher fill
    out["implied_min_capacity_gwh_d"] = out["max_withdrawal_gwh_d"].fillna(0).cummax()
    return out


def main() -> None:
    d = pd.read_csv(PROC / "agsi_de_daily.csv", parse_dates=["date"])
    d["winter"] = np.where(d["date"].dt.month >= 10, d["date"].dt.year, d["date"].dt.year - 1)
    base = d[d["date"] >= "2011-01-01"]
    c = curve(base, "full_pct", "withdrawal_gwh_d", "withdrawal_capacity_gwh_d")
    mid = ((c.fill_bin_lo_pct + c.fill_bin_hi_pct) / 2).to_numpy()
    for name in MODEL:
        c[f"{name}_at_lower_edge_gwh_d"] = w_model(name, c.fill_bin_lo_pct.to_numpy()).round(0)
        c[f"{name}_at_mid_gwh_d"] = w_model(name, mid).round(0)
    # recent regime only (since winter 2016/17, after the WGV step-ups of 2013-2016)
    rec = curve(base[base["winter"] >= 2016], "full_pct", "withdrawal_gwh_d", "withdrawal_capacity_gwh_d")
    c["max_withdrawal_since_2016_17_gwh_d"] = rec["max_withdrawal_gwh_d"]
    c["source"] = "GIE AGSI+ country=DE daily aggregate (own aggregation); model columns from model/gas_model.py"
    c.to_csv(PROC / "storage_deliverability_curve.csv", index=False)
    print(c[["fill_bin_lo_pct", "fill_bin_hi_pct", "n_days", "max_withdrawal_gwh_d", "p99_gwh_d", "published_capacity_median_gwh_d",
             "implied_min_capacity_gwh_d", "model_default_at_lower_edge_gwh_d"]].to_string(index=False))

    # test of the model curve: days on which observed withdrawal EXCEEDED the model curve at that day's fill
    t = base.dropna(subset=["full_pct", "withdrawal_gwh_d"]).copy()
    summ = {"rows": int(len(t)), "period": [str(t.date.min().date()), str(t.date.max().date())]}
    for name in MODEL:
        t[name] = w_model(name, t.full_pct.to_numpy())
        ex = t[t.withdrawal_gwh_d > t[name] + 1]
        summ[f"{name}_days_observed_exceeds_curve"] = int(len(ex))
        if len(ex):
            ex = ex.assign(gap=ex.withdrawal_gwh_d - ex[name])
            worst = ex.loc[ex.gap.idxmax()]
            summ[f"{name}_largest_exceedance"] = {"date": str(worst.date.date()), "fill_pct": float(worst.full_pct),
                                                  "observed_gwh_d": round(float(worst.withdrawal_gwh_d)), "curve_gwh_d": round(float(worst[name])),
                                                  "gap_gwh_d": round(float(worst.gap))}
            summ[f"{name}_exceedance_days_by_winter"] = {int(k): int(v) for k, v in ex.groupby("winter").size().items()}
    top = t.nlargest(10, "withdrawal_gwh_d")[["date", "full_pct", "withdrawal_gwh_d", "withdrawal_capacity_gwh_d"]]
    summ["top10_withdrawal_days"] = [{"date": str(r.date.date()), "fill_pct": float(r.full_pct), "withdrawal_gwh_d": round(float(r.withdrawal_gwh_d)),
                                      "published_capacity_gwh_d": round(float(r.withdrawal_capacity_gwh_d))} for r in top.itertuples()]
    summ["max_withdrawal_ever_gwh_d"] = round(float(t.withdrawal_gwh_d.max()))
    summ["published_capacity_latest_gwh_d"] = round(float(d.withdrawal_capacity_gwh_d.dropna().iloc[-1]))
    summ["published_capacity_is_fill_dependent"] = bool(
        d[d.date >= "2020-01-01"].groupby(pd.cut(d.full_pct, [0, 30, 60, 100]), observed=True).withdrawal_capacity_gwh_d.median().nunique() > 1
        and d[d.date >= "2020-01-01"].withdrawal_capacity_gwh_d.std() / d[d.date >= "2020-01-01"].withdrawal_capacity_gwh_d.mean() > 0.05)
    summ["lowest_fill_pct_ever_observed"] = float(base.full_pct.min())
    summ["days_below_20pct"] = int((base.full_pct < 20).sum())
    summ["days_below_10pct"] = int((base.full_pct < 10).sum())

    # per company
    f = PROC / "agsi_de_company_daily.csv"
    if f.exists():
        co = pd.read_csv(f, parse_dates=["date"])
        co["fill"] = co["full_pct"]
        rows = []
        for (name, eic), g in co[co.date >= "2016-10-01"].groupby(["company", "company_eic"]):
            g = g.dropna(subset=["fill", "withdrawal_gwh_d"])
            if len(g) < 100:
                continue
            cc = curve(g, "fill", "withdrawal_gwh_d", "withdrawal_capacity_gwh_d")
            cc.insert(0, "company", name)
            cc.insert(1, "company_eic", eic)
            rows.append(cc[cc.n_days > 0])
        if rows:
            allc = pd.concat(rows)
            allc.to_csv(PROC / "storage_deliverability_company.csv", index=False)
            # does the operators' published capacity vary with fill? (relative std of capacity within company)
            var = co[co.date >= "2020-01-01"].groupby("company").withdrawal_capacity_gwh_d.agg(["mean", "std", "min", "max"])
            var["rel_std"] = var["std"] / var["mean"]
            summ["company_published_capacity_rel_std_since_2020"] = var["rel_std"].round(3).to_dict()
            # per-company: withdrawal at fill < 30 % relative to the company's observed maximum
            lo = []
            for name, g in co[co.date >= "2016-10-01"].groupby("company"):
                g = g.dropna(subset=["fill", "withdrawal_gwh_d"])
                if g.withdrawal_gwh_d.max() <= 0 or len(g) < 100:
                    continue
                mx = g.withdrawal_gwh_d.max()
                lo.append({"company": name, "max_gwh_d": round(mx), "max_at_fill_lt30_gwh_d": round(g[g.fill < 30].withdrawal_gwh_d.max()) if (g.fill < 30).any() else None,
                           "max_at_fill_lt20_gwh_d": round(g[g.fill < 20].withdrawal_gwh_d.max()) if (g.fill < 20).any() else None,
                           "max_at_fill_gt60_gwh_d": round(g[g.fill > 60].withdrawal_gwh_d.max()) if (g.fill > 60).any() else None,
                           "published_capacity_latest_gwh_d": round(float(g.withdrawal_capacity_gwh_d.dropna().iloc[-1])) if g.withdrawal_capacity_gwh_d.notna().any() else None})
            summ["company_withdrawal_maxima_since_2016_17"] = lo
            # bottom-up: sum over operators of the max withdrawal each demonstrated while ITS OWN fill was in the bin.
            # Maxima are not simultaneous, so this is an optimistic bound for what the operators together could deliver at that fill.
            cb = co[co.date >= "2016-10-01"].dropna(subset=["fill", "withdrawal_gwh_d"]).copy()
            cb["bin"] = pd.cut(cb.fill, BINS, right=False)
            mx = cb.groupby(["company", "bin"], observed=True).withdrawal_gwh_d.max().unstack("bin")
            n = cb.groupby(["company", "bin"], observed=True).size().unstack("bin")
            pub = cb.sort_values("date").groupby("company").withdrawal_capacity_gwh_d.last()
            bu = []
            for b in mx.columns:
                have = mx[b].dropna()
                have = have[n.loc[have.index, b] >= 5]
                bu.append({"fill_bin_lo_pct": b.left, "fill_bin_hi_pct": min(b.right, 100.0), "n_operators_with_data": int(len(have)),
                           "sum_of_operator_maxima_gwh_d": round(float(have.sum())),
                           "published_capacity_of_those_operators_gwh_d": round(float(pub.reindex(have.index).sum())),
                           "ratio": round(float(have.sum() / pub.reindex(have.index).sum()), 3)})
            bu = pd.DataFrame(bu)
            bu.to_csv(PROC / "storage_deliverability_bottom_up.csv", index=False)
            summ["bottom_up_sum_of_operator_maxima"] = bu.to_dict("records")
    (PROC / "storage_deliverability_summary.json").write_text(json.dumps(summ, indent=2))
    print(json.dumps({k: v for k, v in summ.items() if not k.startswith("company")}, indent=1)[:3500])


if __name__ == "__main__":
    main()
