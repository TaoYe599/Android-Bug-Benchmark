package com.desaysv.bugbenchmark.scheduler;

import java.util.ArrayDeque;
import java.util.Deque;

public class WorkflowCoordinator {
    public interface DispatchListener {
        void onDispatched(String stepName);
    }

    private final Deque<String> pendingSteps = new ArrayDeque<>();
    private final Object readyMonitor = new Object();
    private boolean ready = false;
    private String lastError = null;
    private DispatchListener listener;

    public synchronized void enqueue(String stepName) {
        if (stepName == null || stepName.trim().isEmpty()) {
            throw new IllegalArgumentException("stepName must not be blank");
        }
        pendingSteps.addLast(stepName.trim());
    }

    public synchronized void setListener(DispatchListener listener) {
        this.listener = listener;
    }

    public boolean dispatchNext() {
        String next;
        DispatchListener currentListener;
        synchronized (this) {
            next = pendingSteps.pollFirst();
            currentListener = this.listener;
        }
        if (next == null) {
            return false;
        }
        if (currentListener != null) {
            currentListener.onDispatched(next);
        }
        return true;
    }

    public synchronized int pendingCount() {
        return pendingSteps.size();
    }

    public synchronized void recordFailure(String reason) {
        this.lastError = reason;
    }

    public synchronized void reset() {
        pendingSteps.clear();
        lastError = null;
        synchronized (readyMonitor) {
            ready = false;
        }
    }

    public synchronized String getLastFailureReason() {
        return lastError == null ? "" : lastError;
    }

    public void markReady() {
        synchronized (readyMonitor) {
            ready = true;
            readyMonitor.notifyAll();
        }
    }

    public boolean awaitReady(long timeoutMs) throws InterruptedException {
        if (timeoutMs < 0) {
            throw new IllegalArgumentException("timeoutMs must be non-negative");
        }
        long deadline = System.currentTimeMillis() + timeoutMs;
        synchronized (readyMonitor) {
            while (!ready) {
                long remaining = deadline - System.currentTimeMillis();
                if (remaining <= 0) {
                    return false;
                }
                readyMonitor.wait(remaining);
            }
            return true;
        }
    }
}
