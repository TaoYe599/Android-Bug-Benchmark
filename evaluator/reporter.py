"""Report generation: private detailed report and strictly sanitized public report."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from evaluator.comparator import summarize_version_runs

PRIVATE_LEAK_PATTERNS = (
    re.compile(r"ABB-(REG|PROTO|BLIND|NEG)-\d+"),
    re.compile(r"ground-truth", re.IGNORECASE),
    re.compile(r"reproduction_ref", re.IGNORECASE),
    re.compile(r"com\.desaysv\.bugbenchmark\.\w+\.\w+"),
)


def sanitize_scored_run(scored_run: dict[str, Any], min_bucket_size: int = 3) -> dict[str, Any]:
    """Strip all defect IDs, source locations, trigger details, answer paths, and tiny-bucket leaks."""
    safe_breakdowns: dict[str, dict[str, Any]] = {}
    for dim, buckets in scored_run.get("breakdowns", {}).items():
        safe_dim: dict[str, Any] = {}
        for key, vals in buckets.items():
            if vals["total"] < min_bucket_size:
                safe_dim[key] = {"suppressed": True, "reason": f"bucket_total < {min_bucket_size}"}
            else:
                safe_dim[key] = {
                    "detected": vals["detected"],
                    "total": vals["total"],
                    "rate_pct": vals["rate_pct"],
                }
        safe_breakdowns[dim] = safe_dim

    return {
        "report_type": "SANITIZED_PUBLIC_SUMMARY",
        "run_id": scored_run["run_id"],
        "tool_name": scored_run["tool_name"],
        "tool_version": scored_run["tool_version"],
        "benchmark_version": scored_run["benchmark_version"],
        "apk_sha256": scored_run["apk_sha256"],
        "run_mode": scored_run["run_mode"],
        "run_status": scored_run["run_status"],
        "validity": scored_run["validity"],
        "budget_seconds": scored_run["budget_seconds"],
        "elapsed_seconds": scored_run["elapsed_seconds"],
        "metrics": copy.deepcopy(scored_run["metrics"]),
        "breakdowns": safe_breakdowns,
        "discovery_curve": copy.deepcopy(scored_run["discovery_curve"]),
    }


def assert_no_leakage(sanitized_text: str) -> None:
    for pattern in PRIVATE_LEAK_PATTERNS:
        m = pattern.search(sanitized_text)
        if m:
            raise AssertionError(f"Sanitized report leakage detected matching '{pattern.pattern}': {m.group(0)}")


def render_public_markdown(summary: dict[str, Any], sanitized_runs: list[dict[str, Any]]) -> str:
    lines = [
        "# Android Bug Benchmark — 公开脱敏评估汇总报告",
        "",
        f"- **工具版本**：`{summary['tool_name']}` `{summary['tool_version']}`",
        f"- **基准版本**：`{summary['benchmark_version']}` (N = {summary['N']})",
        f"- **APK SHA-256**：`{summary['apk_sha256']}`",
        f"- **轮次统计**：总轮次 {summary['total_runs']}，有效轮次 {summary['valid_runs']}，环境故障轮次 {len(summary['env_failure_run_ids'])}",
        f"- **单轮预算**：{summary['budget_seconds']} 秒",
        "",
        "## 核心三维度成绩（独立保留，不做综合加权）",
        "",
        f"- **单轮缺陷检出率分布**：`{summary['detection_rate_stats']}`",
        f"- **跨轮次去重累计检出率**：{summary['cumulative_dedup_detection_rate_pct']}%（{summary['cumulative_dedup_detected']}/{summary['N']}，非单轮平均）",
        f"- **单轮已知误报数（FP）分布**：`{summary['fp_stats']}`",
        f"- **单轮有效证据率（E/D）分布**：`{summary['evidence_rate_stats']}`",
        f"- **单轮未决报告数（U）分布**：`{summary['unresolved_stats']}`",
        "",
        "## 轮次明细（脱敏）",
        "",
        "| Run ID | 状态 | 检出数 D/N | 检出率 | FP | U | 有效证据率 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in sanitized_runs:
        m = r["metrics"]
        lines.append(
            f"| {r['run_id']} | {r['validity']} | {m['D']}/{m['N']} | {m['detection_rate_pct']}% | {m['FP']} | {m['U']} | {m['valid_evidence_rate_pct']} |"
        )
    lines.append("")
    lines.append("> 注：本报告已脱敏，不含缺陷编号、源码位置、触发条件或私有答案映射。")
    md = "\n".join(lines) + "\n"
    assert_no_leakage(md)
    return md


def generate_experiment_reports(
    scored_runs: list[dict[str, Any]],
    private_dir: Path,
    public_dir: Path,
) -> dict[str, str]:
    private_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)

    summary = summarize_version_runs(scored_runs)
    sanitized_runs = [sanitize_scored_run(r) for r in scored_runs]

    private_json = private_dir / "private_report.json"
    private_json.write_text(
        json.dumps({"summary": summary, "runs": scored_runs}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    public_payload = {
        "report_type": "SANITIZED_PUBLIC_EXPERIMENT_SUMMARY",
        "summary": {k: v for k, v in summary.items() if k != "applicable_defect_ids"},
        "runs": sanitized_runs,
    }
    public_json_text = json.dumps(public_payload, indent=2, ensure_ascii=False) + "\n"
    assert_no_leakage(public_json_text)
    public_json = public_dir / "public_summary.json"
    public_json.write_text(public_json_text, encoding="utf-8")

    public_md_text = render_public_markdown(summary, sanitized_runs)
    public_md = public_dir / "public_summary.md"
    public_md.write_text(public_md_text, encoding="utf-8")

    return {
        "private_json": str(private_json),
        "public_json": str(public_json),
        "public_md": str(public_md),
    }
