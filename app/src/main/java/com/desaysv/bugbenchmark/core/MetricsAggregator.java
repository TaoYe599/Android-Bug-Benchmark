package com.desaysv.bugbenchmark.core;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Thread-safe bounded rolling metrics aggregator used by PocketHub runtime telemetry.
 */
public class MetricsAggregator {
    public static final class MetricSummary {
        private final long count;
        private final long min;
        private final long max;
        private final long sum;

        public MetricSummary(long count, long min, long max, long sum) {
            this.count = count;
            this.min = min;
            this.max = max;
            this.sum = sum;
        }

        public long getCount() {
            return count;
        }

        public long getMin() {
            return min;
        }

        public long getMax() {
            return max;
        }

        public long getSum() {
            return sum;
        }

        public double getAverage() {
            return count == 0L ? 0.0d : (double) sum / (double) count;
        }
    }

    private static final class Bucket {
        long count;
        long min = Long.MAX_VALUE;
        long max = Long.MIN_VALUE;
        long sum;
    }

    private final int maxSeries;
    private final Map<String, Bucket> buckets = new LinkedHashMap<>();

    public MetricsAggregator(int maxSeries) {
        this.maxSeries = InputSanitizer.requirePositiveBound(maxSeries, 512, "maxSeries");
    }

    public synchronized void recordDurationMs(String metricName, long durationMs) {
        String key = InputSanitizer.normalizeSafeTag(metricName);
        if (durationMs < 0L || durationMs > 3_600_000L) {
            throw new IllegalArgumentException("durationMs out of valid bounds [0, 3600000]");
        }
        Bucket bucket = buckets.get(key);
        if (bucket == null) {
            if (buckets.size() >= maxSeries) {
                throw new IllegalStateException("Metric series capacity reached: " + maxSeries);
            }
            bucket = new Bucket();
            buckets.put(key, bucket);
        }
        bucket.count++;
        bucket.min = Math.min(bucket.min, durationMs);
        bucket.max = Math.max(bucket.max, durationMs);
        bucket.sum += durationMs;
    }

    public synchronized MetricSummary getSummary(String metricName) {
        String key = InputSanitizer.normalizeSafeTag(metricName);
        Bucket bucket = buckets.get(key);
        if (bucket == null || bucket.count == 0L) {
            return new MetricSummary(0L, 0L, 0L, 0L);
        }
        return new MetricSummary(bucket.count, bucket.min, bucket.max, bucket.sum);
    }

    public synchronized Map<String, MetricSummary> snapshotAll() {
        Map<String, MetricSummary> out = new LinkedHashMap<>();
        for (Map.Entry<String, Bucket> entry : buckets.entrySet()) {
            Bucket b = entry.getValue();
            out.put(entry.getKey(), new MetricSummary(b.count, b.min, b.max, b.sum));
        }
        return Collections.unmodifiableMap(out);
    }

    public synchronized int getSeriesCount() {
        return buckets.size();
    }
}
