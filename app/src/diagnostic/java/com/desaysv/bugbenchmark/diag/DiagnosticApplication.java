package com.desaysv.bugbenchmark.diag;

import android.app.Activity;
import android.os.Bundle;

import com.desaysv.bugbenchmark.HubApplication;

import java.io.File;
import java.util.UUID;

/** Diagnostic-flavor application entry point; absent from benchmark/control. */
public final class DiagnosticApplication extends HubApplication {
    private int startedActivities;

    @Override
    public void onCreate() {
        super.onCreate();
        File directory = new File(getFilesDir(), "diagnostics");
        directory.mkdirs();
        File log = new File(directory, "run-" + UUID.randomUUID() + ".jsonl");
        DiagRecorder.startSession(log);
        registerActivityLifecycleCallbacks(new ActivityLifecycleCallbacks() {
            @Override
            public void onActivityStarted(Activity activity) {
                if (startedActivities == 0 && !DiagRecorder.isSessionActive()) {
                    DiagRecorder.startSession(new File(directory,
                            "run-" + UUID.randomUUID() + ".jsonl"));
                }
                startedActivities++;
            }

            @Override
            public void onActivityStopped(Activity activity) {
                startedActivities = Math.max(0, startedActivities - 1);
            }

            @Override
            public void onActivityCreated(Activity activity, Bundle state) {
            }

            @Override
            public void onActivityResumed(Activity activity) {
            }

            @Override
            public void onActivityPaused(Activity activity) {
            }

            @Override
            public void onActivitySaveInstanceState(Activity activity, Bundle state) {
            }

            @Override
            public void onActivityDestroyed(Activity activity) {
            }
        });
    }
}
