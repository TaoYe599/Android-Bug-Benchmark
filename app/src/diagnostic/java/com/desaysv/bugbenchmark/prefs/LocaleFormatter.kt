package com.desaysv.bugbenchmark.prefs

import java.util.Locale

class LocaleFormatter {
    fun normalizeTag(raw: String): String {
        require(raw.isNotBlank()) { "raw tag must not be blank" }
        return raw.trim().lowercase(Locale.getDefault()).replace(' ', '_')
    }
}
