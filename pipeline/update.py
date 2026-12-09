#!/usr/bin/env python3
"""Daily update orchestrator: fetch -> models -> site data -> charts -> assessment -> dashboard (+ German).

Each step runs as a subprocess with a timeout. Fetch steps never stop the run;
the run exits non-zero only if every fetch step failed or a model step failed.
Fetch steps run in parallel groups, one group per data source, and sequentially inside a group:
Energy-Charts answers bursts with HTTP 429, and the gas group must keep its order (BNetzA storage
series, ENTSOG flows, then GIE, which rewrites the storage series and cross-checks the flows). Later steps run in order.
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
import threading
import time
from concurrent.futures import ThreadPoolExecutor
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


# Fetch steps of one group run one after another; the groups run at the same time.
FETCH_GROUPS = {
    "energycharts": ["fetch_energycharts_power", "fetch_energycharts_prices_flows", "fetch_energycharts_frequency"],
    "weather_smard": ["fetch_temperature", "fetch_temperature_dwd", "fetch_smard"],
    "gas": ["fetch_gas_storage", "fetch_gas_supply", "fetch_gie"],
}
PRINT_LOCK = threading.Lock()


def run_step(name: str, script: str, timeout: int) -> dict:
    script, *args = script.split()
    path = ROOT / script
    rec: dict = {"script": " ".join([script, *args])}
    if not path.exists():
        rec.update(status="missing", seconds=0)
        return rec
    t0 = time.time()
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
    tail = out.strip().splitlines()[-(12 if rec["status"] == "ok" else 40):]  # failures: enough to see the traceback
    with PRINT_LOCK:  # one block per step, also when steps run in parallel
        print(f"\n=== {name} ({script}, timeout {timeout}s) ===\n" + "\n".join(tail)
              + f"\n--- {name}: {rec['status']} in {rec['seconds']}s", flush=True)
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
    selected = [st for st in STEPS if not (args.only and st[0] not in args.only)
                and not (args.skip_fetch and st[1] == "fetch" and not args.only)]
    lock = threading.Lock()

    def record(name, kind, rec):
        nonlocal model_failed
        with lock:
            status["steps"][name] = rec
            if kind == "fetch" and rec["status"] != "missing":
                fetch_results.append(rec["status"] == "ok")
            if kind == "model" and rec["status"] in ("failed", "timeout"):
                model_failed = True
            save()

    # 1) fetch steps: groups in parallel, each group in its own order
    fetch = {st[0]: st for st in selected if st[1] == "fetch"}
    grouped = {g: [fetch[n] for n in names if n in fetch] for g, names in FETCH_GROUPS.items()}
    in_group = {n for names in FETCH_GROUPS.values() for n in names}
    grouped.update({n: [st] for n, st in fetch.items() if n not in in_group})  # ungrouped fetch steps alone

    def run_group(steps):
        for name, kind, script, timeout in steps:
            record(name, kind, run_step(name, script, timeout))

    t_fetch = time.time()
    with ThreadPoolExecutor(max_workers=max(1, len(grouped))) as ex:
        list(ex.map(run_group, [g for g in grouped.values() if g]))
    if fetch:
        status["fetch_seconds"] = round(time.time() - t_fetch, 1)
        print(f"\nFetch steps done in {status['fetch_seconds']}s (parallel groups)", flush=True)

    # 2) everything else in the listed order
    for name, kind, script, timeout in selected:
        if kind != "fetch":
            record(name, kind, run_step(name, script, timeout))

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
