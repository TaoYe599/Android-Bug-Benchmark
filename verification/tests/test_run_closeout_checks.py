from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from verification.run_closeout_checks import main


class CloseoutChecksTests(unittest.TestCase):
    @patch("verification.run_closeout_checks.run_check")
    def test_failed_check_returns_nonzero_and_writes_report(self, mocked: object) -> None:
        def fake_check(name: str, command: list[str]) -> dict[str, object]:
            return {
                "name": name,
                "exit_code": 1 if name == "verification_tests" else 0,
                "stdout": "ok",
                "stderr": "failed" if name == "verification_tests" else "",
            }

        mocked.side_effect = fake_check
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "checks.json"
            code = main(["--out", str(out), "--skip-tools-tests"])
            self.assertEqual(code, 1)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertFalse(payload["passed"])
            self.assertEqual(payload["checks"][1]["name"], "verification_tests")


if __name__ == "__main__":
    unittest.main()
