#!/usr/bin/env python3
"""Population-weighted German daily temperature 1950-01-01 .. latest day from DWD CDC open data.

Source: DWD Climate Data Center, daily station observations "kl"
(https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/),
historical/ (quality-controlled, up to the end of last year) and recent/ (about the last
500 days, preliminary). No API key, no rate limit.

Method (details in data/SOURCES_temperature.md):
  1. Every city is represented by one primary station plus ordered fallback stations (STATIONS).
  2. Per station, historical and recent files are spliced (historical wins where both exist).
  3. Gaps in the primary series (also the years before a station opened or after it closed)
     are filled from the fallbacks, after subtracting the mean offset (primary - fallback)
     estimated on the days where both stations report, within +-5 years of the gap
     (whole overlap if that window has < 365 common days).
  4. Cities still missing on a day are left out of that day and the weights are rescaled.
  5. Germany = population-weighted mean of the 14 city values (TMK = mean, TNK = min, TXK = max).

Caching: data/raw/dwd/. Historical zips are downloaded once (a new file name appears at DWD
once a year, then the new file is fetched); recent zips are downloaded on every run.
Raw files are never edited, so re-running gives identical output for identical input.

Outputs (data/processed/): temp_de_daily.csv (+ source), temp_de_daily_1950_2009.csv,
temp_climatology_doy.csv (1991-2020), temp_winter_stats.csv, temp_de_dwd_stations.csv.

Exit codes: 0 ok; 1 data or plausibility error; 2 download failed (nothing is written).

Run: cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_temperature_dwd.py
Options: --allow-stale  use cached recent zips if the download fails (exit 0, warning)
         --refresh-history  re-download the historical zips
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "dwd"
PROC_DIR = ROOT / "data" / "processed"
BASE = "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl"
TZINFO = ZoneInfo("Europe/Berlin")

START = pd.Timestamp("1950-01-01")
HDD_BASE_C = 15.0
CLIM_BASE = (1991, 2020)
MIN_COVERAGE = 0.90  # share of total weight needed for the last days to be published
OFFSET_WINDOW_YEARS = 5
MIN_OVERLAP_WINDOW = 365
MIN_OVERLAP_ANY = 60

# City, population in millions (weights), stations: first = primary, then fallbacks in order.
# Station ids and coverage verified against KL_Tageswerte_Beschreibung_Stationen.txt (see
# temp_de_dwd_stations.csv, which the script writes on every run).
STATIONS: list[tuple[str, float, list[str]]] = [
    ("Berlin", 3.7, ["00433", "00403", "00400"]),      # Tempelhof; Dahlem (FU); Buch
    ("Hamburg", 1.9, ["01975", "01981", "01973"]),     # Fuhlsbuettel; Neuwiedenthal; Botanischer Garten
    ("München", 1.5, ["03379", "01262", "03390", "03382"]),  # Stadt; Flughafen; Riem; Bogenhausen
    ("Köln", 1.1, ["02667", "02665", "02968"]),        # Koeln/Bonn; Bot. Garten; Stammheim
    ("Frankfurt", 0.77, ["01420", "01424"]),           # Flughafen; Westend
    ("Stuttgart", 0.63, ["04931", "04928", "04927", "04926", "04933"]),  # Echterdingen; Schnarrenberg; Stadt; Neckartal; Hohenheim
    ("Düsseldorf", 0.62, ["01078", "01079"]),          # Flughafen; Suedfriedhof
    ("Leipzig", 0.62, ["02932", "02928", "02931"]),      # Leipzig/Halle; Holzhausen; Mockau
    ("Dortmund", 0.59, ["01032", "01920", "00555", "13696", "05480", "01303"]),  # Dortmund (closed 1999-09); Hagen-Fley; Bochum; Waltrop; Werl; Essen
    ("Essen", 0.58, ["01303", "00555"]),               # Bredeney; Bochum (backup for gaps)
    ("Bremen", 0.57, ["00691"]),
    ("Dresden", 0.56, ["01048", "01050", "01051"]),    # Klotzsche; Hosterwitz; Strehlen
    ("Hannover", 0.54, ["02014"]),
    ("Nürnberg", 0.52, ["03668", "03667", "03666"]),   # Nuernberg; Netzstall; Buchenbuehl
]
CITY_NAMES = [c[0] for c in STATIONS]
WEIGHTS = pd.Series({c[0]: c[1] for c in STATIONS})
VARS = {"TMK": "t_mean_degc", "TNK": "t_min_degc", "TXK": "t_max_degc"}

HTTP_TIMEOUT = 60
RETRIES = 5
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "energy-germany-data-fetch/2.0"})


class DownloadError(RuntimeError):
    pass


def log(msg: str) -> None:
    print(msg, flush=True)


# --------------------------------------------------------------------------- download
def http_get(url: str) -> bytes:
    last: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            r = SESSION.get(url, timeout=HTTP_TIMEOUT)
            if r.status_code == 404:
                raise DownloadError(f"404 {url}")
            r.raise_for_status()
            return r.content
        except DownloadError:
            raise
        except requests.RequestException as exc:
            last = exc
            wait = min(2 ** attempt, 30)
            print(f"  attempt {attempt}/{RETRIES} failed for {url}: {exc}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise DownloadError(f"giving up on {url}: {last}")


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def fetch_zip(url: str, path: Path) -> None:
    data = http_get(url)
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise DownloadError(f"not a zip file: {url}")
    atomic_write(path, data)


_hist_index: dict[str, str] | None = None


def historical_name(sid: str) -> str:
    """File name of the historical zip for a station (directory listing, fetched once per run)."""
    global _hist_index
    if _hist_index is None:
        html = http_get(f"{BASE}/historical/").decode("utf-8", "replace")
        _hist_index = {m.group(1): m.group(0) for m in re.finditer(r"tageswerte_KL_(\d{5})_\d{8}_\d{8}_hist\.zip", html)}
    if sid not in _hist_index:
        raise DownloadError(f"no historical zip for station {sid}")
    return _hist_index[sid]


def ensure_files(allow_stale: bool, refresh_history: bool) -> dict[str, dict[str, Path | None]]:
    stations = sorted({s for _, _, ids in STATIONS for s in ids})
    files: dict[str, dict[str, Path | None]] = {}
    stale: list[str] = []
    for sid in stations:
        cached = sorted((RAW_DIR / "historical").glob(f"tageswerte_KL_{sid}_*_hist.zip"))
        hist: Path | None = cached[-1] if cached else None
        if hist is None or refresh_history:
            name = historical_name(sid)
            hist = RAW_DIR / "historical" / name
            if not hist.exists() or refresh_history:
                log(f"  download {name}")
                fetch_zip(f"{BASE}/historical/{name}", hist)
            for old in (RAW_DIR / "historical").glob(f"tageswerte_KL_{sid}_*_hist.zip"):
                if old != hist:
                    old.unlink()
        rec: Path | None = RAW_DIR / "recent" / f"tageswerte_KL_{sid}_akt.zip"
        try:
            fetch_zip(f"{BASE}/recent/{rec.name}", rec)
        except DownloadError as exc:
            if str(exc).startswith("404"):
                rec = None  # closed station: no recent product
            elif allow_stale and rec.exists():
                print(f"  WARNING stale recent file for {sid}: {exc}", file=sys.stderr)
                stale.append(sid)
            else:
                raise
        files[sid] = {"historical": hist, "recent": rec}
    if stale:
        print(f"WARNING: used cached recent zips for {stale}", file=sys.stderr)
    return files


def load_station_list() -> pd.DataFrame:
    path = RAW_DIR / "KL_Tageswerte_Beschreibung_Stationen.txt"
    try:
        atomic_write(path, http_get(f"{BASE}/historical/KL_Tageswerte_Beschreibung_Stationen.txt"))
    except DownloadError as exc:
        if not path.exists():
            raise
        print(f"  WARNING using cached station list: {exc}", file=sys.stderr)
    rows = []
    for line in path.read_text(encoding="latin-1").splitlines()[2:]:
        p = line.split()
        if len(p) < 7 or not p[0].isdigit():
            continue
        # id von bis hoehe lat lon name... bundesland abgabe; the name may contain spaces, so
        # take the fixed-width name field.
        rows.append({"station_id": p[0], "from": p[1], "to": p[2], "name": line[61:102].strip()})
    return pd.DataFrame(rows).set_index("station_id")


# --------------------------------------------------------------------------- parse
def read_product(zpath: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zpath) as z:
        member = next(n for n in z.namelist() if n.startswith("produkt_klima_tag"))
        with z.open(member) as f:
            df = pd.read_csv(f, sep=";", skipinitialspace=True, na_values=["-999", "-999.0"], encoding="latin-1")
    df.columns = [c.strip() for c in df.columns]
    df["date"] = pd.to_datetime(df["MESS_DATUM"].astype(str), format="%Y%m%d")
    out = df.set_index("date")[list(VARS)].astype(float)
    return out[~out.index.duplicated(keep="last")]


def load_station(files: dict[str, Path | None]) -> tuple[pd.DataFrame, pd.Series]:
    """Spliced daily TMK/TNK/TXK and a label per day ('hist' or 'recent')."""
    hist = read_product(files["historical"])
    rec = read_product(files["recent"]) if files["recent"] else hist.iloc[0:0]
    rec_new = rec.loc[rec.index.difference(hist.index)]
    df = pd.concat([hist, rec_new]).sort_index()
    df = df.loc[START - pd.Timedelta(days=366):]
    origin = pd.Series(np.where(df.index.isin(rec_new.index), "recent", "hist"), index=df.index)
    return df, origin


# --------------------------------------------------------------------------- merge
def fill_from(primary: pd.Series, observed: pd.Series, fb: pd.Series, idx: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series, float | None]:
    """Fill gaps of `primary` from `fb` with an offset estimated near each gap.

    `observed` marks the days of `primary` usable as reference (primary station plus
    earlier, already offset-corrected fallbacks), so fallbacks chain on the same scale. Returns the filled series, the mask of filled days and the mean offset.
    """
    need = primary.isna() & fb.notna()
    if not need.any():
        return primary, pd.Series(False, index=idx), None
    both = observed & fb.notna()
    diff = (primary - fb)[both]
    filled = primary.copy()
    mask = pd.Series(False, index=idx)
    # contiguous runs of fillable days
    grp = (need != need.shift()).cumsum()
    offsets = []
    delta = pd.Timedelta(days=365 * OFFSET_WINDOW_YEARS)
    for _, run in need[need].groupby(grp[need]):
        lo, hi = run.index.min() - delta, run.index.max() + delta
        window = diff.loc[lo:hi]
        if len(window) < MIN_OVERLAP_WINDOW:
            window = diff
        if len(window) < MIN_OVERLAP_ANY:
            continue
        off = float(window.mean())
        filled.loc[run.index] = fb.loc[run.index] + off
        mask.loc[run.index] = True
        offsets.append(off)
    return filled, mask, (float(np.mean(offsets)) if offsets else None)


def build_city(sids: list[str], stations: dict[str, pd.DataFrame], origins: dict[str, pd.Series], idx: pd.DatetimeIndex):
    """Daily TMK/TNK/TXK for a city plus per-day flags: used_recent, filled, and a fill report."""
    out = {}
    filled_any = pd.Series(False, index=idx)
    recent_any = pd.Series(False, index=idx)
    report = []
    for var in VARS:
        prim = stations[sids[0]][var].reindex(idx)
        cur = prim
        recent_any |= prim.notna() & (origins[sids[0]].reindex(idx) == "recent").fillna(False)
        # Two passes: a fallback without enough overlap with the series so far in pass 1 (for
        # example Leipzig-Mockau, which never overlaps Leipzig/Halle) can use fills from a
        # later fallback as its reference in pass 2.
        for _pass in range(2):
            for sid in sids[1:]:
                fb = stations[sid][var].reindex(idx)
                cur, mask, off = fill_from(cur, cur.notna(), fb, idx)
                if mask.any():
                    filled_any |= mask
                    recent_any |= mask & (origins[sid].reindex(idx) == "recent").fillna(False)
                    report.append({"var": var, "station": sid, "days": int(mask.sum()), "offset_degc": off})
        out[VARS[var]] = cur
    return pd.DataFrame(out), filled_any, recent_any, report


def weighted(city_frames: dict[str, pd.DataFrame], col: str) -> tuple[pd.Series, pd.Series]:
    mat = pd.concat({c: f[col] for c, f in city_frames.items()}, axis=1)
    w = mat.notna().mul(WEIGHTS.reindex(mat.columns), axis=1)
    den = w.sum(axis=1)
    num = mat.fillna(0).mul(WEIGHTS.reindex(mat.columns), axis=1).sum(axis=1)
    return (num / den).where(den > 0), den / WEIGHTS.sum()


def build_series(files) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    stations, origins = {}, {}
    for sid, fl in files.items():
        stations[sid], origins[sid] = load_station(fl)
    last = max(df.index.max() for df in stations.values())
    idx = pd.date_range(START, last, freq="D")
    cities, fill_flags, recent_flags, reports = {}, {}, {}, []
    for name, _, sids in STATIONS:
        f, filled, rec, rep = build_city(sids, stations, origins, idx)
        cities[name], fill_flags[name], recent_flags[name] = f, filled, rec
        reports += [{"city": name, **r} for r in rep]
    out = {}
    for col in VARS.values():
        out[col], cov = weighted(cities, col)
        if col == "t_mean_degc":
            coverage = cov
    df = pd.DataFrame(out)
    n_missing_city = pd.concat({c: f["t_mean_degc"].isna() for c, f in cities.items()}, axis=1).sum(axis=1)
    any_recent = pd.concat(recent_flags, axis=1).any(axis=1)
    df["source"] = pd.Series(np.where(any_recent, "dwd_cdc_recent", "dwd_cdc_hist"), index=idx)
    df["_coverage"] = coverage
    df["_n_missing_city"] = n_missing_city
    return df, pd.concat(cities, axis=1), reports


# --------------------------------------------------------------------------- statistics
def winter_label(y: int) -> str:
    return f"{y}/{str(y + 1)[-2:]}"


def winter_stats(t: pd.Series) -> pd.DataFrame:
    last_obs = t.index.max()
    rows = []
    for y in range(START.year, last_obs.year + 1):
        start, end = pd.Timestamp(y, 10, 1), pd.Timestamp(y + 1, 3, 31)
        seg = t.loc[start:min(end, last_obs)]
        if seg.empty:
            continue
        roll = seg.rolling(14).mean()
        if roll.notna().any():
            e = roll.idxmin()
            cold, cs, ce = float(roll.min()), (e - pd.Timedelta(days=13)).date().isoformat(), e.date().isoformat()
        else:
            cold, cs, ce = np.nan, "", ""
        rows.append({
            "winter": winter_label(y), "winter_start_year": y, "period_start": start.date().isoformat(),
            "period_end_observed": seg.index.max().date().isoformat(), "is_partial": bool(last_obs < end),
            "n_days_observed": int(seg.notna().sum()),
            "hdd_base15_total_degcday": round(float((HDD_BASE_C - seg).clip(lower=0).sum()), 1),
            "mean_t_degc": round(float(seg.mean()), 2),
            "coldest_14d_mean_degc": round(cold, 2) if not np.isnan(cold) else np.nan,
            "coldest_14d_start": cs, "coldest_14d_end": ce,
        })
    df = pd.DataFrame(rows)
    full = ~df["is_partial"]
    df["rank_coldest_by_hdd"] = pd.array([pd.NA] * len(df), dtype="Int64")
    df.loc[full, "rank_coldest_by_hdd"] = df.loc[full, "hdd_base15_total_degcday"].rank(ascending=False, method="min").astype("Int64")
    return df


def climatology(t: pd.Series) -> pd.DataFrame:
    """Day-of-year mean/p10/p90 over CLIM_BASE. 29 Feb excluded; doy on a 365-day scheme."""
    sel = t[(t.index.year >= CLIM_BASE[0]) & (t.index.year <= CLIM_BASE[1])]
    sel = sel[~((sel.index.month == 2) & (sel.index.day == 29))]
    doy = sel.index.day_of_year - ((sel.index.is_leap_year) & (sel.index.month > 2)).astype(int)
    g = sel.groupby(doy)
    out = pd.DataFrame({"doy": g.mean().index, "t_mean_clim_degc": g.mean().values,
                        "t_p10_clim_degc": g.quantile(0.10).values, "t_p90_clim_degc": g.quantile(0.90).values,
                        "n_years": g.count().values})
    out["ref_date_nonleap_2025"] = [(pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(d) - 1)).date().isoformat() for d in out["doy"]]
    return out


# --------------------------------------------------------------------------- main
def write_csv(df: pd.DataFrame, name: str, **kw) -> None:
    path = PROC_DIR / name
    tmp = path.with_suffix(".csv.part")
    df.to_csv(tmp, index=False, encoding="utf-8", float_format="%.2f", **kw)
    os.replace(tmp, path)
    log(f"wrote {path} ({len(df)} rows)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow-stale", action="store_true")
    ap.add_argument("--refresh-history", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    try:
        log("station list")
        st = load_station_list()
        log("download (historical once, recent every run)")
        files = ensure_files(args.allow_stale, args.refresh_history)
    except DownloadError as exc:
        print(f"ERROR download failed: {exc}", file=sys.stderr)
        return 2
    t_dl = time.time() - t0

    df, cities, reports = build_series(files)

    today = datetime.now(TZINFO).date()
    df = df.loc[: pd.Timestamp(today) - pd.Timedelta(days=1)]
    # Publish only up to the last day where enough of the weight reports a value.
    ok = df["_coverage"] >= MIN_COVERAGE
    last = ok[ok].index.max()
    dropped = df.loc[last + pd.Timedelta(days=1):]
    if len(dropped):
        log(f"trimmed {len(dropped)} trailing day(s) with coverage < {MIN_COVERAGE:.0%}: {dropped.index.min().date()}..{dropped.index.max().date()}")
    df = df.loc[:last]

    problems = []
    if df["t_mean_degc"].isna().any():
        problems.append(f"{int(df['t_mean_degc'].isna().sum())} days without a mean")
    if not (-30 < df["t_mean_degc"].min() and df["t_mean_degc"].max() < 35):
        problems.append(f"implausible range {df['t_mean_degc'].min():.1f}..{df['t_mean_degc'].max():.1f}")
    if df[["t_min_degc", "t_max_degc"]].isna().any().any():
        problems.append("missing t_min or t_max on some days")
    if (df["t_min_degc"] > df["t_max_degc"]).any():
        problems.append("t_min > t_max on some days")
    low = df[df["_coverage"] < MIN_COVERAGE]
    if len(low):
        problems.append(f"{len(low)} interior days below {MIN_COVERAGE:.0%} weight coverage, first {low.index[0].date()}")
    if (today - last.date()).days > 5:
        problems.append(f"latest day {last.date()} is more than 5 days old")
    if problems:
        print("ERROR plausibility: " + "; ".join(problems), file=sys.stderr)
        return 1

    # ------------------------------------------------------------ outputs
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    out = df[["t_mean_degc", "t_min_degc", "t_max_degc", "source"]].copy()
    out.index = out.index.strftime("%Y-%m-%d")
    out.index.name = "date"
    out = out.reset_index()
    write_csv(out, "temp_de_daily.csv")
    write_csv(out.loc[out["date"] < "2010-01-01", ["date", "t_mean_degc", "t_min_degc", "t_max_degc", "source"]], "temp_de_daily_1950_2009.csv")
    t = df["t_mean_degc"]
    write_csv(climatology(t), "temp_climatology_doy.csv")
    write_csv(winter_stats(t), "temp_winter_stats.csv")

    own_days = {n: int(cities[n]["t_mean_degc"].notna().sum()) - sum(x["days"] for x in reports if x["city"] == n and x["var"] == "TMK") for n in CITY_NAMES}
    rows = []
    for name, wt, sids in STATIONS:
        for rank, sid in enumerate(sids):
            r = st.loc[sid] if sid in st.index else None
            rep = [x for x in reports if x["city"] == name and x["station"] == sid and x["var"] == "TMK"]
            rows.append({"city": name, "weight_million": wt, "role": "primary" if rank == 0 else f"fallback{rank}",
                         "station_id": sid, "station_name": r["name"] if r is not None else "",
                         "dwd_from": r["from"] if r is not None else "", "dwd_to": r["to"] if r is not None else "",
                         "days_used_tmk": int(sum(x["days"] for x in rep)) if rep else (int(own_days[name]) if rank == 0 else 0),
                         "offset_tmk_degc": round(float(np.mean([x["offset_degc"] for x in rep])), 2) if rep else np.nan})
    write_csv(pd.DataFrame(rows), "temp_de_dwd_stations.csv")

    log(f"\nrange {df.index.min().date()} .. {last.date()}, {len(df)} days; "
        f"days with a city dropped after all fallbacks: {int((df['_n_missing_city'] > 0).sum())}")
    log(f"source counts: {df['source'].value_counts().to_dict()}")
    log(f"runtime: download {t_dl:.1f}s, total {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
