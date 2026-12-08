# Power adequacy and grid risk, Germany, winter 2026/27

Status 2026-12-08. All numbers with source URL are in `data/processed/power_adequacy_facts.csv`. [ESTIMATE] marks my own derivations; [UNVERIFIED] marks items seen only in search snippets.

## Bottom line
- The power system is tight on price, not (so far) on physical adequacy. On 2026-12-03 the day-ahead price averaged 558 EUR/MWh and peaked at 994 EUR/MWh (16:45-17:00) in a Dunkelflaute with cold weather; gas plants ran at about 19.2 GW and lignite at about 12.2 GW. No grid-operator warning of load shedding was found. The price level is driven by gas (TTF about 84 EUR/MWh on 12-02, THE 102 EUR/MWh on 10-29, versus under 30 at the start of 2026) after the Iran war and the near-closure of the Strait of Hormuz, plus low gas storage.
- The larger systemic risk is the gas-power link. If storage empties in a very cold Jan/Feb, gas-fired power (35.3 GW installed) competes with heating demand for gas.

## Installed capacity (Energy-Charts, GW; 2024 / 2025 / 2026)
- Lignite 15.2 / 14.8 / 14.8; hard coal 15.4 / 15.2 / 15.1; gas 35.7 / 35.3 / 35.3; oil 3.7 / 3.6 / 3.5; biomass 8.9 / 9.0 / 9.0; hydro 5.4 / 5.4 / 5.3; pumped storage 9.9 flat.
- Batteries: power 12.7 / 16.9 / 23.2 GW; energy 18.7 / 25.5 / 36.6 GWh. Wind onshore 63.6 / 68.2 / 72.6; offshore 9.2 / 9.7 / 11.8; solar AC 92.5 / 107.9 / 122.1. Nuclear 0.
- Caveat: it is not stated whether reserve plants are inside the coal and gas totals, so market-available controllable capacity is lower.
- Wind and solar nameplate says little about winter evenings: on 12-03 wind fell from about 20 GW to about 2 GW and solar peaked at about 7 GW.

## Reserves
- Netzreserve winter 2026/27: 7,407 MW (4,742 domestic, 2,665 abroad), up from 6,493 MW in 2025/26 (+914 MW); 8,274 MW for 2028/29 (BNetzA, 2026-05-22). A trade article quoting more than 9,200 MW conflicts; BNetzA is authoritative. Fuel split not found. Certain hard coal plants in the reserve must stay until 2031-03-31 and may not sell on the market.
- Kapazitätsreserve: 1,205 MW contracted for Oct 2024-Sep 2026. Volume for Oct 2026-Sep 2028 was 2 GW in a draft ordinance [UNVERIFIED]; tender result not found. Per the ministry it holds only gas plants.
- Reserve coal back to market: Montel estimates 7.8 GW of hard coal could return (January 2027 day-ahead more than 9% lower, power-sector CO2 up to +10%). The Economics Ministry is only examining it. A reported draft would allow reserve coal and oil plants to sell on the market after an emergency declaration, until 2028-03-31, costs via grid fees; not law as of 11-14, open whether a procedure starts. Critics: Uniper, EnBW, Greens, parts of SPD.

## New plants (Kraftwerksstrategie / StromVKG)
- StromVKG passed the Bundestag 2026-07-09. First tender 2026-11-03: 5,160 MW awarded to 11 bids (volume 4,500 MW; 41 bids, 11,958 MW), average 155.3 EUR/kW/year, cap 244. By state: NRW 2,118, Brandenburg 1,819, Saxony 910, Bavaria 269, BW 45 MW. LEAG won 7, RWE 3; six LEAG awards are fuel switches (Jänschwalde, Boxberg). Second bid date 2026-12-29. None of this helps this winter. Reported EU cost estimate up to 35.2 bn EUR to 2045.

## Adequacy assessments and past stress events
- ENTSO-E Winter Outlook 2026-27 (2026-11-13): favourable overall; risks only in Cyprus, Malta, Ireland, DK2, Finland, Northern Ireland. Germany is not mentioned in the press release; I did not read the full report, so there is no German LOLE/EENS figure here. Europe: RES +134 GW, batteries 38 GW, hard coal and lignite down nearly 6 GW, hydro reservoirs below average.
- BNetzA Versorgungssicherheitsmonitoring (Sept 2025): supply secure to 2035 only if targets are met and 22-36 GW of additional controllable capacity is built.
- Nov/Dec 2024 Dunkelflauten (5-7 Nov, 11-12 Dec): peak above 900 EUR/MWh; 35 of 1,464 hours above 300; market capacity left in the priciest hour only about 4.5 GW (6 Nov) and 3.4 GW (12 Dec), plus 12-13 GW reserves and balancing. No evidence of manipulation. The 2026-12-03 peak (994) exceeds 2024 despite no capacity shortfall reported.
- Peak load about 80 GW [ESTIMATE from a presentation, not an official maximum]. Import capacity (NTC) not found. 2025 imports 76.2 TWh; H1 2026 exports 33.9 TWh (+14.9%). In the 12-03 event neighbours were as expensive (Poland 946, Austria 892 EUR/MWh), so imports do not cap prices in a regional lull.

## Gas in power
- 2025 gas-fired generation 60.6 TWh (13.8% of generation, 2024: 13.0%; peak 95 TWh in 2020). Gas consumption 864 TWh (40% households/commerce, 60% industry; power not split out). [ESTIMATE] gas input for power and CHP about 120 TWh, roughly 14% of consumption.
- Storage 49.2% on 12-03 (65.6% a year earlier); 57.6% (142 TWh) on 11-12. INES: a 2010-like winter could empty storage by early Feb 2027; normal or mild winter suffices. Gas emergency plan at early-warning level; no higher level found. SEFE told to buy 8 TWh by 12-15; a 24 TWh strategic reserve is planned from winter 2027/28.

## In a gas shortage: plants and protected customers
- Protected customers (§53a EnWG, EU 2017/1938): households, social institutions such as hospitals, and gas plants that supply heat to households (heat share only). In the Notfallstufe the BNetzA acts as Bundeslastverteiler (EnSiG) and orders reductions. Per secondary sources the order is non-protected customers first, then system-relevant gas plants, protected customers last; BNetzA cannot rule out reductions reaching protected customers.
- §13f EnWG: TSOs can designate gas plants of at least 50 MW as system-relevant (BNetzA approval, normally up to 24 months); their gas supply is to be considered when curtailing under §16 EnWG. The plant list (BNetzA PDF, 2026-03-11) was not read, so total MW is unknown.

## Redispatch 2025
- Congestion management 3.08 bn EUR (2024: 2.95): conventional redispatch 1.18 bn, reserve standby 955 mn, reserve call-up 412 mn, renewable compensation 435 mn, countertrading 96 mn. Volume 30.3 TWh, conventional 6.2 TWh (+21%). BNetzA forecast for winter half 2025/26 about 17 TWh; no 2026/27 forecast found.

## Open gaps
Full ENTSO-E report, load and NTC data, reserve fuel split, Kapazitätsreserve 2026-28 result, §13f MW, December grid-stress news beyond the 12-03 price spike.
