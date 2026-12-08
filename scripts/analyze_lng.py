#!/usr/bin/env python
"""LNG sendout / regas utilisation / spare capacity and ramp-up evidence from GIE ALSI.

Inputs : data/processed/alsi_de_daily.csv, alsi_eu_daily.csv, alsi_de_facility_daily.csv (fetch_gie.py)
Outputs: data/processed/lng_winter_summary.csv   one row per (region, winter Oct-Mar) incl. 'last 7/14/28 days' rows
         data/processed/lng_summary.json          current state, per-terminal, ramp-up evidence
Run: uv run --frozen python scripts/analyze_lng.py

Definitions
  sendout          ALSI 'sendOut' (GWh/d of gas fed into the grid by the terminals)
  DTRS             declared total reference sendout = regasification capacity declared by the operators (GWh/d)
  utilisation      sendout / DTRS (period value = sum/sum over days with both values)
  spare capacity   DTRS - sendout (GWh/d); 'unbooked' = ALSI availableCapacity (primary-market capacity not contracted)
  ramp (14d)       increase of the 7-day mean sendout over the 7-day mean that ended 14 days earlier
Winter w = 1 Oct w .. 31 Mar w+1 ('2021/22' ...). Germany's first terminal started 2022-12-16, so earlier DE winters are 0/partial.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
WINTERS = list(range(2021, 2027))
MONTHS = [10, 11, 12, 1, 2, 3]
MN = {10: "oct", 11: "nov", 12: "dec", 1: "jan", 2: "feb", 3: "mar"}


def rnd(x, n=0):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def load(name: str) -> pd.DataFrame:
    d = pd.read_csv(PROC / name, parse_dates=["date"]).set_index("date").sort_index()
    return d


FIRST_DE_TERMINAL = pd.Timestamp("2022-12-16")  # ALSI has no German data before the first FSRU (Wilhelmshaven 1) started


def winter_of(idx: pd.DatetimeIndex) -> np.ndarray:
    return np.where(idx.month >= 10, idx.year, idx.year - 1)


def summarize(d: pd.DataFrame, region: str, w: int, label: str | None = None, sub: pd.DataFrame | None = None) -> dict:
    s = d[(winter_of(d.index) == w) & d.index.month.isin(MONTHS)] if sub is None else sub
    r = {"region": region, "winter": label or f"{w}/{str(w + 1)[2:]}"}
    s = s.dropna(subset=["sendout_gwh_d"])
    r["days_with_data"] = int(len(s))
    if s.empty:
        return r
    r["first_day"], r["last_day"] = s.index.min().strftime("%Y-%m-%d"), s.index.max().strftime("%Y-%m-%d")
    r["sendout_twh"] = round(s.sendout_gwh_d.sum() / 1000, 2)
    r["sendout_mean_gwh_d"] = round(s.sendout_gwh_d.mean(), 0)
    for m in MONTHS:
        x = s[s.index.month == m].sendout_gwh_d
        r[f"mean_{MN[m]}_gwh_d"] = round(x.mean(), 0) if len(x) else np.nan
    v = s.dropna(subset=["dtrs_gwh_d"])
    r["dtrs_mean_gwh_d"] = round(v.dtrs_gwh_d.mean(), 0) if len(v) else np.nan
    r["dtrs_end_gwh_d"] = round(v.dtrs_gwh_d.iloc[-1], 0) if len(v) else np.nan
    if len(v):
        r["utilisation_pct"] = round(v.sendout_gwh_d.sum() / v.dtrs_gwh_d.sum() * 100, 1)
        r["spare_mean_gwh_d"] = round((v.dtrs_gwh_d - v.sendout_gwh_d).mean(), 0)
        u = v.sendout_gwh_d / v.dtrs_gwh_d
        r["utilisation_p95_daily_pct"] = round(u.quantile(0.95) * 100, 1)
        r["peak_7d_mean_sendout_gwh_d"] = round(v.sendout_gwh_d.rolling(7).mean().max(), 0)
        r["peak_day_sendout_gwh_d"] = round(v.sendout_gwh_d.max(), 0)
    if "available_capacity_gwh_d" in s:
        a = s.available_capacity_gwh_d.dropna()
        r["unbooked_capacity_mean_gwh_d"] = round(a.mean(), 0) if len(a) else np.nan
    if "lng_inventory_gwh" in s:
        i = s.lng_inventory_gwh.dropna()
        r["inventory_mean_gwh"] = round(i.mean(), 0) if len(i) else np.nan
        r["inventory_min_gwh"] = round(i.min(), 0) if len(i) else np.nan
        r["inventory_end_gwh"] = round(i.iloc[-1], 0) if len(i) else np.nan
    return r


def ramps(d: pd.DataFrame, lag: int = 14, win: int = 7, months=(10, 11, 12, 1, 2, 3)) -> dict:
    """Largest increase of the 7d-mean sendout versus the 7d-mean ending `lag` days earlier. Only windows where the
    system was not at its ceiling at the start (start utilisation < 85 %) so that the number measures flexibility,
    not capacity additions. Capacity change over the window is reported alongside."""
    x = d.dropna(subset=["sendout_gwh_d", "dtrs_gwh_d"]).copy()
    x = x.asfreq("D")
    m7 = x.sendout_gwh_d.rolling(win, min_periods=win).mean()
    c7 = x.dtrs_gwh_d.rolling(win, min_periods=win).mean()
    inc = m7 - m7.shift(lag)
    dcap = c7 - c7.shift(lag)
    u0 = (m7.shift(lag) / c7.shift(lag))
    df = pd.DataFrame({"inc": inc, "dcap": dcap, "u0": u0, "m7": m7, "m7_start": m7.shift(lag), "dtrs": c7})
    df = df[df.index.month.isin(months)].dropna()
    ok = df[(df.u0 < 0.85) & (df.dcap.abs() < 0.05 * df.dtrs)]  # no big capacity change in the window
    res = {}
    for label, t in (("all_windows_incl_capacity_additions", df), ("no_capacity_change_start_util_lt85", ok)):
        if t.empty:
            continue
        top = []
        t = t.sort_values("inc", ascending=False)
        used = []
        for ts, r in t.iterrows():
            if any(abs((ts - u).days) < 21 for u in used):
                continue
            used.append(ts)
            top.append({"window_end": ts.strftime("%Y-%m-%d"), "increase_gwh_d": round(r.inc), "from_gwh_d": round(r.m7_start),
                        "to_gwh_d": round(r.m7), "relative_increase_pct": round(r.inc / r.m7_start * 100, 0) if r.m7_start > 0 else None,
                        "dtrs_gwh_d": round(r.dtrs), "end_utilisation_pct": round(r.m7 / r.dtrs * 100, 1)})
            if len(top) == 5:
                break
        res[label] = top
    return res


def main() -> None:
    de = load("alsi_de_daily.csv")
    eu = load("alsi_eu_daily.csv")
    # Germany had no LNG terminal before 2022-12-16: sendout is 0 there (not missing); DTRS stays missing
    de = de.reindex(pd.date_range("2021-10-01", de.index.max(), freq="D"))
    de.index.name = "date"
    de.loc[de.index < FIRST_DE_TERMINAL, "sendout_gwh_d"] = 0.0
    fac = pd.read_csv(PROC / "alsi_de_facility_daily.csv", parse_dates=["date"]) if (PROC / "alsi_de_facility_daily.csv").exists() else pd.DataFrame()
    # "EU" aggregate in ALSI is the EU member states (UK is separate); DE also included in EU.
    rows = []
    for region, d in (("DE", de), ("EU", eu)):
        for w in WINTERS:
            rows.append(summarize(d, region, w))
        last = d.index.max()
        for n in (7, 14, 28):
            sub = d[(d.index > last - pd.Timedelta(days=n)) & (d.index <= last)]
            rows.append(summarize(d, region, 2026, f"last_{n}d_to_{last:%Y-%m-%d}", sub))
    ws = pd.DataFrame(rows)
    ws.to_csv(PROC / "lng_winter_summary.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 40)
    print(ws[["region", "winter", "days_with_data", "sendout_twh", "sendout_mean_gwh_d", "dtrs_mean_gwh_d", "utilisation_pct", "spare_mean_gwh_d",
              "peak_7d_mean_sendout_gwh_d", "inventory_mean_gwh"]].to_string(index=False))

    last = de.index.max()
    out = {"data_through": last.strftime("%Y-%m-%d"), "unit_note": "GWh/d unless stated; sendout and DTRS from GIE ALSI"}

    def current(d, n):
        s = d[(d.index > d.index.max() - pd.Timedelta(days=n))].dropna(subset=["sendout_gwh_d"])
        return {"days": int(len(s)), "sendout_mean": round(s.sendout_gwh_d.mean()), "dtrs_mean": round(s.dtrs_gwh_d.mean()),
                "utilisation_pct": round(s.sendout_gwh_d.sum() / s.dtrs_gwh_d.sum() * 100, 1),
                "spare_mean": round((s.dtrs_gwh_d - s.sendout_gwh_d).mean()), "sendout_max_day": round(s.sendout_gwh_d.max()),
                "unbooked_primary_capacity_latest": round(float(d.available_capacity_gwh_d.dropna().iloc[-1])) if "available_capacity_gwh_d" in d else None,
                "contracted_capacity_latest": round(float(d.contracted_capacity_gwh_d.dropna().iloc[-1])) if "contracted_capacity_gwh_d" in d else None,
                "inventory_gwh_latest": round(float(d.lng_inventory_gwh.dropna().iloc[-1]))}
    out["current"] = {"DE": {f"last_{n}d": current(de, n) for n in (7, 14, 28)}, "EU": {f"last_{n}d": current(eu, n) for n in (7, 14, 28)}}
    out["record_sendout_day"] = {
        "DE": {"gwh_d": round(de.sendout_gwh_d.max()), "date": de.sendout_gwh_d.idxmax().strftime("%Y-%m-%d")},
        "EU": {"gwh_d": round(eu.sendout_gwh_d.max()), "date": eu.sendout_gwh_d.idxmax().strftime("%Y-%m-%d")}}
    out["record_7d_mean_sendout"] = {
        "DE": {"gwh_d": round(de.sendout_gwh_d.rolling(7).mean().max()), "end": de.sendout_gwh_d.rolling(7).mean().idxmax().strftime("%Y-%m-%d")},
        "EU": {"gwh_d": round(eu.sendout_gwh_d.rolling(7).mean().max()), "end": eu.sendout_gwh_d.rolling(7).mean().idxmax().strftime("%Y-%m-%d")}}

    if len(fac):
        tl = []
        for name, g in fac.groupby("facility"):
            g = g.set_index("date").sort_index()
            l7 = g[g.index > g.index.max() - pd.Timedelta(days=7)]
            l28 = g[g.index > g.index.max() - pd.Timedelta(days=28)]
            rec = g.sendout_gwh_d.rolling(7).mean()
            def u(x):
                return rnd(x.sendout_gwh_d.sum() / x.dtrs_gwh_d.sum() * 100, 1) if x.dtrs_gwh_d.sum() else None
            tl.append({"terminal": name, "last_day": g.index.max().strftime("%Y-%m-%d"), "first_data": g.index.min().strftime("%Y-%m-%d"),
                       "dtrs_latest": rnd(g.dtrs_gwh_d.dropna().iloc[-1]) if g.dtrs_gwh_d.notna().any() else None,
                       "sendout_last7d_mean": rnd(l7.sendout_gwh_d.mean()), "sendout_last28d_mean": rnd(l28.sendout_gwh_d.mean()),
                       "utilisation_last7d_pct": u(l7), "utilisation_last28d_pct": u(l28),
                       "spare_last7d_mean": rnd((l7.dtrs_gwh_d - l7.sendout_gwh_d).mean()),
                       "record_7d_mean_sendout": rnd(rec.max()), "record_7d_end": rec.idxmax().strftime("%Y-%m-%d") if rec.notna().any() else None,
                       "record_day_sendout": rnd(g.sendout_gwh_d.max()),
                       "unbooked_latest": rnd(g.available_capacity_gwh_d.dropna().iloc[-1]) if "available_capacity_gwh_d" in g and g.available_capacity_gwh_d.notna().any() else None})
        out["german_terminals"] = tl
        pt = fac.pivot_table(index="date", columns="facility", values="sendout_gwh_d")
        mm = pt.resample("MS").mean().round(0)
        mm.to_csv(PROC / "lng_de_terminal_monthly_sendout.csv")

    out["ramp_evidence_14d"] = {"DE": ramps(de), "EU": ramps(eu)}
    # year-on-year same-week comparison for DE and EU
    for region, d in (("DE", de), ("EU", eu)):
        pass
    (PROC / "lng_summary.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps({k: out[k] for k in ("current", "record_sendout_day", "record_7d_mean_sendout")}, indent=1))
    print(json.dumps(out.get("german_terminals"), indent=1))
    print(json.dumps(out["ramp_evidence_14d"], indent=1))


if __name__ == "__main__":
    main()
