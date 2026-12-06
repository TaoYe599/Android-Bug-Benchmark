# Android Bug Benchmark 实施与阶段验收报告

| 项目 | 内容 |
|---|---|
| 报告日期 | 2026-11-26 |
| 基准版本 | `regular-v1.0` / `blind-v1.0` / `regular-v1.0-diagnostic` |
| 验证实机 | `68a077ab`，Android 14 / API 34 / arm64-v8a |
| 隔离环境 | 按项目负责人决定，不纳入验收 |
| 严格收尾检查 | `verification/evidence/closeout-checks-strict.json`，PASS |

## 1. 任务状态

| 任务 | 状态 | 证据 |
|---|---|---|
| 01 隔离环境 | **不纳入验收** | 用户明确移除 |
| 02 正常业务 | **PASS** | Control 三轮 116/116；JVM 87/87；Android 31/31 |
| 03 真值与判定 | **PASS** | 严格 schema、引用、证据哈希、来源定位和回归测试 |
| 04 原型缺陷 | **PASS** | 12 个原型缺陷，L1–L5，9 个非 Crash，全部 VERIFIED |
| 05 评分器 | **PASS** | 四个 CLI；122 项回归测试；严格协议、正式预算与分母校验 |
| 06 首次闭环 | **PASS** | 内部 Reference Explorer 真实冒烟；N=80，D=4，E=4，U=17，FP=0 |
| 07 扩展缺陷 | **PASS** | 80/80 VERIFIED；36/36 负对照；25 个历史来源；51 个非 Crash |
| 08 诊断观测 | **PASS** | 三轮诊断会话完整；全量漏斗 PARTIAL_UNKNOWN；22 个 L4/L5 扰动对照中 21 项一致，死锁项标 INCONCLUSIVE |
| 09 独立盲测 | **PASS** | 25/25 VERIFIED；25/25 负对照；23 个非 Crash；APK 零泄漏 |
| 10 基线实验 | **RUNNING** | 正式基线已启动；需要 10×28800 秒，共 80 设备小时 |
| 11 最终验收 | **OPEN** | 正式基线未完成；旧冻结原件、盲测独立会话证明、提交哈希和 045 扰动结论仍有证据缺口 |

## 2. 常规集合

- 缺陷：80 个，全部 `VERIFIED`。
- 主类别：14 类，数量与计划一致。
- 触发层级：L1=20，L2=18，L3=20，L4=12，L5=10。
- 非 Crash：51 个。
- 历史来源：25 个可定位 issue、修复提交或数据集记录。
- 负对照：36 个，全部 `VERIFIED`；每个缺陷显式绑定控制项，删除或改绑会使严格校验失败。
- 原始归档：Control、Benchmark、L4/L5 重复试验；死锁缺陷追加试验后共 4/20 复现，满足入库门槛。

## 3. 盲测集合

- 缺陷：25 个，全部 `VERIFIED`。
- 非 Crash：23 个。
- 负对照：25 个，全部 `VERIFIED`。
- 与常规集合无相同类/方法位置或行为签名。
- 盲测 APK：`dist/blind/pockethub-blind-v1.0.apk`，零泄漏。

## 4. 诊断与扰动

- 诊断 APK 只包含私有探针和会话记录器。
- 正式 Benchmark APK 不含探针、缺陷 ID 或测试类。
- 三轮诊断会话均完整；全量 N=80 漏斗为 `PARTIAL_UNKNOWN`，R/T 为 `UNKNOWN`，66 个未插桩缺陷保持未知，D_diag=3。
- 14 个可观测缺陷中，每轮观测到 2 个 REACHED、0 个 TRIGGERED；3 个工具检出项均属于未插桩集合，单列为 `unobservable_detected_ids`，不要求不存在的探针。
- 三轮诊断会话均由设备端 `DEVICE_BROADCAST` 结束标记关闭；宿主不再补写 SESSION_END。
- DiagnosticObservabilityTest 4/4 通过，原始 XML 已归档到 archive-v1。
- Instrumentation 专项验证 9 个精确 TRIGGER；其余探针保持 REACHED 或 UNKNOWN。
- Benchmark 与 Diagnostic 的 80 个契约用例状态及可取得异常类型全部一致。
- JVM 记录器不依赖 Android stub；设备记录器使用同一目标 ClassLoader。

## 5. Reference Explorer

- 项目内 `com.android.test` 模块。
- 只消费普通 APK 和通用 JSON 配置。
- 拒绝真值、答案、缺陷和验证字段。
- safe mode 跳过 `.diag.` / `.diagnostics.` 控制包。
- 静态方法清单标记 `STATIC_ONLY`，不计为运行时覆盖。
- 真实冒烟：200 次通用调用产生 21 个候选；D=4，E=4，U=17，FP=0，检出率 5%，有效证据率 100%。
- 冒烟与诊断证据分别封存在 `evidence_manifest.json`；恢复运行时会重验哈希并复用有效轮次。
- 目标 APK 在设备上的安装哈希必须与输入哈希一致。

## 6. 评分与报告

- 严格真值校验：regular、prototype、blind、diagnostic 全部通过。
- APK 泄漏审计：benchmark、control、diagnostic、blind 全部通过。
- Python 回归：evaluator 45、verification 38、diagnostics 11、tools 28，共 122 项通过。
- 正式基线独立审计器：`verification/audit_formal_baseline.py`；运行中或证据不足时输出 OPEN，不自动改 PASS。
- 公开报告不包含缺陷 ID、源码位置、触发条件或答案路径。
- 独立终审：`verification/evidence/independent-closeout-review.json`；3 个发布阻断修复后复审 PASS，无新阻断。
- 正式基线状态：`experiments/formal-baseline-status.json`，RUNNING；只有进程存活且未完成时才报告 RUNNING。

## 7. 剩余工作

1. 等待正式基线在指定实机完成 10 轮，每轮 28800 秒。
2. 每轮恢复初始状态并保存原始报告、日志、配置和设备信息。
3. 有效轮次不足 10 轮时继续保持 OPEN。
4. 基线完成后由独立终审方复核并发布建设 PASS。
5. 只有候选工具与基线完成正式比较后，才可发布 IMPROVED、REGRESSED 或 INCONCLUSIVE。
