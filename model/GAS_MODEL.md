# Gas balance model Germany, winter 2026/27

Daily scenario model from the last observed storage day (2026-12-06: 47.43 % = 117.33 TWh of 247.356 TWh working gas volume, AGSI+) to 2027-04-30.
Run: `uv run --frozen python model/gas_model.py`, then `uv run --frozen python model/make_gas_doc.py` (this document is generated from `model/out/gas_summary.json`).
All tunable numbers are in the `Params` dataclass at the top of `model/gas_model.py`; no calendar date is hard-coded (the winter, forecast end, replay start, backtest windows and stress dates are derived from the data).

## Method in one paragraph

A temperature path (observed, then the bias-corrected `ens_p50` forecast to 2026-12-22, then a replayed historical winter by calendar day from 2026-12-23) drives
(1) domestic gas demand from a regression, (2) net supply = pipeline imports + LNG + production - exports + a mass-balance offset (+ a fitted central uplift),
(3) a storage that delivers `min(demand - net supply, W(fill))`, where W is the deliverability curve. Demand that neither supply nor storage can serve is reported as *unmet demand*.
It is a physical shortage indicator before any market reaction (price-driven demand cuts, extra LNG cargoes, emergency measures), so it is an upper bound on real curtailment.

## 1. Demand

* Target: THE total (SLP + RLM), GWh/d. Sample: October-April of winters 2023/24 to 2026/27 to date (705 days after exclusions; 38 preliminary days are used as they are).
* Exclusions: an automatic robust filter (|residual| > 4 robust sd) flagged no day; days without RLM are dropped.
* Effective temperature `T_eff = 0.7 T_d + 0.0 T_(d-1) + 0.3 T_(d-2)`, heating degrees `max(0, 14 - T_eff)`. Weights and base temperature come from a grid search that minimises the squared error. Unusual weights (such as no weight on the previous day) probably absorb the gas day (06:00-06:00) and weekday patterns. The default 0.5/0.3/0.2 with base 15 degC gives residual sd 178.0 instead of 165.3 GWh/d.
* Other terms: weekday dummies (Monday = reference), public holidays (Good Friday, Easter Monday, 3 Oct), Christmas period 24 Dec-1 Jan, and a seasonal term `cos(2 pi (doy - 355) / 365)` that captures the winter shape not explained by temperature (sun, power-sector use).
* Temperatures are DWD station-based population-weighted daily means (the fit uses the same series as the replays).
* Result: **R^2 = 0.965, residual sd = 165.3 GWh/d (5.5 % of the mean sample demand of 3016 GWh/d), n = 705**. Heating slope 178 GWh per degC (se 1.71), constant 1709 GWh, Saturday/Sunday about -331/-335, holidays -281, Christmas period -494. Full coefficients in `gas_summary.json` (`demand_fit`). Fit plot data: `gas_fit.csv`.
* **Cold kink (default).** Both samples show a flatter response below 0 degC: the post-crisis sample (T_eff down to -4.9 degC) gives -47.7 GWh/degC below 0 degC (t = -3.67), the pre-crisis winters 2016/17-2021/22 (down to -8.0 degC, the sample with the most cold days) give -17.3 (t = -2.6). The default model reduces the heating slope below T_eff = 0 degC by the pre-crisis magnitude, **-17.3 GWh/degC**, on top of the post-crisis fit (the heating slope becomes 178.0 instead of 176.7 GWh/degC above the kink; residual sd 165.3 instead of 166.3). The linear model is run as a sensitivity (tables 7.5 and 7.6).
* **Level of 2026/27.** Residuals of the current winter by month: month 10: -96, month 11: -41, month 12: +135 GWh/d; mean of the last 6 days +130 GWh/d. The default correction is the mean residual of the last 42 days (MAD-filtered), **-7.4 GWh/d (-0.2 %)**. There is no sign of a lasting price-driven demand drop; the residual rises with cold.

## 2. Temperature inputs

* Source: DWD station-based series from 1950; the forecast (`temp_de_forecast.csv`, Open-Meteo/ECMWF ensemble) is **bias-corrected to DWD** by calendar month: mean DWD minus Open-Meteo archive difference since 2023-01-01 (monthly mean DWD - Open-Meteo archive); values by month: 1: +0.36 K, 2: +0.39 K, 3: +0.42 K, 4: +0.24 K, 11: +0.17 K, 12: +0.25 K. Fallback constant if the comparison is missing: +0.46 K. The correction is added to `t_mean`, `ens_p10`, `ens_p50` and `ens_p90`.
* Forecast: observed to 2026-12-07, then `ens_p50` to 2026-12-22 (variants `ens_p10`/`ens_p90` on the named cases with `zentral` supply; per-day quantiles, so a whole path at p10 is more extreme than any real ensemble member).
* From 2026-12-23 to 2027-04-30: replay of winter `y/y+1` by calendar day (Aug-Dec from y, Jan-Apr from y+1; 29 Feb is dropped). Demand uses the 2026/27 weekdays and holidays; T_eff memory carries over from the forecast.
* Detrending: shift `slope x (2026 - y)` added to every day of winter y. OLS trend of the Dec-Mar mean temperature on winter start year: **0.375 degC per decade (se 0.080), n = 76 winters 1950/51-2025/26**; used as estimated.
* INES' "weather year 2010" is Jan-Mar 2010, i.e. winter 2009/10. Data check: January mean -3.0 degC (2010) vs 1.96 degC (2011); Jan-Mar mean 0.94 vs 3.2 degC; December 2010 -2.96 degC, December 2009 1.09 degC. So 2010/11 is a cold-December winter with a mild Jan-Mar and is not the INES reference.

