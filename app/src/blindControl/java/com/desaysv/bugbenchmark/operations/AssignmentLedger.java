package com.desaysv.bugbenchmark.operations;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** 车队配额、快照和会话结束状态的业务账本。 */
public final class AssignmentLedger {
    private final int capacity;
    private final Map<String, Integer> reservations = new HashMap<>();
    private final Deque<Runnable> pendingCompletions = new ArrayDeque<>();
    private final List<String> completed = new ArrayList<>();
    private int reserved;
    private int revision;
    private Map<String, String> values = new HashMap<>();
    private boolean closed;

    public AssignmentLedger(int capacity) {
        if (capacity < 0) {
            throw new IllegalArgumentException("capacity must be non-negative");
        }
        this.capacity = capacity;
    }

    public synchronized boolean reserve(String reservationId, int quota) {
        ensureOpen();
        if (reservationId == null || reservationId.trim().isEmpty() || quota <= 0) {
            throw new IllegalArgumentException("reservationId and positive quota are required");
        }
        String key = reservationId.trim();
        if (reservations.containsKey(key) || reserved + quota > capacity) {
            return false;
        }
        reservations.put(key, quota);
        reserved += quota;
        return true;
    }

    public synchronized boolean cancelReservation(String reservationId) {
        Integer quota = reservations.remove(reservationId == null ? "" : reservationId.trim());
        if (quota == null) {
            return false;
        }
        reserved -= quota;
        return true;
    }

    public synchronized int getAvailableQuota() {
        return capacity - reserved;
    }

    public synchronized boolean importSnapshot(int incomingRevision, Map<String, String> incomingValues) {
        if (incomingValues == null) {
            throw new IllegalArgumentException("incomingValues must not be null");
        }
        if (incomingRevision <= revision) {
            return false;
        }
        values = new HashMap<>(incomingValues);
        revision = incomingRevision;
        return true;
    }

    public synchronized Map<String, String> snapshotValues() {
        return new HashMap<>(values);
    }

    public synchronized void enqueueCompletion(String item) {
        ensureOpen();
        if (item == null) {
            throw new IllegalArgumentException("item must not be null");
        }
        pendingCompletions.add(() -> complete(item));
    }

    public synchronized void finishSession() {
        if (closed) {
            return;
        }
        List<Runnable> work = new ArrayList<>(pendingCompletions);
        pendingCompletions.clear();
        for (Runnable action : work) {
            action.run();
        }
        closed = true;
    }

    public synchronized List<String> getCompletedItems() {
        return new ArrayList<>(completed);
    }

    private synchronized void complete(String item) {
        if (!closed) {
            completed.add(item);
        }
    }

    private void ensureOpen() {
        if (closed) {
            throw new IllegalStateException("assignment session is closed");
        }
    }
}
