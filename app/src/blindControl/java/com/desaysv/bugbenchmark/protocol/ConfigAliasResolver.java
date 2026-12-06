package com.desaysv.bugbenchmark.protocol;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * Symbolic configuration alias resolver with full cycle detection.
 */
public class ConfigAliasResolver {
    private final Map<String, String> aliases = new HashMap<>();

    public synchronized void defineAlias(String alias, String target) {
        if (alias == null || alias.trim().isEmpty()) {
            throw new IllegalArgumentException("alias must not be blank");
        }
        if (target == null || target.trim().isEmpty()) {
            throw new IllegalArgumentException("target must not be blank");
        }
        aliases.put(alias.trim(), target.trim());
    }

    public synchronized String resolveAlias(String alias) {
        if (alias == null || alias.trim().isEmpty()) {
            throw new IllegalArgumentException("alias must not be blank");
        }
        return resolveWithVisited(alias.trim(), new HashSet<>());
    }

    private String resolveWithVisited(String key, Set<String> visited) {
        if (!visited.add(key)) {
            throw new IllegalStateException("Cyclic alias detected: " + key);
        }
        String next = aliases.get(key);
        if (next == null) {
            return key;
        }
        if (next.equals(key)) {
            throw new IllegalStateException("Self-referential alias detected: " + key);
        }
        return resolveWithVisited(next, visited);
    }
}
