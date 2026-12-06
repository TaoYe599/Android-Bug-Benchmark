from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from verification.run_paired_verification import build_evidence_report


def case(classname: str, name: str, status: str) -> dict:
    return {"classname": classname, "name": name, "status": status, "time_sec": 0.0, "detail_excerpt": ""}


class BlindSummaryTests(unittest.TestCase):
    def test_blind_report_uses_blind_suites_and_truth_control_refs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ground-truth").mkdir()
            (root / "ground-truth/blind-v1.1.candidate.json").write_text(json.dumps({
                "negative_controls": [
                    {"verification_ref": "BlindBusinessContractTest#normal01"},
                    {"verification_ref": "BlindAndroidContractTest#normal02"},
                ]
            }), encoding="utf-8")
            jvm = {
                "com.desaysv.bugbenchmark.BlindBusinessContractTest#normal01": case("com.desaysv.bugbenchmark.BlindBusinessContractTest", "normal01", "PASSED"),
                "com.desaysv.bugbenchmark.BlindBusinessContractTest#defect01": case("com.desaysv.bugbenchmark.BlindBusinessContractTest", "defect01", "FAILED"),
                "com.desaysv.bugbenchmark.NegativeControlUnitTest#regular": case("com.desaysv.bugbenchmark.NegativeControlUnitTest", "regular", "PASSED"),
            }
            android = {
                "com.desaysv.bugbenchmark.platform.BlindAndroidContractTest#normal02": case("com.desaysv.bugbenchmark.platform.BlindAndroidContractTest", "normal02", "PASSED"),
                "com.desaysv.bugbenchmark.platform.BlindAndroidContractTest#defect02": case("com.desaysv.bugbenchmark.platform.BlindAndroidContractTest", "defect02", "FAILED"),
            }
            report = build_evidence_report(root, "blind", jvm, android, evidence_kind="RAW_ARCHIVE_DERIVED")
            self.assertEqual(1, report["jvm_negative_controls"]["total"])
            self.assertEqual(1, report["jvm_negative_controls"]["passed_count"])
            self.assertEqual(1, report["android_negative_controls"]["total"])
            self.assertEqual(2, report["jvm_contract_tests"]["total"])
            self.assertEqual(1, report["jvm_contract_tests"]["failed_count"])
            self.assertEqual(2, report["android_contract_tests"]["total"])
            self.assertEqual(1, report["android_contract_tests"]["failed_count"])


if __name__ == "__main__":
    unittest.main()
