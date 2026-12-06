"""CLI entry point for Android Bug Benchmark evaluator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evaluator.comparator import compare_versions
from evaluator.reporter import generate_experiment_reports
from evaluator.schema import validate_manifest_file
from evaluator.scorer import score_run


def _load_scored_runs(path: Path) -> list[dict]:
    if path.is_dir():
        files = sorted(path.glob("*.json"))
        return [json.loads(f.read_text(encoding="utf-8")) for f in files]
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "runs" in data:
        return data["runs"]
    return [data]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluator", description="ABB 独立评估器命令行")
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="校验缺陷真值清单。")
    p_val.add_argument("--manifest", required=True, help="缺陷真值 JSON 清单路径。")
    p_val.add_argument("--strict", action="store_true", help="严格模式：校验真实源码、测试方法、RAW_ARCHIVE 证据及哈希。")
    p_val.add_argument("--check-evidence-files", action="store_true", help="旧模式：仅检查证据路径是否存在。")

    p_score = sub.add_parser("score", help="依据真值和评分方实验清单评分单轮 SUT 结果。")
    p_score.add_argument("--run", required=True, help="原始 SUT 运行 JSON 路径。")
    p_score.add_argument("--truth", required=True, help="私有缺陷真值 JSON 路径。")
    p_score.add_argument("--reviews", default="", help="可选的独立复核决定 JSON。")
    p_score.add_argument("--neg-controls", default="", help="可选的负对照 JSON。")
    p_score.add_argument("--experiment-manifest", default="", help="评分方冻结的实验协议清单；formal/blind/diagnostic 必填。")
    p_score.add_argument("--strict", action="store_true", help="对 quick/smoke 也启用严格校验；formal/blind/diagnostic 始终严格。")
    p_score.add_argument(
        "--skip-evidence-file-check",
        action="store_true",
        help="仅旧模式可跳过 finding 证据文件检查；严格模式的真值与 finding 证据始终校验。",
    )
    p_score.add_argument("--out", default="", help="可选的评分结果 JSON 保存路径。")

    p_cmp = sub.add_parser("compare", help="按冻结协议比较基线版和候选版。")
    p_cmp.add_argument("--baseline", required=True, help="基线评分 JSON 文件或目录。")
    p_cmp.add_argument("--candidate", required=True, help="候选评分 JSON 文件或目录。")
    p_cmp.add_argument("--protocol", default="", help="可选的冻结协议路径；用于复核设备、种子、配置和轮次。")
    p_cmp.add_argument("--min-runs", type=int, default=None, help="可选最低轮次；只能提高协议要求，不能降低。")
    p_cmp.add_argument("--out", default="", help="可选的比较结果 JSON 保存路径。")

    p_rep = sub.add_parser("report", help="生成私有明细和脱敏公开汇总。")
    p_rep.add_argument("--experiment", required=True, help="评分结果 JSON 文件或目录。")
    p_rep.add_argument("--private-out", required=True, help="私有明细输出目录。")
    p_rep.add_argument("--public-out", required=True, help="脱敏公开汇总输出目录。")

    args = parser.parse_args(argv)

    if args.command == "validate":
        res = validate_manifest_file(
            Path(args.manifest),
            check_evidence_files=args.check_evidence_files,
            strict=args.strict,
        )
        print(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
        return 0 if res.valid else 1

    if args.command == "score":
        try:
            scored = score_run(
                run_path=Path(args.run),
                truth_path=Path(args.truth),
                reviews_path=Path(args.reviews) if args.reviews else None,
                negative_controls_path=Path(args.neg_controls) if args.neg_controls else None,
                verify_evidence_files=not args.skip_evidence_file_check,
                strict=True if args.strict else None,
                experiment_manifest=Path(args.experiment_manifest) if args.experiment_manifest else None,
            )
        except ValueError as exc:
            print(json.dumps({"error": str(exc)}, indent=2, ensure_ascii=False), file=sys.stderr)
            return 2
        rendered = json.dumps(scored, indent=2, ensure_ascii=False)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        return 0

    if args.command == "compare":
        b_runs = _load_scored_runs(Path(args.baseline))
        c_runs = _load_scored_runs(Path(args.candidate))
        try:
            result = compare_versions(
                b_runs,
                c_runs,
                min_runs_for_verdict=args.min_runs,
                protocol_path=Path(args.protocol) if args.protocol else None,
            )
        except ValueError as exc:
            print(json.dumps({"error": str(exc)}, indent=2, ensure_ascii=False), file=sys.stderr)
            return 2
        rendered = json.dumps(result, indent=2, ensure_ascii=False)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        return 0 if result.get("compatible", False) else 2

    if args.command == "report":
        runs = _load_scored_runs(Path(args.experiment))
        outputs = generate_experiment_reports(runs, Path(args.private_out), Path(args.public_out))
        print(json.dumps(outputs, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
