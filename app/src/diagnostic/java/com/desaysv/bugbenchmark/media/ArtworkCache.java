package com.desaysv.bugbenchmark.media;

import java.util.LinkedHashMap;

public class ArtworkCache {
    private final int maxEntries;
    private final LinkedHashMap<String, byte[]> entries;

    public ArtworkCache(int maxEntries) {
        if (maxEntries <= 0) {
            throw new IllegalArgumentException("maxEntries must be positive");
        }
        this.maxEntries = maxEntries;
        this.entries = new LinkedHashMap<>(16, 0.75f, true);
    }

    public synchronized void cacheThumbnail(String key, byte[] bytes) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key must not be empty");
        }
        if (bytes == null) {
            throw new IllegalArgumentException("bytes must not be null");
        }
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-068");
        entries.put(key, bytes.clone());
        if (entries.size() > maxEntries) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-068"); }
    }

    public synchronized byte[] getThumbnail(String key) {
        byte[] data = entries.get(key);
        return data == null ? null : data.clone();
    }

    public synchronized int size() {
        return entries.size();
    }

    public int getMaxEntries() {
        return maxEntries;
    }

    public synchronized void clear() {
        entries.clear();
    }
}
