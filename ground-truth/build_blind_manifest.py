#!/usr/bin/env python3
"""生成或静态检查独立盲测候选真值。

只读取本仓库的 regular 真值和 blind/blindControl 源码，不运行 Gradle、设备或测试。
输出状态始终为 CANDIDATE；verification 的次数默认全为 0，证据路径为空。
evidence_kind 与 evidence_sha256 只预留证据元数据接口，不会把候选标记为已验证。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
GT_DIR = REPO_ROOT / "ground-truth"
DEFAULT_OUTPUT = GT_DIR / "blind-v1.1.candidate.json"
REGULAR_MANIFEST = GT_DIR / "regular-v1.1.json"
BLIND_ROOT = REPO_ROOT / "app" / "src" / "blind"
CONTROL_ROOT = REPO_ROOT / "app" / "src" / "blindControl"
BUSINESS_TEST = "com.desaysv.bugbenchmark.BlindBusinessContractTest"
ANDROID_TEST = "com.desaysv.bugbenchmark.platform.BlindAndroidContractTest"
ANDROID_DEFECTS = {15, 16, 17, 18}
BASE_PACKAGE = "com.desaysv.bugbenchmark."
CANDIDATE_DATE = "2026-11-25"


@dataclass(frozen=True)
class CandidateSpec:
    number: int
    class_name: str
    method: str
    relative_source: str
    category: str
    level: str
    symptom: str
    title: str
    contract: str
    preconditions: tuple[str, ...]
    trigger: str
    expected_error: str
    exception_type: str
    behavior_signature: str
    root_cause_key: str
    mechanism: str
    test_method: str
    normal_method: str

    @property
    def defect_id(self) -> str:
        return f"ABB-BL-{self.number:03d}"

    @property
    def control_id(self) -> str:
        return f"ABB-BL-NEG-{self.number:03d}"

    @property
    def test_class(self) -> str:
        return ANDROID_TEST if self.number in ANDROID_DEFECTS else BUSINESS_TEST

    @property
    def test_root(self) -> Path:
        return REPO_ROOT / "app" / "src" / ("androidTestBlind" if self.number in ANDROID_DEFECTS else "testBlind")

    @property
    def control_test_root(self) -> Path:
        return REPO_ROOT / "app" / "src" / ("androidTestBlindControl" if self.number in ANDROID_DEFECTS else "testBlindControl")


def candidate(
    number: int,
    class_name: str,
    method: str,
    relative_source: str,
    category: str,
    level: str,
    symptom: str,
    title: str,
    contract: str,
    preconditions: tuple[str, ...],
    trigger: str,
    expected_error: str,
    exception_type: str,
    behavior_signature: str,
    root_cause_key: str,
    mechanism: str,
    test_method: str,
    normal_method: str,
) -> CandidateSpec:
    return CandidateSpec(
        number, class_name, method, relative_source, category, level, symptom, title,
        contract, preconditions, trigger, expected_error, exception_type,
        behavior_signature, root_cause_key, mechanism, test_method, normal_method,
    )


SPECS = [
    candidate(1, BASE_PACKAGE + "operations.FleetRoster", "selectNextAvailable", "operations/FleetRoster.java",
        "state_sequence", "L1", "non_crash", "排班选择跳过可用状态",
        "按顺序返回第一个 AVAILABLE 司机；没有可用司机时返回空字符串。",
        ("合法 DutySlot 列表，首项为 OFF_DUTY，第二项为 AVAILABLE",),
        "调用 selectNextAvailable(slots)。", "返回 OFF_DUTY 司机 driver-a，而不是 AVAILABLE 司机 driver-b。",
        "", "off_duty_selected_as_available", "missing_availability_predicate",
        "候选仅排除 RETIRED，遗漏 OFF_DUTY  eligibility 检查。",
        "blind01_selectNextAvailableSkipsOffDuty", "normal01_selectFirstAvailable"),
    candidate(2, BASE_PACKAGE + "operations.FleetRoster", "allocateSlots", "operations/FleetRoster.java",
        "numeric_time", "L2", "non_crash", "任务分配丢失余数",
        "allocateSlots(workUnits, teamCount) 的分配总和必须等于 workUnits，并按余数向前缀团队各加一项。",
        ("workUnits=5，teamCount=3，两个参数均合法",),
        "调用 allocateSlots(5, 3)。", "返回 [1, 1, 1]，丢弃 2 个剩余工作单元。",
        "", "allocation_remainder_dropped", "quotient_only_distribution",
        "候选只使用商，未把余数分配给前缀团队。",
        "blind02_allocateSlotsPreservesRemainder", "normal02_allocateEvenSlots"),
    candidate(3, BASE_PACKAGE + "operations.FleetRoster", "normalizeVehicleCode", "operations/FleetRoster.java",
        "parse_serialization", "L1", "non_crash", "车辆编号缺少兼容性规范化",
        "车辆编号先做 NFKC 兼容规范化，再去除首尾空白并转为大写。",
        ("非空车辆编号使用全角 ASCII 字符",),
        "调用 normalizeVehicleCode(\"ＡＢＣ１２\")。", "返回全角原值，而不是 ABC12。",
        "", "nfkc_normalization_omitted", "compatibility_normalization_missing",
        "候选在转大写前未执行 Unicode NFKC。",
        "blind03_normalizeVehicleCodeUsesCompatibilityForm", "normal03_normalizeAsciiVehicleCode"),
    candidate(4, BASE_PACKAGE + "operations.FleetRoster", "addMinutes", "operations/FleetRoster.java",
        "numeric_time", "L1", "non_crash", "跨日分钟数未归一化",
        "addMinutes 对一天 1440 分钟做 floorMod，结果必须位于 [0, 1439]。",
        ("minuteOfDay=1430，deltaMinutes=20，参数合法",),
        "调用 addMinutes(1430, 20)。", "返回 1450，而不是次日第 10 分钟。",
        "", "minute_of_day_wrap_missing", "missing_daily_wrap_normalization",
        "候选直接返回分钟总和，未归一化到一天范围。",
        "blind04_addMinutesWrapsAtMidnight", "normal04_addMinutesWithinSameDay"),
    candidate(5, BASE_PACKAGE + "operations.FleetRoster", "restoreShiftKey", "operations/FleetRoster.java",
        "type_contract", "L1", "crash", "班次键恢复未解析名称前缀",
        "restoreShiftKey 接收 encodeShiftKey 生成的 NAME:lane 键，并恢复 NAME 枚举。",
        ("键由同一 FleetRoster.encodeShiftKey 生成，例如 MORNING:2",),
        "调用 restoreShiftKey(\"MORNING:2\")。", "把整个 NAME:lane 传给 Enum.valueOf，抛出 IllegalArgumentException。",
        "IllegalArgumentException", "encoded_shift_key_not_decoded", "serialized_enum_key_format_ignored",
        "候选忽略键格式，直接解析完整字符串。",
        "blind05_restoreShiftKeyReadsNamePrefix", "normal05_restoreNightShiftKey"),
    candidate(6, BASE_PACKAGE + "operations.DocumentCodec", "decodeFormValue", "operations/DocumentCodec.java",
        "parse_serialization", "L1", "non_crash", "表单解码把加号保留为普通字符",
        "按 application/x-www-form-urlencoded 规则把 + 解码为空格，并解码百分号转义。",
        ("合法表单值包含普通加号和 %2B",),
        "调用 decodeFormValue(\"Gate+A%2BRoom\")。", "返回 Gate+A+Room，未把普通加号变成空格。",
        "", "form_plus_not_decoded", "form_plus_semantics_omitted",
        "候选只实现百分号解码，遗漏表单加号语义。",
        "blind06_decodeFormValueTreatsPlusAsSpace", "normal06_decodePercentEncodedSpace"),
    candidate(7, BASE_PACKAGE + "operations.DocumentCodec", "decodeUtf8Escapes", "operations/DocumentCodec.java",
        "parse_serialization", "L2", "non_crash", "UTF-8 百分号字节被逐字节转字符",
        "所有 %XX 字节先组成字节数组，再按 UTF-8 一次解码。",
        ("合法 %XX 序列编码两个中文汉字",),
        "调用 decodeUtf8Escapes(\"%E4%BD%A0%E5%A5%BD\")。", "逐字节转 char，返回乱码而不是 你好。",
        "", "utf8_bytes_decoded_individually", "utf8_multibyte_grouping_missing",
        "候选在字符层面拼接每个字节，破坏多字节 UTF-8 序列。",
        "blind07_decodeUtf8EscapesGroupsBytes", "normal07_decodeAsciiEscape"),
    candidate(8, BASE_PACKAGE + "operations.DocumentCodec", "quoteSearchTerm", "operations/DocumentCodec.java",
        "parse_serialization", "L2", "non_crash", "检索词未转义反斜杠",
        "检索词先转义反斜杠，再转义双引号，最后加双引号。",
        ("合法检索词同时包含反斜杠和双引号",),
        "调用 quoteSearchTerm(\"a\\\\b\\\"c\")。", "反斜杠未 doubled，检索表达式含义被改变。",
        "", "search_backslash_not_escaped", "query_escape_order_incomplete",
        "候选仅替换双引号，未处理查询语法中的反斜杠。",
        "blind08_quoteSearchTermEscapesBackslashes", "normal08_quotePlainSearchTerm"),
    candidate(9, BASE_PACKAGE + "operations.AssignmentLedger", "cancelReservation", "operations/AssignmentLedger.java",
        "state_sequence", "L2", "non_crash", "取消预留未归还配额",
        "成功取消预留时同时移除预留并归还 reserved 字节数。",
        ("账本容量 10，已合法预留 3",),
        "reserve 后调用 cancelReservation。", "availableQuota 保持 7，未恢复为 10。",
        "", "cancelled_reservation_quota_leaked", "incomplete_cancel_transition",
        "候选删除预留记录，但遗漏配套配额释放。",
        "blind09_cancelReservationReleasesQuota", "normal09_reservationConsumesQuota"),
    candidate(10, BASE_PACKAGE + "operations.AssignmentLedger", "importSnapshot", "operations/AssignmentLedger.java",
        "state_sequence", "L3", "non_crash", "相同修订号覆盖较新快照",
        "只有 incomingRevision 严格大于当前 revision 时才接受快照。",
        ("已接受 revision=5 的 current 快照，又来 revision=5 的 stale 快照",),
        "连续调用 importSnapshot(5, ...) 两次。", "用 stale 覆盖 current，并错误返回 true。",
        "", "equal_revision_snapshot_overwrite", "non_strict_revision_comparison",
        "候选把拒绝条件写成小于号，等同修订号也被接受。",
        "blind10_equalRevisionDoesNotOverwriteSnapshot", "normal10_newerRevisionReplacesSnapshot"),
    candidate(11, BASE_PACKAGE + "operations.AssignmentLedger", "finishSession", "operations/AssignmentLedger.java",
        "state_sequence", "L3", "non_crash", "会话先关闭导致待完成项被丢弃",
        "finishSession 先执行已排队的 completion，再进入 closed 终态。",
        ("会话开放，且有两个合法待完成项",),
        "入队两个 completion 后调用 finishSession。", "先设置 closed，complete 全部静默丢弃，完成列表为空。",
        "", "session_closed_before_drain", "terminal_state_set_before_side_effects",
        "候选颠倒了关闭状态与副作用执行的顺序。",
        "blind11_finishSessionDrainsPendingCompletions", "normal11_finishEmptySession"),
    candidate(12, BASE_PACKAGE + "concurrency.ResourceGate", "acquireBoth", "concurrency/ResourceGate.java",
        "concurrency_async", "L4", "non_crash", "部分获取失败泄漏第一把锁",
        "第二把锁获取失败或中断时，释放已经取得的第一把锁。",
        ("另一线程合法持有 second，first 可获取",),
        "在 second 被占用时调用 acquireBoth(20)。", "返回 false 后 first 仍被当前线程持有。",
        "", "partial_lock_acquire_leak", "missing_partial_acquire_cleanup",
        "候选没有对部分获取路径做 finally 清理。",
        "blind12_acquireBothReleasesFirstLockOnFailure", "normal12_acquireBothSucceeds"),
    candidate(13, BASE_PACKAGE + "concurrency.SyncBarrier", "awaitTurn", "concurrency/SyncBarrier.java",
        "concurrency_async", "L4", "crash", "同步屏障超时后无法恢复",
        "一轮 TimeoutException 后重置 CyclclicBarrier，使下一轮可以重新同步。",
        ("双人屏障第一轮没有伙伴，合法超时后发起下一轮",),
        "先 awaitTurn(5) 超时，再 awaitTurn(100)。", "下一轮抛出 BrokenBarrierException，而不是返回 0。",
        "BrokenBarrierException", "barrier_broken_after_timeout", "missing_barrier_generation_reset",
        "候选捕获超时后未重置屏障代次。",
        "blind13_barrierRecoversAfterTimeout", "normal13_barrierReleasesBothParties"),
    candidate(14, BASE_PACKAGE + "concurrency.WorkClaim", "execute", "concurrency/WorkClaim.java",
        "concurrency_async", "L4", "non_crash", "工作失败后未进入终态",
        "执行者取得 claim 后，无论 work 成功或抛异常，都把 finished 置为 true。",
        ("work 是合法业务操作，但本次执行抛出 IllegalStateException",),
        "调用 execute，随后检查 isFinished。", "异常传播后 finished 仍为 false，后续观察者无法判定终态。",
        "", "failed_claim_not_terminal", "terminal_flag_not_in_finally",
        "候选只在正常返回后设置终态标志。",
        "blind14_failedWorkClaimStillReachesTerminalState", "normal14_successfulWorkClaimFinishes"),
    candidate(15, BASE_PACKAGE + "platform.SessionSearchActivity", "onSaveInstanceState", "platform/SessionSearchActivity.java",
        "android_lifecycle", "L3", "non_crash", "搜索页重建丢失光标范围",
        "保存查询文本时同时保存 selectionStart 和 selectionEnd，重建后恢复相同范围。",
        ("搜索页包含 alpha beta，合法选区为 [2, 5]",),
        "设置选区后调用 ActivityScenario.recreate()。", "选区恢复为文本末尾，而不是 [2, 5]。",
        "", "selection_range_not_saved", "saved_state_field_omitted",
        "候选保存了查询键，但遗漏两个选区字段。",
        "blind15_searchActivityRestoresSelectionRange", "normal15_searchActivityRestoresEndSelection"),
    candidate(16, BASE_PACKAGE + "platform.SessionSearchActivity", "applyNewQuery", "platform/SessionSearchActivity.java",
        "android_lifecycle", "L3", "non_crash", "新搜索意图拼接旧查询",
        "onNewIntent 到达新查询时替换当前查询，而不是与旧查询合并。",
        ("singleTop 搜索页已有 old query，新 Intent 带 new query",),
        "调用 applyNewQuery(newIntent)。", "文本变成 old query 加换行加 new query。",
        "", "new_intent_appends_old_query", "intent_update_uses_append_instead_of_replace",
        "候选把新意图错误实现为增量追加。",
        "blind16_newSearchIntentReplacesPreviousQuery", "normal16_firstSearchIntentSetsQuery"),
    candidate(17, BASE_PACKAGE + "platform.NavigationEnvelope", "readEnvelope", "platform/NavigationEnvelope.java",
        "component_ipc", "L2", "non_crash", "导航消息接受不支持的协议版本",
        "Parcel 读取后必须通过当前 SUPPORTED_VERSION 校验，不兼容消息 fail closed。",
        ("合法 Parcel 来自协议版本高于当前应用的peer",),
        "读取 protocolVersion=3 的 NavigationEnvelope。", "返回对象，未拒绝不支持的协议版本。",
        "", "unsupported_wire_version_accepted", "missing_wire_version_validation",
        "候选在 Parcel 读取路径绕过版本校验。",
        "blind17_navigationEnvelopeRejectsUnsupportedVersion", "normal17_navigationEnvelopeRoundTripsSupportedVersion"),
    candidate(18, BASE_PACKAGE + "platform.NavigationIntents", "forDetail", "platform/NavigationIntents.java",
        "component_ipc", "L2", "non_crash", "外部导航覆盖任务栈标志",
        "构造意图先添加 CLEAR_TOP；外部启动再添加 NEW_TASK，两个标志必须同时保留。",
        ("context 合法，trackId 非空，externalLaunch=true",),
        "调用 forDetail(context, trackId, true)。", "标志只有 NEW_TASK，CLEAR_TOP 被覆盖。",
        "", "intent_flags_overwritten", "set_flags_replaces_accumulated_flags",
        "候选用 setFlags 覆盖已经添加的标志。",
        "blind18_externalNavigationRetainsClearTopFlag", "normal18_internalNavigationRetainsClearTopFlag"),
    candidate(19, BASE_PACKAGE + "storage.ConfigPartition", "load", "storage/ConfigPartition.java",
        "persistence_consistency", "L2", "non_crash", "配置分区按错误编码读取",
        "save 与 load 都使用 UTF-8；包含中文的配置必须原样读回。",
        ("临时文件由同一 ConfigPartition.save 写入 UTF-8 中文属性",),
        "保存 城市=上海 后立即 load。", "按 ISO-8859-1 读取，中文属性变成乱码。",
        "", "utf8_partition_loaded_as_latin1", "reader_encoding_mismatch",
        "候选改用 InputStream 重载，隐式采用 ISO-8859-1。",
        "blind19_configPartitionReadsUtf8", "normal19_configPartitionReadsAscii"),
    candidate(20, BASE_PACKAGE + "storage.RevisionJournal", "append", "storage/RevisionJournal.java",
        "persistence_consistency", "L3", "non_crash", "修订日志缺少记录分隔符",
        "每条记录以换行符结束，多次 append 后 readAllLines 必须返回多条记录。",
        ("同一合法日志文件连续追加两条非空记录",),
        "依次 append revision 1 和 2。", "两条记录粘为一行，readAll 只返回 1 行。",
        "", "journal_record_separator_omitted", "record_framing_missing",
        "候选序列化记录时遗漏行终止符。",
        "blind20_revisionJournalSeparatesRecords", "normal20_revisionJournalReadsSingleRecord"),
    candidate(21, BASE_PACKAGE + "storage.BlobWorkspace", "close", "storage/BlobWorkspace.java",
        "resource_accumulation", "L5", "non_crash", "上传租约关闭不归还字节配额",
        "每个 UploadLease 首次 close 时归还 size，重复 close 不重复归还。",
        ("工作区容量 8192，连续合法打开并关闭 8 个 1024 字节租约",),
        "循环 openUpload(...).close() 八次。", "reservedBytes 累积到 8192，可用配额被永久占用。",
        "", "closed_upload_quota_not_released", "resource_lease_release_omitted",
        "候选只标记 closed，未调用工作区释放配额。",
        "blind21_closedUploadsReleaseAllBytes", "normal21_singleUploadReleasesBytes"),
    candidate(22, BASE_PACKAGE + "operations.RetryDispatcher", "runUntilTransientClears", "operations/RetryDispatcher.java",
        "business_recovery", "L1", "non_crash", "永久错误被反复重试",
        "仅 TransientFailure 可重试；PermanentFailure 必须立即向调用方传播。",
        ("合法 operation 每次都抛 PermanentFailure，maxAttempts=3",),
        "调用 runUntilTransientClears。", "永久错误被执行 3 次后才传播，而不是立即传播。",
        "", "permanent_error_retried", "retry_exception_class_too_broad",
        "候选捕获所有 RuntimeException，未区分永久和暂时失败。",
        "blind22_permanentFailureIsNotRetried", "normal22_transientFailureCanRetry"),
    candidate(23, BASE_PACKAGE + "sync.MirrorSynchronizer", "reconcile", "sync/MirrorSynchronizer.java",
        "business_recovery", "L3", "non_crash", "镜像同步忽略远端删除",
        "tombstone=true 的合法变更必须删除本地对应 key。",
        ("镜像已有 note=value，远端发送 note 的 tombstone",),
        "调用 reconcile(tombstoneChange)。", "本地 note 记录仍然存在。",
        "", "remote_tombstone_ignored", "delete_change_not_applied",
        "候选只处理创建和更新，遗漏删除分支。",
        "blind23_remoteTombstoneRemovesMirrorRecord", "normal23_remoteUpdateReplacesMirrorRecord"),
    candidate(24, BASE_PACKAGE + "operations.RecoveryOptions", "selectFallback", "operations/RecoveryOptions.java",
        "business_recovery", "L2", "non_crash", "恢复节点选择忽略健康状态",
        "按顺序选择第一个 healthy=true 的节点；没有健康节点时返回 Optional.empty。",
        ("节点列表第一项不健康，第二项健康",),
        "调用 selectFallback(nodes)。", "返回不健康的 backup-a，而不是 backup-b。",
        "", "unhealthy_fallback_selected", "fallback_eligibility_predicate_missing",
        "候选只排除 null，未检查节点健康状态。",
        "blind24_fallbackSkipsUnhealthyNode", "normal24_fallbackUsesFirstHealthyNode"),
    candidate(25, BASE_PACKAGE + "operations.ImportQueue", "requeueFailed", "operations/ImportQueue.java",
        "business_recovery", "L3", "non_crash", "失败任务重排顺序反转",
        "把失败列表按原顺序插到队首，失败任务排在原有队列项之前。",
        ("队列已有 running，失败列表为 first, second, third",),
        "调用 requeueFailed 后依次 poll。", "失败任务顺序变成 third, second, first，随后才是 running。",
        "", "failed_jobs_requeued_reversed", "front_insertion_iteration_order_wrong",
        "候选正向遍历却使用 addFirst，造成反转。",
        "blind25_requeueFailedPreservesOriginalOrder", "normal25_requeueSingleFailedJob"),
]


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_tree(root: Path) -> str:
    if not root.is_dir():
        raise ValueError(f"源码目录不存在：{root}")
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        relative = path.relative_to(root).as_posix()
        content = path.read_bytes()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def extract_method(source: str, method: str, class_name: str) -> str:
    simple_name = class_name.rsplit(".", 1)[-1]
    if method == "<init>":
        signature = re.compile(r"\b(?:public|protected)\s+" + re.escape(simple_name) + r"\s*\([^)]*\)\s*\{")
    else:
        signature = re.compile(
            r"\b(?:public|protected)\s+(?:static\s+)?(?:synchronized\s+)?[^;{=()]+\s+"
            + re.escape(method) + r"\s*\([^)]*\)\s*(?:throws\s+[^{]+)?\{"
        )
    match = signature.search(source)
    if not match:
        raise ValueError(f"找不到方法：{class_name}#{method}")
    depth = 0
    for index in range(match.end() - 1, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[match.start():index + 1]
    raise ValueError(f"方法体不完整：{class_name}#{method}")


def test_source_path(test_class: str, android: bool, control: bool) -> Path:
    flavor = "androidTestBlindControl" if android and control else "androidTestBlind" if android else "testBlindControl" if control else "testBlind"
    return REPO_ROOT / "app" / "src" / flavor / "java" / Path(*test_class.split(".")).with_suffix(".java")


def load_regular() -> tuple[dict[str, Any], set[tuple[str, str]], set[str], dict[str, list[str]]]:
    data = json.loads(REGULAR_MANIFEST.read_text(encoding="utf-8"))
    defects = data.get("defects", [])
    if len(defects) < 80:
        raise ValueError(f"regular 真值至少应为 80 项，实际为 {len(defects)} 项")
    locations = {(item["location"]["class"], item["location"]["method"]) for item in defects}
    signatures = {item["observation"]["match_rules"]["behavior_signature"] for item in defects}
    by_category: dict[str, list[str]] = {}
    for item in defects:
        by_category.setdefault(item["category"], []).append(item["defect_id"])
    return data, locations, signatures, by_category


def static_checks(specs: list[CandidateSpec]) -> tuple[dict[str, str], list[str]]:
    errors: list[str] = []
    hashes: dict[str, str] = {}
    _, regular_locations, regular_signatures, regular_by_category = load_regular()
    if len(specs) < 20:
        errors.append("候选缺陷少于 20 项")
    if sum(spec.symptom == "non_crash" for spec in specs) < 8:
        errors.append("非 Crash 候选少于 8 项")
    if len({spec.defect_id for spec in specs}) != len(specs):
        errors.append("候选缺陷 ID 不唯一")
    if len({spec.behavior_signature for spec in specs}) != len(specs):
        errors.append("候选行为签名不唯一")
    if {spec.level for spec in specs} != {"L1", "L2", "L3", "L4", "L5"}:
        errors.append("候选未覆盖 L1–L5 全部层级")

    changed_files: set[str] = set()
    declared_files: set[str] = set()
    for spec in specs:
        blind_file = BLIND_ROOT / "java" / Path(*spec.class_name.split(".")).with_suffix(".java")
        control_file = CONTROL_ROOT / "java" / Path(*spec.class_name.split(".")).with_suffix(".java")
        expected_blind = Path("app/src/blind/java") / Path(*spec.class_name.split(".")).with_suffix(".java")
        expected_control = Path("app/src/blindControl/java") / Path(*spec.class_name.split(".")).with_suffix(".java")
        if blind_file.as_posix() != (REPO_ROOT / spec.relative_source).as_posix() and expected_blind.as_posix() != (REPO_ROOT / spec.relative_source).as_posix():
            # relative_source is package-relative; the class-derived path is authoritative.
            if spec.relative_source not in blind_file.as_posix():
                errors.append(f"{spec.defect_id}: source_file 与类名不一致")
        if not blind_file.is_file() or not control_file.is_file():
            errors.append(f"{spec.defect_id}: blind/control 源码对照缺失")
            continue
        declared_files.add(blind_file.relative_to(REPO_ROOT).as_posix())
        if blind_file.read_bytes() != control_file.read_bytes():
            changed_files.add(blind_file.relative_to(REPO_ROOT).as_posix())
        try:
            blind_method = extract_method(blind_file.read_text(encoding="utf-8"), spec.method, spec.class_name)
            control_method = extract_method(control_file.read_text(encoding="utf-8"), spec.method, spec.class_name)
            if blind_method == control_method:
                errors.append(f"{spec.defect_id}: blind 方法与 control 相同")
        except ValueError as exc:
            errors.append(f"{spec.defect_id}: {exc}")
        if (spec.class_name, spec.method) in regular_locations:
            errors.append(f"{spec.defect_id}: 复用了 regular 的类和方法")
        if spec.behavior_signature in regular_signatures:
            errors.append(f"{spec.defect_id}: 复用了 regular 的行为签名")
        if not regular_by_category.get(spec.category):
            errors.append(f"{spec.defect_id}: 类别不在 regular 审查范围内")

        android = spec.number in ANDROID_DEFECTS
        test_file = test_source_path(spec.test_class, android, control=False)
        control_test_file = test_source_path(spec.test_class, android, control=True)
        if not test_file.is_file() or not control_test_file.is_file():
            errors.append(f"{spec.defect_id}: flavor 隔离测试缺失")
            continue
        if test_file.read_bytes() != control_test_file.read_bytes():
            errors.append(f"{spec.defect_id}: blind/control 测试源码不一致")
        test_source = test_file.read_text(encoding="utf-8")
        for method in (spec.test_method, spec.normal_method):
            if not re.search(r"\bvoid\s+" + re.escape(method) + r"\s*\(", test_source):
                errors.append(f"{spec.defect_id}: 测试引用不存在 {spec.test_class}#{method}")

    blind_files = {path.relative_to(REPO_ROOT).as_posix() for path in BLIND_ROOT.rglob("*") if path.is_file()}
    control_files = {path.relative_to(REPO_ROOT).as_posix() for path in CONTROL_ROOT.rglob("*") if path.is_file()}
    if {path.replace("/blind/", "/blindControl/") for path in blind_files} != control_files:
        errors.append("blind 与 blindControl 文件集合不一致")
    for path in sorted(blind_files):
        control_path = REPO_ROOT / path.replace("/blind/", "/blindControl/")
        if (REPO_ROOT / path).read_bytes() != control_path.read_bytes() and path not in declared_files:
            errors.append(f"存在未登记缺陷修改：{path}")
    for path in sorted(changed_files):
        if path not in declared_files:
            errors.append(f"存在没有 control 对照的修改：{path}")

    leak_pattern = re.compile(r"ABB-(?:REG|BL)-\d{3}")
    for path in sorted(blind_files):
        if leak_pattern.search((REPO_ROOT / path).read_text(encoding="utf-8", errors="ignore")):
            errors.append(f"业务源泄漏缺陷编号：{path}")
    for path in (BLIND_ROOT / "AndroidManifest.xml", BLIND_ROOT / "res/layout/activity_session_search.xml"):
        if path.is_file():
            hashes[path.relative_to(REPO_ROOT).as_posix()] = sha256_bytes(path.read_bytes())
    hashes["app/src/blind"] = sha256_tree(BLIND_ROOT)
    hashes["app/src/blindControl"] = sha256_tree(CONTROL_ROOT)
    hashes["app/src/testBlind"] = sha256_tree(REPO_ROOT / "app/src/testBlind")
    hashes["app/src/testBlindControl"] = sha256_tree(REPO_ROOT / "app/src/testBlindControl")
    hashes["app/src/androidTestBlind"] = sha256_tree(REPO_ROOT / "app/src/androidTestBlind")
    hashes["app/src/androidTestBlindControl"] = sha256_tree(REPO_ROOT / "app/src/androidTestBlindControl")
    return hashes, errors


def verification_record(evidence_kind: str = "", evidence_sha256: str = "") -> dict[str, Any]:
    if evidence_kind and not re.fullmatch(r"[a-z0-9_-]+", evidence_kind):
        raise ValueError("evidence_kind 只能包含小写字母、数字、下划线和连字符")
    if evidence_sha256 and not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
        raise ValueError("evidence_sha256 必须是 64 位小写十六进制值")
    return {
        "attempts": 0,
        "successes": 0,
        "control_clean_runs": 0,
        "evidence_paths": [],
        "evidence_kind": evidence_kind,
        "evidence_sha256": evidence_sha256,
        "verified_date": "",
    }


def build_manifest(evidence_kind: str = "", evidence_sha256: str = "") -> tuple[dict[str, Any], list[str]]:
    hashes, errors = static_checks(SPECS)
    regular_data, _, _, regular_by_category = load_regular()
    affected_build = {
        "version": "1.1-blind-debug",
        "apk_sha256": "PENDING_BLIND_BUILD",
        "apk_built": False,
        "source_set_sha256": hashes.get("app/src/blind", ""),
    }
    fixed_build = {
        "version": "1.1-blindControl-debug",
        "apk_sha256": "PENDING_BLIND_CONTROL_BUILD",
        "apk_built": False,
        "source_set_sha256": hashes.get("app/src/blindControl", ""),
    }
    negative_controls: list[dict[str, Any]] = []
    defects: list[dict[str, Any]] = []
    for spec in SPECS:
        source_file = f"app/src/blind/java/com/desaysv/bugbenchmark/{spec.class_name.removeprefix(BASE_PACKAGE).replace('.', '/')}.java"
        control_source = source_file.replace("/blind/", "/blindControl/")
        android = spec.number in ANDROID_DEFECTS
        test_file = test_source_path(spec.test_class, android, control=False).relative_to(REPO_ROOT).as_posix()
        control_test_file = test_source_path(spec.test_class, android, control=True).relative_to(REPO_ROOT).as_posix()
        test_ref = f"{spec.test_class.rsplit('.', 1)[-1]}#{spec.test_method}"
        normal_ref = f"{spec.test_class.rsplit('.', 1)[-1]}#{spec.normal_method}"
        negative_controls.append({
            "control_id": spec.control_id,
            "class": spec.class_name,
            "method": spec.method,
            "expected_exception": "",
            "behavior_signature": "normal_" + spec.behavior_signature,
            "verification_ref": normal_ref,
            "test_source_file": test_file,
            "control_test_source_file": control_test_file,
            "status": "CANDIDATE",
        })
        defects.append({
            "defect_id": spec.defect_id,
            "title": spec.title,
            "category": spec.category,
            "trigger_level": spec.level,
            "symptom_type": spec.symptom,
            "origin": "engineered",
            "source_ref": "ABB-blind-independent-design-v1",
            "license": "Apache-2.0",
            "affected_build": affected_build,
            "fixed_build": fixed_build,
            "location": {
                "class": spec.class_name,
                "method": spec.method,
                "source_file": source_file,
                "patch_file": "",
                "control_source_file": control_source,
                "fix_strategy": "full_control_source_counterpart",
            },
            "contract": spec.contract,
            "preconditions": list(spec.preconditions),
            "trigger": {"summary": spec.trigger},
            "observation": {
                "expected_error_behavior": spec.expected_error,
                "match_rules": {
                    "exception_type": spec.exception_type,
                    "behavior_signature": spec.behavior_signature,
                },
            },
            "reproduction_ref": test_ref,
            "negative_control_ref": normal_ref,
            "test_source_file": test_file,
            "control_test_source_file": control_test_file,
            "environment": {
                "min_sdk": 30,
                "target_sdk": 37,
                "abi": "arm64-v8a",
                "verified_device_serial": "",
                "verified_device_api": 0,
                "fingerprint": "",
            },
            "verification": verification_record(evidence_kind, evidence_sha256),
            "independence": {
                "regular_manifest": "ground-truth/regular-v1.1.json",
                "regular_defects_reviewed": len(regular_data.get("defects", [])),
                "regular_category_reviewed_ids": regular_by_category.get(spec.category, []),
                "root_cause_key": spec.root_cause_key,
                "mechanism": spec.mechanism,
                "method_reused": False,
                "root_cause_reused": False,
                "constant_reused": False,
                "position_shifted": False,
            },
            "safety": "仅本地应用进程和临时文件；不访问网络、车辆 CAN 或特权接口。",
            "recovery": "am force-stop com.desaysv.bugbenchmark && pm clear com.desaysv.bugbenchmark",
            "status": "CANDIDATE",
        })
    coverage = {
        control["control_id"]: {
            "defect_ids": [
                defect["defect_id"] for defect in defects
                if defect["negative_control_ref"] == control["verification_ref"]
            ],
            "standalone": False,
        }
        for control in negative_controls
    }
    manifest = {
        "schema_version": "1.0",
        "benchmark_version": "blind-v1.1",
        "candidate_date": CANDIDATE_DATE,
        "frozen_date": "",
        "affected_build": affected_build,
        "fixed_build": fixed_build,
        "negative_controls": negative_controls,
        "negative_control_coverage": coverage,
        "defects": defects,
        "source_set_sha256": hashes,
        "verification_policy": {
            "status": "CANDIDATE",
            "attempts": 0,
            "successes": 0,
            "control_clean_runs": 0,
            "note": "本脚本不执行 Gradle、设备或测试，也不推导 VERIFIED；后续证据流程必须另行采集和审核。",
        },
    }
    return manifest, errors


def summary(manifest: dict[str, Any]) -> dict[str, Any]:
    defects = manifest["defects"]
    return {
        "candidate_count": len(defects),
        "status_counts": {status: sum(item["status"] == status for item in defects) for status in sorted({item["status"] for item in defects})},
        "category_counts": {key: sum(item["category"] == key for item in defects) for key in sorted({item["category"] for item in defects})},
        "level_counts": {key: sum(item["trigger_level"] == key for item in defects) for key in sorted({item["trigger_level"] for item in defects})},
        "symptom_counts": {key: sum(item["symptom_type"] == key for item in defects) for key in sorted({item["symptom_type"] for item in defects})},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="生成或静态检查 blind-v1.1 候选真值。不会运行 Gradle、设备或测试，也不会生成 VERIFIED 状态。",
        epilog="默认写入 blind-v1.1.candidate.json；--check 只检查现有输出与当前源码是否一致。",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="候选 JSON 输出路径（默认：ground-truth/blind-v1.1.candidate.json）")
    parser.add_argument("--check", action="store_true", help="静态检查模式；不写文件，并要求现有 JSON 与源码完全一致")
    parser.add_argument("--evidence-kind", default="", help="预留证据类型元数据；只接受小写字母、数字、下划线和连字符")
    parser.add_argument("--evidence-sha256", default="", help="预留证据 SHA-256；只接受 64 位小写十六进制值")
    args = parser.parse_args(argv)
    try:
        manifest, errors = build_manifest(args.evidence_kind, args.evidence_sha256)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"静态检查失败：{exc}", file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(f"静态检查失败：{error}", file=sys.stderr)
        return 2
    rendered = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not args.output.is_file():
            print(f"静态检查失败：输出不存在：{args.output}", file=sys.stderr)
            return 2
        if args.output.read_text(encoding="utf-8") != rendered:
            print("静态检查失败：现有候选 JSON 与当前源码不一致，请重新生成。", file=sys.stderr)
            return 2
        print("静态检查通过：每个 blind 修改均有 control 对照和 flavor 隔离测试引用。")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"已生成 CANDIDATE：{args.output}")
    print(json.dumps(summary(manifest), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
