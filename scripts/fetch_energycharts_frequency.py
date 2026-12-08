"""Grid frequency (1 s) from Energy-Charts /frequency; daily stress statistics.
Window: last 16 days up to today and the same calendar window one year earlier."""
import json, time, datetime as dt, pathlib, requests, pandas as pd, numpy as np
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT/"data/raw/energycharts_frequency"; RAW.mkdir(parents=True, exist_ok=True)
OUT = ROOT/"data/processed"; TZ = ZoneInfo("Europe/Berlin")
today = dt.datetime.now(TZ).date()
days = [today - dt.timedelta(d) for d in range(15, -1, -1)]
days += [d.replace(year=d.year-1) for d in days]
def fetch(d):
    p = RAW/f"freq_{d}.json"
    if p.exists() and d < today: return json.loads(p.read_text())
    for a in range(5):
        r = requests.get("https://api.energy-charts.info/frequency",
            params={"country":"de","start":str(d),"end":str(d)}, timeout=90,
            headers={"User-Agent":"energy-germany-research/0.1"})
        if r.status_code == 429: time.sleep(5*(a+1)); continue
        r.raise_for_status(); p.write_text(r.text); return r.json()
    raise RuntimeError(d)
rows = []
for d in sorted(days):
    j = fetch(d); time.sleep(1)
    f = pd.Series(j.get("data") or j.get("frequency") or [], dtype=float)
    f = f[(f > 45) & (f < 55)]
    if f.empty: continue
    m = f.rolling(60, min_periods=30).mean().dropna()
    rows.append(dict(date=str(d), n_samples=len(f), freq_mean_hz=f.mean(), freq_min_hz=f.min(), freq_max_hz=f.max(),
        freq_1min_min_hz=m.min(), freq_1min_max_hz=m.max(),
        share_outside_50mhz_pct=100*((f-50).abs()>0.05).mean(),
        share_outside_100mhz_pct=100*((f-50).abs()>0.10).mean()))
df = pd.DataFrame(rows).round(4); df.to_csv(OUT/"ec_frequency_daily_stats.csv", index=False)
print(df.to_string()); print(len(df), df.isna().mean().mean())
