# SMARD (Bundesnetzagentur) data - SOURCES_smard.md

Script: `scripts/fetch_smard.py` (re-runnable; `uv run --frozen python scripts/fetch_smard.py`).
Raw chunks: `data/raw/smard/{filter}_{region}_{resolution}_{timestamp}.json` (chunks younger than 15 days are re-downloaded on every run).
Fetched 2026-12-08 ~13:35 Berlin. Log with row counts / NaN shares: `data/processed/smard_fetch_log.txt`.

Source: https://www.smard.de/app/chart_data/{filter}/{region}/{filter}_{region}_{resolution}_{timestamp}.json
(the public chart API behind https://www.smard.de/home/marktdaten). Filter IDs were verified against
https://www.smard.de/app/chart_configuration/market_data_configuration.json.
License: SMARD data are published under CC BY 4.0, attribution "Bundesnetzagentur | SMARD.de" (see https://www.smard.de/home/impressum / Nutzungsbedingungen; please re-check before redistribution).

## Unit handling
- API quarterhour values are MWh per 15 min; multiplied by 4 = MW. Hourly CSVs = mean MW over four quarter hours (NaN if an hour has fewer than 4 values, e.g. the current partial hour).
- Day resolution: MWh per day (energy) or mean EUR/MWh (price). `*_mean_mw` = MWh / hours of that local day (23/24/25 h on DST days).
- Timestamps: ISO 8601 in Europe/Berlin with offset.
- SMARD reports import series as negative numbers; in smard_crossborder.csv imports are stored as POSITIVE MW, `net_export = export - import` (verified to equal SMARD's own net-export series 4629/4963 exactly).

## Filter-ID corrections vs the task brief
Brief had 4067/4069 swapped. SMARD config: **4067 = Wind Onshore, 4069 = Steinkohle** (magnitudes confirmed: 4067 ~10 GW mean, 4069 ~6 GW mean). Filter 1224 Kernenergie returns data only until 2024 (no nuclear generation since April 2023 shutdown); column `gen_nuclear_mw` is empty in the window file. Forecast 715 "Sonstige" is the day-ahead forecast for non-wind/PV generation (~38-40 GW).

## Files (data/processed/)
| file | content | unit / period | notes |
|---|---|---|---|
| smard_forecast_vs_actual.csv | hourly day-ahead forecast vs actual: load (411/410), residual load (4362/4359), wind onshore (123/4067), wind offshore (3791/1225), PV (125/4068), wind+PV (5097 / sum of actuals), total forecast generation (122), forecast other (715), intraday forecasts PV/wind (5126-5129) | MW, 2026-11-23 00:00 .. 2026-12-09 23:00 Berlin, 408 rows | forecast columns extend into the future; actual columns end at the latest published hour (2026-12-08 ~11:00). Forecasts for Dec 9: only load (411) published yet; generation/residual forecasts end 2026-12-08 23:00. |
| smard_forecast_vs_actual_15min.csv | same at 15-min resolution | MW | 1632 rows |
| smard_forecast_error_summary.csv | MAE, bias (forecast minus actual), RMSE for last 7 full days (Dec 1-7) and previous 7 days (Nov 24-30) | MW, % | computed from hourly file |
| smard_generation_hourly.csv | actual load, residual load, pumped-storage consumption, load incl. storage (5140), generation by source (lignite 1223, hard coal 4069, gas 4071, nuclear 1224, PV 4068, wind on 4067, wind off 1225, biomass 4066, hydro 1226, other conv. 1227, other RE 1228, pumped-storage generation 4070) + sums | MW, 2026-11-23 .. 2026-12-08 11:00 | `gen_renewable_total_mw` = wind+PV+biomass+hydro+other RE; `gen_fossil_total_mw` = lignite+hard coal+gas+other conventional |
| smard_price_dayahead.csv | day-ahead price DE-LU (4169) hourly mean + min/max of the 15-min prices in each hour; neighbour zones (AT, BE, DK1, DK2, FR, IT-N, NL, NO2, PL, SE4, CH, SI, CZ, HU), neighbours' average (5078), imbalance price (4382) | EUR/MWh, 2026-11-23 .. 2026-12-09 23:00 | Since Oct 2025 the day-ahead market clears in 15-min products; hourly = mean. Dec 9 prices already published (auction results of Dec 8). SMARD has no intraday price series. |
| smard_price_dayahead_15min.csv | DE-LU day-ahead price and imbalance price at 15 min | EUR/MWh | 1632 rows |
| smard_crossborder.csv | commercial (scheduled) exchange per neighbour (region DE-LU: 4486-4494, 4706, 4718 exports; 4504-4512, 4708, 4720 imports) and physical flows per country (region DE: 4736-4744, 4992, 4988 exports; 4880-4888, 4994, 4990 imports), net per neighbour, sums, SMARD net totals (4629, 4963) | MW, 2026-11-23 .. latest | commercial data to 2026-12-08 23:00 (day-ahead schedules, Dec 9 only partly filled -> NaN sums), physical to 2026-12-08 11:00. Neighbours: dk1, dk2, fr, nl, pl, se4, ch, cz, at, be, no2 (commercial); dk, fr, lu, nl, at, pl, se, ch, cz, be, no (physical, includes LU). |
| smard_load_daily_history.csv | daily since 2018-01-01: load, residual load, pumped consumption, generation by source (MWh and mean MW), day-ahead mean price; plus daily peak/min of hourly load and residual load and daily max/min hourly price | MWh, MW, EUR/MWh; 3263 days to 2026-12-07 | price NaN before 2018-10-01 (DE-LU zone starts then); nuclear NaN after 2024; peak/min from hourly resolution (hour-mean peaks, ~1-2 % below 15-min peaks). |
| smard_winter_comparison.csv | per winter (Nov-Mar) season-to-date (1 Nov-7 Dec) and full winter: peak load, residual-load extremes, mean generation per source, price statistics, days with wind < 5 GW (daily mean) | MW, EUR/MWh | derived from the daily history |

## Sanity checks done
- German load 47-78 GW hourly (min 46.9, max 77.5 GW on 2026-12-07 17:00); residual 12.7-71.6 GW; day-ahead DE-LU price -- all within plausible ranges. Pumped-storage consumption up to 4.9 GW.
- Net-export totals recomputed from components equal SMARD's totals to the MWh.
- NaN shares: forecast file 6.5 % (future actuals), generation 5.4 % (nuclear column empty), price 0.7 %, crossborder 6.8 % (future).

## Caveats
- Day-ahead load forecast (411) is systematically ~3.6-3.7 GW BELOW actual load (410) in both of the last two weeks (bias -3.6 GW, MAE 3.6 GW = 5.7 %). This persistent offset may be partly a definitional difference between forecast and realised load series; treat the forecast load as biased low when projecting.
- SMARD actuals are preliminary and are revised later; the latest 1-2 hours may change.
- Hourly peaks understate 15-min peaks.
- Prices in this window are very high (DE-LU hourly mean 2026-11-23..12-08 ~ 270 EUR/MWh; max hourly 937 EUR/MWh on 2026-12-03 16:00).
