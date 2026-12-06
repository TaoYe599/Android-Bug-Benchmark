package com.desaysv.bugbenchmark.schedule;

public class CalendarEvent implements Comparable<CalendarEvent> {
    private final String eventId;
    private final String title;
    private final long startEpochMs;
    private final VenueInfo location;

    public CalendarEvent(String eventId, String title, long startEpochMs, VenueInfo location) {
        if (eventId == null || eventId.trim().isEmpty()) {
            throw new IllegalArgumentException("eventId must not be blank");
        }
        if (title == null || title.trim().isEmpty()) {
            throw new IllegalArgumentException("title must not be blank");
        }
        this.eventId = eventId.trim();
        this.title = title.trim();
        this.startEpochMs = startEpochMs;
        this.location = location;
    }

    public String getEventId() {
        return eventId;
    }

    public String getTitle() {
        return title;
    }

    public long getStartEpochMs() {
        return startEpochMs;
    }

    public VenueInfo getLocation() {
        return location;
    }

    @Override
    public int compareTo(CalendarEvent other) {
        if (other == null) {
            throw new NullPointerException("other event must not be null");
        }
        int cmp = Long.compare(this.startEpochMs, other.startEpochMs);
        if (cmp != 0) {
            return cmp;
        }
        return this.eventId.compareTo(other.eventId);
    }
}
