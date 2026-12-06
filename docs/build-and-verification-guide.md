# Android Bug Benchmark (ABB) 构建、验证与评分操作指南

## 1. 构建产物说明

当前公开 APK 档案由以下命令从真值和 APK 字节生成：

```powershell
python verification/generate_benchmark_profile.py
```

输出为 `docs/benchmark-apk-profile.md`，包含版本、SHA-256、缺陷分布和完整清单。该文档私有，不随 APK 交付。

本工程通过 Gradle `productFlavors`（`edition` 维度）隔离五种构建产物。各版本共享相同包名（`com.desaysv.bugbenchmark`）、签名配置、ABI 与主要业务契约：

| Flavor | Gradle 构建命令 | 用途 | 交付权限 |
|---|---|---|---|
| `control` | `.\gradlew.bat :app:assembleControlDebug` | 无已知缺陷的正常对照 APK | 私有（仅负对照/复核） |
| `benchmark` | `.\gradlew.bat :app:assembleBenchmarkDebug` | 冻结的 100 缺陷正式评分 APK（零探针、零缺陷 ID） | 公开交付给 SUT（仅 APK + `dist/public/USAGE.md`） |
| `diagnostic` | `.\gradlew.bat :app:assembleDiagnosticDebug` | 私有到达/触发诊断 APK | 高度私有（绝不交给 SUT 开发方） |
| `blind` | `.\gradlew.bat :app:assembleBlindDebug` | 独立盲测缺陷 APK | 仅在盲测阶段提供 |
| `blindControl` | `.\gradlew.bat :app:assembleBlindControlDebug` | 盲测修复对照 APK | 私有 |

## 2. 独立验证命令

构建使用本机 JDK 27；`gradle/gradle-daemon-jvm.properties` 不绑定具体安装路径，也不自动下载 JDK。

### 2.1 正常对照全绿验证（Control = 144/144 PASS）

```powershell
$env:ANDROID_SERIAL="68a077ab"
.\gradlew.bat :app:testControlDebugUnitTest :app:connectedControlDebugAndroidTest --console=plain
```

### 2.2 正式缺陷成对验证（Benchmark = 44/44 负对照 PASS，100/100 缺陷契约 RED）

```powershell
$env:ANDROID_SERIAL="68a077ab"
.\gradlew.bat :app:testBenchmarkDebugUnitTest :app:connectedBenchmarkDebugAndroidTest --continue --console=plain
python verification/run_paired_verification.py --flavor benchmark --out verification/evidence/benchmark_run1.json
```

### 2.3 重复性验证与原始证据归档（3x 确定性 + 10x L4/L5）

```powershell
python verification/run_repeatability.py
```

脚本默认重新执行全部轮次。每轮保存命令、stdout、stderr、退出码、设备状态、APK/配置哈希和原始 JUnit XML。只有使用 `--reuse-complete` 且索引、哈希、APK、配置和设备全部匹配时，脚本才复用旧轮次。

### 2.4 诊断可观测性原始 XML

```powershell
python verification/run_diagnostic_observability.py --serial 68a077ab
```

该命令只运行 DiagnosticObservabilityTest，并把原始 JUnit XML、命令、退出码和设备状态写入 archive-v1。

### 2.5 APK 零泄漏审计

```powershell
python verification/audit_apk_leakage.py --apk app/build/outputs/apk/benchmark/debug/app-benchmark-debug.apk
python verification/audit_apk_leakage.py --apk app/build/outputs/apk/control/debug/app-control-debug.apk
python verification/audit_apk_leakage.py --apk app/build/outputs/apk/diagnostic/debug/app-diagnostic-debug.apk --allow-diagnostic
```

隔离环境不纳入本项目验收。

## 3. 独立评分器 CLI (`evaluator`)

```powershell
# 1. 运行全部回归测试
python -m unittest discover -s evaluator/tests -v

# 2. 严格校验真值清单、测试引用、RAW_ARCHIVE 证据和哈希
python -m evaluator validate --manifest ground-truth/regular-v1.1.json --strict --check-evidence-files

# 3. 严格评分单轮结果；实验清单必须由评分方冻结
python -m evaluator score --run <scoring_report.json> --truth ground-truth/regular-v1.1.json --experiment-manifest <frozen_protocol.json> --out <scored_run.json>

# 4. 生成私有明细与公开脱敏报告
python -m evaluator report --experiment <scored_dir> --private-out <private_dir> --public-out <public_dir>

# 5. 双版本协议兼容校验与统计比较
python -m evaluator compare --baseline <baseline_dir> --candidate <candidate_dir> --protocol experiments/protocol-v1.1.json
```

