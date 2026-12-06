#!/usr/bin/env python3
"""Run ABB closeout checks without starting long device experiments."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def run_check(name: str, command: list[str]) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat()
    proc = subprocess.run(command, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
    return {
        "name": name,
        "command": command,
        "started_at_utc": started,
        "ended_at_utc": datetime.now(timezone.utc).isoformat(),
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run ABB closeout checks without long device experiments.")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--strict-manifests", action="store_true")
    parser.add_argument("--skip-tools-tests", action="store_true")
    args = parser.parse_args(argv)

    checks: list[tuple[str, list[str]]] = [
        ("evaluator_tests", [sys.executable, "-m", "unittest", "discover", "-s", "evaluator/tests", "-v"]),
        ("verification_tests", [sys.executable, "-m", "unittest", "discover", "-s", "verification/tests", "-v"]),
    ]
    diagnostics_tests = REPO_ROOT / "diagnostics/tests"
    if diagnostics_tests.exists():
        checks.append(("diagnostics_tests", [sys.executable, "-m", "unittest", "discover", "-s", "diagnostics/tests", "-v"]))
    tools_tests = REPO_ROOT / "tools/tests"
    if tools_tests.exists() and not args.skip_tools_tests:
        checks.append(("reference_explorer_tests", [sys.executable, "-m", "unittest", "discover", "-s", "tools/tests", "-v"]))
    if args.strict_manifests:
        for name, manifest in (
            ("regular_truth", "ground-truth/regular-v1.1.json"),
            ("prototype_truth", "ground-truth/prototype-v0.1.json"),
            ("blind_truth", "ground-truth/blind-v1.1.json"),
            ("diagnostic_truth", "ground-truth/diagnostic-v1.1.json"),
        ):
            checks.append((name, [sys.executable, "-m", "evaluator", "validate", "--manifest", manifest, "--strict", "--check-evidence-files"]))
    checks.extend(
        [
            ("benchmark_apk_audit", [sys.executable, "verification/audit_apk_leakage.py", "--apk", "dist/public/pockethub-regular-v1.1.apk"]),
            ("blind_apk_audit", [sys.executable, "verification/audit_apk_leakage.py", "--apk", "dist/blind/pockethub-blind-v1.1.apk"]),
            ("control_apk_audit", [sys.executable, "verification/audit_apk_leakage.py", "--apk", "app/build/outputs/apk/control/debug/app-control-debug.apk"]),
            ("diagnostic_apk_audit", [sys.executable, "verification/audit_apk_leakage.py", "--apk", "app/build/outputs/apk/diagnostic/debug/app-diagnostic-debug.apk", "--allow-diagnostic"]),
        ]
    )

    results = [run_check(name, command) for name, command in checks]
    payload = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "strict_manifests": args.strict_manifests,
        "passed": all(item["exit_code"] == 0 for item in results),
        "checks": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "passed": payload["passed"], "failed": [item["name"] for item in results if item["exit_code"] != 0]}, indent=2, ensure_ascii=False))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
