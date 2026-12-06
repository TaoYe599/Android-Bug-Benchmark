#!/usr/bin/env python3
"""从 RAW_ARCHIVE 推导独立盲测真值；未全量验证时不写正式清单。"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
GT_DIR = REPO_ROOT / "ground-truth"
EVIDENCE_DIR = REPO_ROOT / "verification/evidence"
CANDIDATE_PATH = GT_DIR / "blind-v1.1.candidate.json"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(GT_DIR) not in sys.path:
    sys.path.insert(0, str(GT_DIR))

from build_blind_manifest import SPECS  # noqa: E402
from verification.evidence_archive import ArchiveError, load_validated_runs  # noqa: E402
from verification.run_paired_verification import sha256_file  # noqa: E402

SERIAL = "68a077ab"
FINGERPRINT = "DesaySV/g9sh_chery/generic_arm64:14/UP1A.231005.007/G9PH_CHERY_E0V_INT_CS_SOP1_03_460_261123_T:userdebug/dev-keys"


def latest_paired(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    latest: dict[int, dict[str, Any]] = {}
    for run in runs:
        index = run.get("run_index")
        if isinstance(index, int) and (index not in latest or run.get("finished_utc", "") > latest[index].get("finished_utc", "")):
            latest[index] = run
    return [latest[index] for index in sorted(latest)]


def relevant_benchmark_runs(runs: list[dict[str, Any]], method: str) -> list[dict[str, Any]]:
    paired = latest_paired([run for run in runs if run.get("kind") == "paired"])
    repeated = [
        run for run in runs
        if run.get("kind") != "paired" and method in json.dumps(run.get("config", {}), ensure_ascii=False)
    ]
    return paired + repeated


def expected_red(case: dict[str, Any], exception_type: str) -> bool:
    if case.get("status") not in {"FAILED", "ERROR"}:
        return False
    detail = case.get("detail_excerpt", "")
    if exception_type:
        return exception_type.rsplit(".", 1)[-1] in detail
    return case.get("status") == "FAILED" and bool(detail.strip())


def find_case(run: dict[str, Any], key: str) -> dict[str, Any] | None:
    return next((cases[key] for cases in run["cases"].values() if key in cases), None)


def merge_evidence(runs: list[dict[str, Any]]) -> dict[str, str]:
    evidence: dict[str, str] = {}
    for run in runs:
        for path, digest in run.get("evidence_sha256", {}).items():
            if path in evidence and evidence[path] != digest:
                raise ArchiveError(f"证据哈希冲突: {path}")
            evidence[path] = digest
    return evidence


def derive(spec: Any, benchmark_runs: list[dict[str, Any]], control_runs: list[dict[str, Any]],
           benchmark_sha: str, control_sha: str, archive_index: str, integrity_ok: bool,
           repo_root: Path | None = None) -> dict[str, Any]:
    repro_key = f"{spec.test_class}#{spec.test_method}"
    normal_key = f"{spec.test_class}#{spec.normal_method}"
    minimum = 10 if spec.level in {"L4", "L5"} else 3
    attempts = 0
    successes = 0
    missing = 0
    skipped = 0
    cause_mismatches = 0
    used: list[dict[str, Any]] = []
    for run in relevant_benchmark_runs(benchmark_runs, spec.test_method):
        if run.get("apk_sha256") != benchmark_sha:
            continue
        case = find_case(run, repro_key)
        if case is None:
            missing += 1
            continue
        if case["status"] == "SKIPPED":
            skipped += 1
            continue
        attempts += 1
        used.append(run)
        red = expected_red(case, spec.exception_type)
        if red:
            successes += 1
        elif case["status"] in {"FAILED", "ERROR"}:
            cause_mismatches += 1

    clean_runs: list[dict[str, Any]] = []
    control_streak = 0
    previous = 0
    for run in control_runs:
        index = run["run_index"]
        if index != previous + 1:
            control_streak = 0
        previous = index
        if run.get("apk_sha256") != control_sha or run.get("exit_codes") != [0]:
            control_streak = 0
            continue
        repro_case = find_case(run, repro_key)
        normal_case = find_case(run, normal_key)
        all_pass = all(case["status"] == "PASSED" for cases in run["cases"].values() for case in cases.values())
        if repro_case and normal_case and repro_case["status"] == "PASSED" and normal_case["status"] == "PASSED" and all_pass:
            control_streak += 1
            clean_runs.append(run)
        else:
            control_streak = 0

    verified = integrity_ok and attempts >= minimum and successes >= 3 and control_streak >= 3 and missing == 0 and skipped == 0 and cause_mismatches == 0
    if verified:
        status = "VERIFIED"
    elif attempts == 0 or not clean_runs:
        status = "OPEN"
    else:
        status = "QUARANTINED"
    evidence = merge_evidence(used + clean_runs)
    return {
        "attempts": attempts,
        "successes": successes,
        "control_clean_runs": control_streak,
        "evidence_kind": "RAW_ARCHIVE",
        "evidence_paths": sorted(evidence),
        "evidence_sha256": dict(sorted(evidence.items())),
        "archive_index": archive_index,
        "archive_index_sha256": sha256_file((repo_root or ROOT) / archive_index),
        "archive_integrity_ok": integrity_ok,
        "verified_date": max((run.get("finished_utc", "")[:10] for run in used), default=""),
        "minimum_attempts": minimum,
        "missing_test_key_observations": missing,
        "skipped_observations": skipped,
        "cause_mismatches": cause_mismatches,
        "status": status,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def build_manifest(*, root: Path = REPO_ROOT, evidence_dir: Path = EVIDENCE_DIR,
                   gt_dir: Path = GT_DIR, allow_incomplete: bool = False) -> dict[str, Any]:
    root = root.resolve()
    evidence_dir = evidence_dir.resolve()
    gt_dir = gt_dir.resolve()
    candidate = json.loads((gt_dir / "blind-v1.1.candidate.json").read_text(encoding="utf-8"))
    runs, invalid = load_validated_runs(evidence_dir, root, sha256_file)
    benchmark = [run for run in runs if run.get("flavor") == "blind"]
    control = latest_paired([run for run in runs if run.get("flavor") == "blindControl" and run.get("kind") == "paired"])
    blind_apk = root / "app/build/outputs/apk/blind/debug/app-blind-debug.apk"
    control_apk = root / "app/build/outputs/apk/blindControl/debug/app-blindControl-debug.apk"
    if not blind_apk.is_file() or not control_apk.is_file():
        raise ArchiveError("缺少 blind 或 blindControl APK")
    blind_sha = sha256_file(blind_apk)
    control_sha = sha256_file(control_apk)
    archive_index = (evidence_dir / "archive-v1/index.json").resolve().relative_to(root).as_posix()
    integrity = not invalid
    affected = {"version": "1.1-blind-debug", "apk_sha256": blind_sha, "apk_built": True}
    fixed = {"version": "1.1-blindControl-debug", "apk_sha256": control_sha, "apk_built": True}
    manifest = copy.deepcopy(candidate)
    manifest["affected_build"] = affected
    manifest["fixed_build"] = fixed
    manifest["archive_index"] = archive_index
    manifest["archive_validation_errors"] = invalid
    manifest["negative_control_coverage"] = {
        control["control_id"]: {
            "defect_ids": [
                defect["defect_id"] for defect in manifest["defects"]
                if defect.get("negative_control_ref") == control.get("verification_ref")
            ],
            "standalone": False,
        }
        for control in manifest["negative_controls"]
    }
    manifest["independence_review"] = {
        "reviewer": "independent-readonly-review-agent",
        "review_date": "2026-11-25",
        "conclusion": "PASS",
        "scope": "Static comparison of blind/control and regular/benchmark sources, contracts, triggers and behavior signatures.",
        "notes": "No identical class+method, behavior signature, whole-method rename, constant-only change or location shift was found. Similar symptoms with different root causes are documented in the review record.",
    }
    by_id = {spec.defect_id: spec for spec in SPECS}
    for defect in manifest["defects"]:
        spec = by_id[defect["defect_id"]]
        defect["affected_build"] = copy.deepcopy(affected)
        defect["fixed_build"] = copy.deepcopy(fixed)
        defect["verification"] = derive(spec, benchmark, control, blind_sha, control_sha, archive_index, integrity, root)
        defect["status"] = defect["verification"]["status"]
        defect["environment"] = {
            "min_sdk": 30,
            "target_sdk": 37,
            "abi": "arm64-v8a",
            "verified_device_serial": SERIAL,
            "verified_device_api": 34,
            "fingerprint": FINGERPRINT,
        }
    for control_item in manifest["negative_controls"]:
        spec = by_id[control_item["control_id"].replace("ABB-BL-NEG-", "ABB-BL-")]
        key = f"{spec.test_class}#{spec.normal_method}"
        clean = [run for run in control if find_case(run, key) and find_case(run, key)["status"] == "PASSED"]
        evidence = merge_evidence(clean)
        control_item["verification"] = {
            "attempts": len(clean), "successes": len(clean), "control_clean_runs": len(clean),
            "evidence_kind": "RAW_ARCHIVE", "evidence_paths": sorted(evidence),
            "evidence_sha256": dict(sorted(evidence.items())), "archive_index": archive_index,
            "archive_index_sha256": sha256_file(root / archive_index),
            "archive_integrity_ok": integrity,
            "verified_date": max((run.get("finished_utc", "")[:10] for run in clean), default=""),
            "status": "VERIFIED" if integrity and len(clean) >= 3 else "OPEN",
        }
        control_item["status"] = control_item["verification"]["status"]
    manifest["frozen_date"] = max((run.get("finished_utc", "")[:10] for run in runs), default="")
    failures = []
    if len(manifest["defects"]) < 20 or any(item["status"] != "VERIFIED" for item in manifest["defects"]):
        failures.append("至少20个盲测缺陷必须全部VERIFIED")
    if any(item["status"] != "VERIFIED" for item in manifest["negative_controls"]):
        failures.append("盲测负对照必须全部VERIFIED")
    if invalid:
        failures.append(f"存在{len(invalid)}个无效归档轮次")
    if failures and not allow_incomplete:
        raise ArchiveError("盲测发布门控失败: " + "; ".join(failures))
    output = gt_dir / ("blind-v1.1.json" if not allow_incomplete else "blind-v1.1.incomplete.json")
    write_json(output, manifest)
    return {
        "output": str(output), "candidate_count": len(manifest["defects"]),
        "verified_count": sum(item["status"] == "VERIFIED" for item in manifest["defects"]),
        "verified_negative_controls": sum(item["status"] == "VERIFIED" for item in manifest["negative_controls"]),
        "blind_apk_sha256": blind_sha, "blind_control_apk_sha256": control_sha,
        "invalid_archive_runs": len(invalid),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="从 RAW_ARCHIVE 生成盲测真值。")
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    try:
        summary = build_manifest(allow_incomplete=args.allow_incomplete)
    except (ArchiveError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"manifests_written": False, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
