package com.desaysv.bugbenchmark.cache;

import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Supplier;

public class MemoryLruCache {
    private final int capacity;
    private final LinkedHashMap<String, String> store;

    public MemoryLruCache(int capacity) {
        if (capacity <= 0) {
            throw new IllegalArgumentException("capacity must be positive");
        }
        this.capacity = capacity;
        this.store = new LinkedHashMap<String, String>(16, 0.75f, true) {
            @Override
            protected boolean removeEldestEntry(Map.Entry<String, String> eldest) {
                return size() > MemoryLruCache.this.capacity;
            }
        };
    }

    public synchronized void put(String key, String value) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key must not be empty");
        }
        store.put(key, value);
    }

    public synchronized String get(String key) {
        return store.get(key);
    }

    public synchronized int size() {
        return store.size();
    }

    public synchronized int evictOldest(int count) {
        if (count < 0) {
            throw new IllegalArgumentException("count must be non-negative");
        }
        int removed = 0;
        Iterator<String> it = store.keySet().iterator();
        while (it.hasNext() && removed < count) {
            it.next();
            it.remove();
            removed++;
        }
        return removed;
    }

    public synchronized String getOrCompute(String key, Supplier<String> loader) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key must not be empty");
        }
        if (loader == null) {
            throw new IllegalArgumentException("loader must not be null");
        }
        String existing = store.get(key);
        if (existing != null) {
            return existing;
        }
        String computed = loader.get();
        store.put(key, computed);
        return computed;
    }
}
