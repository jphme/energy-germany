"""Daily gas-balance scenario model for Germany, winter 2026/27 (the winter is derived from the data, see Ctx).

Run:  cd /Users/jph/dev/energy-germany && uv run --frozen python model/gas_model.py   (then: uv run --frozen python model/make_gas_doc.py)

Chain: temperature path -> domestic demand (regression on effective temperature)
-> net supply (imports + production - exports + balance offset + central uplift)
-> storage withdrawal limited by a fill-dependent deliverability curve -> unmet demand.
Method, assumptions, backtests and limits: model/GAS_MODEL.md (generated from out/gas_summary.json).
All tunable numbers live in Params below. No calendar date is hard-coded: the winter, the forecast end, the backtest
windows and the stress start dates are derived from the data (class Ctx).
Units: demand/flows in GWh/d, storage in TWh, fill in % of working gas volume (WGV).
"""
from __future__ import annotations

import json
import os
import warnings
from dataclasses import dataclass, asdict, replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import statsmodels.api as sm
from dateutil.easter import easter

warnings.filterwarnings("ignore", category=FutureWarning)

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("GAS_MODEL_DATA", ROOT / "data" / "processed"))   # env overrides only for tests
RAW = Path(os.environ.get("GAS_MODEL_RAW", ROOT / "data" / "raw"))
OUT = Path(os.environ.get("GAS_MODEL_OUT", ROOT / "model" / "out"))


# --------------------------------------------------------------------------- parameters
@dataclass
class Params:
    # ---- demand regression (THE SLP+RLM total, GWh/d)
    fit_first_winter: int = 2023           # post-crisis regime: winters 2023/24 .. current winter (Oct-Apr)
    outlier_sigma: float = 4.0             # automatic exclusion: |resid| > k * robust sd (MAD); catches data errors such as a doubled RLM day
    # effective temperature T_eff = w0*T_d + w1*T_{d-1} + w2*T_{d-2}; weights and heating base are grid-searched
    search_lags: bool = True
    lag_weights_default: tuple = (0.5, 0.3, 0.2)
    heat_base_default: float = 15.0
    heat_base_grid: tuple = (13.0, 14.0, 15.0, 16.0, 17.0)
    # optional second slope below cold_kink (off by default: no robust curvature, see GAS_MODEL.md)
    use_cold_kink: bool = False            # FREE second slope (only used by the diagnostic test in _cold_term_test)
    cold_kink_degc: float = 0.0
    # default demand model: slope below cold_kink_degc is reduced by the magnitude estimated on the pre-crisis winters
    # (most cold days), applied on top of the post-crisis fit. "linear" switches it off (sensitivity).
    cold_kink_mode: str = "pre_crisis_fixed"
    cold_fixed_slope: float | None = None  # runtime value (GWh/d per degC below the kink), set from the pre-crisis estimate
    pre_crisis_check: tuple = (2016, 2021)   # winters for the cold-kink cross-check
    level_window_days: int = 42            # demand level correction: mean residual of the last N days
    rlm_share_window_days: int = 28        # RLM share of demand (demand-response stress)

    # ---- temperature
    forecast_bias_fallback_k: float = 0.46     # DWD minus Open-Meteo forecast source, Dec-Mar mean, used if it cannot be computed
    forecast_bias_since: str = "2023-01-01"    # period for the monthly DWD - Open-Meteo difference
    forecast_bias_min_days: int = 60

    # ---- supply
    supply_anchor_days: int = 14           # imports/production/exports anchored on the last N days
    export_cap_quantile: float = 0.99
    balance_offset_window_days: int = 42   # mass-balance offset window (demand - net supply - published storage withdrawal)

    # ---- storage
    cushion_pct: float = 2.0               # unusable cushion
    injection_cap_gwh: float = 3000.0      # max net injection (assumption; only matters in April)
    # withdrawal capacity W(fill): knots (fill %, TWh/d); linear between, flat above the last knot, 0 below the first.
    # default: data-based, see storage_deliverability_* files and the "withdrawal_curve_source" text in the summary.
    w_default: tuple = ((2.0, 0.0), (8.0, 1.1), (15.0, 2.2), (25.0, 3.7), (35.0, 5.5), (100.0, 5.5))
    w_cautious: tuple = ((2.0, 0.0), (10.0, 1.0), (60.0, 5.5), (100.0, 5.5))   # decline from 60 % fill (previous default)
    w_bottom_up_cap_twh: float = 5.5       # "optimistic bottom-up" = sums of operator maxima by fill bin, capped here

    # ---- scenarios (month-day strings are applied in the target winter's calendar year, i.e. January = winter start year + 1)
    lng_squeeze_factor: float = 0.5        # German LNG send-out x0.5 from lng_squeeze_start
    lng_squeeze_start: str = "01-01"
    lng_extra_gwh: float = 300.0           # "optimistisch": extra net supply from LNG (German terminals near record + NL/BE) from lng_extra_start
    lng_extra_start: str = "01-01"
    norway_outage_gwh: float = 500.0
    norway_outage_start: str = "01-15"
    norway_outage_days: int = 21
    demand_response_share: float = 0.10    # RLM demand reduction
    demand_response_start: str = "01-01"
    detrend_ref_winter: int | None = None  # None -> current winter
    trend_fallback_c_per_decade: float = 0.35   # only if fewer than trend_min_years winters exist
    trend_min_years: int = 40
    cold_snap_src: tuple = ("2012-01-30", "2012-02-12")   # historic 14-day cold wave inserted into early February of the 2010/11 replay
    cold_snap_dst: str = "02-01"
    since_first_winter: int = 1991         # set "since_1991_detrended"
    recent_first_winter: int = 2010        # set "recent_raw"
    cold_ref_winter: int = 2009            # INES reference "weather year 2010" = Jan-Mar 2010 = winter 2009/10
    # central supply uplift: ONE fitted parameter (GWh/d added to net supply), None = fit it on the two most recent backtest windows
    supply_uplift_gwh: float | None = None
    uplift_round: float = 5.0
    sens_uplift_delta_gwh: float = 80.0
    first_backtest_winter: int = 2023
    # thresholds for the unmet-demand counts
    unmet_any_twh: float = 0.05

    # ---- INES reference numbers (plausibility check, not a target)
    ines_normal_fill_1apr: float = 28.0
    ines_cold2010_shortfall_twh: tuple = (6.6, 6.2, 5.9)
    ines_max_daily_shortfall_gwh: float = 1700.0


P = Params()
LEVELS = ["pessimistisch", "zentral", "optimistisch"]
STRESSES = ["lng_squeeze", "norway_outage", "demand_response"]
SUPPLY_CASES = LEVELS + STRESSES
CENTRAL = "zentral"
W_VARIANT_NAMES = ["default", "cautious", "bottom_up"]
CTX = SimpleNamespace()   # filled in main()


def make_ctx(last_day: pd.Timestamp, fc: pd.DataFrame) -> SimpleNamespace:
    """Calendar values derived from the data (no hard-coded dates)."""
    ws = last_day.year if last_day.month >= 8 else last_day.year - 1          # winter start year
    c = SimpleNamespace(ws=ws, last_day=last_day, sim_start=last_day + pd.Timedelta(days=1), sim_end=pd.Timestamp(ws + 1, 4, 30))
    fc_ok = fc["ens_p50"].dropna()
    c.fc_end = fc_ok.index[-1] if len(fc_ok) else last_day
    c.replay_start = c.fc_end + pd.Timedelta(days=1)
    md = lambda s: pd.Timestamp(f"{ws + 1}-{s}")
    c.lng_squeeze_start, c.lng_extra_start = md(P.lng_squeeze_start), md(P.lng_extra_start)
    c.norway_start, c.dr_start = md(P.norway_outage_start), md(P.demand_response_start)
    c.dates_fill = {"feb1": md("02-01"), "apr1": md("04-01"), "mar1": md("03-01"), "jan1": md("01-01")}
    d = md("01-13")
    c.curve_date = d + pd.Timedelta(days=(2 - d.dayofweek) % 7)   # first Wednesday on/after 13 Jan
    c.detrend_ref = P.detrend_ref_winter or ws
    return c


def fill_key(ts: pd.Timestamp) -> str:
    return f"fill_{ts.year}_{ts.month:02d}_{ts.day:02d}"


# --------------------------------------------------------------------------- data
def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name, parse_dates=["date"]).set_index("date")


def load_temperature() -> tuple[pd.Series, bool]:
    """DWD station-based population-weighted daily mean. Returns (series, long_history_available)."""
    t = rd("temp_de_daily.csv")["t_mean_degc"]
    long_file = DATA / "temp_de_daily_1950_2009.csv"
    if t.index.min() > pd.Timestamp("1955-01-01") and long_file.exists():
        t = pd.concat([rd("temp_de_daily_1950_2009.csv")["t_mean_degc"], t])
        t = t[~t.index.duplicated(keep="last")].sort_index()
    t = t.asfreq("D")
    return t, bool(t.index.min() <= pd.Timestamp("1955-01-01"))


