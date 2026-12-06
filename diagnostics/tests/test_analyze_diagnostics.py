from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from diagnostics.analyze_diagnostics import analyze_diagnostic_log


class AnalyzeDiagnosticsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log = Path(self.temp.name) / "run.jsonl"
        self.sequence = 0

    def event(self, kind: str, defect_id: str | None = None, **extra: object) -> dict:
        self.sequence += 1
        event = {
            "ts_ms": 1,
            "run_id": "run-1",
            "process": 42,
            "sequence": self.sequence,
            "session_id": "session-1",
            "event_type": kind,
        }
        if defect_id is not None:
            event["defect_id"] = defect_id
        event.update(extra)
        return event

    def write(self, events: list[dict], newline: bool = True) -> None:
        text = "\n".join(json.dumps(event) for event in events)
        self.log.write_text(text + ("\n" if newline and text else ""), encoding="utf-8")

    def analyze(self, detected: set[str] | None = None) -> dict:
        return analyze_diagnostic_log(self.log, 14, detected)

    def test_complete_normal_and_detected_funnel(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("TRIGGERED", "ABB-REG-002"),
            self.event("REACHED", "ABB-REG-003"),
            self.event("SESSION_END"),
        ])
        result = self.analyze({"ABB-REG-002"})
        self.assertEqual("COMPLETE", result["observability_status"])
        self.assertEqual({"R": 3, "T": 1, "D_diag": 1}, {k: result[k] for k in ("R", "T", "D_diag")})
        self.assertEqual(21.43, result["reach_rate_pct"])
        self.assertEqual(33.33, result["trigger_given_reach_pct"])
        self.assertEqual([], result["conflicts"])
        self.assertEqual(1, result["completed_sessions"])

    def test_corrupt_json_is_incomplete_and_unknown(self) -> None:
        self.log.write_text(
            json.dumps(self.event("SESSION_START")) + "\n{broken\n"
            + json.dumps(self.event("SESSION_END")) + "\n",
            encoding="utf-8",
        )
        result = self.analyze()
        self.assertEqual("INCOMPLETE", result["observability_status"])
        self.assertEqual("UNKNOWN", result["R"])
        self.assertEqual("UNKNOWN", result["T"])
        self.assertEqual(1, result["malformed_lines"])

    def test_truncated_final_record_is_incomplete(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("SESSION_END"),
        ], newline=False)
        result = self.analyze()
        self.assertEqual("INCOMPLETE", result["observability_status"])
        self.assertIn("TRUNCATED: final JSONL record has no newline", result["validation_errors"])

    def test_missing_end_is_incomplete_not_zero(self) -> None:
        self.write([self.event("SESSION_START"), self.event("REACHED", "ABB-REG-001")])
        result = self.analyze()
        self.assertEqual("INCOMPLETE", result["observability_status"])
        self.assertEqual("UNKNOWN", result["R"])
        self.assertIn("INCOMPLETE: no matching SESSION_END", result["validation_errors"])

    def test_unknown_and_io_error_are_partial_unknown(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("UNKNOWN", "ABB-REG-002"),
            self.event("IO_ERROR", observability="UNKNOWN"),
            self.event("SESSION_END"),
        ])
        result = self.analyze()
        self.assertEqual("PARTIAL_UNKNOWN", result["observability_status"])
        self.assertEqual("UNKNOWN", result["R"])
        self.assertEqual(["ABB-REG-002"], result["unknown_ids"])
        self.assertEqual(1, result["io_error_events"])

    def test_unsupported_defects_are_unknown_not_zero(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("SESSION_END"),
        ])
        result = analyze_diagnostic_log(self.log, 14, unsupported_ids={"ABB-REG-014"})
        self.assertEqual("PARTIAL_UNKNOWN", result["observability_status"])
        self.assertEqual("UNKNOWN", result["R"])
        self.assertEqual(["ABB-REG-014"], result["unknown_ids"])

    def test_unsupported_detection_does_not_require_missing_probe(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("SESSION_END"),
        ])
        result = analyze_diagnostic_log(
            self.log, 14, {"ABB-REG-014"}, unsupported_ids={"ABB-REG-014"}
        )
        self.assertEqual("PARTIAL_UNKNOWN", result["observability_status"])
        self.assertEqual([], result["conflicts"])
        self.assertEqual(["ABB-REG-014"], result["unobservable_detected_ids"])

    def test_detected_without_trigger_needs_review(self) -> None:
        self.write([
            self.event("SESSION_START"),
            self.event("REACHED", "ABB-REG-001"),
            self.event("SESSION_END"),
        ])
        result = self.analyze({"ABB-REG-001"})
        self.assertEqual("NEEDS_REVIEW", result["observability_status"])
        self.assertEqual(["ABB-REG-001"], result["conflicts"])
        self.assertEqual("NEEDS_REVIEW", result["detect_given_trigger_pct"])

    def test_sequence_and_run_conflicts_fail_closed(self) -> None:
        start = self.event("SESSION_START")
        reach = self.event("REACHED", "ABB-REG-001")
        reach["sequence"] = 9
        reach["run_id"] = "another-run"
        self.write([start, reach, self.event("SESSION_END")])
        result = self.analyze()
        self.assertEqual("INCOMPLETE", result["observability_status"])
        errors = "\n".join(result["validation_errors"])
        self.assertIn("RUN_ID_CONFLICT", errors)
        self.assertIn("SEQUENCE_CONFLICT", errors)
        self.assertIn("INCOMPLETE", errors)

    def test_missing_log_is_incomplete(self) -> None:
        result = self.analyze()
        self.assertEqual("INCOMPLETE", result["observability_status"])
        self.assertEqual("UNKNOWN", result["reach_rate_pct"])

    def test_zero_denominator_uses_evaluator_na_semantics(self) -> None:
        self.write([self.event("SESSION_START"), self.event("SESSION_END")])
        result = analyze_diagnostic_log(self.log, 0)
        self.assertEqual("COMPLETE", result["observability_status"])
        self.assertEqual("N/A", result["reach_rate_pct"])
        self.assertEqual("N/A", result["trigger_given_reach_pct"])


if __name__ == "__main__":
    unittest.main()
