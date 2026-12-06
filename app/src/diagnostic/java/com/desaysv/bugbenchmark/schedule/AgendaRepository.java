package com.desaysv.bugbenchmark.schedule;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class AgendaRepository {
    private final List<CalendarEvent> events = new ArrayList<>();

    public void addEvent(CalendarEvent event) {
        if (event == null) {
            throw new IllegalArgumentException("event must not be null");
        }
        events.add(event);
    }

    public int trimToCapacity(int maxItems) {
        if (maxItems < 0) {
            throw new IllegalArgumentException("maxItems must be non-negative");
        }
        if (events.size() <= maxItems) {
            return 0;
        }
        int removeCount = Math.min(events.size(), events.size() - maxItems + 1);
        events.subList(0, removeCount).clear();
        return removeCount;
    }

    public List<CalendarEvent> listEvents() {
        return Collections.unmodifiableList(new ArrayList<>(events));
    }

    public int size() {
        return events.size();
    }
}
