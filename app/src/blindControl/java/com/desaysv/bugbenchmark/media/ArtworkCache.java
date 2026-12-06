package com.desaysv.bugbenchmark.media;

import java.util.LinkedHashMap;
import java.util.Map;

public class ArtworkCache {
    private final int maxEntries;
    private final LinkedHashMap<String, byte[]> entries;

    public ArtworkCache(int maxEntries) {
        if (maxEntries <= 0) {
            throw new IllegalArgumentException("maxEntries must be positive");
        }
        this.maxEntries = maxEntries;
        this.entries = new LinkedHashMap<String, byte[]>(16, 0.75f, true) {
            @Override
            protected boolean removeEldestEntry(Map.Entry<String, byte[]> eldest) {
                return size() > ArtworkCache.this.maxEntries;
            }
        };
    }

    public synchronized void cacheThumbnail(String key, byte[] bytes) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key must not be empty");
        }
        if (bytes == null) {
            throw new IllegalArgumentException("bytes must not be null");
        }
        entries.put(key, bytes.clone());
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