## 3. Supply

Net supply = pipeline imports + LNG + production - exports(T) + balance offset (+ central uplift). Anchors are the last 14 days (2026-11-23 to 2026-12-06). LNG does not surge reactively: cargoes cannot be diverted within days and the terminals run below capacity because cargoes are scarce.

| Component | Value | Source |
|---|---|---|
| Pipeline imports (NO, NL, BE, others; `gas_imports.csv` minus LNG) | 2737 GWh/d, constant | observed mean, last 14 days |
| German LNG send-out | 372 GWh/d | observed mean, last 14 days; last 7 days 440; highest 7-day mean ever 539, record day 544. 800 GWh/d direct send-out is not realistic |
| Production | 105 GWh/d | median of last 14 days |
| Exports | `357 + 10.4 x HDD(T_eff)` GWh/d, clipped to [0, 1098] | slope from OLS on Nov-Mar 2025/26 only (t = 3.79, weak); intercept anchored on the last 14 days; cap = 99% quantile since that winter started |
| Balance offset | 3 GWh/d added to net supply | mean of (demand - net supply - published storage withdrawal) over the last 42 days, MAD-filtered (unreported supply such as biomethane, measurement differences) |
| Central uplift | **120 GWh/d** in all cases except `pessimistisch` | fitted, see below |
| RLM share | 0.54 | mean RLM/total, last 28 valid days (demand-response stress only) |

Storage withdrawal in the balance and in the backtests is the published AGSI+ net injection/withdrawal, not the difference of the stock (the stock has revision jumps).

### Supply levels and stresses

| Id | Definition |
|---|---|
| `pessimistisch` | observed last-14-day anchors and offset, no uplift. The backtests of the two most recent windows show it is too pessimistic |
| `zentral` (default for headline numbers, fan and replay shares) | `pessimistisch` + one fitted uplift of **120 GWh/d** on net supply |
| `optimistisch` | `zentral` + 300 GWh/d net supply from 1 January: more LNG reaches Germany (German terminals near record including Mukran, plus more regasified LNG via NL/BE pipelines; EU spare regasification capacity is about 3.7 TWh/d) |
| `lng_squeeze` | `zentral`, German LNG send-out x0.5 from 1 January. A Europe-wide LNG squeeze would also cut NL/BE pipeline imports, so this stress is mild |
| `norway_outage` | `zentral`, pipeline imports -500 GWh/d for 21 days from 15 January |
| `demand_response` | `zentral`, demand -10 % x RLM share (0.54) = -5.4 % from 1 January |

**How the uplift was chosen.** One parameter, fitted so that the mean end error of the anchored backtests of the two most recent windows (bt_2025_26, bt_2026_27) is zero, rounded to 5 GWh/d. The supply regime changed after 2025 (Hormuz), so older winters are not used for the fit. It corrects the anchoring procedure, which underestimates the winter supply level. Unrounded fits: bt_2025_26 alone 84, bt_2026_27 alone 251; both together **122** (used). Two windows constrain one parameter, so it is not out-of-sample evidence; table 7.5 shows +/-80 GWh/d.

## 4. Storage and deliverability

`S(d+1) = S(d) - withdrawal(d)`, `withdrawal = min(demand - net supply, W(fill), S - cushion)`. Negative values are injections (cap 3 TWh/d, assumption; matters only in April). Working gas volume 247.356 TWh (AGSI+, current value); unusable cushion 2 % of WGV.

**Default withdrawal curve** (knots: fill %, TWh/d): (2, 0), (8, 1.1), (15, 2.2), (25, 3.7), (35, 5.5), (100, 5.5).

The model assumes that Germany's storages can deliver at most 5.5 TWh/d while they are at least 35 % full, falling to 3.7 TWh/d at 25 %, 2.2 at 15 %, 1.1 at 8 % and zero at 2 %. Evidence: the highest national withdrawal ever recorded is 4.00 TWh/d at 62 % fill (2014-03-13); between 20 and 30 % fill the record is 3.81 TWh/d and between 10 and 20 % fill 1.84 TWh/d; storage has never been emptier than 14 %, so the curve below that level is an extrapolation. Gas from caverns holds up as storages empty, gas from pore stores falls off, which is why capacity declines at low fill. Adding up the highest withdrawal each storage operator has ever reached gives about 5.6 TWh/d at 30-40 % fill, 3.7 at 20-30 %, 2.4 at 10-20 % and 1.1 below 10 %; those peaks did not happen on the same day, so this is an upper bound. The published technical withdrawal capacity (7.1 TWh/d) is far above anything observed and is not used. The curve lies above every observed daily withdrawal. Because observed withdrawals were limited by demand, the true capacity may be higher; a more cautious curve (decline from 60 % fill) and the bottom-up sums are run as sensitivities.

