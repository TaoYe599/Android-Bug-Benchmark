package com.desaysv.bugbenchmark.media;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class PlaylistManager {
    private final List<MediaTrack> tracks = new ArrayList<>();
    private int currentIndex = -1;
    private MediaTrack activeTrack;

    public void addTrack(MediaTrack track) {
        if (track == null) {
            throw new IllegalArgumentException("track must not be null");
        }
        tracks.add(track);
    }

    public int getTrackCount() {
        return tracks.size();
    }

    public void selectTrack(int index) {
        if (index < 0 || index >= tracks.size()) {
            throw new IndexOutOfBoundsException("Track index out of bounds: " + index);
        }
        currentIndex = index;
        activeTrack = tracks.get(index);
    }

    public MediaTrack getCurrentTrack() {
        if (currentIndex < 0) {
            return null;
        }
        return tracks.get(currentIndex);
    }

    public long getActiveTrackDurationMs() {
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-002");
        if (activeTrack == null) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-002"); }
        return activeTrack.getDurationMs();
    }

    public List<MediaTrack> getTrackSlice(int fromIndex, int toIndex) {
        if (fromIndex < 0 || toIndex > tracks.size() || fromIndex > toIndex) {
            throw new IndexOutOfBoundsException("Invalid slice range: [" + fromIndex + ", " + toIndex + ")");
        }
        List<MediaTrack> result = new ArrayList<>(toIndex - fromIndex);
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-009");
        if (toIndex == tracks.size()) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-009"); }
        for (int i = fromIndex; i <= toIndex; i++) {
            result.add(tracks.get(i));
        }
        return Collections.unmodifiableList(result);
    }

    public long totalDurationMillis() {
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-022");
        int total = 0;
        long diagnosticExactTotal = 0L;
        for (MediaTrack track : tracks) {
            long diagnosticDuration = track.getDurationMs();
            total += (int) diagnosticDuration;
            diagnosticExactTotal += diagnosticDuration;
            if ((long) total != diagnosticExactTotal) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-022"); }
        }
        return total;
    }

    public boolean removeCurrentTrack() {
        if (currentIndex < 0 || currentIndex >= tracks.size()) {
            return false;
        }
        tracks.remove(currentIndex);
        if (tracks.isEmpty()) {
            currentIndex = -1;
            activeTrack = null;
        } else if (currentIndex < tracks.size()) {
            activeTrack = tracks.get(currentIndex);
        }
        return true;
    }
}
