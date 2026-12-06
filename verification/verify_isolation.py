#!/usr/bin/env python3
"""Verify information isolation between the private benchmark workspace and the public SUT drop directory."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

FORBIDDEN_IN_PUBLIC = {
    "ground-truth",
    "verification",
    "diagnostics",
    "evaluator",
    "experiments",
    "patches",
    "diagnostic",
    "control",
    "regular-v1.0.json",
    "regular-v1.1.json",
    "prototype-v0.1.json",
    "negative-controls-v1.0.json",
    "negative-controls-v1.1.json",
}

FORBIDDEN_CONTENT_MARKERS = (
    "ABB-REG-",
    "ABB-PROTO-",
    "ABB-NEG-",
    "ground-truth",
    "DiagRecorder",
    "reproduction_ref",
)


def verify_public_drop(repo_root: Path, public_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    checked_files: list[str] = []

    if not public_dir.exists():
        errors.append(f"Public delivery directory does not exist: {public_dir}")
        return {"passed": False, "errors": errors, "warnings": warnings, "checked_files": checked_files}

    for path in sorted(public_dir.rglob("*")):
        rel = path.relative_to(public_dir)
        checked_files.append(rel.as_posix())
        lower_parts = {part.lower() for part in rel.parts}
        for forbidden in FORBIDDEN_IN_PUBLIC:
            if forbidden.lower() in lower_parts or forbidden.lower() in path.name.lower():
                errors.append(f"Forbidden artifact/name in public drop: {rel.as_posix()}")

        if path.is_file() and path.suffix.lower() in {".txt", ".md", ".json", ".yaml", ".yml", ".csv"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            for marker in FORBIDDEN_CONTENT_MARKERS:
                if marker in text:
                    errors.append(f"Forbidden marker '{marker}' found in public file: {rel.as_posix()}")

    apks = list(public_dir.glob("*.apk"))
    if not apks:
        warnings.append("No formal APK staged in public drop yet.")
    for apk in apks:
        if "diagnostic" in apk.name.lower() or "control" in apk.name.lower():
            errors.append(f"Non-formal APK present in public drop: {apk.name}")

    # Verify private directories exist outside public_dir
    for private_dir in ("ground-truth", "verification", "evaluator", "diagnostics"):
        p = repo_root / private_dir
        try:
            p.resolve().relative_to(public_dir.resolve())
            errors.append(f"Private directory {private_dir} is nested inside public drop!")
        except ValueError:
            pass

    # Check NTFS ACL isolation advisory on Windows
    acl_info: dict[str, Any] = {"platform": sys.platform, "os_account_verified": False}
    if os.name == "nt":
        try:
            proc = subprocess.run(
                ["icacls", str(repo_root / "ground-truth")],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            acl_info["ground_truth_acl_sample"] = proc.stdout.strip().splitlines()[:6]
        except OSError as exc:
            acl_info["acl_error"] = str(exc)

    return {
        "passed": len(errors) == 0,
        "public_dir": str(public_dir),
        "checked_file_count": len(checked_files),
        "errors": errors,
        "warnings": warnings,
        "acl_info": acl_info,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify ABB isolation boundaries.")
    parser.add_argument("--repo-root", default=".", help="Path to ABB repository root.")
    parser.add_argument("--public-dir", default="dist/public", help="Path to public delivery folder.")
    parser.add_argument("--json-out", default="", help="Optional path to write JSON report.")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    public_dir = (repo_root / args.public_dir).resolve() if not Path(args.public_dir).is_absolute() else Path(args.public_dir)
    result = verify_public_drop(repo_root, public_dir)

    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    print(rendered)
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")

    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
