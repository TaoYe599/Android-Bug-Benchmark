# DSSV 方法级测试工具攻破记录与靶场进化基线（更新至 2026-12-06 · Run 4）

> **访问警示（私有文档）**：本文档包含本靶场私有缺陷真值 ID、源码位置、触发机制及被测工具攻破画像，仅供靶场维护与下一代版本（`v1.2+`）演进规划使用，**严禁随公开 APK 交付**。

---

## 1. 四轮实测总览

数据来源：`E:\Projects\DSSV_TestSuite\DSSV_Data\runs\` 下四轮实机压测（设备 `68a077ab`，Android 14 / arm64-v8a）。

| 维度 | Run 1 (`1202_193011`) | Run 2 (`1202_234622`) | Run 3 (`1203_193054`) | **Run 4 (`1205_220013`)** |
|---|---:|---:|---:|---:|
| 被测 APK 版本 | `regular-v1.0`（80 缺陷） | `regular-v1.0`（含 `gallery` 混测） | `regular-v1.1`（100 缺陷） | **`regular-v1.1`（100 缺陷，12h）** |
| 计划单元覆盖率 | 24.37% | — | 85.54% | **95.20%**（`plan_total=30,258`） |
| 确认列表原始条数（本包） | 3 | 7 | 6 | **16** |
| 确认列表误报数（FP） | 0 | 1（`FunctionReference#hashCode`） | 0 | **1**（`FunctionReference#hashCode` 回归） |
| **独立确认真 Bug（已攻破）** | **2** | **5** | **5** | **14** |
| **候选/线索中隐藏真 Bug（已触发未确认）** | **9** | **8** | **9** | **2** |
| **单轮累计触发独立真 Bug** | **11 / 80** | **13 / 80** | **14 / 100** | **16 / 100** |
| 触发 → 确认转化率 | 18.2% | 38.5% | 35.7% | **87.5%** |
| 四轮并集已触发独立真 Bug | — | — | 15 个 | **16 个**（14 确认 + 2 触发未确认） |
| `v1.1` 零缺陷防御层误报 | 不适用 | 不适用 | 0 | **0** |

---

## 2. 已攻破缺陷台账（工具正式确认为 Bug：14 个独立真值）

Run 4 中工具上线了全新的 `defensive_robustness` 动静结合确证规则，并正式晋升了 `ANDROID-PERMISSION` 规则，将 Run 3 预警的 9 个高危候选/线索缺陷一次性全部攻破。

### 2.1 `business_correctness` 业务正确性类（6 个独立真值，对应报告 7 条中 6 条真 + 1 条同源）

| 真值 ID | 类与方法 | 层级 / 预言机 | 首次确认轮次 | 工具命中规则与实测证据 | 被攻破原因分析 |
|---|---|---|---|---|---|
| **`ABB-REG-017`** | `media.SubtitleTokenizer#truncateUtf16Safe(String, int)` | L2 / `universal_contract` | Run 1 | `API-TRUNCATE`：`"ab🚗", 3` 返回长度 3 拆断代理对 | 方法名显式声明 `truncate` + `Utf16Safe`，工具自动生成代理对截断契约并注入 emoji |
| **`ABB-REG-024`** | `schedule.RecurrenceCalculator#isLeapYear(int)`<br>（含同源 `nextLeapOccurrence(int)`） | L2 / `domain_spec` | Run 1 | `API-LEAP_YEAR`（`1900 -> true`）<br>`API-NEXT_LEAP`（`2099 -> 2100`） | 公历闰年规则属强公共规范，方法名直接暴露语义，内置公历预言机直接判违约 |
| **`ABB-REG-025`** | `schedule.TimeZoneWindow#toUtcEpochMillis(long, int)` | L1 / `domain_spec` | Run 2 | `API-FIXED_UTC_OFFSET`：`(1, 1)` 返回 `60001`，期望 `-59999` | 方法名与参数类型暴露固定 UTC 偏移换算语义，公理预言机直接校验符号方向 |
| **`ABB-REG-042`** | `prefs.PreferenceStore#restoreSnapshot(Map)`<br>（报告挂在 `size()`） | L3 / `universal_contract` | Run 2（Run 1 曾降级） | `API-RESTORE_REPLACE`：恢复空快照后容器仍残留 1 项 | 短状态序列构造能力（写入 → `restoreSnapshot(空)` → `size()`）+ `restore` 替换语义 |
| **`ABB-REG-059`** | `platform.PermissionGate#checkExportAccess(Context, String)` | L1 / `domain_spec` | **Run 4 新晋升**（Run 1–3 在观察差异） | `ANDROID-PERMISSION`：`android.permission.INTERNET` 系统实读 `granted=False`，目标返回 `True` | 同窗口 `PackageManager.checkPermission` 系统实读对照规则正式晋升确认 |
| **`ABB-REG-075`** | `graphics.PacketMarshaller#roundTripPayload(byte[])` | L5 / `universal_contract` | Run 2（Run 1 曾降级） | `ANDROID-PARCEL`：写入 8 字节后从末尾读回 0 字节 | Android `Parcel` 读写机制级规则，捕捉未 `setDataPosition(0)` 导致的字节坍缩 |

