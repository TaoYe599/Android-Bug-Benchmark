package com.desaysv.bugbenchmark;

import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Parcel;
import android.os.StrictMode;
import android.widget.TextView;

import androidx.lifecycle.Lifecycle;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.desaysv.bugbenchmark.graphics.DirectCanvasBridge;
import com.desaysv.bugbenchmark.graphics.PacketMarshaller;
import com.desaysv.bugbenchmark.graphics.SharedSegmentChannel;
import com.desaysv.bugbenchmark.graphics.ThumbnailPipeline;
import com.desaysv.bugbenchmark.platform.DeepLinkDispatcher;
import com.desaysv.bugbenchmark.platform.ExportBroadcastReceiver;
import com.desaysv.bugbenchmark.platform.HubContentProvider;
import com.desaysv.bugbenchmark.platform.MainThreadInspector;
import com.desaysv.bugbenchmark.platform.MediaDetailActivity;
import com.desaysv.bugbenchmark.platform.NavigationRouter;
import com.desaysv.bugbenchmark.platform.PermissionGate;
import com.desaysv.bugbenchmark.platform.SessionBinderService;
import com.desaysv.bugbenchmark.platform.SyncForegroundService;
import com.desaysv.bugbenchmark.platform.TransferPacket;
import com.desaysv.bugbenchmark.prefs.ConfigCodec;
import com.desaysv.bugbenchmark.storage.HubDatabaseHelper;
import com.desaysv.bugbenchmark.storage.NoteLedgerDao;
import com.desaysv.bugbenchmark.storage.NoteRecord;
import com.desaysv.bugbenchmark.storage.TransactionManager;
import com.desaysv.bugbenchmark.storage.WalCheckpointStore;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

/**
 * 21 Android Framework / Real-Device contract verification tests.
 * TDD Expectation:
 * - On control flavor: 21/21 PASS (GREEN) on real device 68a077ab
 * - On benchmark flavor: 21/21 FAIL (RED) on real device 68a077ab
 */
@RunWith(AndroidJUnit4.class)
public class AndroidContractVerificationInstrumentedTest {

    private static int countOpenFds() {
        File fdDir = new File("/proc/self/fd");
        String[] list = fdDir.list();
        return list == null ? -1 : list.length;
    }

    @Test
    public void verify018_configCodecJsonNullUsesFallback() {
        String nickname = new ConfigCodec().decodeJsonNickname("{\"nickname\": null}", "Guest");
        assertEquals("Guest", nickname);
    }

