from __future__ import annotations

import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from evaluator.adapters import load_run_bundle  # noqa: E402
from tools import reference_explorer as explorer  # noqa: E402


def minimal_dex() -> bytes:
    data = bytearray(116)
    data[:8] = b"dex\n035\0"
    struct.pack_into("<II", data, 32, len(data), 112)
    struct.pack_into("<I", data, 40, 0x12345678)
    struct.pack_into("<I", data, 52, 112)
    struct.pack_into("<I", data, 108, 112)
    return bytes(data)


def write_apk(path: Path, dex: bytes | None = None, *, extra: bool = False) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("AndroidManifest.xml", b"<manifest/>")
        archive.writestr("classes.dex", minimal_dex() if dex is None else dex)
        if extra:
            archive.writestr("classes2.dex", minimal_dex())


def valid_config(**changes):
    config = {
        "package_prefixes": ["com.example.business"],
        "target_package": "com.example.business",
        "method_patterns": [".*"],
        "seed": 7,
        "max_calls": 10,
        "max_depth": 2,
        "budget_seconds": 10,
        "safe_mode": True,
    }
    config.update(changes)
    return config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "config.json"

    def tearDown(self):
        self.temp.cleanup()

    def load(self, value):
        self.path.write_text(json.dumps(value), encoding="utf-8")
        return explorer.load_config(self.path)

    def test_accepts_only_generic_fields(self):
        config = self.load(valid_config())
        self.assertEqual(config["seed"], 7)
        self.assertTrue(config["safe_mode"])

    def test_rejects_answer_fields_recursively(self):
        for key in ("truth", "ground_truth", "defect_id", "answer", "verification", "expected_output", "oracle"):
            with self.subTest(key=key), self.assertRaises(explorer.ExplorerError):
                self.load({"package_prefixes": ["com.example"], "nested": {key: "x"}})

    def test_rejects_answer_values_and_unknown_fields(self):
        with self.assertRaises(explorer.ExplorerError):
            self.load(valid_config(method_patterns=["ground_truth"]))
        with self.assertRaises(explorer.ExplorerError):
            self.load(valid_config(per_defect={}))

    def test_rejects_duplicate_keys(self):
        self.path.write_text('{"package_prefixes":["a"],"package_prefixes":["b"]}', encoding="utf-8")
        with self.assertRaises(explorer.ExplorerError):
            explorer.load_config(self.path)

    def test_rejects_wrong_types_and_limits(self):
        for changes in (
            {"seed": True}, {"seed": 2**63}, {"max_calls": 0}, {"max_depth": 17},
            {"budget_seconds": float("nan")}, {"budget_seconds": 0}, {"safe_mode": "true"},
            {"package_prefixes": []}, {"method_patterns": ["["]},
        ):
            with self.subTest(changes=changes), self.assertRaises(explorer.ExplorerError):
                self.load(valid_config(**changes))

    def test_example_config_is_valid(self):
        config = explorer.load_config(ROOT / "tools" / "reference_explorer_config.example.json")
        self.assertEqual(config["package_prefixes"], ["com.desaysv.bugbenchmark"])


class ApkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "target.apk"

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_multidex_hashes(self):
        write_apk(self.path, extra=True)
        info = explorer.validate_apk(self.path)
        self.assertEqual(info["apk_sha256"], explorer.sha256_file(self.path))
        self.assertEqual([record["entry"] for record in info["dex_files"]], ["classes.dex", "classes2.dex"])
        self.assertTrue(all(record["zip_crc_verified"] for record in info["dex_files"]))

    def test_repository_apk_dex_tables_are_valid(self):
        info = explorer.validate_apk(ROOT / "dist/public/pockethub-regular-v1.1.apk")
        self.assertGreaterEqual(len(info["dex_files"]), 1)
        self.assertEqual(info["apk_sha256"], explorer.sha256_file(ROOT / "dist/public/pockethub-regular-v1.1.apk"))

    def test_bad_apk_fails_closed(self):
        for data in (b"not a zip", b"PK\x03\x04truncated"):
            self.path.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(explorer.ExplorerError):
                explorer.validate_apk(self.path)

    def test_zip_without_dex_is_rejected(self):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("AndroidManifest.xml", b"manifest")
        with self.assertRaisesRegex(explorer.ExplorerError, "no classes.dex"):
            explorer.validate_apk(self.path)

    def test_truncated_dex_header_is_rejected(self):
        for length in (0, 4, 111):
            write_apk(self.path, minimal_dex()[:length])
            with self.subTest(length=length), self.assertRaises(explorer.ExplorerError):
                explorer.validate_apk(self.path)

    def test_declared_size_and_table_bounds_are_checked(self):
        mutations = ((32, 0xFFFFFFFF), (36, 111), (52, 0xFFFFFFFF), (56, 1), (88, 1))
        for offset, value in mutations:
            data = bytearray(minimal_dex())
            struct.pack_into("<I", data, offset, value)
            write_apk(self.path, bytes(data))
            with self.subTest(offset=offset, value=value), self.assertRaises(explorer.ExplorerError):
                explorer.validate_apk(self.path)

    def test_dex_table_offset_is_checked(self):
        data = bytearray(minimal_dex())
        struct.pack_into("<II", data, 56, 1, 112)
        write_apk(self.path, bytes(data))
        with self.assertRaisesRegex(explorer.ExplorerError, "string_ids"):
            explorer.validate_apk(self.path)

    def test_duplicate_dex_names_are_rejected(self):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("classes.dex", minimal_dex())
            archive.writestr("classes.dex", minimal_dex())
        with self.assertRaises(explorer.ExplorerError):
            explorer.validate_apk(self.path)

    def test_crc_failure_is_rejected(self):
        write_apk(self.path)
        data = bytearray(self.path.read_bytes())
        offset = data.index(b"deflate") if b"deflate" in data else data.index(b"classes.dex")
        data[offset + 10] ^= 0xFF
        self.path.write_bytes(data)
        with self.assertRaises(explorer.ExplorerError):
            explorer.validate_apk(self.path)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.apk = self.root / "target.apk"
        write_apk(self.apk)
        self.info = explorer.validate_apk(self.apk)
        self.config = valid_config()
        self.events = [
            {"evidence_kind": "STATIC_ONLY", "class": "com.example.Business", "runtime_covered": False},
            {"evidence_kind": "RUNTIME", "outcome": "RETURNED", "target_method": "ok", "call_index": 1},
            {"evidence_kind": "RUNTIME", "outcome": "EXCEPTION", "target_method": "parse",
             "target_class": "com.example.Business", "exception_type": "java.lang.NumberFormatException",
             "message": "bad input", "descriptor": "parse:(Ljava/lang/String;)I", "call_index": 2,
             "elapsed_ms": 25, "sequence_index": 0, "arguments": ["x"], "stack_trace": "raw trace"},
            {"evidence_kind": "RUNTIME", "outcome": "TIMEOUT", "target_method": "wait",
             "target_class": "com.example.Business", "exception_type": "java.util.concurrent.TimeoutException",
             "descriptor": "wait:()V", "call_index": 3, "elapsed_ms": 800, "sequence_index": 0,
             "arguments": []},
        ]

    def tearDown(self):
        self.temp.cleanup()

    def convert(self, evidence_dir=None):
        return explorer.convert_report(
            "run-test", {"complete": True}, self.events, self.info, self.config, 10.0, 1.25,
            {"ro.product.model": "Test Device", "ro.build.fingerprint": "test/device"}, "serial-1",
            "COMPLETED", "CALL_LIMIT_REACHED", "a" * 64, self.apk, self.apk, evidence_dir,
        )

    def test_conversion_is_adapter_readable(self):
        run = self.convert()
        path = self.root / "run.json"
        path.write_text(json.dumps(run), encoding="utf-8")
        for evidence in run["findings"][0]["evidence_paths"]:
            file = self.root / evidence
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("raw evidence", encoding="utf-8")
        normalized, errors = load_run_bundle(path)
        self.assertEqual(errors, [])
        self.assertEqual(normalized.tool_name, "ReferenceExplorer")
        self.assertEqual(normalized.apk_sha256, self.info["apk_sha256"])
        self.assertEqual(len(normalized.findings), 2)
        self.assertTrue(all(finding.has_sufficient_evidence for finding in normalized.findings))

    def test_empty_auxiliary_log_is_archived_but_not_claimed_as_evidence(self):
        evidence = self.root / "evidence"
        reports = self.root / "reports"
        evidence.mkdir()
        reports.mkdir()
        (reports / "runtime_events.jsonl").write_text("event\n", encoding="utf-8")
        (evidence / "instrument.stdout.txt").write_text("INSTRUMENTATION_RESULT: stream=\n", encoding="utf-8")
        (evidence / "instrument.stderr.txt").write_bytes(b"")
        (evidence / "logcat.txt").write_text("log\n", encoding="utf-8")
        (evidence / "device-properties.json").write_text("{}\n", encoding="utf-8")
        run = self.convert(evidence)
        self.assertTrue((evidence / "instrument.stderr.txt").exists())
        self.assertNotIn("evidence/instrument.stderr.txt", run["findings"][0]["evidence_paths"])
        self.assertIn("evidence/instrument.stdout.txt", run["findings"][0]["evidence_paths"])

    def test_static_and_success_events_are_not_findings(self):
        run = self.convert()
        self.assertEqual([item["target_method"] for item in run["findings"]], ["parse", "wait"])
        self.assertFalse(run["raw_metadata"]["static_inventory_is_runtime_coverage"])
        self.assertIsNone(run["applicable_defect_ids"])
        self.assertFalse(run["raw_metadata"]["applicable_defects_bound_by_sut"])

    def test_seed_arguments_are_deterministic(self):
        arguments = explorer.build_instrumentation_arguments(self.config, self.info["apk_sha256"],
                                                              "run-1", "/device/target.apk", 10.0)
        again = explorer.build_instrumentation_arguments(self.config, self.info["apk_sha256"],
                                                          "run-1", "/device/target.apk", 10.0)
        self.assertEqual(arguments, again)
        self.assertEqual(arguments[arguments.index("explorer_seed") + 1], "7")
        self.assertEqual(arguments[-1], "com.desaysv.bugbenchmark.explorer.test/androidx.test.runner.AndroidJUnitRunner")

    def test_malformed_runtime_report_fails_closed(self):
        path = self.root / "runtime.jsonl"
        path.write_text('{"evidence_kind":"RUNTIME"}\nnot-json\n', encoding="utf-8")
        with self.assertRaisesRegex(explorer.ExplorerError, "Malformed runtime JSONL"):
            explorer.read_events(path)

    def test_missing_runtime_report_fails_closed(self):
        with self.assertRaisesRegex(explorer.ExplorerError, "missing"):
            explorer.read_events(self.root / "absent.jsonl")


