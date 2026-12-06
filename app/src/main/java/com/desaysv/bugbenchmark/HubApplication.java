package com.desaysv.bugbenchmark;

import android.app.Application;

/**
 * Application entry point initializing the PocketHub live runtime workspace.
 */
public class HubApplication extends Application {
    private HubWorkspace workspace;

    @Override
    public void onCreate() {
        super.onCreate();
        workspace = HubWorkspace.init(this);
    }

    public HubWorkspace getWorkspace() {
        return workspace != null ? workspace : HubWorkspace.init(this);
    }
}
