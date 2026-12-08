# LNG supply to Germany and Europe, winter 2026/27: data and research

Status: 8 December 2026. Data: GIE ALSI/AGSI+ through 6 December 2026 (see `data/SOURCES_gie.md`), computed by `scripts/analyze_lng.py`
(`data/processed/lng_winter_summary.csv`, `lng_summary.json`). Web research: WebSearch/WebFetch on 8 December 2026. "Estimate" marks my own inference.

## 1. What the terminal data show

Definitions: sendout = gas fed into the grid per day (ALSI `sendOut`); DTRS = declared total reference sendout, i.e. the operators' declared regasification capacity; utilisation = sendout / DTRS. Winter = 1 October to 31 March; German terminals exist only since 16 December 2022, so winters 2021/22 (zero) and 2022/23 (from 16 Dec) are partial.

### Sendout per winter (TWh over Oct to Mar, monthly means in GWh/d)

| Region | Winter | TWh | Oct | Nov | Dec | Jan | Feb | Mar | DTRS at end (GWh/d) | Utilisation | Mean spare (GWh/d) | Peak 7-day mean (GWh/d) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DE | 2021/22 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | none | n/a | n/a | n/a |
| DE | 2022/23 (from 16 Dec) | 14.0 | 0 | 0 | 30 | 117 | 162 | 158 | 420 | 45.6 % | 157 | 214 |
| DE | 2023/24 | 36.6 | 210 | 195 | 212 | 207 | 168 | 204 | 534 | 50.1 % | 199 | 251 |
| DE | 2024/25 | 28.7 | 181 | 151 | 218 | 119 | 105 | 166 | 644 | 24.8 % | 478 | 292 |
| DE | 2025/26 | 66.8 | 270 | 351 | 411 | 367 | 328 | 472 | 833 | 45.6 % | 437 | 537 |
| DE | 2026/27 (to 6 Dec) | 19.2 | 222 | 322 | 442 | | | | 984 | 31.5 % | 623 | 471 |
| EU | 2021/22 | 516.6 | 1942 | 2460 | 2451 | 3460 | 3265 | 3480 | 5600 | 51.2 % | 2707 | 3849 |
| EU | 2022/23 | 690.8 | 3539 | 4086 | 3976 | 3775 | 3875 | 3538 | 6326 | 62.2 % | 2302 | 4440 |
| EU | 2023/24 | 670.6 | 3422 | 4166 | 3802 | 3567 | 3451 | 3581 | 7391 | 51.8 % | 3416 | 4363 |
| EU | 2024/25 | 648.8 | 2937 | 3261 | 3497 | 3491 | 4002 | 4233 | 7783 | 45.8 % | 4219 | 4452 |
| EU | 2025/26 | 787.3 | 4217 | 4312 | 4243 | 4266 | 4391 | 4530 | 7959 | 54.1 % | 3666 | 4986 |
| EU | 2026/27 (to 6 Dec) | 263.1 | 3686 | 4068 | 4467 | | | | 8219 | 48.2 % | 4216 | 4511 |

("EU" = ALSI EU aggregate, member states only, includes Germany, excludes the UK. Utilisation is the period sum of sendout over the period sum of DTRS; DTRS grew during several winters, which pulls it down.)

### Now (last 7 days to 6 December 2026)

| | Sendout (GWh/d) | DTRS (GWh/d) | Utilisation | Spare (GWh/d) | Unbooked primary capacity (GWh/d) | Record 7-day mean (GWh/d) |
|---|---|---|---|---|---|---|
| Germany, all | 429 | 984 | 43.6 % | 556 | 258 | 537 (to 8 Mar 2026) |
| EU, all | 4478 | 8219 | 54.5 % | 3741 | 621 | 4986 (to 3 Mar 2026) |

The "~54 % utilisation of ~0.8 TWh/d" quoted for Germany matches neither the ALSI DTRS (984 GWh/d, 43.6 % over the last 7 days) nor ENTSOG; it fits the EU aggregate (54.5 %) better. If a German figure of about 0.8 TWh/d is intended, it is the 2025/26 DTRS (833 GWh/d at the end of last winter); the DTRS rose to 984 GWh/d because of Mukran (see below).

### The spare capacity is mostly one terminal (Mukran)

