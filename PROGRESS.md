# Lagebild Energieversorgung Deutschland – Winter 2026/27

Ziel: (A) Lagebild Strom, Gas und Temperaturen; (B) Szenariomodell für Gasmangellage und Stromnetz-Stress je nach Winterkälte; (C) verständliche Visualisierung.

Stand: 2026-12-08, veröffentlicht als Artifact https://claude.ai/artifact/KqdPCdsFv5yHsz5jbr4BVn (privat). Zusammenfassung im Drive: `02_Topics/Energie/docs/2026-12-08_Energielage_Winter_2026-27.md`.

## Aufbau

- `scripts/fetch_*.py`: Abruf (Energy-Charts, SMARD, BNetzA, THE, ENTSOG, Eurostat, Open-Meteo); Quellen und Einschränkungen in `data/SOURCES_*.md`, Recherche in `data/research_*.md`.
- `model/gas_model.py` (+ `model/make_gas_doc.py` → `GAS_MODEL.md`), `model/power_model.py` (`POWER_MODEL.md`); Ergebnisse in `model/out/`.
- `scripts/build_site_data.py` → `site/data/*.json`; Seite: `site/index.html`, `site/app.js`, `site/model.js`. Lokale Vorschau: `.claude/launch.json` („site“, Port 8765).

## Aktualisieren

1. `uv run --frozen python scripts/fetch_<quelle>.py` für jede Quelle
2. `uv run --frozen python model/gas_model.py && uv run --frozen python model/make_gas_doc.py && uv run --frozen python model/power_model.py`
3. `uv run --frozen python scripts/build_site_data.py`
4. Datenabhängige Texte in `site/index.html` (Titel, Lede, Prognose-Absatz) und in `site/app.js` (Gas-Absatz) prüfen, dann neu veröffentlichen.

## Offen

- [x] Temperaturreihe 1950–heute: jetzt aus DWD-Stationsdaten (`scripts/fetch_temperature_dwd.py`, ersetzt `fetch_temperature_long.py`), täglich aktualisierbar ohne API-Limit. `temp_de_daily.csv` reicht ab 1950, `temp_de_daily_1950_2009.csv` bleibt als Teilmenge. Offen: Gasmodell neu rechnen (Reihe ist im Mittel 0,23 K wärmer als die frühere Open-Meteo-Reihe, im Winter 0,46 K), Seite neu bauen und veröffentlichen. Details: `data/SOURCES_temperature.md`.
- [ ] Mit GIE-AGSI-API-Key: tägliche Speicherhistorie seit 2011 für die Vorwinter.
- [ ] Kein Git-Repository: Die Sandbox hat `git init` verweigert.

## Entscheidungen

- Eigene HTML-Seite statt Dashboard-Typ: Modell und Daten lokal reproduzierbar, im Browser geprüft.
- Keine AGSI-Daten ohne Key.
- Gasmodell, zentraler Fall: Angebotsaufschlag 160 GWh/Tag, auf zwei Rückrechnungen kalibriert. Ausspeicherkurve vorsichtig gewählt (Abfall ab 60 % Füllstand), nach der Gegenprüfung durch einen unabhängigen Agenten. LNG steigt nur im optimistischen Fall.
- Strompuffer bei −10 °C wird als „etwa null, ±5 GW“ dargestellt.
