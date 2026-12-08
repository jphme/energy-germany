# Sources: Energy-Charts power data (fetched 2026-12-08, ~13:40 Europe/Berlin)

Script: `scripts/fetch_energycharts_power.py` (re-runnable; closed past months are cached in `data/raw/energycharts/`, `--refresh` refetches).
Raw JSON responses: `data/raw/energycharts/` (`public_power_current_*`, `total_power_current_*`, `forecast_*`, `installed_power_yearly.json`, `hist_public_power_<start>_<end>.json`, `_request_log.json` lists every URL called with its HTTP status).
API: https://api.energy-charts.info (OpenAPI: /openapi.json). All endpoints below are the documented, key-free ones; the v1 paths (`/public_power`, ...) are not deprecated (`"deprecated": false` in responses) and were used.
Operator: Fraunhofer ISE. Underlying data: ENTSO-E transparency platform, EEX and others. License stated by Energy-Charts: CC BY 4.0 (attribute "Energy-Charts, Fraunhofer ISE"); re-check at https://energy-charts.info before redistributing.
Timestamps in all CSVs: ISO 8601 in Europe/Berlin with UTC offset. Resolution 15 min for all fetched periods (back to 2021). Energy = MW x 0.25 h.

## Files (data/processed/)
| File | Content | Unit / period | Endpoint |
|---|---|---|---|
| ec_power_15min.csv | wide: net public generation by type, load, residual load, cross border trading, pumped storage consumption, renewable share of load / of generation. Columns `<type>_mw`, shares `_pct` | MW, %; 2026-11-23 00:00 to 2026-12-08 11:15 (latest published) | /public_power |
| ec_power_15min_long.csv | same, long (timestamp, production_type, unit, value) | MW, % | /public_power |
| ec_total_power_15min.csv | same incl. industrial self-supply; load column is `load_incl_self_consumption_mw` | MW; to 12-08 11:30 | /total_power |
| ec_power_forecast.csv | forecasts: solar, wind_onshore, wind_offshore (current, intraday, day-ahead as available) and load (day-ahead); covers 2026-11-23 to 2026-12-09 23:45 | MW | /public_power_forecast |
| ec_installed_power.csv | installed capacity per year 2002-2030 (2026 = current estimate, later years only "planned" columns) | **GW** (battery capacity: GWh), column suffix `_gw` | /installed_power (yearly) |
| ec_power_daily_history.csv | daily energy by type for Nov 23 - Dec 31 of 2021..2026 (2026 to date): `<type>_gwh`, `<share>_mean_pct`, `n_intervals`, `complete_day`, `winter`, `days_since_nov23`, daily peak load, min residual load, min wind+solar | GWh/day; 211 rows | /public_power, aggregated |
| ec_power_daily_all_oct_mar.csv | same for every day Oct 1 - Mar 31 of winters 2021/22..2025/26 plus Oct 1 2026 to date | GWh/day | aggregated |
| ec_power_monthly_history.csv | monthly totals Oct-Mar per winter 2021/22..2025/26, plus Oct-Dec 2026; `days_with_data` vs `days_in_month` | GWh/month | aggregated |
| ec_fossil_utilization_hourly.csv | hourly mean output and utilization (output / installed capacity 2026) of lignite, hard coal, gas for the 3 weeks | MW, % | derived |
| ec_week_summary.json | per week (week before last 11-23..11-29, last week 11-30..12-06, this week 12-07 to 12-08 11:15): generation and shares per source, peak load, min/max residual load, Dunkelflaute hours and runs, fossil max output/utilization/by hour of day | various | derived |

## Definitions and sign conventions
- Generation types are "net public generation" (grid feed-in; excludes industrial self-generation, which only `/total_power` includes). Therefore generation + net import - pumped consumption is about 7 % below `Load` (ENTSO-E load definition). Do not close the balance with these numbers.
- `cross_border_electricity_trading_mw`: positive = net import to Germany, negative = net export (consistent with Germany being net exporter in winter 2021/22 and net importer since 2025).
- `hydro_pumped_storage_consumption_mw` is negative (charging). `residual_load_mw` = load minus wind minus solar (verified from data: min 12.4 GW, max 71.7 GW).
- Shares in daily/monthly files: simple mean of 15-min values (not energy weighted).
- Share of generation in the week summary: type energy / sum of generation types (excluding imports).
- Dunkelflaute hour = hour (mean of 4 intervals) in which wind onshore + offshore + solar < 10 000 MW.
- Utilization = hourly mean output / installed capacity 2026 (lignite 14.8 GW, hard coal 15.1 GW, gas 35.3 GW). Installed capacity from Energy-Charts includes plants in reserve or standby, and gas includes CHP and industrial plants; utilization is therefore a lower bound for the market-active fleet.

## Verification (2026-12-08)
- ec_power_15min: 1486 rows, 2026-11-23 00:00+01:00 to 2026-12-08 11:15+01:00, NaN share 0.0 %. Load 46.8-78.2 GW (mean 63.8), gas 7.3-20.6 GW, lignite 6.9-13.0 GW, hard coal 4.8-7.2 GW, wind onshore 0.4-30.8 GW, solar 0-26.2 GW. Magnitudes plausible.
- ec_total_power_15min: 1487 rows, NaN 0.06 %.
- History: 15-min data complete for all months fetched (a first run lost three months to transient API errors; the script retries and the rerun filled them: 33 monthly files). 2026-12-08 is a partial day (`complete_day = False`, 46 of 96 intervals); exclude it in comparisons.
- Daily history NaN share 3.3 %: only `nuclear_gwh` (not delivered after the April 2023 phase-out, installed 0 GW) and `fossil_coal_derived_gas_gwh` (delivered only for some years).
- Installed power 2026 (GW): nuclear 0, lignite 14.8, hard coal 15.1, gas 35.3, oil 3.5, wind onshore 72.6, offshore 11.8, solar AC 122.1 (DC 134.3), pumped storage 9.9, battery 23.2 GW / 36.6 GWh.

## Caveats
- Forecasts: solar and wind forecasts end 2026-12-08 23:45 (today only); only load day-ahead reaches 2026-12-09 23:45. No multi-day wind forecast exists in this API. Which forecast_type is returned varies between runs (the API sometimes returns empty for one type: in the last run `wind_offshore` day-ahead was empty, in an earlier run `wind_onshore` day-ahead was). Past days in the file are forecasts as issued, usable for forecast vs actual.
- Data of the most recent days is preliminary and revised by ENTSO-E / TSOs.
- The first Energy-Charts figures for recent months can differ slightly from later revised values; history was fetched on 2026-12-08.
- Prices, gas, temperature and SMARD data are in the other SOURCES_* files, not here.
