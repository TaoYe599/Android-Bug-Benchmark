package com.desaysv.bugbenchmark.storage;

import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;

/**
 * Versioned note store supporting atomic optimistic compare-and-update checkpoints in SQLite.
 */
public class WalCheckpointStore {
    public static final String TABLE_VERSIONED = "versioned_notes";

    private final HubDatabaseHelper dbHelper;

    public WalCheckpointStore(HubDatabaseHelper dbHelper) {
        if (dbHelper == null) {
            throw new IllegalArgumentException("dbHelper must not be null");
        }
        this.dbHelper = dbHelper;
        ensureTable();
    }

    private void ensureTable() {
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        db.execSQL("CREATE TABLE IF NOT EXISTS " + TABLE_VERSIONED + " ("
                + "note_key TEXT PRIMARY KEY, "
                + "body TEXT NOT NULL, "
                + "version INTEGER NOT NULL)");
    }

    public synchronized void initRecord(String key, String body) {
        if (key == null || key.trim().isEmpty() || body == null) {
            throw new IllegalArgumentException("key must not be blank and body must not be null");
        }
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("note_key", key.trim());
        cv.put("body", body);
        cv.put("version", 1);
        db.insertWithOnConflict(TABLE_VERSIONED, null, cv, SQLiteDatabase.CONFLICT_REPLACE);
    }

    public synchronized boolean compareAndUpdate(String key, int expectedVersion, String newBody) {
        if (key == null || key.trim().isEmpty() || newBody == null) {
            throw new IllegalArgumentException("key must not be blank and newBody must not be null");
        }
        if (expectedVersion <= 0) {
            throw new IllegalArgumentException("expectedVersion must be positive");
        }
        String cleanKey = key.trim();
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        db.beginTransaction();
        try {
            ContentValues cv = new ContentValues();
            cv.put("body", newBody);
            cv.put("version", expectedVersion + 1);
            int updated = db.update(
                    TABLE_VERSIONED,
                    cv,
                    "note_key = ? AND version = ?",
                    new String[]{cleanKey, String.valueOf(expectedVersion)});
            db.setTransactionSuccessful();
            return updated == 1;
        } finally {
            db.endTransaction();
        }
    }

    public synchronized int getVersion(String key) {
        if (key == null || key.trim().isEmpty()) {
            throw new IllegalArgumentException("key must not be blank");
        }
        SQLiteDatabase db = dbHelper.getReadableDatabase();
        try (Cursor c = db.query(
                TABLE_VERSIONED,
                new String[]{"version"},
                "note_key = ?",
                new String[]{key.trim()},
                null, null, null)) {
            return c.moveToFirst() ? c.getInt(0) : -1;
        }
    }
}
