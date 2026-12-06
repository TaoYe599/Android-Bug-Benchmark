package com.desaysv.bugbenchmark.telemetry

/**
 * Stateful session token manager supporting bounded multi-generation rotation.
 */
class SessionTokenManager {
    private val userPattern = Regex("^[a-z0-9_-]{3,24}$")
    private val maxHistory = 4
    private val history = ArrayDeque<String>()
    private val tokenOwners = LinkedHashMap<String, String>()
    private var activeToken: String? = null
    private var generation = 0

    @Synchronized
    fun beginSession(userId: String): String {
        val clean = userId.trim()
        require(userPattern.matches(clean)) { "Invalid userId format: $userId" }
        history.clear()
        tokenOwners.clear()
        generation = 1
        val token = "tok-$clean-g$generation"
        history.addLast(token)
        tokenOwners[token] = clean
        activeToken = token
        return token
    }

    @Synchronized
    fun rotateSession(currentToken: String): String {
        val current = activeToken ?: throw IllegalStateException("No active session")
        if (current != currentToken) {
            throw IllegalStateException("Token mismatch for active session")
        }
        val owner = tokenOwners[current]!!
        generation += 1
        val nextToken = "tok-$owner-g$generation"
        history.addLast(nextToken)
        tokenOwners[nextToken] = owner
        activeToken = nextToken
        if (history.size > maxHistory) {
            val evicted = history.removeFirst()
            tokenOwners.remove(evicted)
        }
        return nextToken
    }

    @Synchronized
    fun getActiveUser(): String {
        val current = activeToken ?: throw IllegalStateException("No active session")
        return tokenOwners[current]!!
    }

    @Synchronized
    fun getGeneration(): Int = generation
}
