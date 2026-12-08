# Grid frequency daily statistics (added by completeness check)

- File: data/processed/ec_frequency_daily_stats.csv, 32 days: 2026-11-23..2026-12-08 and the same calendar window 2025 (2025-11-23..12-08). 2026-12-08 is a partial day (47,031 of ~86,341 s).
- Source: https://api.energy-charts.info/frequency?country=de&start=D&end=D (1-second grid frequency, Hz, deprecated flag in the response but still served). Raw JSON per day in data/raw/energycharts_frequency/.
- Script: scripts/fetch_energycharts_frequency.py (re-runnable, caches closed days).
- Columns: freq_*_hz (mean, min, max of 1 s values; 1-min = 60 s rolling mean), share_outside_50mhz_pct / 100mhz_pct = share of seconds with |f-50| above 0.05 / 0.10 Hz.
- Result: no frequency event; lowest 1 s value 49.889 Hz (2026-12-07), 6.5 % of that day outside +-50 mHz (typical day 0.4-2.5 %), 0.125 % outside +-100 mHz. ENTSO-E alert state starts at +-100 mHz sustained, emergency at 49.2 Hz.
- Licence: Energy-Charts data CC BY 4.0 (per site notice, not re-read). Caveat: the endpoint is flagged deprecated; sample count per day is constant (~86,341), so gaps of ~60 s per day are normal.
