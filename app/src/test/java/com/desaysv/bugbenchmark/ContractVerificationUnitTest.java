package com.desaysv.bugbenchmark;

import com.desaysv.bugbenchmark.cache.DiskCacheManager;
import com.desaysv.bugbenchmark.cache.KeyDigestIndex;
import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.cache.SnapshotBuffer;
import com.desaysv.bugbenchmark.graphics.FrameBufferCodec;
import com.desaysv.bugbenchmark.media.ArtworkCache;
import com.desaysv.bugbenchmark.media.AudioMetadataParser;
import com.desaysv.bugbenchmark.media.EqualizerProfile;
import com.desaysv.bugbenchmark.media.MediaTrack;
import com.desaysv.bugbenchmark.media.PlaybackQueue;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.media.SubtitleTokenizer;
import com.desaysv.bugbenchmark.prefs.AdminProfile;
import com.desaysv.bugbenchmark.prefs.ConfigCodec;
import com.desaysv.bugbenchmark.prefs.ContactInfo;
import com.desaysv.bugbenchmark.prefs.LocaleFormatter;
import com.desaysv.bugbenchmark.prefs.PreferenceStore;
import com.desaysv.bugbenchmark.prefs.ProfileValidator;
import com.desaysv.bugbenchmark.prefs.UserProfile;
import com.desaysv.bugbenchmark.protocol.BinaryPatchApplier;
import com.desaysv.bugbenchmark.protocol.ConfigAliasResolver;
import com.desaysv.bugbenchmark.protocol.QueryFilterParser;
import com.desaysv.bugbenchmark.protocol.RouteShardRouter;
import com.desaysv.bugbenchmark.protocol.TelemetryFrameParser;
import com.desaysv.bugbenchmark.schedule.AgendaRepository;
import com.desaysv.bugbenchmark.schedule.CalendarEvent;
import com.desaysv.bugbenchmark.schedule.RecurrenceCalculator;
import com.desaysv.bugbenchmark.schedule.ReminderCoordinator;
import com.desaysv.bugbenchmark.schedule.TimeZoneWindow;
import com.desaysv.bugbenchmark.schedule.VenueInfo;
import com.desaysv.bugbenchmark.scheduler.BatchExecutor;
import com.desaysv.bugbenchmark.scheduler.PriorityWorkQueue;
import com.desaysv.bugbenchmark.scheduler.RateLimiter;
import com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph;
import com.desaysv.bugbenchmark.scheduler.TaskNode;
import com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator;
import com.desaysv.bugbenchmark.storage.ExportArchiveWriter;
import com.desaysv.bugbenchmark.storage.JournalSegmentStore;
import com.desaysv.bugbenchmark.sync.CheckpointEngine;
import com.desaysv.bugbenchmark.sync.ConflictResolver;
import com.desaysv.bugbenchmark.sync.DeltaMerger;
import com.desaysv.bugbenchmark.sync.SyncJournal;
import com.desaysv.bugbenchmark.sync.SyncRecord;
import com.desaysv.bugbenchmark.telemetry.EventBusDispatcher;
import com.desaysv.bugbenchmark.telemetry.RateWindowCounter;
import com.desaysv.bugbenchmark.telemetry.RollingTelemetryRing;
import com.desaysv.bugbenchmark.telemetry.SessionTokenManager;
import com.desaysv.bugbenchmark.telemetry.TelemetryTraceBuffer;
import com.desaysv.bugbenchmark.workflow.AsyncCacheWarmer;
import com.desaysv.bugbenchmark.workflow.CacheSnapshotRestorer;
import com.desaysv.bugbenchmark.workflow.PlaylistExportCoordinator;
import com.desaysv.bugbenchmark.workflow.ProfileSyncBridge;
import com.desaysv.bugbenchmark.workflow.TransactionalConfigMigrator;

import java.util.LinkedHashMap;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.AbstractMap;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

/**
 * 59 pure-JVM contract verification tests (corresponding to the 59 JVM-executable defects out of 80).
 * TDD Expectation:
 * - On control flavor: 59/59 PASS (GREEN)
 * - On benchmark flavor: 59/59 FAIL (RED) due to the exact specified defect contract violation.
 */
public class ContractVerificationUnitTest {

    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    @Test
    public void verify001_mediaTrackOptionalAlbumNull() {
        MediaTrack single = new MediaTrack("t-001", "Solo", null, 120_000L);
        assertEquals("Solo - Single", single.formatDisplaySubtitle());
    }

    @Test
    public void verify002_playlistActiveDurationBeforeSelect() {
        PlaylistManager pm = new PlaylistManager();
        assertEquals(0L, pm.getActiveTrackDurationMs());
    }

    @Test
    public void verify003_userProfilePreferBackupWhenBackupNull() {
        UserProfile up = new UserProfile("u-3", "Alex", new ContactInfo("alex@primary.org", null));
        assertEquals("primary.org", up.getPrimaryContactDomain(true));
    }

