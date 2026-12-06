package com.desaysv.bugbenchmark.sync;

public class CheckpointEngine {
    public interface CompletionCallback {
        void onCompleted(int sequenceNumber);
    }

    private boolean active = false;
    private String activeToken = null;
    private int committedSequence = 0;
    private volatile boolean completionNotified = false;

    public synchronized void begin(String token) {
        if (token == null || token.trim().isEmpty()) {
            throw new IllegalArgumentException("token must not be blank");
        }
        active = true;
        activeToken = token.trim();
        completionNotified = false;
    }

    public synchronized boolean commitCheckpoint(String token) {
        if (!active || activeToken == null || !activeToken.equals(token)) {
            return false;
        }
        committedSequence++;
        return true;
    }

    public synchronized int getCommittedSequence() {
        return committedSequence;
    }

    public void notifyCompletionAsync(CompletionCallback callback) {
        if (callback == null) {
            throw new IllegalArgumentException("callback must not be null");
        }
        if (!completionNotified) {
            callback.onCompleted(getCommittedSequence());
            completionNotified = true;
        }
    }
}
