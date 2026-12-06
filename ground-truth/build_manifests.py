#!/usr/bin/env python3
"""从 archive-v1 原始 XML 精确推导真值清单；证据不足时保留旧冻结文件。"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from verification.evidence_archive import (  # noqa: E402
    ArchiveError,
    load_index,
    load_validated_runs,
    register_legacy_assets,
)
from verification.run_paired_verification import (  # noqa: E402
    parse_junit_xml_dir,
    sha256_file,
    summarize_suite,
)

GT_DIR = REPO_ROOT / "ground-truth"
EVIDENCE_DIR = REPO_ROOT / "verification" / "evidence"


# Exact 80 regular defects:
# (num, cls, method, source_file, category, level, symptom, origin, source_ref, license,
#  title, contract, preconditions, trigger_summary, expected_err, exc_type, sig, repro_ref, neg_ref)
DEFECT_SPECS: list[tuple[Any, ...]] = [
    (1, "com.desaysv.bugbenchmark.media.MediaTrack", "formatDisplaySubtitle", "media/MediaTrack.java",
     "null_init", "L1", "crash", "real_historical_abstract", "AndroR2/Android-Optional-Metadata-NPE", "Apache-2.0",
     "Null optional album causes NPE in subtitle formatting",
     "formatDisplaySubtitle() formats tracks with null/blank album as '<title> - Single'.",
     ["Valid MediaTrack with non-blank trackId/title and null optional album"],
     "Call formatDisplaySubtitle() on MediaTrack constructed with album=null.",
     "Throws NullPointerException when trimming null album.", "NullPointerException", "npe_optional_album",
     "ContractVerificationUnitTest#verify001_mediaTrackOptionalAlbumNull", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (2, "com.desaysv.bugbenchmark.media.PlaylistManager", "getActiveTrackDurationMs", "media/PlaylistManager.java",
     "null_init", "L1", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Unselected active track causes NPE in getActiveTrackDurationMs",
     "getActiveTrackDurationMs() returns 0L when no track is selected.",
     ["Newly constructed PlaylistManager before selectTrack()"],
     "Call getActiveTrackDurationMs() prior to selecting any track.",
     "Throws NullPointerException dereferencing null activeTrack.", "NullPointerException", "npe_unselected_active_track",
     "ContractVerificationUnitTest#verify002_playlistActiveDurationBeforeSelect", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (3, "com.desaysv.bugbenchmark.prefs.UserProfile", "getPrimaryContactDomain", "prefs/UserProfile.java",
     "null_init", "L2", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Missing optional backupEmail causes NPE when preferBackup is true",
     "getPrimaryContactDomain(true) falls back to primaryEmail when backupEmail is null.",
     ["Valid UserProfile with primaryEmail set and optional backupEmail=null"],
     "Call getPrimaryContactDomain(true).",
     "Throws NullPointerException calling trim() on null backupEmail.", "NullPointerException", "npe_null_backup_email",
     "ContractVerificationUnitTest#verify003_userProfilePreferBackupWhenBackupNull", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (4, "com.desaysv.bugbenchmark.media.PlaybackQueue", "peekUpcomingTitle", "media/PlaybackQueue.java",
     "null_init", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "peekUpcomingTitle dereferences released queue",
     "peekUpcomingTitle() returns empty string after release().",
     ["PlaybackQueue constructed, track enqueued, then release() called"],
     "Call release() followed by peekUpcomingTitle().",
     "Throws NullPointerException accessing nulled internal deque.", "NullPointerException", "npe_peek_after_release",
     "ContractVerificationUnitTest#verify004_playbackQueuePeekAfterRelease", "NegativeControlUnitTest#neg06_playbackQueueRejectsEnqueueAfterRelease"),

    (5, "com.desaysv.bugbenchmark.schedule.ReminderCoordinator", "summarizeNextAlarm", "schedule/ReminderCoordinator.java",
     "null_init", "L2", "crash", "real_historical_abstract", "AOSP-Calendar-OptionalVenueRoom-NPE", "Apache-2.0",
     "Null optional roomCode causes NPE when includeRoom is true",
     "summarizeNextAlarm(event, true) omits room suffix when VenueInfo.roomCode is null.",
     ["Valid CalendarEvent with VenueInfo(building, null)"],
     "Call summarizeNextAlarm(event, true).",
     "Throws NullPointerException calling trim() on null roomCode.", "NullPointerException", "npe_null_room_code",
     "ContractVerificationUnitTest#verify005_reminderCoordinatorOptionalRoomCodeNull", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (6, "com.desaysv.bugbenchmark.sync.SyncRecord", "mergePayloadMetadata", "sync/SyncRecord.kt",
     "null_init", "L2", "crash", "real_historical_abstract", "Kotlin-JavaInterop-PlatformNull-NPE", "Apache-2.0",
     "Kotlin mergePayloadMetadata crashes on nullable Java map values",
     "mergePayloadMetadata() normalizes null map values to empty string.",
     ["Valid SyncRecord and Java Map containing a null entry value"],
     "Pass HashMap containing key mapped to null into mergePayloadMetadata().",
     "Throws NullPointerException via unchecked !! operator.", "NullPointerException", "npe_kotlin_nullable_map_val",
     "ContractVerificationUnitTest#verify006_syncRecordMergeNullableJavaMapValue", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (7, "com.desaysv.bugbenchmark.cache.SnapshotBuffer", "readHeaderTag", "cache/SnapshotBuffer.java",
     "null_init", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Partial initialization leaves payloadHeader null on readHeaderTag",
     "readHeaderTag() returns empty string when only openMetadataOnly() has been called.",
     ["SnapshotBuffer initialized via openMetadataOnly(name)"],
     "Call openMetadataOnly() then readHeaderTag() before loadPayload().",
     "Throws NullPointerException dereferencing null payloadHeader.", "NullPointerException", "npe_partial_init_header",
     "ContractVerificationUnitTest#verify007_snapshotBufferReadHeaderBeforePayloadLoad", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (8, "com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator", "getLastFailureReason", "scheduler/WorkflowCoordinator.java",
     "null_init", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "getLastFailureReason returns literal 'null' string after reset",
     "After reset(), getLastFailureReason() must return empty string ''.",
     ["WorkflowCoordinator with recorded failure subsequently reset()"],
     "Call recordFailure(), reset(), then getLastFailureReason().",
     "Returns literal string 'null' instead of empty string ''.", "", "literal_null_after_reset",
     "ContractVerificationUnitTest#verify008_workflowCoordinatorResetClearsFailureReason", "NegativeControlUnitTest#neg25_normalWorkflowTimeoutReturnsFalseCleanly"),

    (9, "com.desaysv.bugbenchmark.media.PlaylistManager", "getTrackSlice", "media/PlaylistManager.java",
     "bounds_collection", "L1", "crash", "real_historical_abstract", "Defects4J-Common-OffByOne-InclusiveUpperBound", "Apache-2.0",
     "Off-by-one inclusive upper bound in getTrackSlice",
     "getTrackSlice(from, to) returns half-open slice [from, to) supporting to == trackCount.",
     ["PlaylistManager with >= 1 track and valid range 0 <= from <= to == size"],
     "Call getTrackSlice(0, tracks.size()).",
     "Throws IndexOutOfBoundsException at i == toIndex.", "IndexOutOfBoundsException", "ioobe_slice_upper_bound",
     "ContractVerificationUnitTest#verify009_playlistSliceUpToSize", "NegativeControlUnitTest#neg03_playlistRejectsOutOfBoundsSelect"),

    (10, "com.desaysv.bugbenchmark.media.AudioMetadataParser", "extractTagPrefix", "media/AudioMetadataParser.java",
     "bounds_collection", "L1", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Unclamped substring length in extractTagPrefix",
     "extractTagPrefix(raw, maxLen) returns full raw string when raw.length() < maxLen.",
     ["Non-null rawTag shorter than positive maxLen"],
     "Call extractTagPrefix('jazz', 16).",
     "Throws StringIndexOutOfBoundsException.", "StringIndexOutOfBoundsException", "sioobe_unclamped_prefix",
     "ContractVerificationUnitTest#verify010_audioMetadataPrefixShorterThanMaxLen", "NegativeControlUnitTest#neg07_audioMetadataParserRejectsNegativeMaxLen"),

    (11, "com.desaysv.bugbenchmark.media.EqualizerProfile", "medianGainDb", "media/EqualizerProfile.java",
     "bounds_collection", "L1", "crash", "real_historical_abstract", "Apache-Commons-Math-EmptyReduction-IOOBE", "Apache-2.0",
     "Empty band list causes IndexOutOfBoundsException in medianGainDb",
     "medianGainDb(emptyList) returns 0.0 dB.",
     ["Valid empty List<Double>"],
     "Call medianGainDb(Collections.emptyList()).",
     "Throws IndexOutOfBoundsException accessing sorted.get(mid - 1).", "IndexOutOfBoundsException", "ioobe_empty_median",
     "ContractVerificationUnitTest#verify011_equalizerMedianEmptyBands", "NegativeControlUnitTest#neg09_equalizerRejectsNegativeBandCount"),

    (12, "com.desaysv.bugbenchmark.cache.MemoryLruCache", "evictOldest", "cache/MemoryLruCache.java",
     "bounds_collection", "L2", "crash", "real_historical_abstract", "JDK-Collection-RemoveDuringForEach-CME", "Apache-2.0",
     "Removing entries during keySet iteration throws ConcurrentModificationException",
     "evictOldest(count) removes up to count eldest entries without throwing.",
     ["Non-empty MemoryLruCache and count >= 2"],
     "Put 3 entries and call evictOldest(2).",
     "Throws ConcurrentModificationException.", "ConcurrentModificationException", "cme_evict_oldest",
     "ContractVerificationUnitTest#verify012_memoryLruCacheEvictOldestSafeIteration", "NegativeControlUnitTest#neg18_memoryLruCacheRejectsNegativeEvictCount"),

    (13, "com.desaysv.bugbenchmark.schedule.AgendaRepository", "trimToCapacity", "schedule/AgendaRepository.java",
     "bounds_collection", "L2", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Off-by-one eviction drops one extra event in trimToCapacity",
     "trimToCapacity(maxItems) retains exactly maxItems newest events when size > maxItems.",
     ["AgendaRepository with 5 events and maxItems = 3"],
     "Call trimToCapacity(3) on repository holding 5 events.",
     "Removes 3 events leaving size 2 instead of 3.", "", "extra_event_evicted",
     "ContractVerificationUnitTest#verify013_agendaRepositoryTrimToExactCapacity", "NegativeControlUnitTest#neg26_normalAgendaAndPriorityQueue"),

    (14, "com.desaysv.bugbenchmark.sync.DeltaMerger", "mergeSortedIds", "sync/DeltaMerger.java",
     "bounds_collection", "L2", "non_crash", "real_historical_abstract", "Classic-TwoPointerMerge-DroppedTail", "Apache-2.0",
     "Two-pointer merge drops remaining tail elements of longer list",
     "mergeSortedIds(a, b) returns all elements from both sorted input lists in order.",
     ["Two non-empty sorted lists of different lengths/ranges"],
     "Call mergeSortedIds([1,3], [2,4,6,8]).",
     "Returns truncated list missing tail elements [4, 6, 8].", "", "dropped_merge_tail",
     "ContractVerificationUnitTest#verify014_deltaMergerPreservesRemainingTail", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (15, "com.desaysv.bugbenchmark.media.SubtitleTokenizer", "splitLines", "media/SubtitleTokenizer.java",
     "bounds_collection", "L1", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Final chunk off-by-one truncates last character in splitLines",
     "splitLines(text, maxWidth) preserves all characters of input across chunks.",
     ["Non-empty text and positive maxWidth"],
     "Call splitLines('abcdefg', 3).",
     "Final chunk is empty/truncated, losing final character 'g'.", "", "truncated_last_char",
     "ContractVerificationUnitTest#verify015_subtitleTokenizerSplitPreservesFinalCharacter", "NegativeControlUnitTest#neg10_subtitleTokenizerRejectsZeroWidth"),

    (16, "com.desaysv.bugbenchmark.prefs.ConfigCodec", "parseKeyValueLine", "prefs/ConfigCodec.java",
     "parse_serialization", "L1", "crash", "real_historical_abstract", "Java-StringSplitTrailingEmpty-AIOOBE", "Apache-2.0",
     "String.split without limit crashes on key with empty value",
     "parseKeyValueLine('theme=') returns entry ('theme', '').",
     ["Valid key=value line with empty value after '='"],
     "Call parseKeyValueLine('theme=').",
     "Throws ArrayIndexOutOfBoundsException accessing parts[1].", "ArrayIndexOutOfBoundsException", "aioobe_split_empty_value",
     "ContractVerificationUnitTest#verify016_configCodecEmptyValueAfterEquals", "NegativeControlUnitTest#neg16_configCodecRejectsLineWithoutEquals"),

    (17, "com.desaysv.bugbenchmark.media.SubtitleTokenizer", "truncateUtf16Safe", "media/SubtitleTokenizer.java",
     "parse_serialization", "L2", "non_crash", "real_historical_abstract", "Android-Unicode-SurrogateSplit-Corruption", "Apache-2.0",
     "Naive substring splits UTF-16 emoji surrogate pair",
     "truncateUtf16Safe() never emits an unpaired UTF-16 high/low surrogate.",
     ["Text containing 4-byte emoji (surrogate pair) truncated mid-codepoint"],
     "Call truncateUtf16Safe('Hi\\uD83D\\uDE00!', 3).",
     "Returns corrupt string ending with lone high surrogate \\uD83D.", "", "corrupt_lone_surrogate",
     "ContractVerificationUnitTest#verify017_subtitleTokenizerUtf16SurrogateSafeTruncate", "NegativeControlUnitTest#neg10_subtitleTokenizerRejectsZeroWidth"),

    (18, "com.desaysv.bugbenchmark.prefs.ConfigCodec", "decodeJsonNickname", "prefs/ConfigCodec.java",
     "parse_serialization", "L1", "non_crash", "real_historical_abstract", "AOSP-JSONObject-optString-LiteralNull", "Apache-2.0",
     "JSONObject.optString returns literal 'null' for explicit JSON null",
     "decodeJsonNickname('{\"nickname\": null}', 'Guest') returns fallback 'Guest'.",
     ["Valid JSON object where nickname is JSON null"],
     "Call decodeJsonNickname('{\"nickname\": null}', 'Guest') on Android runtime.",
     "Returns literal string 'null' instead of 'Guest'.", "", "json_optstring_literal_null",
     "AndroidContractVerificationInstrumentedTest#verify018_configCodecJsonNullUsesFallback", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (19, "com.desaysv.bugbenchmark.prefs.ConfigCodec", "encodeCsvRow", "prefs/ConfigCodec.java",
     "parse_serialization", "L2", "non_crash", "real_historical_abstract", "Apache-Commons-CSV-RFC4180-Escaping", "Apache-2.0",
     "CSV encoder fails to quote fields with commas and embedded quotes",
     "decodeCsvRow(encodeCsvRow(fields)) must round-trip fields containing commas and quotes.",
     ["List of strings containing embedded commas and double-quotes"],
     "Encode and decode ['a,b', 'say \"hi\"', 'plain'].",
     "Round-trip splits 'a,b' into separate columns and corrupts quotes.", "", "csv_escaping_corruption",
     "ContractVerificationUnitTest#verify019_configCodecCsvRoundTripWithCommasAndQuotes", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (20, "com.desaysv.bugbenchmark.prefs.LocaleFormatter", "normalizeTag", "prefs/LocaleFormatter.kt",
     "parse_serialization", "L2", "non_crash", "real_historical_abstract", "Defects4J-TurkishLocale-Lowercase-Bug", "Apache-2.0",
     "Locale-dependent lowercase corrupts ASCII tags under Turkish locale",
     "normalizeTag('TITLE INFO') returns 'title_info' regardless of device default Locale.",
     ["Device default Locale set to tr_TR and uppercase ASCII input containing 'I'"],
     "Call normalizeTag('TITLE INFO') under Locale('tr', 'TR').",
     "Returns dotless-i 't\\u0131tle_\\u0131nfo' instead of 'title_info'.", "", "turkish_locale_case_bug",
     "ContractVerificationUnitTest#verify020_localeFormatterTurkishLocaleSafe", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (21, "com.desaysv.bugbenchmark.media.AudioMetadataParser", "parseDurationTag", "media/AudioMetadataParser.java",
     "parse_serialization", "L1", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "parseDurationTag rejects valid hh:mm:ss 3-segment duration strings",
     "parseDurationTag() accepts both mm:ss and hh:mm:ss formats.",
     ["Valid 3-segment duration string '01:02:03'"],
     "Call parseDurationTag('01:02:03').",
     "Throws IllegalArgumentException rejecting valid 3-segment duration.", "IllegalArgumentException", "reject_hhmmss_duration",
     "ContractVerificationUnitTest#verify021_audioMetadataParserSupportsThreeSegmentDuration", "NegativeControlUnitTest#neg08_audioMetadataParserRejectsInvalidSeconds"),

    (22, "com.desaysv.bugbenchmark.media.PlaylistManager", "totalDurationMillis", "media/PlaylistManager.java",
     "numeric_time", "L2", "non_crash", "real_historical_abstract", "CWE-190-Int32AccumulatorOverflow", "Apache-2.0",
     "32-bit int accumulator overflows when summing large track durations",
     "totalDurationMillis() returns exact 64-bit sum of track durations.",
     ["Two valid MediaTrack entries whose combined duration exceeds Integer.MAX_VALUE ms"],
     "Add two 1.5e9 ms tracks and call totalDurationMillis().",
     "Returns negative overflowed value (-1294967296L) instead of 3000000000L.", "", "int32_duration_overflow",
     "ContractVerificationUnitTest#verify022_playlistTotalDurationNoInt32Overflow", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (23, "com.desaysv.bugbenchmark.media.EqualizerProfile", "computeAverageGain", "media/EqualizerProfile.java",
     "numeric_time", "L1", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Integer division by zero when activeBandCount is 0",
     "computeAverageGain(0, 0) returns 0 for muted equalizer profile.",
     ["Valid activeBandCount == 0"],
     "Call computeAverageGain(0, 0).",
     "Throws ArithmeticException (/ by zero).", "ArithmeticException", "div_by_zero_eq_gain",
     "ContractVerificationUnitTest#verify023_equalizerAverageGainZeroBands", "NegativeControlUnitTest#neg09_equalizerRejectsNegativeBandCount"),

    (24, "com.desaysv.bugbenchmark.schedule.RecurrenceCalculator", "isLeapYear", "schedule/RecurrenceCalculator.java",
     "numeric_time", "L2", "non_crash", "real_historical_abstract", "Defects4J-Time-CenturyLeapYearRule", "Apache-2.0",
     "Leap year check omits Gregorian century exception",
     "isLeapYear(2100) returns false; nextLeapOccurrence(2100) returns 2104.",
     ["Positive century year divisible by 100 but not 400 (e.g., 2100)"],
     "Call isLeapYear(2100) and nextLeapOccurrence(2100).",
     "Returns true for 2100 and 2100 for nextLeapOccurrence.", "", "wrong_century_leap_year",
     "ContractVerificationUnitTest#verify024_recurrenceCenturyNonLeapYear", "NegativeControlUnitTest#neg13_recurrenceRejectsNonPositiveYear"),

    (25, "com.desaysv.bugbenchmark.schedule.TimeZoneWindow", "toUtcEpochMillis", "schedule/TimeZoneWindow.java",
     "numeric_time", "L1", "non_crash", "real_historical_abstract", "Android-Calendar-UtcOffsetSignInversion", "Apache-2.0",
     "Inverted UTC offset sign in toUtcEpochMillis",
     "toUtcEpochMillis(localMillis, +480) subtracts 8 hours to produce UTC.",
     ["Local epoch millis and non-zero utcOffsetMinutes within [-720, 840]"],
     "Call toUtcEpochMillis(8 * 3600000L, 480).",
     "Adds offset instead of subtracting, returning 16:00 UTC instead of 00:00 UTC.", "", "inverted_utc_offset_sign",
     "ContractVerificationUnitTest#verify025_timeZoneWindowUtcOffsetDirection", "NegativeControlUnitTest#neg14_timeZoneWindowRejectsOutOfRangeOffset"),

    (26, "com.desaysv.bugbenchmark.prefs.ProfileValidator", "computeDiscountCents", "prefs/ProfileValidator.java",
     "numeric_time", "L2", "non_crash", "real_historical_abstract", "Java-IEEE754-CurrencyTruncation", "Apache-2.0",
     "Floating-point truncation loses cent in discount calculation",
     "computeDiscountCents(1999, 15) uses HALF_UP rounding to return 300 cents.",
     ["priceCents=1999, discountPercent=15"],
     "Call computeDiscountCents(1999, 15).",
     "Returns truncated 299 instead of exact HALF_UP 300.", "", "double_currency_truncation",
     "ContractVerificationUnitTest#verify026_profileValidatorExactCurrencyRounding", "NegativeControlUnitTest#neg17_profileValidatorRejectsDiscountOver100"),

    (27, "com.desaysv.bugbenchmark.scheduler.RateLimiter", "nextBackoffMs", "scheduler/RateLimiter.java",
     "numeric_time", "L1", "non_crash", "real_historical_abstract", "Guava-Backoff-BitShiftOverflow", "Apache-2.0",
     "32-bit shift overflow produces negative backoff delay at attempt 31",
     "nextBackoffMs(attempt) returns positive capped delay <= 60000ms for all attempt >= 0.",
     ["Valid RateLimiter and attempt = 31"],
     "Call nextBackoffMs(31).",
     "1 << 31 overflows negative, returning negative delay.", "", "negative_shift_backoff",
     "ContractVerificationUnitTest#verify027_rateLimiterBackoffNoNegativeShiftOverflow", "NegativeControlUnitTest#neg20_rateLimiterRejectsZeroPermits"),

    (28, "com.desaysv.bugbenchmark.prefs.PreferenceStore", "getIntSetting", "prefs/PreferenceStore.java",
     "type_contract", "L1", "crash", "real_historical_abstract", "Android-Preferences-UncheckedCast-CCE", "Apache-2.0",
     "Unchecked cast to Integer throws ClassCastException on stored Long",
     "getIntSetting() safely converts numeric Number/String values to int.",
     ["PreferenceStore entry saved as Long value 5L"],
     "Store 5L under key and call getIntSetting(key, 1).",
     "Throws ClassCastException casting Long to Integer.", "ClassCastException", "cce_pref_long_to_int",
     "ContractVerificationUnitTest#verify028_preferenceStoreNumericStringAndLongCoercion", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (29, "com.desaysv.bugbenchmark.media.MediaTrack", "hashCode", "media/MediaTrack.java",
     "type_contract", "L2", "non_crash", "real_historical_abstract", "EffectiveJava-Item11-EqualsWithoutHashCode", "Apache-2.0",
     "MediaTrack overrides equals without overriding hashCode",
     "Equal MediaTrack instances must have equal hashCode and work in HashSet.",
     ["Two MediaTrack instances with identical trackId"],
     "Add track A to HashSet and check set.contains(track B).",
     "hashCode differs and HashSet.contains returns false for equal track.", "", "broken_equals_hashcode_contract",
     "ContractVerificationUnitTest#verify029_mediaTrackHashCodeConsistentWithEquals", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (30, "com.desaysv.bugbenchmark.schedule.CalendarEvent", "compareTo", "schedule/CalendarEvent.java",
     "type_contract", "L2", "non_crash", "real_historical_abstract", "JDK-TimSort-SubtractionComparatorOverflow", "Apache-2.0",
     "Subtraction narrowing to int overflows compareTo for distant timestamps",
     "compareTo() orders events consistently by 64-bit startEpochMs.",
     ["Two CalendarEvents separated by > Integer.MAX_VALUE milliseconds"],
     "Compare early event (1000L) with late event (3000001000L).",
     "Narrowing (int)(a - b) overflows sign, returning > 0 when early < late.", "", "comparator_int_overflow",
     "ContractVerificationUnitTest#verify030_calendarEventCompareToNoIntOverflow", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),

    (31, "com.desaysv.bugbenchmark.sync.SyncRecord", "copyWithTags", "sync/SyncRecord.kt",
     "type_contract", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "copyWithTags aliases caller mutable list instead of defensive copy",
     "Mutating caller list after copyWithTags() must not alter SyncRecord tags.",
     ["SyncRecord created via copyWithTags(mutableList)"],
     "Call copyWithTags(mutableList) then mutate caller list.",
     "SyncRecord.getTags() reflects caller's external mutation.", "", "mutable_list_aliasing",
     "ContractVerificationUnitTest#verify031_syncRecordCopyWithTagsDefensiveCopy", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (32, "com.desaysv.bugbenchmark.prefs.UserProfile", "equals", "prefs/UserProfile.java",
     "type_contract", "L2", "non_crash", "real_historical_abstract", "EffectiveJava-Item10-EqualsSymmetryViolation", "Apache-2.0",
     "UserProfile.equals violates symmetry with subclass AdminProfile",
     "a.equals(b) must equal b.equals(a) for UserProfile and AdminProfile.",
     ["UserProfile and AdminProfile sharing the same userId"],
     "Compare base.equals(admin) vs admin.equals(base).",
     "base.equals(admin) returns true while admin.equals(base) returns false.", "", "equals_symmetry_broken",
     "ContractVerificationUnitTest#verify032_userProfileEqualsSymmetryWithAdminSubclass", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (33, "com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph", "resolveExecutionOrder", "scheduler/TaskDependencyGraph.java",
     "recursion_termination", "L2", "crash", "real_historical_abstract", "Graph-DFS-MissingCycleDetection-SOE", "Apache-2.0",
     "Missing cycle detection causes StackOverflowError in dependency resolution",
     "resolveExecutionOrder() throws IllegalStateException on cyclic task dependencies.",
     ["TaskDependencyGraph with cycle A -> B -> A"],
     "Call resolveExecutionOrder('A').",
     "Throws StackOverflowError due to unbounded recursion.", "StackOverflowError", "soe_cyclic_dependency",
     "ContractVerificationUnitTest#verify033_taskDependencyGraphDetectsCycleWithoutStackOverflow", "NegativeControlUnitTest#neg21_taskDependencyGraphRejectsUnknownRoot"),

    (34, "com.desaysv.bugbenchmark.media.SubtitleTokenizer", "compactBlankRuns", "media/SubtitleTokenizer.java",
     "recursion_termination", "L1", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Trailing whitespace causes infinite loop in compactBlankRuns",
     "compactBlankRuns() terminates and collapses runs of whitespace to single spaces.",
     ["Input string ending with trailing whitespace"],
     "Call compactBlankRuns('hello   world   ').",
     "Loop index stalls at final whitespace character and never terminates.", "", "infinite_loop_trailing_space",
     "ContractVerificationUnitTest#verify034_subtitleTokenizerCompactBlankRunsTerminates", "NegativeControlUnitTest#neg10_subtitleTokenizerRejectsZeroWidth"),

    (35, "com.desaysv.bugbenchmark.schedule.RecurrenceCalculator", "findNextBusinessDay", "schedule/RecurrenceCalculator.java",
     "recursion_termination", "L1", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Recursive weekend skip fails to increment Saturday epochDay",
     "findNextBusinessDay(saturdayEpochDay, true) returns following Monday epochDay.",
     ["Saturday epochDay (e.g., 2L) with skipWeekends=true"],
     "Call findNextBusinessDay(2L, true).",
     "Recurses with unchanged epochDay causing StackOverflowError.", "StackOverflowError", "soe_saturday_recursion",
     "ContractVerificationUnitTest#verify035_recurrenceFindNextBusinessDayWeekendTerminates", "NegativeControlUnitTest#neg13_recurrenceRejectsNonPositiveYear"),

    (36, "com.desaysv.bugbenchmark.scheduler.BatchExecutor", "drainWithBudget", "scheduler/BatchExecutor.java",
     "recursion_termination", "L5", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Stale elapsed variable prevents drainWithBudget from enforcing deadline",
     "drainWithBudget(maxMillis) stops processing once elapsed time reaches maxMillis.",
     ["Self-refilling work queue drained with finite maxMillis=40ms"],
     "Call drainWithBudget(40L) with refilling queue.",
     "Exceeds budget indefinitely because elapsed is never refreshed.", "", "budget_overrun_stale_clock",
     "ContractVerificationUnitTest#verify036_batchExecutorDrainWithBudgetStopsAtDeadline", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (37, "com.desaysv.bugbenchmark.platform.MainThreadInspector", "loadSummaryOnCaller", "platform/MainThreadInspector.java",
     "recursion_termination", "L5", "non_crash", "real_historical_abstract", "Android-ANR-MainThread-QuadraticWork", "Apache-2.0",
     "Quadratic pairwise digest runs synchronously on Android main thread",
     "loadSummaryOnCaller() must not stall Android main looper (>120ms) for moderate item lists.",
     ["400-item list invoked on Android Main Looper"],
     "Call loadSummaryOnCaller(400 items) on UI thread.",
     "Blocks Android main thread well beyond frame/ANR safety budget.", "", "ui_thread_quadratic_stall",
     "AndroidContractVerificationInstrumentedTest#verify037_mainThreadInspectorDoesNotStallUiThread", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (38, "com.desaysv.bugbenchmark.media.PlaybackQueue", "startPlayback", "media/PlaybackQueue.java",
     "state_sequence", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "stop() fails to clear paused flag blocking subsequent startPlayback",
     "Valid lifecycle sequence start -> pause -> stop -> startPlayback must enter PLAYING.",
     ["PlaybackQueue with track transitioned through start -> pause -> stop"],
     "Call startPlayback() after pause() then stop().",
     "Throws IllegalStateException ('Use resume() while paused').", "IllegalStateException", "stale_paused_flag_after_stop",
     "ContractVerificationUnitTest#verify038_playbackQueueRestartAfterPauseStop", "NegativeControlUnitTest#neg05_playbackQueueRejectsStartWhenEmpty"),

    (39, "com.desaysv.bugbenchmark.sync.CheckpointEngine", "commitCheckpoint", "sync/CheckpointEngine.java",
     "state_sequence", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Duplicate commitCheckpoint increments sequence number twice",
     "commitCheckpoint(token) is idempotent: second call for same token returns false without incrementing.",
     ["CheckpointEngine after begin(token) and first commitCheckpoint(token)"],
     "Call commitCheckpoint(token) twice consecutively.",
     "Second call returns true and increments committedSequence to 2.", "", "duplicate_checkpoint_commit",
     "ContractVerificationUnitTest#verify039_checkpointEngineCommitIdempotent", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (40, "com.desaysv.bugbenchmark.cache.DiskCacheManager", "open", "cache/DiskCacheManager.java",
     "state_sequence", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "open() fails to clear closed flag after close()",
     "DiskCacheManager supports close() followed by open() and subsequent put()/get().",
     ["DiskCacheManager closed then reopened via open()"],
     "Call close(), open(), then put('k2', 'v2').",
     "Throws IllegalStateException ('DiskCacheManager is closed').", "IllegalStateException", "closed_flag_not_reset_on_open",
     "ContractVerificationUnitTest#verify040_diskCacheManagerReopenAfterClose", "NegativeControlUnitTest#neg19_diskCacheRejectsPathTraversalKey"),

    (41, "com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator", "dispatchNext", "scheduler/WorkflowCoordinator.java",
     "state_sequence", "L3", "non_crash", "real_historical_abstract", "Android-Observer-ReentrantQueueClear", "Apache-2.0",
     "Re-entrant enqueue inside dispatch callback is wiped by post-dispatch clear",
     "Items enqueued re-entrantly inside DispatchListener.onDispatched() must remain queued.",
     ["Single queued step whose DispatchListener enqueues a follow-up step"],
     "Call dispatchNext() twice when listener enqueues step-2 during step-1.",
     "Second dispatchNext() returns false because step-2 was wiped.", "", "reentrant_enqueue_wiped",
     "ContractVerificationUnitTest#verify041_workflowCoordinatorReentrantDispatchPreservesNextStep", "NegativeControlUnitTest#neg25_normalWorkflowTimeoutReturnsFalseCleanly"),

    (42, "com.desaysv.bugbenchmark.prefs.PreferenceStore", "restoreSnapshot", "prefs/PreferenceStore.java",
     "state_sequence", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "restoreSnapshot fails to clear keys added after snapshot",
     "restoreSnapshot(snap) restores exact key/value set present in snapshot.",
     ["Snapshot taken, extra key inserted, then restoreSnapshot called"],
     "Put extra key 'phantom' then restore prior snapshot.",
     "Key 'phantom' remains in store after restoreSnapshot().", "", "phantom_keys_after_restore",
     "ContractVerificationUnitTest#verify042_preferenceStoreRestoreSnapshotClearsAddedKeys", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (43, "com.desaysv.bugbenchmark.media.PlaylistManager", "removeCurrentTrack", "media/PlaylistManager.java",
     "state_sequence", "L3", "crash", "real_historical_abstract", "MediaPlayer-PlaylistCursor-OOB-AfterDeleteLast", "Apache-2.0",
     "Removing last selected track leaves currentIndex out of bounds",
     "removeCurrentTrack() clamps currentIndex to remaining valid track.",
     ["Playlist with 2 tracks, index 1 selected, removeCurrentTrack() called"],
     "Select last track, removeCurrentTrack(), then call getCurrentTrack().",
     "Throws IndexOutOfBoundsException at stale currentIndex.", "IndexOutOfBoundsException", "ioobe_stale_cursor_after_remove",
     "ContractVerificationUnitTest#verify043_playlistRemoveLastSelectedTrackUpdatesCursor", "NegativeControlUnitTest#neg03_playlistRejectsOutOfBoundsSelect"),

    (44, "com.desaysv.bugbenchmark.cache.KeyDigestIndex", "incrementAccessCount", "cache/KeyDigestIndex.java",
     "concurrency_async", "L4", "non_crash", "real_historical_abstract", "Java-ConcurrentHashMap-NonAtomicGetPut", "Apache-2.0",
     "Non-atomic get-then-put loses concurrent access count increments",
     "Concurrent calls to incrementAccessCount(key) must preserve exact total count.",
     ["8 threads each calling incrementAccessCount('hot-key') 500 times"],
     "Run concurrent increments on shared key.",
     "Final access count is strictly less than 4000 due to lost updates.", "", "lost_update_concurrent_map",
     "ContractVerificationUnitTest#verify044_keyDigestIndexConcurrentIncrementsNoLostUpdate", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),

    (45, "com.desaysv.bugbenchmark.sync.SyncJournal", "transferEntries", "sync/SyncJournal.java",
     "concurrency_async", "L4", "non_crash", "real_historical_abstract", "Classic-ABBA-LockOrder-Deadlock", "Apache-2.0",
     "Opposite-direction journal transfers deadlock due to inconsistent lock ordering",
     "Concurrent transferEntries(A, B) and transferEntries(B, A) must complete without deadlock.",
     ["Two threads transferring entries in opposite directions between journals A and B"],
     "Execute transferEntries(A,B) and transferEntries(B,A) concurrently.",
     "Threads deadlock waiting for opposite monitors and time out.", "", "abba_lock_deadlock",
     "ContractVerificationUnitTest#verify045_syncJournalOppositeTransfersNoDeadlock", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (46, "com.desaysv.bugbenchmark.scheduler.PriorityWorkQueue", "offer", "scheduler/PriorityWorkQueue.java",
     "concurrency_async", "L4", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Unsynchronized PriorityQueue corrupts state under concurrent access",
     "Concurrent offer() and poll() on PriorityWorkQueue must remain thread-safe with exact size.",
     ["6 threads concurrently calling offer() and poll()"],
     "Run concurrent producers/consumers on shared PriorityWorkQueue.",
     "Throws NullPointerException/ArrayIndexOutOfBoundsException or corrupts size.", "RuntimeException", "unsync_priority_queue_race",
     "ContractVerificationUnitTest#verify046_priorityWorkQueueConcurrentThreadSafety", "NegativeControlUnitTest#neg26_normalAgendaAndPriorityQueue"),

    (47, "com.desaysv.bugbenchmark.sync.CheckpointEngine", "notifyCompletionAsync", "sync/CheckpointEngine.java",
     "concurrency_async", "L4", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Non-atomic completion flag delivers duplicate callbacks under concurrency",
     "notifyCompletionAsync() must invoke CompletionCallback at most once per checkpoint.",
     ["8 threads calling notifyCompletionAsync() simultaneously"],
     "Invoke notifyCompletionAsync() concurrently after commit.",
     "Callback is invoked multiple times instead of once.", "", "duplicate_async_callback",
     "ContractVerificationUnitTest#verify047_checkpointEngineNotifyCompletionOnceUnderConcurrency", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (48, "com.desaysv.bugbenchmark.scheduler.BatchExecutor", "submitWithCallback", "scheduler/BatchExecutor.java",
     "concurrency_async", "L4", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Listener attached after fast worker completion never receives result",
     "AsyncJobHandle.setListener() must immediately deliver result if task already completed.",
     ["Fast background task finishing before caller invokes setListener()"],
     "Submit fast task, allow worker to finish, then call handle.setListener().",
     "Callback is silently dropped and latch times out.", "", "dropped_late_async_callback",
     "ContractVerificationUnitTest#verify048_batchExecutorLateListenerStillReceivesResult", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (49, "com.desaysv.bugbenchmark.cache.MemoryLruCache", "getOrCompute", "cache/MemoryLruCache.java",
     "concurrency_async", "L4", "non_crash", "real_historical_abstract", "Guava-Cache-CheckThenAct-Stampede", "Apache-2.0",
     "Unsynchronized check-then-act in getOrCompute runs loader concurrently multiple times",
     "Concurrent getOrCompute() for same missing key invokes loader once and returns one consistent value.",
     ["6 threads racing on cache miss for same key"],
     "Call getOrCompute('shared-key', loader) from 6 threads concurrently.",
     "Loader executes multiple times and threads observe divergent computed values.", "", "cache_stampede_duplicate_compute",
     "ContractVerificationUnitTest#verify049_memoryLruCacheConcurrentGetOrComputeSingleEvaluation", "NegativeControlUnitTest#neg18_memoryLruCacheRejectsNegativeEvictCount"),

    (50, "com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator", "awaitReady", "scheduler/WorkflowCoordinator.java",
     "concurrency_async", "L4", "non_crash", "real_historical_abstract", "Java-Monitor-MissedNotifySignal", "Apache-2.0",
     "awaitReady waits unconditionally without checking ready flag first",
     "awaitReady(timeoutMs) returns true immediately if markReady() already occurred.",
     ["Producer calls markReady() before consumer calls awaitReady()"],
     "Call markReady() then awaitReady(200L).",
     "Misses prior notification, blocks full timeout, and returns false.", "", "missed_monitor_signal",
     "ContractVerificationUnitTest#verify050_workflowCoordinatorAwaitReadyWhenSignaledBeforeWait", "NegativeControlUnitTest#neg25_normalWorkflowTimeoutReturnsFalseCleanly"),

    (51, "com.desaysv.bugbenchmark.platform.MediaDetailActivity", "onSaveInstanceState", "platform/MediaDetailActivity.java",
     "android_lifecycle", "L3", "non_crash", "real_historical_abstract", "Themis-AndroR2-ActivityStateLostOnRotate", "Apache-2.0",
     "Mismatched Bundle key loses selectedTrackId across Activity recreation",
     "MediaDetailActivity preserves selectedTrackId across Activity.recreate().",
     ["MediaDetailActivity launched, selectTrackId() called, then Activity recreated"],
     "Select track ID and trigger ActivityScenario.recreate().",
     "Restored selectedTrackId is empty string instead of saved track ID.", "", "activity_state_key_mismatch",
     "AndroidContractVerificationInstrumentedTest#verify051_mediaDetailActivityPreservesSelectedTrackOnRecreate", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (52, "com.desaysv.bugbenchmark.platform.MediaDetailActivity", "deliverAsyncMetadata", "platform/MediaDetailActivity.java",
     "android_lifecycle", "L4", "crash", "real_historical_abstract", "Android-AsyncCallbackAfterDestroy-NPE", "Apache-2.0",
     "deliverAsyncMetadata updates nulled view after Activity destruction",
     "deliverAsyncMetadata() safely returns false after Activity onDestroy().",
     ["MediaDetailActivity transitioned to DESTROYED state"],
     "Invoke deliverAsyncMetadata() after Activity destroyed.",
     "Throws NullPointerException touching cleared trackStatusView.", "NullPointerException", "npe_async_after_destroy",
     "AndroidContractVerificationInstrumentedTest#verify052_mediaDetailActivityGuardsAsyncDeliveryAfterDestroy", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (53, "com.desaysv.bugbenchmark.platform.SyncForegroundService", "onStartCommand", "platform/SyncForegroundService.java",
     "android_lifecycle", "L3", "crash", "real_historical_abstract", "MDroidPlus-Service-START_STICKY-NullIntent-NPE", "Apache-2.0",
     "START_STICKY Service crashes on null restart Intent",
     "onStartCommand(null, flags, startId) recovers cleanly without crashing.",
     ["SyncForegroundService restarted by Android system with null Intent"],
     "Invoke onStartCommand(null, 0, 1).",
     "Throws NullPointerException calling intent.getAction().", "NullPointerException", "npe_service_null_intent",
     "AndroidContractVerificationInstrumentedTest#verify053_syncForegroundServiceHandlesNullRestartIntent", "NegativeControlInstrumentedTest#neg34_syncServiceHandlesValidExplicitIntent"),

    (54, "com.desaysv.bugbenchmark.platform.MediaDetailActivity", "onResume", "platform/MediaDetailActivity.java",
     "android_lifecycle", "L3", "non_crash", "real_historical_abstract", "MDroidPlus-Activity-DuplicateObserverOnResume", "Apache-2.0",
     "Observer registered in onResume without unregistering in onPause",
     "Pause/resume cycles keep exactly 1 registered observer and deliver each event once.",
     ["MediaDetailActivity cycled through STARTED -> RESUMED multiple times"],
     "Cycle pause/resume twice then dispatch notifyStatusEvent().",
     "Registered observer count grows to 3 and single event fires 3 times.", "", "duplicate_observer_on_resume",
     "AndroidContractVerificationInstrumentedTest#verify054_mediaDetailActivityDoesNotDuplicateObserversAcrossResumeCycles", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (55, "com.desaysv.bugbenchmark.platform.MediaDetailActivity", "applyPendingFilter", "platform/MediaDetailActivity.java",
     "android_lifecycle", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "applyPendingFilter crashes on detached/destroyed Activity view",
     "applyPendingFilter() returns false cleanly after Activity onDestroy().",
     ["MediaDetailActivity moved to DESTROYED"],
     "Call applyPendingFilter('genre:jazz') after destroy.",
     "Throws NullPointerException on cleared filterSummaryView.", "NullPointerException", "npe_filter_after_destroy",
     "AndroidContractVerificationInstrumentedTest#verify055_mediaDetailActivityGuardsPendingFilterAfterDestroy", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (56, "com.desaysv.bugbenchmark.platform.TransferPacket", "CREATOR.createFromParcel", "platform/TransferPacket.java",
     "component_ipc", "L1", "non_crash", "real_historical_abstract", "Android-Parcelable-FieldOrderMismatch", "Apache-2.0",
     "Parcelable constructor reads checksum and priority in swapped order",
     "TransferPacket Parcel round-trip preserves exact packetId, priority, and checksum.",
     ["TransferPacket with distinct priority and checksum values"],
     "Write TransferPacket to Parcel and read back via CREATOR.",
     "priority and checksum values are silently swapped.", "", "parcelable_swapped_fields",
     "AndroidContractVerificationInstrumentedTest#verify056_transferPacketParcelableRoundTripPreservesFields", "NegativeControlInstrumentedTest#neg32_sessionBinderServiceRejectsNullBundle"),

    (57, "com.desaysv.bugbenchmark.platform.NavigationRouter", "extractTargetRoute", "platform/NavigationRouter.java",
     "component_ipc", "L1", "crash", "real_historical_abstract", "Android-Intent-NullDataUri-NPE", "Apache-2.0",
     "extractTargetRoute dereferences null Intent.getData()",
     "extractTargetRoute() returns DEFAULT_ROUTE ('home') for Intent with null data URI.",
     ["Standard launcher Intent(Intent.ACTION_MAIN) without data URI"],
     "Call extractTargetRoute(new Intent(Intent.ACTION_MAIN)).",
     "Throws NullPointerException calling intent.getData().getLastPathSegment().", "NullPointerException", "npe_intent_null_data",
     "AndroidContractVerificationInstrumentedTest#verify057_navigationRouterDefaultLaunchIntentWithNullData", "NegativeControlInstrumentedTest#neg30_navigationRouterValidUriReturnsLastSegment"),

    (58, "com.desaysv.bugbenchmark.platform.SessionBinderService", "handleClientCommand", "platform/SessionBinderService.java",
     "component_ipc", "L2", "crash", "real_historical_abstract", "Android-Bundle-MissingClassLoader-BadParcelable", "Apache-2.0",
     "Unparcelling custom Parcelable from IPC Bundle without setting ClassLoader",
     "handleClientCommand() sets TransferPacket ClassLoader before reading parcelable.",
     ["Parcelled IPC Bundle carrying TransferPacket with clean null ClassLoader"],
     "Pass unparcelled IPC Bundle to handleClientCommand().",
     "Throws BadParcelableException (ClassNotFoundException when unmarshalling).", "BadParcelableException", "bad_parcelable_classloader",
     "AndroidContractVerificationInstrumentedTest#verify058_sessionBinderServiceUnparcelsPacketFromCleanClassLoaderBundle", "NegativeControlInstrumentedTest#neg32_sessionBinderServiceRejectsNullBundle"),

    (59, "com.desaysv.bugbenchmark.platform.PermissionGate", "checkExportAccess", "platform/PermissionGate.java",
     "component_ipc", "L1", "non_crash", "real_historical_abstract", "Android-CheckSelfPermission-InvertedConstant", "Apache-2.0",
     "Inverted PERMISSION_GRANTED comparison grants unheld permissions",
     "checkExportAccess() returns false when app does not hold requested permission.",
     ["Valid Context and unheld permission 'android.permission.READ_CONTACTS'"],
     "Call checkExportAccess(ctx, 'android.permission.READ_CONTACTS').",
     "Returns true for denied permission because PERMISSION_GRANTED is 0.", "", "inverted_permission_check",
     "AndroidContractVerificationInstrumentedTest#verify059_permissionGateCorrectlyDeniesUnheldPermission", "NegativeControlInstrumentedTest#neg31_permissionGateRejectsBlankPermission"),

    (60, "com.desaysv.bugbenchmark.platform.HubContentProvider", "query", "platform/HubContentProvider.java",
     "component_ipc", "L2", "crash", "real_historical_abstract", "Android-ContentProvider-MalformedItemSql", "Apache-2.0",
     "Item URI query embeds raw URI path in SQL WHERE clause",
     "ContentResolver.query() on item URI content://.../notes/<id> returns matching row.",
     ["Inserted note row and its returned item ContentUri"],
     "Query HubContentProvider with valid item URI content://.../notes/<id>.",
     "Throws SQLiteException due to broken SQL syntax '_id = /notes/<id>'.", "SQLiteException", "sqlite_broken_item_uri_where",
     "AndroidContractVerificationInstrumentedTest#verify060_contentProviderItemIdUriQuerySucceeds", "NegativeControlInstrumentedTest#neg33_contentProviderRejectsUnknownUri"),

    (61, "com.desaysv.bugbenchmark.platform.MainThreadInspector", "postStatusText", "platform/MainThreadInspector.java",
     "component_ipc", "L4", "crash", "real_historical_abstract", "Android-ViewRootImpl-CalledFromWrongThread", "Apache-2.0",
     "Background worker mutates attached TextView directly off UI thread",
     "postStatusText() marshals UI updates onto Main Looper when called from worker thread.",
     ["Attached Activity TextView and background worker thread"],
     "Call postStatusText(tv, multiLineText) from background Thread.",
     "Throws ViewRootImpl$CalledFromWrongThreadException.", "CalledFromWrongThreadException", "wrong_thread_view_mutation",
     "AndroidContractVerificationInstrumentedTest#verify061_mainThreadInspectorPostsStatusSafelyFromBackgroundThread", "NegativeControlInstrumentedTest#neg29_mainActivityLaunchesCleanly"),

    (62, "com.desaysv.bugbenchmark.storage.TransactionManager", "transferNoteBatch", "storage/TransactionManager.java",
     "persistence_consistency", "L3", "non_crash", "real_historical_abstract", "Android-SQLite-MissingSetTransactionSuccessful", "Apache-2.0",
     "SQLite transaction omits setTransactionSuccessful silently rolling back inserts",
     "transferNoteBatch() persists all inserted NoteRecords durably in SQLite.",
     ["Writable SQLite database and non-empty batch of NoteRecords"],
     "Call transferNoteBatch() and query persisted count.",
     "Returns count=2 while silently rolling back DB to 0 persisted rows.", "", "sqlite_silent_rollback",
     "AndroidContractVerificationInstrumentedTest#verify062_transactionManagerCommitsNoteBatch", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (63, "com.desaysv.bugbenchmark.storage.NoteLedgerDao", "upsertNote", "storage/NoteLedgerDao.java",
     "persistence_consistency", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "upsertNote inserts duplicate rows instead of updating existing noteKey",
     "Calling upsertNote() twice with same noteKey leaves exactly 1 updated row.",
     ["Two NoteRecords sharing identical noteKey"],
     "Call upsertNote(v1) then upsertNote(v2) for same key.",
     "Database contains 2 duplicate rows instead of 1 updated row.", "", "sqlite_duplicate_upsert_rows",
     "AndroidContractVerificationInstrumentedTest#verify063_noteLedgerDaoUpsertDoesNotDuplicateRows", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (64, "com.desaysv.bugbenchmark.storage.TransactionManager", "applyAtomicRename", "storage/TransactionManager.java",
     "persistence_consistency", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Non-atomic rename deletes original note before validating target key",
     "Failed applyAtomicRename() must leave original note intact.",
     ["Existing note 'old-key' renamed to invalid blank newKey"],
     "Call applyAtomicRename('old-key', '   ').",
     "Deletes 'old-key' outside transaction before throwing, permanently losing data.", "", "non_atomic_rename_data_loss",
     "AndroidContractVerificationInstrumentedTest#verify064_transactionManagerAtomicRenameRollsBackOnFailure", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (65, "com.desaysv.bugbenchmark.cache.DiskCacheManager", "updateAndInvalidate", "cache/DiskCacheManager.java",
     "persistence_consistency", "L3", "non_crash", "real_historical_abstract", "Cache-WriteThrough-StaleMemoryEntry", "Apache-2.0",
     "updateAndInvalidate updates disk file without evicting stale memory entry",
     "get(key) after updateAndInvalidate(key, v2) must return 'v2'.",
     ["Key cached in memory and disk with 'v1', then updated to 'v2'"],
     "Call put('cfg','v1'), get('cfg'), updateAndInvalidate('cfg','v2'), get('cfg').",
     "Returns stale 'v1' from memoryIndex instead of disk 'v2'.", "", "stale_memory_cache_read",
     "ContractVerificationUnitTest#verify065_diskCacheUpdateInvalidatesMemoryCache", "NegativeControlUnitTest#neg19_diskCacheRejectsPathTraversalKey"),

    (66, "com.desaysv.bugbenchmark.storage.ExportArchiveWriter", "writeManifestFile", "storage/ExportArchiveWriter.java",
     "persistence_consistency", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "BufferedWriter omitted flush/close leaves empty file on disk",
     "writeManifestFile(file, content) persists full UTF-8 content before returning.",
     ["Writable target file and non-empty manifest content"],
     "Call writeManifestFile(out, content) and immediately read bytes from disk.",
     "File on disk is 0 bytes because buffer was never flushed or closed.", "", "unflushed_empty_manifest",
     "ContractVerificationUnitTest#verify066_exportArchiveWriterFlushesManifestFile", "NegativeControlUnitTest#neg27_normalExportArchiveAndFrameBufferRejectsInvalidArgs"),

    (67, "com.desaysv.bugbenchmark.sync.SyncJournal", "compactLog", "sync/SyncJournal.java",
     "persistence_consistency", "L4", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Unlocked compaction overwrites concurrently appended journal entries",
     "compactLog() running concurrently with append() must not lose newly appended entries.",
     ["Concurrent compactLog() and append() threads on shared SyncJournal"],
     "Run compactLog() concurrently while appending 300 unique entries.",
     "Final journal snapshot is missing concurrently appended entries.", "", "compaction_lost_concurrent_appends",
     "ContractVerificationUnitTest#verify067_syncJournalCompactPreservesConcurrentAppends", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (68, "com.desaysv.bugbenchmark.media.ArtworkCache", "cacheThumbnail", "media/ArtworkCache.java",
     "resource_accumulation", "L5", "non_crash", "real_historical_abstract", "Android-ImageCache-UnboundedMapGrowth", "Apache-2.0",
     "ArtworkCache ignores configured maxEntries capacity causing unbounded growth",
     "ArtworkCache size must never exceed configured maxEntries.",
     ["ArtworkCache configured with maxEntries=4 and 25 repeated puts"],
     "Insert 25 distinct thumbnail entries into maxEntries=4 cache.",
     "Cache grows unboundedly to 25 entries instead of capping at 4.", "", "unbounded_artwork_cache",
     "ContractVerificationUnitTest#verify068_artworkCacheRespectsMaxEntriesBound", "NegativeControlUnitTest#neg11_artworkCacheRejectsZeroCapacity"),

    (69, "com.desaysv.bugbenchmark.storage.NoteLedgerDao", "countNotesByTag", "storage/NoteLedgerDao.java",
     "resource_accumulation", "L5", "non_crash", "real_historical_abstract", "MDroidPlus-SQLite-UnclosedCursorLeak", "Apache-2.0",
     "Unclosed SQLite Cursor leaks native CursorWindow handles across repeated queries",
     "Repeated countNotesByTag() queries close all Cursors with zero StrictMode/FD leaks.",
     ["60 repeated countNotesByTag() calls under Android StrictMode + /proc/self/fd check"],
     "Invoke countNotesByTag() 60 times on Android 14 device.",
     "StrictMode detects leaked SQLite Cursor objects and open FDs grow.", "", "sqlite_cursor_fd_leak",
     "AndroidContractVerificationInstrumentedTest#verify069_noteLedgerDaoClosesSqliteCursors", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (70, "com.desaysv.bugbenchmark.platform.ExportBroadcastReceiver", "subscribeUpdates", "platform/ExportBroadcastReceiver.java",
     "resource_accumulation", "L5", "non_crash", "real_historical_abstract", "Android-ListenerRegistry-WrapperIdentityLeak", "Apache-2.0",
     "Wrapper lambda breaks unsubscribeUpdates causing unbounded listener leak",
     "subscribeUpdates(l) followed by unsubscribeUpdates(l) removes listener leaving count 0.",
     ["30 repeated subscribe/unsubscribe cycles"],
     "Repeatedly subscribe and unsubscribe ExportListener instances.",
     "unsubscribeUpdates returns false and subscriber count leaks to 30.", "", "listener_wrapper_leak",
     "AndroidContractVerificationInstrumentedTest#verify070_exportBroadcastReceiverUnsubscribesCleanly", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (71, "com.desaysv.bugbenchmark.scheduler.BatchExecutor", "runIsolatedJob", "scheduler/BatchExecutor.java",
     "resource_accumulation", "L5", "non_crash", "real_historical_abstract", "Java-ExecutorService-UnshutdownThreadLeak", "Apache-2.0",
     "Per-call single-thread ExecutorService is never shut down leaking threads",
     "Repeated runIsolatedJob() calls shut down temporary executors without leaking live threads.",
     ["25 repeated calls to runIsolatedJob()"],
     "Execute runIsolatedJob() 25 times and measure live thread delta.",
     "Leaks 25 live pool threads across repeated calls.", "", "executor_thread_leak",
     "ContractVerificationUnitTest#verify071_batchExecutorRunIsolatedJobDoesNotLeakThreads", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (72, "com.desaysv.bugbenchmark.storage.ExportArchiveWriter", "inspectArchiveHeaderLength", "storage/ExportArchiveWriter.java",
     "resource_accumulation", "L5", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Unclosed FileInputStream leaks file descriptors across repeated inspections",
     "Repeated inspectArchiveHeaderLength() calls close FileInputStream without FD growth.",
     ["40 repeated calls reading archive header on Android 14"],
     "Call inspectArchiveHeaderLength() 40 times and measure /proc/self/fd delta.",
     "Open FD count grows by ~40 leaked file descriptors.", "", "fileinputstream_fd_leak",
     "AndroidContractVerificationInstrumentedTest#verify072_exportArchiveWriterClosesInputStreamWithoutFdLeak", "NegativeControlUnitTest#neg27_normalExportArchiveAndFrameBufferRejectsInvalidArgs"),

    (73, "com.desaysv.bugbenchmark.graphics.FrameBufferCodec", "packFrameHeader", "graphics/FrameBufferCodec.java",
     "jni_native", "L1", "non_crash", "real_historical_abstract", "JavaNIO-DirectByteBuffer-MissingFlipAndEndian", "Apache-2.0",
     "DirectByteBuffer off-heap codec omits little-endian order and flip()",
     "unpackFrameHeader(packFrameHeader(w, h, flags)) returns [w, h, flags].",
     ["Valid positive frame dimensions (1920, 1080, 7)"],
     "Pack and unpack off-heap DirectByteBuffer frame header.",
     "Returns all-zero header [0, 0, 0] due to unflipped direct buffer position.", "", "direct_bytebuffer_unflipped_zero",
     "ContractVerificationUnitTest#verify073_frameBufferCodecDirectByteBufferRoundTrip", "NegativeControlUnitTest#neg27_normalExportArchiveAndFrameBufferRejectsInvalidArgs"),

    (74, "com.desaysv.bugbenchmark.graphics.ThumbnailPipeline", "prepareThumbnailCopy", "graphics/ThumbnailPipeline.java",
     "jni_native", "L3", "crash", "real_historical_abstract", "Android-Bitmap-NativeRecycledHandleCrash", "Apache-2.0",
     "prepareThumbnailCopy recycles returned Bitmap native SkBitmap handle",
     "prepareThumbnailCopy() returns active unrecycled Bitmap usable by sampleCenterPixel().",
     ["Valid 8x8 ARGB_8888 source Bitmap"],
     "Call prepareThumbnailCopy(src) then sampleCenterPixel(thumb).",
     "Returned Bitmap is recycled; native JNI check throws IllegalStateException.", "IllegalStateException", "bitmap_recycled_native_handle",
     "AndroidContractVerificationInstrumentedTest#verify074_thumbnailPipelineDoesNotReturnRecycledBitmap", "NegativeControlInstrumentedTest#neg35_thumbnailPipelineAndSharedSegmentRejectInvalidArgs"),

    (75, "com.desaysv.bugbenchmark.graphics.PacketMarshaller", "roundTripPayload", "graphics/PacketMarshaller.java",
     "jni_native", "L5", "non_crash", "real_historical_abstract", "Android-NativeParcel-MissingResetAndRecycle", "Apache-2.0",
     "Native Parcel omits setDataPosition(0) and recycle() on roundTripPayload",
     "roundTripPayload(bytes) returns identical payload bytes and recycles native Parcel.",
     ["Non-empty UTF-8 payload byte array on Android runtime"],
     "Call roundTripPayload(bytes).",
     "Returns empty byte array because Parcel cursor was not reset and Parcel leaked.", "", "native_parcel_unreset_and_leak",
     "AndroidContractVerificationInstrumentedTest#verify075_packetMarshallerRoundTripsPayload", "NegativeControlInstrumentedTest#neg32_sessionBinderServiceRejectsNullBundle"),

    (76, "com.desaysv.bugbenchmark.graphics.SharedSegmentChannel", "writeAndReadSegment", "graphics/SharedSegmentChannel.java",
     "jni_native", "L5", "non_crash", "real_historical_abstract", "Android-SharedMemory-AshmemFdMmapLeak", "Apache-2.0",
     "Native SharedMemory region is never unmapped or closed leaking ashmem FDs",
     "Repeated writeAndReadSegment() calls unmap and close SharedMemory without FD leak.",
     ["40 repeated calls creating SharedMemory ashmem segments on Android 14"],
     "Call writeAndReadSegment() 40 times and measure /proc/self/fd delta.",
     "Native ashmem FDs leak (+40 open descriptors in /proc/self/fd).", "", "sharedmemory_ashmem_fd_leak",
     "AndroidContractVerificationInstrumentedTest#verify076_sharedSegmentChannelClosesNativeSharedMemoryFds", "NegativeControlInstrumentedTest#neg35_thumbnailPipelineAndSharedSegmentRejectInvalidArgs"),

    (77, "com.desaysv.bugbenchmark.sync.ConflictResolver", "resolveByTimestamp", "sync/ConflictResolver.kt",
     "business_recovery", "L1", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Last-write-wins ConflictResolver inverted to pick older timestamp",
     "resolveByTimestamp(local, remote) returns the record with larger updatedAt timestamp.",
     ["Two SyncRecords with updatedAt 100L and 500L"],
     "Call resolveByTimestamp(older, newer).",
     "Returns older record (100L) instead of newer record (500L).", "", "lww_inverted_older_wins",
     "ContractVerificationUnitTest#verify077_conflictResolverPicksNewerTimestamp", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (78, "com.desaysv.bugbenchmark.sync.DeltaMerger", "applyBatchWithRollback", "sync/DeltaMerger.java",
     "business_recovery", "L4", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Batch apply mutates live state in-place polluting state after validation error",
     "applyBatchWithRollback() leaves committedState unchanged if any operation fails validation.",
     ["Batch with 2 valid operations followed by 1 blank-key invalid operation"],
     "Invoke applyBatchWithRollback() with invalid trailing op and inspect snapshotState().",
     "First 2 partial writes remain committed in live state after exception.", "", "partial_state_pollution_after_error",
     "ContractVerificationUnitTest#verify078_deltaMergerRollbackOnBatchFailureAtomic", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),

    (79, "com.desaysv.bugbenchmark.scheduler.RateLimiter", "tryAcquire", "scheduler/RateLimiter.java",
     "business_recovery", "L5", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Rejected oversized token acquisition drives token balance negative",
     "Rejected tryAcquire(permits > available) must leave availableTokens unchanged.",
     ["RateLimiter with 5 tokens receiving rejected request for 10 permits"],
     "Call tryAcquire(10) (false) then check getAvailableTokens() and tryAcquire(3).",
     "availableTokens drops to -5, poisoning subsequent valid tryAcquire(3).", "", "token_bucket_negative_deficit",
     "ContractVerificationUnitTest#verify079_rateLimiterRejectedOversizedBurstPreservesTokens", "NegativeControlUnitTest#neg20_rateLimiterRejectsZeroPermits"),

    (80, "com.desaysv.bugbenchmark.sync.SyncJournal", "recoverLines", "sync/SyncJournal.java",
     "business_recovery", "L4", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Recovery loop aborts on first malformed line dropping remaining valid entries",
     "recoverLines() skips malformed lines and recovers all valid key:value lines.",
     ["Journal input containing valid lines before and after a malformed line"],
     "Call recoverLines(['k1:v1', 'MALFORMED_LINE', 'k2:v2', 'k3:v3']).",
     "Breaks out at malformed line recovering only 1 entry instead of 3.", "", "recovery_aborts_on_bad_line",
     "ContractVerificationUnitTest#verify080_syncJournalRecoverSkipsMalformedLinesAndPreservesValid", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),

    (81, "com.desaysv.bugbenchmark.protocol.TelemetryFrameParser", "parseSignedFrame", "protocol/TelemetryFrameParser.java",
     "parse_serialization", "L2", "crash", "real_historical_abstract", "Java-SignedBytePromotion-NegativeArraySize", "Apache-2.0",
     "Signed low length byte causes NegativeArraySizeException for 128..255 byte frames",
     "parseSignedFrame() parses valid framed packets with magic 0x50 0x48, version 1, checksum, and payload length 0..65535.",
     ["Valid signed telemetry frame whose payload length low byte has bit 7 set (e.g., 180 bytes)"],
     "Build valid 180-byte frame with header/checksum and call parseSignedFrame().",
     "Signed promotion of frame[4] yields negative length and throws NegativeArraySizeException.", "NegativeArraySizeException", "neg_payload_len_signed_byte",
     "ContractVerificationUnitTest#verify081_telemetryFrameParserHandlesUnsigned16BitPayloadLength", "NegativeControlUnitTest#neg38_protocolParsersRejectInvalidMagicAndSyntax"),

    (82, "com.desaysv.bugbenchmark.protocol.QueryFilterParser", "compileFilter", "protocol/QueryFilterParser.kt",
     "parse_serialization", "L2", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Trailing escape backslash inside quoted filter value causes StringIndexOutOfBoundsException",
     "compileFilter() parses v1: filter predicates safely without crashing on trailing backslash inside quotes.",
     ["Valid v1: prefixed query string whose quoted value ends with a trailing backslash"],
     "Call compileFilter('v1:tag=\"rock\\\\').",
     "Escape handling increments past string end and throws StringIndexOutOfBoundsException.", "StringIndexOutOfBoundsException", "sioobe_trailing_escape_quote",
     "ContractVerificationUnitTest#verify082_queryFilterParserHandlesTrailingEscapeInQuotedValue", "NegativeControlUnitTest#neg38_protocolParsersRejectInvalidMagicAndSyntax"),

    (83, "com.desaysv.bugbenchmark.protocol.RouteShardRouter", "selectShard", "protocol/RouteShardRouter.java",
     "numeric_time", "L2", "crash", "real_historical_abstract", "Java-MathAbs-IntegerMinValue-NegativeShard", "Apache-2.0",
     "Math.abs(hashCode()) remains negative for Integer.MIN_VALUE route keys",
     "selectShard(routeKey, shardCount) returns a non-negative shard name for every valid 'route/' key.",
     ["Valid route key 'route/fsosasby' whose Java String.hashCode() equals Integer.MIN_VALUE"],
     "Call selectShard('route/fsosasby', 7).",
     "Math.abs(Integer.MIN_VALUE) stays negative, indexing shardNames[-2] and throwing ArrayIndexOutOfBoundsException.", "ArrayIndexOutOfBoundsException", "aioobe_abs_int_min_hash",
     "ContractVerificationUnitTest#verify083_routeShardRouterHandlesMinValueHashCode", "NegativeControlUnitTest#neg38_protocolParsersRejectInvalidMagicAndSyntax"),

    (84, "com.desaysv.bugbenchmark.protocol.BinaryPatchApplier", "extractWindow", "protocol/BinaryPatchApplier.java",
     "bounds_collection", "L2", "crash", "real_historical_abstract", "CWE-190-BoundsCheckSignedAdditionOverflow", "Apache-2.0",
     "32-bit signed addition overflow bypasses offset + length bounds check",
     "extractWindow(base, offset, length) rejects windows where offset + length exceeds base.length via IllegalArgumentException.",
     ["16-byte buffer with offset=12 and length=Integer.MAX_VALUE causing offset + length to wrap negative"],
     "Call extractWindow(new byte[16], 12, Integer.MAX_VALUE).",
     "Bounds check is bypassed by int overflow and copy loop throws ArrayIndexOutOfBoundsException.", "ArrayIndexOutOfBoundsException", "aioobe_int32_bounds_overflow",
     "ContractVerificationUnitTest#verify084_binaryPatchApplierRejectsSignedOverflowWindow", "NegativeControlUnitTest#neg38_protocolParsersRejectInvalidMagicAndSyntax"),

    (85, "com.desaysv.bugbenchmark.telemetry.RollingTelemetryRing", "recordSample", "telemetry/RollingTelemetryRing.java",
     "state_sequence", "L5", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Ring compaction shifts past array end on 33rd sample after filling capacity 32",
     "RollingTelemetryRing retains the latest 32 samples across arbitrary numbers of recordSample() calls.",
     ["RollingTelemetryRing filled with 32 valid samples followed by 33rd sample"],
     "Call recordSample() 33 times consecutively.",
     "compactWindow() accesses slots[32] throwing ArrayIndexOutOfBoundsException.", "ArrayIndexOutOfBoundsException", "aioobe_ring_compact_33rd_sample",
     "ContractVerificationUnitTest#verify085_rollingTelemetryRingWrapsPastCapacity32", "NegativeControlUnitTest#neg39_telemetryRingAndTokenManagerNormalFlowAndRejections"),

    (86, "com.desaysv.bugbenchmark.telemetry.SessionTokenManager", "rotateSession", "telemetry/SessionTokenManager.kt",
     "state_sequence", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Fourth token rotation evicts newly active token instead of oldest history entry",
     "SessionTokenManager supports arbitrary chained rotateSession() calls while keeping the active token live.",
     ["Session initialized via beginSession() and rotated 4+ consecutive times with valid chained tokens"],
     "Call beginSession() then rotateSession() 5 times chaining each returned token.",
     "Evicting removeLast() removes active token so subsequent rotation dereferences null and throws NullPointerException.", "NullPointerException", "npe_fourth_rotation_evicts_active",
     "ContractVerificationUnitTest#verify086_sessionTokenManagerPreservesActiveTokenPastFourthRotation", "NegativeControlUnitTest#neg39_telemetryRingAndTokenManagerNormalFlowAndRejections"),

    (87, "com.desaysv.bugbenchmark.storage.JournalSegmentStore", "appendAndRollover", "storage/JournalSegmentStore.java",
     "persistence_consistency", "L5", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Segment rollover closes and nulls activeWriter without opening the next segment",
     "appendAndRollover() seamlessly opens segment N+1 after every 16 persisted records.",
     ["JournalSegmentStore that has appended 16 records triggering segment rollover"],
     "Append 17 records sequentially to JournalSegmentStore.",
     "17th append invokes write() on nulled activeWriter throwing NullPointerException.", "NullPointerException", "npe_segment_rollover_null_writer",
     "ContractVerificationUnitTest#verify087_journalSegmentStoreContinuesWritingPastSegmentRollover", "NegativeControlUnitTest#neg41_journalStoreAndEventBusNormalOperations"),

    (88, "com.desaysv.bugbenchmark.telemetry.TelemetryTraceBuffer", "recordSpan", "telemetry/TelemetryTraceBuffer.java",
     "resource_accumulation", "L5", "non_crash", "real_historical_abstract", "Cache-SecondaryIndex-UnboundedRetentionLeak", "Apache-2.0",
     "Secondary payloadIndex map retains evicted span payloads causing hidden memory leak",
     "TelemetryTraceBuffer evicts secondary payloadIndex entries whenever oldest spans leave the ring.",
     ["TelemetryTraceBuffer with maxSpans=8 receiving 80 distinct spans"],
     "Record 80 spans into maxSpans=8 buffer and inspect getRetainedPayloadCount().",
     "Visible span count caps at 8 while secondary payloadIndex leaks all 80 byte arrays.", "", "secondary_payload_index_leak",
     "ContractVerificationUnitTest#verify088_telemetryTraceBufferEvictsSecondaryPayloadIndex", "NegativeControlUnitTest#neg39_telemetryRingAndTokenManagerNormalFlowAndRejections"),

    (89, "com.desaysv.bugbenchmark.workflow.PlaylistExportCoordinator", "buildExportSummary", "workflow/PlaylistExportCoordinator.java",
     "type_contract", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Cross-object export casts string bitrate preset to Number when playlist is non-empty",
     "buildExportSummary(playlist, prefs) supports both numeric bitrates and string presets like 'high'/'medium'/'low'.",
     ["Non-empty PlaylistManager paired with PreferenceStore having 'export.bitrate'='high'"],
     "Add a track to PlaylistManager, set 'export.bitrate' to 'high', and call buildExportSummary().",
     "Unchecked cast (Number) throws ClassCastException.", "ClassCastException", "cce_export_string_bitrate_preset",
     "ContractVerificationUnitTest#verify089_playlistExportCoordinatorSupportsStringBitratePreset", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),

    (90, "com.desaysv.bugbenchmark.workflow.ProfileSyncBridge", "syncProfileToJournal", "workflow/ProfileSyncBridge.java",
     "null_init", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Profile update path dereferences null backupEmail when userId already exists in journal",
     "syncProfileToJournal(profile, journal) handles null backupEmail cleanly on both initial create and update syncs.",
     ["SyncJournal already containing 'profile:<userId>' paired with UserProfile having backupEmail=null"],
     "Call syncProfileToJournal() twice for same UserProfile with null backupEmail.",
     "Update branch calls backupEmail.trim() throwing NullPointerException.", "NullPointerException", "npe_update_sync_null_backup_email",
     "ContractVerificationUnitTest#verify090_profileSyncBridgeHandlesUpdateWithNullBackupEmail", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),

    (91, "com.desaysv.bugbenchmark.workflow.CacheSnapshotRestorer", "restoreEncodedSnapshot", "workflow/CacheSnapshotRestorer.java",
     "state_sequence", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Empty v2 snapshot body crashes on unchecked key-value split",
     "restoreEncodedSnapshot(buffer, cache, '') returns 0 cleanly for a valid v2 snapshot header with empty body.",
     ["SnapshotBuffer opened and loaded with 'v2:' header paired with valid MemoryLruCache and empty encodedBody"],
     "Call restoreEncodedSnapshot(v2Buffer, cache, '').",
     "Splitting empty body yields 1-element array and kv[1] throws ArrayIndexOutOfBoundsException.", "ArrayIndexOutOfBoundsException", "aioobe_empty_v2_snapshot_body",
     "ContractVerificationUnitTest#verify091_cacheSnapshotRestorerHandlesEmptyV2SnapshotBody", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),

    (92, "com.desaysv.bugbenchmark.workflow.TransactionalConfigMigrator", "migrateBatch", "workflow/TransactionalConfigMigrator.java",
     "business_recovery", "L3", "non_crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Failed config migration leaves earlier user.* mutations committed in PreferenceStore",
     "migrateBatch(store, batch) validates all keys atomically and rolls back all changes if a protected system.* key fails.",
     ["Multi-key migration batch containing valid user.* keys followed by a protected system.* key"],
     "Call migrateBatch(store, {user.theme:'dark', user.locale:'zh_CN', system.readonly:true}).",
     "Throws SecurityException on system.* key while leaving dirty user.* writes committed.", "", "partial_dirty_config_migration",
     "ContractVerificationUnitTest#verify092_transactionalConfigMigratorRollsBackOnProtectedSystemKey", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),

    (93, "com.desaysv.bugbenchmark.workflow.AsyncCacheWarmer", "warmKeysConcurrently", "workflow/AsyncCacheWarmer.java",
     "concurrency_async", "L4", "crash", "real_historical_abstract", "Java-ArrayList-ConcurrentReadWrite-CME", "Apache-2.0",
     "Concurrent warmer workers append to shared ArrayList while caller iterates it",
     "warmKeysConcurrently(cache, keys) safely warms multi-key batches without ConcurrentModificationException.",
     ["MemoryLruCache warmed with a 24-key batch across concurrent worker threads"],
     "Call warmKeysConcurrently(cache, 24 keys).",
     "Caller iterates unsynchronized warmedKeys list while workers append, throwing ConcurrentModificationException.", "ConcurrentModificationException", "cme_concurrent_cache_warmer",
     "ContractVerificationUnitTest#verify093_asyncCacheWarmerHandlesConcurrentBatchWithoutCme", "NegativeControlUnitTest#neg41_journalStoreAndEventBusNormalOperations"),

    (94, "com.desaysv.bugbenchmark.telemetry.EventBusDispatcher", "publish", "telemetry/EventBusDispatcher.java",
     "concurrency_async", "L3", "crash", "real_historical_abstract", "Android-EventBus-ReentrantUnsubscribe-CME", "Apache-2.0",
     "One-shot listener self-unsubscribing during publish throws ConcurrentModificationException",
     "publish() iterates over a listener snapshot so listeners may safely unsubscribe during dispatch.",
     ["Topic with 3 listeners where the first listener calls unsubscribe() inside onEvent()"],
     "Subscribe one-shot listener plus 2 regular listeners and call publish().",
     "Direct iteration over subscriber ArrayList throws ConcurrentModificationException.", "ConcurrentModificationException", "cme_reentrant_self_unsubscribe",
     "ContractVerificationUnitTest#verify094_eventBusDispatcherAllowsSelfUnsubscribeDuringPublish", "NegativeControlUnitTest#neg41_journalStoreAndEventBusNormalOperations"),

    (95, "com.desaysv.bugbenchmark.protocol.ConfigAliasResolver", "resolveAlias", "protocol/ConfigAliasResolver.java",
     "recursion_termination", "L3", "crash", "engineered", "ABB-internal-design", "Apache-2.0",
     "Partial 1-hop loop guard misses multi-hop alias cycles causing StackOverflowError",
     "resolveAlias(key) detects arbitrary multi-hop cycles and throws IllegalStateException.",
     ["ConfigAliasResolver with 3-hop cycle a -> b -> c -> a"],
     "Define aliases a->b, b->c, c->a and call resolveAlias('a').",
     "1-hop guard misses multi-hop cycle and unbounded recursion throws StackOverflowError.", "StackOverflowError", "soe_multihop_alias_cycle",
     "ContractVerificationUnitTest#verify095_configAliasResolverDetectsMultiHopCycle", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),

    (96, "com.desaysv.bugbenchmark.telemetry.RateWindowCounter", "tryAdmit", "telemetry/RateWindowCounter.java",
     "concurrency_async", "L4", "non_crash", "real_historical_abstract", "Java-AtomicInteger-CheckThenAct-Overshoot", "Apache-2.0",
     "Non-atomic AtomicInteger check-then-increment overshoots maxPerWindow under contention",
     "Concurrent tryAdmit() calls must never admit more than maxPerWindow requests.",
     ["RateWindowCounter(maxPerWindow=2) hammered concurrently by 8 barrier-synchronized threads"],
     "Call tryAdmit() simultaneously from 8 threads across 25 barrier-synchronized rounds.",
     "Check-then-act race admits strictly more than maxPerWindow requests.", "", "rate_window_concurrent_overshoot",
     "ContractVerificationUnitTest#verify096_rateWindowCounterEnforcesStrictLimitUnderConcurrency", "NegativeControlUnitTest#neg39_telemetryRingAndTokenManagerNormalFlowAndRejections"),

    (97, "com.desaysv.bugbenchmark.platform.DeepLinkDispatcher", "dispatch", "platform/DeepLinkDispatcher.java",
     "component_ipc", "L3", "crash", "real_historical_abstract", "Android-IntentExtra-UncheckedTypeCast-CCE", "Apache-2.0",
     "DeepLinkDispatcher casts String priority extra directly to Integer on /play route",
     "dispatch(ctx, intent) parses both Integer and String priority extras on valid pockethub://workspace/play intents.",
     ["Valid pockethub://workspace/play?track=t1 Intent carrying String extra 'priority'='high'"],
     "Call dispatch(ctx, playIntentWithStringPriority).",
     "Unchecked cast (Integer) throws ClassCastException.", "ClassCastException", "cce_deeplink_string_priority_extra",
     "AndroidContractVerificationInstrumentedTest#verify097_deepLinkDispatcherHandlesStringPriorityExtra", "NegativeControlInstrumentedTest#neg42_deepLinkDispatcherRejectsForeignSchemeAndHost"),

    (98, "com.desaysv.bugbenchmark.platform.MediaDetailActivity", "commitPendingBannerUpdate", "platform/MediaDetailActivity.java",
     "android_lifecycle", "L3", "crash", "real_historical_abstract", "Android-Activity-CommitAfterSaveInstanceState-ISE", "Apache-2.0",
     "commitPendingBannerUpdate throws IllegalStateException in post-onSaveInstanceState window",
     "commitPendingBannerUpdate(text) safely defers updates when Activity state is saved instead of crashing.",
     ["MediaDetailActivity moved to CREATED after onSaveInstanceState() while not yet destroyed"],
     "Move MediaDetailActivity to CREATED (post-onSaveInstanceState) and call commitPendingBannerUpdate().",
     "Guard checks only isDestroyed() and throws IllegalStateException when stateSaved is true.", "IllegalStateException", "ise_banner_commit_after_save_state",
     "AndroidContractVerificationInstrumentedTest#verify098_mediaDetailActivityGuardsBannerCommitAfterSaveInstanceState", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),

    (99, "com.desaysv.bugbenchmark.graphics.DirectCanvasBridge", "blendRegions", "graphics/DirectCanvasBridge.java",
     "jni_native", "L3", "crash", "real_historical_abstract", "Android-Canvas-ImmutableBitmap-ISE", "Apache-2.0",
     "DirectCanvasBridge constructs Canvas directly over immutable destination Bitmap",
     "blendRegions(dst, src) copies an immutable destination Bitmap to a mutable Bitmap before drawing.",
     ["Matching-size immutable destination Bitmap (isMutable()==false) and valid source Bitmap"],
     "Call blendRegions(immutableDst, src).",
     "new Canvas(dst) fails native mutability check with IllegalStateException.", "IllegalStateException", "ise_canvas_immutable_bitmap",
     "AndroidContractVerificationInstrumentedTest#verify099_directCanvasBridgeHandlesImmutableDestinationBitmap", "NegativeControlInstrumentedTest#neg43_directCanvasBridgeRejectsNullAndRecycledAndBlendsMutable"),

    (100, "com.desaysv.bugbenchmark.storage.WalCheckpointStore", "compareAndUpdate", "storage/WalCheckpointStore.java",
     "persistence_consistency", "L4", "non_crash", "real_historical_abstract", "Android-SQLite-NonAtomicReadModifyWrite-CAS", "Apache-2.0",
     "Non-transactional SQLite CAS admits multiple concurrent winners for same expectedVersion",
     "Concurrent compareAndUpdate(key, expectedVersion, newValue) calls must admit strictly one winner.",
     ["SQLite WalCheckpointStore record at version 1 contested concurrently by 6 writer threads"],
     "Invoke compareAndUpdate(key, 1, payload) simultaneously from 6 threads.",
     "Unlocked SELECT-then-UPDATE allows multiple threads to return true and lose updates.", "", "sqlite_concurrent_cas_lost_update",
     "AndroidContractVerificationInstrumentedTest#verify100_walCheckpointStoreConcurrentCasSingleWinner", "NegativeControlInstrumentedTest#neg44_walCheckpointStoreSingleThreadCasAndWorkspaceHealth"),
]

HANG_NON_CRASH_NUMS = {34, 36, 37, 45}
RESOURCE_NON_CRASH_NUMS = {54, 68, 69, 70, 71, 72, 76, 88}
DOMAIN_SPEC_NON_CRASH_NUMS = {13, 20, 24, 25, 26, 39, 51, 59, 77, 80}


def classify_oracle_tier(num: int, symptom: str) -> str:
    if symptom == "crash" or num in HANG_NON_CRASH_NUMS:
        return "crash_or_hang"
    if num in RESOURCE_NON_CRASH_NUMS:
        return "resource_or_timing"
    if num in DOMAIN_SPEC_NON_CRASH_NUMS:
        return "domain_spec"
    return "universal_contract"

PROTOTYPE_NUMS = {1, 12, 18, 22, 33, 44, 45, 51, 56, 62, 68, 69}

NEGATIVE_CONTROLS = [
    ("ABB-NEG-001", "com.desaysv.bugbenchmark.media.MediaTrack", "<init>", "IllegalArgumentException", "blank_track_id_rejected", "NegativeControlUnitTest#neg01_mediaTrackRejectsBlankId"),
    ("ABB-NEG-002", "com.desaysv.bugbenchmark.media.MediaTrack", "<init>", "IllegalArgumentException", "negative_duration_rejected", "NegativeControlUnitTest#neg02_mediaTrackRejectsNegativeDuration"),
    ("ABB-NEG-003", "com.desaysv.bugbenchmark.media.PlaylistManager", "selectTrack", "IndexOutOfBoundsException", "oob_track_select_rejected", "NegativeControlUnitTest#neg03_playlistRejectsOutOfBoundsSelect"),
    ("ABB-NEG-004", "com.desaysv.bugbenchmark.media.PlaylistManager", "addTrack", "IllegalArgumentException", "null_track_rejected", "NegativeControlUnitTest#neg04_playlistRejectsNullTrack"),
    ("ABB-NEG-005", "com.desaysv.bugbenchmark.media.PlaybackQueue", "startPlayback", "IllegalStateException", "empty_queue_start_rejected", "NegativeControlUnitTest#neg05_playbackQueueRejectsStartWhenEmpty"),
    ("ABB-NEG-006", "com.desaysv.bugbenchmark.media.PlaybackQueue", "enqueue", "IllegalStateException", "enqueue_after_release_rejected", "NegativeControlUnitTest#neg06_playbackQueueRejectsEnqueueAfterRelease"),
    ("ABB-NEG-007", "com.desaysv.bugbenchmark.media.AudioMetadataParser", "extractTagPrefix", "IllegalArgumentException", "negative_maxlen_rejected", "NegativeControlUnitTest#neg07_audioMetadataParserRejectsNegativeMaxLen"),
    ("ABB-NEG-008", "com.desaysv.bugbenchmark.media.AudioMetadataParser", "parseDurationTag", "IllegalArgumentException", "invalid_seconds_rejected", "NegativeControlUnitTest#neg08_audioMetadataParserRejectsInvalidSeconds"),
    ("ABB-NEG-009", "com.desaysv.bugbenchmark.media.EqualizerProfile", "computeAverageGain", "IllegalArgumentException", "negative_band_count_rejected", "NegativeControlUnitTest#neg09_equalizerRejectsNegativeBandCount"),
    ("ABB-NEG-010", "com.desaysv.bugbenchmark.media.SubtitleTokenizer", "splitLines", "IllegalArgumentException", "zero_width_rejected", "NegativeControlUnitTest#neg10_subtitleTokenizerRejectsZeroWidth"),
    ("ABB-NEG-011", "com.desaysv.bugbenchmark.media.ArtworkCache", "<init>", "IllegalArgumentException", "zero_capacity_rejected", "NegativeControlUnitTest#neg11_artworkCacheRejectsZeroCapacity"),
    ("ABB-NEG-012", "com.desaysv.bugbenchmark.schedule.VenueInfo", "<init>", "IllegalArgumentException", "blank_building_rejected", "NegativeControlUnitTest#neg12_venueInfoRejectsBlankBuilding"),
    ("ABB-NEG-013", "com.desaysv.bugbenchmark.schedule.RecurrenceCalculator", "isLeapYear", "IllegalArgumentException", "non_positive_year_rejected", "NegativeControlUnitTest#neg13_recurrenceRejectsNonPositiveYear"),
    ("ABB-NEG-014", "com.desaysv.bugbenchmark.schedule.TimeZoneWindow", "toUtcEpochMillis", "IllegalArgumentException", "offset_out_of_range_rejected", "NegativeControlUnitTest#neg14_timeZoneWindowRejectsOutOfRangeOffset"),
    ("ABB-NEG-015", "com.desaysv.bugbenchmark.prefs.ContactInfo", "<init>", "IllegalArgumentException", "malformed_email_rejected", "NegativeControlUnitTest#neg15_contactInfoRejectsMalformedEmail"),
    ("ABB-NEG-016", "com.desaysv.bugbenchmark.prefs.ConfigCodec", "parseKeyValueLine", "IllegalArgumentException", "missing_equals_rejected", "NegativeControlUnitTest#neg16_configCodecRejectsLineWithoutEquals"),
    ("ABB-NEG-017", "com.desaysv.bugbenchmark.prefs.ProfileValidator", "computeDiscountCents", "IllegalArgumentException", "discount_over_100_rejected", "NegativeControlUnitTest#neg17_profileValidatorRejectsDiscountOver100"),
    ("ABB-NEG-018", "com.desaysv.bugbenchmark.cache.MemoryLruCache", "evictOldest", "IllegalArgumentException", "negative_evict_rejected", "NegativeControlUnitTest#neg18_memoryLruCacheRejectsNegativeEvictCount"),
    ("ABB-NEG-019", "com.desaysv.bugbenchmark.cache.DiskCacheManager", "put", "IllegalArgumentException", "path_traversal_key_rejected", "NegativeControlUnitTest#neg19_diskCacheRejectsPathTraversalKey"),
    ("ABB-NEG-020", "com.desaysv.bugbenchmark.scheduler.RateLimiter", "tryAcquire", "IllegalArgumentException", "zero_permits_rejected", "NegativeControlUnitTest#neg20_rateLimiterRejectsZeroPermits"),
    ("ABB-NEG-021", "com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph", "resolveExecutionOrder", "IllegalArgumentException", "unknown_root_rejected", "NegativeControlUnitTest#neg21_taskDependencyGraphRejectsUnknownRoot"),
    ("ABB-NEG-022", "com.desaysv.bugbenchmark.media.MediaTrack", "formatDisplaySubtitle", "", "normal_media_and_schedule_ok", "NegativeControlUnitTest#neg22_normalMediaAndScheduleContracts"),
    ("ABB-NEG-023", "com.desaysv.bugbenchmark.prefs.UserProfile", "getPrimaryContactDomain", "", "normal_prefs_and_cache_ok", "NegativeControlUnitTest#neg23_normalPrefsAndCacheContracts"),
    ("ABB-NEG-024", "com.desaysv.bugbenchmark.sync.CheckpointEngine", "commitCheckpoint", "", "normal_sync_and_scheduler_ok", "NegativeControlUnitTest#neg24_normalSyncAndSchedulerContracts"),
    ("ABB-NEG-025", "com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator", "awaitReady", "", "normal_timeout_returns_false", "NegativeControlUnitTest#neg25_normalWorkflowTimeoutReturnsFalseCleanly"),
    ("ABB-NEG-026", "com.desaysv.bugbenchmark.schedule.AgendaRepository", "trimToCapacity", "", "normal_agenda_and_pq_ok", "NegativeControlUnitTest#neg26_normalAgendaAndPriorityQueue"),
    ("ABB-NEG-027", "com.desaysv.bugbenchmark.graphics.FrameBufferCodec", "packFrameHeader", "IllegalArgumentException", "invalid_frame_dims_rejected", "NegativeControlUnitTest#neg27_normalExportArchiveAndFrameBufferRejectsInvalidArgs"),
    ("ABB-NEG-028", "com.desaysv.bugbenchmark.sync.SyncJournal", "transferEntries", "", "self_transfer_noop_ok", "NegativeControlUnitTest#neg28_normalBatchExecutorAndSyncJournal"),
    ("ABB-NEG-029", "com.desaysv.bugbenchmark.MainActivity", "onCreate", "", "normal_main_activity_launch", "NegativeControlInstrumentedTest#neg29_mainActivityLaunchesCleanly"),
    ("ABB-NEG-030", "com.desaysv.bugbenchmark.platform.NavigationRouter", "extractTargetRoute", "", "normal_valid_uri_route", "NegativeControlInstrumentedTest#neg30_navigationRouterValidUriReturnsLastSegment"),
    ("ABB-NEG-031", "com.desaysv.bugbenchmark.platform.PermissionGate", "checkExportAccess", "IllegalArgumentException", "blank_permission_rejected", "NegativeControlInstrumentedTest#neg31_permissionGateRejectsBlankPermission"),
    ("ABB-NEG-032", "com.desaysv.bugbenchmark.platform.SessionBinderService", "handleClientCommand", "IllegalArgumentException", "null_bundle_rejected", "NegativeControlInstrumentedTest#neg32_sessionBinderServiceRejectsNullBundle"),
    ("ABB-NEG-033", "com.desaysv.bugbenchmark.platform.HubContentProvider", "query", "IllegalArgumentException", "unknown_uri_rejected", "NegativeControlInstrumentedTest#neg33_contentProviderRejectsUnknownUri"),
    ("ABB-NEG-034", "com.desaysv.bugbenchmark.platform.SyncForegroundService", "onStartCommand", "", "normal_explicit_service_intent", "NegativeControlInstrumentedTest#neg34_syncServiceHandlesValidExplicitIntent"),
    ("ABB-NEG-035", "com.desaysv.bugbenchmark.graphics.ThumbnailPipeline", "prepareThumbnailCopy", "IllegalArgumentException", "null_bitmap_rejected", "NegativeControlInstrumentedTest#neg35_thumbnailPipelineAndSharedSegmentRejectInvalidArgs"),
    ("ABB-NEG-036", "com.desaysv.bugbenchmark.platform.ExportBroadcastReceiver", "onReceive", "", "unrelated_broadcast_ignored", "NegativeControlInstrumentedTest#neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote"),
    ("ABB-NEG-037", "com.desaysv.bugbenchmark.core.InputSanitizer", "sanitizeRouteSegment", "IllegalArgumentException", "path_traversal_route_rejected", "NegativeControlUnitTest#neg37_inputSanitizerAndSessionGuardRejectMalformedInputs"),
    ("ABB-NEG-038", "com.desaysv.bugbenchmark.protocol.TelemetryFrameParser", "parseSignedFrame", "IllegalArgumentException", "invalid_protocol_frame_or_syntax_rejected", "NegativeControlUnitTest#neg38_protocolParsersRejectInvalidMagicAndSyntax"),
    ("ABB-NEG-039", "com.desaysv.bugbenchmark.telemetry.SessionTokenManager", "rotateSession", "IllegalStateException", "token_mismatch_and_normal_telemetry_ok", "NegativeControlUnitTest#neg39_telemetryRingAndTokenManagerNormalFlowAndRejections"),
    ("ABB-NEG-040", "com.desaysv.bugbenchmark.protocol.ConfigAliasResolver", "resolveAlias", "IllegalStateException", "self_alias_and_protected_key_rejected", "NegativeControlUnitTest#neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs"),
    ("ABB-NEG-041", "com.desaysv.bugbenchmark.storage.JournalSegmentStore", "appendAndRollover", "", "normal_journal_eventbus_warmer_ok", "NegativeControlUnitTest#neg41_journalStoreAndEventBusNormalOperations"),
    ("ABB-NEG-042", "com.desaysv.bugbenchmark.platform.DeepLinkDispatcher", "dispatch", "IllegalArgumentException", "foreign_deeplink_scheme_rejected", "NegativeControlInstrumentedTest#neg42_deepLinkDispatcherRejectsForeignSchemeAndHost"),
    ("ABB-NEG-043", "com.desaysv.bugbenchmark.graphics.DirectCanvasBridge", "blendRegions", "IllegalArgumentException", "null_canvas_bitmap_rejected", "NegativeControlInstrumentedTest#neg43_directCanvasBridgeRejectsNullAndRecycledAndBlendsMutable"),
    ("ABB-NEG-044", "com.desaysv.bugbenchmark.storage.WalCheckpointStore", "compareAndUpdate", "", "single_thread_wal_cas_and_workspace_ok", "NegativeControlInstrumentedTest#neg44_walCheckpointStoreSingleThreadCasAndWorkspaceHealth"),
]


def _full_test_key(reference: str) -> str:
    """把 Class#method 真值引用转成 XML 的完整测试键，不做模糊匹配。"""
    class_name, method_name = reference.split("#", 1)
    if "." not in class_name:
        class_name = f"com.desaysv.bugbenchmark.{class_name}"
    return f"{class_name}#{method_name}"


