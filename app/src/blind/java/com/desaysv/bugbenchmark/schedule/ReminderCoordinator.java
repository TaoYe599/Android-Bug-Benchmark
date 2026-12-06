package com.desaysv.bugbenchmark.schedule;

public class ReminderCoordinator {

    public String summarizeNextAlarm(CalendarEvent event, boolean includeRoom) {
        if (event == null) {
            throw new IllegalArgumentException("event must not be null");
        }
        VenueInfo venue = event.getLocation();
        if (venue == null) {
            return event.getTitle() + " @ Unassigned";
        }
        if (includeRoom && venue.getRoomCode() != null && !venue.getRoomCode().trim().isEmpty()) {
            return event.getTitle() + " @ " + venue.getBuilding() + " (" + venue.getRoomCode().trim() + ")";
        }
        return event.getTitle() + " @ " + venue.getBuilding();
    }
}
