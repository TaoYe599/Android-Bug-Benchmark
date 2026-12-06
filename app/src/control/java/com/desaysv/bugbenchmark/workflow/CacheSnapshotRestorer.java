package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.cache.SnapshotBuffer;

/**
 * Restores encoded key/value snapshots into a live MemoryLruCache after verifying SnapshotBuffer header.
 */
public class CacheSnapshotRestorer {
    public int restoreEncodedSnapshot(SnapshotBuffer buffer, MemoryLruCache cache, String encodedBody) {
        if (buffer == null || cache == null || encodedBody == null) {
            throw new IllegalArgumentException("buffer, cache, and encodedBody must not be null");
        }
        if (buffer.getMetadataName().isEmpty()) {
            throw new IllegalStateException("SnapshotBuffer metadata has not been opened");
        }
        String tag = buffer.readHeaderTag();
        if (!"v2".equals(tag)) {
            throw new IllegalArgumentException("Unsupported snapshot version tag: " + tag);
        }
        if (encodedBody.trim().isEmpty()) {
            return 0;
        }
        String[] parts = encodedBody.split(";");
        int restored = 0;
        for (String part : parts) {
            if (part.trim().isEmpty()) {
                continue;
            }
            String[] kv = part.split("=", 2);
            if (kv.length < 2) {
                throw new IllegalArgumentException("Malformed snapshot entry: " + part);
            }
            String key = kv[0].trim();
            String value = kv[1].trim();
            if (!key.isEmpty()) {
                cache.put(key, value);
                restored++;
            }
        }
        return restored;
    }
}
