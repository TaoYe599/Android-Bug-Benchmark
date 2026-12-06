package com.desaysv.bugbenchmark.sync;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

public class SyncJournal {
    private final String journalId;
    private final List<String> entries = new ArrayList<>();

    public SyncJournal(String journalId) {
        if (journalId == null || journalId.trim().isEmpty()) {
            throw new IllegalArgumentException("journalId must not be blank");
        }
        this.journalId = journalId.trim();
    }

    public String getJournalId() {
        return journalId;
    }

    public synchronized void append(String entry) {
        if (entry == null || entry.trim().isEmpty()) {
            throw new IllegalArgumentException("entry must not be blank");
        }
        entries.add(entry.trim());
    }

    public synchronized List<String> snapshot() {
        return Collections.unmodifiableList(new ArrayList<>(entries));
    }

    public synchronized int size() {
        return entries.size();
    }

    public static int transferEntries(SyncJournal from, SyncJournal to) {
        if (from == null || to == null) {
            throw new IllegalArgumentException("journals must not be null");
        }
        if (from == to) {
            return 0;
        }
        SyncJournal first = from.journalId.compareTo(to.journalId) <= 0 ? from : to;
        SyncJournal second = (first == from) ? to : from;
        synchronized (first) {
            synchronized (second) {
                int moved = from.entries.size();
                to.entries.addAll(from.entries);
                from.entries.clear();
                return moved;
            }
        }
    }

    public synchronized int compactLog() {
        Set<String> deduplicated = new LinkedHashSet<>(entries);
        int removed = entries.size() - deduplicated.size();
        entries.clear();
        entries.addAll(deduplicated);
        return removed;
    }

    public synchronized int recoverLines(List<String> rawLines) {
        if (rawLines == null) {
            throw new IllegalArgumentException("rawLines must not be null");
        }
        int recovered = 0;
        for (String line : rawLines) {
            if (line == null) {
                continue;
            }
            int sep = line.indexOf(':');
            if (sep <= 0 || sep == line.length() - 1) {
                continue;
            }
            String key = line.substring(0, sep).trim();
            String val = line.substring(sep + 1).trim();
            if (!key.isEmpty() && !val.isEmpty()) {
                entries.add(key + "=" + val);
                recovered++;
            }
        }
        return recovered;
    }
}
