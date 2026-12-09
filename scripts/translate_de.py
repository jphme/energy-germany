#!/usr/bin/env python3
"""German translation of the public dashboard (web/) with Claude Haiku.

Translates two kinds of text into web/data/i18n_de.json:
  ui   the dashboard's interface strings from web/i18n/en.json (key -> German)
  dyn  model-generated English text of the day from web/data/dashboard.json: the daily
       assessment, power scenario labels, warning lines (English text -> German)
Only strings that are new or changed since the last run are sent, so a normal day sends
just the assessment. Without ANTHROPIC_API_KEY, or if the call fails, the existing file is
kept and the page falls back to English for anything missing.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
EN = ROOT / "web" / "i18n" / "en.json"
OVERRIDES = ROOT / "web" / "i18n" / "de_overrides.json"  # reviewed German; used while its English source is unchanged
DASH = ROOT / "web" / "data" / "dashboard.json"
OUT = ROOT / "web" / "data" / "i18n_de.json"
MODEL = "claude-haiku-5-5"

SYSTEM = """You translate the interface and daily analysis of a public dashboard about Germany's winter energy supply (gas storage, gas imports, LNG, electricity) from English into German for a general German audience.

Write natural, idiomatic German as a good German newspaper's data desk would (Süddeutsche, FAZ, Tagesschau), not a word-by-word rendering. Rules:
- Keep the meaning exact, including every number, date, condition and hedge. Do not add or drop information.
- Keep placeholders such as {n}, {date}, {of} exactly as they are, and keep Markdown (**bold**, list dashes) and line breaks.
- German number format inside running text: decimal comma (47,4 %), thin space-free thousands with a dot (1.536 GWh/Tag), a space before % and units.
- Units: GWh/day -> GWh/Tag, TWh, GW, EUR/MWh, °C, pp (percentage points) -> Prozentpunkte or Pp.
- Dates written like 2026-12-06 become 6.12.2026; month names in German.
- Established German terms: gas storage = Gasspeicher, fill level = Füllstand, net withdrawal = Nettoausspeicherung, send-out = Ausspeisung/Einspeisung (LNG: Regasifizierung), gas gap / shortfall = Versorgungslücke, load shedding = Lastabwurf, day-ahead price = Day-Ahead-Preis, wind lull = Dunkelflaute, weather year = Wetterjahr, replay / replayed winters = durchgespielte Winter (never Nachspielung), scenario = Szenario, warning level = Warnschwelle, checkpoint = Stichtag, load = Last, net imports = Nettoimporte, lignite = Braunkohle, hard coal = Steinkohle.
- Address the reader impersonally (no "Sie"/"du"); short sentences; no anglicisms where a common German word exists.
- LNG send-out (gas from LNG terminals into the grid) = LNG-Einspeisung, never Ausspeisung; send-out capacity = Einspeisekapazität. Status words: Watch = Beobachten, Warning = Warnung.
- Supply case names stay recognisable: central = zentral, pessimistic = pessimistisch, optimistic = optimistisch.
Return one translation for every item, with the same key."""


class Item(BaseModel):
    key: str
    de: str


class Result(BaseModel):
    items: list[Item]


def h(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:12]


def main() -> int:
    en = json.loads(EN.read_text())
    dash = json.loads(DASH.read_text()) if DASH.exists() else {}
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    src_old = old.get("_src", {})  # key -> hash of the English source it was translated from

    dyn_texts = []
    if dash.get("assessment_en"):
        dyn_texts.append(dash["assessment_en"])
    dyn_texts += [s["label"] for s in dash.get("power", {}).get("scenarios", [])]
    dyn_texts += dash.get("verdict", {}).get("breached", [])

    ov = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    ui, dyn = {}, {}
    todo = []
    for k, v in en.items():
        if k in ov and ov[k]["en"] == v:
            ui[k] = ov[k]["de"]
        elif not v:
            ui[k] = v
        elif src_old.get("ui:" + k) == h(v) and k in old.get("ui", {}):
            ui[k] = old["ui"][k]
        else:
            todo.append(("ui:" + k, v))
    for s in dyn_texts:
        if s in old.get("dyn", {}):
            dyn[s] = old["dyn"][s]
        else:
            todo.append(("dyn:" + h(s), s))

    src = {("ui:" + k): h(v) for k, v in en.items()}
    if todo and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            payload = json.dumps([{"key": k, "en": v} for k, v in todo], ensure_ascii=False, indent=1)
            r = client.messages.parse(model=MODEL, max_tokens=16000, output_config={"effort": "medium"}, system=SYSTEM,
                                      messages=[{"role": "user", "content": "Translate each item's 'en' text into German:\n" + payload}],
                                      output_format=Result)
            if r.stop_reason == "refusal" or r.parsed_output is None:
                raise RuntimeError(f"no usable output (stop_reason={r.stop_reason})")
            got = {i.key: i.de for i in r.parsed_output.items}
            by_hash = {("dyn:" + h(s)): s for s in dyn_texts}
            n = 0
            for k, v in todo:
                de = got.get(k)
                if not de:
                    continue
                n += 1
                if k.startswith("ui:"):
                    ui[k[3:]] = de
                else:
                    dyn[by_hash[k]] = de
            print(f"translated {n} of {len(todo)} strings with {MODEL} "
                  f"(input {r.usage.input_tokens}, output {r.usage.output_tokens} tokens)")
        except Exception as e:  # keep yesterday's file; report only the error class
            print(f"translation failed ({type(e).__name__}: {str(e)[:120]}); keeping existing German text", file=sys.stderr)
    elif todo:
        print(f"ANTHROPIC_API_KEY not set; {len(todo)} strings stay English")

    # keep a UI translation only if it matches the current English source; unmatched ones fall back to English
    src_out = {k: v for k, v in src.items() if k[3:] in ui}
    for k in list(ui):
        if k not in en:
            del ui[k]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"ui": ui, "dyn": dyn, "_src": src_out}, ensure_ascii=False, indent=1))
    missing = [k for k, v in en.items() if v and k not in ui]
    print(f"wrote {OUT.relative_to(ROOT)}: {len(ui)} UI strings, {len(dyn)} daily texts; missing {len(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
