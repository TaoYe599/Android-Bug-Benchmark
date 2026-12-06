#!/usr/bin/env python3
"""解析配对验证 XML；可选执行 Gradle 并立即归档本轮原始证据。"""

from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_junit_xml_dir(xml_dir: Path) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    if not xml_dir.exists():
        return results
    for xml_file in sorted(xml_dir.glob("*.xml")):
        try:
            tree = ET.parse(xml_file)
        except ET.ParseError:
            continue
        root = tree.getroot()
        for tc in root.iter("testcase"):
            cls = tc.attrib.get("classname", "")
            name = tc.attrib.get("name", "")
            key = f"{cls}#{name}"
            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")
            if failure is not None:
                status = "FAILED"
                detail = (failure.attrib.get("message") or "") + "\n" + (failure.text or "")
            elif error is not None:
                status = "ERROR"
                detail = (error.attrib.get("message") or "") + "\n" + (error.text or "")
            elif skipped is not None:
                status = "SKIPPED"
                detail = skipped.attrib.get("message") or ""
            else:
                status = "PASSED"
                detail = ""
            results[key] = {
                "classname": cls,
                "name": name,
                "status": status,
                "time_sec": float(tc.attrib.get("time", "0") or "0"),
                "detail_excerpt": detail.strip()[:400],
            }
    return results


def summarize_suite(cases: dict[str, dict[str, Any]], class_suffix: str) -> dict[str, Any]:
    filtered = {k: v for k, v in cases.items() if v["classname"].endswith(class_suffix)}
    passed = sorted(v["name"] for v in filtered.values() if v["status"] == "PASSED")
    failed = sorted(v["name"] for v in filtered.values() if v["status"] in {"FAILED", "ERROR"})
    return {
        "total": len(filtered),
        "passed_count": len(passed),
        "failed_count": len(failed),
        "passed": passed,
        "failed": failed,
        "cases": filtered,
    }


def evidence_paths(root: Path, flavor: str) -> tuple[Path, Path, Path]:
    """返回本轮 JVM XML、设备 XML 和 APK 的固定路径。"""
    flavor_cap = flavor.capitalize()
    jvm_dir = root / "app" / "build" / "test-results" / f"test{flavor_cap}DebugUnitTest"
    android_dir = root / "app" / "build" / "outputs" / "androidTest-results" / "connected" / "debug" / "flavors" / flavor
    apk_path = root / "app" / "build" / "outputs" / "apk" / flavor / "debug" / f"app-{flavor}-debug.apk"
    return jvm_dir, android_dir, apk_path


def summarize_refs(cases: dict[str, dict[str, Any]], references: list[str]) -> dict[str, Any]:
    selected = {
        key: value for key, value in cases.items()
        if any(key.endswith(reference) for reference in references)
    }
    passed = sorted(value["name"] for value in selected.values() if value["status"] == "PASSED")
    failed = sorted(value["name"] for value in selected.values() if value["status"] in {"FAILED", "ERROR"})
    return {
        "total": len(selected),
        "passed_count": len(passed),
        "failed_count": len(failed),
        "passed": passed,
        "failed": failed,
        "cases": selected,
    }


def build_evidence_report(
    root: Path,
    flavor: str,
    jvm_cases: dict[str, dict[str, Any]],
    android_cases: dict[str, dict[str, Any]],
    *,
    evidence_kind: str,
    apk_path: Path | None = None,
) -> dict[str, Any]:
    """用同一组解析和汇总函数生成可读摘要。"""
    apk_path = apk_path or evidence_paths(root, flavor)[2]
    if flavor in {"blind", "blindControl"}:
        cand_path = root / "ground-truth/blind-v1.1.candidate.json"
        if not cand_path.is_file():
            cand_path = root / "ground-truth/blind-v1.0.candidate.json"
        candidate = json.loads(cand_path.read_text(encoding="utf-8"))
        references = [control["verification_ref"] for control in candidate["negative_controls"]]
        jvm_negative = summarize_refs(jvm_cases, references)
        android_negative = summarize_refs(android_cases, references)
        jvm_contracts = summarize_suite(jvm_cases, "BlindBusinessContractTest")
        android_contracts = summarize_suite(android_cases, "BlindAndroidContractTest")
    else:
        jvm_negative = summarize_suite(jvm_cases, "NegativeControlUnitTest")
        android_negative = summarize_suite(android_cases, "NegativeControlInstrumentedTest")
        jvm_contracts = summarize_suite(jvm_cases, "ContractVerificationUnitTest")
        android_contracts = summarize_suite(android_cases, "AndroidContractVerificationInstrumentedTest")
    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_kind": evidence_kind,
        "flavor": flavor,
        "apk_path": str(apk_path),
        "apk_sha256": sha256_file(apk_path) if apk_path.is_file() else "",
        "jvm_negative_controls": jvm_negative,
        "jvm_contract_tests": jvm_contracts,
        "android_negative_controls": android_negative,
        "android_contract_tests": android_contracts,
    }


