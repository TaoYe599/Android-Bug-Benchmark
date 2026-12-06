#!/usr/bin/env python3
"""Run frozen ABB experiments and archive raw evidence."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
PACKAGE_NAME = "com.desaysv.bugbenchmark"
MODE_KEYS = {
    "smoke": "smoke",
    "formal": "formal_compare",
    "blind": "blind",
    "diagnostic": "diagnostic",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_command(command: list[str], timeout: int | None = None) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc)
    started = started_at.isoformat()
    try:
        proc = subprocess.run(command, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
        ended_at = datetime.now(timezone.utc)
        return {
            "command": command,
            "started_at_utc": started,
            "ended_at_utc": ended_at.isoformat(),
            "elapsed_seconds": (ended_at - started_at).total_seconds(),
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        ended_at = datetime.now(timezone.utc)
        return {
            "command": command,
            "started_at_utc": started,
            "ended_at_utc": ended_at.isoformat(),
            "elapsed_seconds": (ended_at - started_at).total_seconds(),
            "exit_code": "TIMEOUT",
            "stdout": exc.stdout or "",
            "stderr": exc.stderr or "",
        }


def adb_command(serial: str, *args: str) -> list[str]:
    return ["adb", "-s", serial, *args]


def collect_device_profile(serial: str) -> dict[str, Any]:
    props = {
        "model": "ro.product.model",
        "android_version": "ro.build.version.release",
        "api_level": "ro.build.version.sdk",
        "abi": "ro.product.cpu.abi",
        "build_fingerprint": "ro.build.fingerprint",
    }
    profile: dict[str, Any] = {"serial": serial}
    for key, prop in props.items():
        result = run_command(adb_command(serial, "shell", "getprop", prop), timeout=30)
        value = result["stdout"].strip() if result["exit_code"] == 0 else ""
        profile[key] = int(value) if key == "api_level" and value.isdigit() else value
    meminfo = run_command(adb_command(serial, "shell", "cat", "/proc/meminfo"), timeout=30)
    match = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo.get("stdout", ""), re.M)
    profile["ram_kb"] = int(match.group(1)) if match else None
    return profile


def device_matches_protocol(profile: dict[str, Any], target: dict[str, Any]) -> list[str]:
    mismatches: list[str] = []
    for key in ("serial", "model", "android_version", "api_level", "abi", "build_fingerprint"):
        expected = str(target.get(key, ""))
        actual = str(profile.get(key, ""))
        if expected and actual != expected:
            mismatches.append(f"{key}: expected '{expected}', got '{actual}'")
    return mismatches


def required_runs(protocol: dict[str, Any], mode: str) -> int:
    return int(protocol["run_modes"][MODE_KEYS[mode]]["min_independent_runs"])


def required_budget(protocol: dict[str, Any], mode: str) -> int:
    return int(protocol["run_modes"][MODE_KEYS[mode]]["budget_seconds"])


def verified_ids(truth: dict[str, Any]) -> list[str]:
    return sorted(d["defect_id"] for d in truth["defects"] if d.get("status") == "VERIFIED")


def is_valid_scored_run(scored: dict[str, Any], run_dir: Path, mode: str) -> bool:
    if str(scored.get("validity", "")).startswith("INVALID"):
        return False
    summary_path = run_dir / "run_summary.json"
    if not summary_path.is_file() or not json.loads(summary_path.read_text(encoding="utf-8")).get("cleanup_ok", False):
        return False
    if mode == "diagnostic" and scored.get("diagnostic_funnel", {}).get("observability_status") not in {"COMPLETE", "PARTIAL_UNKNOWN"}:
        return False
    if mode == "formal":
        budget_path = run_dir / "budget_check.json"
        if not budget_path.is_file() or not json.loads(budget_path.read_text(encoding="utf-8")).get("passed", False):
            return False
    return True


def make_experiment_manifest(
    *,
    protocol: dict[str, Any],
    truth: dict[str, Any],
    truth_path: Path,
    protocol_path: Path,
    apk_path: Path,
    config_path: Path,
    run_id: str,
    run_index: int,
    mode: str,
    budget_seconds: int,
    seed_group: str,
    run_order_rule: str,
    device_profile: dict[str, Any],
    tool_name: str,
    tool_version: str,
) -> dict[str, Any]:
    initial_state = {
        "package": PACKAGE_NAME,
        "data_state": "CLEARED",
        "apk_sha256": sha256_file(apk_path),
        "protocol_version": protocol["protocol_version"],
        "seed_group": seed_group,
    }
    frozen = copy.deepcopy(protocol)
    frozen["benchmark_version"] = truth["benchmark_version"]
    target_device = copy.deepcopy(protocol.get("target_device", {}))
    target_device.update(copy.deepcopy(device_profile))
    frozen["target_device"] = target_device
    frozen["experiment_manifest"] = {
        "manifest_version": "1.0",
        "run_id": run_id,
        "run_index": run_index,
        "run_mode": mode,
        "applicable_defect_ids": verified_ids(truth),
        "seed_group": seed_group,
        "initial_state_hash": canonical_hash(initial_state),
        "run_order_rule": run_order_rule,
        "config_hash": sha256_file(config_path),
        "apk_sha256": sha256_file(apk_path),
        "truth_sha256": sha256_file(truth_path),
        "protocol_sha256": sha256_file(protocol_path),
        "tool_name": tool_name,
        "tool_version": tool_version,
        "freeze_status": "FROZEN",
        "created_at_utc": utc_now(),
    }
    return frozen


def make_scoring_report(
    raw: dict[str, Any],
    manifest: dict[str, Any],
    mode: str,
    budget_seconds: int,
    explorer_result: dict[str, Any],
) -> dict[str, Any]:
    payload = copy.deepcopy(raw)
    frozen = manifest["experiment_manifest"]
    exit_code = explorer_result.get("exit_code")
    run_status = raw.get("run_status") or ("COMPLETED" if exit_code == 0 else "TOOL_FAILED")
    if exit_code != 0 and run_status == "COMPLETED":
        run_status = "TOOL_FAILED"
    payload.update(
        {
            "run_id": frozen["run_id"],
            "tool_name": raw.get("tool_name") or frozen["tool_name"],
            "tool_version": raw.get("tool_version") or frozen["tool_version"],
            "benchmark_version": manifest["benchmark_version"],
            "apk_sha256": frozen["apk_sha256"],
            "run_mode": mode,
            "run_status": run_status,
            "stop_reason": raw.get("stop_reason") or ("BUDGET_REACHED" if exit_code == 0 else "TOOL_EXIT_NONZERO"),
            "protocol_version": manifest["protocol_version"],
            "seed_group": frozen["seed_group"],
            "initial_state_hash": frozen["initial_state_hash"],
            "run_order_rule": frozen["run_order_rule"],
            "config_hash": frozen["config_hash"],
            "budget_seconds": budget_seconds,
            "device_profile": copy.deepcopy(manifest["target_device"]),
            "applicable_defect_ids": list(frozen["applicable_defect_ids"]),
            "diagnostic_complete": raw.get("diagnostic_complete") if isinstance(raw.get("diagnostic_complete"), bool) else False,
            "findings": raw.get("findings", []),
        }
    )
    for finding in payload.get("findings", []):
        if isinstance(finding, dict):
            paths = finding.get("evidence_paths", [])
            if isinstance(paths, list):
                finding["evidence_paths"] = [f"explorer/{path}" for path in paths]
    elapsed = raw.get("elapsed_seconds", explorer_result.get("elapsed_seconds", 0.0))
    try:
        payload["elapsed_seconds"] = min(max(float(elapsed), 0.0), float(budget_seconds))
    except (TypeError, ValueError):
        payload["elapsed_seconds"] = 0.0
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def reset_and_install(serial: str, apk_path: Path) -> list[dict[str, Any]]:
    commands = [
        adb_command(serial, "uninstall", PACKAGE_NAME),
        adb_command(serial, "install", "-r", str(apk_path)),
        adb_command(serial, "shell", "pm", "clear", PACKAGE_NAME),
        adb_command(serial, "shell", "am", "force-stop", PACKAGE_NAME),
    ]
    results = [run_command(command, timeout=180) for command in commands]
    install = results[1]
    if install["exit_code"] != 0:
        raise RuntimeError(f"APK install failed: {install['stderr']}")
    for result in results[2:]:
        if result["exit_code"] != 0:
            raise RuntimeError(f"Initial-state reset failed: {result['stderr']}")
    return results


def device_availability(serial: str) -> tuple[bool, dict[str, Any]]:
    result = run_command(adb_command(serial, "get-state"), timeout=30)
    return result["exit_code"] == 0 and result.get("stdout", "").strip() == "device", result


def verify_initial_state(serial: str, apk_path: Path) -> dict[str, Any]:
    package_path = run_command(adb_command(serial, "shell", "pm", "path", PACKAGE_NAME), timeout=30)
    paths = [line.removeprefix("package:") for line in package_path.get("stdout", "").splitlines() if line.startswith("package:")]
    apk_paths = [path for path in paths if path.endswith(".apk")]
    device_hash = {"exit_code": "MISSING_APK_PATH", "stdout": "", "stderr": ""}
    if apk_paths:
        device_hash = run_command(adb_command(serial, "shell", "sha256sum", apk_paths[0]), timeout=60)
    process = run_command(adb_command(serial, "shell", "pidof", PACKAGE_NAME), timeout=30)
    expected_hash = sha256_file(apk_path)
    actual_hash = device_hash.get("stdout", "").split()[0] if device_hash.get("stdout") else ""
    return {
        "package_path_command": package_path,
        "device_hash_command": device_hash,
        "process_command": process,
        "expected_apk_sha256": expected_hash,
        "device_apk_sha256": actual_hash,
        "process_running": bool(process.get("stdout", "").strip()),
        "passed": device_hash.get("exit_code") == 0 and actual_hash == expected_hash and not process.get("stdout", "").strip(),
    }


def uninstall_if_installed(serial: str, package: str) -> dict[str, Any]:
    installed = run_command(adb_command(serial, "shell", "pm", "path", package), timeout=30)
    if installed["exit_code"] != 0 or not installed.get("stdout", "").strip():
        return {
            "command": adb_command(serial, "uninstall", package),
            "started_at_utc": installed.get("started_at_utc", utc_now()),
            "ended_at_utc": utc_now(),
            "elapsed_seconds": installed.get("elapsed_seconds", 0.0),
            "exit_code": 0,
            "stdout": installed.get("stdout", ""),
            "stderr": installed.get("stderr", ""),
            "skipped": True,
            "reason": "NOT_INSTALLED",
        }
    return run_command(adb_command(serial, "uninstall", package), timeout=60)


def cleanup_device(serial: str) -> list[dict[str, Any]]:
    return [
        run_command(adb_command(serial, "shell", "am", "force-stop", PACKAGE_NAME), timeout=30),
        run_command(adb_command(serial, "shell", "pm", "clear", PACKAGE_NAME), timeout=30),
        uninstall_if_installed(serial, PACKAGE_NAME),
        uninstall_if_installed(serial, "com.desaysv.bugbenchmark.explorer.test"),
    ]


def collect_latest_diagnostic_log(serial: str, destination: Path) -> dict[str, Any]:
    listing = run_command(adb_command(serial, "shell", "run-as", PACKAGE_NAME, "ls", "-t", "files/diagnostics"), timeout=30)
    if listing["exit_code"] != 0:
        return {"status": "UNAVAILABLE", "listing": listing}
    names = [
        line.strip() for line in listing["stdout"].splitlines()
        if line.strip().endswith(".jsonl") and not line.strip().endswith(".io-error.jsonl")
    ]
    if not names:
        return {"status": "NO_LOG", "listing": listing}
    best_name = names[0]
    best_text = ""
    best_events = -1
    for name in names[:20]:
        content = run_command(adb_command(serial, "exec-out", "run-as", PACKAGE_NAME, "cat", f"files/diagnostics/{name}"), timeout=60)
        if content["exit_code"] != 0:
            continue
        event_count = 0
        for line in content["stdout"].splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("event_type") in {"REACHED", "TRIGGERED", "UNKNOWN", "IO_ERROR"}:
                event_count += 1
        if event_count > best_events:
            best_name = name
            best_text = content["stdout"]
            best_events = event_count
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(best_text, encoding="utf-8", errors="replace")
    return {
        "status": "COLLECTED",
        "device_file": best_name,
        "local_file": str(destination),
        "business_event_count": best_events,
        "candidate_files_checked": min(len(names), 20),
    }


def close_collected_diagnostic_session(log_path: Path) -> dict[str, Any]:
    events = []
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    if any(str(event.get("event_type", "")).upper() == "SESSION_END" for event in events):
        return {"status": "ALREADY_CLOSED"}
    if not events:
        return {"status": "NO_EVENTS"}
    return {"status": "DEVICE_END_MISSING"}


def score_run(run_dir: Path, truth_path: Path, manifest_path: Path, run_path: Path | None = None) -> dict[str, Any]:
    source_run = run_path or (run_dir / "raw_sut_report.json")
    command = [
        sys.executable,
        "-m",
        "evaluator",
        "score",
        "--run",
        str(source_run),
        "--truth",
        str(truth_path),
        "--experiment-manifest",
        str(manifest_path),
        "--out",
        str(run_dir / "scored_run.json"),
    ]
    result = run_command(command, timeout=300)
    write_json(run_dir / "score_command.json", result)
    return result


def generate_reports(scored_dir: Path, out_dir: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "evaluator",
        "report",
        "--experiment",
        str(scored_dir),
        "--private-out",
        str(out_dir / "private_report"),
        "--public-out",
        str(out_dir / "public_report"),
    ]
    result = run_command(command, timeout=300)
    write_json(out_dir / "report_command.json", result)
    return result


def seal_experiment_evidence(out_dir: Path) -> dict[str, Any]:
    manifest_path = out_dir / "evidence_manifest.json"
    files = {}
    for path in sorted(
        path for path in out_dir.rglob("*")
        if path.is_file() and path not in {manifest_path, out_dir / "runner.pid"}
    ):
        files[path.relative_to(out_dir).as_posix()] = {
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
    payload = {
        "schema_version": "experiment-evidence-v1",
        "generated_at_utc": utc_now(),
        "files": files,
    }
    write_json(manifest_path, payload)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run frozen ABB experiments and archive raw evidence.")
    parser.add_argument("--mode", required=True, choices=sorted(MODE_KEYS))
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--truth", required=True, type=Path)
    parser.add_argument("--protocol", type=Path, default=REPO_ROOT / "experiments/protocol-v1.1.json")
    parser.add_argument("--explorer-config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--serial", default="68a077ab")
    parser.add_argument("--target-variant", default=None, help="目标 flavor+Debug；诊断模式默认 diagnosticDebug，其他模式默认 benchmarkDebug。")
    parser.add_argument("--seed-group", default="seed-group-01")
    parser.add_argument("--run-order-rule", default="sequential-frozen-seed")
    parser.add_argument("--resume", action="store_true", help="重验并复用同一冻结输入下的有效轮次。")
    args = parser.parse_args(argv)
    target_variant = args.target_variant or ("diagnosticDebug" if args.mode == "diagnostic" else "benchmarkDebug")

    apk_path = args.apk.resolve()
    truth_path = args.truth.resolve()
    protocol_path = args.protocol.resolve()
    config_path = args.explorer_config.resolve()
    out_dir = args.out.resolve()
    for path in (apk_path, truth_path, protocol_path, config_path):
        if not path.is_file():
            parser.error(f"File not found: {path}")
    if out_dir.exists() and any(out_dir.iterdir()) and not args.resume:
        parser.error("Output directory is not empty; use --resume only with unchanged frozen inputs.")

    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    ids = verified_ids(truth)
    if not ids:
        parser.error("Truth manifest has no VERIFIED defects.")
    runs_required = required_runs(protocol, args.mode)
    budget_seconds = required_budget(protocol, args.mode)

    out_dir.mkdir(parents=True, exist_ok=True)
    pid_path = out_dir / "runner.pid"
    pid_path.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    preflight = run_command([
        sys.executable, "-m", "evaluator", "validate", "--manifest", str(truth_path),
        "--strict", "--check-evidence-files",
    ], timeout=300)
    write_json(out_dir / "truth_preflight.json", preflight)
    if preflight["exit_code"] != 0:
        print(json.dumps({"status": "OPEN", "reason": "STRICT_TRUTH_PREFLIGHT_FAILED", "stderr": preflight["stderr"]}, ensure_ascii=False))
        return 2
    scored_dir = out_dir / "scored"
    scored_dir.mkdir(parents=True, exist_ok=True)
    frozen_paths = [
        apk_path, truth_path, protocol_path, config_path,
        REPO_ROOT / "tools/reference_explorer.py",
        REPO_ROOT / "settings.gradle.kts",
        REPO_ROOT / "build.gradle.kts",
        REPO_ROOT / "gradle.properties",
        REPO_ROOT / "gradle/gradle-daemon-jvm.properties",
        REPO_ROOT / "gradle/wrapper/gradle-wrapper.properties",
        REPO_ROOT / "gradle/libs.versions.toml",
        REPO_ROOT / "app/build.gradle.kts",
        REPO_ROOT / "explorer/build.gradle.kts",
        REPO_ROOT / "verification/run_experiment.py",
        REPO_ROOT / "diagnostics/analyze_diagnostics.py",
        *sorted((REPO_ROOT / "evaluator").glob("*.py")),
        *sorted((REPO_ROOT / "explorer/src/main").rglob("*.java")),
        *sorted((REPO_ROOT / "app/src/diagnostic").rglob("*.java")),
        *sorted((REPO_ROOT / "app/src/diagnostic").rglob("AndroidManifest.xml")),
    ]
    frozen_inputs = {}
    for path in sorted(set(frozen_paths)):
        resolved = path.resolve()
        try:
            key = resolved.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            key = resolved.as_posix()
        frozen_inputs[key] = sha256_file(resolved)
    if args.resume:
        frozen_path = out_dir / "frozen_inputs.json"
        if not frozen_path.is_file() or json.loads(frozen_path.read_text(encoding="utf-8")) != frozen_inputs:
            raise RuntimeError("Resume refused: frozen inputs are missing or changed.")
    else:
        write_json(out_dir / "frozen_inputs.json", frozen_inputs)
    run_parameters = {
        "mode": args.mode,
        "serial": args.serial,
        "target_variant": target_variant,
        "seed_group": args.seed_group,
        "run_order_rule": args.run_order_rule,
        "required_valid_runs": required_runs(protocol, args.mode),
        "budget_seconds": required_budget(protocol, args.mode),
    }
    parameters_path = out_dir / "run_parameters.json"
    if args.resume:
        if not parameters_path.is_file() or json.loads(parameters_path.read_text(encoding="utf-8")) != run_parameters:
            raise RuntimeError("Resume refused: run parameters are missing or changed.")
    else:
        write_json(parameters_path, run_parameters)
    summaries: list[dict[str, Any]] = []
    valid_existing: dict[int, tuple[Path, dict[str, Any]]] = {}
    if args.resume:
        for scored_path in scored_dir.glob("*.json"):
            scored_path.unlink()
        for run_dir in sorted((out_dir / "runs").glob("*")):
            if not run_dir.is_dir() or not (run_dir / "run_summary.json").is_file():
                continue
            summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
            summaries.append(summary)
            manifest_path = run_dir / "experiment_manifest.json"
            scoring_path = run_dir / ("diagnostic_report.json" if args.mode == "diagnostic" else "scoring_report.json")
            if not manifest_path.is_file() or not scoring_path.is_file():
                continue
            try:
                result = score_run(run_dir, truth_path, manifest_path, run_path=scoring_path)
                scored_path = run_dir / "scored_run.json"
                if result["exit_code"] != 0 or not scored_path.is_file():
                    continue
                scored = json.loads(scored_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if not is_valid_scored_run(scored, run_dir, args.mode):
                continue
            run_id = str(scored["run_id"])
            (scored_dir / f"{run_id}.json").write_text(json.dumps(scored, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            run_index = int(json.loads(manifest_path.read_text(encoding="utf-8"))["experiment_manifest"]["run_index"])
            if run_index in valid_existing:
                raise RuntimeError(f"Resume refused: multiple valid runs for index {run_index}.")
            valid_existing[run_index] = (run_dir, summary)

    for run_index in range(1, runs_required + 1):
        if run_index in valid_existing:
            continue
        run_id = f"{args.mode}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{run_index:02d}"
        run_dir = out_dir / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        available, availability = device_availability(args.serial)
        write_json(run_dir / "device_availability.json", availability)
        if not available:
            summary = {
                "run_id": run_id,
                "status": "BLOCKED_DEVICE_UNAVAILABLE",
                "error": availability.get("stderr") or availability.get("stdout") or "Device is not online.",
            }
            summaries.append(summary)
            write_json(run_dir / "run_summary.json", summary)
            break
        device = collect_device_profile(args.serial)
        write_json(run_dir / "device.json", device)
        mismatches = device_matches_protocol(device, protocol.get("target_device", {}))
        if mismatches:
            summary = {"run_id": run_id, "status": "BLOCKED_DEVICE_MISMATCH", "mismatches": mismatches}
            summaries.append(summary)
            write_json(run_dir / "run_summary.json", summary)
            break

        try:
            pre_run_changes = [
                relative for relative, expected in frozen_inputs.items()
                if not (REPO_ROOT / relative).is_file() or sha256_file(REPO_ROOT / relative) != expected
            ]
            if pre_run_changes:
                raise RuntimeError(f"Frozen inputs changed before run: {pre_run_changes}")
            setup = reset_and_install(args.serial, apk_path)
            write_json(run_dir / "setup_commands.json", {"commands": setup})
            initial_state = verify_initial_state(args.serial, apk_path)
            write_json(run_dir / "initial_state_check.json", initial_state)
            if not initial_state["passed"]:
                raise RuntimeError("Installed APK hash or stopped-process initial-state check failed.")
            run_command(adb_command(args.serial, "logcat", "-c"), timeout=30)
            command = [
                sys.executable,
                str(REPO_ROOT / "tools/reference_explorer.py"),
                "--apk",
                str(apk_path),
                "--config",
                str(config_path),
                "--out",
                str(run_dir / "explorer"),
                "--budget-seconds",
                str(budget_seconds),
                "--serial",
                args.serial,
                "--target-variant",
                target_variant,
            ]
            explorer = run_command(command, timeout=budget_seconds + 600)
            write_json(run_dir / "explorer_command.json", explorer)
            changed_inputs = [
                relative for relative, expected in frozen_inputs.items()
                if not (REPO_ROOT / relative).is_file() or sha256_file(REPO_ROOT / relative) != expected
            ]
            if changed_inputs:
                raise RuntimeError(f"Frozen inputs changed during run: {changed_inputs}")
            if args.mode == "diagnostic":
                end_result = run_command(
                    adb_command(args.serial, "shell", "am", "broadcast", "-n",
                                "com.desaysv.bugbenchmark/com.desaysv.bugbenchmark.diag.DiagnosticSessionReceiver",
                                "-a", "com.desaysv.bugbenchmark.diag.END_SESSION", "--include-stopped-packages"),
                    timeout=30,
                )
                write_json(run_dir / "diagnostic_session_end.json", end_result)
                diagnostic_log = collect_latest_diagnostic_log(args.serial, run_dir / "diagnostic" / "session.jsonl")
                write_json(run_dir / "diagnostic_log_collection.json", diagnostic_log)
                if diagnostic_log.get("status") == "COLLECTED":
                    closure = close_collected_diagnostic_session(run_dir / "diagnostic" / "session.jsonl")
                    write_json(run_dir / "diagnostic" / "session_closure.json", closure)
            logcat = run_command(adb_command(args.serial, "logcat", "-d", "-t", "20000"), timeout=120)
            (run_dir / "logcat.txt").write_text(logcat["stdout"], encoding="utf-8", errors="replace")

            raw_path = run_dir / "explorer" / "run.json"
            tool_name = "reference-explorer"
            tool_version = "unknown"
            raw: dict[str, Any] = {}
            if raw_path.exists():
                raw = json.loads(raw_path.read_text(encoding="utf-8"))
                tool_name = str(raw.get("tool_name", tool_name))
                tool_version = str(raw.get("tool_version", tool_version))
            if args.mode == "formal" and raw:
                summary_path = run_dir / "explorer" / "reports" / "summary.json"
                device_summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
                device_elapsed = float(device_summary.get("elapsed_seconds", 0.0))
                device_stop = str(device_summary.get("stop_reason", ""))
                budget_ok = budget_seconds <= device_elapsed <= budget_seconds + 5 and device_stop == "BUDGET_REACHED"
                write_json(run_dir / "budget_check.json", {
                    "required_budget_seconds": budget_seconds,
                    "device_elapsed_seconds": device_elapsed,
                    "device_stop_reason": device_stop,
                    "passed": budget_ok,
                })
                raw["elapsed_seconds"] = device_elapsed
                if not budget_ok:
                    raw["run_status"] = "TOOL_FAILED"
                    raw["stop_reason"] = "BUDGET_NOT_CONSUMED"
            manifest = make_experiment_manifest(
                protocol=protocol,
                truth=truth,
                truth_path=truth_path,
                protocol_path=protocol_path,
                apk_path=apk_path,
                config_path=config_path,
                run_id=run_id,
                run_index=run_index,
                mode=args.mode,
                budget_seconds=budget_seconds,
                seed_group=args.seed_group,
                run_order_rule=args.run_order_rule,
                device_profile=device,
                tool_name=tool_name,
                tool_version=tool_version,
            )
            manifest_path = run_dir / "experiment_manifest.json"
            write_json(manifest_path, manifest)
            if not raw:
                raise RuntimeError("SUT did not produce a raw report.")
            scoring_report = make_scoring_report(raw, manifest, args.mode, budget_seconds, explorer)
            if args.mode == "diagnostic":
                from diagnostics.analyze_diagnostics import analyze_diagnostic_log

                log_path = run_dir / "diagnostic" / "session.jsonl"
                if diagnostic_log.get("status") == "COLLECTED":
                    analysis = analyze_diagnostic_log(
                        log_path,
                        total_defects=len(ids),
                        unsupported_ids=set(ids) - set(truth.get("diagnostic_observable_defect_ids", [])),
                    )
                    scoring_report["diagnostic_log_path"] = "diagnostic/session.jsonl"
                    scoring_report["diagnostic_events"] = [
                        json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()
                        if line.strip()
                    ]
                else:
                    analysis = {"observability_status": "INCOMPLETE", "reason": diagnostic_log.get("status")}
                scoring_report["run_mode"] = "diagnostic"
                scoring_report["diagnostic_complete"] = (
                    not analysis.get("validation_errors") and analysis.get("completed_sessions", 0) > 0
                )
                scoring_run = run_dir / "diagnostic_report.json"
            else:
                scoring_run = run_dir / "scoring_report.json"
            write_json(scoring_run, scoring_report)
            score_result = score_run(run_dir, truth_path, manifest_path, run_path=scoring_run)
            scored_path = run_dir / "scored_run.json"
            if args.mode == "diagnostic":
                detected_ids: set[str] = set()
                if score_result["exit_code"] == 0 and scored_path.is_file():
                    scored_diagnostic = json.loads(scored_path.read_text(encoding="utf-8"))
                    detected_ids = set(scored_diagnostic.get("private_details", {}).get("detected_defect_ids", []))
                if diagnostic_log.get("status") == "COLLECTED":
                    analysis = analyze_diagnostic_log(
                        log_path,
                        total_defects=len(ids),
                        detected_ids=detected_ids,
                        unsupported_ids=set(ids) - set(truth.get("diagnostic_observable_defect_ids", [])),
                    )
                else:
                    analysis = {"observability_status": "INCOMPLETE", "reason": diagnostic_log.get("status")}
                write_json(run_dir / "diagnostic" / "analysis.json", analysis)
            if score_result["exit_code"] == 0 and scored_path.exists():
                scored = json.loads(scored_path.read_text(encoding="utf-8"))
                (scored_dir / f"{run_id}.json").write_text(json.dumps(scored, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                status = "SCORED"
            else:
                status = "SCORE_FAILED"
            summary = {
                "run_id": run_id,
                "status": status,
                "explorer_exit_code": explorer["exit_code"],
                "score_exit_code": score_result["exit_code"],
                "budget_seconds": budget_seconds,
            }
        except Exception as exc:
            summary = {"run_id": run_id, "status": "RUN_FAILED", "error": str(exc)}
        finally:
            cleanup = cleanup_device(args.serial)
            write_json(run_dir / "cleanup_commands.json", {"commands": cleanup})
        summary["cleanup_ok"] = all(result["exit_code"] == 0 for result in cleanup)
        if not summary["cleanup_ok"] and summary.get("status") == "SCORED":
            summary["status"] = "CLEANUP_FAILED"
        summaries.append(summary)
        write_json(run_dir / "run_summary.json", summary)

    scored_files = sorted(scored_dir.glob("*.json"))
    valid_scored = 0
    valid_run_ids: list[str] = []
    protocol_signatures: set[str] = set()
    for path in scored_files:
        scored = json.loads(path.read_text(encoding="utf-8"))
        run_id = str(scored.get("run_id", ""))
        if not is_valid_scored_run(scored, out_dir / "runs" / run_id, args.mode):
            continue
        protocol = scored.get("protocol", {})
        device = scored.get("device_profile", {})
        signature = json.dumps({
            "benchmark_version": scored.get("benchmark_version"),
            "apk_sha256": scored.get("apk_sha256"),
            "protocol_version": protocol.get("protocol_version"),
            "budget_seconds": scored.get("budget_seconds"),
            "seed_group": protocol.get("seed_group"),
            "initial_state_hash": protocol.get("initial_state_hash"),
            "config_hash": protocol.get("config_hash"),
            "run_order_rule": protocol.get("run_order_rule"),
            "device": {key: device.get(key) for key in ("model", "fingerprint", "build_fingerprint", "api_level", "abi")},
        }, sort_keys=True, ensure_ascii=False)
        protocol_signatures.add(signature)
        valid_scored += 1
        valid_run_ids.append(run_id)
    report_result = generate_reports(scored_dir, out_dir) if scored_files else {"exit_code": "SKIPPED"}
    status = "COMPLETE" if valid_scored >= runs_required and len(protocol_signatures) == 1 else "OPEN"
    final = {
        "schema_version": "1.0",
        "mode": args.mode,
        "status": status,
        "reason": (
            "BLOCKED_DEVICE_UNAVAILABLE"
            if any(item.get("status") == "BLOCKED_DEVICE_UNAVAILABLE" for item in summaries)
            else status
        ),
        "required_valid_runs": runs_required,
        "valid_scored_runs": valid_scored,
        "valid_run_ids": valid_run_ids,
        "reused_valid_runs": len(valid_existing),
        "budget_seconds_per_run": budget_seconds,
        "runs": summaries,
        "report_exit_code": report_result.get("exit_code"),
        "blocking": False if args.mode == "diagnostic" and status == "COMPLETE" else True,
        "finished_at_utc": utc_now(),
    }
    write_json(out_dir / "experiment_status.json", final)
    sealed = seal_experiment_evidence(out_dir)
    final["sealed_evidence_files"] = len(sealed["files"])
    write_json(out_dir / "experiment_status.json", final)
    seal_experiment_evidence(out_dir)
    pid_path.unlink(missing_ok=True)
    print(json.dumps(final, indent=2, ensure_ascii=False))
    return 0 if status == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
