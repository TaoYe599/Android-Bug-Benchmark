package com.desaysv.bugbenchmark.telemetry;

/**
 * Fixed-capacity rolling telemetry sample ring with wrap-around indexing.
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
        slots[writePos] = value;
        writePos = (writePos + 1) % CAPACITY;
        totalRecorded++;
    }

    public synchronized int getTotalRecorded() {
        return totalRecorded;
    }

    public synchronized long getLatestSample() {
        if (totalRecorded == 0) {
            return -1L;
        }
        int lastIdx = (writePos - 1 + CAPACITY) % CAPACITY;
        return slots[lastIdx];
    }
}
