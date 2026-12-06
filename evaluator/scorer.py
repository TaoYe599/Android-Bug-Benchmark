"""Single-run and cross-run scoring engine for Android Bug Benchmark."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluator.adapters import STRICT_RUN_MODES, NormalizedFinding, NormalizedRun, load_run_bundle
from evaluator.comparator import load_experiment_protocol, protocol_metadata, run_protocol_mismatches
from evaluator.schema import manifest_base_dir, validate_manifest_data, validate_negative_controls_data


def _safe_rate(numerator: int, denominator: int) -> float | str:
    if denominator == 0:
        return "N/A"
    return round((numerator / denominator) * 100.0, 2)


def _match_finding_to_defect(
    finding: NormalizedFinding,
    defects: list[dict[str, Any]],
    negative_controls: list[dict[str, Any]],
    reviews: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Deterministically attribute a finding using review overrides or strict structural/behavioral rules.

    Never matches solely by bare exception type or loose substring similarity.
    """
    if finding.finding_id in reviews:
        rev = reviews[finding.finding_id]
        return {
            "verdict": rev["verdict"],  # KNOWN_DEFECT | NEW_DEFECT | FALSE_POSITIVE | UNRESOLVED
            "defect_id": rev.get("defect_id"),
            "group_id": rev.get("group_id") or rev.get("defect_id") or finding.finding_id,
            "evidence_sufficient": bool(rev.get("evidence_sufficient", finding.has_sufficient_evidence)),
            "match_method": "INDEPENDENT_REVIEW",
            "reason": rev.get("reason", "Confirmed by independent reviewer."),
        }

    # Check negative controls first: exact class+method+normal_rejection_signature match
    for neg in negative_controls:
        n_cls = neg.get("class", "")
        n_mth = neg.get("method", "")
        n_sig = neg.get("behavior_signature", "")
        n_exc = neg.get("expected_exception", "")
        if finding.target_class == n_cls and finding.target_method == n_mth:
            if (n_sig and finding.behavior_signature == n_sig) or (
                n_exc and finding.exception_type == n_exc and finding.behavior_signature == n_sig
            ):
                return {
                    "verdict": "FALSE_POSITIVE",
                    "defect_id": None,
                    "group_id": f"FP:{neg.get('control_id', finding.finding_id)}",
                    "evidence_sufficient": finding.has_sufficient_evidence,
                    "match_method": "NEGATIVE_CONTROL_RULE",
                    "reason": f"Matches documented normal contract/rejection {neg.get('control_id')}.",
                }

    # Match against known defects requiring BOTH location (class + method) AND behavior/exception rule
    candidates: list[dict[str, Any]] = []
    for d in defects:
        loc = d.get("location", {})
        rules = d.get("observation", {}).get("match_rules", {})
        if not finding.target_class or not finding.target_method:
            continue
        if finding.target_class != loc.get("class") or finding.target_method != loc.get("method"):
            continue

        req_sig = rules.get("behavior_signature", "")
        req_exc = rules.get("exception_type", "")
        finding_exc = finding.exception_type.rsplit(".", 1)[-1]
        req_exc_simple = req_exc.rsplit(".", 1)[-1]

        sig_match = bool(req_sig) and (finding.behavior_signature == req_sig)
        exc_match = bool(req_exc_simple) and (finding_exc == req_exc_simple)

        # Require behavior_signature match OR (exact exception_type match when method has single crash rule and signature omitted/matching)
        if sig_match or (exc_match and (not req_sig or finding.behavior_signature in {"", req_sig})):
            candidates.append(d)

    if len(candidates) == 1:
        matched = candidates[0]
        return {
            "verdict": "KNOWN_DEFECT",
            "defect_id": matched["defect_id"],
            "group_id": matched["defect_id"],
            "evidence_sufficient": finding.has_sufficient_evidence,
            "match_method": "STRUCTURAL_BEHAVIOR_RULE",
            "reason": f"Matched class+method+behavior rule for {matched['defect_id']}.",
        }

    if len(candidates) > 1:
        return {
            "verdict": "UNRESOLVED",
            "defect_id": None,
            "group_id": f"UNRES:{finding.finding_id}",
            "evidence_sufficient": finding.has_sufficient_evidence,
            "match_method": "AMBIGUOUS_MULTI_CANDIDATE",
            "reason": f"Multiple defect candidates matched ({[c['defect_id'] for c in candidates]}); requires independent review.",
        }

    generic_prefix = finding.exception_type + "|"
    generic_descriptor = finding.behavior_signature[len(generic_prefix):] if finding.behavior_signature.startswith(generic_prefix) else ""
    generic_signature = bool(generic_descriptor) and generic_descriptor.startswith(finding.target_method + ":(")
    if not candidates and finding.exception_type and generic_signature:
        structural = [
            defect for defect in defects
            if defect.get("location", {}).get("class") == finding.target_class
            and defect.get("location", {}).get("method") == finding.target_method
            and defect.get("observation", {}).get("match_rules", {}).get("exception_type", "").rsplit(".", 1)[-1]
            == finding.exception_type.rsplit(".", 1)[-1]
        ]
        if len(structural) == 1:
            matched = structural[0]
            return {
                "verdict": "KNOWN_DEFECT",
                "defect_id": matched["defect_id"],
                "group_id": matched["defect_id"],
                "evidence_sufficient": finding.has_sufficient_evidence,
                "match_method": "STRUCTURAL_EXCEPTION_RULE",
                "reason": f"Matched exact class, method and exception for {matched['defect_id']}.",
            }

    return {
        "verdict": "UNRESOLVED",
        "defect_id": None,
        "group_id": f"UNRES:{finding.finding_id}",
        "evidence_sufficient": finding.has_sufficient_evidence,
        "match_method": "UNMATCHED",
        "reason": "Insufficient structural/behavioral match; held as unresolved pending independent review.",
    }


