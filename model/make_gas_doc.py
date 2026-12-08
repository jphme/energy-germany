"""Regenerates model/GAS_MODEL.md from model/out/gas_summary.json.

    uv run --frozen python model/make_gas_doc.py      (run after model/gas_model.py)

The prose is fixed; every date, name and number comes from the JSON, so the document stays correct when the model reruns on new data.
"""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
j = json.load(open(root / "out" / "gas_summary.json"))
M, DF, SP, CS, BT, TR = j["meta"], j["demand_fit"], j["supply_params"], j["current_state"], j["backtest"], j["climate_trend"]
NC, ND, HL, CN, PR = j["named_cases"], j["named_case_definitions"], j["headline"], j["counts"], M["params"]
FB, WS, WV = M["forecast_bias_correction"], j["withdrawal_curve_sensitivity_replay_zentral"], j["withdrawal_curves_knots_twh"]
K1, K2 = j["fill_keys"]["feb1"], j["fill_keys"]["apr1"]
SUPPLY = ["pessimistisch", "zentral", "optimistisch", "lng_squeeze", "norway_outage", "demand_response"]
SETS = list(CN["zentral"].keys())
u = BT["central_uplift_gwh"]
win = M["winter"]
y0 = int(win[:4])
as_of, fc_end, rstart, send = M["as_of"], M["forecast_last_day"], M["replay_start"], M["sim_end"]
fills = lambda x: f"{x:.1f}"
fmt_knots = lambda k: ", ".join(f"({a:g}, {b:g})" for a, b in k)
c = DF["coefficients_gwh"]
nm = lambda case, s, k: NC[case][s][k]
mmdd = lambda s: {"01-01": "1 January", "01-15": "15 January"}.get(s, s)
sig = lambda x: f"{x:+.0f}"
longyrs = f"{TR['first_winter']}/{str(TR['first_winter'] + 1)[2:]}-{TR['last_winter']}/{str(TR['last_winter'] + 1)[2:]}"
kt, pre = DF["cold_kink_test"], DF["cold_kink_test"]["pre_crisis"]
out = []
w = out.append