def load_forecast(temp: pd.Series) -> tuple[pd.DataFrame, dict]:
    """Open-Meteo/ECMWF ensemble forecast, bias-corrected to the DWD series by calendar month."""
    fc = rd("temp_de_forecast.csv")
    info = {"method": "constant", "constant_k": P.forecast_bias_fallback_k, "by_month_k": {}}
    snap = sorted((RAW / "open_meteo").glob("temp_de_daily_openmeteo_snapshot_*.csv"))
    diff_by_month = {}
    if snap:
        om = pd.read_csv(snap[-1], parse_dates=["date"]).set_index("date")["t_mean_degc"]
        c = pd.concat([temp.rename("dwd"), om.rename("om")], axis=1).dropna()
        c = c[c.index >= pd.Timestamp(P.forecast_bias_since)]
        c["d"] = c.dwd - c.om
        g = c.groupby(c.index.month).d
        diff_by_month = {int(m): float(v) for m, v in g.mean().items() if int(g.count()[m]) >= P.forecast_bias_min_days}
        info.update(method="monthly mean DWD - Open-Meteo archive", snapshot=snap[-1].name, since=P.forecast_bias_since,
                    by_month_k={m: round(v, 2) for m, v in diff_by_month.items()})
    adj = pd.Series([diff_by_month.get(d.month, P.forecast_bias_fallback_k) for d in fc.index], index=fc.index)
    for col in ("t_mean_degc", "ens_p10", "ens_p50", "ens_p90"):
        fc[col] = fc[col] + adj
    info["applied_to_forecast_k"] = {str(d.date()): round(float(a), 2) for d, a in list(adj.items())[:1]}
    info["mean_applied_k"] = round(float(adj.mean()), 2)
    return fc, info


def holiday_sets(years):
    xmas, hol = set(), set()
    for y in years:
        e = pd.Timestamp(easter(y))
        hol |= {e - pd.Timedelta(days=2), e + pd.Timedelta(days=1), pd.Timestamp(y, 10, 3)}  # Good Friday, Easter Monday, 3 Oct
        for d in pd.date_range(f"{y}-12-24", f"{y + 1}-01-01"):
            xmas.add(d)
    hol -= xmas
    return hol, xmas


def calendar_features(dates: pd.DatetimeIndex) -> pd.DataFrame:
    hol, xmas = holiday_sets(range(dates.year.min() - 1, dates.year.max() + 1))
    X = pd.DataFrame(index=dates)
    for k in range(1, 7):
        X[f"wd{k}"] = (dates.day_of_week == k).astype(float)
    X["hol"] = [float(d in hol) for d in dates]
    X["xmas"] = [float(d in xmas) for d in dates]
    X["seas"] = np.cos(2 * np.pi * (dates.dayofyear - 355) / 365.0)  # +1 at 21 Dec
    return X


def t_eff(temp: pd.Series, w) -> pd.Series:
    return w[0] * temp + w[1] * temp.shift(1) + w[2] * temp.shift(2)


# --------------------------------------------------------------------------- demand model
@dataclass
class DemandModel:
    weights: tuple
    base: float
    params: pd.Series
    use_cold: bool
    cold_kink: float
    resid_sd: float = 0.0
    r2: float = 0.0
    n: int = 0
    cold_fixed: float = 0.0   # fixed extra slope below the kink (GWh/d per degC), not estimated in this fit

    def predict(self, dates: pd.DatetimeIndex, teff: pd.Series) -> pd.Series:
        X = self.design(dates, teff)
        out = X @ self.params[X.columns]
        if self.cold_fixed:
            out = out + self.cold_fixed * np.maximum(0.0, P.cold_kink_degc - teff.reindex(dates))
        return out

    def design(self, dates, teff):
        te = teff.reindex(dates)
        X = calendar_features(dates)
        X.insert(0, "hdd", np.maximum(0.0, self.base - te))
        if self.use_cold:
            X.insert(1, "cold", np.maximum(0.0, self.cold_kink - te))
        X.insert(0, "const", 1.0)
        return X


def fit_demand(cons: pd.Series, temp: pd.Series, first_winter: int, last_date=None, weights=None, base=None,
               search=True, last_winter=None):
    """OLS of total demand on HDD(T_eff), weekday, holiday, Christmas, seasonal term. Returns (model, fit-frame)."""
    df = pd.DataFrame({"y": cons, "T": temp}).dropna(subset=["y", "T"])
    df["winter"] = [d.year if d.month >= 7 else d.year - 1 for d in df.index]
    df = df[((df.index.month >= 10) | (df.index.month <= 4)) & (df.winter >= first_winter)]
    if last_winter is not None:
        df = df[df.winter <= last_winter]
    if last_date is not None:
        df = df[df.index <= pd.Timestamp(last_date)]
    df["outlier"] = False
    kfix = float(P.cold_fixed_slope or 0.0)

    def adj(w):   # fixed cold-kink contribution, removed from y before the OLS and added back to the fit
        return kfix * np.maximum(0.0, P.cold_kink_degc - t_eff(temp, w).reindex(df.index))

    def build(w, b):
        m = DemandModel(w, b, pd.Series(dtype=float), P.use_cold_kink, P.cold_kink_degc)
        return m, m.design(df.index, t_eff(temp, w))

    def ols(w, b, mask):
        m, X = build(w, b)
        res = sm.OLS((df.y - adj(w))[mask], X[mask]).fit()
        return m, X, res

    w0 = weights or P.lag_weights_default
    b0 = base or P.heat_base_default
    ok = ~df.outlier
    for _ in range(2):   # robust outlier flagging with the default specification
        m, X, res = ols(w0, b0, ok)
        r = df.y - adj(w0) - X @ res.params
        mad = 1.4826 * np.median(np.abs(r[ok] - np.median(r[ok])))
        df.loc[np.abs(r) > P.outlier_sigma * mad, "outlier"] = True
        ok = ~df.outlier
    if search and weights is None:
        best = None
        for a in np.arange(0.2, 1.001, 0.1):
            for c in np.arange(0.0, 0.801, 0.1):
                e = 1 - a - c
                if e < -1e-9:
                    continue
                for b in P.heat_base_grid:
                    w = (round(a, 1), round(c, 1), round(max(e, 0), 1))
                    m, X = build(w, b)
                    ya = (df.y - adj(w)).values
                    beta, *_ = np.linalg.lstsq(X[ok].values, ya[ok.values], rcond=None)
                    sse = float(((ya[ok.values] - X[ok].values @ beta) ** 2).sum())
                    if best is None or sse < best[0]:
                        best = (sse, w, b)
        w0, b0 = best[1], best[2]
    m, X, res = ols(w0, b0, ok)
    m.params = res.params
    m.resid_sd = float(np.sqrt(res.mse_resid))
    m.r2 = float(res.rsquared)
    m.n = int(ok.sum())
    m.cold_fixed = kfix
    df["fitted"] = X @ res.params + adj(w0)
    df["t_eff"] = t_eff(temp, w0).reindex(df.index)
    df["resid"] = df.y - df.fitted
    m._ols = res
    return m, df


# --------------------------------------------------------------------------- supply calibration
def build_flow_frame() -> pd.DataFrame:
    """Daily flows. Storage withdrawal is the published AGSI net withdrawal (not diff of the stock, which has revision jumps)."""
    im, ex, pr = rd("gas_imports.csv"), rd("gas_exports.csv"), rd("gas_production_de.csv")
    st = rd("gas_storage_de_daily.csv")
    f = pd.DataFrame({
        "imp_total": im.total_import_gwh_d, "lng": im.lng_de_terminals_gwh_d.fillna(0.0),
        "exp": ex.total_export_gwh_d, "prod": pr.Produktion, "wd": -st.net_injection_gwh_d,
    })
    f["imp_pipe"] = f.imp_total - f.lng
    return f


def mad_filter(x: pd.Series, k=3.5) -> pd.Series:
    x = x.dropna()
    s = 1.4826 * np.median(np.abs(x - np.median(x)))
    return x[np.abs(x - np.median(x)) <= k * s]


@dataclass
class Anchors:
    """Everything calibrated to a window of recent days (re-estimated for each backtest)."""
    imp_pipe: float
    lng_base: float
    prod: float
    exp_e0: float          # export intercept at HDD = 0
    exp_e1: float          # export slope GWh/d per degree-day
    exp_cap: float
    bias: float            # demand level correction (additive)
    balance_offset: float  # added to net supply so that demand - supply - storage balances on average
    rlm_share: float
    window: tuple = ("", "")
    uplift: float = 0.0    # central uplift of net supply (GWh/d); not used by "pessimistisch"


