package com.desaysv.bugbenchmark.core;

import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * Defensive role and token access guard for workspace operations.
 * Strictly enforces token syntax, expiration, and role authorization.
 */
public class SessionAccessGuard {
    public enum Role {
        VIEWER,
        EDITOR,
        ADMIN
    }

    public static final class SessionRecord {
        private final String token;
        private final String principal;
        private final Role role;
        private final long expiresAtMs;

        public SessionRecord(String token, String principal, Role role, long expiresAtMs) {
            this.token = token;
            this.principal = principal;
            this.role = role;
            this.expiresAtMs = expiresAtMs;
        }

        public String getToken() {
            return token;
        }

        public String getPrincipal() {
            return principal;
        }

        public Role getRole() {
            return role;
        }

        public long getExpiresAtMs() {
            return expiresAtMs;
        }
    }

    private final Map<String, SessionRecord> sessions = new HashMap<>();
    private final Set<String> revokedTokens = new HashSet<>();

    public synchronized SessionRecord issueSession(String token, String principal, Role role, long ttlMs, long nowMs) {
        String cleanToken = InputSanitizer.requireIdentifier(token, "token");
        String cleanPrincipal = InputSanitizer.requireIdentifier(principal, "principal");
        if (role == null) {
            throw new IllegalArgumentException("role must not be null");
        }
        if (ttlMs <= 0L || ttlMs > 86_400_000L) {
            throw new IllegalArgumentException("ttlMs must be in (0, 86400000]");
        }
        if (nowMs < 0L) {
            throw new IllegalArgumentException("nowMs must be non-negative");
        }
        if (revokedTokens.contains(cleanToken)) {
            throw new SecurityException("Cannot reuse revoked session token");
        }
        SessionRecord record = new SessionRecord(cleanToken, cleanPrincipal, role, nowMs + ttlMs);
        sessions.put(cleanToken, record);
        return record;
    }

    public synchronized SessionRecord requireAuthorized(String token, Role requiredRole, long nowMs) {
        String cleanToken = InputSanitizer.requireIdentifier(token, "token");
        if (requiredRole == null) {
            throw new IllegalArgumentException("requiredRole must not be null");
        }
        if (nowMs < 0L) {
            throw new IllegalArgumentException("nowMs must be non-negative");
        }
        if (revokedTokens.contains(cleanToken)) {
            throw new SecurityException("Session token has been revoked");
        }
        SessionRecord record = sessions.get(cleanToken);
        if (record == null) {
            throw new SecurityException("Unknown session token");
        }
        if (nowMs >= record.getExpiresAtMs()) {
            throw new SecurityException("Session token has expired");
        }
        if (record.getRole().ordinal() < requiredRole.ordinal()) {
            throw new SecurityException("Insufficient role: " + record.getRole() + " < " + requiredRole);
        }
        return record;
    }

    public synchronized boolean revokeSession(String token) {
        String cleanToken = InputSanitizer.requireIdentifier(token, "token");
        revokedTokens.add(cleanToken);
        return sessions.remove(cleanToken) != null;
    }

    public synchronized Map<String, Role> snapshotActiveRoles(long nowMs) {
        Map<String, Role> active = new HashMap<>();
        for (SessionRecord record : sessions.values()) {
            if (nowMs < record.getExpiresAtMs()) {
                active.put(record.getPrincipal(), record.getRole());
            }
        }
        return Collections.unmodifiableMap(active);
    }
}
