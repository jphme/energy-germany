# Power-adequacy stress model, Germany, winter 2026/27

Status 2026-12-08. Run: `cd /Users/jph/dev/energy-germany && uv run --frozen python model/power_model.py` (about 10 s). All parameters sit at the top of `model/power_model.py`; every judgement call there is marked ASSUMPTION and also listed in `model/out/power_summary.json` under `assumptions`.

Question the model answers: in a cold, windless, dark winter evening (17-19 h), is there enough supply to cover the peak load, and what changes if imports are limited or gas is rationed?

## Result in short

Margin = available supply minus peak load, in GW, hourly basis. "With reserve" adds the part of the domestic Netzreserve that can be fired within hours (2.4 GW, assumption).

| Scenario | Peak load | Available (market) | Margin | Margin with reserve | With a high peak (P90) | Verdict |
|---|---|---|---|---|---|---|
| S1 3 Dec 17:00 as observed (+4 C) | 73.2 | 76.8 | +3.6 | +6.0 | +6.0 | no shedding |
| S2 cold Dunkelflaute, -5 C | 75.4 | 82.3 | +6.8 | +9.2 | +6.1 | no shedding |
| S3 -10 C + Dunkelflaute | 77.1 | 79.9 | +2.8 | +5.2 | +2.1 | no shedding; at a high peak (P90) the margin is 2.1 GW, below the 3 GW operating reserve |
| S4 = S3, imports 5 GW | 77.1 | 69.3 | -7.8 | -5.4 | -8.5 | load shedding needed (5.4 GW) |
| S5 = S3, gas shortage | 77.1 | 66.1 | -11.1 | -8.7 | -11.8 | load shedding needed (8.7 GW) |
| S6 = S5, imports 5 GW | 77.1 | 55.5 | -21.7 | -19.3 | -22.4 | load shedding needed (19.3 GW) |

Reading: with imports near the demonstrated maximum (15.6 GW) the system covers even -10 C plus a Dunkelflaute, but the margin is thin (2.8 GW before reserve) and rests on three things: imports at their record, all coal and gas plants running at their best observed level, and a 6 GW block of supply that the public data do not show. Cut imports to 5 GW and the model needs rolling cuts of about 5 GW. A gas shortage on top costs 13.6 GW of gas output and is by far the largest single lever. S5/S6 do not model the reactions that a gas shortage order would trigger (see Limits). Sensitivities per scenario are in `power_summary.json` (`sensitivities_margin_with_reserve_gw`); the weakest assumptions move S3 by about +-2.5 GW each (and by -5 GW if the batteries are empty), and the breakeven gas output (gas level at which the margin with reserve is zero) is in `gas_needed_to_balance_gw`.

## 1. Peak load against temperature

Data: `smard_load_daily_history.csv` (hourly peak per day, SMARD grid load) and `temp_de_daily.csv`. Sample: winter weekdays Nov-Feb, winters 2017/18 to 2026/27 (690 days), Christmas to 2 January removed. I kept winter 2017/18 (only Jan-Feb exist) although the brief starts at 2018/19, because it holds the coldest days (-8.5 C); without it the slope is -0.36 instead of -0.34 GW/K.

Model: peak [GW] = level per winter + weekday effect + month effect + slope x daily mean temperature. OLS, residual sd 2.3 GW, R2 0.60.

- Slope: **-0.34 GW per K** (cluster standard error 0.04; leave-one-winter-out range -0.32 to -0.36). Below 0 C the slope is flatter (-0.13 GW/K) than above (-0.39), and the quadratic fit bends the same way, so the linear fit probably overstates the cold-end peak; I kept the linear fit because it is the cautious choice for adequacy.
- Level: the winter level fell about 6 GW in 2022/23 (energy crisis, industry; the reason is not isolated) and has risen about 1.2 GW per year since (expected weekday peak at 0 C: 69.3 GW in 2022/23, 71.1, 71.6, 73.1, 73.7 in 2026/27). A straight trend over 2018-2026 would be wrong, so each winter gets its own level; 2026/27 is estimated from November and early December only.
- Month effect: at equal temperature November is 1.2 GW below January, December and February 0.6 GW below. Scenarios use the mean of Dec, Jan and Feb.
- Expected weekday peak in 2026/27 (hourly mean, mid-winter), with a high value (expected + 1.28 residual sd):

