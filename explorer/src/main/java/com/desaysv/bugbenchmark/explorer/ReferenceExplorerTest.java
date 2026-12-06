package com.desaysv.bugbenchmark.explorer;

import android.content.Context;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** One instrumentation invocation produces a bounded static manifest and raw runtime JSONL. */
@RunWith(AndroidJUnit4.class)
public final class ReferenceExplorerTest {
    private static final String TAG = "ReferenceExplorer";

    @Test
    public void exploreOrdinaryApk() throws Exception {
        Bundle arguments = InstrumentationRegistry.getArguments();
        String remoteApk = required(arguments, "explorer_apk");
        String expectedSha = required(arguments, "explorer_apk_sha256");
        String runId = required(arguments, "explorer_run_id");
        if (!runId.matches("[A-Za-z0-9_-]{1,80}")) {
            throw new IllegalArgumentException("Invalid run id.");
        }
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File external = context.getExternalFilesDir("reference-explorer");
        if (external == null) throw new IOException("Target external files directory is unavailable.");
        File runDirectory = new File(external, runId);
        if (!runDirectory.mkdirs() && !runDirectory.isDirectory()) {
            throw new IOException("Cannot create report directory.");
        }
        File apk = new File(remoteApk);
        if (!apk.isFile() || apk.length() < 112) throw new IOException("Target APK is missing or truncated.");
        String actualSha = DexInventory.sha256(apk);
        if (!actualSha.equals(expectedSha)) throw new IOException("Target APK hash mismatch on device.");
        String installedSha = DexInventory.sha256(new File(context.getApplicationInfo().sourceDir));
        if (!installedSha.equals(expectedSha)) {
            throw new IOException("Installed target APK hash mismatch: expected " + expectedSha + ", got " + installedSha);
        }

        ExplorerConfig config = ExplorerConfig.parse(required(arguments, "explorer_config"));
        // CLI budget is authoritative but cannot exceed the validated generic configuration.
        double budgetSeconds = Math.min(config.budgetSeconds,
                Double.parseDouble(arguments.getString("explorer_budget_seconds", "60")));
        if (!Double.isFinite(budgetSeconds) || budgetSeconds < 0.1D || budgetSeconds > 86_400.0D) {
            throw new IllegalArgumentException("Invalid instrumentation budget.");
        }
        long start = SystemClock.elapsedRealtimeNanos();
        long deadline = start + (long) (budgetSeconds * 1_000_000_000.0D);
        // Reserve most of the budget for actual calls after static enumeration.
        long staticDeadline = start + (long) (budgetSeconds * 0.25D * 1_000_000_000.0D);
        File staticFile = new File(runDirectory, "static_inventory.jsonl");
        File runtimeFile = new File(runDirectory, "runtime_events.jsonl");
        List<String> errors = new ArrayList<>();
        boolean runtimeAborted = false;
        JSONObject summary = new JSONObject();
        summary.put("schema_version", "reference-explorer-device-v1");
        summary.put("run_id", runId);
        summary.put("target_apk_sha256", actualSha);
        summary.put("seed", config.seed);
        summary.put("budget_seconds", budgetSeconds);
        summary.put("static_inventory_producer", "Android DexFile + reflection");
        summary.put("static_means_runtime_coverage", false);
        summary.put("started_elapsed_realtime_ms", android.os.SystemClock.elapsedRealtime());
        summary.put("pid", Process.myPid());
        summary.put("target_package", context.getPackageName());
        try (BufferedWriter staticWriter = writer(staticFile)) {
            DexInventory.Result inventory = DexInventory.enumerate(context, apk, config, staticDeadline, staticWriter);
            summary.put("static_class_count", inventory.classCount);
            summary.put("static_method_count", inventory.methodCount);
            summary.put("static_skipped_classes", inventory.skippedClasses);
            summary.put("static_inventory_truncated", inventory.truncated);
            summary.put("static_inventory_complete", !inventory.truncated);
            if (!inventory.error.isEmpty()) summary.put("static_inventory_errors", inventory.error);
            Log.i(TAG, "STATIC_ONLY classes=" + inventory.classCount + " methods=" + inventory.methodCount
                    + " truncated=" + inventory.truncated);
            RuntimeExplorer.Stats runtime;
            try (BufferedWriter runtimeWriter = writer(runtimeFile)) {
                runtime = new RuntimeExplorer(config, config.seed, start, deadline, runtimeWriter).run(inventory.entries);
                runtimeAborted = runtime.aborted;
            }
            summary.put("runtime_calls", runtime.calls);
            summary.put("runtime_completed_calls", runtime.completed);
            summary.put("runtime_exceptions", runtime.exceptions);
            summary.put("runtime_timeouts", runtime.timeouts);
            summary.put("runtime_skipped", runtime.skipped);
            summary.put("runtime_events_logged", runtime.eventsLogged);
            summary.put("runtime_events_truncated", runtime.eventsTruncated);
            summary.put("runtime_events_total", runtime.eventsTotal);
            summary.put("runtime_aborted", runtime.aborted);
            summary.put("runtime_invoked_method_count", runtime.completed + runtime.exceptions + runtime.timeouts);
            summary.put("stop_reason", runtime.stopReason);
            summary.put("runtime_scope", "Generic invoked methods only; not coverage measurement.");
        } catch (Throwable error) {
            errors.add(error.getClass().getName() + ": " + String.valueOf(error.getMessage()));
            summary.put("stop_reason", "EXPLORER_FAILURE");
            summary.put("runtime_calls", 0);
            summary.put("runtime_completed_calls", 0);
            summary.put("runtime_exceptions", 0);
            summary.put("runtime_timeouts", 0);
            summary.put("runtime_invoked_method_count", 0);
            Log.e(TAG, "Explorer failure", error);
        }
        summary.put("elapsed_seconds", (SystemClock.elapsedRealtimeNanos() - start) / 1_000_000_000.0D);
        summary.put("complete", errors.isEmpty() && !runtimeAborted);
        if (!errors.isEmpty()) summary.put("errors", new JSONArray(errors));
        writeJson(new File(runDirectory, "summary.json"), summary);
        // Let the host identify this exact report directory without parsing private paths.
        Bundle result = new Bundle();
        result.putString("explorer_report_dir", runDirectory.getAbsolutePath());
        InstrumentationRegistry.getInstrumentation().sendStatus(0, result);
        if (!errors.isEmpty()) throw new IOException("Reference Explorer failed: " + errors);
    }

    private static String required(Bundle arguments, String key) {
        String value = arguments.getString(key);
        if (value == null || value.isEmpty()) throw new IllegalArgumentException("Missing argument: " + key);
        return value;
    }

    private static BufferedWriter writer(File file) throws IOException {
        return new BufferedWriter(new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8));
    }

    private static void writeJson(File file, JSONObject value) throws IOException, org.json.JSONException {
        try (BufferedWriter writer = writer(file)) {
            writer.write(value.toString(2));
            writer.newLine();
        }
    }
}