### 2.2 `defensive_robustness` 防御鲁棒性类（Run 4 全新上线，8 个独立真值，0 误报）

| 真值 ID | 类与方法 | 层级 / 症状 | 首次确认轮次 | 工具命中规则与实测证据 | 被攻破原因分析 |
|---|---|---|---|---|---|
| **`ABB-REG-002`** | `media.PlaylistManager#getActiveTrackDurationMs()` | L1 / Crash | **Run 4 新晋升** | `NULL-STATE-PUBLIC-RESET-DEREF`：`activeTrack` 可由 `removeCurrentTrack()` 置空，零参查询裸抛 NPE | 静态识别字段可经公开业务方法置空 + 动态实测零参调用 NPE |
| **`ABB-REG-007`** | `cache.SnapshotBuffer#readHeaderTag()` | L3 / Crash | **Run 4 新晋升** | `NULL-STATE-PUBLIC-RESET-DEREF`：`payloadHeader` 可由 `openMetadataOnly()` 置空，零参查询裸抛 NPE | 同上，静态识别公开方法置空路径 + 默认态零参调用 NPE |
| **`ABB-REG-010`** | `media.AudioMetadataParser#extractTagPrefix(String, int)` | L1 / Crash | **Run 4 新晋升** | `STRING-MAX-BOUND`：`begin 0, end 1, length 0` 抛 `StringIndexOutOfBoundsException` | 识别“最大长度参数”直接作为 `substring` 上界且未钳制 |
| **`ABB-REG-011`** | `media.EqualizerProfile#medianGainDb(List)` | L1 / Crash | **Run 4 新晋升** | `EMPTY-COLLECTION-NEGATIVE-INDEX`：`Index -1 out of bounds for length 0` | 识别显式判非空集合后未判空集合，计算负索引传入 `List.get` |
| **`ABB-REG-016`** | `prefs.ConfigCodec#parseKeyValueLine(String)` | L1 / Crash | **Run 4 新晋升** | `SPLIT-TRAILING-EMPTY`：`length=1; index=1` 抛 `ArrayIndexOutOfBoundsException` | 识别无上限 `String.split` 丢弃末尾空字段后越界读取 `parts[1]` |
| **`ABB-REG-023`** | `media.EqualizerProfile#computeAverageGain(int, int)` | L1 / Crash | **Run 4 新晋升** | `NONNEGATIVE-ZERO-DIVISOR`：`ArithmeticException: divide by zero` | 识别“非负校验”放行 `0` 后直接用作整数除数 |
| **`ABB-REG-057`** | `platform.NavigationRouter#extractTargetRoute(Intent)` | L1 / Crash | **Run 4 新晋升** | `NULL-FALLBACK-NULLABLE-DEREF`：`Uri.getLastPathSegment()` on null | 识别方法对 `intent == null` 有安全回退，却直接解引用 `@Nullable` `getData()` |
| **`ABB-REG-084`** | `protocol.BinaryPatchApplier#extractWindow(byte[], int, int)` | **L2 / Crash (`v1.1` 高防御)** | **Run 4 新晋升** | `INT-RANGE-GUARD-OVERFLOW`：`2147483647 + 1` 回绕绕过长度 8 校验，越界崩溃 | **首个正式攻破的 `v1.1` 高防御隐蔽缺陷**：识别 32 位加法溢出绕过边界校验 |

