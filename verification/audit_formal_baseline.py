#!/usr/bin/env python3
"""Independently audit a completed formal ABB baseline without changing it."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evaluator.reporter import assert_no_leakage  # noqa: E402
from tools.reference_explorer import sha256_tree  # noqa: E402

REQUIRED_RUNS = 10
REQUIRED_BUDGET_SECONDS = 28800
EXPECTED_N = 80


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def verify_evidence_manifest(baseline_dir: Path) -> list[str]:
    manifest_path = baseline_dir / "evidence_manifest.json"
    if not manifest_path.is_file():
        return ["MISSING_EVIDENCE_MANIFEST"]
    manifest = read_json(manifest_path)
    files = manifest.get("files")
    if not isinstance(files, dict):
        return ["INVALID_EVIDENCE_MANIFEST"]
    errors: list[str] = []
    root = baseline_dir.resolve()
    for relative, item in files.items():
        raw = Path(relative)
        path = (root / raw).resolve()
        if raw.is_absolute() or not path.is_relative_to(root):
            errors.append(f"ESCAPING_EVIDENCE_PATH: {relative}")
            continue
        if not path.is_file():
            errors.append(f"MISSING_EVIDENCE_FILE: {relative}")
            continue
        if not isinstance(item, dict) or path.stat().st_size != item.get("size_bytes"):
            errors.append(f"EVIDENCE_SIZE_MISMATCH: {relative}")
        elif sha256_file(path) != item.get("sha256"):
            errors.append(f"EVIDENCE_HASH_MISMATCH: {relative}")
    return errors


def protocol_signature(scored: dict[str, Any]) -> str:
    protocol = scored.get("protocol", {})
    device = scored.get("device_profile", {})
    payload = {
        "benchmark_version": scored.get("benchmark_version"),
        "apk_sha256": scored.get("apk_sha256"),
        "protocol_version": protocol.get("protocol_version"),
        "budget_seconds": scored.get("budget_seconds"),
        "seed_group": protocol.get("seed_group"),
        "initial_state_hash": protocol.get("initial_state_hash"),
        "config_hash": protocol.get("config_hash"),
        "run_order_rule": protocol.get("run_order_rule"),
        "device": {
            key: device.get(key)
            for key in ("model", "fingerprint", "build_fingerprint", "api_level", "abi")
        },
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)


def audit_round(
    run_dir: Path,
    frozen_inputs: dict[str, str],
    expected_n: int = EXPECTED_N,
) -> tuple[list[str], str, int | None]:
    errors: list[str] = []
    required = ("scored_run.json", "run_summary.json", "budget_check.json", "experiment_manifest.json", "initial_state_check.json")
    for name in required:
        if not (run_dir / name).is_file():
            errors.append(f"MISSING_ROUND_FILE: {name}")
    if errors:
        return errors, "", None

    scored = read_json(run_dir / "scored_run.json")
    summary = read_json(run_dir / "run_summary.json")
    budget = read_json(run_dir / "budget_check.json")
    manifest = read_json(run_dir / "experiment_manifest.json")
    initial_state = read_json(run_dir / "initial_state_check.json")
    run_id = str(scored.get("run_id", ""))
    if scored.get("run_mode") != "formal":
        errors.append("RUN_MODE_NOT_FORMAL")
    if scored.get("validity") not in {"VALID", "VALID_SUT_EARLY_STOP"}:
        errors.append(f"INVALID_SCORED_RUN: {scored.get('validity')}")
    if scored.get("budget_seconds") != REQUIRED_BUDGET_SECONDS:
        errors.append("WRONG_FROZEN_BUDGET")
    if (
        initial_state.get("passed") is not True
        or initial_state.get("expected_apk_sha256") != scored.get("apk_sha256")
        or initial_state.get("device_apk_sha256") != scored.get("apk_sha256")
        or initial_state.get("process_running") is not False
    ):
        errors.append("INITIAL_STATE_VERIFICATION_FAILED")
    if summary.get("status") != "SCORED" or summary.get("cleanup_ok") is not True:
        errors.append("ROUND_NOT_SCORED_AND_CLEAN")
    if summary.get("run_id") != run_id or manifest.get("experiment_manifest", {}).get("run_id") != run_id:
        errors.append("RUN_ID_MISMATCH")
    frozen_manifest = manifest.get("experiment_manifest", {})
    run_index = frozen_manifest.get("run_index")
    if (
        not isinstance(run_index, int)
        or isinstance(run_index, bool)
        or run_index < 1
        or not run_dir.name.endswith(f"-{run_index:02d}")
    ):
        errors.append("RUN_INDEX_MISMATCH")
    protocol = scored.get("protocol", {})
    if protocol.get("protocol_version") != manifest.get("protocol_version"):
        errors.append("PROTOCOL_FIELD_MISMATCH: protocol_version")
    for key in ("seed_group", "initial_state_hash", "run_order_rule", "config_hash"):
        if not protocol.get(key) or protocol.get(key) != frozen_manifest.get(key):
            errors.append(f"PROTOCOL_FIELD_MISMATCH: {key}")
    device_elapsed = budget.get("device_elapsed_seconds")
    if (
        budget.get("passed") is not True
        or not isinstance(device_elapsed, (int, float))
        or isinstance(device_elapsed, bool)
        or not REQUIRED_BUDGET_SECONDS <= device_elapsed <= REQUIRED_BUDGET_SECONDS + 5
        or budget.get("device_stop_reason") != "BUDGET_REACHED"
    ):
        errors.append("DEVICE_BUDGET_NOT_CONSUMED")
    metrics = scored.get("metrics", {})
    n_value = metrics.get("N")
    if n_value != expected_n:
        errors.append(f"WRONG_DENOMINATOR: expected {expected_n}, got {n_value}")
    applicable = scored.get("applicable_defect_ids")
    if not isinstance(applicable, list) or len(applicable) != expected_n or len(set(applicable)) != len(applicable):
        errors.append("INVALID_APPLICABLE_DEFECT_IDS")

    raw_path = run_dir / "explorer" / "run.json"
    if not raw_path.is_file():
        errors.append("MISSING_RAW_EXPLORER_REPORT")
    else:
        raw = read_json(raw_path)
        metadata = raw.get("raw_metadata", {})
        if metadata.get("tool_source_sha256") != frozen_inputs.get("tools/reference_explorer.py"):
            errors.append("TOOL_SOURCE_HASH_MISMATCH")
        android_hash = sha256_tree(REPO_ROOT / "explorer/src/main/java")
        if metadata.get("tool_android_source_sha256") != android_hash:
            errors.append("TOOL_ANDROID_SOURCE_HASH_MISMATCH")
        if metadata.get("tool_source_tree_sha256") != sha256_tree(REPO_ROOT / "tools"):
            errors.append("TOOL_SOURCE_TREE_HASH_MISMATCH")
        if raw.get("apk_sha256") != scored.get("apk_sha256"):
            errors.append("RAW_APK_HASH_MISMATCH")
    return errors, protocol_signature(scored), n_value if isinstance(n_value, int) else None


def _quantile(values: list[float], percentile: float) -> float:
    position = (len(values) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    weight = position - lower
    return values[lower] * (1.0 - weight) + values[upper] * weight


def _distribution(values: list[float]) -> dict[str, float] | str:
    if not values:
        return "N/A"
    ordered = sorted(values)
    q1 = _quantile(ordered, 0.25)
    q3 = _quantile(ordered, 0.75)
    return {
        "median": round(statistics.median(ordered), 2),
        "iqr": round(q3 - q1, 2),
        "q1": round(q1, 2),
        "q3": round(q3, 2),
        "min": round(ordered[0], 2),
        "max": round(ordered[-1], 2),
    }


def expected_report_summary(scored_runs: list[dict[str, Any]]) -> dict[str, Any]:
    valid = [run for run in scored_runs if not str(run.get("validity", "")).startswith("INVALID")]
    first = scored_runs[0]
    n_total = first["metrics"]["N"]
    detection_rates = [float(run["metrics"]["detection_rate_pct"]) for run in valid if run["metrics"]["detection_rate_pct"] != "N/A"]
    evidence_rates = [float(run["metrics"]["valid_evidence_rate_pct"]) for run in valid if run["metrics"]["valid_evidence_rate_pct"] != "N/A"]
    cumulative = {
        defect_id
        for run in valid
        for defect_id in run.get("private_details", {}).get("detected_defect_ids", [])
    }
    return {
        "tool_name": first["tool_name"],
        "tool_version": first["tool_version"],
        "benchmark_version": first["benchmark_version"],
        "apk_sha256": first["apk_sha256"],
        "budget_seconds": first["budget_seconds"],
        "device_profile": first["device_profile"],
        "applicable_defect_ids": first["applicable_defect_ids"],
        "total_runs": len(scored_runs),
        "valid_runs": len(valid),
        "env_failure_run_ids": [run["run_id"] for run in scored_runs if run.get("validity") == "INVALID_ENV_FAILURE"],
        "tool_failure_run_ids": [run["run_id"] for run in scored_runs if run.get("validity") == "INVALID_TOOL_FAILURE"],
        "N": n_total,
        "detection_rate_stats": _distribution(detection_rates),
        "cumulative_dedup_detected": len(cumulative),
        "cumulative_dedup_detection_rate_pct": round(len(cumulative) / n_total * 100.0, 2) if n_total else "N/A",
        "cumulative_note": "Cross-run deduplicated cumulative rate; NOT a per-run average.",
        "fp_stats": _distribution([float(run["metrics"]["FP"]) for run in valid]),
        "unresolved_stats": _distribution([float(run["metrics"]["U"]) for run in valid]),
        "evidence_rate_stats": _distribution(evidence_rates),
        "per_run_summaries": [
            {
                "run_id": run["run_id"],
                "validity": run["validity"],
                "run_status": run["run_status"],
                "D": run["metrics"]["D"],
                "N": run["metrics"]["N"],
                "detection_rate_pct": run["metrics"]["detection_rate_pct"],
                "FP": run["metrics"]["FP"],
                "U": run["metrics"]["U"],
                "valid_evidence_rate_pct": run["metrics"]["valid_evidence_rate_pct"],
            }
            for run in scored_runs
        ],
    }


def audit_reports(baseline_dir: Path, scored_runs: list[dict[str, Any]]) -> list[str]:
    if not scored_runs:
        return ["NO_SCORED_RUNS_FOR_REPORT_AUDIT"]
    private_path = baseline_dir / "private_report" / "private_report.json"
    public_path = baseline_dir / "public_report" / "public_summary.json"
    markdown_path = baseline_dir / "public_report" / "public_summary.md"
    for path in (private_path, public_path, markdown_path):
        if not path.is_file():
            return [f"MISSING_FINAL_REPORT: {path.relative_to(baseline_dir).as_posix()}"]
    private = read_json(private_path)
    public = read_json(public_path)
    errors: list[str] = []
    if private.get("runs") != scored_runs:
        errors.append("PRIVATE_REPORT_RUNS_MISMATCH")
    expected = expected_report_summary(scored_runs)
    for label, payload in (("PRIVATE", private.get("summary", {})), ("PUBLIC", public.get("summary", {}))):
        for key, value in expected.items():
            if label == "PUBLIC" and key == "applicable_defect_ids":
                continue
            if payload.get(key) != value:
                errors.append(f"{label}_SUMMARY_MISMATCH: {key}")
    public_runs = public.get("runs", [])
    if not isinstance(public_runs, list) or len(public_runs) != len(scored_runs):
        errors.append("PUBLIC_REPORT_RUN_COUNT_MISMATCH")
    else:
        for expected_run, public_run in zip(scored_runs, public_runs):
            run_id = expected_run["run_id"]
            if public_run.get("run_id") != run_id:
                errors.append(f"PUBLIC_REPORT_RUN_ORDER_MISMATCH: {run_id}")
                continue
            for key in ("tool_name", "tool_version", "benchmark_version", "apk_sha256", "run_mode", "run_status", "validity", "budget_seconds", "elapsed_seconds"):
                if public_run.get(key) != expected_run.get(key):
                    errors.append(f"PUBLIC_RUN_MISMATCH: {run_id}: {key}")
            for key in ("metrics", "discovery_curve"):
                if public_run.get(key) != expected_run.get(key):
                    errors.append(f"PUBLIC_RUN_MISMATCH: {run_id}: {key}")
    for path in (public_path, markdown_path):
        try:
            assert_no_leakage(path.read_text(encoding="utf-8"))
        except (AssertionError, ValueError) as exc:
            errors.append(f"PUBLIC_REPORT_LEAKAGE: {path.name}: {exc}")
    return errors


def audit_baseline(baseline_dir: Path) -> dict[str, Any]:
    baseline_dir = baseline_dir.resolve()
    errors: list[str] = []
    status_path = baseline_dir / "experiment_status.json"
    status = read_json(status_path) if status_path.is_file() else {}
    if status.get("status") != "COMPLETE":
        errors.append(f"BASELINE_NOT_COMPLETE: {status.get('status', 'MISSING_STATUS')}")
    if status.get("required_valid_runs") != REQUIRED_RUNS:
        errors.append("WRONG_REQUIRED_RUN_COUNT")
    if status.get("valid_scored_runs") != REQUIRED_RUNS:
        errors.append("INSUFFICIENT_VALID_RUNS")
    valid_run_ids = status.get("valid_run_ids")
    if (
        not isinstance(valid_run_ids, list)
        or len(valid_run_ids) != REQUIRED_RUNS
        or len(set(valid_run_ids)) != REQUIRED_RUNS
    ):
        errors.append("INVALID_VALID_RUN_ID_LIST")
        valid_run_ids = []

    parameters_path = baseline_dir / "run_parameters.json"
    parameters = read_json(parameters_path) if parameters_path.is_file() else {}
    if parameters.get("mode") != "formal" or parameters.get("required_valid_runs") != REQUIRED_RUNS:
        errors.append("RUN_PARAMETERS_MISMATCH")
    if parameters.get("budget_seconds") != REQUIRED_BUDGET_SECONDS:
        errors.append("RUN_PARAMETER_BUDGET_MISMATCH")

    frozen_path = baseline_dir / "frozen_inputs.json"
    frozen = read_json(frozen_path) if frozen_path.is_file() else {}
    if not frozen:
        errors.append("MISSING_FROZEN_INPUTS")
    for relative, expected in frozen.items():
        path = Path(relative)
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.is_file():
            errors.append(f"MISSING_FROZEN_INPUT: {relative}")
        elif sha256_file(path) != expected:
            errors.append(f"FROZEN_INPUT_HASH_MISMATCH: {relative}")

    errors.extend(verify_evidence_manifest(baseline_dir))
    signatures: set[str] = set()
    round_errors: dict[str, list[str]] = {}
    scored_runs: list[dict[str, Any]] = []
    for expected_index, run_id in enumerate(valid_run_ids, 1):
        if not isinstance(run_id, str) or Path(run_id).name != run_id:
            errors.append(f"UNSAFE_RUN_ID: {run_id}")
            continue
        manifest_path = baseline_dir / "runs" / run_id / "experiment_manifest.json"
        if manifest_path.is_file():
            actual_index = read_json(manifest_path).get("experiment_manifest", {}).get("run_index")
            if actual_index != expected_index:
                errors.append(f"RUN_ORDER_MISMATCH: {run_id}: expected {expected_index}, got {actual_index}")
        round_failures, signature, _ = audit_round(baseline_dir / "runs" / run_id, frozen)
        scored_path = baseline_dir / "runs" / run_id / "scored_run.json"
        if scored_path.is_file():
            scored_runs.append(read_json(scored_path))
        if round_failures:
            round_errors[run_id] = round_failures
            errors.extend(f"{run_id}: {message}" for message in round_failures)
        if signature:
            signatures.add(signature)
    if valid_run_ids and len(signatures) != 1:
        errors.append("PROTOCOL_SIGNATURE_MISMATCH")

    report_path = baseline_dir / "report_command.json"
    report = read_json(report_path) if report_path.is_file() else {}
    if report.get("exit_code") != 0:
        errors.append("REPORT_GENERATION_FAILED")
    if scored_runs:
        errors.extend(audit_reports(baseline_dir, scored_runs))
    else:
        errors.append("NO_SCORED_RUNS_FOR_REPORT_AUDIT")

    return {
        "schema_version": "formal-baseline-audit-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_dir": str(baseline_dir),
        "status": "PASS" if not errors else "OPEN",
        "required_valid_runs": REQUIRED_RUNS,
        "valid_scored_runs": status.get("valid_scored_runs", 0),
        "valid_run_ids": valid_run_ids,
        "protocol_signature_count": len(signatures),
        "recomputed_summary": expected_report_summary(scored_runs) if scored_runs else None,
        "round_errors": round_errors,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independently audit a completed formal ABB baseline.")
    parser.add_argument("--baseline-dir", type=Path, default=REPO_ROOT / "experiments/formal-baseline")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "verification/evidence/formal-baseline-audit.json")
    args = parser.parse_args(argv)
    try:
        result = audit_baseline(args.baseline_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {
            "schema_version": "formal-baseline-audit-v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "baseline_dir": str(args.baseline_dir.resolve()),
            "status": "OPEN",
            "errors": [f"AUDIT_FAILED: {exc}"],
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "status": result["status"], "errors": result["errors"]}, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
