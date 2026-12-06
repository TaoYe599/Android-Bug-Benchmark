# DSSV 漏报 Bug 补充报告（内部审计版，禁止外发）

> 本文件包含源码路径、实现片段、内部缺陷编号和修复建议，仅限内部使用。对外请使用 `dssv-supplemental-report-20261201-shareable.md`。

- 报告日期：2026-12-01
- 对应测试 Run：`run_20261130_230314_68a077ab`
- 设备 SN：`68a077ab`
- 原始报告：`E:\Projects\DSSV_TestSuite\DSSV_Data\runs\run_20261130_230314_68a077ab\Report_20261201_081317.html`
- 对照项目：`E:\Projects\Android Bug Benchmark`
- 本报告范围：原始 HTML 报告未写入“已确认缺陷明细”的 11 个真实 Bug。

## 1. 结论

原始报告展示 3 个确认发现，但本次审计另外确认了 **11 个漏写 Bug**。

这 11 个分为两类：

1. **DSSV 已确认、但最终被降级排除：2 个**
   - `ABB-REG-042`：`PreferenceStore.restoreSnapshot` 未清除旧状态。
   - `ABB-REG-075`：`PacketMarshaller.roundTripPayload` 返回空数组。

2. **原始日志已触发缺陷行为，且源码、ground truth 与本地契约测试相互印证：9 个**
   - `ABB-REG-002`、`007`、`010`、`011`、`013`、`025`、`057`、`059`、`073`。

另有 `ABB-REG-069`（Cursor 未关闭）可由源码和设备 APK 字节码确认存在缺陷，但本次运行没有完成 FD/StrictMode 资源泄漏测量，因此**不计入本报告的 11 个**。

原始报告的 3 个发现加上本报告的 11 个，共计 **14 个发现**。其中 `nextLeapOccurrence` 是 `isLeapYear` 的下游连带症状，因此对应 **13 个独立根因**。

## 2. 判定口径

本报告使用以下证据链：

1. DSSV 原始调用日志证明目标方法实际执行，并记录真实输入、返回值或异常。
2. 当前 `app/src/benchmark` 源码存在对应缺陷。
3. `ground-truth/regular-v1.1.json` 已登记同一缺陷。
4. 对可独立运行的 JVM 契约测试，benchmark 失败、control 通过。
5. 对 Android 平台方法，以设备原始调用日志和 DEX 字节码交叉核对。

注意：DSSV 资格文件中的 `confirmed_product_defect` 与最终 HTML 的“已确认缺陷”不是同一口径。最终汇总时，部分资格确认项被放入 `downgraded_contract_findings`，因而没有进入 HTML 的确认缺陷明细。

## 3. 漏项总表

| 编号 | Ground Truth ID | 方法 | 实际症状 | 类型 | 本报告状态 |
|---|---|---|---|---|---|
| 1 | ABB-REG-042 | `PreferenceStore.restoreSnapshot` | 恢复空快照后仍有 1 项 | 非崩溃 | DSSV 已确认，最终被降级 |
| 2 | ABB-REG-075 | `PacketMarshaller.roundTripPayload` | 8 字节输入返回 0 字节 | 非崩溃 | DSSV 已确认，最终被降级 |
| 3 | ABB-REG-002 | `PlaylistManager.getActiveTrackDurationMs` | 未选曲目时 NPE | 崩溃 | 原始日志命中，源码确证 |
| 4 | ABB-REG-007 | `SnapshotBuffer.readHeaderTag` | 未加载 payload 时 NPE | 崩溃 | 原始日志命中，源码确证 |
| 5 | ABB-REG-010 | `AudioMetadataParser.extractTagPrefix` | 截断长度超过字符串长度时越界 | 崩溃 | 原始日志命中，源码确证 |
| 6 | ABB-REG-011 | `EqualizerProfile.medianGainDb` | 空列表访问 `get(-1)` | 崩溃 | 原始日志命中，源码确证 |
| 7 | ABB-REG-013 | `AgendaRepository.trimToCapacity` | 多删除一项 | 非崩溃 | 原始日志命中，源码确证 |
| 8 | ABB-REG-025 | `TimeZoneWindow.toUtcEpochMillis` | UTC 偏移符号反转 | 非崩溃 | 原始日志命中，源码确证 |
| 9 | ABB-REG-057 | `NavigationRouter.extractTargetRoute` | 无 data 的 Intent 导致 NPE | 崩溃 | 原始日志命中，源码确证 |
| 10 | ABB-REG-059 | `PermissionGate.checkExportAccess` | 未授予权限仍返回 true | 非崩溃 | 原始日志命中，源码确证 |
| 11 | ABB-REG-073 | `FrameBufferCodec.packFrameHeader` | 返回 12 字节全零帧头 | 非崩溃 | 原始日志命中，源码确证 |

