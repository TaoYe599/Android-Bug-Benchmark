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
        if (currentIndex < 0 || currentIndex >= tracks.size()) {
            return null;
        }
        return tracks.get(currentIndex);
    }

    public long getActiveTrackDurationMs() {
        if (activeTrack == null) {
            return 0L;
        }
        return activeTrack.getDurationMs();
    }

    public List<MediaTrack> getTrackSlice(int fromIndex, int toIndex) {
        if (fromIndex < 0 || toIndex > tracks.size() || fromIndex > toIndex) {
            throw new IndexOutOfBoundsException("Invalid slice range: [" + fromIndex + ", " + toIndex + ")");
        }
        List<MediaTrack> result = new ArrayList<>(toIndex - fromIndex);
        for (int i = fromIndex; i < toIndex; i++) {
            result.add(tracks.get(i));
        }
        return Collections.unmodifiableList(result);
    }

    public long totalDurationMillis() {
        long total = 0L;
        for (MediaTrack track : tracks) {
            total += track.getDurationMs();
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
        } else {
            if (currentIndex >= tracks.size()) {
                currentIndex = tracks.size() - 1;
            }
            activeTrack = tracks.get(currentIndex);
        }
        return true;
    }
}
