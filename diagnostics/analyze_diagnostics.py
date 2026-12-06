#!/usr/bin/env python3
"""Validate diagnostic JSONL and compute the evaluator R / T / D_diag funnel."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


_EVENT_TYPES = {"SESSION_START", "SESSION_END", "REACHED", "TRIGGERED", "UNKNOWN", "IO_ERROR"}


def _rate(numerator: int, denominator: int) -> float | str:
    return "N/A" if denominator == 0 else round((numerator / denominator) * 100.0, 2)


def analyze_diagnostic_log(
    log_path: Path,
    total_defects: int,
    detected_ids: set[str] | None = None,
    unsupported_ids: set[str] | None = None,
) -> dict[str, Any]:
    reached: dict[str, int] = {}
    triggered: dict[str, int] = {}
    unknown: set[str] = set()
    if unsupported_ids:
        unknown.update(unsupported_ids)
    validation_errors: list[str] = []
    malformed = 0
    io_errors = 0
    run_id = ""
    process = None
    active_session: str | None = None
    completed_sessions = 0
    expected_sequence = 1
    saw_event = False

    try:
        raw = log_path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeError) as failure:
        validation_errors.append(f"LOG_UNREADABLE: {failure}")
        text = ""

    if text and not text.endswith("\n"):
        validation_errors.append("TRUNCATED: final JSONL record has no newline")

    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        saw_event = True
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            validation_errors.append(f"MALFORMED_JSON: line {line_number}")
            continue
        if not isinstance(event, dict):
            malformed += 1
            validation_errors.append(f"MALFORMED_EVENT: line {line_number}")
            continue

        prefix = f"line {line_number}"
        event_run = event.get("run_id")
        event_process = event.get("process")
        sequence = event.get("sequence")
        session = event.get("session_id")
        kind = str(event.get("event_type", "")).upper()
        valid = True
        if not isinstance(event_run, str) or not event_run:
            validation_errors.append(f"INVALID_RUN_ID: {prefix}")
            valid = False
        elif run_id and event_run != run_id:
            validation_errors.append(f"RUN_ID_CONFLICT: {prefix}")
            valid = False
        else:
            run_id = event_run
        if isinstance(event_process, bool) or not isinstance(event_process, int) or event_process <= 0:
            validation_errors.append(f"INVALID_PROCESS: {prefix}")
            valid = False
        elif process is not None and event_process != process:
            validation_errors.append(f"PROCESS_CONFLICT: {prefix}")
            valid = False
        else:
            process = event_process
        if isinstance(sequence, bool) or sequence != expected_sequence:
            validation_errors.append(f"SEQUENCE_CONFLICT: {prefix}: expected {expected_sequence}")
            valid = False
        if isinstance(sequence, int) and not isinstance(sequence, bool) and sequence > 0:
            expected_sequence = sequence + 1
        if not isinstance(session, str) or not session:
            validation_errors.append(f"INVALID_SESSION_ID: {prefix}")
            valid = False
        if kind not in _EVENT_TYPES:
            validation_errors.append(f"INVALID_EVENT_TYPE: {prefix}")
            valid = False
        if not valid:
            continue

        if kind == "SESSION_START":
            if active_session is not None:
                validation_errors.append(f"SESSION_START_CONFLICT: {prefix}")
            active_session = session
        elif kind == "SESSION_END":
            if active_session != session:
                validation_errors.append(f"SESSION_END_CONFLICT: {prefix}")
            else:
                active_session = None
                completed_sessions += 1
        elif active_session != session:
            validation_errors.append(f"EVENT_OUTSIDE_SESSION: {prefix}")
        elif kind == "REACHED":
            defect_id = event.get("defect_id")
            if not isinstance(defect_id, str) or not defect_id:
                validation_errors.append(f"INVALID_DEFECT_ID: {prefix}")
            else:
                reached[defect_id] = reached.get(defect_id, 0) + 1
        elif kind == "TRIGGERED":
            defect_id = event.get("defect_id")
            if not isinstance(defect_id, str) or not defect_id:
                validation_errors.append(f"INVALID_DEFECT_ID: {prefix}")
            else:
                triggered[defect_id] = triggered.get(defect_id, 0) + 1
                reached[defect_id] = reached.get(defect_id, 0) + 1
        elif kind == "UNKNOWN":
            defect_id = event.get("defect_id")
            if defect_id is not None:
                if not isinstance(defect_id, str) or not defect_id:
                    validation_errors.append(f"INVALID_DEFECT_ID: {prefix}")
                else:
                    unknown.add(defect_id)
        elif kind == "IO_ERROR":
            io_errors += 1

    if not saw_event:
        validation_errors.append("EMPTY_LOG")
    if active_session is not None:
        validation_errors.append("INCOMPLETE: no matching SESSION_END")

    r_set = set(reached)
    t_set = set(triggered)
    d_set = detected_ids or set()
    unobservable_detected = d_set & unsupported_ids if unsupported_ids else set()
    conflicts = sorted(d_set - t_set - unobservable_detected)
    has_unknown = bool(validation_errors) or bool(unknown) or io_errors > 0

    if validation_errors:
        observability_status = "INCOMPLETE"
    elif conflicts:
        observability_status = "NEEDS_REVIEW"
    elif has_unknown:
        observability_status = "PARTIAL_UNKNOWN"
    else:
        observability_status = "COMPLETE"

    return {
        "log_path": str(log_path),
        "observability_status": observability_status,
        "run_id": run_id,
        "process": process,
        "completed_sessions": completed_sessions,
        "malformed_lines": malformed,
        "io_error_events": io_errors,
        "validation_errors": validation_errors,
        "N": total_defects,
        "R": len(r_set) if not has_unknown else "UNKNOWN",
        "T": len(t_set) if not has_unknown else "UNKNOWN",
        "D_diag": len(d_set),
        "reach_rate_pct": _rate(len(r_set), total_defects) if not has_unknown else "UNKNOWN",
        "trigger_rate_pct": _rate(len(t_set), total_defects) if not has_unknown else "UNKNOWN",
        "trigger_given_reach_pct": _rate(len(t_set), len(r_set)) if not has_unknown else "UNKNOWN",
        "detect_given_trigger_pct": (
            "NEEDS_REVIEW" if conflicts
            else "UNKNOWN" if has_unknown
            else _rate(len(d_set), len(t_set))
        ),
        "reached_counts": dict(sorted(reached.items())),
        "triggered_counts": dict(sorted(triggered.items())),
        "unknown_ids": sorted(unknown),
        "unobservable_detected_ids": sorted(unobservable_detected),
        "conflicts": conflicts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze ABB diagnostic JSONL event logs.")
    parser.add_argument("--log", required=True, help="Path to diagnostic JSONL file.")
    parser.add_argument("--total-n", type=int, default=80, help="Frozen denominator N.")
    parser.add_argument("--detected-id", action="append", default=[], help="Observed detected defect ID.")
    parser.add_argument("--unsupported-id", action="append", default=[], help="Defect ID without observability support.")
    parser.add_argument("--out", default="", help="Optional output JSON path.")
    args = parser.parse_args()

    result = analyze_diagnostic_log(
        Path(args.log), total_defects=args.total_n, detected_ids=set(args.detected_id),
        unsupported_ids=set(args.unsupported_id),
    )
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    print(rendered)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
