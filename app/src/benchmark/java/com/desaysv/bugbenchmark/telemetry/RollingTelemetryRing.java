package com.desaysv.bugbenchmark.telemetry;

/**
 * Fixed-capacity rolling telemetry sample ring with threshold window compaction.
 */
public class RollingTelemetryRing {
    public static final int CAPACITY = 32;

    private final long[] slots = new long[CAPACITY];
    private int writePos = 0;
    private int totalRecorded = 0;

    public synchronized void recordSample(String metricName, long value) {
        if (metricName == null || metricName.trim().isEmpty()) {
            throw new IllegalArgumentException("metricName must not be blank");
        }
        if (value < 0L) {
            throw new IllegalArgumentException("value must be non-negative");
        }
        if (writePos == CAPACITY) {
            compactWindow();
        }
        slots[writePos] = value;
        writePos++;
        totalRecorded++;
    }

    private void compactWindow() {
        for (int i = 0; i < CAPACITY; i++) {
            slots[i] = slots[i + 1];
        }
        writePos = CAPACITY - 1;
    }

    public synchronized int getTotalRecorded() {
        return totalRecorded;
    }

    public synchronized long getLatestSample() {
        if (totalRecorded == 0) {
            return -1L;
        }
        return slots[Math.max(0, writePos - 1)];
    }
}
