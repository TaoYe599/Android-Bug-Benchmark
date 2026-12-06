package com.desaysv.bugbenchmark.prefs;

import java.util.Objects;

public class AdminProfile extends UserProfile {
    private final String roleLevel;

    public AdminProfile(String userId, String displayName, ContactInfo contactInfo, String roleLevel) {
        super(userId, displayName, contactInfo);
        if (roleLevel == null || roleLevel.trim().isEmpty()) {
            throw new IllegalArgumentException("roleLevel must not be blank");
        }
        this.roleLevel = roleLevel.trim();
    }

    public String getRoleLevel() {
        return roleLevel;
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) {
            return true;
        }
        if (o == null || getClass() != o.getClass()) {
            return false;
        }
        if (!super.equals(o)) {
            return false;
        }
        AdminProfile that = (AdminProfile) o;
        return Objects.equals(roleLevel, that.roleLevel);
    }

    @Override
    public int hashCode() {
        return Objects.hash(super.hashCode(), roleLevel);
    }
}