| Variant | Knots (fill %, TWh/d) | Role |
|---|---|---|
| default | (2, 0), (8, 1.1), (15, 2.2), (25, 3.7), (35, 5.5), (100, 5.5) | data-based |
| cautious | (2, 0), (10, 1), (60, 5.5), (100, 5.5) | decline from 60 % fill (the earlier default) |
| bottom_up | (2, 0), (5, 1.13), (15, 2.426), (25, 3.66), (35, 5.5), (100, 5.5) | sums of the highest withdrawal of each operator by fill bin (non-simultaneous, optimistic) |

Observed daily withdrawals (AGSI+, 2011-01-01 to 2026-12-06) against the curves: days above the curve: default 0, cautious 9, bottom_up 0.

Replay results under the three curves (`zentral`, `full_detrended`, 76 winters): winters with unmet demand / more than 5 TWh unmet / minimum fill below 10 %: default 17 / 11 / 24; cautious 29 / 13 / 21; bottom_up 11 / 11 / 24. For all four sets see `withdrawal_curve_sensitivity_replay_zentral` in the JSON.

## 5. Backtests

Actual temperatures and calendar, actual start fill; the reference path is the start stock minus the published net withdrawals (immune to revision jumps). Errors are simulated minus reference, in points of the working gas volume at the start. Set-ups: *pessimistisch_anchored* = demand fit and all anchors use only data before the start day (for the older windows the full-sample demand coefficients are used, so their demand fit is in-sample); *zentral_anchored* = the same plus the fitted uplift (120 GWh/d); *oracle_levels* = anchors and offsets taken from the test window itself (isolates the model structure from level calibration). Series: `gas_backtest.csv`. **The uplift is calibrated only on bt_2025_26, bt_2026_27.**

| Window | Used for uplift | Set-up | RMSE fill | End error (sim - reference) |
|---|---|---|---|---|
| bt_2023_24 (2023-12-01 to 2024-03-31; start 96.32 %, actual end 62.78 %) | no | pessimistisch_anchored | 6.69 pp (17.05 TWh) | +15.55 pp (+39.64 TWh) |
| bt_2023_24 (2023-12-01 to 2024-03-31; start 96.32 %, actual end 62.78 %) | no | zentral_anchored | 9.86 pp (25.13 TWh) | +21.29 pp (+54.28 TWh) |
| bt_2023_24 (2023-12-01 to 2024-03-31; start 96.32 %, actual end 62.78 %) | no | oracle_levels | 3.73 pp (9.52 TWh) | +0.14 pp (+0.35 TWh) |
| bt_2024_25 (2024-12-01 to 2025-03-31; start 90.91 %, actual end 28.69 %) | no | pessimistisch_anchored | 10.53 pp (26.47 TWh) | +17.7 pp (+44.53 TWh) |
| bt_2024_25 (2024-12-01 to 2025-03-31; start 90.91 %, actual end 28.69 %) | no | zentral_anchored | 13.8 pp (34.71 TWh) | +23.48 pp (+59.05 TWh) |
| bt_2024_25 (2024-12-01 to 2025-03-31; start 90.91 %, actual end 28.69 %) | no | oracle_levels | 2.64 pp (6.65 TWh) | +0.85 pp (+2.13 TWh) |
| bt_2025_26 (2025-12-01 to 2026-03-31; start 67.13 %, actual end 22.21 %) | yes | pessimistisch_anchored | 1.31 pp (3.3 TWh) | -4.03 pp (-10.12 TWh) |
| bt_2025_26 (2025-12-01 to 2026-03-31; start 67.13 %, actual end 22.21 %) | yes | zentral_anchored | 3.02 pp (7.58 TWh) | +1.75 pp (+4.4 TWh) |
| bt_2025_26 (2025-12-01 to 2026-03-31; start 67.13 %, actual end 22.21 %) | yes | oracle_levels | 1.95 pp (4.89 TWh) | -0.03 pp (-0.07 TWh) |
| bt_2026_27 (2026-11-01 to 2026-12-06; start 61.0 %, actual end 47.43 %) | yes | pessimistisch_anchored | 2.23 pp (5.5 TWh) | -3.65 pp (-9.04 TWh) |
| bt_2026_27 (2026-11-01 to 2026-12-06; start 61.0 %, actual end 47.43 %) | yes | zentral_anchored | 1.24 pp (3.06 TWh) | -1.91 pp (-4.72 TWh) |
| bt_2026_27 (2026-11-01 to 2026-12-06; start 61.0 %, actual end 47.43 %) | yes | oracle_levels | 0.47 pp (1.16 TWh) | +0.02 pp (+0.05 TWh) |

Mean end error over the calibration windows: pessimistisch -3.84 pp, **zentral -0.08 pp** (zero by construction), oracle -0.0 pp. Over all windows: pessimistisch +6.39 pp, zentral +11.15 pp, oracle +0.24 pp.

Reading: with the right levels (oracle) the structure reproduces observed fill within a few points. Setting levels from the days before the start is much less accurate. In the two recent windows it is too pessimistic (the model withdraws too much); in the older windows (bt_2023_24, bt_2024_25) the anchored forecast errs the other way by +16 to +18 pp, because supply and exports were different in that regime. So the level uncertainty of a four-month forecast is of order +/-5 points of fill in the current regime and larger across regimes. The uplift fitted on the recent regime would make the older windows worse; this is the price of calibrating on the current regime only.

