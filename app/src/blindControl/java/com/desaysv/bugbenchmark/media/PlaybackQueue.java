package com.desaysv.bugbenchmark.media;

import java.util.ArrayDeque;
import java.util.Deque;

public class PlaybackQueue {
    public enum State {
        IDLE, PLAYING, PAUSED, STOPPED, RELEASED
    }

    private Deque<MediaTrack> queue = new ArrayDeque<>();
    private State state = State.IDLE;
    private boolean paused = false;

    public void enqueue(MediaTrack track) {
        if (track == null) {
            throw new IllegalArgumentException("track must not be null");
        }
        if (state == State.RELEASED) {
            throw new IllegalStateException("Queue has been released");
        }
        queue.addLast(track);
    }

    public void startPlayback() {
        if (state == State.RELEASED) {
            throw new IllegalStateException("Cannot start released queue");
        }
        if (paused) {
            throw new IllegalStateException("Use resume() while paused");
        }
        if (queue.isEmpty()) {
            throw new IllegalStateException("Queue is empty");
        }
        state = State.PLAYING;
    }

    public void pause() {
        if (state != State.PLAYING) {
            throw new IllegalStateException("Not playing");
        }
        paused = true;
        state = State.PAUSED;
    }

    public void resume() {
        if (state != State.PAUSED) {
            throw new IllegalStateException("Not paused");
        }
        paused = false;
        state = State.PLAYING;
    }

    public void stop() {
        if (state == State.RELEASED) {
            return;
        }
        paused = false;
        state = State.STOPPED;
    }

    public void release() {
        paused = false;
        state = State.RELEASED;
        queue = null;
    }

    public String peekUpcomingTitle() {
        if (state == State.RELEASED || queue == null || queue.isEmpty()) {
            return "";
        }
        MediaTrack head = queue.peekFirst();
        return head == null ? "" : head.getTitle();
    }

    public State getState() {
        return state;
    }
}
