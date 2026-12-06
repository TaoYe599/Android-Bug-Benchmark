package com.desaysv.bugbenchmark.platform;

import android.app.Service;
import android.content.Intent;
import android.os.IBinder;


public class SyncForegroundService extends Service {
    public static final String ACTION_SYNC_NOW = "com.desaysv.bugbenchmark.action.SYNC_NOW";
    private String lastHandledAction = "IDLE";

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = (intent == null || intent.getAction() == null)
                ? "RESTART_RECOVERY"
                : intent.getAction();
        lastHandledAction = action;
        return START_STICKY;
    }

    public String getLastHandledAction() {
        return lastHandledAction;
    }
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
