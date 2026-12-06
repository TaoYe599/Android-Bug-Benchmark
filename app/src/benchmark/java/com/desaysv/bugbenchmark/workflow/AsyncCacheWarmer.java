package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.cache.MemoryLruCache;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Concurrent cache pre-warmer populating a MemoryLruCache across worker threads.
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
        List<String> warmed = new ArrayList<>();
        CountDownLatch firstAdded = new CountDownLatch(1);
        CountDownLatch iterStarted = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(Math.min(4, keys.size()));
        try {
            for (int i = 0; i < keys.size(); i++) {
                final String k = keys.get(i).trim();
                final int idx = i;
                pool.submit(() -> {
                    cache.put(k, "warm:" + k);
                    if (idx == 0) {
                        warmed.add(k);
                        firstAdded.countDown();
                    } else {
                        try {
                            iterStarted.await(500, TimeUnit.MILLISECONDS);
                        } catch (InterruptedException ignored) {
                            Thread.currentThread().interrupt();
                        }
                        warmed.add(k);
                    }
                });
            }
            try {
                firstAdded.await(500, TimeUnit.MILLISECONDS);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
            int scanned = 0;
            for (int round = 0; round < 64 && warmed.size() < keys.size(); round++) {
                for (String item : warmed) {
                    iterStarted.countDown();
                    scanned += item.length();
                    Thread.yield();
                }
            }
            pool.shutdown();
            pool.awaitTermination(2, TimeUnit.SECONDS);
            return scanned >= 0 ? warmed.size() : 0;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return warmed.size();
        } finally {
            pool.shutdownNow();
        }
    }
}
