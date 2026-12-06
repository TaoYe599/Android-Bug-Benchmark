#!/usr/bin/env python3
"""逐轮保存并校验 verification/evidence/archive-v1 原始证据。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# 延迟导入可避免 run_paired_verification 在命令行模式下形成循环导入。
HashFile = Callable[[Path], str]

ARCHIVE_SCHEMA = "archive-v1"
ARCHIVE_EVIDENCE_KIND = "RAW_ARCHIVE"
LEGACY_EVIDENCE_KIND = "LEGACY_AGGREGATE"
REQUIRED_RUN_FILES = (
    "command.json",
    "stdout.log",
    "stderr.log",
    "exit_code.json",
    "device.json",
    "apk.sha256",
    "config.sha256",
    "config.json",
)


class ArchiveError(RuntimeError):
    """归档缺失、损坏或哈希不一致。"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_bytes(data: Any) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(json_bytes(data))
    temporary.replace(path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def config_sha256(config: dict[str, Any]) -> str:
    return sha256_bytes(json_bytes(config))


def archive_root(evidence_dir: Path) -> Path:
    return evidence_dir / "archive-v1"


def load_index(evidence_dir: Path) -> dict[str, Any]:
    path = archive_root(evidence_dir) / "index.json"
    if not path.is_file():
        raise ArchiveError(f"缺少归档索引：{path}")
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"无法读取归档索引：{path}: {exc}") from exc
    if not isinstance(index, dict) or index.get("schema_version") != ARCHIVE_SCHEMA:
        raise ArchiveError("归档索引 schema_version 必须为 archive-v1。")
    if index.get("evidence_kind") != ARCHIVE_EVIDENCE_KIND:
        raise ArchiveError("归档索引 evidence_kind 必须为 RAW_ARCHIVE。")
    if not isinstance(index.get("runs"), list) or not isinstance(index.get("artifacts"), dict):
        raise ArchiveError("归档索引必须包含 runs 列表和 artifacts 对象。")
    if any(not isinstance(run, dict) for run in index["runs"]):
        raise ArchiveError("归档索引 runs 的每个元素必须为对象。")
    for relative, artifact in index["artifacts"].items():
        if not isinstance(relative, str) or not isinstance(artifact, dict):
            raise ArchiveError("归档索引 artifacts 的路径和记录必须为字符串与对象。")
        digest = artifact.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ArchiveError(f"artifact 缺少有效 SHA-256：{relative}")
    return index


def save_index(evidence_dir: Path, index: dict[str, Any]) -> None:
    index["generated_utc"] = utc_now()
    write_json(archive_root(evidence_dir) / "index.json", index)