| Terminal | DTRS (GWh/d) | Sendout last 7 d | Utilisation last 7 d | Last 28 d | Record 7-day mean | Unbooked |
|---|---|---|---|---|---|---|
| Wilhelmshaven 1 (Hoegh Esperanza) | 160 | 135 | 84 % | 27 % | 165 (Sep 2024) | 0 |
| Wilhelmshaven 2 (Excelsior) | 144 | 104 | 72 % | 72 % | 146 (Sep 2025) | 0 |
| Brunsbuettel (Hoegh Gannet) | 128 | 91 | 71 % | 68 % | 124 (Mar 2026) | 0 |
| Stade (Energos Force) | 140 | 97 | 69 % | 73 % | 121 (27 Nov 2026) | 0 |
| Mukran (Neptune / Energos Power) | 412 | 2 | 0.4 % | 10 % | 167 (Jan 2026) | 258 |
| Lubmin "Ostsee" (not in the DE DTRS sum) | 156 | none | n/a | n/a | 80 (Mar 2023) | 156 |

Reading (estimate): the four mainland terminals have a combined DTRS of 572 GWh/d and ran at about 427 GWh/d last week, so only about 145 GWh/d (25 %) is spare there, and Wilhelmshaven 1 already ran at 84 %. The remaining nominal spare capacity is Mukran, which nearly stood still in the last 7 days. Mukran has never exceeded 204 GWh/d on a day and 167 GWh/d as a 7-day mean (January 2026), about 40 % of its 412 GWh/d DTRS; the DTRS may count a second FSRU, which the sources below leave unclear. A realistic German ceiling is therefore the record level of the system, 537 GWh/d (7-day) and 618 GWh/d (single day, 11 November 2026), which is 110 to 190 GWh/d (0.1 to 0.2 TWh/d) above the last week, not the 555 GWh/d of nominal spare. Whether Mukran is limited by cargo supply, by grid connection, or by booking is not visible in GIE data; Deutsche ReGas said 80 % of Mukran's 2026 capacity was allocated (October 2025) and the terminal sits on the Baltic coast.

### Short-term flexibility (14-day ramps)

Ramp = increase of the 7-day mean sendout over the 7-day mean that ended 14 days earlier, winter months only, excluding windows where capacity changed by more than 5 % or where utilisation at the start was above 85 %.

| Region | Largest ramps (end of window: from to, GWh/d) |
|---|---|
| Germany | 25 Feb 2026: 234 to 509 (+275, +118 %); 12 Dec 2024: 107 to 292 (+186); 16 Oct 2024: 62 to 234 (+172); 1 Nov 2025: 238 to 369 (+131); 8 Dec 2025: 351 to 469 (+118) |
| EU | 16 Jan 2022: 2361 to 3538 (+1176, +50 %); 12 Mar 2021: 1748 to 2813 (+1064); 10 Nov 2019: 2766 to 3816 (+1049); 10 Jan 2019: 1773 to 2696 (+923); 3 Mar 2026: 4159 to 4986 (+827, +20 %) |

Meaning: Europe has shown it can lift sendout by 0.8 to 1.2 TWh/d within two weeks when prices pull cargoes in (December 2021 to January 2022 is the clearest case), but those episodes started from 40 to 60 % utilisation and ended at 51 to 64 % utilisation, i.e. the 7-day mean sendout has never exceeded 74 % of the declared EU capacity (30 November 2022) or 70 % of the German one (10 June 2024). Germany's own largest jumps are 0.2 to 0.3 TWh/d. The EU record for a single day is 5181 GWh/d (25 February 2026), 63 % of today's DTRS. The sendout ceiling is thus set by cargo arrivals and terminal-specific constraints, not by DTRS.

### Cross-check with ENTSOG (gas_flows_daily_by_group.csv)

Per terminal, ALSI and ENTSOG agree for Brunsbuettel, Stade and Mukran (daily correlation 0.997 to 0.999, sum ratio 0.995 to 1.009) and for Wilhelmshaven except in one period. Two differences matter for the model: (1) ENTSOG has no Lubmin/Ostsee terminal, which ALSI shows with 10.7 TWh in 2023 (explains the 2023 gap of 69.8 vs 59.0 TWh); (2) ENTSOG's Wilhelmshaven flow is about double the ALSI value from June to August 2025 (for example July 2025: 8.93 vs 4.27 TWh), about 11.6 TWh of overstatement, probably a double count at the interconnection point during the commissioning of Wilhelmshaven 2 (estimate; not resolved). In winter months and in 2026 both agree within a few percent. Details in `data/processed/gie_crosscheck.json`.

## 2. Research findings (web)

All items fetched 8 December 2026 unless stated. "Not found" means a search did not surface it, not that it does not exist.

