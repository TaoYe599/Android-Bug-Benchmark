#!/usr/bin/env python3
"""Monitor formal baseline progress without changing experiment inputs or results."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def process_alive(pid: int | None) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            check=False,
        )
        return result.returncode == 0 and f'"{pid}"' in result.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def run_baseline_audit(baseline_dir: Path) -> dict:
    audit_path = REPO_ROOT / "verification/evidence/formal-baseline-audit.json"
    command_path = REPO_ROOT / "verification/evidence/formal-baseline-audit-command.json"
    command = [
        sys.executable,
        str(REPO_ROOT / "verification/audit_formal_baseline.py"),
        "--baseline-dir", str(baseline_dir.resolve()),
        "--out", str(audit_path),
    ]
    started = datetime.now(timezone.utc).isoformat()
    try:
        result = subprocess.run(
            command, cwd=str(REPO_ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300, check=False,
        )
        record = {
            "command": command,
            "started_at_utc": started,
            "ended_at_utc": datetime.now(timezone.utc).isoformat(),
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        record = {
            "command": command,
            "started_at_utc": started,
            "ended_at_utc": datetime.now(timezone.utc).isoformat(),
            "exit_code": "TIMEOUT",
            "stdout": exc.stdout or "",
            "stderr": exc.stderr or "",
        }
    command_path.parent.mkdir(parents=True, exist_ok=True)
    command_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.is_file() else {}
    return {"status": audit.get("status", "OPEN"), "exit_code": record["exit_code"]}


def update_status(status_path: Path, baseline_dir: Path) -> dict:
    status = json.loads(status_path.read_text(encoding="utf-8"))
    final_path = baseline_dir / "experiment_status.json"
    if final_path.is_file() and (baseline_dir / "evidence_manifest.json").is_file():
        final = json.loads(final_path.read_text(encoding="utf-8"))
        status.update({
            "status": final.get("status", "OPEN"),
            "reason": final.get("status", "OPEN"),
            "valid_scored_runs": final.get("valid_scored_runs", 0),
            "completed_run_ids": final.get("valid_run_ids", []),
            "runner_pid": None,
            "runner_alive": False,
            "running_run_ids": [],
            "finished_at_utc": final.get("finished_at_utc"),
            "last_progress_update_utc": datetime.now(timezone.utc).isoformat(),
        })
        audit = run_baseline_audit(baseline_dir)
        status.update({
            "independent_audit_status": audit["status"],
            "independent_audit_exit_code": audit["exit_code"],
        })
        status_path.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return status

    runs_dir = baseline_dir / "runs"
    run_dirs = sorted(path for path in runs_dir.iterdir() if path.is_dir()) if runs_dir.is_dir() else []
    completed: list[str] = []
    running: list[str] = []
    for run_dir in run_dirs:
        summary_path = run_dir / "run_summary.json"
        if not summary_path.is_file():
            running.append(run_dir.name)
            continue
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        scored_path = run_dir / "scored_run.json"
        if summary.get("status") != "SCORED" or not summary.get("cleanup_ok") or not scored_path.is_file():
            continue
        scored = json.loads(scored_path.read_text(encoding="utf-8"))
        if str(scored.get("validity", "")).startswith("INVALID"):
            continue
        if status.get("mode") == "formal":
            budget_path = run_dir / "budget_check.json"
            if not budget_path.is_file() or not json.loads(budget_path.read_text(encoding="utf-8")).get("passed", False):
                continue
        if status.get("mode") == "diagnostic" and scored.get("diagnostic_funnel", {}).get("observability_status") not in {"COMPLETE", "PARTIAL_UNKNOWN"}:
            continue
        completed.append(str(summary["run_id"]))
    pid_path = baseline_dir / "runner.pid"
    runner_pid = int(pid_path.read_text(encoding="utf-8").strip()) if pid_path.is_file() else None
    runner_alive = process_alive(runner_pid)
    status.update({
        "runner_pid": runner_pid,
        "runner_alive": runner_alive,
        "valid_scored_runs": len(completed),
        "completed_run_ids": completed,
        "running_run_ids": running if runner_alive else [],
        "last_progress_update_utc": datetime.now(timezone.utc).isoformat(),
    })
    if runner_alive:
        if not status.get("started_at_utc"):
            preflight_path = baseline_dir / "truth_preflight.json"
            preflight = json.loads(preflight_path.read_text(encoding="utf-8")) if preflight_path.is_file() else {}
            status["started_at_utc"] = preflight.get("started_at_utc") or datetime.now(timezone.utc).isoformat()
        status.update({"status": "RUNNING", "reason": "FORMAL_BASELINE_IN_PROGRESS"})
    else:
        reason = "FINALIZATION_INCOMPLETE" if len(completed) >= int(status.get("required_valid_runs", 10)) else "RUNNER_NOT_RUNNING"
        status.update({"status": "OPEN", "reason": reason})
    status_path.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor ABB formal baseline progress.")
    parser.add_argument("--baseline-dir", type=Path, default=Path("experiments/formal-baseline"))
    parser.add_argument("--status-file", type=Path, default=Path("experiments/formal-baseline-status.json"))
    parser.add_argument("--interval-seconds", type=int, default=60)
    args = parser.parse_args()
    while True:
        status = update_status(args.status_file, args.baseline_dir)
        print(json.dumps({
            "status": status.get("status"),
            "valid_scored_runs": status.get("valid_scored_runs"),
            "running_run_ids": status.get("running_run_ids", []),
            "independent_audit_status": status.get("independent_audit_status"),
            "updated_at_utc": status.get("last_progress_update_utc"),
        }, ensure_ascii=False), flush=True)
        if (args.baseline_dir / "experiment_status.json").is_file() and (args.baseline_dir / "evidence_manifest.json").is_file():
            return 0 if status.get("independent_audit_status") == "PASS" else 2
        time.sleep(max(5, args.interval_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
