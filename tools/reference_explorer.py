#!/usr/bin/env python3
"""Project-local generic APK explorer host (Python standard library only).

Example:
  python tools/reference_explorer.py --apk app.apk \
    --config tools/reference_explorer_config.example.json --out evidence/run \
    --budget-seconds 60 --serial DEVICE --target-variant benchmarkDebug

The device-side STATIC_ONLY inventory is produced by Android DexFile. This host
checks ZIP/DEX structure and hashes; it does not parse method bodies or answers.
Raw evidence and evaluator.adapters-compatible run.json are written under --out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import struct
import subprocess
import sys
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGET_PACKAGE = "com.desaysv.bugbenchmark"
TEST_PACKAGE = "com.desaysv.bugbenchmark.explorer.test"
TEST_CLASS = "com.desaysv.bugbenchmark.explorer.ReferenceExplorerTest"
TOOL_VERSION = "0.1.0"
ALLOWED_CONFIG_KEYS = {
    "package_prefixes", "target_package", "method_patterns", "seed", "max_calls", "max_depth",
    "budget_seconds", "safe_mode", "max_events",
}
FORBIDDEN_TOKENS = ("truth", "ground", "defect", "answer", "verification", "oracle", "expected")
DEX_NAME = re.compile(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex")
VARIANT = re.compile(r"([A-Za-z][A-Za-z0-9]*)Debug")
MAX_APK_BYTES = 2 * 1024 * 1024 * 1024
MAX_DEX_BYTES = 128 * 1024 * 1024
MAX_TOTAL_DEX_BYTES = 512 * 1024 * 1024


class ExplorerError(RuntimeError):
    """A fail-closed input or environment error."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_tree(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(
        path for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    ):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ExplorerError(f"Duplicate configuration key: {key}")
        result[key] = value
    return result


