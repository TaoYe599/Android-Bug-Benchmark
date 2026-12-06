package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.prefs.PreferenceStore;

import java.util.Locale;
import java.util.Map;

/**
 * Coordinates playlist export metadata using live PreferenceStore bitrate settings.
 */
public class PlaylistExportCoordinator {
    public static final String KEY_EXPORT_BITRATE = "export.bitrate";

    public String buildExportSummary(PlaylistManager playlist, PreferenceStore prefs) {
        if (playlist == null || prefs == null) {
            throw new IllegalArgumentException("playlist and prefs must not be null");
        }
        int count = playlist.getTrackCount();
        if (count == 0) {
            return "empty:0kbps";
        }
        Map<String, Object> snapshot = prefs.createSnapshot();
        int bitrateKbps = resolveBitrate(snapshot.get(KEY_EXPORT_BITRATE));
        return "tracks=" + count + ";bitrate=" + bitrateKbps + "kbps";
    }

    private static int resolveBitrate(Object rawBitrate) {
        if (rawBitrate == null) {
            return 128;
        }
        if (rawBitrate instanceof Number) {
            int val = ((Number) rawBitrate).intValue();
            return val > 0 ? val : 128;
        }
        String text = rawBitrate.toString().trim().toLowerCase(Locale.ROOT);
        switch (text) {
            case "low":
                return 96;
            case "standard":
                return 128;
            case "high":
                return 256;
            case "lossless":
                return 1411;
            default:
                try {
                    int parsed = Integer.parseInt(text);
                    return parsed > 0 ? parsed : 128;
                } catch (NumberFormatException ignored) {
                    return 128;
                }
        }
    }
}
