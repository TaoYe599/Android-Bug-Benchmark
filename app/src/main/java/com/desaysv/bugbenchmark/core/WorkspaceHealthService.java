package com.desaysv.bugbenchmark.core;

import com.desaysv.bugbenchmark.cache.KeyDigestIndex;
import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.schedule.AgendaRepository;
import com.desaysv.bugbenchmark.scheduler.RateLimiter;
import com.desaysv.bugbenchmark.sync.CheckpointEngine;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Read-only health inspection service aggregating live workspace subsystem state.
 */
public class WorkspaceHealthService {
    private final PlaylistManager playlistManager;
    private final MemoryLruCache memoryCache;
    private final KeyDigestIndex digestIndex;
    private final AgendaRepository agendaRepository;
    private final RateLimiter rateLimiter;
    private final CheckpointEngine checkpointEngine;
    private final MetricsAggregator metricsAggregator;

    public WorkspaceHealthService(
            PlaylistManager playlistManager,
            MemoryLruCache memoryCache,
            KeyDigestIndex digestIndex,
            AgendaRepository agendaRepository,
            RateLimiter rateLimiter,
            CheckpointEngine checkpointEngine,
            MetricsAggregator metricsAggregator) {
        if (playlistManager == null || memoryCache == null || digestIndex == null
                || agendaRepository == null || rateLimiter == null
                || checkpointEngine == null || metricsAggregator == null) {
            throw new IllegalArgumentException("All workspace health dependencies must be non-null");
        }
        this.playlistManager = playlistManager;
        this.memoryCache = memoryCache;
        this.digestIndex = digestIndex;
        this.agendaRepository = agendaRepository;
        this.rateLimiter = rateLimiter;
        this.checkpointEngine = checkpointEngine;
        this.metricsAggregator = metricsAggregator;
    }

    public Map<String, Object> collectHealthReport(String subsystemTag) {
        String tag = InputSanitizer.normalizeSafeTag(subsystemTag);
        Map<String, Object> report = new LinkedHashMap<>();
        report.put("tag", tag);
        report.put("trackCount", playlistManager.getTrackCount());
        report.put("cacheEntries", memoryCache.size());
        report.put("agendaEvents", agendaRepository.size());
        report.put("availableTokens", rateLimiter.getAvailableTokens());
        report.put("committedSequence", checkpointEngine.getCommittedSequence());
        report.put("hotKeyHits", digestIndex.getAccessCount("boot"));
        report.put("metricSeries", metricsAggregator.getSeriesCount());
        return Collections.unmodifiableMap(report);
    }

    public String formatCompactBanner() {
        return String.format(
                Locale.US,
                "Cache: %d | Agenda: %d | Tokens: %d | Seq: %d",
                memoryCache.size(),
                agendaRepository.size(),
                rateLimiter.getAvailableTokens(),
                checkpointEngine.getCommittedSequence());
    }
}
