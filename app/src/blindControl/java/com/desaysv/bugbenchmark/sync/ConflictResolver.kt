package com.desaysv.bugbenchmark.sync

class ConflictResolver {
    fun resolveByTimestamp(local: SyncRecord, remote: SyncRecord): SyncRecord {
        return if (local.updatedAt >= remote.updatedAt) local else remote
    }
}
