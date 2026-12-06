package com.desaysv.bugbenchmark.telemetry;

import java.util.concurrent.atomic.AtomicInteger;

/**
 * Admission rate window counter enforcing a strict upper limit per window.
 */
public class RateWindowCounter {
    private final int maxPerWindow;
    private final AtomicInteger admitted = new AtomicInteger(0);

    public RateWindowCounter(int maxPerWindow) {
        if (maxPerWindow <= 0 || maxPerWindow > 100_000) {
            throw new IllegalArgumentException("maxPerWindow must be in [1, 100000]");
        }
        this.maxPerWindow = maxPerWindow;
    }

    public boolean tryAdmit() {
        while (true) {
            int current = admitted.get();
            if (current >= maxPerWindow) {
                return false;
            }
            if (admitted.compareAndSet(current, current + 1)) {
                return true;
            }
        }
    }

    public int getAdmittedCount() {
        return admitted.get();
    }

    public int getMaxPerWindow() {
        return maxPerWindow;
    }

    public void resetWindow() {
        admitted.set(0);
    }
}
