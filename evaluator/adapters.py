"""Adapters for ingesting raw SUT reports without changing SUT formats."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STRICT_RUN_MODES = {"formal", "blind", "diagnostic"}
VALID_RUN_MODES = STRICT_RUN_MODES | {"quick", "smoke", "quick_compare", "formal_compare"}
VALID_RUN_STATUSES = {"COMPLETED", "SUT_CRASHED_ON_TARGET_DEFECT", "TOOL_FAILED", "TARGET_PROCESS_CRASH", "ENV_FAILURE"}
RUN_MODE_ALIASES = {
    "formal_compare": "formal",
    "quick_compare": "quick",
}


@dataclass
class NormalizedFinding:
    finding_id: str
    discovered_at_sec: float
    target_class: str
    target_method: str
    symptom_kind: str
    exception_type: str
    message: str
    behavior_signature: str
    evidence_paths: list[str] = field(default_factory=list)
    reproduction_steps: list[str] = field(default_factory=list)
    has_sufficient_evidence: bool = False
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class NormalizedRun:
    run_id: str
    tool_name: str
    tool_version: str
    benchmark_version: str
    apk_sha256: str
    budget_seconds: float
    elapsed_seconds: float
    run_mode: str  # formal | diagnostic | smoke | quick | blind
    run_status: str  # COMPLETED | SUT_CRASHED_ON_TARGET_DEFECT | ENV_FAILURE
    stop_reason: str
    device_profile: dict[str, Any]
    applicable_defect_ids: list[str] | None
    findings: list[NormalizedFinding]
    diagnostic_events: list[dict[str, Any]] | None
    diagnostic_complete: bool
    raw_metadata: dict[str, Any]
    protocol_version: str = ""
    seed_group: str = ""
    initial_state_hash: str = ""
    run_order_rule: str = ""
    config_hash: str = ""


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _resolve_evidence(base_dir: Path, raw_path: Any) -> Path:
    if not _non_empty_str(raw_path):
        raise ValueError("evidence path must be a non-empty string")
    path = Path(raw_path)
    if path.is_absolute():
        raise ValueError("absolute evidence paths are not allowed")
    resolved = (base_dir / path).resolve()
    if not resolved.is_relative_to(base_dir.resolve()):
        raise ValueError("evidence path escapes run bundle boundary")
    if not resolved.is_file():
        raise ValueError("evidence file is missing or is not a regular file")
    if resolved.stat().st_size == 0:
        raise ValueError("evidence file is empty")
    with resolved.open("rb") as stream:
        stream.read(1)
    return resolved


def _has_standalone_evidence(entry: dict[str, Any], base_dir: Path | None) -> tuple[bool, list[str]]:
    missing_files: list[str] = []
    ev_paths = entry.get("evidence_paths") or []
    if not isinstance(ev_paths, list):
        ev_paths = []
    for p in ev_paths:
        if base_dir is not None:
            resolved = (base_dir / p).resolve() if not Path(p).is_absolute() else Path(p)
            if not resolved.exists():
                missing_files.append(str(p))

    steps = entry.get("reproduction_steps") or []
    has_steps = isinstance(steps, list) and len(steps) > 0
    has_inline_trace = bool(entry.get("stack_trace") or entry.get("observed_output") or entry.get("log_excerpt"))
    has_ev_file = len(ev_paths) > 0 and len(missing_files) == 0

    explicit = entry.get("standalone_evidence_complete")
    if isinstance(explicit, bool):
        sufficient = explicit and len(missing_files) == 0
    else:
        sufficient = (has_ev_file or has_inline_trace) and (has_steps or bool(entry.get("target_method")))
    return sufficient, missing_files


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _required_text(raw: dict[str, Any], key: str, label: str, errors: list[str]) -> str:
    value = raw.get(key)
    if not _non_empty_str(value):
        errors.append(f"{label}.{key} is required and must be a non-empty string.")
        return ""
    return value


def load_run_bundle(
    run_path: Path,
    verify_evidence_files: bool = True,
    strict: bool | None = None,
) -> tuple[NormalizedRun, list[str]]:
    """Load a SUT run; strict=None enables strict checks for formal/blind/diagnostic modes."""
    try:
        raw = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Run bundle is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Run bundle root must be a JSON object.")

    raw_mode = raw.get("run_mode")
    auto_mode = RUN_MODE_ALIASES.get(raw_mode, raw_mode)
    is_strict = strict if strict is not None else auto_mode in STRICT_RUN_MODES
    # The legacy skip flag never weakens strict finding-evidence validation.
    check_finding_evidence = is_strict or verify_evidence_files
    base_dir = run_path.parent
    errors: list[str] = []

    if is_strict:
        for key in (
            "run_id",
            "tool_name",
            "tool_version",
            "benchmark_version",
            "apk_sha256",
            "run_mode",
            "run_status",
            "stop_reason",
            "protocol_version",
            "seed_group",
            "initial_state_hash",
            "run_order_rule",
            "config_hash",
        ):
            _required_text(raw, key, "run", errors)
        for key in ("budget_seconds", "elapsed_seconds"):
            if not _finite_number(raw.get(key)) or raw[key] < 0:
                errors.append(f"run.{key} is required and must be a finite non-negative number.")
        if _finite_number(raw.get("budget_seconds")) and raw["budget_seconds"] <= 0:
            errors.append("run.budget_seconds must be greater than zero.")
        if (
            _finite_number(raw.get("budget_seconds"))
            and _finite_number(raw.get("elapsed_seconds"))
            and raw["elapsed_seconds"] > raw["budget_seconds"]
        ):
            errors.append("run.elapsed_seconds cannot exceed run.budget_seconds.")
        if raw.get("run_status") not in VALID_RUN_STATUSES:
            errors.append(f"run.run_status must be one of {', '.join(sorted(VALID_RUN_STATUSES))}.")
        if raw.get("run_mode") not in VALID_RUN_MODES:
            errors.append(f"run.run_mode must be one of {', '.join(sorted(VALID_RUN_MODES))}.")
        if not isinstance(raw.get("diagnostic_complete"), bool):
            errors.append("run.diagnostic_complete is required and must be a boolean in strict mode.")
        if not isinstance(raw.get("device_profile"), dict):
            errors.append("run.device_profile is required and must be an object.")
        else:
            profile = raw["device_profile"]
            for key in ("model", "abi"):
                _required_text(profile, key, "run.device_profile", errors)
            if not isinstance(profile.get("api_level"), int) or isinstance(profile.get("api_level"), bool):
                errors.append("run.device_profile.api_level is required and must be an integer.")
            if not (_non_empty_str(profile.get("fingerprint")) or _non_empty_str(profile.get("build_fingerprint"))):
                errors.append("run.device_profile.fingerprint (or build_fingerprint) is required.")
        if "applicable_defect_ids" in raw:
            applicable = raw["applicable_defect_ids"]
            if not isinstance(applicable, list) or not all(_non_empty_str(x) for x in applicable):
                errors.append("run.applicable_defect_ids must be a list of non-empty strings when present.")
            elif len(set(applicable)) != len(applicable):
                errors.append("run.applicable_defect_ids contains duplicates.")

    findings_raw = raw.get("findings")
    if findings_raw is None:
        findings_raw = raw.get("reports", [])
    if not isinstance(findings_raw, list):
        raise ValueError("Run bundle 'findings'/'reports' must be a list.")
    if is_strict and "findings" not in raw:
        errors.append("run.findings is required in strict mode (the legacy 'reports' alias is not accepted).")

    normalized_findings: list[NormalizedFinding] = []
    finding_ids: set[str] = set()
    for idx, entry in enumerate(findings_raw):
        label = f"finding[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} is not an object")
            continue
        evidence_paths = entry.get("evidence_paths", [])
        steps = entry.get("reproduction_steps", [])
        if is_strict:
            finding_id = _required_text(entry, "finding_id", label, errors)
            if finding_id and finding_id in finding_ids:
                errors.append(f"{label}: duplicate finding_id '{finding_id}'.")
            if finding_id:
                finding_ids.add(finding_id)
            for key in ("discovered_at_sec", "target_class", "target_method", "symptom_kind", "behavior_signature"):
                if key == "discovered_at_sec":
                    value = entry.get(key, entry.get("timestamp_sec"))
                    if not _finite_number(value) or value < 0:
                        errors.append(f"{label}.discovered_at_sec (or timestamp_sec) is required and must be non-negative.")
                else:
                    aliases = {
                        "target_class": "class",
                        "target_method": "method",
                        "symptom_kind": "symptom",
                    }
                    value = entry.get(key, entry.get(aliases.get(key, key)))
                    if not _non_empty_str(value):
                        errors.append(f"{label}.{key} is required and must be a non-empty string.")
            if not isinstance(evidence_paths, list) or not all(_non_empty_str(p) for p in evidence_paths):
                errors.append(f"{label}.evidence_paths is required and must be a list of path strings.")
                evidence_paths = []
            if not isinstance(steps, list) or not all(_non_empty_str(p) for p in steps):
                errors.append(f"{label}.reproduction_steps is required and must be a list of strings.")
                steps = []
            if not evidence_paths and not any(entry.get(key) for key in ("stack_trace", "observed_output", "log_excerpt")):
                errors.append(f"{label}.evidence_paths or inline observation evidence is required.")
            if "standalone_evidence_complete" in entry and not isinstance(entry["standalone_evidence_complete"], bool):
                errors.append(f"{label}.standalone_evidence_complete must be a boolean when present.")
            if check_finding_evidence:
                for evidence_path in evidence_paths:
                    try:
                        _resolve_evidence(base_dir, evidence_path)
                    except (OSError, ValueError) as exc:
                        errors.append(f"{label}: evidence file invalid '{evidence_path}': {exc}")

        sufficient, missing = _has_standalone_evidence(entry, base_dir if check_finding_evidence else None)
        if check_finding_evidence and missing:
            errors.append(f"Missing evidence file(s) for finding '{entry.get('finding_id', idx)}': {', '.join(missing)}")

        try:
            discovered_at = float(entry.get("discovered_at_sec", entry.get("timestamp_sec", 0.0)))
        except (TypeError, ValueError):
            discovered_at = 0.0
            if is_strict:
                errors.append(f"{label}.discovered_at_sec must be numeric.")
        normalized_findings.append(
            NormalizedFinding(
                finding_id=str(entry.get("finding_id") or f"finding-{idx + 1}"),
                discovered_at_sec=discovered_at,
                target_class=str(entry.get("target_class") or entry.get("class") or ""),
                target_method=str(entry.get("target_method") or entry.get("method") or ""),
                symptom_kind=str(entry.get("symptom_kind") or entry.get("symptom") or ""),
                exception_type=str(entry.get("exception_type") or ""),
                message=str(entry.get("message") or entry.get("summary") or ""),
                behavior_signature=str(entry.get("behavior_signature") or ""),
                evidence_paths=[str(x) for x in evidence_paths],
                reproduction_steps=[str(x) for x in steps],
                has_sufficient_evidence=sufficient,
                raw=entry,
            )
        )

    diag_events = raw.get("diagnostic_events")
    if isinstance(raw.get("diagnostic_log_path"), str) and raw["diagnostic_log_path"]:
        try:
            diag_file = _resolve_evidence(base_dir, raw["diagnostic_log_path"]) if is_strict else (base_dir / raw["diagnostic_log_path"]).resolve()
            if not diag_file.exists():
                errors.append(f"Diagnostic log file missing: {raw['diagnostic_log_path']}")
            else:
                diag_events = []
                for line_no, line in enumerate(diag_file.read_text(encoding="utf-8").splitlines(), 1):
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError as exc:
                        errors.append(f"Diagnostic log line {line_no} is invalid JSON: {exc}")
                        continue
                    if is_strict and (
                        not isinstance(event, dict)
                        or not _non_empty_str(event.get("event_type"))
                        or (
                            str(event.get("event_type", "")).upper() not in {"SESSION_START", "SESSION_END", "IO_ERROR"}
                            and not _non_empty_str(event.get("defect_id"))
                        )
                    ):
                        errors.append(f"Diagnostic log line {line_no} requires event_type and a defect_id for R/T/UNKNOWN events.")
                    diag_events.append(event)
        except (OSError, ValueError, UnicodeError) as exc:
            errors.append(f"Diagnostic log invalid '{raw['diagnostic_log_path']}': {exc}")
            diag_events = None

    if is_strict and isinstance(diag_events, list):
        for idx, event in enumerate(diag_events):
            if (
                not isinstance(event, dict)
                or not _non_empty_str(event.get("event_type"))
                or (
                    str(event.get("event_type", "")).upper() not in {"SESSION_START", "SESSION_END", "IO_ERROR"}
                    and not _non_empty_str(event.get("defect_id"))
                )
            ):
                errors.append(f"diagnostic_events[{idx}] requires event_type and a defect_id for R/T/UNKNOWN events.")

    mode = str(raw.get("run_mode") or "formal")
    mode = RUN_MODE_ALIASES.get(mode, mode)
    if is_strict and mode == "diagnostic" and raw.get("diagnostic_complete") is True:
        if not isinstance(diag_events, list):
            errors.append("Diagnostic mode with diagnostic_complete=true requires diagnostic_events or a diagnostic log.")

    profile = raw.get("device_profile") if isinstance(raw.get("device_profile"), dict) else {}
    if is_strict and _non_empty_str(profile.get("build_fingerprint")) and not profile.get("fingerprint"):
        profile = {**profile, "fingerprint": profile["build_fingerprint"]}

    run = NormalizedRun(
        run_id=str(raw.get("run_id") or run_path.stem),
        tool_name=str(raw.get("tool_name") or "unknown-tool"),
        tool_version=str(raw.get("tool_version") or "unknown"),
        benchmark_version=str(raw.get("benchmark_version") or ""),
        apk_sha256=str(raw.get("apk_sha256") or ""),
        budget_seconds=float(raw.get("budget_seconds", 0.0)),
        elapsed_seconds=float(raw.get("elapsed_seconds", 0.0)),
        run_mode=mode,
        run_status=str(raw.get("run_status") or "COMPLETED"),
        stop_reason=str(raw.get("stop_reason") or "BUDGET_REACHED"),
        device_profile=profile,
        applicable_defect_ids=raw.get("applicable_defect_ids"),
        findings=normalized_findings,
        diagnostic_events=diag_events if isinstance(diag_events, list) else None,
        diagnostic_complete=bool(raw.get("diagnostic_complete", True)),
        raw_metadata=raw,
        protocol_version=str(raw.get("protocol_version") or ""),
        seed_group=str(raw.get("seed_group") or ""),
        initial_state_hash=str(raw.get("initial_state_hash") or ""),
        run_order_rule=str(raw.get("run_order_rule") or ""),
        config_hash=str(raw.get("config_hash") or ""),
    )
    return run, errors