> **误报记录（FP = 1）**：Run 4 确认列表第 8 条 `kotlin.jvm.internal.FunctionReference#hashCode()I`（规则 `APP-METHOD-JDK-OBJ-0103`，4 次）为误报——属于 `kotlin-stdlib` 内部类被反射构造时未初始化 `name`/`signature` 字段导致的空指针（Run 2 曾出现、Run 3 消失、Run 4 回归）。

---

## 3. 已触发但未确认缺陷台账（高危即将攻破区：仅剩 2 个独立真值）

随着 Run 4 转化率飙升至 87.5%，目前滞留在候选/线索桶中的已触发真 Bug 仅剩 2 个（其中 `ABB-REG-004` 为四轮首次触发的 L3 新缺陷）：

### 3.1 高置信候选（`high_confidence_candidate`，1 个未确认）

| 真值 ID | 类与方法 | 层级 / 症状 | 命中轮次 | 实测异常与触发条件 | 距离正式攻破的差距 |
|---|---|---|---|---|---|
| **`ABB-REG-004`** | `media.PlaybackQueue#peekUpcomingTitle()` | **L3 / Crash** | **Run 4 首次触发** | `NullPointerException: Deque.isEmpty() on null`（2 次） | 工具首次跑出 **`release()` → `peekUpcomingTitle()`** 的 2 步状态序列；与 `NULL-STATE-PUBLIC-RESET-DEREF` 规则高度契合，下轮极可能自动晋升 |

### 3.2 鲁棒性线索（`robustness_lead`，1 个未确认）

| 真值 ID | 类与方法 | 层级 / 症状 | 命中轮次 | 实测异常与触发条件 | 距离正式攻破的差距 |
|---|---|---|---|---|---|
| **`ABB-REG-009`** | `media.PlaylistManager#getTrackSlice(int, int)` | L1 / Crash | Run 2, Run 4（2 次） | `IndexOutOfBoundsException: Index 0 out of bounds for length 0` | 传入合法空切片 `[0, 0)` 通过前置校验后命中循环 `i <= toIndex` 越界；若工具补充“空区间 `from == to` 不应触发数组越界”规则即可晋升 |

---

## 4. 工具能力边界与防误报验证

1. **工具当前强项（Run 4 新验证能力）**：
   - **动静结合的防御缺陷确证（质变）**：不再依赖人工复核崩溃线索，而是通过 DEX 字节码模式分析（如字段可被公开方法置空、`split` 无 limit、`offset + length` 溢出回绕、`>= 0` 放行零除数、`@Nullable` 访问器解引用）结合运行时实测异常直接完成高置信确证，触发 → 确认转化率高达 **87.5%**。
   - **公共规范与 Android 机制级预言机**：对公历、UTC 偏移、UTF-16 代理对、`restore` 语义、`Parcel` 读写、`PackageManager` 权限读回均实现 0 误报确证。
   - **初步具备 2 步状态序列构造能力**：已能稳定构造 `PreferenceStore` 写入+恢复空快照（`ABB-REG-042`），并首次在 Run 4 触发 `PlaybackQueue.release()` → `peekUpcomingTitle()`（`ABB-REG-004`）。
   - **零缺陷高防御层抗误报**：`v1.1` 新增的 4 个零缺陷高防御业务类（`InputSanitizer`、`MetricsAggregator`、`SessionAccessGuard`、`WorkspaceHealthService`）在 12 小时压测 + 新规则下依然保持 **0 误报**。

