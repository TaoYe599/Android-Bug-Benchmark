from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from verification.audit_formal_baseline import (
    REQUIRED_BUDGET_SECONDS,
    audit_baseline,
    audit_reports,
    audit_round,
    sha256_file,
    verify_evidence_manifest,
)
from tools.reference_explorer import sha256_tree
from evaluator.reporter import generate_experiment_reports


class FormalBaselineAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run_dir = self.root / "runs" / "formal-test-01"
        (self.run_dir / "explorer").mkdir(parents=True)
        self.frozen = {"tools/reference_explorer.py": sha256_file(Path("tools/reference_explorer.py"))}
        protocol = {
            "protocol_version": "1.0",
            "seed_group": "seed-1",
            "initial_state_hash": "1" * 64,
            "run_order_rule": "frozen-order",
            "config_hash": "2" * 64,
        }
        self.scored = {
            "run_id": "formal-test-01",
            "tool_name": "ReferenceExplorer",
            "tool_version": "0.1.0",
            "run_mode": "formal",
            "run_status": "COMPLETED",
            "stop_reason": "BUDGET_REACHED",
            "validity": "VALID",
            "budget_seconds": REQUIRED_BUDGET_SECONDS,
            "elapsed_seconds": float(REQUIRED_BUDGET_SECONDS),
            "benchmark_version": "regular-v1.0",
            "apk_sha256": "3" * 64,
            "protocol": protocol,
            "device_profile": {"model": "device", "fingerprint": "fixture/device", "api_level": 34, "abi": "arm64-v8a"},
            "metrics": {
                "N": 80,
                "D": 2,
                "E": 2,
                "TP": 2,
                "FP": 1,
                "U": 3,
                "new_defects_confirmed": 0,
                "detection_rate_pct": 2.5,
                "valid_evidence_rate_pct": 100.0,
                "precision_pct": 66.67,
            },
            "applicable_defect_ids": [f"ABB-REG-{index:03d}" for index in range(1, 81)],
            "private_details": {"detected_defect_ids": ["ABB-REG-001", "ABB-REG-002"]},
            "discovery_curve": [],
            "breakdowns": {},
        }
        self.manifest = {
            "protocol_version": "1.0",
            "experiment_manifest": {"run_id": "formal-test-01", "run_index": 1, **protocol},
        }
        self.summary = {"run_id": "formal-test-01", "status": "SCORED", "cleanup_ok": True}
        self.budget = {
            "passed": True,
            "device_elapsed_seconds": float(REQUIRED_BUDGET_SECONDS),
            "device_stop_reason": "BUDGET_REACHED",
        }
        self.initial_state = {
            "passed": True,
            "expected_apk_sha256": "3" * 64,
            "device_apk_sha256": "3" * 64,
            "process_running": False,
        }
        self.raw = {
            "apk_sha256": "3" * 64,
            "raw_metadata": {
                "tool_source_sha256": self.frozen["tools/reference_explorer.py"],
                "tool_android_source_sha256": sha256_tree(Path("explorer/src/main/java")),
                "tool_source_tree_sha256": sha256_tree(Path("tools")),
            },
        }
        for name, payload in (
            ("scored_run.json", self.scored),
            ("experiment_manifest.json", self.manifest),
            ("run_summary.json", self.summary),
            ("budget_check.json", self.budget),
            ("initial_state_check.json", self.initial_state),
        ):
            self.write(run_dir=self.run_dir, name=name, payload=payload)
        self.write(run_dir=self.run_dir, name="explorer/run.json", payload=self.raw)

    @staticmethod
    def write(run_dir: Path, name: str, payload: object) -> None:
        path = run_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    def test_valid_formal_round_passes_independent_audit(self) -> None:
        errors, signature, n_value = audit_round(self.run_dir, self.frozen)
        self.assertEqual([], errors)
        self.assertEqual(80, n_value)
        self.assertIn("seed-1", signature)

    def test_round_audit_rejects_budget_protocol_and_source_failures(self) -> None:
        mutations = {
            "budget": ("budget_check.json", {**self.budget, "device_elapsed_seconds": 0.0}),
            "cleanup": ("run_summary.json", {**self.summary, "cleanup_ok": False}),
            "initial": ("initial_state_check.json", {**self.initial_state, "process_running": True}),
            "protocol": ("experiment_manifest.json", {**self.manifest, "experiment_manifest": {**self.manifest["experiment_manifest"], "seed_group": "other"}}),
            "index": ("experiment_manifest.json", {**self.manifest, "experiment_manifest": {**self.manifest["experiment_manifest"], "run_index": 2}}),
            "source": ("explorer/run.json", {**self.raw, "raw_metadata": {**self.raw["raw_metadata"], "tool_source_sha256": "0" * 64}}),
        }
        for label, (name, payload) in mutations.items():
            with self.subTest(label=label):
                path = self.run_dir / name
                original = path.read_bytes()
                self.write(run_dir=self.run_dir, name=name, payload=payload)
                errors, _, _ = audit_round(self.run_dir, self.frozen)
                self.assertTrue(errors)
                path.write_bytes(original)

    def test_evidence_manifest_detects_tampering_and_escape(self) -> None:
        evidence = self.root / "evidence.txt"
        evidence.write_bytes(b"original")
        manifest = {
            "files": {
                "evidence.txt": {"size_bytes": evidence.stat().st_size, "sha256": sha256_file(evidence)},
                "../escape.txt": {"size_bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()},
            }
        }
        (self.root / "evidence_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(["ESCAPING_EVIDENCE_PATH: ../escape.txt"], verify_evidence_manifest(self.root))
        evidence.write_bytes(b"tampered")
        errors = verify_evidence_manifest(self.root)
        self.assertIn("EVIDENCE_HASH_MISMATCH: evidence.txt", errors)

    def test_report_audit_recomputes_metrics_and_rejects_leakage(self) -> None:
        private_dir = self.root / "private_report"
        public_dir = self.root / "public_report"
        generate_experiment_reports([self.scored], private_dir, public_dir)
        self.assertEqual([], audit_reports(self.root, [self.scored]))
        public_path = public_dir / "public_summary.json"
        payload = json.loads(public_path.read_text(encoding="utf-8"))
        payload["runs"][0]["metrics"]["D"] = 99
        public_path.write_text(json.dumps(payload), encoding="utf-8")
        errors = audit_reports(self.root, [self.scored])
        self.assertTrue(any("PUBLIC_RUN_MISMATCH" in error for error in errors))
        payload["runs"][0]["metrics"]["D"] = 2
        payload["leak"] = "ABB-REG-001"
        public_path.write_text(json.dumps(payload), encoding="utf-8")
        errors = audit_reports(self.root, [self.scored])
        self.assertTrue(any("PUBLIC_REPORT_LEAKAGE" in error for error in errors))

    def test_running_or_missing_baseline_is_open_not_pass(self) -> None:
        result = audit_baseline(self.root)
        self.assertEqual("OPEN", result["status"])
        self.assertIn("BASELINE_NOT_COMPLETE: MISSING_STATUS", result["errors"])
        self.assertIn("MISSING_EVIDENCE_MANIFEST", result["errors"])


if __name__ == "__main__":
    unittest.main()