`experiments/smoke-run/` 是历史接入样例，不是正式 SUT 运行证据。

## 4. 收尾检查

```powershell
python verification/run_closeout_checks.py --out verification/evidence/closeout-checks.json
python verification/run_closeout_checks.py --out verification/evidence/closeout-checks-strict.json --strict-manifests
```

严格检查只有在真值迁移完成后才应通过。未通过时保留报告，不把旧聚合证据改成 `RAW_ARCHIVE`。

## 5. 盲测证据归档

```powershell
python ground-truth/build_blind_manifest.py
python verification/run_repeatability.py --blind
python ground-truth/build_blind_verified_manifest.py
python -m evaluator validate --manifest ground-truth/blind-v1.1.json --strict --check-evidence-files
```

## 6. 内部 Reference Explorer

```powershell
python tools/reference_explorer.py --apk dist/public/pockethub-regular-v1.1.apk --config tools/reference_explorer_config.example.json --out experiments/reference-smoke --budget-seconds 60 --serial 68a077ab --target-variant benchmarkDebug
```

Explorer 只消费普通 APK 和通用配置。静态方法清单不是运行时覆盖，异常报告只是候选，必须由评分器离线判定。

## 7. 真实实验运行器

```powershell
python verification/run_experiment.py --mode smoke --apk dist/public/pockethub-regular-v1.1.apk --truth ground-truth/regular-v1.1.json --explorer-config tools/reference_explorer_config.example.json --out experiments/smoke-real --serial 68a077ab
```

正式基线使用 `--mode formal` 和 `tools/reference_explorer_formal_config.json`。每轮预算为 28800 秒，最少 10 个有效轮次。运行器会检查预算是否实际消耗；设备不可用、工具提前结束或有效轮次不足时，状态保持 `OPEN`。评分 API 也会拒绝未消耗正式预算的 `COMPLETED` 轮次。

```powershell
python verification/run_experiment.py --mode formal --apk dist/public/pockethub-regular-v1.1.apk --truth ground-truth/regular-v1.1.json --explorer-config tools/reference_explorer_formal_config.json --out experiments/formal-baseline --serial 68a077ab
```

正式配置使用 20000 条 reservoir 采样，覆盖整个运行时段，并在摘要中记录 `runtime_events_total` 与 `runtime_events_truncated`。运行器按设备侧耗时和 `BUDGET_REACHED` 判定预算是否完成。日志上限不等于调用数上限。

后台运行期间，可用独立监视器更新进度状态。监视器检查 `runner.pid` 对应的进程；进程不存在时，状态改为 `OPEN`。实验完成后，`evidence_manifest.json` 记录全部原始证据的 SHA-256。

```powershell
python verification/monitor_formal_baseline.py --baseline-dir experiments/formal-baseline --status-file experiments/formal-baseline-status.json --interval-seconds 60
```

主机中断后，使用相同输入和以下命令恢复。运行器会重新评分已有轮次，只复用证据哈希、预算、清理和协议均有效的轮次。冻结输入或运行参数变化时，恢复失败关闭。

```powershell
python verification/run_experiment.py --mode formal --apk dist/public/pockethub-regular-v1.1.apk --truth ground-truth/regular-v1.1.json --explorer-config tools/reference_explorer_formal_config.json --out experiments/formal-baseline --serial 68a077ab --resume
```

## 8. 正式基线独立审计

10 轮完成后运行以下命令。审计器重验冻结输入、10 个有效轮次、设备侧预算、协议签名、清理状态、原始证据哈希和公开报告脱敏。基线仍在运行或证据不足时，审计状态为 `OPEN`，退出码为 2。后台监视器在检测到最终状态和证据封存后也会自动执行同一审计，并把结果写入 `formal-baseline-status.json`。

```powershell
python verification/audit_formal_baseline.py --baseline-dir experiments/formal-baseline --out verification/evidence/formal-baseline-audit.json
```
