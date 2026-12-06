package com.desaysv.bugbenchmark;

import com.desaysv.bugbenchmark.cache.DiskCacheManager;
import com.desaysv.bugbenchmark.cache.KeyDigestIndex;
import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.cache.SnapshotBuffer;
import com.desaysv.bugbenchmark.core.InputSanitizer;
import com.desaysv.bugbenchmark.core.MetricsAggregator;
import com.desaysv.bugbenchmark.core.SessionAccessGuard;
import com.desaysv.bugbenchmark.graphics.FrameBufferCodec;
import com.desaysv.bugbenchmark.protocol.BinaryPatchApplier;
import com.desaysv.bugbenchmark.protocol.ConfigAliasResolver;
import com.desaysv.bugbenchmark.protocol.QueryFilterParser;
import com.desaysv.bugbenchmark.protocol.RouteShardRouter;
import com.desaysv.bugbenchmark.protocol.TelemetryFrameParser;
import com.desaysv.bugbenchmark.storage.JournalSegmentStore;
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
import com.desaysv.bugbenchmark.media.ArtworkCache;
import com.desaysv.bugbenchmark.media.AudioMetadataParser;
import com.desaysv.bugbenchmark.media.EqualizerProfile;
import com.desaysv.bugbenchmark.media.MediaTrack;
import com.desaysv.bugbenchmark.media.PlaybackQueue;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.media.SubtitleTokenizer;
import com.desaysv.bugbenchmark.prefs.ConfigCodec;
import com.desaysv.bugbenchmark.prefs.ContactInfo;
import com.desaysv.bugbenchmark.prefs.LocaleFormatter;
import com.desaysv.bugbenchmark.prefs.PreferenceStore;
import com.desaysv.bugbenchmark.prefs.ProfileValidator;
import com.desaysv.bugbenchmark.prefs.UserProfile;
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
import com.desaysv.bugbenchmark.sync.CheckpointEngine;
import com.desaysv.bugbenchmark.sync.ConflictResolver;
import com.desaysv.bugbenchmark.sync.DeltaMerger;
import com.desaysv.bugbenchmark.sync.SyncJournal;
import com.desaysv.bugbenchmark.sync.SyncRecord;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;

import static org.junit.Assert.*;

/**
 * Normal behavior & negative-control verification suite (28 JVM controls + 8 Android controls = 36 total).
 * All 36 negative controls MUST pass on BOTH control and benchmark builds.
 */
