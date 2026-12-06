package com.desaysv.bugbenchmark.diag;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.io.File;
import java.io.IOException;

/** Diagnostic-only session terminator for host-driven experiments. */
public final class DiagnosticSessionReceiver extends BroadcastReceiver {
    public static final String ACTION_END_SESSION = "com.desaysv.bugbenchmark.diag.END_SESSION";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (ACTION_END_SESSION.equals(intent.getAction())) {
            DiagRecorder.endSession();
            try {
                File closed = DiagnosticSessionCloser.closeLatest(new File(context.getFilesDir(), "diagnostics"));
                if (closed != null) Log.i("DiagnosticSession", "Device closed " + closed.getName());
            } catch (IOException | RuntimeException failure) {
                Log.e("DiagnosticSession", "Device session close failed", failure);
            }
        }
    }
}