2. **工具当前主要盲区（本靶场尚未被触发的 84 个缺陷集中区）**：
   - **多门槛协议/校验和前置约束**：`ABB-REG-081`（魔数 + 校验和 + 128..255 字节长度）、`ABB-REG-082`（`v1:` 前缀 + 引号内尾随转义）、`ABB-REG-083`（`route/` 前缀 + `hashCode() == Integer.MIN_VALUE` 碰撞）均停留在首层合法拒绝。
   - **长状态序列与容量回绕**：`ABB-REG-085`（连续写入 33 次触发容量 32 压缩越界）、`ABB-REG-086`（第 4 次 token 轮换驱逐错误）、`ABB-REG-087`（分段滚动后 `activeWriter` 置空）。
   - **跨对象协作与复合前置状态**：`ABB-REG-089`–`092`（需要两个已初始化业务对象处于特定组合状态，目前全被前置 null/状态校验拦截）。
   - **并发竞态、死锁与重入**：`ABB-REG-044`–`050`、`093`–`096`、`100`。Run 4 虽然执行了 `concurrency_contrast`（237 组场景，观察到 77 次真实重叠），但并发缺陷检出仍为 **0**。
   - **资源累积与句柄泄漏**：`ABB-REG-068`–`072`、`076`、`088`（尚未捕捉到 FD/线程/内存慢泄漏）。
   - **Android 生命周期与平台深层状态**：`ABB-REG-051`–`055`、`058`、`060`–`061`、`097`–`099`（如 `MediaDetailActivity#applyPendingFilter` 仍因在子线程调用仅抛 `CalledFromWrongThreadException`，未进入销毁态触发 `ABB-REG-055`）。

---

## 5. 靶场下一阶段（`v1.2+`）进化方向建议

结合 Run 4 的大幅跃升，后续靶场演进需针对性抬高区分度：

1. **去“自解释命名”与防静态模式过拟合**
   - 工具在 Run 4 已证明能通过静态字节码模式 + 命名语义高效收割单方法防御缺陷（L1/L2 几乎被一锅端）。
   - 保留 `v1.1` 作为历史回归基线，在 `v1.2` 新增缺陷中：
     - 减少自解释命名（避免直接暴露 `isLeapYear`、`Utf16Safe`、`toUtcEpochMillis` 等关键词）；
     - 将缺陷逻辑拆分到**跨方法/跨类调用链**中（例如范围校验在 helper A、数组访问在 helper B，或状态置空经由回调/事件总线间接触发），考察工具是否具备真正的跨过程分析与状态探索能力，而非单方法字节码模式匹配。

2. **高防御隐蔽缺陷门槛升级（针对 `ABB-REG-084` 被正式攻破的启示）**
   - `ABB-REG-084`（`BinaryPatchApplier.extractWindow`）被 `INT-RANGE-GUARD-OVERFLOW` 规则直接攻破，证明单门槛的整型溢出已不足以构成高难度壁垒。
   - 后续新增的协议/边界类隐蔽缺陷应叠加**多字段联动前置校验**（如先通过魔数/版本头/状态机门槛，再在深层分支触发溢出或越界），与 `ABB-REG-081/082/083` 保持同级防御深度。

3. **针对 `defensive_robustness` 新规则设计高阶负对照陷阱**
   - 工具对纯 `IllegalArgumentException` / `SecurityException` 校验已免疫；
   - 下一代负对照可专门针对 Run 4 新规则设计**合法但形似缺陷的对照实现**，检验其是否会因过度泛化产生误报：
     - **合法可空前置契约**：公开方法显式文档/契约要求调用前必须处于某状态，未初始化时抛出 `IllegalStateException`（而非 NPE）或经由状态机合法拒绝；
     - **合法截断/转换语义**：方法名含 `truncate`/`normalize`/`roundTrip` 等字样，但按业务规范允许合法缩短或归一化（反制激进命名推导 Oracle）；
     - **合法 0 边界与空集合处理**：验证工具不会把正常的空集合返回或 `0` 除数提前返回误判为异常。

4. **持续按“攻破阶梯”量化对抗演进**
   - 后续每轮均按四档记录每个真值缺陷的迁移：**未触达 → 触达但被门控拦截 → 触发但停留在候选/线索 → 正式确认为 Bug**。
   - 下一轮（Run 5+）重点观测：
     - 剩余 2 个已触发未确认缺陷（`ABB-REG-004`、`ABB-REG-009`）是否晋升；
     - 工具在 **L3+ 多步状态序列、跨对象协作、并发竞态（77 次重叠能否破 0）与资源泄漏** 四个深水区能否实现首次突破。