| Daily mean | +5 C | 0 C | -5 C | -10 C | -12 C |
|---|---|---|---|---|---|
| Expected peak, GW | 72.0 | 73.7 | 75.4 | 77.1 | 77.8 |
| High (P90), GW | 75.1 | 76.8 | 78.5 | 80.2 | 80.9 |

- Check: 7 Dec (-0.2 C) was 77.5 GW hourly; the model expects 73.6 GW for a December weekday, so the day was 1.7 residual sd high. Day-to-day scatter of 2-3 GW is normal; the P90 column covers it.
- Hourly versus 15-minute: the 15-minute daily peak is on median 0.4 % above the hourly peak (7 Dec: 78.2 versus 77.5 GW). All scenarios use hourly values.
- Only 18 days in the sample are colder than -4 C and the coldest is -8.5 C. **-10 and -12 C are extrapolations**; Feb 2012 is not in the data.

Output: `model/out/power_peak_temp.csv` (rows `data_weekday` with fit and residual, rows `line_2026_27_level` from -12 to +9 C with P90).

## 2. Supply stack at the evening peak

Data: SMARD hourly generation by source and physical net imports, Nov-Feb 2023/24 to 2026/27 (new file `data/processed/smard_winter_hourly.csv`, produced by `uv run --frozen python scripts/fetch_smard.py --winter-hourly`). Evening = hours starting 17, 18 and 19 on weekdays. "Demonstrated available" = 99th percentile over the evenings of the last three winters (2024/25, 2025/26, 2026/27 so far; 537 hours), observed maximum alongside. 2023/24 is left out for coal and gas because the fleet was larger (lignite reached 16.3 GW then, 13.6 GW since). Full table: `model/out/power_stack_demonstrated.csv`.

| Component | Installed (GW) | P99 (GW) | Max (GW) | Used in S2-S6 (GW) | Basis |
|---|---|---|---|---|---|
| Lignite | 14.8 | 13.4 | 13.6 | 12.7 | P99 x 0.947 |
| Hard coal | 15.1 | 8.5 | 8.9 | 8.0 | P99 x 0.947 |
| Gas | 35.3 | 19.9 | 20.6 | 19.9 | P99 |
| Other conventional (waste, oil, others) | n/a | 2.5 | 2.7 | 2.5 | P99 |
| Biomass | 9.0 | 5.1 | 5.1 | 5.1 | P99 |
| Hydro (run-of-river and reservoir) | 5.3 | 2.5 | 2.7 | 2.2 | median of stress hours (weather dependent) |
| Pumped storage, generation | 9.9 | 5.9 | 6.3 | 5.9 | P99 |
| Batteries | 23.2 GW / 36.6 GWh | n/a | n/a | 5.0 | ASSUMPTION |
| Wind | 84.3 | | | 4.0 (S2), 1.7 (S3-S6) | capacity factor 5th / 1st percentile of evenings x 2026 fleet |
| Solar | 122.1 | | | 0 | dark at 17-19 h in winter |
| Other renewables (geothermal) | n/a | 0.14 | 0.14 | 0.12 | stress-hour median |
| Unreported supply | | | | 6.1 in total, of which 5.0 batteries | calibrated gap, see section 4 |
| Netzreserve, domestic | 4.742 | | | 2.4 | 50 % callable (ASSUMPTION) |
| Net imports | | | | 15.6 (S2, S3, S5), 5.0 (S4, S6) | maximum observed in winter evenings; 5 GW chosen |

Decisions that matter:

