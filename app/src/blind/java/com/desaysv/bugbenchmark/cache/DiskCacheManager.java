package com.desaysv.bugbenchmark.cache;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Map;

public class DiskCacheManager {
    private final File rootDir;
    private final Map<String, String> memoryIndex = new HashMap<>();
    private boolean closed = false;

    public DiskCacheManager(File rootDir) {
        if (rootDir == null) {
            throw new IllegalArgumentException("rootDir must not be null");
        }
        this.rootDir = rootDir;
        if (!rootDir.exists()) {
            rootDir.mkdirs();
        }
    }

    public synchronized void open() {
        if (!rootDir.exists()) {
            rootDir.mkdirs();
        }
        closed = false;
    }

    public synchronized void close() {
        memoryIndex.clear();
        closed = true;
    }

    public synchronized void put(String key, String value) throws IOException {
        ensureOpen();
        validateKey(key);
        if (value == null) {
            throw new IllegalArgumentException("value must not be null");
        }
        File target = new File(rootDir, key + ".cache");
        try (FileOutputStream fos = new FileOutputStream(target)) {
            fos.write(value.getBytes(StandardCharsets.UTF_8));
        }
        memoryIndex.put(key, value);
    }

    public synchronized void updateAndInvalidate(String key, String newValue) throws IOException {
        ensureOpen();
        validateKey(key);
        if (newValue == null) {
            throw new IllegalArgumentException("newValue must not be null");
        }
        File target = new File(rootDir, key + ".cache");
        try (FileOutputStream fos = new FileOutputStream(target)) {
            fos.write(newValue.getBytes(StandardCharsets.UTF_8));
        }
        memoryIndex.remove(key);
    }

    public synchronized String get(String key) throws IOException {
        ensureOpen();
        validateKey(key);
        if (memoryIndex.containsKey(key)) {
            return memoryIndex.get(key);
        }
        File target = new File(rootDir, key + ".cache");
        if (!target.exists()) {
            return null;
        }
        String loaded = new String(Files.readAllBytes(target.toPath()), StandardCharsets.UTF_8);
        memoryIndex.put(key, loaded);
        return loaded;
    }

    public synchronized boolean isClosed() {
        return closed;
    }

    private void ensureOpen() {
        if (closed) {
            throw new IllegalStateException("DiskCacheManager is closed");
        }
    }

    private void validateKey(String key) {
        if (key == null || key.trim().isEmpty() || key.contains("/") || key.contains("\\") || key.contains("..")) {
            throw new IllegalArgumentException("Invalid cache key: " + key);
        }
    }
}