class HostTests(unittest.TestCase):
    def test_formal_config_is_valid(self):
        config = explorer.load_config(ROOT / "tools/reference_explorer_formal_config.json")
        self.assertEqual(config["budget_seconds"], 28800.0)
        self.assertEqual(config["max_calls"], 100_000_000)
        self.assertEqual(config["max_events"], 20_000)

    def test_bad_apk_fails_before_output_or_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.json"
            config.write_text(json.dumps(valid_config()), encoding="utf-8")
            apk = root / "bad.apk"
            apk.write_bytes(b"bad")
            out = root / "out"
            args = argparse_namespace(apk, config, out)
            with self.assertRaisesRegex(explorer.ExplorerError, "APK"):
                explorer.run(args)
            self.assertFalse(out.exists())

    def test_cli_help_documents_usage_without_readme(self):
        help_text = explorer.parser().format_help()
        for option in ("--apk", "--config", "--out", "--budget-seconds", "--serial", "--target-variant"):
            self.assertIn(option, help_text)
        self.assertIn("STATIC_ONLY", explorer.parser().format_help() + explorer.parser().epilog)

    def test_bad_config_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.json"
            config.write_text('{"package_prefixes":["com.example"],"answer":"x"}', encoding="utf-8")
            apk = root / "target.apk"
            write_apk(apk)
            with redirect_stderr(io.StringIO()):
                code = explorer.main(["--apk", str(apk), "--config", str(config), "--out", str(root / "out")])
            self.assertEqual(code, 2)
            self.assertFalse((root / "out").exists())


def argparse_namespace(apk, config, out):
    return type("Args", (), {"apk": str(apk), "config": str(config), "out": str(out),
                             "target_variant": "benchmarkDebug", "budget_seconds": 10.0,
                             "serial": None, "adb": "adb"})()


class AndroidStaticTests(unittest.TestCase):
    def test_settings_and_module_wiring(self):
        settings = (ROOT / "settings.gradle.kts").read_text(encoding="utf-8")
        build = (ROOT / "explorer" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('include(":explorer")', settings)
        self.assertIn('id("com.android.test")', build)
        self.assertIn('targetProjectPath = ":app"', build)
        self.assertIn('gradleProperty("targetVariant")', build)
        self.assertIn('getOrElse("benchmarkDebug")', build)
        self.assertIn('implementation(libs.ext.junit)', build)
        self.assertNotIn("ground-truth", build)

    def test_android_has_no_answer_library_or_unseeded_random(self):
        for path in (ROOT / "explorer" / "src").rglob("*.java"):
            source = path.read_text(encoding="utf-8")
            with self.subTest(path=path):
                for forbidden in ("ground-truth", "ground_truth", "defect_id", "ABB-", "verification/"):
                    self.assertNotIn(forbidden, source)
                self.assertNotIn("new Random()", source)
                self.assertEqual(source.count("{"), source.count("}"))
                self.assertEqual(source.count("("), source.count(")"))

    def test_static_and_runtime_evidence_stay_distinct(self):
        inventory = (ROOT / "explorer/src/androidTest/java/com/desaysv/bugbenchmark/explorer/DexInventory.java").read_text(encoding="utf-8")
        runtime = (ROOT / "explorer/src/androidTest/java/com/desaysv/bugbenchmark/explorer/RuntimeExplorer.java").read_text(encoding="utf-8")
        test = (ROOT / "explorer/src/androidTest/java/com/desaysv/bugbenchmark/explorer/ReferenceExplorerTest.java").read_text(encoding="utf-8")
        self.assertIn("new DexFile(apk.getAbsolutePath())", inventory)
        self.assertIn('name.contains(".diag.")', inventory)
        self.assertIn('name.contains(".diagnostics.")', inventory)
        self.assertIn('"STATIC_ONLY"', inventory)
        self.assertIn('"runtime_covered", false', inventory)
        self.assertIn('"RUNTIME"', runtime)
        self.assertIn("while (hasBudget())", runtime)
        self.assertIn("executor = newExecutor()", runtime)
        self.assertIn("awaitTermination", runtime)
        self.assertIn("eventSample", runtime)
        self.assertIn("eventsTruncated", runtime)
        self.assertIn("Future<Object>", runtime)
        self.assertIn("future.get", runtime)
        self.assertIn("getExternalFilesDir", test)
        self.assertIn("static_means_runtime_coverage\", false", test)


if __name__ == "__main__":
    unittest.main()
