package com.desaysv.bugbenchmark;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.database.Cursor;
import android.os.Bundle;
import android.os.IBinder;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.TextView;

import com.desaysv.bugbenchmark.media.MediaTrack;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.platform.HubContentProvider;
import com.desaysv.bugbenchmark.platform.MediaDetailActivity;
import com.desaysv.bugbenchmark.platform.SessionBinderService;
import com.desaysv.bugbenchmark.platform.SyncForegroundService;
import com.desaysv.bugbenchmark.platform.TransferPacket;
import com.desaysv.bugbenchmark.schedule.CalendarEvent;
import com.desaysv.bugbenchmark.storage.NoteLedgerDao;
import com.desaysv.bugbenchmark.storage.NoteRecord;

import java.util.List;
import java.util.Locale;

/**
 * Primary workspace screen wiring live PocketHub subsystems and Android components.
 */
public class MainActivity extends Activity {

    private HubWorkspace workspace;
    private TextView summaryView;
    private TextView healthBannerView;
    private TextView syncBannerView;
    private PlaylistManager playlistManager;
    private SessionBinderService boundSessionService;
    private boolean sessionBound = false;

    private final ServiceConnection sessionConnection = new ServiceConnection() {
        @Override
        public void onServiceConnected(ComponentName name, IBinder service) {
            if (service instanceof SessionBinderService.LocalBinder) {
                boundSessionService = ((SessionBinderService.LocalBinder) service).getService();
                sessionBound = true;
                updateSyncBanner("Session bound");
            }
        }

        @Override
        public void onServiceDisconnected(ComponentName name) {
            boundSessionService = null;
            sessionBound = false;
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        View root = findViewById(R.id.main);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
            int pad = (int) (20 * getResources().getDisplayMetrics().density);
            v.setPadding(bars.left + pad, bars.top + pad, bars.right + pad, bars.bottom + pad);
            return insets;
        });

        workspace = HubWorkspace.init(this);
        playlistManager = workspace.getPlaylistManager();

        summaryView = findViewById(R.id.tvHubSummary);
        healthBannerView = findViewById(R.id.tvHealthBanner);
        syncBannerView = findViewById(R.id.tvSyncBanner);
        Button detailButton = findViewById(R.id.btnOpenMediaDetail);
        Button syncButton = findViewById(R.id.btnRunWorkspaceSync);
        Button refreshButton = findViewById(R.id.btnRefreshWorkspace);

        NoteLedgerDao dao = workspace.getNoteLedgerDao();
        if (dao.findByKey("note-welcome").isEmpty()) {
            dao.upsertNote(new NoteRecord("note-welcome", "welcome", "Offline workspace initialized", 1L));
        }

        refreshDashboard();

        detailButton.setOnClickListener(v -> {
            MediaTrack current = playlistManager.getCurrentTrack();
            String trackId = current == null ? "trk-01" : current.getTrackId();
            Intent intent = new Intent(this, MediaDetailActivity.class);
            intent.putExtra(MediaDetailActivity.EXTRA_TRACK_ID, trackId);
            startActivity(intent);
        });

        syncButton.setOnClickListener(v -> triggerWorkspaceSync());
        refreshButton.setOnClickListener(v -> refreshDashboard());
    }

    @Override
    protected void onStart() {
        super.onStart();
        Intent bindIntent = new Intent(this, SessionBinderService.class);
        bindService(bindIntent, sessionConnection, Context.BIND_AUTO_CREATE);
    }

    @Override
    protected void onStop() {
        if (sessionBound) {
            unbindService(sessionConnection);
            sessionBound = false;
            boundSessionService = null;
        }
        super.onStop();
    }

    public PlaylistManager getPlaylistManager() {
        return playlistManager;
    }

    public HubWorkspace getWorkspace() {
        return workspace;
    }

    public void refreshDashboard() {
        int trackCount = playlistManager.getTrackCount();
        int noteCount = queryProviderNoteCount();
        summaryView.setText(String.format(
                Locale.US,
                "Tracks: %d | Total: %d ms | Notes: %d",
                trackCount,
                playlistManager.totalDurationMillis(),
                noteCount));

        List<CalendarEvent> events = workspace.getAgendaRepository().listEvents();
        String nextAlarm = events.isEmpty()
                ? "No upcoming events"
                : workspace.getReminderCoordinator().summarizeNextAlarm(events.get(0), true);
        healthBannerView.setText(workspace.getCompactHealthBanner() + " | " + nextAlarm);
        workspace.getMetricsAggregator().recordDurationMs("dashboard_refresh", 3L);
    }

    public void triggerWorkspaceSync() {
        Intent syncIntent = new Intent(this, SyncForegroundService.class);
        syncIntent.setAction(SyncForegroundService.ACTION_SYNC_NOW);
        try {
            startService(syncIntent);
        } catch (IllegalStateException ignored) {
            // Background start restrictions on some platform states are non-fatal.
        }
        String packetSummary = "unbound";
        if (boundSessionService != null) {
            Bundle bundle = new Bundle();
            bundle.putParcelable(SessionBinderService.KEY_PACKET, new TransferPacket("pkt-sync", 1, 42));
            packetSummary = boundSessionService.handleClientCommand(bundle);
        }
        workspace.getKeyDigestIndex().incrementAccessCount("sync");
        updateSyncBanner("Sync dispatched (" + packetSummary + ")");
    }

    private int queryProviderNoteCount() {
        try (Cursor cursor = getContentResolver().query(
                HubContentProvider.CONTENT_URI,
                new String[]{"_id"},
                null,
                null,
                null)) {
            return cursor == null ? 0 : cursor.getCount();
        } catch (RuntimeException ignored) {
            return workspace.getNoteLedgerDao().findByKey("note-welcome").size();
        }
    }

    private void updateSyncBanner(String status) {
        if (syncBannerView != null) {
            syncBannerView.setText("Status: " + status);
        }
    }
}
