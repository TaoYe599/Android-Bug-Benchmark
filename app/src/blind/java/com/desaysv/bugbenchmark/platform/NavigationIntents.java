package com.desaysv.bugbenchmark.platform;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;

/** 构造媒体详情导航意图，并保留调用方要求的任务栈标志。 */
public final class NavigationIntents {
    private NavigationIntents() {
    }

    public static Intent forDetail(Context context, String trackId, boolean externalLaunch) {
        if (context == null || trackId == null || trackId.trim().isEmpty()) {
            throw new IllegalArgumentException("context and trackId are required");
        }
        Uri uri = Uri.parse("content://com.desaysv.bugbenchmark.provider/notes/" + trackId.trim());
        Intent intent = new Intent(Intent.ACTION_VIEW, uri);
        intent.setPackage(context.getPackageName());
        intent.setFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
        if (externalLaunch) {
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        }
        return intent;
    }
}
