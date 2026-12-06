"""Regression tests for legacy compatibility and strict evaluator fail-closed behavior."""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from evaluator.adapters import load_run_bundle
from evaluator.comparator import compare_versions, minimum_runs_for_mode
from evaluator.reporter import assert_no_leakage, generate_experiment_reports, sanitize_scored_run
from evaluator.schema import validate_manifest_data, validate_manifest_file
from evaluator.scorer import score_run

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_HASH = hashlib.sha256(b"stacktrace evidence\n").hexdigest()
ARCHIVE_INDEX_HASH = hashlib.sha256(b'{"schema_version":"archive-v1"}\n').hexdigest()
DEVICE = {
    "serial": "fixture-device",
    "model": "FixtureModel",
    "android_version": "14",
    "api_level": 34,
    "abi": "arm64-v8a",
    "ram_kb": 8_000_000,
    "fingerprint": "Fixture/fixture:14/fingerprint",
}
PROTOCOL_RUN = {
    "protocol_version": "1.0",
    "seed_group": "fixture-seed-group",
    "initial_state_hash": "1" * 64,
    "run_order_rule": "fixture-frozen-order",
    "config_hash": "2" * 64,
}


def _write_strict_fixture(root: Path) -> None:
    source = root / "app/src/benchmark/java/com/desaysv/bugbenchmark/Sample.java"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("package com.desaysv.bugbenchmark; public class Sample {}\n", encoding="utf-8")
    patch = root / "ground-truth/patches/sample.patch"
    patch.parent.mkdir(parents=True, exist_ok=True)
    patch.write_text("fixture patch\n", encoding="utf-8")
    tests = root / "app/src/test/java/com/desaysv/bugbenchmark"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / "ContractVerificationUnitTest.java").write_text(
        "package com.desaysv.bugbenchmark; public class ContractVerificationUnitTest {\n"
        "  @Test public void verify001_mediaTrackOptionalAlbumNull() {}\n"
        "  @Test public void verify002_playlistActiveDurationBeforeSelect() {}\n"
        "  @Test public void verify003_userProfileBackupNull() {}\n"
        "}\n",
        encoding="utf-8",
    )
    (tests / "NegativeControlUnitTest.java").write_text(
        "package com.desaysv.bugbenchmark; public class NegativeControlUnitTest {\n"
        "  @Test public void neg22_normalMediaAndScheduleContracts() { String uri = \"content://fixture/table\"; }\n"
        "}\n",
        encoding="utf-8",
    )
    evidence = root / "verification/evidence/sample.log"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_bytes(b"stacktrace evidence\n")
    archive_index = root / "verification/evidence/archive-v1/index.json"
    archive_index.parent.mkdir(parents=True, exist_ok=True)
    archive_index.write_bytes(b'{"schema_version":"archive-v1"}\n')
    (root / "ev.log").write_text("stacktrace evidence\n", encoding="utf-8")


def _make_defect(
    defect_id: str,
    cls: str,
    method: str,
    exc: str = "NullPointerException",
    sig: str = "sig_a",
    category: str = "null_init",
    level: str = "L1",
    symptom: str = "crash",
    origin: str = "engineered",
    status: str = "VERIFIED",
    aff_sha: str = "sha_affected_v1",
    fix_sha: str = "sha_fixed_v1",
    reproduction_ref: str = "ContractVerificationUnitTest#verify001_mediaTrackOptionalAlbumNull",
) -> dict:
    attempts = 10 if level in {"L4", "L5"} else 3
    defect = {
        "defect_id": defect_id,
        "title": f"Defect {defect_id}",
        "category": category,
        "trigger_level": level,
        "symptom_type": symptom,
        "origin": origin,
        "source_ref": "internal-design" if origin == "engineered" else "https://example.invalid/issue/1",
        "license": "Apache-2.0",
        "affected_build": {"version": "1.0-benchmark", "apk_sha256": aff_sha},
        "fixed_build": {"version": "1.0-control", "apk_sha256": fix_sha},
        "location": {
            "class": cls,
            "method": method,
            "source_file": "app/src/benchmark/java/com/desaysv/bugbenchmark/Sample.java",
            "patch_file": "ground-truth/patches/sample.patch",
        },
        "contract": "Method returns valid result under documented preconditions.",
        "preconditions": ["Valid non-null arguments"],
        "trigger": {"summary": "Invoke method with boundary state"},
        "observation": {
            "expected_error_behavior": f"Raises {exc} or violates contract",
            "match_rules": {"exception_type": exc, "behavior_signature": sig},
        },
        "reproduction_ref": reproduction_ref,
        "negative_control_ref": "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts",
        "environment": {"min_sdk": 30, "verified_device_api": 34, "abi": "arm64-v8a"},
        "verification": {
            "attempts": attempts,
            "successes": 3,
            "control_clean_runs": 3,
            "evidence_kind": "RAW_ARCHIVE",
            "evidence_paths": ["verification/evidence/sample.log"],
            "evidence_sha256": {"verification/evidence/sample.log": EVIDENCE_HASH},
            "archive_index": "verification/evidence/archive-v1/index.json",
            "archive_index_sha256": ARCHIVE_INDEX_HASH,
            "verified_date": "2026-11-25",
        },
        "safety": "Isolated local process only",
        "recovery": "Clear app data",
        "status": status,
    }
    if origin.startswith("real_historical"):
        defect["source_locator"] = {"kind": "issue", "locator": "https://example.invalid/issue/1"}
    return defect


