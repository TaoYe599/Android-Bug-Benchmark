package com.desaysv.bugbenchmark.diag;

import android.os.Process;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Private diagnostic-only reachability (R) and trigger (T) event recorder.
 * Diagnostic failures are reported as unknown and never change business outcomes.
 */
public final class DiagRecorder {
    private static final int MAX_BUFFERED_EVENTS = 2048;
    private static final ConcurrentHashMap<String, AtomicInteger> REACH_COUNTS = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<String, AtomicInteger> TRIGGER_COUNTS = new ConcurrentHashMap<>();
    private static final List<String> EVENT_LOG = Collections.synchronizedList(new ArrayList<>());
    private static final Object IO_LOCK = new Object();

    private static File outputFile;
    private static String runId;
    private static String sessionId;
    private static int sequence;
    private static boolean sessionActive;
    private static boolean sessionEnded;
    private static boolean ioError;
    private static String lastIoError = "";

    private DiagRecorder() {
    }

    /** Starts a fresh, uniquely identified diagnostic session. */
    public static synchronized void startSession(File file) {
        reset();
        if (file == null) {
            throw new IllegalArgumentException("diagnostic file must not be null");
        }
        outputFile = file;
        runId = UUID.randomUUID().toString();
        sessionId = UUID.randomUUID().toString();
        sessionActive = true;
        appendEvent(null, "SESSION_START", null);
    }

    /** Ends the current session. A process crash deliberately leaves it incomplete. */
    public static synchronized void endSession() {
        if (!sessionActive) {
            return;
        }
        appendEvent(null, "SESSION_END", null);
        sessionActive = false;
        sessionEnded = !ioError;
    }

    /** Legacy attachment API; session events must be started explicitly. */
    public static synchronized void setOutputFile(File file) {
        outputFile = file;
    }

    public static synchronized void reset() {
        REACH_COUNTS.clear();
        TRIGGER_COUNTS.clear();
        synchronized (EVENT_LOG) {
            EVENT_LOG.clear();
        }
        outputFile = null;
        runId = null;
        sessionId = null;
        sequence = 0;
        sessionActive = false;
        sessionEnded = false;
        ioError = false;
        lastIoError = "";
    }

    public static void reach(String defectId) {
        AtomicInteger counter = REACH_COUNTS.computeIfAbsent(defectId, k -> new AtomicInteger(0));
        if (counter.incrementAndGet() == 1) {
            appendEvent(defectId, "REACHED", null);
        }
    }

    public static void trigger(String defectId) {
        reach(defectId);
        AtomicInteger counter = TRIGGER_COUNTS.computeIfAbsent(defectId, k -> new AtomicInteger(0));
        if (counter.incrementAndGet() == 1) {
            appendEvent(defectId, "TRIGGERED", null);
        }
    }

    public static void unknown(String defectId, String reason) {
        appendEvent(defectId, "UNKNOWN", reason);
    }

    public static Set<String> getReachedIds() {
        return Collections.unmodifiableSet(new LinkedHashSet<>(REACH_COUNTS.keySet()));
    }

    public static Set<String> getTriggeredIds() {
        return Collections.unmodifiableSet(new LinkedHashSet<>(TRIGGER_COUNTS.keySet()));
    }

    public static synchronized File getOutputFile() {
        return outputFile;
    }

    public static synchronized String getRunId() {
        return runId;
    }

    public static synchronized String getSessionId() {
        return sessionId;
    }

    public static synchronized int getSequence() {
        return sequence;
    }

    public static synchronized boolean isSessionActive() {
        return sessionActive;
    }

    public static synchronized boolean hasSessionEnd() {
        return sessionEnded;
    }

    public static synchronized boolean hasIoError() {
        return ioError;
    }

    public static synchronized String getLastIoError() {
        return lastIoError;
    }

    public static List<String> snapshotJsonLines() {
        synchronized (EVENT_LOG) {
            return new ArrayList<>(EVENT_LOG);
        }
    }

    private static void appendEvent(String defectId, String eventType, String error) {
        synchronized (DiagRecorder.class) {
            StringBuilder line = new StringBuilder();
            line.append("{\"ts_ms\":").append(System.currentTimeMillis())
                    .append(",\"run_id\":").append(jsonString(runId == null ? "" : runId))
                    .append(",\"process\":").append(currentPid())
                    .append(",\"sequence\":").append(++sequence)
                    .append(",\"session_id\":").append(jsonString(sessionId == null ? "" : sessionId))
                    .append(",\"event_type\":").append(jsonString(eventType));
            if (defectId != null) {
                line.append(",\"defect_id\":").append(jsonString(defectId));
            }
            if (error != null) {
                line.append(",\"observability\":\"UNKNOWN\"")
                        .append(",\"error\":").append(jsonString(error));
            }
            line.append('}');
            synchronized (EVENT_LOG) {
                if (EVENT_LOG.size() < MAX_BUFFERED_EVENTS) {
                    EVENT_LOG.add(line.toString());
                }
            }
            File target = outputFile;
            if (target != null) {
                synchronized (IO_LOCK) {
                    try (FileWriter writer = new FileWriter(target, true)) {
                        writer.write(line.toString());
                        writer.write('\n');
                    } catch (IOException | SecurityException failure) {
                        recordIoFailure(target, failure);
                    }
                }
            }
        }
    }

    private static int currentPid() {
        try {
            return Process.myPid();
        } catch (RuntimeException unavailableOnJvm) {
            return 0;
        }
    }

    private static String jsonString(String value) {
        StringBuilder rendered = new StringBuilder("\"");
        for (int index = 0; index < value.length(); index++) {
            char character = value.charAt(index);
            switch (character) {
                case '\\': rendered.append("\\\\"); break;
                case '"': rendered.append("\\\""); break;
                case '\n': rendered.append("\\n"); break;
                case '\r': rendered.append("\\r"); break;
                case '\t': rendered.append("\\t"); break;
                default:
                    if (character < 0x20) {
                        rendered.append(String.format("\\u%04x", (int) character));
                    } else {
                        rendered.append(character);
                    }
            }
        }
        return rendered.append('"').toString();
    }

    private static void recordIoFailure(File target, Exception failure) {
        ioError = true;
        sessionEnded = false;
        lastIoError = failure.getClass().getSimpleName() + ": " + String.valueOf(failure.getMessage());
        StringBuilder line = new StringBuilder();
        line.append("{\"ts_ms\":").append(System.currentTimeMillis())
                .append(",\"run_id\":").append(jsonString(runId == null ? "" : runId))
                .append(",\"process\":").append(currentPid())
                .append(",\"sequence\":").append(++sequence)
                .append(",\"session_id\":").append(jsonString(sessionId == null ? "" : sessionId))
                .append(",\"event_type\":\"IO_ERROR\",\"observability\":\"UNKNOWN\",\"error\":")
                .append(jsonString(lastIoError)).append('}');
        synchronized (EVENT_LOG) {
            if (EVENT_LOG.size() < MAX_BUFFERED_EVENTS) {
                EVENT_LOG.add(line.toString());
            }
        }

        // Best-effort sidecar preserves the explicit unknown if the requested path is unusable.
        File parent = target.getAbsoluteFile().getParentFile();
        if (parent != null) {
            File fallback = new File(parent, target.getName() + ".io-error.jsonl");
            try (FileWriter writer = new FileWriter(fallback, true)) {
                writer.write(line.toString());
                writer.write('\n');
            } catch (IOException | SecurityException ignored) {
                // In-memory IO_ERROR and hasIoError() remain explicit even without durable storage.
            }
        }
    }
}
