#!/usr/bin/env python3
"""Build web/data/dashboard.json: the compact data set behind the public dashboard (web/).

Reads what earlier pipeline steps wrote (site/data/*.json from build_site_data.py,
report/briefing.json and report/assessment.md from assess.py) and keeps only what the
dashboard draws, so the page loads ~100 KB instead of the 2 MB of the full report.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site" / "data"
OUT = ROOT / "web" / "data" / "dashboard.json"

CASES = ["optimistisch", "demand_response", "zentral", "pessimistisch", "norway_outage", "lng_squeeze"]
PAST_WINTERS_SHOWN = 10  # past winters drawn as grey lines behind this winter


def rd(p: Path):
    return json.loads(p.read_text())


def r(x, nd=1):
    return None if x is None else round(float(x), nd)


def winter_start(d: date) -> date:
    return date(d.year if d.month >= 10 else d.year - 1, 10, 1)


def assessment_body(md: str) -> str:
    """Drop the heading and the auto-generated footer; keep the analysis itself."""
    lines = [l for l in md.strip().splitlines() if not l.startswith("### ") and not l.startswith("<sub>")]
    return "\n".join(lines).strip()


def main() -> int:
    lage, model, lng = rd(SITE / "lage.json"), rd(SITE / "model.json"), rd(SITE / "lng.json")
    brief = rd(ROOT / "report" / "briefing.json")
    gs = model["gas_summary"]
    wgv = float(gs["current_state"]["wgv_twh"])
    cur_winter = gs["meta"]["winter"]
    w0 = winter_start(date.fromisoformat(gs["meta"]["as_of"]))

    # ---- storage: this winter, recent past winters, scenario fan (TWh, by day since 1 Oct)
    sw = lage["storage_winters"]
    past = [w for w in sorted(sw) if w != cur_winter][-PAST_WINTERS_SHOWN:]
    winters = {w: [[i, r(v, 1)] for i, v in zip(sw[w]["i"], sw[w]["twh"]) if v is not None] for w in past + [cur_winter]}
    fan = []
    for row in model["gas_fan"]:
        i = (date.fromisoformat(row["date"]) - w0).days
        fan.append([i] + [r(row[k] / 100 * wgv, 1) for k in ("p5", "p25", "p50", "p75", "p95")])
    checkpoints = []
    for d, v in brief["gas_watch"]["thresholds"]["storage"].items():
        checkpoints.append({"date": d, "i": (date.fromisoformat(d) - w0).days,
                            "central_pct": r(v["central_pct"]), "warn_pct": r(v["warning_below_pct"]),
                            "central_twh": r(v["central_pct"] / 100 * wgv), "warn_twh": r(v["warning_below_pct"] / 100 * wgv)})

    # ---- scenarios
    counts = gs["counts"]
    scen = []
    for c in CASES:
        full, s91 = counts[c]["full_detrended"], counts[c]["since_1991_detrended"]
        bc = brief["scenarios_gas"]["cases"].get(c, {})
        scen.append({"case": c, "n1": full["n_unmet_1twh"], "n5": full["n_unmet_5twh"], "of": full["n_winters"],
                     "n1_91": s91["n_unmet_1twh"], "of_91": s91["n_winters"],
                     "apr_median": bc.get("fill_1apr_median_pct"), "apr_p10": bc.get("fill_1apr_p10_pct")})
    replay = [{"w": x["winter"], "unmet": r(x["unmet_twh"], 2), "apr": r(x["fill_2027_04_01"])}
              for x in model["gas_replay_summary"] if x["variant"] == "detrended" and x["supply_case"] == "zentral"]
    named = {k: {"unmet": r(v["zentral"]["unmet_twh"], 1), "apr": r(v["zentral"]["fill_2027_04_01"])}
             for k, v in gs["named_cases"].items() if "zentral" in v}

    # ---- LNG (German terminals, last 400 days)
    dd = lng["daily_de"]
    n = 400
    lng_out = {"d": dd["d"][-n:], "sendout": dd["sendout"][-n:], "dtrs": dd["dtrs"][-n:],
               "current": lng["summary"]["current"]["DE"]["last_7d"]}

    # ---- power: last 14 days of the hourly mix, daily prices, adequacy scenarios
    pm = lage["power_mix"]
    keep = ["lignite", "hard_coal", "gas", "biomass", "hydro", "wind_off", "wind_on", "solar", "import", "load"]
    k0 = max(0, len(pm["t"]) - 14 * 24)
    mix = {"t": pm["t"][k0:]}
    for k in keep:
        mix[k] = [r(v, 2) for v in pm[k][k0:]]
    other = []
    for j in range(k0, len(pm["t"])):
        other.append(r(sum((pm[k][j] or 0) for k in ("oil", "other", "pumped")), 2))
    mix["other"] = other
    pdly = lage["price_daily"]
    power_scen = [{"key": k, "label": re.sub(r"(\d) C\b", "\\1 °C", v["label"]), "margin": r(v["margin_with_reserve_gw"]),
                   "margin_p90": r(v["margin_with_reserve_p90_load_gw"]), "verdict": v["verdict"]}
                  for k, v in brief["scenarios_power"].items()]

    # ---- temperature: last 45 observed days + 16-day forecast, with climatology for those days
    t = lage["temp"]
    obs_d, obs_t = t["obs"]["d"][-45:], t["obs"]["t"][-45:]
    clim = {int(doy): (m_, lo, hi) for doy, m_, lo, hi in zip(t["clim"]["doy"], t["clim"]["mean"], t["clim"]["p10"], t["clim"]["p90"])}
    days = obs_d + [d for d in t["fc"]["d"] if d > obs_d[-1]]

    def doy(d):
        dt = date.fromisoformat(d)  # 365-day scheme of temp_climatology_doy.csv (29 Feb dropped)
        leap = dt.year % 4 == 0 and (dt.year % 100 != 0 or dt.year % 400 == 0)
        return min(dt.timetuple().tm_yday - (1 if leap and dt.month > 2 else 0), 365)
    temp = {"obs": {"d": obs_d, "t": [r(v) for v in obs_t]},
            "fc": {k: t["fc"][k] if k == "d" else [r(v) for v in t["fc"][k]] for k in ("d", "p10", "p50", "p90")},
            "clim": {"d": days, "mean": [r(clim[doy(d)][0]) for d in days],
                     "p10": [r(clim[doy(d)][1]) for d in days], "p90": [r(clim[doy(d)][2]) for d in days]}}

    # ---- headline numbers and assessment
    zc = next(s for s in scen if s["case"] == "zentral")
    asmt = ROOT / "report" / "assessment.md"
    asmt_text = asmt.read_text() if asmt.exists() else ""
    src = re.search(r"\((written by [^)]+|generated from a fixed template)\)", asmt_text)
    out = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "date": brief["date"],
        "winter": cur_winter,
        "wgv_twh": wgv,
        "verdict": {"level": "warning" if brief["gas_watch"]["breached"] else "watch",
                    "breached": brief["gas_watch"]["breached"], "ok": brief["gas_watch"]["ok"],
                    "next_checkpoint": brief["gas_watch"]["next_checkpoint"]},
        "headline": {"n1": zc["n1"], "of": zc["of"], "n1_91": zc["n1_91"], "of_91": zc["of_91"],
                     "apr_median": zc["apr_median"], "apr_p10": zc["apr_p10"],
                     "fan_apr1": next(([f[1], f[3], f[5]] for f in fan if f[0] == (date(w0.year + 1, 4, 1) - w0).days), None)},
        "kpi": brief["metrics"],
        "storage": {"winters": winters, "current": cur_winter, "fan": fan, "checkpoints": checkpoints,
                    "dec1": lage.get("storage_dec1", [])},
        "scenarios": scen,
        "replay": replay,
        "named": named,
        "lng": lng_out,
        "power": {"mix": mix, "price_daily": pdly, "scenarios": power_scen},
        "temp": temp,
        "assessment_en": assessment_body(asmt_text),
        "assessment_source": src.group(1) if src else "",
        "data_issues": brief.get("data_issues", []),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