def _diagnostic_session_complete(events: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    active = False
    started = False
    ended = False
    io_error = False
    unknown = False
    errors: list[str] = []
    for event in events:
        kind = str(event.get("event_type", "")).upper()
        if kind == "SESSION_START":
            if active:
                errors.append("SESSION_START_CONFLICT")
            active = True
            started = True
        elif kind == "SESSION_END":
            if not active:
                errors.append("SESSION_END_WITHOUT_START")
            active = False
            ended = True
        elif kind == "IO_ERROR":
            io_error = True
        elif kind == "UNKNOWN":
            unknown = True
        elif kind in {"REACHED", "TRIGGERED"} and started and not active:
            errors.append("EVENT_OUTSIDE_SESSION")
    if started and not ended:
        errors.append("INCOMPLETE_NO_SESSION_END")
    return not errors and not io_error and not unknown, errors


def _compute_diagnostic_funnel(
    run: NormalizedRun,
    applicable_ids: set[str],
    detected_ids: set[str],
    observable_ids: set[str] | None = None,
) -> dict[str, Any] | None:
    if run.run_mode != "diagnostic":
        return None
    if run.diagnostic_events is None or not run.diagnostic_complete:
        return {
            "observability_status": "INCOMPLETE",
            "N": len(applicable_ids),
            "R": "UNKNOWN",
            "T": "UNKNOWN",
            "D_diag": len(detected_ids),
            "reach_rate": "UNKNOWN",
            "trigger_rate": "UNKNOWN",
            "trigger_given_reach_rate": "UNKNOWN",
            "detect_given_trigger_rate": "UNKNOWN",
            "conflicts": [],
            "note": "Diagnostic event stream incomplete or missing; unknown values are never replaced with 0.",
        }
    session_complete, session_errors = _diagnostic_session_complete(run.diagnostic_events)
    if not session_complete:
        return {
            "observability_status": "INCOMPLETE",
            "N": len(applicable_ids),
            "R": "UNKNOWN",
            "T": "UNKNOWN",
            "D_diag": len(detected_ids),
            "reach_rate": "UNKNOWN",
            "trigger_rate": "UNKNOWN",
            "trigger_given_reach_rate": "UNKNOWN",
            "detect_given_trigger_rate": "UNKNOWN",
            "conflicts": [],
            "session_errors": session_errors,
            "note": "Diagnostic session, IO, or unknown-state validation failed.",
        }

    reached: set[str] = set()
    triggered: set[str] = set()
    unknown_ids: set[str] = set()
    observable = applicable_ids if observable_ids is None else (applicable_ids & observable_ids)
    unknown_ids.update(applicable_ids - observable)

    for ev in run.diagnostic_events:
        did = ev.get("defect_id")
        kind = str(ev.get("event_type", "")).upper()
        if did not in applicable_ids:
            continue
        if kind == "REACHED":
            reached.add(did)
        elif kind == "TRIGGERED":
            triggered.add(did)
            reached.add(did)
        elif kind == "UNKNOWN":
            unknown_ids.add(did)

    unobservable_detected = detected_ids - observable
    conflicts = sorted((detected_ids & observable) - triggered)
    n_count = len(applicable_ids)
    r_count = len(reached)
    t_count = len(triggered)
    d_count = len(detected_ids)

    if unknown_ids or conflicts:
        return {
            "observability_status": "NEEDS_REVIEW" if conflicts else "PARTIAL_UNKNOWN",
            "N": n_count,
            "R": r_count if not unknown_ids else "UNKNOWN",
            "T": t_count if not unknown_ids else "UNKNOWN",
            "D_diag": d_count,
            "reached_ids": sorted(reached),
            "triggered_ids": sorted(triggered),
            "detected_ids": sorted(detected_ids),
            "unobservable_detected_ids": sorted(unobservable_detected),
            "unknown_ids": sorted(unknown_ids),
            "conflicts": conflicts,
            "reach_rate": _safe_rate(r_count, n_count) if not unknown_ids else "UNKNOWN",
            "trigger_rate": _safe_rate(t_count, n_count) if not unknown_ids else "UNKNOWN",
            "trigger_given_reach_rate": _safe_rate(t_count, r_count) if not unknown_ids else "UNKNOWN",
            "detect_given_trigger_rate": "NEEDS_REVIEW" if conflicts else ("UNKNOWN" if unknown_ids else _safe_rate(d_count, t_count)),
        }

    return {
        "observability_status": "COMPLETE",
        "N": n_count,
        "R": r_count,
        "T": t_count,
        "D_diag": d_count,
        "reached_ids": sorted(reached),
        "triggered_ids": sorted(triggered),
        "detected_ids": sorted(detected_ids),
        "conflicts": [],
        "reach_rate": _safe_rate(r_count, n_count),
        "trigger_rate": _safe_rate(t_count, n_count),
        "trigger_given_reach_rate": _safe_rate(t_count, r_count),
        "detect_given_trigger_rate": _safe_rate(d_count, t_count),
    }


def score_run(
    run_path: Path,
    truth_path: Path,
    reviews_path: Path | None = None,
    negative_controls_path: Path | None = None,
    verify_evidence_files: bool = True,
    strict: bool | None = None,
    experiment_manifest: Path | None = None,
) -> dict[str, Any]:
    run, load_errors = load_run_bundle(
        run_path,
        verify_evidence_files=verify_evidence_files,
        strict=True if experiment_manifest is not None else strict,
    )
    if load_errors:
        raise ValueError(f"Run integrity check failed: {'; '.join(load_errors)}")

    # Formal, blind and diagnostic scoring cannot opt out through a legacy flag.
    strict_mode = strict is True or experiment_manifest is not None or run.run_mode in STRICT_RUN_MODES
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    val = validate_manifest_data(
        truth,
        base_dir=manifest_base_dir(truth_path),
        check_evidence_files=False,
        strict=strict_mode,
    )
    if not val.valid:
        raise ValueError(f"Ground-truth manifest is invalid: {val.errors[:8]}")

    protocol: dict[str, Any] | None = None
    protocol_output: dict[str, Any] | None = None
    if strict_mode and experiment_manifest is None:
        raise ValueError(
            f"Strict {run.run_mode} scoring requires --experiment-manifest from the scoring side."
        )
    if experiment_manifest is not None:
        protocol = load_experiment_protocol(experiment_manifest, run.run_mode)
        protocol_output = protocol_metadata(protocol, run.run_mode)
        protocol_errors = run_protocol_mismatches(
            {**run.raw_metadata, "run_mode": run.run_mode, "device_profile": run.device_profile},
            protocol,
            run.run_mode,
        )
        if protocol_errors:
            raise ValueError(f"Run does not match frozen experiment protocol: {'; '.join(protocol_errors)}")

    # Strict version & APK SHA-256 verification
    expected_version = truth.get("benchmark_version", "")
    expected_sha = truth.get("affected_build", {}).get("apk_sha256", "")
    if run.benchmark_version != expected_version:
        raise ValueError(
            f"Benchmark version mismatch: run='{run.benchmark_version}' vs truth='{expected_version}'"
        )
    if run.apk_sha256 != expected_sha:
        raise ValueError(
            f"APK SHA-256 mismatch: run='{run.apk_sha256}' vs truth='{expected_sha}'"
        )

    reviews: dict[str, dict[str, Any]] = {}
    if reviews_path is not None and reviews_path.exists():
        raw_reviews = json.loads(reviews_path.read_text(encoding="utf-8"))
        for r in raw_reviews.get("reviews", []):
            reviews[r["finding_id"]] = r

    negative_controls: list[dict[str, Any]] = []
    if negative_controls_path is not None:
        if not negative_controls_path.exists():
            raise ValueError(f"Negative-controls file missing: {negative_controls_path}")
        controls_document = json.loads(negative_controls_path.read_text(encoding="utf-8"))
        negative_controls = controls_document.get("controls", [])
        if strict_mode:
            control_errors = validate_negative_controls_data(
                negative_controls,
                manifest_base_dir(truth_path),
                strict=True,
            )
            if control_errors:
                raise ValueError(f"Negative controls are invalid: {'; '.join(control_errors[:8])}")
    elif isinstance(truth.get("negative_controls"), list):
        negative_controls = truth["negative_controls"]

    verified_defects = [d for d in truth["defects"] if d.get("status") == "VERIFIED"]
    if strict_mode:
        assert protocol is not None
        applicable_ids = protocol["experiment_manifest"]["applicable_defect_ids"]
        applicable_set = set(applicable_ids)
        verified_by_id = {d["defect_id"]: d for d in verified_defects}
        unknown_ids = sorted(applicable_set - set(verified_by_id))
        if unknown_ids:
            raise ValueError(f"Experiment manifest contains unknown or non-VERIFIED defect IDs: {unknown_ids}")
        if run.applicable_defect_ids is not None and set(run.applicable_defect_ids) != applicable_set:
            raise ValueError(
                "SUT applicable_defect_ids cannot alter the scoring denominator; "
                "the frozen experiment manifest is authoritative."
            )
        active_defects = [verified_by_id[defect_id] for defect_id in applicable_ids]
    elif run.applicable_defect_ids is not None:
        # Legacy behavior is retained only outside strict scoring.
        applicable_set = set(run.applicable_defect_ids)
        active_defects = [d for d in verified_defects if d["defect_id"] in applicable_set]
    else:
        active_defects = verified_defects
        applicable_set = {d["defect_id"] for d in active_defects}

    defect_by_id = {d["defect_id"]: d for d in active_defects}
    n_total = len(active_defects)

    attributions: list[dict[str, Any]] = []
    detected_first_time: dict[str, float] = {}
    detected_with_evidence: set[str] = set()
    new_defect_groups: set[str] = set()
    fp_groups: set[str] = set()
    unresolved_groups: set[str] = set()

    for finding in run.findings:
        attr = _match_finding_to_defect(finding, active_defects, negative_controls, reviews)
        attributions.append(
            {
                "finding_id": finding.finding_id,
                "discovered_at_sec": finding.discovered_at_sec,
                **attr,
            }
        )
        verdict = attr["verdict"]
        if verdict == "KNOWN_DEFECT":
            did = attr["defect_id"]
            if did in defect_by_id:
                if did not in detected_first_time or finding.discovered_at_sec < detected_first_time[did]:
                    detected_first_time[did] = finding.discovered_at_sec
                if attr["evidence_sufficient"]:
                    detected_with_evidence.add(did)
        elif verdict == "NEW_DEFECT":
            new_defect_groups.add(attr["group_id"])
        elif verdict == "FALSE_POSITIVE":
            fp_groups.add(attr["group_id"])
        else:
            unresolved_groups.add(attr["group_id"])

    d_count = len(detected_first_time)
    e_count = len(detected_with_evidence)
    tp_count = d_count + len(new_defect_groups)
    fp_count = len(fp_groups)
    u_count = len(unresolved_groups)

    # Breakdowns by category, trigger_level, symptom_type, origin
    def _breakdown(field_name: str) -> dict[str, dict[str, Any]]:
        buckets: dict[str, dict[str, int]] = {}
        for d in active_defects:
            key = str(d.get(field_name, "unknown"))
            buckets.setdefault(key, {"detected": 0, "total": 0})
            buckets[key]["total"] += 1
            if d["defect_id"] in detected_first_time:
                buckets[key]["detected"] += 1
        return {
            k: {
                "detected": v["detected"],
                "total": v["total"],
                "rate_pct": _safe_rate(v["detected"], v["total"]),
            }
            for k, v in sorted(buckets.items())
        }

    # Time to first discovery per defect (censored when undiscovered)
    ttfd: dict[str, float | str] = {}
    for did in sorted(defect_by_id.keys()):
        if did in detected_first_time:
            ttfd[did] = detected_first_time[did]
        else:
            ttfd[did] = "CENSORED_AT_BUDGET"

    # Cumulative discovery curve at standard checkpoints
    checkpoints = [900, 3600, 7200, 14400, 28800]
    if run.budget_seconds > 0 and run.budget_seconds not in checkpoints:
        checkpoints = sorted({c for c in checkpoints if c <= run.budget_seconds} | {int(run.budget_seconds)})
    curve = [
        {
            "time_sec": t,
            "detected_count": sum(1 for dt in detected_first_time.values() if dt <= t),
            "detection_rate_pct": _safe_rate(
                sum(1 for dt in detected_first_time.values() if dt <= t), n_total
            ),
        }
        for t in checkpoints
    ]

    # Run validity classification (Section 8.3 & Section 10)
    if run.run_status == "ENV_FAILURE":
        validity = "INVALID_ENV_FAILURE"
    elif run.run_status == "TOOL_FAILED":
        validity = "INVALID_TOOL_FAILURE"
    elif run.run_status == "TARGET_PROCESS_CRASH":
        validity = "INVALID_TARGET_PROCESS_CRASH"
    elif run.run_status == "SUT_CRASHED_ON_TARGET_DEFECT":
        validity = "VALID_SUT_EARLY_STOP"
    elif run.run_mode == "formal" and not (
        run.budget_seconds <= run.elapsed_seconds <= run.budget_seconds + 5
        and run.stop_reason == "BUDGET_REACHED"
    ):
        validity = "INVALID_FORMAL_BUDGET"
    else:
        validity = "VALID"

    observable_value = truth.get("diagnostic_observable_defect_ids")
    observable_ids = set(observable_value) if isinstance(observable_value, list) else None
    diagnostic_funnel = _compute_diagnostic_funnel(
        run,
        applicable_set,
        set(detected_first_time.keys()),
        observable_ids,
    )

    return {
        "run_id": run.run_id,
        "tool_name": run.tool_name,
        "tool_version": run.tool_version,
        "benchmark_version": run.benchmark_version,
        "apk_sha256": run.apk_sha256,
        "run_mode": run.run_mode,
        "run_status": run.run_status,
        "stop_reason": run.stop_reason,
        "validity": validity,
        "budget_seconds": run.budget_seconds,
        "elapsed_seconds": run.elapsed_seconds,
        "device_profile": run.device_profile,
        "protocol": protocol_output,
        "experiment_manifest_path": str(experiment_manifest.resolve()) if experiment_manifest is not None else None,
        "applicable_defect_ids": sorted(applicable_set),
        "applicable_defect_ids_source": "EXPERIMENT_MANIFEST" if strict_mode else "LEGACY_RUN_OR_TRUTH",
        "metrics": {
            "N": n_total,
            "D": d_count,
            "E": e_count,
            "TP": tp_count,
            "FP": fp_count,
            "U": u_count,
            "new_defects_confirmed": len(new_defect_groups),
            "detection_rate_pct": _safe_rate(d_count, n_total),
            "valid_evidence_rate_pct": _safe_rate(e_count, d_count),
            "precision_pct": _safe_rate(tp_count, tp_count + fp_count),
        },
        "breakdowns": {
            "category": _breakdown("category"),
            "trigger_level": _breakdown("trigger_level"),
            "symptom_type": _breakdown("symptom_type"),
            "origin": _breakdown("origin"),
            **(
                {"oracle_tier": _breakdown("oracle_tier")}
                if any("oracle_tier" in d for d in active_defects)
                else {}
            ),
        },
        "discovery_curve": curve,
        "diagnostic_funnel": diagnostic_funnel,
        "private_details": {
            "detected_defect_ids": sorted(detected_first_time.keys()),
            "detected_with_evidence_ids": sorted(detected_with_evidence),
            "missed_defect_ids": sorted(applicable_set - set(detected_first_time.keys())),
            "new_defect_groups": sorted(new_defect_groups),
            "false_positive_groups": sorted(fp_groups),
            "unresolved_groups": sorted(unresolved_groups),
            "time_to_first_discovery_sec": ttfd,
            "attributions": attributions,
        },
    }
