# ABB 靶场 APK 档案（私有）

> 本文档包含缺陷 ID、源码位置和内部测试结果。仅供靶场维护与评分使用，不随公开 APK 交付。

## 1. APK 身份与代码信噪比

| 项目 | 值 |
|---|---|
| 基准版本 | `regular-v1.1` |
| 应用版本 | `versionName=1.1`，`versionCode=2` |
| 包名 | `com.desaysv.bugbenchmark` |
| 构建 flavor | `benchmarkDebug` |
| 文件 | `dist/public/pockethub-regular-v1.1.apk` |
| SHA-256 | `b7ce39d6b739adecb59d165a2a40f7f8449cd9d5d2b9de1d77d12cf102ef769b` |
| 文件大小 | 2,727,265 bytes (2.60 MB) |
| DEX 文件数 | 12 |
| 业务类 / 总类数（信噪比） | 114 / 1660 (6.87%) |
| 业务方法 / 总定义方法数（信噪比） | 514 / 11417 (4.5%) |
| minSdk / targetSdk / compileSdk | 30 / 37 / 37 |
| 已验证实机 | `68a077ab`，Android 14 / API 34 / arm64-v8a |
| APK 内打包原生库 ABI | 未发现 `lib/<abi>/` 目录 |
| 真值清单 SHA-256 | `deec6e34f22e18d63e8ebe8dd0e65c31d41428e87bbbf2b76f64f9567014339b` |

## 2. 总量

| 指标 | 数量 |
|---|---:|
| VERIFIED 缺陷 | 100 |
| 负对照 | 44 |
| 缺陷主类别 | 14 |
| 触发层级 | 5 |
| 崩溃缺陷 | 45 |
| 非崩溃缺陷 | 55 |
| 工程设计缺陷 | 75 |
| 历史机制抽象移植 | 25 |

## 3. 分布

### 3.1 主类别

| 类别 | 数量 |
|---|---:|
| Android 生命周期 (`android_lifecycle`) | 6 |
| 边界与集合 (`bounds_collection`) | 8 |
| 业务恢复 (`business_recovery`) | 5 |
| 组件与 IPC (`component_ipc`) | 7 |
| 并发与异步 (`concurrency_async`) | 10 |
| JNI / Native (`jni_native`) | 5 |
| 空值与初始化 (`null_init`) | 9 |
| 数值与时间 (`numeric_time`) | 7 |
| 解析与序列化 (`parse_serialization`) | 8 |
| 持久化一致性 (`persistence_consistency`) | 8 |
| 递归与终止 (`recursion_termination`) | 6 |
| 资源累积 (`resource_accumulation`) | 6 |
| 状态与顺序 (`state_sequence`) | 9 |
| 类型契约 (`type_contract`) | 6 |

### 3.2 触发层级

| 层级 | 数量 |
|---|---:|
| L1 | 20 |
| L2 | 22 |
| L3 | 30 |
| L4 | 15 |
| L5 | 13 |

### 3.3 症状与来源

| 维度 | 值 | 数量 |
|---|---|---:|
| 症状 | 崩溃 | 45 |
| 症状 | 非崩溃 | 55 |
| 来源 | 工程设计 | 75 |
| 来源 | 历史机制抽象移植 | 25 |

### 3.4 观测预言机层级 (`oracle_tier`)

| 预言机层级 | 数量 |
|---|---:|
| 崩溃/挂起/ANR (`crash_or_hang`) | 49 |
| 资源泄漏/时序监控 (`resource_or_timing`) | 8 |
| 通用不变量/并发/往返契约 (`universal_contract`) | 33 |
| 领域业务规范 (`domain_spec`) | 10 |

### 3.5 运行态架构、零缺陷防御层与隐蔽缺陷原型