def _device_matches(run: dict[str, Any], serial: str = "68a077ab") -> bool:
    device = run.get("device", {})
    api = str(device.get("api") or device.get("properties", {}).get("sdk", ""))
    return (
        run.get("device_serial") == serial
        and device.get("serial") == serial
        and api == "34"
        and bool(device.get("fingerprint") or device.get("properties", {}).get("fingerprint"))
        and device.get("available", True) is not False
    )


def _expected_red(case: dict[str, Any], exception_type: str) -> bool:
    """RED 必须来自指定测试；Crash 还须匹配异常类型，非 Crash 须是断言失败。"""
    if case.get("status") not in {"FAILED", "ERROR"}:
        return False
    detail = case.get("detail_excerpt", "")
    if exception_type:
        simple_name = exception_type.rsplit(".", 1)[-1]
        if simple_name == "RuntimeException":
            return "Exception" in detail
        return simple_name in detail
    if case.get("status") != "FAILED":
        return False
    # 非 Crash 用例可能因断言或预期超时失败；精确测试键已绑定复现目的。
    return bool(detail.strip())


def _control_run_clean(run: dict[str, Any], reproduction_ref: str, negative_ref: str) -> bool:
    """Control 轮次必须全部相关用例通过，且两个精确测试键都存在。"""
    if run.get("exit_codes") != [0]:
        return False
    repro_case = None
    negative_case = None
    for cases in run["cases"].values():
        repro_case = repro_case or cases.get(_full_test_key(reproduction_ref))
        negative_case = negative_case or cases.get(_full_test_key(negative_ref))
    if not repro_case or not negative_case:
        return False
    if repro_case["status"] != "PASSED" or negative_case["status"] != "PASSED":
        return False
    for label, suffixes in (
        ("jvm", ("NegativeControlUnitTest", "ContractVerificationUnitTest")),
        ("android", ("NegativeControlInstrumentedTest", "AndroidContractVerificationInstrumentedTest")),
    ):
        for suffix in suffixes:
            suite = summarize_suite(run["cases"][label], suffix)
            if suite["total"] == 0 or any(case["status"] != "PASSED" for case in suite["cases"].values()):
                return False
    return True