def calibrate(flows, cons, rlm, temp, dm: DemandModel, e1: float, exp_cap: float, as_of=None, window=None) -> Anchors:
    """as_of: use the days up to and including as_of. window=(start,end) overrides (oracle backtests)."""
    def win(n):
        if window is not None:
            return slice(window[0], window[1])
        return slice(pd.Timestamp(as_of) - pd.Timedelta(days=n - 1), pd.Timestamp(as_of))
    w_sup = flows.loc[win(P.supply_anchor_days)].dropna(subset=["imp_total", "exp"])
    hdd = np.maximum(0.0, dm.base - t_eff(temp, dm.weights)).reindex(w_sup.index)
    e0 = float(w_sup.exp.mean() - e1 * hdd.mean())
    idx = flows.loc[win(P.level_window_days)].index
    r = (cons.reindex(idx) - dm.predict(idx, t_eff(temp, dm.weights))).dropna()
    bias = float(mad_filter(r, 4.0).mean())
    w_b = flows.loc[win(P.balance_offset_window_days)]
    ns = w_b.imp_total + w_b["prod"] - w_b.exp
    gap = cons.reindex(w_b.index) - ns - w_b.wd
    offset = float(mad_filter(gap).mean())
    rl = (rlm / cons).reindex(flows.loc[win(P.rlm_share_window_days)].index).dropna()
    return Anchors(
        imp_pipe=float(w_sup.imp_pipe.mean()), lng_base=float(w_sup.lng.mean()), prod=float(w_sup["prod"].median()),
        exp_e0=e0, exp_e1=e1, exp_cap=exp_cap, bias=bias, balance_offset=offset,
        rlm_share=float(rl.mean()), window=(str(w_sup.index[0].date()), str(w_sup.index[-1].date())),
    )


# --------------------------------------------------------------------------- withdrawal curves
def w_curve(knots):
    xs = np.array([k[0] for k in knots])
    ys = np.array([k[1] for k in knots]) * 1000.0
    return lambda fill: float(np.interp(fill, xs, ys, left=0.0))


def bottom_up_knots():
    """'Optimistic bottom-up' curve: sum of operator maxima per fill bin (non-simultaneous, so an upper bound)."""
    f = DATA / "storage_deliverability_bottom_up.csv"
    if not f.exists():
        return P.w_default
    b = pd.read_csv(f)
    knots = [(2.0, 0.0)]
    for _, r in b.iterrows():
        if r.fill_bin_hi_pct > 40:
            continue
        knots.append(((r.fill_bin_lo_pct + r.fill_bin_hi_pct) / 2, min(r.sum_of_operator_maxima_gwh_d / 1000.0, P.w_bottom_up_cap_twh)))
    top = max(k[1] for k in knots)
    knots.append((100.0, top))
    return tuple(knots)


def w_variants() -> dict:
    return {"default": P.w_default, "cautious": P.w_cautious, "bottom_up": bottom_up_knots()}


# --------------------------------------------------------------------------- storage simulation
def simulate(dates: pd.DatetimeIndex, temp_path: pd.Series, dm: DemandModel, a: Anchors, s0_twh: float,
             supply_case="zentral", w_knots=None, wgv_twh=247.5) -> pd.DataFrame:
    W = w_curve(w_knots or P.w_default)
    te = t_eff(temp_path, dm.weights)
    hdd = np.maximum(0.0, dm.base - te).reindex(dates)
    dem = dm.predict(dates, te).values + a.bias
    exp = np.clip(a.exp_e0 + a.exp_e1 * hdd.values, 0.0, a.exp_cap)
    pipe = np.full(len(dates), a.imp_pipe)
    lng = np.full(len(dates), a.lng_base)
    extra = np.zeros(len(dates))
    if supply_case == "lng_squeeze":       # German LNG send-out halves; a Europe-wide squeeze would also cut NL/BE pipeline imports (not modelled)
        lng[dates >= CTX.lng_squeeze_start] *= P.lng_squeeze_factor
    elif supply_case == "norway_outage":
        m = (dates >= CTX.norway_start) & (dates < CTX.norway_start + pd.Timedelta(days=P.norway_outage_days))
        pipe[m] -= P.norway_outage_gwh
    elif supply_case == "optimistisch":    # more LNG reaches Germany (terminals near record, NL/BE regasification)
        extra[dates >= CTX.lng_extra_start] = P.lng_extra_gwh
    elif supply_case == "demand_response":
        m = dates >= CTX.dr_start
        dem[m] *= 1.0 - P.demand_response_share * a.rlm_share
    uplift = 0.0 if supply_case == "pessimistisch" else a.uplift
    ns = pipe + lng + a.prod - exp + a.balance_offset + uplift + extra
    S = s0_twh * 1000.0
    wgv = wgv_twh * 1000.0
    cushion = P.cushion_pct / 100.0 * wgv
    n = len(dates)
    wd = np.zeros(n); unmet = np.zeros(n); sto = np.zeros(n)
    for i in range(n):
        fill = S / wgv * 100.0
        cap = min(W(fill), max(0.0, S - cushion))
        need = dem[i] - ns[i]
        if need >= 0:
            w = min(need, cap)
            unmet[i] = need - w
        else:
            w = max(need, -P.injection_cap_gwh, -(wgv - S))
        S -= w
        wd[i] = w
        sto[i] = S
    return pd.DataFrame({
        "date": dates, "t_degc": temp_path.reindex(dates).values, "demand_gwh": dem, "net_supply_gwh": ns,
        "withdrawal_gwh": wd, "storage_twh": sto / 1000.0, "fill_pct": sto / wgv * 100.0, "unmet_gwh": unmet,
    })


# --------------------------------------------------------------------------- temperature paths
def winter_path(temp: pd.Series, y: int, dates: pd.DatetimeIndex, shift=0.0):
    """Temperatures for target dates taken from winter y/y+1 by calendar day (Aug-Dec from y, Jan-Jul from y+1)."""
    src = []
    for d in dates:
        yy = y if d.month >= 8 else y + 1
        try:
            src.append(pd.Timestamp(yy, d.month, d.day))
        except ValueError:     # 29 Feb in a target year without it cannot occur here; guard anyway
            src.append(pd.NaT)
    return pd.Series(temp.reindex(src).values + shift, index=dates)


def complete_winters(temp: pd.Series, dates: pd.DatetimeIndex, last_complete_winter: int) -> list[int]:
    out = []
    for y in range(temp.index.year.min(), last_complete_winter + 1):
        if winter_path(temp, y, dates).notna().all():
            out.append(y)
    return out


def make_path(temp, fc, fc_col, replay_series: pd.Series) -> pd.Series:
    """Observed history (last 10 days) + forecast days + replayed winter from CTX.replay_start."""
    last_obs = temp.dropna().index[-1]
    hist = temp[temp.index <= last_obs].iloc[-10:]
    f = fc[fc_col].dropna()
    f = f[(f.index > last_obs) & (f.index < CTX.replay_start)]
    tail = replay_series[replay_series.index >= CTX.replay_start]
    p = pd.concat([hist, f, tail])
    p = p[~p.index.duplicated(keep="first")].sort_index()
    # A missing day (DWD not yet published, forecast starting later) would turn every later fill level into NaN.
    # Fill gaps of up to three days linearly; longer gaps stay NaN and fail loudly.
    return p.asfreq("D").interpolate(limit=3, limit_area="inside")


