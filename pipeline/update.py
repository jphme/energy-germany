#!/usr/bin/env python3
"""Daily update orchestrator: fetch -> models -> site data -> charts -> assessment -> dashboard (+ German).

Each step runs as a subprocess with a timeout. Fetch steps never stop the run;
the run exits non-zero only if every fetch step failed or a model step failed.
Steps run sequentially because Energy-Charts answers bursts with HTTP 429.
Per-step status goes to report/status.json.

Usage:
  uv run python pipeline/update.py                 # full run
  uv run python pipeline/update.py --skip-fetch    # models, charts, assessment only
  uv run python pipeline/update.py --only fetch_smard   # one step (repeatable)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / "report" / "status.json"

# (name, kind, script, timeout_s). Scripts that do not exist yet are skipped,
# so optional parts (DWD, GIE, LNG analysis) can be added independently.
STEPS = [
    ("fetch_temperature", "fetch", "scripts/fetch_temperature.py", 600),
    ("fetch_temperature_dwd", "fetch", "scripts/fetch_temperature_dwd.py", 600),
    ("fetch_energycharts_power", "fetch", "scripts/fetch_energycharts_power.py", 900),
    ("fetch_energycharts_prices_flows", "fetch", "scripts/fetch_energycharts_prices_flows.py", 900),
    ("fetch_energycharts_frequency", "fetch", "scripts/fetch_energycharts_frequency.py", 900),
    ("fetch_smard", "fetch", "scripts/fetch_smard.py", 900),
    ("fetch_gas_storage", "fetch", "scripts/fetch_gas_storage.py", 600),
    ("fetch_gas_supply", "fetch", "scripts/fetch_gas_supply.py", 1200),
    ("fetch_gie", "fetch", "scripts/fetch_gie.py --no-company", 1500),  # per-company history is static; refresh with a manual full run
    ("analyze_lng", "process", "scripts/analyze_lng.py", 300),
    ("model_gas", "model", "model/gas_model.py", 900),
    ("model_gas_doc", "model", "model/make_gas_doc.py", 300),
    ("model_power", "model", "model/power_model.py", 900),
    ("build_site_data", "build", "scripts/build_site_data.py", 300),
    ("make_charts", "build", "scripts/make_charts.py", 300),
    ("assess", "build", "scripts/assess.py", 300),
    ("build_dashboard_data", "build", "scripts/build_dashboard_data.py", 120),
    ("translate_de", "build", "scripts/translate_de.py", 300),
]


def run_step(name: str, script: str, timeout: int) -> dict:
    script, *args = script.split()
    path = ROOT / script
    rec: dict = {"script": " ".join([script, *args])}
    if not path.exists():
        rec.update(status="missing", seconds=0)
        return rec
    t0 = time.time()
    print(f"\n=== {name} ({script}, timeout {timeout}s) ===", flush=True)
    try:
        p = subprocess.run([sys.executable, str(path), *args], cwd=ROOT, timeout=timeout,
                           capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        rec["status"] = "ok" if p.returncode == 0 else "failed"
        if p.returncode != 0:
            rec["returncode"] = p.returncode
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
        rec["status"] = "timeout"
    rec["seconds"] = round(time.time() - t0, 1)
    tail = out.strip().splitlines()[-12:]
    print("\n".join(tail), flush=True)
    print(f"--- {name}: {rec['status']} in {rec['seconds']}s", flush=True)
    if rec["status"] != "ok":
        rec["log_tail"] = tail  # no secrets are printed by the steps; keep the tail short
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-fetch", action="store_true", help="skip fetch steps (and analyze_lng's fetch dependency)")
    ap.add_argument("--only", action="append", metavar="STEP", help="run only this step (repeatable)")
    args = ap.parse_args()

    names = [s[0] for s in STEPS]
    if args.only:
        bad = [n for n in args.only if n not in names]
        if bad:
            print(f"unknown step(s): {bad}; choose from {names}", file=sys.stderr)
            return 2

    status = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "steps": {}}
    STATUS.parent.mkdir(exist_ok=True)

    def save():
        STATUS.write_text(json.dumps(status, indent=2))

    fetch_results, model_failed = [], False
    t_all = time.time()
    for name, kind, script, timeout in STEPS:
        if args.only and name not in args.only:
            continue
        if args.skip_fetch and kind == "fetch" and not args.only:
            continue
        rec = run_step(name, script, timeout)
        status["steps"][name] = rec
        if kind == "fetch" and rec["status"] != "missing":
            fetch_results.append(rec["status"] == "ok")
        if kind == "model" and rec["status"] in ("failed", "timeout"):
            model_failed = True
        save()

    status["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    status["total_seconds"] = round(time.time() - t_all, 1)
    all_fetch_failed = bool(fetch_results) and not any(fetch_results)
    status["all_fetch_failed"] = all_fetch_failed
    status["model_failed"] = model_failed
    save()

    failed = [n for n, r in status["steps"].items() if r["status"] in ("failed", "timeout")]
    print(f"\nDone in {status['total_seconds']}s. Failed/timeout: {failed or 'none'}")
    if all_fetch_failed:
        print("ERROR: every fetch step failed", file=sys.stderr)
    if model_failed:
        print("ERROR: a model step failed", file=sys.stderr)
    return 1 if (all_fetch_failed or model_failed) else 0


if __name__ == "__main__":
    sys.exit(main())
