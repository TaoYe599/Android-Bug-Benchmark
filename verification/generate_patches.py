#!/usr/bin/env python3
"""Generate minimal unified diff patches between benchmark (defective) and control (fixed) sources."""

from __future__ import annotations

import difflib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_SRC = REPO_ROOT / "app" / "src" / "benchmark" / "java"
CTRL_SRC = REPO_ROOT / "app" / "src" / "control" / "java"
PATCH_DIR = REPO_ROOT / "ground-truth" / "patches"


def main() -> int:
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    generated = 0
    for bench_file in sorted(BENCH_SRC.rglob("*")):
        if not bench_file.is_file():
            continue
        rel = bench_file.relative_to(BENCH_SRC)
        ctrl_file = CTRL_SRC / rel
        if not ctrl_file.exists():
            raise FileNotFoundError(f"Missing control counterpart for {rel}")
        b_lines = bench_file.read_text(encoding="utf-8").splitlines(keepends=True)
        c_lines = ctrl_file.read_text(encoding="utf-8").splitlines(keepends=True)
        diff = list(
            difflib.unified_diff(
                b_lines,
                c_lines,
                fromfile=f"benchmark/{rel.as_posix()}",
                tofile=f"control/{rel.as_posix()}",
            )
        )
        if diff:
            patch_name = rel.as_posix().replace("com/desaysv/bugbenchmark/", "").replace("/", "__") + ".patch"
            (PATCH_DIR / patch_name).write_text("".join(diff), encoding="utf-8")
            generated += 1
    print(f"Generated {generated} unified diff patches in {PATCH_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