# --------------------------------------------------------------------------- main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    temp, has_long = load_temperature()
    fc, fc_bias = load_forecast(temp)
    cons_df = rd("the_gas_consumption_daily.csv")
    cons, rlm = cons_df.total_gwh, cons_df.rlm_gwh
    st = rd("gas_storage_de_daily.csv")
    flows = build_flow_frame()
    last_day = st.storage_twh.dropna().index[-1]
    s0 = float(st.storage_twh.loc[last_day])
    wgv = float(st.working_gas_volume_twh.loc[last_day])     # AGSI working gas volume, current value
    c = make_ctx(last_day, fc)
    CTX.__dict__.update(c.__dict__)
    last_obs_t = temp.dropna().index[-1]
    sim_dates = pd.date_range(CTX.sim_start, CTX.sim_end)
    ws = CTX.ws
    wv = w_variants()
    summary: dict = {"meta": {"as_of": str(last_day.date()), "winter": f"{ws}/{str(ws + 1)[2:]}", "last_storage_day": str(last_day.date()),
                              "last_temperature_day": str(last_obs_t.date()), "forecast_last_day": str(CTX.fc_end.date()),
                              "replay_start": str(CTX.replay_start.date()), "sim_end": str(CTX.sim_end.date()),
                              "long_temperature_history_used": has_long, "temperature_source": "DWD station-based, population-weighted daily mean",
                              "forecast_bias_correction": fc_bias, "params": asdict(P)}}

    # ------------------------------------------------ 1. demand
    P.cold_fixed_slope = None
    dm_lin, fit_lin = fit_demand(cons, temp, P.fit_first_winter, search=P.search_lags)      # linear demand model (also fixes lags/base)
    res_c = _cold_term_test(cons, temp, dm_lin)
    k_pre = res_c["pre_crisis"]["extra_slope_gwh_per_degc"]
    if P.cold_kink_mode == "pre_crisis_fixed":
        P.cold_fixed_slope = k_pre
        dm, fit = fit_demand(cons, temp, P.fit_first_winter, weights=dm_lin.weights, base=dm_lin.base, search=False)
    else:
        dm, fit = dm_lin, fit_lin
    fit_out = fit.reset_index().rename(columns={"index": "date", "y": "actual", "t_eff": "T_eff"})
    m_def, _ = fit_demand(cons, temp, P.fit_first_winter, weights=P.lag_weights_default, base=P.heat_base_default, search=False)
    cur = fit[(fit.winter == ws) & ~fit.outlier]
    resid_by_winter = fit[~fit.outlier].groupby("winter").resid.mean().round(1).to_dict()
    cur_by_month = cur.groupby(cur.index.month).resid.mean().round(0).to_dict()
    e1, e1_t, exp_cap = _export_slope(flows, temp, dm)
    anc = calibrate(flows, cons, rlm, temp, dm, e1, exp_cap, as_of=last_day)
    recent_idx = cons.dropna().index[cons.dropna().index <= last_day][-6:]
    r_recent = (fit.resid.reindex(recent_idx)).dropna()
    summary["demand_fit"] = {
        "n_days": dm.n, "r2": round(dm.r2, 4), "resid_sd_gwh": round(dm.resid_sd, 1), "mean_sample_demand_gwh": round(float(fit.y[~fit.outlier].mean()), 0),
        "first_winter": P.fit_first_winter, "lag_weights": dm.weights, "heating_base_degc": dm.base,
        "coefficients_gwh": {k: round(float(v), 2) for k, v in dm.params.items()},
        "std_errors_gwh": {k: round(float(v), 2) for k, v in dm._ols.bse.items()},
        "excluded_outlier_dates": [str(d.date()) for d in fit.index[fit.outlier]],
        "n_preliminary_days": int((cons_df.status == "preliminary").sum()),
        "mean_resid_by_winter_gwh": {str(k): v for k, v in resid_by_winter.items()},
        "current_winter_resid_by_month_gwh": {str(k): float(v) for k, v in cur_by_month.items()},
        "current_winter_mean_resid_gwh": round(float(mad_filter(cur.resid, 4.0).mean()), 1),
        "last_days_mean_resid_gwh": round(float(r_recent.mean()), 0), "last_days_n": int(len(r_recent)),
        "level_correction_gwh_used": round(anc.bias, 1), "level_correction_window_days": P.level_window_days,
        "level_correction_pct_of_mean_demand": round(100 * anc.bias / float(fit.y[~fit.outlier].mean()), 2),
        "cold_kink_test": res_c,
        "cold_kink": {"mode": P.cold_kink_mode, "extra_slope_gwh_per_degc": P.cold_fixed_slope, "below_t_eff_degc": P.cold_kink_degc,
                      "source": f"magnitude estimated on the pre-crisis winters {res_c['pre_crisis']['winters']}, applied on top of the post-crisis fit",
                      "hdd_slope_linear_fit": round(float(dm_lin.params["hdd"]), 1), "hdd_slope_with_kink": round(float(dm.params["hdd"]), 1),
                      "resid_sd_linear": round(dm_lin.resid_sd, 1), "resid_sd_with_kink": round(dm.resid_sd, 1)},
        "default_lags_resid_sd_gwh": round(m_def.resid_sd, 1), "default_lags_r2": round(m_def.r2, 4),
        "default_lags": list(P.lag_weights_default), "default_base_degc": P.heat_base_default,
    }
    fit_out["fitted_bias_corrected"] = np.where(fit_out.winter == ws, fit_out.fitted + anc.bias, np.nan)
    fit_out[["date", "actual", "fitted", "T_eff", "fitted_bias_corrected", "winter", "outlier"]].round(2).to_csv(OUT / "gas_fit.csv", index=False)

    # ------------------------------------------------ 2. supply parameters
    summary["supply_params"] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in asdict(anc).items()}
    summary["supply_params"]["export_slope_t_stat"] = round(e1_t, 2)
    summary["supply_params"]["export_slope_winter"] = f"{ws - 1}/{str(ws)[2:]}"
    last7 = flows.loc[last_day - pd.Timedelta(days=6):last_day]
    lng7 = float(last7.lng.mean())
    summary["current_state"] = {
        "date": str(last_day.date()), "storage_twh": round(s0, 2), "fill_pct": round(float(st.fill_pct.loc[last_day]), 2), "wgv_twh": wgv,
        "net_withdrawal_last7d_gwh": round(float(last7.wd.mean()), 0), "imports_last7d_gwh": round(float(last7.imp_total.mean()), 0),
        "exports_last7d_gwh": round(float(last7.exp.mean()), 0), "lng_last7d_gwh": round(lng7, 0),
        "lng_max_7d_mean_ever_gwh": round(float(flows.lng.rolling(7).mean().max()), 0), "lng_max_day_ever_gwh": round(float(flows.lng.max()), 0),
        "demand_last_days_gwh": round(float(mad_filter(cons.loc[:last_day].dropna().iloc[-6:], 4.0).mean()), 0),
    }

    # ------------------------------------------------ 3. withdrawal curve evidence
    summary["withdrawal_curve"] = _deliverability_check(st, wv)
    summary["withdrawal_curve_source"] = _curve_source_text(st, wv)
    summary["withdrawal_curves_knots_twh"] = {k: [list(x) for x in v] for k, v in wv.items()}

    # ------------------------------------------------ 4. backtests
    bts, bt_summary, uplift = run_backtests(flows, cons, rlm, temp, dm, e1, exp_cap, st, wv, ws)
    bts.to_csv(OUT / "gas_backtest.csv", index=False)
    summary["backtest"] = bt_summary
    anc = replace(anc, uplift=uplift)
    summary["supply_params"]["central_uplift_gwh"] = uplift

    # ------------------------------------------------ 5/6. replays
    rep_dates = pd.date_range(CTX.replay_start, CTX.sim_end)
    hdd_end = pd.Timestamp(ws + 1, 3, 31)
    all_w = complete_winters(temp, rep_dates, ws - 1)
    trend = _winter_trend(temp, all_w)
    slope = trend["slope_c_per_year"] if trend["used"] == "ols" else P.trend_fallback_c_per_decade / 10.0
    trend.update(slope_used_c_per_year=round(slope, 4), slope_used_c_per_decade=round(slope * 10, 3),
                 ols_c_per_decade=round(trend["slope_c_per_year"] * 10, 3), ols_se_c_per_decade=round(trend["slope_se"] * 10, 3))
    summary["climate_trend"] = trend
    shift = {y: slope * (CTX.detrend_ref - y) for y in all_w}

    def run(path, case, wk=None, dm_=None, a_=None):
        return simulate(sim_dates, path, dm_ or dm, a_ or anc, s0, case, wk, wgv)

    hdd_path = {}
    hdd_dates = pd.date_range(CTX.replay_start, hdd_end)
    for y in all_w:
        t_raw = winter_path(temp, y, hdd_dates)
        hdd_path[y] = (float(np.maximum(0, 15 - t_raw).sum()), float(np.maximum(0, 15 - (t_raw + shift[y])).sum()))
    hdd_raw = pd.Series({y: v[0] for y, v in hdd_path.items()})
    hdd_det = pd.Series({y: v[1] for y, v in hdd_path.items()})

    rows, fan_src = [], {}
    for variant in ("raw", "detrended"):
        for y in all_w:
            rp = winter_path(temp, y, rep_dates, shift[y] if variant == "detrended" else 0.0)
            path = make_path(temp, fc, "ens_p50", rp)
            for case in SUPPLY_CASES:
                r = run(path, case)
                fan_src[(variant, y, case)] = r.fill_pct.values
                rows.append(_replay_row(r, y, variant, case, hdd_raw[y] if variant == "raw" else hdd_det[y]))
    rep = pd.DataFrame(rows)
    rep.round(3).to_csv(OUT / "gas_replay_summary.csv", index=False)

    sets = {"full_detrended": ("detrended", all_w),
            "since_1991_detrended": ("detrended", [y for y in all_w if y >= P.since_first_winter]),
            "recent_raw": ("raw", [y for y in all_w if y >= P.recent_first_winter]),
            "full_raw": ("raw", all_w)}
    fan_rows = []
    for sname, (variant, years) in sets.items():
        for case in SUPPLY_CASES:
            M = np.vstack([fan_src[(variant, y, case)] for y in years])
            q = np.percentile(M, [5, 25, 50, 75, 95], axis=0)
            for i, d in enumerate(sim_dates):
                fan_rows.append([sname, case, d.date(), *np.round(q[:, i], 2)])
    fan_df = pd.DataFrame(fan_rows, columns=["set", "supply_case", "date", "p5", "p25", "p50", "p75", "p95"])
    fan_df.to_csv(OUT / "gas_fan.csv", index=False)
    fan_df["date"] = fan_df.date.astype(str)
    watch = [CTX.fc_end, CTX.dates_fill["jan1"], CTX.dates_fill["jan1"] + pd.Timedelta(days=14), CTX.dates_fill["feb1"], CTX.dates_fill["mar1"], CTX.dates_fill["apr1"]]
    watch = [d for d in watch if d >= CTX.sim_start]
    summary["fan_watch_thresholds_zentral"] = {
        sname: {str(d.date()): {q: float(fan_df[(fan_df.set == sname) & (fan_df.supply_case == CENTRAL) & (fan_df.date == str(d.date()))][q].iloc[0])
                                for q in ("p5", "p25", "p50", "p75", "p95")} for d in watch} for sname in sets}

    k1, k2 = fill_key(CTX.dates_fill["feb1"]), fill_key(CTX.dates_fill["apr1"])
    shares, headline, counts = {}, {}, {}
    for sname, (variant, years) in sets.items():
        shares[sname] = {"winters": f"{min(years)}/{str(min(years) + 1)[2:]}..{max(years)}/{str(max(years) + 1)[2:]}", "n": len(years), "by_supply_case": {}}
    for case in SUPPLY_CASES:
        headline[case], counts[case] = {}, {}
        for sname, (variant, years) in sets.items():
            sub = rep[(rep.variant == variant) & (rep.supply_case == case) & rep.year.isin(years)]
            um = sub.unmet_twh[sub.unmet_twh > P.unmet_any_twh]
            q = lambda col: {"median": round(float(sub[col].median()), 1), "p10": round(float(sub[col].quantile(0.1)), 1), "p90": round(float(sub[col].quantile(0.9)), 1)}
            counts[case][sname] = {"n_winters": len(sub), "n_unmet_any": int((sub.unmet_twh > P.unmet_any_twh).sum()),
                                   "n_unmet_1twh": int((sub.unmet_twh > 1).sum()), "n_unmet_5twh": int((sub.unmet_twh > 5).sum()),
                                   "n_min_fill_below_10": int((sub.min_fill_pct < 10).sum())}
            headline[case][sname] = {
                "n_winters": len(sub), "k_any_unmet": counts[case][sname]["n_unmet_any"], "k_min_fill_below_10pct": counts[case][sname]["n_min_fill_below_10"],
                "share_any_unmet": round(float((sub.unmet_twh > P.unmet_any_twh).mean()), 3), "share_min_fill_below_10pct": round(float((sub.min_fill_pct < 10).mean()), 3),
                "fill_1feb_pct": q(k1), "fill_1apr_pct": q(k2),
                "median_unmet_twh_given_unmet": round(float(um.median()), 2) if len(um) else None}
            shares[sname]["by_supply_case"][case] = {
                "share_any_unmet": headline[case][sname]["share_any_unmet"], "share_min_fill_below_10pct": headline[case][sname]["share_min_fill_below_10pct"],
                "share_unmet_over_5_twh": round(float((sub.unmet_twh > 5).mean()), 3), "median_unmet_twh": round(float(sub.unmet_twh.median()), 2),
                "p90_unmet_twh": round(float(sub.unmet_twh.quantile(0.9)), 2), "median_fill_1apr_pct": round(float(sub[k2].median()), 1),
                "p10_fill_1apr_pct": round(float(sub[k2].quantile(0.1)), 1), "p90_fill_1apr_pct": round(float(sub[k2].quantile(0.9)), 1)}
    summary["replay_shares"], summary["headline"], summary["counts"] = shares, headline, counts
    summary["headline_note"] = ("supply levels pessimistisch / zentral / optimistisch; lng_squeeze, norway_outage, demand_response are stresses on top of zentral. "
                                f"'any unmet' = more than {P.unmet_any_twh} TWh. Sets: full_detrended (all winters, trend-adjusted; headline), since_1991_detrended, "
                                "recent_raw (raw temperatures), full_raw. Fan chart (gas_fan.csv) headline = set full_detrended, supply_case zentral.")

    # withdrawal-curve variants: replay counts for the zentral supply case
    wsens = {}
    for wname, knots in wv.items():
        wsens[wname] = {}
        for sname, (variant, years) in sets.items():
            res_ = []
            for y in years:
                rp = winter_path(temp, y, rep_dates, shift[y] if variant == "detrended" else 0.0)
                r = run(make_path(temp, fc, "ens_p50", rp), CENTRAL, knots)
                res_.append((r.unmet_gwh.sum() / 1000, r.fill_pct.min()))
            a_ = np.array(res_)
            wsens[wname][sname] = {"n_winters": len(years), "n_unmet_any": int((a_[:, 0] > P.unmet_any_twh).sum()), "n_unmet_5twh": int((a_[:, 0] > 5).sum()),
                                   "n_min_fill_below_10": int((a_[:, 1] < 10).sum()), "median_unmet_twh": round(float(np.median(a_[:, 0])), 2)}
    summary["withdrawal_curve_sensitivity_replay_zentral"] = wsens

    # demand curve for the website
    fd = pd.DatetimeIndex([CTX.curve_date])
    summary["fit_curve"] = [{"t": tt, "gwh": round(float(dm.predict(fd, pd.Series(float(tt), index=fd)).iloc[0] + anc.bias), 0)} for tt in range(-12, 19)]
    summary["fit_curve_note"] = f"Wednesday {CTX.curve_date.date()}, T_eff = T, demand model plus level correction {anc.bias:.0f} GWh/d"

    # weather check for the INES reference year
    mm = lambda a, b: round(float(temp.loc[a:b].mean()), 2)
    summary["weather_check"] = {"jan_2010_mean_degc": mm("2010-01-01", "2010-01-31"), "jan_2011_mean_degc": mm("2011-01-01", "2011-01-31"),
                                "dec_2010_mean_degc": mm("2010-12-01", "2010-12-31"), "dec_2009_mean_degc": mm("2009-12-01", "2009-12-31"),
                                "jan_mar_2010_mean_degc": mm("2010-01-01", "2010-03-31"), "jan_mar_2011_mean_degc": mm("2011-01-01", "2011-03-31")}

    # ------------------------------------------------ named cases
    named_info = _name_cases(all_w, hdd_raw, hdd_det, shift)
    summary["named_case_definitions"] = named_info
    cases_paths = {n: _named_path(temp, s, shift, rep_dates) for n, s in named_info.items()}
    a_k = replace(calibrate(flows, cons, rlm, temp, dm_lin, e1, exp_cap, as_of=last_day), uplift=anc.uplift)   # linear demand model
    dlt = P.sens_uplift_delta_gwh
    sens_models = {"uplift_minus": (dm, replace(anc, uplift=anc.uplift - dlt)), "uplift_plus": (dm, replace(anc, uplift=anc.uplift + dlt)),
                   "demand_level_no_correction": (dm, replace(anc, bias=0.0)), "linear_demand": (dm_lin, a_k)}
    summary["sensitivity_definitions"] = {
        "uplift_minus": f"central supply uplift {dlt:.0f} GWh/d lower ({anc.uplift - dlt:.0f} instead of {anc.uplift:.0f})",
        "uplift_plus": f"central supply uplift {dlt:.0f} GWh/d higher ({anc.uplift + dlt:.0f} instead of {anc.uplift:.0f})",
        "demand_level_no_correction": f"demand level correction 0 instead of {anc.bias:.0f} GWh/d",
        "linear_demand": "linear demand model without the cold kink (same central uplift)"}
    daily_rows, named_res, sens_rows = [], {}, []
    for cname, rp in cases_paths.items():
        named_res[cname] = {}
        for fcv, col in (("p50", "ens_p50"), ("p10", "ens_p10"), ("p90", "ens_p90")):
            path = make_path(temp, fc, col, rp)
            for case in SUPPLY_CASES:
                if fcv != "p50" and case != CENTRAL:
                    continue
                r = run(path, case)
                sid = f"{cname}__{case}" + ("" if fcv == "p50" else f"__fc_{fcv}")
                d_ = r.copy()
                d_.insert(0, "supply_case", case); d_.insert(0, "temp_case", cname); d_.insert(0, "scenario_id", sid)
                d_["fc_variant"] = fcv
                daily_rows.append(d_)
                named_res[cname][case if fcv == "p50" else f"{case}_fc_{fcv}"] = _case_metrics(r)
        path50 = make_path(temp, fc, "ens_p50", rp)
        for sname_, (dm_, a_) in sens_models.items():
            named_res[cname][f"{CENTRAL}_{sname_}"] = _case_metrics(run(path50, CENTRAL, None, dm_, a_))
        for wname, knots in wv.items():
            if wname == "default":
                continue
            for case in SUPPLY_CASES:
                m_ = _case_metrics(run(path50, case, knots))
                named_res[cname][f"{case}_w_{wname}"] = m_
                sens_rows.append({"temp_case": cname, "supply_case": case, "w_variant": wname, **{k: v for k, v in m_.items() if not isinstance(v, dict)}})
    daily = pd.concat(daily_rows)
    daily["date"] = daily.date.dt.date
    daily[["scenario_id", "temp_case", "supply_case", "date", "t_degc", "demand_gwh", "net_supply_gwh", "withdrawal_gwh",
           "storage_twh", "fill_pct", "unmet_gwh", "fc_variant"]].round(3).to_csv(OUT / "gas_scenarios_daily.csv", index=False)
    pd.DataFrame(sens_rows).round(3).to_csv(OUT / "gas_sensitivity_withdrawal_curve.csv", index=False)
    summary["named_cases"] = named_res

    # linear-vs-kink comparison: replay counts with the linear demand model (same uplift) next to the default (kink)
    cmp = {"kink": {}, "linear": {}}
    for case in SUPPLY_CASES:
        cmp["kink"][case], cmp["linear"][case] = {}, {}
        for sname, (variant, years) in sets.items():
            for lab, (dm_, a_) in (("kink", (dm, anc)), ("linear", (dm_lin, a_k))):
                res_ = []
                for y in years:
                    rp = winter_path(temp, y, rep_dates, shift[y] if variant == "detrended" else 0.0)
                    r = run(make_path(temp, fc, "ens_p50", rp), case, None, dm_, a_)
                    res_.append((r.unmet_gwh.sum() / 1000, r.fill_pct.min(), r.set_index("date").fill_pct.loc[CTX.dates_fill["apr1"]]))
                a3 = np.array(res_)
                cmp[lab][case][sname] = {"n_winters": len(years), "n_unmet_any": int((a3[:, 0] > P.unmet_any_twh).sum()), "n_unmet_1twh": int((a3[:, 0] > 1).sum()),
                                         "n_unmet_5twh": int((a3[:, 0] > 5).sum()), "n_min_fill_below_10": int((a3[:, 1] < 10).sum()),
                                         "fill_1apr_pct": {"median": round(float(np.median(a3[:, 2])), 1), "p10": round(float(np.percentile(a3[:, 2], 10)), 1),
                                                           "p90": round(float(np.percentile(a3[:, 2], 90)), 1)}}
    summary["cold_kink_comparison"] = cmp

    # INES comparison
    ref = "cold_2009_10" if "cold_2009_10" in named_res else "cold_2010_11"
    cz = named_res[ref]
    summary["ines_comparison"] = {
        "ines_normal_fill_1apr_pct": P.ines_normal_fill_1apr,
        "model_normal_fill_1apr_pct": {s: named_res["normal"][s][k2] for s in SUPPLY_CASES},
        "model_median_fill_1apr_pct_headline_set": {s: headline[s]["full_detrended"]["fill_1apr_pct"]["median"] for s in SUPPLY_CASES},
        "ines_cold2010_shortfall_jan_mar_twh": round(sum(P.ines_cold2010_shortfall_twh), 1), "ines_max_daily_shortfall_gwh": P.ines_max_daily_shortfall_gwh,
        "reference_case": ref,
        "model_reference_case_unmet_jan_mar_twh": {s: named_res[ref][s]["unmet_jan_mar_twh"] for s in SUPPLY_CASES},
        "model_reference_case_unmet_total_twh": {s: named_res[ref][s]["unmet_twh"] for s in SUPPLY_CASES},
        "model_reference_case_max_daily_unmet_gwh": {s: named_res[ref][s]["max_daily_unmet_gwh"] for s in SUPPLY_CASES},
    }
    summary["fill_keys"] = {"feb1": k1, "apr1": k2}
    summary["data_files_written"] = sorted(p.name for p in OUT.glob("gas_*"))
    with open(OUT / "gas_summary.json", "w") as fh:
        json.dump(_clean(summary), fh, indent=2)
    _print_summary(summary, named_res, k1, k2)


