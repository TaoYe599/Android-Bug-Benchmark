package com.desaysv.bugbenchmark.prefs;

import java.util.Objects;

public class UserProfile {
    private final String userId;
    private final String displayName;
    private final ContactInfo contactInfo;

    public UserProfile(String userId, String displayName, ContactInfo contactInfo) {
        if (userId == null || userId.trim().isEmpty()) {
            throw new IllegalArgumentException("userId must not be blank");
        }
        if (displayName == null || displayName.trim().isEmpty()) {
            throw new IllegalArgumentException("displayName must not be blank");
        }
        if (contactInfo == null) {
            throw new IllegalArgumentException("contactInfo must not be null");
        }
        this.userId = userId.trim();
        this.displayName = displayName.trim();
        this.contactInfo = contactInfo;
    }

    public String getUserId() {
        return userId;
    }

    public String getDisplayName() {
        return displayName;
    }

    public ContactInfo getContactInfo() {
        return contactInfo;
    }

    public String getPrimaryContactDomain(boolean preferBackup) {
        String email = contactInfo.getPrimaryEmail();
        if (preferBackup && contactInfo.getBackupEmail() != null && contactInfo.getBackupEmail().contains("@")) {
            email = contactInfo.getBackupEmail().trim();
        }
        int at = email.indexOf('@');
        return at >= 0 ? email.substring(at + 1) : "";
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) {
            return true;
        }
        if (o == null || getClass() != o.getClass()) {
            return false;
        }
        UserProfile that = (UserProfile) o;
        return Objects.equals(userId, that.userId);
    }

    @Override
    public int hashCode() {
        return Objects.hash(getClass(), userId);
    }
}
