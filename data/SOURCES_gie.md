# GIE AGSI+ and ALSI (gas storage and LNG terminals)

Fetched by `scripts/fetch_gie.py` (idempotent, needs `AGSI_API_KEY` from `.env`; one key serves both platforms).
Analyses: `scripts/analyze_deliverability.py` (storage deliverability), `scripts/analyze_lng.py` (LNG).

## Endpoints

| Platform | Base URL | Query used | Notes |
|---|---|---|---|
| AGSI+ (storage) | `https://agsi.gie.eu/api` | `country=DE`, `type=eu`, `country=DE&company=<EIC>` | header `x-key`; `from`, `to`, `size` (max 300), `page` |
| ALSI (LNG) | `https://alsi.gie.eu/api` | `country=DE`, `type=eu`, `country=DE&company=<EIC>&facility=<EIC>` | same parameters |
| Listings | `.../api/about?show=listing` | operators and facilities with EIC codes and operational dates | used to find German companies and terminals |

Documentation: https://agsi.gie.eu/api (API page), https://alsi.gie.eu/api. The daily record is keyed by `gasDayStart` (gas day 06:00 CET to 06:00 CET the next day).
Recent days are revised for several days (status `E` = estimate, `C` = confirmed, `N` = no data), so the cache re-fetches the current and the previous calendar year on every run; older years are cached under `data/raw/gie/{agsi,alsi}/`.
Rate limits were not hit with a 0.6 s pause between calls (a full refresh takes about 20 to 40 minutes mostly because of the per-company series; `--no-company --no-facility` takes about 2 minutes).

## Fields (raw name, output column, unit)

AGSI+ (`agsi_de_daily.csv`, `agsi_eu_daily.csv`, `agsi_de_company_daily.csv`)
- `gasInStorage` `gas_in_storage_twh` (TWh); `full` `full_pct` (% of working gas volume); `trend` `trend_pct_pts` (change of fill vs previous day, percentage points)
- `injection`, `withdrawal`, `netWithdrawal` (GWh/d) as published by the operators (not derived from fill changes)
- `workingGasVolume` (TWh; varies over time as capacity is added or re-declared, 247.4 TWh now)
- `injectionCapacity`, `withdrawalCapacity` (GWh/d): technical capacity declared by the operators. For Germany it sits at 6.6 to 7.3 TWh/d since 2016 and does not fall with the fill level, so it is NOT a fill-dependent deliverability curve (see `data/research_lng.md` and the deliverability section of the report).
- `contractedCapacity`, `availableCapacity` (TWh, working gas), `coveredCapacity` (%), `consumption`, `consumptionFull`; `status` (C/E/N); `updated_at`

ALSI (`alsi_de_daily.csv`, `alsi_eu_daily.csv`, `alsi_de_facility_daily.csv`)
- `sendOut` `sendout_gwh_d` (GWh/d); `dtrs` `dtrs_gwh_d` (declared total reference sendout, the declared regasification capacity, GWh/d)
- `inventory.gwh` / `inventory.lng` (GWh / 1000 m3 LNG in the tanks); `dtmi` (declared total maximum inventory, GWh and 1000 m3)
- `contractedCapacity`, `availableCapacity` (GWh/d of regasification capacity contracted / not contracted in the primary market), `coveredCapacity` (%), `status`
- Germany has data only from 2022-12-16 (first terminal Wilhelmshaven 1); the EU aggregate (member states, without the UK) starts 2012-01-01.

## Derived files (data/processed/)