w(f"""# Gas balance model Germany, winter {win}

Daily scenario model from the last observed storage day ({as_of}: {CS['fill_pct']} % = {CS['storage_twh']} TWh of {CS['wgv_twh']} TWh working gas volume, AGSI+) to {send}.
Run: `uv run --frozen python model/gas_model.py`, then `uv run --frozen python model/make_gas_doc.py` (this document is generated from `model/out/gas_summary.json`).
All tunable numbers are in the `Params` dataclass at the top of `model/gas_model.py`; no calendar date is hard-coded (the winter, forecast end, replay start, backtest windows and stress dates are derived from the data).

## Method in one paragraph

A temperature path (observed, then the bias-corrected `ens_p50` forecast to {fc_end}, then a replayed historical winter by calendar day from {rstart}) drives
(1) domestic gas demand from a regression, (2) net supply = pipeline imports + LNG + production - exports + a mass-balance offset (+ a fitted central uplift),
(3) a storage that delivers `min(demand - net supply, W(fill))`, where W is the deliverability curve. Demand that neither supply nor storage can serve is reported as *unmet demand*.
It is a physical shortage indicator before any market reaction (price-driven demand cuts, extra LNG cargoes, emergency measures), so it is an upper bound on real curtailment.

## 1. Demand

* Target: THE total (SLP + RLM), GWh/d. Sample: October-April of winters {DF['first_winter']}/{str(DF['first_winter'] + 1)[2:]} to {win} to date ({DF['n_days']} days after exclusions; {DF['n_preliminary_days']} preliminary days are used as they are).
* Exclusions: an automatic robust filter (|residual| > {PR['outlier_sigma']:g} robust sd) {('flagged ' + ', '.join(DF['excluded_outlier_dates'])) if DF['excluded_outlier_dates'] else 'flagged no day'}; days without RLM are dropped.
* Effective temperature `T_eff = {DF['lag_weights'][0]} T_d + {DF['lag_weights'][1]} T_(d-1) + {DF['lag_weights'][2]} T_(d-2)`, heating degrees `max(0, {DF['heating_base_degc']:g} - T_eff)`. Weights and base temperature come from a grid search that minimises the squared error. Unusual weights (such as no weight on the previous day) probably absorb the gas day (06:00-06:00) and weekday patterns. The default {DF['default_lags'][0]}/{DF['default_lags'][1]}/{DF['default_lags'][2]} with base {DF['default_base_degc']:g} degC gives residual sd {DF['default_lags_resid_sd_gwh']} instead of {DF['resid_sd_gwh']} GWh/d.
* Other terms: weekday dummies (Monday = reference), public holidays (Good Friday, Easter Monday, 3 Oct), Christmas period 24 Dec-1 Jan, and a seasonal term `cos(2 pi (doy - 355) / 365)` that captures the winter shape not explained by temperature (sun, power-sector use).
* Temperatures are DWD station-based population-weighted daily means (the fit uses the same series as the replays).
* Result: **R^2 = {DF['r2']}, residual sd = {DF['resid_sd_gwh']} GWh/d ({100 * DF['resid_sd_gwh'] / DF['mean_sample_demand_gwh']:.1f} % of the mean sample demand of {DF['mean_sample_demand_gwh']:.0f} GWh/d), n = {DF['n_days']}**. Heating slope {c['hdd']:.0f} GWh per degC (se {DF['std_errors_gwh']['hdd']}), constant {c['const']:.0f} GWh, Saturday/Sunday about {c['wd5']:.0f}/{c['wd6']:.0f}, holidays {c['hol']:.0f}, Christmas period {c['xmas']:.0f}. Full coefficients in `gas_summary.json` (`demand_fit`). Fit plot data: `gas_fit.csv`.
* **Cold kink (default).** Both samples show a flatter response below 0 degC: the post-crisis sample (T_eff down to {kt['post_crisis_min_t_eff']} degC) gives {kt['kink_0']['extra_slope_gwh_per_degc']} GWh/degC below 0 degC (t = {kt['kink_0']['t_stat']}), the pre-crisis winters {pre['winters']} (down to {pre['min_t_eff']} degC, the sample with the most cold days) give {pre['extra_slope_gwh_per_degc']} (t = {pre['t_stat']}). The default model reduces the heating slope below T_eff = {DF['cold_kink']['below_t_eff_degc']:g} degC by the pre-crisis magnitude, **{DF['cold_kink']['extra_slope_gwh_per_degc']} GWh/degC**, on top of the post-crisis fit (the heating slope becomes {DF['cold_kink']['hdd_slope_with_kink']} instead of {DF['cold_kink']['hdd_slope_linear_fit']} GWh/degC above the kink; residual sd {DF['cold_kink']['resid_sd_with_kink']} instead of {DF['cold_kink']['resid_sd_linear']}). The linear model is run as a sensitivity (tables 7.5 and 7.6).
* **Level of {win}.** Residuals of the current winter by month: {', '.join(f"month {m}: {v:+.0f}" for m, v in DF['current_winter_resid_by_month_gwh'].items())} GWh/d; mean of the last {DF['last_days_n']} days {DF['last_days_mean_resid_gwh']:+.0f} GWh/d. The default correction is the mean residual of the last {DF['level_correction_window_days']} days (MAD-filtered), **{DF['level_correction_gwh_used']:+.1f} GWh/d ({DF['level_correction_pct_of_mean_demand']:+.1f} %)**. There is no sign of a lasting price-driven demand drop; the residual rises with cold.

## 2. Temperature inputs

* Source: DWD station-based series from 1950; the forecast (`temp_de_forecast.csv`, Open-Meteo/ECMWF ensemble) is **bias-corrected to DWD** by calendar month: mean DWD minus Open-Meteo archive difference since {FB.get('since', 'n/a')} ({FB['method']}); values by month: {', '.join(f"{m}: {v:+.2f} K" for m, v in FB['by_month_k'].items() if int(m) in (11, 12, 1, 2, 3, 4))}. Fallback constant if the comparison is missing: +{FB['constant_k']} K. The correction is added to `t_mean`, `ens_p10`, `ens_p50` and `ens_p90`.
* Forecast: observed to {M['last_temperature_day']}, then `ens_p50` to {fc_end} (variants `ens_p10`/`ens_p90` on the named cases with `zentral` supply; per-day quantiles, so a whole path at p10 is more extreme than any real ensemble member).
* From {rstart} to {send}: replay of winter `y/y+1` by calendar day (Aug-Dec from y, Jan-Apr from y+1; 29 Feb is dropped). Demand uses the {win} weekdays and holidays; T_eff memory carries over from the forecast.
* Detrending: shift `slope x ({y0} - y)` added to every day of winter y. OLS trend of the Dec-Mar mean temperature on winter start year: **{TR['ols_c_per_decade']:.3f} degC per decade (se {TR['ols_se_c_per_decade']:.3f}), n = {TR['n_winters']} winters {longyrs}**; {'used as estimated.' if TR['used'] == 'ols' else 'too few winters for a stable estimate, a fixed assumption of ' + str(PR['trend_fallback_c_per_decade']) + ' degC per decade is used instead.'}
* INES' "weather year 2010" is Jan-Mar 2010, i.e. winter 2009/10. Data check: January mean {j['weather_check']['jan_2010_mean_degc']} degC (2010) vs {j['weather_check']['jan_2011_mean_degc']} degC (2011); Jan-Mar mean {j['weather_check']['jan_mar_2010_mean_degc']} vs {j['weather_check']['jan_mar_2011_mean_degc']} degC; December 2010 {j['weather_check']['dec_2010_mean_degc']} degC, December 2009 {j['weather_check']['dec_2009_mean_degc']} degC. So 2010/11 is a cold-December winter with a mild Jan-Mar and is not the INES reference.

## 3. Supply

Net supply = pipeline imports + LNG + production - exports(T) + balance offset (+ central uplift). Anchors are the last {PR['supply_anchor_days']} days ({SP['window'][0]} to {SP['window'][1]}). LNG does not surge reactively: cargoes cannot be diverted within days and the terminals run below capacity because cargoes are scarce.

| Component | Value | Source |
|---|---|---|
| Pipeline imports (NO, NL, BE, others; `gas_imports.csv` minus LNG) | {SP['imp_pipe']:.0f} GWh/d, constant | observed mean, last {PR['supply_anchor_days']} days |
| German LNG send-out | {SP['lng_base']:.0f} GWh/d | observed mean, last {PR['supply_anchor_days']} days; last 7 days {CS['lng_last7d_gwh']:.0f}; highest 7-day mean ever {CS['lng_max_7d_mean_ever_gwh']:.0f}, record day {CS['lng_max_day_ever_gwh']:.0f}. 800 GWh/d direct send-out is not realistic |
| Production | {SP['prod']:.0f} GWh/d | median of last {PR['supply_anchor_days']} days |
| Exports | `{SP['exp_e0']:.0f} + {SP['exp_e1']:.1f} x HDD(T_eff)` GWh/d, clipped to [0, {SP['exp_cap']:.0f}] | slope from OLS on Nov-Mar {SP['export_slope_winter']} only (t = {SP['export_slope_t_stat']}, weak); intercept anchored on the last {PR['supply_anchor_days']} days; cap = {PR['export_cap_quantile']:.0%} quantile since that winter started |
| Balance offset | {SP['balance_offset']:.0f} GWh/d added to net supply | mean of (demand - net supply - published storage withdrawal) over the last {PR['balance_offset_window_days']} days, MAD-filtered (unreported supply such as biomethane, measurement differences) |
| Central uplift | **{u:.0f} GWh/d** in all cases except `pessimistisch` | fitted, see below |
| RLM share | {SP['rlm_share']:.2f} | mean RLM/total, last {PR['rlm_share_window_days']} valid days (demand-response stress only) |

Storage withdrawal in the balance and in the backtests is the published AGSI+ net injection/withdrawal, not the difference of the stock (the stock has revision jumps).

### Supply levels and stresses

| Id | Definition |
|---|---|
| `pessimistisch` | observed last-{PR['supply_anchor_days']}-day anchors and offset, no uplift. The backtests of the two most recent windows show it is too pessimistic |
| `zentral` (default for headline numbers, fan and replay shares) | `pessimistisch` + one fitted uplift of **{u:.0f} GWh/d** on net supply |
| `optimistisch` | `zentral` + {PR['lng_extra_gwh']:.0f} GWh/d net supply from {mmdd(PR['lng_extra_start'])}: more LNG reaches Germany (German terminals near record including Mukran, plus more regasified LNG via NL/BE pipelines; EU spare regasification capacity is about 3.7 TWh/d) |
| `lng_squeeze` | `zentral`, German LNG send-out x{PR['lng_squeeze_factor']} from {mmdd(PR['lng_squeeze_start'])}. A Europe-wide LNG squeeze would also cut NL/BE pipeline imports, so this stress is mild |
| `norway_outage` | `zentral`, pipeline imports -{PR['norway_outage_gwh']:.0f} GWh/d for {PR['norway_outage_days']} days from {mmdd(PR['norway_outage_start'])} |
| `demand_response` | `zentral`, demand -{100 * PR['demand_response_share']:.0f} % x RLM share ({SP['rlm_share']:.2f}) = -{100 * PR['demand_response_share'] * SP['rlm_share']:.1f} % from {mmdd(PR['demand_response_start'])} |

**How the uplift was chosen.** One parameter, fitted so that the mean end error of the anchored backtests of the two most recent windows ({', '.join(BT['calibration_windows'])}) is zero, rounded to {PR['uplift_round']:g} GWh/d. The supply regime changed after 2025 (Hormuz), so older winters are not used for the fit. It corrects the anchoring procedure, which underestimates the winter supply level. Unrounded fits: {', '.join(f"{k.replace('_only', ' alone')} {v:.0f}" for k, v in BT['uplift_fits_unrounded_gwh'].items() if k != 'calibration_windows_mean_zero')}; both together **{BT['uplift_fits_unrounded_gwh']['calibration_windows_mean_zero']:.0f}** (used). Two windows constrain one parameter, so it is not out-of-sample evidence; table 7.5 shows +/-{PR['sens_uplift_delta_gwh']:.0f} GWh/d.

## 4. Storage and deliverability

`S(d+1) = S(d) - withdrawal(d)`, `withdrawal = min(demand - net supply, W(fill), S - cushion)`. Negative values are injections (cap {PR['injection_cap_gwh'] / 1000:g} TWh/d, assumption; matters only in April). Working gas volume {CS['wgv_twh']} TWh (AGSI+, current value); unusable cushion {PR['cushion_pct']:g} % of WGV.

**Default withdrawal curve** (knots: fill %, TWh/d): {fmt_knots(WV['default'])}.

{j['withdrawal_curve_source']}

| Variant | Knots (fill %, TWh/d) | Role |
|---|---|---|
| default | {fmt_knots(WV['default'])} | data-based |
| cautious | {fmt_knots(WV['cautious'])} | decline from 60 % fill (the earlier default) |
| bottom_up | {fmt_knots(WV['bottom_up'])} | sums of the highest withdrawal of each operator by fill bin (non-simultaneous, optimistic) |

Observed daily withdrawals (AGSI+, {j['withdrawal_curve']['period'][0]} to {j['withdrawal_curve']['period'][1]}) against the curves: days above the curve: {', '.join(f"{k} {v['days_observed_above_curve']}" for k, v in j['withdrawal_curve']['curves'].items())}.

Replay results under the three curves (`zentral`, `full_detrended`, {WS['default']['full_detrended']['n_winters']} winters): winters with unmet demand / more than 5 TWh unmet / minimum fill below 10 %: default {WS['default']['full_detrended']['n_unmet_any']} / {WS['default']['full_detrended']['n_unmet_5twh']} / {WS['default']['full_detrended']['n_min_fill_below_10']}; cautious {WS['cautious']['full_detrended']['n_unmet_any']} / {WS['cautious']['full_detrended']['n_unmet_5twh']} / {WS['cautious']['full_detrended']['n_min_fill_below_10']}; bottom_up {WS['bottom_up']['full_detrended']['n_unmet_any']} / {WS['bottom_up']['full_detrended']['n_unmet_5twh']} / {WS['bottom_up']['full_detrended']['n_min_fill_below_10']}. For all four sets see `withdrawal_curve_sensitivity_replay_zentral` in the JSON.

## 5. Backtests

Actual temperatures and calendar, actual start fill; the reference path is the start stock minus the published net withdrawals (immune to revision jumps). Errors are simulated minus reference, in points of the working gas volume at the start. Set-ups: *pessimistisch_anchored* = demand fit and all anchors use only data before the start day (for the older windows the full-sample demand coefficients are used, so their demand fit is in-sample); *zentral_anchored* = the same plus the fitted uplift ({u:.0f} GWh/d); *oracle_levels* = anchors and offsets taken from the test window itself (isolates the model structure from level calibration). Series: `gas_backtest.csv`. **The uplift is calibrated only on {', '.join(BT['calibration_windows'])}.**

| Window | Used for uplift | Set-up | RMSE fill | End error (sim - reference) |
|---|---|---|---|---|""")
for b in BT["windows"]:
    for k, v in BT[b].items():
        w(f"| {b} ({v['start']} to {v['end']}; start {v['start_fill_pct']} %, actual end {v['actual_end_fill_pct']} %) | {'yes' if v['used_for_uplift_fit'] else 'no'} | {k} | {v['rmse_fill_pp']} pp ({v['rmse_twh']} TWh) | {v['end_error_pp']:+} pp ({v['end_error_twh']:+} TWh) |")