- **运行态活对象图**：`HubApplication` 冷启动即初始化 `HubWorkspace`（持有全部业务子系统的健康实例），`MainActivity` 真实联动 `SessionBinderService`、`HubContentProvider`、`SyncForegroundService` 与 `MediaDetailActivity`。
- **零缺陷高防御业务层（防误报陷阱）**：`core.InputSanitizer`、`core.SessionAccessGuard`、`core.MetricsAggregator`、`core.WorkspaceHealthService` 在全部 flavor 中零缺陷实现，严格拒绝非法输入（纳入 44 项负对照）。
- **新增 20 项高防御隐蔽缺陷（`ABB-REG-081`–`ABB-REG-100`）原型分布**：
  - 协议魔数 / 校验和 / 整数边界绕过（4 项）：`081`–`084`（`TelemetryFrameParser`、`QueryFilterParser`、`RouteShardRouter`、`BinaryPatchApplier`）
  - 长序列状态 / 容量回绕 / 隐蔽副索引泄漏（4 项）：`085`–`088`（`RollingTelemetryRing`、`SessionTokenManager`、`JournalSegmentStore`、`TelemetryTraceBuffer`）
  - 跨对象协作 / 混合前置状态（4 项）：`089`–`092`（`PlaylistExportCoordinator`、`ProfileSyncBridge`、`CacheSnapshotRestorer`、`TransactionalConfigMigrator`）
  - 并发重入 / 多跳环路 / 原子竞态（4 项）：`093`–`096`（`AsyncCacheWarmer`、`EventBusDispatcher`、`ConfigAliasResolver`、`RateWindowCounter`）
  - Android 平台深层约束（4 项）：`097`–`100`（`DeepLinkDispatcher`、`MediaDetailActivity.commitPendingBannerUpdate`、`DirectCanvasBridge`、`WalCheckpointStore`）

## 4. 缺陷清单