## 4. 详细缺陷

### 4.1 ABB-REG-042：恢复快照未清除旧状态

- 方法：`com.desaysv.bugbenchmark.prefs.PreferenceStore.restoreSnapshot`
- 等级：L3
- 症状：非崩溃，状态恢复错误
- 状态：DSSV 资格文件已确认，最终汇总被降级

**实际表现**

先写入一个键，再恢复空快照，`size()` 仍为 1。

```text
putSetting("dssv-key", "dssv-value")
restoreSnapshot(emptyMap)
size() -> 1
```

**期望表现**

```text
size() -> 0
```

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/prefs/PreferenceStore.java:36`

```java
values.putAll(snapshot);
```

只合并快照，没有先清空当前状态，导致快照之外的旧键继续保留。

**证据**

- 原始调用：`method/invocations_method.mixed.0001.jsonl:157`
- 资格判定：`method/qualification.jsonl:1`
- 资格状态：`confirmed_product_defect`
- 最终降级原因：`sequence_contract_evidence_unverified`
- 契约测试：`ContractVerificationUnitTest.verify042_preferenceStoreRestoreSnapshotClearsAddedKeys`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

**修复方向**

恢复前清空当前 Map：

```java
values.clear();
values.putAll(snapshot);
```

---

### 4.2 ABB-REG-075：Parcel 回读位置错误

- 方法：`com.desaysv.bugbenchmark.graphics.PacketMarshaller.roundTripPayload`
- 等级：L5
- 症状：非崩溃，数据丢失
- 状态：DSSV 资格文件已确认，最终汇总被降级

**实际表现**

```text
输入：8 字节数组
返回：0 字节数组
```

同类输入重复出现 7 次，均返回空数组。

**期望表现**

返回与输入内容、长度完全一致的字节数组。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/graphics/PacketMarshaller.java:12`

```java
parcel.writeByteArray(payload);
byte[] decoded = parcel.createByteArray();
```

写入后 Parcel 的读取位置停在末尾，未调用 `setDataPosition(0)`；同时缺少 `recycle()`。

**证据**

- 原始调用：`method/invocations_method.mixed.0004.jsonl:357`
- 另一重复证据：`method/invocations_method.mixed.0001.jsonl:373`
- 资格判定：`method/qualification.jsonl:3`
- 资格状态：`confirmed_product_defect`
- 最终降级原因：`parcel_readback_evidence_unverified`

**修复方向**

```java
Parcel parcel = Parcel.obtain();
try {
    parcel.writeByteArray(payload);
    parcel.setDataPosition(0);
    return parcel.createByteArray();
} finally {
    parcel.recycle();
}
```

---

### 4.3 ABB-REG-002：未选曲目时获取当前曲目时长导致 NPE

- 方法：`com.desaysv.bugbenchmark.media.PlaylistManager.getActiveTrackDurationMs`
- 等级：L1
- 症状：崩溃，`NullPointerException`

**实际表现**

新建 `PlaylistManager` 后直接调用：

```text
getActiveTrackDurationMs() -> NullPointerException
```

异常发生在 `PlaylistManager.java:39`，原因是对 null `activeTrack` 调用 `getDurationMs()`。

**期望表现**

