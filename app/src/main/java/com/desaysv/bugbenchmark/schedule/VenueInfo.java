package com.desaysv.bugbenchmark.schedule;

public final class VenueInfo {
    private final String building;
    private final String roomCode;

    public VenueInfo(String building, String roomCode) {
        if (building == null || building.trim().isEmpty()) {
            throw new IllegalArgumentException("building must not be blank");
        }
        this.building = building.trim();
        this.roomCode = roomCode;
    }

    public String getBuilding() {
        return building;
    }

    public String getRoomCode() {
        return roomCode;
    }
}
