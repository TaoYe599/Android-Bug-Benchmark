package com.desaysv.bugbenchmark.storage;

import java.io.BufferedWriter;
import java.io.Closeable;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;

/**
 * Segmented append-only journal writer that rolls over segment files every 16 records.
 */
public class JournalSegmentStore implements Closeable {
    public static final int SEGMENT_LIMIT = 16;

    private final File rootDir;
    private int segmentIndex = 0;
    private int recordsInSegment = 0;
    private int totalWritten = 0;
    private BufferedWriter activeWriter;

    public JournalSegmentStore(File rootDir) {
        if (rootDir == null) {
            throw new IllegalArgumentException("rootDir must not be null");
        }
        if (!rootDir.exists() && !rootDir.mkdirs()) {
            throw new IllegalStateException("Unable to create journal directory: " + rootDir);
        }
        this.rootDir = rootDir;
        openCurrentSegment();
    }

    private void openCurrentSegment() {
        try {
            File segFile = new File(rootDir, "seg_" + segmentIndex + ".log");
            this.activeWriter = new BufferedWriter(new FileWriter(segFile, true));
        } catch (IOException e) {
            throw new IllegalStateException("Failed to open journal segment " + segmentIndex, e);
        }
    }

    public synchronized int appendAndRollover(String key, String value) {
        if (key == null || key.trim().isEmpty()) {
            throw new IllegalArgumentException("key must not be blank");
        }
        if (value == null) {
            throw new IllegalArgumentException("value must not be null");
        }
        if (activeWriter == null) {
            openCurrentSegment();
        }
        try {
            activeWriter.write(key.trim() + "=" + value);
            activeWriter.newLine();
            activeWriter.flush();
        } catch (IOException e) {
            throw new IllegalStateException("Failed writing journal record", e);
        }
        totalWritten++;
        recordsInSegment++;
        if (recordsInSegment >= SEGMENT_LIMIT) {
            rollover();
        }
        return totalWritten;
    }

    private void rollover() {
        try {
            if (activeWriter != null) {
                activeWriter.close();
            }
        } catch (IOException ignored) {
            // Closing previous segment before rotation.
        } finally {
            activeWriter = null;
        }
        segmentIndex++;
        recordsInSegment = 0;
        openCurrentSegment();
    }

    public synchronized int getTotalWritten() {
        return totalWritten;
    }

    public synchronized int getSegmentIndex() {
        return segmentIndex;
    }

    @Override
    public synchronized void close() throws IOException {
        if (activeWriter != null) {
            activeWriter.close();
            activeWriter = null;
        }
    }
}