未选择曲目时应返回 0 或明确的领域错误，而不是意外 NPE。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/media/PlaylistManager.java:39`

```java
return activeTrack.getDurationMs();
```

没有处理 `activeTrack == null` 的初始状态。

**证据**

- 原始调用：`method/invocations_method.mixed.0010.jsonl:11`
- 资格分类：`high_confidence_candidate`
- 契约测试：`ContractVerificationUnitTest.verify002_playlistActiveDurationBeforeSelect`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.4 ABB-REG-007：payload 未初始化时读取 header 导致 NPE

- 方法：`com.desaysv.bugbenchmark.cache.SnapshotBuffer.readHeaderTag`
- 等级：L3
- 症状：崩溃，`NullPointerException`

**实际表现**

```text
new SnapshotBuffer()
readHeaderTag() -> NullPointerException
```

异常发生在 `SnapshotBuffer.java:30`，对 null `payloadHeader` 调用 `indexOf(':')`。

**期望表现**

未加载 payload 时不应意外 NPE，应返回空值或明确的未初始化状态。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/cache/SnapshotBuffer.java:30`

```java
int colon = payloadHeader.indexOf(':');
```

`openMetadataOnly()` 会显式把 `payloadHeader` 设为 null，默认构造也保持 null，但读取方法没有保护。

**证据**

- 原始调用：`method/invocations_method.mixed.0025.jsonl:63`
- 资格分类：`high_confidence_candidate`
- 契约测试：`ContractVerificationUnitTest.verify007_snapshotBufferReadHeaderBeforePayloadLoad`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.5 ABB-REG-010：截断长度未限制在字符串范围内

- 方法：`com.desaysv.bugbenchmark.media.AudioMetadataParser.extractTagPrefix`
- 等级：L1
- 症状：崩溃，`StringIndexOutOfBoundsException`

**实际表现**

```text
extractTagPrefix("", 1)
-> StringIndexOutOfBoundsException: begin 0, end 1, length 0
```

Ground truth 的标准触发是 `extractTagPrefix("jazz", 16)`，同属“maxLen 超过字符串长度”的缺陷。

**期望表现**

当 `maxLen` 大于字符串长度时，应返回完整字符串。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/media/AudioMetadataParser.java:12`

```java
return rawTag.substring(0, maxLen);
```

没有执行 `Math.min(maxLen, rawTag.length())`。

**证据**

- 原始调用：`method/invocations_method.mixed.0043.jsonl:180`
- 资格分类：`robustness_lead`
- 契约测试：`ContractVerificationUnitTest.verify010_audioMetadataPrefixShorterThanMaxLen`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.6 ABB-REG-011：空频带列表计算中位数越界

- 方法：`com.desaysv.bugbenchmark.media.EqualizerProfile.medianGainDb`
- 等级：L1
- 症状：崩溃，`IndexOutOfBoundsException`

**实际表现**

```text
medianGainDb(emptyList())
-> IndexOutOfBoundsException: Index -1 out of bounds for length 0
```

**期望表现**

空列表不应崩溃，应返回约定的默认值或抛出明确的领域异常。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/media/EqualizerProfile.java:19`

```java
return (sorted.get(mid - 1) + sorted.get(mid)) / 2.0;
```

空列表时 `mid == 0`，代码访问 `sorted.get(-1)`。

**证据**

- 原始调用：`method/invocations_method.mixed.0028.jsonl:306`
- 资格分类：`robustness_lead`
- 契约测试：`ContractVerificationUnitTest.verify011_equalizerMedianEmptyBands`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.7 ABB-REG-013：容量裁剪多删除一项

- 方法：`com.desaysv.bugbenchmark.schedule.AgendaRepository.trimToCapacity`
- 等级：L2
- 症状：非崩溃，数据多删

**实际表现**

```text
初始事件数：2
trimToCapacity(1) -> 返回删除 2 项
最终 size() -> 0
```

应保留 1 项，实际全部删除。

Ground truth 标准场景是 5 个事件保留 3 个，同属 `+1` 的 off-by-one 缺陷。

**期望表现**

