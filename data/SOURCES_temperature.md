# Sources: temperature (Germany, population-weighted)

Two scripts, both safe to run daily in CI (no interactive input, timeouts, retries, atomic file writes):

| Script | What it does | Network load per run | Exit codes |
|---|---|---|---|
| `scripts/fetch_temperature_dwd.py` | Observed daily temperature 1950-01-01 to yesterday from DWD station data, plus climatology and winter statistics | about 40 recent zips (30 to 100 KB each) from `opendata.dwd.de`; historical zips only on first run | 0 ok, 1 data or plausibility error, 2 download failed (no output file touched) |
| `scripts/fetch_temperature.py` | 16-day forecast (deterministic and ECMWF ensemble) from Open-Meteo | 2 requests with 14 locations each, about 60 Open-Meteo calls | 0 ok, 1 bad response, 2 download failed (CSV untouched) |

    cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_temperature_dwd.py
    cd /Users/jph/dev/energy-germany && uv run --frozen python scripts/fetch_temperature.py

The two scripts are independent; run order does not matter. Open-Meteo's free limits are 600 calls/min, 5,000/h and 10,000/day, and a request counts once per location, per started 14 days and per 10 variables. The old design (14 locations x 76 years of archive data) counted as thousands of calls. The forecast script now stays at about 60 per run. The DWD side has no API limit.

`scripts/validate_temperature_dwd.py` compares the DWD series with the earlier Open-Meteo series and prints the decade and trend figures quoted below. It writes nothing.

## Method (observed series)

- **Data**: DWD Climate Data Center, daily station observations "kl" (`https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/`). Columns used: `TMK` (daily mean), `TNK` (daily minimum), `TXK` (daily maximum), 2 m air temperature in °C; `-999` means missing. Station list: `KL_Tageswerte_Beschreibung_Stationen.txt` (Latin-1).
- **Splice**: per station the `historical/` zip (quality-controlled, ends 31 Dec of last year) and the `recent/` zip (about the last 500 days, preliminary) are joined. Where both have a day, the historical value wins. Recent files cover the latest year, so there is no gap between them (checked: no jump at the 2025/26 boundary).
- **City values**: every city has one primary station and an ordered fallback list (table below). A gap in the primary series is filled from the next fallback after subtracting the offset `mean(current series - fallback)`. The offset is estimated on the days where both report, within 5 years either side of the gap, or on the whole overlap if that window has fewer than 365 common days. Fills chain, so a fallback is compared with the series built so far. A fallback with fewer than 60 common days is skipped. Two passes run so that a fallback without overlap in pass 1 (Leipzig-Mockau) can use the fills of a later one. Offsets are calendar-constant, not seasonal.
- **Germany**: population-weighted mean over the 14 cities (weights in millions: Berlin 3.7, Hamburg 1.9, München 1.5, Köln 1.1, Frankfurt 0.77, Stuttgart 0.63, Düsseldorf 0.62, Leipzig 0.62, Dortmund 0.59, Essen 0.58, Bremen 0.57, Dresden 0.56, Hannover 0.54, Nürnberg 0.52). A city that has no value on a day after all fallbacks is left out and the weights are rescaled. Min and max are the weighted means of each city's `TNK` and `TXK`, not the national extremes.
- **Latest day**: the last day published is the last one where at least 90 % of the weight reports a value (usually yesterday or the day before; DWD updates the recent files in the morning). Trailing days below that are dropped and printed in the log.
- **Source column**: `dwd_cdc_hist` if all values of that day come from historical files, `dwd_cdc_recent` if any city's value comes from the preliminary recent product. Recent days can still be corrected by DWD; the next daily run overwrites them.

## Stations

Written on every run to `data/processed/temp_de_dwd_stations.csv` (with the days each station contributed and the offset used). `days_used` counts days of 1950-01-01 to 2026-12-07 (28,100). Offset = primary minus fallback in K (so negative = fallback is warmer than the primary).

