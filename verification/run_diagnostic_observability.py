#!/usr/bin/env python3
"""Run and archive the diagnostic observability instrumentation tests."""

from __future__ import annotations

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from verification.evidence_archive import (  # noqa: E402
    add_run_artifact,
    archive_root,
    capture_device,
    execute_archived_command,
)
from verification.run_paired_verification import sha256_file  # noqa: E402

TEST_CLASS = "com.desaysv.bugbenchmark.DiagnosticObservabilityTest"


def summarize_observability_xml(run: dict[str, Any], evidence_dir: Path) -> dict[str, Any]:
    run_dir = archive_root(evidence_dir) / run["path"]
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    suites: list[dict[str, Any]] = []
    for relative in run.get("xml_paths", []):
        root = ET.parse(run_dir / relative).getroot()
        suite = {
            "name": root.attrib.get("name", ""),
            "tests": int(root.attrib.get("tests", 0)),
            "failures": int(root.attrib.get("failures", 0)),
            "errors": int(root.attrib.get("errors", 0)),
            "skipped": int(root.attrib.get("skipped", 0)),
        }
        suites.append(suite)
        for key in totals:
            totals[key] += suite[key]
    return {
        "schema_version": "diagnostic-observability-summary-v1",
        "run_id": run["run_id"],
        "test_class": TEST_CLASS,
        "totals": totals,
        "suites": suites,
        "passed": totals["tests"] > 0 and totals["failures"] == 0 and totals["errors"] == 0 and totals["skipped"] == 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archive diagnostic observability raw JUnit XML.")
    parser.add_argument("--serial", default="68a077ab")
    parser.add_argument("--evidence-dir", type=Path, default=REPO_ROOT / "verification/evidence")
    args = parser.parse_args(argv)
    apk = REPO_ROOT / "app/build/outputs/apk/diagnostic/debug/app-diagnostic-debug.apk"
    xml_dir = REPO_ROOT / "app/build/outputs/androidTest-results/connected/debug/flavors/diagnostic"
    command = [
        str(REPO_ROOT / "gradlew.bat"),
        ":app:connectedDiagnosticDebugAndroidTest",
        f"-Pandroid.testInstrumentationRunnerArguments.class={TEST_CLASS}",
        "--console=plain",
    ]
    env = {**os.environ, "ANDROID_SERIAL": args.serial}
    run = execute_archived_command(
        evidence_dir=args.evidence_dir,
        repo_root=REPO_ROOT,
        sha256_file=sha256_file,
        flavor="diagnostic",
        kind="observability_android",
        command=command,
        env=env,
        device=capture_device(args.serial),
        apk_path=apk,
        config={"test_class": TEST_CLASS, "serial": args.serial},
        source_xml_dirs={"android": xml_dir},
        expected_outcome="GREEN",
        timeout=900,
    )
    summary = summarize_observability_xml(run, args.evidence_dir)
    run_dir = archive_root(args.evidence_dir) / run["path"]
    summary_path = run_dir / "observability_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    add_run_artifact(args.evidence_dir, REPO_ROOT, sha256_file, run["run_id"], summary_path)
    print(json.dumps({"run_id": run["run_id"], "archive_complete": run["complete"], **summary}, indent=2, ensure_ascii=False))
    return 0 if run["complete"] and summary["passed"] and run["exit_codes"] == [0] else 2


if __name__ == "__main__":
    raise SystemExit(main())
