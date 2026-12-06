# Android Bug Benchmark 最终验收报告

| 项目 | 内容 |
|---|---|
| 验收日期 | 2026-11-26 |
| 验收结论 | **OPEN** |
| 阻塞项 | 正式基线需要 10 轮 × 28800 秒；旧冻结原件不可恢复、盲测独立会话证明缺失、Git 提交哈希不可用、045 扰动结论仍为 INCONCLUSIVE |
| 隔离环境 | 不纳入验收 |
| 工具能力结论 | 不发布；当前没有候选版本比较 |

## 1. 第 12 节硬性条件核对

| 条件 | 结果 | 证据 |
|---|---|---|
| 80 个常规 VERIFIED + 至少 20 个独立盲测 | **PASS** | regular 80；blind 25 |
| 每个缺陷有前置条件、验证、修复对照和实机证据 | **PASS** | RAW_ARCHIVE 与严格真值校验 |
| 正常对照、历史来源、非 Crash、类别和层级达标 | **PASS** | 36 负对照；25 历史来源；51 非 Crash；配额一致 |
| 正式 APK 不含答案、测试、探针和缺陷 ID | **PASS** | 四种 APK 泄漏审计 |
| SUT 无法读取私有资料 | **N/A** | 用户决定不建设隔离环境 |
| 评分器测试通过，结果可追溯 | **PASS** | 122 项 Python 测试；严格检查 PASS |
| 去重与合法拒绝判定正确 | **PASS** | 评分器回归测试 |
| 正式与诊断分开报告 | **PASS** | smoke-real-11 与 diagnostic-real-17 |
| 完成实机正式基线 | **RUNNING** | formal-baseline-status.json；尚未完成 10 个有效轮次 |
| 安全停止、恢复、清理和重复安装 | **PASS** | 每轮 setup/cleanup 命令与设备日志 |

## 2. 已交付资产

- 常规 APK：`dist/public/pockethub-regular-v1.0.apk`。
- 盲测 APK：`dist/blind/pockethub-blind-v1.0.apk`。
- 私有诊断 APK：`app/build/outputs/apk/diagnostic/debug/app-diagnostic-debug.apk`。
- 真值：`ground-truth/regular-v1.0.json`、`blind-v1.0.json`、`diagnostic-v1.0.json`。
- 原始证据索引：`verification/evidence/archive-v1/index.json`。
- Reference Explorer：`tools/reference_explorer.py` 与 `explorer/`。
- 实验运行器：`verification/run_experiment.py`。
- 发布哈希清单：`docs/release-manifest.json`。

## 3. 实测结果

- 常规：80/80 VERIFIED。
- 盲测：25/25 VERIFIED。
- 真实冒烟：N=80，D=4，E=4，U=17，FP=0，检出率 5%，有效证据率 100%，validity=VALID。
- 真实诊断：3/3 会话完整；全量漏斗 `PARTIAL_UNKNOWN`，R/T 保持 `UNKNOWN`，D_diag=3；66 个未插桩缺陷不记为零。
- 扰动对照：80/80 契约用例一致。
- 严格收尾检查：PASS。
- 独立终审：3 个发布阻断修复后复审 PASS，无新阻断；记录见 `verification/evidence/independent-closeout-review.json`。

## 4. 剩余动作

1. 等待 `experiments/formal-baseline-status.json` 中的正式基线完成 10 个有效轮次。
2. 保留全部 10 个有效轮次的原始证据。
3. 由独立终审方复核基线。
4. 基线完成后，把本报告结论从 OPEN 改为建设 PASS。
5. 工具 IMPROVED 必须在候选工具与基线完成比较后单独发布。

## 5. 结论

当前资产、真值、评分器、诊断、盲测和内部探索器均已通过可执行检查。正式基线正在后台运行，尚未完成，因此本项目不能标记为最终建设 PASS，也不能发布工具能力改善结论。若基线进程停止，监视器会把状态改为 `OPEN`，不会继续显示 `RUNNING`。