    @Test
    public void verify037_mainThreadInspectorDoesNotStallUiThread() throws Exception {
        List<String> items = new ArrayList<>();
        for (int i = 0; i < 400; i++) {
            items.add("payload-item-content-" + i);
        }
        AtomicReference<Long> elapsedMs = new AtomicReference<>(-1L);
        CountDownLatch latch = new CountDownLatch(1);
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            long start = System.nanoTime();
            new MainThreadInspector().loadSummaryOnCaller(items);
            elapsedMs.set(TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start));
            latch.countDown();
        });
        assertTrue(latch.await(2, TimeUnit.SECONDS));
        assertTrue("UI thread stalled for " + elapsedMs.get() + "ms", elapsedMs.get() < 120L);
    }

    @Test
    public void verify051_mediaDetailActivityPreservesSelectedTrackOnRecreate() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(ctx, MediaDetailActivity.class);
        intent.putExtra(MediaDetailActivity.EXTRA_TRACK_ID, "trk-init");
        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(intent)) {
            scenario.onActivity(act -> act.selectTrackId("trk-rotated-51"));
            scenario.recreate();
            scenario.onActivity(act -> assertEquals("trk-rotated-51", act.getSelectedTrackId()));
        }
    }

    @Test
    public void verify052_mediaDetailActivityGuardsAsyncDeliveryAfterDestroy() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(ctx, MediaDetailActivity.class);
        AtomicReference<MediaDetailActivity> ref = new AtomicReference<>();
        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(intent)) {
            scenario.onActivity(ref::set);
            scenario.moveToState(Lifecycle.State.DESTROYED);
        }
        MediaDetailActivity destroyed = ref.get();
        assertNotNull(destroyed);
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            boolean applied = destroyed.deliverAsyncMetadata("late-summary");
            assertFalse("Async update after destroy must be ignored cleanly", applied);
        });
    }

    @Test
    public void verify053_syncForegroundServiceHandlesNullRestartIntent() {
        SyncForegroundService svc = new SyncForegroundService();
        int mode = svc.onStartCommand(null, 0, 1);
        assertEquals(SyncForegroundService.START_STICKY, mode);
        assertEquals("RESTART_RECOVERY", svc.getLastHandledAction());
    }

    @Test
    public void verify054_mediaDetailActivityDoesNotDuplicateObserversAcrossResumeCycles() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(ctx, MediaDetailActivity.class);
        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(intent)) {
            scenario.moveToState(Lifecycle.State.STARTED);
            scenario.moveToState(Lifecycle.State.RESUMED);
            scenario.moveToState(Lifecycle.State.STARTED);
            scenario.moveToState(Lifecycle.State.RESUMED);
            scenario.onActivity(act -> {
                assertEquals(1, act.getRegisteredObserverCount());
                act.notifyStatusEvent("sync-ok");
                assertEquals(1, act.getObservedEventCount());
            });
        }
    }

    @Test
    public void verify055_mediaDetailActivityGuardsPendingFilterAfterDestroy() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(ctx, MediaDetailActivity.class);
        AtomicReference<MediaDetailActivity> ref = new AtomicReference<>();
        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(intent)) {
            scenario.onActivity(ref::set);
            scenario.moveToState(Lifecycle.State.DESTROYED);
        }
        MediaDetailActivity destroyed = ref.get();
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            boolean applied = destroyed.applyPendingFilter("genre:jazz");
            assertFalse("Pending filter after destroy must no-op cleanly", applied);
        });
    }

    @Test
    public void verify056_transferPacketParcelableRoundTripPreservesFields() {
        TransferPacket original = new TransferPacket("pkt-56", 3, 98765);
        Parcel parcel = Parcel.obtain();
        try {
            original.writeToParcel(parcel, 0);
            parcel.setDataPosition(0);
            TransferPacket decoded = TransferPacket.CREATOR.createFromParcel(parcel);
            assertEquals("pkt-56", decoded.getPacketId());
            assertEquals(3, decoded.getPriority());
            assertEquals(98765, decoded.getChecksum());
        } finally {
            parcel.recycle();
        }
    }

    @Test
    public void verify057_navigationRouterDefaultLaunchIntentWithNullData() {
        Intent launchIntent = new Intent(Intent.ACTION_MAIN);
        assertEquals(NavigationRouter.DEFAULT_ROUTE, new NavigationRouter().extractTargetRoute(launchIntent));
    }

    @Test
    public void verify058_sessionBinderServiceUnparcelsPacketFromCleanClassLoaderBundle() {
        Bundle raw = new Bundle();
        raw.putParcelable(SessionBinderService.KEY_PACKET, new TransferPacket("pkt-58", 7, 111));
        Parcel parcel = Parcel.obtain();
        Bundle ipcCopy;
        try {
            raw.writeToParcel(parcel, 0);
            parcel.setDataPosition(0);
            ipcCopy = Bundle.CREATOR.createFromParcel(parcel);
            ipcCopy.setClassLoader(null); // Simulate fresh IPC Binder unparcel without app ClassLoader
        } finally {
            parcel.recycle();
        }
        String result = new SessionBinderService().handleClientCommand(ipcCopy);
        assertEquals("pkt-58:7", result);
    }

    @Test
    public void verify059_permissionGateCorrectlyDeniesUnheldPermission() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        boolean granted = new PermissionGate().checkExportAccess(ctx, "android.permission.READ_CONTACTS");
        assertFalse("Unrequested permission must not report granted", granted);
    }

    @Test
    public void verify060_contentProviderItemIdUriQuerySucceeds() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        ContentValues cv = new ContentValues();
        cv.put(HubDatabaseHelper.COL_KEY, "cp-60");
        cv.put(HubDatabaseHelper.COL_TAG, "cp-tag");
        cv.put(HubDatabaseHelper.COL_BODY, "content-provider-body");
        cv.put(HubDatabaseHelper.COL_UPDATED_AT, 60L);
        Uri inserted = ctx.getContentResolver().insert(HubContentProvider.CONTENT_URI, cv);
        assertNotNull(inserted);
        try (Cursor c = ctx.getContentResolver().query(inserted, null, null, null, null)) {
            assertNotNull(c);
            assertTrue(c.moveToFirst());
            assertEquals("cp-60", c.getString(c.getColumnIndexOrThrow(HubDatabaseHelper.COL_KEY)));
        } finally {
            ctx.getContentResolver().delete(HubContentProvider.CONTENT_URI, HubDatabaseHelper.COL_KEY + " = ?", new String[]{"cp-60"});
        }
    }

    @Test
    public void verify061_mainThreadInspectorPostsStatusSafelyFromBackgroundThread() throws Exception {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            AtomicReference<TextView> tvRef = new AtomicReference<>();
            scenario.onActivity(act -> tvRef.set(act.findViewById(R.id.tvHubSummary)));
            TextView tv = tvRef.get();
            AtomicReference<Throwable> bgError = new AtomicReference<>();
            CountDownLatch done = new CountDownLatch(1);
            Thread worker = new Thread(() -> {
                try {
                    new MainThreadInspector().postStatusText(tv, "Updated safely\nLine 2\nLine 3");
                } catch (Throwable t) {
                    bgError.set(t);
                } finally {
                    done.countDown();
                }
            });
            worker.start();
            assertTrue(done.await(3, TimeUnit.SECONDS));
            assertNull("Background status post threw: " + bgError.get(), bgError.get());
            InstrumentationRegistry.getInstrumentation().waitForIdleSync();
            scenario.onActivity(act -> assertEquals("Updated safely\nLine 2\nLine 3", tv.getText().toString()));
        }
    }

    @Test
    public void verify062_transactionManagerCommitsNoteBatch() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "verify_062.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            TransactionManager tm = new TransactionManager(helper);
            int inserted = tm.transferNoteBatch(Arrays.asList(
                    new NoteRecord("tx-1", "batch", "body-1", 1L),
                    new NoteRecord("tx-2", "batch", "body-2", 2L)));
            assertEquals(2, inserted);
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            assertEquals(2, dao.countNotesByTag("batch"));
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }
    }

    @Test
    public void verify063_noteLedgerDaoUpsertDoesNotDuplicateRows() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "verify_063.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            dao.upsertNote(new NoteRecord("same-key", "t", "v1", 1L));
            dao.upsertNote(new NoteRecord("same-key", "t", "v2", 2L));
            List<NoteRecord> rows = dao.findByKey("same-key");
            assertEquals(1, rows.size());
            assertEquals("v2", rows.get(0).getBody());
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }
    }

    @Test
    public void verify064_transactionManagerAtomicRenameRollsBackOnFailure() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "verify_064.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            dao.upsertNote(new NoteRecord("old-key", "t", "precious", 1L));
            TransactionManager tm = new TransactionManager(helper);
            try {
                tm.applyAtomicRename("old-key", "   ");
                fail("Expected IllegalArgumentException for blank newKey");
            } catch (IllegalArgumentException expected) {
                // Expected failure
            }
            assertEquals("Original note must survive failed rename", 1, dao.findByKey("old-key").size());
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }
    }

    @Test
    public void verify069_noteLedgerDaoClosesSqliteCursors() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "verify_069.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        AtomicInteger strictLeaks = new AtomicInteger(0);
        StrictMode.VmPolicy prev = StrictMode.getVmPolicy();
        try {
            StrictMode.setVmPolicy(new StrictMode.VmPolicy.Builder()
                    .detectLeakedSqlLiteObjects()
                    .detectLeakedClosableObjects()
                    .penaltyListener(Runnable::run, violation -> strictLeaks.incrementAndGet())
                    .build());
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            dao.upsertNote(new NoteRecord("k69", "tag69", "body", 1L));
            int fdBefore = countOpenFds();
            for (int i = 0; i < 60; i++) {
                assertEquals(1, dao.countNotesByTag("tag69"));
            }
            int fdAfter = countOpenFds();
            System.gc();
            System.runFinalization();
            try {
                Thread.sleep(150);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
            assertEquals("SQLite Cursor leak detected by StrictMode", 0, strictLeaks.get());
            assertTrue("Open FD count grew abnormally: before=" + fdBefore + ", after=" + fdAfter,
                    fdAfter - fdBefore < 20);
        } finally {
            StrictMode.setVmPolicy(prev);
            helper.close();
            ctx.deleteDatabase(dbName);
        }
    }

    @Test
    public void verify070_exportBroadcastReceiverUnsubscribesCleanly() {
        ExportBroadcastReceiver receiver = new ExportBroadcastReceiver();
        for (int i = 0; i < 30; i++) {
            ExportBroadcastReceiver.ExportListener l = name -> {};
            receiver.subscribeUpdates(l);
            assertTrue(receiver.unsubscribeUpdates(l));
        }
        assertEquals(0, receiver.getSubscriberCount());
    }

    @Test
    public void verify072_exportArchiveWriterClosesInputStreamWithoutFdLeak() throws Exception {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File f = new File(ctx.getCacheDir(), "archive-72.bin");
        com.desaysv.bugbenchmark.storage.ExportArchiveWriter writer = new com.desaysv.bugbenchmark.storage.ExportArchiveWriter();
        java.io.FileOutputStream fos = new java.io.FileOutputStream(f);
        try {
            fos.write("POCKETHUB-ARCHIVE-V1".getBytes(StandardCharsets.UTF_8));
        } finally {
            fos.close();
        }
        try {
            int fdBefore = countOpenFds();
            for (int i = 0; i < 40; i++) {
                assertEquals(20, writer.inspectArchiveHeaderLength(f));
            }
            int fdAfter = countOpenFds();
            assertTrue("FileInputStream FD leak detected: before=" + fdBefore + ", after=" + fdAfter,
                    fdAfter - fdBefore < 15);
        } finally {
            f.delete();
        }
    }

    @Test
    public void verify074_thumbnailPipelineDoesNotReturnRecycledBitmap() {
        ThumbnailPipeline pipeline = new ThumbnailPipeline();
        Bitmap src = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888);
        src.eraseColor(Color.GREEN);
        try {
            Bitmap thumb = pipeline.prepareThumbnailCopy(src);
            assertEquals(Color.GREEN, pipeline.sampleCenterPixel(thumb));
            thumb.recycle();
        } finally {
            if (!src.isRecycled()) {
                src.recycle();
            }
        }
    }

    @Test
    public void verify075_packetMarshallerRoundTripsPayload() {
        PacketMarshaller marshaller = new PacketMarshaller();
        byte[] input = "ABB-PARCEL-PAYLOAD".getBytes(StandardCharsets.UTF_8);
        byte[] out = marshaller.roundTripPayload(input);
        assertArrayEquals(input, out);
    }

    @Test
    public void verify076_sharedSegmentChannelClosesNativeSharedMemoryFds() throws Exception {
        SharedSegmentChannel channel = new SharedSegmentChannel();
        byte[] payload = "native-shm-payload".getBytes(StandardCharsets.UTF_8);
        int fdBefore = countOpenFds();
        for (int i = 0; i < 40; i++) {
            byte[] res = channel.writeAndReadSegment("abb_seg_" + i, payload);
            assertArrayEquals(payload, res);
        }
        int fdAfter = countOpenFds();
        assertTrue("SharedMemory native FD leak detected: before=" + fdBefore + ", after=" + fdAfter,
                fdAfter - fdBefore < 15);
    }

    @Test
    public void verify097_deepLinkDispatcherHandlesStringPriorityExtra() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse("pockethub://workspace/play?track=trk-97"));
        intent.putExtra(DeepLinkDispatcher.EXTRA_PRIORITY, "high");
        String result = new DeepLinkDispatcher().dispatch(ctx, intent);
        assertEquals("play:trk-97:2", result);
    }

    @Test
    public void verify098_mediaDetailActivityGuardsBannerCommitAfterSaveInstanceState() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = new Intent(ctx, MediaDetailActivity.class);
        intent.putExtra(MediaDetailActivity.EXTRA_TRACK_ID, "trk-98");
        try (ActivityScenario<MediaDetailActivity> scenario = ActivityScenario.launch(intent)) {
            scenario.moveToState(Lifecycle.State.CREATED);
            scenario.onActivity(act -> {
                boolean committed = act.commitPendingBannerUpdate("late-after-save");
                assertFalse("Banner commit after onSaveInstanceState must return false cleanly", committed);
            });
        }
    }

    @Test
    public void verify099_directCanvasBridgeHandlesImmutableDestinationBitmap() {
        Bitmap base = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888);
        base.eraseColor(Color.RED);
        Bitmap immutableDst = base.copy(Bitmap.Config.ARGB_8888, false);
        Bitmap overlay = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888);
        overlay.eraseColor(Color.BLUE);
        Bitmap result = null;
        try {
            assertFalse(immutableDst.isMutable());
            result = new DirectCanvasBridge().blendRegions(immutableDst, overlay);
            assertNotNull(result);
            assertEquals(8, result.getWidth());
        } finally {
            base.recycle();
            immutableDst.recycle();
            overlay.recycle();
            if (result != null && result != immutableDst && !result.isRecycled()) {
                result.recycle();
            }
        }
    }

    @Test
    public void verify100_walCheckpointStoreConcurrentCasSingleWinner() throws Exception {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "wal_cas_verify100.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            WalCheckpointStore store = new WalCheckpointStore(helper);
            store.initRecord("cas-key-100", "initial");
            ExecutorService pool = Executors.newFixedThreadPool(6);
            CountDownLatch ready = new CountDownLatch(6);
            CountDownLatch start = new CountDownLatch(1);
            AtomicInteger winners = new AtomicInteger(0);
            List<Future<?>> futures = new ArrayList<>();
            for (int t = 0; t < 6; t++) {
                final int idx = t;
                futures.add(pool.submit(() -> {
                    ready.countDown();
                    try {
                        start.await(2, TimeUnit.SECONDS);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    }
                    if (store.compareAndUpdate("cas-key-100", 1, "body-" + idx)) {
                        winners.incrementAndGet();
                    }
                }));
            }
            assertTrue(ready.await(2, TimeUnit.SECONDS));
            start.countDown();
            for (Future<?> f : futures) {
                f.get(5, TimeUnit.SECONDS);
            }
            pool.shutdownNow();
            assertEquals("Concurrent CAS must admit strictly 1 winner", 1, winners.get());
            assertEquals(2, store.getVersion("cas-key-100"));
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }
    }
}