- Coal simultaneity factor 0.947: the single P99 values of lignite and hard coal occur in different hours and winters; the P99 of their sum is 5 % lower. Gas gets no haircut because it ran near its maximum in almost every stress hour.
- Oil is inside "other conventional" in SMARD. Energy-Charts (since 23 Nov) shows market oil at about 0.7 GW.
- Installed capacity is a poor guide: gas has 35.3 GW installed but 19.9 GW is demonstrated (56 %), hard coal 8.5 of 15.1 GW (the rest is reserve or heat-bound), because installed numbers include reserve, industrial and CHP units that do not bid for the market in the evening.
- Wind in Dunkelflaute: the 59 h event (3 Dec 01:00 to 5 Dec 11:00, wind plus solar below 10 GW) had evening wind of 2.0 GW on average and 1.7 GW at minimum, which matches the 1st percentile (1.7 GW). The 5th percentile (4.0 GW) is a mildly less severe case.
- Imports: 15.6 GW is the maximum of the last three winters and happened when neighbours had surplus. In the 59 h event the evening maximum was 12.8 GW and the highest 15-minute value in the whole data window 14.4 GW physical (15.0 GW commercial). So the "15 GW" case is an upper bound; the sensitivity import -2.5 GW shows the effect. France's nuclear availability and the neighbours' load are not modelled; the 5 GW constrained case is a chosen value.
- Reserves: the Netzreserve (7.407 GW in total, 4.742 GW domestic, Bundesnetzagentur 2026-05-22) consists of plants that normally serve redispatch; whether and how fast a TSO can use them for adequacy is not documented in the sources I have, so 50 % is an assumption (sensitivity 0 to 100 %: +-2.4 GW). The Kapazitätsreserve is not counted: the 1.2 GW contract ended in Sep 2026 and the result for 2026-28 was not found. New plants from the StromVKG tender do not exist this winter.

Output: `model/out/power_scenarios.csv` has per scenario the load, the available components, the reserve and the results; for S1 additionally the observed dispatch (`kind = observed`).

## 3. Scenarios

Defined at the top of the script (`SCENARIOS`). S1 uses the observed load (73.2 GW), observed wind (1.7 GW) and observed imports (12.5 GW) of 3 Dec 17:00; the supply side is the same demonstrated stack as in the others, so its margin of +3.6 GW is the capacity that was available but not used. S2-S6 load = expected peak at the temperature from section 1. S3 stands for Feb 2012 (-10 C); the model has no 2012 data, only the temperature.

A margin below zero after the reserve means the model needs load shedding; between 0 and 3 GW the grid would run without operating reserve (3 GW is the reference incident of the continental European grid, a commonly cited figure and not derived here).

Gas shortage (S5, S6): gas output limited to 6.3 GW = heat-led floor 4.7 GW (5th percentile of winter hourly gas output, last three winters; data) x 0.7 protected-heat share (assumption) + 3.0 GW system-relevant plants (assumption; the §13f list was not read, see `data/research_power_adequacy.md`). In the gas shortage 30 % of the unreported supply is assumed to burn gas and shrinks in proportion. Sensitivity of S5's margin with reserve to the gas level: 3 GW -12.0, 6.3 GW -8.7, 10 GW -4.9, 14 GW -0.9. Roughly 14.8 GW of gas output are needed to balance S3 with reserve; S5 needs 15.0 GW.

Energy view over five Dunkelflaute days (`model/out/power_gas_energy.csv`): gas input = gas output x 24 h / 0.5 efficiency.

| | Gas output (GW, daily mean) | Gas for power (GWh/day) | Share of German gas consumption | Five days (TWh) | Share of storage |
|---|---|---|---|---|---|
| S1 observed (3-5 Dec run) | 18.3 | 877 | 20.5 % | 4.4 | 3.7 % |
| S2 -5 C | 18.5 | 887 | 17.0 % | 4.4 | 3.8 % |
| S3, S4 -10 C | 18.5 | 887 | 14.4 % | 4.4 | 3.8 % |
| S5, S6 gas shortage | 6.3 | 302 | 4.9 % | 1.5 | 1.3 % |

Daily gas output is 0.93 x the evening value (observed in the 59 h run); at full evening output for 24 h it would be 956 GWh/day (15-22 %). Daily consumption comes from THE (`total_gwh`; its yearly sum, about 860 TWh, matches the Bundesnetzagentur total of 864 TWh, so it includes gas for power). At -5 and -10 C it comes from a quadratic fit on winter days since Oct 2022 (R2 0.90): 5.2 and 6.2 TWh per day; the coldest day in the fit is -6.3 C (5.2 TWh), so -10 C is again an extrapolation (a linear fit gives 6.0 TWh). The share falls in the cold because heating demand rises while gas power stays at its cap. For comparison, net storage withdrawal on 6 Dec was 1.29 TWh/day (storage 117.4 TWh = 47 %); gas for power is about 69 % of that figure in S1-S4 and 24 % in S5/S6. The gas saved in S5 versus S3 is 0.58 TWh/day.

## 4. Calibration: 3 Dec 2026, 17:00

