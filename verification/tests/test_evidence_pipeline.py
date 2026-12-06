"""archive-v1 归档、严格复用和真值状态推导的纯 Python 回归测试。"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verification.evidence_archive import (  # noqa: E402
    ArchiveError,
    archive_root,
    archive_run,
    find_reusable_run,
    load_index,
    load_validated_runs,
    register_legacy_assets,
)
from verification.run_paired_verification import sha256_file  # noqa: E402

MANIFEST_PATH = ROOT / "ground-truth" / "build_manifests.py"
SPEC = importlib.util.spec_from_file_location("abb_build_manifests", MANIFEST_PATH)
assert SPEC and SPEC.loader
manifests = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manifests)

SERIAL = "68a077ab"
DEVICE = {"serial": SERIAL, "api": "34", "fingerprint": "fake/device:14", "available": True}


def write_xml(path: Path, cases: list[tuple[str, str, str, str]]) -> None:
    """cases 元素为 classname、name、status、detail。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    suite = ET.Element("testsuite", {"name": "fake", "tests": str(len(cases))})
    for classname, name, status, detail in cases:
        case = ET.SubElement(suite, "testcase", {"classname": classname, "name": name, "time": "0.001"})
        if status in {"FAILED", "ERROR"}:
            tag = "failure" if status == "FAILED" else "error"
            node = ET.SubElement(case, tag, {"message": detail})
            node.text = detail
        elif status == "SKIPPED":
            ET.SubElement(case, "skipped", {"message": detail})
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)


class EvidencePipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.evidence = self.root / "verification" / "evidence"
        self.gt = self.root / "ground-truth"
        self.bench_apk = self.root / "app/build/outputs/apk/benchmark/debug/app-benchmark-debug.apk"
        self.control_apk = self.root / "app/build/outputs/apk/control/debug/app-control-debug.apk"
        self.bench_apk.parent.mkdir(parents=True)
        self.control_apk.parent.mkdir(parents=True)
        self.bench_apk.write_bytes(b"fake benchmark apk")
        self.control_apk.write_bytes(b"fake control apk")
        self.spec = manifests.DEFECT_SPECS[0]
        self.repro = self.spec[17]
        self.negative = self.spec[18]

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _archive(
        self,
        flavor: str,
        index: int,
        *,
        kind: str = "paired",
        benchmark_status: str = "FAILED",
        benchmark_name: str | None = None,
        detail: str = "java.lang.NullPointerException: fake null album",
        trial: int | None = None,
        spec: tuple | None = None,
    ) -> dict:
        spec = spec or self.spec
        repro_ref = spec[17]
        negative_ref = spec[18]
        source = self.root / "generated" / f"{flavor}-{kind}-{index}-{trial}-{repro_ref.split('#')[-1]}"
        jvm_dir = source / "jvm"
        android_dir = source / "android"
        repro_key = repro_ref
        if benchmark_name:
            classname, _ = repro_key.split("#", 1)
            repro_key = f"{classname}#{benchmark_name}"
        if flavor == "control":
            repro_class, repro_name = manifests._full_test_key(repro_ref).split("#", 1)
            negative_class, negative_name = manifests._full_test_key(negative_ref).split("#", 1)
            jvm_cases = [(repro_class, repro_name, "PASSED", "")]
            jvm_cases.append((negative_class, negative_name, "PASSED", ""))
            write_xml(jvm_dir / "TEST-jvm.xml", jvm_cases)
            write_xml(
                android_dir / "TEST-android.xml",
                [
                    ("com.desaysv.bugbenchmark.AndroidContractVerificationInstrumentedTest", "fakeContract", "PASSED", ""),
                    ("com.desaysv.bugbenchmark.NegativeControlInstrumentedTest", "fakeNegative", "PASSED", ""),
                ],
            )
        else:
            classname, name = manifests._full_test_key(repro_key).split("#", 1)
            write_xml(jvm_dir / "TEST-jvm.xml", [(classname, name, benchmark_status, detail)])
            write_xml(
                android_dir / "TEST-android.xml",
                [("com.desaysv.bugbenchmark.AndroidContractVerificationInstrumentedTest", "fakeContract", "PASSED", "")],
            )
        return archive_run(
            evidence_dir=self.evidence,
            repo_root=self.root,
            sha256_file=sha256_file,
            flavor=flavor,
            kind=kind,
            command=["fake-gradle", f":app:test{flavor.capitalize()}DebugUnitTest"],
            stdout="fake stdout\n",
            stderr="fake stderr\n",
            exit_codes=[0 if flavor == "control" else 1],
            device=DEVICE,
            apk_path=self.control_apk if flavor == "control" else self.bench_apk,
            config={"flavor": flavor, "kind": kind, "run_index": index, "trial_index": trial, "test_method": repro_ref.split("#", 1)[-1]},
            source_xml_dirs={"jvm": jvm_dir, "android": android_dir},
            run_index=index if kind == "paired" else None,
            trial_index=trial,
            expected_outcome="GREEN" if flavor == "control" else "RED",
        )

    def _paired_runs(
        self,
        *,
        benchmark_status: str = "FAILED",
        benchmark_name: str | None = None,
        detail: str = "java.lang.NullPointerException: fake null album",
        spec: tuple | None = None,
    ) -> None:
        for index in (1, 2, 3):
            self._archive("control", index, spec=spec)
            self._archive("benchmark", index, benchmark_status=benchmark_status, benchmark_name=benchmark_name, detail=detail, spec=spec)

    def _build(self, spec: tuple | None = None):
        return manifests.build_manifests(
            root=self.root,
            evidence_dir=self.evidence,
            gt_dir=self.gt,
            defect_specs=[spec or self.spec],
            prototype_nums={1},
        )

    def _regular_defect(self) -> dict:
        return json.loads((self.gt / "regular-v1.1.json").read_text(encoding="utf-8"))["defects"][0]

    def test_complete_archive_generates_verified_and_hashes_every_evidence_file(self) -> None:
        self._paired_runs()
        index = load_index(self.evidence)
        self.assertEqual(index["schema_version"], "archive-v1")
        self.assertEqual(index["evidence_kind"], "RAW_ARCHIVE")
        self.assertEqual(len(index["runs"]), 6)
        self.assertEqual(len({run["path"] for run in index["runs"]}), 6)
        self.assertTrue(index["artifacts"])
        for run in index["runs"]:
            run_dir = archive_root(self.evidence) / run["path"]
            for name in ("command.json", "stdout.log", "stderr.log", "exit_code.json", "device.json", "apk.sha256", "config.sha256"):
                self.assertTrue((run_dir / name).is_file(), name)
            self.assertTrue(run["xml_paths"])
            if run["flavor"] == "benchmark":
                exit_data = json.loads((run_dir / "exit_code.json").read_text(encoding="utf-8"))
                self.assertEqual(exit_data["exit_codes"], [1])
                self.assertFalse(exit_data["script_error"])

        summary = self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["status"], "VERIFIED")
        verification = defect["verification"]
        self.assertEqual((verification["attempts"], verification["successes"], verification["control_clean_runs"]), (3, 3, 3))
        self.assertEqual(verification["evidence_kind"], "RAW_ARCHIVE")
        self.assertEqual(set(verification["evidence_paths"]), set(verification["evidence_sha256"]))
        self.assertTrue(verification["verified_date"])
        for relative, digest in verification["evidence_sha256"].items():
            self.assertEqual(sha256_file(self.root / relative), digest)
        self.assertEqual(summary["verified_count"], 1)

    def test_missing_xml_is_not_verified(self) -> None:
        self._paired_runs()
        index = load_index(self.evidence)
        run = index["runs"][3]
        xml_relative = run["xml_paths"][0]
        (archive_root(self.evidence) / run["path"] / xml_relative).unlink()
        self._build()
        defect = self._regular_defect()
        self.assertNotEqual(defect["status"], "VERIFIED")
        self.assertEqual(defect["verification"]["attempts"], 2)

    def test_wrong_hash_is_not_verified(self) -> None:
        self._paired_runs()
        index = load_index(self.evidence)
        run = index["runs"][3]
        xml_path = archive_root(self.evidence) / run["path"] / run["xml_paths"][0]
        xml_path.write_bytes(xml_path.read_bytes() + b"\n")
        self._build()
        defect = self._regular_defect()
        self.assertNotEqual(defect["status"], "VERIFIED")
        self.assertEqual(defect["verification"]["attempts"], 2)

    def test_wrong_test_key_is_open(self) -> None:
        self._paired_runs(benchmark_name="verify001_wrongName")
        self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["status"], "OPEN")
        self.assertEqual(defect["verification"]["attempts"], 0)
        self.assertEqual(defect["verification"]["missing_test_key_observations"], 3)

    def test_l4_requires_ten_attempts(self) -> None:
        spec = manifests.DEFECT_SPECS[35]
        detail = "org.junit.AssertionError: budget exceeded"
        self._paired_runs(spec=spec, detail=detail)
        for trial in range(4, 10):
            self._archive("benchmark", 0, kind="repeatability_jvm", trial=trial, detail=detail, spec=spec)
        self._build(spec)
        defect = self._regular_defect()
        self.assertEqual(defect["verification"]["attempts"], 9)
        self.assertEqual(defect["verification"]["minimum_attempts"], 10)
        self.assertEqual(defect["status"], "QUARANTINED")

    def test_successes_below_three_is_quarantined(self) -> None:
        for index in (1, 2, 3):
            self._archive("control", index)
            self._archive("benchmark", index, benchmark_status="PASSED" if index == 3 else "FAILED")
        self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["verification"]["successes"], 2)
        self.assertEqual(defect["status"], "QUARANTINED")

    def test_wrong_failure_cause_is_quarantined(self) -> None:
        for index in (1, 2, 3):
            self._archive("control", index)
            self._archive("benchmark", index)
        self._archive("benchmark", 4, detail="java.lang.IllegalArgumentException: wrong cause")
        self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["verification"]["successes"], 3)
        self.assertEqual(defect["verification"]["cause_mismatches"], 1)
        self.assertEqual(defect["status"], "QUARANTINED")

    def test_no_raw_archive_preserves_existing_frozen_manifests(self) -> None:
        self.gt.mkdir(parents=True)
        regular = self.gt / "regular-v1.1.json"
        prototype = self.gt / "prototype-v0.1.json"
        regular.write_text("old regular", encoding="utf-8")
        prototype.write_text("old prototype", encoding="utf-8")
        with self.assertRaises(ArchiveError):
            self._build()
        self.assertEqual(regular.read_text(encoding="utf-8"), "old regular")
        self.assertEqual(prototype.read_text(encoding="utf-8"), "old prototype")

    def test_legacy_json_is_registered_without_claiming_raw_xml(self) -> None:
        legacy = self.evidence / "old-summary.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text('{"attempts": 3}', encoding="utf-8")
        before = legacy.read_bytes()
        register_legacy_assets(self.evidence, self.root)
        index = load_index(self.evidence)
        entry = next(item for item in index["legacy_aggregates"] if item["path"].endswith("old-summary.json"))
        self.assertEqual(entry["evidence_kind"], "LEGACY_AGGREGATE")
        self.assertEqual(entry["sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(legacy.read_bytes(), before)

    def test_historical_issue_locator_is_preserved(self) -> None:
        self.gt.mkdir(parents=True)
        (self.gt / "source-provenance-v1.0.json").write_text(json.dumps({
            "candidates": [{
                "defect_id": "ABB-REG-001",
                "source_kind": "historical_issue",
                "locator": "ISSUE-123",
                "url": "https://example.invalid/ISSUE-123",
                "license": "Apache-2.0",
                "verification_status": "verified",
            }]
        }), encoding="utf-8")
        self._paired_runs()
        self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["origin"], "real_historical_abstract")
        self.assertEqual(defect["source_locator"]["kind"], "issue")
        self.assertEqual(defect["source_locator"]["locator"], "ISSUE-123")

    def test_official_contract_is_not_counted_as_historical_defect(self) -> None:
        self.gt.mkdir(parents=True)
        (self.gt / "source-provenance-v1.0.json").write_text(json.dumps({
            "candidates": [{
                "defect_id": "ABB-REG-001",
                "source_kind": "official_documentation",
                "locator": "API contract",
                "url": "https://example.invalid/docs",
                "license": "Apache-2.0",
                "verification_status": "verified",
            }]
        }), encoding="utf-8")
        self._paired_runs()
        self._build()
        defect = self._regular_defect()
        self.assertEqual(defect["origin"], "engineered")
        self.assertNotIn("source_locator", defect)
        self.assertEqual(defect["mechanism_reference"], self.spec[8])

    def test_reuse_requires_matching_hash_and_config(self) -> None:
        run = self._archive("control", 1)
        config = run["config"]
        from verification.evidence_archive import config_sha256

        arguments = {
            "evidence_dir": self.evidence,
            "repo_root": self.root,
            "sha256_file": sha256_file,
            "flavor": "control",
            "kind": "paired",
            "run_index": 1,
            "trial_index": None,
            "apk_sha256": sha256_file(self.control_apk),
            "expected_config_sha256": config_sha256(config),
            "device_serial": SERIAL,
        }
        self.assertEqual(find_reusable_run(**arguments)["run_id"], run["run_id"])
        wrong_config = {**arguments, "expected_config_sha256": "0" * 64}
        self.assertIsNone(find_reusable_run(**wrong_config))
        xml_path = archive_root(self.evidence) / run["path"] / run["xml_paths"][0]
        xml_path.write_bytes(xml_path.read_bytes() + b"\n")
        self.assertIsNone(find_reusable_run(**arguments))
        valid, invalid = load_validated_runs(self.evidence, self.root, sha256_file)
        self.assertEqual(valid, [])
        self.assertTrue(invalid)


if __name__ == "__main__":
    unittest.main()