**Why the older windows are 15-24 pp too optimistic.** In those winters supply was not exogenous: with full stores the market withdrew more from storage and imported less (and exported more), so net supply fell below the autumn level that the anchors extrapolate. The model holds supply at the level of the last days and therefore under-draws storage. In the current regime stores are low, the market already imports at the maximum it can get, and the anchored supply level is the better guide; that is why only the two recent windows calibrate the uplift.

## 6. Replay sets and named cases

* Replay sets: `full_detrended` (**headline**: all 76 winters, 1950/51..2025/26, trend-adjusted), `since_1991_detrended` (35 winters), `recent_raw` (16 winters, raw temperatures), `full_raw` (all winters, untrended, for comparison only).
* Named cases (HDD = degree-days below 15 degC, replay start to 31 March):
  * `mild`: warmest decile of replay winters (HDD replay start to 31 Mar, detrended full set) = winter 1974/75, 856 HDD, shift +1.95 degC
  * `normal`: median HDD winter (detrended full set) = winter 1965/66, 1059 HDD, shift +2.29 degC
  * `cold_2009_10`: kalt wie 2009/10 (INES-Referenz, Wetterjahr 2010 = Jan-Mar 2010; raw temperatures) = winter 2009/10, 1384 HDD
  * `cold_2010_11`: kalt wie 2010/11 (kalter Dezember 2010, mildes Jan-Mar; raw temperatures) = winter 2010/11, 1228 HDD
  * `very_cold_2012_13`: sehr kalt wie 2012/13 (raw temperatures) = winter 2012/13, 1367 HDD
  * `extreme_coldest`: coldest replay winter by HDD (detrended full set) = winter 1962/63, 1544 HDD, shift +2.40 degC
  * `coldsnap_stress`: 2010/11 with the 30 Jan-12 Feb 2012 cold wave inserted on 1-14 Feb (raw) = winter 2010/11, 1228 HDD

## 7. Results (`zentral` and default curve unless stated; numbers from `gas_summary.json` and the CSVs)

### 7.1 Headline: winters with unmet demand (counts)

Counts of replay winters: "unmet" = more than 0.05 TWh unmet demand, ">1 TWh" and ">5 TWh" = larger shortfalls, "fill < 10 %" = minimum fill to 2027-04-30 below 10 %. Fill on 1 Feb / 1 Apr as median (p10-p90) in %. More counts per supply case and set: `counts` in the JSON.

| Supply | Set | n | Unmet | > 1 TWh | > 5 TWh | Fill < 10 % | Fill 1 Feb % | Fill 1 Apr % |
|---|---|---|---|---|---|---|---|---|
| pessimistisch | full_detrended | 76 | 28 | 23 | 16 | 36 | 25.7 (14.4-31.0) | 13.4 (3.2-27.7) |
| pessimistisch | since_1991_detrended | 35 | 13 | 10 | 5 | 18 | 25.7 (14.2-30.7) | 12.2 (4.9-25.5) |
| pessimistisch | recent_raw | 16 | 7 | 6 | 3 | 9 | 25.1 (17.6-29.7) | 10.2 (4.7-22.5) |
| pessimistisch | full_raw | 76 | 49 | 47 | 40 | 58 | 20.6 (11.6-28.4) | 5.8 (2.5-19.2) |
| zentral | full_detrended | 76 | 17 | 12 | 11 | 24 | 28.5 (17.2-33.7) | 19.0 (5.1-33.3) |
| zentral | since_1991_detrended | 35 | 7 | 4 | 4 | 11 | 28.5 (16.9-33.5) | 17.6 (6.1-31.2) |
| zentral | recent_raw | 16 | 5 | 1 | 1 | 6 | 27.9 (20.3-32.5) | 15.8 (7.6-28.1) |
| zentral | full_raw | 76 | 42 | 35 | 25 | 47 | 23.3 (13.9-31.2) | 8.7 (2.8-24.8) |
| optimistisch | full_detrended | 76 | 8 | 7 | 4 | 9 | 32.4 (21.1-37.6) | 30.0 (11.8-44.4) |
| optimistisch | since_1991_detrended | 35 | 3 | 3 | 1 | 3 | 32.4 (20.8-37.4) | 28.6 (13.6-42.2) |
| optimistisch | recent_raw | 16 | 0 | 0 | 0 | 1 | 31.8 (24.2-36.4) | 26.9 (18.3-39.2) |
| optimistisch | full_raw | 76 | 18 | 16 | 13 | 22 | 27.2 (17.7-35.0) | 19.1 (4.2-35.9) |
| lng_squeeze | full_detrended | 76 | 31 | 27 | 19 | 38 | 26.1 (14.8-31.3) | 12.2 (3.0-26.5) |
| lng_squeeze | since_1991_detrended | 35 | 14 | 13 | 7 | 19 | 26.1 (14.5-31.1) | 11.0 (4.5-24.3) |
| lng_squeeze | recent_raw | 16 | 7 | 6 | 3 | 10 | 25.5 (17.9-30.1) | 9.1 (4.2-21.3) |
| lng_squeeze | full_raw | 76 | 50 | 48 | 43 | 60 | 20.9 (11.9-28.7) | 5.3 (2.4-18.0) |
| norway_outage | full_detrended | 76 | 27 | 26 | 14 | 32 | 24.8 (13.6-30.1) | 14.8 (3.7-29.1) |
| norway_outage | since_1991_detrended | 35 | 13 | 13 | 5 | 16 | 24.8 (13.5-29.9) | 13.6 (5.4-26.9) |
| norway_outage | recent_raw | 16 | 7 | 6 | 3 | 9 | 24.2 (16.7-28.9) | 11.6 (5.5-23.9) |
| norway_outage | full_raw | 76 | 50 | 46 | 39 | 54 | 19.7 (11.2-27.5) | 6.6 (2.6-20.6) |
| demand_response | full_detrended | 76 | 8 | 8 | 5 | 11 | 31.1 (20.3-36.1) | 25.8 (8.9-39.4) |
| demand_response | since_1991_detrended | 35 | 3 | 3 | 2 | 4 | 31.1 (20.0-35.9) | 24.6 (10.8-37.4) |
| demand_response | recent_raw | 16 | 1 | 1 | 0 | 1 | 30.5 (23.2-34.9) | 22.8 (14.6-34.5) |
| demand_response | full_raw | 76 | 20 | 19 | 15 | 29 | 26.2 (17.1-33.7) | 15.5 (3.6-31.4) |

