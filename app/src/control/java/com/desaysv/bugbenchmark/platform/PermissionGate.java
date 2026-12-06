package com.desaysv.bugbenchmark.platform;

import android.content.Context;
import android.content.pm.PackageManager;

public class PermissionGate {

    public boolean checkExportAccess(Context context, String permissionName) {
        if (context == null) {
            throw new IllegalArgumentException("context must not be null");
        }
        if (permissionName == null || permissionName.trim().isEmpty()) {
            throw new IllegalArgumentException("permissionName must not be blank");
        }
        int status = context.checkSelfPermission(permissionName.trim());
        return status == PackageManager.PERMISSION_GRANTED;
    }
}
