package com.desaysv.bugbenchmark.platform;

import android.content.Intent;
import android.net.Uri;

public class NavigationRouter {
    public static final String DEFAULT_ROUTE = "home";

    public String extractTargetRoute(Intent intent) {
        if (intent == null) {
            return DEFAULT_ROUTE;
        }
        Uri data = intent.getData();
        if (data == null) {
            String fallback = intent.getStringExtra("route");
            return (fallback == null || fallback.trim().isEmpty()) ? DEFAULT_ROUTE : fallback.trim();
        }
        String segment = data.getLastPathSegment();
        return (segment == null || segment.trim().isEmpty()) ? DEFAULT_ROUTE : segment.trim();
    }
}
