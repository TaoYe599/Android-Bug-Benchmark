"""Ground-truth manifest validation for Android Bug Benchmark."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_CATEGORIES = {
    "null_init",
    "bounds_collection",
    "parse_serialization",
    "numeric_time",
    "type_contract",
    "recursion_termination",
    "state_sequence",
    "concurrency_async",
    "android_lifecycle",
    "component_ipc",
    "persistence_consistency",
    "resource_accumulation",
    "jni_native",
    "business_recovery",
}

VALID_TRIGGER_LEVELS = {"L1", "L2", "L3", "L4", "L5"}
VALID_SYMPTOM_TYPES = {"crash", "non_crash"}
VALID_ORIGINS = {
    "engineered",
    "real_historical_port",
    "real_historical_abstract",
}
VALID_STATUSES = {"CANDIDATE", "VERIFIED", "QUARANTINED", "RETIRED"}
VALID_SOURCE_LOCATOR_KINDS = {"issue", "commit", "dataset", "book"}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

REQUIRED_DEFECT_FIELDS = {
    "defect_id",
    "title",
    "category",
    "trigger_level",
    "symptom_type",
    "origin",
    "source_ref",
    "license",
    "affected_build",
    "fixed_build",
    "location",
    "contract",
    "preconditions",
    "trigger",
    "observation",
    "reproduction_ref",
    "negative_control_ref",
    "environment",
    "verification",
    "safety",
    "recovery",
    "status",
}


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": self.summary,
        }


def _non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and len(val.strip()) > 0


def manifest_base_dir(manifest_path: Path) -> Path:
    """Return the repository root used by paths stored in a manifest."""
    return manifest_path.parent.parent if manifest_path.parent.name == "ground-truth" else manifest_path.parent


def _resolve_inside(root: Path, relative_path: Any) -> Path:
    if not _non_empty_str(relative_path):
        raise ValueError("path must be a non-empty string")
    raw = Path(relative_path)
    if raw.is_absolute():
        raise ValueError("absolute paths are not allowed")
    resolved = (root / raw).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("path escapes repository boundary")
    return resolved


def _readable_file(path: Path) -> None:
    if not path.is_file():
        raise ValueError("not a regular file")
    with path.open("rb") as stream:
        stream.read(1)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_source(source: str, kotlin: bool = False) -> str:
    # Tokenize strings before comments: URI strings such as "content://..." contain //.
    triple = r'""".*?"""|' if kotlin else ""
    pattern = re.compile(
        triple + r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|/\*.*?\*/|//[^\n]*',
        re.S,
    )

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        newlines = "\n" * token.count("\n")
        if token.startswith(("//", "/*", '"""')):
            return newlines
        return '""' + newlines

    return pattern.sub(replace, source)


def _strip_java_literals_and_comments(source: str) -> str:
    return _clean_source(source)


