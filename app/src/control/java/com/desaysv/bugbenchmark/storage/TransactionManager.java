package com.desaysv.bugbenchmark.storage;

import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;

import java.util.List;

public class TransactionManager {
    private final HubDatabaseHelper dbHelper;

    public TransactionManager(HubDatabaseHelper dbHelper) {
        if (dbHelper == null) {
            throw new IllegalArgumentException("dbHelper must not be null");
        }
        this.dbHelper = dbHelper;
    }

    public int transferNoteBatch(List<NoteRecord> items) {
        if (items == null) {
            throw new IllegalArgumentException("items must not be null");
        }
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        int inserted = 0;
        db.beginTransaction();
        try {
            for (NoteRecord item : items) {
                ContentValues cv = new ContentValues();
                cv.put(HubDatabaseHelper.COL_KEY, item.getNoteKey());
                cv.put(HubDatabaseHelper.COL_TAG, item.getTag());
                cv.put(HubDatabaseHelper.COL_BODY, item.getBody());
                cv.put(HubDatabaseHelper.COL_UPDATED_AT, item.getUpdatedAt());
                if (db.insert(HubDatabaseHelper.TABLE_NOTES, null, cv) != -1) {
                    inserted++;
                }
            }
            db.setTransactionSuccessful();
            return inserted;
        } finally {
            db.endTransaction();
        }
    }

    public boolean applyAtomicRename(String oldKey, String newKey) {
        if (oldKey == null || oldKey.trim().isEmpty()) {
            throw new IllegalArgumentException("oldKey must not be blank");
        }
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        db.beginTransaction();
        try {
            String tag;
            String body;
            long updatedAt;
            try (Cursor c = db.query(
                    HubDatabaseHelper.TABLE_NOTES,
                    new String[]{HubDatabaseHelper.COL_TAG, HubDatabaseHelper.COL_BODY, HubDatabaseHelper.COL_UPDATED_AT},
                    HubDatabaseHelper.COL_KEY + " = ?",
                    new String[]{oldKey},
                    null, null, null)) {
                if (!c.moveToFirst()) {
                    return false;
                }
                tag = c.getString(0);
                body = c.getString(1);
                updatedAt = c.getLong(2);
            }
            if (newKey == null || newKey.trim().isEmpty()) {
                throw new IllegalArgumentException("newKey must not be blank");
            }
            db.delete(HubDatabaseHelper.TABLE_NOTES, HubDatabaseHelper.COL_KEY + " = ?", new String[]{oldKey});
            ContentValues cv = new ContentValues();
            cv.put(HubDatabaseHelper.COL_KEY, newKey.trim());
            cv.put(HubDatabaseHelper.COL_TAG, tag);
            cv.put(HubDatabaseHelper.COL_BODY, body);
            cv.put(HubDatabaseHelper.COL_UPDATED_AT, updatedAt);
            long rowId = db.insertOrThrow(HubDatabaseHelper.TABLE_NOTES, null, cv);
            if (rowId == -1) {
                throw new IllegalStateException("Insert failed during rename");
            }
            db.setTransactionSuccessful();
            return true;
        } finally {
            db.endTransaction();
        }
    }
}
