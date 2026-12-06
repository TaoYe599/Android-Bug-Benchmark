package com.desaysv.bugbenchmark;

import android.content.Context;
import android.os.Bundle;
import android.os.Parcel;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.desaysv.bugbenchmark.cache.KeyDigestIndex;
import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.diag.DiagRecorder;
import com.desaysv.bugbenchmark.graphics.PacketMarshaller;
import com.desaysv.bugbenchmark.media.ArtworkCache;
import com.desaysv.bugbenchmark.media.MediaTrack;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.platform.MediaDetailActivity;
import com.desaysv.bugbenchmark.platform.TransferPacket;
import com.desaysv.bugbenchmark.prefs.ConfigCodec;
import com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph;
import com.desaysv.bugbenchmark.scheduler.TaskNode;
import com.desaysv.bugbenchmark.storage.HubDatabaseHelper;
import com.desaysv.bugbenchmark.storage.NoteLedgerDao;
import com.desaysv.bugbenchmark.storage.NoteRecord;
import com.desaysv.bugbenchmark.storage.TransactionManager;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.junit.Assert.*;

/** Diagnostic-only tests; never compiled into benchmark/control instrumentation APKs. */
@RunWith(AndroidJUnit4.class)
public class DiagnosticObservabilityTest {
    private static final String[] PROBE_IDS = {
            "ABB-REG-001", "ABB-REG-002", "ABB-REG-009", "ABB-REG-012",
            "ABB-REG-018", "ABB-REG-022", "ABB-REG-033", "ABB-REG-044",
            "ABB-REG-051", "ABB-REG-056", "ABB-REG-062", "ABB-REG-068",
            "ABB-REG-069", "ABB-REG-075"
    };

    @After
    public void closeSession() {
        DiagRecorder.endSession();
        DiagRecorder.reset();
    }

    @Test
    public void normalPathsOnlyReachAllReviewedProbes() throws Exception {
        File log = newLog();
        DiagRecorder.startSession(log);
        MediaTrack track = new MediaTrack("ok", "Title", "Album", 1000L);
        assertEquals("Title - Album", track.formatDisplaySubtitle());

        PlaylistManager playlist = new PlaylistManager();
        playlist.addTrack(new MediaTrack("one", "One", "Album", 10L));
        playlist.addTrack(new MediaTrack("two", "Two", "Album", 20L));
        playlist.selectTrack(0);
        assertEquals(10L, playlist.getActiveTrackDurationMs());
        assertEquals(1, playlist.getTrackSlice(0, 0).size());
        assertEquals(30L, playlist.totalDurationMillis());

        MemoryLruCache cache = new MemoryLruCache(2);
        cache.put("a", "A");
        assertEquals(0, cache.evictOldest(0));
        assertEquals("Lin", new ConfigCodec().decodeJsonNickname("{\"nickname\":\"Lin\"}", "Guest"));

        TaskDependencyGraph graph = new TaskDependencyGraph();
        graph.addNode(new TaskNode("root", Collections.singletonList("dep")));
        graph.addNode(new TaskNode("dep", Collections.emptyList()));
        assertEquals(Arrays.asList("dep", "root"), graph.resolveExecutionOrder("root"));
        assertEquals(1, new KeyDigestIndex().incrementAccessCount("key"));

        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(MediaDetailActivity.class)) {
            scenario.onActivity(DiagnosticObservabilityTest::saveState);
        }
        TransferPacket equalFields = roundTrip(new TransferPacket("equal", 7, 7));
        assertEquals(7, equalFields.getPriority());
        assertEquals(7, equalFields.getChecksum());