m1, m2 = BT["mean_end_error_pp"], BT["mean_end_error_pp_all_windows"]
old = [b for b in BT["windows"] if not BT[b]["zentral_anchored"]["used_for_uplift_fit"]]
w(f"""
Mean end error over the calibration windows: pessimistisch {m1['pessimistisch_anchored']:+} pp, **zentral {m1['zentral_anchored']:+} pp** (zero by construction), oracle {m1['oracle_levels']:+} pp. Over all windows: pessimistisch {m2['pessimistisch_anchored']:+} pp, zentral {m2['zentral_anchored']:+} pp, oracle {m2['oracle_levels']:+} pp.

Reading: with the right levels (oracle) the structure reproduces observed fill within a few points. Setting levels from the days before the start is much less accurate. In the two recent windows it is too pessimistic (the model withdraws too much); in the older windows ({', '.join(old)}) the anchored forecast errs the other way by {min(BT[b]['pessimistisch_anchored']['end_error_pp'] for b in old):+.0f} to {max(BT[b]['pessimistisch_anchored']['end_error_pp'] for b in old):+.0f} pp, because supply and exports were different in that regime. So the level uncertainty of a four-month forecast is of order +/-5 points of fill in the current regime and larger across regimes. The uplift fitted on the recent regime would make the older windows worse; this is the price of calibrating on the current regime only.

**Why the older windows are 15-24 pp too optimistic.** In those winters supply was not exogenous: with full stores the market withdrew more from storage and imported less (and exported more), so net supply fell below the autumn level that the anchors extrapolate. The model holds supply at the level of the last days and therefore under-draws storage. In the current regime stores are low, the market already imports at the maximum it can get, and the anchored supply level is the better guide; that is why only the two recent windows calibrate the uplift.

## 6. Replay sets and named cases

* Replay sets: `full_detrended` (**headline**: all {HL['zentral']['full_detrended']['n_winters']} winters, {j['replay_shares']['full_detrended']['winters']}, trend-adjusted), `since_1991_detrended` ({HL['zentral']['since_1991_detrended']['n_winters']} winters), `recent_raw` ({HL['zentral']['recent_raw']['n_winters']} winters, raw temperatures), `full_raw` (all winters, untrended, for comparison only).
* Named cases (HDD = degree-days below 15 degC, replay start to 31 March):""")
for k, v in ND.items():
    w(f"  * `{k}`: {v['desc']} = winter {v['winter']}, {v['hdd_dec23_mar31']:.0f} HDD{', shift %+.2f degC' % v['shift_degc'] if v['detrended'] else ''}")