    @Test
    public void verify004_playbackQueuePeekAfterRelease() {
        PlaybackQueue q = new PlaybackQueue();
        q.enqueue(new MediaTrack("t-4", "Intro", "EP", 60_000L));
        q.release();
        assertEquals("", q.peekUpcomingTitle());
    }

    @Test
    public void verify005_reminderCoordinatorOptionalRoomCodeNull() {
        CalendarEvent ev = new CalendarEvent("e-5", "Briefing", 1_700_000_000_000L, new VenueInfo("North Wing", null));
        assertEquals("Briefing @ North Wing", new ReminderCoordinator().summarizeNextAlarm(ev, true));
    }

    @Test
    public void verify006_syncRecordMergeNullableJavaMapValue() {
        SyncRecord rec = new SyncRecord("r-6", 10L, Collections.emptyList());
        Map<String, String> javaMap = new HashMap<>();
        javaMap.put("source", "local");
        javaMap.put("note", null);
        Map<String, String> merged = rec.mergePayloadMetadata(javaMap);
        assertEquals("LOCAL", merged.get("source"));
        assertEquals("", merged.get("note"));
    }

    @Test
    public void verify007_snapshotBufferReadHeaderBeforePayloadLoad() {
        SnapshotBuffer sb = new SnapshotBuffer();
        sb.openMetadataOnly("meta-only");
        assertEquals("", sb.readHeaderTag());
    }

    @Test
    public void verify008_workflowCoordinatorResetClearsFailureReason() {
        WorkflowCoordinator wc = new WorkflowCoordinator();
        wc.recordFailure("disk_full");
        wc.reset();
        assertEquals("", wc.getLastFailureReason());
    }

    @Test
    public void verify009_playlistSliceUpToSize() {
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(new MediaTrack("t1", "A", "Alb", 1000L));
        pm.addTrack(new MediaTrack("t2", "B", "Alb", 2000L));
        List<MediaTrack> slice = pm.getTrackSlice(0, 2);
        assertEquals(2, slice.size());
        assertEquals("t2", slice.get(1).getTrackId());
    }

    @Test
    public void verify010_audioMetadataPrefixShorterThanMaxLen() {
        AudioMetadataParser parser = new AudioMetadataParser();
        assertEquals("jazz", parser.extractTagPrefix("jazz", 16));
    }

    @Test
    public void verify011_equalizerMedianEmptyBands() {
        assertEquals(0.0, new EqualizerProfile().medianGainDb(Collections.emptyList()), 1e-9);
    }

    @Test
    public void verify012_memoryLruCacheEvictOldestSafeIteration() {
        MemoryLruCache cache = new MemoryLruCache(4);
        cache.put("k1", "v1");
        cache.put("k2", "v2");
        cache.put("k3", "v3");
        int removed = cache.evictOldest(2);
        assertEquals(2, removed);
        assertEquals(1, cache.size());
        assertEquals("v3", cache.get("k3"));
    }

    @Test
    public void verify013_agendaRepositoryTrimToExactCapacity() {
        AgendaRepository repo = new AgendaRepository();
        for (int i = 0; i < 5; i++) {
            repo.addEvent(new CalendarEvent("e-" + i, "Event " + i, 1000L * i, null));
        }
        int removed = repo.trimToCapacity(3);
        assertEquals(2, removed);
        assertEquals(3, repo.size());
    }

    @Test
    public void verify014_deltaMergerPreservesRemainingTail() {
        DeltaMerger merger = new DeltaMerger();
        List<Integer> merged = merger.mergeSortedIds(Arrays.asList(1, 3), Arrays.asList(2, 4, 6, 8));
        assertEquals(Arrays.asList(1, 2, 3, 4, 6, 8), merged);
    }

    @Test
    public void verify015_subtitleTokenizerSplitPreservesFinalCharacter() {
        SubtitleTokenizer tok = new SubtitleTokenizer();
        List<String> lines = tok.splitLines("abcdefg", 3);
        assertEquals(Arrays.asList("abc", "def", "g"), lines);
    }

    @Test
    public void verify016_configCodecEmptyValueAfterEquals() {
        Map.Entry<String, String> entry = new ConfigCodec().parseKeyValueLine("theme=");
        assertEquals("theme", entry.getKey());
        assertEquals("", entry.getValue());
    }

    @Test
    public void verify017_subtitleTokenizerUtf16SurrogateSafeTruncate() {
        String text = "Hi\uD83D\uDE00!"; // "Hi😀!" (5 UTF-16 code units; surrogate at indices 2,3)
        String truncated = new SubtitleTokenizer().truncateUtf16Safe(text, 3);
        assertEquals("Hi", truncated);
        for (int i = 0; i < truncated.length(); i++) {
            assertFalse("Lone surrogate found", Character.isSurrogate(truncated.charAt(i)));
        }
    }

