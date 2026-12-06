#!/usr/bin/env python3
"""Generate a hash-addressed ABB release manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ASSETS = (
    ".gitignore",
    "README.md",
    "docs/build-and-verification-guide.md",
    "docs/implementation-acceptance-report.md",
    "docs/final-acceptance-report.md",
    "docs/benchmark-apk-profile.md",
    "docs/pre-freeze-adjustments.md",
    "dist/public/pockethub-regular-v1.1.apk",
    "dist/public/SHA256SUMS.txt",
    "dist/blind/pockethub-blind-v1.1.apk",
    "dist/blind/SHA256SUMS.txt",
    "ground-truth/regular-v1.1.json",
    "ground-truth/prototype-v0.1.json",
    "ground-truth/blind-v1.1.json",
    "ground-truth/diagnostic-v1.1.json",
    "ground-truth/negative-controls-v1.1.json",
    "ground-truth/source-provenance-v1.0.json",
    "ground-truth/source-provenance-historical-v1.0.json",
    "experiments/protocol-v1.1.json",
    "verification/evidence/baseline-v1.json",
    "experiments/smoke-real-11/experiment_status.json",
    "experiments/smoke-real-11/evidence_manifest.json",
    "experiments/diagnostic-real-17/experiment_status.json",
    "experiments/diagnostic-real-17/evidence_manifest.json",
    "experiments/formal-short-check-9/experiment_status.json",
    "experiments/formal-short-check-9/evidence_manifest.json",
    "experiments/formal-baseline/frozen_inputs.json",
    "experiments/formal-baseline/run_parameters.json",
    "verification/evidence/archive-v1/index.json",
    "verification/evidence/closeout-checks-strict.json",
    "verification/evidence/final-consistency-check.json",
    "verification/evidence/independent-closeout-review.json",
    "verification/evidence/plan-completion-audit.json",
    "verification/evidence/audit-remediation.json",
    "verification/evidence/frozen-current-v1/manifest.json",
    "verification/evidence/quarantine/diagnostic-observability-missing-xml/quarantine.json",
    "verification/run_diagnostic_observability.py",
    "gradle/gradle-daemon-jvm.properties",
    "verification/evidence/formal-baseline-audit.json",
    "diagnostics/perturbation_report.json",
    "tools/reference_explorer.py",
    "tools/reference_explorer_config.example.json",
    "tools/reference_explorer_formal_config.json",
    "explorer/build.gradle.kts",
    "verification/run_experiment.py",
    "verification/monitor_formal_baseline.py",
    "verification/generate_release_manifest.py",
    "verification/generate_benchmark_profile.py",
    "verification/audit_formal_baseline.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def historical_source_count(repo_root: Path) -> int:
    kinds = {"historical_issue", "historical_fix_patch", "historical_issue_and_fix", "issue", "commit", "dataset"}
    defect_ids: set[str] = set()
    for name in ("source-provenance-v1.0.json", "source-provenance-historical-v1.0.json"):
        path = repo_root / "ground-truth" / name
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("candidates", data.get("entries", []))
        if not isinstance(entries, list):
            continue
        for item in entries:
            if (
                isinstance(item, dict)
                and item.get("source_kind") in kinds
                and (
                    item.get("verification_status") == "verified"
                    or (
                        item.get("verification_status") is None
                        and item.get("confidence") in {"high", "medium"}
                    )
                )
                and isinstance(item.get("locator"), str)
                and item["locator"].strip()
                and isinstance(item.get("defect_id"), str)
            ):
                defect_ids.add(item["defect_id"])
    return len(defect_ids)


def build_manifest(paths: list[Path], experiment_statuses: list[Path],
                   pending_experiments: list[str] | None = None) -> dict[str, Any]:
    assets: dict[str, Any] = {}
    for path in paths:
        resolved = path if path.is_absolute() else REPO_ROOT / path
        try:
            relative = resolved.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        except ValueError:
            relative = str(resolved)
        assets[relative] = {
            "exists": resolved.is_file(),
            "sha256": sha256_file(resolved) if resolved.is_file() else None,
        }
    experiments: dict[str, Any] = {}
    for path in experiment_statuses:
        resolved = path if path.is_absolute() else REPO_ROOT / path
        if not resolved.is_file():
            experiments[str(resolved)] = {"exists": False}
            continue
        payload = json.loads(resolved.read_text(encoding="utf-8"))
        experiments[str(resolved)] = {
            "exists": True,
            "sha256": sha256_file(resolved),
            "mode": payload.get("mode"),
            "status": payload.get("status"),
            "blocking": payload.get("blocking", True),
            "reason": payload.get("reason"),
            "required_valid_runs": payload.get("required_valid_runs"),
            "valid_scored_runs": payload.get("valid_scored_runs"),
        }
    return {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
        "experiments": experiments,
        "historical_source_count": historical_source_count(REPO_ROOT),
        "historical_source_target": 20,
        "missing_assets": sorted(path for path, item in assets.items() if not item["exists"]),
        "open_experiments": sorted(
            set(pending_experiments or [])
            | {path for path, item in experiments.items() if item.get("status") != "COMPLETE" and item.get("blocking", True)}
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a hash-addressed ABB release manifest.")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--asset", action="append", type=Path, default=[])
    parser.add_argument("--experiment-status", action="append", type=Path, default=[])
    args = parser.parse_args(argv)
    paths = [Path(path) for path in DEFAULT_ASSETS] + args.asset
    for pattern in (
        "evaluator/*.py",
        "explorer/src/main/**/*.java",
        "app/src/diagnostic/**/*.java",
        "app/src/diagnostic/**/AndroidManifest.xml",
        "experiments/smoke-real-11/scored/*.json",
        "experiments/diagnostic-real-17/runs/*/diagnostic/analysis.json",
        "experiments/diagnostic-real-17/scored/*.json",
        "verification/evidence/formal-baseline-audit-command.json",
    ):
        paths.extend(REPO_ROOT.glob(pattern))
    statuses = list(args.experiment_status)
    baseline_final = REPO_ROOT / "experiments/formal-baseline/experiment_status.json"
    pending: list[str] = []
    if baseline_final.is_file():
        statuses.append(baseline_final)
    else:
        pending.append("experiments/formal-baseline/experiment_status.json")
    payload = build_manifest(paths, statuses, pending)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "missing_assets": payload["missing_assets"], "open_experiments": payload["open_experiments"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
