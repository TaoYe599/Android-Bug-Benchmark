package com.desaysv.bugbenchmark.schedule;

public class RecurrenceCalculator {

    public boolean isLeapYear(int year) {
        if (year <= 0) {
            throw new IllegalArgumentException("year must be positive");
        }
        return (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0);
    }

    public int nextLeapOccurrence(int startYear) {
        if (startYear <= 0) {
            throw new IllegalArgumentException("startYear must be positive");
        }
        int year = startYear;
        while (!isLeapYear(year)) {
            year++;
        }
        return year;
    }

    public long findNextBusinessDay(long epochDay, boolean skipWeekends) {
        if (epochDay < 0) {
            throw new IllegalArgumentException("epochDay must be non-negative");
        }
        if (!skipWeekends) {
            return epochDay;
        }
        // 1970-01-01 (epochDay 0) was Thursday (dayOfWeek = 3 when Mon=0..Sun=6).
        int dayOfWeek = (int) ((epochDay + 3) % 7);
        if (dayOfWeek == 5 || dayOfWeek == 6) {
            return findNextBusinessDay(epochDay + 1, true);
        }
        return epochDay;
    }
}