    @Test
    public void verify019_configCodecCsvRoundTripWithCommasAndQuotes() {
        ConfigCodec codec = new ConfigCodec();
        List<String> original = Arrays.asList("a,b", "say \"hi\"", "plain");
        String encoded = codec.encodeCsvRow(original);
        assertEquals(original, codec.decodeCsvRow(encoded));
    }

    @Test
    public void verify020_localeFormatterTurkishLocaleSafe() {
        Locale prev = Locale.getDefault();
        try {
            Locale.setDefault(new Locale("tr", "TR"));
            assertEquals("title_info", new LocaleFormatter().normalizeTag("TITLE INFO"));
        } finally {
            Locale.setDefault(prev);
        }
    }

    @Test
    public void verify021_audioMetadataParserSupportsThreeSegmentDuration() {
        assertEquals(3_723_000L, new AudioMetadataParser().parseDurationTag("01:02:03"));
    }

    @Test
    public void verify022_playlistTotalDurationNoInt32Overflow() {
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(new MediaTrack("long-1", "Archive A", "Box", 1_500_000_000L));
        pm.addTrack(new MediaTrack("long-2", "Archive B", "Box", 1_500_000_000L));
        assertEquals(3_000_000_000L, pm.totalDurationMillis());
    }

    @Test
    public void verify023_equalizerAverageGainZeroBands() {
        assertEquals(0, new EqualizerProfile().computeAverageGain(0, 0));
    }

    @Test
    public void verify024_recurrenceCenturyNonLeapYear() {
        RecurrenceCalculator calc = new RecurrenceCalculator();
        assertFalse(calc.isLeapYear(2100));
        assertEquals(2104, calc.nextLeapOccurrence(2100));
    }

    @Test
    public void verify025_timeZoneWindowUtcOffsetDirection() {
        // Local time 08:00 at UTC+08:00 (+480 min) corresponds to 00:00 UTC.
        long localMillis = 8L * 3_600_000L;
        assertEquals(0L, new TimeZoneWindow().toUtcEpochMillis(localMillis, 480));
    }

    @Test
    public void verify026_profileValidatorExactCurrencyRounding() {
        // 1999 * 15 / 100 = 299.85 -> HALF_UP = 300 cents (double truncation yields 299)
        assertEquals(300, new ProfileValidator().computeDiscountCents(1999, 15));
    }

    @Test
    public void verify027_rateLimiterBackoffNoNegativeShiftOverflow() {
        RateLimiter limiter = new RateLimiter(100L, 10);
        long delay = limiter.nextBackoffMs(31);
        assertTrue("Backoff must stay positive and capped, got " + delay, delay > 0 && delay <= 60_000L);
    }

    @Test
    public void verify028_preferenceStoreNumericStringAndLongCoercion() {
        PreferenceStore store = new PreferenceStore();
        store.putSetting("retry_limit", 5L);
        assertEquals(5, store.getIntSetting("retry_limit", 1));
    }

    @Test
    public void verify029_mediaTrackHashCodeConsistentWithEquals() {
        MediaTrack a = new MediaTrack("same-id", "Song", "Alb", 1000L);
        MediaTrack b = new MediaTrack("same-id", "Song (Remaster)", "Alb", 1000L);
        assertEquals(a, b);
        assertEquals(a.hashCode(), b.hashCode());
        Set<MediaTrack> set = new HashSet<>();
        set.add(a);
        assertTrue(set.contains(b));
    }

    @Test
    public void verify030_calendarEventCompareToNoIntOverflow() {
        CalendarEvent early = new CalendarEvent("e1", "Jan", 1_000L, null);
        CalendarEvent late = new CalendarEvent("e2", "Mar", 1_000L + 3_000_000_000L, null);
        assertTrue("early must compare < late", early.compareTo(late) < 0);
        assertTrue("late must compare > early", late.compareTo(early) > 0);
    }

    @Test
    public void verify031_syncRecordCopyWithTagsDefensiveCopy() {
        SyncRecord base = new SyncRecord("rec-31", 10L, Collections.singletonList("a"));
        List<String> mutable = new ArrayList<>(Collections.singletonList("initial"));
        SyncRecord copied = base.copyWithTags(mutable);
        mutable.add("tampered");
        assertEquals(Collections.singletonList("initial"), copied.getTags());
    }

    @Test
    public void verify032_userProfileEqualsSymmetryWithAdminSubclass() {
        ContactInfo ci = new ContactInfo("a@b.com", null);
        UserProfile base = new UserProfile("u-32", "Sam", ci);
        AdminProfile admin = new AdminProfile("u-32", "Sam", ci, "SUPER");
        assertEquals(base.equals(admin), admin.equals(base));
    }

