package com.desaysv.bugbenchmark.schedule;

public class TimeZoneWindow {

    public long toUtcEpochMillis(long localEpochMillis, int utcOffsetMinutes) {
        if (utcOffsetMinutes < -720 || utcOffsetMinutes > 840) {
            throw new IllegalArgumentException("utcOffsetMinutes out of valid range: " + utcOffsetMinutes);
        }
        return localEpochMillis + (utcOffsetMinutes * 60_000L);
    }

    public long toLocalEpochMillis(long utcEpochMillis, int utcOffsetMinutes) {
        if (utcOffsetMinutes < -720 || utcOffsetMinutes > 840) {
            throw new IllegalArgumentException("utcOffsetMinutes out of valid range: " + utcOffsetMinutes);
        }
        return utcEpochMillis + (utcOffsetMinutes * 60_000L);
    }
}
