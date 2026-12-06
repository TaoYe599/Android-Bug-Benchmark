from __future__ import annotations

import copy
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from evaluator.comparator import load_experiment_protocol
from verification.monitor_formal_baseline import update_status
from verification.run_experiment import (
    canonical_hash,
    device_availability,
    device_matches_protocol,
    generate_reports,
    is_valid_scored_run,
    main as run_main,
    make_experiment_manifest,
    make_scoring_report,
    required_budget,
    required_runs,
    score_run as run_score,
    seal_experiment_evidence,
    sha256_file,
    uninstall_if_installed,
    verify_initial_state,
    verified_ids,
)


class ExperimentRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.apk = self.root / "app.apk"
        self.truth_path = self.root / "truth.json"
        self.protocol_path = self.root / "protocol.json"
        self.config_path = self.root / "config.json"
        self.apk.write_bytes(b"apk")
        self.config_path.write_text("{}", encoding="utf-8")
        self.protocol = {
            "protocol_version": "1.0",
            "run_modes": {
                "smoke": {"min_independent_runs": 1, "budget_seconds": 900},
                "formal_compare": {"min_independent_runs": 10, "budget_seconds": 28800},
                "blind": {"min_independent_runs": 10, "budget_seconds": 28800},
                "diagnostic": {"min_independent_runs": 3, "budget_seconds": 3600},
            },
        }
        self.truth = {
            "benchmark_version": "regular-v1.0",
            "defects": [
                {"defect_id": "ABB-REG-001", "status": "VERIFIED"},
                {"defect_id": "ABB-REG-002", "status": "VERIFIED"},
                {"defect_id": "ABB-REG-003", "status": "CANDIDATE"},
            ],
        }
        self.protocol_path.write_text(json.dumps(self.protocol), encoding="utf-8")
        self.truth_path.write_text(json.dumps(self.truth), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_required_runs_and_budget_come_from_protocol(self) -> None:
        self.assertEqual(required_runs(self.protocol, "formal"), 10)
        self.assertEqual(required_runs(self.protocol, "diagnostic"), 3)
        self.assertEqual(required_budget(self.protocol, "formal"), 28800)

    def test_manifest_uses_only_verified_truth_ids(self) -> None:
        ids = verified_ids(self.truth)
        self.assertEqual(ids, ["ABB-REG-001", "ABB-REG-002"])

    def test_manifest_contains_frozen_protocol_fields(self) -> None:
        manifest = make_experiment_manifest(
            protocol=self.protocol,
            truth=self.truth,
            truth_path=self.truth_path,
            protocol_path=self.protocol_path,
            apk_path=self.apk,
            config_path=self.config_path,
            run_id="formal-test-01",
            run_index=1,
            mode="formal",
            budget_seconds=28800,
            seed_group="seed-1",
            run_order_rule="sequential-frozen-seed",
            device_profile={"serial": "68a077ab", "model": "device", "api_level": 34, "abi": "arm64-v8a", "build_fingerprint": "fp"},
            tool_name="reference-explorer",
            tool_version="0.1.0",
        )
        frozen = manifest["experiment_manifest"]
        self.assertEqual(frozen["applicable_defect_ids"], ["ABB-REG-001", "ABB-REG-002"])
        self.assertEqual(manifest["protocol_version"], "1.0")
        self.assertEqual(frozen["seed_group"], "seed-1")
        self.assertEqual(len(frozen["initial_state_hash"]), 64)
        self.assertEqual(len(frozen["config_hash"]), 64)
        self.assertEqual(frozen["freeze_status"], "FROZEN")
        manifest_path = self.root / "frozen.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        loaded = load_experiment_protocol(manifest_path, "formal")
        self.assertEqual(loaded["experiment_manifest"]["run_id"], "formal-test-01")

    def test_scoring_report_adds_protocol_fields_without_mutating_raw(self) -> None:
        manifest = make_experiment_manifest(
            protocol=self.protocol,
            truth=self.truth,
            truth_path=self.truth_path,
            protocol_path=self.protocol_path,
            apk_path=self.apk,
            config_path=self.config_path,
            run_id="formal-test-01",
            run_index=1,
            mode="formal",
            budget_seconds=28800,
            seed_group="seed-1",
            run_order_rule="sequential-frozen-seed",
            device_profile={"serial": "68a077ab", "model": "device", "api_level": 34, "abi": "arm64-v8a", "build_fingerprint": "fp"},
            tool_name="reference-explorer",
            tool_version="0.1.0",
        )
        raw = {"tool_name": "reference-explorer", "tool_version": "0.1.0", "findings": []}
        scored = make_scoring_report(raw, manifest, "formal", 28800, {"exit_code": 0, "elapsed_seconds": 12.0})
        self.assertEqual(scored["protocol_version"], "1.0")
        self.assertEqual(scored["seed_group"], "seed-1")
        self.assertEqual(scored["run_status"], "COMPLETED")
        self.assertEqual(scored["elapsed_seconds"], 12.0)
        self.assertNotIn("protocol_version", raw)

    def test_initial_state_hash_is_deterministic(self) -> None:
        payload = {"package": "com.desaysv.bugbenchmark", "data_state": "CLEARED", "seed_group": "seed-1"}
        self.assertEqual(canonical_hash(payload), canonical_hash(copy.deepcopy(payload)))

    def test_device_mismatch_is_reported(self) -> None:
        target = {"serial": "68a077ab", "model": "expected", "api_level": "34"}
        profile = {"serial": "68a077ab", "model": "other", "api_level": "34"}
        mismatches = device_matches_protocol(profile, target)
        self.assertEqual(len(mismatches), 1)
        self.assertIn("model", mismatches[0])

    def test_valid_scored_run_requires_cleanup_and_mode_evidence(self) -> None:
        run_dir = self.root / "run"
        run_dir.mkdir()
        (run_dir / "run_summary.json").write_text(json.dumps({"cleanup_ok": True}), encoding="utf-8")
        (run_dir / "budget_check.json").write_text(json.dumps({"passed": True}), encoding="utf-8")
        scored = {"validity": "VALID", "diagnostic_funnel": {"observability_status": "PARTIAL_UNKNOWN"}}
        self.assertTrue(is_valid_scored_run(scored, run_dir, "formal"))
        self.assertTrue(is_valid_scored_run(scored, run_dir, "diagnostic"))
        self.assertFalse(is_valid_scored_run({**scored, "validity": "INVALID_TOOL_FAILURE"}, run_dir, "formal"))
        (run_dir / "run_summary.json").write_text(json.dumps({"cleanup_ok": False}), encoding="utf-8")
        self.assertFalse(is_valid_scored_run(scored, run_dir, "diagnostic"))
        (run_dir / "run_summary.json").write_text(json.dumps({"cleanup_ok": True}), encoding="utf-8")
        scored["diagnostic_funnel"]["observability_status"] = "NEEDS_REVIEW"
        self.assertFalse(is_valid_scored_run(scored, run_dir, "diagnostic"))
        (run_dir / "budget_check.json").write_text(json.dumps({"passed": False}), encoding="utf-8")
        self.assertFalse(is_valid_scored_run(scored, run_dir, "formal"))

    def test_nonempty_output_requires_explicit_resume(self) -> None:
        out = self.root / "out"
        out.mkdir()
        (out / "keep.txt").write_text("existing", encoding="utf-8")
        argv = [
            "--mode", "smoke", "--apk", str(self.apk),
            "--truth", str(self.truth_path), "--protocol", str(self.protocol_path),
            "--explorer-config", str(self.config_path), "--out", str(out),
        ]
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            run_main(argv)
        self.assertEqual(2, raised.exception.code)
        self.assertEqual("existing", (out / "keep.txt").read_text(encoding="utf-8"))

    @patch("verification.run_experiment.run_command")
    def test_resume_rejects_changed_frozen_inputs(self, mocked: object) -> None:
        mocked.return_value = {"exit_code": 0, "stdout": "", "stderr": ""}
        out = self.root / "out"
        out.mkdir()
        (out / "frozen_inputs.json").write_text("{}", encoding="utf-8")
        argv = [
            "--mode", "smoke", "--apk", str(self.apk),
            "--truth", str(self.truth_path), "--protocol", str(self.protocol_path),
            "--explorer-config", str(self.config_path), "--out", str(out), "--resume",
        ]
        with self.assertRaisesRegex(RuntimeError, "frozen inputs"):
            run_main(argv)

    def test_evidence_seal_covers_raw_files_and_status(self) -> None:
        out = self.root / "experiment"
        (out / "raw").mkdir(parents=True)
        (out / "raw" / "report.json").write_text('{"ok": true}\n', encoding="utf-8")
        (out / "experiment_status.json").write_text('{"status": "COMPLETE"}\n', encoding="utf-8")
        (out / "runner.pid").write_text("123\n", encoding="utf-8")
        sealed = seal_experiment_evidence(out)
        self.assertEqual(
            {"raw/report.json", "experiment_status.json"},
            set(sealed["files"]),
        )
        self.assertNotIn("evidence_manifest.json", sealed["files"])
        self.assertEqual(64, len(sealed["files"]["raw/report.json"]["sha256"]))

    @patch("verification.monitor_formal_baseline.run_baseline_audit")
    def test_monitor_never_reports_running_without_live_runner(self, mocked_audit: object) -> None:
        mocked_audit.return_value = {"status": "PASS", "exit_code": 0}
        baseline = self.root / "baseline"
        baseline.mkdir()
        status_path = self.root / "status.json"
        status_path.write_text(json.dumps({"mode": "formal", "required_valid_runs": 10}), encoding="utf-8")
        status = update_status(status_path, baseline)
        self.assertEqual("OPEN", status["status"])
        self.assertEqual("RUNNER_NOT_RUNNING", status["reason"])
        (baseline / "runner.pid").write_text(str(os.getpid()) + "\n", encoding="utf-8")
        status = update_status(status_path, baseline)
        self.assertEqual("RUNNING", status["status"])
        self.assertTrue(status["runner_alive"])
        self.assertTrue(status["started_at_utc"])
        (baseline / "experiment_status.json").write_text(json.dumps({"status": "COMPLETE", "valid_scored_runs": 10}), encoding="utf-8")
        (baseline / "evidence_manifest.json").write_text("{}\n", encoding="utf-8")
        status = update_status(status_path, baseline)
        self.assertEqual("COMPLETE", status["status"])
        self.assertEqual("PASS", status["independent_audit_status"])
        mocked_audit.assert_called_once_with(baseline)

    @patch("verification.run_experiment.run_command")
    def test_device_unavailable_and_initial_state_checks(self, mocked: object) -> None:
        mocked.return_value = {"exit_code": 1, "stdout": "", "stderr": "offline"}
        available, result = device_availability("missing")
        self.assertFalse(available)
        self.assertEqual("offline", result["stderr"])
        expected = sha256_file(self.apk)
        mocked.side_effect = [
            {"exit_code": 0, "stdout": f"package:/data/app/base.apk\n", "stderr": ""},
            {"exit_code": 0, "stdout": f"{expected}  /data/app/base.apk\n", "stderr": ""},
            {"exit_code": 0, "stdout": "", "stderr": ""},
        ]
        state = verify_initial_state("serial", self.apk)
        self.assertTrue(state["passed"])
        self.assertEqual(expected, state["device_apk_sha256"])

    @patch("verification.run_experiment.run_command")
    def test_uninstall_is_idempotent_when_package_is_absent(self, mocked: object) -> None:
        mocked.return_value = {"exit_code": 1, "stdout": "", "stderr": ""}
        result = uninstall_if_installed("serial", "com.example.absent")
        self.assertEqual(0, result["exit_code"])
        self.assertTrue(result["skipped"])
        self.assertEqual("NOT_INSTALLED", result["reason"])

    @patch("verification.run_experiment.run_command")
    def test_score_command_uses_experiment_manifest(self, mocked: object) -> None:
        mocked.return_value = {"exit_code": 0, "stdout": "", "stderr": ""}
        run_dir = self.root / "run"
        run_dir.mkdir()
        run_score(run_dir, self.truth_path, run_dir / "experiment_manifest.json")
        command = mocked.call_args.args[0]
        self.assertIn("--experiment-manifest", command)
        self.assertIn(str(run_dir / "scored_run.json"), command)

    @patch("verification.run_experiment.run_command")
    def test_report_command_uses_scored_directory(self, mocked: object) -> None:
        mocked.return_value = {"exit_code": 0, "stdout": "", "stderr": ""}
        scored_dir = self.root / "scored"
        out_dir = self.root / "out"
        generate_reports(scored_dir, out_dir)
        command = mocked.call_args.args[0]
        self.assertIn(str(scored_dir), command)
        self.assertIn(str(out_dir / "public_report"), command)


if __name__ == "__main__":
    unittest.main()