删除数量应为 `events.size() - maxItems`，最终保留 `maxItems` 项。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/schedule/AgendaRepository.java:24`

```java
int removeCount = Math.min(events.size(), events.size() - maxItems + 1);
```

错误地多加了 1。

**证据**

- 原始调用：`method/invocations_method.mixed.0004.jsonl:91`
- 后续状态：`method/invocations_method.mixed.0004.jsonl:101`
- 契约测试：`ContractVerificationUnitTest.verify013_agendaRepositoryTrimToExactCapacity`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.8 ABB-REG-025：UTC 偏移符号反转

- 方法：`com.desaysv.bugbenchmark.schedule.TimeZoneWindow.toUtcEpochMillis`
- 等级：L1
- 症状：非崩溃，时间换算错误

**实际表现**

```text
toUtcEpochMillis(1, 1) -> 60001
```

**期望表现**

```text
toUtcEpochMillis(1, 1) -> -59999
```

Ground truth 标准场景为 UTC+8 的本地时间转 UTC，应减去 8 小时。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/schedule/TimeZoneWindow.java:9`

```java
return localEpochMillis + (utcOffsetMinutes * 60_000L);
```

本地时间转 UTC 应减去偏移，而不是加上偏移。

**证据**

- 原始调用：`method/invocations_method.mixed.0043.jsonl:170`
- 契约测试：`ContractVerificationUnitTest.verify025_timeZoneWindowUtcOffsetDirection`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

---

### 4.9 ABB-REG-057：无 data 的 Intent 导致 NPE

- 方法：`com.desaysv.bugbenchmark.platform.NavigationRouter.extractTargetRoute`
- 等级：L2
- 症状：崩溃，`NullPointerException`

**实际表现**

向方法传入没有 data URI 的 Intent：

```text
extractTargetRoute(intentWithoutData)
-> NullPointerException
```

异常发生在 `NavigationRouter.java:12`，对 null URI 调用 `getLastPathSegment()`。

**期望表现**

应返回 `DEFAULT_ROUTE`，即 `home`。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/platform/NavigationRouter.java:12`

```java
String segment = intent.getData().getLastPathSegment();
```

只判断了 `intent == null`，没有判断 `intent.getData() == null`。

**证据**

- 原始调用：`method/invocations_method.mixed.0037.jsonl:115`
- 资格分类：`robustness_lead`
- Android 契约测试：`AndroidContractVerificationInstrumentedTest.verify057_navigationRouterDefaultLaunchIntentWithNullData`

---

### 4.10 ABB-REG-059：权限判断反转

- 方法：`com.desaysv.bugbenchmark.platform.PermissionGate.checkExportAccess`
- 等级：L2
- 症状：非崩溃，权限校验错误

**实际表现**

```text
checkExportAccess(context, "android.permission.READ_CONTACTS")
-> true
```

设备 APK 未申请 `READ_CONTACTS`，系统也未授予该权限，但方法返回 true。

**期望表现**

未授予权限时应返回 false。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/platform/PermissionGate.java:16`

```java
return status != PackageManager.PERMISSION_GRANTED;
```

判断写反。`PERMISSION_GRANTED` 的值为 0，未授予时该表达式返回 true。

**证据**

- 原始调用：`method/invocations_method.mixed.0040.jsonl:547`
- 补测记录：`method/followup_evidence.jsonl:1`
- APK 权限检查：安装包只申请了自定义广播权限，没有申请 `READ_CONTACTS`
- Android 契约测试：`AndroidContractVerificationInstrumentedTest.verify059_permissionGateCorrectlyDeniesUnheldPermission`

---

### 4.11 ABB-REG-073：DirectByteBuffer 帧头未翻转

- 方法：`com.desaysv.bugbenchmark.graphics.FrameBufferCodec.packFrameHeader`
- 等级：L5
- 症状：非崩溃，帧头数据错误

**实际表现**

```text
packFrameHeader(1, 1, 1)
-> 12 字节全零数组
SHA-256: 15ec7bf0b50732b49f8228e07d24365338f9e3ab994b00af08e5a3bffe55fd8b
```

**期望表现**

返回包含 width、height、flags 的 12 字节帧头，不能全零。

