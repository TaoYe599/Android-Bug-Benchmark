package com.desaysv.bugbenchmark.storage;

public final class NoteRecord {
    private final String noteKey;
    private final String tag;
    private final String body;
    private final long updatedAt;

    public NoteRecord(String noteKey, String tag, String body, long updatedAt) {
        if (noteKey == null || noteKey.trim().isEmpty()) {
            throw new IllegalArgumentException("noteKey must not be blank");
        }
        if (tag == null) {
            throw new IllegalArgumentException("tag must not be null");
        }
        if (body == null) {
            throw new IllegalArgumentException("body must not be null");
        }
        this.noteKey = noteKey.trim();
        this.tag = tag;
        this.body = body;
        this.updatedAt = updatedAt;
    }

    public String getNoteKey() {
        return noteKey;
    }

    public String getTag() {
        return tag;
    }

    public String getBody() {
        return body;
    }

    public long getUpdatedAt() {
        return updatedAt;
    }
}