# --------------------------------------------------------------------------- helpers
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if np.isnan(o) else round(float(o), 4)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def _cold_term_test(cons, temp, dm: DemandModel) -> dict:
    """Refit with a second slope below the kink (same lags/base): coefficient and t-stat; plus a pre-crisis cross-check."""
    old = (P.use_cold_kink, P.cold_kink_degc)
    old_fixed, P.cold_fixed_slope = P.cold_fixed_slope, None
    out = {}
    try:
        for k in (0.0, -2.0):
            P.use_cold_kink, P.cold_kink_degc = True, k
            m, _ = fit_demand(cons, temp, P.fit_first_winter, weights=dm.weights, base=dm.base, search=False)
            out[f"kink_{k:g}"] = {"extra_slope_gwh_per_degc": round(float(m.params["cold"]), 1), "t_stat": round(float(m._ols.tvalues["cold"]), 2)}
        P.use_cold_kink, P.cold_kink_degc = True, 0.0
        lo, hi = P.pre_crisis_check
        m, d = fit_demand(cons, temp, lo, weights=dm.weights, base=dm.base, search=False, last_winter=hi)
        out["pre_crisis"] = {"winters": f"{lo}/{str(lo + 1)[2:]}-{hi}/{str(hi + 1)[2:]}", "hdd_slope": round(float(m.params["hdd"]), 1),
                             "extra_slope_gwh_per_degc": round(float(m.params["cold"]), 1), "t_stat": round(float(m._ols.tvalues["cold"]), 2),
                             "min_t_eff": round(float(d.t_eff.min()), 1)}
        P.use_cold_kink, P.cold_kink_degc = False, 0.0
        _, d0 = fit_demand(cons, temp, P.fit_first_winter, weights=dm.weights, base=dm.base, search=False)
        out["post_crisis_min_t_eff"] = round(float(d0.t_eff.min()), 1)
    finally:
        P.use_cold_kink, P.cold_kink_degc = old
        P.cold_fixed_slope = old_fixed
    return out