    @Test
    public void verify033_taskDependencyGraphDetectsCycleWithoutStackOverflow() {
        TaskDependencyGraph graph = new TaskDependencyGraph();
        graph.addNode(new TaskNode("A", Collections.singletonList("B")));
        graph.addNode(new TaskNode("B", Collections.singletonList("A")));
        try {
            graph.resolveExecutionOrder("A");
            fail("Expected IllegalStateException for cycle");
        } catch (IllegalStateException expected) {
            assertTrue(expected.getMessage().toLowerCase(Locale.ROOT).contains("cyclic"));
        }
    }

    @Test
    public void verify034_subtitleTokenizerCompactBlankRunsTerminates() throws Exception {
        ExecutorService exec = Executors.newSingleThreadExecutor();
        try {
            Future<String> fut = exec.submit(() -> new SubtitleTokenizer().compactBlankRuns("hello   world   "));
            String result = fut.get(500, TimeUnit.MILLISECONDS);
            assertEquals("hello world", result);
        } finally {
            exec.shutdownNow();
        }
    }

    @Test
    public void verify035_recurrenceFindNextBusinessDayWeekendTerminates() {
        // epochDay 2 is Saturday 1970-01-03 -> Monday is epochDay 4
        assertEquals(4L, new RecurrenceCalculator().findNextBusinessDay(2L, true));
    }