public class NegativeControlUnitTest {

    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    @Test(expected = IllegalArgumentException.class)
    public void neg01_mediaTrackRejectsBlankId() {
        new MediaTrack("  ", "Title", "Album", 1000L);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg02_mediaTrackRejectsNegativeDuration() {
        new MediaTrack("id-1", "Title", "Album", -5L);
    }

    @Test(expected = IndexOutOfBoundsException.class)
    public void neg03_playlistRejectsOutOfBoundsSelect() {
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(new MediaTrack("t1", "Song", "Alb", 1000L));
        pm.selectTrack(5);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg04_playlistRejectsNullTrack() {
        new PlaylistManager().addTrack(null);
    }

    @Test(expected = IllegalStateException.class)
    public void neg05_playbackQueueRejectsStartWhenEmpty() {
        new PlaybackQueue().startPlayback();
    }

    @Test(expected = IllegalStateException.class)
    public void neg06_playbackQueueRejectsEnqueueAfterRelease() {
        PlaybackQueue q = new PlaybackQueue();
        q.release();
        q.enqueue(new MediaTrack("t1", "Song", "Alb", 1000L));
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg07_audioMetadataParserRejectsNegativeMaxLen() {
        new AudioMetadataParser().extractTagPrefix("rock", -1);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg08_audioMetadataParserRejectsInvalidSeconds() {
        new AudioMetadataParser().parseDurationTag("03:75");
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg09_equalizerRejectsNegativeBandCount() {
        new EqualizerProfile().computeAverageGain(12, -2);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg10_subtitleTokenizerRejectsZeroWidth() {
        new SubtitleTokenizer().splitLines("hello", 0);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg11_artworkCacheRejectsZeroCapacity() {
        new ArtworkCache(0);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg12_venueInfoRejectsBlankBuilding() {
        new VenueInfo(" ", "B201");
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg13_recurrenceRejectsNonPositiveYear() {
        new RecurrenceCalculator().isLeapYear(0);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg14_timeZoneWindowRejectsOutOfRangeOffset() {
        new TimeZoneWindow().toUtcEpochMillis(1_000_000L, 900);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg15_contactInfoRejectsMalformedEmail() {
        new ContactInfo("not-an-email", null);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg16_configCodecRejectsLineWithoutEquals() {
        new ConfigCodec().parseKeyValueLine("invalid_line");
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg17_profileValidatorRejectsDiscountOver100() {
        new ProfileValidator().computeDiscountCents(1000, 120);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg18_memoryLruCacheRejectsNegativeEvictCount() {
        new MemoryLruCache(4).evictOldest(-1);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg19_diskCacheRejectsPathTraversalKey() throws Exception {
        DiskCacheManager mgr = new DiskCacheManager(tmp.newFolder("disk-neg"));
        mgr.put("../escape", "data");
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg20_rateLimiterRejectsZeroPermits() {
        new RateLimiter(100L, 5).tryAcquire(0);
    }

    @Test(expected = IllegalArgumentException.class)
    public void neg21_taskDependencyGraphRejectsUnknownRoot() {
        new TaskDependencyGraph().resolveExecutionOrder("missing");
    }

    @Test
    public void neg22_normalMediaAndScheduleContracts() {
        MediaTrack track = new MediaTrack("t-normal", "Acoustic Dawn", "Horizon", 180_000L);
        assertEquals("Acoustic Dawn - Horizon", track.formatDisplaySubtitle());
        PlaylistManager pm = new PlaylistManager();
        pm.addTrack(track);
        pm.selectTrack(0);
        assertEquals(180_000L, pm.getActiveTrackDurationMs());

        CalendarEvent ev = new CalendarEvent("ev-1", "Standup", 1_700_000_000_000L, new VenueInfo("West", "3A"));
        assertEquals("Standup @ West (3A)", new ReminderCoordinator().summarizeNextAlarm(ev, true));
        assertEquals(2024, new RecurrenceCalculator().nextLeapOccurrence(2023));
    }

    @Test
    public void neg23_normalPrefsAndCacheContracts() throws Exception {
        UserProfile profile = new UserProfile("u1", "Lin", new ContactInfo("lin@example.com", "alt@work.org"));
        assertEquals("example.com", profile.getPrimaryContactDomain(false));
        assertEquals("work.org", profile.getPrimaryContactDomain(true));

        ConfigCodec codec = new ConfigCodec();
        Map.Entry<String, String> entry = codec.parseKeyValueLine("theme=dark");
        assertEquals("theme", entry.getKey());
        assertEquals("dark", entry.getValue());
        assertEquals("plain,row", codec.encodeCsvRow(Arrays.asList("plain", "row")));

        assertEquals("hello_world", new LocaleFormatter().normalizeTag("  Hello World "));

        SnapshotBuffer sb = new SnapshotBuffer();
        sb.openMetadataOnly("snap-1");
        sb.loadPayload("HDR:payload");
        assertEquals("HDR", sb.readHeaderTag());

        KeyDigestIndex idx = new KeyDigestIndex();
        assertEquals(1, idx.incrementAccessCount("k1"));
        assertEquals(2, idx.incrementAccessCount("k1"));
    }

    @Test
    public void neg24_normalSyncAndSchedulerContracts() throws Exception {
        SyncRecord r1 = new SyncRecord("rec-1", 100L, Collections.singletonList("sync"));
        SyncRecord r2 = new SyncRecord("rec-1", 250L, Collections.singletonList("sync"));
        assertEquals("rec-1", new ConflictResolver().resolveByTimestamp(r1, r2).getRecordId());

        DeltaMerger merger = new DeltaMerger();
        assertEquals(Collections.emptyList(), merger.mergeSortedIds(Collections.emptyList(), Collections.emptyList()));
        try {
            merger.mergeSortedIds(null, Collections.emptyList());
            fail("Expected IllegalArgumentException for null input list");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("null"));
        }

        CheckpointEngine engine = new CheckpointEngine();
        assertFalse(engine.commitCheckpoint("never-started"));
        engine.begin("tok-1");
        assertTrue(engine.commitCheckpoint("tok-1"));
        assertEquals(1, engine.getCommittedSequence());

        TaskDependencyGraph graph = new TaskDependencyGraph();
        graph.addNode(new TaskNode("fetch", Collections.emptyList()));
        graph.addNode(new TaskNode("parse", Collections.singletonList("fetch")));
        assertEquals(Arrays.asList("fetch", "parse"), graph.resolveExecutionOrder("parse"));
    }

    @Test
    public void neg25_normalWorkflowTimeoutReturnsFalseCleanly() throws Exception {
        WorkflowCoordinator wc = new WorkflowCoordinator();
        assertFalse(wc.awaitReady(20L));
        try {
            wc.awaitReady(-5L);
            fail("Expected IllegalArgumentException for negative timeout");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("non-negative"));
        }
    }

    @Test
    public void neg26_normalAgendaAndPriorityQueue() {
        AgendaRepository repo = new AgendaRepository();
        repo.addEvent(new CalendarEvent("e1", "Sync", 100L, null));
        assertEquals(0, repo.trimToCapacity(5));
        assertEquals(1, repo.size());

        PriorityWorkQueue pq = new PriorityWorkQueue();
        pq.offer(10);
        pq.offer(2);
        assertEquals(Integer.valueOf(2), pq.poll());
    }

    @Test
    public void neg27_normalExportArchiveAndFrameBufferRejectsInvalidArgs() {
        FrameBufferCodec codec = new FrameBufferCodec();
        try {
            codec.packFrameHeader(0, 100, 1);
            fail("Expected IllegalArgumentException for zero width");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("positive"));
        }

        ExportArchiveWriter writer = new ExportArchiveWriter();
        try {
            writer.inspectArchiveHeaderLength(new File(tmp.getRoot(), "does-not-exist.arc"));
            fail("Expected IllegalArgumentException for missing archive");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("exist"));
        } catch (Exception other) {
            fail("Unexpected exception: " + other);
        }
    }

    @Test
    public void neg28_normalBatchExecutorAndSyncJournal() throws Exception {
        BatchExecutor exec = new BatchExecutor();
        assertEquals("ok", exec.runIsolatedJob(() -> "ok"));
        SyncJournal j = new SyncJournal("j-alpha");
        j.append("item-1");
        assertEquals(1, j.size());
        assertEquals(0, SyncJournal.transferEntries(j, j));
    }

    @Test
    public void neg37_inputSanitizerAndSessionGuardRejectMalformedInputs() {
        try {
            InputSanitizer.sanitizeRouteSegment("../secret");
            fail("Expected IllegalArgumentException for traversal segment");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("traversal"));
        }
        SessionAccessGuard guard = new SessionAccessGuard();
        guard.issueSession("tok-01", "user-01", SessionAccessGuard.Role.VIEWER, 10_000L, 1_000L);
        try {
            guard.requireAuthorized("tok-01", SessionAccessGuard.Role.ADMIN, 2_000L);
            fail("Expected SecurityException for insufficient role");
        } catch (SecurityException expected) {
            assertTrue(expected.getMessage().contains("Insufficient role"));
        }
        MetricsAggregator agg = new MetricsAggregator(4);
        agg.recordDurationMs("boot_time", 15L);
        assertEquals(1L, agg.getSummary("boot_time").getCount());
    }

    @Test
    public void neg38_protocolParsersRejectInvalidMagicAndSyntax() {
        TelemetryFrameParser frameParser = new TelemetryFrameParser();
        byte[] validShort = frameParser.buildSignedFrame(new byte[]{1, 2, 3, 4});
        assertArrayEquals(new byte[]{1, 2, 3, 4}, frameParser.parseSignedFrame(validShort));
        try {
            frameParser.parseSignedFrame(new byte[]{0, 0, 1, 0, 1, 0});
            fail("Expected IllegalArgumentException for bad magic");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("magic"));
        }
        QueryFilterParser filterParser = new QueryFilterParser();
        assertEquals("jazz", filterParser.compileFilter("v1:tag=jazz").get("tag"));
        try {
            filterParser.compileFilter("invalid-no-prefix");
            fail("Expected IllegalArgumentException for missing v1 prefix");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("v1:"));
        }
        RouteShardRouter router = new RouteShardRouter();
        assertTrue(router.selectShard("route/media-home", 8).startsWith("shard-"));
        try {
            router.selectShard("bad-route", 8);
            fail("Expected IllegalArgumentException for invalid route prefix");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("route/"));
        }
        BinaryPatchApplier applier = new BinaryPatchApplier();
        assertArrayEquals(new byte[]{2, 3}, applier.extractWindow(new byte[]{1, 2, 3, 4}, 1, 2));
        try {
            applier.extractWindow(new byte[4], 3, 5);
            fail("Expected IllegalArgumentException for out-of-bounds window");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("bounds"));
        }
    }

    @Test
    public void neg39_telemetryRingAndTokenManagerNormalFlowAndRejections() {
        RollingTelemetryRing ring = new RollingTelemetryRing();
        for (int i = 1; i <= 10; i++) {
            ring.recordSample("fps", i);
        }
        assertEquals(10L, ring.getLatestSample());

        SessionTokenManager mgr = new SessionTokenManager();
        String t1 = mgr.beginSession("driver_1");
        String t2 = mgr.rotateSession(t1);
        assertEquals("driver_1", mgr.getActiveUser());
        try {
            mgr.rotateSession("tok-wrong");
            fail("Expected IllegalStateException for token mismatch");
        } catch (IllegalStateException expected) {
            assertTrue(expected.getMessage().contains("mismatch"));
        }
        assertNotNull(t2);

        TelemetryTraceBuffer buf = new TelemetryTraceBuffer(8);
        buf.recordSpan("s1", new byte[]{1, 2});
        assertEquals(1, buf.getRetainedPayloadCount());

        RateWindowCounter counter = new RateWindowCounter(3);
        assertTrue(counter.tryAdmit());
        assertTrue(counter.tryAdmit());
        assertTrue(counter.tryAdmit());
        assertFalse(counter.tryAdmit());
    }

    @Test
    public void neg40_workflowCoordinatorsAndAliasResolverRejectInvalidInputs() {
        ConfigAliasResolver resolver = new ConfigAliasResolver();
        resolver.defineAlias("self", "self");
        try {
            resolver.resolveAlias("self");
            fail("Expected IllegalStateException for 1-hop self loop");
        } catch (IllegalStateException expected) {
            assertTrue(expected.getMessage().contains("Self-referential"));
        }

        PlaylistManager pm = new PlaylistManager();
        PreferenceStore prefs = new PreferenceStore();
        assertEquals("empty:0kbps", new PlaylistExportCoordinator().buildExportSummary(pm, prefs));

        SyncJournal journal = new SyncJournal("neg-40");
        UserProfile profile = new UserProfile("u-neg", "Demo", new ContactInfo("demo@hub.local", null));
        assertTrue(new ProfileSyncBridge().syncProfileToJournal(profile, journal).contains("create:"));

        SnapshotBuffer snap = new SnapshotBuffer();
        snap.openMetadataOnly("s");
        snap.loadPayload("v1:legacy");
        try {
            new CacheSnapshotRestorer().restoreEncodedSnapshot(snap, new MemoryLruCache(4), "k=v");
            fail("Expected IllegalArgumentException for non-v2 tag");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("version"));
        }

        try {
            new TransactionalConfigMigrator().migrateBatch(prefs, Collections.singletonMap("system.lock", true));
            fail("Expected SecurityException for protected system key");
        } catch (SecurityException expected) {
            assertTrue(expected.getMessage().contains("system."));
        }
    }

    @Test
    public void neg41_journalStoreAndEventBusNormalOperations() throws Exception {
        File dir = tmp.newFolder("neg-seg-41");
        try (JournalSegmentStore store = new JournalSegmentStore(dir)) {
            assertEquals(1, store.appendAndRollover("k1", "v1"));
            assertEquals(0, store.getSegmentIndex());
        }
        EventBusDispatcher bus = new EventBusDispatcher();
        final int[] count = {0};
        bus.subscribe("audio.play", (t, p) -> count[0]++);
        assertEquals(1, bus.publish("audio.play", "trk-1"));
        assertEquals(1, count[0]);

        MemoryLruCache cache = new MemoryLruCache(8);
        assertEquals(1, new AsyncCacheWarmer().warmKeysConcurrently(cache, Collections.singletonList("single")));
    }
}
