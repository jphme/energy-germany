"""Power-adequacy stress model for Germany, winter 2026/27 (evening peak 17-19 h).

Run:  cd /Users/jph/dev/energy-germany && uv run --frozen python model/power_model.py
Method, assumptions, calibration and limits: model/POWER_MODEL.md. Outputs: model/out/.

Idea in one paragraph: (1) estimate how the daily peak load depends on the daily mean temperature
(winter weekdays, with a level per winter); (2) build a "demonstrated available" supply stack for an
evening hour from what each technology actually delivered in recent winter evenings; (3) combine both in
six scenarios and read the margin (available supply minus peak load); (4) count stress hours of this winter
and compare winters; (5) translate the gas-fired output into gas demand.

Every number marked ASSUMPTION below is a judgement, not data. Change it here and rerun.
Everything is in MW in the input files and GW in this script's outputs unless the name says otherwise.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

# =====================================================================================================
# PARAMETERS
# =====================================================================================================
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed"
OUT = ROOT / "model/out"
TZ = "Europe/Berlin"
LAST_FULL_DAY = pd.Timestamp("2026-12-07")      # data are complete up to this day (today is 2026-12-08)
WINTER_MONTHS = (11, 12, 1, 2)                  # "winter" = Nov-Feb
HOLIDAY_WINDOW = ((12, 23), (1, 2))             # Christmas / New Year weeks are excluded from weekday fits
EVENING_HOURS = (17, 18, 19)                    # hour-start of the evening peak window (17:00-20:00)

# --- 1. peak load vs temperature
FIT_FIRST_WINTER = 2017          # winter label = calendar year of November. 2017 holds only Jan-Feb 2018 but contains
                                 # the coldest days of the whole record (-8.5 C), so it is kept (robustness check without it)
TEMPS_REPORT = (5, 0, -5, -10, -12)
PREDICT_MONTHS = (12, 1, 2)      # scenarios are mid-winter events: average of the Dec, Jan and Feb month effects
P90_Z = 1.2816                   # normal quantile for the "high" peak (expected peak + 1.28 residual sd)

# --- 2. supply stack
STACK_WINTERS = (2024, 2025, 2026)   # last three winters (2026 = winter 2026/27 so far). Older winters had bigger coal fleets.
WIND_CF_WINTERS = (2023, 2024, 2025, 2026)  # wind is weather, not fleet: use all four winters of hourly data, as capacity factors
DEMO_PCTL = 99                   # "demonstrated available" = 99th percentile of evening-hour output (observed max reported alongside)
STRESS_RESLOAD_MW = 60_000       # "stress hour" = evening hour with residual load above this (for stress-hour medians)
WIND_PCTL_S2 = 5                 # S2: wind in a Dunkelflaute evening = 5th percentile of evening capacity factor
WIND_PCTL_EXTREME = 1            # S3-S6: 1st percentile
BATTERY_DISPATCH_GW = 5.0        # ASSUMPTION: market-dispatchable battery power for 2-3 h in the evening. Energy-Charts shows
                                 # 23.2 GW / 36.6 GWh installed, but most is home storage (behind the meter, already inside
                                 # measured load) and there is no data on large-scale units. 5 GW x 3 h = 15 GWh (41 % of 36.6).
NETZRESERVE_DOMESTIC_GW = 4.742  # Bundesnetzagentur, 2026-05-22 (facts csv). 2.665 GW of the 7.407 GW are abroad.
NETZRESERVE_CALLABLE_SHARE = 0.5 # ASSUMPTION: share that can be fired within hours (the rest has start-up times of a day or more
                                 # or is not allowed to run on the market). With a 59 h forecastable event more may be possible.
IMPORT_CONSTRAINED_GW = 5.0      # S4/S6: neighbours also tight (cold spell across Europe, French nuclear below full output)
COLD_DERATE = {"S1": 0.0, "S2": 0.0, "S3": 0.0, "S4": 0.0, "S5": 0.0, "S6": 0.0}
                                 # ASSUMPTION: no extra derating of thermal plants in the cold (no data below -6 C since 2022);
                                 # sensitivity table shows 5 %.
THIN_MARGIN_GW = 3.0             # reference incident of continental Europe (3 GW outage); below this the operating reserve is gone

# --- gas shortage (S5, S6) and gas energy view
GAS_EFFICIENCY = 0.50            # electric efficiency of the gas fleet (ASSUMPTION; CCGT 55-58 %, OCGT and old CHP 35-45 %)
GAS_CHP_PROTECTED_SHARE = 0.7    # ASSUMPTION: share of the heat-led gas-CHP floor that serves protected (household) heat
GAS_SYSTEM_RELEVANT_GW = 3.0     # ASSUMPTION: system-relevant gas plants (section 13f EnWG) that keep fuel; the BNetzA list was not read
GAS_UNREPORTED_SHARE = 0.3       # ASSUMPTION: share of the unreported (industrial/embedded) supply that burns gas and is cut in a shortage
GAS_SHORTAGE_FLOOR_PCTL = 5      # heat-led floor = 5th percentile of winter (Dec-Feb) hourly gas output
DUNKELFLAUTE_THRESHOLD_MW = 10_000   # wind + solar below this = Dunkelflaute hour
DUNKELFLAUTE_DAYS = 5            # length of the energy view

# --- sensitivity grid (one parameter changed at a time)
SENSITIVITIES = {
    "battery_available_share": [0.0, 0.5],   # batteries depleted after several dark days / not dispatched
    "battery_gw": [2.0, 8.0],                # battery power; changes only the split between battery and other unreported supply
    "netzreserve_callable_share": [0.0, 1.0],
    "unreported_gw_delta": [-1.5, 1.5],
    "cold_derate": [0.05],
    "import_gw_delta": [-2.5, 2.5],
    "gas_shortage_gw": [3.0, 10.0, 14.0],
}

SCENARIOS = {
    "S1": dict(label="3 Dec 2026 17:00 as observed (+4 C)", temp=None, wind="observed", imports="observed", gas="normal"),
    "S2": dict(label="Cold Dunkelflaute, -5 C daily mean", temp=-5, wind="p5", imports="demo", gas="normal"),
    "S3": dict(label="Extreme cold -10 C (Feb 2012) + Dunkelflaute", temp=-10, wind="p1", imports="demo", gas="normal"),
    "S4": dict(label="S3 + imports limited to 5 GW", temp=-10, wind="p1", imports="constrained", gas="normal"),
    "S5": dict(label="S3 + gas shortage", temp=-10, wind="p1", imports="demo", gas="shortage"),
    "S6": dict(label="S5 + imports limited to 5 GW", temp=-10, wind="p1", imports="constrained", gas="shortage"),
}

TECHS = ["lignite", "hard_coal", "gas", "other_conventional", "biomass", "hydro", "pumped_storage"]
SMARD_COL = {"lignite": "gen_lignite_mw", "hard_coal": "gen_hard_coal_mw", "gas": "gen_gas_mw",
             "other_conventional": "gen_other_conventional_mw", "biomass": "gen_biomass_mw", "hydro": "gen_hydro_mw",
             "pumped_storage": "gen_pumped_storage_mw", "other_renewable": "gen_other_renewable_mw",
             "wind_onshore": "gen_wind_onshore_mw", "wind_offshore": "gen_wind_offshore_mw", "solar": "gen_pv_mw"}
THERMAL = ["lignite", "hard_coal"]   # block used for the simultaneity factor (gas runs flat out in every stress hour and gets no haircut)

ASSUMPTIONS: list[dict] = []   # filled while running, written to power_summary.json


def assume(key: str, value, text: str, kind: str = "assumption") -> None:
    ASSUMPTIONS.append({"key": key, "value": value, "kind": kind, "text": text})


# =====================================================================================================
# LOADING
# =====================================================================================================
def winter_label(idx: pd.DatetimeIndex) -> np.ndarray:
    """Winter = calendar year in which November falls (2025 = winter 2025/26)."""
    return np.where(idx.month >= 7, idx.year, idx.year - 1)


def is_holiday(idx: pd.DatetimeIndex) -> np.ndarray:
    md = idx.month * 100 + idx.day
    return (md >= HOLIDAY_WINDOW[0][0] * 100 + HOLIDAY_WINDOW[0][1]) | (md <= HOLIDAY_WINDOW[1][0] * 100 + HOLIDAY_WINDOW[1][1])


def load_inputs() -> dict:
    daily = pd.read_csv(DATA / "smard_load_daily_history.csv", parse_dates=["date"]).set_index("date")
    temp = pd.read_csv(DATA / "temp_de_daily.csv", parse_dates=["date"], usecols=["date", "t_mean_degc", "t_min_degc", "t_max_degc"]).set_index("date")
    hourly = pd.read_csv(DATA / "smard_winter_hourly.csv", index_col=0)
    hourly.index = pd.to_datetime(hourly.index, utc=True).tz_convert(TZ)
    hourly = hourly[hourly.index < pd.Timestamp.now(tz=TZ).normalize()]   # complete days only
    # SMARD publishes with a lag of several hours: drop the trailing hours that are not published yet,
    # otherwise empty evening hours turn the wind percentiles (and every scenario margin) into NaN
    key = hourly[["actual_load_mw", "gen_wind_onshore_mw", "gen_wind_offshore_mw"]].notna().all(axis=1)
    hourly = hourly.loc[: key[key].index.max()]
    hourly["wind_mw"] = hourly["gen_wind_onshore_mw"] + hourly["gen_wind_offshore_mw"]
    hourly["net_import_mw"] = -hourly["physical_net_export_mw"]
    hourly["winter"] = winter_label(hourly.index)
    hourly["hour"] = hourly.index.hour
    hourly["dow"] = hourly.index.day_of_week
    gen_cols = [SMARD_COL[k] for k in SMARD_COL]
    hourly["gen_reported_mw"] = hourly[gen_cols].sum(axis=1)
    # gap = what the grid load needs beyond reported generation and physical net imports (see POWER_MODEL.md, calibration)
    hourly["gap_mw"] = hourly["actual_load_incl_storage_mw"] - hourly["gen_reported_mw"] - hourly["net_import_mw"]
    ec15 = pd.read_csv(DATA / "ec_power_15min.csv", index_col=0)
    ec15.index = pd.to_datetime(ec15.index, utc=True).tz_convert(TZ)
    cb15 = pd.read_csv(DATA / "ec_crossborder_15min.csv", index_col=0)
    cb15.index = pd.to_datetime(cb15.index, utc=True).tz_convert(TZ)
    ecd = pd.read_csv(DATA / "ec_power_daily_all_oct_mar.csv", parse_dates=["date"]).set_index("date")
    inst = pd.read_csv(DATA / "ec_installed_power.csv").set_index("year")
    gasc = pd.read_csv(DATA / "the_gas_consumption_daily.csv", parse_dates=["date"]).set_index("date")
    stor = pd.read_csv(DATA / "gas_storage_de_daily.csv", parse_dates=["date"]).set_index("date")
    freq = pd.read_csv(DATA / "ec_frequency_daily_stats.csv", parse_dates=["date"]).set_index("date")
    return dict(daily=daily, temp=temp, hourly=hourly, ec15=ec15, cb15=cb15, ecd=ecd, inst=inst, gasc=gasc, stor=stor, freq=freq)


def evening_mask(h: pd.DataFrame, winters) -> pd.Series:
    """Weekday winter evening hours (17-19 h), without Christmas weeks, in the given winters."""
    return (h["hour"].isin(EVENING_HOURS) & (h["dow"] < 5) & h.index.month.isin(WINTER_MONTHS)
            & ~is_holiday(h.index) & h["winter"].isin(winters))


# =====================================================================================================
# 1. PEAK LOAD VS TEMPERATURE
# =====================================================================================================
def fit_peak_temp(daily: pd.DataFrame, temp: pd.DataFrame) -> dict:
    x = daily.join(temp)
    x["winter"] = winter_label(x.index)
    x["T"] = x["t_mean_degc"]
    x["dow"] = x.index.day_of_week
    x["month"] = x.index.month
    x = x[x.index.month.isin(WINTER_MONTHS) & (x["dow"] < 5) & ~is_holiday(x.index) & (x["winter"] >= FIT_FIRST_WINTER)]
    x = x.dropna(subset=["load_peak_mw", "T"]).copy()
    x["peak_gw"] = x["load_peak_mw"] / 1000

    # level per winter via winter dummies (the level jumped by ~6 GW in 2022/23 and has risen since, so no straight trend)
    # month dummies: at equal temperature November peaks are about 1 GW lower than January (checked: coefficient -1.2 +- 0.3 GW),
    # which matters because the 2026/27 level is identified from November and early December only
    form = "peak_gw ~ C(winter) + C(dow) + C(month) + T"
    m = smf.ols(form, x).fit()
    mc = smf.ols(form, x).fit(cov_type="cluster", cov_kwds={"groups": x["winter"]})
    slope, slope_se = m.params["T"], mc.bse["T"]
    sd = float(np.sqrt(m.scale))

    # robustness: other specifications and subsets
    rob = {}
    xq = x.assign(Tc=np.minimum(x["T"], 0), Th=np.maximum(x["T"], 0))
    mh = smf.ols("peak_gw ~ C(winter) + C(dow) + C(month) + Th + Tc", xq).fit()
    rob["slope_above_0C_gw_per_K"] = float(mh.params["Th"])
    rob["slope_below_0C_gw_per_K"] = float(mh.params["Tc"])
    mq = smf.ols("peak_gw ~ C(winter) + C(dow) + C(month) + T + I(T**2)", x).fit()
    rob["slope_without_month_dummies"] = float(smf.ols("peak_gw ~ C(winter) + C(dow) + T", x).fit().params["T"])
    rob["quadratic_T"] = float(mq.params["T"]); rob["quadratic_T2"] = float(mq.params["I(T ** 2)"])
    rob["slope_excluding_winter_2017_gw_per_K"] = float(smf.ols(form, x[x.winter >= 2018]).fit().params["T"])
    rob["slope_winters_2018_2021"] = float(smf.ols(form, x[x.winter.between(2018, 2021)]).fit().params["T"])
    rob["slope_winters_2022_2026"] = float(smf.ols(form, x[x.winter >= 2022]).fit().params["T"])
    x["T_prev"] = x["T"].shift(1)
    ml = smf.ols(form + " + T_prev", x.dropna(subset=["T_prev"])).fit()
    rob["slope_T_plus_previous_day_T"] = float(ml.params["T"] + ml.params["T_prev"])
    lowo = {int(w): float(smf.ols(form, x[x.winter != w]).fit().params["T"]) for w in sorted(x.winter.unique())}
    rob["slope_leave_one_winter_out_min"] = min(lowo.values()); rob["slope_leave_one_winter_out_max"] = max(lowo.values())
    rob["coldest_day_in_fit_C"] = float(x["T"].min())
    rob["n_days_below_minus4C"] = int((x["T"] < -4).sum())

    def predict(t: float, winter: int = 2026, months=PREDICT_MONTHS) -> tuple[float, float]:
        """Expected weekday peak (hourly basis, average over Mon-Fri and the given months) at daily mean temperature t, and its P90."""
        rows = pd.DataFrame([dict(winter=winter, dow=d_, month=mo, T=t) for d_ in range(5) for mo in months])
        pr = m.get_prediction(rows).summary_frame()
        mean = float(pr["mean"].mean()); se = float(pr["mean_se"].mean())
        return mean, mean + P90_Z * float(np.sqrt(m.scale + se ** 2))

    fe = {int(k.split("[T.")[1].rstrip("]")): float(v) for k, v in m.params.items() if k.startswith("C(winter)")}
    month_eff = {int(k.split("[T.")[1].rstrip("]")): float(v) for k, v in m.params.items() if k.startswith("C(month)")}
    month_eff[1] = 0.0   # January is the reference month
    fe_level = {2017: float(m.params["Intercept"])}
    for w, v in fe.items():
        fe_level[w] = float(m.params["Intercept"]) + v
    level_at_0C = {w: predict(0.0, w)[0] for w in sorted(fe_level)}      # expected weekday peak at 0 C, per winter
    post = {w: v for w, v in level_at_0C.items() if 2022 <= w <= 2025}
    lvl_slope = float(np.polyfit(list(post), list(post.values()), 1)[0])

    pred_rows = []
    for t in TEMPS_REPORT:
        mean, p90 = predict(t)
        pred_rows.append(dict(temp_c=t, expected_peak_gw=round(mean, 2), p90_peak_gw=round(p90, 2)))
    x["fitted_gw"] = m.fittedvalues
    x["resid_gw"] = m.resid
    # line for the chart: weekday-average at the 2026/27 level
    line = []
    for t in np.arange(-12, 10.01, 1.0):
        mean, p90 = predict(float(t))
        line.append(dict(kind="line_2026_27_level", temp_c=float(t), peak_gw=round(mean, 3), p90_gw=round(p90, 3)))
    fit_rows = x.reset_index()[["date", "winter", "T", "dow", "peak_gw", "fitted_gw", "resid_gw"]].rename(columns={"T": "temp_c"})
    fit_rows.insert(0, "kind", "data_weekday")
    # 2026/27 observations incl. 7 Dec for the model-vs-observed check
    obs = x.loc["2026-12-07"]
    check = dict(date="2026-12-07", temp_c=float(obs["T"]), observed_hourly_peak_gw=float(obs["peak_gw"]),
                 model_expected_gw=round(predict(float(obs["T"]), months=(12,))[0], 2),
                 residual_sd=round(float(obs["resid_gw"]) / sd, 2))
    return dict(model=m, data=x, slope=float(slope), slope_se=float(slope_se), resid_sd=sd, r2=float(m.rsquared),
                n=int(len(x)), month_effects_gw_vs_january=month_eff, predict=predict, pred_rows=pred_rows, robustness=rob, level_at_0C=level_at_0C,
                level_trend_gw_per_year_2022_2025=lvl_slope, fit_rows=fit_rows, line_rows=pd.DataFrame(line), check=check)


def peak_uplift_15min(ecd: pd.DataFrame, daily: pd.DataFrame) -> float:
    """Median ratio of the 15-minute daily load peak (Energy-Charts) to the hourly peak (SMARD), winter weekdays since 2022."""
    j = ecd[["load_peak_mw", "complete_day"]].join(daily[["load_peak_mw"]].rename(columns={"load_peak_mw": "load_peak_mw_smard"})).dropna()
    j = j[j.complete_day & j.index.month.isin(WINTER_MONTHS) & (j.index.day_of_week < 5) & (j.index.year >= 2022)]
    return float((j["load_peak_mw"] / j["load_peak_mw_smard"]).median())


# =====================================================================================================
# 2. DEMONSTRATED SUPPLY STACK
# =====================================================================================================
def build_stack(h: pd.DataFrame, inst: pd.DataFrame) -> dict:
    em = evening_mask(h, STACK_WINTERS)
    ev = h[em]
    stress = ev[ev["actual_residual_mw"] > STRESS_RESLOAD_MW]
    cap26 = inst.loc[2026]
    installed = {"lignite": cap26["fossil_brown_coal_lignite_gw"], "hard_coal": cap26["fossil_hard_coal_gw"], "gas": cap26["fossil_gas_gw"],
                 "other_conventional": np.nan, "biomass": cap26["biomass_gw"], "hydro": cap26["hydro_gw"],
                 "pumped_storage": cap26["hydro_pumped_storage_gw"], "other_renewable": np.nan,
                 "wind_onshore": cap26["wind_onshore_gw"], "wind_offshore": cap26["wind_offshore_gw"], "solar": cap26["solar_ac_gw"]}
    rows = []
    for k, col in SMARD_COL.items():
        s = ev[col].dropna() / 1000
        st = stress[col].dropna() / 1000
        rows.append(dict(component=k, installed_gw=installed[k], demo_p99_gw=np.percentile(s, DEMO_PCTL), observed_max_gw=s.max(),
                         median_gw=s.median(), stress_hours_median_gw=st.median(), stress_hours_max_gw=st.max(),
                         n_hours=len(s), n_stress_hours=len(st)))
    tab = pd.DataFrame(rows)
    tab["demo_over_installed"] = tab["demo_p99_gw"] / tab["installed_gw"]

    # simultaneity: the P99 of each technology occurs in different hours; the P99 of the thermal block is lower than the sum
    sum_p99 = tab.set_index("component").loc[THERMAL, "demo_p99_gw"].sum()
    joint_p99 = np.percentile(ev[[SMARD_COL[k] for k in THERMAL]].sum(axis=1).dropna() / 1000, DEMO_PCTL)
    simult = float(joint_p99 / sum_p99)

    # wind capacity factor percentiles (hourly, evening, winters 2023-2026), scaled to the 2026 fleet
    hw = h[evening_mask(h, WIND_CF_WINTERS)].copy()
    wcap = hw["winter"].map(lambda w: inst.loc[min(w, 2026), "wind_onshore_gw"] + inst.loc[min(w, 2026), "wind_offshore_gw"])
    cf = ((hw["wind_mw"] / 1000) / wcap).dropna()
    fleet = float(cap26["wind_onshore_gw"] + cap26["wind_offshore_gw"])
    wind = dict(fleet_gw=fleet, cf_p1=float(np.percentile(cf, 1)), cf_p5=float(np.percentile(cf, WIND_PCTL_S2)),
                cf_min=float(cf.min()), cf_median=float(cf.median()), n_hours=int(len(cf)),
                p1_gw=float(np.percentile(cf, WIND_PCTL_EXTREME) * fleet), p5_gw=float(np.percentile(cf, WIND_PCTL_S2) * fleet),
                min_gw=float(cf.min() * fleet))

    # imports (SMARD physical net import, evening hours of the last three winters)
    imp = ev["net_import_mw"].dropna() / 1000
    imp_s = stress["net_import_mw"].dropna() / 1000
    imports = dict(max_gw=float(imp.max()), p99_gw=float(np.percentile(imp, 99)), stress_p50_gw=float(imp_s.median()),
                   stress_p99_gw=float(np.percentile(imp_s, 99)), stress_max_gw=float(imp_s.max()))

    # gap between reported load and reported generation + imports, 2026/27 stress evenings
    gap_all = ev["gap_mw"].dropna() / 1000
    gap_26 = ev[ev.winter == 2026]["gap_mw"].dropna() / 1000
    gap_26s = stress[stress.winter == 2026]["gap_mw"].dropna() / 1000
    gap = dict(by_winter_mean_gw={int(w): float(g.mean()) for w, g in (ev["gap_mw"].dropna() / 1000).groupby(ev["winter"])},
               w2026_evening_median_gw=float(gap_26.median()), w2026_stress_p25_gw=float(gap_26s.quantile(0.25)),
               w2026_stress_median_gw=float(gap_26s.median()), w2026_n_stress=int(len(gap_26s)),
               w2026_p05_gw=float(gap_26.quantile(0.05)), w2026_p95_gw=float(gap_26.quantile(0.95)))

    # heat-led gas floor (5th percentile of all winter hours Dec-Feb, last three winters)
    djf = h[h.index.month.isin([12, 1, 2]) & h["winter"].isin(STACK_WINTERS)]
    gas_floor = float(np.percentile(djf["gen_gas_mw"].dropna() / 1000, GAS_SHORTAGE_FLOOR_PCTL))
    return dict(table=tab, simult=simult, joint_p99=float(joint_p99), sum_p99=float(sum_p99), wind=wind, imports=imports, gap=gap,
                gas_floor_gw=gas_floor, n_evening_hours=int(len(ev)), n_stress_hours=int(len(stress)))


# =====================================================================================================
# 3. SCENARIOS
# =====================================================================================================
def compute_scenario(name: str, sc: dict, stack: dict, pt: dict, obs: dict, ov: dict | None = None) -> dict:
    """Return components (GW) and margins for one scenario. ov overrides parameters for sensitivity runs."""
    ov = ov or {}
    tab = stack["table"].set_index("component")
    simult = stack["simult"]
    derate = ov.get("cold_derate", COLD_DERATE[name])
    batt = ov.get("battery_gw", BATTERY_DISPATCH_GW)
    res_share = ov.get("netzreserve_callable_share", NETZRESERVE_CALLABLE_SHARE)
    # the calibrated gap (6.1 GW) is everything unreported in stress evenings; it has an evening profile and grew with the battery fleet, so the
    # assumed battery output is taken OUT of it to avoid counting batteries twice. Total (battery + other) = gap, unless the battery is unavailable.
    unrep0 = max(0.0, stack["gap"]["w2026_stress_p25_gw"] + ov.get("unreported_gw_delta", 0.0) - batt)
    gas_normal = tab.loc["gas", "demo_p99_gw"] * (1 - derate)

    comp = {}
    # load
    if sc["temp"] is None:
        load, load_p90 = obs["load_gw"], obs["load_gw"]
    else:
        load, load_p90 = pt["predict"](sc["temp"])
    # dispatchable fleet (demonstrated)
    for k in ["lignite", "hard_coal"]:
        comp[k] = tab.loc[k, "demo_p99_gw"] * simult * (1 - derate)
    comp["other_conventional"] = tab.loc["other_conventional", "demo_p99_gw"] * (1 - derate)
    comp["gas"] = gas_normal
    comp["biomass"] = tab.loc["biomass", "demo_p99_gw"]
    comp["hydro"] = tab.loc["hydro", "stress_hours_median_gw"]         # weather dependent: median of stress hours, not the P99
    comp["pumped_storage"] = tab.loc["pumped_storage", "demo_p99_gw"]
    comp["battery"] = batt * ov.get("battery_available_share", 1.0)
    comp["other_renewable"] = tab.loc["other_renewable", "stress_hours_median_gw"]
    comp["solar"] = 0.0
    # wind
    w = stack["wind"]
    comp["wind"] = {"observed": obs["wind_gw"], "p5": w["p5_gw"], "p1": w["p1_gw"]}[sc["wind"]]
    # unreported supply (calibrated gap)
    retention = 1.0
    if sc["gas"] == "shortage":
        gas_x = ov.get("gas_shortage_gw", GAS_SHORTAGE_GW)
        retention = min(1.0, gas_x / gas_normal)
        comp["gas"] = min(gas_x, gas_normal)
        unrep = unrep0 * ((1 - GAS_UNREPORTED_SHARE) + GAS_UNREPORTED_SHARE * retention)
    else:
        unrep = unrep0
    comp["unreported_other"] = unrep
    # imports
    imp_demo = stack["imports"]["max_gw"]
    imp = {"observed": obs["import_gw"], "demo": imp_demo, "constrained": IMPORT_CONSTRAINED_GW}[sc["imports"]]
    comp["net_imports"] = max(0.0, imp + ov.get("import_gw_delta", 0.0)) if sc["imports"] != "observed" else imp
    market = sum(comp.values())
    reserve = NETZRESERVE_DOMESTIC_GW * res_share * (1 - derate)
    margin_m = market - load
    margin_r = margin_m + reserve
    margin_r_p90 = margin_r - (load_p90 - load)
    # gas level that would balance the scenario (with reserve called): gas = gas - margin_r  (can exceed what plants can deliver)
    gas_needed = comp["gas"] - margin_r
    def verdict(mr):
        if not np.isfinite(mr):
            return "no result (input data missing)"
        if mr < 0:
            return "load shedding needed"
        if mr < THIN_MARGIN_GW:
            return "no shedding, but operating reserve exhausted"
        return "no shedding"
    return dict(scenario=name, label=sc["label"], temp_c=(None if sc["temp"] is None else sc["temp"]), load_gw=load, load_p90_gw=load_p90,
                components=comp, reserve_callable_gw=reserve, supply_market_gw=market, margin_market_gw=margin_m,
                margin_with_reserve_gw=margin_r, margin_with_reserve_p90_load_gw=margin_r_p90, shortfall_gw=(max(0.0, -margin_r) if np.isfinite(margin_r) else float("nan")),
                shortfall_p90_load_gw=(max(0.0, -margin_r_p90) if np.isfinite(margin_r_p90) else float("nan")), verdict=verdict(margin_r), verdict_p90_load=verdict(margin_r_p90),
                gas_needed_to_balance_gw=gas_needed, retention=retention)


# =====================================================================================================
# 4. STRESS-HOUR STATISTICS
# =====================================================================================================
def stress_hours(h: pd.DataFrame) -> pd.DataFrame:
    """Hours with residual load > 65 GW and net imports > 10 GW from 1 Nov to 7 Dec, per winter (same calendar window)."""
    rows = []
    for w in (2023, 2024, 2025, 2026):
        s = h[(h.index >= pd.Timestamp(f"{w}-11-01", tz=TZ)) & (h.index < pd.Timestamp(f"{w}-12-08", tz=TZ))]
        res65 = s[s["actual_residual_mw"] > 65_000]
        imp10 = s[s["net_import_mw"] > 10_000]
        both = s[(s["actual_residual_mw"] > 65_000) & (s["net_import_mw"] > 10_000)]
        for lab, sub in (("residual_load_gt_65GW", res65), ("net_import_gt_10GW", imp10), ("both", both), ("all_hours", s)):
            p = sub["price_dayahead_eur_mwh"].dropna()
            rows.append(dict(winter=f"{w}/{str(w + 1)[2:]}", window="1 Nov - 7 Dec", subset=lab, hours=len(sub), hours_in_window=len(s),
                             price_mean_eur_mwh=p.mean() if len(p) else np.nan, price_median_eur_mwh=p.median() if len(p) else np.nan,
                             price_min_eur_mwh=p.min() if len(p) else np.nan, price_max_hourly_eur_mwh=p.max() if len(p) else np.nan,
                             hours_price_gt_300=int((p > 300).sum()), hours_price_gt_500=int((p > 500).sum())))
    return pd.DataFrame(rows).round(1)


def resload_by_winter(daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    x = daily[["residual_load_peak_mw", "load_peak_mw"]].copy()
    x = x[x.index.month.isin(WINTER_MONTHS)]
    x["winter_start"] = winter_label(x.index)
    x = x[(x["winter_start"] >= 2018) & (x["winter_start"] <= 2026)].dropna(subset=["residual_load_peak_mw"])
    x["winter"] = x["winter_start"].map(lambda w: f"{w}/{str(w + 1)[2:]}")
    x["weekday"] = x.index.day_of_week < 5
    x["in_nov1_dec7_window"] = (x.index.month == 11) | ((x.index.month == 12) & (x.index.day <= 7))
    days = x.reset_index().rename(columns={"date": "date"})[["winter", "date", "residual_load_peak_mw", "load_peak_mw", "weekday", "in_nov1_dec7_window"]]
    days["residual_load_daily_max_gw"] = (days.pop("residual_load_peak_mw") / 1000).round(3)
    days["load_daily_max_gw"] = (days.pop("load_peak_mw") / 1000).round(3)
    srows = []
    for w, g in x.groupby("winter"):
        for lab, sub in (("full Nov-Feb (2026/27: to 7 Dec)", g), ("Nov 1 - Dec 7 window", g[g.in_nov1_dec7_window])):
            v = sub["residual_load_peak_mw"] / 1000
            srows.append(dict(winter=w, period=lab, days=len(v), max_gw=v.max(), p99_gw=v.quantile(.99), p90_gw=v.quantile(.9),
                              median_gw=v.median(), mean_gw=v.mean(), days_gt_60gw=int((v > 60).sum()), days_gt_65gw=int((v > 65).sum()),
                              days_gt_70gw=int((v > 70).sum())))
    return days, pd.DataFrame(srows).round(2)


def frequency_line(freq: pd.DataFrame) -> str:
    """The file holds two windows (23 Nov-8 Dec 2025 and 23 Nov-8 Dec 2026); compare them on complete days."""
    full = freq[freq.n_samples > 80000]
    cur, prev = full[full.index >= "2026-01-01"], full[full.index < "2026-01-01"]
    def desc(f):
        return (f"{f.index.min().date()}..{f.index.max().date()}: daily mean {f.freq_mean_hz.min():.3f}-{f.freq_mean_hz.max():.3f} Hz, lowest second "
                f"{f.freq_min_hz.min():.3f} Hz, highest {f.freq_max_hz.max():.3f} Hz, at most {f.share_outside_100mhz_pct.max():.2f} % of a day outside +-100 mHz")
    return f"Grid frequency, no stress signal. This winter {desc(cur)}. Same dates last year {desc(prev)}."


# =====================================================================================================
# CALIBRATION OF 3 DEC 2026, 17:00
# =====================================================================================================
def calibrate_dec3(h: pd.DataFrame, ec15: pd.DataFrame, cb15: pd.DataFrame, gap_assumed: float) -> dict:
    t = pd.Timestamp("2026-12-03 17:00", tz=TZ)
    r = h.loc[t]
    smard = {k: float(r[SMARD_COL[k]]) / 1000 for k in SMARD_COL}
    smard["net_imports"] = float(r["net_import_mw"]) / 1000
    smard_supply = sum(smard.values())
    smard_load = float(r["actual_load_mw"]) / 1000
    smard_pump = float(r["pumped_storage_consumption_mw"]) / 1000
    smard_gap = smard_load + smard_pump - smard_supply
    # Energy-Charts (15-min values averaged over the hour)
    sl = slice(t, t + pd.Timedelta(minutes=45))
    ec = ec15.loc[sl].mean()
    ec_gen_cols = [c for c in ec15.columns if c.endswith("_mw") and c not in
                   ("hydro_pumped_storage_consumption_mw", "cross_border_electricity_trading_mw", "load_mw", "residual_load_mw")]
    ec_gen = float(ec[ec_gen_cols].sum()) / 1000
    ec_imp = float(cb15.loc[sl, "phys_total_net_import_mw"].mean()) / 1000
    ec_load = float(ec["load_mw"]) / 1000
    ec_pump = -float(ec["hydro_pumped_storage_consumption_mw"]) / 1000
    ec_gap = ec_load + ec_pump - ec_gen - ec_imp
    return dict(hour="2026-12-03 17:00-18:00", smard=dict(generation_by_source_gw={k: round(v, 3) for k, v in smard.items()},
                supply_incl_imports_gw=round(smard_supply, 3), load_gw=round(smard_load, 3), pumping_gw=round(smard_pump, 3),
                gap_gw=round(smard_gap, 3), gap_pct_of_load=round(100 * smard_gap / smard_load, 2),
                residual_after_assumed_unreported_gw=round(smard_gap - gap_assumed, 3)),
                energy_charts=dict(generation_gw=round(ec_gen, 3), net_import_physical_gw=round(ec_imp, 3), load_gw=round(ec_load, 3),
                pumping_gw=round(ec_pump, 3), gap_gw=round(ec_gap, 3), gap_pct_of_load=round(100 * ec_gap / ec_load, 2)))


# =====================================================================================================
# GAS ENERGY VIEW
# =====================================================================================================
def gas_consumption_model(gasc: pd.DataFrame, temp: pd.DataFrame):
    x = gasc.join(temp).dropna(subset=["total_gwh", "t_mean_degc"])
    x = x[(x.index >= "2022-10-01") & x.index.month.isin([11, 12, 1, 2, 3])].copy()
    x["winter"] = winter_label(x.index)
    x["T"] = x["t_mean_degc"]; x["weekend"] = (x.index.day_of_week >= 5).astype(int)
    m = smf.ols("total_gwh ~ C(winter) + weekend + T + I(T**2)", x).fit()
    ml = smf.ols("total_gwh ~ C(winter) + weekend + T", x).fit()
    def pred(t: float) -> float:
        return float(m.predict(pd.DataFrame({"winter": [2026], "weekend": [0], "T": [t]}))[0])
    return dict(model=m, predict=pred, r2=float(m.rsquared), r2_linear=float(ml.rsquared), coldest_in_fit=float(x["T"].min()),
                max_observed_gwh=float(x["total_gwh"].max()), n=int(len(x)),
                linear_pred_minus10=float(ml.predict(pd.DataFrame({"winter": [2026], "weekend": [0], "T": [-10.0]}))[0]))


# =====================================================================================================
# MAIN
# =====================================================================================================
GAS_SHORTAGE_GW = None   # set in main() from the data floor and the two assumptions above


def main() -> None:
    global GAS_SHORTAGE_GW
    OUT.mkdir(parents=True, exist_ok=True)
    d = load_inputs()
    h = d["hourly"]

    # ---- 1 peak load vs temperature
    pt = fit_peak_temp(d["daily"], d["temp"])
    uplift = peak_uplift_15min(d["ecd"], d["daily"])
    pk = pt["fit_rows"].copy()
    for c in ("peak_gw", "fitted_gw", "resid_gw", "temp_c"):
        pk[c] = pk[c].round(3)
    peak_csv = pd.concat([pk, pt["line_rows"].rename(columns={"peak_gw": "fitted_gw"})], ignore_index=True)
    peak_csv.to_csv(OUT / "power_peak_temp.csv", index=False)

    # ---- 2 stack
    st = build_stack(h, d["inst"])
    GAS_SHORTAGE_GW = round(st["gas_floor_gw"] * GAS_CHP_PROTECTED_SHARE + GAS_SYSTEM_RELEVANT_GW, 1)
    tab = st["table"].round(3)
    tab.to_csv(OUT / "power_stack_demonstrated.csv", index=False)

    # ---- observed Dunkelflaute (30 Nov - 6 Dec) and S1 observed values
    wk = h[(h.index >= pd.Timestamp("2026-11-30", tz=TZ)) & (h.index < pd.Timestamp("2026-12-07", tz=TZ))]
    low = (wk["wind_mw"] + wk["gen_pv_mw"]) < DUNKELFLAUTE_THRESHOLD_MW
    runs = (low != low.shift()).cumsum()
    run_len = low.groupby(runs).sum()
    longest = int(run_len.max())
    in_run = low & (runs == run_len.idxmax())            # the longest Dunkelflaute run
    wk = wk[in_run]
    ev_wk = wk[wk.hour.isin(EVENING_HOURS)]
    t1 = pd.Timestamp("2026-12-03 17:00", tz=TZ)
    obs = dict(load_gw=float(h.loc[t1, "actual_load_mw"]) / 1000, wind_gw=float(h.loc[t1, "wind_mw"]) / 1000,
               import_gw=float(h.loc[t1, "net_import_mw"]) / 1000)
    gas_ratio = float(wk["gen_gas_mw"].mean() / ev_wk["gen_gas_mw"].mean())
    obs["dunkelflaute"] = dict(longest_run_hours_wind_plus_solar_lt_10gw=longest, run_start=str(wk.index.min()), run_end=str(wk.index.max()), wind_evening_mean_gw=float(ev_wk["wind_mw"].mean()) / 1000,
                               wind_evening_min_gw=float(ev_wk["wind_mw"].min()) / 1000,
                               gas_mean_gw=float(wk["gen_gas_mw"].mean()) / 1000, gas_evening_mean_gw=float(ev_wk["gen_gas_mw"].mean()) / 1000,
                               daily_to_evening_gas_ratio=gas_ratio, net_import_evening_max_gw=float(ev_wk["net_import_mw"].max()) / 1000)

    # ---- 3 scenarios
    res = {n: compute_scenario(n, sc, st, pt, obs) for n, sc in SCENARIOS.items()}
    cal = calibrate_dec3(h, d["ec15"], d["cb15"], st["gap"]["w2026_stress_p25_gw"])

    # observed dispatch of S1 for the table
    rows = []
    for n, r in res.items():
        rows.append(dict(scenario=n, kind="load", component="peak_load_expected", gw=r["load_gw"]))
        rows.append(dict(scenario=n, kind="load", component="peak_load_p90", gw=r["load_p90_gw"]))
        for k, v in r["components"].items():
            rows.append(dict(scenario=n, kind="available", component=k, gw=v))
        rows.append(dict(scenario=n, kind="reserve", component="netzreserve_callable", gw=r["reserve_callable_gw"]))
        rows.append(dict(scenario=n, kind="result", component="supply_market", gw=r["supply_market_gw"]))
        rows.append(dict(scenario=n, kind="result", component="margin_market", gw=r["margin_market_gw"]))
        rows.append(dict(scenario=n, kind="result", component="margin_with_reserve", gw=r["margin_with_reserve_gw"]))
        rows.append(dict(scenario=n, kind="result", component="margin_with_reserve_p90_load", gw=r["margin_with_reserve_p90_load_gw"]))
        rows.append(dict(scenario=n, kind="result", component="shortfall", gw=r["shortfall_gw"]))
    for k, v in cal["smard"]["generation_by_source_gw"].items():
        rows.append(dict(scenario="S1", kind="observed", component=k, gw=v))
    rows.append(dict(scenario="S1", kind="observed", component="unreported_gap", gw=cal["smard"]["gap_gw"]))
    rows.append(dict(scenario="S1", kind="observed", component="load_plus_pumping", gw=cal["smard"]["load_gw"] + cal["smard"]["pumping_gw"]))
    sc_csv = pd.DataFrame(rows)
    sc_csv["label"] = sc_csv["scenario"].map({n: r["label"] for n, r in res.items()})
    sc_csv[["scenario", "component", "gw", "kind", "label"]].round(3).to_csv(OUT / "power_scenarios.csv", index=False)

    # ---- hindsight check on earlier Dunkelflaute evenings (BNetzA: market capacity left in the priciest hour)
    backtest = []
    for ts, bnetza in (("2024-11-06 17:00", 4.5), ("2024-12-12 17:00", 3.4)):
        t_ = pd.Timestamp(ts, tz=TZ); r_ = h.loc[t_]
        w_ = int(r_["winter"])
        ev_w = h[evening_mask(h, [w_])]
        gap_w = float(ev_w[ev_w["actual_residual_mw"] > STRESS_RESLOAD_MW]["gap_mw"].quantile(0.25)) / 1000
        tb = st["table"].set_index("component")
        avail = (tb.loc["lignite", "demo_p99_gw"] + tb.loc["hard_coal", "demo_p99_gw"]) * st["simult"] + tb.loc["gas", "demo_p99_gw"] \
            + tb.loc["other_conventional", "demo_p99_gw"] + tb.loc["biomass", "demo_p99_gw"] + tb.loc["hydro", "stress_hours_median_gw"] \
            + tb.loc["pumped_storage", "demo_p99_gw"] + tb.loc["other_renewable", "stress_hours_median_gw"] + float(r_["wind_mw"]) / 1000 + gap_w \
            + float(r_["net_import_mw"]) / 1000
        backtest.append(dict(hour=ts, load_gw=round(float(r_["actual_load_mw"]) / 1000, 2), wind_gw=round(float(r_["wind_mw"]) / 1000, 2),
                             net_import_gw=round(float(r_["net_import_mw"]) / 1000, 2), unreported_gw=round(gap_w, 2),
                             model_margin_market_gw=round(avail - float(r_["actual_load_mw"]) / 1000, 2), bnetza_market_capacity_left_gw=bnetza))

    # ---- S1 sanity: available must not be below what ran
    s1 = res["S1"]["components"]; s1_obs = cal["smard"]["generation_by_source_gw"]
    s1_check = {k: dict(observed=round(s1_obs[k], 2), available=round(s1[k], 2)) for k in ["lignite", "hard_coal", "gas", "other_conventional", "biomass", "hydro", "pumped_storage"]}
    s1_check["wind"] = dict(observed=round(s1_obs["wind_onshore"] + s1_obs["wind_offshore"], 2), available=round(s1["wind"], 2))

    # ---- sensitivities
    sens = {}
    for n, sc in SCENARIOS.items():
        base = res[n]["margin_with_reserve_gw"]
        s_n = {}
        for p, vals in SENSITIVITIES.items():
            if p == "gas_shortage_gw" and sc["gas"] != "shortage":
                continue
            for v in vals:
                r = compute_scenario(n, sc, st, pt, obs, {p: v})
                s_n[f"{p}={v}"] = round(r["margin_with_reserve_gw"], 2)
        s_n["base"] = round(base, 2)
        sens[n] = s_n

    # ---- gas energy view
    gm = gas_consumption_model(d["gasc"], d["temp"])
    store_twh = float(d["stor"]["storage_twh"].iloc[-1]); store_date = str(d["stor"].index[-1].date())
    obs_days = d["gasc"].loc["2026-11-30":"2026-12-06"]
    withdrawal = float(-d["stor"]["net_injection_gwh_d"].dropna().iloc[-1])   # GWh/day net withdrawal on the last storage day
    gas_rows = []
    for n, r in res.items():
        sc = SCENARIOS[n]
        gas_evening = r["components"]["gas"]
        if n == "S1":
            gas_mean = obs["dunkelflaute"]["gas_mean_gw"]            # observed daily mean in the 30 Nov - 6 Dec Dunkelflaute week
            cons = float(obs_days["total_gwh"].mean())
            cons_note = "observed mean 30 Nov-6 Dec (THE)"
            gas_max = gas_evening
        else:
            ratio = 1.0 if sc["gas"] == "shortage" else gas_ratio
            gas_mean = gas_evening * ratio
            gas_max = gas_evening
            cons = gm["predict"](sc["temp"]); cons_note = f"quadratic fit at {sc['temp']} C, weekday, 2026/27 level"
        th_day = gas_mean * 24 / GAS_EFFICIENCY               # GWh_th per day
        th_day_max = gas_max * 24 / GAS_EFFICIENCY
        gas_rows.append(dict(scenario=n, gas_power_mean_gw=round(gas_mean, 2), gas_gwh_thermal_per_day=round(th_day), gas_gwh_thermal_per_day_if_at_cap_24h=round(th_day_max),
                             german_gas_consumption_gwh_per_day=round(cons), share_of_daily_consumption_pct=round(100 * th_day / cons, 1),
                             share_if_at_cap_24h_pct=round(100 * th_day_max / cons, 1),
                             five_day_twh=round(DUNKELFLAUTE_DAYS * th_day / 1000, 2),
                             five_day_pct_of_storage=round(100 * DUNKELFLAUTE_DAYS * th_day / 1000 / store_twh, 1),
                             pct_of_last_storage_withdrawal=round(100 * th_day / withdrawal, 1), consumption_basis=cons_note))
    gas_df = pd.DataFrame(gas_rows)
    gas_df.to_csv(OUT / "power_gas_energy.csv", index=False)

    # ---- 4 statistics
    sh = stress_hours(h); sh.to_csv(OUT / "power_winter_stress_hours.csv", index=False)
    days, wsum = resload_by_winter(d["daily"])
    days.to_csv(OUT / "power_resload_by_winter.csv", index=False)
    wsum.to_csv(OUT / "power_resload_by_winter_summary.csv", index=False)

    # ---- 15-minute facts quoted in the brief, verified from the data
    e15 = d["ec15"]
    facts = dict(peak_load_15min_gw=float(e15["load_mw"].max()) / 1000, peak_load_15min_time=str(e15["load_mw"].idxmax()),
                 max_residual_load_15min_gw=float(e15["residual_load_mw"].max()) / 1000, max_residual_time=str(e15["residual_load_mw"].idxmax()),
                 price_max_eur_mwh=float(pd.read_csv(DATA / "ec_price_dayahead.csv")["price_dayahead_eur_mwh"].max()),
                 net_import_max_15min_gw=float(d["cb15"]["phys_total_net_import_mw"].max()) / 1000,
                 net_import_max_commercial_15min_gw=float(d["cb15"]["comm_total_net_import_mw"].max()) / 1000)

    # ---- assumptions
    assume("battery_dispatch_gw", BATTERY_DISPATCH_GW, "Market-dispatchable battery power for 2-3 h in the evening. Installed 23.2 GW/36.6 GWh (Energy-Charts) is mostly home storage, which sits behind the meter and is already inside measured load; no data on large-scale units. Batteries are not reported in SMARD generation, so their output is part of the calibrated gap and is shown as a separate component carved out of it.")
    assume("netzreserve_callable_share", NETZRESERVE_CALLABLE_SHARE, "Share of the 4.742 GW domestic Netzreserve (Bundesnetzagentur) that can be fired within hours. Fuel split and start-up times not found. Netzreserve plants are redispatch plants; using them for adequacy needs a TSO decision.")
    assume("imports_demonstrated_gw", round(st["imports"]["max_gw"], 2), "Highest physical net import in winter weekday evenings of the last three winters (SMARD). An upper bound: it happened when neighbours had surplus. In the 59 h Dunkelflaute the maximum was 12.6 GW.", "data")
    assume("imports_constrained_gw", IMPORT_CONSTRAINED_GW, "S4/S6: neighbours also short (cold spell across Europe, French nuclear output). Chosen value, no neighbour model.")
    assume("unreported_supply_gw", round(st["gap"]["w2026_stress_p25_gw"], 2), "Calibrated gap: grid load minus reported generation minus net imports, 25th percentile of 2026/27 stress evenings (residual load > 60 GW). Treated as real supply that SMARD does not report (industrial self-supply, embedded CHP, small units and large-scale batteries). It has an evening profile, rises when wind is low and grew from 2.2 GW (2023/24) to 5.5 GW (2026/27) on average, so it is uncertain by about +-1.5 GW. The battery assumption is carved out of it, not added to it.", "calibrated")
    assume("gas_shortage_gw", GAS_SHORTAGE_GW, f"Gas-fired output left in S5/S6: heat-led floor ({st['gas_floor_gw']:.1f} GW, 5th percentile of winter hourly gas output, data) x {GAS_CHP_PROTECTED_SHARE} protected-heat share (assumption) + {GAS_SYSTEM_RELEVANT_GW} GW system-relevant plants (assumption; section 13f list not read).")
    assume("gas_unreported_share", GAS_UNREPORTED_SHARE, "Share of the unreported supply that burns gas (industrial CHP, not protected) and is cut in a shortage.")
    assume("gas_efficiency", GAS_EFFICIENCY, "Electric efficiency of the gas fleet for converting output to gas demand; Bundesnetzagentur 2025: 60.6 TWh_el, own estimate about 120 TWh gas (about 0.5).")
    assume("cold_derate", 0.0, "No extra thermal derating in extreme cold in the base case (no data below -6 C since 2022); sensitivity 5 %.")
    assume("hydro_weather", "stress-hour median", "Hydro (run-of-river and reservoir) uses the median of stress evenings, not the P99, because river flow is weather dependent.")
    assume("simultaneity_factor", round(st["simult"], 3), f"Coal block (lignite, hard coal): joint P99 {st['joint_p99']:.1f} GW divided by the sum of single P99s {st['sum_p99']:.1f} GW; applied to those two because their single maxima occur in different hours and winters. Gas gets no haircut: it ran at its maximum in almost every stress hour.", "data")
    assume("thin_margin_gw", THIN_MARGIN_GW, "Reference incident of the continental European grid (3 GW outage); a margin below it means no operating reserve is left. Commonly cited figure, not derived here.")
    assume("temperature_extrapolation", "below -6 C", "Peak-load slope is estimated on days down to -8.5 C (few days below -4 C); -10 and -12 C are extrapolations.")
    assume("load_basis", "SMARD grid load, hourly mean", "Scenario loads are hourly means of SMARD grid load. 15-minute peaks are higher by the factor in power_summary.json (peak_uplift_15min).")
    assume("no_load_response", "none", "No demand response, no industrial load curtailment, no voltage reduction and no emergency imports beyond the import cases. In a gas shortage the same order that cuts gas plants would also cut industrial gas demand and probably industrial power demand; that is not modelled.")

    # ---- summary json
    def rnd(o):
        if isinstance(o, dict):
            return {k: rnd(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [rnd(v) for v in o]
        if isinstance(o, (float, np.floating)):
            return None if np.isnan(o) else round(float(o), 3)
        if isinstance(o, (np.integer,)):
            return int(o)
        return o

    summary = dict(
        as_of="2026-12-08",
        peak_vs_temperature=dict(slope_gw_per_K=pt["slope"], slope_se_cluster=pt["slope_se"], residual_sd_gw=pt["resid_sd"], r2=pt["r2"], n_days=pt["n"],
                                 spec="daily hourly-peak load [GW] ~ winter level (dummy per winter) + weekday + daily mean temperature; winter weekdays Nov-Feb 2017/18-2026/27, Christmas weeks excluded",
                                 expected_peak_2026_27_gw=pt["pred_rows"], robustness=pt["robustness"], level_at_0C_by_winter_gw=pt["level_at_0C"],
                                 level_trend_gw_per_year_2022_2025=pt["level_trend_gw_per_year_2022_2025"], check_vs_7_dec=pt["check"], month_effects_gw_vs_january=pt["month_effects_gw_vs_january"],
                                 peak_uplift_15min=uplift),
        stack=dict(demonstrated=tab.set_index("component").to_dict("index"), simultaneity_factor=st["simult"], wind=st["wind"], imports=st["imports"],
                   gap=st["gap"], gas_heat_led_floor_gw=st["gas_floor_gw"], netzreserve_domestic_gw=NETZRESERVE_DOMESTIC_GW,
                   n_evening_hours=st["n_evening_hours"], n_stress_hours=st["n_stress_hours"]),
        observed_dunkelflaute=obs, calibration_dec3=cal, s1_observed_vs_available_gw=s1_check, backtest_earlier_dunkelflaute=backtest, facts_check=facts,
        scenarios={n: dict(label=r["label"], temp_c=r["temp_c"], peak_load_gw=r["load_gw"], peak_load_p90_gw=r["load_p90_gw"],
                           available_market_gw=r["supply_market_gw"], netzreserve_callable_gw=r["reserve_callable_gw"],
                           margin_market_gw=r["margin_market_gw"], margin_with_reserve_gw=r["margin_with_reserve_gw"],
                           margin_with_reserve_p90_load_gw=r["margin_with_reserve_p90_load_gw"], shortfall_gw=r["shortfall_gw"],
                           verdict=r["verdict"], verdict_p90_load=r["verdict_p90_load"], gas_needed_to_balance_gw=r["gas_needed_to_balance_gw"],
                           components=r["components"]) for n, r in res.items()},
        sensitivities_margin_with_reserve_gw=sens,
        gas_energy=gas_df.to_dict("records"),
        gas_context=dict(storage_twh=store_twh, storage_date=store_date, last_net_withdrawal_gwh_per_day=withdrawal, consumption_fit_r2=gm["r2"], consumption_fit_r2_linear=gm["r2_linear"],
                         coldest_day_in_fit_C=gm["coldest_in_fit"], max_observed_daily_gwh=gm["max_observed_gwh"],
                         linear_prediction_minus10_gwh=gm["linear_pred_minus10"],
                         note="THE total_gwh sums to about 860 TWh per year, i.e. it includes gas for power; share is therefore gas-for-power divided by total."),
        winter_stress_hours=sh.to_dict("records"),
        resload_by_winter=wsum.to_dict("records"),
        frequency=frequency_line(d["freq"]),
        assumptions=ASSUMPTIONS,
    )
    (OUT / "power_summary.json").write_text(json.dumps(rnd(summary), indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- console report
    print(f"Peak vs temperature: slope {pt['slope']:.3f} GW/K (se {pt['slope_se']:.3f}), sd {pt['resid_sd']:.2f} GW, R2 {pt['r2']:.2f}, n={pt['n']}")
    print(pd.DataFrame(pt["pred_rows"]).to_string(index=False))
    print("check 7 Dec:", pt["check"], "| 15-min uplift", round(uplift, 4))
    print("\nStack table:\n", tab[["component", "installed_gw", "demo_p99_gw", "observed_max_gw", "stress_hours_median_gw"]].to_string(index=False))
    print("simultaneity", round(st["simult"], 3), "| wind", {k: round(v, 2) for k, v in st["wind"].items()}, "| imports", {k: round(v, 2) for k, v in st["imports"].items()})
    print("gap", st["gap"], "| gas floor", round(st["gas_floor_gw"], 2), "-> shortage gas", GAS_SHORTAGE_GW)
    print("\nCalibration 3 Dec 17:00:", json.dumps(cal, indent=1))
    print("\nScenarios:")
    for n, r in res.items():
        print(f"{n}: load {r['load_gw']:.1f} (P90 {r['load_p90_gw']:.1f}) supply {r['supply_market_gw']:.1f} margin {r['margin_market_gw']:+.1f} "
              f"with reserve {r['margin_with_reserve_gw']:+.1f} P90 {r['margin_with_reserve_p90_load_gw']:+.1f} -> {r['verdict']}; gas to balance {r['gas_needed_to_balance_gw']:.1f}")
    print("\nBacktest:", [{k: (float(v) if hasattr(v, "dtype") else v) for k, v in b.items()} for b in backtest])
    print("\nSensitivities:", json.dumps(sens, indent=0))
    print("\nGas energy:\n", gas_df.to_string(index=False))
    print("\nStress hours:\n", sh.to_string(index=False))
    print("\nResload by winter:\n", wsum.to_string(index=False))
    print("\nFacts check:", facts)
    print(frequency_line(d["freq"]))


if __name__ == "__main__":
    main()
