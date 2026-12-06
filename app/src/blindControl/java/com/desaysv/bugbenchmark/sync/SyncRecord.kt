package com.desaysv.bugbenchmark.sync

import java.util.Collections
import java.util.Locale

class SyncRecord(
    val recordId: String,
    val updatedAt: Long,
    tags: List<String> = emptyList()
) {
    private val storedTags: List<String> = Collections.unmodifiableList(ArrayList(tags))

    init {
        require(recordId.isNotBlank()) { "recordId must not be blank" }
    }

    fun getTags(): List<String> = storedTags

    fun copyWithTags(newTags: MutableList<String>): SyncRecord {
        return SyncRecord(recordId, updatedAt, ArrayList(newTags))
    }

    fun mergePayloadMetadata(javaMetadata: Map<String, String?>): Map<String, String> {
        val result = LinkedHashMap<String, String>()
        for ((k, v) in javaMetadata) {
            val normalized = v?.trim()?.uppercase(Locale.ROOT) ?: ""
            result[k] = normalized
        }
        return result
    }
}
