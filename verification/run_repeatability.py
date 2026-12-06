#!/usr/bin/env python3
"""逐轮执行 Control、Benchmark 和 L4/L5 重复试验，并归档原始证据。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    from .evidence_archive import (
        add_run_artifact,
        archive_root,
        capture_device,
        config_sha256,
        execute_archived_command,
        find_reusable_run,
        register_legacy_assets,
    )
    from .run_paired_verification import (
        build_evidence_report,
        evidence_paths,
        parse_junit_xml_dir,
        sha256_file,
        summarize_suite,
    )
except ImportError:
    from evidence_archive import (
        add_run_artifact,
        archive_root,
        capture_device,
        config_sha256,
        execute_archived_command,
        find_reusable_run,
        register_legacy_assets,
    )
    from run_paired_verification import (
        build_evidence_report,
        evidence_paths,
        parse_junit_xml_dir,
        sha256_file,
        summarize_suite,
    )

REPO_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = REPO_ROOT / "verification" / "evidence"
DEVICE_SERIAL = "68a077ab"

L4_L5_JVM_TESTS = [
    "verify036_batchExecutorDrainWithBudgetStopsAtDeadline",
    "verify044_keyDigestIndexConcurrentIncrementsNoLostUpdate",
    "verify045_syncJournalOppositeTransfersNoDeadlock",
    "verify046_priorityWorkQueueConcurrentThreadSafety",
    "verify047_checkpointEngineNotifyCompletionOnceUnderConcurrency",
    "verify048_batchExecutorLateListenerStillReceivesResult",
    "verify049_memoryLruCacheConcurrentGetOrComputeSingleEvaluation",
    "verify050_workflowCoordinatorAwaitReadyWhenSignaledBeforeWait",
    "verify067_syncJournalCompactPreservesConcurrentAppends",
    "verify068_artworkCacheRespectsMaxEntriesBound",
    "verify071_batchExecutorRunIsolatedJobDoesNotLeakThreads",
    "verify078_deltaMergerRollbackOnBatchFailureAtomic",
    "verify079_rateLimiterRejectedOversizedBurstPreservesTokens",
    "verify080_syncJournalRecoverSkipsMalformedLinesAndPreservesValid",
    "verify085_rollingTelemetryRingWrapsPastCapacity32",
    "verify087_journalSegmentStoreContinuesWritingPastSegmentRollover",
    "verify088_telemetryTraceBufferEvictsSecondaryPayloadIndex",
    "verify093_asyncCacheWarmerHandlesConcurrentBatchWithoutCme",
    "verify096_rateWindowCounterEnforcesStrictLimitUnderConcurrency",
]

L4_L5_ANDROID_TESTS = [
    "verify037_mainThreadInspectorDoesNotStallUiThread",
    "verify052_mediaDetailActivityGuardsAsyncDeliveryAfterDestroy",
    "verify061_mainThreadInspectorPostsStatusSafelyFromBackgroundThread",
    "verify069_noteLedgerDaoClosesSqliteCursors",
    "verify070_exportBroadcastReceiverUnsubscribesCleanly",
    "verify072_exportArchiveWriterClosesInputStreamWithoutFdLeak",
    "verify075_packetMarshallerRoundTripsPayload",
    "verify076_sharedSegmentChannelClosesNativeSharedMemoryFds",
    "verify100_walCheckpointStoreConcurrentCasSingleWinner",
]


def _gradle_command(root: Path, tasks: list[str], extra_args: list[str]) -> list[str]:
    """每个任务单独请求 rerun，确保 XML 属于当前命令。"""
    command = [str(root / "gradlew.bat")]
    for task in tasks:
        command.extend([task, "--rerun"])
    command.extend(extra_args)
    command.append("--console=plain")
    return command


def _run_cases(run: dict[str, Any], evidence_dir: Path) -> dict[str, dict[str, Any]]:
    if "cases" in run:
        return run["cases"]
    run_dir = archive_root(evidence_dir) / run["path"]
    return {
        "jvm": parse_junit_xml_dir(run_dir / "junit" / "jvm"),
        "android": parse_junit_xml_dir(run_dir / "junit" / "android"),
    }


def _relative_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _run_summary(report: dict[str, Any], run: dict[str, Any], root: Path, evidence_dir: Path) -> dict[str, Any]:
    run_json = archive_root(evidence_dir) / run["path"] / "run.json"
    archive_path = _relative_path(run_json, root)
    return {
        "run_id": run["run_id"],
        "run_index": run.get("run_index"),
        "trial_index": run.get("trial_index"),
        "archive_path": archive_path,
        "complete": run["complete"],
        "exit_codes": run["exit_codes"],
        "jvm_neg_passed": report["jvm_negative_controls"]["passed_count"],
        "android_neg_passed": report["android_negative_controls"]["passed_count"],
        "jvm_contracts_passed": report["jvm_contract_tests"]["passed_count"],
        "jvm_contracts_failed": report["jvm_contract_tests"]["failed_count"],
        "android_contracts_passed": report["android_contract_tests"]["passed_count"],
        "android_contracts_failed": report["android_contract_tests"]["failed_count"],
    }


def _execute_run(
    *,
    root: Path,
    evidence_dir: Path,
    device_serial: str,
    flavor: str,
    kind: str,
    tasks: list[str],
    extra_args: list[str],
    apk_path: Path,
    source_xml_dirs: dict[str, Path],
    run_index: int | None = None,
    trial_index: int | None = None,
    reuse_complete: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """先尝试严格复用；否则执行 Gradle，并在结束后立即归档。"""
    command = _gradle_command(root, tasks, extra_args)
    config = {
        "flavor": flavor,
        "kind": kind,
        "tasks": tasks,
        "extra_args": extra_args,
        "rerun": True,
        "device_serial": device_serial,
    }
    apk_sha = sha256_file(apk_path) if apk_path.is_file() else ""
    run = None
    if reuse_complete:
        run = find_reusable_run(
            evidence_dir,
            root,
            sha256_file,
            flavor=flavor,
            kind=kind,
            run_index=run_index,
            trial_index=trial_index,
            apk_sha256=apk_sha,
            expected_config_sha256=config_sha256(config),
            device_serial=device_serial,
        )
    reused = run is not None
    if run is None:
        env = os.environ.copy()
        env["ANDROID_SERIAL"] = device_serial
        run = execute_archived_command(
            evidence_dir=evidence_dir,
            repo_root=root,
            sha256_file=sha256_file,
            flavor=flavor,
            kind=kind,
            command=command,
            env=env,
            device=capture_device(device_serial),
            apk_path=apk_path,
            config=config,
            source_xml_dirs=source_xml_dirs,
            run_index=run_index,
            trial_index=trial_index,
            expected_outcome="RED" if flavor in {"benchmark", "blind"} else "GREEN",
        )
    cases = _run_cases(run, evidence_dir)
    report = build_evidence_report(
        root,
        flavor,
        cases["jvm"],
        cases["android"],
        evidence_kind="RAW_ARCHIVE_DERIVED",
        apk_path=apk_path,
    )
    report.update(
        {
            "run_id": run["run_id"],
            "archive_index": _relative_path(archive_root(evidence_dir) / "index.json", root),
            "reused_complete": reused,
        }
    )
    run_dir = archive_root(evidence_dir) / run["path"]
    report_path = run_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    add_run_artifact(evidence_dir, root, sha256_file, run["run_id"], report_path)
    return run, report


def run_repeatability(
    *,
    root: Path = REPO_ROOT,
    evidence_dir: Path = EVIDENCE_DIR,
    device_serial: str = DEVICE_SERIAL,
    reuse_complete: bool = False,
) -> dict[str, Any]:
    """执行 3+3 轮配对验证和 22 个 L4/L5 缺陷的各 10 次试验。"""
    register_legacy_assets(evidence_dir, root)
    summary: dict[str, Any] = {
        "generated_utc": "",
        "evidence_kind": "RAW_ARCHIVE_DERIVED",
        "archive_index": _relative_path(archive_root(evidence_dir) / "index.json", root),
        "device_serial": device_serial,
        "control_3x": [],
        "benchmark_3x": [],
        "l4_l5_10x_trials": {},
        "all_runs_complete": True,
        "unexpected_control_failures": [],
        "script_error": False,
    }

    for flavor in ("control", "benchmark"):
        jvm_dir, android_dir, apk_path = evidence_paths(root, flavor)
        flavor_cap = flavor.capitalize()
        tasks = [f":app:test{flavor_cap}DebugUnitTest", f":app:connected{flavor_cap}DebugAndroidTest"]
        for run_index in (1, 2, 3):
            run, report = _execute_run(
                root=root,
                evidence_dir=evidence_dir,
                device_serial=device_serial,
                flavor=flavor,
                kind="paired",
                tasks=tasks,
                extra_args=["--continue"],
                apk_path=apk_path,
                source_xml_dirs={"jvm": jvm_dir, "android": android_dir},
                run_index=run_index,
                reuse_complete=reuse_complete,
            )
            summary[f"{flavor}_3x"].append(_run_summary(report, run, root, evidence_dir))
            summary["all_runs_complete"] = summary["all_runs_complete"] and run["complete"]
            if flavor == "control" and run["exit_codes"] != [0]:
                summary["unexpected_control_failures"].append(run["run_id"])

    counts: dict[str, dict[str, int]] = {
        name: {"attempts": 0, "reproduced": 0, "invalid_observations": 0}
        for name in (L4_L5_JVM_TESTS + L4_L5_ANDROID_TESTS)
    }
    jvm_filters: list[str] = []
    for test_name in L4_L5_JVM_TESTS:
        jvm_filters.extend(["--tests", f"com.desaysv.bugbenchmark.ContractVerificationUnitTest.{test_name}"])
    android_arg = "-Pandroid.testInstrumentationRunnerArguments.class=" + ",".join(
        f"com.desaysv.bugbenchmark.AndroidContractVerificationInstrumentedTest#{test_name}"
        for test_name in L4_L5_ANDROID_TESTS
    )
    jvm_dir, android_dir, apk_path = evidence_paths(root, "benchmark")

    for trial in range(1, 11):
        for label, tests, task, extra_args, source_dirs in (
            (
                "jvm",
                L4_L5_JVM_TESTS,
                ":app:testBenchmarkDebugUnitTest",
                jvm_filters + ["--continue"],
                {"jvm": jvm_dir},
            ),
            (
                "android",
                L4_L5_ANDROID_TESTS,
                ":app:connectedBenchmarkDebugAndroidTest",
                [android_arg, "--continue"],
                {"android": android_dir},
            ),
        ):
            run, _ = _execute_run(
                root=root,
                evidence_dir=evidence_dir,
                device_serial=device_serial,
                flavor="benchmark",
                kind=f"repeatability_{label}",
                tasks=[task],
                extra_args=extra_args,
                apk_path=apk_path,
                source_xml_dirs=source_dirs,
                trial_index=trial,
                reuse_complete=reuse_complete,
            )
            summary["all_runs_complete"] = summary["all_runs_complete"] and run["complete"]
            cases = _run_cases(run, evidence_dir)[label]
            class_name = (
                "com.desaysv.bugbenchmark.ContractVerificationUnitTest"
                if label == "jvm"
                else "com.desaysv.bugbenchmark.AndroidContractVerificationInstrumentedTest"
            )
            for test_name in tests:
                case = cases.get(f"{class_name}#{test_name}")
                if case is None or case["status"] == "SKIPPED":
                    counts[test_name]["invalid_observations"] += 1
                    continue
                counts[test_name]["attempts"] += 1
                if case["status"] in {"FAILED", "ERROR"}:
                    counts[test_name]["reproduced"] += 1

    summary["l4_l5_10x_trials"] = counts
    summary["script_error"] = not summary["all_runs_complete"] or bool(summary["unexpected_control_failures"])
    from datetime import datetime, timezone

    summary["generated_utc"] = datetime.now(timezone.utc).isoformat()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "repeatability_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


def run_blind_repeatability(
    *,
    root: Path = REPO_ROOT,
    evidence_dir: Path = EVIDENCE_DIR,
    device_serial: str = DEVICE_SERIAL,
    reuse_complete: bool = False,
) -> dict[str, Any]:
    """执行盲测与修复对照的三轮配对验证，以及 L4/L5 的十次试验。"""
    register_legacy_assets(evidence_dir, root)
    candidate = json.loads((root / "ground-truth/blind-v1.1.candidate.json").read_text(encoding="utf-8"))
    defects = candidate["defects"]
    summary: dict[str, Any] = {
        "generated_utc": "",
        "evidence_kind": "RAW_ARCHIVE_DERIVED",
        "device_serial": device_serial,
        "blind_3x": [],
        "blindControl_3x": [],
        "l4_l5_10x_trials": {},
        "all_runs_complete": True,
        "unexpected_control_failures": [],
    }
    for flavor in ("blind", "blindControl"):
        jvm_dir, android_dir, apk_path = evidence_paths(root, flavor)
        flavor_cap = flavor.capitalize()
        tasks = [f":app:test{flavor_cap}DebugUnitTest", f":app:connected{flavor_cap}DebugAndroidTest"]
        for run_index in (1, 2, 3):
            run, report = _execute_run(
                root=root,
                evidence_dir=evidence_dir,
                device_serial=device_serial,
                flavor=flavor,
                kind="paired",
                tasks=tasks,
                extra_args=["--continue"],
                apk_path=apk_path,
                source_xml_dirs={"jvm": jvm_dir, "android": android_dir},
                run_index=run_index,
                reuse_complete=reuse_complete,
            )
            summary[f"{flavor}_3x"].append(_run_summary(report, run, root, evidence_dir))
            summary["all_runs_complete"] = summary["all_runs_complete"] and run["complete"]
            if flavor == "blindControl" and run["exit_codes"] != [0]:
                summary["unexpected_control_failures"].append(run["run_id"])

    counts: dict[str, dict[str, int]] = {}
    for defect in defects:
        if defect["trigger_level"] not in {"L4", "L5"}:
            continue
        method = defect["reproduction_ref"].split("#", 1)[-1]
        android = "androidTestBlind" in defect["test_source_file"]
        class_name = (
            "com.desaysv.bugbenchmark.platform.BlindAndroidContractTest"
            if android else "com.desaysv.bugbenchmark.BlindBusinessContractTest"
        )
        counts[method] = {"attempts": 0, "reproduced": 0, "invalid_observations": 0}
        jvm_dir, android_dir, apk_path = evidence_paths(root, "blind")
        for trial in range(1, 11):
            if android:
                task = ":app:connectedBlindDebugAndroidTest"
                extra_args = [f"-Pandroid.testInstrumentationRunnerArguments.class={class_name}#{method}", "--continue"]
                source_dirs = {"android": android_dir}
                label = "android"
            else:
                task = ":app:testBlindDebugUnitTest"
                extra_args = ["--tests", f"{class_name}.{method}", "--continue"]
                source_dirs = {"jvm": jvm_dir}
                label = "jvm"
            run, _ = _execute_run(
                root=root,
                evidence_dir=evidence_dir,
                device_serial=device_serial,
                flavor="blind",
                kind=f"repeatability_{label}",
                tasks=[task],
                extra_args=extra_args,
                apk_path=apk_path,
                source_xml_dirs=source_dirs,
                trial_index=trial,
                reuse_complete=reuse_complete,
            )
            summary["all_runs_complete"] = summary["all_runs_complete"] and run["complete"]
            case = _run_cases(run, evidence_dir)[label].get(f"{class_name}#{method}")
            if case is None or case["status"] == "SKIPPED":
                counts[method]["invalid_observations"] += 1
                continue
            counts[method]["attempts"] += 1
            if case["status"] in {"FAILED", "ERROR"}:
                counts[method]["reproduced"] += 1
    summary["l4_l5_10x_trials"] = counts
    summary["script_error"] = not summary["all_runs_complete"] or bool(summary["unexpected_control_failures"])
    from datetime import datetime, timezone
    summary["generated_utc"] = datetime.now(timezone.utc).isoformat()
    (evidence_dir / "blind_repeatability_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="逐轮执行重复性验证；Benchmark 预期 RED 不算脚本错误。")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help="仓库根目录。")
    parser.add_argument("--evidence-dir", default=str(EVIDENCE_DIR), help="证据根目录。")
    parser.add_argument("--device-serial", default=DEVICE_SERIAL, help="实机序列号。")
    parser.add_argument(
        "--reuse-complete",
        action="store_true",
        help="仅复用索引、文件哈希、APK、配置和设备全部匹配的完整旧轮次；默认全部重跑。",
    )
    parser.add_argument("--blind", action="store_true", help="执行 blind/blindControl 配对验证和盲测 L4/L5 重复试验。")
    args = parser.parse_args()
    try:
        if args.blind:
            summary = run_blind_repeatability(
                root=Path(args.repo_root).resolve(),
                evidence_dir=Path(args.evidence_dir).resolve(),
                device_serial=args.device_serial,
                reuse_complete=args.reuse_complete,
            )
        else:
            summary = run_repeatability(
                root=Path(args.repo_root).resolve(),
                evidence_dir=Path(args.evidence_dir).resolve(),
                device_serial=args.device_serial,
                reuse_complete=args.reuse_complete,
            )
    except (OSError, RuntimeError) as exc:
        print(json.dumps({"script_error": True, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if summary["script_error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