def _reject_forbidden(value: Any, path: str = "config") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = key.lower().replace("-", "").replace("_", "")
            if any(token in normalized for token in FORBIDDEN_TOKENS):
                raise ExplorerError(f"Forbidden answer/validation key: {path}.{key}")
            _reject_forbidden(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_forbidden(item, f"{path}[{index}]")
    elif isinstance(value, str):
        normalized = value.lower().replace("-", "").replace("_", "")
        if any(token in normalized for token in FORBIDDEN_TOKENS):
            raise ExplorerError(f"Forbidden answer/validation value: {path}")


def load_config(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        if len(raw) > 32_768:
            raise ExplorerError("Configuration exceeds 32768 bytes.")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ExplorerError(f"Cannot read configuration: {exc}") from exc
    _reject_forbidden(data)
    if not isinstance(data, dict):
        raise ExplorerError("Configuration root must be an object.")
    unknown = set(data) - ALLOWED_CONFIG_KEYS
    if unknown:
        raise ExplorerError(f"Unknown configuration keys: {sorted(unknown)}")
    target_package = data.get("target_package")
    if not isinstance(target_package, str) or not re.fullmatch(
        r"[A-Za-z_$][A-Za-z0-9_$]*(\.[A-Za-z_$][A-Za-z0-9_$]*)+", target_package
    ):
        raise ExplorerError("target_package must be a valid package name.")
    prefixes = data.get("package_prefixes")
    if not isinstance(prefixes, list) or not 1 <= len(prefixes) <= 64:
        raise ExplorerError("package_prefixes must contain 1..64 package prefixes.")
    for prefix in prefixes:
        if not isinstance(prefix, str) or not re.fullmatch(
            r"[A-Za-z_$][A-Za-z0-9_$]*(\.[A-Za-z_$][A-Za-z0-9_$]*)*", prefix
        ) or len(prefix) > 200:
            raise ExplorerError(f"Invalid package prefix: {prefix!r}")
    patterns = data.get("method_patterns", [])
    if not isinstance(patterns, list) or len(patterns) > 64:
        raise ExplorerError("method_patterns must be an array of at most 64 regex strings.")
    for pattern in patterns:
        if not isinstance(pattern, str) or not pattern or len(pattern) > 200:
            raise ExplorerError("Method patterns must be non-empty strings of at most 200 characters.")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ExplorerError(f"Invalid method pattern: {pattern!r}") from exc
    seed = data.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(2**63) <= seed < 2**63:
        raise ExplorerError("seed must be a signed 64-bit integer.")
    for key, default, maximum in (
        ("max_calls", 100, 100_000_000),
        ("max_depth", 1, 16),
        ("max_events", 50_000, 1_000_000),
    ):
        value = data.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
            raise ExplorerError(f"{key} must be an integer in 1..{maximum}.")
    budget = data.get("budget_seconds", 60.0)
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not math.isfinite(budget) or not 0.1 <= budget <= 86_400:
        raise ExplorerError("budget_seconds must be a finite number in 0.1..86400.")
    if "safe_mode" in data and not isinstance(data["safe_mode"], bool):
        raise ExplorerError("safe_mode must be boolean.")
    return {
        "package_prefixes": list(dict.fromkeys(prefixes)),
        "target_package": target_package,
        "method_patterns": list(dict.fromkeys(patterns)),
        "seed": seed,
        "max_calls": data.get("max_calls", 100),
        "max_depth": data.get("max_depth", 1),
        "max_events": data.get("max_events", 50_000),
        "budget_seconds": float(budget),
        "safe_mode": data.get("safe_mode", True),
    }


def _check_dex(data: bytes, name: str) -> dict[str, Any]:
    """Bound the DEX header, declared size, map and all indexed table ranges."""
    if len(data) < 112 or data[:4] != b"dex\n" or data[7:8] != b"\0":
        raise ExplorerError(f"Invalid or truncated DEX header: {name}")
    file_size, header_size, endian_tag = struct.unpack_from("<III", data, 32)
    if header_size < 112 or header_size > len(data):
        raise ExplorerError(f"Invalid DEX header size: {name}")
    if file_size < header_size or file_size > len(data):
        raise ExplorerError(f"DEX declared size is outside member bounds: {name}")
    if endian_tag not in (0x12345678,):
        raise ExplorerError(f"Unsupported reverse-endian DEX: {name}")
    map_offset = struct.unpack_from("<I", data, 52)[0]
    if map_offset < header_size or map_offset + 4 > file_size:
        raise ExplorerError(f"DEX map offset is outside file bounds: {name}")
    data_size, data_offset = struct.unpack_from("<II", data, 104)
    if data_size and (data_offset < header_size or data_offset + data_size > file_size):
        raise ExplorerError(f"DEX data section is outside file bounds: {name}")
    data_end = data_offset + data_size if data_size else file_size
    # size, offset pairs from string_ids through data; widths are fixed by DEX format.
    for label, offset, width in (
        ("string_ids", 56, 4), ("type_ids", 64, 4), ("proto_ids", 72, 12),
        ("field_ids", 80, 8), ("method_ids", 88, 8), ("class_defs", 96, 32),
    ):
        count = struct.unpack_from("<I", data, offset)[0]
        table_offset = struct.unpack_from("<I", data, offset + 4)[0]
        if count and (table_offset < header_size or table_offset + count * width > data_end
                      or table_offset + count * width > map_offset):
            raise ExplorerError(f"DEX {label} table is outside file bounds: {name}")
    map_count = struct.unpack_from("<I", data, map_offset)[0]
    if map_offset + 4 + map_count * 12 > data_end:
        raise ExplorerError(f"DEX map list is outside data bounds: {name}")
    return {"entry": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def validate_apk(path: Path) -> dict[str, Any]:
    """Validate ZIP CRCs, multidex membership and DEX structural boundaries."""
    try:
        if not path.is_file() or path.stat().st_size < 112 or path.stat().st_size > MAX_APK_BYTES:
            raise ExplorerError("APK is missing, truncated or exceeds 2 GiB.")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        dex_records: list[dict[str, Any]] = []
        total_dex = 0
        seen: set[str] = set()
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > 100_000:
                raise ExplorerError("APK has an excessive ZIP member count.")
            for info in infos:
                if info.flag_bits & 1:
                    raise ExplorerError("Encrypted APK members are not accepted.")
                if info.file_size > MAX_APK_BYTES:
                    raise ExplorerError("APK member exceeds size limit.")
                if not DEX_NAME.fullmatch(info.filename):
                    continue
                if info.filename in seen or info.is_dir():
                    raise ExplorerError("Duplicate or invalid DEX member name.")
                seen.add(info.filename)
                if info.file_size < 112 or info.file_size > MAX_DEX_BYTES or total_dex + info.file_size > MAX_TOTAL_DEX_BYTES:
                    raise ExplorerError("DEX member size exceeds safe bounds.")
                with archive.open(info) as stream:
                    data = stream.read(MAX_DEX_BYTES + 1)
                if len(data) != info.file_size:
                    raise ExplorerError(f"Truncated DEX member: {info.filename}")
                record = _check_dex(data, info.filename)
                record["zip_crc_verified"] = True  # EOF read also validates the ZIP CRC.
                dex_records.append(record)
                total_dex += len(data)
        if not dex_records:
            raise ExplorerError("APK contains no classes.dex.")
        dex_records.sort(key=lambda item: (item["entry"] != "classes.dex", item["entry"]))
        return {"apk_sha256": digest.hexdigest(), "apk_bytes": path.stat().st_size, "dex_files": dex_records}
    except ExplorerError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError, struct.error, NotImplementedError) as exc:
        raise ExplorerError(f"Bad APK: {exc}") from exc


def parse_device_list(output: str) -> list[str]:
    devices = []
    for line in output.splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 2 and fields[1] == "device":
            devices.append(fields[0])
    return devices


class Adb:
    def __init__(self, executable: str, serial: str | None, evidence: Path, commands: list[dict[str, Any]]):
        self.executable = executable
        self.serial = serial
        self.evidence = evidence
        self.commands = commands

    def argv(self, *arguments: str) -> list[str]:
        return [self.executable, *(["-s", self.serial] if self.serial else []), *arguments]

    def run(self, *arguments: str, timeout: float = 120, check: bool = True) -> subprocess.CompletedProcess[str]:
        argv = self.argv(*arguments)
        started = time.monotonic()
        record: dict[str, Any] = {"started_utc": utc_now(), "argv": argv}
        try:
            result = subprocess.run(argv, cwd=REPO_ROOT, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=timeout, check=False)
            record.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                          elapsed_seconds=time.monotonic() - started)
            (self.evidence / f"command-{len(self.commands) + 1:03d}.stdout.txt").write_text(result.stdout, encoding="utf-8")
            (self.evidence / f"command-{len(self.commands) + 1:03d}.stderr.txt").write_text(result.stderr, encoding="utf-8")
            self.commands.append(record)
            if check and result.returncode != 0:
                raise ExplorerError(f"Command failed ({result.returncode}): {' '.join(argv)}\n{result.stderr[-2000:]}")
            return result
        except subprocess.TimeoutExpired as exc:
            record.update(returncode=None, error="TIMEOUT", stdout=str(exc.stdout or ""), stderr=str(exc.stderr or ""),
                          elapsed_seconds=time.monotonic() - started)
            self.commands.append(record)
            raise ExplorerError(f"Command timed out: {' '.join(argv)}") from exc
        except OSError as exc:
            record.update(returncode=None, error=str(exc))
            self.commands.append(record)
            raise ExplorerError(f"Cannot execute adb/Gradle: {exc}") from exc


def gradle_executable() -> str:
    return str(REPO_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew"))


def build_test_apk(variant: str, evidence: Path, commands: list[dict[str, Any]]) -> Path:
    match = VARIANT.fullmatch(variant)
    if not match:
        raise ExplorerError("-PtargetVariant must be a flavor followed by Debug.")
    flavor = match.group(1)
    command = [gradle_executable(), f":explorer:assemble{variant}",
               f"-PtargetVariant={variant}", "--console=plain"]
    started = time.monotonic()
    record: dict[str, Any] = {"started_utc": utc_now(), "argv": command, "cwd": str(REPO_ROOT)}
    try:
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=1200, check=False)
        (evidence / "gradle.stdout.txt").write_text(result.stdout, encoding="utf-8")
        (evidence / "gradle.stderr.txt").write_text(result.stderr, encoding="utf-8")
        record.update(returncode=result.returncode, elapsed_seconds=time.monotonic() - started)
        commands.append(record)
        if result.returncode:
            raise ExplorerError(f"Gradle build failed; see gradle.stderr.txt: {result.stderr[-2000:]}")
    except subprocess.TimeoutExpired as exc:
        commands.append({**record, "returncode": None, "error": "TIMEOUT"})
        raise ExplorerError("Gradle build timed out.") from exc
    except OSError as exc:
        commands.append({**record, "returncode": None, "error": str(exc)})
        raise ExplorerError(f"Cannot execute Gradle wrapper: {exc}") from exc
    test_dir = REPO_ROOT / "explorer" / "build" / "outputs" / "apk" / flavor / "debug"
    test_candidates = [path for path in test_dir.glob("*.apk") if "androidTest" not in path.name]
    if len(test_candidates) != 1:
        raise ExplorerError(f"Expected one explorer test APK, found {test_candidates}")
    return test_candidates[0]


def device_properties(adb: Adb, evidence: Path) -> dict[str, str]:
    result = adb.run("shell", "getprop", timeout=30)
    properties = {}
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"\[([^]]+)\]: \[(.*)]", line)
        if match:
            properties[match.group(1)] = match.group(2)
    (evidence / "device-properties.json").write_text(json.dumps(properties, indent=2), encoding="utf-8")
    return properties