def _export_slope(flows, temp, dm):
    """Export response to cold from the last complete winter (Nov-Mar); cap = quantile of exports since that winter started."""
    y0 = CTX.ws - 1
    hdd = np.maximum(0.0, dm.base - t_eff(temp, dm.weights))
    x = pd.DataFrame({"exp": flows.exp, "hdd": hdd}).loc[f"{y0}-11-01":f"{y0 + 1}-03-31"].dropna()
    res = sm.OLS(x.exp, sm.add_constant(x.hdd)).fit()
    recent = flows.exp.loc[f"{y0}-11-01":].dropna()
    return float(res.params["hdd"]), float(res.tvalues["hdd"]), float(recent.quantile(P.export_cap_quantile))


def _deliverability_check(st, wv) -> dict:
    """Compare every observed daily withdrawal (AGSI, all years) with each curve: exceedance days and largest exceedance."""
    d = pd.DataFrame({"fill": st.fill_pct, "wd": st.withdrawal_gwh_d}).dropna()
    d = d[d.wd > 0]
    out = {"n_days_with_withdrawal": int(len(d)), "period": [str(d.index.min().date()), str(d.index.max().date())],
           "lowest_fill_pct_observed": round(float(d.fill.min()), 1), "max_withdrawal_gwh": round(float(d.wd.max()), 0),
           "max_withdrawal_date": str(d.wd.idxmax().date()), "max_withdrawal_fill_pct": round(float(d.fill.loc[d.wd.idxmax()]), 1), "curves": {}}
    # observed maxima per fill bin
    bins = []
    for lo, hi in [(10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 100)]:
        x = d[(d.fill > lo) & (d.fill <= hi)]
        if len(x):
            bins.append({"fill_bin": f"({lo}, {hi}]", "n_days": int(len(x)), "observed_max_gwh": round(float(x.wd.max()), 0),
                         "observed_max_fill_pct": round(float(x.fill.loc[x.wd.idxmax()]), 1),
                         **{f"W_{k}_at_bin_mid_gwh": round(w_curve(v)((lo + min(hi, 100)) / 2), 0) for k, v in wv.items()}})
    out["bins"] = bins
    for k, v in wv.items():
        W = w_curve(v)
        gap = d.wd - d.fill.map(W)
        out["curves"][k] = {"days_observed_above_curve": int((gap > 1).sum()), "largest_exceedance_gwh": round(float(gap.max()), 0),
                            "largest_exceedance_date": str(gap.idxmax().date()), "largest_exceedance_fill_pct": round(float(d.fill.loc[gap.idxmax()]), 1)}
    return out


