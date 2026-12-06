package com.desaysv.bugbenchmark.scheduler;

public class RateLimiter {
    private static final long MAX_BACKOFF_MS = 60_000L;
    private final long baseBackoffMs;
    private final int maxTokens;
    private int availableTokens;

    public RateLimiter(long baseBackoffMs, int maxTokens) {
        if (baseBackoffMs <= 0) {
            throw new IllegalArgumentException("baseBackoffMs must be positive");
        }
        if (maxTokens <= 0) {
            throw new IllegalArgumentException("maxTokens must be positive");
        }
        this.baseBackoffMs = baseBackoffMs;
        this.maxTokens = maxTokens;
        this.availableTokens = maxTokens;
    }

    public long nextBackoffMs(int attempt) {
        if (attempt < 0) {
            throw new IllegalArgumentException("attempt must be non-negative");
        }
        int cappedShift = Math.min(attempt, 30);
        long multiplier = 1L << cappedShift;
        if (baseBackoffMs > MAX_BACKOFF_MS / multiplier) {
            return MAX_BACKOFF_MS;
        }
        return Math.min(MAX_BACKOFF_MS, baseBackoffMs * multiplier);
    }

    public synchronized boolean tryAcquire(int permits) {
        if (permits <= 0) {
            throw new IllegalArgumentException("permits must be positive");
        }
        if (availableTokens < permits) {
            return false;
        }
        availableTokens -= permits;
        return true;
    }

    public synchronized void refill(int permits) {
        if (permits < 0) {
            throw new IllegalArgumentException("permits must be non-negative");
        }
        availableTokens = Math.min(maxTokens, availableTokens + permits);
    }

    public synchronized int getAvailableTokens() {
        return availableTokens;
    }
}
