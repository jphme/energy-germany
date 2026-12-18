# Energy Germany: winter 2026/27 supply monitor

An open, daily-updated picture of Germany's winter energy supply: gas storage and flows, the electricity system, temperatures, and a scenario model that asks how often gas or power would run short if this winter had the weather of past winters. A GitHub Action refreshes the data, re-runs the models, redraws the charts and writes a short assessment every morning.

**Dashboard:** [jph.me/energy-germany](https://jph.me/energy-germany/) (English and German, updated daily). The full report with the method is at [jph.me/energy-germany/report](https://jph.me/energy-germany/report/).

## Today's assessment

<!-- ASSESSMENT:START -->
### Daily assessment, 2026-12-18

**Verdict: calm.** No gas watch indicator is breached, and storage (44.8%) is above the 1 January warning level.

- **Storage:** fill was 44.8% on 16 Dec, down 0.8 points on a week ago (110.8 TWh, down 1.9 TWh). The 7-day mean net withdrawal fell to 267 GWh/day from 393 GWh/day yesterday.
- **Supply:** LNG send-out (7-day mean) was 594 GWh/day, down 13 GWh/day on yesterday. Norway flow was 1,482 GWh/day, down 18 GWh/day.
- **Prices and weather:** the THE gas price was 71.0 EUR/MWh, up 1.6 on yesterday but 8.8 below a week ago. The day-ahead power mean over 7 days was 169.1 EUR/MWh versus 242.9 the week before. Temperature was 3.8 °C above the seasonal norm.

**Watch indicators:** none are beyond their warning levels. The next storage checkpoint is 1 Jan 2027, with a warning level below 37.8% and a central path of 39.7%, against 44.8% now.

**Scenario picture:** of 76 replayed winters, the number leaving a gap of more than 1 TWh is:
- central: 8
- pessimistic: 10
- optimistic: 1
- LNG squeeze: 13
- Norway outage: 9
- demand response: 1

The weather replay is not a forecast, and the supply assumptions are judgements.

In the power scenarios, load shedding is needed only when imports are limited to 5 GW or a gas shortage is added to extreme cold (S4–S6).

<sub>Auto-generated (written by claude-sonnet-5-5) from `report/briefing.json`. Not an official forecast.</sub>

<!-- ASSESSMENT:END -->

## Charts

![German gas storage vs. past winters and scenario range](charts/gas_storage.png)

![Weather years with a gas supply gap, by supply case](charts/scenario_outcomes.png)

![Power generation mix and load, last 14 days](charts/power_mix.png)

![Day-ahead power price, last 30 days](charts/power_price.png)

![LNG send-out by terminal](charts/lng_sendout.png)

The interactive dashboard is in `web/`, the full report in `site/`; both are published with GitHub Pages (see below).

## How the scenarios work

- **Weather replay.** The model takes today's storage level and replays the rest of the winter once for every past winter in the temperature record (back to 1950/51 once the DWD history is loaded, otherwise 2010/11), shifted for the warming trend.
- **Demand from temperature.** Daily gas consumption is fitted to temperature, weekday and the current demand level (Trading Hub Europe data).
- **Supply cases.** Pipeline imports, LNG send-out and exports are anchored on the last weeks of observed flows (ENTSOG). Cases: pessimistic, central, optimistic, plus stress cases on top of central (LNG squeeze, Norway outage, demand response). These supply assumptions are judgements, not data.
- **Storage withdrawal limit.** How fast storage can deliver falls as it empties. The curve is calibrated on past winters and chosen cautiously.
- **Result.** Per case, the number of replayed winters with unmet demand, and a fan chart of the storage path to 30 April. The power model compares peak load at a given temperature with demonstrated plant output and imports. Method and caveats: `model/GAS_MODEL.md`, `model/POWER_MODEL.md`.

## Data sources and licences

| Source | Used for | Licence / terms |
| --- | --- | --- |
| [Energy-Charts](https://energy-charts.info) (Fraunhofer ISE) | power generation, load, prices, cross-border flows, grid frequency | CC BY 4.0 |
| [SMARD](https://www.smard.de) (Bundesnetzagentur) | generation, load, forecasts, prices | CC BY 4.0, "Bundesnetzagentur / SMARD.de" |
| [DWD](https://opendata.dwd.de) | temperature history 1950 to yesterday (station data) | CC BY 4.0 |
| [Open-Meteo](https://open-meteo.com) | 16-day temperature outlook | CC BY 4.0 for the API data; see their terms |
| [GIE AGSI+/ALSI](https://agsi.gie.eu) | gas storage and LNG data (optional, needs API key) | GIE terms of use, source attribution required |
| [ENTSOG](https://transparency.entsog.eu) | gas flows | free use with source reference |
| [Trading Hub Europe](https://www.tradinghub.eu) | gas consumption and prices | public transparency data, source reference |
| [Bundesnetzagentur](https://www.bundesnetzagentur.de) | gas storage fill levels | published openly, attribution |
| Eurostat | monthly storage history | CC BY 4.0 |

Details and caveats per source: `data/SOURCES_*.md`. Check the current terms before redistributing the data.

## Run it locally

```bash
uv sync
uv run python pipeline/update.py                  # full run: fetch, models, charts, assessment
uv run python pipeline/update.py --skip-fetch     # reuse downloaded data
uv run python pipeline/update.py --only make_charts --only assess
```

To run your own scenarios, change the assumptions in the `Params` class and the supply cases at the top of `model/gas_model.py` (power: `model/power_model.py`) and re-run with `--skip-fetch`.

Per-step status is written to `report/status.json`. Without `ANTHROPIC_API_KEY` the assessment is generated from a fixed template. `AGSI_API_KEY` is only needed for the GIE step; steps whose script or key is missing are skipped or reported as failed without stopping the run. Downloaded raw data goes to `data/raw/` (not committed).

## Daily GitHub Action

`.github/workflows/daily.yml` runs at about 05:23 UTC (06:23 German winter time), restores the raw-data cache, runs the pipeline and commits `data/processed`, `model/out`, `charts`, `report`, `site/data`, `web/data` and this README with one bot commit. `.github/workflows/pages.yml` then publishes the dashboard (`web/`) at the site root and the full report (`site/`) under `/report/`; it also runs when page code changes on `main`.

The dashboard's German version comes from `scripts/translate_de.py`: Claude Haiku translates the interface strings once and the day's assessment every morning (a few cents a month). Reviewed German wording in `web/i18n/de_overrides.json` takes precedence as long as its English source is unchanged; anything not yet translated shows in English.

Set up once:

1. Repository secrets `ANTHROPIC_API_KEY` (assessment text) and `AGSI_API_KEY` (GIE data). Both are optional; without them the run falls back to the template text and skips GIE. The workflow grants itself write access to commit, so the repository's default workflow permissions can stay read-only.
2. Settings, Pages, Source **GitHub Actions**, and the repository variable `PAGES_ENABLED` = `true` (both done for this repository). Without the variable the Pages workflow is skipped.

## Limitations

- The scenarios replay historical weather; they are not weather forecasts. The temperature outlook only informs the near term.
- Supply cases and the storage withdrawal curve are assumptions. They can be wrong in both directions, and the central case has been checked on two past winters only.
- Storage history in the daily series is short (two past winters); older winters come from monthly Eurostat data.
- Recent flow data from ENTSOG and prices from THE are provisional and get revised.
- The power model is a margin estimate at one evening hour, not a grid simulation. Batteries, unreported generation and reserve plants are assumptions.
- Heating, industry and electricity demand behave differently in a real crisis (price response, policy, export limits) than in the replayed years.

## Disclaimer

This is a research and information project, not an official forecast and not advice for trading or operations. The assessment text is generated automatically from the data and may be wrong or outdated.
