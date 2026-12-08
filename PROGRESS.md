# Progress

Germany winter 2026/27 energy supply monitor: daily data pipeline, gas-balance scenario model, power-adequacy stress model, README charts with a short daily assessment, and an interactive report (`site/`).

Status as of 2026-12-08: complete and verified locally; the repository is committed but not yet on GitHub. The extended report is published as a private Claude artifact: https://claude.ai/artifact/KqdPCdsFv5yHsz5jbr4BVn (republish from `site/` with the artifact tools; the daily Action does not update it). A summary is in Drive: `02_Topics/Energie/docs/2026-12-08_Energielage_Winter_2026-27.md`.

## How it fits together

- `pipeline/update.py` runs all steps in order (fetch → analyse → models → site data → charts → assessment) and writes `report/status.json`. `--skip-fetch` and `--only <step>` for local runs.
- Fetchers: `scripts/fetch_*.py` (Energy-Charts, SMARD, BNetzA, THE/ENTSOG, GIE AGSI+/ALSI, DWD, Open-Meteo forecast). Sources and caveats: `data/SOURCES_*.md`, research notes `data/research_*.md`.
- Models: `model/gas_model.py` (+ `model/make_gas_doc.py` → `GAS_MODEL.md`) and `model/power_model.py` (`POWER_MODEL.md`).
- Outputs: `charts/*.png` and the README assessment block (`scripts/make_charts.py`, `scripts/assess.py`; Sonnet writes the text when `ANTHROPIC_API_KEY` is set, otherwise a template). Watch levels are frozen in `report/watch_thresholds.json`; delete it to re-baseline.
- Local preview of the report: `.claude/launch.json` config "site" (port 8765).

## Open

- [ ] Push to GitHub, add secrets `ANTHROPIC_API_KEY` and `AGSI_API_KEY`, set workflow permissions to read/write, optionally enable Pages (see README).
- [ ] First CI run is untested (`uv sync --frozen` on Python 3.14, cold `data/raw` cache; `fetch_gie` full history takes ~25 min without cache).
- [ ] Some report texts are tied to this winter (month names in the price paragraph, fixed facts such as 1 Nov storage levels); review before winter 2027/28. Scenario horizon dates are derived from data in the gas model.

## Decisions

- History of temperatures from DWD station data (CC BY 4.0, no API limit); Open-Meteo only for the 16-day forecast (bias-corrected by month).
- Gas model: central case = recent supply + 120 GWh/day uplift calibrated on the two latest backtests; deliverability curve from 16 years of AGSI data; cold kink in demand below 0 °C (2016–21 estimate); optimistic case = +0.3 TWh/day more LNG from January (German terminals alone cannot add more than ~0.1–0.2).
- Headline metric: weather years with a gap over 1 TWh, out of 76 winters shifted to today's climate.
- Large intermediate files that no step reads are gitignored to keep daily commits small.