| City | Primary (id, DWD coverage) | Fallbacks used (id, coverage, days used, offset) |
|---|---|---|
| Berlin | Tempelhof 00433, 1948- | Dahlem 00403, Buch 00400 (not needed) |
| Hamburg | Fuhlsbüttel 01975, 1936- | Neuwiedenthal 01981 (1 day), Botanischer Garten 01973 (not needed) |
| München | Stadt 03379, 1954-06- (26,488 d) | Riem 03390, 1940-1992 (1,612 d, 1950 to May 1954, +0.74 K); Flughafen 01262 and Bogenhausen 03382 not needed |
| Köln | Köln/Bonn 02667, 1957-07- (25,300 d) | Botanischer Garten 02665, 1936-1984 (2,800 d, 1950 to mid 1957, -0.89 K) |
| Frankfurt | Frankfurt/Main 01420, 1935- | Westend 01424 (not needed) |
| Stuttgart | Echterdingen 04931, 1953- (26,926 d) | Hohenheim 04933 (365 d for 1950, +0.30 K), Stadt 04927 (731 d, 1951 and 1952, -1.11 K), Schnarrenberg 04928 (78 d, -0.82 K) |
| Düsseldorf | Düsseldorf 01078, 1952- (20,979 d) | Südfriedhof 01079, 1935-1996 (7,121 d, 1950 to 1951 and gaps, -0.10 K) |
| Leipzig | Leipzig/Halle 02932, usable data 1950-01 to 1950-04 and from 1972-05 (20,059 d) | Holzhausen 02928 (6,366 d, 1950 to 1972, -0.27 K), Mockau 02931, 1957-1972 (1,475 d, -0.08 K) |
| Dortmund | Dortmund 01032, 1950-01 to 1999-09 (18,016 d) | Hagen-Fley 01920 (3,098 d, 1999-10 to 2007, +0.07 K); Bochum 00555 (5,455 d, -0.79 K); Waltrop-Abdinghof 13696, 2007-12- (1,461 d, -0.55 K); Werl 05480 (9 d); Essen-Bredeney 01303 (61 d) |
| Essen | Bredeney 01303, 1935- | none needed |
| Bremen | Bremen 00691, 1890- | none needed |
| Dresden | Klotzsche 01048, 1934- (24,178 d) | Hosterwitz 01050 (3,922 d, -0.59 K); Strehlen 01051 not needed |
| Hannover | Hannover 02014, 1936- | none |
| Nürnberg | Nürnberg 03668, 1879- (26,178 d) | Buchenbuehl 03666, 1934-1974 (1,922 d, +0.01 K); Netzstall 03667 not needed |

Notes on the choices:

- **Dortmund**: the DWD station Dortmund closed on 1999-09-30, and Dortmund-Wickede (01035) has no daily "kl" product. Since then the city is represented by a chain of neighbours: Hagen-Fley (11 km, to 2007), Bochum (17 km, has gaps 2000-2007 and 2019-2022 in the DWD product), Waltrop-Abdinghof (11 km, since 2007-12), Werl and Essen for single days. Bochum and Waltrop give offsets that differ by 0.24 K for the same city, a sign of the uncertainty of this chain. With Dortmund's weight of 4.2 % of the total, this changes the national mean by about 0.01 K. Dortmund therefore stands for "Ruhr area east" after 1999, not for one station.
- **Leipzig**: no station has data for 1959-09-29 to 1966-12-01 on 200 days (0.7 % of days). On those days Leipzig is left out and the weights are rescaled.
- **München**: `Stadt` (03379) is preferred over `Flughafen` because the airport is 28 km outside the city; the airport station is only a fallback.
- Berlin-Tempelhof (airfield closed in 2008) still reports as a DWD station, so no Berlin gap exists.

## Files

| File | Contents | Unit | Period | Rows |
|---|---|---|---|---|
| `data/processed/temp_de_daily.csv` | Observed daily mean, min, max (weighted) plus `source` | °C | 1950-01-01 to 2026-12-07 | 28,100 |
| `data/processed/temp_de_daily_1950_2009.csv` | The same columns, subset 1950-01-01 to 2009-12-31 (kept because `model/gas_model.py` reads it if present) | °C | 1950 to 2009 | 21,915 |
| `data/processed/temp_de_forecast.csv` | Deterministic daily mean, ensemble p10/p50/p90 of the daily mean | °C | next 16 days | 16 |
| `data/processed/temp_winter_stats.csv` | One row per winter (Oct to Mar): heating degree days, mean temperature, coldest 14-day mean, rank | degC-day, °C | winters 1950/51 to 2026/27 | 77 |
| `data/processed/temp_climatology_doy.csv` | Day-of-year mean, p10, p90 of the daily mean, **base period 1991 to 2020** (30 years per day) | °C | doy 1 to 365 | 365 |
| `data/processed/temp_de_dwd_stations.csv` | Station table with days used and offsets | | | 41 |