### 7.2 Fan chart watch thresholds (zentral)

Fill % across replay winters per date (`gas_fan.csv`: columns `set`, `supply_case`, `date`, `p5`...`p95`; headline = `set = full_detrended`, `supply_case = zentral`). Observed fill below p25 or p5 on these dates marks a colder or tighter winter than most replays.


Set `full_detrended`:

| Date | p5 | p25 | p50 | p75 | p95 |
|---|---|---|---|---|---|
| 2026-12-22 | 41.2 | 41.2 | 41.2 | 41.2 | 41.2 |
| 2027-01-01 | 35.4 | 37.8 | 39.7 | 41.0 | 42.8 |
| 2027-01-15 | 25.2 | 30.7 | 33.9 | 37.6 | 40.8 |
| 2027-02-01 | 14.6 | 23.2 | 28.5 | 31.6 | 36.6 |
| 2027-03-01 | 4.7 | 13.5 | 19.3 | 25.1 | 32.5 |
| 2027-04-01 | 3.8 | 11.2 | 19.0 | 25.9 | 35.1 |

Set `since_1991_detrended`:

| Date | p5 | p25 | p50 | p75 | p95 |
|---|---|---|---|---|---|
| 2026-12-22 | 41.2 | 41.2 | 41.2 | 41.2 | 41.2 |
| 2027-01-01 | 35.7 | 37.9 | 39.7 | 40.6 | 42.5 |
| 2027-01-15 | 26.8 | 31.1 | 34.8 | 37.6 | 40.8 |
| 2027-02-01 | 15.2 | 24.7 | 28.5 | 30.9 | 34.4 |
| 2027-03-01 | 5.1 | 13.4 | 17.8 | 26.4 | 31.3 |
| 2027-04-01 | 4.7 | 12.5 | 17.6 | 25.9 | 33.8 |

Set `recent_raw`:

| Date | p5 | p25 | p50 | p75 | p95 |
|---|---|---|---|---|---|
| 2026-12-22 | 41.2 | 41.2 | 41.2 | 41.2 | 41.2 |
| 2027-01-01 | 36.2 | 39.2 | 40.1 | 41.5 | 42.6 |
| 2027-01-15 | 29.2 | 32.1 | 35.2 | 36.8 | 40.0 |
| 2027-02-01 | 19.1 | 25.4 | 27.9 | 29.9 | 33.5 |
| 2027-03-01 | 9.6 | 11.4 | 15.6 | 25.3 | 29.6 |
| 2027-04-01 | 6.4 | 12.1 | 15.8 | 25.3 | 29.7 |

Set `full_raw`:

| Date | p5 | p25 | p50 | p75 | p95 |
|---|---|---|---|---|---|
| 2026-12-22 | 41.2 | 41.2 | 41.2 | 41.2 | 41.2 |
| 2027-01-01 | 34.2 | 36.8 | 38.7 | 39.9 | 42.0 |
| 2027-01-15 | 23.1 | 27.8 | 31.1 | 35.6 | 39.0 |
| 2027-02-01 | 11.2 | 19.4 | 23.3 | 28.6 | 33.0 |
| 2027-03-01 | 3.2 | 6.5 | 10.9 | 17.9 | 27.4 |
| 2027-04-01 | 2.3 | 3.7 | 8.7 | 16.3 | 28.1 |

### 7.3 Named cases x supply cases

Fill on 1 Feb / 1 Apr (%), minimum fill (%), unmet TWh (days with more than 1 GWh unmet, maximum daily unmet in GWh/d).

