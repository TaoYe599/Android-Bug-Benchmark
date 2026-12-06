package com.desaysv.bugbenchmark.prefs;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

public class PreferenceStore {
    private final Map<String, Object> values = new HashMap<>();

    public synchronized void putSetting(String key, Object value) {
        if (key == null || key.trim().isEmpty()) {
            throw new IllegalArgumentException("key must not be blank");
        }
        values.put(key.trim(), value);
    }

    public synchronized int getIntSetting(String key, int defaultValue) {
        if (key == null || key.trim().isEmpty()) {
            throw new IllegalArgumentException("key must not be blank");
        }
        Object raw = values.get(key.trim());
        if (raw == null) {
            return defaultValue;
        }
        if (raw instanceof Number) {
            return ((Number) raw).intValue();
        }
        if (raw instanceof String) {
            try {
                return Integer.parseInt(((String) raw).trim());
            } catch (NumberFormatException ignored) {
                return defaultValue;
            }
        }
        return defaultValue;
    }

    public synchronized Map<String, Object> createSnapshot() {
        return Collections.unmodifiableMap(new HashMap<>(values));
    }

    public synchronized void restoreSnapshot(Map<String, Object> snapshot) {
        if (snapshot == null) {
            throw new IllegalArgumentException("snapshot must not be null");
        }
        values.clear();
        values.putAll(snapshot);
    }

    public synchronized boolean containsKey(String key) {
        return values.containsKey(key);
    }

    public synchronized int size() {
        return values.size();
    }
}
