#!/usr/bin/env python3
"""Audit compiled Android APKs for zero ground-truth, defect-ID, test, or diagnostic probe leakage."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

FORBIDDEN_ASCII_TOKENS = (
    b"ABB-REG-",
    b"ABB-PROTO-",
    b"ABB-BLIND-",
    b"ABB-NEG-",
    b"DiagRecorder",
    b"DiagnosticEvent",
    b"ContractVerificationUnitTest",
    b"AndroidContractVerificationInstrumentedTest",
    b"NegativeControlUnitTest",
    b"NegativeControlInstrumentedTest",
    b"ground-truth",
    b"reproduction_ref",
    b"DEFECT_ENABLED",
    b"BUG_ENABLED",
)

EXPECTED_BUSINESS_CLASSES = (
    b"Lcom/desaysv/bugbenchmark/MainActivity;",
    b"Lcom/desaysv/bugbenchmark/media/MediaTrack;",
    b"Lcom/desaysv/bugbenchmark/media/PlaylistManager;",
    b"Lcom/desaysv/bugbenchmark/platform/MediaDetailActivity;",
    b"Lcom/desaysv/bugbenchmark/platform/TransferPacket;",
    b"Lcom/desaysv/bugbenchmark/storage/TransactionManager;",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_apk(apk_path: Path, allow_diagnostic: bool = False) -> dict[str, Any]:
    if not apk_path.exists():
        return {"passed": False, "error": f"APK does not exist: {apk_path}"}

    apk_sha = sha256_file(apk_path)
    leaks: list[dict[str, str]] = []
    dex_bytes_all = bytearray()
    dex_files: list[str] = []
    native_libs: list[str] = []
    manifest_present = False

    forbidden = list(FORBIDDEN_ASCII_TOKENS)
    if allow_diagnostic:
        forbidden = [t for t in forbidden if t not in (b"DiagRecorder", b"DiagnosticEvent", b"ABB-REG-")]

    with zipfile.ZipFile(apk_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if name == "AndroidManifest.xml":
                manifest_present = True
            if name.startswith("lib/") and name.endswith(".so"):
                native_libs.append(name)
            data = zf.read(name)
            if name.endswith(".dex"):
                dex_files.append(name)
                dex_bytes_all.extend(data)
            for token in forbidden:
                if token in data:
                    leaks.append({"entry": name, "token": token.decode("ascii", errors="replace")})

    missing_business = [
        cls.decode("ascii")
        for cls in EXPECTED_BUSINESS_CLASSES
        if cls not in dex_bytes_all
    ]

    passed = manifest_present and len(dex_files) > 0 and len(leaks) == 0 and len(missing_business) == 0
    return {
        "passed": passed,
        "apk_path": str(apk_path),
        "apk_sha256": apk_sha,
        "apk_size_bytes": apk_path.stat().st_size,
        "manifest_present": manifest_present,
        "dex_files": dex_files,
        "native_libs": native_libs,
        "leak_count": len(leaks),
        "leaks": leaks,
        "missing_expected_business_classes": missing_business,
        "allow_diagnostic": allow_diagnostic,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit compiled APK for zero answer/probe leakage.")
    parser.add_argument("--apk", required=True, help="Path to APK file.")
    parser.add_argument("--allow-diagnostic", action="store_true", help="Allow diagnostic probe tokens (diagnostic APK only).")
    parser.add_argument("--json-out", default="", help="Optional path to save audit JSON.")
    args = parser.parse_args()

    result = audit_apk(Path(args.apk), allow_diagnostic=args.allow_diagnostic)
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    print(rendered)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered + "\n", encoding="utf-8")
    return 0 if result.get("passed", False) else 1


if __name__ == "__main__":
    raise SystemExit(main())