def _curve_source_text(st, wv) -> str:
    chk = _deliverability_check(st, wv)
    d = pd.DataFrame({"fill": st.fill_pct, "wd": st.withdrawal_gwh_d}).dropna()
    y28 = d[(d.fill > 20) & (d.fill <= 30)]
    lo = d[(d.fill > 10) & (d.fill <= 20)]
    bu = DATA / "storage_deliverability_bottom_up.csv"
    bu_txt = ""
    if bu.exists():
        b = pd.read_csv(bu).set_index("fill_bin_lo_pct")
        g = lambda x: b.loc[x, "sum_of_operator_maxima_gwh_d"] / 1000
        bu_txt = (f" Adding up the highest withdrawal each storage operator has ever reached gives about {g(30):.1f} TWh/d at 30-40 % fill, "
                  f"{g(20):.1f} at 20-30 %, {g(10):.1f} at 10-20 % and {g(0):.1f} below 10 %; those peaks did not happen on the same day, so this is an upper bound.")
    cap = ""
    sj = DATA / "storage_deliverability_summary.json"
    if sj.exists():
        cap = f" The published technical withdrawal capacity ({json.load(open(sj)).get('published_capacity_latest_gwh_d', 0) / 1000:.1f} TWh/d) is far above anything observed and is not used."
    dflt = P.w_default
    return (f"The model assumes that Germany's storages can deliver at most {dflt[-1][1]:.1f} TWh/d while they are at least {dflt[-2][0]:.0f} % full, "
            f"falling to {dflt[3][1]:.1f} TWh/d at {dflt[3][0]:.0f} %, {dflt[2][1]:.1f} at {dflt[2][0]:.0f} %, {dflt[1][1]:.1f} at {dflt[1][0]:.0f} % and zero at {dflt[0][0]:.0f} %. "
            f"Evidence: the highest national withdrawal ever recorded is {chk['max_withdrawal_gwh'] / 1000:.2f} TWh/d at {chk['max_withdrawal_fill_pct']:.0f} % fill ({chk['max_withdrawal_date']}); "
            f"between 20 and 30 % fill the record is {y28.wd.max() / 1000:.2f} TWh/d and between 10 and 20 % fill {lo.wd.max() / 1000:.2f} TWh/d; "
            f"storage has never been emptier than {chk['lowest_fill_pct_observed']:.0f} %, so the curve below that level is an extrapolation. "
            f"Gas from caverns holds up as storages empty, gas from pore stores falls off, which is why capacity declines at low fill." + bu_txt + cap +
            (" The curve lies above every observed daily withdrawal. " if chk['curves']['default']['days_observed_above_curve'] == 0 else
             f" The curve lies below the observed withdrawal on {chk['curves']['default']['days_observed_above_curve']} days. ") +
            f"Because observed withdrawals were limited by demand, the true capacity may be higher; a more cautious curve (decline from 60 % fill) and the bottom-up sums are run as sensitivities.")


def _winter_trend(temp, years):
    wm = pd.DataFrame([(y, temp.loc[f"{y}-12-01":f"{y + 1}-03-31"].mean()) for y in years], columns=["y", "t"]).dropna()
    res = sm.OLS(wm.t, sm.add_constant(wm.y)).fit()
    ok = len(wm) >= P.trend_min_years
    return {"n_winters": len(wm), "first_winter": int(wm.y.min()), "last_winter": int(wm.y.max()),
            "slope_c_per_year": round(float(res.params["y"]), 4), "slope_se": round(float(res.bse["y"]), 4), "used": "ols" if ok else "fallback_assumption",
            "note": ("OLS slope of the Dec-Mar mean temperature on winter start year" if ok else
                     f"fewer than {P.trend_min_years} winters: OLS slope too noisy, fixed assumption {P.trend_fallback_c_per_decade} C/decade used")}


def _replay_row(r: pd.DataFrame, y, variant, case, hdd):
    d = r.set_index("date")
    return {"year": y, "winter": f"{y}/{str(y + 1)[2:]}", "variant": variant, "supply_case": case, "hdd_dec23_mar31": round(hdd, 1),
            fill_key(CTX.dates_fill["feb1"]): d.fill_pct.loc[CTX.dates_fill["feb1"]], fill_key(CTX.dates_fill["apr1"]): d.fill_pct.loc[CTX.dates_fill["apr1"]],
            "min_fill_pct": d.fill_pct.min(), "unmet_twh": d.unmet_gwh.sum() / 1000, "unmet_days": int((d.unmet_gwh > 1.0).sum()),
            "max_daily_unmet_gwh": d.unmet_gwh.max()}


def _case_metrics(r: pd.DataFrame) -> dict:
    d = r.set_index("date")
    jan1, apr1 = CTX.dates_fill["jan1"], CTX.dates_fill["apr1"]
    q1 = pd.Timestamp(CTX.ws + 1, 3, 31)
    return {fill_key(CTX.dates_fill["feb1"]): round(float(d.fill_pct.loc[CTX.dates_fill["feb1"]]), 1), fill_key(apr1): round(float(d.fill_pct.loc[apr1]), 1),
            "min_fill_pct": round(float(d.fill_pct.min()), 1), "min_fill_date": str(d.fill_pct.idxmin().date()),
            "unmet_twh": round(float(d.unmet_gwh.sum() / 1000), 2), "unmet_days": int((d.unmet_gwh > 1.0).sum()),
            "max_daily_unmet_gwh": round(float(d.unmet_gwh.max()), 0),
            "unmet_jan_mar_twh": round(float(d.unmet_gwh.loc[jan1:q1].sum() / 1000), 2),
            "unmet_by_month_twh": {mo: round(float(d.unmet_gwh[d.index.month == k].sum() / 1000), 2) for k, mo in ((12, "dec"), (1, "jan"), (2, "feb"), (3, "mar"), (4, "apr"))},
            "peak_withdrawal_gwh": round(float(d.withdrawal_gwh.max()), 0),
            "demand_total_twh_dec23_apr30": round(float(d.demand_gwh.loc[CTX.replay_start:].sum() / 1000), 1),
            "mean_demand_jan_mar_gwh": round(float(d.demand_gwh.loc[jan1:q1].mean()), 0), "peak_demand_gwh": round(float(d.demand_gwh.max()), 0),
            "mean_net_supply_jan_mar_gwh": round(float(d.net_supply_gwh.loc[jan1:q1].mean()), 0)}


def _name_cases(all_w, hdd_raw, hdd_det, shift):
    """Stylised winters. mild/normal/extreme from the detrended full set; the 'cold like' cases use raw temperatures."""
    basis = hdd_det
    nearest = lambda q: int((basis - basis.quantile(q)).abs().idxmin())
    info = {
        "mild": {"desc": "warmest decile of replay winters (HDD replay start to 31 Mar, detrended full set)", "year": nearest(0.05), "detrended": True},
        "normal": {"desc": "median HDD winter (detrended full set)", "year": nearest(0.5), "detrended": True},
        "cold_2009_10": {"desc": "kalt wie 2009/10 (INES-Referenz, Wetterjahr 2010 = Jan-Mar 2010; raw temperatures)", "year": P.cold_ref_winter, "detrended": False},
        "cold_2010_11": {"desc": "kalt wie 2010/11 (kalter Dezember 2010, mildes Jan-Mar; raw temperatures)", "year": 2010, "detrended": False},
        "very_cold_2012_13": {"desc": "sehr kalt wie 2012/13 (raw temperatures)", "year": 2012, "detrended": False},
        "extreme_coldest": {"desc": "coldest replay winter by HDD (detrended full set)", "year": int(basis.idxmax()), "detrended": True},
        "coldsnap_stress": {"desc": "2010/11 with the 30 Jan-12 Feb 2012 cold wave inserted on 1-14 Feb (raw)", "year": 2010, "detrended": False,
                            "insert": {"src": list(P.cold_snap_src), "dst_start": P.cold_snap_dst}},
    }
    for k in [k for k, v in info.items() if v["year"] not in hdd_raw.index]:
        info.pop(k)     # winter not available in the temperature data
    for k, v in info.items():
        y = v["year"]
        v["winter"] = f"{y}/{str(y + 1)[2:]}"
        v["hdd_dec23_mar31"] = round(float(hdd_det[y] if v["detrended"] else hdd_raw[y]), 0)
        v["shift_degc"] = round(float(shift[y]), 2) if v["detrended"] else 0.0
    return info


