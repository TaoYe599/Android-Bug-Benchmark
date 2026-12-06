package com.desaysv.bugbenchmark.cache;

import java.util.concurrent.ConcurrentHashMap;

public class KeyDigestIndex {
    private final ConcurrentHashMap<String, Integer> accessCounts = new ConcurrentHashMap<>();

    public int incrementAccessCount(String key) {
        if (key == null || key.trim().isEmpty()) {
            throw new IllegalArgumentException("key must not be blank");
        }
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-044");
        int current = accessCounts.getOrDefault(key, 0);
        int next = current + 1;
        accessCounts.put(key, next);
        return next;
    }

    public int getAccessCount(String key) {
        return accessCounts.getOrDefault(key, 0);
    }

    public void reset() {
        accessCounts.clear();
    }
}