def _make_manifest(defects: list[dict] | None = None) -> dict:
    if defects is None:
        defects = [
            _make_defect("ABB-REG-001", "com.desaysv.bugbenchmark.media.MediaTrack", "formatDisplaySubtitle", "NullPointerException", "npe_album"),
            _make_defect(
                "ABB-REG-002",
                "com.desaysv.bugbenchmark.media.PlaylistManager",
                "getActiveTrackDurationMs",
                "NullPointerException",
                "npe_active",
                reproduction_ref="ContractVerificationUnitTest#verify002_playlistActiveDurationBeforeSelect",
            ),
            _make_defect(
                "ABB-REG-003",
                "com.desaysv.bugbenchmark.prefs.ConfigCodec",
                "decodeJsonNickname",
                "",
                "json_literal_null",
                category="parse_serialization",
                symptom="non_crash",
                reproduction_ref="ContractVerificationUnitTest#verify003_userProfileBackupNull",
            ),
        ]
    controls = [
        {
            "control_id": "ABB-NEG-001",
            "class": "com.desaysv.bugbenchmark.media.MediaTrack",
            "method": "<init>",
            "expected_exception": "IllegalArgumentException",
            "behavior_signature": "blank_track_id_rejected",
            "verification_ref": "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts",
        }
    ]
    coverage = {
        "ABB-NEG-001": {
            "defect_ids": [defect["defect_id"] for defect in defects],
            "standalone": False,
        }
    }
    return {
        "schema_version": "1.0",
        "benchmark_version": "regular-v1.0",
        "affected_build": {"version": "1.0-benchmark", "apk_sha256": "sha_affected_v1"},
        "fixed_build": {"version": "1.0-control", "apk_sha256": "sha_fixed_v1"},
        "negative_controls": controls,
        "negative_control_coverage": coverage,
        "defects": defects,
    }


def _make_run(**overrides: object) -> dict:
    run = {
        "run_id": "r1",
        "tool_name": "sut",
        "tool_version": "1.0",
        "benchmark_version": "regular-v1.0",
        "apk_sha256": "sha_affected_v1",
        "budget_seconds": 3600,
        "elapsed_seconds": 3600,
        "run_mode": "formal",
        "run_status": "COMPLETED",
        "stop_reason": "BUDGET_REACHED",
        "device_profile": copy.deepcopy(DEVICE),
        "diagnostic_complete": True,
        "findings": [],
        **PROTOCOL_RUN,
    }
    run.update(overrides)
    return run


def _make_protocol() -> dict:
    return {
        "protocol_version": "1.0",
        "benchmark_version": "regular-v1.0",
        "target_device": copy.deepcopy(DEVICE),
        "run_modes": {
            "smoke": {"budget_seconds": 900, "min_independent_runs": 1},
            "quick_compare": {"budget_seconds": 3600, "min_independent_runs": 5},
            "formal_compare": {"budget_seconds": 3600, "min_independent_runs": 10},
            "blind": {"budget_seconds": 3600, "min_independent_runs": 10},
            "diagnostic": {"budget_seconds": 3600, "min_independent_runs": 3},
        },
        "experiment_manifest": {
            "applicable_defect_ids": ["ABB-REG-001", "ABB-REG-002", "ABB-REG-003"],
            **PROTOCOL_RUN,
        },
    }


def _finding(finding_id: str = "f1", **overrides: object) -> dict:
    finding = {
        "finding_id": finding_id,
        "discovered_at_sec": 100,
        "target_class": "com.desaysv.bugbenchmark.media.MediaTrack",
        "target_method": "formatDisplaySubtitle",
        "symptom_kind": "crash",
        "exception_type": "NullPointerException",
        "message": "fixture failure",
        "behavior_signature": "npe_album",
        "evidence_paths": ["ev.log"],
        "reproduction_steps": ["call formatDisplaySubtitle"],
    }
    finding.update(overrides)
    return finding