def _named_path(temp, spec, shift, rep_dates):
    y = spec["year"]
    rp = winter_path(temp, y, rep_dates, shift[y] if spec["detrended"] else 0.0)
    if "insert" in spec:
        src = pd.date_range(*spec["insert"]["src"])
        dst = pd.date_range(f"{CTX.ws + 1}-{spec['insert']['dst_start']}", periods=len(src))
        rp.loc[dst] = temp.reindex(src).values
    return rp


def _print_summary(summary, named_res, k1, k2):
    print("last storage day", summary["meta"]["as_of"], "uplift", summary["backtest"]["central_uplift_gwh"], "trend", summary["climate_trend"]["ols_c_per_decade"])
    print("backtest mean end error", summary["backtest"]["mean_end_error_pp"])
    print("case | supply | fill 1 Feb | fill 1 Apr | min fill | unmet TWh | days | max GWh | Jan-Mar TWh")
    for c, d in named_res.items():
        for s in SUPPLY_CASES:
            m = d[s]
            print(f"{c:18s} {s:16s} {m[k1]:6.1f} {m[k2]:6.1f} {m['min_fill_pct']:6.1f} {m['unmet_twh']:7.2f} {m['unmet_days']:4d} {m['max_daily_unmet_gwh']:6.0f} {m['unmet_jan_mar_twh']:6.2f}")
    print(json.dumps(_clean(summary["counts"]), indent=0)[:3000])


# --------------------------------------------------------------------------- backtests
def run_backtests(flows, cons, rlm, temp, dm_full, e1, exp_cap, st, wv, ws):
    """Anchored backtests for every complete past winter (Dec-Mar) since first_backtest_winter plus the current winter to date.
    The central-supply uplift is fitted only on the two most recent windows (last complete winter, current winter to date):
    the supply regime changed after 2025 (Hormuz), older winters are reported for context only."""
    last_day = CTX.last_day
    specs = []
    for w in range(P.first_backtest_winter, ws):
        specs.append((f"bt_{w}_{str(w + 1)[2:]}", pd.Timestamp(w, 12, 1), pd.Timestamp(w + 1, 3, 31), w))
    if (last_day - pd.Timestamp(ws, 11, 1)).days >= 14:
        specs.append((f"bt_{ws}_{str(ws + 1)[2:]}", pd.Timestamp(ws, 11, 1), last_day, ws))
    setups = []
    for bid, s, e, w in specs:
        dates = pd.date_range(s, e)
        prev = s - pd.Timedelta(days=1)
        s0 = float(st.storage_twh.loc[prev])
        wgv_bt = float(st.working_gas_volume_twh.loc[prev])
        recent = w >= ws - 1     # demand fit refitted on pre-start data only for the two calibration windows; older: in-sample full fit
        if recent:
            dm_a, _ = fit_demand(cons, temp, P.fit_first_winter, last_date=prev, weights=dm_full.weights, base=dm_full.base, search=False)
        else:
            dm_a = dm_full
        a_a = calibrate(flows, cons, rlm, temp, dm_a, e1, exp_cap, as_of=prev)
        a_b = calibrate(flows, cons, rlm, temp, dm_full, e1, exp_cap, window=(s, e))
        # reference path: published net flows integrated (immune to revision jumps in the published stock)
        ref = s0 - np.cumsum(flows.wd.reindex(dates).fillna(0.0).values) / 1000.0
        setups.append(dict(bid=bid, s=s, e=e, w=w, dates=dates, s0=s0, wgv=wgv_bt, dm_a=dm_a, a_a=a_a, a_b=a_b, ref=ref, calib=(w >= ws - 1), recent=recent))

    def end_err_pp(x, u, case="zentral"):
        r = simulate(x["dates"], temp, x["dm_a"], replace(x["a_a"], uplift=u), x["s0"], case, wv["default"], x["wgv"])
        return float((r.storage_twh.iloc[-1] - x["ref"][-1]) / x["wgv"] * 100.0)

    cal = [x for x in setups if x["calib"]]
    e0v = np.array([end_err_pp(x, 0.0) for x in cal]); e2v = np.array([end_err_pp(x, 200.0) for x in cal])

    def solve(idx):
        m0, m1 = e0v[idx].mean(), e2v[idx].mean()
        return float(-m0 * 200.0 / (m1 - m0))
    fits = {"calibration_windows_mean_zero": solve(list(range(len(cal))))}
    for i, x in enumerate(cal):
        fits[f"{x['bid']}_only"] = solve([i])
    u = float(round(fits["calibration_windows_mean_zero"] / P.uplift_round) * P.uplift_round) if P.supply_uplift_gwh is None else float(P.supply_uplift_gwh)
    out, summ = [], {}
    for x in setups:
        bid, s, e, dates = x["bid"], x["s"], x["e"], x["dates"]
        variants = (("pessimistisch_anchored", x["dm_a"], x["a_a"], "pessimistisch"),
                    ("zentral_anchored", x["dm_a"], replace(x["a_a"], uplift=u), "zentral"),
                    ("oracle_levels", dm_full, x["a_b"], "pessimistisch"))
        prev = s - pd.Timedelta(days=1)
        for vname, dm, a, case in variants:
            r = simulate(dates, temp, dm, a, x["s0"], case, wv["default"], x["wgv"])
            r["backtest"], r["variant"] = bid, vname
            r["actual_storage_twh"] = st.storage_twh.reindex(dates).values
            r["actual_storage_flow_twh"] = x["ref"]
            r["actual_fill_pct"] = st.fill_pct.reindex(dates).values
            r["actual_withdrawal_gwh"] = flows.wd.reindex(dates).values
            r["actual_demand_gwh"] = cons.reindex(dates).values
            r = r.rename(columns={"storage_twh": "sim_storage_twh", "fill_pct": "sim_fill_pct", "withdrawal_gwh": "sim_withdrawal_gwh", "demand_gwh": "sim_demand_gwh"})
            out.append(r)
            err_twh = r.sim_storage_twh - r.actual_storage_flow_twh
            err = err_twh / x["wgv"] * 100.0
            summ.setdefault(bid, {})[vname] = {
                "start": str(s.date()), "end": str(e.date()), "n_days": len(dates), "used_for_uplift_fit": bool(x["calib"]),
                "demand_fit": "refitted on data before the start" if x["recent"] else "full-sample fit (in-sample)",
                "start_fill_pct": round(float(st.fill_pct.loc[prev]), 2), "rmse_fill_pp": round(float(np.sqrt((err ** 2).mean())), 2),
                "rmse_twh": round(float(np.sqrt((err_twh ** 2).mean())), 2), "end_error_pp": round(float(err.iloc[-1]), 2), "end_error_twh": round(float(err_twh.iloc[-1]), 2),
                "actual_end_fill_pct": round(float(st.fill_pct.loc[e]), 2), "sim_end_fill_pct": round(float(r.sim_fill_pct.iloc[-1]), 2),
                "sim_unmet_twh": round(float(r.unmet_gwh.sum() / 1000), 3), "demand_bias_gwh": round(a.bias, 1), "balance_offset_gwh": round(a.balance_offset, 1),
                "uplift_gwh": round(a.uplift if case != "pessimistisch" else 0.0, 1),
                "demand_mean_error_gwh": round(float((r.sim_demand_gwh - r.actual_demand_gwh).mean()), 0),
                "withdrawal_mean_error_gwh": round(float((r.sim_withdrawal_gwh - r.actual_withdrawal_gwh).mean()), 0), "anchor_window": a.window}
    names = ("pessimistisch_anchored", "zentral_anchored", "oracle_levels")
    bids = [x["bid"] for x in setups]
    cbids = [x["bid"] for x in setups if x["calib"]]
    summ["mean_end_error_pp"] = {v: round(float(np.mean([summ[b][v]["end_error_pp"] for b in cbids])), 2) for v in names}
    summ["mean_end_error_pp_all_windows"] = {v: round(float(np.mean([summ[b][v]["end_error_pp"] for b in bids])), 2) for v in names}
    summ["calibration_windows"] = cbids
    summ["windows"] = bids
    summ["central_uplift_gwh"] = u
    summ["uplift_fits_unrounded_gwh"] = {k: round(v, 1) for k, v in fits.items()}
    bt = pd.concat(out)
    bt["date"] = bt.date.dt.date
    cols = ["backtest", "variant", "date", "t_degc", "actual_fill_pct", "sim_fill_pct", "actual_storage_twh", "actual_storage_flow_twh", "sim_storage_twh",
            "actual_withdrawal_gwh", "sim_withdrawal_gwh", "actual_demand_gwh", "sim_demand_gwh", "net_supply_gwh", "unmet_gwh"]
    return bt[cols].round(3), summ, u


if __name__ == "__main__":
    main()
