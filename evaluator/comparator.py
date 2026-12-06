"""Version comparison and statistical aggregation for Android Bug Benchmark."""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Any

MODE_PROTOCOL_KEYS = {
    "formal": "formal_compare",
    "quick": "quick_compare",
    "smoke": "smoke",
    "blind": "blind",
    "diagnostic": "diagnostic",
}
DEFAULT_MIN_RUNS = {"formal": 10, "blind": 10, "quick": 5, "diagnostic": 3, "smoke": 1}
PROTOCOL_RUN_FIELDS = (
    "protocol_version",
    "seed_group",
    "initial_state_hash",
    "run_order_rule",
    "config_hash",
)
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def load_experiment_protocol(protocol_path: Path, run_mode: str | None = None) -> dict[str, Any]:
    """Load and validate the scoring-side frozen protocol and experiment manifest."""
    try:
        protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read experiment manifest '{protocol_path}': {exc}") from exc
    if not isinstance(protocol, dict):
        raise ValueError("Experiment manifest root must be a JSON object.")
    if not _non_empty_str(protocol.get("protocol_version")):
        raise ValueError("Experiment manifest requires protocol_version.")
    target = protocol.get("target_device")
    if not isinstance(target, dict) or not _non_empty_str(target.get("model")):
        raise ValueError("Experiment manifest requires target_device.model.")
    if not (_non_empty_str(target.get("fingerprint")) or _non_empty_str(target.get("build_fingerprint"))):
        raise ValueError("Experiment manifest requires target_device.fingerprint (or build_fingerprint).")
    modes = protocol.get("run_modes")
    if not isinstance(modes, dict):
        raise ValueError("Experiment manifest requires run_modes.")
    for mode, key in MODE_PROTOCOL_KEYS.items():
        if run_mode is not None and mode != run_mode:
            continue
        config = modes.get(key)
        if not isinstance(config, dict):
            raise ValueError(f"Experiment manifest requires run_modes.{key}.")
        minimum = config.get("min_independent_runs")
        budget = config.get("budget_seconds")
        if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
            raise ValueError(f"run_modes.{key}.min_independent_runs must be a positive integer.")
        if not isinstance(budget, (int, float)) or isinstance(budget, bool) or not math.isfinite(budget) or budget <= 0:
            raise ValueError(f"run_modes.{key}.budget_seconds must be a finite positive number.")

    manifest = protocol.get("experiment_manifest")
    if not isinstance(manifest, dict):
        raise ValueError("Experiment manifest requires an experiment_manifest object.")
    applicable = manifest.get("applicable_defect_ids")
    if not isinstance(applicable, list) or not applicable or not all(_non_empty_str(x) for x in applicable):
        raise ValueError("experiment_manifest.applicable_defect_ids must be a non-empty list of IDs.")
    if len(set(applicable)) != len(applicable):
        raise ValueError("experiment_manifest.applicable_defect_ids contains duplicates.")
    for key in ("seed_group", "run_order_rule"):
        if not _non_empty_str(manifest.get(key)):
            raise ValueError(f"experiment_manifest.{key} must be frozen as a non-empty string.")
    for key in ("initial_state_hash", "config_hash"):
        value = manifest.get(key)
        if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
            raise ValueError(f"experiment_manifest.{key} must be a 64-character SHA-256 hex string.")
    return protocol


def minimum_runs_for_mode(run_mode: str, protocol: dict[str, Any] | None = None) -> int:
    key = MODE_PROTOCOL_KEYS.get(run_mode)
    if key is None:
        raise ValueError(f"Unknown run_mode '{run_mode}'.")
    if protocol is not None:
        modes = protocol.get("run_modes", {})
        config = modes.get(key, {}) if isinstance(modes, dict) else {}
        minimum = config.get("min_independent_runs") if isinstance(config, dict) else None
        if isinstance(minimum, int) and not isinstance(minimum, bool) and minimum >= 1:
            return minimum
    return DEFAULT_MIN_RUNS[run_mode]


def protocol_metadata(protocol: dict[str, Any], run_mode: str) -> dict[str, Any]:
    manifest = protocol["experiment_manifest"]
    key = MODE_PROTOCOL_KEYS[run_mode]
    mode_config = protocol["run_modes"][key]
    return {
        "protocol_version": protocol["protocol_version"],
        "run_mode": run_mode,
        "protocol_mode": key,
        "min_independent_runs": minimum_runs_for_mode(run_mode, protocol),
        "budget_seconds": mode_config["budget_seconds"],
        "seed_group": manifest["seed_group"],
        "initial_state_hash": manifest["initial_state_hash"],
        "run_order_rule": manifest["run_order_rule"],
        "config_hash": manifest["config_hash"],
        "target_device": protocol["target_device"],
    }


