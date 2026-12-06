package com.desaysv.bugbenchmark.sync;

import java.util.concurrent.atomic.AtomicBoolean;

public class CheckpointEngine {
    public interface CompletionCallback {
        void onCompleted(int sequenceNumber);
    }

    private boolean active = false;
    private String activeToken = null;
    private int committedSequence = 0;
    private final AtomicBoolean completionNotified = new AtomicBoolean(false);

    public synchronized void begin(String token) {
        if (token == null || token.trim().isEmpty()) {
            throw new IllegalArgumentException("token must not be blank");
        }
        active = true;
        activeToken = token.trim();
        completionNotified.set(false);
    }

    public synchronized boolean commitCheckpoint(String token) {
        if (!active || activeToken == null || !activeToken.equals(token)) {
            return false;
        }
        committedSequence++;
        active = false;
        activeToken = null;
        return true;
    }

    public synchronized int getCommittedSequence() {
        return committedSequence;
    }

    public void notifyCompletionAsync(CompletionCallback callback) {
        if (callback == null) {
            throw new IllegalArgumentException("callback must not be null");
        }
        if (completionNotified.compareAndSet(false, true)) {
            callback.onCompleted(getCommittedSequence());
        }
    }
}
