#!/usr/bin/env python3
"""Generate the private benchmark APK profile from frozen truth and package bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CATEGORY_LABELS = {
    "android_lifecycle": "Android 生命周期",
    "bounds_collection": "边界与集合",
    "business_recovery": "业务恢复",
    "component_ipc": "组件与 IPC",
    "concurrency_async": "并发与异步",
    "jni_native": "JNI / Native",
    "null_init": "空值与初始化",
    "numeric_time": "数值与时间",
    "parse_serialization": "解析与序列化",
    "persistence_consistency": "持久化一致性",
    "recursion_termination": "递归与终止",
    "resource_accumulation": "资源累积",
    "state_sequence": "状态与顺序",
    "type_contract": "类型契约",
}
ORIGIN_LABELS = {"engineered": "工程设计", "real_historical_abstract": "历史机制抽象移植"}
SYMPTOM_LABELS = {"crash": "崩溃", "non_crash": "非崩溃"}
ORACLE_TIER_LABELS = {
    "crash_or_hang": "崩溃/挂起/ANR (`crash_or_hang`)",
    "resource_or_timing": "资源泄漏/时序监控 (`resource_or_timing`)",
    "universal_contract": "通用不变量/并发/往返契约 (`universal_contract`)",
    "domain_spec": "领域业务规范 (`domain_spec`)",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_uleb128(buf: bytes, off: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[off]
        off += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, off
        shift += 7


def inspect_apk_dex_metrics(apk_path: Path, business_prefix: str = "Lcom/desaysv/bugbenchmark/") -> dict[str, int | float]:
    dex_count = 0
    total_classes = 0
    biz_classes = 0
    total_methods = 0
    biz_methods = 0
    with zipfile.ZipFile(apk_path) as zf:
        for name in sorted(zf.namelist()):
            if not name.endswith(".dex"):
                continue
            dex_count += 1
            data = zf.read(name)
            string_ids_size, string_ids_off = struct.unpack_from("<II", data, 56)
            type_ids_size, type_ids_off = struct.unpack_from("<II", data, 64)
            class_defs_size, class_defs_off = struct.unpack_from("<II", data, 96)
            strings: list[str] = []
            for i in range(string_ids_size):
                str_off = struct.unpack_from("<I", data, string_ids_off + i * 4)[0]
                _, p = _read_uleb128(data, str_off)
                end = data.index(0, p)
                strings.append(data[p:end].decode("utf-8", errors="replace"))
            types = [
                strings[struct.unpack_from("<I", data, type_ids_off + i * 4)[0]]
                for i in range(type_ids_size)
            ]
            for i in range(class_defs_size):
                cls_idx, _, _, _, _, _, class_data_off, _ = struct.unpack_from("<IIIIIIII", data, class_defs_off + i * 32)
                is_biz = types[cls_idx].startswith(business_prefix)
                total_classes += 1
                if is_biz:
                    biz_classes += 1
                if class_data_off == 0:
                    continue
                p = class_data_off
                _, p = _read_uleb128(data, p)
                _, p = _read_uleb128(data, p)
                direct_m, p = _read_uleb128(data, p)
                virtual_m, p = _read_uleb128(data, p)
                mc = direct_m + virtual_m
                total_methods += mc
                if is_biz:
                    biz_methods += mc
    return {
        "dex_count": dex_count,
        "total_classes": total_classes,
        "business_classes": biz_classes,
        "business_class_pct": round(biz_classes * 100.0 / max(1, total_classes), 2),
        "total_methods": total_methods,
        "business_methods": biz_methods,
        "business_method_pct": round(biz_methods * 100.0 / max(1, total_methods), 2),
    }


def generate_profile(manifest_path: Path, apk_path: Path, smoke_scored_path: Path,
                     baseline_status_path: Path) -> str:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    defects = manifest["defects"]
    smoke = json.loads(smoke_scored_path.read_text(encoding="utf-8"))
    baseline_status = json.loads(baseline_status_path.read_text(encoding="utf-8")) if baseline_status_path.is_file() else {}
    apk_sha = sha256_file(apk_path)
    truth_sha = sha256_file(manifest_path)
    dex_metrics = inspect_apk_dex_metrics(apk_path)
    with zipfile.ZipFile(apk_path) as archive:
        native_abis = sorted({name.split("/")[1] for name in archive.namelist() if name.startswith("lib/") and len(name.split("/")) > 2})
    lines = [
        "# ABB 靶场 APK 档案（私有）",
        "",
        "> 本文档包含缺陷 ID、源码位置和内部测试结果。仅供靶场维护与评分使用，不随公开 APK 交付。",
        "",
        "## 1. APK 身份与代码信噪比",
        "",
        "| 项目 | 值 |",
        "|---|---|",
        f"| 基准版本 | `{manifest['benchmark_version']}` |",
        "| 应用版本 | `versionName=1.1`，`versionCode=2` |",
        "| 包名 | `com.desaysv.bugbenchmark` |",
        "| 构建 flavor | `benchmarkDebug` |",
        f"| 文件 | `{apk_path.relative_to(REPO_ROOT).as_posix()}` |",
        f"| SHA-256 | `{apk_sha}` |",
        f"| 文件大小 | {apk_path.stat().st_size:,} bytes ({apk_path.stat().st_size / 1048576:.2f} MB) |",
        f"| DEX 文件数 | {dex_metrics['dex_count']} |",
        f"| 业务类 / 总类数（信噪比） | {dex_metrics['business_classes']} / {dex_metrics['total_classes']} ({dex_metrics['business_class_pct']}%) |",
        f"| 业务方法 / 总定义方法数（信噪比） | {dex_metrics['business_methods']} / {dex_metrics['total_methods']} ({dex_metrics['business_method_pct']}%) |",
        "| minSdk / targetSdk / compileSdk | 30 / 37 / 37 |",
        "| 已验证实机 | `68a077ab`，Android 14 / API 34 / arm64-v8a |",
        f"| APK 内打包原生库 ABI | {', '.join(native_abis) if native_abis else '未发现 `lib/<abi>/` 目录'} |",
        f"| 真值清单 SHA-256 | `{truth_sha}` |",
        "",
        "## 2. 总量",
        "",
        "| 指标 | 数量 |",
        "|---|---:|",
        f"| VERIFIED 缺陷 | {sum(d['status'] == 'VERIFIED' for d in defects)} |",
        f"| 负对照 | {len(manifest['negative_controls'])} |",
        f"| 缺陷主类别 | {len({d['category'] for d in defects})} |",
        f"| 触发层级 | {len({d['trigger_level'] for d in defects})} |",
        f"| 崩溃缺陷 | {sum(d['symptom_type'] == 'crash' for d in defects)} |",
        f"| 非崩溃缺陷 | {sum(d['symptom_type'] == 'non_crash' for d in defects)} |",
        f"| 工程设计缺陷 | {sum(d['origin'] == 'engineered' for d in defects)} |",
        f"| 历史机制抽象移植 | {sum(d['origin'] == 'real_historical_abstract' for d in defects)} |",
        "",
        "## 3. 分布",
        "",
        "### 3.1 主类别",
        "",
        "| 类别 | 数量 |",
        "|---|---:|",
    ]
    for key, label in CATEGORY_LABELS.items():
        lines.append(f"| {label} (`{key}`) | {sum(d['category'] == key for d in defects)} |")
    lines += ["", "### 3.2 触发层级", "", "| 层级 | 数量 |", "|---|---:|"]
    for level in ("L1", "L2", "L3", "L4", "L5"):
        lines.append(f"| {level} | {sum(d['trigger_level'] == level for d in defects)} |")
    lines += ["", "### 3.3 症状与来源", "", "| 维度 | 值 | 数量 |", "|---|---|---:|"]
    for key, label in SYMPTOM_LABELS.items():
        lines.append(f"| 症状 | {label} | {sum(d['symptom_type'] == key for d in defects)} |")
    for key, label in ORIGIN_LABELS.items():
        lines.append(f"| 来源 | {label} | {sum(d['origin'] == key for d in defects)} |")
    lines += ["", "### 3.4 观测预言机层级 (`oracle_tier`)", "", "| 预言机层级 | 数量 |", "|---|---:|"]
    for key, label in ORACLE_TIER_LABELS.items():
        lines.append(f"| {label} | {sum(d.get('oracle_tier') == key for d in defects)} |")
    lines += [
        "",
        "### 3.5 运行态架构、零缺陷防御层与隐蔽缺陷原型",
        "",
        "- **运行态活对象图**：`HubApplication` 冷启动即初始化 `HubWorkspace`（持有全部业务子系统的健康实例），`MainActivity` 真实联动 `SessionBinderService`、`HubContentProvider`、`SyncForegroundService` 与 `MediaDetailActivity`。",
        "- **零缺陷高防御业务层（防误报陷阱）**：`core.InputSanitizer`、`core.SessionAccessGuard`、`core.MetricsAggregator`、`core.WorkspaceHealthService` 在全部 flavor 中零缺陷实现，严格拒绝非法输入（纳入 44 项负对照）。",
        "- **新增 20 项高防御隐蔽缺陷（`ABB-REG-081`–`ABB-REG-100`）原型分布**：",
        "  - 协议魔数 / 校验和 / 整数边界绕过（4 项）：`081`–`084`（`TelemetryFrameParser`、`QueryFilterParser`、`RouteShardRouter`、`BinaryPatchApplier`）",
        "  - 长序列状态 / 容量回绕 / 隐蔽副索引泄漏（4 项）：`085`–`088`（`RollingTelemetryRing`、`SessionTokenManager`、`JournalSegmentStore`、`TelemetryTraceBuffer`）",
        "  - 跨对象协作 / 混合前置状态（4 项）：`089`–`092`（`PlaylistExportCoordinator`、`ProfileSyncBridge`、`CacheSnapshotRestorer`、`TransactionalConfigMigrator`）",
        "  - 并发重入 / 多跳环路 / 原子竞态（4 项）：`093`–`096`（`AsyncCacheWarmer`、`EventBusDispatcher`、`ConfigAliasResolver`、`RateWindowCounter`）",
        "  - Android 平台深层约束（4 项）：`097`–`100`（`DeepLinkDispatcher`、`MediaDetailActivity.commitPendingBannerUpdate`、`DirectCanvasBridge`、`WalCheckpointStore`）",
        "",
        "## 4. 缺陷清单",
        "",
        "| ID | 标题 | 类别 | 层级 | 症状 | 预言机层级 | 类.方法 | 来源 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for defect in defects:
        location = defect["location"]
        title = defect["title"].replace("|", "\\|")
        lines.append(
            f"| `{defect['defect_id']}` | {title} | {CATEGORY_LABELS[defect['category']]} | "
            f"{defect['trigger_level']} | {SYMPTOM_LABELS[defect['symptom_type']]} | "
            f"`{defect.get('oracle_tier', 'unknown')}` | "
            f"`{location['class']}.{location['method']}` | {ORIGIN_LABELS[defect['origin']]} |"
        )
    metrics = smoke["metrics"]
    detected = smoke["private_details"]["detected_defect_ids"]
    smoke_sha = smoke.get("apk_sha256", "")
    smoke_matches_apk = smoke_sha == apk_sha
    lines += [
        "",
        "## 5. 测试后如何对照",
        "",
        f"- `N={len(defects)}` 是冻结分母，不因工具未发现而减少；同时评分器在 `breakdowns.oracle_tier` 中自动给出各观测层级（如 `crash_or_hang`）的分层检出率，便于公平对比纯 Crash 工具与契约/监控工具。",
        "- `D`：工具报告经真值匹配确认的缺陷数。",
        "- `E`：D 中具备足够独立证据的数量。",
        "- `FP`：匹配到负对照或正常行为的误报。",
        "- `U`：无法判定真伪的未决报告。",
        "- 检出率：`D/N`；有效证据率：`E/D`；准确率：`TP/(TP+FP)`。",
        "",
    ]
    if smoke_matches_apk:
        lines += [
            "### 当前内部 Reference Explorer 冒烟",
            "",
            "| 指标 | 值 |",
            "|---|---:|",
            f"| N | {metrics['N']} |",
            f"| D | {metrics['D']} |",
            f"| E | {metrics['E']} |",
            f"| FP | {metrics['FP']} |",
            f"| U | {metrics['U']} |",
            f"| 检出率 | {metrics['detection_rate_pct']}% |",
            f"| 有效证据率 | {metrics['valid_evidence_rate_pct']}% |",
            "",
            f"内部冒烟检出 ID：{', '.join(detected)}。这只是内部工具结果，不代表外部工具能力。",
            "",
        ]
    else:
        lines += [
            "### 内部 Reference Explorer 冒烟状态",
            "",
            f"> 当前 APK（SHA-256 `{apk_sha[:12]}...`，`N={len(defects)}`）尚未执行新的内部 Reference Explorer 冒烟。下表为上一版 APK（SHA-256 `{smoke_sha[:12]}...`，`N={metrics['N']}`）的历史冒烟存档，**不可**与当前 APK 成绩直接混用。",
            "",
            "| 历史指标（旧 APK） | 值 |",
            "|---|---:|",
            f"| 历史分母 N | {metrics['N']} |",
            f"| 历史检出 D / E | {metrics['D']} / {metrics['E']} |",
            f"| 历史 FP / U | {metrics['FP']} / {metrics['U']} |",
            f"| 历史检出率 / 有效证据率 | {metrics['detection_rate_pct']}% / {metrics['valid_evidence_rate_pct']}% |",
            "",
            f"历史冒烟检出 ID（旧 APK）：{', '.join(detected)}。",
            "",
        ]
    lines += [
        f"正式基线当前为 `{baseline_status.get('valid_scored_runs', 0)}/{baseline_status.get('required_valid_runs', 10)}`，状态 `{baseline_status.get('status', 'OPEN')}`；未完成前不能发布工具 IMPROVED 结论。",
        "",
        "## 6. 评分命令",
        "",
        "```powershell",
        "python -m evaluator score --run <scoring_report.json> --truth ground-truth/regular-v1.1.json --experiment-manifest <experiment_manifest.json> --out <scored_run.json>",
        "python -m evaluator report --experiment <scored_dir> --private-out <private_dir> --public-out <public_dir>",
        "```",
        "",
        "## 7. 维护规则",
        "",
        "- 本文档的数据源是 `ground-truth/regular-v1.1.json` 和当前公开 APK。",
        "- APK 或真值变化后，运行 `python verification/generate_benchmark_profile.py` 重新生成。",
        "- 本文档不替代逐轮原始证据；缺陷状态仍以 archive-v1 和严格真值校验为准。",
        "",
        f"生成时间：{datetime.now(timezone.utc).isoformat()}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the private benchmark APK profile.")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "ground-truth/regular-v1.1.json")
    parser.add_argument("--apk", type=Path, default=REPO_ROOT / "dist/public/pockethub-regular-v1.1.apk")
    parser.add_argument("--smoke-scored", type=Path, default=None)
    parser.add_argument("--baseline-status", type=Path, default=REPO_ROOT / "experiments/formal-baseline-status.json")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "docs/benchmark-apk-profile.md")
    args = parser.parse_args(argv)
    smoke_scored = args.smoke_scored
    if smoke_scored is None:
        candidates = sorted((REPO_ROOT / "experiments/smoke-real-11/scored").glob("*.json"))
        if not candidates:
            parser.error("No smoke-real-11 scored run found; pass --smoke-scored.")
        smoke_scored = candidates[0]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(generate_profile(args.manifest, args.apk, smoke_scored, args.baseline_status), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "apk_sha256": sha256_file(args.apk)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