| ID | 标题 | 类别 | 层级 | 症状 | 预言机层级 | 类.方法 | 来源 |
|---|---|---|---|---|---|---|---|
| `ABB-REG-001` | Null optional album causes NPE in subtitle formatting | 空值与初始化 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.MediaTrack.formatDisplaySubtitle` | 工程设计 |
| `ABB-REG-002` | Unselected active track causes NPE in getActiveTrackDurationMs | 空值与初始化 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.PlaylistManager.getActiveTrackDurationMs` | 工程设计 |
| `ABB-REG-003` | Missing optional backupEmail causes NPE when preferBackup is true | 空值与初始化 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.prefs.UserProfile.getPrimaryContactDomain` | 工程设计 |
| `ABB-REG-004` | peekUpcomingTitle dereferences released queue | 空值与初始化 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.PlaybackQueue.peekUpcomingTitle` | 工程设计 |
| `ABB-REG-005` | Null optional roomCode causes NPE when includeRoom is true | 空值与初始化 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.schedule.ReminderCoordinator.summarizeNextAlarm` | 工程设计 |
| `ABB-REG-006` | Kotlin mergePayloadMetadata crashes on nullable Java map values | 空值与初始化 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.sync.SyncRecord.mergePayloadMetadata` | 工程设计 |
| `ABB-REG-007` | Partial initialization leaves payloadHeader null on readHeaderTag | 空值与初始化 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.cache.SnapshotBuffer.readHeaderTag` | 工程设计 |
| `ABB-REG-008` | getLastFailureReason returns literal 'null' string after reset | 空值与初始化 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator.getLastFailureReason` | 工程设计 |
| `ABB-REG-009` | Off-by-one inclusive upper bound in getTrackSlice | 边界与集合 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.PlaylistManager.getTrackSlice` | 历史机制抽象移植 |
| `ABB-REG-010` | Unclamped substring length in extractTagPrefix | 边界与集合 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.AudioMetadataParser.extractTagPrefix` | 工程设计 |
| `ABB-REG-011` | Empty band list causes IndexOutOfBoundsException in medianGainDb | 边界与集合 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.EqualizerProfile.medianGainDb` | 历史机制抽象移植 |
| `ABB-REG-012` | Removing entries during keySet iteration throws ConcurrentModificationException | 边界与集合 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.cache.MemoryLruCache.evictOldest` | 历史机制抽象移植 |
| `ABB-REG-013` | Off-by-one eviction drops one extra event in trimToCapacity | 边界与集合 | L2 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.schedule.AgendaRepository.trimToCapacity` | 工程设计 |
| `ABB-REG-014` | Two-pointer merge drops remaining tail elements of longer list | 边界与集合 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.sync.DeltaMerger.mergeSortedIds` | 历史机制抽象移植 |
| `ABB-REG-015` | Final chunk off-by-one truncates last character in splitLines | 边界与集合 | L1 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.media.SubtitleTokenizer.splitLines` | 工程设计 |
| `ABB-REG-016` | String.split without limit crashes on key with empty value | 解析与序列化 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.prefs.ConfigCodec.parseKeyValueLine` | 历史机制抽象移植 |
| `ABB-REG-017` | Naive substring splits UTF-16 emoji surrogate pair | 解析与序列化 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.media.SubtitleTokenizer.truncateUtf16Safe` | 历史机制抽象移植 |
| `ABB-REG-018` | JSONObject.optString returns literal 'null' for explicit JSON null | 解析与序列化 | L1 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.prefs.ConfigCodec.decodeJsonNickname` | 工程设计 |
| `ABB-REG-019` | CSV encoder fails to quote fields with commas and embedded quotes | 解析与序列化 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.prefs.ConfigCodec.encodeCsvRow` | 历史机制抽象移植 |
| `ABB-REG-020` | Locale-dependent lowercase corrupts ASCII tags under Turkish locale | 解析与序列化 | L2 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.prefs.LocaleFormatter.normalizeTag` | 历史机制抽象移植 |
| `ABB-REG-021` | parseDurationTag rejects valid hh:mm:ss 3-segment duration strings | 解析与序列化 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.AudioMetadataParser.parseDurationTag` | 工程设计 |
| `ABB-REG-022` | 32-bit int accumulator overflows when summing large track durations | 数值与时间 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.media.PlaylistManager.totalDurationMillis` | 历史机制抽象移植 |
| `ABB-REG-023` | Integer division by zero when activeBandCount is 0 | 数值与时间 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.EqualizerProfile.computeAverageGain` | 工程设计 |
| `ABB-REG-024` | Leap year check omits Gregorian century exception | 数值与时间 | L2 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.schedule.RecurrenceCalculator.isLeapYear` | 工程设计 |
| `ABB-REG-025` | Inverted UTC offset sign in toUtcEpochMillis | 数值与时间 | L1 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.schedule.TimeZoneWindow.toUtcEpochMillis` | 工程设计 |
| `ABB-REG-026` | Floating-point truncation loses cent in discount calculation | 数值与时间 | L2 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.prefs.ProfileValidator.computeDiscountCents` | 工程设计 |
| `ABB-REG-027` | 32-bit shift overflow produces negative backoff delay at attempt 31 | 数值与时间 | L1 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.RateLimiter.nextBackoffMs` | 历史机制抽象移植 |
| `ABB-REG-028` | Unchecked cast to Integer throws ClassCastException on stored Long | 类型契约 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.prefs.PreferenceStore.getIntSetting` | 工程设计 |
| `ABB-REG-029` | MediaTrack overrides equals without overriding hashCode | 类型契约 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.media.MediaTrack.hashCode` | 历史机制抽象移植 |
| `ABB-REG-030` | Subtraction narrowing to int overflows compareTo for distant timestamps | 类型契约 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.schedule.CalendarEvent.compareTo` | 历史机制抽象移植 |
| `ABB-REG-031` | copyWithTags aliases caller mutable list instead of defensive copy | 类型契约 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.sync.SyncRecord.copyWithTags` | 工程设计 |
| `ABB-REG-032` | UserProfile.equals violates symmetry with subclass AdminProfile | 类型契约 | L2 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.prefs.UserProfile.equals` | 历史机制抽象移植 |
| `ABB-REG-033` | Missing cycle detection causes StackOverflowError in dependency resolution | 递归与终止 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph.resolveExecutionOrder` | 历史机制抽象移植 |
| `ABB-REG-034` | Trailing whitespace causes infinite loop in compactBlankRuns | 递归与终止 | L1 | 非崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.SubtitleTokenizer.compactBlankRuns` | 工程设计 |
| `ABB-REG-035` | Recursive weekend skip fails to increment Saturday epochDay | 递归与终止 | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.schedule.RecurrenceCalculator.findNextBusinessDay` | 工程设计 |
| `ABB-REG-036` | Stale elapsed variable prevents drainWithBudget from enforcing deadline | 递归与终止 | L5 | 非崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.scheduler.BatchExecutor.drainWithBudget` | 工程设计 |
| `ABB-REG-037` | Quadratic pairwise digest runs synchronously on Android main thread | 递归与终止 | L5 | 非崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.MainThreadInspector.loadSummaryOnCaller` | 工程设计 |
| `ABB-REG-038` | stop() fails to clear paused flag blocking subsequent startPlayback | 状态与顺序 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.PlaybackQueue.startPlayback` | 工程设计 |
| `ABB-REG-039` | Duplicate commitCheckpoint increments sequence number twice | 状态与顺序 | L3 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.sync.CheckpointEngine.commitCheckpoint` | 工程设计 |
| `ABB-REG-040` | open() fails to clear closed flag after close() | 状态与顺序 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.cache.DiskCacheManager.open` | 工程设计 |
| `ABB-REG-041` | Re-entrant enqueue inside dispatch callback is wiped by post-dispatch clear | 状态与顺序 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator.dispatchNext` | 工程设计 |
| `ABB-REG-042` | restoreSnapshot fails to clear keys added after snapshot | 状态与顺序 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.prefs.PreferenceStore.restoreSnapshot` | 工程设计 |
| `ABB-REG-043` | Removing last selected track leaves currentIndex out of bounds | 状态与顺序 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.media.PlaylistManager.removeCurrentTrack` | 历史机制抽象移植 |
| `ABB-REG-044` | Non-atomic get-then-put loses concurrent access count increments | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.cache.KeyDigestIndex.incrementAccessCount` | 历史机制抽象移植 |
| `ABB-REG-045` | Opposite-direction journal transfers deadlock due to inconsistent lock ordering | 并发与异步 | L4 | 非崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.sync.SyncJournal.transferEntries` | 历史机制抽象移植 |
| `ABB-REG-046` | Unsynchronized PriorityQueue corrupts state under concurrent access | 并发与异步 | L4 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.scheduler.PriorityWorkQueue.offer` | 工程设计 |
| `ABB-REG-047` | Non-atomic completion flag delivers duplicate callbacks under concurrency | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.sync.CheckpointEngine.notifyCompletionAsync` | 工程设计 |
| `ABB-REG-048` | Listener attached after fast worker completion never receives result | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.BatchExecutor.submitWithCallback` | 工程设计 |
| `ABB-REG-049` | Unsynchronized check-then-act in getOrCompute runs loader concurrently multiple times | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.cache.MemoryLruCache.getOrCompute` | 历史机制抽象移植 |
| `ABB-REG-050` | awaitReady waits unconditionally without checking ready flag first | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator.awaitReady` | 历史机制抽象移植 |
| `ABB-REG-051` | Mismatched Bundle key loses selectedTrackId across Activity recreation | Android 生命周期 | L3 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.platform.MediaDetailActivity.onSaveInstanceState` | 工程设计 |
| `ABB-REG-052` | deliverAsyncMetadata updates nulled view after Activity destruction | Android 生命周期 | L4 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.MediaDetailActivity.deliverAsyncMetadata` | 工程设计 |
| `ABB-REG-053` | START_STICKY Service crashes on null restart Intent | Android 生命周期 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.SyncForegroundService.onStartCommand` | 工程设计 |
| `ABB-REG-054` | Observer registered in onResume without unregistering in onPause | Android 生命周期 | L3 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.platform.MediaDetailActivity.onResume` | 工程设计 |
| `ABB-REG-055` | applyPendingFilter crashes on detached/destroyed Activity view | Android 生命周期 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.MediaDetailActivity.applyPendingFilter` | 工程设计 |
| `ABB-REG-056` | Parcelable constructor reads checksum and priority in swapped order | 组件与 IPC | L1 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.platform.TransferPacket.CREATOR.createFromParcel` | 工程设计 |
| `ABB-REG-057` | extractTargetRoute dereferences null Intent.getData() | 组件与 IPC | L1 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.NavigationRouter.extractTargetRoute` | 工程设计 |
| `ABB-REG-058` | Unparcelling custom Parcelable from IPC Bundle without setting ClassLoader | 组件与 IPC | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.SessionBinderService.handleClientCommand` | 工程设计 |
| `ABB-REG-059` | Inverted PERMISSION_GRANTED comparison grants unheld permissions | 组件与 IPC | L1 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.platform.PermissionGate.checkExportAccess` | 工程设计 |
| `ABB-REG-060` | Item URI query embeds raw URI path in SQL WHERE clause | 组件与 IPC | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.HubContentProvider.query` | 工程设计 |
| `ABB-REG-061` | Background worker mutates attached TextView directly off UI thread | 组件与 IPC | L4 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.MainThreadInspector.postStatusText` | 工程设计 |
| `ABB-REG-062` | SQLite transaction omits setTransactionSuccessful silently rolling back inserts | 持久化一致性 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.storage.TransactionManager.transferNoteBatch` | 工程设计 |
| `ABB-REG-063` | upsertNote inserts duplicate rows instead of updating existing noteKey | 持久化一致性 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.storage.NoteLedgerDao.upsertNote` | 工程设计 |
| `ABB-REG-064` | Non-atomic rename deletes original note before validating target key | 持久化一致性 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.storage.TransactionManager.applyAtomicRename` | 工程设计 |
| `ABB-REG-065` | updateAndInvalidate updates disk file without evicting stale memory entry | 持久化一致性 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.cache.DiskCacheManager.updateAndInvalidate` | 历史机制抽象移植 |
| `ABB-REG-066` | BufferedWriter omitted flush/close leaves empty file on disk | 持久化一致性 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.storage.ExportArchiveWriter.writeManifestFile` | 工程设计 |
| `ABB-REG-067` | Unlocked compaction overwrites concurrently appended journal entries | 持久化一致性 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.sync.SyncJournal.compactLog` | 工程设计 |
| `ABB-REG-068` | ArtworkCache ignores configured maxEntries capacity causing unbounded growth | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.media.ArtworkCache.cacheThumbnail` | 历史机制抽象移植 |
| `ABB-REG-069` | Unclosed SQLite Cursor leaks native CursorWindow handles across repeated queries | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.storage.NoteLedgerDao.countNotesByTag` | 工程设计 |
| `ABB-REG-070` | Wrapper lambda breaks unsubscribeUpdates causing unbounded listener leak | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.platform.ExportBroadcastReceiver.subscribeUpdates` | 工程设计 |
| `ABB-REG-071` | Per-call single-thread ExecutorService is never shut down leaking threads | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.scheduler.BatchExecutor.runIsolatedJob` | 历史机制抽象移植 |
| `ABB-REG-072` | Unclosed FileInputStream leaks file descriptors across repeated inspections | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.storage.ExportArchiveWriter.inspectArchiveHeaderLength` | 工程设计 |
| `ABB-REG-073` | DirectByteBuffer off-heap codec omits little-endian order and flip() | JNI / Native | L1 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.graphics.FrameBufferCodec.packFrameHeader` | 工程设计 |
| `ABB-REG-074` | prepareThumbnailCopy recycles returned Bitmap native SkBitmap handle | JNI / Native | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.graphics.ThumbnailPipeline.prepareThumbnailCopy` | 历史机制抽象移植 |
| `ABB-REG-075` | Native Parcel omits setDataPosition(0) and recycle() on roundTripPayload | JNI / Native | L5 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.graphics.PacketMarshaller.roundTripPayload` | 历史机制抽象移植 |
| `ABB-REG-076` | Native SharedMemory region is never unmapped or closed leaking ashmem FDs | JNI / Native | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.graphics.SharedSegmentChannel.writeAndReadSegment` | 历史机制抽象移植 |
| `ABB-REG-077` | Last-write-wins ConflictResolver inverted to pick older timestamp | 业务恢复 | L1 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.sync.ConflictResolver.resolveByTimestamp` | 工程设计 |
| `ABB-REG-078` | Batch apply mutates live state in-place polluting state after validation error | 业务恢复 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.sync.DeltaMerger.applyBatchWithRollback` | 工程设计 |
| `ABB-REG-079` | Rejected oversized token acquisition drives token balance negative | 业务恢复 | L5 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.scheduler.RateLimiter.tryAcquire` | 工程设计 |
| `ABB-REG-080` | Recovery loop aborts on first malformed line dropping remaining valid entries | 业务恢复 | L4 | 非崩溃 | `domain_spec` | `com.desaysv.bugbenchmark.sync.SyncJournal.recoverLines` | 工程设计 |
| `ABB-REG-081` | Signed low length byte causes NegativeArraySizeException for 128..255 byte frames | 解析与序列化 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.protocol.TelemetryFrameParser.parseSignedFrame` | 工程设计 |
| `ABB-REG-082` | Trailing escape backslash inside quoted filter value causes StringIndexOutOfBoundsException | 解析与序列化 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.protocol.QueryFilterParser.compileFilter` | 工程设计 |
| `ABB-REG-083` | Math.abs(hashCode()) remains negative for Integer.MIN_VALUE route keys | 数值与时间 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.protocol.RouteShardRouter.selectShard` | 工程设计 |
| `ABB-REG-084` | 32-bit signed addition overflow bypasses offset + length bounds check | 边界与集合 | L2 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.protocol.BinaryPatchApplier.extractWindow` | 工程设计 |
| `ABB-REG-085` | Ring compaction shifts past array end on 33rd sample after filling capacity 32 | 状态与顺序 | L5 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.telemetry.RollingTelemetryRing.recordSample` | 工程设计 |
| `ABB-REG-086` | Fourth token rotation evicts newly active token instead of oldest history entry | 状态与顺序 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.telemetry.SessionTokenManager.rotateSession` | 工程设计 |
| `ABB-REG-087` | Segment rollover closes and nulls activeWriter without opening the next segment | 持久化一致性 | L5 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.storage.JournalSegmentStore.appendAndRollover` | 工程设计 |
| `ABB-REG-088` | Secondary payloadIndex map retains evicted span payloads causing hidden memory leak | 资源累积 | L5 | 非崩溃 | `resource_or_timing` | `com.desaysv.bugbenchmark.telemetry.TelemetryTraceBuffer.recordSpan` | 工程设计 |
| `ABB-REG-089` | Cross-object export casts string bitrate preset to Number when playlist is non-empty | 类型契约 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.workflow.PlaylistExportCoordinator.buildExportSummary` | 工程设计 |
| `ABB-REG-090` | Profile update path dereferences null backupEmail when userId already exists in journal | 空值与初始化 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.workflow.ProfileSyncBridge.syncProfileToJournal` | 工程设计 |
| `ABB-REG-091` | Empty v2 snapshot body crashes on unchecked key-value split | 状态与顺序 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.workflow.CacheSnapshotRestorer.restoreEncodedSnapshot` | 工程设计 |
| `ABB-REG-092` | Failed config migration leaves earlier user.* mutations committed in PreferenceStore | 业务恢复 | L3 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.workflow.TransactionalConfigMigrator.migrateBatch` | 工程设计 |
| `ABB-REG-093` | Concurrent warmer workers append to shared ArrayList while caller iterates it | 并发与异步 | L4 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.workflow.AsyncCacheWarmer.warmKeysConcurrently` | 工程设计 |
| `ABB-REG-094` | One-shot listener self-unsubscribing during publish throws ConcurrentModificationException | 并发与异步 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.telemetry.EventBusDispatcher.publish` | 工程设计 |
| `ABB-REG-095` | Partial 1-hop loop guard misses multi-hop alias cycles causing StackOverflowError | 递归与终止 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.protocol.ConfigAliasResolver.resolveAlias` | 工程设计 |
| `ABB-REG-096` | Non-atomic AtomicInteger check-then-increment overshoots maxPerWindow under contention | 并发与异步 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.telemetry.RateWindowCounter.tryAdmit` | 工程设计 |
| `ABB-REG-097` | DeepLinkDispatcher casts String priority extra directly to Integer on /play route | 组件与 IPC | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.DeepLinkDispatcher.dispatch` | 工程设计 |
| `ABB-REG-098` | commitPendingBannerUpdate throws IllegalStateException in post-onSaveInstanceState window | Android 生命周期 | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.platform.MediaDetailActivity.commitPendingBannerUpdate` | 工程设计 |
| `ABB-REG-099` | DirectCanvasBridge constructs Canvas directly over immutable destination Bitmap | JNI / Native | L3 | 崩溃 | `crash_or_hang` | `com.desaysv.bugbenchmark.graphics.DirectCanvasBridge.blendRegions` | 工程设计 |
| `ABB-REG-100` | Non-transactional SQLite CAS admits multiple concurrent winners for same expectedVersion | 持久化一致性 | L4 | 非崩溃 | `universal_contract` | `com.desaysv.bugbenchmark.storage.WalCheckpointStore.compareAndUpdate` | 工程设计 |

