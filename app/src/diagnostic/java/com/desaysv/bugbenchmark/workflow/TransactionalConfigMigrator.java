package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.prefs.PreferenceStore;

import java.util.Map;

/**
 * Applies multi-key configuration migrations while rejecting protected system keys.
 */
public class TransactionalConfigMigrator {
    public int migrateBatch(PreferenceStore store, Map<String, Object> updates) {
        if (store == null || updates == null) {
            throw new IllegalArgumentException("store and updates must not be null");
        }
        int applied = 0;
        for (Map.Entry<String, Object> entry : updates.entrySet()) {
            String key = entry.getKey();
            if (key == null || key.trim().isEmpty()) {
                throw new IllegalArgumentException("Migration key must not be blank");
            }
            String trimmed = key.trim();
            if (trimmed.startsWith("system.")) {
                throw new SecurityException("Cannot mutate protected system key: " + trimmed);
            }
            store.putSetting(trimmed, entry.getValue());
            applied++;
        }
        return applied;
    }
}
