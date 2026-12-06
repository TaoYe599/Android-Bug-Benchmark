# DSSV 测试结果补充报告

- 报告日期：2026-12-01
- 测试 Run：`run_20261130_230314_68a077ab`
- 设备 SN：`68a077ab`
- 应用包名：`com.desaysv.bugbenchmark`
- 对应原始报告：`Report_20261201_081317.html`

## 1. 结论

原始报告展示了 3 个确认发现。补充复核发现，另有 **11 个行为异常未写入原始报告的确认缺陷明细**。

本报告仅列出测试过程中可观察到的现象、期望结果和日志证据，不包含应用实现代码或修复建议。

| 序号 | 方法 | 实测现象 | 期望结果 | 证据状态 |
|---|---|---|---|---|
| 1 | `PreferenceStore.restoreSnapshot` | 恢复空快照后，容器仍有 1 项 | 恢复空快照后应为 0 项 | 资格记录已确认，最终汇总未纳入 |
| 2 | `PacketMarshaller.roundTripPayload` | 输入 8 字节，返回 0 字节 | 应原样返回输入数据 | 资格记录已确认，最终汇总未纳入 |
| 3 | `PlaylistManager.getActiveTrackDurationMs` | 未选择曲目时发生空指针异常 | 未选择曲目时不应发生空指针异常 | 原始日志命中 |
| 4 | `SnapshotBuffer.readHeaderTag` | payload 未加载时发生空指针异常 | 未加载 payload 时不应发生空指针异常 | 原始日志命中 |
| 5 | `AudioMetadataParser.extractTagPrefix` | 截断长度大于字符串长度时发生越界异常 | 应返回完整字符串 | 原始日志命中 |
| 6 | `EqualizerProfile.medianGainDb` | 空列表计算中位数时发生越界异常 | 空列表不应发生越界异常 | 原始日志命中 |
| 7 | `AgendaRepository.trimToCapacity` | 2 项保留 1 项时，实际删除 2 项 | 应只删除 1 项并保留 1 项 | 原始日志命中 |
| 8 | `TimeZoneWindow.toUtcEpochMillis` | 输入 `(1, 1)` 返回 `60001` | 应返回 `-59999` | 原始日志命中 |
| 9 | `NavigationRouter.extractTargetRoute` | 无 data 的 Intent 导致空指针异常 | 应返回默认路由 | 原始日志命中 |
| 10 | `PermissionGate.checkExportAccess` | 未授予 `READ_CONTACTS` 仍返回 `true` | 未授予权限时应返回 `false` | 原始日志命中 |
| 11 | `FrameBufferCodec.packFrameHeader` | 返回 12 字节全零数据 | 应返回有效的帧头数据 | 原始日志命中 |

## 2. 详细记录

### 2.1 PreferenceStore.restoreSnapshot

- 实测：先写入 1 个配置项，再恢复空快照，随后查询容器大小仍为 1。
- 期望：恢复空快照后，容器大小应为 0。
- 证据：`method/invocations_method.mixed.0001.jsonl:157`
- 资格记录：`method/qualification.jsonl:1`
- 状态：资格记录为 `confirmed_product_defect`，但未进入原始 HTML 报告的确认缺陷明细。

### 2.2 PacketMarshaller.roundTripPayload

- 实测：输入 8 字节数组，返回 0 字节数组；同类调用重复出现 7 次。
- 期望：返回数组应与输入数组长度和内容一致。
- 证据：`method/invocations_method.mixed.0004.jsonl:357`
- 重复证据：`method/invocations_method.mixed.0001.jsonl:373`
- 资格记录：`method/qualification.jsonl:3`
- 状态：资格记录为 `confirmed_product_defect`，但未进入原始 HTML 报告的确认缺陷明细。

### 2.3 PlaylistManager.getActiveTrackDurationMs

- 实测：新建对象后，在未选择任何曲目时调用该方法，发生 `NullPointerException`。
- 期望：未选择曲目时不应发生空指针异常。
- 证据：`method/invocations_method.mixed.0010.jsonl:11`

### 2.4 SnapshotBuffer.readHeaderTag

- 实测：payload 尚未加载时调用该方法，发生 `NullPointerException`。
- 期望：未加载 payload 时不应发生空指针异常。
- 证据：`method/invocations_method.mixed.0025.jsonl:63`

### 2.5 AudioMetadataParser.extractTagPrefix

- 实测：调用参数为 `("", 1)` 时，发生 `StringIndexOutOfBoundsException`。
- 期望：截断长度大于字符串长度时，应返回完整字符串。
- 证据：`method/invocations_method.mixed.0043.jsonl:180`

### 2.6 EqualizerProfile.medianGainDb

- 实测：传入空列表时，发生 `IndexOutOfBoundsException`，异常信息为 `Index -1 out of bounds for length 0`。
- 期望：空列表不应发生越界异常。
- 证据：`method/invocations_method.mixed.0028.jsonl:306`

### 2.7 AgendaRepository.trimToCapacity

- 实测：容器初始有 2 项，执行 `trimToCapacity(1)` 后返回删除 2 项，最终容器大小为 0。
- 期望：应删除 1 项并保留 1 项。
- 证据：`method/invocations_method.mixed.0004.jsonl:91`
- 后续状态：`method/invocations_method.mixed.0004.jsonl:101`

### 2.8 TimeZoneWindow.toUtcEpochMillis

- 实测：`toUtcEpochMillis(1, 1)` 返回 `60001`。
- 期望：应返回 `-59999`。
- 证据：`method/invocations_method.mixed.0043.jsonl:170`

### 2.9 NavigationRouter.extractTargetRoute

- 实测：传入没有 data URI 的 Intent 时，发生 `NullPointerException`。
- 期望：应返回默认路由。
- 证据：`method/invocations_method.mixed.0037.jsonl:115`

### 2.10 PermissionGate.checkExportAccess

- 实测：传入 `android.permission.READ_CONTACTS`，方法返回 `true`。
- 期望：应用未获得该权限时应返回 `false`。
- 证据：`method/invocations_method.mixed.0040.jsonl:547`
- 补测记录：`method/followup_evidence.jsonl:1`

### 2.11 FrameBufferCodec.packFrameHeader

- 实测：`packFrameHeader(1, 1, 1)` 返回长度为 12 的全零字节数组。
- 期望：应返回有效的帧头数据，而不是全零数据。
- 证据：`method/invocations_method.mixed.0025.jsonl:372`

## 3. 汇总说明

1. 第 1、2 项在资格记录中已经确认为产品缺陷，但最终报告汇总时被降级，因此没有出现在确认缺陷明细中。
2. 第 3 至 11 项均由原始调用日志直接触发，且表现为明确的接口契约违例。
3. 本报告不包含应用源码、源码路径、内部缺陷编号或修复建议。
