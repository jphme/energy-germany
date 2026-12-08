"""Fetch day-ahead prices, cross-border flows and generation from the Energy-Charts API.
Re-runnable; 'today' comes from datetime. Raw JSON -> data/raw/energycharts_prices_flows/, tidy CSV -> data/processed/.
"""
import json, time, datetime as dt
from pathlib import Path
import pandas as pd, requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/energycharts_prices_flows"; RAW.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "data/processed"; OUT.mkdir(parents=True, exist_ok=True)
API = "https://api.energy-charts.info"
TZ = "Europe/Berlin"
today = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).date()
WIN_START = dt.date(today.year, 11, 23)  # window start this winter
if WIN_START > today: WIN_START = dt.date(today.year - 1, 11, 23)
S = requests.Session()

def get(ep, **p):
    key = ep.strip("/") + "_" + "_".join(f"{k}-{v}" for k, v in p.items())
    cached = RAW / f"{key}.json"
    past = all(str(v) < today.isoformat() for k, v in p.items() if k == "end")
    if past and cached.exists():
        return json.loads(cached.read_text())
    for i in range(6):
        time.sleep(1.0)
        try:
            r = S.get(f"{API}/{ep}", params=p, timeout=90)
            if r.status_code == 200:
                (RAW / f"{key}.json").write_text(r.text); return r.json()
            print("HTTP", r.status_code, r.url)
        except requests.RequestException as e:
            print("retry", e)
        time.sleep(10 * (i + 1))
    raise RuntimeError(f"failed {ep} {p}")

def ts(u): return pd.to_datetime(u, unit="s", utc=True).tz_convert(TZ)

def price(start, end):
    d = get("price", bzn="DE-LU", start=start, end=end)
    return pd.DataFrame({"timestamp": ts(d["unix_seconds"]), "price_dayahead_eur_mwh": d["price"]})

def flows(ep, start, end):
    d = get(ep, country="de", start=start, end=end)
    df = pd.DataFrame({c["name"]: c["data"] for c in d["countries"]}, index=ts(d["unix_seconds"]))
    df.index.name = "timestamp"
    return df.mul(1000)  # GW -> MW

def winter_of(d): return d.year if d.month >= 7 else d.year - 1

# 1) day-ahead, this window (incl. tomorrow)
tom = today + dt.timedelta(days=2)
p = price(WIN_START.isoformat(), tom.isoformat()).dropna()
p = p.drop_duplicates("timestamp")
p.to_csv(OUT / "ec_price_dayahead.csv", index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
print("dayahead", len(p), p.timestamp.min(), p.timestamp.max())

# price history: Oct-Mar, winters 2021/22..current, month by month
frames = []
for w in range(2021, winter_of(today) + 1):
    for y, m in [(w,10),(w,11),(w,12),(w+1,1),(w+1,2),(w+1,3)]:
        a = dt.date(y, m, 1)
        if a > today: continue
        b = (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        b = min(b - dt.timedelta(days=1), today + dt.timedelta(days=2))  # 'end' is inclusive
        df = price(a.isoformat(), b.isoformat()); df["winter"] = f"{w}/{str(w+1)[2:]}"; frames.append(df)
h = pd.concat(frames).dropna(subset=["price_dayahead_eur_mwh"]).drop_duplicates("timestamp")
h["date"] = h.timestamp.dt.date
h["month"] = h.timestamp.dt.strftime("%Y-%m")
agg = lambda g: g.groupby(list(g.columns[:0]) or None) if False else None
d = h.groupby(["winter", "date"]).price_dayahead_eur_mwh.agg(
    price_mean_eur_mwh="mean", price_max_eur_mwh="max", price_min_eur_mwh="min", n_prices="count").reset_index()
d["date"] = pd.to_datetime(d["date"])
d = d[((d.date.dt.month == 11) & (d.date.dt.day >= 15)) | (d.date.dt.month == 12)]
d.round(2).to_csv(OUT / "ec_price_history_daily.csv", index=False, date_format="%Y-%m-%d")
m = h.groupby(["winter", "month"]).price_dayahead_eur_mwh.agg(
    price_mean_eur_mwh="mean", price_max_eur_mwh="max", price_min_eur_mwh="min", n_prices="count").reset_index()
m.round(2).to_csv(OUT / "ec_price_history_monthly.csv", index=False)
print("history daily", len(d), "monthly", len(m))

# 3) flows this window
start, end = WIN_START.isoformat(), today.isoformat()
phys = flows("cbpf", start, end); comm = flows("cbet", start, end)
phys.columns = [f"phys_{c.lower().replace(' ','_')}_mw" for c in phys.columns]
comm.columns = [f"comm_{c.lower().replace(' ','_')}_mw" for c in comm.columns]
fl = phys.join(comm, how="outer").rename(columns={"phys_sum_mw": "phys_total_net_import_mw", "comm_sum_mw": "comm_total_net_import_mw"})
fl.reset_index().to_csv(OUT / "ec_crossborder_15min.csv", index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
print("flows", fl.shape, fl.index.min(), fl.index.max())

# daily net import per neighbour (GWh) for this window
dly = fl.groupby(fl.index.date).agg(lambda s: s.mean() * 24 / 1000)  # mean MW*24h/1000 = GWh
dly.columns = [c.replace("_mw", "_gwh") for c in dly.columns]
cnt = fl.groupby(fl.index.date).size().rename("n_quarter_hours")
dly = dly.join(cnt); dly.index.name = "date"
dly.round(2).to_csv(OUT / "ec_crossborder_daily.csv")

# prior winters same window (Nov 23 - Dec 8-ish; same day-of-year span)
span = (today - WIN_START).days
rows = []
for y in range(2022, WIN_START.year + 1):
    a = dt.date(y, 11, 23); b = a + dt.timedelta(days=span)
    for ep, tag in [("cbet", "comm"), ("cbpf", "phys")]:
        try:
            f = flows(ep, a.isoformat(), b.isoformat())["sum"]
        except Exception as e:
            print("fail", y, ep, e); continue
        g = f.groupby(f.index.date).agg(["mean", "count"])
        for dd, r in g.iterrows():
            rows.append({"winter": f"{y}/{str(y+1)[2:]}", "date": dd, "kind": tag,
                         "net_import_gwh": round(r["mean"] * 24 / 1000, 2), "n_quarter_hours": int(r["count"])})
hist = pd.DataFrame(rows).pivot_table(index=["winter", "date"], columns="kind", values="net_import_gwh").reset_index()
hist = hist.rename(columns={"comm": "comm_net_import_gwh", "phys": "phys_net_import_gwh"})
hist.to_csv(OUT / "ec_crossborder_daily_history.csv", index=False)
print("hist", hist.shape)

# generation for join with spikes
pp = get("public_power", country="de", start=start, end=(today + dt.timedelta(days=1)).isoformat())
g = pd.DataFrame({c["name"]: c["data"] for c in pp["production_types"]}, index=ts(pp["unix_seconds"])); g.index.name = "timestamp"
g.to_csv(RAW / "public_power_window_tidy.csv", date_format="%Y-%m-%dT%H:%M:%S%z")
print("done")
