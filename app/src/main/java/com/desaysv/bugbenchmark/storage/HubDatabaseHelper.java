package com.desaysv.bugbenchmark.storage;

import android.content.Context;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

public class HubDatabaseHelper extends SQLiteOpenHelper {
    public static final String DB_NAME = "pockethub_local.db";
    public static final int DB_VERSION = 1;

    public static final String TABLE_NOTES = "notes";
    public static final String COL_ID = "_id";
    public static final String COL_KEY = "note_key";
    public static final String COL_TAG = "tag";
    public static final String COL_BODY = "body";
    public static final String COL_UPDATED_AT = "updated_at";

    public HubDatabaseHelper(Context context) {
        this(context, DB_NAME);
    }

    public HubDatabaseHelper(Context context, String databaseName) {
        super(context, databaseName, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE " + TABLE_NOTES + " ("
                + COL_ID + " INTEGER PRIMARY KEY AUTOINCREMENT, "
                + COL_KEY + " TEXT NOT NULL, "
                + COL_TAG + " TEXT NOT NULL, "
                + COL_BODY + " TEXT NOT NULL, "
                + COL_UPDATED_AT + " INTEGER NOT NULL)");
        db.execSQL("CREATE INDEX idx_notes_tag ON " + TABLE_NOTES + "(" + COL_TAG + ")");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        db.execSQL("DROP TABLE IF EXISTS " + TABLE_NOTES);
        onCreate(db);
    }
}
