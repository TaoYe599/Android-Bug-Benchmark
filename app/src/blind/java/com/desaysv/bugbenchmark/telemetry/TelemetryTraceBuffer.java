package com.desaysv.bugbenchmark.telemetry;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;

/**
 * Bounded trace span buffer storing recent span IDs and binary attachments.
 */
public class TelemetryTraceBuffer {
    public static final int DEFAULT_MAX_SPANS = 64;
    private static final int MAX_PAYLOAD_BYTES = 65_536;

    private final int maxSpans;
    private final Deque<String> orderedIds = new ArrayDeque<>();
    private final Map<String, byte[]> payloadIndex = new HashMap<>();

    public TelemetryTraceBuffer() {
        this(DEFAULT_MAX_SPANS);
    }

    public TelemetryTraceBuffer(int maxSpans) {
        if (maxSpans <= 0 || maxSpans > 1024) {
            throw new IllegalArgumentException("maxSpans must be in [1, 1024]");
        }
        this.maxSpans = maxSpans;
    }

    public synchronized void recordSpan(String spanId, byte[] payload) {
        if (spanId == null || spanId.trim().isEmpty()) {
            throw new IllegalArgumentException("spanId must not be blank");
        }
        if (payload == null || payload.length > MAX_PAYLOAD_BYTES) {
            throw new IllegalArgumentException("payload must be non-null and <= 64KB");
        }
        String cleanId = spanId.trim();
        if (!payloadIndex.containsKey(cleanId)) {
            while (orderedIds.size() >= maxSpans) {
                String evicted = orderedIds.removeFirst();
                payloadIndex.remove(evicted);
            }
            orderedIds.addLast(cleanId);
        }
        payloadIndex.put(cleanId, payload.clone());
    }

    public synchronized int getVisibleSpanCount() {
        return orderedIds.size();
    }

    public synchronized int getRetainedPayloadCount() {
        return payloadIndex.size();
    }

    public int getMaxSpans() {
        return maxSpans;
    }
}