def _test_method_index(root: Path, errors: list[str]) -> dict[tuple[str, str], bool]:
    index: dict[tuple[str, str], bool] = {}
    for source_set in (
        "test", "androidTest", "testBlind", "testBlindControl",
        "androidTestBlind", "androidTestBlindControl",
    ):
        source_root = root / "app" / "src" / source_set
        if not source_root.is_dir():
            continue
        for path in sorted(source_root.rglob("*")):
            if path.suffix not in {".java", ".kt"} or not path.is_file():
                continue
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                errors.append(f"Cannot read test source '{path}': {exc}")
                continue
            cleaned_source = _clean_source(source, kotlin=path.suffix == ".kt")
            package_match = re.search(r"^\s*package\s+([\w.]+)\s*;?", cleaned_source, re.M)
            package = package_match.group(1) if package_match else ""
            class_match = re.search(
                r"\b(?:class|object|interface)\s+([A-Za-z_$][\w$]*)", cleaned_source
            )
            if not class_match:
                continue
            class_name = class_match.group(1)
            fqcn = f"{package}.{class_name}" if package else class_name
            if path.suffix == ".java":
                method_pattern = re.compile(
                    r"^\s*(?:@[\w.$]+(?:\s*\([^)]*\))?\s*)*"
                    r"(?:(?:public|protected|private|static|final|synchronized|abstract|native|default|strictfp)\s+)*"
                    r"(?:<[^;{}()]+>\s+)?(?:[\w.$<>?\[\],]+\s+)?([A-Za-z_$][\w$]*)\s*\([^;{}]*\)\s*"
                    r"(?:throws\s+[^{;]+)?\{",
                    re.M,
                )
                methods = method_pattern.findall(_strip_java_literals_and_comments(source))
            else:
                method_pattern = re.compile(
                    r"^\s*(?:@[\w.$]+(?:\s*\([^)]*\))?\s*)*"
                    r"(?:(?:public|internal|protected|private|open|override|suspend|tailrec|operator|infix|inline|external|actual|expect|final|abstract)\s+)*"
                    r"fun\s+(?:<[^>]+>\s+)?(?:[A-Za-z_][\w<>?\[\].]*\.)?([A-Za-z_$][\w$]*)\s*\(",
                    re.M,
                )
                methods = method_pattern.findall(cleaned_source)
            for key in ((class_name, method) for method in methods):
                index[key] = True
            for key in ((fqcn, method) for method in methods):
                index[key] = True
    return index


def _validate_test_ref(ref: Any, label: str, index: dict[tuple[str, str], bool], errors: list[str]) -> None:
    if not _non_empty_str(ref) or ref.count("#") != 1:
        errors.append(f"{label} must use Class#method format.")
        return
    class_name, method = (part.strip() for part in ref.split("#", 1))
    if not class_name or not method or not index.get((class_name, method), False):
        errors.append(f"{label} does not refer to a declared test method: {ref}")


def validate_negative_controls_data(
    controls: Any,
    base_dir: Path,
    strict: bool = True,
) -> list[str]:
    """Validate the negative-control index used by strict scoring."""
    if not strict:
        return []
    errors: list[str] = []
    if not isinstance(controls, list):
        return ["Strict mode requires a negative_controls list."]
    test_index = _test_method_index(base_dir, errors)
    control_ids: set[str] = set()
    for idx, control in enumerate(controls):
        label = f"negative_controls[{idx}]"
        if not isinstance(control, dict):
            errors.append(f"{label}: entry must be an object.")
            continue
        control_id = control.get("control_id")
        if not _non_empty_str(control_id):
            errors.append(f"{label}: control_id must be non-empty.")
        elif control_id in control_ids:
            errors.append(f"{label}: duplicate negative-control ID '{control_id}'.")
        else:
            control_ids.add(control_id)
        _validate_test_ref(control.get("verification_ref"), f"{label}.verification_ref", test_index, errors)
        verification = control.get("verification")
        if verification is not None:
            if not isinstance(verification, dict) or verification.get("evidence_kind") != "RAW_ARCHIVE":
                errors.append(f"{label}.verification.evidence_kind must be RAW_ARCHIVE.")
                continue
            paths = verification.get("evidence_paths")
            hashes = verification.get("evidence_sha256")
            if not isinstance(paths, list) or not paths or not isinstance(hashes, dict) or set(paths) != set(hashes):
                errors.append(f"{label}.verification requires evidence_paths and matching SHA-256 map.")
                continue
            for evidence_path in paths:
                try:
                    resolved = _resolve_inside(base_dir, evidence_path)
                    _readable_file(resolved)
                    if _sha256_file(resolved) != hashes[evidence_path].lower():
                        errors.append(f"{label}.verification evidence SHA-256 mismatch: {evidence_path}")
                except (OSError, ValueError, AttributeError) as exc:
                    errors.append(f"{label}.verification evidence invalid: {evidence_path}: {exc}")
            try:
                index_path = _resolve_inside(base_dir, verification.get("archive_index"))
                _readable_file(index_path)
                if _sha256_file(index_path) != verification["archive_index_sha256"].lower():
                    errors.append(f"{label}.verification archive index SHA-256 mismatch.")
            except (OSError, ValueError, KeyError, AttributeError) as exc:
                errors.append(f"{label}.verification archive index invalid: {exc}")
    return errors


