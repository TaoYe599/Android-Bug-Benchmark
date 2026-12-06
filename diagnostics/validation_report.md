# Android Bug Benchmark (ABB) 私有诊断构建验证报告

| 项目 | 内容 |
|---|---|
| 对应任务 | 实施计划第 4.3 节、第 7.3 节、第 9.3 节、任务 08 |
| 验证日期 | 2026-11-25 |
| 验证实机 | `68a077ab` (`desaysv_iCockpit_system`, Android 14 / API 34, `arm64-v8a`) |

## 1. 隔离性与零泄漏核验

- 私有观测类 `com.desaysv.bugbenchmark.diag.DiagRecorder` 仅存在于 `app/src/diagnostic/` 源集。
- `app/src/benchmark/`（正式缺陷 APK）与 `app/src/control/`（正常对照 APK）不包含 `DiagRecorder` 源码、字节码或任何缺陷 ID 字符串。
- 自动化 DEX/资源/Manifest 审计结果（`verification/audit_apk_leakage.py`）：
  - `app-benchmark-debug.apk`: `passed = true`, `leak_count = 0`
  - `app-control-debug.apk`: `passed = true`, `leak_count = 0`
  - `app-diagnostic-debug.apk` (`--allow-diagnostic`): `passed = true`, `leak_count = 0`（确认无测试类或真值路径泄漏）

## 2. 到达（R）与触发（T）独立观测验证

在实机 `68a077ab` 上通过 `DiagnosticObservabilityTest` (`connectedDiagnosticDebugAndroidTest`) 验证：

1. **到达但未触发（`REACHED` ≠ `TRIGGERED`）**：
   - 使用正常非空专辑名调用 `MediaTrack.formatDisplaySubtitle()`：`DiagRecorder` 记录 `ABB-REG-001` 为 `REACHED`，未记录 `TRIGGERED`。
   - 使用正常 JSON 字符串调用 `ConfigCodec.decodeJsonNickname()`：`DiagRecorder` 记录 `ABB-REG-018` 为 `REACHED`，未记录 `TRIGGERED`。
2. **触发事件（`TRIGGERED`）与持久化**：
   - 合法前置条件满足缺陷触发条件时，`DiagRecorder` 准确记录 `TRIGGERED` 并追加写入应用私有 JSONL 文件（`abb_diag_verify.jsonl`），覆盖 `ABB-REG-001`, `018`, `022`, `056`, `062`, `068`, `069`。
   - 内存缓冲具备有界上限（`MAX_BUFFERED_EVENTS = 2048`），重复命中仅计数不无限追加日志，I/O 失败被吞并避免扰动业务逻辑。

## 3. 扰动边界与使用规范

- `diagnostic` 产物仅供独立评分方在隔离环境中运行冻结工具版本以分析 `N >= R >= T >= D_diag` 诊断漏斗。
- 严禁将 `diagnostic` APK 交付给被测工具开发方，亦不得将 `diagnostic` 轮次的 `R/T` 数据与正式无探针 APK 的不同轮次拼接为同一漏斗。
- 对于进程崩溃后日志丢失或无法观测的事件，`evaluator` 与 `diagnostics/analyze_diagnostics.py` 强制标记为 `UNKNOWN` 而非 `0`。
