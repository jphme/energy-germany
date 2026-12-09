#!/usr/bin/env python3
"""Population-weighted German temperature FORECAST (16 days) from Open-Meteo.

Writes data/processed/temp_de_forecast.csv: deterministic daily mean plus the 10th, 50th and
90th percentile of the ECMWF IFS 0.25 degree ensemble (51 members) of the weighted daily mean.

Observed history (1950 onwards, daily updated) comes from DWD, see fetch_temperature_dwd.py.

Open-Meteo load per run: 2 HTTP requests, 14 locations each. A location counts as one call per
started 14 days and per 10 variables, so a 16-day request counts about 2 calls per location:
at most about 60 calls per run, against free limits of 600/min, 5,000/h and 10,000/day.

Exit codes: 0 ok; 2 download failed (the existing CSV is left untouched); 1 bad response.

Run: cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_temperature.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "open_meteo"
PROC_DIR = ROOT / "data" / "processed"
TZ = "Europe/Berlin"
TZINFO = ZoneInfo(TZ)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# DWD station data arrive a day or two late; starting the forecast this many days back closes the gap
# between the last observed day and today, which the gas model needs without holes.
PAST_DAYS = 2
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
FORECAST_DAYS = 16

# Name, population in millions (weights), latitude, longitude.
CITIES = [
    ("Berlin", 3.7, 52.5200, 13.4050),
    ("Hamburg", 1.9, 53.5511, 10.0000),
    ("München", 1.5, 48.1351, 11.5820),
    ("Köln", 1.1, 50.9375, 6.9603),
    ("Frankfurt", 0.77, 50.1109, 8.6821),
    ("Stuttgart", 0.63, 48.7758, 9.1829),
    ("Düsseldorf", 0.62, 51.2277, 6.7735),
    ("Leipzig", 0.62, 51.3397, 12.3731),
    ("Dortmund", 0.59, 51.5136, 7.4653),
    ("Essen", 0.58, 51.4556, 7.0116),
    ("Bremen", 0.57, 53.0793, 8.8017),
    ("Dresden", 0.56, 51.0504, 13.7373),
    ("Hannover", 0.54, 52.3759, 9.7320),
    ("Nürnberg", 0.52, 49.4521, 11.0767),
]
CITY_NAMES = [c[0] for c in CITIES]
WEIGHTS = np.array([c[1] for c in CITIES])
LATS = ",".join(str(c[2]) for c in CITIES)
LONS = ",".join(str(c[3]) for c in CITIES)

class DownloadError(RuntimeError):
    pass


HTTP_TIMEOUT = 60
RETRIES = 4
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "energy-germany-data-fetch/2.0"})


def get_json(url: str, params: dict, raw_name: str) -> list[dict]:
    """GET a JSON endpoint with retries, save the raw response, return a list of location blocks."""
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            resp = SESSION.get(url, params=params, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            payload = resp.json()
            RAW_DIR.mkdir(parents=True, exist_ok=True)
            (RAW_DIR / raw_name).write_text(json.dumps(payload), encoding="utf-8")
            # Multi-location requests return a list, a single location returns a dict.
            return payload if isinstance(payload, list) else [payload]
        except (requests.RequestException, ValueError) as exc:
            last_err = exc
            limited = getattr(getattr(exc, "response", None), "status_code", None) == 429
            wait = 30 * attempt if limited else 3 * attempt
            print(f"  attempt {attempt}/{RETRIES} failed for {raw_name}: {exc}; waiting {wait}s", file=sys.stderr)
            if attempt < RETRIES:
                time.sleep(wait)
    raise DownloadError(f"giving up on {url} ({raw_name}): {last_err}")


def weighted_daily(blocks: list[dict], var: str, prefix_key: str | None = None) -> pd.Series:
    """Population-weighted daily mean of one variable across all city blocks.

    Cities with a missing value on a day are left out of that day's mean and the weights
    are renormalised over the remaining cities. Days where no city has a value are NaN.
    The last forecast day often has gaps for some cities, so this keeps that day usable.
    """
    frames = []
    for name, block in zip(CITY_NAMES, blocks):
        daily = block["daily"]
        key = var if prefix_key is None else prefix_key
        s = pd.Series(daily[key], index=pd.to_datetime(daily["time"]), name=name, dtype="float64")
        frames.append(s)
    mat = pd.concat(frames, axis=1)
    avail = mat.notna().astype(float).mul(WEIGHTS, axis=1)
    num = (mat.fillna(0.0) * WEIGHTS).sum(axis=1)
    den = avail.sum(axis=1)
    partial = (mat.isna().any(axis=1)) & (den > 0)
    if partial.any() and prefix_key is None:
        print(f"  {var}: {int(partial.sum())} day(s) with partial city coverage: "
              f"{[d.date().isoformat() for d in mat.index[partial]]}")
    return (num / den).where(den > 0).dropna()


def fetch_forecast() -> pd.DataFrame:
    print("deterministic forecast")
    det_blocks = get_json(
        FORECAST_URL,
        {
            "latitude": LATS,
            "longitude": LONS,
            "daily": "temperature_2m_mean,temperature_2m_min,temperature_2m_max",
            "forecast_days": FORECAST_DAYS,
            "past_days": PAST_DAYS,
            "timezone": TZ,
        },
        "forecast_latest.json",
    )
    det = weighted_daily(det_blocks, "temperature_2m_mean").rename("t_mean_degc")

    print("ensemble forecast (ecmwf_ifs025)")
    ens_blocks = get_json(
        ENSEMBLE_URL,
        {
            "latitude": LATS,
            "longitude": LONS,
            "daily": "temperature_2m_mean",
            "models": "ecmwf_ifs025",
            "forecast_days": FORECAST_DAYS,
            "past_days": PAST_DAYS,
            "timezone": TZ,
        },
        "ensemble_ecmwf_ifs025_latest.json",
    )
    if len(ens_blocks) != len(CITIES):
        raise RuntimeError(f"expected {len(CITIES)} ensemble locations, got {len(ens_blocks)}")
    member_keys = [k for k in ens_blocks[0]["daily"] if k.startswith("temperature_2m_mean")]
    member_series = {}
    for key in member_keys:
        member_series[key] = weighted_daily(ens_blocks, "temperature_2m_mean", prefix_key=key)
    members = pd.DataFrame(member_series)
    ens = pd.DataFrame(
        {
            "ens_p10": members.quantile(0.10, axis=1),
            "ens_p50": members.quantile(0.50, axis=1),
            "ens_p90": members.quantile(0.90, axis=1),
        }
    )
    out = det.to_frame().join(ens, how="outer").sort_index()
    out.index.name = "date"
    print(f"  ensemble members incl. control: {len(member_keys)}")
    return out



def main() -> int:
    try:
        fc = fetch_forecast()
    except DownloadError as exc:
        print(f"ERROR download failed: {exc}", file=sys.stderr)
        return 2
    except (KeyError, RuntimeError) as exc:
        print(f"ERROR unexpected response: {exc}", file=sys.stderr)
        return 1
    today = pd.Timestamp(datetime.now(TZINFO).date())
    if fc["t_mean_degc"].dropna().empty or fc.index.min() < today - pd.Timedelta(days=PAST_DAYS + 1) or not fc["t_mean_degc"].dropna().between(-40, 45).all():
        print("ERROR plausibility check on forecast failed", file=sys.stderr)
        return 1
    print(f"forecast {fc.index.min().date()} .. {fc.index.max().date()}, {len(fc)} days, NaN share {fc.isna().mean().round(3).to_dict()}")
    out = fc.reset_index()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    path = PROC_DIR / "temp_de_forecast.csv"
    tmp = path.with_suffix(".csv.part")
    out.to_csv(tmp, index=False, encoding="utf-8", float_format="%.2f")
    os.replace(tmp, path)
    print(f"wrote {path} ({len(out)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