| File | Content |
|---|---|
| `agsi_de_daily.csv`, `agsi_eu_daily.csv` | AGSI+ Germany and EU aggregate, 2011-01-01 to today |
| `agsi_de_company_daily.csv` | per German storage operator (company aggregate) |
| `alsi_de_daily.csv`, `alsi_eu_daily.csv`, `alsi_de_facility_daily.csv` | ALSI Germany, EU, per German terminal |
| `gas_storage_de_daily.csv` | rewritten from AGSI+ (same columns as before; `source` = "GIE AGSI+ ..."; `net_injection_gwh_d` = injection minus withdrawal; full history from 2011) |
| `gas_storage_history_by_winter.csv`, `..._twh.csv` | day index from 1 Oct, one column per winter 2011/12 to 2026/27 (columns named `winter_2011_12_fill_pct`; `month_day` uses a non-leap calendar) |
| `storage_deliverability_curve.csv`, `_company.csv`, `_summary.json` | observed withdrawal by fill bin vs published capacity vs the model curve |
| `lng_winter_summary.csv`, `lng_summary.json`, `lng_de_terminal_monthly_sendout.csv` | LNG analysis |
| `gie_crosscheck.json` | AGSI vs the earlier BNetzA-derived series; ALSI vs ENTSOG terminal flows |

The previous BNetzA-derived `gas_storage_de_daily.csv` is kept as `data/raw/gie/bnetza_gas_storage_de_daily_original.csv` for the cross-check.
Note: `scripts/fetch_gas_storage.py` still writes `gas_storage_de_daily.csv` and `gas_storage_history_by_winter.csv` from BNetzA; running it overwrites the AGSI versions, so run `fetch_gie.py` afterwards (or retire that part of the old script).

## Licence and terms

Source: "Data Usage Rules & Source Referral", https://agsi.gie.eu/data-usage (read on 2026-12-08).

- All data on the GIE Transparency Platforms is free of charge to the public and via the API.
- "Data can be used, embedded, grouped, repackaged, divulged in any way, shape or format you see fit on the explicit condition that a clear indication on GIE as data source is mandatory."
- Minimum: a mention or credit to GIE, AGSI or ALSI as data source (for example "Source: GIE AGSI+" or "GIE ALSI") underneath the data; in tickers or data feeds include "GIE" in the name.
- GIE may withdraw API keys of users who do not credit the source (registration includes a consent checkbox for this).
- The disclaimer (https://agsi.gie.eu/disclaimer) says the data is for information only, without warranty, and may be changed or removed without notice. The site footer reads "(c) GIE AISBL"; no formal licence (such as CC BY) is named.

Conclusion for this repository: committing and publishing the derived CSVs in a public GitHub repository is allowed, provided every published file or page that uses them names GIE (AGSI+/ALSI) as the source. This file, the `source` column of `gas_storage_de_daily.csv`, and the README/site footer are the places to carry that credit. Remaining caveat: there is no explicit licence text with a version or SPDX identifier, so the permission rests on the usage-rules page; keep a dated copy of the quote above. The raw JSON cache in `data/raw/gie/` is covered by the same rule; it is large, so consider adding it to `.gitignore` and committing only the processed CSVs. The API key must never be committed (`.env` only).

## Storage deliverability evidence (Germany; `scripts/analyze_deliverability.py`)

- AGSI+ `withdrawalCapacity` is the operators' technical capacity, 6.6 to 7.3 TWh/d since 2016 (7.07 TWh/d now), constant across fill levels, so it is no deliverability curve. The highest withdrawal ever published for Germany is 3.995 TWh/d (13 March 2014, 61.6 % fill); the second highest is 3.81 TWh/d (27 February 2018, 28.1 % fill). Demand, not storage, limited those days, so observed maxima are lower bounds.
- Lowest fill ever observed since 2011: 14.1 % (2 April 2018); no day below 10 %. Anything the model assumes below about 14 % fill is extrapolation.
- Bottom-up check (`storage_deliverability_bottom_up.csv`): sum over the 27 German operators of the maximum each delivered while its own fill was in the bin (non-simultaneous maxima, so optimistic): about 5.3 to 5.6 TWh/d for own fill of 30 to 70 %, 3.7 TWh/d at 20 to 30 %, 2.4 at 10 to 20 %, 1.1 below 10 % (small operators only). Own fill differs from the national fill, so this is a rough guide.
- The model's default curve (`w_default`) is exceeded by observed withdrawal on 9 days (8 days between 26 February and 21 March 2018 at 16 to 30 % fill, by up to 1.18 TWh/d; one on 28 February 2025 at 33.9 % fill, by 0.19 TWh/d); `w_optimistic` on 5 days; `w_high` never. Details: `storage_deliverability_summary.json`.
