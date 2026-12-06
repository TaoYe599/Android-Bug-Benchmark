package com.desaysv.bugbenchmark.platform;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

import com.desaysv.bugbenchmark.R;

import java.util.ArrayList;
import java.util.List;

public class MediaDetailActivity extends Activity {
    public static final String EXTRA_TRACK_ID = "extra_track_id";
    private static final String STATE_SELECTED_TRACK = "selected_track_id";

    public interface StatusObserver {
        void onStatusChanged(String status);
    }

    private String selectedTrackId = "";
    private TextView trackStatusView;
    private TextView filterSummaryView;
    private boolean stateSaved = false;
    private int observedEventCount = 0;
    private final List<StatusObserver> observers = new ArrayList<>();
    private final StatusObserver internalObserver = status -> observedEventCount++;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_media_detail);
        trackStatusView = findViewById(R.id.tvTrackStatus);
        filterSummaryView = findViewById(R.id.tvFilterSummary);

        if (savedInstanceState != null) {
            selectedTrackId = savedInstanceState.getString(STATE_SELECTED_TRACK, "");
        } else if (getIntent() != null) {
            String extra = getIntent().getStringExtra(EXTRA_TRACK_ID);
            if (extra != null) {
                selectedTrackId = extra;
            }
        }
        updateTrackBanner();
    }

    @Override
    protected void onResume() {
        super.onResume();
        stateSaved = false;
        if (!observers.contains(internalObserver)) {
            observers.add(internalObserver);
        }
    }

    @Override
    protected void onPause() {
        observers.remove(internalObserver);
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        stateSaved = true;
        outState.putString(STATE_SELECTED_TRACK, selectedTrackId);
    }

    @Override
    protected void onDestroy() {
        trackStatusView = null;
        filterSummaryView = null;
        observers.clear();
        super.onDestroy();
    }

    public void selectTrackId(String trackId) {
        this.selectedTrackId = trackId == null ? "" : trackId;
        updateTrackBanner();
    }

    public String getSelectedTrackId() {
        return selectedTrackId;
    }

    public boolean deliverAsyncMetadata(String summary) {
        if (isFinishing() || isDestroyed() || stateSaved || trackStatusView == null) {
            return false;
        }
        trackStatusView.setText(summary == null ? "" : summary);
        return true;
    }

    public void notifyStatusEvent(String status) {
        for (StatusObserver observer : new ArrayList<>(observers)) {
            observer.onStatusChanged(status);
        }
    }

    public int getObservedEventCount() {
        return observedEventCount;
    }

    public int getRegisteredObserverCount() {
        return observers.size();
    }

    public boolean applyPendingFilter(String filterLabel) {
        if (isFinishing() || isDestroyed() || filterSummaryView == null) {
            return false;
        }
        filterSummaryView.setText(filterLabel == null ? "" : filterLabel);
        return true;
    }

    public boolean commitPendingBannerUpdate(String bannerText) {
        if (isFinishing() || isDestroyed() || stateSaved || trackStatusView == null) {
            return false;
        }
        trackStatusView.setText(bannerText == null ? "" : bannerText);
        return true;
    }

    private void updateTrackBanner() {
        if (trackStatusView != null) {
            trackStatusView.setText("Track: " + selectedTrackId);
        }
    }
}
