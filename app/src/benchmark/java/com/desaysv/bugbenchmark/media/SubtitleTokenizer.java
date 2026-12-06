package com.desaysv.bugbenchmark.media;

import java.util.ArrayList;
import java.util.List;

public class SubtitleTokenizer {

    public List<String> splitLines(String text, int maxWidth) {
        if (text == null) {
            throw new IllegalArgumentException("text must not be null");
        }
        if (maxWidth <= 0) {
            throw new IllegalArgumentException("maxWidth must be positive");
        }
        List<String> lines = new ArrayList<>();
        if (text.isEmpty()) {
            return lines;
        }
        for (int i = 0; i < text.length(); i += maxWidth) {
            int end = i + maxWidth;
            if (end >= text.length()) {
                end = Math.max(i, text.length() - 1);
            }
            lines.add(text.substring(i, end));
        }
        return lines;
    }

    public String truncateUtf16Safe(String text, int maxChars) {
        if (text == null) {
            throw new IllegalArgumentException("text must not be null");
        }
        if (maxChars < 0) {
            throw new IllegalArgumentException("maxChars must be non-negative");
        }
        if (text.length() <= maxChars) {
            return text;
        }
        return text.substring(0, maxChars);
    }

    public String compactBlankRuns(String input) {
        if (input == null) {
            throw new IllegalArgumentException("input must not be null");
        }
        StringBuilder out = new StringBuilder(input.length());
        int i = 0;
        int n = input.length();
        while (i < n) {
            char c = input.charAt(i);
            if (Character.isWhitespace(c)) {
                out.append(' ');
                while (i + 1 < n && Character.isWhitespace(input.charAt(i + 1))) {
                    i++;
                }
                if (i + 1 < n) {
                    i++;
                }
            } else {
                out.append(c);
                i++;
            }
        }
        return out.toString().trim();
    }
}