**根因**

`app/src/benchmark/java/com/desaysv/bugbenchmark/graphics/FrameBufferCodec.java:17`

```java
int remaining = direct.remaining();
if (remaining > 0) {
    direct.get(out, 0, Math.min(remaining, out.length));
}
```

连续执行三次 `putInt()` 后，position 已到 12，`remaining()` 为 0，因此没有读取任何数据，也没有 `flip()`。

**证据**

- 原始调用：`method/invocations_method.mixed.0025.jsonl:372`
- 契约测试：`ContractVerificationUnitTest.verify073_frameBufferCodecDirectByteBufferRoundTrip`

**验证结果**

- benchmark：测试失败。
- control：测试通过。

## 5. 本地验证汇总

对以下 8 个 JVM 契约测试执行了 benchmark/control 配对验证：

| 测试 | benchmark | control |
|---|---|---|
| `verify002_playlistActiveDurationBeforeSelect` | FAIL | PASS |
| `verify007_snapshotBufferReadHeaderBeforePayloadLoad` | FAIL | PASS |
| `verify010_audioMetadataPrefixShorterThanMaxLen` | FAIL | PASS |
| `verify011_equalizerMedianEmptyBands` | FAIL | PASS |
| `verify013_agendaRepositoryTrimToExactCapacity` | FAIL | PASS |
| `verify025_timeZoneWindowUtcOffsetDirection` | FAIL | PASS |
| `verify042_preferenceStoreRestoreSnapshotClearsAddedKeys` | FAIL | PASS |
| `verify073_frameBufferCodecDirectByteBufferRoundTrip` | FAIL | PASS |

`ABB-REG-057`、`059`、`075` 依赖 Android 运行时，本次以设备原始日志、APK 权限检查及 DEX 字节码核验。

## 6. APK 身份说明

设备实际安装包：

- 包名：`com.desaysv.bugbenchmark`
- `versionName`：`1.0`
- `versionCode`：`1`
- SHA-256：`d9d28f8e002d4571335ebcb4b57870946a148e844bdcd69e54b6b92fba1a9ba6`

当前 `regular-v1.1.json` 记录的 benchmark APK：

- `versionName`：`1.1`
- SHA-256：`b7ce39d6b739adecb59d165a2a40f7f8449cd9d5d2b9de1d77d12cf102ef769b`

两者版本身份不完全一致。为排除“旧包行为不同”的可能，本报告将设备 APK 拉取后进行了 DEX 反汇编核对，上述 11 个方法对应的缺陷字节码均真实存在。

因此：

- 行为缺陷成立。
- 但正式验收台账应记录“测试 APK 哈希与 1.1 ground truth 不一致”，不能写成完全同一构建。

## 7. 未计入本报告的线索

### ABB-REG-069：Cursor 未关闭

- 方法：`NoteLedgerDao.countNotesByTag`
- 源码位置：`app/src/benchmark/java/com/desaysv/bugbenchmark/storage/NoteLedgerDao.java:38`
- 问题：`rawQuery()` 返回 Cursor 后未 `close()`。
- 设备 APK DEX 中也确认没有关闭调用。
- 本次已有查询执行证据，但没有完成“60 次查询 + FD/StrictMode”资源泄漏测量。

结论：代码缺陷成立，但本次运行的资源泄漏影响未量化，因此单列，不计入 11 个漏写 Bug。

## 8. 建议

1. 将本报告 11 项纳入补充缺陷清单，不与原始报告的 3 项重复计数。
2. 修正最终汇总逻辑：资格状态为 `confirmed_product_defect` 的项，即使进入降级列表，也应在报告中明确展示降级原因，而不是从确认明细中消失。
3. 为 `restoreSnapshot`、`roundTripPayload` 增加序列契约和 Parcel 回读的独立证据门禁。
4. 为 `trimToCapacity`、`toUtcEpochMillis`、`packFrameHeader` 等非崩溃缺陷增加返回值/状态预言机，不能只收集异常。
5. 后续正式跑测使用与 ground truth 完全一致的 APK，并记录 SHA-256。
