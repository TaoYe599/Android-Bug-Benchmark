from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from verification.generate_release_manifest import build_manifest, sha256_file


class ReleaseManifestTests(unittest.TestCase):
    def test_hashes_assets_and_reports_open_experiments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset = root / "asset.bin"
            asset.write_bytes(b"content")
            status = root / "experiment.json"
            status.write_text(json.dumps({"mode": "formal", "status": "OPEN", "required_valid_runs": 10, "valid_scored_runs": 2}), encoding="utf-8")
            manifest = build_manifest([asset], [status])
            self.assertFalse(manifest["missing_assets"])
            self.assertEqual(manifest["assets"][str(asset)]["sha256"], sha256_file(asset))
            self.assertEqual(manifest["open_experiments"], [str(status)])

    def test_missing_asset_is_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.bin"
            manifest = build_manifest([missing], [])
            self.assertEqual(manifest["missing_assets"], [str(missing)])
            self.assertIsNone(manifest["assets"][str(missing)]["sha256"])


if __name__ == "__main__":
    unittest.main()
