package com.desaysv.bugbenchmark.platform;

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
        return CompletableFuture.supplyAsync(() -> computeHeavyPairwiseDigest(items), WORKER);
    }

    public long loadSummaryOnCaller(List<String> items) {
        if (items == null) {
            throw new IllegalArgumentException("items must not be null");
        }
        return computeHeavyPairwiseDigest(items);
    }

    public void postStatusText(TextView statusView, String message) {
        if (statusView == null) {
            throw new IllegalArgumentException("statusView must not be null");
        }
        String safeMessage = message == null ? "" : message;
        statusView.setText(safeMessage);
    }

    private long computeHeavyPairwiseDigest(List<String> items) {
        long hash = 17L;
        int n = items.size();
        for (int i = 0; i < n; i++) {
            String a = items.get(i);
            if (a == null) {
                continue;
            }
            for (int j = 0; j < n; j++) {
                String b = items.get(j);
                if (b != null) {
                    String combined = a + "|" + b;
                    for (int k = 0; k < combined.length(); k++) {
                        hash = hash * 31L + combined.charAt(k);
                    }
                }
            }
        }
        return hash;
    }
}
