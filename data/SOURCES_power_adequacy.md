# Sources: power_adequacy

- `processed/power_adequacy_facts.csv` (fact, value, unit, date, source_url): about 98 rows. Installed capacity rows come from the Energy-Charts public API (raw JSON in `raw/power_adequacy/ec_installed_power_yearly.json`; Fraunhofer ISE, CC BY 4.0; caveat: 2026 values are year-to-date/end-of-year as given, reserve plants not separated). Other rows are researched from the URLs in each row (BNetzA, ENTSO-E, trade press). Licenses: press content is quoted as facts only.
- `research_power_adequacy.md`: narrative brief.
- Script: `scripts/power_adequacy.py` (re-fetches Energy-Charts; researched facts are hardcoded with retrieval date 2026-12-08).
- Caveats: secondary-source facts (trade press, search snippets) are less reliable than BNetzA/ENTSO-E; rows flagged ESTIMATE or UNVERIFIED in text. Not fetched: ENTSO-E full report, BNetzA Netzreservebedarf PDF and §13f list PDF, ENTSO-E NTC data.
