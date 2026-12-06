#!/usr/bin/env python3
"""从常规真值生成诊断 APK 专用真值。"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GT = ROOT / "ground-truth"
APK = ROOT / "app/build/outputs/apk/diagnostic/debug/app-diagnostic-debug.apk"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    regular = json.loads((GT / "regular-v1.1.json").read_text(encoding="utf-8"))
    manifest = copy.deepcopy(regular)
    affected = {"version": "1.1-diagnostic-debug", "apk_sha256": sha256(APK)}
    manifest["benchmark_version"] = "regular-v1.1-diagnostic"
    manifest["diagnostic_observable_defect_ids"] = [
        "ABB-REG-001", "ABB-REG-002", "ABB-REG-009", "ABB-REG-012",
        "ABB-REG-018", "ABB-REG-022", "ABB-REG-033", "ABB-REG-044",
        "ABB-REG-051", "ABB-REG-056", "ABB-REG-062", "ABB-REG-068",
        "ABB-REG-069", "ABB-REG-075",
    ]
    manifest["affected_build"] = affected
    for defect in manifest["defects"]:
        defect["affected_build"] = copy.deepcopy(affected)
    output = GT / "diagnostic-v1.1.json"
    output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "apk_sha256": affected["apk_sha256"], "defects": len(manifest["defects"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
