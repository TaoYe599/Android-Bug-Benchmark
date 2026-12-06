package com.desaysv.bugbenchmark.prefs;

public final class ContactInfo {
    private final String primaryEmail;
    private final String backupEmail;

    public ContactInfo(String primaryEmail, String backupEmail) {
        if (primaryEmail == null || !primaryEmail.contains("@")) {
            throw new IllegalArgumentException("primaryEmail must be a valid email address");
        }
        this.primaryEmail = primaryEmail.trim();
        this.backupEmail = backupEmail;
    }

    public String getPrimaryEmail() {
        return primaryEmail;
    }

    public String getBackupEmail() {
        return backupEmail;
    }
}