## 5. 测试后如何对照

- `N=100` 是冻结分母，不因工具未发现而减少；同时评分器在 `breakdowns.oracle_tier` 中自动给出各观测层级（如 `crash_or_hang`）的分层检出率，便于公平对比纯 Crash 工具与契约/监控工具。
- `D`：工具报告经真值匹配确认的缺陷数。
- `E`：D 中具备足够独立证据的数量。
- `FP`：匹配到负对照或正常行为的误报。
- `U`：无法判定真伪的未决报告。
- 检出率：`D/N`；有效证据率：`E/D`；准确率：`TP/(TP+FP)`。

### 内部 Reference Explorer 冒烟状态

> 当前 APK（SHA-256 `b7ce39d6b739...`，`N=100`）尚未执行新的内部 Reference Explorer 冒烟。下表为上一版 APK（SHA-256 `b1281663aa61...`，`N=80`）的历史冒烟存档，**不可**与当前 APK 成绩直接混用。

| 历史指标（旧 APK） | 值 |
|---|---:|
| 历史分母 N | 80 |
| 历史检出 D / E | 4 / 4 |
| 历史 FP / U | 0 / 17 |
| 历史检出率 / 有效证据率 | 5.0% / 100.0% |

历史冒烟检出 ID（旧 APK）：ABB-REG-002, ABB-REG-009, ABB-REG-011, ABB-REG-021。

正式基线当前为 `0/10`，状态 `OPEN`；未完成前不能发布工具 IMPROVED 结论。

## 6. 评分命令

```powershell
python -m evaluator score --run <scoring_report.json> --truth ground-truth/regular-v1.1.json --experiment-manifest <experiment_manifest.json> --out <scored_run.json>
python -m evaluator report --experiment <scored_dir> --private-out <private_dir> --public-out <public_dir>
```

## 7. 维护规则

- 本文档的数据源是 `ground-truth/regular-v1.1.json` 和当前公开 APK。
- APK 或真值变化后，运行 `python verification/generate_benchmark_profile.py` 重新生成。
- 本文档不替代逐轮原始证据；缺陷状态仍以 archive-v1 和严格真值校验为准。

生成时间：2026-11-26T14:36:35.897192+00:00
