# SOURCES: Energy-Charts prices and cross-border flows

Fetched 2026-12-08 with `scripts/fetch_energycharts_prices_flows.py` (re-runnable) and summarised by `scripts/summarize_ec_prices_flows.py`.
Raw API responses: `data/raw/energycharts_prices_flows/` (plus `openapi.json` in `data/raw/energycharts/`).
Source: Energy-Charts API, https://api.energy-charts.info (Fraunhofer ISE). Day-ahead prices: CC BY 4.0, Bundesnetzagentur | SMARD.de. Other series: Energy-Charts data under CC BY 4.0 (check https://www.energy-charts.info for current terms).
Timestamps: ISO, Europe/Berlin with offset. API rate limit: bursts trigger HTTP 429, the script throttles and retries.

| File | Content | Unit | Period |
|---|---|---|---|
| processed/ec_price_dayahead.csv | DE-LU day-ahead price, 15-min (`/price?bzn=DE-LU`) | EUR/MWh | 2026-11-23 to 2026-12-09 (tomorrow, already published), 1632 rows, no NaN |
| processed/ec_price_history_daily.csv | Daily mean/max/min of day-ahead price, Nov 15 - Dec 31, winters 2021/22 to 2026/27 | EUR/MWh | up to 2026-12-09 for the current winter |
| processed/ec_price_history_monthly.csv | Monthly mean/max/min, Oct-Mar, winters 2021/22 to 2026/27 | EUR/MWh | current winter ends 2026-12-09 (Dec 2026 = 9 days) |
| processed/ec_crossborder_15min.csv | Per neighbour, 15-min: `phys_*` = physical flows (`/cbpf`), `comm_*` = commercial cross-border trading (`/cbet`); columns `*_total_net_import_mw` = API `sum` | MW, net import positive, export negative | 2026-11-23 to 2026-12-08 (partial last day), 1536 rows, about 3% NaN (latest hours) |
| processed/ec_crossborder_daily.csv | Daily net import per neighbour and total (mean MW x 24 / 1000) | GWh/day | same |
| processed/ec_crossborder_daily_history.csv | Daily total net import, same calendar window (Nov 23 - Dec 8) for winters 2022/23 to 2026/27; `comm_` and `phys_` | GWh/day | 16 days per winter |
| processed/ec_price_spikes_top10.csv | Top 10 quarter hours by price joined with generation, load, commercial net import | EUR/MWh, MW | window |
| processed/ec_prices_flows_summary.json | Week comparisons, import share, correlations, daily wind means | mixed | window |
| raw/energycharts_prices_flows/public_power_window_tidy.csv | `/public_power` for the window (used only for the spike join) | MW | window |

## Caveats
- The task text calls `/cbet` physical and `/cbpf` commercial. The API docs say the opposite: `/cbet` = cross-border electricity trading (commercial schedules), `/cbpf` = physical flows. Files follow the API docs (`phys_` from cbpf, `comm_` from cbet). API returns GW; converted to MW.
- Sign check: API docs say positive = import. Consistent with `/public_power` "Cross border electricity trading" being positive on net-import days.
- Prices before 2025-10-01 are hourly (day-ahead was 60-min), afterwards 15-min. Monthly/daily means are time-averaged per quarter hour or hour, not volume weighted.
- Daily history for the current winter includes 2026-12-08 only partially for flows (last hours NaN) and includes tomorrow's prices (2026-12-09).
- 2026/27 flows window covers 16 days; comparison winters use the same 16 calendar days.
- Intraday: NOT available. The Energy-Charts OpenAPI (`/openapi.json`, 37 paths) has no intraday/ID1/ID3 endpoint; `/intraday` returns HTTP 404. Not found as a documented public download. SMARD publishes only day-ahead. Not pursued further (no scraping of undocumented chart endpoints).
- Spike join: generation is `/public_power` actuals, load is actual load.
