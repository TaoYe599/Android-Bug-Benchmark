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
            int priority = 0;
            Bundle extras = intent.getExtras();
            if (extras != null && extras.containsKey(EXTRA_PRIORITY)) {
                priority = (Integer) extras.get(EXTRA_PRIORITY);
            }
            String track = uri.getQueryParameter("track");
            return "play:" + (track == null ? "default" : track) + ":" + priority;
        }
        return "route:" + path.substring(1);
    }
}