def _run_protocol(run: dict[str, Any]) -> dict[str, Any]:
    protocol = run.get("protocol")
    return protocol if isinstance(protocol, dict) else run


def _embedded_minimum(run: dict[str, Any], mode: str) -> int | None:
    if mode not in MODE_PROTOCOL_KEYS:
        return None
    protocol = _run_protocol(run)
    minimum = protocol.get("min_independent_runs")
    if isinstance(minimum, int) and not isinstance(minimum, bool):
        return minimum
    modes = protocol.get("run_modes")
    config = modes.get(MODE_PROTOCOL_KEYS[mode], {}) if isinstance(modes, dict) else {}
    minimum = config.get("min_independent_runs") if isinstance(config, dict) else None
    return minimum if isinstance(minimum, int) and not isinstance(minimum, bool) else None


def _device_fingerprint(profile: dict[str, Any]) -> Any:
    return profile.get("fingerprint") or profile.get("build_fingerprint")


def run_protocol_mismatches(run: dict[str, Any], protocol: dict[str, Any], run_mode: str) -> list[str]:
    expected = protocol_metadata(protocol, run_mode)
    actual = _run_protocol(run)
    mismatches: list[str] = []
    for key in PROTOCOL_RUN_FIELDS:
        if actual.get(key) != expected[key]:
            mismatches.append(f"{key} mismatch: run='{actual.get(key)}' vs experiment='{expected[key]}'.")
    if run.get("run_mode") != run_mode:
        mismatches.append(f"run_mode mismatch: run='{run.get('run_mode')}' vs experiment='{run_mode}'.")
    if run.get("budget_seconds") != expected["budget_seconds"]:
        mismatches.append(
            f"budget_seconds mismatch: run={run.get('budget_seconds')} vs experiment={expected['budget_seconds']}."
        )
    if "min_independent_runs" in actual and actual["min_independent_runs"] != expected["min_independent_runs"]:
        mismatches.append(
            f"min_independent_runs mismatch: run={actual['min_independent_runs']} "
            f"vs experiment={expected['min_independent_runs']}."
        )
    benchmark_version = protocol.get("benchmark_version")
    if benchmark_version and run.get("benchmark_version") != benchmark_version:
        mismatches.append(
            f"benchmark_version mismatch: run='{run.get('benchmark_version')}' vs experiment='{benchmark_version}'."
        )
    device = run.get("device_profile", {})
    target = expected["target_device"]
    for run_key, target_key in (
        ("model", "model"),
        ("fingerprint", "fingerprint"),
        ("serial", "serial"),
        ("android_version", "android_version"),
        ("api_level", "api_level"),
        ("abi", "abi"),
        ("ram_kb", "ram_kb"),
    ):
        target_value = target.get(target_key)
        if target_key == "fingerprint":
            target_value = _device_fingerprint(target)
            run_value = _device_fingerprint(device) if isinstance(device, dict) else None
        else:
            run_value = device.get(run_key) if isinstance(device, dict) else None
        if target_value is not None and run_value != target_value:
            mismatches.append(f"device_profile.{run_key} mismatch: run='{run_value}' vs experiment='{target_value}'.")
    return mismatches