class TestManifestValidation(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _write_strict_fixture(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_valid_manifest_passes(self) -> None:
        legacy = validate_manifest_data(_make_manifest())
        self.assertTrue(legacy.valid, legacy.errors)
        self.assertEqual(legacy.summary["verified_defects"], 3)
        strict = validate_manifest_data(_make_manifest(), base_dir=self.root, strict=True)
        self.assertTrue(strict.valid, strict.errors)

    def test_duplicate_defect_id_rejected(self) -> None:
        m = _make_manifest([
            _make_defect("ABB-REG-001", "A", "m1"),
            _make_defect("ABB-REG-001", "B", "m2"),
        ])
        res = validate_manifest_data(m)
        self.assertFalse(res.valid)
        self.assertTrue(any("duplicate defect_id" in e for e in res.errors))

    def test_missing_contract_and_evidence_rejected(self) -> None:
        d = _make_defect("ABB-REG-001", "A", "m1")
        d["contract"] = ""
        d["verification"]["evidence_paths"] = []
        res = validate_manifest_data(_make_manifest([d]))
        self.assertFalse(res.valid)
        self.assertTrue(any("contract" in e for e in res.errors))
        self.assertTrue(any("evidence_path" in e for e in res.errors))

    def test_same_affected_and_fixed_hash_rejected(self) -> None:
        m = _make_manifest()
        m["fixed_build"]["apk_sha256"] = m["affected_build"]["apk_sha256"]
        res = validate_manifest_data(m)
        self.assertFalse(res.valid)
        self.assertTrue(any("must differ" in e for e in res.errors))

    def test_l4_defect_requires_10_attempts(self) -> None:
        d = _make_defect("ABB-REG-044", "A", "m1", level="L4")
        d["verification"]["attempts"] = 3
        res = validate_manifest_data(_make_manifest([d]))
        self.assertFalse(res.valid)
        self.assertTrue(any(">= 10 attempts" in e for e in res.errors))

    def test_strict_rejects_nonexistent_and_escaping_paths(self) -> None:
        for field, value in (
            ("source_file", "app/src/benchmark/java/missing.java"),
            ("patch_file", "../outside.patch"),
        ):
            with self.subTest(field=field):
                manifest = _make_manifest()
                manifest["defects"][0]["location"][field] = value
                result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
                self.assertFalse(result.valid)
                self.assertTrue(any(f"location.{field}" in error for error in result.errors))

    def test_strict_rejects_nonexistent_test_method_and_duplicate_control(self) -> None:
        manifest = _make_manifest()
        manifest["defects"][0]["reproduction_ref"] = "ContractVerificationUnitTest#notDeclared"
        manifest["negative_controls"].append(copy.deepcopy(manifest["negative_controls"][0]))
        result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("does not refer to a declared test method" in error for error in result.errors))
        self.assertTrue(any("duplicate negative-control ID" in error for error in result.errors))

    def test_strict_requires_negative_control_verification_ref(self) -> None:
        manifest = _make_manifest()
        del manifest["negative_controls"][0]["verification_ref"]
        result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("verification_ref" in error for error in result.errors))

    def test_strict_rejects_wrong_evidence_hash_and_missing_archive(self) -> None:
        manifest = _make_manifest()
        manifest["defects"][0]["verification"]["evidence_sha256"]["verification/evidence/sample.log"] = "0" * 64
        result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("SHA-256 mismatch" in error for error in result.errors))

        manifest = _make_manifest()
        (self.root / "verification/evidence/sample.log").unlink()
        result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("evidence file invalid" in error for error in result.errors))

    def test_strict_archive_accepts_empty_log_with_matching_hash(self) -> None:
        manifest = _make_manifest()
        (self.root / "verification/evidence/sample.log").write_bytes(b"")
        empty_hash = hashlib.sha256(b"").hexdigest()
        for defect in manifest["defects"]:
            defect["verification"]["evidence_sha256"]["verification/evidence/sample.log"] = empty_hash
        result = validate_manifest_data(manifest, base_dir=self.root, strict=True)
        self.assertTrue(result.valid, result.errors)

    def test_strict_negative_control_coverage_rejects_deletion_and_rebinding(self) -> None:
        deleted = _make_manifest()
        deleted["negative_controls"] = []
        deleted["negative_control_coverage"] = {}
        result = validate_manifest_data(deleted, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("negative_control_ref does not match" in error for error in result.errors))

        rebound = _make_manifest()
        second = copy.deepcopy(rebound["negative_controls"][0])
        second["control_id"] = "ABB-NEG-002"
        second["verification_ref"] = "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"
        rebound["negative_controls"].append(second)
        rebound["negative_control_coverage"]["ABB-NEG-002"] = {"defect_ids": [], "standalone": True}
        rebound["defects"][0]["negative_control_ref"] = second["verification_ref"]
        result = validate_manifest_data(rebound, base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("binding mismatch" in error for error in result.errors))

    def test_strict_historical_source_requires_structured_locator(self) -> None:
        defect = _make_defect("ABB-REG-001", "A", "m", origin="real_historical_abstract")
        del defect["source_locator"]
        result = validate_manifest_data(_make_manifest([defect]), base_dir=self.root, strict=True)
        self.assertFalse(result.valid)
        self.assertTrue(any("source_locator" in error for error in result.errors))

    def test_existing_regular_and_prototype_pass_strict_after_migration(self) -> None:
        for name in ("regular-v1.1.json", "prototype-v0.1.json"):
            with self.subTest(manifest=name):
                result = validate_manifest_file(REPO_ROOT / "ground-truth" / name, strict=True)
                self.assertTrue(result.valid, result.errors)


