package com.desaysv.bugbenchmark.platform;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import java.util.ArrayList;
import java.util.List;

public class ExportBroadcastReceiver extends BroadcastReceiver {
    public static final String ACTION_EXPORT_DONE = "com.desaysv.bugbenchmark.action.EXPORT_DONE";

    public interface ExportListener {
        void onExportCompleted(String archiveName);
    }

    private final List<ExportListener> listeners = new ArrayList<>();

    public synchronized void subscribeUpdates(ExportListener listener) {
        if (listener == null) {
            throw new IllegalArgumentException("listener must not be null");
        }
        if (!listeners.contains(listener)) {
            listeners.add(listener);
        }
    }

    public synchronized boolean unsubscribeUpdates(ExportListener listener) {
        if (listener == null) {
            return false;
        }
        return listeners.remove(listener);
    }

    public synchronized int getSubscriberCount() {
        return listeners.size();
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !ACTION_EXPORT_DONE.equals(intent.getAction())) {
            return;
        }
        String archiveName = intent.getStringExtra("archive_name");
        if (archiveName == null) {
            archiveName = "";
        }
        List<ExportListener> snapshot;
        synchronized (this) {
            snapshot = new ArrayList<>(listeners);
        }
        for (ExportListener listener : snapshot) {
            listener.onExportCompleted(archiveName);
        }
    }
}
