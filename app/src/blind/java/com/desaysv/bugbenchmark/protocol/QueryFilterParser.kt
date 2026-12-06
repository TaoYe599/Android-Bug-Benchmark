package com.desaysv.bugbenchmark.protocol

/**
 * Structured query filter compiler for workspace search expressions (`v1:key=value;...`).
 */
class QueryFilterParser {
    private val allowedFields = setOf("tag", "owner", "priority", "since")

    fun compileFilter(rawFilter: String): Map<String, String> {
        val trimmed = rawFilter.trim()
        require(trimmed.startsWith("v1:")) { "Filter expression must begin with v1:" }
        val body = trimmed.substring(3)
        require(body.isNotEmpty()) { "Filter expression must contain at least one clause" }

        val compiled = LinkedHashMap<String, String>()
        for (clause in body.split(";")) {
            val eqIdx = clause.indexOf('=')
            require(eqIdx > 0 && eqIdx < clause.length - 1) { "Malformed filter clause: $clause" }
            val field = clause.substring(0, eqIdx).trim()
            require(field in allowedFields) { "Unsupported filter field: $field" }
            val rawValue = clause.substring(eqIdx + 1).trim()
            require(rawValue.isNotEmpty()) { "Filter value must not be empty for field: $field" }
            compiled[field] = decodeValue(rawValue)
        }
        return compiled
    }

    private fun decodeValue(rawValue: String): String {
        if (rawValue.length < 2 || rawValue.first() != '"' || rawValue.last() != '"') {
            return rawValue
        }
        val inner = rawValue.substring(1, rawValue.length - 1)
        val out = StringBuilder(inner.length)
        var i = 0
        while (i < inner.length) {
            val ch = inner[i]
            if (ch == '\\') {
                if (i + 1 < inner.length) {
                    out.append(inner[i + 1])
                    i += 2
                } else {
                    out.append('\\')
                    i += 1
                }
            } else {
                out.append(ch)
                i += 1
            }
        }
        return out.toString()
    }
}