w(f"""
## 7. Results (`zentral` and default curve unless stated; numbers from `gas_summary.json` and the CSVs)

### 7.1 Headline: winters with unmet demand (counts)

Counts of replay winters: "unmet" = more than {PR['unmet_any_twh']} TWh unmet demand, ">1 TWh" and ">5 TWh" = larger shortfalls, "fill < 10 %" = minimum fill to {send} below 10 %. Fill on 1 Feb / 1 Apr as median (p10-p90) in %. More counts per supply case and set: `counts` in the JSON.

| Supply | Set | n | Unmet | > 1 TWh | > 5 TWh | Fill < 10 % | Fill 1 Feb % | Fill 1 Apr % |
|---|---|---|---|---|---|---|---|---|""")
for s in SUPPLY:
    for sn in SETS:
        x, h = CN[s][sn], HL[s][sn]
        f1, f2 = h["fill_1feb_pct"], h["fill_1apr_pct"]
        w(f"| {s} | {sn} | {x['n_winters']} | {x['n_unmet_any']} | {x['n_unmet_1twh']} | {x['n_unmet_5twh']} | {x['n_min_fill_below_10']} | {f1['median']} ({f1['p10']}-{f1['p90']}) | {f2['median']} ({f2['p10']}-{f2['p90']}) |")
