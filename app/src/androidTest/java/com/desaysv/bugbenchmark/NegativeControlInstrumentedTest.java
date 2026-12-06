package com.desaysv.bugbenchmark;

import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.widget.TextView;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.desaysv.bugbenchmark.graphics.DirectCanvasBridge;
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
import com.desaysv.bugbenchmark.storage.HubDatabaseHelper;
import com.desaysv.bugbenchmark.storage.NoteLedgerDao;
import com.desaysv.bugbenchmark.storage.NoteRecord;
import com.desaysv.bugbenchmark.storage.WalCheckpointStore;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.nio.charset.StandardCharsets;

import static org.junit.Assert.*;

/**
 * Android Framework negative-control tests (8 controls: neg29..neg36) + core app launch verification.
 */
@RunWith(AndroidJUnit4.class)
public class NegativeControlInstrumentedTest {

    @Test
    public void neg29_mainActivityLaunchesCleanly() {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                assertNotNull(activity.getPlaylistManager());
                assertEquals(2, activity.getPlaylistManager().getTrackCount());
                TextView tv = activity.findViewById(R.id.tvHubSummary);
                assertNotNull(tv);
                assertTrue(tv.getText().toString().contains("Tracks: 2"));
            });
        }
    }

    @Test
    public void neg30_navigationRouterValidUriReturnsLastSegment() {
        Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse("pockethub://app/media/library"));
        assertEquals("library", new NavigationRouter().extractTargetRoute(intent));
    }

    @Test
    public void neg31_permissionGateRejectsBlankPermission() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        try {
            new PermissionGate().checkExportAccess(ctx, "   ");
            fail("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("blank"));
        }
    }

    @Test
    public void neg32_sessionBinderServiceRejectsNullBundle() {
        SessionBinderService svc = new SessionBinderService();
        try {
            svc.handleClientCommand(null);
            fail("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("null"));
        }
    }

    @Test
    public void neg33_contentProviderRejectsUnknownUri() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Uri badUri = Uri.parse("content://" + HubContentProvider.AUTHORITY + "/unknown_table");
        try {
            ctx.getContentResolver().query(badUri, null, null, null, null);
            fail("Expected IllegalArgumentException for unsupported URI");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("Unsupported URI"));
        }
    }

    @Test
    public void neg34_syncServiceHandlesValidExplicitIntent() {
        SyncForegroundService svc = new SyncForegroundService();
        Intent intent = new Intent(SyncForegroundService.ACTION_SYNC_NOW);
        int mode = svc.onStartCommand(intent, 0, 1);
        assertEquals(SyncForegroundService.START_STICKY, mode);
        assertEquals(SyncForegroundService.ACTION_SYNC_NOW, svc.getLastHandledAction());
    }

    @Test
    public void neg35_thumbnailPipelineAndSharedSegmentRejectInvalidArgs() {
        ThumbnailPipeline pipeline = new ThumbnailPipeline();
        try {
            pipeline.prepareThumbnailCopy(null);
            fail("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("bitmap"));
        }

        Bitmap bmp = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888);
        bmp.eraseColor(Color.BLUE);
        assertEquals(Color.BLUE, pipeline.sampleCenterPixel(bmp));
        bmp.recycle();

        SharedSegmentChannel ch = new SharedSegmentChannel();
        try {
            ch.writeAndReadSegment("seg", new byte[0]);
            fail("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("empty"));
        } catch (Exception other) {
            fail("Unexpected exception: " + other);
        }
    }

    @Test
    public void neg36_exportReceiverIgnoresUnrelatedBroadcastAndDaoHandlesNormalNote() {
        ExportBroadcastReceiver receiver = new ExportBroadcastReceiver();
        final int[] count = {0};
        receiver.subscribeUpdates(name -> count[0]++);
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        receiver.onReceive(ctx, new Intent("com.example.UNRELATED"));
        assertEquals(0, count[0]);

        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, "neg_control_test.db");
        try {
            NoteLedgerDao dao = new NoteLedgerDao(helper);
            dao.upsertNote(new NoteRecord("neg-k1", "neg-tag", "clean body", 10L));
            assertEquals(1, dao.findByKey("neg-k1").size());
        } finally {
            helper.close();
            ctx.deleteDatabase("neg_control_test.db");
        }

        // Verify main thread inspector rejects null items cleanly
        try {
            new MainThreadInspector().loadSummaryOnCaller(null);
            fail("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("null"));
        }

        // Verify MediaDetailActivity launches with valid track extra
        Intent detailIntent = new Intent(ctx, MediaDetailActivity.class);
        detailIntent.putExtra(MediaDetailActivity.EXTRA_TRACK_ID, "trk-normal");
        try (ActivityScenario<MediaDetailActivity> sc = ActivityScenario.launch(detailIntent)) {
            sc.onActivity(act -> assertEquals("trk-normal", act.getSelectedTrackId()));
        }

        // Verify UTF-8 bytes sanity
        assertEquals(4, "test".getBytes(StandardCharsets.UTF_8).length);
    }

    @Test
    public void neg42_deepLinkDispatcherRejectsForeignSchemeAndHost() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        DeepLinkDispatcher dispatcher = new DeepLinkDispatcher();
        Intent valid = new Intent(Intent.ACTION_VIEW, Uri.parse("pockethub://workspace/play?track=t1"));
        valid.putExtra(DeepLinkDispatcher.EXTRA_PRIORITY, 1);
        assertEquals("play:t1:1", dispatcher.dispatch(ctx, valid));
        try {
            dispatcher.dispatch(ctx, new Intent(Intent.ACTION_VIEW, Uri.parse("https://evil.invalid/play")));
            fail("Expected IllegalArgumentException for foreign scheme");
        } catch (IllegalArgumentException expected) {
            assertTrue(expected.getMessage().contains("Unsupported"));
        }
    }

    @Test
    public void neg43_directCanvasBridgeRejectsNullAndRecycledAndBlendsMutable() {
        DirectCanvasBridge bridge = new DirectCanvasBridge();
        Bitmap dst = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888);
        Bitmap src = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888);
        try {
            Bitmap out = bridge.blendRegions(dst, src);
            assertNotNull(out);
            try {
                bridge.blendRegions(null, src);
                fail("Expected IllegalArgumentException for null dst");
            } catch (IllegalArgumentException expected) {
                assertTrue(expected.getMessage().contains("null"));
            }
        } finally {
            dst.recycle();
            src.recycle();
        }
    }

    @Test
    public void neg44_walCheckpointStoreSingleThreadCasAndWorkspaceHealth() {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        String dbName = "wal_neg44.db";
        ctx.deleteDatabase(dbName);
        HubDatabaseHelper helper = new HubDatabaseHelper(ctx, dbName);
        try {
            WalCheckpointStore store = new WalCheckpointStore(helper);
            store.initRecord("k-neg44", "v1");
            assertTrue(store.compareAndUpdate("k-neg44", 1, "v2"));
            assertFalse(store.compareAndUpdate("k-neg44", 1, "stale"));
            assertEquals(2, store.getVersion("k-neg44"));
        } finally {
            helper.close();
            ctx.deleteDatabase(dbName);
        }
        HubWorkspace ws = HubWorkspace.init(ctx);
        assertNotNull(ws.getHealthService());
        assertEquals(2, ws.getPlaylistManager().getTrackCount());
        assertTrue(ws.getCompactHealthBanner().contains("Cache:"));
    }
}
