package com.desaysv.bugbenchmark.core;

import java.util.Locale;
import java.util.regex.Pattern;

/**
 * Shared defensive input sanitizer used across PocketHub subsystems.
 * Clean, contract-enforcing reference implementation with strict validation.
 */
public final class InputSanitizer {
    private static final Pattern SAFE_IDENTIFIER = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9._:-]{1,63}$");
    private static final Pattern SAFE_TAG = Pattern.compile("^[a-z0-9][a-z0-9_-]{0,31}$");
    private static final Pattern EMAIL_PATTERN = Pattern.compile("^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,16}$");
    private static final Pattern ISO_DATE_PATTERN = Pattern.compile("^\\d{4}-\\d{2}-\\d{2}$");

    private InputSanitizer() {
    }

    public static String requireIdentifier(String value, String fieldName) {
        if (value == null) {
            throw new IllegalArgumentException(fieldName + " must not be null");
        }
        String trimmed = value.trim();
        if (!SAFE_IDENTIFIER.matcher(trimmed).matches()) {
            throw new IllegalArgumentException("Invalid " + fieldName + ": " + trimmed);
        }
        return trimmed;
    }

    public static String normalizeSafeTag(String rawTag) {
        if (rawTag == null || rawTag.trim().isEmpty()) {
            throw new IllegalArgumentException("tag must not be blank");
        }
        String normalized = rawTag.trim().toLowerCase(Locale.ROOT).replaceAll("\\s+", "_");
        if (!SAFE_TAG.matcher(normalized).matches()) {
            throw new IllegalArgumentException("Unsupported tag format: " + rawTag);
        }
        return normalized;
    }

    public static String requireEmail(String rawEmail) {
        if (rawEmail == null) {
            throw new IllegalArgumentException("email must not be null");
        }
        String trimmed = rawEmail.trim();
        if (!EMAIL_PATTERN.matcher(trimmed).matches()) {
            throw new IllegalArgumentException("Malformed email address: " + trimmed);
        }
        return trimmed;
    }

    public static String requireIsoDate(String dateText) {
        if (dateText == null || !ISO_DATE_PATTERN.matcher(dateText.trim()).matches()) {
            throw new IllegalArgumentException("Expected YYYY-MM-DD date string");
        }
        String trimmed = dateText.trim();
        int month = Integer.parseInt(trimmed.substring(5, 7));
        int day = Integer.parseInt(trimmed.substring(8, 10));
        if (month < 1 || month > 12 || day < 1 || day > 31) {
            throw new IllegalArgumentException("Out-of-range calendar date: " + trimmed);
        }
        return trimmed;
    }

    public static int requirePositiveBound(int value, int maxInclusive, String fieldName) {
        if (value <= 0 || value > maxInclusive) {
            throw new IllegalArgumentException(fieldName + " must be in [1, " + maxInclusive + "]");
        }
        return value;
    }

    public static String sanitizeRouteSegment(String rawSegment) {
        if (rawSegment == null || rawSegment.trim().isEmpty()) {
            throw new IllegalArgumentException("route segment must not be blank");
        }
        String trimmed = rawSegment.trim();
        if (trimmed.contains("..") || trimmed.contains("/") || trimmed.contains("\\")) {
            throw new IllegalArgumentException("route segment contains forbidden traversal tokens");
        }
        if (trimmed.length() > 64) {
            throw new IllegalArgumentException("route segment exceeds maximum length 64");
        }
        return trimmed;
    }
}
