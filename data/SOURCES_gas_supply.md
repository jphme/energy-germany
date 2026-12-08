# Sources: German gas supply side and gas market (task gas_market)

Fetched on 2026-12-08 by `scripts/fetch_gas_supply.py` (re-runnable: `uv run --frozen python scripts/fetch_gas_supply.py`;
`--build-only` rebuilds the ENTSOG tables from the saved raw files without downloading). All downloads are public and need no key.
The script was run in full once; the ENTSOG download takes about 15 minutes because the API throttles ("Too many exports are running"), which the script handles with back-off.

## Processed files (data/processed/)

| File | Content | Unit / period | Source |
|---|---|---|---|
| `the_gas_consumption_daily.csv` | Daily German gas consumption: `slp_gwh` (standard load profile customers: households, commerce), `rlm_gwh` (metered large consumers incl. gas power plants, industry), `total_gwh`; H/L-gas split only from 2021-10 | GWh per gas day (06:00-06:00); 2016-10-01 to 2026-12-08 (3,721 rows, no gaps) | THE aggregated consumption data (API behind tradinghub.eu "Aggregierte Verbrauchsdaten") from 2021-10-01; before that sum of the archive files of both former market areas GASPOOL (2016-10 to 2021-09, MWh) and NetConnect Germany (2011-04 to 2021-09, kWh). |
| `gas_flows_daily_by_group.csv` | Daily gas flows into (`import_*`) and out of (`export_*`) Germany by neighbour country and by LNG terminal, plus totals (`import_total_gross`, `export_total_gross`, `net_import`) | GWh/d, 2021-10-01 to 2026-12-07 (complete gas days only) | ENTSOG Transparency Platform, indicator Physical Flow, German TSOs, own de-duplicated aggregation |
| `gas_flows_daily.csv` | The same flows at point level (point key, label, operator, direction, status confirmed/provisional); 76.9k rows | GWh/d | ENTSOG |
| `gas_storage_flows_entsog_daily.csv` | Daily withdrawal and injection summed over German storage points, with Austrian-located sites (Haidach, Haiming, Wolfersberg, Inzenham) shown separately | GWh/d | ENTSOG |
| `gas_supply_capacities.csv` | Capacities and demonstrated flows, one row per item with unit, basis, source URL and note (import means and 99th percentiles, ENTSOG firm capacities where published, LNG regasification, storage working volume and withdrawal, FNB/INES system figures) | GWh/d, bcm/a, TWh, pct | ENTSOG, DET, SciGRID, INES/FNB Gas, GIE via S&P |
| `gas_supply_capacities_entsog_raw.csv` | Raw ENTSOG firm technical, booked and available capacity (7-day mean) for all German TSO points with data | GWh/d | ENTSOG |
| `gas_storage_withdrawal_envelope_observed.csv` | Observed maximum and 95th percentile of daily storage withdrawal by fill-level band (2025-04 to 2026-12) | GWh/d | derived from `gas_storage_de_daily.csv` (BNetzA fill series, produced by the storage task) |
| `gas_price_daily.csv` | THE Gastagesindex (daily gas price index of the German market area) and balancing energy prices | EUR/MWh, gas days 2021-10-01 to 2026-12-09 (1,896 rows; last two days preliminary) | THE (Ausgleichsenergiepreise API) |
| `gas_status_facts_web.csv` | 29 sourced facts from web research: alert level, storage fill, INES scenarios, LNG capacities, prices, government measures, each with URL and caveat | mixed | see column `source_url` |

Raw data: `data/raw/the/` (THE JSON responses), `data/raw/the_archive/` (GASPOOL and NCG archive zips and csv), `data/raw/entsog/<indicator>/DE-TSO-xxxx.json.gz` (all ENTSOG responses per German TSO), `data/raw/web/` (INES/FNB Gas paper and INES press release HTML).

## Key numbers (verified)

