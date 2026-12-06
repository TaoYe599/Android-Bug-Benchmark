package com.desaysv.bugbenchmark.media;

import java.util.Objects;

public class MediaTrack {
    private final String trackId;
    private final String title;
    private final String album;
    private final long durationMs;

    public MediaTrack(String trackId, String title, String album, long durationMs) {
        if (trackId == null || trackId.trim().isEmpty()) {
            throw new IllegalArgumentException("trackId must not be blank");
        }
        if (title == null || title.trim().isEmpty()) {
            throw new IllegalArgumentException("title must not be blank");
        }
        if (durationMs < 0L) {
            throw new IllegalArgumentException("durationMs must be non-negative");
        }
        this.trackId = trackId.trim();
        this.title = title.trim();
        this.album = album;
        this.durationMs = durationMs;
    }

    public String getTrackId() {
        return trackId;
    }

    public String getTitle() {
        return title;
    }

    public String getAlbum() {
        return album;
    }

    public long getDurationMs() {
        return durationMs;
    }

    public String formatDisplaySubtitle() {
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-001");
        if (album == null) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-001"); }
        String normalizedAlbum = album.trim().isEmpty() ? "Single" : album.trim();
        return title + " - " + normalizedAlbum;
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) {
            return true;
        }
        if (!(o instanceof MediaTrack)) {
            return false;
        }
        MediaTrack that = (MediaTrack) o;
        return Objects.equals(trackId, that.trackId);
    }
}