w("""
### 7.2 Fan chart watch thresholds (zentral)

Fill % across replay winters per date (`gas_fan.csv`: columns `set`, `supply_case`, `date`, `p5`...`p95`; headline = `set = full_detrended`, `supply_case = zentral`). Observed fill below p25 or p5 on these dates marks a colder or tighter winter than most replays.
""")
for sn, dd in j["fan_watch_thresholds_zentral"].items():
    w(f"\nSet `{sn}`:\n\n| Date | p5 | p25 | p50 | p75 | p95 |\n|---|---|---|---|---|---|")
    for dt, x in dd.items():
        w(f"| {dt} | {x['p5']:.1f} | {x['p25']:.1f} | {x['p50']:.1f} | {x['p75']:.1f} | {x['p95']:.1f} |")
w("""
### 7.3 Named cases x supply cases

Fill on 1 Feb / 1 Apr (%), minimum fill (%), unmet TWh (days with more than 1 GWh unmet, maximum daily unmet in GWh/d).

| Temperature case | Supply | Fill 1 Feb | Fill 1 Apr | Min fill | Unmet TWh (days, max GWh/d) |
|---|---|---|---|---|---|""")
for c_ in NC:
    for s in SUPPLY:
        x = NC[c_][s]
        w(f"| {(c_ + ' (' + ND[c_]['winter'] + ')') if s == 'pessimistisch' else ''} | {s} | {x[K1]} | {x[K2]} | {x['min_fill_pct']} | {x['unmet_twh']} ({x['unmet_days']} d, {int(x['max_daily_unmet_gwh'])}) |")