    @Test
    public void verify036_batchExecutorDrainWithBudgetStopsAtDeadline() throws Exception {
        BatchExecutor executor = new BatchExecutor();
        AtomicInteger runs = new AtomicInteger(0);
        // Self-refilling work item that sleeps 5ms each step; budget 40ms must stop quickly.
        Runnable[] selfRefill = new Runnable[1];
        selfRefill[0] = () -> {
            runs.incrementAndGet();
            try {
                Thread.sleep(5);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
            if (runs.get() < 500) {
                executor.enqueue(selfRefill[0]);
            }
        };
        executor.enqueue(selfRefill[0]);
        ExecutorService driver = Executors.newSingleThreadExecutor();
        try {
            Future<Integer> fut = driver.submit(() -> executor.drainWithBudget(40L));
            int executed = fut.get(600, TimeUnit.MILLISECONDS);
            assertTrue("Expected bounded drain under budget, got " + executed, executed > 0 && executed < 80);
        } finally {
            driver.shutdownNow();
        }
    }

    @Test
    public void verify038_playbackQueueRestartAfterPauseStop() {
        PlaybackQueue q = new PlaybackQueue();
        q.enqueue(new MediaTrack("t-38", "Track", "Alb", 5000L));
        q.startPlayback();
        q.pause();
        q.stop();
        q.startPlayback();
        assertEquals(PlaybackQueue.State.PLAYING, q.getState());
    }

    @Test
    public void verify039_checkpointEngineCommitIdempotent() {
        CheckpointEngine engine = new CheckpointEngine();
        engine.begin("tok-39");
        assertTrue(engine.commitCheckpoint("tok-39"));
        assertFalse(engine.commitCheckpoint("tok-39"));
        assertEquals(1, engine.getCommittedSequence());
    }

    @Test
    public void verify040_diskCacheManagerReopenAfterClose() throws Exception {
        DiskCacheManager mgr = new DiskCacheManager(tmp.newFolder("disk-40"));
        mgr.put("k1", "v1");
        mgr.close();
        mgr.open();
        mgr.put("k2", "v2");
        assertEquals("v2", mgr.get("k2"));
    }

    @Test
    public void verify041_workflowCoordinatorReentrantDispatchPreservesNextStep() {
        WorkflowCoordinator wc = new WorkflowCoordinator();
        List<String> dispatched = new ArrayList<>();
        wc.enqueue("step-1");
        wc.setListener(step -> {
            dispatched.add(step);
            if ("step-1".equals(step)) {
                wc.enqueue("step-2");
            }
        });
        assertTrue(wc.dispatchNext());
        assertTrue(wc.dispatchNext());
        assertEquals(Arrays.asList("step-1", "step-2"), dispatched);
    }

    @Test
    public void verify042_preferenceStoreRestoreSnapshotClearsAddedKeys() {
        PreferenceStore store = new PreferenceStore();
        store.putSetting("a", 1);
        Map<String, Object> snap = store.createSnapshot();
        store.putSetting("phantom", 99);
        store.restoreSnapshot(snap);
        assertFalse(store.containsKey("phantom"));
        assertEquals(1, store.size());
    }

    @Test
    public void verify043_playlistRemoveLastSelectedTrackUpdatesCursor() {
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(new MediaTrack("t1", "A", "Alb", 1000L));
        pm.addTrack(new MediaTrack("t2", "B", "Alb", 2000L));
        pm.selectTrack(1);
        assertTrue(pm.removeCurrentTrack());
        MediaTrack current = pm.getCurrentTrack();
        assertNotNull(current);
        assertEquals("t1", current.getTrackId());
    }

    @Test
    public void verify044_keyDigestIndexConcurrentIncrementsNoLostUpdate() throws Exception {
        KeyDigestIndex idx = new KeyDigestIndex();
        int threads = 8;
        int perThread = 500;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<?>> futures = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            futures.add(pool.submit(() -> {
                try {
                    start.await();
                    for (int i = 0; i < perThread; i++) {
                        idx.incrementAccessCount("hot-key");
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }));
        }
        start.countDown();
        for (Future<?> f : futures) {
            f.get(5, TimeUnit.SECONDS);
        }
        pool.shutdownNow();
        assertEquals(threads * perThread, idx.getAccessCount("hot-key"));
    }

    @Test
    public void verify045_syncJournalOppositeTransfersNoDeadlock() throws Exception {
        SyncJournal a = new SyncJournal("journal-A");
        SyncJournal b = new SyncJournal("journal-B");
        for (int i = 0; i < 20; i++) {
            a.append("a-" + i);
            b.append("b-" + i);
        }
        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch start = new CountDownLatch(1);
        Future<?> f1 = pool.submit(() -> {
            try {
                start.await();
                for (int i = 0; i < 200; i++) {
                    SyncJournal.transferEntries(a, b);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        });
        Future<?> f2 = pool.submit(() -> {
            try {
                start.await();
                for (int i = 0; i < 200; i++) {
                    SyncJournal.transferEntries(b, a);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        });
        start.countDown();
        try {
            f1.get(1500, TimeUnit.MILLISECONDS);
            f2.get(1500, TimeUnit.MILLISECONDS);
            assertEquals(40, a.size() + b.size());
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    public void verify046_priorityWorkQueueConcurrentThreadSafety() throws Exception {
        PriorityWorkQueue pq = new PriorityWorkQueue();
        int threads = 6;
        int perThread = 400;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        AtomicReference<Throwable> error = new AtomicReference<>();
        List<Future<?>> futures = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            final int tid = t;
            futures.add(pool.submit(() -> {
                try {
                    start.await();
                    for (int i = 0; i < perThread; i++) {
                        pq.offer((tid * 1000) + i);
                        if (i % 2 == 0) {
                            pq.poll();
                        }
                    }
                } catch (Throwable ex) {
                    error.compareAndSet(null, ex);
                }
            }));
        }
        start.countDown();
        for (Future<?> f : futures) {
            f.get(5, TimeUnit.SECONDS);
        }
        pool.shutdownNow();
        assertNull("Concurrent queue threw exception: " + error.get(), error.get());
        assertEquals(threads * (perThread / 2), pq.size());
    }

    @Test
    public void verify047_checkpointEngineNotifyCompletionOnceUnderConcurrency() throws Exception {
        CheckpointEngine engine = new CheckpointEngine();
        engine.begin("tok-47");
        engine.commitCheckpoint("tok-47");
        AtomicInteger callbackCount = new AtomicInteger(0);
        int threads = 8;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<?>> futures = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            futures.add(pool.submit(() -> {
                try {
                    start.await();
                    engine.notifyCompletionAsync(seq -> {
                        try {
                            Thread.sleep(10);
                        } catch (InterruptedException ignored) {
                            Thread.currentThread().interrupt();
                        }
                        callbackCount.incrementAndGet();
                    });
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }));
        }
        start.countDown();
        for (Future<?> f : futures) {
            f.get(3, TimeUnit.SECONDS);
        }
        pool.shutdownNow();
        assertEquals(1, callbackCount.get());
    }

    @Test
    public void verify048_batchExecutorLateListenerStillReceivesResult() throws Exception {
        BatchExecutor exec = new BatchExecutor();
        BatchExecutor.AsyncJobHandle handle = exec.submitWithCallback(() -> "done-48");
        Thread.sleep(60); // Let fast worker finish before listener registration
        CountDownLatch received = new CountDownLatch(1);
        AtomicReference<String> value = new AtomicReference<>();
        handle.setListener(v -> {
            value.set(v);
            received.countDown();
        });
        assertTrue("Late listener must still receive completed result", received.await(500, TimeUnit.MILLISECONDS));
        assertEquals("done-48", value.get());
    }

    @Test
    public void verify049_memoryLruCacheConcurrentGetOrComputeSingleEvaluation() throws Exception {
        MemoryLruCache cache = new MemoryLruCache(10);
        AtomicInteger computeCount = new AtomicInteger(0);
        int threads = 6;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<String>> futures = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            futures.add(pool.submit(() -> {
                start.await();
                return cache.getOrCompute("shared-key", () -> {
                    int n = computeCount.incrementAndGet();
                    try {
                        Thread.sleep(25);
                    } catch (InterruptedException ignored) {
                        Thread.currentThread().interrupt();
                    }
                    return "val-" + n;
                });
            }));
        }
        start.countDown();
        Set<String> results = new HashSet<>();
        for (Future<String> f : futures) {
            results.add(f.get(3, TimeUnit.SECONDS));
        }
        pool.shutdownNow();
        assertEquals(1, computeCount.get());
        assertEquals(1, results.size());
    }

    @Test
    public void verify050_workflowCoordinatorAwaitReadyWhenSignaledBeforeWait() throws Exception {
        WorkflowCoordinator wc = new WorkflowCoordinator();
        wc.markReady();
        assertTrue("awaitReady must return immediately when already ready", wc.awaitReady(200L));
    }

    @Test
    public void verify065_diskCacheUpdateInvalidatesMemoryCache() throws Exception {
        DiskCacheManager mgr = new DiskCacheManager(tmp.newFolder("disk-65"));
        mgr.put("cfg", "v1");
        assertEquals("v1", mgr.get("cfg"));
        mgr.updateAndInvalidate("cfg", "v2");
        assertEquals("v2", mgr.get("cfg"));
    }

    @Test
    public void verify066_exportArchiveWriterFlushesManifestFile() throws Exception {
        File out = new File(tmp.getRoot(), "manifest.txt");
        new ExportArchiveWriter().writeManifestFile(out, "version=1\ncount=42\n");
        String disk = new String(Files.readAllBytes(out.toPath()), StandardCharsets.UTF_8);
        assertEquals("version=1\ncount=42\n", disk);
    }

    @Test
    public void verify067_syncJournalCompactPreservesConcurrentAppends() throws Exception {
        SyncJournal journal = new SyncJournal("j-67");
        for (int i = 0; i < 400; i++) {
            journal.append("dup-" + (i % 50));
        }
        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch start = new CountDownLatch(1);
        Future<?> fCompact = pool.submit(() -> {
            try {
                start.await();
                for (int i = 0; i < 80; i++) {
                    journal.compactLog();
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        });
        Future<?> fAppend = pool.submit(() -> {
            try {
                start.await();
                for (int i = 0; i < 300; i++) {
                    journal.append("fresh-" + i);
                    if (i % 10 == 0) {
                        Thread.yield();
                    }
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        });
        start.countDown();
        fCompact.get(5, TimeUnit.SECONDS);
        fAppend.get(5, TimeUnit.SECONDS);
        pool.shutdownNow();
        List<String> snap = journal.snapshot();
        for (int i = 0; i < 300; i++) {
            assertTrue("Missing concurrently appended entry fresh-" + i, snap.contains("fresh-" + i));
        }
    }

    @Test
    public void verify068_artworkCacheRespectsMaxEntriesBound() {
        ArtworkCache cache = new ArtworkCache(4);
        for (int i = 0; i < 25; i++) {
            cache.cacheThumbnail("art-" + i, new byte[128]);
        }
        assertTrue("Cache size exceeded maxEntries: " + cache.size(), cache.size() <= 4);
    }

    @Test
    public void verify071_batchExecutorRunIsolatedJobDoesNotLeakThreads() throws Exception {
        BatchExecutor exec = new BatchExecutor();
        int before = Thread.activeCount();
        for (int i = 0; i < 25; i++) {
            assertEquals("ok-" + i, exec.runIsolatedJob(() -> "ok-done").replace("done", String.valueOf(i)));
        }
        Thread.sleep(100);
        int after = Thread.activeCount();
        assertTrue("Live thread count leaked significantly: before=" + before + ", after=" + after,
                after - before < 10);
    }

    @Test
    public void verify073_frameBufferCodecDirectByteBufferRoundTrip() {
        FrameBufferCodec codec = new FrameBufferCodec();
        byte[] header = codec.packFrameHeader(1920, 1080, 7);
        int[] unpacked = codec.unpackFrameHeader(header);
        assertArrayEquals(new int[]{1920, 1080, 7}, unpacked);
    }

    @Test
    public void verify077_conflictResolverPicksNewerTimestamp() {
        SyncRecord older = new SyncRecord("r-77", 100L, Collections.emptyList());
        SyncRecord newer = new SyncRecord("r-77", 500L, Collections.emptyList());
        SyncRecord winner = new ConflictResolver().resolveByTimestamp(older, newer);
        assertEquals(500L, winner.getUpdatedAt());
    }

    @Test
    public void verify078_deltaMergerRollbackOnBatchFailureAtomic() throws Exception {
        DeltaMerger merger = new DeltaMerger();
        merger.applyBatchWithRollback(Collections.singletonList(new AbstractMap.SimpleEntry<>("k0", "initial")));
        List<Map.Entry<String, String>> badBatch = Arrays.asList(
                new AbstractMap.SimpleEntry<>("k1", "partial-1"),
                new AbstractMap.SimpleEntry<>("k2", "partial-2"),
                new AbstractMap.SimpleEntry<>("", "invalid-key")
        );
        try {
            merger.applyBatchWithRollback(badBatch);
            fail("Expected IllegalArgumentException on invalid op");
        } catch (IllegalArgumentException expected) {
            // Expected validation rejection
        }
        Map<String, String> state = merger.snapshotState();
        assertEquals(1, state.size());
        assertFalse("Dirty partial state leaked after failed batch", state.containsKey("k1"));
    }

    @Test
    public void verify079_rateLimiterRejectedOversizedBurstPreservesTokens() {
        RateLimiter limiter = new RateLimiter(100L, 5);
        assertFalse(limiter.tryAcquire(10)); // Rejected oversized burst
        assertEquals(5, limiter.getAvailableTokens());
        assertTrue(limiter.tryAcquire(3));
    }

    @Test
    public void verify080_syncJournalRecoverSkipsMalformedLinesAndPreservesValid() throws Exception {
        SyncJournal journal = new SyncJournal("j-80");
        List<String> lines = Arrays.asList("k1:v1", "MALFORMED_LINE", "k2:v2", "k3:v3");
        int count = journal.recoverLines(lines);
        assertEquals(3, count);
        assertTrue(journal.snapshot().contains("k3=v3"));
    }

    @Test
    public void verify081_telemetryFrameParserHandlesUnsigned16BitPayloadLength() {
        TelemetryFrameParser parser = new TelemetryFrameParser();
        byte[] payload = new byte[180];
        for (int i = 0; i < payload.length; i++) {
            payload[i] = (byte) (i & 0x7F);
        }
        byte[] frame = parser.buildSignedFrame(payload);
        byte[] decoded = parser.parseSignedFrame(frame);
        assertArrayEquals(payload, decoded);
    }

    @Test
    public void verify082_queryFilterParserHandlesTrailingEscapeInQuotedValue() {
        QueryFilterParser parser = new QueryFilterParser();
        Map<String, String> compiled = parser.compileFilter("v1:tag=\"rock\\\"");
        assertEquals("rock\\", compiled.get("tag"));
    }

    @Test
    public void verify083_routeShardRouterHandlesMinValueHashCode() {
        RouteShardRouter router = new RouteShardRouter();
        String routeKey = "route/fsosasby";
        assertEquals(Integer.MIN_VALUE, routeKey.hashCode());
        String shard = router.selectShard(routeKey, 7);
        assertTrue(shard.startsWith("shard-"));
    }

    @Test
    public void verify084_binaryPatchApplierRejectsSignedOverflowWindow() {
        BinaryPatchApplier applier = new BinaryPatchApplier();
        try {
            applier.extractWindow(new byte[16], 12, Integer.MAX_VALUE);
            fail("Expected IllegalArgumentException for overflowing window");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("bounds"));
        }
    }

    @Test
    public void verify085_rollingTelemetryRingWrapsPastCapacity32() {
        RollingTelemetryRing ring = new RollingTelemetryRing();
        for (int i = 1; i <= 40; i++) {
            ring.recordSample("cpu_ms", i);
        }
        assertEquals(40, ring.getTotalRecorded());
        assertEquals(40L, ring.getLatestSample());
    }

    @Test
    public void verify086_sessionTokenManagerPreservesActiveTokenPastFourthRotation() {
        SessionTokenManager manager = new SessionTokenManager();
        String tok = manager.beginSession("driver_01");
        for (int i = 0; i < 5; i++) {
            tok = manager.rotateSession(tok);
        }
        assertEquals("driver_01", manager.getActiveUser());
        assertEquals(6, manager.getGeneration());
    }

    @Test
    public void verify087_journalSegmentStoreContinuesWritingPastSegmentRollover() throws Exception {
        File dir = tmp.newFolder("seg-store-87");
        try (JournalSegmentStore store = new JournalSegmentStore(dir)) {
            for (int i = 1; i <= 20; i++) {
                assertEquals(i, store.appendAndRollover("k" + i, "val-" + i));
            }
            assertEquals(20, store.getTotalWritten());
            assertTrue(store.getSegmentIndex() >= 1);
        }
    }

    @Test
    public void verify088_telemetryTraceBufferEvictsSecondaryPayloadIndex() {
        TelemetryTraceBuffer buffer = new TelemetryTraceBuffer(16);
        for (int i = 0; i < 80; i++) {
            buffer.recordSpan("span-" + i, new byte[64]);
        }
        assertEquals(16, buffer.getVisibleSpanCount());
        assertTrue("Secondary payload index leaked entries: " + buffer.getRetainedPayloadCount(),
                buffer.getRetainedPayloadCount() <= 16);
    }

    @Test
    public void verify089_playlistExportCoordinatorSupportsStringBitratePreset() {
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(new MediaTrack("t-89", "Night Drive", "Atlas", 180_000L));
        PreferenceStore prefs = new PreferenceStore();
        prefs.putSetting(PlaylistExportCoordinator.KEY_EXPORT_BITRATE, "high");
        String summary = new PlaylistExportCoordinator().buildExportSummary(pm, prefs);
        assertEquals("tracks=1;bitrate=256kbps", summary);
    }

    @Test
    public void verify090_profileSyncBridgeHandlesUpdateWithNullBackupEmail() {
        SyncJournal journal = new SyncJournal("j-90");
        UserProfile initial = new UserProfile("u-90", "Alex", new ContactInfo("alex@hub.local", "old@hub.local"));
        UserProfile updated = new UserProfile("u-90", "Alex", new ContactInfo("alex@hub.local", null));
        ProfileSyncBridge bridge = new ProfileSyncBridge();
        bridge.syncProfileToJournal(initial, journal);
        String updateLine = bridge.syncProfileToJournal(updated, journal);
        assertTrue(updateLine.contains("update:alex@hub.local:none"));
    }

    @Test
    public void verify091_cacheSnapshotRestorerHandlesEmptyV2SnapshotBody() {
        SnapshotBuffer buffer = new SnapshotBuffer();
        buffer.openMetadataOnly("snap-91");
        buffer.loadPayload("v2:header");
        MemoryLruCache cache = new MemoryLruCache(8);
        int restored = new CacheSnapshotRestorer().restoreEncodedSnapshot(buffer, cache, "");
        assertEquals(0, restored);
        assertEquals(0, cache.size());
    }

    @Test
    public void verify092_transactionalConfigMigratorRollsBackOnProtectedSystemKey() {
        PreferenceStore store = new PreferenceStore();
        store.putSetting("user.theme", "light");
        Map<String, Object> batch = new LinkedHashMap<>();
        batch.put("user.theme", "dark");
        batch.put("user.locale", "zh_CN");
        batch.put("system.readonly", Boolean.TRUE);
        try {
            new TransactionalConfigMigrator().migrateBatch(store, batch);
            fail("Expected SecurityException for protected system key");
        } catch (SecurityException expected) {
            assertTrue(expected.getMessage().contains("system."));
        }
        assertEquals("light", store.createSnapshot().get("user.theme"));
        assertFalse("Dirty partial key leaked after failed migration", store.containsKey("user.locale"));
    }

    @Test
    public void verify093_asyncCacheWarmerHandlesConcurrentBatchWithoutCme() {
        MemoryLruCache cache = new MemoryLruCache(64);
        List<String> keys = new ArrayList<>();
        for (int i = 0; i < 24; i++) {
            keys.add("warm-key-" + i);
        }
        int warmed = new AsyncCacheWarmer().warmKeysConcurrently(cache, keys);
        assertEquals(24, warmed);
    }

    @Test
    public void verify094_eventBusDispatcherAllowsSelfUnsubscribeDuringPublish() {
        EventBusDispatcher bus = new EventBusDispatcher();
        final int[] hits = {0};
        EventBusDispatcher.EventListener oneShot = new EventBusDispatcher.EventListener() {
            @Override
            public void onEvent(String topic, String payload) {
                hits[0]++;
                bus.unsubscribe(topic, this);
            }
        };
        bus.subscribe("sync.done", oneShot);
        bus.subscribe("sync.done", (topic, payload) -> hits[0]++);
        bus.subscribe("sync.done", (topic, payload) -> hits[0]++);
        int delivered = bus.publish("sync.done", "ok");
        assertEquals(3, delivered);
        assertEquals(3, hits[0]);
        assertEquals(2, bus.subscriberCount("sync.done"));
    }

    @Test
    public void verify095_configAliasResolverDetectsMultiHopCycle() {
        ConfigAliasResolver resolver = new ConfigAliasResolver();
        resolver.defineAlias("a", "b");
        resolver.defineAlias("b", "c");
        resolver.defineAlias("c", "a");
        try {
            resolver.resolveAlias("a");
            fail("Expected IllegalStateException for multi-hop alias cycle");
        } catch (IllegalStateException expected) {
            assertTrue(expected.getMessage().toLowerCase(Locale.ROOT).contains("cycl"));
        }
    }

    @Test
    public void verify096_rateWindowCounterEnforcesStrictLimitUnderConcurrency() throws Exception {
        final int limit = 2;
        final int threads = 8;
        final int rounds = 80;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        try {
            for (int r = 0; r < rounds; r++) {
                RateWindowCounter counter = new RateWindowCounter(limit);
                java.util.concurrent.atomic.AtomicInteger arrived = new java.util.concurrent.atomic.AtomicInteger(0);
                List<Future<?>> futures = new ArrayList<>();
                for (int t = 0; t < threads; t++) {
                    futures.add(pool.submit(() -> {
                        arrived.incrementAndGet();
                        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
                        while (arrived.get() < threads && System.nanoTime() < deadline) {
                            // Spin so all worker threads are actively scheduled on cores together
                        }
                        for (int i = 0; i < 4; i++) {
                            counter.tryAdmit();
                        }
                    }));
                }
                for (Future<?> f : futures) {
                    f.get(5, TimeUnit.SECONDS);
                }
                assertTrue("Rate window limit overshot on round " + r + ": admitted=" + counter.getAdmittedCount(),
                        counter.getAdmittedCount() <= limit);
            }
        } finally {
            pool.shutdownNow();
        }
    }
}
