# Sources: gas storage, gas consumption, imports (fetched 2026-12-08)

Script: `scripts/fetch_gas_storage.py` (re-runnable). Raw responses: `data/raw/bnetza/`, `data/raw/eurostat/`, legal text in `data/raw/legal/`.
AGSI+ (GIE) was NOT used (needs a registered key). BNetzA's storage numbers originate from AGSI+ (BNetzA states this on its page).

## Files in data/processed/
| File | Content | Unit / period | Source |
|---|---|---|---|
| gas_storage_de_daily.csv | Daily German storage: fill_pct (source value), storage_twh, injection/withdrawal/net_injection_gwh_d (derived), working_gas_volume_twh | 2025-04-01..2026-12-06 | BNetzA CSV id 870304 |
| gas_storage_history_by_winter.csv | Day index from Oct 1, fill_pct per winter (only 2025/26 and 2026/27 exist at daily resolution) | pct | BNetzA |
| gas_storage_eurostat_monthly.csv | End-of-month closing stock, national territory | TWh (gross calorific value; TJ/3600), 2008-01..2026-09 (valid from 2012-02) | Eurostat nrg_stk_gasm (STKCL_NAT, TJ_GCV) |
| gas_storage_eurostat_by_winter.csv | Stock at start of day (Oct 1 = end Sept ...) per winter 2012/13..2026/27 | TWh | Eurostat |
| gas_storage_summary.csv | Current values, net withdrawal 7/14/30 d, same-date comparisons | mixed | derived |
| bnetza_gas_consumption.csv | Monthly mean consumption 2026: Haushalt & Gewerbe (SLP), Industrie (RLM), total 2025, avg 2018-2021, temperature; change vs avg 2018-2021 (derived by BNetzA) | GWh/Tag, %, degC; Jan-Nov 2026 | BNetzA ids 870328, 870324/308/316 |
| bnetza_gas_consumption_weekly.csv | Weekly temperature (2018-21 avg, 2024, 2025, 2026) and weekly consumption change vs avg 2018-2021 | degC, %; weeks 1-48 of 2026 | BNetzA ids 870332, 870326/310/318 (THE, DWD) |
| gas_imports.csv | Daily pipeline imports by country + LNG + total | GWh/Tag, 2022-01-01..2026-12-07 | BNetzA id 870296 |
| gas_exports.csv | Daily exports by country | GWh/Tag, 2022-01-01..2026-12-07 | BNetzA id 870298 |
| gas_lng_utilisation.csv | LNG terminal utilisation (DE, BE/NL/Dunkirk, rest EU) | pct, 2022-12-16..2026-12-06 | BNetzA id 1115558 |
| gas_production_de.csv | Domestic production | GWh/Tag, 2022-01-01..2026-12-07 | BNetzA id 870300 |

URL pattern: `https://www.bundesnetzagentur.de/SiteGlobals/Functions/SVG/_functions/csv_export.html?view=renderCSV&id=<id>`; situation text `https://www.bundesnetzagentur.de/DE/Gasversorgung/aktuelle_gasversorgung/artikel.html`; Eurostat `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/nrg_stk_gasm?format=SDMX-CSV`.
License: BNetzA data published openly on its site (no explicit license found, attribute "Bundesnetzagentur"); Eurostat: CC BY 4.0.

## Caveats
- BNetzA daily storage values are preliminary and can change retroactively; last value is 2026-12-06 (published 2026-12-08).
- **TWh and GWh/d are derived**: BNetzA publishes only %. The working gas volume is calibrated from the BNetzA text "47,4 % (117,3 TWh)" (2026-12-08) = ~247.5 TWh (rounding error ~0.3 TWh) and assumed constant for 2025-26. Injection/withdrawal are NET changes of the fill level, not gross flows.
- **No public daily series before 2025-04-01 was reachable.** Tried and rejected: AGSI+ API (key required, not used), energy-charts.info API (no gas storage endpoint), INES (energien-speichern.de, interactive Dash map without download), opendata.swiss (HTTP 403), gasspeicherstand.de (its CSV export is a front-end to AGSI; its backend API is undocumented, not used), a Zenodo daily series 2011-2026 mentioned in a web search (record not found via Zenodo API). Prior winters therefore come from Eurostat at **monthly** resolution (month-end stock, gross calorific value). Eurostat vs BNetzA cross-check: 2025-09-30 187.7 vs 189.8 TWh, 2025-11-30 165.4 vs 166.1 TWh, 2026-09-30 139.7 (Eurostat, provisional) vs 143.6 TWh. Eurostat reports 0 before 2012-02; set to NaN.
- If daily history since 2015 is wanted: manual export from agsi.gie.eu (Data overview, Germany, range All, CSV) or an AGSI key.
- BNetzA imports/exports live export currently returns only the current year; the 2022-2025 rows come from an earlier fetch on 2026-12-08 13:32 stored as `data/raw/bnetza/*_snapshot_*.csv` and merged by the script.
- BNetzA "Gesamtverbrauch 2025" column is 2025 monthly means; the 2026 columns have no year in the header (assumed 2026 from the `Durchschnittstemperatur 2026` column).

## Legal storage targets (verified)
- Gasspeicherfüllstandsverordnung (GasSpFüllstV) of 2025-05-05, BGBl. 2025 I Nr. 130, https://www.gesetze-im-internet.de/gasspf_llstv_2025/BJNR0820A0025.html : per facility 1 Nov 80 % (45 % for Bad Lauchstädt, Frankenthal, Hähnlein, Rehden, Stockstadt, Uelsen); 1 Feb 30 % (40 % for Bierwang, Breitbrunn, Inzenham-West, Wolfersberg). Expires with 2027-03-31. No later amendment found on the page (a 2026 amendment listed at BMWE could not be read: bot check).
- Government bill "Gesetz zur Einführung einer Gasreserve", Bundestag Drucksache 21/9575 (2026-12-04): fill-level rules (§§ 35a-35h EnWG) not extended, not applicable from 2027-03-31 (§ 35i); replaced by a strategic gas reserve of about 24 TWh (N-1: 30 days loss of main import infrastructure). Raw text in `data/raw/legal/`.
- BNetzA (2026-12-08): reaching the 1 Feb target is "not strictly necessary" for supply security; risk of shortage rated low; Frühwarnstufe since 2025-07-01.
