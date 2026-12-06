package com.desaysv.bugbenchmark.storage;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;
import java.util.Collections;
import java.util.List;

/** 以制表符和换行符分隔的本地修订日志。 */
public final class RevisionJournal {
    public void append(File journal, int revision, String payload) throws IOException {
        if (journal == null || payload == null) {
            throw new IllegalArgumentException("journal and payload are required");
        }
        String record = revision + "\t" + payload + "\n";
        Files.write(journal.toPath(), record.getBytes(StandardCharsets.UTF_8),
                StandardOpenOption.CREATE, StandardOpenOption.APPEND);
    }

    public List<String> readAll(File journal) throws IOException {
        if (journal == null || !journal.isFile()) {
            throw new IllegalArgumentException("journal must be a file");
        }
        return Collections.unmodifiableList(Files.readAllLines(journal.toPath(), StandardCharsets.UTF_8));
    }
}
