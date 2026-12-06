from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from verification.evidence_archive import archive_root
from verification.run_diagnostic_observability import summarize_observability_xml


class DiagnosticObservabilityArchiveTests(unittest.TestCase):
    def test_summary_uses_archived_raw_xml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp)
            run_dir = archive_root(evidence) / "runs" / "diagnostic-test" / "junit" / "android"
            run_dir.mkdir(parents=True)
            (run_dir / "TEST-observability.xml").write_text(
                '<testsuite name="DiagnosticObservabilityTest" tests="3" failures="0" errors="0" skipped="0"/>',
                encoding="utf-8",
            )
            result = summarize_observability_xml(
                {"run_id": "diagnostic-test", "path": "runs/diagnostic-test", "xml_paths": ["junit/android/TEST-observability.xml"]},
                evidence,
            )
            self.assertTrue(result["passed"])
            self.assertEqual({"tests": 3, "failures": 0, "errors": 0, "skipped": 0}, result["totals"])

    def test_failed_or_skipped_test_is_not_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp)
            run_dir = archive_root(evidence) / "runs" / "diagnostic-test" / "junit" / "android"
            run_dir.mkdir(parents=True)
            (run_dir / "TEST-observability.xml").write_text(
                '<testsuite name="DiagnosticObservabilityTest" tests="3" failures="1" errors="0" skipped="1"/>',
                encoding="utf-8",
            )
            result = summarize_observability_xml(
                {"run_id": "diagnostic-test", "path": "runs/diagnostic-test", "xml_paths": ["junit/android/TEST-observability.xml"]},
                evidence,
            )
            self.assertFalse(result["passed"])
            self.assertEqual(1, result["totals"]["failures"])
            self.assertEqual(1, result["totals"]["skipped"])


if __name__ == "__main__":
    unittest.main()