The balance does not close from published data: SMARD reports load of 73.2 GW (plus 0.5 GW pumping) against 54.7 GW generation plus 12.5 GW physical net imports = 67.2 GW. The gap is 6.5 GW (8.9 % of load; Energy-Charts figures give 6.1 GW or 8.3 %, somewhat above the ~7 % in the brief). Generation here is the reported generation by source; the grid load seen by ENTSO-E and SMARD also includes consumption that is covered by supply they do not list: industrial self-supply, embedded CHP and small units, and large-scale batteries.

How the gap is handled, consistently in every scenario: it is treated as real supply, not as a measurement error, and not as a hole to be ignored.

1. Load and generation both come from SMARD hourly values (same source, same definitions), imports are SMARD physical flows.
2. The gap is computed for every winter evening. It behaves like supply: evening profile (3 GW at night, 5.4 GW at 17-19 h), anti-correlated with wind (-0.88) and rising with residual load (+0.86), and it grew from 2.2 GW (2023/24 average) to 3.4, 4.1 and 5.5 GW (2026/27), as the battery fleet grew from 12.7 to 23.2 GW. I could not verify what it consists of; batteries and industrial self-supply are my reading.
3. In scenarios the gap enters as the 25th percentile of the 2026/27 stress evenings (residual load above 60 GW; 18 hours): 6.1 GW. For 3 Dec itself that leaves 0.4 GW unexplained (0.5 % of load), so S1 closes within half a percent.
4. Batteries are part of the gap, so the 5 GW battery assumption is carved out of the 6.1 GW and not added (the remaining 1.1 GW is "unreported other"). The battery sensitivity therefore only matters if batteries are empty (0 GW available: -5 GW) or if they are not part of the gap.

The 2026/27 gap rests on only 78 weekday evening hours and a rising trend, so I give it +-1.5 GW (sensitivity table). It is the largest data-based uncertainty in the margin.

Cross-checks:
- S1 headroom: the stack says 3.6 GW of unused demonstrated market capacity on 3 Dec 17:00, and every technology's "available" value is at or above what ran (gas 19.9 versus 19.5 GW, lignite 12.7 versus 12.2 GW, hard coal 8.0 versus 7.1 GW; table `s1_observed_vs_available_gw`).
- Hindsight on two earlier Dunkelflaute hours with the same method (the 2024 gap is 2.1 GW): 6 Nov 2024 17 h margin 5.4 GW and 12 Dec 2024 17 h 4.3 GW, against 4.5 and 3.4 GW of market capacity left that the Bundesnetzagentur reported (`data/processed/power_adequacy_facts.csv`). The model is about 0.9 GW more optimistic in both hours, a bias to keep in mind when reading S2-S3 margins.
- Facts quoted in the brief are reproduced from the data: peak load 78.16 GW (7 Dec 17:45, 15 min), maximum residual load 71.70 GW (3 Dec 17:45), maximum price 994.19 EUR/MWh.

## 5. Stress statistics

All from SMARD hourly data, 1 Nov to 7 Dec of each winter (888 hours; `model/out/power_winter_stress_hours.csv`).

| Winter | Hours residual load > 65 GW | mean price in them | Hours net imports > 10 GW | mean price in them | Hours price > 300 EUR/MWh (all hours) |
|---|---|---|---|---|---|
| 2023/24 | 20 | 206 | 8 | 147 | 0 |
| 2024/25 | 2 | 813 | 82 | 192 | 10 |
| 2025/26 | 12 | 216 | 75 | 185 | 8 |
| **2026/27** | **30** | **666** (all 30 above 300, 25 above 500) | **87** | **443** (61 above 300) | **178** |

29 of the 30 hours with residual load above 65 GW were also hours with imports above 10 GW. The mean day-ahead price over all 888 hours of this winter so far is 259 EUR/MWh, against 97-114 in the three earlier winters. The price figures are hourly means; the 15-minute maximum is 994 EUR/MWh.

Daily maximum residual load per winter (`model/out/power_resload_by_winter.csv` has every day, `power_resload_by_winter_summary.csv` the quantiles; Nov-Feb, hourly SMARD residual load):