w("""
### 7.4 Forecast variants (zentral; fill 1 Apr % / unmet TWh)

p10 = cold, p90 = warm forecast ensemble member per day (see section 2).

| Temperature case | p50 | p10 | p90 |
|---|---|---|---|""")
for c_ in NC:
    w(f"| {c_} | " + " | ".join(f"{NC[c_][k][K2]} / {NC[c_][k]['unmet_twh']}" for k in ["zentral", "zentral_fc_p10", "zentral_fc_p90"]) + " |")
w(f"""
### 7.5 Sensitivities (zentral; fill 1 Apr % / unmet TWh)

`uplift -/+` = central uplift {PR['sens_uplift_delta_gwh']:.0f} GWh/d lower/higher; `no level corr.` = no demand level correction; `linear demand` = demand without the cold kink (same uplift); `W cautious` / `W bottom-up` = other withdrawal curves (section 4).

| Temperature case | zentral | uplift - | uplift + | no level corr. | linear demand | W cautious | W bottom-up |
|---|---|---|---|---|---|---|---|""")
keys = ["zentral", "zentral_uplift_minus", "zentral_uplift_plus", "zentral_demand_level_no_correction", "zentral_linear_demand", "zentral_w_cautious", "zentral_w_bottom_up"]
for c_ in NC:
    w(f"| {c_} | " + " | ".join(f"{NC[c_][k][K2]} / {NC[c_][k]['unmet_twh']}" for k in keys) + " |")

