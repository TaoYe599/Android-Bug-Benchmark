package com.desaysv.bugbenchmark.storage;

import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;

import java.util.ArrayList;
import java.util.List;

public class NoteLedgerDao {
    private final HubDatabaseHelper dbHelper;

    public NoteLedgerDao(HubDatabaseHelper dbHelper) {
        if (dbHelper == null) {
            throw new IllegalArgumentException("dbHelper must not be null");
        }
        this.dbHelper = dbHelper;
    }

    public long upsertNote(NoteRecord record) {
        if (record == null) {
            throw new IllegalArgumentException("record must not be null");
        }
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put(HubDatabaseHelper.COL_KEY, record.getNoteKey());
        cv.put(HubDatabaseHelper.COL_TAG, record.getTag());
        cv.put(HubDatabaseHelper.COL_BODY, record.getBody());
        cv.put(HubDatabaseHelper.COL_UPDATED_AT, record.getUpdatedAt());

        int updated = db.update(
                HubDatabaseHelper.TABLE_NOTES,
                cv,
                HubDatabaseHelper.COL_KEY + " = ?",
                new String[]{record.getNoteKey()});
        if (updated > 0) {
            return updated;
        }
        return db.insert(HubDatabaseHelper.TABLE_NOTES, null, cv);
    }

    public int countNotesByTag(String tag) {
        if (tag == null) {
            throw new IllegalArgumentException("tag must not be null");
        }
        SQLiteDatabase db = dbHelper.getReadableDatabase();
        Cursor cursor = db.rawQuery(
                "SELECT COUNT(*) FROM " + HubDatabaseHelper.TABLE_NOTES + " WHERE " + HubDatabaseHelper.COL_TAG + " = ?",
                new String[]{tag});
        try {
            if (cursor.moveToFirst()) {
                return cursor.getInt(0);
            }
            return 0;
        } finally {
            cursor.close();
        }
    }

    public List<NoteRecord> findByKey(String noteKey) {
        SQLiteDatabase db = dbHelper.getReadableDatabase();
        List<NoteRecord> out = new ArrayList<>();
        try (Cursor cursor = db.query(
                HubDatabaseHelper.TABLE_NOTES,
                new String[]{
                        HubDatabaseHelper.COL_KEY,
                        HubDatabaseHelper.COL_TAG,
                        HubDatabaseHelper.COL_BODY,
                        HubDatabaseHelper.COL_UPDATED_AT
                },
                HubDatabaseHelper.COL_KEY + " = ?",
                new String[]{noteKey},
                null, null, null)) {
            while (cursor.moveToNext()) {
                out.add(new NoteRecord(
                        cursor.getString(0),
                        cursor.getString(1),
                        cursor.getString(2),
                        cursor.getLong(3)));
            }
        }
        return out;
    }
}
