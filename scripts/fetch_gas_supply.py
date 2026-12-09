#!/usr/bin/env python3
"""Fetch German gas supply-side data (consumption, border/LNG flows, capacities, price).

Sources (all public, no API key):
  * Trading Hub Europe (THE) aggregated consumption data  -> api.tradinghub.eu (website JSON endpoint)
    + THE archive CSVs of the former market areas GASPOOL and NetConnect Germany (NCG), pre 2021-10-01
  * ENTSOG Transparency Platform REST API                 -> transparency.entsog.eu/api/v1
  * THE Gastagesindex (daily gas price index, EUR/MWh)    -> api.tradinghub.eu

Usage:  uv run --frozen python scripts/fetch_gas_supply.py [--skip-entsog] [--skip-the]
Raw responses -> data/raw/{the,the_archive,entsog}/ ; tidy CSV -> data/processed/
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
TZ = ZoneInfo("Europe/Berlin")
TODAY = datetime.now(TZ).date()
UA = {"User-Agent": "energy-germany-research/1.0 (public data download)"}

THE_API = "https://api.tradinghub.eu/api/website/evoq"
ENTSOG = "https://transparency.entsog.eu/api/v1"

GASPOOL_ZIP = "https://www.tradinghub.eu/Portals/0/verbrauchsdaten-gesamt%5B1%5D.zip?ver=m2Rg4w2GrMrGlumJnm9pFA%3d%3d"
NCG_ZIP = ("https://www.tradinghub.eu/Portals/0/Aggregierte%20Verbrauchsdaten%20NCG_31012022.zip"
           "?ver=XpZ_6Acsduoa195sxr-ajA%3d%3d")

FLOW_START = date(2021, 10, 1)


def log(*a):
    print(*a, flush=True)


def get(url, params=None, retries=4, timeout=120):
    for i in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r
            log(f"  HTTP {r.status_code} for {r.url[:150]}")
        except requests.RequestException as e:
            log(f"  request error {e!r}")
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"giving up on {url} {params}")


# ----------------------------------------------------------------------------------------
# 1) consumption
# ----------------------------------------------------------------------------------------
def fetch_consumption():
    out = RAW / "the"
    out.mkdir(parents=True, exist_ok=True)
    arch = RAW / "the_archive"
    arch.mkdir(parents=True, exist_ok=True)

    # --- THE (since 2021-10-01), values in kWh, gas day starts 06:00
    url = f"{THE_API}/GetAggregierteVerbrauchsdatenTabelle"
    r = get(url, {"DatumStart": "2021-10-01", "DatumEnde": TODAY.isoformat(), "GasXType_Id": "all"})
    (out / "aggregierte_verbrauchsdaten.json").write_bytes(r.content)
    d = pd.DataFrame(r.json())
    d["gas_day"] = pd.to_datetime(d["gastag"]).dt.normalize()
    cols = ["slPsyn_H_Gas", "slPsyn_L_Gas", "slPana_H_Gas", "slPana_L_Gas",
            "rlMmT_H_Gas", "rlMmT_L_Gas", "rlMoT_H_Gas", "rlMoT_L_Gas"]
    g = d[cols].astype(float) / 1e6  # kWh -> GWh
    the = pd.DataFrame({
        "gas_day": d["gas_day"],
        "slp_gwh": g[["slPsyn_H_Gas", "slPsyn_L_Gas", "slPana_H_Gas", "slPana_L_Gas"]].sum(axis=1, min_count=1),
        "rlm_gwh": g[["rlMmT_H_Gas", "rlMmT_L_Gas", "rlMoT_H_Gas", "rlMoT_L_Gas"]].sum(axis=1, min_count=1),
        "slp_h_gwh": g["slPsyn_H_Gas"] + g["slPana_H_Gas"],
        "slp_l_gwh": g["slPsyn_L_Gas"] + g["slPana_L_Gas"],
        "rlm_h_gwh": g["rlMmT_H_Gas"] + g["rlMoT_H_Gas"],
        "rlm_l_gwh": g["rlMmT_L_Gas"] + g["rlMoT_L_Gas"],
        "status": d["statusEN"],
        "source": "THE",
    })

    # --- GASPOOL archive (MWh), 2016-10-01 .. 2021-09-30
    rz = get(GASPOOL_ZIP)
    (arch / "gaspool").mkdir(exist_ok=True)
    (arch / "gaspool" / "verbrauchsdaten-gesamt.zip").write_bytes(rz.content)
    with zipfile.ZipFile(io.BytesIO(rz.content)) as z:
        gp = pd.read_csv(z.open(z.namelist()[0]), sep=";", encoding="utf-8")
    gp["gas_day"] = pd.to_datetime(gp["Datum"], format="%d.%m.%Y")
    num = [c for c in gp.columns if c.endswith("[MWh]")]
    gp[num] = gp[num].apply(pd.to_numeric, errors="coerce") / 1e3  # MWh -> GWh
    gpo = pd.DataFrame({
        "gas_day": gp["gas_day"],
        "slp_gwh": gp[[c for c in num if c.startswith("SLP")]].sum(axis=1),
        "rlm_gwh": gp[[c for c in num if c.startswith("RLM")]].sum(axis=1),
    })

    # --- NCG archive (kWh), 2011-04-01 .. 2021-09-30
    rn = get(NCG_ZIP)
    (arch / "ncg").mkdir(exist_ok=True)
    (arch / "ncg" / "NCG_agg.zip").write_bytes(rn.content)
    with zipfile.ZipFile(io.BytesIO(rn.content)) as z:
        nc = pd.read_csv(z.open(z.namelist()[0]), sep=";", encoding="utf-8")
    nc["gas_day"] = pd.to_datetime(nc["DayOfUse"], format="%d.%m.%Y")
    slp_c = [c for c in nc.columns if "SLP" in c and not c.startswith("Unit")]
    rlm_c = [c for c in nc.columns if "RLM" in c and not c.startswith("Unit")]
    nco = pd.DataFrame({
        "gas_day": nc["gas_day"],
        "slp_gwh": nc[slp_c].apply(pd.to_numeric, errors="coerce").sum(axis=1) / 1e6,
        "rlm_gwh": nc[rlm_c].apply(pd.to_numeric, errors="coerce").sum(axis=1) / 1e6,
    })

    # German total pre-merger = GASPOOL + NCG (both market areas, same gas day)
    pre = gpo.merge(nco, on="gas_day", suffixes=("_gp", "_ncg"), how="inner")
    pre = pd.DataFrame({
        "gas_day": pre["gas_day"],
        "slp_gwh": pre["slp_gwh_gp"] + pre["slp_gwh_ncg"],
        "rlm_gwh": pre["rlm_gwh_gp"] + pre["rlm_gwh_ncg"],
        "status": "final", "source": "GASPOOL+NCG archive",
    })
    pre = pre[pre["gas_day"] < the["gas_day"].min()]

    allc = pd.concat([pre, the], ignore_index=True).sort_values("gas_day")
    allc = allc.drop_duplicates("gas_day", keep="last")
    allc["total_gwh"] = allc["slp_gwh"].fillna(0) + allc["rlm_gwh"].fillna(0)
    # provisional days have no RLM yet -> total would be understated; blank it
    allc.loc[allc["rlm_gwh"].isna(), "total_gwh"] = float("nan")
    allc["gas_day"] = allc["gas_day"].dt.strftime("%Y-%m-%d")
    allc = allc.rename(columns={"gas_day": "date"})
    cols_out = ["date", "slp_gwh", "rlm_gwh", "total_gwh", "slp_h_gwh", "slp_l_gwh", "rlm_h_gwh",
                "rlm_l_gwh", "status", "source"]
    allc = allc.reindex(columns=cols_out).round(3)
    PROC.mkdir(parents=True, exist_ok=True)
    allc.to_csv(PROC / "the_gas_consumption_daily.csv", index=False, encoding="utf-8")
    log(f"consumption: {len(allc)} rows {allc.date.min()}..{allc.date.max()}")
    return allc


# ----------------------------------------------------------------------------------------
# 2) THE price index
# ----------------------------------------------------------------------------------------
def fetch_price():
    out = RAW / "the"
    out.mkdir(parents=True, exist_ok=True)
    r = get(f"{THE_API}/GetAusgleichsenergieFinalTabelle",
            {"DatumStart": "2021-10-01", "DatumEnde": TODAY.isoformat()})
    (out / "ausgleichsenergie_final.json").write_bytes(r.content)
    fin = pd.DataFrame(r.json())
    fin["status"] = "final"
    r2 = get(f"{THE_API}/GetAusgleichsenergieVorlaeufigTabelle")
    (out / "ausgleichsenergie_vorlaeufig.json").write_bytes(r2.content)
    vor = pd.DataFrame(r2.json())
    vor["status"] = "preliminary"
    p = pd.concat([fin, vor], ignore_index=True)
    p["date"] = pd.to_datetime(p["gastag"], format="ISO8601").dt.normalize().dt.strftime("%Y-%m-%d")
    p = p.rename(columns={
        "gastagesindex": "the_gastagesindex_eur_mwh",
        "preisAusgleichsenergiePositiv": "balancing_price_pos_eur_mwh",
        "preisAusgleichsenergieNegativ": "balancing_price_neg_eur_mwh",
        "preisSystemBuy": "system_buy_eur_mwh", "preisSystemSell": "system_sell_eur_mwh"})
    keep = ["date", "the_gastagesindex_eur_mwh", "balancing_price_pos_eur_mwh",
            "balancing_price_neg_eur_mwh", "system_buy_eur_mwh", "system_sell_eur_mwh", "status"]
    p = p[keep].drop_duplicates("date", keep="first").sort_values("date")
    p["source"] = "THE Gastagesindex / Ausgleichsenergiepreise"
    p.to_csv(PROC / "gas_price_daily.csv", index=False, encoding="utf-8")
    log(f"price: {len(p)} rows {p.date.min()}..{p.date.max()}")
    return p


# ----------------------------------------------------------------------------------------
# 3) ENTSOG
# ----------------------------------------------------------------------------------------
# ENTSOG publishes per TSO and per TSO-specific point key; the "Interconnections" point keys
# (e.g. ITP-00209) often carry no data. We therefore download every German TSO (operatorKey) and then
# select a de-duplicated set of canonical points (CANONICAL below), see data/SOURCES_gas_supply.md.
DE_OPERATORS = [f"DE-TSO-{i:04d}" for i in range(1, 21)]

# Canonical (point, operator) pairs: each physical flow counted once. Chosen by cross-checking 2025 annual totals
# against the Bundesnetzagentur press release of 2026-01-12 (Norway 44% of 1031 TWh = 454 TWh; ENTSOG
# ITP-00525+00080+00105 = 456 TWh; NL 247 vs 250; BE 216 vs 214; LNG 106 vs 106). Duplicates deliberately dropped:
#   ITP-00126/00188 (= Dornum ITP-00525 seen by other TSOs), ITP-00081 (= ITP-00105), ITP-00056 (= ITP-00539),
#   second operator of ITP-00019 / ITP-00227, LNG-00079 reported by two TSOs.
# group, kind -> list of (pointKey, operatorKey, direction_de) ; direction 'entry' = into Germany
IMPORTS = {
    "NO": [("ITP-00525", "DE-TSO-0009"), ("ITP-00080", "DE-TSO-0009"), ("ITP-00105", "DE-TSO-0002")],
    "NL": [("ITP-10010", "DE-TSO-0002"), ("ITP-10012", "DE-TSO-0005")],
    "BE": [("ITP-00614", "DE-TSO-0009")],
    "DK": [("ITP-10011", "DE-TSO-0005")],
    "CH": [("ITP-00544", "DE-TSO-0007"), ("ITP-00228", "DE-TSO-0014"), ("ITP-00229", "DE-TSO-0014")],
    "AT": [("ITP-00539", "DE-TSO-0009"), ("ITP-00019", "DE-TSO-0009"), ("ITP-00227", "DE-TSO-0010"), ("ITP-00291", "DE-TSO-0010")],
    "CZ": [("ITP-00537", "DE-TSO-0001"), ("ITP-00538", "DE-TSO-0009")],
    "PL": [("ITP-00497", "DE-TSO-0003"), ("ITP-00096", "DE-TSO-0001")],
    "FR": [("ITP-00137", "DE-TSO-0004"), ("ITP-00540", "DE-TSO-0004")],
    "LU": [("ITP-00072", "DE-TSO-0009")],
    "RU": [("ITP-00501", "DE-TSO-0003"), ("ITP-00120", "DE-TSO-0001")],
}
LNG = {
    "LNG_Wilhelmshaven": [("LNG-00083", "DE-TSO-0009"), ("LNG-00066", "DE-TSO-0009"), ("LNG-00080", "DE-TSO-0009")],
    "LNG_Brunsbuettel": [("LNG-00060", "DE-TSO-0005")],
    "LNG_Stade": [("LNG-00078", "DE-TSO-0005")],
    "LNG_Mukran": [("LNG-00079", "DE-TSO-0018")],
}
# same (point, operator) pairs are used for exports ('exit' direction) of the neighbour groups
AT_LOCATED_STORAGE = {"UGS-00274", "UGS-00273", "UGS-00416", "UGS-00476", "UGS-00301", "UGS-00294", "UGS-00050"}
# Haidach, Haiming (7Fields, RAG), Wolfersberg, Inzenham: physically in Austria/Bavaria and connected to the German grid
# Duplicate storage points (same cavern reported by two TSOs): drop the GUD copy where OGE reports the same site
STORAGE_DUP_DROP = {"UGS-00341", "UGS-00472"}  # Etzel ESE (GUD) = UGS-00349 (OGE); Etzel EGL GASPOOL = UGS-00353 (OGE)


def log_get_json(url, params, retries=8):
    """ENTSOG throttles with 'Too many exports are running' (HTTP 200/4xx) -> back off and retry."""
    for i in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=180)
        except requests.RequestException as e:
            log(f"  request error {e!r}")
            time.sleep(5 * (i + 1))
            continue
        txt = r.text[:200]
        if "Too many exports" in txt:
            time.sleep(8 * (i + 1))
            continue
        if "No result found" in txt:
            return {}
        if r.status_code == 200:
            return r.json()
        log(f"  HTTP {r.status_code} {r.url[:140]}")
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"giving up on {url} {params}")


CLOSED_AFTER_DAYS = 45  # ENTSOG still revises recent days; treat a year as final 45 days after it ends


def year_dir(indicator):
    return RAW / "entsog" / (indicator.replace(" ", "_") + "_years")


def fetch_operator_years(op, indicator, start, end):
    """Year-chunked fetch with one cache file per closed year, so a daily run only downloads the open year(s)."""
    ydir = year_dir(indicator)
    ydir.mkdir(parents=True, exist_ok=True)
    n_cached = n_rows = 0
    for y in range(start.year, end.year + 1):
        f = ydir / f"{op}_{y}.json.gz"
        closed = date(y, 12, 31) + timedelta(days=CLOSED_AFTER_DAYS) < end
        if closed and f.exists():
            n_cached += 1
            continue
        s, e = max(start, date(y, 1, 1)), min(date(y, 12, 31), end)
        j = log_get_json(f"{ENTSOG}/operationaldatas",
                         {"operatorKey": op, "indicator": indicator, "from": s.isoformat(), "to": e.isoformat(),
                          "periodType": "day", "timezone": "CET", "limit": 500000})
        rows = j.get("operationaldatas", [])
        n_rows += len(rows)
        if closed and not rows:  # never cache an empty closed year: it may be a throttled answer; refetch next run
            continue
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            json.dump(rows, fh)
        time.sleep(0.5)  # ENTSOG throttling is handled by log_get_json's backoff
    log(f"  {indicator} {op}: {n_rows} rows fetched, {n_cached} closed year(s) from cache")


def fetch_operator(op, indicator, start, end, chunk="year"):
    if chunk == "year":
        return fetch_operator_years(op, indicator, start, end)
    rawdir = RAW / "entsog" / indicator.replace(" ", "_")
    rawdir.mkdir(parents=True, exist_ok=True)
    rows = []
    s = start
    while s <= end:
        e = min(date(s.year, 12, 31), end) if chunk == "year" else end
        j = log_get_json(f"{ENTSOG}/operationaldatas",
                         {"operatorKey": op, "indicator": indicator, "from": s.isoformat(), "to": e.isoformat(),
                          "periodType": "day", "timezone": "CET", "limit": 500000})
        rows += j.get("operationaldatas", [])
        s = date(s.year + 1, 1, 1) if chunk == "year" else end + timedelta(days=1)
        time.sleep(2)
    with gzip.open(rawdir / f"{op}.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(rows, fh)
    log(f"  {indicator} {op}: {len(rows)} rows")
    return rows


def to_df(recs):
    d = pd.DataFrame(recs)
    if d.empty:
        return d
    d["gas_day"] = pd.to_datetime(d["periodFrom"].str[:10])
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    d["gwh_d"] = d["value"] / 1e6  # kWh/d -> GWh/d
    return d


def fetch_entsog():
    log("ENTSOG physical flows (all German TSOs) ...")
    for op in DE_OPERATORS:
        fetch_operator(op, "Physical Flow", FLOW_START, TODAY)
    log("ENTSOG capacities (last 14 days) ...")
    cs = TODAY - timedelta(days=14)
    for ind in ("Firm Technical", "Firm Booked", "Firm Available"):
        fetch_indicator_all_operators(ind, cs, TODAY)


def fetch_indicator_all_operators(indicator, start, end):
    """One request for every European operator (ENTSOG accepts no operator lists, and the country filter
    is ignored), split into the per-operator files load_raw() reads. 3 requests instead of 60."""
    rawdir = RAW / "entsog" / indicator.replace(" ", "_")
    rawdir.mkdir(parents=True, exist_ok=True)
    j = log_get_json(f"{ENTSOG}/operationaldatas",
                     {"indicator": indicator, "from": start.isoformat(), "to": end.isoformat(),
                      "periodType": "day", "timezone": "CET", "limit": 500000})
    rows = j.get("operationaldatas", [])
    for op in DE_OPERATORS:
        mine = [r for r in rows if r.get("operatorKey") == op]
        with gzip.open(rawdir / f"{op}.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(mine, fh)
    n_de = sum(1 for r in rows if str(r.get("operatorKey", "")).startswith("DE-TSO-"))
    log(f"  {indicator}: {len(rows)} rows for all operators, {n_de} German")
    time.sleep(0.5)


def load_raw(indicator):
    recs = []
    ydir = year_dir(indicator)
    src = ydir if ydir.exists() else RAW / "entsog" / indicator.replace(" ", "_")
    for fn in sorted(src.glob("DE-TSO-*.json.gz")):
        with gzip.open(fn, "rt", encoding="utf-8") as fh:
            recs += json.load(fh)
    d = to_df([r for r in recs if r.get("pointKey")])
    return d


def build_flow_tables():
    d = load_raw("Physical Flow")
    d = d[d["gas_day"] < pd.Timestamp(TODAY)]  # today's gas day (06:00-06:00) is still incomplete
    d["date"] = d["gas_day"].dt.strftime("%Y-%m-%d")
    pair = lambda lst: {(p, o) for p, o in lst}
    rows = []
    for grp, lst in {**IMPORTS, **LNG}.items():
        for (pk, op) in lst:
            x = d[(d.pointKey == pk) & (d.operatorKey == op)].copy()
            x["group"] = grp
            rows.append(x)
    sel = pd.concat(rows, ignore_index=True)
    sel["kind"] = sel["group"].map(lambda g: "lng" if g.startswith("LNG") else "pipeline_or_vip")
    pts = pd.DataFrame({
        "date": sel["date"], "group": sel["group"], "kind": sel["kind"], "point_key": sel["pointKey"],
        "point_label": sel["pointLabel"], "operator_key": sel["operatorKey"], "direction_de": sel["directionKey"],
        "flow_gwh_d": sel["gwh_d"].round(3), "flow_status": sel["flowStatus"]})
    pts = pts.sort_values(["date", "group", "point_key", "direction_de"])
    pts.to_csv(PROC / "gas_flows_daily.csv", index=False, encoding="utf-8")

    # wide table: imports into Germany ('entry') and exports ('exit') by neighbour / LNG terminal
    ent = sel[sel.directionKey == "entry"].groupby(["date", "group"])["gwh_d"].sum(min_count=1).unstack()
    ext = sel[(sel.directionKey == "exit") & (sel.kind != "lng")].groupby(["date", "group"])["gwh_d"].sum(min_count=1).unstack()
    ent.columns = [f"import_{c.lower()}_gwh_d" for c in ent.columns]
    ext.columns = [f"export_{c.lower()}_gwh_d" for c in ext.columns]
    w = ent.join(ext, how="outer").sort_index()
    imp = [c for c in w.columns if c.startswith("import_")]
    exp = [c for c in w.columns if c.startswith("export_")]
    w["import_lng_total_gwh_d"] = w[[c for c in imp if "lng_" in c]].sum(axis=1, min_count=1)
    w["import_pipeline_gross_gwh_d"] = w[[c for c in imp if "lng_" not in c and "total" not in c]].sum(axis=1, min_count=1)
    w["import_total_gross_gwh_d"] = w["import_pipeline_gross_gwh_d"].fillna(0) + w["import_lng_total_gwh_d"].fillna(0)
    w["export_total_gross_gwh_d"] = w[exp].sum(axis=1, min_count=1)
    w["net_import_gwh_d"] = w["import_total_gross_gwh_d"] - w["export_total_gross_gwh_d"].fillna(0)
    w = w.round(3)
    w.index.name = "date"
    w.to_csv(PROC / "gas_flows_daily_by_group.csv", encoding="utf-8")
    log(f"flows: {len(pts)} point rows; {len(w)} daily rows {w.index.min()}..{w.index.max()}")

    # storage (withdrawal = entry into grid, injection = exit to storage); includes Austrian-located sites separately
    st = d[d.pointKey.str.startswith("UGS") & ~d.pointKey.isin(STORAGE_DUP_DROP)].copy()
    st["at_located"] = st.pointKey.isin(AT_LOCATED_STORAGE)
    g = st.groupby(["date", "directionKey", "at_located"])["gwh_d"].sum(min_count=1).unstack(["directionKey", "at_located"])
    out = pd.DataFrame(index=g.index)
    out["withdrawal_de_gwh_d"] = g[("entry", False)]
    out["withdrawal_at_located_gwh_d"] = g[("entry", True)]
    out["injection_de_gwh_d"] = g[("exit", False)]
    out["injection_at_located_gwh_d"] = g[("exit", True)]
    out["withdrawal_total_gwh_d"] = out[["withdrawal_de_gwh_d", "withdrawal_at_located_gwh_d"]].sum(axis=1, min_count=1)
    out["injection_total_gwh_d"] = out[["injection_de_gwh_d", "injection_at_located_gwh_d"]].sum(axis=1, min_count=1)
    out.round(2).to_csv(PROC / "gas_storage_flows_entsog_daily.csv", encoding="utf-8")
    log(f"storage flows: {len(out)} rows")
    return pts, w


def build_capacity_table():
    parts = []
    for ind in ("Firm Technical", "Firm Booked", "Firm Available"):
        parts.append(load_raw(ind))
    caps = pd.concat(parts, ignore_index=True)
    caps = caps.dropna(subset=["gwh_d"])
    caps = caps[caps["pointKey"].str[:3].isin(["ITP", "LNG"])]
    last = caps["gas_day"].max()
    win = caps[caps["gas_day"] >= last - timedelta(days=6)]
    piv = (win.groupby(["pointKey", "pointLabel", "operatorKey", "directionKey", "indicator"])["gwh_d"]
              .mean().unstack("indicator").reset_index())
    piv = piv.rename(columns={"Firm Technical": "firm_technical_gwh_d", "Firm Booked": "firm_booked_gwh_d",
                              "Firm Available": "firm_available_gwh_d"})
    canon = {(p, o): g for g, l in {**IMPORTS, **LNG}.items() for p, o in l}
    piv["canonical_group"] = [canon.get((p, o)) for p, o in zip(piv.pointKey, piv.operatorKey)]
    piv["period"] = f"mean of {(last - timedelta(days=6)).date()}..{last.date()}"
    piv["source"] = "ENTSOG Transparency Platform /operationaldatas"
    piv.round(3).to_csv(PROC / "gas_supply_capacities_entsog_raw.csv", index=False, encoding="utf-8")
    log(f"capacities raw table: {len(piv)} rows")
    return piv


BCM_A_TO_GWH_D = 10.55 * 1000 / 365  # 1 bcm/a ~ 10.55 TWh/a (GCV ~10.55 kWh/m3) -> 28.9 GWh/d


def build_supply_capacities(w, cap_raw):
    """gas_supply_capacities.csv: one row per item with value, unit, source URL and caveat."""
    rows = []

    def add(group, item, value, unit, basis, source, note=""):
        rows.append(dict(group=group, item=item, value=None if value is None else round(float(value), 1),
                         unit=unit, basis=basis, source=source, note=note))

    last = w.index.max()
    win = w.loc[last - timedelta(days=6):last]
    hist = w.loc[last - timedelta(days=3 * 365):last]
    names = {"no": "Norway (Dornum+Emden)", "nl": "Netherlands (VIP TTF-THE H+L)", "be": "Belgium (VIP THE-ZTP)",
             "dk": "Denmark", "lng_wilhelmshaven": "LNG Wilhelmshaven", "lng_brunsbuettel": "LNG Brunsbuettel",
             "lng_stade": "LNG Stade", "lng_mukran": "LNG Mukran", "lng_total": "LNG total",
             "pipeline_gross": "All pipeline imports gross", "total_gross": "All imports gross"}
    for k, label in names.items():
        c = f"import_{k}_gwh_d"
        if c not in w:
            continue
        add(label, "import_mean_last7d", win[c].mean(), "GWh/d", f"{win.index.min().date()}..{last.date()}",
            "ENTSOG operationaldatas Physical Flow (DE TSOs), own aggregation", "flow actually observed")
        add(label, "import_max_observed_3y_p99", hist[c].quantile(0.99), "GWh/d",
            f"{hist.index.min().date()}..{last.date()}", "ENTSOG Physical Flow, own aggregation",
            "99th percentile of daily flows = demonstrated deliverability, not a contractual capacity")
    for k in ("at", "cz", "ch", "pl", "nl", "fr", "total_gross"):
        c = f"export_{k}_gwh_d"
        if c in w:
            add(f"Export {k.upper()}", "export_mean_last7d", win[c].mean(), "GWh/d", f"{win.index.min().date()}..{last.date()}",
                "ENTSOG Physical Flow (DE TSOs)", "gross exit flows; Brandov VIP exports to CZ exceed BNetzA CZ figure (see SOURCES)")
    # ENTSOG capacity (where published)
    if cap_raw is not None and len(cap_raw):
        for _, r in cap_raw[cap_raw.canonical_group.notna()].iterrows():
            for col, nm in (("firm_technical_gwh_d", "firm_technical"), ("firm_booked_gwh_d", "firm_booked"),
                            ("firm_available_gwh_d", "firm_available")):
                if pd.notna(r[col]):
                    add(f"{r.canonical_group} | {r.pointLabel} | {r.directionKey}", nm, r[col], "GWh/d", r.period,
                        "ENTSOG Transparency Platform operationaldatas", "DE TSO side; only points where ENTSOG publishes capacity")
    # LNG nameplate / grid-injection capacities (documented, not from ENTSOG)
    lng = [
        ("LNG Wilhelmshaven 1 (FSRU Hoegh Esperanza)", 4.8, "grid injection 2026, DET", "https://energy-terminal.de/en/terminals"),
        ("LNG Wilhelmshaven 2 (FSRU Excelsior)", 4.3, "grid injection 2026, DET", "https://energy-terminal.de/en/terminals"),
        ("LNG Brunsbuettel (FSRU Hoegh Gannet)", 4.0, "grid injection 2026, DET", "https://energy-terminal.de/en/terminals"),
        ("LNG Stade (FSRU Energos Force)", 1.7, "grid feed-in expected until end of 2026 (3.2 bcm in 2027), DET; commissioned Nov 2026", "https://energy-terminal.de/en/terminals"),
        ("LNG Mukran (Energos Power + Neptune)", 13.5, "nominal regas capacity per SciGRID LNG monitor (operator Deutsche ReGas, not DET)", "https://www.scigrid.de/lng-terminal-monitor.html"),
    ]
    for nm, bcm, basis, src in lng:
        add(nm, "regas_capacity", bcm, "bcm/a", basis, src, f"= {bcm * BCM_A_TO_GWH_D:.0f} GWh/d at 10.55 kWh/m3")
        add(nm, "regas_capacity", bcm * BCM_A_TO_GWH_D, "GWh/d", basis + " (converted)", src, "conversion by this script")
    add("LNG Germany total", "max_technical_feedin", 800, "GWh/d", "INES Nov-2026 press release", "https://energien-speichern.de/ines-gas-szenarien-niedrige-speicherfuellstaende-gefaehrden-versorgungssicherheit-bei-extremer-kaelte/", "bookable capacity assumed fully usable in INES model")
    # storage
    add("Storage Germany", "working_gas_volume", 246.5, "TWh", "GIE/AGSI, as relayed by S&P 2026-11-24", "https://www.spglobal.com/energy/en/news-research/latest-news/natural-gas/112426-germany-gas-supply-risk-low-amid-mild-weather-forecast-bnetza", "FNB Gas/INES: 'rund 250 TWh'; other sources 247.4-247.5 TWh")
    add("Storage Germany", "max_withdrawal_technical_full_storage", 7087, "GWh/d", "AGSI technical value as quoted by gasspeicher.app (secondary)", "https://gasspeicher.app/speicher/", "NOT verified at AGSI; falls continuously with fill level (FNB Gas/INES 2026-10), pore storage fastest")
    add("Storage Germany", "required_fill_1feb_to_keep_withdrawal_capacity", 35, "pct", "FNB Gas/INES Impulspapier Oct 2026", "https://energien-speichern.de/wp-content/uploads/2026/10/FNB-INES-Impuls_Versorgungssicherheit-mit-Speichern-im-aktuellen-und-zukuenftigen-Erdgassystem.pdf", "network-operator view; storage-specific Kennlinien")
    add("System", "imports_NO_NL_BE_LNG_combined", 3000, "GWh/d", "FNB Gas/INES Impulspapier Oct 2026", "https://energien-speichern.de/wp-content/uploads/2026/10/FNB-INES-Impuls_Versorgungssicherheit-mit-Speichern-im-aktuellen-und-zukuenftigen-Erdgassystem.pdf", "storage must add >3 TWh/d when demand reaches up to 6 TWh/d on very cold days")
    out = pd.DataFrame(rows)
    out.to_csv(PROC / "gas_supply_capacities.csv", index=False, encoding="utf-8")
    log(f"gas_supply_capacities.csv: {len(out)} rows")


def build_withdrawal_envelope():
    """Observed German storage withdrawal by fill level (lower bound of capability; withdrawal was demand-driven)."""
    f = PROC / "gas_storage_de_daily.csv"  # written by the storage task (BNetzA/AGSI fill series)
    if not f.exists():
        log("no gas_storage_de_daily.csv -> skip withdrawal envelope")
        return
    d = pd.read_csv(f, parse_dates=["date"])
    d = d.dropna(subset=["fill_pct", "withdrawal_gwh_d"])
    d = d[d.withdrawal_gwh_d > 0]
    bins = list(range(15, 101, 10))
    d["fill_bin"] = pd.cut(d.fill_pct, bins=bins)
    g = d.groupby("fill_bin", observed=True).withdrawal_gwh_d.agg(n_days="count", max_gwh_d="max", p95_gwh_d=lambda x: x.quantile(.95), mean_gwh_d="mean").round(0)
    g.index = g.index.astype(str)
    g.index.name = "fill_pct_bin"
    g["source"] = "own aggregation of gas_storage_de_daily.csv (BNetzA fill series), withdrawal derived from daily fill change"
    g.to_csv(PROC / "gas_storage_withdrawal_envelope_observed.csv", encoding="utf-8")
    log(g.to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-entsog", action="store_true")
    ap.add_argument("--skip-the", action="store_true")
    ap.add_argument("--build-only", action="store_true", help="rebuild ENTSOG tables from raw files, no download")
    a = ap.parse_args()
    PROC.mkdir(parents=True, exist_ok=True)
    if not a.skip_the and not a.build_only:
        fetch_consumption()
        fetch_price()
    if not a.skip_entsog:
        if not a.build_only:
            fetch_entsog()
        pts, w = build_flow_tables()
        w.index = pd.to_datetime(w.index)
        cap = build_capacity_table()
        build_supply_capacities(w, cap)
        build_withdrawal_envelope()
    log("done", datetime.now(TZ).isoformat(timespec="seconds"))


if __name__ == "__main__":
    sys.exit(main())
