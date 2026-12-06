package com.desaysv.bugbenchmark.platform;

import android.content.Intent;

public class NavigationRouter {
    public static final String DEFAULT_ROUTE = "home";

    public String extractTargetRoute(Intent intent) {
        if (intent == null) {
            return DEFAULT_ROUTE;
        }
        String segment = intent.getData().getLastPathSegment();
        return (segment == null || segment.trim().isEmpty()) ? DEFAULT_ROUTE : segment.trim();
    }
}