### Short-term capacity at German terminals
- Deutsche Energy Terminal (DET) trader page (accessed 8 Dec 2026): only Wilhelmshaven 01 and 02 show running auctions (remaining Q4 2026 reserve capacity in daily PRISMA auctions until five days before each slot; 2027 capacity, first bidding round 22 to 23 September 2026, further rounds with falling reserve price). Brunsbuettel and Stade: "no auction planned". No volumes, results or sold capacity are published on the page. https://energy-terminal.de/kapazitaetsvermarktung/haendlerinformationen
- Take-up history: in the June/July 2025 round all 77 slots offered at Wilhelmshaven were taken by 23 participants (https://www.gasprocessingnews.com/news/2025/07/germany-fills-all-lng-regasification-slots-at-wilhelmshaven-terminals/). In October 2025 DET allocated all offered Brunsbuettel slots for 2 January to 26 May 2026 (https://www.bairdmaritime.com/shipping/tankers/gas/det-allocates-lng-regasification-capacity-at-brunsbuettel-for-2026). In the 25 to 26 November 2025 Wilhelmshaven auctions none of the slots was booked at 0.56 EUR/MMBtu, re-offered 9 to 10 December 2025 (https://www.bairdmaritime.com/amp/story/shipping/tankers/gas/germanys-det-reruns-lng-auctions-after-failure-to-allocate-slots; result of the re-run not found). S&P Global reported a successful Brunsbuettel short-term auction on 14 April 2026 (headline only; https://www.spglobal.com/energy/en/news-research/latest-news/lng/042326-atlantic-lng-players-sell-regas-slots-amid-unfavorable-spreads, page blocked for me). A summer 2026 Brunsbuettel round (1 June to 31 August 2026) was reported successful on DET's site (https://energy-terminal.de/en/news/news-detail/erfolgreiche-auktion-von-regasifizierungskapazitaten-am-terminal-brunsbuttel-fur-den-zeitraum-1-juni-31-august-2026); sold volumes not found.
- Reading (estimate): ALSI shows "unbooked" primary capacity of 0 at all four mainland terminals, so those terminals are sold out on paper, and what DET still auctions is Wilhelmshaven's reserve capacity for the rest of the year and 2027. The only unbooked capacity in the German system is Mukran (258 GWh/d) and Lubmin (156 GWh/d, not in the DTRS sum). I found no 2026 evidence of spot slots being taken up at a high price at the mainland terminals.
- Deutsche ReGas Mukran: all slots for the 2025/26 heating season and 80 % of 2026 allocated (Deutsche ReGas, October 2025; https://lngprime.com/europe/deutsche-regas-says-80-percent-of-mukran-lng-capacity-booked-in-2026/166878/). Operates one FSRU (Neptune) according to LNG Prime; a second FSRU (Energos Power charter terminated, a new MOL charter reported in a headline I could not read) is unclear. A 2027 short-term auction of 13 slots was scheduled for 2 June 2026, result not found (https://lngprime.com/europe/deutsche-regas-mukran-fsru-continues-to-boost-regas-volumes/176467/ and related). 2026 utilisation: ALSI shows 14.9 TWh sendout in 2026 until 6 December, with the last week near zero.
- FNB Gas (19 August 2026): German LNG terminals can cover just under 10 % of total demand on a typical winter day; "LNG alone is not enough" (https://fnb-gas.de/en/news/transmission-system-operators-report-historically-low-storage-levels/).

### EU LNG imports by origin in 2026
- Kpler data via Reuters/Clyde Russell, 16 November 2026: Europe's LNG imports 10.11 Mt in November (estimate, up from 8.99 Mt in October and the highest since March, but below 11.81 Mt in November 2025); 2026 total estimated at 117.95 Mt vs record 125.2 Mt in 2025. Qatar shipped 2.09 Mt in October (global exports through Hormuz, about one third of the 6.09 Mt monthly average before 28 February), up from zero in April. The US is the top supplier; no origin percentages given. https://www.bairdmaritime.com/shipping/tankers/gas/opinion-cold-snap-fears-push-europe-to-pull-more-lng-away-from-asia-but-is-it-enough (also https://zawya.com/en/insights/europe-draws-lng-from-asia-but-not-fast-enough-russell-2277987)
- Qatar was about 8 % of EU LNG imports in 2025 (ACER via Euronews, 8 July 2026; https://euronews.com/my-europe/2026/07/08/eu-faces-tougher-gas-storage-refill-task-as-winter-looms-and-high-prices-bite). I did not find a 2026 Qatar share for Europe or a published US share; an IEEFA tracker projects about two thirds of Europe's 2026 LNG from the US (forecast, snippet only; https://ieefa.org/european-lng-tracker). S&P Global (2 December 2026): Europe took 59 % of US LNG cargoes loaded in November, about 70 % including Turkey (destination share of US exports, not an origin share; page blocked, snippet only).
- IEA Global Gas Security Review, 3 November 2026: loadings from Qatar and the UAE fell by more than 60 bcm between March and October 2026; global LNG supply down 3 % (almost 20 bcm) in 2026; Hormuz assumed largely disrupted at least until end of 2026. https://www.iea.org/news/low-storage-buffers-in-europe-could-prolong-global-gas-market-tightness-well-into-2027

### Prices, spreads, diversion
- North Asia spot LNG 31.30 USD/MMBtu in the week to 13 November (32.50 on 30 October; 10.40 before the strikes of 28 February); Asian imports in November estimated 21.32 Mt vs 22.75 Mt a year earlier, China heading for its lowest imports since 2018 (Russell/Kpler, as above). Platts JKM above 30 USD/MMBtu on 19 October for the first time since December 2022 (S&P Global, 22 October 2026, snippet only).
- TTF: front month about 83.8 to 84 EUR/MWh on 1 December 2026 (one secondary report; not confirmed on ICE), above 100 EUR/MWh intraday on 28 October (S&P Global, snippet only; https://www.spglobal.com/energy/en/news-research/latest-news/natural-gas/102826-european-gas-price-tops-100mwh-intraday-ice). At about 84 EUR/MWh (about 28 USD/MMBtu at 1.17 USD/EUR, an estimate), TTF would be a few USD below the JKM level quoted for mid-November, but the dates and sources differ; I found no clean JKM-TTF spread for December 2026. Treat the spread as unknown.
- Mid-2026 diversion evidence: S&P Global (4 June 2026) reported narrow LNG-TTF spreads made imports into Northwest Europe uneconomical and a cargo was diverted from Germany to China and then South Korea (snippet only). Kpler's analyst said in July that European buyers had not bid aggressively (Euronews, above). In May and June 2026 EU LNG imports were 2.37 Mt below 2025.
- Lead times (general, not found for 2026): a cargo can be redirected while at sea; diversion from the Atlantic to Europe takes days to two weeks of sailing depending on position, and the US Gulf to Northwest Europe takes about 10 to 14 days (estimate, standard shipping times, not sourced).

### What analysts say about Jan to Mar 2027
- IEA (3 November 2026): storage lowest in more than a decade; in a cold winter with continued Hormuz disruption EU storage could fall below 10 % of working capacity by end of March 2027; competition for flexible cargoes may intensify because Asian and South American importers have little storage; North American supply growth is helping. https://www.iea.org/news/low-storage-buffers-in-europe-could-prolong-global-gas-market-tightness-well-into-2027
- ACER (7 July 2026): the 90 % storage target needed LNG imports 13 % above 2025; ENTSOG said regasification capacity can offset low storage "only if adequate LNG supplies are secured"; in late October ACER warned of higher EU LNG demand in a severe winter with additional LNG mainly from the US (S&P Global, 27 October 2026, snippet). https://acer.europa.eu/news/eu-will-need-higher-lng-imports-refill-gas-storage-ahead-winter
- ENTSOG winter outlook (reported by S&P Global, 8 October 2026, snippet): cold-weather scenario shows EU storage falling to about 11 % if LNG imports are limited. EU ban on Russian LNG imports planned from the start of 2027 adds pressure (snippet).
- INES (S&P Global, 10 November 2026, snippet): a very cold winter could cause a monthly German shortfall of up to 6.6 TWh; LNG terminals and pipelines alone cannot cover peak demand on the coldest days. BNetzA (S&P Global, 24 November 2026, snippet): supply risk low given mild December to February forecasts; Germany at 56.5 % on 24 November.
- Reuters/Kpler (16 November 2026): EU and UK inventories 810 TWh on 11 November, 200 TWh (20 %) below the 10-year average; Europe may need to keep buying to refill, keeping Asian spot prices high.
- Not found: ICIS or EWI statements specific to January to March 2027 (an EWI January 2026 outlook PDF could not be read by my tool); a Kpler or ICIS estimate of how many additional cargoes Europe can attract; January to March cargo-availability figures. These should be searched again with access to the paid sources.

## 3. Implications for the model (estimate)

1. German LNG feed-in above about 540 GWh/d (7-day) has never been seen; the model's cap of 800 GWh/d (`lng_cap_gwh`) is above the DTRS of the four mainland terminals plus anything Mukran has delivered (572 + about 170 = about 740 at best). 800 only holds if Mukran delivers at its record, so it is already an optimistic cap; the sustained ceiling to date is 540 GWh/d.
2. The upside from short-term sendout growth is 0.1 to 0.2 TWh/d over the last week, small against a storage withdrawal of 1.3 to 2.1 TWh/d now. The EU-wide spare capacity is large (3.7 TWh/d) but depends on cargoes that Germany must outbid.
3. Cargo supply, not regasification capacity, is the binding constraint; the sources agree that spot cargoes are scarce and contested with Asia.
