package com.desaysv.bugbenchmark.diag;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Closes the persisted device session when the host requests a diagnostic stop. */
public final class DiagnosticSessionCloser {
    private static final Pattern RUN_ID = Pattern.compile("\"run_id\":\"([^\"]+)\"");
    private static final Pattern PROCESS = Pattern.compile("\"process\":(\\d+)");
    private static final Pattern SESSION_ID = Pattern.compile("\"session_id\":\"([^\"]+)\"");
    private static final Pattern SEQUENCE = Pattern.compile("\"sequence\":(\\d+)");

    private DiagnosticSessionCloser() {
    }

    public static File closeLatest(File directory) throws IOException {
        File[] files = directory.listFiles(file -> file.isFile()
                && file.getName().endsWith(".jsonl")
                && !file.getName().endsWith(".io-error.jsonl"));
        if (files == null) return null;
        Arrays.sort(files, Comparator.comparingLong(File::lastModified).reversed());
        File best = null;
        List<String> bestLines = null;
        int bestScore = -1;
        for (File file : files) {
            List<String> lines = Files.readAllLines(file.toPath(), StandardCharsets.UTF_8);
            if (lines.isEmpty() || (lines.size() == 1 && lines.get(0).contains("\"event_type\":\"SESSION_START\""))) continue;
            int score = 0;
            boolean ended = false;
            for (String line : lines) {
                if (line.contains("\"event_type\":\"SESSION_END\"")) ended = true;
                if (line.contains("\"event_type\":\"REACHED\"")
                        || line.contains("\"event_type\":\"TRIGGERED\"")
                        || line.contains("\"event_type\":\"UNKNOWN\"")
                        || line.contains("\"event_type\":\"IO_ERROR\"")) {
                    score++;
                }
            }
            if (!ended && score > bestScore) {
                best = file;
                bestLines = lines;
                bestScore = score;
            }
        }
        if (best == null || bestLines == null) return null;
        String last = bestLines.get(bestLines.size() - 1);
        String runId = value(RUN_ID, last);
        String process = value(PROCESS, last);
        String sessionId = value(SESSION_ID, last);
        String sequence = value(SEQUENCE, last);
        if (runId.isEmpty() || process.isEmpty() || sessionId.isEmpty() || sequence.isEmpty()) {
            throw new IOException("Diagnostic session metadata is incomplete.");
        }
        long nextSequence = Long.parseLong(sequence) + 1;
        String marker = "{\"ts_ms\":" + System.currentTimeMillis()
                + ",\"run_id\":\"" + runId + "\",\"process\":" + process
                + ",\"sequence\":" + nextSequence
                + ",\"session_id\":\"" + sessionId + "\""
                + ",\"event_type\":\"SESSION_END\",\"closure_source\":\"DEVICE_BROADCAST\"}\n";
        try (FileWriter writer = new FileWriter(best, true)) {
            writer.write(marker);
        }
        return best;
    }

    private static String value(Pattern pattern, String line) {
        Matcher matcher = pattern.matcher(line);
        return matcher.find() ? matcher.group(1) : "";
    }
}
