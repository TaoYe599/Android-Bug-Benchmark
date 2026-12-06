# Android Bug Benchmark (ABB)

> **访问警示（私有仓库）**：本仓库包含私有缺陷真值、复现用例、修复补丁与诊断探针源码。仅允许交付 `dist/public/` 下的常规 APK 和普通运行说明。盲测 APK 仅在盲测阶段提供。

## 项目概览

Android Bug Benchmark 是 Android 方法级测试工具的独立实机基准。当前版本为 **`v1.1`**（`regular-v1.1` / `blind-v1.1` / `regular-v1.1-diagnostic`，历史 `v1.0` 冻结真值保留隔离），包含：

- 常规基准（`regular-v1.1`）：100 个 VERIFIED 缺陷（含 20 个多门槛/高防御隐蔽缺陷），44 个负对照，45 个 Crash / 55 个非 Crash 缺陷，4 档观测预言机分层（`crash_or_hang` 49 / `resource_or_timing` 8 / `universal_contract` 33 / `domain_spec` 10），25 个可追溯历史来源；精简无用 UI 依赖后包体 2.60 MB，业务方法信噪比提升至 4.5%（原 0.6%），并内置 `HubWorkspace` 活对象图与零缺陷防御业务层。
- 独立盲测（`blind-v1.1`）：25 个 VERIFIED 缺陷，25 个负对照，23 个非 Crash 缺陷（同步精简至 2.63 MB）。
- 私有诊断：到达/触发探针、会话日志、漏斗评分和扰动对照。
- 内部 Reference Explorer：只消费普通 APK 与通用配置，输出原始候选报告。
- 独立评分器：`validate` / `score` / `compare` / `report`，支持严格真值、证据哈希和协议校验。
- 实验运行器：真实冒烟、正式基线、诊断轮次、证据归档和脱敏报告。

## 当前状态

- 严格收尾检查：PASS，122 项 Python 回归。
- 真实冒烟：N=80，D=4，E=4，U=17，FP=0；检出率 5%，有效证据率 100%。
- 真实诊断：3/3 会话完整；全量漏斗为 PARTIAL_UNKNOWN，R/T 保持 UNKNOWN，D_diag=3。
- 正式基线：RUNNING，需要 10 轮 × 8 小时实机运行；当前不是建设 PASS。
- 证据缺口：旧冻结原件不可恢复；盲测独立会话证明、Git 提交哈希和 045 扰动等价性仍 OPEN/UNKNOWN。
- 工具能力比较：未执行，不发布 IMPROVED 结论。

详细状态见 [docs/final-acceptance-report.md](docs/final-acceptance-report.md)。

当前公开 APK 的版本、缺陷数量、类别分布和完整清单见 [docs/benchmark-apk-profile.md](docs/benchmark-apk-profile.md)（私有）。

## 目录结构

```text
app/                  # control / benchmark / diagnostic / blind / blindControl
explorer/             # 项目内 Reference Explorer 测试模块
ground-truth/         # 私有真值、来源、补丁与盲测清单
verification/         # 原始证据归档、重复性、审计与实验运行器
diagnostics/          # 探针生成、漏斗分析与扰动报告
evaluator/            # Python 独立评分器
tools/                # Reference Explorer 宿主与配置
experiments/          # 协议、真实冒烟、诊断与基线状态
dist/public/          # 常规公开 APK
dist/blind/           # 独立盲测 APK
docs/                 # 构建指南、验收报告与发布清单
```

构建、验证和实验命令见 [docs/build-and-verification-guide.md](docs/build-and-verification-guide.md)。