def _print_report(report: dict[str, Any]) -> None:
    print(
        json.dumps(
            {
                "flavor": report["flavor"],
                "evidence_kind": report["evidence_kind"],
                "apk_sha256": report["apk_sha256"],
                "jvm_neg": f"{report['jvm_negative_controls']['passed_count']}/{report['jvm_negative_controls']['total']} PASSED",
                "android_neg": f"{report['android_negative_controls']['passed_count']}/{report['android_negative_controls']['total']} PASSED",
                "jvm_contracts": f"{report['jvm_contract_tests']['passed_count']} PASSED / {report['jvm_contract_tests']['failed_count']} FAILED (of {report['jvm_contract_tests']['total']})",
                "android_contracts": f"{report['android_contract_tests']['passed_count']} PASSED / {report['android_contract_tests']['failed_count']} FAILED (of {report['android_contract_tests']['total']})",
            },
            indent=2,
            ensure_ascii=False,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="解析配对验证 XML，或执行 Gradle 并归档一轮原始证据。")
    parser.add_argument("--repo-root", default=".", help="仓库根目录。")
    parser.add_argument("--flavor", choices=["control", "benchmark", "diagnostic", "blind", "blindControl"], help="只解析或执行指定 flavor。")
    parser.add_argument("--out", help="可选摘要 JSON 路径；不填时只在 --run-gradle 模式写入本轮目录。")
    parser.add_argument("--evidence-dir", help="证据根目录；默认 verification/evidence。")
    parser.add_argument("--device-serial", default="68a077ab", help="实机序列号。")
    parser.add_argument("--initialize-archive", action="store_true", help="只建立 archive-v1 索引并登记旧聚合 JSON。")
    parser.add_argument("--run-gradle", action="store_true", help="执行本轮 JVM 和设备测试，并立即归档。")
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    evidence_dir = Path(args.evidence_dir).resolve() if args.evidence_dir else root / "verification" / "evidence"

    if args.initialize_archive:
        try:
            from .evidence_archive import register_legacy_assets
        except ImportError:
            from evidence_archive import register_legacy_assets

        index_path = register_legacy_assets(evidence_dir, root)
        print(json.dumps({"archive_index": str(index_path), "evidence_kind": "RAW_ARCHIVE"}, ensure_ascii=False))
        if not args.flavor and not args.run_gradle:
            return 0

    if not args.flavor:
        parser.error("必须指定 --flavor，除非只使用 --initialize-archive。")
    if args.out is None and not args.run_gradle:
        parser.error("离线解析模式必须指定 --out。")

    jvm_dir, android_dir, apk_path = evidence_paths(root, args.flavor)
    archived_report_path: Path | None = None
    if args.run_gradle:
        import os

        try:
            from .evidence_archive import add_run_artifact, archive_root, capture_device, execute_archived_command
        except ImportError:
            from evidence_archive import add_run_artifact, archive_root, capture_device, execute_archived_command

        flavor_cap = args.flavor.capitalize()
        tasks = [f":app:test{flavor_cap}DebugUnitTest", f":app:connected{flavor_cap}DebugAndroidTest"]
        command = [str(root / "gradlew.bat")]
        for task in tasks:
            command.extend([task, "--rerun"])
        command.extend(["--continue", "--console=plain"])
        config = {
            "flavor": args.flavor,
            "tasks": tasks,
            "rerun": True,
            "continue_on_failure": True,
            "device_serial": args.device_serial,
        }
        env = os.environ.copy()
        env["ANDROID_SERIAL"] = args.device_serial
        run = execute_archived_command(
            evidence_dir=evidence_dir,
            repo_root=root,
            sha256_file=sha256_file,
            flavor=args.flavor,
            kind="paired",
            command=command,
            env=env,
            device=capture_device(args.device_serial),
            apk_path=apk_path,
            config=config,
            source_xml_dirs={"jvm": jvm_dir, "android": android_dir},
            expected_outcome="RED" if args.flavor in {"benchmark", "blind"} else "GREEN",
        )
        run_dir = archive_root(evidence_dir) / run["path"]
        jvm_cases = parse_junit_xml_dir(run_dir / "junit" / "jvm")
        android_cases = parse_junit_xml_dir(run_dir / "junit" / "android")
        report = build_evidence_report(
            root,
            args.flavor,
            jvm_cases,
            android_cases,
            evidence_kind="RAW_ARCHIVE_DERIVED",
            apk_path=apk_path,
        )
        report["run_id"] = run["run_id"]
        report["archive_index"] = run["archive_index"]
        report_path = run_dir / "report.json"
        archived_report_path = report_path
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        add_run_artifact(evidence_dir, root, sha256_file, run["run_id"], report_path)
        out_path = Path(args.out) if args.out else report_path
    else:
        jvm_cases = parse_junit_xml_dir(jvm_dir)
        android_cases = parse_junit_xml_dir(android_dir)
        report = build_evidence_report(
            root,
            args.flavor,
            jvm_cases,
            android_cases,
            evidence_kind="LEGACY_AGGREGATE",
            apk_path=apk_path,
        )
        out_path = Path(args.out)

    if out_path != archived_report_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _print_report(report)
    # 非零 Gradle 退出码已逐轮保存；预期 Benchmark RED 不是脚本错误。
    if args.run_gradle:
        if not run["complete"]:
            return 1
        if args.flavor not in {"benchmark", "blind"} and run["exit_codes"] != [0]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
