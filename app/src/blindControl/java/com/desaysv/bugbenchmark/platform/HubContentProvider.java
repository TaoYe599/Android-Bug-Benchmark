package com.desaysv.bugbenchmark.platform;

import android.content.ContentProvider;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.UriMatcher;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.net.Uri;


import com.desaysv.bugbenchmark.storage.HubDatabaseHelper;

public class HubContentProvider extends ContentProvider {
    public static final String AUTHORITY = "com.desaysv.bugbenchmark.provider";
    public static final Uri CONTENT_URI = Uri.parse("content://" + AUTHORITY + "/notes");

    private static final int CODE_NOTES = 1;
    private static final int CODE_NOTE_ID = 2;

    private static final UriMatcher URI_MATCHER = new UriMatcher(UriMatcher.NO_MATCH);
    static {
        URI_MATCHER.addURI(AUTHORITY, "notes", CODE_NOTES);
        URI_MATCHER.addURI(AUTHORITY, "notes/#", CODE_NOTE_ID);
    }

    private HubDatabaseHelper dbHelper;

    @Override
    public boolean onCreate() {
        dbHelper = new HubDatabaseHelper(getContext());
        return true;
    }
    @Override
    public Cursor query(Uri uri, String[] projection, String selection,
                        String[] selectionArgs, String sortOrder) {
        SQLiteDatabase db = dbHelper.getReadableDatabase();
        int match = URI_MATCHER.match(uri);
        if (match == CODE_NOTES) {
            return db.query(HubDatabaseHelper.TABLE_NOTES, projection, selection, selectionArgs, null, null, sortOrder);
        } else if (match == CODE_NOTE_ID) {
            long id = ContentUris.parseId(uri);
            return db.query(
                    HubDatabaseHelper.TABLE_NOTES,
                    projection,
                    HubDatabaseHelper.COL_ID + " = ?",
                    new String[]{String.valueOf(id)},
                    null, null, sortOrder);
        }
        throw new IllegalArgumentException("Unsupported URI: " + uri);
    }
    @Override
    public String getType(Uri uri) {
        int match = URI_MATCHER.match(uri);
        if (match == CODE_NOTES) {
            return "vnd.android.cursor.dir/vnd." + AUTHORITY + ".notes";
        } else if (match == CODE_NOTE_ID) {
            return "vnd.android.cursor.item/vnd." + AUTHORITY + ".notes";
        }
        throw new IllegalArgumentException("Unsupported URI: " + uri);
    }
    @Override
    public Uri insert(Uri uri, ContentValues values) {
        if (URI_MATCHER.match(uri) != CODE_NOTES || values == null) {
            throw new IllegalArgumentException("Invalid insert URI or values");
        }
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        long rowId = db.insert(HubDatabaseHelper.TABLE_NOTES, null, values);
        if (rowId == -1) {
            return null;
        }
        return ContentUris.withAppendedId(CONTENT_URI, rowId);
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        if (URI_MATCHER.match(uri) == CODE_NOTES) {
            return db.delete(HubDatabaseHelper.TABLE_NOTES, selection, selectionArgs);
        }
        throw new IllegalArgumentException("Unsupported delete URI: " + uri);
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection,
                      String[] selectionArgs) {
        SQLiteDatabase db = dbHelper.getWritableDatabase();
        if (URI_MATCHER.match(uri) == CODE_NOTES) {
            return db.update(HubDatabaseHelper.TABLE_NOTES, values, selection, selectionArgs);
        }
        throw new IllegalArgumentException("Unsupported update URI: " + uri);
    }
}