class TestScoringAndRegressionRules(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _write_strict_fixture(self.root)
        self.truth_path = self.root / "truth.json"
        self.truth_path.write_text(json.dumps(_make_manifest()), encoding="utf-8")
        self.protocol_path = self.root / "protocol.json"
        self.protocol_path.write_text(json.dumps(_make_protocol()), encoding="utf-8")
        self.ev_file = self.root / "ev.log"
        self.ev_file.write_text("stacktrace evidence", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_run(self, name: str, payload: dict) -> Path:
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def _score(self, path: Path, **kwargs: object) -> dict:
        return score_run(path, self.truth_path, experiment_manifest=self.protocol_path, **kwargs)

    def _comparison_runs(self, count: int = 3) -> tuple[list[dict], list[dict]]:
        baseline: list[dict] = []
        candidate: list[dict] = []
        for idx in range(count):
            base_path = self._write_run(f"b{idx}.json", _make_run(run_id=f"b{idx}", findings=[_finding("bf")]))
            second = _finding(
                "cf2",
                discovered_at_sec=150,
                target_class="com.desaysv.bugbenchmark.media.PlaylistManager",
                target_method="getActiveTrackDurationMs",
                behavior_signature="npe_active",
            )
            cand_path = self._write_run(
                f"c{idx}.json",
                _make_run(run_id=f"c{idx}", findings=[_finding("cf"), second]),
            )
            baseline.append(self._score(base_path))
            candidate.append(self._score(cand_path))
        return baseline, candidate

    def test_structural_exception_match_uses_class_method_and_exception(self) -> None:
        path = self._write_run("structural.json", _make_run(findings=[{
            "finding_id": "f_struct",
            "discovered_at_sec": 10,
            "target_class": "com.desaysv.bugbenchmark.media.MediaTrack",
            "target_method": "formatDisplaySubtitle",
            "symptom_kind": "crash",
            "exception_type": "java.lang.NullPointerException",
            "behavior_signature": "java.lang.NullPointerException|formatDisplaySubtitle:()Ljava/lang/String;",
            "evidence_paths": ["ev.log"],
            "reproduction_steps": ["generic call"],
        }]))
        scored = self._score(path)
        self.assertEqual(scored["metrics"]["D"], 1)
        self.assertEqual(scored["private_details"]["detected_defect_ids"], ["ABB-REG-001"])

    def test_structural_exception_match_rejects_arbitrary_signature_suffix(self) -> None:
        path = self._write_run("structural_bad_sig.json", _make_run(findings=[{
            "finding_id": "f_bad_sig",
            "discovered_at_sec": 10,
            "target_class": "com.desaysv.bugbenchmark.media.MediaTrack",
            "target_method": "formatDisplaySubtitle",
            "symptom_kind": "crash",
            "exception_type": "java.lang.NullPointerException",
            "behavior_signature": "java.lang.NullPointerException|anything",
            "evidence_paths": ["ev.log"],
            "reproduction_steps": ["generic call"],
        }]))
        scored = self._score(path)
        self.assertEqual(scored["metrics"]["D"], 0)
        self.assertEqual(scored["metrics"]["U"], 1)

    def test_dedup_same_defect_and_separate_same_exception_different_defects(self) -> None:
        run_path = self._write_run("run1.json", _make_run(findings=[
            _finding("f1", discovered_at_sec=120),
            _finding("f2_dup", discovered_at_sec=240),
            _finding(
                "f3_other_npe",
                discovered_at_sec=300,
                target_class="com.desaysv.bugbenchmark.media.PlaylistManager",
                target_method="getActiveTrackDurationMs",
                behavior_signature="npe_active",
                evidence_paths=[],
                reproduction_steps=[],
                standalone_evidence_complete=False,
                stack_trace="java.lang.NullPointerException: fixture",
            ),
        ]))
        scored = self._score(run_path)
        metrics = scored["metrics"]
        self.assertEqual(metrics["N"], 3)
        self.assertEqual(metrics["D"], 2)
        self.assertEqual(metrics["E"], 1)
        self.assertEqual(metrics["valid_evidence_rate_pct"], 50.0)
        self.assertEqual(scored["private_details"]["time_to_first_discovery_sec"]["ABB-REG-001"], 120.0)
        self.assertEqual(scored["private_details"]["time_to_first_discovery_sec"]["ABB-REG-003"], "CENSORED_AT_BUDGET")
        self.assertEqual(scored["applicable_defect_ids_source"], "EXPERIMENT_MANIFEST")
        self.assertEqual(scored["protocol"]["seed_group"], PROTOCOL_RUN["seed_group"])

    def test_triggered_not_reported_not_counted_and_normal_rejection_is_fp(self) -> None:
        run_path = self._write_run("diag_run.json", _make_run(
            run_id="diag1",
            run_mode="diagnostic",
            diagnostic_events=[
                {"defect_id": "ABB-REG-001", "event_type": "REACHED"},
                {"defect_id": "ABB-REG-001", "event_type": "TRIGGERED"},
                {"defect_id": "ABB-REG-002", "event_type": "REACHED"},
            ],
            findings=[_finding(
                "fp1",
                discovered_at_sec=50,
                target_method="<init>",
                exception_type="IllegalArgumentException",
                behavior_signature="blank_track_id_rejected",
            )],
        ))
        scored = self._score(run_path)
        self.assertEqual(scored["metrics"]["D"], 0)
        self.assertEqual(scored["metrics"]["FP"], 1)
        self.assertEqual(scored["metrics"]["valid_evidence_rate_pct"], "N/A")
        self.assertEqual(scored["diagnostic_funnel"]["R"], 2)
        self.assertEqual(scored["diagnostic_funnel"]["T"], 1)
        self.assertEqual(scored["diagnostic_funnel"]["D_diag"], 0)

    def test_new_defect_does_not_change_n_or_d_and_unresolved_preserved(self) -> None:
        reviews_path = self.root / "reviews.json"
        reviews_path.write_text(json.dumps({
            "reviews": [{
                "finding_id": "f_new",
                "verdict": "NEW_DEFECT",
                "group_id": "NEW-001",
                "evidence_sufficient": True,
                "reason": "Confirmed genuine non-implanted bug",
            }]
        }), encoding="utf-8")
        run_path = self._write_run("new_run.json", _make_run(
            run_id="r_new",
            findings=[
                _finding("f_new", discovered_at_sec=10, target_class="X", target_method="y", symptom_kind="non_crash", evidence_paths=["ev.log"], reproduction_steps=["reviewed reproduction"]),
                _finding("f_unres", discovered_at_sec=20, target_class="Z", target_method="w", symptom_kind="non_crash", evidence_paths=["ev.log"], reproduction_steps=["unresolved reproduction"]),
            ],
        ))
        scored = self._score(run_path, reviews_path=reviews_path)
        metrics = scored["metrics"]
        self.assertEqual(metrics["N"], 3)
        self.assertEqual(metrics["D"], 0)
        self.assertEqual(metrics["TP"], 1)
        self.assertEqual(metrics["U"], 1)
        self.assertEqual(metrics["precision_pct"], 100.0)

    def test_zero_reports_no_divide_by_zero(self) -> None:
        run_path = self._write_run("empty.json", _make_run(run_id="r_empty", run_mode="smoke", budget_seconds=900, elapsed_seconds=900))
        scored = self._score(run_path)
        self.assertEqual(scored["metrics"]["D"], 0)
        self.assertEqual(scored["metrics"]["valid_evidence_rate_pct"], "N/A")
        self.assertEqual(scored["metrics"]["precision_pct"], "N/A")

    def test_missing_evidence_and_version_mismatch_rejected(self) -> None:
        bad_ev = self._write_run("bad_ev.json", _make_run(findings=[_finding(evidence_paths=["missing_file.log"])]))
        with self.assertRaisesRegex(ValueError, "Missing evidence file"):
            self._score(bad_ev, verify_evidence_files=True)

        bad_ver = self._write_run("bad_ver.json", _make_run(benchmark_version="regular-v2.0"))
        with self.assertRaisesRegex(ValueError, "benchmark_version mismatch"):
            self._score(bad_ver)

    def test_early_stop_vs_env_failure_classification(self) -> None:
        sut_crash = self._write_run("sut_crash.json", _make_run(
            run_id="r_crash",
            elapsed_seconds=400,
            run_status="SUT_CRASHED_ON_TARGET_DEFECT",
            stop_reason="Target OOM killed driver",
        ))
        env_fail = self._write_run("env_fail.json", _make_run(
            run_id="r_env",
            elapsed_seconds=100,
            run_status="ENV_FAILURE",
            stop_reason="ADB USB disconnect",
        ))
        self.assertEqual(self._score(sut_crash)["validity"], "VALID_SUT_EARLY_STOP")
        self.assertEqual(self._score(env_fail)["validity"], "INVALID_ENV_FAILURE")

    def test_tool_failure_is_distinct_from_target_defect_early_stop(self) -> None:
        tool_fail = self._write_run("tool_fail.json", {
            "run_id": "r_tool_fail",
            "run_mode": "smoke",
            "benchmark_version": "regular-v1.0",
            "apk_sha256": "sha_affected_v1",
            "budget_seconds": 3600,
            "elapsed_seconds": 100,
            "run_status": "TOOL_FAILED",
            "stop_reason": "Explorer parser exception",
            "findings": [],
        })
        scored = score_run(tool_fail, self.truth_path)
        self.assertEqual(scored["validity"], "INVALID_TOOL_FAILURE")

    def test_formal_scorer_rejects_unconsumed_budget(self) -> None:
        for elapsed, stop_reason in ((0.0, "BUDGET_REACHED"), (3600.0, "CALL_LIMIT_REACHED")):
            with self.subTest(elapsed=elapsed, stop_reason=stop_reason):
                path = self._write_run(
                    f"formal_budget_{elapsed}_{stop_reason}.json",
                    _make_run(elapsed_seconds=elapsed, stop_reason=stop_reason),
                )
                scored = self._score(path)
                self.assertEqual("INVALID_FORMAL_BUDGET", scored["validity"])

    def test_target_process_crash_is_invalid_without_claiming_target_defect(self) -> None:
        path = self._write_run("target_crash.json", _make_run(
            run_mode="smoke",
            run_status="TARGET_PROCESS_CRASH",
            budget_seconds=900,
            elapsed_seconds=100,
            findings=[],
        ))
        scored = self._score(path)
        self.assertEqual(scored["validity"], "INVALID_TARGET_PROCESS_CRASH")

    def test_compare_rejects_mismatched_protocol_and_detects_improvement(self) -> None:
        base_runs, cand_runs = self._comparison_runs(count=10)
        comparison = compare_versions(base_runs, cand_runs)
        self.assertTrue(comparison["compatible"])
        self.assertEqual(comparison["verdict"], "IMPROVED")

        cand_bad = [dict(cand_runs[0], budget_seconds=7200)]
        comparison = compare_versions(base_runs, cand_bad)
        self.assertFalse(comparison["compatible"])
        self.assertEqual(comparison["verdict"], "INVALID")

    def test_sanitized_report_contains_no_private_leakage(self) -> None:
        run_path = self._write_run("rep_run.json", _make_run(findings=[_finding(discovered_at_sec=50)]))
        scored = self._score(run_path)
        sanitized = sanitize_scored_run(scored)
        assert_no_leakage(json.dumps(sanitized))
        outputs = generate_experiment_reports([scored], self.root / "priv", self.root / "pub")
        pub_json = Path(outputs["public_json"]).read_text(encoding="utf-8")
        pub_md = Path(outputs["public_md"]).read_text(encoding="utf-8")
        assert_no_leakage(pub_json)
        assert_no_leakage(pub_md)
        self.assertNotIn("ABB-REG-001", pub_json)
        self.assertNotIn("MediaTrack", pub_md)

    def test_strict_adapter_rejects_zero_byte_evidence(self) -> None:
        (self.root / "empty.log").write_bytes(b"")
        payload = _make_run(findings=[_finding("f_zero", evidence_paths=["empty.log"])])
        path = self._write_run("zero_evidence.json", payload)
        _, errors = load_run_bundle(path, strict=True)
        self.assertTrue(any("empty" in error for error in errors))

    def test_strict_adapter_rejects_empty_self_reported_evidence(self) -> None:
        payload = _make_run(findings=[{
            "finding_id": "f_empty_evidence",
            "discovered_at_sec": 1,
            "target_class": "com.desaysv.bugbenchmark.media.MediaTrack",
            "target_method": "formatDisplaySubtitle",
            "symptom_kind": "crash",
            "behavior_signature": "npe_album",
            "evidence_paths": [],
            "reproduction_steps": ["call"],
            "standalone_evidence_complete": True,
        }])
        path = self._write_run("empty_evidence.json", payload)
        _, errors = load_run_bundle(path, strict=True)
        self.assertTrue(any("evidence_paths or inline" in error for error in errors))

    def test_strict_adapter_rejects_missing_sut_fields(self) -> None:
        for field in ("tool_name", "run_status", "diagnostic_complete"):
            with self.subTest(field=field):
                payload = _make_run()
                del payload[field]
                path = self._write_run(f"missing_{field}.json", payload)
                _, errors = load_run_bundle(path, strict=True)
                self.assertTrue(any(field in error for error in errors), errors)
                with self.assertRaisesRegex(ValueError, field):
                    self._score(path)

    def test_strict_adapter_accepts_diagnostic_session_events(self) -> None:
        payload = _make_run(
            run_mode="diagnostic",
            diagnostic_complete=True,
            diagnostic_events=[
                {"event_type": "SESSION_START"},
                {"event_type": "REACHED", "defect_id": "ABB-REG-001"},
                {"event_type": "SESSION_END"},
            ],
        )
        path = self._write_run("diagnostic_session.json", payload)
        _, errors = load_run_bundle(path, strict=True)
        self.assertEqual(errors, [])

    def test_diagnostic_io_error_never_produces_complete_funnel(self) -> None:
        path = self._write_run("diag_io.json", _make_run(
            run_mode="diagnostic",
            diagnostic_complete=True,
            diagnostic_events=[
                {"event_type": "SESSION_START"},
                {"event_type": "IO_ERROR"},
                {"event_type": "SESSION_END"},
            ],
        ))
        scored = self._score(path)
        funnel = scored["diagnostic_funnel"]
        self.assertEqual(funnel["observability_status"], "INCOMPLETE")
        self.assertEqual(funnel["R"], "UNKNOWN")
        self.assertEqual(funnel["T"], "UNKNOWN")

    def test_diagnostic_session_pair_allows_complete_funnel(self) -> None:
        path = self._write_run("diag_session.json", _make_run(
            run_mode="diagnostic",
            diagnostic_complete=True,
            diagnostic_events=[
                {"event_type": "SESSION_START"},
                {"event_type": "REACHED", "defect_id": "ABB-REG-001"},
                {"event_type": "SESSION_END"},
            ],
        ))
        scored = self._score(path)
        funnel = scored["diagnostic_funnel"]
        self.assertEqual(funnel["observability_status"], "COMPLETE")
        self.assertEqual(funnel["R"], 1)

    def test_diagnostic_unobservable_defects_are_unknown(self) -> None:
        manifest = _make_manifest()
        manifest["diagnostic_observable_defect_ids"] = ["ABB-REG-001"]
        self.truth_path.write_text(json.dumps(manifest), encoding="utf-8")
        path = self._write_run("diag_unobservable.json", _make_run(
            run_mode="diagnostic",
            diagnostic_complete=True,
            diagnostic_events=[
                {"event_type": "SESSION_START"},
                {"event_type": "REACHED", "defect_id": "ABB-REG-001"},
                {"event_type": "SESSION_END"},
            ],
            findings=[],
        ))
        scored = self._score(path)
        funnel = scored["diagnostic_funnel"]
        self.assertEqual("PARTIAL_UNKNOWN", funnel["observability_status"])
        self.assertEqual("UNKNOWN", funnel["R"])
        self.assertEqual(["ABB-REG-002", "ABB-REG-003"], funnel["unknown_ids"])

    def test_detection_without_probe_on_unsupported_defect_is_not_a_trigger_conflict(self) -> None:
        manifest = _make_manifest()
        manifest["diagnostic_observable_defect_ids"] = ["ABB-REG-001"]
        self.truth_path.write_text(json.dumps(manifest), encoding="utf-8")
        finding = _finding(
            target_class="com.desaysv.bugbenchmark.media.PlaylistManager",
            target_method="getActiveTrackDurationMs",
            behavior_signature="npe_active",
        )
        path = self._write_run("diag_unsupported_detected.json", _make_run(
            run_mode="diagnostic",
            diagnostic_complete=True,
            diagnostic_events=[
                {"event_type": "SESSION_START"},
                {"event_type": "REACHED", "defect_id": "ABB-REG-001"},
                {"event_type": "SESSION_END"},
            ],
            findings=[finding],
        ))
        funnel = self._score(path)["diagnostic_funnel"]
        self.assertEqual("PARTIAL_UNKNOWN", funnel["observability_status"])
        self.assertEqual([], funnel["conflicts"])
        self.assertEqual(["ABB-REG-002"], funnel["unobservable_detected_ids"])

    def test_legacy_adapter_retains_defaults_for_old_samples(self) -> None:
        path = self._write_run("legacy.json", {"benchmark_version": "regular-v1.0", "findings": []})
        run, errors = load_run_bundle(path, strict=False)
        self.assertEqual(errors, [])
        self.assertEqual(run.tool_name, "unknown-tool")
        self.assertEqual(run.run_status, "COMPLETED")
        self.assertTrue(run.diagnostic_complete)

    def test_skip_evidence_flag_cannot_bypass_truth_archive(self) -> None:
        manifest = _make_manifest()
        manifest["defects"][0]["verification"]["evidence_sha256"]["verification/evidence/sample.log"] = "0" * 64
        self.truth_path.write_text(json.dumps(manifest), encoding="utf-8")
        run_path = self._write_run("skip.json", _make_run())
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self._score(run_path, verify_evidence_files=False)

    def test_skip_evidence_flag_cannot_bypass_strict_finding_evidence(self) -> None:
        path = self._write_run("skip_finding.json", _make_run(findings=[_finding(evidence_paths=["missing.log"])]))
        with self.assertRaisesRegex(ValueError, "Missing evidence file"):
            self._score(path, verify_evidence_files=False)

    def test_sut_cannot_shrink_frozen_denominator(self) -> None:
        path = self._write_run("shrunk.json", _make_run(applicable_defect_ids=["ABB-REG-001"]))
        with self.assertRaisesRegex(ValueError, "cannot alter the scoring denominator"):
            self._score(path)
        full_path = self._write_run("full.json", _make_run(applicable_defect_ids=["ABB-REG-001", "ABB-REG-002", "ABB-REG-003"]))
        self.assertEqual(self._score(full_path)["metrics"]["N"], 3)

    def test_strict_external_negative_controls_are_validated(self) -> None:
        controls_path = self.root / "controls.json"
        controls_path.write_text(json.dumps({"controls": [{"control_id": "N1"}]}), encoding="utf-8")
        run_path = self._write_run("external_controls.json", _make_run())
        with self.assertRaisesRegex(ValueError, "verification_ref"):
            self._score(run_path, negative_controls_path=controls_path)

    def test_strict_modes_require_experiment_manifest(self) -> None:
        for mode in ("formal", "blind", "diagnostic"):
            with self.subTest(mode=mode):
                path = self._write_run(f"no_protocol_{mode}.json", _make_run(run_mode=mode, diagnostic_events=[]))
                with self.assertRaisesRegex(ValueError, "experiment-manifest"):
                    score_run(path, self.truth_path)

    def test_scorer_rejects_protocol_device_and_seed_mismatches(self) -> None:
        mutations = {
            "protocol_version": "9.9",
            "seed_group": "other-seed",
            "initial_state_hash": "3" * 64,
            "run_order_rule": "other-order",
            "config_hash": "4" * 64,
        }
        for field, value in mutations.items():
            with self.subTest(field=field):
                path = self._write_run(f"mismatch_{field}.json", _make_run(**{field: value}))
                with self.assertRaisesRegex(ValueError, field):
                    self._score(path)
        for field, value in (("model", "OtherDevice"), ("fingerprint", "other/fingerprint")):
            with self.subTest(device_field=field):
                device = copy.deepcopy(DEVICE)
                device[field] = value
                path = self._write_run(f"mismatch_device_{field}.json", _make_run(device_profile=device))
                with self.assertRaisesRegex(ValueError, field):
                    self._score(path)

    def test_comparator_rejects_protocol_device_and_seed_mismatches(self) -> None:
        baseline, candidate = self._comparison_runs()
        mutations = {
            "protocol_version": "9.9",
            "seed_group": "other-seed",
            "initial_state_hash": "3" * 64,
            "run_order_rule": "other-order",
            "config_hash": "4" * 64,
        }
        for field, value in mutations.items():
            with self.subTest(field=field):
                changed = copy.deepcopy(candidate)
                changed[0]["protocol"][field] = value
                result = compare_versions(baseline, changed)
                self.assertEqual(result["verdict"], "INVALID")
                self.assertTrue(any(field in reason for reason in result["incompatibility_reasons"]))
        for field, value in (("model", "OtherDevice"), ("fingerprint", "other/fingerprint")):
            with self.subTest(device_field=field):
                changed = copy.deepcopy(candidate)
                changed[0]["device_profile"][field] = value
                result = compare_versions(baseline, changed)
                self.assertEqual(result["verdict"], "INVALID")
                self.assertTrue(any(field in reason for reason in result["incompatibility_reasons"]))

    def test_mode_minimum_runs_are_not_default_three(self) -> None:
        self.assertEqual(
            {mode: minimum_runs_for_mode(mode) for mode in ("formal", "blind", "quick", "diagnostic", "smoke")},
            {"formal": 10, "blind": 10, "quick": 5, "diagnostic": 3, "smoke": 1},
        )
        baseline, candidate = self._comparison_runs(count=3)
        result = compare_versions(baseline, candidate)
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertEqual(result["status"], "OPEN")
        self.assertEqual(result["minimum_runs_required"], 10)
        self.assertEqual(result["minimum_valid_runs"], 3)

    def test_explicit_min_runs_cannot_lower_formal_requirement(self) -> None:
        baseline, candidate = self._comparison_runs(count=3)
        result = compare_versions(baseline, candidate, min_runs_for_verdict=1)
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertEqual(result["minimum_runs_required"], 10)

    def test_repository_protocol_keeps_budgets_and_lists_frozen_denominator(self) -> None:
        protocol = json.loads((REPO_ROOT / "experiments/protocol-v1.1.json").read_text(encoding="utf-8"))
        self.assertEqual(protocol["run_modes"]["smoke"]["budget_seconds"], 900)
        self.assertEqual(protocol["run_modes"]["formal_compare"]["budget_seconds"], 28800)
        self.assertEqual(protocol["run_modes"]["formal_compare"]["min_independent_runs"], 10)
        self.assertEqual(len(protocol["experiment_manifest"]["applicable_defect_ids"]), 100)
        for field in ("seed_group", "initial_state_hash", "run_order_rule", "config_hash"):
            self.assertIn(field, protocol["experiment_manifest"])

    def test_oracle_tier_breakdown_and_sanitization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_strict_fixture(root)
            manifest = _make_manifest()
            manifest["defects"][0]["oracle_tier"] = "crash_or_hang"
            manifest["defects"][1]["oracle_tier"] = "crash_or_hang"
            manifest["defects"][2]["oracle_tier"] = "universal_contract"
            truth_path = root / "ground-truth/regular-v1.0.json"
            truth_path.parent.mkdir(parents=True, exist_ok=True)
            truth_path.write_text(json.dumps(manifest), encoding="utf-8")
            run_payload = {
                "run_id": "oracle-tier-run",
                "tool_name": "DemoTool",
                "tool_version": "1.0",
                "benchmark_version": "regular-v1.0",
                "apk_sha256": "sha_affected_v1",
                "run_mode": "smoke",
                "run_status": "COMPLETED",
                "stop_reason": "BUDGET_REACHED",
                "budget_seconds": 900,
                "elapsed_seconds": 900,
                "device_profile": DEVICE,
                "findings": [
                    {
                        "finding_id": "f-1",
                        "discovered_at_sec": 12.0,
                        "target_class": "com.desaysv.bugbenchmark.media.MediaTrack",
                        "target_method": "formatDisplaySubtitle",
                        "exception_type": "NullPointerException",
                        "behavior_signature": "npe_album",
                        "evidence_files": ["ev.log"],
                        "reproducible": True,
                    }
                ],
            }
            run_path = root / "run.json"
            run_path.write_text(json.dumps(run_payload), encoding="utf-8")
            scored = score_run(run_path, truth_path, strict=False)
            self.assertIn("oracle_tier", scored["breakdowns"])
            self.assertEqual(scored["breakdowns"]["oracle_tier"]["crash_or_hang"]["detected"], 1)
            self.assertEqual(scored["breakdowns"]["oracle_tier"]["crash_or_hang"]["total"], 2)
            self.assertEqual(scored["breakdowns"]["oracle_tier"]["universal_contract"]["detected"], 0)
            sanitized = sanitize_scored_run(scored, min_bucket_size=2)
            self.assertEqual(sanitized["breakdowns"]["oracle_tier"]["crash_or_hang"]["rate_pct"], 50.0)
            self.assertTrue(sanitized["breakdowns"]["oracle_tier"]["universal_contract"]["suppressed"])


if __name__ == "__main__":
    unittest.main()
