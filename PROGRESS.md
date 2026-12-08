# Progress

Germany winter 2026/27 energy supply monitor: daily data pipeline, gas-balance scenario model, power-adequacy stress model, README charts with a short daily assessment, and an interactive report (`site/`).

Status as of 2026-12-08: complete; on GitHub as the private repository jphme/energy-germany, and the daily Action has run successfully (2026-12-08, 33 min with a cold cache, every step ok except `fetch_gie`, which needs the secret). The extended report is published as a private Claude artifact: https://claude.ai/artifact/KqdPCdsFv5yHsz5jbr4BVn (republish from `site/` with the artifact tools; the daily Action does not update it). A summary is in Drive: `02_Topics/Energie/docs/2026-12-08_Energielage_Winter_2026-27.md`.

## How it fits together

- `pipeline/update.py` runs all steps in order (fetch → analyse → models → site data → charts → assessment) and writes `report/status.json`. `--skip-fetch` and `--only <step>` for local runs.
- Fetchers: `scripts/fetch_*.py` (Energy-Charts, SMARD, BNetzA, THE/ENTSOG, GIE AGSI+/ALSI, DWD, Open-Meteo forecast). Sources and caveats: `data/SOURCES_*.md`, research notes `data/research_*.md`.
- Models: `model/gas_model.py` (+ `model/make_gas_doc.py` → `GAS_MODEL.md`) and `model/power_model.py` (`POWER_MODEL.md`).
- Outputs: `charts/*.png` and the README assessment block (`scripts/make_charts.py`, `scripts/assess.py`; Sonnet writes the text when `ANTHROPIC_API_KEY` is set, otherwise a template). Watch levels are frozen in `report/watch_thresholds.json`; delete it to re-baseline.
- Local preview of the report: `.claude/launch.json` config "site" (port 8765).

## Open

- [ ] Jan adds the secrets `ANTHROPIC_API_KEY` and `AGSI_API_KEY`; then check one run with the Sonnet assessment and a cold-cache `fetch_gie` (~25 min for the full history; job timeout is 90 min). Optionally enable Pages plus the variable `PAGES_ENABLED` (see README).
- [ ] The first CI run (2026-12-08) died with "runner lost communication" and kept no log; the identical second run passed. Locally `fetch_gas_supply` peaks at ~2 GB RAM. If the failure recurs, find the step (e.g. split the pipeline into separate workflow steps) and reduce that script's memory.
- [ ] The headline count moves by about ±2 winters from day to day when the latest gas flow days are revised (12 of 76 locally, 14 of 76 in the first CI run on the same day). The page should keep saying "about one in six" rather than an exact count.
- [ ] Some report texts are tied to this winter (month names in the price paragraph, fixed facts such as 1 Nov storage levels); review before winter 2027/28. Scenario horizon dates are derived from data in the gas model.

## Decisions

- History of temperatures from DWD station data (CC BY 4.0, no API limit); Open-Meteo only for the 16-day forecast (bias-corrected by month).
- Gas model: central case = recent supply + 120 GWh/day uplift calibrated on the two latest backtests; deliverability curve from 16 years of AGSI data; cold kink in demand below 0 °C (2016–21 estimate); optimistic case = +0.3 TWh/day more LNG from January (German terminals alone cannot add more than ~0.1–0.2).
- Headline metric: weather years with a gap over 1 TWh, out of 76 winters shifted to today's climate.
- Large intermediate files that no step reads are gitignored to keep daily commits small.