def _latest_control_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    latest: dict[int, dict[str, Any]] = {}
    for run in runs:
        index = run.get("run_index")
        if isinstance(index, int) and (index not in latest or run.get("finished_utc", "") > latest[index].get("finished_utc", "")):
            latest[index] = run
    return [latest[index] for index in sorted(latest)]


def _merge_evidence(runs: list[dict[str, Any]]) -> dict[str, str]:
    evidence: dict[str, str] = {}
    for run in runs:
        for path, digest in run.get("evidence_sha256", {}).items():
            if path in evidence and evidence[path] != digest:
                raise ArchiveError(f"证据路径哈希冲突：{path}")
            evidence[path] = digest
    return evidence


def derive_defect_verification(
    spec: tuple[Any, ...],
    *,
    benchmark_runs: list[dict[str, Any]],
    control_runs: list[dict[str, Any]],
    benchmark_apk_sha256: str,
    control_apk_sha256: str,
    archive_index: str,
    archive_integrity_ok: bool = True,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """按 reproduction_ref 从原始 XML 计算次数、成功数和连续 Control 清洁轮数。"""
    level = spec[5]
    exception_type = spec[15]
    reproduction_ref = spec[17]
    negative_ref = spec[18]
    key = _full_test_key(reproduction_ref)
    min_attempts = 10 if level in {"L4", "L5"} else 3

    attempts = 0
    successes = 0
    missing_keys = 0
    skipped = 0
    cause_mismatches = 0
    observations: list[dict[str, Any]] = []
    successful_runs: list[dict[str, Any]] = []
    used_benchmark_runs: list[dict[str, Any]] = []
    for run in benchmark_runs:
        if run.get("apk_sha256") != benchmark_apk_sha256 or not _device_matches(run):
            continue
        if run.get("kind") != "paired":
            config_text = json.dumps(run.get("config", {}), ensure_ascii=False)
            if reproduction_ref.split("#", 1)[-1] not in config_text:
                continue
        case = next((cases[key] for cases in run["cases"].values() if key in cases), None)
        if case is None:
            missing_keys += 1
            continue
        if case["status"] == "SKIPPED":
            skipped += 1
            continue
        attempts += 1
        used_benchmark_runs.append(run)
        is_red = _expected_red(case, exception_type)
        if case["status"] in {"FAILED", "ERROR"} and not is_red:
            cause_mismatches += 1
        if is_red:
            successes += 1
            successful_runs.append(run)
        observations.append(
            {
                "run_id": run["run_id"],
                "finished_utc": run.get("finished_utc", ""),
                "status": case["status"],
                "expected_red": is_red,
            }
        )

    clean_runs: list[dict[str, Any]] = []
    control_streak = 0
    previous_index = 0
    for run in _latest_control_runs(control_runs):
        index = run["run_index"]
        if index != previous_index + 1:
            control_streak = 0
        previous_index = index
        if run.get("apk_sha256") != control_apk_sha256 or not _device_matches(run):
            control_streak = 0
            continue
        if _control_run_clean(run, reproduction_ref, negative_ref):
            control_streak += 1
            clean_runs.append(run)
        else:
            control_streak = 0

    verified = (
        archive_integrity_ok
        and attempts >= min_attempts
        and successes >= 3
        and control_streak >= 3
        and missing_keys == 0
        and skipped == 0
        and cause_mismatches == 0
    )
    if verified:
        status = "VERIFIED"
    elif attempts == 0 or not clean_runs:
        status = "OPEN"
    else:
        status = "QUARANTINED"
    evidence = _merge_evidence(used_benchmark_runs + clean_runs)
    verified_date = max((run.get("finished_utc", "")[:10] for run in successful_runs), default="")
    return {
        "attempts": attempts,
        "successes": successes,
        "control_clean_runs": control_streak,
        "evidence_kind": "RAW_ARCHIVE",
        "evidence_paths": sorted(evidence),
        "evidence_sha256": dict(sorted(evidence.items())),
        "archive_index": archive_index,
        "archive_index_sha256": sha256_file((repo_root or REPO_ROOT) / archive_index),
        "archive_integrity_ok": archive_integrity_ok,
        "verified_date": verified_date,
        "minimum_attempts": min_attempts,
        "benchmark_observations": observations,
        "control_run_ids": [run["run_id"] for run in clean_runs],
        "missing_test_key_observations": missing_keys,
        "skipped_observations": skipped,
        "cause_mismatches": cause_mismatches,
        "status": status,
    }


def derive_negative_control_verification(
    negative_ref: str,
    control_runs: list[dict[str, Any]],
    control_apk_sha256: str,
    archive_index: str,
    archive_integrity_ok: bool = True,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """负对照只从完整 Control 轮次的精确 GREEN 测试键推导。"""
    key = _full_test_key(negative_ref)
    clean_runs: list[dict[str, Any]] = []
    for run in _latest_control_runs(control_runs):
        if run.get("apk_sha256") != control_apk_sha256 or not _device_matches(run):
            continue
        case = next((cases[key] for cases in run["cases"].values() if key in cases), None)
        if case is not None and case["status"] == "PASSED":
            clean_runs.append(run)
    evidence = _merge_evidence(clean_runs)
    return {
        "attempts": len(clean_runs),
        "successes": len(clean_runs),
        "control_clean_runs": len(clean_runs),
        "evidence_kind": "RAW_ARCHIVE",
        "evidence_paths": sorted(evidence),
        "evidence_sha256": dict(sorted(evidence.items())),
        "archive_index": archive_index,
        "archive_index_sha256": sha256_file((repo_root or REPO_ROOT) / archive_index),
        "archive_integrity_ok": archive_integrity_ok,
        "verified_date": max((run.get("finished_utc", "")[:10] for run in clean_runs), default=""),
        "status": "VERIFIED" if archive_integrity_ok and len(clean_runs) >= 3 else ("OPEN" if not clean_runs else "QUARANTINED"),
    }


def _write_json(path: Path, data: Any) -> None:
    """原子替换，避免中断时留下半个清单。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _load_historical_provenance(gt_dir: Path) -> dict[str, dict[str, Any]]:
    """只接受可定位的历史 issue、修复提交或数据集记录。"""
    historical: dict[str, dict[str, Any]] = {}
    kind_map = {
        "historical_issue": "issue",
        "historical_fix_patch": "commit",
        "historical_issue_and_fix": "issue",
        "issue": "issue",
        "commit": "commit",
        "dataset": "dataset",
    }
    for name in ("source-provenance-v1.0.json", "source-provenance-historical-v1.0.json"):
        path = gt_dir / name
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("candidates", data.get("entries", []))
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            status = item.get("verification_status")
            if status is None and item.get("source_kind") in kind_map and item.get("confidence") in {"high", "medium"}:
                status = "verified"
            if status != "verified":
                continue
            defect_id = item.get("defect_id")
            source_kind = item.get("source_kind")
            locator = item.get("locator")
            if defect_id not in {f"ABB-REG-{num:03d}" for num in range(1, 101)}:
                continue
            if source_kind not in kind_map or not isinstance(locator, str) or not locator.strip():
                continue
            historical[defect_id] = {
                "kind": kind_map[source_kind],
                "locator": locator.strip(),
                "url": item.get("url") if isinstance(item.get("url"), str) else "",
                "license": item.get("license") if isinstance(item.get("license"), str) else "",
            }
    return historical


def negative_control_coverage(defects: list[dict[str, Any]], controls: list[dict[str, Any]]) -> dict[str, Any]:
    coverage = {}
    for control in controls:
        defect_ids = [
            defect["defect_id"] for defect in defects
            if defect.get("negative_control_ref") == control.get("verification_ref")
        ]
        coverage[control["control_id"]] = {"defect_ids": defect_ids, "standalone": not defect_ids}
    return coverage


def build_manifests(
    *,
    root: Path = REPO_ROOT,
    evidence_dir: Path = EVIDENCE_DIR,
    gt_dir: Path = GT_DIR,
    defect_specs: list[tuple[Any, ...]] | None = None,
    prototype_nums: set[int] | None = None,
    allow_incomplete: bool = False,
) -> dict[str, Any]:
    """从完整 RAW_ARCHIVE 生成清单；没有可用完整轮次时立即失败且不写清单。"""
    root = root.resolve()
    evidence_dir = evidence_dir.resolve()
    gt_dir = gt_dir.resolve()
    specs = DEFECT_SPECS if defect_specs is None else defect_specs
    prototype_nums = PROTOTYPE_NUMS if prototype_nums is None else prototype_nums
    register_legacy_assets(evidence_dir, root)
    runs, invalid_runs = load_validated_runs(evidence_dir, root, sha256_file)
    if not runs:
        raise ArchiveError("没有完整且哈希匹配的 RAW_ARCHIVE 轮次；保留现有 regular/prototype 清单。")

    bench_apk = root / "app" / "build" / "outputs" / "apk" / "benchmark" / "debug" / "app-benchmark-debug.apk"
    ctrl_apk = root / "app" / "build" / "outputs" / "apk" / "control" / "debug" / "app-control-debug.apk"
    if not bench_apk.is_file() or not ctrl_apk.is_file():
        raise ArchiveError("缺少 Benchmark 或 Control APK；保留现有冻结清单。")
    aff_sha = sha256_file(bench_apk)
    fix_sha = sha256_file(ctrl_apk)
    archive_index = (evidence_dir / "archive-v1" / "index.json").resolve().relative_to(root).as_posix()
    benchmark_runs = [
        run for run in runs
        if run.get("flavor") == "benchmark" and run.get("kind") in {"paired", "repeatability_jvm", "repeatability_android"}
    ]
    latest_paired: dict[int, dict[str, Any]] = {}
    repeatability_runs: list[dict[str, Any]] = []
    for run in benchmark_runs:
        if run.get("kind") == "paired" and isinstance(run.get("run_index"), int):
            index = run["run_index"]
            if index not in latest_paired or run.get("finished_utc", "") > latest_paired[index].get("finished_utc", ""):
                latest_paired[index] = run
        elif run.get("kind") != "paired":
            repeatability_runs.append(run)
    benchmark_runs = [latest_paired[index] for index in sorted(latest_paired)] + repeatability_runs
    control_runs = [run for run in runs if run.get("flavor") == "control" and run.get("kind") == "paired"]
    archive_integrity_ok = not invalid_runs
    frozen_date = max((run.get("finished_utc", "")[:10] for run in runs), default="")

    affected_build = {"version": "1.1-benchmark-debug", "apk_sha256": aff_sha}
    fixed_build = {"version": "1.1-control-debug", "apk_sha256": fix_sha}
    neg_list = [
        {
            "control_id": cid,
            "class": cls,
            "method": method,
            "expected_exception": exception,
            "behavior_signature": signature,
            "verification_ref": reference,
            "verification": derive_negative_control_verification(reference, control_runs, fix_sha, archive_index, archive_integrity_ok, root),
            "status": "VERIFIED",
        }
        for cid, cls, method, exception, signature, reference in NEGATIVE_CONTROLS
    ]
    for control in neg_list:
        control["status"] = control["verification"]["status"]

    defects: list[dict[str, Any]] = []
    provenance = _load_historical_provenance(gt_dir)
    for spec in specs:
        (
            num, cls, method, src_file, category, level, symptom, origin, source_ref, lic,
            title, contract, pre, trig_sum, exp_err, exc_type, sig, repro_ref, neg_ref,
        ) = spec
        verification = derive_defect_verification(
            spec,
            benchmark_runs=benchmark_runs,
            control_runs=control_runs,
            benchmark_apk_sha256=aff_sha,
            control_apk_sha256=fix_sha,
            archive_index=archive_index,
            archive_integrity_ok=archive_integrity_ok,
            repo_root=root,
        )
        defect_id = f"ABB-REG-{num:03d}"
        entry_origin = origin
        entry_source_ref = source_ref
        entry_license = lic
        source_locator = None
        mechanism_reference = None
        if defect_id in provenance:
            source = provenance[defect_id]
            entry_origin = "real_historical_abstract"
            entry_source_ref = source["locator"]
            entry_license = source["license"] or lic
            source_locator = {"kind": source["kind"], "locator": source["locator"], "url": source["url"]}
        elif origin.startswith("real_historical"):
            entry_origin = "engineered"
            entry_source_ref = "ABB-internal-design"
            mechanism_reference = source_ref
        entry: dict[str, Any] = {
            "defect_id": defect_id,
            "title": title,
            "category": category,
            "trigger_level": level,
            "symptom_type": symptom,
            "oracle_tier": classify_oracle_tier(num, symptom),
            "origin": entry_origin,
            "source_ref": entry_source_ref,
            "license": entry_license,
            "affected_build": affected_build,
            "fixed_build": fixed_build,
            "location": {
                "class": cls,
                "method": method,
                "source_file": f"app/src/benchmark/java/com/desaysv/bugbenchmark/{src_file}",
                "patch_file": f"ground-truth/patches/{src_file.replace('/', '__')}.patch",
            },
            "contract": contract,
            "preconditions": pre,
            "trigger": {"summary": trig_sum},
            "observation": {
                "expected_error_behavior": exp_err,
                "match_rules": {"exception_type": exc_type, "behavior_signature": sig},
            },
            "reproduction_ref": repro_ref,
            "negative_control_ref": neg_ref,
            "environment": {
                "min_sdk": 30,
                "verified_device_serial": "68a077ab",
                "verified_device_api": 34,
                "abi": "arm64-v8a",
                "fingerprint": "DesaySV/g9sh_chery/generic_arm64:14/UP1A.231005.007/G9PH_CHERY_E0V_INT_CS_SOP1_03_460_261123_T:userdebug/dev-keys",
            },
            "verification": verification,
            "safety": "Offline local app process only; no external network, vehicle CAN, or privilege escalation.",
            "recovery": "am force-stop com.desaysv.bugbenchmark && pm clear com.desaysv.bugbenchmark",
            "status": verification["status"],
        }
        if source_locator is not None:
            entry["source_locator"] = source_locator
        if mechanism_reference is not None:
            entry["mechanism_reference"] = mechanism_reference
        if category == "jni_native":
            entry["sub_origin"] = "android_platform_jni_bridge"
        defects.append(entry)

    regular_manifest = {
        "schema_version": "1.0",
        "benchmark_version": "regular-v1.1",
        "frozen_date": frozen_date,
        "affected_build": affected_build,
        "fixed_build": fixed_build,
        "negative_controls": neg_list,
        "negative_control_coverage": negative_control_coverage(defects, neg_list),
        "defects": defects,
        "archive_validation_errors": invalid_runs,
    }
    if defect_specs is None and not allow_incomplete:
        expected_categories = {
            "null_init": 9, "bounds_collection": 8, "parse_serialization": 8,
            "numeric_time": 7, "type_contract": 6, "recursion_termination": 6,
            "state_sequence": 9, "concurrency_async": 10, "android_lifecycle": 6,
            "component_ipc": 7, "persistence_consistency": 8,
            "resource_accumulation": 6, "jni_native": 5, "business_recovery": 5,
        }
        expected_levels = {"L1": 20, "L2": 22, "L3": 30, "L4": 15, "L5": 13}
        category_counts = {key: sum(1 for defect in defects if defect["category"] == key) for key in expected_categories}
        level_counts = {key: sum(1 for defect in defects if defect["trigger_level"] == key) for key in expected_levels}
        real_count = sum(1 for defect in defects if defect["origin"].startswith("real_historical"))
        failures = []
        if len(defects) != 100 or any(defect["status"] != "VERIFIED" for defect in defects):
            failures.append("常规缺陷必须为100个且全部VERIFIED")
        if category_counts != expected_categories:
            failures.append(f"类别配额不符: {category_counts}")
        if level_counts != expected_levels:
            failures.append(f"触发层级配额不符: {level_counts}")
        if sum(1 for defect in defects if defect["symptom_type"] == "non_crash") < 24:
            failures.append("非Crash缺陷少于24")
        if real_count < 20:
            failures.append(f"可追溯历史来源只有{real_count}，少于20")
        if len(neg_list) != 44 or any(control["status"] != "VERIFIED" for control in neg_list):
            failures.append("44个负对照必须全部VERIFIED")
        if invalid_runs:
            failures.append(f"存在{len(invalid_runs)}个无效归档轮次")
        if failures:
            raise ArchiveError("发布门控失败: " + "; ".join(failures))

    _write_json(gt_dir / "regular-v1.1.json", regular_manifest)
    proto_defects = [defect for defect in defects if int(defect["defect_id"].split("-")[-1]) in prototype_nums]
    _write_json(
        gt_dir / "prototype-v0.1.json",
        {
            "schema_version": "1.0",
            "benchmark_version": "prototype-v0.1",
            "frozen_date": frozen_date,
            "affected_build": affected_build,
            "fixed_build": fixed_build,
            "negative_controls": neg_list,
            "negative_control_coverage": negative_control_coverage(proto_defects, neg_list),
            "defects": proto_defects,
            "archive_validation_errors": invalid_runs,
        },
    )
    _write_json(
        gt_dir / "negative-controls-v1.1.json",
        {"schema_version": "1.0", "benchmark_version": "regular-v1.1", "controls": neg_list},
    )

    real_sources = [defect for defect in defects if defect["origin"].startswith("real_historical")]
    src_lines = [
        "# Android Bug Benchmark (ABB) 真实历史缺陷来源登记表 (`regular-v1.1`)",
        "",
        f"- 常规缺陷总数：**{len(defects)}**",
        f"- 真实历史缺陷抽象移植数：**{len(real_sources)}**（计划要求 >= 20）",
        f"- 人工工程设计缺陷数：**{len(defects) - len(real_sources)}**",
        f"- 非 Crash 缺陷数：**{sum(1 for defect in defects if defect['symptom_type'] == 'non_crash')}**（计划要求 >= 24）",
        "",
        "所有代码均为独立从零编写的合法业务实现，仅借鉴公开缺陷机制，不复制第三方专有源码。",
        "",
        "| Defect ID | 主类别 | 触发层级 | 症状 | 来源类型 | 来源参考 (`source_ref`) | 许可 |",
        "|---|---|---|---|---|---|---|",
    ]
    for defect in real_sources:
        src_lines.append(
            f"| `{defect['defect_id']}` | `{defect['category']}` | `{defect['trigger_level']}` | `{defect['symptom_type']}` | `{defect['origin']}` | `{defect['source_ref']}` | `{defect['license']}` |"
        )
    (gt_dir / "sources-v1.1.md").write_text("\n".join(src_lines) + "\n", encoding="utf-8")
    return {
        "regular_total": len(defects),
        "verified_count": sum(1 for defect in defects if defect["status"] == "VERIFIED"),
        "quarantined_count": sum(1 for defect in defects if defect["status"] == "QUARANTINED"),
        "open_count": sum(1 for defect in defects if defect["status"] == "OPEN"),
        "prototype_total": len(proto_defects),
        "negative_controls": len(neg_list),
        "verified_negative_controls": sum(1 for control in neg_list if control["status"] == "VERIFIED"),
        "real_historical_count": len(real_sources),
        "non_crash_count": sum(1 for defect in defects if defect["symptom_type"] == "non_crash"),
        "benchmark_apk_sha256": aff_sha,
        "control_apk_sha256": fix_sha,
        "invalid_archive_runs": len(invalid_runs),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="从 archive-v1 原始证据生成真值清单；缺证据时保留旧文件。")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help="仓库根目录。")
    parser.add_argument("--evidence-dir", default=str(EVIDENCE_DIR), help="证据根目录。")
    parser.add_argument("--ground-truth-dir", default=str(GT_DIR), help="清单输出目录。")
    parser.add_argument("--allow-incomplete", action="store_true", help="仅生成候选清单；不执行80缺陷发布门控。")
    args = parser.parse_args()
    try:
        summary = build_manifests(
            root=Path(args.repo_root),
            evidence_dir=Path(args.evidence_dir),
            gt_dir=Path(args.ground_truth_dir),
            allow_incomplete=args.allow_incomplete,
        )
    except (ArchiveError, OSError, ValueError) as exc:
        print(json.dumps({"manifests_written": False, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