* Consumption 1 Nov to 5 Dec, mean per day: 2026 = 3,617 GWh/d; 2025 = 3,314; 2024 = 3,304; 2023 = 3,195; 2022 = 2,824; 2021 = 3,623; 2020 = 3,527; 2019 = 3,620; 2018 = 3,395. So this November is about 9 % above last year (colder, or less saving) and close to the pre-crisis level.
* Calendar-year totals from the THE series: 2024 = 838 TWh, 2025 = 865 TWh (BNetzA reports 864 TWh for 2025, so the series reproduces the official number).
* Imports 1-7 Dec 2026, mean: 3,202 GWh/d gross (Norway 1,470; Netherlands 625; Belgium 648; LNG 454; exports 721, of which Switzerland 294, Austria 203, Netherlands 88, Czechia 86, Poland 49). Same week 2025: 3,298 gross; 2024: 2,633; 2023: 2,890.
* BNetzA weekly report 30 Nov to 6 Dec 2026: pipeline imports 19.6 TWh (2,800 GWh/d, matches ENTSOG 2,748), LNG 3.1 TWh (443 GWh/d, matches ENTSOG 454), LNG utilisation 54.3 %.
* LNG: Wilhelmshaven 254 GWh/d, Stade 110, Brunsbuettel 87, Mukran about 2 (idle) in the last week; highest daily total in three years (99th percentile) 517 GWh/d.
* Storage withdrawal (ENTSOG incl. Austrian-located sites, 1-7 Dec): 1.2 to 1.9 TWh/d; BNetzA-derived series shows 1.2 to 2.8 TWh/d. Observed maximum over the winters since 2021: 3.3 TWh/d (winter 2024/25).
* THE Gastagesindex: 79.3 EUR/MWh on 2026-12-08 (preliminary), 82.8 on 12-07, 87.9 on 12-03; yearly means: 2021 = 95.2, 2022 = 123.8, 2023 = 41.2, 2024 = 34.7, 2025 = 37.2, 2026 = 58.1; maximum of the series 311 EUR/MWh (26 Aug 2022). Pre-crisis comparison level: about 30 EUR/MWh before the Iran war (press reports).
* BNetzA, 8 Dec 2026: alert stage of the Notfallplan Gas lifted (it had applied since 23 June 2022); early-warning stage applies since 1 July 2025; "supply stable, risk of strained supply low"; storage 47.4 % (117.3 TWh), well below earlier years; a comparatively low end-of-winter level is likely.
* INES November update (10 Nov 2026): storage 61 % on 1 Nov (target 70 %); normal and warm winters covered; cold winter like 2010 gives gaps of 6.6 (Jan), 6.2 (Feb), 5.9 TWh (Mar 2027), single days up to 1.7 TWh/d. Next INES update 12 Jan 2027.
* FNB Gas/INES (Oct 2026): total storage capacity about 250 TWh; imports from Norway, Netherlands, Belgium and LNG together about 3 TWh/d; demand on very cold days up to 6 TWh/d, so storage must deliver more than 3 TWh/d; storage should still be about 35 % full on 1 Feb to keep enough withdrawal capacity until the end of winter (actual: 31.9 % on 1 Feb 2026).
* Storage on 1 Nov: 99.2 % (2022), 99.8 % (2023), 98.2 % (2024), 75.1 % (2025), about 61 % (2026); on 1 Feb: 35.9 % (2022), 78.3 % (2023), 74.4 % (2024), 55.2 % (2025), 31.9 % (2026).

## How the ENTSOG numbers are de-duplicated and why

ENTSOG publishes each flow by German TSO and by TSO-specific point key; the generic interconnection keys (e.g. ITP-00209) carry no data, and the same gas is often reported by two TSOs. `scripts/fetch_gas_supply.py` therefore downloads all German TSOs and keeps one explicit (point, operator) pair per physical flow (dictionaries `IMPORTS` and `LNG` in the script). The choice was checked against the BNetzA press release of 2026-01-12 for 2025:

| 2025, TWh | ENTSOG (this aggregation) | BNetzA |
|---|---|---|
| Norway | 456 | 454 (44 % of 1,031) |
| Netherlands | 250 | 247 (24 %) |
| Belgium | 214 | 216 (21 %) |
| LNG | 106 | 106 |
| Total imports | 1,031 | 1,031 |
| Exports Austria | 100 | 102 (46 % of 221) |
| Exports Switzerland | 30 | 29 (13 %) |
| Exports Czechia | 93 | 57 (26 %) |
| Exports total | 256 | 221 |

The Czech export figure (VIP Brandov) is about 35 TWh higher than the BNetzA figure; the likely reason is a different treatment of onward transit (not verified). Use `export_total_gross` with this in mind; net imports are therefore slightly understated (by about 35 TWh per year, roughly 100 GWh/d).

Dropped as duplicates: ITP-00126 and ITP-00188 (= Dornum ITP-00525 seen by other TSOs), ITP-00081 (identical to ITP-00105, correlation 1.00), ITP-00056 (= VIP Oberkappel ITP-00539), second operators of ITP-00019 and ITP-00227, a second operator for Mukran (LNG-00079), and the two storage points Etzel ESE (GUD) and Etzel EGL (GASPOOL) that OGE reports as well. Storage withdrawal from ENTSOG correlates 0.96 with the BNetzA-derived series but its German-only part covers about 79 % of it (about 96 % including the Austrian-located sites); treat ENTSOG storage flows as an independent estimate, not as the official series.

## Not obtained or only partly obtained

