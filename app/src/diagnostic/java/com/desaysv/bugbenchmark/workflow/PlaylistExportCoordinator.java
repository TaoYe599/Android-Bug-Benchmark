package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.prefs.PreferenceStore;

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
        Object rawBitrate = snapshot.get(KEY_EXPORT_BITRATE);
        int bitrateKbps = rawBitrate == null ? 128 : ((Number) rawBitrate).intValue();
        return "tracks=" + count + ";bitrate=" + bitrateKbps + "kbps";
    }
}