def register_legacy_assets(evidence_dir: Path, repo_root: Path) -> Path:
    """建立索引，并把旧聚合 JSON 明确登记为 LEGACY_AGGREGATE。"""
    root = archive_root(evidence_dir)
    root.mkdir(parents=True, exist_ok=True)
    index_path = root / "index.json"
    if index_path.exists():
        index = load_index(evidence_dir)
    else:
        index = {
            "schema_version": ARCHIVE_SCHEMA,
            "evidence_kind": ARCHIVE_EVIDENCE_KIND,
            "generated_utc": utc_now(),
            "runs": [],
            "artifacts": {},
            "legacy_aggregates": [],
            "legacy_assets": [],
        }

    try:
        from .run_paired_verification import sha256_file
    except ImportError:
        from run_paired_verification import sha256_file

    legacy: dict[str, dict[str, Any]] = {
        item["path"]: item for item in index.get("legacy_aggregates", []) if isinstance(item, dict) and item.get("path")
    }
    for path in sorted(evidence_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        # 新生成的派生摘要不是原始证据；没有 evidence_kind 的旧文件才是历史聚合。
        relative = path.resolve().relative_to(repo_root.resolve()).as_posix()
        if isinstance(data, dict) and data.get("evidence_kind") == "RAW_ARCHIVE_DERIVED":
            legacy.pop(relative, None)
            continue
        legacy[relative] = {
            "path": relative,
            "sha256": sha256_file(path),
            "evidence_kind": LEGACY_EVIDENCE_KIND,
        }
    index["legacy_aggregates"] = [legacy[key] for key in sorted(legacy)]

    assets: dict[str, dict[str, Any]] = {
        item["path"]: item for item in index.get("legacy_assets", []) if isinstance(item, dict) and item.get("path")
    }
    candidates = [
        repo_root / "ground-truth" / "regular-v1.1.json",
        repo_root / "ground-truth" / "regular-v1.0.json",
        repo_root / "ground-truth" / "prototype-v0.1.json",
        repo_root / "ground-truth" / "negative-controls-v1.1.json",
        repo_root / "ground-truth" / "negative-controls-v1.0.json",
        repo_root / "app" / "build" / "outputs" / "apk" / "benchmark" / "debug" / "app-benchmark-debug.apk",
        repo_root / "app" / "build" / "outputs" / "apk" / "control" / "debug" / "app-control-debug.apk",
        repo_root / "app" / "build" / "outputs" / "apk" / "diagnostic" / "debug" / "app-diagnostic-debug.apk",
    ]
    for path in candidates:
        if path.is_file():
            relative = path.resolve().relative_to(repo_root.resolve()).as_posix()
            assets[relative] = {
                "path": relative,
                "sha256": sha256_file(path),
                "evidence_kind": "FROZEN_ASSET",
            }
    index["legacy_assets"] = [assets[key] for key in sorted(assets)]
    save_index(evidence_dir, index)
    return index_path


def _new_run_id(flavor: str, kind: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{stamp}-{flavor}-{kind}-{uuid.uuid4().hex[:10]}"


def _repo_relative(path: Path, repo_root: Path) -> str:
    return path.resolve().relative_to(repo_root.resolve()).as_posix()


def _record_artifacts(
    evidence_dir: Path,
    repo_root: Path,
    index: dict[str, Any],
    run_id: str,
    run_dir: Path,
    sha256_file: HashFile,
) -> None:
    for path in sorted(run_dir.rglob("*")):
        if path.is_file():
            relative = _repo_relative(path, repo_root)
            index["artifacts"][relative] = {
                "run_id": run_id,
                "path": relative,
                "sha256": sha256_file(path),
                "kind": "JUNIT_XML" if path.suffix == ".xml" else "RUN_METADATA",
            }


def archive_run(
    *,
    evidence_dir: Path,
    repo_root: Path,
    sha256_file: HashFile,
    flavor: str,
    kind: str,
    command: list[str],
    stdout: str,
    stderr: str,
    exit_codes: list[int],
    device: dict[str, Any],
    apk_path: Path | None,
    config: dict[str, Any],
    source_xml_dirs: dict[str, Path],
    run_index: int | None = None,
    trial_index: int | None = None,
    started_utc: str | None = None,
    source_snapshot: dict[str, tuple[int, int]] | None = None,
    expected_outcome: str = "GREEN",
) -> dict[str, Any]:
    """保存一轮已完成命令；每个 run_id 对应独立目录，立即更新索引。"""
    evidence_dir = evidence_dir.resolve()
    repo_root = repo_root.resolve()
    register_legacy_assets(evidence_dir, repo_root)
    index = load_index(evidence_dir)
    started = started_utc or utc_now()
    run_id = _new_run_id(flavor, kind)
    run_relative = Path("runs") / run_id
    run_dir = archive_root(evidence_dir) / run_relative
    run_dir.mkdir(parents=True, exist_ok=False)

    apk_sha = sha256_file(apk_path) if apk_path is not None and apk_path.is_file() else ""
    cfg_sha = config_sha256(config)
    command_data = {
        "run_id": run_id,
        "started_utc": started,
        "cwd": str(repo_root),
        "command": command,
        "environment": {"ANDROID_SERIAL": device.get("serial", "")},
        "expected_outcome": expected_outcome,
    }
    write_json(run_dir / "command.json", command_data)
    (run_dir / "stdout.log").write_text(stdout, encoding="utf-8", errors="replace")
    (run_dir / "stderr.log").write_text(stderr, encoding="utf-8", errors="replace")
    write_json(
        run_dir / "exit_code.json",
        {
            "finished_utc": utc_now(),
            "exit_codes": exit_codes,
            "expected_outcome": expected_outcome,
            # Benchmark 的预期 RED 会留下非零退出码，但不是归档脚本错误。
            "script_error": False,
        },
    )
    write_json(run_dir / "device.json", device)
    write_json(run_dir / "config.json", config)
    (run_dir / "apk.sha256").write_text(apk_sha + "\n", encoding="ascii")
    (run_dir / "config.sha256").write_text(cfg_sha + "\n", encoding="ascii")

    xml_relative_paths: list[str] = []
    xml_parse_errors: list[str] = []
    for label, source_dir in sorted(source_xml_dirs.items()):
        if not source_dir.is_dir():
            continue
        destination_dir = run_dir / "junit" / label
        for source in sorted(source_dir.glob("*.xml")):
            signature = (source.stat().st_mtime_ns, source.stat().st_size)
            # 实机/Gradle 执行只复制本轮新建或修改的 XML，避免误收上一轮结果。
            if source_snapshot is not None and source_snapshot.get(str(source.resolve())) == signature:
                continue
            destination = destination_dir / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
            xml_relative_paths.append(destination.relative_to(run_dir).as_posix())
            try:
                ET.parse(destination)
            except ET.ParseError as exc:
                xml_parse_errors.append(f"{source.name}: {exc}")

    required_present = all((run_dir / name).is_file() for name in REQUIRED_RUN_FILES)
    archived_labels = {path.split("/")[1] for path in xml_relative_paths if path.startswith("junit/")}
    complete = bool(
        required_present
        and apk_sha
        and set(source_xml_dirs).issubset(archived_labels)
        and not xml_parse_errors
    )
    run = {
        "run_id": run_id,
        "path": run_relative.as_posix(),
        "flavor": flavor,
        "kind": kind,
        "run_index": run_index,
        "trial_index": trial_index,
        "started_utc": started,
        "finished_utc": utc_now(),
        "device_serial": device.get("serial", ""),
        "apk_sha256": apk_sha,
        "config_sha256": cfg_sha,
        "config": config,
        "command": command,
        "exit_codes": exit_codes,
        "expected_outcome": expected_outcome,
        "xml_paths": xml_relative_paths,
        "xml_parse_errors": xml_parse_errors,
        "complete": complete,
    }
    write_json(run_dir / "run.json", run)
    _record_artifacts(evidence_dir, repo_root, index, run_id, run_dir, sha256_file)
    index["runs"].append(run)
    save_index(evidence_dir, index)
    run["repo_root"] = str(repo_root)
    run["archive_index"] = _repo_relative(archive_root(evidence_dir) / "index.json", repo_root)
    return run


def add_run_artifact(
    evidence_dir: Path,
    repo_root: Path,
    sha256_file: HashFile,
    run_id: str,
    path: Path,
) -> None:
    """把派生报告加入该轮 artifacts，但不改变原始 XML。"""
    index = load_index(evidence_dir)
    run = next((item for item in index["runs"] if item.get("run_id") == run_id), None)
    if run is None:
        raise ArchiveError(f"找不到运行轮次：{run_id}")
    run_dir = archive_root(evidence_dir) / run["path"]
    if not path.resolve().is_relative_to(run_dir.resolve()):
        raise ArchiveError("派生报告必须保存在对应 run 目录内。")
    _record_artifacts(evidence_dir, repo_root, index, run_id, run_dir, sha256_file)
    save_index(evidence_dir, index)


def snapshot_xml_dirs(source_xml_dirs: dict[str, Path]) -> dict[str, tuple[int, int]]:
    snapshot: dict[str, tuple[int, int]] = {}
    for source_dir in source_xml_dirs.values():
        if source_dir.is_dir():
            for path in source_dir.glob("*.xml"):
                snapshot[str(path.resolve())] = (path.stat().st_mtime_ns, path.stat().st_size)
    return snapshot


def capture_device(serial: str) -> dict[str, Any]:
    """读取设备属性；失败时保留错误，不把未知设备状态写成可用。"""
    properties = {
        "fingerprint": "ro.build.fingerprint",
        "sdk": "ro.build.version.sdk",
        "model": "ro.product.model",
        "device": "ro.product.device",
    }
    device: dict[str, Any] = {"serial": serial, "captured_utc": utc_now(), "properties": {}, "errors": []}
    for key, prop in properties.items():
        proc = subprocess.run(
            ["adb", "-s", serial, "shell", "getprop", prop],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode == 0:
            device["properties"][key] = proc.stdout.strip()
        else:
            device["errors"].append({"property": prop, "exit_code": proc.returncode, "stderr": proc.stderr.strip()})
    device["available"] = not device["errors"] and bool(device["properties"].get("fingerprint"))
    device["api"] = device["properties"].get("sdk", "")
    device["fingerprint"] = device["properties"].get("fingerprint", "")
    return device


def execute_archived_command(
    *,
    evidence_dir: Path,
    repo_root: Path,
    sha256_file: HashFile,
    flavor: str,
    kind: str,
    command: list[str],
    env: dict[str, str],
    device: dict[str, Any],
    apk_path: Path | None,
    config: dict[str, Any],
    source_xml_dirs: dict[str, Path],
    run_index: int | None = None,
    trial_index: int | None = None,
    expected_outcome: str = "GREEN",
    timeout: int | None = None,
) -> dict[str, Any]:
    """执行一条命令，结束后立即归档日志、退出码和新原始 XML。"""
    started = utc_now()
    snapshot = snapshot_xml_dirs(source_xml_dirs)
    proc = subprocess.run(
        command,
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    return archive_run(
        evidence_dir=evidence_dir,
        repo_root=repo_root,
        sha256_file=sha256_file,
        flavor=flavor,
        kind=kind,
        command=command,
        stdout=proc.stdout,
        stderr=proc.stderr,
        exit_codes=[proc.returncode],
        device=device,
        apk_path=apk_path,
        config=config,
        source_xml_dirs=source_xml_dirs,
        run_index=run_index,
        trial_index=trial_index,
        started_utc=started,
        source_snapshot=snapshot,
        expected_outcome=expected_outcome,
    )


def _validate_unique_test_keys(run_dir: Path, run: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    xml_paths = run.get("xml_paths")
    if not isinstance(xml_paths, list):
        return ["xml_paths 不是列表"]
    for relative in xml_paths:
        if not isinstance(relative, str):
            errors.append("xml_paths 包含非字符串路径")
            continue
        path = (run_dir / relative).resolve()
        if not path.is_relative_to(run_dir.resolve()):
            errors.append(f"XML 路径越出轮次目录：{relative}")
            continue
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            errors.append(f"{relative}: {exc}")
            continue
        for case in root.iter("testcase"):
            key = f"{case.attrib.get('classname', '')}#{case.attrib.get('name', '')}"
            if key in seen:
                errors.append(f"重复测试键：{key}")
            seen.add(key)
    return errors


def load_validated_runs(evidence_dir: Path, repo_root: Path, sha256_file: HashFile) -> tuple[list[dict[str, Any]], list[str]]:
    """逐轮校验完整元数据、原始 XML 和索引哈希，返回可推导轮次。"""
    index = load_index(evidence_dir)
    root = archive_root(evidence_dir)
    valid: list[dict[str, Any]] = []
    invalid: list[str] = []

    try:
        from .run_paired_verification import parse_junit_xml_dir
    except ImportError:
        from run_paired_verification import parse_junit_xml_dir

    seen_run_ids: set[str] = set()
    for run in index["runs"]:
        run_id = run.get("run_id", "<missing>")
        errors: list[str] = []
        if not isinstance(run_id, str) or not run_id or run_id in seen_run_ids:
            errors.append(f"重复或无效 run_id：{run_id}")
        if isinstance(run_id, str):
            seen_run_ids.add(run_id)
        if run.get("complete") is not True:
            errors.append("轮次未标记 complete")
        run_path = run.get("path")
        if not isinstance(run_path, str):
            errors.append("轮次缺少 path")
            invalid.append(f"{run_id}: {'; '.join(errors)}")
            continue
        run_dir = (root / run_path).resolve()
        if not run_dir.is_relative_to(root.resolve()):
            errors.append("轮次路径越出 archive-v1")
            invalid.append(f"{run_id}: {'; '.join(errors)}")
            continue
        run_artifacts = {path: data for path, data in index["artifacts"].items() if data.get("run_id") == run_id}
        if not run_artifacts:
            errors.append("索引缺少轮次 artifacts")
        for name in (*REQUIRED_RUN_FILES, "run.json"):
            path = run_dir / name
            if not path.is_file():
                errors.append(f"缺少 {name}")
                continue
            try:
                relative = path.resolve().relative_to(repo_root.resolve()).as_posix()
            except ValueError:
                errors.append(f"必需文件不在仓库证据边界内：{name}")
                continue
            if relative not in run_artifacts:
                errors.append(f"索引缺少必需 artifact：{name}")
        xml_paths = run.get("xml_paths")
        if not isinstance(xml_paths, list) or not xml_paths or any(not isinstance(path, str) for path in xml_paths):
            errors.append("轮次缺少有效 xml_paths")
        else:
            for relative in xml_paths:
                if not relative.startswith(("junit/jvm/", "junit/android/")):
                    errors.append(f"未知 XML 目录：{relative}")
                try:
                    artifact_path = (run_dir / relative).resolve().relative_to(repo_root.resolve()).as_posix()
                except ValueError:
                    errors.append(f"XML 路径越界：{relative}")
                    continue
                if artifact_path not in run_artifacts:
                    errors.append(f"索引缺少 XML artifact：{relative}")

        try:
            recorded_run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
            for key in (
                "run_id", "path", "flavor", "kind", "run_index", "trial_index", "device_serial",
                "apk_sha256", "config_sha256", "command", "exit_codes", "expected_outcome",
                "xml_paths", "complete",
            ):
                if recorded_run.get(key) != run.get(key):
                    errors.append(f"run.json 与索引字段不一致：{key}")
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"run.json 损坏：{exc}")

        for relative, artifact in run_artifacts.items():
            path = (repo_root / relative).resolve()
            if not path.is_relative_to(repo_root.resolve()) or not path.is_relative_to(run_dir):
                errors.append(f"artifact 路径越界：{relative}")
                continue
            if not path.is_file():
                errors.append(f"artifact 缺失：{relative}")
                continue
            try:
                actual = sha256_file(path)
            except OSError as exc:
                errors.append(f"artifact 不可读：{relative}: {exc}")
                continue
            if actual != artifact.get("sha256"):
                errors.append(f"artifact 哈希不符：{relative}")

        for hash_name, metadata_name in (("apk.sha256", "apk_sha256"), ("config.sha256", "config_sha256")):
            path = run_dir / hash_name
            if path.is_file() and path.read_text(encoding="ascii").strip() != run.get(metadata_name):
                errors.append(f"{hash_name} 与索引元数据不符")
        try:
            config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
            if config_sha256(config) != run.get("config_sha256"):
                errors.append("config.json 与 config.sha256 不符")
            exit_data = json.loads((run_dir / "exit_code.json").read_text(encoding="utf-8"))
            if exit_data.get("exit_codes") != run.get("exit_codes"):
                errors.append("exit_code.json 与索引退出码不一致")
            command_data = json.loads((run_dir / "command.json").read_text(encoding="utf-8"))
            if command_data.get("command") != run.get("command"):
                errors.append("command.json 与索引命令不一致")
            device_data = json.loads((run_dir / "device.json").read_text(encoding="utf-8"))
            if device_data.get("serial") != run.get("device_serial"):
                errors.append("device.json 与索引设备序列号不一致")
        except (OSError, json.JSONDecodeError, UnicodeError) as exc:
            errors.append(f"轮次元数据损坏：{exc}")
        errors.extend(_validate_unique_test_keys(run_dir, run))
        if errors:
            invalid.append(f"{run_id}: {'; '.join(errors)}")
            continue

        cases: dict[str, dict[str, Any]] = {}
        for label in ("jvm", "android"):
            relative_paths = [p for p in run["xml_paths"] if p.startswith(f"junit/{label}/")]
            selected_dir = run_dir / "junit" / label
            # parse_junit_xml_dir 按目录读取；先确认索引列出的 XML 都在该目录。
            listed = {p.removeprefix(f"junit/{label}/") for p in relative_paths}
            actual = {p.name for p in selected_dir.glob("*.xml")}
            if listed != actual:
                errors.append(f"{label} XML 清单与目录不一致")
            cases[label] = parse_junit_xml_dir(selected_dir)
        if errors:
            invalid.append(f"{run_id}: {'; '.join(errors)}")
            continue
        try:
            device = json.loads((run_dir / "device.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            device = {}
            invalid.append(f"{run_id}: device.json 损坏")
            continue
        evidence_paths = {
            relative: artifact["sha256"]
            for relative, artifact in run_artifacts.items()
            if artifact.get("kind") == "JUNIT_XML" or Path(relative).name in (*REQUIRED_RUN_FILES, "run.json")
        }
        valid.append({**run, "device": device, "cases": cases, "evidence_sha256": evidence_paths})
    return valid, invalid


def find_reusable_run(
    evidence_dir: Path,
    repo_root: Path,
    sha256_file: HashFile,
    *,
    flavor: str,
    kind: str,
    run_index: int | None,
    trial_index: int | None,
    apk_sha256: str,
    expected_config_sha256: str,
    device_serial: str,
) -> dict[str, Any] | None:
    """只在索引、全部 artifact、APK、配置和设备均匹配时复用旧轮次。"""
    try:
        runs, _ = load_validated_runs(evidence_dir, repo_root, sha256_file)
    except ArchiveError:
        return None
    matches = [
        run
        for run in runs
        if run.get("flavor") == flavor
        and run.get("kind") == kind
        and run.get("run_index") == run_index
        and run.get("trial_index") == trial_index
        and run.get("apk_sha256") == apk_sha256
        and run.get("config_sha256") == expected_config_sha256
        and run.get("device_serial") == device_serial
        and run.get("device", {}).get("available") is True
    ]
    return max(matches, key=lambda run: run.get("finished_utc", "")) if matches else None