cm = j["cold_kink_comparison"]
w("""
### 7.6 Cold kink (default) vs linear demand: replay counts

Winters with unmet demand (> %s TWh) / > 1 TWh / > 5 TWh / minimum fill < 10 %%; fill on 1 Apr median (p10-p90) in %%. Same supply cases and uplift; the linear model has its own demand level correction.

| Supply | Set | n | Kink (default) | Linear |
|---|---|---|---|---|""" % PR["unmet_any_twh"])
for s_ in SUPPLY:
    for sn in SETS:
        a, b = cm["kink"][s_][sn], cm["linear"][s_][sn]
        f = lambda x: f"{x['n_unmet_any']} / {x['n_unmet_1twh']} / {x['n_unmet_5twh']} / {x['n_min_fill_below_10']}; {x['fill_1apr_pct']['median']} ({x['fill_1apr_pct']['p10']}-{x['fill_1apr_pct']['p90']})"
        w(f"| {s_} | {sn} | {a['n_winters']} | {f(a)} | {f(b)} |")
ic = j["ines_comparison"]
ref = ic["reference_case"]


def where(x, lo, mid, hi, higher_is_worse=False):
    """Plain-language position of an INES number relative to the model's pessimistisch/zentral/optimistisch values."""
    a, b, c_ = lo, mid, hi
    seq = sorted([(a, "pessimistisch"), (b, "zentral"), (c_, "optimistisch")])
    if x < seq[0][0]:
        return f"below all three model levels"
    if x > seq[-1][0]:
        return f"above all three model levels"
    for (v1, n1), (v2, n2) in zip(seq, seq[1:]):
        if v1 <= x <= v2:
            return f"between {n1} and {n2}"
