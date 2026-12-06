package com.desaysv.bugbenchmark.operations;

import java.util.List;
import java.util.Optional;

/** 按健康状态选择可用的恢复节点。 */
public final class RecoveryOptions {
    public Optional<BackupNode> selectFallback(List<BackupNode> nodes) {
        if (nodes == null) {
            throw new IllegalArgumentException("nodes must not be null");
        }
        for (BackupNode node : nodes) {
            if (node != null && node.isHealthy()) {
                return Optional.of(node);
            }
        }
        return Optional.empty();
    }

    public static final class BackupNode {
        private final String id;
        private final boolean healthy;

        public BackupNode(String id, boolean healthy) {
            if (id == null || id.trim().isEmpty()) {
                throw new IllegalArgumentException("id must not be blank");
            }
            this.id = id;
            this.healthy = healthy;
        }

        public String getId() {
            return id;
        }

        public boolean isHealthy() {
            return healthy;
        }
    }
}