def validate_manifest_data(
    data: dict[str, Any],
    base_dir: Path | None = None,
    check_evidence_files: bool = False,
    strict: bool = False,
) -> ValidationResult:
    """Validate legacy manifests, or fail closed on all frozen-truth checks in strict mode."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ValidationResult(valid=False, errors=["Manifest root must be a JSON object."])

    for top_field in ("schema_version", "benchmark_version", "affected_build", "fixed_build", "defects"):
        if top_field not in data:
            errors.append(f"Missing required top-level field: {top_field}")

    top_affected = data.get("affected_build", {})
    top_fixed = data.get("fixed_build", {})
    if isinstance(top_affected, dict) and isinstance(top_fixed, dict):
        aff_hash = top_affected.get("apk_sha256", "")
        fix_hash = top_fixed.get("apk_sha256", "")
        if not _non_empty_str(aff_hash):
            errors.append("Top-level affected_build.apk_sha256 must be non-empty.")
        if not _non_empty_str(fix_hash):
            errors.append("Top-level fixed_build.apk_sha256 must be non-empty.")
        if aff_hash and fix_hash and aff_hash == fix_hash:
            errors.append("affected_build.apk_sha256 and fixed_build.apk_sha256 must differ.")
    else:
        errors.append("Top-level affected_build and fixed_build must be objects.")

    defects = data.get("defects")
    if not isinstance(defects, list) or len(defects) == 0:
        errors.append("defects must be a non-empty list.")
        return ValidationResult(valid=False, errors=errors, warnings=warnings)

    root = base_dir.resolve() if base_dir is not None else Path(__file__).resolve().parents[1]
    test_index = _test_method_index(root, errors) if strict else {}
    if strict:
        errors.extend(validate_negative_controls_data(data.get("negative_controls"), root, strict=True))

    seen_ids: set[str] = set()
    defect_control_refs: dict[str, str] = {}
    category_counts: dict[str, int] = {}
    level_counts: dict[str, int] = {}
    symptom_counts: dict[str, int] = {}
    origin_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}

    for idx, item in enumerate(defects):
        prefix = f"defects[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: entry must be an object.")
            continue

        missing = sorted(REQUIRED_DEFECT_FIELDS - set(item.keys()))
        if missing:
            errors.append(f"{prefix}: missing required fields: {', '.join(missing)}")

        defect_id = item.get("defect_id")
        if not _non_empty_str(defect_id):
            errors.append(f"{prefix}: defect_id must be a non-empty string.")
        else:
            prefix = f"{defect_id}"
            if defect_id in seen_ids:
                errors.append(f"{prefix}: duplicate defect_id.")
            seen_ids.add(defect_id)

        category = item.get("category")
        if category not in VALID_CATEGORIES:
            errors.append(f"{prefix}: invalid category '{category}'.")
        else:
            category_counts[category] = category_counts.get(category, 0) + 1

        level = item.get("trigger_level")
        if level not in VALID_TRIGGER_LEVELS:
            errors.append(f"{prefix}: invalid trigger_level '{level}'.")
        else:
            level_counts[level] = level_counts.get(level, 0) + 1

        symptom = item.get("symptom_type")
        if symptom not in VALID_SYMPTOM_TYPES:
            errors.append(f"{prefix}: invalid symptom_type '{symptom}'.")
        else:
            symptom_counts[symptom] = symptom_counts.get(symptom, 0) + 1

        origin = item.get("origin")
        if origin not in VALID_ORIGINS:
            errors.append(f"{prefix}: invalid origin '{origin}'.")
        else:
            origin_counts[origin] = origin_counts.get(origin, 0) + 1
            if origin.startswith("real_historical"):
                if not _non_empty_str(item.get("source_ref")):
                    errors.append(f"{prefix}: real historical defect requires non-empty source_ref.")
                if strict:
                    locator = item.get("source_locator")
                    if not isinstance(locator, dict) or locator.get("kind") not in VALID_SOURCE_LOCATOR_KINDS:
                        errors.append(
                            f"{prefix}: real historical defect requires source_locator.kind in "
                            f"{', '.join(sorted(VALID_SOURCE_LOCATOR_KINDS))}."
                        )
                    if not isinstance(locator, dict) or not _non_empty_str(locator.get("locator")):
                        errors.append(f"{prefix}: source_locator.locator must be non-empty.")

        if not _non_empty_str(item.get("license")):
            errors.append(f"{prefix}: license must be non-empty.")

        status = item.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"{prefix}: invalid status '{status}'.")
        else:
            status_counts[status] = status_counts.get(status, 0) + 1

        d_aff = item.get("affected_build")
        d_fix = item.get("fixed_build")
        if isinstance(d_aff, dict) and isinstance(top_affected, dict):
            if d_aff.get("version") != top_affected.get("version") or d_aff.get("apk_sha256") != top_affected.get("apk_sha256"):
                errors.append(f"{prefix}: affected_build does not match manifest top-level affected_build.")
        else:
            errors.append(f"{prefix}: affected_build must be an object.")

        if isinstance(d_fix, dict) and isinstance(top_fixed, dict):
            if d_fix.get("version") != top_fixed.get("version") or d_fix.get("apk_sha256") != top_fixed.get("apk_sha256"):
                errors.append(f"{prefix}: fixed_build does not match manifest top-level fixed_build.")
        else:
            errors.append(f"{prefix}: fixed_build must be an object.")

        loc = item.get("location")
        if not isinstance(loc, dict) or not _non_empty_str(loc.get("class")) or not _non_empty_str(loc.get("method")):
            errors.append(f"{prefix}: location must include non-empty 'class' and 'method'.")
        if strict and isinstance(loc, dict):
            for field_name in ("source_file", "control_source_file"):
                if field_name == "control_source_file" and not loc.get(field_name):
                    continue
                try:
                    source_path = _resolve_inside(root, loc.get(field_name))
                    _readable_file(source_path)
                except (OSError, ValueError) as exc:
                    errors.append(f"{prefix}: location.{field_name} invalid: {exc} ({loc.get(field_name)!r})")
            if loc.get("patch_file"):
                try:
                    patch_path = _resolve_inside(root, loc.get("patch_file"))
                    _readable_file(patch_path)
                except (OSError, ValueError) as exc:
                    errors.append(f"{prefix}: location.patch_file invalid: {exc} ({loc.get('patch_file')!r})")
            elif not loc.get("control_source_file"):
                errors.append(f"{prefix}: location requires patch_file or control_source_file.")

        if not _non_empty_str(item.get("contract")):
            errors.append(f"{prefix}: contract must be non-empty.")
        pre = item.get("preconditions")
        if not isinstance(pre, list) or len(pre) == 0 or not all(_non_empty_str(p) for p in pre):
            errors.append(f"{prefix}: preconditions must be a non-empty list of strings.")

        trig = item.get("trigger")
        if not isinstance(trig, dict) or not _non_empty_str(trig.get("summary")):
            errors.append(f"{prefix}: trigger must be an object with non-empty 'summary'.")
        obs = item.get("observation")
        if not isinstance(obs, dict) or not _non_empty_str(obs.get("expected_error_behavior")):
            errors.append(f"{prefix}: observation must include non-empty 'expected_error_behavior'.")
        if isinstance(obs, dict) and not isinstance(obs.get("match_rules"), dict):
            errors.append(f"{prefix}: observation must include 'match_rules' object.")

        if strict:
            _validate_test_ref(item.get("reproduction_ref"), f"{prefix}.reproduction_ref", test_index, errors)
            _validate_test_ref(item.get("negative_control_ref"), f"{prefix}.negative_control_ref", test_index, errors)
            controls = data.get("negative_controls")
            control_refs = {
                control.get("verification_ref")
                for control in controls
                if isinstance(control, dict) and _non_empty_str(control.get("verification_ref"))
            } if isinstance(controls, list) else set()
            if item.get("negative_control_ref") not in control_refs:
                errors.append(f"{prefix}: negative_control_ref does not match a declared negative control.")
            if _non_empty_str(defect_id) and _non_empty_str(item.get("negative_control_ref")):
                defect_control_refs[defect_id] = item["negative_control_ref"]
        else:
            if not _non_empty_str(item.get("reproduction_ref")):
                errors.append(f"{prefix}: reproduction_ref must be non-empty.")
            if not _non_empty_str(item.get("negative_control_ref")):
                errors.append(f"{prefix}: negative_control_ref must be non-empty.")

        ver = item.get("verification")
        if not isinstance(ver, dict):
            errors.append(f"{prefix}: verification must be an object.")
        else:
            attempts = ver.get("attempts")
            successes = ver.get("successes")
            fix_runs = ver.get("control_clean_runs", 0)
            evidence_paths = ver.get("evidence_paths")
            verified_date = ver.get("verified_date")

            if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
                errors.append(f"{prefix}: verification.attempts must be a non-negative integer.")
            if not isinstance(successes, int) or isinstance(successes, bool) or successes < 0:
                errors.append(f"{prefix}: verification.successes must be a non-negative integer.")
            if isinstance(attempts, int) and isinstance(successes, int) and successes > attempts:
                errors.append(f"{prefix}: verification.successes cannot exceed attempts.")

            if status == "VERIFIED":
                min_attempts = 10 if level in {"L4", "L5"} else 3
                if not isinstance(attempts, int) or attempts < min_attempts:
                    errors.append(f"{prefix}: VERIFIED {level} defect requires >= {min_attempts} attempts.")
                if not isinstance(successes, int) or successes < 3:
                    errors.append(f"{prefix}: VERIFIED defect requires >= 3 successful reproductions.")
                if not isinstance(fix_runs, int) or isinstance(fix_runs, bool) or fix_runs < 3:
                    errors.append(f"{prefix}: VERIFIED defect requires >= 3 clean control runs.")
                if not _non_empty_str(verified_date):
                    errors.append(f"{prefix}: VERIFIED defect requires verified_date.")
                if not isinstance(evidence_paths, list) or len(evidence_paths) == 0:
                    errors.append(f"{prefix}: VERIFIED defect requires at least one evidence_path.")

            if strict:
                if ver.get("evidence_kind") != "RAW_ARCHIVE":
                    errors.append(f"{prefix}: verification.evidence_kind must be RAW_ARCHIVE.")
                if not isinstance(evidence_paths, list) or not all(_non_empty_str(p) for p in evidence_paths):
                    errors.append(f"{prefix}: verification.evidence_paths must contain non-empty path strings.")
                    evidence_paths = []
                if len(set(evidence_paths)) != len(evidence_paths):
                    errors.append(f"{prefix}: verification.evidence_paths contains duplicates.")
                hashes = ver.get("evidence_sha256")
                if not isinstance(hashes, dict) or set(hashes) != set(evidence_paths):
                    errors.append(f"{prefix}: verification.evidence_sha256 must map every evidence_path to SHA-256.")
                    hashes = {}
                archive_index = ver.get("archive_index")
                archive_hash = ver.get("archive_index_sha256")
                try:
                    index_path = _resolve_inside(root, archive_index)
                    _readable_file(index_path)
                    if not isinstance(archive_hash, str) or not SHA256_RE.fullmatch(archive_hash):
                        errors.append(f"{prefix}: invalid archive_index_sha256.")
                    elif _sha256_file(index_path) != archive_hash.lower():
                        errors.append(f"{prefix}: archive index SHA-256 mismatch: {archive_index}")
                except (OSError, ValueError) as exc:
                    errors.append(f"{prefix}: archive_index invalid: {exc}")
                for ep in evidence_paths:
                    expected_hash = hashes.get(ep)
                    if not isinstance(expected_hash, str) or not SHA256_RE.fullmatch(expected_hash):
                        errors.append(f"{prefix}: invalid evidence_sha256 for {ep}.")
                        continue
                    try:
                        evidence_path = _resolve_inside(root, ep)
                        _readable_file(evidence_path)
                        actual_hash = _sha256_file(evidence_path)
                        if actual_hash != expected_hash.lower():
                            errors.append(f"{prefix}: evidence SHA-256 mismatch: {ep}.")
                    except (OSError, ValueError) as exc:
                        errors.append(f"{prefix}: evidence file invalid: {ep}: {exc}")
            elif check_evidence_files and base_dir is not None and isinstance(evidence_paths, list):
                for ep in evidence_paths:
                    resolved = (base_dir / ep).resolve() if not Path(ep).is_absolute() else Path(ep)
                    if not resolved.exists():
                        errors.append(f"{prefix}: evidence file missing: {ep}")

    if strict:
        controls = data.get("negative_controls")
        control_by_id = {
            control.get("control_id"): control
            for control in controls
            if isinstance(control, dict) and _non_empty_str(control.get("control_id"))
        } if isinstance(controls, list) else {}
        coverage = data.get("negative_control_coverage")
        if not isinstance(coverage, dict) or set(coverage) != set(control_by_id):
            errors.append("negative_control_coverage must contain exactly every declared negative-control ID.")
            coverage = {}
        covered_defects: set[str] = set()
        for control_id, entry in coverage.items():
            control = control_by_id.get(control_id)
            if control is None:
                errors.append(f"negative_control_coverage references unknown control '{control_id}'.")
                continue
            defect_ids = entry.get("defect_ids") if isinstance(entry, dict) else None
            if not isinstance(defect_ids, list) or not all(_non_empty_str(value) for value in defect_ids):
                errors.append(f"negative_control_coverage.{control_id}.defect_ids must be a list of non-empty strings.")
                continue
            if len(set(defect_ids)) != len(defect_ids):
                errors.append(f"negative_control_coverage.{control_id}.defect_ids contains duplicates.")
            if isinstance(entry, dict) and entry.get("standalone") is not (not defect_ids):
                errors.append(f"negative_control_coverage.{control_id}.standalone does not match defect_ids.")
            for defect_id in defect_ids:
                if defect_id in covered_defects:
                    errors.append(f"negative_control_coverage binds defect '{defect_id}' more than once.")
                covered_defects.add(defect_id)
                if defect_control_refs.get(defect_id) != control.get("verification_ref"):
                    errors.append(
                        f"negative_control_coverage binding mismatch: {defect_id} -> {control_id}."
                    )
        if covered_defects != set(defect_control_refs):
            errors.append("negative_control_coverage must bind every defect exactly once.")

    summary = {
        "benchmark_version": data.get("benchmark_version"),
        "total_defects": len(defects),
        "verified_defects": status_counts.get("VERIFIED", 0),
        "category_counts": dict(sorted(category_counts.items())),
        "trigger_level_counts": dict(sorted(level_counts.items())),
        "symptom_counts": dict(sorted(symptom_counts.items())),
        "origin_counts": dict(sorted(origin_counts.items())),
        "status_counts": dict(sorted(status_counts.items())),
        "strict": strict,
    }
    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        summary=summary,
    )


def validate_manifest_file(
    manifest_path: Path,
    check_evidence_files: bool = False,
    strict: bool = False,
) -> ValidationResult:
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return ValidationResult(valid=False, errors=[f"Failed to read manifest '{manifest_path}': {exc}"])
    return validate_manifest_data(
        raw,
        base_dir=manifest_base_dir(manifest_path),
        check_evidence_files=check_evidence_files,
        strict=strict,
    )
