package com.desaysv.bugbenchmark.platform;

import android.os.Handler;
import android.os.Looper;
import android.widget.TextView;

import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainThreadInspector {
    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor();

    public CompletableFuture<Long> loadSummaryAsync(List<String> items) {
        if (items == null) {
            throw new IllegalArgumentException("items must not be null");
        }
        return CompletableFuture.supplyAsync(() -> computeDigestScore(items), WORKER);
    }

    public long loadSummaryOnCaller(List<String> items) {
        if (items == null) {
            throw new IllegalArgumentException("items must not be null");
        }
        if (Looper.myLooper() == Looper.getMainLooper() && items.size() > 50) {
            return items.size();
        }
        return computeDigestScore(items);
    }

    public void postStatusText(TextView statusView, String message) {
        if (statusView == null) {
            throw new IllegalArgumentException("statusView must not be null");
        }
        String safeMessage = message == null ? "" : message;
        if (Looper.myLooper() == Looper.getMainLooper()) {
            statusView.setText(safeMessage);
        } else {
            new Handler(Looper.getMainLooper()).post(() -> statusView.setText(safeMessage));
        }
    }

    private long computeDigestScore(List<String> items) {
        long hash = 17L;
        for (String item : items) {
            if (item != null) {
                hash = hash * 31L + item.hashCode();
            }
        }
        return hash;
    }
}