1. THE consumption before 2016-10: the NCG archive goes back to 2011 but the GASPOOL archive starts 2016-10, so the combined German series starts 2016-10-01. This covers the requested start of 2018. The status column marks the last days as preliminary: RLM values for 2026-12-07 and 12-08 are not yet published (so `total_gwh` is empty there) and the RLM value of 2026-12-04 (3,281 GWh) looks high for a preliminary number.
2. ENTSOG firm technical capacity is published for only a few points (VIP THE-ZTP 615 GWh/d, VIP TTF-THE-H 562, VIP Germany-CH 317); Norway and the LNG points publish no technical capacity at the German side. For those the table gives demonstrated flows (99th percentile) instead. Booked capacity is in the raw capacity table.
3. Maximum storage withdrawal as a function of fill level: no public curve exists. The only published number is the technical value at full storage (about 7,087 GWh/d, secondary source quoting AGSI, not verified because AGSI needs a free API key that was not provided). FNB Gas/INES describe the decline qualitatively and give the 35 % rule for 1 February. The file `gas_storage_withdrawal_envelope_observed.csv` gives observed maxima per fill band; these are lower bounds because withdrawal followed demand, not capacity (e.g. 1.7 TWh/d at 15-25 % fill in March 2026, 3.2 TWh/d at 45-55 % in January 2026).
4. Gas price: only the THE Gastagesindex (daily, official, free) was downloaded. No TTF front-month series was fetched, because the free sources found (Yahoo Finance, Trading Economics) have no documented public download. Press reports put TTF at about 76-78 EUR/MWh on 7-8 December 2026 (aggregator articles, see `gas_status_facts_web.csv`).
5. Working gas volume: 246.5 TWh (GIE as relayed by S&P) versus "about 250 TWh" (FNB/INES) versus 247.4-247.5 TWh (other sites); the storage task file uses 247.5 TWh.
6. Several news items come from search summaries because the pages returned HTTP 403 (S&P Global, Argus): the weather outlook "generally mild" (DWD seasonal forecast), the 61.8 % peak fill in October and the withdrawal record of about 2.07 TWh/d on 3 December (aggregator article only). These are marked as such in `gas_status_facts_web.csv` and should be checked before they are quoted.
7. Attempted but unusable: ENTSOG `/AggregatedData` for Norway (no Norwegian TSO reports there); ENTSOG point keys from `/Interconnections` for Norway, Belgium physical points (HTTP 404 "No result found").

## URLs

* THE consumption page: https://www.tradinghub.eu/de-de/Ver%C3%B6ffentlichungen/Transparenz/Aggregierte-Verbrauchsdaten ; JSON endpoint https://api.tradinghub.eu/api/website/evoq/GetAggregierteVerbrauchsdatenTabelle?DatumStart=2021-10-01&DatumEnde=<today>&GasXType_Id=all
* THE archive pages: https://tradinghub.eu/de-de/Ver%C3%B6ffentlichungen/Downloadcenter/Archiv-GASPOOL and .../Archiv-NetConnect-Germany (files `verbrauchsdaten-gesamt[1].zip`, `Aggregierte Verbrauchsdaten NCG_31012022.zip`)
* THE price pages: https://tradinghub.eu/de-de/Ver%C3%B6ffentlichungen/Preise/Ausgleichsenergiepreise ; endpoints `GetAusgleichsenergieFinalTabelle` and `GetAusgleichsenergieVorlaeufigTabelle` on api.tradinghub.eu
* ENTSOG: https://transparency.entsog.eu/api/v1/operationaldatas (parameters operatorKey, indicator, from, to, periodType=day)
* BNetzA situation report: https://www.bundesnetzagentur.de/DE/Gasversorgung/aktuelle_gasversorgung/start.html ; 2025 figures: https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/EN/2026/20260112_GAS.html
* INES September documentation: https://energien-speichern.de/wp-content/uploads/2026/09/INES-Gas-Szenarien_Dokumentation_September-Update_final.pdf ; November press release: https://energien-speichern.de/ines-gas-szenarien-niedrige-speicherfuellstaende-gefaehrden-versorgungssicherheit-bei-extremer-kaelte/ ; FNB Gas/INES paper: https://energien-speichern.de/wp-content/uploads/2026/10/FNB-INES-Impuls_Versorgungssicherheit-mit-Speichern-im-aktuellen-und-zukuenftigen-Erdgassystem.pdf
* LNG terminals: https://energy-terminal.de/en/terminals ; https://www.scigrid.de/lng-terminal-monitor.html
* Government measure (SEFE, 8 TWh by 15 Dec): https://oenergetice.cz/en/germany/germany-reverses-course-on-gas-orders-state-importer-to-replenish-unusually-low-stocks

## Licence and caveats

THE and ENTSOG data are published for public use (ENTSOG: free use with source reference; THE: public transparency obligation under EU Regulation 715/2009); no explicit licence text was found for the THE endpoint, so cite "Trading Hub Europe" when publishing. INES, BNetzA and press content is cited, not copied. ENTSOG flows are partly provisional (column `flow_status`). Gas days run from 06:00 to 06:00; the date is the day on which the gas day starts. Energy is in GWh of gross calorific value as reported.
