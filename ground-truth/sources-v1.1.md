# Android Bug Benchmark (ABB) 真实历史缺陷来源登记表 (`regular-v1.1`)

- 常规缺陷总数：**100**
- 真实历史缺陷抽象移植数：**25**（计划要求 >= 20）
- 人工工程设计缺陷数：**75**
- 非 Crash 缺陷数：**55**（计划要求 >= 24）

所有代码均为独立从零编写的合法业务实现，仅借鉴公开缺陷机制，不复制第三方专有源码。

| Defect ID | 主类别 | 触发层级 | 症状 | 来源类型 | 来源参考 (`source_ref`) | 许可 |
|---|---|---|---|---|---|---|
| `ABB-REG-009` | `bounds_collection` | `L1` | `crash` | `real_historical_abstract` | `Apache Commons CLI CLI-193; HelpFormatter.findWrapPos` | `Apache-2.0` |
| `ABB-REG-011` | `bounds_collection` | `L1` | `crash` | `real_historical_abstract` | `Siddhi Execution Math issue #53; PercentileFunctionExtension.getPercentileValue` | `Apache-2.0` |
| `ABB-REG-012` | `bounds_collection` | `L2` | `crash` | `real_historical_abstract` | `jsoup issue #759 / Defects4J Jsoup-57; Attributes.removeIgnoreCase` | `MIT` |
| `ABB-REG-014` | `bounds_collection` | `L2` | `non_crash` | `real_historical_abstract` | `Apache Pig PIG-4166; POCollectedGroup with POMergeJoin` | `Apache-2.0` |
| `ABB-REG-016` | `parse_serialization` | `L1` | `crash` | `real_historical_abstract` | `Apache Commons Lang LANG-5; StringUtils.split empty-token handling` | `Apache-2.0` |
| `ABB-REG-017` | `parse_serialization` | `L2` | `non_crash` | `real_historical_abstract` | `jsoup issue #214; StringUtil.normaliseWhitespace` | `MIT` |
| `ABB-REG-019` | `parse_serialization` | `L2` | `non_crash` | `real_historical_abstract` | `Apache Commons CSV Jira CSV-15, CSVPrinter.escapeAndQuote / EXCELL_STRATEGY` | `Apache-2.0 (upstream project; issue text license not separately stated)` |
| `ABB-REG-020` | `parse_serialization` | `L2` | `non_crash` | `real_historical_abstract` | `Apache Commons Codec CODEC-65; Caverphone, Metaphone, SoundexUtils locale handling` | `Apache-2.0` |
| `ABB-REG-022` | `numeric_time` | `L2` | `non_crash` | `real_historical_abstract` | `Apache Commons Math MATH-1068; KendallsCorrelation numPairs accumulation` | `Apache-2.0` |
| `ABB-REG-027` | `numeric_time` | `L1` | `non_crash` | `real_historical_abstract` | `kubernetes-client/java PR #4957; commit 2cf82ff4200f8b7732bd6ce38e86331b521cd5f0; ItemExponentialFailureRateLimiter` | `Apache-2.0` |
| `ABB-REG-029` | `type_contract` | `L2` | `non_crash` | `real_historical_abstract` | `Defects4J Closure-155; fix ba0119710233a1be87c10c5e71424dc5922cc627; removed Scope.Arguments.equals/hashCode; framework/projects/Closure/patches/155.src.patch` | `MIT (Defects4J patch metadata); Apache-2.0 (Closure Compiler source)` |
| `ABB-REG-030` | `type_contract` | `L2` | `non_crash` | `real_historical_abstract` | `Apache RocketMQ issue #10674; PopRequest.COMPARATOR and PopCheckPoint.compareTo` | `Apache-2.0` |
| `ABB-REG-032` | `type_contract` | `L2` | `non_crash` | `real_historical_abstract` | `Mockito PR #87 / Defects4J Mockito-11; merge 1802cf79c482f2df29abb3d6735bcf0b16cedb7d; DelegatingMethod.equals/hashCode` | `MIT (Mockito and Defects4J)` |
| `ABB-REG-033` | `recursion_termination` | `L2` | `crash` | `real_historical_abstract` | `Apache Maven PR #11106 / MNG-11009; commit 4b7a1df19118b878853dd110ebce0bcd95434c9f; DefaultModelBuilder` | `Apache-2.0` |
| `ABB-REG-043` | `state_sequence` | `L3` | `crash` | `real_historical_abstract` | `AndroidX Media3 issue #2805; DefaultDashChunkSource.updateManifest` | `Apache-2.0` |
| `ABB-REG-044` | `concurrency_async` | `L4` | `non_crash` | `real_historical_abstract` | `Apache Pulsar PR #27624; commit 1483e7cfa80c98ef23785bed790636e0d61cb98a; NamespacesPolicyUpdate` | `Apache-2.0` |
| `ABB-REG-045` | `concurrency_async` | `L4` | `non_crash` | `real_historical_abstract` | `Apache Kafka KAFKA-19629 / PR #23184; commit 1808171138efd028e93b310614da2987d8816b1e` | `Apache-2.0` |
| `ABB-REG-049` | `concurrency_async` | `L4` | `non_crash` | `real_historical_abstract` | `Caffeine issue #1690; LoadingCache refresh/read race` | `Apache-2.0` |
| `ABB-REG-050` | `concurrency_async` | `L4` | `non_crash` | `real_historical_abstract` | `Eclipse Kapua issue #4459; MqttFacade.sendInternal/waitResponse` | `EPL-2.0` |
| `ABB-REG-065` | `persistence_consistency` | `L3` | `non_crash` | `real_historical_abstract` | `Caffeine issue #251; LoadingCache.invalidateAll during in-progress load` | `Apache-2.0` |
| `ABB-REG-068` | `resource_accumulation` | `L5` | `non_crash` | `real_historical_abstract` | `Guava issue #8859; LocalCache.Segment.compute exception path` | `Apache-2.0` |
| `ABB-REG-071` | `resource_accumulation` | `L5` | `non_crash` | `real_historical_abstract` | `Spring AI issue #5931; CassandraVectorStore.close executor lifecycle` | `Apache-2.0` |
| `ABB-REG-074` | `jni_native` | `L3` | `crash` | `real_historical_abstract` | `Glide issue #2012; LruBitmapPool.put / LazyBitmapDrawableResource.recycle` | `BSD-2-Clause` |
| `ABB-REG-075` | `jni_native` | `L5` | `non_crash` | `real_historical_abstract` | `AOSP BaseBundle.java commit 1b74a666d3b4c6a5bf063671eb5dac62a74a9c21; recycle underlying lazy Parcel` | `Apache-2.0` |
| `ABB-REG-076` | `jni_native` | `L5` | `non_crash` | `real_historical_abstract` | `AOSP Bug 249848655; commit a254049856f00083ea42c8007916f118d05ce1d4; NotificationRankingUpdate` | `Apache-2.0` |
