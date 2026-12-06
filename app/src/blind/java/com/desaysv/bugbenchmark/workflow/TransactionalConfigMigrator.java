package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.prefs.PreferenceStore;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Applies multi-key configuration migrations atomically while rejecting protected system keys.
 */
public class TransactionalConfigMigrator {
    public int migrateBatch(PreferenceStore store, Map<String, Object> updates) {
        if (store == null || updates == null) {
            throw new IllegalArgumentException("store and updates must not be null");
        }
        Map<String, Object> validated = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : updates.entrySet()) {
            String key = entry.getKey();
            if (key == null || key.trim().isEmpty()) {
                throw new IllegalArgumentException("Migration key must not be blank");
            }
            String trimmed = key.trim();
            if (trimmed.startsWith("system.")) {
                throw new SecurityException("Cannot mutate protected system key: " + trimmed);
            }
            validated.put(trimmed, entry.getValue());
        }
        for (Map.Entry<String, Object> entry : validated.entrySet()) {
            store.putSetting(entry.getKey(), entry.getValue());
        }
        return validated.size();
    }
}