| Temperature case | Supply | Fill 1 Feb | Fill 1 Apr | Min fill | Unmet TWh (days, max GWh/d) |
|---|---|---|---|---|---|
| mild (1974/75) | pessimistisch | 39.9 | 29.4 | 28.5 | 0.0 (0 d, 0) |
|  | zentral | 42.6 | 35.0 | 34.5 | 0.0 (0 d, 0) |
|  | optimistisch | 46.5 | 46.0 | 41.0 | 0.0 (0 d, 0) |
|  | lng_squeeze | 40.2 | 28.2 | 27.0 | 0.0 (0 d, 0) |
|  | norway_outage | 39.0 | 30.7 | 30.3 | 0.0 (0 d, 0) |
|  | demand_response | 44.7 | 41.2 | 39.9 | 0.0 (0 d, 0) |
| normal (1965/66) | pessimistisch | 20.5 | 14.5 | 14.4 | 0.0 (0 d, 0) |
|  | zentral | 23.3 | 20.1 | 18.3 | 0.0 (0 d, 0) |
|  | optimistisch | 27.2 | 31.1 | 24.4 | 0.0 (0 d, 0) |
|  | lng_squeeze | 20.9 | 13.2 | 13.2 | 0.0 (0 d, 0) |
|  | norway_outage | 19.6 | 15.8 | 14.1 | 0.0 (0 d, 0) |
|  | demand_response | 26.2 | 26.9 | 22.6 | 0.0 (0 d, 0) |
| cold_2009_10 (2009/10) | pessimistisch | 11.3 | 5.9 | 2.4 | 39.02 (44 d, 1876) |
|  | zentral | 13.5 | 6.8 | 2.6 | 27.41 (36 d, 1680) |
|  | optimistisch | 17.3 | 9.7 | 3.7 | 7.33 (17 d, 1042) |
|  | lng_squeeze | 11.6 | 5.5 | 2.4 | 41.03 (44 d, 1942) |
|  | norway_outage | 11.2 | 6.6 | 2.4 | 37.49 (47 d, 1743) |
|  | demand_response | 16.7 | 8.1 | 3.2 | 11.02 (23 d, 1228) |
| cold_2010_11 (2010/11) | pessimistisch | 18.4 | 4.9 | 4.1 | 7.74 (17 d, 1026) |
|  | zentral | 21.2 | 7.8 | 6.2 | 0.93 (8 d, 368) |
|  | optimistisch | 25.1 | 18.5 | 14.2 | 0.0 (0 d, 0) |
|  | lng_squeeze | 18.8 | 4.4 | 3.7 | 9.33 (18 d, 1112) |
|  | norway_outage | 17.5 | 5.9 | 4.3 | 6.67 (15 d, 983) |
|  | demand_response | 23.9 | 14.6 | 11.7 | 0.0 (0 d, 0) |
| very_cold_2012_13 (2012/13) | pessimistisch | 23.3 | 2.6 | 2.3 | 35.04 (40 d, 1672) |
|  | zentral | 26.0 | 3.2 | 2.7 | 20.97 (30 d, 1346) |
|  | optimistisch | 29.9 | 7.6 | 6.2 | 0.0 (0 d, 0) |
|  | lng_squeeze | 23.6 | 2.6 | 2.3 | 38.51 (40 d, 1753) |
|  | norway_outage | 22.4 | 2.6 | 2.3 | 30.67 (40 d, 1549) |
|  | demand_response | 28.8 | 5.4 | 3.9 | 2.72 (13 d, 384) |
| extreme_coldest (1962/63) | pessimistisch | 7.2 | 2.9 | 2.4 | 59.84 (59 d, 2209) |
|  | zentral | 8.2 | 3.6 | 2.5 | 47.63 (45 d, 2055) |
|  | optimistisch | 10.6 | 6.3 | 2.7 | 27.01 (34 d, 1672) |
|  | lng_squeeze | 7.5 | 2.6 | 2.3 | 62.33 (61 d, 2265) |
|  | norway_outage | 7.8 | 3.6 | 2.5 | 58.06 (52 d, 2272) |
|  | demand_response | 10.2 | 4.9 | 2.7 | 30.4 (38 d, 1713) |
| coldsnap_stress (2010/11) | pessimistisch | 18.4 | 3.8 | 2.9 | 35.15 (40 d, 1804) |
|  | zentral | 21.2 | 4.9 | 3.2 | 23.78 (37 d, 1510) |
|  | optimistisch | 25.1 | 8.6 | 4.3 | 5.6 (19 d, 828) |
|  | lng_squeeze | 18.8 | 3.5 | 2.8 | 37.23 (42 d, 1832) |
|  | norway_outage | 17.5 | 4.6 | 2.9 | 33.67 (39 d, 1784) |
|  | demand_response | 23.9 | 6.7 | 3.8 | 9.14 (21 d, 989) |

### 7.4 Forecast variants (zentral; fill 1 Apr % / unmet TWh)

p10 = cold, p90 = warm forecast ensemble member per day (see section 2).

| Temperature case | p50 | p10 | p90 |
|---|---|---|---|
| mild | 35.0 / 0.0 | 31.4 / 0.0 | 38.0 / 0.0 |
| normal | 20.1 / 0.0 | 16.5 / 0.0 | 23.1 / 0.0 |
| cold_2009_10 | 6.8 / 27.41 | 6.6 / 35.73 | 7.0 / 20.48 |
| cold_2010_11 | 7.8 / 0.93 | 6.1 / 5.59 | 10.5 / 0.0 |
| very_cold_2012_13 | 3.2 / 20.97 | 2.7 / 29.08 | 3.9 / 14.28 |
| extreme_coldest | 3.6 / 47.63 | 3.5 / 56.18 | 3.7 / 40.46 |
| coldsnap_stress | 4.9 / 23.78 | 4.6 / 32.0 | 5.1 / 16.86 |

### 7.5 Sensitivities (zentral; fill 1 Apr % / unmet TWh)