        ArtworkCache artwork = new ArtworkCache(2);
        artwork.cacheThumbnail("a", new byte[1]);
        artwork.cacheThumbnail("b", new byte[1]);
        assertEquals(2, artwork.size());

        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "diag_normal.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            assertEquals(0, new TransactionManager(helper).transferNoteBatch(Collections.emptyList()));
            assertEquals(0, dao.countNotesByTag("none"));
            assertNotNull(new PacketMarshaller().roundTripPayload(new byte[0]));
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }

        assertEquals(new java.util.HashSet<>(Arrays.asList(PROBE_IDS)), DiagRecorder.getReachedIds());
        assertTrue("Normal inputs must not trigger: " + DiagRecorder.getTriggeredIds(),
                DiagRecorder.getTriggeredIds().isEmpty());
        DiagRecorder.endSession();
        assertMetadata(log);
    }

    @Test
    public void defectPathsTriggerOnlyVerifiedErrorStates() throws Exception {
        File log = newLog();
        DiagRecorder.startSession(log);
        expectNullPointer(() -> new MediaTrack("null", "Title", null, 1L).formatDisplaySubtitle());
        expectNullPointer(() -> new PlaylistManager().getActiveTrackDurationMs());

        PlaylistManager playlist = new PlaylistManager();
        playlist.addTrack(track("one", 1_500_000_000L));
        playlist.addTrack(track("two", 1_500_000_000L));
        expectIndexOutOfBounds(() -> playlist.getTrackSlice(0, 2));
        assertTrue(playlist.totalDurationMillis() < 0L);

        MemoryLruCache cache = new MemoryLruCache(2);
        cache.put("a", "A");
        cache.evictOldest(1);
        assertEquals("null", new ConfigCodec().decodeJsonNickname("{\"nickname\":null}", "Guest"));

        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(MediaDetailActivity.class)) {
            scenario.onActivity(activity -> {
                activity.selectTrackId("selected");
                saveState(activity);
            });
        }
        TransferPacket swapped = roundTrip(new TransferPacket("swap", 3, 99));
        assertEquals(99, swapped.getPriority());
        assertEquals(3, swapped.getChecksum());

        ArtworkCache artwork = new ArtworkCache(2);
        artwork.cacheThumbnail("a", new byte[1]);
        artwork.cacheThumbnail("b", new byte[1]);
        artwork.cacheThumbnail("c", new byte[1]);
        assertEquals(3, artwork.size());

        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "diag_defect.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            assertEquals(1, new TransactionManager(helper).transferNoteBatch(
                    Collections.singletonList(new NoteRecord("key", "tag", "body", 1L))));
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            assertEquals(0, dao.countNotesByTag("tag"));
            for (int i = 0; i < 3; i++) {
                assertEquals(0, dao.countNotesByTag("tag"));
            }
            assertNotNull(new PacketMarshaller().roundTripPayload(new byte[]{1, 2, 3}));
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }

        assertEquals(new java.util.HashSet<>(Arrays.asList(
                "ABB-REG-001", "ABB-REG-002", "ABB-REG-009", "ABB-REG-018",
                "ABB-REG-022", "ABB-REG-051", "ABB-REG-056", "ABB-REG-068")),
                DiagRecorder.getTriggeredIds());
        for (String reachOnly : Arrays.asList("ABB-REG-012", "ABB-REG-033", "ABB-REG-044",
                "ABB-REG-062", "ABB-REG-069", "ABB-REG-075")) {
            assertFalse(reachOnly, DiagRecorder.getTriggeredIds().contains(reachOnly));
        }
        DiagRecorder.endSession();
        assertMetadata(log);
    }

    @Test
    public void ioFailureIsExplicitlyUnknown() throws Exception {
        File invalid = File.createTempFile("diag-invalid-", ".jsonl", InstrumentationRegistry
                .getInstrumentation().getTargetContext().getCacheDir());
        assertTrue(invalid.delete());
        assertTrue(invalid.mkdir());
        DiagRecorder.startSession(invalid);
        DiagRecorder.reach("ABB-REG-001");
        DiagRecorder.endSession();
        assertTrue(DiagRecorder.hasIoError());
        assertFalse(DiagRecorder.hasSessionEnd());
        boolean sawUnknown = false;
        for (String line : DiagRecorder.snapshotJsonLines()) {
            JSONObject event = new JSONObject(line);
            if ("IO_ERROR".equals(event.getString("event_type"))) {
                assertEquals("UNKNOWN", event.getString("observability"));
                sawUnknown = true;
            }
        }
        assertTrue(sawUnknown);
        assertTrue(new File(invalid.getParentFile(), invalid.getName() + ".io-error.jsonl").exists());
        assertTrue(invalid.delete());
    }

    @Test
    public void incompleteSessionIsUnknownUntilEndAndResetClearsState() throws Exception {
        File log = newLog();
        DiagRecorder.startSession(log);
        String runId = DiagRecorder.getRunId();
        assertNotNull(runId);
        assertTrue(DiagRecorder.isSessionActive());
        assertFalse(DiagRecorder.hasSessionEnd());
        DiagRecorder.reach("ABB-REG-001");
        String unfinished = new String(Files.readAllBytes(log.toPath()), StandardCharsets.UTF_8);
        assertFalse(unfinished.contains("SESSION_END"));
        assertFalse(DiagRecorder.hasSessionEnd());

        DiagRecorder.endSession();
        assertFalse(DiagRecorder.isSessionActive());
        assertTrue(DiagRecorder.hasSessionEnd());
        assertMetadata(log);
        String firstRun = DiagRecorder.getRunId();
        DiagRecorder.reset();
        assertNull(DiagRecorder.getOutputFile());
        assertNull(DiagRecorder.getRunId());
        assertEquals(0, DiagRecorder.getSequence());
        assertTrue(DiagRecorder.snapshotJsonLines().isEmpty());
        assertTrue(DiagRecorder.getReachedIds().isEmpty());
        assertTrue(DiagRecorder.getTriggeredIds().isEmpty());
        assertFalse(DiagRecorder.hasIoError());
        assertFalse(DiagRecorder.hasSessionEnd());
        DiagRecorder.startSession(newLog());
        assertNotEquals(firstRun, DiagRecorder.getRunId());
        DiagRecorder.endSession();
    }

    private static void saveState(MediaDetailActivity activity) {
        try {
            Method method = MediaDetailActivity.class.getDeclaredMethod("onSaveInstanceState", Bundle.class);
            method.setAccessible(true);
            method.invoke(activity, new Bundle());
        } catch (ReflectiveOperationException failure) {
            throw new RuntimeException(failure);
        }
    }

    private static File newLog() throws Exception {
        return File.createTempFile("diag-observe-", ".jsonl", InstrumentationRegistry
                .getInstrumentation().getTargetContext().getCacheDir());
    }

    private static MediaTrack track(String id, long duration) {
        return new MediaTrack(id, id, "Album", duration);
    }

    private static TransferPacket roundTrip(TransferPacket packet) {
        Parcel parcel = Parcel.obtain();
        try {
            packet.writeToParcel(parcel, 0);
            parcel.setDataPosition(0);
            return TransferPacket.CREATOR.createFromParcel(parcel);
        } finally {
            parcel.recycle();
        }
    }

    private static void expectNullPointer(Runnable action) {
        try {
            action.run();
            fail("Expected NullPointerException");
        } catch (NullPointerException expected) {
            // Expected business failure.
        }
    }

    private static void expectIndexOutOfBounds(Runnable action) {
        try {
            action.run();
            fail("Expected IndexOutOfBoundsException");
        } catch (IndexOutOfBoundsException expected) {
            // Expected business failure.
        }
    }

    private static void expectConcurrentModification(Runnable action) {
        try {
            action.run();
            fail("Expected ConcurrentModificationException");
        } catch (java.util.ConcurrentModificationException expected) {
            // Expected business failure.
        }
    }

    private static void assertMetadata(File log) throws Exception {
        List<String> lines = Files.readAllLines(log.toPath(), StandardCharsets.UTF_8);
        assertFalse(lines.isEmpty());
        JSONObject first = new JSONObject(lines.get(0));
        String runId = first.getString("run_id");
        assertFalse(runId.isEmpty());
        assertTrue(first.getInt("process") > 0);
        assertTrue(first.has("ts_ms"));
        assertTrue(first.has("session_id"));
        for (int i = 0; i < lines.size(); i++) {
            JSONObject event = new JSONObject(lines.get(i));
            assertEquals(i + 1, event.getInt("sequence"));
            assertEquals(runId, event.getString("run_id"));
            assertTrue(event.has("process"));
            assertTrue(event.has("session_id"));
            assertTrue(event.has("ts_ms"));
        }
        assertEquals("SESSION_START", first.getString("event_type"));
        assertEquals("SESSION_END", new JSONObject(lines.get(lines.size() - 1)).getString("event_type"));
    }
}
