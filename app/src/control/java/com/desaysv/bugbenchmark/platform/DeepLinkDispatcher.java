package com.desaysv.bugbenchmark.platform;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

/**
 * Scheme-validated deep link dispatcher for internal pockethub://workspace intents.
 */
public class DeepLinkDispatcher {
    public static final String SCHEME = "pockethub";
    public static final String HOST = "workspace";
    public static final String EXTRA_PRIORITY = "priority";

    @SuppressWarnings("deprecation")
    public String dispatch(Context context, Intent intent) {
        if (context == null || intent == null) {
            throw new IllegalArgumentException("context and intent must not be null");
        }
        Uri uri = intent.getData();
        if (uri == null || !SCHEME.equals(uri.getScheme()) || !HOST.equals(uri.getHost())) {
            throw new IllegalArgumentException("Unsupported deep link URI: " + uri);
        }
        String path = uri.getPath();
        if (path == null || path.isEmpty() || "/".equals(path)) {
            return "home:0";
        }
        if ("/play".equals(path)) {
            int priority = parsePriority(intent.getExtras());
            String track = uri.getQueryParameter("track");
            return "play:" + (track == null ? "default" : track) + ":" + priority;
        }
        return "route:" + path.substring(1);
    }

    @SuppressWarnings("deprecation")
    private static int parsePriority(Bundle extras) {
        if (extras == null || !extras.containsKey(EXTRA_PRIORITY)) {
            return 0;
        }
        Object raw = extras.get(EXTRA_PRIORITY);
        if (raw instanceof Number) {
            return ((Number) raw).intValue();
        }
        if (raw instanceof String) {
            String text = ((String) raw).trim().toLowerCase();
            if ("high".equals(text)) {
                return 2;
            }
            if ("normal".equals(text)) {
                return 1;
            }
            try {
                return Integer.parseInt(text);
            } catch (NumberFormatException ignored) {
                return 0;
            }
        }
        return 0;
    }
}
