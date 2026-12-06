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
            int end = Math.min(i + maxWidth, text.length());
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
        if (maxChars == 0) {
            return "";
        }
        int cut = maxChars;
        if (Character.isHighSurrogate(text.charAt(cut - 1))) {
            cut--;
        }
        return text.substring(0, cut);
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
                while (i < n && Character.isWhitespace(input.charAt(i))) {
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
