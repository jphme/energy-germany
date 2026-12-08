#!/usr/bin/env python
"""Fetch GIE AGSI+ (gas storage) and ALSI (LNG terminals) for Germany and the EU.

Run:  uv run --frozen --env-file .env python scripts/fetch_gie.py [--refresh] [--no-company] [--no-facility]
Needs AGSI_API_KEY in the environment (header ``x-key``). The key is never logged or written.

Outputs (data/processed/):
  agsi_de_daily.csv, agsi_eu_daily.csv           AGSI+ country / EU aggregate, all fields, since 2011-01-01
  agsi_de_company_daily.csv                      AGSI+ per German storage operator (company aggregate)
  alsi_de_daily.csv, alsi_eu_daily.csv           ALSI country / EU aggregate, since the start of data
  alsi_de_facility_daily.csv                     ALSI per German terminal
  gas_storage_de_daily.csv                       rewritten from AGSI+ (same columns as before, source = 'GIE AGSI+')
  gas_storage_history_by_winter.csv (+ _twh)     day index from 1 Oct, one column per winter
  gie_crosscheck.json                            AGSI vs BNetzA-derived series, ALSI vs ENTSOG LNG flows
Raw API pages are cached under data/raw/gie/ (closed calendar years are never refetched; the current year
and the previous one are refetched on every run because GIE revises recent days, --refresh refetches all).

Idempotent; exit code 0 = all outputs written, 1 = at least one required fetch failed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "gie"
PROC = ROOT / "data" / "processed"
BASES = {"agsi": "https://agsi.gie.eu/api", "alsi": "https://alsi.gie.eu/api"}
TODAY = date.today()
START = {"agsi": 2011, "alsi": 2011}  # ALSI returns data from the terminals' first record; empty years are cached as empty
THROTTLE_S = 0.6
TIMEOUT = 90
MAX_RETRY = 6


def log(msg: str) -> None:
    print(msg, flush=True)


class Gie:
    def __init__(self) -> None:
        key = os.environ.get("AGSI_API_KEY")
        if not key:
            log("ERROR: AGSI_API_KEY not set (run with uv run --env-file .env)")
            sys.exit(2)
        self.s = requests.Session()
        self.s.headers.update({"x-key": key, "Accept": "application/json"})
        self.last = 0.0
        self.calls = 0

    def get(self, svc: str, path: str, params: dict) -> dict | list:
        url = BASES[svc] + path
        for attempt in range(MAX_RETRY):
            wait = THROTTLE_S - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            self.calls += 1
            try:
                r = self.s.get(url, params=params, timeout=TIMEOUT)
            except requests.RequestException as e:  # message may contain the URL but never the header
                log(f"  retry {attempt + 1}: {type(e).__name__}")
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    log(f"  retry {attempt + 1}: invalid JSON")
            elif r.status_code in (429, 500, 502, 503, 504):
                ra = r.headers.get("Retry-After")
                d = float(ra) if ra and ra.isdigit() else min(60, 2 ** (attempt + 1))
                log(f"  HTTP {r.status_code}, sleeping {d:.0f}s")
                time.sleep(d)
            elif r.status_code in (401, 403):
                log(f"ERROR: HTTP {r.status_code} (key rejected?) for {path} {params.get('country', '')}")
                sys.exit(2)
            else:
                raise RuntimeError(f"HTTP {r.status_code} for {url} {params}")
        raise RuntimeError(f"giving up after {MAX_RETRY} attempts: {url} {params}")

    def pages(self, svc: str, params: dict) -> list[dict]:
        rows, page = [], 1
        while True:
            j = self.get(svc, "", {**params, "size": 300, "page": page})
            if not isinstance(j, dict) or "data" not in j:
                raise RuntimeError(f"unexpected response for {svc} {params}: {str(j)[:200]}")
            rows += j["data"]
            if page >= int(j.get("last_page") or 1):
                return rows
            page += 1


def year_rows(g: Gie, svc: str, tag: str, scope: dict, year: int, refresh: bool) -> list[dict]:
    """All rows of one calendar year; closed years (older than last year) come from the cache."""
    f = RAW / svc / f"{tag}_{year}.json"
    closed = year < TODAY.year - 1
    if f.exists() and closed and not refresh:
        return json.loads(f.read_text())
    rows = g.pages(svc, {**scope, "from": f"{year}-01-01", "to": f"{year}-12-31"})
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows))
    tmp.replace(f)
    return rows


def fetch_series(g: Gie, svc: str, tag: str, scope: dict, y0: int, refresh: bool) -> pd.DataFrame:
    rows = []
    for y in range(y0, TODAY.year + 1):
        rows += year_rows(g, svc, tag, scope, y, refresh)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["gasDayStart"])
    return df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)


def num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


AGSI_COLS = {
    "gasInStorage": "gas_in_storage_twh", "full": "full_pct", "trend": "trend_pct_pts",
    "injection": "injection_gwh_d", "withdrawal": "withdrawal_gwh_d", "netWithdrawal": "net_withdrawal_gwh_d",
    "workingGasVolume": "working_gas_volume_twh", "injectionCapacity": "injection_capacity_gwh_d",
    "withdrawalCapacity": "withdrawal_capacity_gwh_d", "consumption": "consumption_gwh", "consumptionFull": "consumption_full_pct",
    "contractedCapacity": "contracted_capacity_twh", "availableCapacity": "available_capacity_twh",
    "coveredCapacity": "covered_capacity_pct", "status": "status", "updatedAt": "updated_at",
}


def tidy_agsi(df: pd.DataFrame, extra: list[str] | None = None) -> pd.DataFrame:
    out = pd.DataFrame({"date": df["date"].dt.strftime("%Y-%m-%d")})
    for k in extra or []:
        out[k] = df[k] if k in df else None
    for k, v in AGSI_COLS.items():
        if k in df:
            out[v] = df[k] if k in ("status", "updatedAt") else num(df[k])
    return out


def tidy_alsi(df: pd.DataFrame, extra: list[str] | None = None) -> pd.DataFrame:
    out = pd.DataFrame({"date": df["date"].dt.strftime("%Y-%m-%d")})
    for k in extra or []:
        out[k] = df[k] if k in df else None
    inv = df["inventory"].apply(lambda d: d if isinstance(d, dict) else {})
    dtmi = df["dtmi"].apply(lambda d: d if isinstance(d, dict) else {})
    out["lng_inventory_gwh"] = num(inv.apply(lambda d: d.get("gwh")))
    out["lng_inventory_1000m3"] = num(inv.apply(lambda d: d.get("lng")))
    out["sendout_gwh_d"] = num(df["sendOut"])
    out["dtrs_gwh_d"] = num(df["dtrs"])
    out["dtmi_gwh"] = num(dtmi.apply(lambda d: d.get("gwh")))
    out["dtmi_1000m3"] = num(dtmi.apply(lambda d: d.get("lng")))
    for k, v in (("contractedCapacity", "contracted_capacity_gwh_d"), ("availableCapacity", "available_capacity_gwh_d"),
                 ("coveredCapacity", "covered_capacity_pct"), ("status", "status"), ("updatedAt", "updated_at")):
        if k in df:
            out[v] = df[k] if k in ("status", "updatedAt") else num(df[k])
    return out


def about(g: Gie, svc: str) -> list[dict]:
    j = g.get(svc, "/about", {"show": "listing"})
    flat = []
    # structure: {"Europe": {"DE": [companies...]}} or a flat list, depending on version; handle both
    def walk(x):
        if isinstance(x, list):
            for i in x:
                walk(i)
        elif isinstance(x, dict):
            if "eic" in x and "facilities" in x:
                flat.append(x)
            else:
                for v in x.values():
                    walk(v)
    walk(j)
    return flat


def write(df: pd.DataFrame, name: str) -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    f = PROC / name
    df.to_csv(f.with_suffix(".tmp"), index=False)
    f.with_suffix(".tmp").replace(f)
    log(f"wrote {name}: {len(df)} rows" + (f", {df['date'].min()} .. {df['date'].max()}" if "date" in df and len(df) else ""))


# ---------------------------------------------------------------- derived outputs
def build_gas_storage_de_daily(ag: pd.DataFrame) -> pd.DataFrame:
    d = ag.dropna(subset=["gas_in_storage_twh"]).copy()
    out = pd.DataFrame({
        "date": d["date"],
        "storage_twh": d["gas_in_storage_twh"].round(3),
        "fill_pct": d["full_pct"].round(2),
        "injection_gwh_d": d["injection_gwh_d"],
        "withdrawal_gwh_d": d["withdrawal_gwh_d"],
        "net_injection_gwh_d": (d["injection_gwh_d"] - d["withdrawal_gwh_d"]).round(2),
        "working_gas_volume_twh": d["working_gas_volume_twh"].round(3),
        "source": "GIE AGSI+ (country=DE aggregate; injection/withdrawal as published, not derived)",
    })
    return out


def winter_tables(st: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    s = st.copy()
    s["d"] = pd.to_datetime(s["date"])
    s["wy"] = np.where(s["d"].dt.month >= 10, s["d"].dt.year, s["d"].dt.year - 1)
    s["idx"] = (s["d"] - pd.to_datetime(s["wy"].astype(str) + "-10-01")).dt.days
    s["md"] = s["d"].dt.strftime("%m-%d")
    s = s[s["wy"] >= 2011]  # winter 2010/11 would be a stub (data starts 2011-01-01)
    out = []
    for val, suffix in (("fill_pct", "fill_pct"), ("storage_twh", "twh")):
        w = s.pivot_table(index="idx", columns="wy", values=val, aggfunc="last")
        w.columns = [f"winter_{y}_{str(y + 1)[2:]}_{suffix}" for y in w.columns]
        # month_day label from a non-leap reference year so the index maps to one calendar day
        ref = pd.to_datetime("2025-10-01") + pd.to_timedelta(w.index, unit="D")
        w.insert(0, "month_day", ref.strftime("%m-%d"))
        w.insert(0, "day_index_from_oct1", w.index)
        out.append(w.reset_index(drop=True))
    return out[0], out[1]


def crosscheck_bnetza(ag: pd.DataFrame, old: pd.DataFrame) -> dict:
    o = old.set_index("date").add_prefix("old_")
    n = ag.set_index("date")[["full_pct", "gas_in_storage_twh", "working_gas_volume_twh", "injection_gwh_d", "withdrawal_gwh_d"]].add_prefix("agsi_")
    j = o.join(n, how="inner")
    if j.empty:
        return {"overlap_days": 0}
    d = j["old_fill_pct"] - j["agsi_full_pct"]
    dt = j["old_storage_twh"] - j["agsi_gas_in_storage_twh"]
    r = {
        "overlap_days": int(len(j)), "overlap_from": j.index.min(), "overlap_to": j.index.max(),
        "fill_pct_diff_old_minus_agsi": {"mean": round(float(d.mean()), 4), "max_abs": round(float(d.abs().max()), 3),
                                         "share_abs_gt_0.1pp": round(float((d.abs() > 0.1).mean()), 4),
                                         "share_abs_gt_0.5pp": round(float((d.abs() > 0.5).mean()), 4)},
        "storage_twh_diff_old_minus_agsi": {"mean": round(float(dt.mean()), 3), "max_abs": round(float(dt.abs().max()), 3)},
        "wgv_old_constant": float(j["old_working_gas_volume_twh"].iloc[-1]),
        "wgv_agsi_min_max": [round(float(j["agsi_working_gas_volume_twh"].min()), 2), round(float(j["agsi_working_gas_volume_twh"].max()), 2)],
    }
    m = j.dropna(subset=["old_withdrawal_gwh_d", "agsi_withdrawal_gwh_d"])
    if len(m):
        dd = m["old_withdrawal_gwh_d"] - m["agsi_withdrawal_gwh_d"]
        r["withdrawal_gwh_d_old_derived_minus_agsi_published"] = {
            "n": int(len(m)), "mean": round(float(dd.mean()), 1), "mean_abs": round(float(dd.abs().mean()), 1),
            "max_abs": round(float(dd.abs().max()), 1), "corr": round(float(m["old_withdrawal_gwh_d"].corr(m["agsi_withdrawal_gwh_d"])), 4)}
    return r


def crosscheck_entsog(alsi_fac: pd.DataFrame, alsi_de: pd.DataFrame) -> dict:
    f = PROC / "gas_flows_daily_by_group.csv"
    if not f.exists():
        return {"note": "gas_flows_daily_by_group.csv missing"}
    e = pd.read_csv(f).set_index("date")
    a = alsi_de.set_index("date")
    j = pd.DataFrame({"alsi": a["sendout_gwh_d"], "entsog": e["import_lng_total_gwh_d"]}).dropna()
    j = j[j["entsog"] > 0] if len(j) else j
    out = {"overlap_days": int(len(j)), "overlap_from": j.index.min() if len(j) else None, "overlap_to": j.index.max() if len(j) else None}
    if len(j):
        d = j["alsi"] - j["entsog"]
        out.update({"mean_alsi_minus_entsog_gwh_d": round(float(d.mean()), 1), "mean_abs_diff_gwh_d": round(float(d.abs().mean()), 1),
                    "corr_daily": round(float(j["alsi"].corr(j["entsog"])), 4),
                    "sum_ratio_alsi_over_entsog": round(float(j["alsi"].sum() / j["entsog"].sum()), 4)})
        jw = j.copy()
        jw.index = pd.to_datetime(jw.index)
        w = jw.resample("W").sum()
        out["corr_weekly"] = round(float(w["alsi"].corr(w["entsog"])), 4)
        jy = jw.groupby(jw.index.year).sum()
        out["annual_twh"] = {int(y): {"alsi": round(r.alsi / 1000, 1), "entsog": round(r.entsog / 1000, 1)} for y, r in jy.iterrows()}
    # per terminal
    if len(alsi_fac):
        names = {"wilhelmshaven": "import_lng_wilhelmshaven_gwh_d", "brunsb": "import_lng_brunsbuettel_gwh_d",
                 "stade": "import_lng_stade_gwh_d", "mukran": "import_lng_mukran_gwh_d"}
        pt = {}
        for key, col in names.items():
            sub = alsi_fac[alsi_fac["facility"].str.contains(key, case=False, na=False)]
            if sub.empty:
                continue
            s = sub.groupby("date")["sendout_gwh_d"].sum()
            jj = pd.DataFrame({"alsi": s, "entsog": e[col]}).dropna()
            if len(jj):
                pt[key] = {"n": int(len(jj)), "corr": round(float(jj["alsi"].corr(jj["entsog"])), 3),
                           "sum_ratio": round(float(jj["alsi"].sum() / max(jj["entsog"].sum(), 1e-9)), 3)}
        out["per_terminal"] = pt
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="ignore the cache for closed years")
    ap.add_argument("--no-company", action="store_true", help="skip per-company AGSI series")
    ap.add_argument("--no-facility", action="store_true", help="skip per-terminal ALSI series")
    a = ap.parse_args()
    g = Gie()
    failed = []

    def safe(label, fn):
        try:
            return fn()
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"FAILED {label}: {type(e).__name__}: {str(e)[:200]}")
            failed.append(label)
            return None

    log("AGSI+ Germany")
    de = safe("agsi_de", lambda: tidy_agsi(fetch_series(g, "agsi", "country_DE", {"country": "DE"}, START["agsi"], a.refresh)))
    log("AGSI+ EU")
    eu = safe("agsi_eu", lambda: tidy_agsi(fetch_series(g, "agsi", "eu", {"type": "eu"}, START["agsi"], a.refresh)))
    log("ALSI Germany")
    ade = safe("alsi_de", lambda: tidy_alsi(fetch_series(g, "alsi", "country_DE", {"country": "DE"}, START["alsi"], a.refresh)))
    log("ALSI EU")
    aeu = safe("alsi_eu", lambda: tidy_alsi(fetch_series(g, "alsi", "eu", {"type": "eu"}, START["alsi"], a.refresh)))

    comp = fac = None
    if not a.no_company:
        def do_comp():
            frames = []
            for c in about(g, "agsi"):
                if c.get("country") != "DE":
                    continue
                log(f"  company {c['short_name']}")
                d = fetch_series(g, "agsi", f"company_{c['eic']}", {"country": "DE", "company": c["eic"]}, START["agsi"], a.refresh)
                if d.empty:
                    continue
                t = tidy_agsi(d, [])
                t.insert(1, "company", c["short_name"])
                t.insert(2, "company_eic", c["eic"])
                t.insert(3, "facilities", "; ".join(f["name"] for f in c["facilities"]))
                frames.append(t)
            return pd.concat(frames, ignore_index=True)
        log("AGSI+ per German company")
        comp = safe("agsi_de_company", do_comp)
    if not a.no_facility:
        def do_fac():
            frames = []
            for c in about(g, "alsi"):
                if c.get("country") != "DE":
                    continue
                for f in c["facilities"]:
                    log(f"  terminal {f['name']}")
                    d = fetch_series(g, "alsi", f"facility_{f['eic']}", {"country": "DE", "company": c["eic"], "facility": f["eic"]},
                                     START["alsi"], a.refresh)
                    if d.empty:
                        continue
                    t = tidy_alsi(d)
                    t.insert(1, "facility", f["name"])
                    t.insert(2, "facility_eic", f["eic"])
                    frames.append(t)
            return pd.concat(frames, ignore_index=True)
        log("ALSI per German terminal")
        fac = safe("alsi_de_facility", do_fac)

    for df, name in ((de, "agsi_de_daily.csv"), (eu, "agsi_eu_daily.csv"), (ade, "alsi_de_daily.csv"), (aeu, "alsi_eu_daily.csv"),
                     (comp, "agsi_de_company_daily.csv"), (fac, "alsi_de_facility_daily.csv")):
        if df is not None and len(df):
            write(df, name)

    report = {"fetched_on": TODAY.isoformat(), "api_calls": g.calls}
    if de is not None and len(de):
        old_f = PROC / "gas_storage_de_daily.csv"
        if old_f.exists():
            old = pd.read_csv(old_f)
            if not str(old["source"].iloc[0]).startswith("GIE AGSI+"):  # only cross-check against the BNetzA-derived original
                (RAW / "bnetza_gas_storage_de_daily_original.csv").write_text(old.to_csv(index=False))
            ref = RAW / "bnetza_gas_storage_de_daily_original.csv"
            if ref.exists():
                report["agsi_vs_bnetza_derived"] = crosscheck_bnetza(de, pd.read_csv(ref))
        new = build_gas_storage_de_daily(de)
        write(new, "gas_storage_de_daily.csv")
        wf, wt = winter_tables(new)
        write(wf, "gas_storage_history_by_winter.csv")
        write(wt, "gas_storage_history_by_winter_twh.csv")
        report["agsi_de_last_row"] = new.iloc[-1].to_dict()
    if ade is not None and len(ade):
        report["alsi_vs_entsog"] = crosscheck_entsog(fac if fac is not None else pd.DataFrame(), ade)
    (PROC / "gie_crosscheck.json").write_text(json.dumps(report, indent=2, default=str))
    log(f"api calls: {g.calls}; failed: {failed or 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