def _quantile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def summarize_version_runs(scored_runs: list[dict[str, Any]]) -> dict[str, Any]:
    if not scored_runs:
        raise ValueError("Cannot summarize an empty list of runs.")

    valid_runs = [r for r in scored_runs if not str(r.get("validity", "")).startswith("INVALID")]
    env_failures = [r["run_id"] for r in scored_runs if r.get("validity") == "INVALID_ENV_FAILURE"]
    tool_failures = [r["run_id"] for r in scored_runs if r.get("validity") == "INVALID_TOOL_FAILURE"]

    first = scored_runs[0]
    n_total = first["metrics"]["N"]

    if not valid_runs:
        return {
            "tool_name": first["tool_name"],
            "tool_version": first["tool_version"],
            "benchmark_version": first["benchmark_version"],
            "apk_sha256": first["apk_sha256"],
            "run_mode": first.get("run_mode"),
            "protocol": first.get("protocol", {}),
            "budget_seconds": first["budget_seconds"],
            "device_profile": first["device_profile"],
            "applicable_defect_ids": first["applicable_defect_ids"],
            "total_runs": len(scored_runs),
            "valid_runs": 0,
            "env_failure_run_ids": env_failures,
            "tool_failure_run_ids": tool_failures,
            "N": n_total,
            "detection_rate_stats": "N/A",
            "cumulative_dedup_detection_rate_pct": "N/A",
            "fp_stats": "N/A",
            "evidence_rate_stats": "N/A",
        }

    det_rates = sorted(float(r["metrics"]["detection_rate_pct"]) for r in valid_runs if r["metrics"]["detection_rate_pct"] != "N/A")
    fp_counts = sorted(float(r["metrics"]["FP"]) for r in valid_runs)
    u_counts = sorted(float(r["metrics"]["U"]) for r in valid_runs)
    ev_rates = sorted(
        float(r["metrics"]["valid_evidence_rate_pct"])
        for r in valid_runs
        if r["metrics"]["valid_evidence_rate_pct"] != "N/A"
    )

    cumulative_detected: set[str] = set()
    for r in valid_runs:
        cumulative_detected.update(r["private_details"]["detected_defect_ids"])

    def _dist(vals: list[float]) -> dict[str, float] | str:
        if not vals:
            return "N/A"
        q1 = _quantile(vals, 0.25)
        q3 = _quantile(vals, 0.75)
        return {
            "median": round(statistics.median(vals), 2),
            "iqr": round(q3 - q1, 2),
            "q1": round(q1, 2),
            "q3": round(q3, 2),
            "min": round(vals[0], 2),
            "max": round(vals[-1], 2),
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
        "valid_runs": len(valid_runs),
        "env_failure_run_ids": env_failures,
        "tool_failure_run_ids": tool_failures,
        "N": n_total,
        "detection_rate_stats": _dist(det_rates),
        "cumulative_dedup_detected": len(cumulative_detected),
        "cumulative_dedup_detection_rate_pct": round((len(cumulative_detected) / n_total) * 100.0, 2) if n_total > 0 else "N/A",
        "cumulative_note": "Cross-run deduplicated cumulative rate; NOT a per-run average.",
        "fp_stats": _dist(fp_counts),
        "unresolved_stats": _dist(u_counts),
        "evidence_rate_stats": _dist(ev_rates),
        "per_run_summaries": [
            {
                "run_id": r["run_id"],
                "validity": r["validity"],
                "run_status": r["run_status"],
                "D": r["metrics"]["D"],
                "N": r["metrics"]["N"],
                "detection_rate_pct": r["metrics"]["detection_rate_pct"],
                "FP": r["metrics"]["FP"],
                "U": r["metrics"]["U"],
                "valid_evidence_rate_pct": r["metrics"]["valid_evidence_rate_pct"],
            }
            for r in scored_runs
        ],
    }


