package com.desaysv.bugbenchmark.platform;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.EditText;

import com.desaysv.bugbenchmark.R;

/** 普通搜索页，保存查询文本和光标位置，并处理新的搜索意图。 */
public class SessionSearchActivity extends Activity {
    public static final String EXTRA_QUERY = "session_query";
    private static final String STATE_QUERY = "search_query";
    private static final String STATE_SELECTION_START = "selection_start";
    private static final String STATE_SELECTION_END = "selection_end";

    private EditText queryView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_session_search);
        queryView = findViewById(R.id.session_query);
        if (savedInstanceState != null) {
            String query = savedInstanceState.getString(STATE_QUERY, "");
            queryView.setText(query);
            int start = savedInstanceState.getInt(STATE_SELECTION_START, query.length());
            int end = savedInstanceState.getInt(STATE_SELECTION_END, query.length());
            queryView.setSelection(Math.min(start, query.length()), Math.min(end, query.length()));
        } else if (getIntent() != null) {
            applyNewQuery(getIntent());
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        applyNewQuery(intent);
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        String query = queryView.getText().toString();
        outState.putString(STATE_QUERY, query);
        outState.putInt(STATE_SELECTION_START, queryView.getSelectionStart());
        outState.putInt(STATE_SELECTION_END, queryView.getSelectionEnd());
    }

    public void applyNewQuery(Intent intent) {
        String query = intent == null ? "" : intent.getStringExtra(EXTRA_QUERY);
        queryView.setText(query == null ? "" : query);
        queryView.setSelection(queryView.length());
    }

    public String getQueryText() {
        return queryView.getText().toString();
    }

    public int getQuerySelectionStart() {
        return queryView.getSelectionStart();
    }

    public void setQuerySelection(int start, int end) {
        queryView.setSelection(start, end);
    }
}