`uplift -/+` = central uplift 80 GWh/d lower/higher; `no level corr.` = no demand level correction; `linear demand` = demand without the cold kink (same uplift); `W cautious` / `W bottom-up` = other withdrawal curves (section 4).

| Temperature case | zentral | uplift - | uplift + | no level corr. | linear demand | W cautious | W bottom-up |
|---|---|---|---|---|---|---|---|
| mild | 35.0 / 0.0 | 31.2 / 0.0 | 38.7 / 0.0 | 34.6 / 0.0 | 35.0 / 0.0 | 35.0 / 0.0 | 35.0 / 0.0 |
| normal | 20.1 / 0.0 | 16.3 / 0.0 | 23.8 / 0.0 | 19.7 / 0.0 | 19.8 / 0.0 | 20.1 / 0.0 | 20.1 / 0.0 |
| cold_2009_10 | 6.8 / 27.41 | 6.2 / 35.1 | 7.5 / 19.84 | 6.7 / 28.12 | 6.7 / 29.07 | 7.9 / 30.11 | 6.2 / 26.04 |
| cold_2010_11 | 7.8 / 0.93 | 5.7 / 5.05 | 11.2 / 0.0 | 7.6 / 1.24 | 7.7 / 1.32 | 9.3 / 4.55 | 7.5 / 0.1 |
| very_cold_2012_13 | 3.2 / 20.97 | 2.8 / 30.27 | 3.9 / 11.96 | 3.2 / 21.82 | 3.2 / 21.82 | 4.3 / 23.15 | 2.2 / 19.5 |
| extreme_coldest | 3.6 / 47.63 | 3.1 / 55.59 | 4.3 / 40.06 | 3.5 / 48.33 | 3.6 / 51.01 | 4.7 / 50.43 | 3.1 / 46.34 |
| coldsnap_stress | 4.9 / 23.78 | 4.2 / 31.31 | 5.8 / 16.69 | 4.8 / 24.47 | 4.8 / 26.09 | 6.8 / 28.51 | 3.9 / 21.26 |

### 7.6 Cold kink (default) vs linear demand: replay counts

Winters with unmet demand (> 0.05 TWh) / > 1 TWh / > 5 TWh / minimum fill < 10 %; fill on 1 Apr median (p10-p90) in %. Same supply cases and uplift; the linear model has its own demand level correction.

| Supply | Set | n | Kink (default) | Linear |
|---|---|---|---|---|
| pessimistisch | full_detrended | 76 | 28 / 23 / 16 / 36; 13.4 (3.2-27.7) | 28 / 26 / 17 / 35; 13.2 (3.2-27.6) |
| pessimistisch | since_1991_detrended | 35 | 13 / 10 / 5 / 18; 12.2 (4.9-25.5) | 13 / 13 / 5 / 17; 12.0 (4.8-25.5) |
| pessimistisch | recent_raw | 16 | 7 / 6 / 3 / 9; 10.2 (4.7-22.5) | 7 / 6 / 3 / 9; 10.2 (4.7-22.5) |
| pessimistisch | full_raw | 76 | 49 / 47 / 40 / 58; 5.8 (2.5-19.2) | 49 / 47 / 41 / 58; 5.7 (2.5-19.2) |
| zentral | full_detrended | 76 | 17 / 12 / 11 / 24; 19.0 (5.1-33.3) | 18 / 12 / 11 / 24; 18.8 (5.0-33.2) |
| zentral | since_1991_detrended | 35 | 7 / 4 / 4 / 11; 17.6 (6.1-31.2) | 8 / 4 / 4 / 11; 17.3 (6.1-31.1) |
| zentral | recent_raw | 16 | 5 / 1 / 1 / 6; 15.8 (7.6-28.1) | 5 / 3 / 1 / 6; 15.8 (7.6-28.1) |
| zentral | full_raw | 76 | 42 / 35 / 25 / 47; 8.7 (2.8-24.8) | 42 / 38 / 26 / 47; 8.7 (2.7-24.8) |
| optimistisch | full_detrended | 76 | 8 / 7 / 4 / 9; 30.0 (11.8-44.4) | 8 / 8 / 4 / 10; 29.9 (11.5-44.2) |
| optimistisch | since_1991_detrended | 35 | 3 / 3 / 1 / 3; 28.6 (13.6-42.2) | 3 / 3 / 1 / 3; 28.3 (13.3-42.2) |
| optimistisch | recent_raw | 16 | 0 / 0 / 0 / 1; 26.9 (18.3-39.2) | 0 / 0 / 0 / 1; 26.8 (18.1-39.2) |
| optimistisch | full_raw | 76 | 18 / 16 / 13 / 22; 19.1 (4.2-35.9) | 19 / 16 / 13 / 23; 18.9 (4.2-35.8) |
| lng_squeeze | full_detrended | 76 | 31 / 27 / 19 / 38; 12.2 (3.0-26.5) | 30 / 27 / 19 / 38; 12.0 (3.0-26.4) |
| lng_squeeze | since_1991_detrended | 35 | 14 / 13 / 7 / 19; 11.0 (4.5-24.3) | 14 / 13 / 7 / 19; 10.9 (4.5-24.3) |
| lng_squeeze | recent_raw | 16 | 7 / 6 / 3 / 10; 9.1 (4.2-21.3) | 7 / 6 / 3 / 10; 9.0 (4.2-21.3) |
| lng_squeeze | full_raw | 76 | 50 / 48 / 43 / 60; 5.3 (2.4-18.0) | 50 / 48 / 43 / 60; 5.2 (2.4-18.0) |
| norway_outage | full_detrended | 76 | 27 / 26 / 14 / 32; 14.8 (3.7-29.1) | 27 / 26 / 14 / 32; 14.6 (3.7-29.0) |
| norway_outage | since_1991_detrended | 35 | 13 / 13 / 5 / 16; 13.6 (5.4-26.9) | 13 / 13 / 5 / 16; 13.5 (5.4-26.9) |
| norway_outage | recent_raw | 16 | 7 / 6 / 3 / 9; 11.6 (5.5-23.9) | 7 / 6 / 4 / 9; 11.6 (5.4-23.9) |
| norway_outage | full_raw | 76 | 50 / 46 / 39 / 54; 6.6 (2.6-20.6) | 50 / 46 / 40 / 55; 6.6 (2.5-20.6) |
| demand_response | full_detrended | 76 | 8 / 8 / 5 / 11; 25.8 (8.9-39.4) | 8 / 8 / 6 / 11; 25.7 (8.7-39.3) |
| demand_response | since_1991_detrended | 35 | 3 / 3 / 2 / 4; 24.6 (10.8-37.4) | 3 / 3 / 3 / 4; 24.1 (10.6-37.4) |
| demand_response | recent_raw | 16 | 1 / 1 / 0 / 1; 22.8 (14.6-34.5) | 1 / 1 / 0 / 1; 22.7 (14.3-34.5) |
| demand_response | full_raw | 76 | 20 / 19 / 15 / 29; 15.5 (3.6-31.4) | 20 / 19 / 15 / 29; 15.3 (3.6-31.3) |