def check_protocol_compatibility(
    baseline_runs: list[dict[str, Any]],
    candidate_runs: list[dict[str, Any]],
    protocol: dict[str, Any] | None = None,
) -> list[str]:
    mismatches: list[str] = []
    if not baseline_runs or not candidate_runs:
        return ["Both baseline and candidate must have at least one scored run."]

    b0 = baseline_runs[0]
    c0 = candidate_runs[0]

    for runs, label in ((baseline_runs, "baseline"), (candidate_runs, "candidate")):
        ref = runs[0]
        ref_protocol = _run_protocol(ref)
        ref_device = ref.get("device_profile", {})
        for r in runs[1:]:
            if r["apk_sha256"] != ref["apk_sha256"]:
                mismatches.append(f"Inconsistent apk_sha256 within {label} runs.")
            if r["budget_seconds"] != ref["budget_seconds"]:
                mismatches.append(f"Inconsistent budget_seconds within {label} runs.")
            if r["applicable_defect_ids"] != ref["applicable_defect_ids"]:
                mismatches.append(f"Inconsistent applicable_defect_ids within {label} runs.")
            if r.get("run_mode") != ref.get("run_mode"):
                mismatches.append(f"Inconsistent run_mode within {label} runs.")
            if _embedded_minimum(r, ref.get("run_mode")) != _embedded_minimum(ref, ref.get("run_mode")):
                mismatches.append(f"Inconsistent min_independent_runs within {label} runs.")
            run_protocol = _run_protocol(r)
            for key in PROTOCOL_RUN_FIELDS:
                if not _non_empty_str(run_protocol.get(key)):
                    mismatches.append(f"Missing protocol field '{key}' in {label} run '{r.get('run_id')}'.")
                elif run_protocol.get(key) != ref_protocol.get(key):
                    mismatches.append(f"Inconsistent {key} within {label} runs.")
            device = r.get("device_profile", {})
            for key in ("model", "api_level", "abi", "serial"):
                if device.get(key) != ref_device.get(key):
                    mismatches.append(f"Inconsistent device_profile.{key} within {label} runs.")
            if _device_fingerprint(device) != _device_fingerprint(ref_device):
                mismatches.append(f"Inconsistent device fingerprint within {label} runs.")

    if b0["benchmark_version"] != c0["benchmark_version"]:
        mismatches.append(
            f"benchmark_version mismatch: baseline='{b0['benchmark_version']}' vs candidate='{c0['benchmark_version']}'"
        )
    if b0["apk_sha256"] != c0["apk_sha256"]:
        mismatches.append(
            f"apk_sha256 mismatch: baseline='{b0['apk_sha256']}' vs candidate='{c0['apk_sha256']}'"
        )
    if b0["applicable_defect_ids"] != c0["applicable_defect_ids"]:
        mismatches.append("applicable_defect_ids (denominator N set) mismatch between baseline and candidate.")
    if b0["budget_seconds"] != c0["budget_seconds"]:
        mismatches.append(
            f"budget_seconds mismatch: baseline={b0['budget_seconds']} vs candidate={c0['budget_seconds']}"
        )
    if b0.get("run_mode") != c0.get("run_mode"):
        mismatches.append("run_mode mismatch between baseline and candidate.")
    if _embedded_minimum(b0, b0.get("run_mode")) != _embedded_minimum(c0, c0.get("run_mode")):
        mismatches.append("min_independent_runs mismatch between baseline and candidate.")

    b_protocol = _run_protocol(b0)
    c_protocol = _run_protocol(c0)
    for key in PROTOCOL_RUN_FIELDS:
        if not _non_empty_str(b_protocol.get(key)) or not _non_empty_str(c_protocol.get(key)):
            mismatches.append(f"Both sides require protocol field '{key}'.")
        elif b_protocol.get(key) != c_protocol.get(key):
            mismatches.append(f"{key} mismatch between baseline and candidate.")

    b_device = b0.get("device_profile", {})
    c_device = c0.get("device_profile", {})
    for key in ("model", "api_level", "abi", "serial"):
        if b_device.get(key) != c_device.get(key):
            mismatches.append(f"device_profile.{key} mismatch between baseline and candidate.")
    if _device_fingerprint(b_device) != _device_fingerprint(c_device):
        mismatches.append("device fingerprint mismatch between baseline and candidate.")

    if protocol is not None:
        mode = b0.get("run_mode")
        if mode not in MODE_PROTOCOL_KEYS:
            mismatches.append(f"Unknown run_mode '{mode}'.")
        else:
            for r in baseline_runs + candidate_runs:
                mismatches.extend(
                    f"{r.get('run_id')}: {reason}" for reason in run_protocol_mismatches(r, protocol, mode)
                )
    return mismatches