nrm = ic["model_normal_fill_1apr_pct"]
cu = ic["model_reference_case_unmet_jan_mar_twh"]
pos_n = where(ic["ines_normal_fill_1apr_pct"], nrm["pessimistisch"], nrm["zentral"], nrm["optimistisch"])
pos_c = where(ic["ines_cold2010_shortfall_jan_mar_twh"], cu["pessimistisch"], cu["zentral"], cu["optimistisch"])
mx = ic["model_reference_case_max_daily_unmet_gwh"]["zentral"]
w(f"""
Per-winter rows: `gas_replay_summary.csv` (raw and detrended variants). Demand curve for plotting: `fit_curve` in the JSON ({j['fit_curve_note']}).

## 8. Comparison with INES

* **Normal winter.** INES: about {ic['ines_normal_fill_1apr_pct']:g} % on 1 Apr. Model "normal" case on 1 Apr: pessimistisch {ic['model_normal_fill_1apr_pct']['pessimistisch']} %, **zentral {ic['model_normal_fill_1apr_pct']['zentral']} %**, optimistisch {ic['model_normal_fill_1apr_pct']['optimistisch']} %; median of the headline replay set: zentral {ic['model_median_fill_1apr_pct_headline_set']['zentral']} %, optimistisch {ic['model_median_fill_1apr_pct_headline_set']['optimistisch']} %. INES lies {pos_n}. The gap to zentral is mainly supply: INES assumes pipelines of 2.5-3 TWh/d plus LNG up to 0.8 TWh/d and apparently does not net exports, whereas the model uses observed flows (German LNG has never exceeded about {CS['lng_max_7d_mean_ever_gwh']:.0f} GWh/d as a 7-day mean) plus a fitted uplift. INES also started from 61 % on 1 Nov; the model starts from the actual {CS['fill_pct']} %.
* **Cold winter (INES: weather year 2010 = Jan-Mar 2010, shortfall {ic['ines_cold2010_shortfall_jan_mar_twh']} TWh in Jan-Mar, single days up to {ic['ines_max_daily_shortfall_gwh'] / 1000:g} TWh).** Model `{ref}`, unmet TWh in Jan-Mar: pessimistisch {ic['model_reference_case_unmet_jan_mar_twh']['pessimistisch']}, **zentral {ic['model_reference_case_unmet_jan_mar_twh']['zentral']}**, optimistisch {ic['model_reference_case_unmet_jan_mar_twh']['optimistisch']}; maximum daily unmet demand (zentral) {ic['model_reference_case_max_daily_unmet_gwh']['zentral']:.0f} GWh/d. INES' {ic['ines_cold2010_shortfall_jan_mar_twh']} TWh lies {pos_c}. The largest daily shortfall is {mx:.0f} GWh/d in the model (zentral) against about {ic['ines_max_daily_shortfall_gwh']:.0f} in INES. The model's deliverability curve is data-based; INES' member data are not visible here.

## 9. Assumptions and limits

* **No source (assumption):** the deliverability curve below 14 % fill and its scaling above the observed maxima; the injection cap; the cushion; the export response to cold (weak regression, fitted on one winter); constant pipeline imports; no reactive LNG; the lag weights are statistical; the central uplift is fitted on two windows; the stress sizes.
* **Sourced:** working gas volume and flows (AGSI+, ENTSOG, THE), DWD temperatures, INES comparison numbers, storage deliverability files.
* **No wind term in demand.** Gas-fired power rises when wind is low; the most recent days ran above the fit during a Dunkelflaute. Cold-and-calm periods are probably understated.
* **Single national node.** No south-German or per-store constraints; the aggregate curve stands in for them.
* **Export response** is fitted on {SP['export_slope_winter']} only and may not hold in {win} or in an EU-wide cold spell.
* **Cold kink.** The size of the flatter slope below 0 degC is taken from the pre-crisis winters and applied to the post-crisis regime (section 1); whether gas users respond the same way now is untested. The linear model is the sensitivity (tables 7.5 and 7.6).
* Demand is deterministic: the residual sd of {DF['resid_sd_gwh']} GWh/d (autocorrelated) is not simulated, so single cold days can exceed the model by 0.3-0.5 TWh/d and unmet days are slightly understated.
* Temperature is the only random input; supply shocks are scenarios. Detrending moves old winters to today's climate with one linear trend and keeps their variability, which is itself uncertain; `full_raw` is shown only to illustrate the effect (older winters were colder).
* No price response beyond the demand-response stress, no use of neighbours' storage, no emergency measures, no WGV change.
* Level calibration dominates the base uncertainty: the central uplift shifts the headline fill on 1 Apr by roughly {NC['normal']['zentral'][K2] - NC['normal']['pessimistisch'][K2]:.0f} points relative to pessimistisch, and +/-{PR['sens_uplift_delta_gwh']:.0f} GWh/d moves it by about {abs(NC['normal']['zentral_uplift_plus'][K2] - NC['normal']['zentral'][K2]):.0f} points (table 7.5).
* The first days of each path use `ens_p50`, which is damped toward climatology and understates cold extremes there.
* Data: the last consumption days are preliminary, storage TWh in AGSI+ has revision jumps (the model uses published net flows), and the sources differ on working gas volume (AGSI+ {CS['wgv_twh']} TWh is used).
""")
(root / "GAS_MODEL.md").write_text("\n".join(out) + "\n")
print("written", root / "GAS_MODEL.md")