| Winter | Max (GW) | P90 (GW) | Days above 65 GW | Days above 70 GW |
|---|---|---|---|---|
| 2018/19 | 74.6 | 66.9 | 16 | 4 |
| 2019/20 | 70.3 | 64.4 | 9 | 1 |
| 2020/21 | 72.3 | 67.0 | 19 | 2 |
| 2021/22 | 71.0 | 66.3 | 17 | 2 |
| 2022/23 | 66.3 | 62.9 | 3 | 0 |
| 2023/24 | 68.0 | 60.8 | 4 | 0 |
| 2024/25 | 67.9 | 64.0 | 8 | 0 |
| 2025/26 | 68.3 | 60.8 | 3 | 0 |
| 2026/27 (to 7 Dec only) | 71.6 | 65.4 | 4 | 1 |

This winter's maximum of 71.6 GW (hourly) is the highest since 2020/21 after only five weeks, but still below the early winters 2018/19-2020/21 (up to 74.6 GW), when load was higher and wind and solar smaller. The same comparison for the window 1 Nov to 7 Dec only is in the summary file. The visible stress this winter is the price (gas near 80 EUR/MWh), not a physical shortage.

## 6. Grid frequency

No stress signal: from 23 Nov to 7 Dec 2026 the daily mean was 49.987-50.007 Hz, the lowest second 49.889 Hz, and at most 0.13 % of a day (7 Dec) lay outside +-100 mHz, similar to the same dates last year (at most 0.06 %).

## Assumptions (all in `power_summary.json`)

Data-based: demonstrated P99 per technology, simultaneity factor 0.947, wind capacity factor percentiles, maximum import 15.6 GW, gap 6.1 GW, heat-led gas floor 4.7 GW, temperature slope.
Judgement (ASSUMPTION): battery 5 GW for 2-3 h; Netzreserve 50 % callable; constrained imports 5 GW; gas shortage output 6.3 GW (0.7 protected share, 3.0 GW system-relevant plants); 30 % of unreported supply burns gas; gas efficiency 0.5; no extra cold derating of plants; hydro at stress-hour median; 3 GW thin-margin threshold.

## Limits

- Evening snapshot, not a time-series model: no simulation of 5 days, no pumped-storage or battery recharging, no fuel stocks. The five-day energy view is a multiplication.
- The unreported 6 GW is inferred, not observed; if it is not available in the cold, every margin falls by up to 6 GW. The assumption that large-scale batteries are in it, and that they still hold charge after several dark days, is open.
- Imports are an exogenous number. Neighbours' load, French nuclear output, Nordic hydro and transmission limits are not modelled; imports during a Dunkelflaute were lower (12.8 GW at most) than the 15.6 GW used in S2, S3 and S5. Interconnector capacities were not found.
- Temperature extrapolation below -6 C (peak load and gas consumption); Feb 2012 itself is not in the data. Peak load also depends on wind, day length and holidays beyond what the model captures (residual sd 2.3 GW). The load slope flattens below 0 C, so the linear fit is cautious.
- Thermal availability is demonstrated, not tested in extreme cold: frozen coal, icing, forced outages (the P99 contains them only as they occurred) and gas-pipeline pressure are not represented; a 5 % derating moves S3 by -2.3 GW.
- S5/S6: a gas shortage would also cut industrial gas demand and probably industrial power demand, and could release reserve coal (Montel: up to 7.8 GW hard coal in the market reserve; an unpassed draft rule, see `data/research_power_adequacy.md`). None of that is in S5/S6, so they show the generation side alone and overstate the shortfall for a managed shortage. Neighbours would be short of gas too, which would also lower imports.
- Load shedding is read from the margin only; the model does not look at grid congestion or regional distribution (redispatch needs inside Germany). Netzreserve is counted as supply although its main purpose is congestion.
- SMARD and Energy-Charts values for 2026 are preliminary.
- Hourly means hide 15-minute peaks (about 0.4 % higher on median, 0.8 % on 7 Dec).

## Files

- `model/power_model.py` (model), `scripts/fetch_smard.py --winter-hourly` (new hourly data), `data/processed/smard_winter_hourly.csv`
- `model/out/power_scenarios.csv` (scenario, component, gw, kind, label), `power_peak_temp.csv`, `power_resload_by_winter.csv`, `power_summary.json`
- Extra: `power_stack_demonstrated.csv`, `power_gas_energy.csv`, `power_winter_stress_hours.csv`, `power_resload_by_winter_summary.csv`