def compare_versions(
    baseline_runs: list[dict[str, Any]],
    candidate_runs: list[dict[str, Any]],
    min_practical_improvement_pct: float = 5.0,
    max_regression_pct: float = 5.0,
    max_fp_increase: float = 2.0,
    max_evidence_drop_pct: float = 10.0,
    min_runs_for_verdict: int | None = None,
    protocol_path: Path | None = None,
) -> dict[str, Any]:
    protocol = load_experiment_protocol(protocol_path) if protocol_path is not None else None
    mismatches = check_protocol_compatibility(baseline_runs, candidate_runs, protocol=protocol)
    if mismatches:
        return {
            "verdict": "INVALID",
            "compatible": False,
            "incompatibility_reasons": mismatches,
        }

    b_sum = summarize_version_runs(baseline_runs)
    c_sum = summarize_version_runs(candidate_runs)

    if b_sum["valid_runs"] == 0 or c_sum["valid_runs"] == 0:
        return {
            "verdict": "INVALID",
            "compatible": True,
            "reason": "No valid non-env-failure runs available for comparison.",
            "baseline": b_sum,
            "candidate": c_sum,
        }

    mode = b_sum.get("run_mode") or baseline_runs[0].get("run_mode")
    if mode not in MODE_PROTOCOL_KEYS:
        return {
            "verdict": "INVALID",
            "compatible": True,
            "reason": f"Unknown run_mode '{mode}'; cannot determine the required run count.",
            "baseline": b_sum,
            "candidate": c_sum,
        }
    # Scored output carries the validated minimum. Legacy callers may instead use mode defaults.
    required_runs = minimum_runs_for_mode(mode, protocol) if protocol is not None else DEFAULT_MIN_RUNS[mode]
    for run in baseline_runs + candidate_runs:
        embedded_minimum = _embedded_minimum(run, mode)
        if embedded_minimum is not None:
            required_runs = max(required_runs, embedded_minimum)
    if min_runs_for_verdict is not None:
        if not isinstance(min_runs_for_verdict, int) or isinstance(min_runs_for_verdict, bool) or min_runs_for_verdict < 1:
            raise ValueError("min_runs_for_verdict must be a positive integer.")
        required_runs = max(required_runs, min_runs_for_verdict)
    minimum_valid_runs = min(b_sum["valid_runs"], c_sum["valid_runs"])
    if minimum_valid_runs < required_runs:
        return {
            "verdict": "INCONCLUSIVE",
            "compatible": True,
            "status": "OPEN",
            "minimum_runs_required": required_runs,
            "minimum_valid_runs": minimum_valid_runs,
            "reason": (
                f"Valid run count ({minimum_valid_runs}) is below the frozen {mode} minimum "
                f"of {required_runs}; no capability verdict is permitted."
            ),
            "baseline": b_sum,
            "candidate": c_sum,
        }

    b_det = b_sum["detection_rate_stats"]["median"]
    c_det = c_sum["detection_rate_stats"]["median"]
    det_delta = round(c_det - b_det, 2)

    b_fp = b_sum["fp_stats"]["median"]
    c_fp = c_sum["fp_stats"]["median"]
    fp_delta = round(c_fp - b_fp, 2)

    ev_delta: float | str = "N/A"
    if isinstance(b_sum["evidence_rate_stats"], dict) and isinstance(c_sum["evidence_rate_stats"], dict):
        ev_delta = round(c_sum["evidence_rate_stats"]["median"] - b_sum["evidence_rate_stats"]["median"], 2)

    # Paired differences when run counts match
    b_valid = [r for r in baseline_runs if not str(r.get("validity", "")).startswith("INVALID")]
    c_valid = [r for r in candidate_runs if not str(r.get("validity", "")).startswith("INVALID")]
    paired_deltas: list[float] = []
    if len(b_valid) == len(c_valid):
        paired_deltas = [
            round(float(c["metrics"]["detection_rate_pct"]) - float(b["metrics"]["detection_rate_pct"]), 2)
            for b, c in zip(b_valid, c_valid)
        ]

    ci_note = "Insufficient runs for confidence interval."
    delta_ci: list[float] | None = None
    if len(paired_deltas) >= 3:
        mean_d = statistics.mean(paired_deltas)
        sd_d = statistics.stdev(paired_deltas)
        half_width = 1.96 * (sd_d / math.sqrt(len(paired_deltas)))
        delta_ci = [round(mean_d - half_width, 2), round(mean_d + half_width, 2)]
        ci_note = "Approximate 95% paired normal interval (report uncertainty cautiously for small n)."

    # Independent 3-dimension verdict (no synthetic composite score)
    reasons: list[str] = []
    regressed = False
    if det_delta <= -max_regression_pct:
        regressed = True
        reasons.append(f"Detection rate dropped by {det_delta}% (threshold -{max_regression_pct}%).")
    if fp_delta > max_fp_increase:
        regressed = True
        reasons.append(f"Median FP increased by {fp_delta} (max allowed +{max_fp_increase}).")
    if isinstance(ev_delta, float) and ev_delta < -max_evidence_drop_pct:
        regressed = True
        reasons.append(f"Valid evidence rate dropped by {ev_delta}% (max allowed -{max_evidence_drop_pct}%).")

    if regressed:
        verdict = "REGRESSED"
    elif det_delta >= min_practical_improvement_pct and (delta_ci is None or delta_ci[0] > 0.0):
        verdict = "IMPROVED"
        reasons.append(
            f"Median detection rate improved by +{det_delta}% without violating FP or evidence boundaries."
        )
    else:
        verdict = "INCONCLUSIVE"
        reasons.append(
            f"Observed detection delta ({det_delta:+.2f}%) did not clear practical/uncertainty threshold."
        )

    return {
        "verdict": verdict,
        "compatible": True,
        "reasons": reasons,
        "deltas": {
            "median_detection_rate_pct": det_delta,
            "median_fp": fp_delta,
            "median_evidence_rate_pct": ev_delta,
            "paired_detection_deltas_pct": paired_deltas,
            "paired_delta_ci95_pct": delta_ci,
            "ci_note": ci_note,
        },
        "baseline": b_sum,
        "candidate": c_sum,
    }