Per-winter rows: `gas_replay_summary.csv` (raw and detrended variants). Demand curve for plotting: `fit_curve` in the JSON (Wednesday 2027-01-13, T_eff = T, demand model plus level correction -7 GWh/d).

## 8. Comparison with INES

* **Normal winter.** INES: about 28 % on 1 Apr. Model "normal" case on 1 Apr: pessimistisch 14.5 %, **zentral 20.1 %**, optimistisch 31.1 %; median of the headline replay set: zentral 19.0 %, optimistisch 30.0 %. INES lies between zentral and optimistisch. The gap to zentral is mainly supply: INES assumes pipelines of 2.5-3 TWh/d plus LNG up to 0.8 TWh/d and apparently does not net exports, whereas the model uses observed flows (German LNG has never exceeded about 539 GWh/d as a 7-day mean) plus a fitted uplift. INES also started from 61 % on 1 Nov; the model starts from the actual 47.43 %.
* **Cold winter (INES: weather year 2010 = Jan-Mar 2010, shortfall 18.7 TWh in Jan-Mar, single days up to 1.7 TWh).** Model `cold_2009_10`, unmet TWh in Jan-Mar: pessimistisch 39.02, **zentral 27.41**, optimistisch 7.33; maximum daily unmet demand (zentral) 1680 GWh/d. INES' 18.7 TWh lies between optimistisch and zentral. The largest daily shortfall is 1680 GWh/d in the model (zentral) against about 1700 in INES. The model's deliverability curve is data-based; INES' member data are not visible here.

## 9. Assumptions and limits

* **No source (assumption):** the deliverability curve below 14 % fill and its scaling above the observed maxima; the injection cap; the cushion; the export response to cold (weak regression, fitted on one winter); constant pipeline imports; no reactive LNG; the lag weights are statistical; the central uplift is fitted on two windows; the stress sizes.
* **Sourced:** working gas volume and flows (AGSI+, ENTSOG, THE), DWD temperatures, INES comparison numbers, storage deliverability files.
* **No wind term in demand.** Gas-fired power rises when wind is low; the most recent days ran above the fit during a Dunkelflaute. Cold-and-calm periods are probably understated.
* **Single national node.** No south-German or per-store constraints; the aggregate curve stands in for them.
* **Export response** is fitted on 2025/26 only and may not hold in 2026/27 or in an EU-wide cold spell.
* **Cold kink.** The size of the flatter slope below 0 degC is taken from the pre-crisis winters and applied to the post-crisis regime (section 1); whether gas users respond the same way now is untested. The linear model is the sensitivity (tables 7.5 and 7.6).
* Demand is deterministic: the residual sd of 165.3 GWh/d (autocorrelated) is not simulated, so single cold days can exceed the model by 0.3-0.5 TWh/d and unmet days are slightly understated.
* Temperature is the only random input; supply shocks are scenarios. Detrending moves old winters to today's climate with one linear trend and keeps their variability, which is itself uncertain; `full_raw` is shown only to illustrate the effect (older winters were colder).
* No price response beyond the demand-response stress, no use of neighbours' storage, no emergency measures, no WGV change.
* Level calibration dominates the base uncertainty: the central uplift shifts the headline fill on 1 Apr by roughly 6 points relative to pessimistisch, and +/-80 GWh/d moves it by about 4 points (table 7.5).
* The first days of each path use `ens_p50`, which is damped toward climatology and understates cold extremes there.
* Data: the last consumption days are preliminary, storage TWh in AGSI+ has revision jumps (the model uses published net flows), and the sources differ on working gas volume (AGSI+ 247.356 TWh is used).