def build_instrumentation_arguments(config: dict[str, Any], apk_sha: str, run_id: str,
                                    remote_apk: str, budget: float) -> list[str]:
    """Seed and canonical JSON are explicit so identical inputs give identical call schedules."""
    arguments: list[str] = []
    for key, value in (
        ("explorer_apk", remote_apk), ("explorer_apk_sha256", apk_sha),
        ("explorer_run_id", run_id), ("explorer_config", shlex.quote(canonical_json(config).decode("utf-8"))),
        ("explorer_seed", str(config["seed"])), ("explorer_budget_seconds", str(budget)),
        ("class", TEST_CLASS),
    ):
        arguments.extend(["-e", key, value])
    arguments.extend(["--user", "0"])
    arguments.append(TEST_PACKAGE + "/androidx.test.runner.AndroidJUnitRunner")
    return arguments


def convert_report(run_id: str, summary: dict[str, Any], events: list[dict[str, Any]],
                   apk_info: dict[str, Any], config: dict[str, Any], budget: float,
                   elapsed: float, properties: dict[str, str], serial: str | None,
                   run_status: str, stop_reason: str, config_sha: str,
                   target_apk: Path, test_apk: Path, evidence_dir: Path | None = None) -> dict[str, Any]:
    findings = []
    candidate_evidence = ["reports/runtime_events.jsonl", "evidence/instrument.stdout.txt",
                          "evidence/instrument.stderr.txt", "evidence/logcat.txt", "evidence/device-properties.json"]
    evidence_root = evidence_dir.parent if evidence_dir is not None else None
    evidence_paths = candidate_evidence if evidence_root is None else [
        path for path in candidate_evidence
        if (evidence_root / path).is_file() and (evidence_root / path).stat().st_size > 0
    ]
    for event in events:
        if event.get("evidence_kind") != "RUNTIME" or event.get("outcome") not in {"EXCEPTION", "TIMEOUT"}:
            continue
        exception_type = str(event.get("exception_type") or "")
        descriptor = str(event.get("descriptor") or "")
        findings.append({
            "finding_id": f"{run_id}-call-{event.get('call_index', len(findings) + 1)}",
            "discovered_at_sec": float(event.get("elapsed_ms", 0)) / 1000.0,
            "target_class": str(event.get("target_class") or ""),
            "target_method": str(event.get("target_method") or ""),
            "symptom_kind": "timeout" if event.get("outcome") == "TIMEOUT" else "exception",
            "exception_type": exception_type,
            "message": str(event.get("message") or "")[:2000],
            "behavior_signature": exception_type + "|" + descriptor,
            "evidence_paths": evidence_paths,
            "reproduction_steps": [
                f"Install target APK SHA-256 {apk_info['apk_sha256']} and explorer test APK.",
                f"Use generic configuration SHA-256 {config_sha} and seed {config['seed']}.",
                f"Invoke {event.get('target_class')}.{event.get('target_method')} descriptor {descriptor} "
                f"with recorded arguments {event.get('arguments')} at sequence index {event.get('sequence_index')}.",
            ],
            "standalone_evidence_complete": True,
            "stack_trace": str(event.get("stack_trace") or ""),
            "raw": event,
        })
    fingerprint = properties.get("ro.build.fingerprint", "")
    return {
        "schema_version": "reference-explorer-run-v1",
        "run_id": run_id,
        "tool_name": "ReferenceExplorer",
        "tool_version": TOOL_VERSION,
        # No answer library is consulted. Offline scoring must bind this generic version explicitly.
        "benchmark_version": "unbound-generic-apk",
        "apk_sha256": apk_info["apk_sha256"],
        "budget_seconds": budget,
        "elapsed_seconds": elapsed,
        "run_mode": "smoke",
        "run_status": run_status,
        "stop_reason": stop_reason,
        "device_profile": {"serial": serial, "model": properties.get("ro.product.model", ""),
                           "fingerprint": fingerprint, "sdk": properties.get("ro.build.version.sdk", ""),
                           "abi": properties.get("ro.product.cpu.abi", "")},
        "applicable_defect_ids": None,
        "findings": findings,
        "diagnostic_events": None,
        "diagnostic_complete": False,
        "raw_metadata": {
            "generated_utc": utc_now(), "config": config, "config_sha256": config_sha,
            "apk": apk_info, "target_apk_sha256": sha256_file(target_apk),
            "explorer_test_apk_sha256": sha256_file(test_apk),
            "device_summary": summary, "static_inventory_is_runtime_coverage": False,
            "applicable_defects_bound_by_sut": False,
            "evidence_directory": "evidence", "reports_directory": "reports",
        },
    }


