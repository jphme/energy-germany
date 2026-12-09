# Progress

Germany winter 2026/27 energy supply monitor: daily data pipeline, gas-balance scenario model, power-adequacy stress model, README charts with a short daily assessment, a public dashboard (`web/`, English and German) and the full report (`site/`).

Status as of 2026-12-09: on GitHub as the private repository jphme/energy-germany with both secrets set. GitHub Pages is on: the dashboard is at https://jph.me/energy-germany/ (the account's custom domain), the full report at /report/. The extended report is also a private Claude artifact: https://claude.ai/artifact/KqdPCdsFv5yHsz5jbr4BVn (not updated by the Action). Summary in Drive: `02_Topics/Energie/docs/2026-12-08_Energielage_Winter_2026-27.md`. Post drafts for LinkedIn/X (not part of the repo): artifact https://claude.ai/artifact/XUEcWRwN6FVdcvKwbqDNGW, files in Drive `02_Topics/Energie/posts/2026-12-09_gaswinter`.

## How it fits together

- `pipeline/update.py` runs fetch steps in parallel groups (Energy-Charts; weather + SMARD; gas: BNetzA storage → ENTSOG → GIE), then analysis, models, site data, charts, assessment, dashboard data and German translation in order; it writes `report/status.json`. `--skip-fetch` and `--only <step>` for local runs.
- Fetchers: `scripts/fetch_*.py`. ENTSOG flows are cached per operator and closed year (`data/raw/entsog/*_years`), capacities come in one request per indicator. Sources and caveats: `data/SOURCES_*.md`, research notes `data/research_*.md`.
- Models: `model/gas_model.py` (+ `model/make_gas_doc.py` → `GAS_MODEL.md`) and `model/power_model.py` (`POWER_MODEL.md`).
- Outputs: `charts/*.png` and the README assessment (`scripts/make_charts.py`, `scripts/assess.py`, Sonnet with template fallback); `web/data/dashboard.json` (`scripts/build_dashboard_data.py`); `web/data/i18n_de.json` (`scripts/translate_de.py`, Haiku; reviewed wording in `web/i18n/de_overrides.json` wins). Watch levels are frozen in `report/watch_thresholds.json`; delete it to re-baseline.
- Local preview: `.claude/launch.json` configs "site" (8765) and "web" (8766).

## Open

- [ ] Check that the scheduled run fires (cron moved to 05:23 UTC on 2026-12-09; no scheduled run had fired at 06:30 UTC that morning).
- [ ] The headline count moves by about ±2 to 3 winters from day to day (11 to 14 of 76 on 2026-12-08/09) when flow data are revised and the forecast changes. Pages say "about one in N" next to the count.
- [ ] The first CI run (2026-12-08) died with "runner lost communication" and kept no log; later runs passed. If it recurs, the failure artifact (`pipeline-debug-<run id>`) holds the data.
- [ ] Some report texts in `site/` are tied to this winter (month names, fixed facts such as 1 Nov storage levels); review before winter 2027/28.

## Decisions

- History of temperatures from DWD station data (CC BY 4.0, no API limit); Open-Meteo only for the 16-day forecast (bias-corrected by month), fetched from two days back so there is no gap to the last DWD day.
- Gas model: central case = recent supply + calibrated uplift; deliverability curve from 16 years of AGSI data; cold kink in demand below 0 °C; optimistic case = +0.3 TWh/day more LNG from January. Temperature paths interpolate gaps of up to three days.
- Headline metric: weather years with a gap over 1 TWh, out of 76 winters shifted to today's climate.
- Without AGSI_API_KEY the BNetzA series only extends the AGSI storage history; it never replaces it.
- Large intermediate files that no step reads are gitignored to keep daily commits small.
