package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.cache.MemoryLruCache;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * Concurrent cache pre-warmer populating a MemoryLruCache safely across worker threads.
 */
public class AsyncCacheWarmer {
    public int warmKeysConcurrently(MemoryLruCache cache, List<String> keys) {
        if (cache == null || keys == null || keys.isEmpty()) {
            throw new IllegalArgumentException("cache and non-empty keys are required");
        }
        for (String key : keys) {
            if (key == null || key.trim().isEmpty()) {
                throw new IllegalArgumentException("key must not be blank");
            }
        }
        if (keys.size() == 1) {
            String only = keys.get(0).trim();
            cache.put(only, "warm:" + only);
            return 1;
        }
        List<String> warmed = new CopyOnWriteArrayList<>();
        ExecutorService pool = Executors.newFixedThreadPool(Math.min(4, keys.size()));
        try {
            List<Future<?>> futures = new ArrayList<>();
            for (String rawKey : keys) {
                final String k = rawKey.trim();
                futures.add(pool.submit(() -> {
                    cache.put(k, "warm:" + k);
                    warmed.add(k);
                }));
            }
            for (Future<?> f : futures) {
                f.get(2, TimeUnit.SECONDS);
            }
            return warmed.size();
        } catch (Exception e) {
            throw new IllegalStateException("Cache warming failed", e);
        } finally {
            pool.shutdownNow();
        }
    }
}