def read_events(path: Path) -> list[dict[str, Any]]:
    events = []
    if not path.exists():
        raise ExplorerError("Device runtime report is missing.")
    if path.stat().st_size > 128 * 1024 * 1024:
        raise ExplorerError("Device runtime report exceeds size limit.")
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ExplorerError(f"Malformed runtime JSONL at line {number}: {exc}") from exc
        if not isinstance(event, dict):
            raise ExplorerError(f"Runtime event at line {number} is not an object.")
        events.append(event)
    return events


def run(args: argparse.Namespace) -> dict[str, Any]:
    variant = args.target_variant
    if not VARIANT.fullmatch(variant):
        raise ExplorerError("--target-variant must be a flavor followed by Debug.")
    if isinstance(args.budget_seconds, bool) or not math.isfinite(args.budget_seconds) or not 0.1 <= args.budget_seconds <= 86_400:
        raise ExplorerError("--budget-seconds must be in 0.1..86400.")
    config_path = Path(args.config).resolve()
    apk_path = Path(args.apk).resolve()
    out = Path(args.out).resolve()
    config = load_config(config_path)
    apk_info = validate_apk(apk_path)  # Fail before Gradle/adb or evidence mutation.
    budget = min(args.budget_seconds, config["budget_seconds"])
    config["budget_seconds"] = budget
    config_sha = hashlib.sha256(canonical_json(config)).hexdigest()
    run_id = f"reference-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:12]}"
    evidence = out / "evidence"
    reports = out / "reports"
    evidence.mkdir(parents=True, exist_ok=False)
    reports.mkdir(parents=True, exist_ok=False)
    (out / "config.json").write_bytes(canonical_json(config) + b"\n")
    (out / "apk-inventory.json").write_text(json.dumps(apk_info, indent=2) + "\n", encoding="utf-8")
    commands: list[dict[str, Any]] = []
    started = time.monotonic()
    properties: dict[str, str] = {}
    serial = args.serial
    target_apk = test_apk = apk_path
    summary: dict[str, Any] = {}
    status = "ENV_FAILURE"
    stop_reason = "HOST_FAILURE"
    adb = None
    remote_root = ""
    remote_apk = ""
    remote_report = ""
    try:
        adb = Adb(args.adb, serial, evidence, commands)
        if not serial:
            devices = parse_device_list(adb.run("devices", timeout=30).stdout)
            serial = devices[0] if devices else None
            if not serial:
                raise ExplorerError("No adb device is connected; use --serial.")
            adb.serial = serial
        adb.run("get-state", timeout=30)
        test_apk = build_test_apk(variant, evidence, commands)
        target_apk = apk_path
        properties = device_properties(adb, evidence)
        adb.run("install", "-r", "-t", str(apk_path), timeout=300)
        adb.run("install", "-r", "-t", str(test_apk), timeout=300)
        remote_root = f"/sdcard/Android/data/{config['target_package']}/files/reference-explorer"
        remote_apk = remote_root + f"/{run_id}.apk"
        adb.run("shell", "mkdir", "-p", remote_root, timeout=30)
        adb.run("push", str(apk_path), remote_apk, timeout=300)
        remote_report = remote_root + f"/{run_id}"
        adb.run("shell", "rm", "-rf", remote_report, timeout=30)
        adb.run("logcat", "-c", timeout=30)
        instrument_args = build_instrumentation_arguments(config, apk_info["apk_sha256"], run_id,
                                                          remote_apk, budget)
        target_crashed = False
        try:
            result = adb.run("shell", "am", "instrument", "-w", *instrument_args, timeout=budget + 45, check=False)
            target_crashed = "Process crashed" in result.stdout
            if target_crashed:
                status = "TARGET_PROCESS_CRASH"
                stop_reason = "INSTRUMENTATION_PROCESS_CRASHED"
            (evidence / "instrument.stdout.txt").write_text(result.stdout, encoding="utf-8")
            (evidence / "instrument.stderr.txt").write_text(result.stderr, encoding="utf-8")
        except ExplorerError as exc:
            (evidence / "instrument.stderr.txt").write_text(str(exc), encoding="utf-8")
            stop_reason = "INSTRUMENTATION_TIMEOUT"
        logcat = adb.run("logcat", "-d", "-v", "threadtime", "-t", "20000", timeout=120, check=False)
        (evidence / "logcat.txt").write_text(logcat.stdout, encoding="utf-8")
        # Pull failures remain evidence and turn the run into ENV_FAILURE.
        adb.run("pull", remote_report, str(reports), timeout=120)
        pulled = reports / run_id
        if not pulled.is_dir():
            raise ExplorerError("Pulled report has an unexpected directory layout.")
        for name in ("summary.json", "static_inventory.jsonl", "runtime_events.jsonl"):
            source = pulled / name
            if source.exists():
                source.replace(reports / name)
        pulled.rmdir()
        required_reports = ("summary.json", "static_inventory.jsonl", "runtime_events.jsonl")
        missing_reports = [name for name in required_reports if not (reports / name).is_file()]
        if missing_reports and not target_crashed:
            raise ExplorerError(f"Device report incomplete: {missing_reports}")
        summary_path = reports / "summary.json"
        if summary_path.exists():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            if not isinstance(summary, dict) or summary.get("target_apk_sha256") != apk_info["apk_sha256"]:
                raise ExplorerError("Device report identity/hash does not match input APK.")
        events = read_events(reports / "runtime_events.jsonl") if (reports / "runtime_events.jsonl").is_file() else []
        if target_crashed:
            status = "TARGET_PROCESS_CRASH"
            stop_reason = "INSTRUMENTATION_PROCESS_CRASHED"
        elif summary.get("complete") is True:
            status = "COMPLETED"
            stop_reason = str(summary.get("stop_reason") or "DEVICE_COMPLETED")
        elif summary:
            status = "TOOL_FAILED"
            stop_reason = str(summary.get("stop_reason") or "EXPLORER_FAILURE")
        else:
            status = "ENV_FAILURE"
            stop_reason = "INSTRUMENTATION_PROCESS_OR_REPORT_INCOMPLETE"
        elapsed = time.monotonic() - started
        run_data = convert_report(run_id, summary, events, apk_info, config, budget, elapsed,
                                  properties, serial, status, stop_reason, config_sha,
                                  target_apk, test_apk, evidence)
        run_data["raw_metadata"]["tool_source_sha256"] = sha256_file(Path(__file__))
        run_data["raw_metadata"]["tool_android_source_sha256"] = sha256_tree(REPO_ROOT / "explorer/src/main/java")
        run_data["raw_metadata"]["tool_source_tree_sha256"] = sha256_tree(REPO_ROOT / "tools")
        run_data["raw_metadata"]["git_commit"] = None
        run_data["raw_metadata"]["commit_status"] = "UNAVAILABLE_NO_GIT_COMMITS"
        (out / "run.json").write_text(json.dumps(run_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (evidence / "commands.json").write_text(json.dumps(commands, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return run_data
    except (ExplorerError, OSError, ValueError, json.JSONDecodeError) as exc:
        # Once a run directory exists, preserve a fail-closed raw bundle for host/device failures too.
        (evidence / "host-error.txt").write_text(str(exc) + "\n", encoding="utf-8")
        report_failed = False
        try:
            events = read_events(reports / "runtime_events.jsonl") if (reports / "runtime_events.jsonl").exists() else []
        except ExplorerError:
            events = []
            report_failed = True
        if (reports / "summary.json").exists():
            try:
                loaded = json.loads((reports / "summary.json").read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    summary = loaded
                else:
                    report_failed = True
            except json.JSONDecodeError:
                report_failed = True
        message = str(exc)
        if report_failed or status == "COMPLETED":
            failure_status = "TOOL_FAILED"
        elif status in {"TARGET_PROCESS_CRASH", "TOOL_FAILED"}:
            failure_status = status
        elif "Gradle build failed" in message or "Reference Explorer failed" in message or "Device report" in message:
            failure_status = "TOOL_FAILED"
        else:
            failure_status = "ENV_FAILURE"
        failure = convert_report(run_id, summary, events, apk_info, config, budget,
                                 time.monotonic() - started, properties, serial, failure_status,
                                 "HOST_OR_DEVICE_FAILURE", config_sha, target_apk, test_apk, evidence)
        failure["raw_metadata"]["tool_source_sha256"] = sha256_file(Path(__file__))
        failure["raw_metadata"]["tool_android_source_sha256"] = sha256_tree(REPO_ROOT / "explorer/src/main/java")
        failure["raw_metadata"]["tool_source_tree_sha256"] = sha256_tree(REPO_ROOT / "tools")
        failure["raw_metadata"]["git_commit"] = None
        failure["raw_metadata"]["commit_status"] = "UNAVAILABLE_NO_GIT_COMMITS"
        failure["raw_metadata"]["host_error"] = str(exc)
        (out / "run.json").write_text(json.dumps(failure, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        raise
    finally:
        (evidence / "commands.json").write_text(json.dumps(commands, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if properties:
            (out / "environment.json").write_text(json.dumps(properties, indent=2) + "\n", encoding="utf-8")
        if adb is not None and remote_root:
            try:
                adb.run("shell", "rm", "-rf", remote_report, remote_apk, timeout=60, check=False)
            except ExplorerError:
                pass


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="通用 APK 方法探索：构建项目内 explorer，执行 adb instrument，保存原始报告和 run.json。",
        epilog="示例: python tools/reference_explorer.py --apk target.apk --config tools/reference_explorer_config.example.json "
               "--out evidence/reference-run --budget-seconds 60 --serial DEVICE --target-variant benchmarkDebug。"
               "STATIC_ONLY 清单不代表运行时覆盖；异常仅是候选，由评分方离线匹配。",
    )
    result.add_argument("--apk", required=True, help="普通目标 APK（校验 ZIP、DEX 边界和 SHA-256）")
    result.add_argument("--config", required=True, help="通用 JSON 配置；拒绝真值、答案、缺陷和验证字段")
    result.add_argument("--out", required=True, help="新的输出目录；保存 reports/、evidence/ 和 run.json")
    result.add_argument("--budget-seconds", type=float, default=60.0, help="设备调用预算上限，默认 60")
    result.add_argument("--serial", help="adb 设备序列号；省略时选择首台可用设备")
    result.add_argument("--target-variant", default="benchmarkDebug", help="目标 flavor+Debug，默认 benchmarkDebug")
    result.add_argument("--adb", default="adb", help="adb 可执行文件，默认 adb")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        run_data = run(args)
    except (ExplorerError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Reference Explorer 失败关闭: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"run_json": str(Path(args.out).resolve() / "run.json"),
                      "run_status": run_data["run_status"], "findings": len(run_data["findings"])},
                     ensure_ascii=False))
    return 0 if run_data["run_status"] == "COMPLETED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