Raw files: `data/raw/dwd/` (historical and recent zips, station list), `data/raw/open_meteo/forecast_latest.json` and `ensemble_ecmwf_ifs025_latest.json` (overwritten on each run), and `data/raw/open_meteo/temp_de_daily_openmeteo_snapshot_2026-12-08.csv` (the Open-Meteo/ERA5 series 2010 to 2026-12-07 that `temp_de_daily.csv` held before the switch; used only for validation).

## Column definitions

- `date`: calendar day, `YYYY-MM-DD`.
- `t_mean_degc`, `t_min_degc`, `t_max_degc`: population-weighted daily mean, min and max of 2 m air temperature.
- `source`: see Method.
- `ens_p10`, `ens_p50`, `ens_p90`: percentiles over the 51 members (control plus 50 perturbed) of the weighted daily mean, ECMWF IFS 0.25°. Linear interpolation.
- `winter`: `YYYY/YY`; a winter runs from 1 October of year Y to 31 March of year Y+1.
- `hdd_base15_total_degcday`: sum over the winter of max(0, 15 °C minus daily mean). Daily mean based, not an hourly building-simulation figure.
- `coldest_14d_mean_degc`, `coldest_14d_start`, `coldest_14d_end`: lowest 14-day running mean inside the winter window.
- `rank_coldest_by_hdd`: 1 is the coldest. Only complete winters are ranked; the current winter has `is_partial = True`.
- `t_mean_clim_degc`, `t_p10_clim_degc`, `t_p90_clim_degc`: day-of-year mean, 10th and 90th percentile of the daily mean over **1991 to 2020** (the WMO normal period, but computed from this 14-city series, so values are higher than the DWD national normals). 29 February is left out and later days are shifted, so doy 60 is 1 March in every year. `ref_date_nonleap_2025` gives the calendar date of that doy. The earlier file used 2010 to 2025 (16 years) from Open-Meteo; the new baseline is not comparable with that one.

## Validation against Open-Meteo (ERA5 grid), 2010-01-01 to 2026-12-07, 6,185 days

DWD station series minus Open-Meteo series:

| Variable | Bias (K) | RMSE (K) | Correlation |
|---|---|---|---|
| daily mean | +0.23 | 0.51 | 0.998 |
| daily minimum | -0.27 | 0.80 | 0.994 |
| daily maximum | +0.69 | 0.93 | 0.998 |

- The bias of the daily mean is seasonal: +0.4 to +0.6 K from December to April, about 0 K from August to October, about +0.15 K in May to July. In Dec to Mar it is +0.46 K (RMSE 0.63 K). It is largest in the cold season that matters for gas demand.
- The correlation of the day-to-day anomalies (seasonal cycle removed) is 0.993.
- Annual bias fell from +0.3 K (2010 to 2024) to about 0 K in 2025/26, and the summer bias changed sign (+0.15 K before, -0.2 K since 2025). There is no jump at the DWD historical/recent boundary, so this probably comes from the Open-Meteo archive side (not investigated; the archive data of the latest year is preliminary).
- Reading: the ERA5 grid (about 25 km) smooths city and airport station effects, so it has a smaller daily range (cooler maxima, warmer minima) and, in winter, is colder on average.

**Decision: the models use the DWD series.** The overall bias (0.23 K) is below the 0.3 K threshold, but the winter bias (0.46 K) is above it. DWD is preferred because it is the only source that gives one homogeneous method from 1950 (ERA5 via Open-Meteo is rate-limited for that length), it measures what the gas demand and peak load data relate to (people live where stations are), and it is updated daily without limits. Consequences:

- Anything fitted on the old 2010+ Open-Meteo series (gas demand regression, power peak-load fit) must be refitted on the new series; `model/gas_model.py` and `model/power_model.py` read the file on each run, but the cached model outputs and the site data were built with the old series and need a rebuild. Hard-coded temperature thresholds calibrated on the old series shift by about 0.2 to 0.5 K.
- The 16-day forecast still comes from Open-Meteo (model grid values). Its values are therefore about 0.2 to 0.5 K colder in winter than the DWD history on the same days, which makes anomalies against the 1991 to 2020 climatology look slightly too cold. If this matters for the near-term model, add the seasonal bias above to the forecast; not done here.

## Winter statistics from the DWD series (14-city weighted)

Mean December to February temperature by decade of the winter's start year (winter Y = December Y to February Y+1; 76 complete winters, 1950/51 to 2025/26):

| 1950s | 1960s | 1970s | 1980s | 1990s | 2000s | 2010s | 2020s (6 winters) |
|---|---|---|---|---|---|---|---|
| 0.93 | 0.16 | 1.79 | 1.40 | 2.02 | 1.90 | 2.84 | 3.44 |

Linear trend of the winter mean over the 76 winters (OLS on winter start year):

- December to March: **+0.375 °C per decade**, standard error 0.080 (0.074 with a Newey-West correction, 3 lags).
- December to February: +0.377 °C per decade, standard error 0.090 (0.084).

This is a big-city average: urban heat and the exclusion of the colder, rural, higher regions make the absolute values warmer than the national DWD area mean. The trend is of the same size as published national winter trends, but it should not be quoted as a national figure.

## Sources and licences

- **DWD Climate Data Center open data** (`https://opendata.dwd.de/climate_environment/CDC/`). Licence: Creative Commons BY 4.0 (CC BY 4.0), as stated in `Terms_of_use.txt` and `Nutzungsbedingungen_German.txt` in the CDC root (status May 2024) and on https://www.dwd.de/copyright (checked 2026-12-08). The older "Datenlizenz Deutschland - Namensnennung - Version 2.0" no longer applies to these data. Attribution: "Source: Deutscher Wetterdienst (DWD), Climate Data Center, daily station observations", and say that the values were processed (spliced, gap-filled, population-weighted).
- **Open-Meteo forecast** (`https://api.open-meteo.com/v1/forecast`, `forecast_days=16`) and **ensemble** (`https://ensemble-api.open-meteo.com/v1/ensemble`, `models=ecmwf_ifs025`). No API key. Open-Meteo states CC BY 4.0 for its API data and asks for attribution and non-commercial use of the free API; read the current terms at https://open-meteo.com/en/terms before commercial use (not re-checked in this run).

## Bright Sky as a second forecast source (tested, not wired in)

Bright Sky (`https://api.brightsky.dev/weather?lat=..&lon=..&date=..&last_date=..`, DWD MOSMIX, free, no key) was tested on 2026-12-08 for the same 14 cities (14 requests; the API takes one location per request). Weighted daily means were available for 10 days (to 2026-12-17), not 16, and there is no ensemble. Against the Open-Meteo deterministic forecast the mean difference was -0.39 K (mean absolute 0.62 K): close for days 1 to 6, 1.1 to 1.3 K colder from day 7 on. The ECMWF ensemble median and the deterministic forecast also differed by more than 1.5 K on some days, so Bright Sky sits inside the model spread. One day of comparison says nothing about accuracy, and it adds no new horizon or uncertainty information, so it is not used. Revisit if a forecast verification against DWD observations is built (store both forecasts daily for a few weeks first).

## Caveats

- Station series are not homogenised: station moves, instrument changes and changes in how DWD derives the daily mean (DWD documents such changes; not checked here) can shift single stations by a few tenths of a K. The trend above includes such effects.
- Offsets are constant per fallback, not seasonal. For Dortmund after 1999 the offset is extrapolated over decades.
- Last 1 to 2 days come from the preliminary recent product.
- The population weights are rounded figures, fixed for all years (no 1950 weights). Berlin's weight (3.7 million) is kept for the whole period.
