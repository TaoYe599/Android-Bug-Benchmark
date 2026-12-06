package com.desaysv.bugbenchmark.protocol;

/**
 * Deterministic hash-based partition router for workspace route keys.
 */
public class RouteShardRouter {
    public String selectShard(String routeKey, int shardCount) {
        if (routeKey == null || !routeKey.startsWith("route/") || routeKey.length() < 8) {
            throw new IllegalArgumentException("routeKey must start with 'route/' and be at least 8 chars");
        }
        if (shardCount < 1 || shardCount > 1024) {
            throw new IllegalArgumentException("shardCount must be in [1, 1024]");
        }
        String[] shards = new String[shardCount];
        for (int i = 0; i < shardCount; i++) {
            shards[i] = "shard-" + i;
        }
        int bucket = Math.floorMod(routeKey.hashCode(), shardCount);
        return shards[bucket];
    }
}
