package com.desaysv.bugbenchmark.operations;

import java.text.Normalizer;
import java.util.List;
import java.util.Locale;

/** 车队排班和车辆编号的普通业务工具。 */
public final class FleetRoster {
    public enum DutyStatus { AVAILABLE, OFF_DUTY, RETIRED }
    public enum Shift { MORNING, EVENING, NIGHT }

    public static final class DutySlot {
        private final String driverId;
        private final DutyStatus status;

        public DutySlot(String driverId, DutyStatus status) {
            if (driverId == null || driverId.trim().isEmpty() || status == null) {
                throw new IllegalArgumentException("driverId and status are required");
            }
            this.driverId = driverId.trim();
            this.status = status;
        }

        public String getDriverId() {
            return driverId;
        }

        public DutyStatus getStatus() {
            return status;
        }
    }

    public String selectNextAvailable(List<DutySlot> slots) {
        if (slots == null) {
            throw new IllegalArgumentException("slots must not be null");
        }
        for (DutySlot slot : slots) {
            if (slot.getStatus() == DutyStatus.AVAILABLE) {
                return slot.getDriverId();
            }
        }
        return "";
    }

    public int[] allocateSlots(int workUnits, int teamCount) {
        if (workUnits < 0 || teamCount <= 0) {
            throw new IllegalArgumentException("workUnits must be non-negative and teamCount positive");
        }
        int[] allocation = new int[teamCount];
        int base = workUnits / teamCount;
        int remainder = workUnits % teamCount;
        for (int i = 0; i < teamCount; i++) {
            allocation[i] = base + (i < remainder ? 1 : 0);
        }
        return allocation;
    }

    public String normalizeVehicleCode(String rawCode) {
        if (rawCode == null) {
            return "";
        }
        return Normalizer.normalize(rawCode.trim(), Normalizer.Form.NFKC).toUpperCase(Locale.ROOT);
    }

    public int addMinutes(int minuteOfDay, int deltaMinutes) {
        if (minuteOfDay < 0 || minuteOfDay >= 24 * 60 || deltaMinutes < 0) {
            throw new IllegalArgumentException("minuteOfDay or deltaMinutes is out of range");
        }
        return Math.floorMod(minuteOfDay + deltaMinutes, 24 * 60);
    }

    public String encodeShiftKey(Shift shift, int lane) {
        if (shift == null || lane < 0) {
            throw new IllegalArgumentException("shift and non-negative lane are required");
        }
        return shift.name() + ":" + lane;
    }

    public Shift restoreShiftKey(String encodedKey) {
        if (encodedKey == null) {
            throw new IllegalArgumentException("encodedKey must not be null");
        }
        int separator = encodedKey.indexOf(':');
        if (separator <= 0) {
            throw new IllegalArgumentException("encodedKey has no shift prefix");
        }
        return Shift.valueOf(encodedKey.substring(0, separator));
    }
}
