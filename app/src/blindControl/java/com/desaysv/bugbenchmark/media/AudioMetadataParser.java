package com.desaysv.bugbenchmark.media;

public class AudioMetadataParser {

    public String extractTagPrefix(String rawTag, int maxLen) {
        if (rawTag == null) {
            throw new IllegalArgumentException("rawTag must not be null");
        }
        if (maxLen < 0) {
            throw new IllegalArgumentException("maxLen must be non-negative");
        }
        int end = Math.min(maxLen, rawTag.length());
        return rawTag.substring(0, end);
    }

    public long parseDurationTag(String formatted) {
        if (formatted == null || formatted.trim().isEmpty()) {
            throw new IllegalArgumentException("formatted duration must not be blank");
        }
        String trimmed = formatted.trim();
        String[] parts = trimmed.split(":");
        if (parts.length == 2) {
            long mins = Long.parseLong(parts[0].trim());
            long secs = Long.parseLong(parts[1].trim());
            if (mins < 0 || secs < 0 || secs >= 60) {
                throw new IllegalArgumentException("Invalid mm:ss duration: " + formatted);
            }
            return (mins * 60L + secs) * 1000L;
        } else if (parts.length == 3) {
            long hours = Long.parseLong(parts[0].trim());
            long mins = Long.parseLong(parts[1].trim());
            long secs = Long.parseLong(parts[2].trim());
            if (hours < 0 || mins < 0 || mins >= 60 || secs < 0 || secs >= 60) {
                throw new IllegalArgumentException("Invalid hh:mm:ss duration: " + formatted);
            }
            return (hours * 3600L + mins * 60L + secs) * 1000L;
        }
        throw new IllegalArgumentException("Unsupported duration format: " + formatted);
    }
}
