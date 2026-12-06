package com.desaysv.bugbenchmark.sync;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 应用远端创建、更新和删除记录的镜像同步器。 */
public final class MirrorSynchronizer {
    private final Map<String, String> records = new LinkedHashMap<>();

    public void reconcile(List<Change> changes) {
        if (changes == null) {
            throw new IllegalArgumentException("changes must not be null");
        }
        for (Change change : changes) {
            if (change == null || change.key == null || change.key.trim().isEmpty()) {
                throw new IllegalArgumentException("change key must not be blank");
            }
            if (change.tombstone) {
                records.remove(change.key);
            } else {
                if (change.value == null) {
                    throw new IllegalArgumentException("live change value must not be null");
                }
                records.put(change.key, change.value);
            }
        }
    }

    public Map<String, String> snapshotRecords() {
        return new LinkedHashMap<>(records);
    }

    public static final class Change {
        private final String key;
        private final String value;
        private final boolean tombstone;

        public Change(String key, String value, boolean tombstone) {
            this.key = key;
            this.value = value;
            this.tombstone = tombstone;
        }
    }
}
